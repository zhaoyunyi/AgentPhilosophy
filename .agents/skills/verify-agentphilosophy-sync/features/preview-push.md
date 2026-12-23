# 预览同步

预览让用户在写入目标项目之前看到将要新增的托管文件，磁盘上的项目文件保持预览前的集合。

## Sub-features

- `preview-plan` 打印 `add:` 计划，至少包含 `AGENTS.md`
- `preview-no-write` 预览后不出现托管输出或 state
- `preview-repeat` 再跑一次 dry-run，文件集合仍不变

## How to get to it (user POV)

- `agentphilosophy-sync push /path/to/project --dry-run`

## Driving it with control-sync

Preconditions:

- 已完成 `init-project`。`$PROJECT` 只有 `.agentphilosophy.yaml`
- `control-sync doctor` 打印 `doctor: ok`

- **Capture before.** `control-sync capture before-dry-run`。
- **Preview.** `CAPTURE_NAME=dry-run control-sync cli -- push "$PROJECT" --dry-run`。退出码 `0`，stdout 含 `[info] add: AGENTS.md`。
- **No writes.** `control-sync capture after-dry-run`。`after-dry-run/files.txt` 与 `before-dry-run/files.txt` 相同，仍没有 `AGENTS.md` 或 `.agents/agentphilosophy-state.yaml`。
- **Repeat.** `CAPTURE_NAME=dry-run-2 control-sync cli -- push "$PROJECT" --dry-run`。退出码 `0`，`$PROJECT` 文件集合仍不变。
- **Proof.** 两次 capture 的 `files.txt` 和 `dry-run.transcript` 留在 `$EVIDENCE`。transcript 含计划，文件清单证明没有落地。

## Gotchas

- 不要把 dry-run 的 stdout 当成已经写入。证明看 `$PROJECT` 文件集合
- dry-run 在有冲突时仍可能 exit 0 并打印 `[info] conflict:`。本菜谱的空项目不应出现 conflict
- `--dry-run` 不能和 `--apply` 或 `--prune-managed` 一起用
