from app import decide
from app.jsoncodec import digest, integer, object_value, text

from .engine import evaluate
from .fingerprints import pair_signature


CLOSE = "close-ranking"


def close_ranking(payload, records, policy, context):
    """Settle tomorrow's duplicate-cue ranking at closing time.

    The batch is the set of recordings carried into the trial; each trial ranking
    is evaluated over that same batch and version.  Review records arrive either
    with the trial (already live ``resolution`` rows) or as explicit reviews.
    """
    request = object_value(payload, "closing payload")
    batch = text(request.get("batch"), "关馆批次", 80)
    carried = request.get("batch_clips")
    if not isinstance(carried, list) or not 1 <= len(carried) <= 200:
        raise ValueError("批次须列出 1 到 200 个节选编号")
    segments = [text(value, "批次节选", 70) for value in carried]
    if len(set(segments)) != len(segments):
        raise ValueError("批次节选不可重复")
    by_id = {row["id"]: row for row in records}
    missing = [key for key in segments if key not in by_id or "version" not in by_id[key]]
    if missing:
        raise ValueError("批次含不存在的节选: " + ", ".join(missing))
    version = integer(request.get("batch_version"), "批次版本", 1)
    if any(by_id[key]["version"] != version for key in segments):
        raise ValueError("批次节选版本不一致或有变化")

    # Both ranking versions are trialled over the very same batch and version.
    # The caller names the two ranking policies explicitly, so the ballot is
    # reproducible and testable without depending on live staged order.
    rankings = object_value(request.get("rankings"), "排序版本")
    trials = {}
    for tag in ("old", "new"):
        trial_policy = object_value(rankings.get(tag), f"{tag} 排序")
        trial = {}
        for key in segments:
            result = evaluate({"clip": key}, records, trial_policy, context)
            top = result["items"][0] if result["items"] else None
            trial[key] = {"version": version,
                          "top": None if top is None else {"id": top["id"], "version": top["version"]}}
        trials[tag] = trial

    reviews = list(request.get("reviews", []))
    late = list(request.get("late_reviews", []))
    # Reviews already recorded as live resolutions keep their own version tags.
    for row in records:
        if row.get("kind") == "resolution" and isinstance(row.get("pair"), list):
            reviews.append({"pair": row["pair"], "decision": row.get("decision")})
    decision = decide.summarize(batch, trials["old"], trials["new"], reviews, late)
    return {"changes": [], "response": decision}


def apply(command, payload, records, policy, context):
    if command == CLOSE:
        return close_ranking(payload, records, policy, context)
    source = text(payload.get("clip"), "节选编号", 70)
    by_id = {row["id"]: row for row in records}
    left = by_id.get(source)
    if not left or "version" not in left or left["version"] != integer(payload.get("version"), "节选版本", 1):
        raise ValueError("节选不存在或版本已变化")
    if command == "revoke-clip":
        return {"changes": [{**left, "license": "withdrawn", "version": left["version"] + 1}],
                "response": {"revoked": source}}
    if command != "resolve-pair":
        raise ValueError("未知配对操作")
    target = text(payload.get("candidate"), "候选节选", 70)
    right = by_id.get(target)
    if not right or right.get("version") != integer(payload.get("candidate_version"), "候选版本", 1):
        raise ValueError("候选节选不存在或版本已变化")
    decision = payload.get("decision")
    if decision not in ("duplicate", "independent"):
        raise ValueError("请输入 duplicate 或 independent")
    if target not in {item["id"] for item in evaluate({"clip": source}, records, policy, context)["items"]}:
        raise ValueError("当前无权复核该配对或配对已经处理")
    pair = pair_signature(left, right)
    key = "OH-PAIR-" + digest(pair)[:24]
    resolution = {"id": key, "kind": "resolution", "pair": pair, "decision": decision,
                  "reviewed_by": context["actor"]}
    return {"changes": [resolution], "response": {"resolution": key, "decision": decision}}
