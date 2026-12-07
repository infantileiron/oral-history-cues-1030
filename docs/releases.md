# 变更发布

导入采用按记录单调递增的序列号。同序列重放只允许内容完全相同。撤回使用 withdrawn=true。
把一页的 ceiling 和返回的 after 带到下一页，可以稳定遍历一次相同的草稿输入区间。

线上返回 generation、revision 和 snapshot，可复核实际使用的发布、策略和文档快照。
预览在同一事务上读取草稿输入和策略。发布可以比较 expected_high_water、expected_checksum 或 expected_preview_checksum。
同时指定 examples 和 require_match=true 时，发布要求每条业务样例命中预期首条结果。
发生写竞争时，先读当前发布，再由操作人决定是否重新提交。

回滚使用目标历史版本的成员范围，在里面使用现行记录和现行策略。已撤回的数据继续保持撤回。

可观察查询把命中结果挂到当时的 generation。回执只接受实际曝光的条目及同一身份，重复事件计一次。

如果导入草稿或回滚后的在线成员范围与输入不一致，业务操作返回版本冲突。发布员明确发布后，业务操作才会继续。

## 闭馆定版

`close-ranking` 在闭馆时比较同批同版录音的两套排序，决定次日沿用哪一套。payload 给出
`batch`、`batch_clips`、`batch_version`、`rankings`（`old`/`new` 两套策略）以及
`reviews`/`late_reviews`（`pair` 为两条 `[编号, 版本]`，`decision` 为 duplicate 或 independent）。

- 每段只取该排序的首条；该配对经复核确为 duplicate 才计一票，找不到记零票。
- 同一配对正反向共用一次判定，即使两套排序都选了它也只按配对计。
- 闭馆后晚到的复核仍计入，并归其试排时的版本；成员版本已换的复核属于新转写版本，不计入本次定版。
- 重试原批不会新增选票：票数是（试排、判定）的确定函数，按配对去重。
- 余下配对（未确为重复者）须新版在每一对上都领先才换，否则沿用旧版；仅票数领先不足以换版。

该操作只读，返回 `votes`、`winner`、`remaining_pairs` 与 `confirmed_pairs`，不改动在线发布。
