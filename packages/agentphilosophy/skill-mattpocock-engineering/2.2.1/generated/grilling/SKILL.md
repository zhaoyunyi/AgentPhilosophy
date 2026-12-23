---
name: grilling
description: 在 AgentPhilosophy central package 中对计划、决策或想法做 relentless interview；适用于用户要求 grill、澄清需求、压实思路、避免直接行动，或 /grill-me、/grill-with-docs 需要底层一问一答流程时。
---

# Grilling

改编自 Matt Pocock 的 `grilling` skill（MIT License）：https://github.com/mattpocock/skills/tree/HEAD/skills/productivity/grilling

目标：沿决策树逐步追问，直到你和用户达成共享理解。

## 流程

1. 先用一句话复述当前计划目标。
2. 找出最高风险的未知点：用户价值、边界、失败路径、状态变化、权限、数据、发布和验收。
3. 每次只问一个问题，并附上推荐答案；问题措辞要让用户回答“是”时明确接受推荐答案。
4. 如果事实能通过文件系统、工具或日志确认，先查现场；需要分派探索时使用全新上下文，不把可验证事实问给用户。
5. 决策必须交给用户确认；等用户回答后再进入下一问，不要批量问卷。
6. 所有关键分支都清楚、该查的事实都查完后，总结已确定内容、未做范围和推荐下一步。

## 禁止

- 不在用户确认“已经达成共享理解”前据此行动或实施方案。
- 不把未确认的推荐答案写成事实。
- 不用泛泛的“还有补充吗”代替具体追问。
