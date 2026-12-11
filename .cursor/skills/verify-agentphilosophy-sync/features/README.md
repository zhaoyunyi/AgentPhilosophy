# agentphilosophy-sync 验证地图

本目录是 AgentPhilosophy 同步 CLI 用户可见行为的维护源。先读索引，再按功能文件当菜谱驱动。

## 基线前置

- 用 `control-sync launch` 得到空的 `$PROJECT` 和 `$EVIDENCE`
- `control-sync doctor` 必须打印 `doctor: ok`
- 中央源是当前 AgentPhilosophy 仓库；`control-sync doctor` 核对本仓 `__version__`
- 只驱动本次 launch 创建的 `$PROJECT`
- 不要把本仓或 `registry.yaml` 里的真实项目当作验证目标

## 驱动约定

- 每条菜谱从基线空项目开始，除非它自己写了前置
- 命令按字面执行，preset 名称和 flag 不要改写
- 通过 `control-sync cli -- <子命令...>` 跑 CLI
- 突变后用 `control-sync capture <name>` 留下只读第二视角
- 清理临时项目时保留证据

## 证明与跳过

- 同时捕获命令 transcript 和磁盘结果，不要只留最后一屏
- CLI 证明包含命令、stdout、stderr、退出码
- 写文件的证明包含第二份文件清单或内容哈希
- 每份证据记录功能 ID 和入口
- 入口达不到时报告尝试过的命令和未满足的前置
- 不要把另一条路径的成功当成这条入口已验证

## 功能入口合同

每个功能文件以 H1 标题和一段用户可见行为开头，然后按顺序使用四个 H2：`Sub-features`、`How to get to it (user POV)`、`Driving it with control-sync`、`Gotchas`。

## Features

- [初始化项目配置](./init-project.md) 覆盖 `init --preset` 只写正式配置、不渲染托管输出
- [预览同步](./preview-push.md) 覆盖 `push --dry-run` 列出计划且不写托管文件
- [应用同步](./apply-push.md) 覆盖 `push --apply` 写入托管文件、state，以及 `status`
- [保护未托管文件](./protect-unmanaged.md) 覆盖已有未托管目标时 apply 拒绝覆盖并写下候选
- [迁移不覆盖正式配置](./migrate-write-config.md) 覆盖 `migrate` 只写迁移目录，以及已有配置时 `--write-config` 拒绝
