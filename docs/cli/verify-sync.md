## 验证 agentphilosophy-sync

`skill-verify-agentphilosophy-sync` 不进入默认 preset。它把隔离临时项目上的同步 CLI 验证 skill 同步到：

```text
skills/verify-agentphilosophy-sync/
.agents/skills/verify-agentphilosophy-sync/
```

只在含 `sync.py` 的 AgentPhilosophy 中央源仓库驱动。安装到业务仓库不会让 `control-sync doctor` 通过。

已有项目的 `modules` 是显式冻结的。需要该能力时追加模块并执行标准同步流程：

```yaml
modules:
  - existing-module
  - skill-verify-agentphilosophy-sync
```

```bash
agentphilosophy-sync validate
agentphilosophy-sync validate /path/to/project
agentphilosophy-sync push /path/to/project --dry-run
agentphilosophy-sync push /path/to/project --apply
find -L /path/to/project/{skills,.agents/skills}/verify-agentphilosophy-sync -type f -print
```

已经改用 package resolver 的项目保持 `modules: []`，在 `packages.dependencies` 追加：

```yaml
packages:
  dependencies:
    - id: agentphilosophy/skill-verify-agentphilosophy-sync
      range: ^1.0.0
```

```bash
agentphilosophy-sync --registry /path/to/registry outdated /path/to/project
agentphilosophy-sync --registry /path/to/registry resolve update /path/to/project agentphilosophy/skill-verify-agentphilosophy-sync --dry-run
agentphilosophy-sync --registry /path/to/registry resolve update /path/to/project agentphilosophy/skill-verify-agentphilosophy-sync
```

调用示例：

```text
使用 $verify-agentphilosophy-sync 在隔离临时项目证明当前同步 CLI 的用户路径。
```

验证目标是独立 `$PROJECT`。证据留在 skill 目录的 `artifacts/`。清理临时目录时不得删除证据。
