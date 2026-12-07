"""Closing-time ballot between two duplicate-cue ranking versions.

Rules, stated operationally:

* A trial compares two rankings over the *same batch of recordings at the same
  version*.  For each segment, take that ranking's top pick.  If the pair
  (segment, top pick) is confirmed ``duplicate`` by a review, the ranking earns
  one vote for that segment; a segment whose ranking found nothing earns zero.
* Forward and reverse of the same pair share one determination (``OH-A -> OH-B``
  and ``OH-B -> OH-A`` are the same pair) even when both rankings select it.
* Reviews that arrive after closing (late echoes) still count and stay attributed
  to the version trialled; a review whose member no longer carries the trialled
  version belongs to the new transcription version and is ignored here.
* Retrying the original batch never adds votes: a batch is settled once.
* For the remaining pairs (those not confirmed duplicate) the new ranking has to
  lead on every one of them before tomorrow switches; otherwise the old ranking
  stays.
"""

from app.errors import BusinessError, Conflict
from app.jsoncodec import integer, object_value, text


DECISIONS = ("duplicate", "independent")


def canonical(pair, label="pair"):
    """Normalise a pair to an unordered ``((id, version), (id, version))``."""
    if not isinstance(pair, (list, tuple)) or len(pair) != 2:
        raise BusinessError(f"{label} must list two [id, version] members")
    members = []
    for part in pair:
        if not isinstance(part, (list, tuple)) or len(part) != 2:
            raise BusinessError(f"{label} member must be [id, version]")
        members.append((text(part[0], f"{label} id", 80),
                        integer(part[1], f"{label} version", 1)))
    if members[0] == members[1]:
        raise BusinessError(f"{label} must name two distinct clips")
    return tuple(sorted(members))


def determinations(reviews):
    """Collapse review records to one decision per canonical pair."""
    result = {}
    for raw in reviews:
        review = object_value(raw, "review")
        pair = canonical(review.get("pair"))
        decision = review.get("decision")
        if decision not in DECISIONS:
            raise BusinessError("review decision must be duplicate or independent")
        if pair in result and result[pair] != decision:
            raise Conflict("Pair has conflicting review determinations",
                           details={"pair": list(map(list, pair))})
        result[pair] = decision
    return result


def trial_pairs(trial):
    pairs = set()
    for segment, info in trial.items():
        top = info.get("top")
        if top is not None:
            pairs.add(canonical([[segment, info["version"]], [top["id"], top["version"]]]))
    return pairs


def votes(trial, decisions):
    result = {}
    for segment, info in trial.items():
        top = info.get("top")
        if top is None:
            result[segment] = 0
            continue
        pair = canonical([[segment, info["version"]], [top["id"], top["version"]]])
        result[segment] = 1 if decisions.get(pair) == "duplicate" else 0
    return result


def summarize(batch, old, new, reviews, late_reviews):
    on_time = determinations(reviews)
    late = determinations(late_reviews)
    for pair, decision in late.items():
        if pair in on_time and on_time[pair] != decision:
            raise Conflict("Late review contradicts on-time determination",
                           details={"pair": list(map(list, pair))})
    merged = {**on_time, **late}

    tag_votes = {"old": votes(old, merged), "new": votes(new, merged)}
    totals = {tag: sum(value.values()) for tag, value in tag_votes.items()}

    trialled = trial_pairs(old) | trial_pairs(new)
    old_selected = trial_pairs(old)
    new_selected = trial_pairs(new)
    remaining = sorted(pair for pair in trialled if merged.get(pair) != "duplicate")
    # A remaining pair is led by the new ranking only when the new ranking selects
    # it (in either direction, since forward and reverse share one determination)
    # while the old ranking does not.  A tie means neither leads.  A pair that the
    # new ranking fails to select was "not found" and earns nothing.
    new_leads = {pair: pair in new_selected and pair not in old_selected for pair in remaining}

    votes_lead = totals["new"] > totals["old"]
    switched = votes_lead and all(new_leads.values())
    if switched:
        reason = "new leads on votes and every remaining pair"
    elif votes_lead:
        reason = "new leads on votes but does not lead every remaining pair"
    else:
        reason = "new does not lead on votes"

    return {
        "batch": batch,
        "votes": {tag: {"total": totals[tag], "segments": tag_votes[tag]} for tag in tag_votes},
        "winner": "new" if switched else "old",
        "switched": switched,
        "reason": reason,
        "remaining_pairs": [[list(map(list, pair)), new_leads[pair]] for pair in remaining],
        "confirmed_pairs": [list(map(list, pair)) for pair in trialled
                            if merged.get(pair) == "duplicate"],
        "late_reviews": [[list(map(list, pair)), decision] for pair, decision in sorted(late.items())],
    }
