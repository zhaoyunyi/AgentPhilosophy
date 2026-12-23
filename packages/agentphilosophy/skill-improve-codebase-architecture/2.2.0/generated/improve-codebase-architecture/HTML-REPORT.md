# 架构候选 HTML 报告

报告应是独立可打开的 HTML，至少包含：

- 扫描范围、证据来源与未覆盖边界。
- 每个候选的领域行为、当前 Interface、Implementation 与调用者。
- 浅模块、重复编排、隐藏耦合或缺失 seam 的代码证据。
- 建议的更深 Interface、预期 Leverage、Locality 和测试面。
- 风险、迁移成本、依赖候选和推荐优先级。
- 供用户选择候选的明确入口。

报告阶段只读，不直接改生产代码。视觉样式服务于比较和导航，不隐藏证据或夸大确定性。架构名词沿用 `codebase-design` skill 的词汇：module、interface、implementation、depth、deep、shallow、seam、adapter、leverage、locality。
