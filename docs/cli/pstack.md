## 十三、pstack / poteto-mode skill 家族

pstack 上游仓库：https://github.com/cursor/plugins/tree/main/pstack

当前中央源默认 preset 会包含 `skill-pstack`。该模块锁定 cursor/plugins 提交 `43fc4fd50d73f4f32cca95cf8563a4c7b24b80c9`（插件版本 0.15.50），把 Lauren Tan 的 pstack 技能树生成到 `skills/pstack/` 和 `.agents/skills/pstack/`。家族正文在 `pstack/skills/<name>/`，Codex 可见入口是 `pstack/poteto-mode/SKILL.md`。该入口目录只放 `SKILL.md`：Codex 0.172 会把同级带 `agents/` 的目录当成插件包，从而不列出这份 `SKILL.md`。隐式调用策略写在入口 frontmatter 的 `disable-model-invocation`；嵌套正文仍保留各自的 `agents/openai.yaml`。兄弟技能仍按 `../<name>/SKILL.md` 相对路径加载。模块不复制 `plugin.json`，避免宿主把技能名注册成 `pstack:poteto-mode`。

该模块是 AgentPhilosophy 的项目级快照，不安装 Cursor 插件，也不要求目标仓库接入 Cursor Automations、Bugbot 或 cloud agent。Grok 若已通过插件提供 pstack，项目级副本仍用于 Codex 和其他无插件宿主，并随中央源更新。

默认使用边界：

1. 用户点名 `$poteto-mode`、`$poteto-help`、`$setup-pstack` 或其它 pstack 技能后再加载对应 `SKILL.md`。
2. Codex / Grok / Claude Code 先读项目内 `docs/harness/codex.md`（或上游 `docs/harness/claude-code.md`），再把 Cursor 的 `Task`、`poteto-agent` 映射到当前宿主的子代理。
3. `$tdd` 与 `$teach` 的顶层技能仍是 Matt Pocock 家族；pstack 的同名副本只存在于 `skills/pstack/skills/`，由 `$poteto-mode` 按相对路径读取。
4. 不把 `statechart` 的上游测试语料同步进项目。

已有项目如果是旧版本 `.agentphilosophy.yaml`，模块列表是显式冻结的；升级 CLI 后不会自动向旧配置追加新模块。需要让旧项目拿到该家族时，把模块追加到现有 `modules`：

```yaml
modules:
  - existing-module
  - skill-pstack
```

随后执行标准同步流程：

```bash
agentphilosophy-sync validate
agentphilosophy-sync validate /path/to/project
agentphilosophy-sync push /path/to/project --dry-run
agentphilosophy-sync push /path/to/project --apply
```

已经改用 package resolver 的项目保持 `modules: []`，在 `packages.dependencies` 追加中央包：

```yaml
packages:
  dependencies:
    - id: agentphilosophy/skill-pstack
      range: ^1.0.0
```

随后用当前中央 registry 巡检并显式更新这一包：

```bash
agentphilosophy-sync --registry /path/to/registry outdated /path/to/project
agentphilosophy-sync --registry /path/to/registry resolve update /path/to/project agentphilosophy/skill-pstack --dry-run
agentphilosophy-sync --registry /path/to/registry resolve update /path/to/project agentphilosophy/skill-pstack
```

同步后验证：

```bash
find /path/to/project/.agents/skills/pstack -name SKILL.md -print
find /path/to/project/skills/pstack -name SKILL.md -print
```

package resolver 项目的运行态投影只在 `.agents/skills/pstack/`。在目标仓库打开新的 agent 会话，确认宿主列出 `poteto-mode`，再执行 `使用 $poteto-mode 按该风格完成当前任务。`。文件存在不能代替宿主发现验收。

维护中央源时，先用以下命令检查所有带外部来源的 skill 是否有上游更新：

```bash
uv run python scripts/check-skill-upstreams.py
```

如果出现 `[stale] skill-pstack`，先阅读上游 `pstack/README.md`、`pstack/plugin.json`、`pstack/skills/poteto-mode/SKILL.md` 和本轮相关子 skill，再运行 `uv run python scripts/vendor-pstack.py`，更新 `modules/skill-pstack/module.yaml` 的 `version` / `upstream.revision`、packaged mirror、文档和测试。
