# 包解析器

包解析器把中央可复用内容与项目本地规则组合成一份可审计的生效视图。它与旧的 `modules`/`push` 流程并行；项目没有声明 `packages` 时，不会自动接管现有 `skills/`、`spec/` 或 `.agents/skills/`。

## 项目真值

项目根目录的 `.agentphilosophy.yaml` 可以增加以下字段：

```yaml
schemaVersion: 1
packages:
  defaultMode: reference
  dependencies:
    - id: org/base-rules
      range: "^2.4.0"
      mode: vendor
  overrides:
    org/optional-child: reference
local:
  - id: local/example/reading
    path: .agent-src/skills/reading
extends:
  - base: org/base-rules
    range: "^2.4.0"
    path: .agent-src/overlays/base-rules
    operations:
      - mode: append
        source: add.md
        target: reading/SKILL.md
```

依赖清单、`.agentphilosophy.lock`、`vendor/`、`.agent-src/` 和叠加层是入库真值。Lockfile 只记录外部中央包的版本、模式、目录树摘要和依赖闭包；本地源码由项目 revision 提供，不把本地文案摘要写入 Lockfile。

包保持小而内聚。Meta-package 只能声明兼容依赖范围；解析后同名包必须收敛到唯一版本，导出的目标路径也不能重名。`vendor` 默认递归包含依赖闭包，但项目可以显式把子包改为 `reference`。

## 派生视图

resolver 会在临时目录生成并原子切换：

- `.agents/skills/`：Agent 运行态技能投影；`reference`、`vendor`、本地源与叠加层均物化为只读常规文件（保留可执行脚本的执行位，不使用文件级软链接），确保 Codex CLI 等宿主可原生发现。
- `.agents/references/`、`.agents/rules/`：中央通用参考规范与根规则片段的只读常规文件投影。
- `.agents/package-cache/`：`reference` 内容寻址缓存，默认忽略入库。
- `.agents/package-index.yaml`：包含 Lockfile、项目 revision、本地源和投影指纹的派生索引，默认忽略入库。
- `AGENTS.md` 和 `CLAUDE.md`：只有配置 `generateGuides: true` 时生成薄入口，并作为项目入口入库。

`vendor/` 是 resolver 管理的只读快照，必须入库。禁止手工编辑 `vendor/` 或 `.agents/skills/`；修改依赖回到清单，修改项目规则回到 `.agent-src/` 或叠加层。

## 命令

```bash
agentphilosophy-sync --registry /path/to/registry resolve /path/to/project
agentphilosophy-sync --registry /path/to/registry resolve /path/to/project --prune-legacy-codex
agentphilosophy-sync --registry /path/to/registry resolve update /path/to/project --dry-run
agentphilosophy-sync --registry /path/to/registry check /path/to/project
agentphilosophy-sync --registry /path/to/registry check /path/to/project --strict
agentphilosophy-sync --registry /path/to/registry outdated /path/to/project
agentphilosophy-sync --registry /path/to/registry check /path/to/project --format json
agentphilosophy-sync --registry /path/to/registry outdated --all --format json
agentphilosophy-sync package-registry publish . --output /path/to/registry
agentphilosophy-sync package-registry promote-local /path/to/project local/project/skill --package-id org/skill --version 1.0.0 --output /path/to/registry
agentphilosophy-sync --source /path/to/AgentPhilosophy --registry /path/to/registry migrate-packages /path/to/project --write-config
agentphilosophy-sync --source /path/to/AgentPhilosophy --registry /path/to/registry migrate-packages --all
agentphilosophy-sync --registry /path/to/registry cloud-load /path/to/project --project-id project-a
```

`resolve` 首次建立 Lockfile；后续只按 Lockfile 物化，不会因为中央有新版本而悄悄升级。`resolve update` 支持显式更新；给出包 ID 时只更新这些包，依赖闭包仍需满足版本范围。`--dry-run` 不写项目文件。`outdated` 只巡检，支持在中央源根目录使用 `outdated --all` 检查 `registry.yaml` 中的项目。

`check` 会校验中央制品和 `vendor`/缓存的规范化目录树摘要、依赖版本、模式、投影和派生索引。摘要统一使用 `sha256:<hex>` 形式，忽略时间戳和 OS 权限元数据。缺失、篡改、投影内含不兼容软链接、权限或冲突都会失败；不会向 Agent 注入部分有效规则集。若项目仍残留旧 `.codex/skills/**/SKILL.md`，普通 `check` 会告警其与 `.agents/skills/` 在 Codex CLI 中重复或遮蔽，`--strict` 会直接拒绝；可使用 `resolve <项目> --prune-legacy-codex`（支持 `--dry-run`）仅清理与历史 state 哈希一致的未手改旧托管文件并保留非托管自定义技能。`--strict` 还拒绝本地 override，并要求干净不可变 revision，供 CI 和云端使用。

`check` 和 `outdated` 支持 `--format json`，返回 `ok`、`errors`、`warnings` 和 `infos` 字段，供多项目工作区或 CI 汇总；它们仍然只巡检，不会自动升级或写入项目。

中央源发布使用 `package-registry publish`。它从 `modules/` 和 `presets/` 生成小而内聚的包、Meta-package、规范化目录树摘要、tar 制品和 `registry-index.yaml`；已存在的同一 `org/name@version` 摘要不同会拒绝覆写。`package-registry build` 只生成目录包，适合本地预览。

模块 `requires` 和 preset 成员的依赖范围统一取主版本下界 `^<major>.0.0`；`0.x.y` 生成 `^0.x.y`（兼容到下一个 minor），不扩大未稳定接口的兼容承诺。同一主版本内的依赖补丁或次版本升级只新增依赖自身包并更新索引，不要求内容未变的依赖方或 preset 升版；跨主版本导致范围变化时，依赖方需要发布新版本，preset 随 `content_version` 升版。

已有 modules 项目先运行 `migrate-packages` 生成 `.agents/migration/proposed.packages.agentphilosophy.yaml`；只有显式传 `--write-config` 才把包依赖写入正式配置。迁移会保留原 `modules`、`spec/`、`release-notes/`，把未被旧 state 管理的项目 Skill 复制到 `.agent-src/skills/`，不删除旧文件。迁移后 `release-notes/README.md` 不再由中央渲染，版本条目改为直接编辑该索引文件维护。

`batch-resolve --all` 根据中央源根目录的本机 `registry.yaml` 对多个项目执行显式升级；每个项目各自原子提交，失败项目不会留下半次写入。`cloud-load` 是云端只读加载器的本地合同验证入口：要求干净不可变 revision，按现有 Lockfile 冻结重建缺失索引，检查包权限和摘要；任一错误都不返回部分规则集。

第一阶段的中央信任根是 HTTPS 加受控发布权限。已发布的 `org/name@version` 不可覆写；签名或证明字段可在后续版本中增加，不改变包 ID、版本和摘要语义。

云端权限保持三档：`public`、`organization` 和 `project`。目录索引可以公开包名、版本和摘要；实际内容加载仍按组织或项目身份检查。`local` 包不进入中央目录，只有项目 revision 能加载它们。
