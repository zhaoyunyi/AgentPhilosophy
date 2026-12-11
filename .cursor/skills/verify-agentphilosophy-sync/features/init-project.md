# 初始化项目配置

初始化让用户用一个 preset 在空项目根目录生成正式 `.agentphilosophy.yaml`，并且此时还不写出托管规则、spec 或 skills。

## Sub-features

- `init-preset` 用 `--preset fullstack` 写入正式配置
- `init-only-config` 在 apply 之前项目里只有这一份配置文件
- `init-validate` 对新配置跑 `validate` 得到 `[ok] no issues found`

## How to get to it (user POV)

- 在终端对空项目跑 `sync.py init <project> --preset fullstack`
- README 快速开始里的 `agentphilosophy-sync init /path/to/project --preset fullstack`

## Driving it with control-sync

Preconditions:

- 本次 `launch` 的 `$PROJECT` 是空目录
- `control-sync doctor` 打印 `doctor: ok`

- **Create config.** 初始化 fullstack 项目。Run `CAPTURE_NAME=init control-sync cli -- init "$PROJECT" --preset fullstack`。Exit code `0`，stdout 含 `[info] created ` 且以 `/.agentphilosophy.yaml` 结尾。
- **Config only.** 列出项目文件。Run `control-sync capture init`。`$EVIDENCE/init/files.txt` 只有 `./.agentphilosophy.yaml`，没有 `AGENTS.md`、`CLAUDE.md` 或 `skills/`。
- **Validate.** 校验目标项目。Run `CAPTURE_NAME=init-validate control-sync cli -- validate "$PROJECT"`。Exit code `0`，stdout 恰好是 `[ok] no issues found`。
- **Proof.** 保留配置副本。`$EVIDENCE/init/agentphilosophy.yaml` 含 `preset` 或模块列表，且 `$PROJECT` 仍没有 `AGENTS.md`。

## Gotchas

- `init --interactive` 会提示输入，本菜谱不用它
- `init` 成功不等于已经同步。托管文件要等 `push --apply`
- 对已有 `.agentphilosophy.yaml` 再 `init` 会失败；本菜谱从空目录开始
