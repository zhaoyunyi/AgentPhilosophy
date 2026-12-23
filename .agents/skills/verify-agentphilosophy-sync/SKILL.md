---
name: verify-agentphilosophy-sync
description: 用隔离临时项目驱动 AgentPhilosophy 同步 CLI（agentphilosophy-sync / sync.py），按用户路径证明 init、预览、apply 与未托管保护。改 CLI 行为、托管输出或安全边界时使用。
---

# 验证 agentphilosophy-sync

只在含 `sync.py` 与 `catalog.yaml` 的 AgentPhilosophy 中央源仓库驱动。对 `/tmp/agentphilosophy-verify-*` 下的空项目跑完整用户命令。不要驱动本仓工作区、用户已有项目，或 `registry.yaml` 里的真实项目。

用户入口是 `agentphilosophy-sync`。中央源开发入口是 `uv run --locked python sync.py`。本 skill 覆盖 README 快速开始的 modules 同步路径。

## Launch

从仓库根目录启动：

```bash
eval "$(.agents/skills/verify-agentphilosophy-sync/control-sync launch)"
.agents/skills/verify-agentphilosophy-sync/control-sync doctor
```

`skills/verify-agentphilosophy-sync/control-sync` 是同一脚本。它从自身目录向上查找含 `sync.py` 的仓库根。

`launch` 创建空项目 `$PROJECT`，路径为 `/tmp/agentphilosophy-verify-<id>/project`。证据目录 `$EVIDENCE` 在本 skill 的 `artifacts/<id>/`。Ready 的条件是 `doctor` 打印 `doctor: ok`，且 `$PROJECT` 里还没有托管输出。随后 `init` 可以写入 `.agentphilosophy.yaml`。

并排的两次验证必须用各自的 `/tmp/agentphilosophy-verify-<id>` 和 `artifacts/<id>/`。

## Doctor

```bash
.agents/skills/verify-agentphilosophy-sync/control-sync doctor
```

通过条件：

- `uv` 可用
- Python 3.12+
- `sync.py --version` 与本仓 `agentphilosophy.__version__` 相同
- 中央源 `validate` 恰好是 `[ok] no issues found`
- `$PROJECT` 落在 `/tmp/agentphilosophy-verify-*/project`

## Drive

`control-sync cli` 把参数交给本仓 `sync.py --source <repo>`，并把 stdout、stderr、exit 写进 `$EVIDENCE`：

```bash
.agents/skills/verify-agentphilosophy-sync/control-sync cli -- init "$PROJECT" --preset fullstack
.agents/skills/verify-agentphilosophy-sync/control-sync cli -- push "$PROJECT" --dry-run
.agents/skills/verify-agentphilosophy-sync/control-sync cli -- push "$PROJECT" --apply
.agents/skills/verify-agentphilosophy-sync/control-sync cli -- status --project "$PROJECT"
.agents/skills/verify-agentphilosophy-sync/control-sync cli -- migrate "$PROJECT"
.agents/skills/verify-agentphilosophy-sync/control-sync cli -- validate "$PROJECT"
```

稳定句柄是子命令、`--preset`、`--dry-run`、`--apply`、`--write-config`，以及 `[ok]` / `[info]` / `[error]` 前缀。按 `features/` 菜谱配对动作与磁盘结果。默认 preset 是 `fullstack`。本 skill 不驱动 `init --interactive`。

## Evidence

`$EVIDENCE` 在 skill 目录 `artifacts/<run-id>/`。清理临时项目后必须仍在。

- 每条命令留下 `.transcript`、`.stdout`、`.stderr`、`.exit`
- `control-sync capture <name>` 留下文件清单、`AGENTS.md` 副本与 sha256、配置和 state
- 走真实用户命令。不要用内部 Python API 或测试夹具源代替中央仓。`--dry-run` 必须核对 `$PROJECT` 没有新增托管输出

## Cleanup

```bash
.agents/skills/verify-agentphilosophy-sync/control-sync cleanup
```

只删除本次 `$VERIFY_ROOT`。不按进程名杀进程。不删除 `$EVIDENCE`。失败的迭代也先 cleanup，再 launch。

## Helpers

给某次 `cli` 固定证据名时设置 `CAPTURE_NAME=init`。一次证明至少覆盖 `features/` 中一条完整入口。
