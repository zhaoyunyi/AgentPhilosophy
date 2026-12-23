---
name: ponytail
description: 为 AgentPhilosophy central package 使用 DietrichGebert/ponytail 的最小完整变更流程；适用于新增功能、修 bug、重构、review、选依赖或用户明确要求 Ponytail、lazy mode、YAGNI、最简单方案时。
argument-hint: "[lite|full|ultra|off]"
license: MIT
---

# Ponytail

来源：https://github.com/DietrichGebert/ponytail

本 skill 是 AgentPhilosophy 对 Ponytail `5.4.0` 的项目级封装：先确认用户真正要达成的结果并追踪真实调用链，再用能完整解决问题的最小变更收口。它不会替代项目自己的 `AGENTS.md`、BDD/TDD、架构、文案、安全或验证规则。本模块只锁定主 skill，不封装上游新增的 sibling commands。

## 会话状态与模式

本 skill 在当前会话内持续有效，直到用户说“停止 Ponytail”“stop ponytail”或“normal mode”。参数为 `lite|full|ultra|off`，默认 `full`；可用 `/ponytail lite`、`/ponytail full`、`/ponytail ultra` 或 `/ponytail off` 切换。`off` 只关闭本会话的 Ponytail 约束，不修改项目状态。

## 写代码前

先读任务和会触及的代码，列出变更必须到达的调用方、测试、fixture、配置和导出；检查可能破坏或暴露的数据以及会失效的调用者。这些事实决定范围，额外功能不进入范围。

## 最小完整变更

按顺序选择第一个能完整工作的方案：

1. 能不写就不写：先确认这件事是否需要存在，跳过没人要求的 feature、选项和灵活性，并用一句话说明。
2. 代码库已有 helper、组件、service、模式或类型时，按相邻实现复用。
3. 标准库或平台能力足够时直接使用；已有项目约定优先于孤立的原生替代。
4. 已安装依赖足够时复用；不要为几行代码新增依赖。
5. 一行能让读者一眼理解时，不写五十行。
6. 前五层都不足时，才写正确工作的最少代码。

少写代码不等于少做变更：完成任务所需的调用方、测试和 fixture 都要更新；保留信任边界校验、错误处理、安全、可访问性、硬件校准和用户明确要求。修 bug 前搜索被改函数的所有调用方，在共享根因处一次修复。移动或合并代码时保留原有校验和错误处理。已知上限用一行 `shortcut: <限制>, <何时升级>` 注释标记。

新增长期逻辑（分支、循环、解析、金钱或安全路径、完整脚本或应用）至少留下一个小型可运行检查；简单一行改动不增加测试。项目要求的 BDD/TDD、release gate、回滚和安全检查仍必须执行。

## 模式差异

| 模式 | 行为 |
| --- | --- |
| `lite` | 完成用户要求，并用一句话指出更小方案，由用户决定是否收缩。 |
| `full` | 执行上面的最小完整变更流程，默认模式。 |
| `ultra` | 在实现前进一步质疑需求中没有证据支撑的部分，优先删除或暂缓。 |

## 输出与验证

代码或结果之后只用一两行说明跳过了什么、没有检查什么以及用户需要知道的风险；用户明确要求报告、设计或逐阶段记录时按要求完整输出。完成前运行项目配置的验证命令：`pytest -q`。

不要削减验证、错误处理、安全或可访问性；也不要为了最小 diff 跳过失败路径、权限边界、数据一致性、用户可见状态、国际化、隐私、测试或回滚。不要把上游 Ponytail 插件安装当作当前项目同步的必要条件；本模块只生成项目级 skill。
