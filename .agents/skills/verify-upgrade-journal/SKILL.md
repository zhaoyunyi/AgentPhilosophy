---
name: verify-upgrade-journal
description: 形式化检查 AgentPhilosophy 升级快照：回退不得覆盖升级后的手改，中断升级必须能恢复。改 upgrade_journal.py、upgrade.py 的 apply/rollback，或升级锁时使用。
---

# 验证升级快照安全

性质：对 `.agents/upgrades/<id>/receipt.json` 里登记过的文件，`restore()` / `rollback()` 在当前内容既不是 `before` 也不是 `after` 时整体拒绝，并保持磁盘原样。

危害：升级失败或回退若跳过这场预检，会把用户在升级之后写的内容盖掉。

## 是否碰到已验证代码

本次验证描述的代码以同步提交 `f8f22a9954428882366203c6653f3fc4842dd86f` 为准。覆盖：

- `src/agentphilosophy/upgrade_journal.py`：`restore`、`apply_transaction`、`rollback`、`project_lock`
- `src/agentphilosophy/upgrade.py`：`prepare_upgrade` 对 `pending_upgrades` 的阻断

改动这些文件后先再跑本 skill；只有确认模型与检查仍描述新代码时，才把上面的提交往前移。

## 运行

先跑针对真实 `restore()` 的单命令检查（从仓库根目录）：

```bash
uv run --locked python .agents/skills/verify-upgrade-journal/scripts/check_restore_safety.py
```

通过时打印 `blocked: later edit kept; user.txt unchanged`，退出码 0。失败时退出码非 0：要么回退没有阻断手改，要么改写了 `AGENTS.md` / `user.txt`。

接着用 pstack 的 `/statechart` 检查 `model/UpgradeJournal.tla`。把输出目录指到仓库外的空文件夹。用 `/statechart` 读 TLC 结果：违规时它给出最短路径的白话；通过时它画出状态怎么走。`/statechart` 需要 Java 11+ 和 TLC；缺它们时以本脚本为门禁，装好后再补跑模型。

`model/view.mjs` 是给 `/statechart` 的白话标签，不是检查本身。

## 区分代码 bug 和模型错误

- 检查脚本对当前 `restore()` 失败：先当作代码 bug。对照 `restore` 预检（`current != after` 且不是「部分恢复且 current == before」）和 `rollback` 在 `applied` 时 `partial=False`。
- 脚本通过、`/statechart` 报 `NoClobberEdit` 破了：模型动作比代码多写了文件，或少写了预检。对照 `UpgradeJournal.tla` 里同名动作与 `upgrade_journal.py` 的函数，在改代码之前先修模型。
- `UserUntouched` 破了：模型把 `user.txt` 写进了 journal。代码里 `writes` 只含计划中的托管路径和 state。
- 不要为了让检查变绿而放宽 `NoClobberEdit`。

## 范围

已验证（有界交错）：单份 journal、一个登记文件 `AGENTS.md`、一个未登记文件 `user.txt`；状态 `none` / `pending` / `applied` / `rolled_back` / `failed_recovered` / `recovery_required`；用户在任意时刻改 `AGENTS.md`。

未覆盖：多份并发 journal 的内容交错（进程锁在模型里是互斥布尔，不是真实 `fcntl`）；Windows `msvcrt` 锁；损坏的 receipt（digest / 路径穿越，见 `tests/test_upgrade.py`）；跨主版本 `--allow-breaking`；符号链接改名。

假设：journal 条目的 `before`/`after` 已经通过 `decode_snapshot`；模型从「文件处于 snapshot」开始一次升级。

## 能失败

`check_restore_safety.py` 先把 `AGENTS.md` 写成升级后的 `after`，再改成手改内容，然后调用 `restore(..., partial=False)`。预检被删掉时，脚本必须失败。`/statechart` 若在 `RollbackApplied` 里去掉 `RestoreAllowed(FALSE)`，`NoClobberEdit` 必须被打破。
