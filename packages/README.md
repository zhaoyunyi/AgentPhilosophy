# 中央包注册源

`packages/` 是 AgentPhilosophy 的中央可复用包目录。包由 `modules/` 和 `presets/` 通过 resolver 构建，每个包按 `组织/名称/版本` 放置，并以 `package.yaml` 声明唯一 SemVer、依赖、导出目标和 `schemaVersion`。

```bash
uv run sync.py package-registry build . --output .
uv run sync.py package-registry publish . --output /path/to/published-registry
```

模块的 `requires` 和 preset 成员统一生成 `^<major>.0.0` 依赖范围；`0.x.y` 生成 `^0.x.y`（兼容到下一个 minor）。例如 `doc-templates` 从 1.3.0 升到 1.3.1 或 1.4.0，重建只新增该版本并更新索引，不需要给内容未变的依赖方或 preset 升版。跨主版本时，范围改变的依赖方需要新版本，受影响的 preset 随 `content_version` 升版。

`registry-index.yaml` 记录每个包的规范化目录树摘要和不可变制品路径。相同 `org/name@version` 已存在且摘要不同会被拒绝；错误只能通过撤回标记和新版本修复。`packages/` 中的源包和 `registry-index.yaml` 应随中央源码审查，压缩制品按发布流程输出到轻量制品承载层。
