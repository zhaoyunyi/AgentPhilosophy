# 应用同步

应用同步把预览过的托管文件写进目标项目，登记 state，并让 `status` 能读到该项目。

## Sub-features

- `apply-write` 写入 `AGENTS.md` 和 `.agents/agentphilosophy-state.yaml`
- `apply-status` `status --project` 报告已检查该路径
- `apply-idempotent-preview` apply 后再 dry-run 不改 `AGENTS.md` 内容

## How to get to it (user POV)

- `agentphilosophy-sync push /path/to/project --apply`
- `agentphilosophy-sync status --project /path/to/project`

## Driving it with control-sync

Preconditions:

- 已完成 `init-project` 和一次成功的 `push --dry-run`
- `$PROJECT` 在 apply 前没有 `AGENTS.md`

- **Apply.** `CAPTURE_NAME=apply control-sync cli -- push "$PROJECT" --apply`。退出码 `0`，stdout 含 `[info] add: AGENTS.md`。
- **Files landed.** `control-sync capture after-apply`。`after-apply/files.txt` 含 `./AGENTS.md` 和 `./.agents/agentphilosophy-state.yaml`。`after-apply/AGENTS.md` 非空。
- **Status.** `CAPTURE_NAME=status control-sync cli -- status --project "$PROJECT"`。退出码 `0`，stdout 含 `[info] status checked: ` 且包含项目路径。
- **Dry-run after apply.** 先复制 `AGENTS.md` 哈希，再 `CAPTURE_NAME=dry-run-after-apply control-sync cli -- push "$PROJECT" --dry-run`。退出码 `0`。再 `control-sync capture after-second-dry`，`AGENTS.md.sha256` 与 apply 后相同。
- **Proof.** 保留 apply transcript、`after-apply/AGENTS.md` 和 state 副本。

## Gotchas

- apply 会写很多 skills 和 spec。证明至少确认 `AGENTS.md` 和 state，不要只看退出码
- 第二次 apply 可能把 `add:` 变成 `skip:`。本菜谱用 apply 后再 dry-run 证明内容稳定
- 不要在本仓工作区跑 `--apply`
