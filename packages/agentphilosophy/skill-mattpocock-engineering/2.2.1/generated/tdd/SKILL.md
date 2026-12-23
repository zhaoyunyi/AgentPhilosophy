---
name: tdd
description: 在 AgentPhilosophy central package 中按 red-green-refactor 实现功能或修 bug；适用于用户输入 /tdd、/implement 需要测试先行、或需要围绕已确认 seam 做行为测试。
---

# TDD

改编自 Matt Pocock 的 `tdd` skill（MIT License）：https://github.com/mattpocock/skills/tree/HEAD/skills/engineering/tdd

目标：用能长期保留的行为测试驱动实现，而不是用实现细节测试锁死结构。

需要判断测试形状或替身边界时，读取同目录的 `tests.md` 与 `mocking.md`。

## 执行前

1. 读取存在的 `GLOSSARY.md` 和相关 ADR；缺失时按 `docs/agents/domain.md` 或项目领域导航读取 spec、代码和测试，不创建空上下文。让测试名、fixture 和断言使用项目领域词。
2. 明确测试 seam：公共接口、用户流程、CLI、API、service boundary 或其他稳定入口。
3. 从已授权任务、spec、用户例子和现有公共接口确定 seam；为每个候选 seam 写一句它能捕获和不能捕获的风险。已有明确依据时直接沿用，只有影响行为契约的歧义才向用户确认。
4. 如果接口形状、模块深度或 seam 放置点本身仍不确定，先读取 `/codebase-design` 的词汇和设计规则，不用测试结构替代接口决策。

## 循环

每次只做一个 vertical slice：

1. Red：写一个会失败的行为测试，运行并确认它因为目标行为缺失而失败。
2. Green：写最小实现让它通过，不提前实现未来 slice。
3. Verify：运行相关最小验证。
4. Repeat：根据上一步学到的事实进入下一个测试。

重构放在 review 阶段处理；不要在红绿循环里趁机做无关清理。

## 好测试

- 穿过公共 seam 验证外部行为。
- 断言来自 spec、用户例子、协议或已知正确样例，不复刻实现逻辑。
- 测试名读起来像行为规格。
- 内部实现重构时测试不需要改。

## 反模式

- mock 私有协作者、测试私有函数或绕过公共接口查内部状态。
- 断言里重新计算实现逻辑，导致 tautological test。
- mock drift：替身返回、抛出或写入真实依赖不会出现的行为，测试对着不存在的合同变绿。替身行为也要来自独立真值：录制响应、依赖文档/类型或契约测试。
- 一口气写完所有测试，再批量实现。
- 只测 happy path，漏掉 spec 指定失败路径。
