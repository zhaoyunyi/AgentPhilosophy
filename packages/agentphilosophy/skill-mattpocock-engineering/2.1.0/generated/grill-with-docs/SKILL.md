---
name: grill-with-docs
description: 为 AgentPhilosophy central package 在需求或设计仍模糊时发起 /grill-with-docs，一问一答澄清方案，并同步沉淀 GLOSSARY.md、ADR 和领域语言；适用于开工前需求对齐、设计评审和把想法转成 spec 之前。
---

# Grill With Docs

改编自 Matt Pocock 的 `grill-with-docs` skill（MIT License）：https://github.com/mattpocock/skills/tree/HEAD/skills/engineering/grill-with-docs

目标：在写 spec、issue 或代码前，把想法问清楚，并把长期有用的领域词汇和关键决策留在仓库里。

## 主线位置

推荐主线：

```text
/grill-with-docs
-> /to-spec
-> /to-tickets
-> 新开会话逐个 ticket 用 /implement
```

## 执行规则

1. 先读当前目录的 `AGENTS.md`、`CLAUDE.md`、README、相关 spec、`docs/agents/domain.md`、`GLOSSARY.md` / `GLOSSARY-MAP.md` 和 `docs/adr/`。读不到就跳过，不伪造事实。
2. 运行 `/grilling` 的一问一答流程：每次只问一个问题，并给出你的推荐答案。
3. 能从代码库回答的问题先查代码，不把可验证事实丢给用户猜。
4. 运行 `/domain-modeling` 的沉淀规则：领域词汇在确认后立即写入 `GLOSSARY.md`；难反转、出乎意料且有真实权衡的决策才询问是否写 ADR。
5. 不把 `GLOSSARY.md` 当 spec、计划或实现记录；它只保存领域语言。
6. 不写实现代码，不生成 ticket，不直接提交。共享理解达成后，建议下一步运行 `/to-spec`。

## 完成信号

- 用户能用同一组领域词描述目标、边界和失败路径。
- 关键约束、非目标、依赖和验收口径已经明确。
- 新词汇或修正后的词义已经进入 `GLOSSARY.md`。
- 需要长期保留的架构或产品取舍已经作为 ADR 候选被用户确认或明确跳过。

## 常见错误

- 一次抛出一长串问题，让用户自己排序。
- 在 grilling 结束后顺手开始实现。
- 把实现细节、任务清单或 spec 内容写进 `GLOSSARY.md`。
- 为普通、可逆、显然的选择创建 ADR。
