# 中央包注册源

`packages/` 是 AgentPhilosophy 的中央可复用包目录。包由 `modules/` 和 `presets/` 通过 resolver 构建，每个包按 `组织/名称/版本` 放置，并以 `package.yaml` 声明唯一 SemVer、依赖、导出目标和 `schemaVersion`。

```bash
uv run sync.py package-registry build . --output .
uv run sync.py package-registry publish . --output /path/to/published-registry
```

`registry-index.yaml` 记录每个包的规范化目录树摘要和不可变制品路径。相同 `org/name@version` 已存在且摘要不同会被拒绝；错误只能通过撤回标记和新版本修复。`packages/` 中的源包和 `registry-index.yaml` 应随中央源码审查，压缩制品按发布流程输出到轻量制品承载层。
