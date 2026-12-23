# 迁移不覆盖正式配置

迁移盘点把报告和候选写进 `.agents/migration/`。`--write-config` 只在项目还没有正式 `.agentphilosophy.yaml` 时写入。已有正式配置时必须拒绝覆盖。

## Sub-features

- `migrate-report` 普通 `migrate` 写迁移目录，不创建正式配置
- `migrate-write-config-refuse` 已有正式配置时 `--write-config` 非零退出并保留原配置

## How to get to it (user POV)

- `agentphilosophy-sync migrate /path/to/project`
- `agentphilosophy-sync migrate /path/to/project --write-config`

## Driving it with control-sync

Preconditions:

- 新的隔离 `$PROJECT` 含一份手写 `AGENTS.md`，正文为 `# leftover`，还没有 `.agentphilosophy.yaml`

- **Report only.** `CAPTURE_NAME=migrate control-sync cli -- migrate "$PROJECT"`。退出码 `0`，stdout 含 `[info] wrote migration report to ` 且路径以 `/.agents/migration` 结尾。项目根仍没有 `.agentphilosophy.yaml`。
- **Create official config.** `CAPTURE_NAME=migrate-init control-sync cli -- init "$PROJECT" --preset fullstack`。退出码 `0`。保存该 yaml 的 sha256。
- **Refuse overwrite.** `CAPTURE_NAME=migrate-write-config control-sync cli -- migrate "$PROJECT" --write-config`。退出码 `1`，stdout 含 `[error] project config already exists: ` 且包含 `.agentphilosophy.yaml`。配置文件哈希与 init 后相同。
- **Proof.** 保留两次 migrate 的 transcript 和配置哈希。

## Gotchas

- 不要把 `.agents/migration/proposed.agentphilosophy.yaml` 当成正式配置。`push` 只读项目根 `.agentphilosophy.yaml`
- `migrate --write-config` 不接管文件、不写托管输出
- 本菜谱在已有正式配置的路径上证明拒绝。空项目上的成功写入是另一条入口，未覆盖时按跳过报告
