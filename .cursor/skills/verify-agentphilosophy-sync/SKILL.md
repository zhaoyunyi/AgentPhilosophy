---
name: verify-agentphilosophy-sync
description: 用隔离临时项目驱动 AgentPhilosophy 同步 CLI（agentphilosophy-sync / sync.py），按用户路径证明 init、预览、apply 与未托管保护。改 CLI 行为、托管输出或安全边界时使用。
---

# 验证 agentphilosophy-sync

用户触摸的是终端里的 `agentphilosophy-sync`（本仓开发入口是 `uv run --locked python sync.py`）。没有长期驻留的服务。每次验证在独立临时项目里跑完整命令，不要驱动本仓或用户已有项目。

## Launch

从本 skill 目录启动一次隔离运行：

```bash
eval "$(.cursor/skills/verify-agentphilosophy-sync/control-sync launch)"
.cursor/skills/verify-agentphilosophy-sync/control-sync doctor
```

`launch` 创建空目录 `$PROJECT`（`/tmp/agentphilosophy-verify-<id>/project`）和证据目录 `$EVIDENCE`（本 skill 下 `artifacts/<id>/`）。Ready 的条件：`doctor` 打印 `doctor: ok`，且 `$PROJECT` 里还没有托管输出（最多只有随后 `init` 写入的 `.agentphilosophy.yaml`）。

没有需要保持存活的进程。每次 `cli` 都是一次短命令。

## Doctor

只读检查，任何异常时先跑：

```bash
.cursor/skills/verify-agentphilosophy-sync/control-sync doctor
```

通过条件：Python 3.12+、`sync.py --version` 的版本号与本仓 `agentphilosophy.__version__` 相同、对中央源 `validate` 输出恰好是 `[ok] no issues found`、`$PROJECT` 落在 `/tmp/agentphilosophy-verify-*/project`。

不要验证本仓工作区本身，也不要复用用户的 `registry.yaml` 项目。

## Drive

包装器把参数交给本仓 `sync.py --source <repo>`，并把 stdout/stderr/exit 写进 `$EVIDENCE`：

```bash
.cursor/skills/verify-agentphilosophy-sync/control-sync cli -- init "$PROJECT" --preset fullstack
.cursor/skills/verify-agentphilosophy-sync/control-sync cli -- push "$PROJECT" --dry-run
.cursor/skills/verify-agentphilosophy-sync/control-sync cli -- push "$PROJECT" --apply
.cursor/skills/verify-agentphilosophy-sync/control-sync cli -- status --project "$PROJECT"
.cursor/skills/verify-agentphilosophy-sync/control-sync cli -- migrate "$PROJECT"
.cursor/skills/verify-agentphilosophy-sync/control-sync cli -- validate "$PROJECT"
```

稳定句柄是子命令、`--preset`、`--dry-run`、`--apply`、`--write-config` 和输出里的 `[ok]` / `[info]` / `[error]` 前缀。按 `features/` 里的菜谱配对动作与可观察结果。

默认 preset 用 README 的 `fullstack`。`init --interactive` 要终端输入，本 skill 不驱动。

## Evidence

证据目录是 `$EVIDENCE`（`artifacts/<run-id>/`）。清理临时项目后必须仍在。

- 每条命令：`.transcript`、`.stdout`、`.stderr`、`.exit`
- 每次状态快照：`control-sync capture <name>` 得到文件清单、`AGENTS.md` 副本与 sha256、配置和 state
- 证明标准：走真实用户命令；同时留下动作（transcript）和结果状态（文件清单 / 内容 / 退出码）；副作用以磁盘文件为准。`--dry-run` 的名字不够，必须核对 `$PROJECT` 文件集合没有增加托管输出

## Cleanup

```bash
.cursor/skills/verify-agentphilosophy-sync/control-sync cleanup
```

只删除本次 `$VERIFY_ROOT`。不按进程名杀进程。不删除 `$EVIDENCE`。

## Helpers

`control-sync` 可执行。调用方式见 Launch / Doctor / Drive / Cleanup。需要给某次 `cli` 固定证据名时设置 `CAPTURE_NAME=init`。

功能地图在 `features/`。一次证明至少覆盖地图中的一条完整入口，不要用内部 Python API 代替 CLI。
