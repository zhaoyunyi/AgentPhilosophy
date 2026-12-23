---
name: coding-standards
description: AgentPhilosophy central package 的编码、测试、review 和验证收口规则。
---

# coding standards

- 新功能和 bugfix 先写会失败的验收再实现。前端不写单元测试，使用端到端、集成、功能测试和 BDD；后端单元测试限于功能领域范围。
- 禁止实现代码和功能后再补测试。每个测试保护当前合同，相同合同合并，不为写测试而写测试。
- 代码实现优先复用现有模式，不引入无必要抽象。
- 完成前运行 `pytest -q` 并记录结果。
