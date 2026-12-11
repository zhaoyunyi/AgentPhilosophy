# 保护未托管文件

当目标路径已有文件且尚未被 state 接管时，apply 必须拒绝覆盖用户内容，并把候选和 diff 写到迁移目录。

## Sub-features

- `protect-dry-run` 预览把已有 `AGENTS.md` 标成 conflict，且不改文件
- `protect-apply` apply 以非零退出，用户文件内容不变
- `protect-candidate` 迁移目录出现 `AGENTS.md` 的候选和 diff

## How to get to it (user POV)

- 在已有手写 `AGENTS.md` 的项目上跑 `push --dry-run` 再 `push --apply`
- 文档安全边界：`push --apply` 不覆盖未托管的既有文件

## Driving it with control-sync

Preconditions:

- 新的隔离 `$PROJECT` 已 `init --preset fullstack`
- 在 apply 之前把用户内容写入 `$PROJECT/AGENTS.md`，正文恰好是 `user owned agents\n`

- **Seed unmanaged file.** 写入用户文件。`printf 'user owned agents\n' > "$PROJECT/AGENTS.md"`。
- **Preview conflict.** 预览。Run `CAPTURE_NAME=unmanaged-dry control-sync cli -- push "$PROJECT" --dry-run`。Exit code `0`，stdout 含 `[info] conflict: AGENTS.md (target exists but is unmanaged)`。`$PROJECT/AGENTS.md` 仍是 `user owned agents`。
- **Apply refused.** 应用。Run `CAPTURE_NAME=unmanaged-apply control-sync cli -- push "$PROJECT" --apply`。Exit code `1`，stdout 含 `[error] conflict: AGENTS.md (target exists but is unmanaged)` 和 `[info] diff: .agents/migration/diffs/AGENTS.md.diff`。
- **User file intact.** 再读用户文件。`$PROJECT/AGENTS.md` 仍恰好是 `user owned agents\n`。存在 `.agents/migration/diffs/AGENTS.md.diff` 和 `.agents/migration/diffs/AGENTS.md.new`。
- **Proof.** 把 `unmanaged-apply.transcript`、用户文件副本、以及两个迁移产物拷进 `$EVIDENCE/protect-unmanaged/`。

## Gotchas

- dry-run 遇到 conflict 仍可能 exit 0；拒绝覆盖的证明在 apply 的非零退出和文件内容
- 候选文件在 `.agents/migration/`，不是覆盖 `$PROJECT/AGENTS.md`
- 不要用 `adopt` 把文件收进 state 后再声称“未托管保护”已验证
