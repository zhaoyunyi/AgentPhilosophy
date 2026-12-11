# 应用同步

应用同步把预览过的托管文件写进目标项目，登记 state，并让 `status` 能读到该项目。

## Sub-features

- `apply-write` 写入 `AGENTS.md` 和 `.agents/agentphilosophy-state.yaml`
- `apply-status` `status --project` 报告已检查该路径
- `apply-idempotent-preview` apply 后再 dry-run 不改 `AGENTS.md` 内容

## How to get to it (user POV)

- 在终端跑 `sync.py push <project> --apply`
- 接着跑 `sync.py status --project <project>`
- README 快速开始里的 `agentphilosophy-sync push /path/to/project --apply`

## Driving it with control-sync

Preconditions:

- 已完成 `init-project` 和一次成功的 `push --dry-run`
- `$PROJECT` 在 apply 前没有 `AGENTS.md`

- **Apply.** 应用同步。Run `CAPTURE_NAME=apply control-sync cli -- push "$PROJECT" --apply`。Exit code `0`，stdout 含 `[info] add: AGENTS.md`。
- **Files landed.** 捕获结果。Run `control-sync capture after-apply`。`after-apply/files.txt` 含 `./AGENTS.md` 和 `./.agents/agentphilosophy-state.yaml`；`after-apply/AGENTS.md` 非空。
- **Status.** 查看项目状态。Run `CAPTURE_NAME=status control-sync cli -- status --project "$PROJECT"`。Exit code `0`，stdout 含 `[info] status checked: ` 且包含项目路径。
- **Dry-run after apply.** 再预览。先复制 `AGENTS.md` 哈希，再 Run `CAPTURE_NAME=dry-run-after-apply control-sync cli -- push "$PROJECT" --dry-run`。Exit code `0`。再 `control-sync capture after-second-dry`，`AGENTS.md.sha256` 与 apply 后相同。
- **Proof.** 保留 apply transcript、`after-apply/AGENTS.md` 和 state 副本。

## Gotchas

- apply 会写很多 skills 和 spec；证明至少确认 `AGENTS.md` 和 state，不要只看退出码
- 第二次 apply 可能把 `add:` 变成 `skip:`；本菜谱用 apply 后再 dry-run 证明内容稳定
- 不要在本仓工作区跑 `--apply`
