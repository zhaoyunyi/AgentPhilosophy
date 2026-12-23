# agentphilosophy-sync 验证地图

先读本索引，再按功能文件驱动。

## 基线前置

- `control-sync launch` 得到空的 `$PROJECT` 和 `$EVIDENCE`
- `control-sync doctor` 打印 `doctor: ok`
- 只驱动本次 launch 创建的 `$PROJECT`

## 驱动约定

- 每条菜谱从空项目开始，除非它自己写了前置
- 命令按字面执行。preset 名称和 flag 不要改写
- 通过 `control-sync cli -- <子命令...>` 跑 CLI
- 突变后用 `control-sync capture <name>` 留下文件清单或内容哈希
- 清理临时项目时保留证据
- 不要把另一条路径的成功当成这条入口已验证

## Features

- [初始化项目配置](./init-project.md) `init --preset` 只写正式配置
- [预览同步](./preview-push.md) `push --dry-run` 列出计划且不写托管文件
- [应用同步](./apply-push.md) `push --apply` 写入托管文件和 state，`status` 可读
- [保护未托管文件](./protect-unmanaged.md) 已有未托管目标时 apply 拒绝覆盖并写下候选
- [迁移不覆盖正式配置](./migrate-write-config.md) `migrate` 只写迁移目录。已有配置时 `--write-config` 拒绝
