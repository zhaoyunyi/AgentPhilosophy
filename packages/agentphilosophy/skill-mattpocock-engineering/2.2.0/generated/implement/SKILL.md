---
name: implement
description: 基于 AgentPhilosophy central package 的 spec、ticket 或明确任务实施一个 vertical slice；适用于用户输入 /implement、要求实现某个已拆 ticket，或要求从单个 spec/ticket 开始编码。
---

# Implement

改编自 Matt Pocock 的 `implement` skill（MIT License）：https://github.com/mattpocock/skills/tree/HEAD/skills/engineering/implement

目标：一次实现一个 spec/ticket 范围，用 `/tdd` 做红绿循环，最后用 `/code-review` 收口。

## 流程

1. 读取 spec 和当前 ticket。确认范围、acceptance criteria、非目标、阻塞项和验证命令；如果用户传入 ticket 引用，先从 tracker 读取 ticket 及其 spec，并复述标题，引用有歧义时询问。
2. 读取 `AGENTS.md`、相关 spec、`GLOSSARY.md`、ADR 和既有测试模式。
3. 写出本 slice 的测试 seam；从已确认任务与现有公共接口确定；只有影响验收契约的歧义才向用户确认。
4. 用 Skill 工具调用 `tdd`（或项目等价入口）逐个 vertical slice 实现：一个失败测试、最小实现、局部验证，再进入下一小步。
5. 定期运行类型检查、相关单测或最小验证命令；完成后运行完整验证命令：`pytest -q`。
6. 若用户要求提交或当前任务要求收口提交，先把本会话实现写入当前分支或 jj change；jj 仓库用 `jj describe` / `jj new`，非 jj 仓库按项目规则提交。不要使用 `git add`、`git commit`、`git stash` 管理 jj 仓库。
7. 用 Skill 工具调用 `code-review`，审查本会话全部提交，同时检查项目标准和 spec/issue 覆盖；修复后再提交到同一条线上。

## 输出要求

- 引用完成的 spec/ticket。
- 列出实现了哪些 acceptance criteria。
- 列出执行过的验证命令和结果。
- 说明 `/code-review` 的发现和修复情况。

## 禁止

- 不把多个独立 ticket 混在一个实现会话里。
- 不跳过失败测试直接实现，除非任务只是文档、配置或生成物同步；此时说明为什么不适用。
- 不在没有 spec/ticket 的情况下扩范围。
