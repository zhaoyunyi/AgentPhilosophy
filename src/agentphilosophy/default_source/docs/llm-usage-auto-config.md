# AgentPhilosophy 自动配置安装说明（给 LLM）

本文用于“LLM 根据项目具体情况自动选择配置并安装”的场景。只有当用户明确授权你自动判断接入方案时，才使用本模式。

## 一、适用边界

使用本模式时，LLM 负责读取目标项目事实、选择最低有效配置、写入 `.agentphilosophy.yaml`，并执行同步验证。用户不需要逐项选择配置，除非遇到高风险或信息不足的断点条件。

如果用户希望自己选择 preset、模块、路径或可选能力，改用：

```bash
uv run sync.py llm-usage --mode user-breakpoints
```

## 二、执行入口

源码仓库入口：

```bash
uv run sync.py llm-usage --mode auto-config
```

安装版 CLI 入口：

```bash
agentphilosophy-sync llm-usage --mode auto-config
```

完整技能用途、安装模块、调用示例与前提见 [全部技能指南](cli/skills.md)。安装版默认源可运行 `agentphilosophy-sync llm-usage`。若原调用使用 `uv run`、跨目录环境或 `--source`，必须沿用原前缀、工作目录和 `--source`，仅移除 `--mode`/`--format`，才能取得同一内容源；不要跳回旧安装包。本页只描述选择流程，不代表未单列的技能不可用。

## 三、自动判断流程

1. 读取目标项目根目录的 `AGENTS.md`、`CLAUDE.md`、README、`.agentphilosophy.yaml`、`package.json`、workspace 配置、Docker Compose、测试脚本、`spec/`、`docs/`、`skills/`、`.agents/skills/`、`.claude/skills/`。
2. 如果目标项目已经有正式 `.agentphilosophy.yaml`，先加载现有配置，只做增量调整，不重建配置。
3. 如果没有正式 `.agentphilosophy.yaml`，但存在历史 Agent 文档、spec 或 skills，优先执行迁移流程。
4. 如果是全新项目，按项目事实选择 preset 后执行 `init`。
5. 从完整指南核对技能名对应的模块、默认安装范围、依赖/冲突和调用策略；仅将所需模块增量加入已有 modules。
6. 修改配置后必须执行 `validate`、目标项目 `validate`、`push --dry-run`，确认没有 `[error]` 后再 `push --apply`。
7. 最后执行 `status --project`，核对双目标支持文件与 metadata，在宿主技能列表确认发现结果。仅在用户同时要求实际使用时执行匹配示例；否则执行效果标为未验证，不能为验证安装而自动开始开发、调度或外部写入。分别汇报文件同步、宿主发现、实际执行和剩余 warning。

## 四、preset 自动选择规则

| 项目事实 | 自动选择 |
| --- | --- |
| 有前后端、API、worker、部署或 OpenSpec 交付链 | `fullstack` |
| 以 Web UI 为主，后端或部署不是当前仓主要边界 | `frontend` |
| iOS、Android、SDK、多子工程或移动端集成仓 | `mobile-sdk` |
| 编排器、任务调度、多 agent workflow 或 provider harness | `orchestrator` |
| 信息不足，无法判断主要边界 | 停止自动写入，返回用户断点 |

## 五、可选模块自动选择规则

LLM 只能选择对当前项目有直接价值的模块，不要为了“更完整”而扩大配置。

| 项目事实 | 自动动作 |
| --- | --- |
| 需要 OpenSpec、proposal、tasks 或 spec-first 交付 | 保留或加入 `openspec-skills` |
| Git 仓库尚未使用 jj，且项目规则要求 jj | 先确认 `jj` 可用，再初始化 colocated jj |
| 目标项目需要 Codex 原生 skill discovery | 保持 `skill_targets.codex_project: .agents/skills` |
| 新项目使用默认 preset | 保留 `release-conventions`，生成发布说明索引、SemVer 口径和发布回执规则 |
| 旧项目需要长期维护正式版本与发布说明 | 追加 `release-conventions`，再同步刷新 `AGENTS.md` 和 `release-notes/README.md` |
| 新项目使用默认 preset | 默认不追加 `superpowers-system`；需要 Superpowers 时由项目显式选择 |
| 项目明确需要统一 Superpowers 固定路径、版本和排障规则 | 追加 `superpowers-system`，再同步刷新 `AGENTS.md` |
| 新项目使用默认 preset | 默认不追加 `skill-ponytail`；需要 Ponytail 时由项目显式选择 |
| 旧项目需要长期复用“能不写就不写、复用优先、避免过度工程”的编码判断 | 追加 `skill-ponytail`，再同步生成 repo skills 和 Codex 项目级 skill |
| 旧项目只是做一次明确的窄范围改动，且用户要求不增加新 skill | 不主动追加 `skill-ponytail` |
| 新项目使用默认 preset，且没有明确要求极简配置 | 保留 `skill-reverse-skill`，同步生成 reverse-skill 授权逆向路由项目级 skill |
| 旧项目需要长期复用授权逆向、安全研究、CTF、APK/JS/二进制/固件分析路由 | 追加 `skill-reverse-skill`，再同步生成 repo skills 和 Codex 项目级 skill |
| 项目没有逆向、安全研究、CTF 或自有资产分析需求，且用户要求极简配置 | 不主动追加 `skill-reverse-skill` |
| 新项目使用默认 preset，且没有明确要求极简配置 | 保留 `skill-improve-codebase-architecture`，同步生成架构评审项目级 skill |
| 旧项目需要长期复用架构评审、重构候选或可测试性改造流程 | 追加 `skill-improve-codebase-architecture`，再同步生成 repo skills 和 Codex 项目级 skill |
| 旧项目只是执行已经明确的局部改动，不需要沉淀架构评审流程 | 不主动追加 `skill-improve-codebase-architecture` |
| 旧项目只需要快速复用 `/code-review`，不需要整条产品工程主线 | 如果未启用 `skill-mattpocock-engineering`，追加 `skill-code-review`，再同步生成 repo skills 和 Codex 项目级 skill |
| 项目已经启用 `skill-mattpocock-engineering` | 不再追加 `skill-code-review`，避免两个模块写入同一个 `code-review` skill 路径 |

### 巡检、目标重述、界面与 Grok

| 项目事实 | 自动动作 |
| --- | --- |
| 新项目使用默认 preset，或旧项目要检查复用、一致性、迁移残留 | 保留或追加 `skill-loop-check`；用户另有巡检请求时才调用 `$loop-check` 建立计划，安装本身不执行巡检或创建定时任务 |
| orchestrator 新项目，或其他类型要复用目标核对能力 | orchestrator 默认保留 `skill-restate-goal`；其他类型按需追加；用户请求核对目标时调用 `$restate-goal` |
| 有真实 Web 页面并需要持续界面审查/优化 | frontend/fullstack 按需追加可选 `skill-ui-ux-loop`；用户请求界面审查时再准备页面/截图并调用 |
| 新项目默认配置，或旧项目明确使用 Grok headless 编排 | 保留或追加 `skill-orchestrate-grok-cli`；实际编排仅在用户另有执行请求并确认 Grok CLI/登录后开始，安装不执行模型 |

### code-review-graph

| 事实 | 动作 |
| --- | --- |
| 新项目使用默认 preset | 保留 `skill-code-review-graph`；AgentPhilosophy 安装包已经固定依赖并重新导出 `code-review-graph` CLI |
| 旧项目需要长期使用结构图谱辅助审查、调试、影响分析或架构探索 | 追加 `skill-code-review-graph`，同步项目级 skill；Codex MCP 安装仍需单独预览并执行上游 CLI |
| 只想一次性试用 CLI，或不允许修改用户级 Codex 配置 | 不改 `.agentphilosophy.yaml`；直接运行 `code-review-graph build/status`，安装前只执行 `install --dry-run` |
| 新项目使用默认 preset，且没有明确要求极简配置 | 保留 `skill-mattpocock-engineering` 与 `skill-improve-codebase-architecture`，同步生成 Matt Pocock 27 个活跃 skills、支持文件和双目标目录 |
| 旧项目需要完整复用路由、设置、澄清、规划、调研、原型、诊断、实现、review、交接与架构流程 | 确认同时包含 `skill-mattpocock-engineering` 与 `skill-improve-codebase-architecture`，再同步 repo skills 和 Codex 项目级 skills |
| 旧项目只是一次性明确局部改动，且用户要求极简配置 | 不主动追加 `skill-mattpocock-engineering` |
| 新项目使用默认 preset，且没有明确要求极简配置 | 保留 `skill-portless-local-dev`，同步生成 Portless 本地开发入口判断 skill |
| 只有一次性本地浏览器验收或临时端口冲突 | 不修改 `.agentphilosophy.yaml`，只记录一次性 Portless 使用 |
| 团队需要长期复用 Portless 规则 | 追加 `skill-portless-local-dev`，再同步生成项目级 skill |
| 没有本地 Web/API/移动调试服务 | 不安装 Portless 运行时或改造服务；默认已同步的判断 skill 可保留 |
| 新项目使用默认 preset，且没有明确要求极简配置 | 保留 `skill-pstack`，同步生成 poteto-mode 家族到 `skills/pstack/` 与 `.agents/skills/pstack/` |
| 旧项目需要在 Codex 或其他无 Cursor 插件的宿主里长期复用 `$poteto-mode` | 追加 `skill-pstack`，再同步 repo skills 和 Codex 项目级 skill |
| 旧项目只在已安装 pstack 插件的 Cursor/Grok 里偶尔使用，且用户要求极简配置 | 不主动追加 `skill-pstack` |
| 新项目使用默认 preset，且没有明确要求极简配置 | 保留 `skill-optimize-build-pipeline`，同步生成构建流水线调优 skill |
| 旧项目有 CI/CD、镜像构建、self-hosted runner、缓存、CPU 或 registry 时延优化需求 | 追加 `skill-optimize-build-pipeline`，再同步 repo/Codex 项目级 skill |
| 旧项目没有构建流水线，或用户只要求一次性读取日志且不希望新增模块 | 不主动追加 `skill-optimize-build-pipeline` |
| 目标项目要维护或扩展 `aphilosophy` 决策框架 | 追加 `aphilosophy` 和 `skill-philosophy-extraction`，再同步生成哲学脱水项目级 skill |
| 目标项目只是使用已有 `aphilosophy` 文档做决策参考 | 不加入 `skill-philosophy-extraction` |
| 当前仓库是含 `sync.py` 的 AgentPhilosophy 中央源 | 追加 `skill-verify-agentphilosophy-sync`，再同步隔离验证 skill；安装本身不驱动 CLI |
| 普通业务仓库只使用已安装同步器，不维护中央源 | 不追加 `skill-verify-agentphilosophy-sync` |

## 六、必须返回用户断点的情况

先用文件、日志和已有授权处理可自行解决的问题；以下条件仍未解决且需要用户决策时，停止对应写入并返回清晰断点，不重复询问已覆盖本次动作的授权：

- 需要覆盖或接管已有非托管文件。
- `push --dry-run` 出现 `[error]`。
- warning 影响最终配置边界，例如 module 与 `project_type` 不匹配。
- 项目事实不足以选择 preset。
- 需要启用公网暴露、Tailscale Funnel、修改 `/etc/hosts`、安装 OS service 或触发提权。
- 用户要求保留人工选择权。

断点问题格式参考：

```markdown
## 配置断点：需要确认 preset

我看到这个仓库同时包含 Web UI 和 worker，但没有明确 API 或部署入口。这个选择会决定默认模块和后续托管输出。

推荐选择：`frontend`，因为当前可确认的主体是 Web UI。

可选项：
1. `frontend`：适合前端主导项目，默认输出较轻。
2. `fullstack`：适合后续要纳入 API、worker、部署和 OpenSpec 的项目。
3. 暂不写入配置：我只生成迁移报告，不创建正式 `.agentphilosophy.yaml`。

请回复选项编号或名称，并补充你希望保留的特殊目录或测试命令。
```

## 七、自动模式完成汇报

完成后用中文汇报：

- 选择了哪个 preset，以及依据。
- 新增或保留了哪些 modules，以及依据。
- 是否修改了 `paths`、`skill_targets` 或 `vars.test_command`。
- 执行过哪些验证命令。
- 是否仍有 warning、候选 diff 或需要用户处理的断点。
