---
name: cumcm-paper-writer
description: >-
  End-to-end national-award-grade CUMCM mathematical modeling pipeline and paper
  writer covering verified literature search, deep problem & data-trap analysis,
  mathematical modeling, reproducible code solving, dual-track visualization
  (data plots + SciFigureStudio auto/human dual mode), and fixed LaTeX/Word
  template building & auditing across A, B, C, D, and E problems (通用全国大学生
  数学建模竞赛国一标杆全流程自动化建模求解、双轨出图、XeLaTeX/Word 固定模板成稿与
  审校技能，不局限单一赛年，覆盖 A 至 E 全题型).
---

# 全国大学生数学建模竞赛（国赛）全流程建模、制图与成稿通用规范

本规范面向全国大学生数学建模竞赛（高教社杯）全流程参赛与自动化成稿，不局限单一赛年，覆盖本科组 **A、B、C、D** 与专科组 **E** 五类题型。全流程遵循**六阶段契约驱动**、**国赛专属结构**（无目录、独立一页纸高密度摘要、无独立结论章、永久必含 AI 工具使用声明、承诺书与编号页不入正文）、**单一数值源**与**双模式双轨出图**。

## 规范分层与按需加载索引

- **六阶段流水线（按阶段读取）**
  - [阶段一：文献与背景](./references/pipeline/stage-01-literature-and-background.md) | [阶段二：审题与数据陷阱](./references/pipeline/stage-02-problem-analysis-and-data-traps.md)
  - [阶段三：建模与推导](./references/pipeline/stage-03-modeling-and-derivation.md) | [阶段四：求解与检验](./references/pipeline/stage-04-implementation-and-verification.md)
  - [阶段五：双轨出图与 SciFigureStudio](./references/pipeline/stage-05-dual-track-figures-and-scifigure.md) | [阶段六：模板成稿与终检](./references/pipeline/stage-06-template-build-and-gates.md)
  - [外部 Skill 与工具复用映射表](./references/pipeline/skill-integration-map.md)
- **全局核心规范（按需读取）**
  - 版式、双模板与 XeLaTeX：[global-format-and-latex.md](./references/global-format-and-latex.md)
  - 语体、去 AI 味与数据口径：[global-language-and-style.md](./references/global-language-and-style.md)
  - 双轨出图与视觉文法：[global-figure-rules.md](./references/global-figure-rules.md) | 制图工艺与交付：[figure-craft-and-delivery.md](./references/figure-craft-and-delivery.md)
  - 学术三线表与溯源：[global-table-rules.md](./references/global-table-rules.md) | 终检与红队复核：[global-review-gates.md](./references/global-review-gates.md)
  - 观察、样本、验证与示例：[observation-notes.md](./references/observation-notes.md) | [sample-registry.md](./references/sample-registry.md) | [validation-record.md](./references/validation-record.md) | [examples/README.md](./examples/README.md)
- **分题型规范（仅读对应一份）**
  - [A 题机理连续](./references/problem-types/type-A-mechanism-pde.md) | [B 题几何运筹](./references/problem-types/type-B-geometry-optimization.md) | [C 题大数据预测](./references/problem-types/type-C-data-forecast-decision.md) | [D 题复杂排程](./references/problem-types/type-D-scheduling-engineering.md) | [E 题专科评价](./references/problem-types/type-E-applied-evaluation.md)
- **独立板块规范（阶段六逐块读取）**
  - [板块零：题目与摘要](./references/sections/00-title-and-abstract.md) | [板块一：重述与分析](./references/sections/01-restatement-and-analysis.md) | [板块二：假设与符号](./references/sections/02-assumptions-and-notation.md)
  - [板块三：建模与求解](./references/sections/03-modeling-and-solving.md) | [板块四：检验与灵敏度](./references/sections/04-validation-and-sensitivity.md) | [板块五：评价、AI 与文献](./references/sections/05-evaluation-ai-and-references.md)

## 贯穿全篇的六大科学严谨性与写稿铁律

1. **一手原表与六维显隐约束深挖（阶段一、二）**：核对国标与参数表原表列标题、分位数与量纲，无 DOI 文献核准年份卷期页码且禁错位挂靠，缺项标 `[知识缺口]`；阶段二编制《显性约束与隐性约束对照表》，按物理防干涉、守恒时序、离散整除容量、前向因果、法规限值与极端退化闭合六维深挖隐性约束。
2. **解析验算、左大括号联立与算法实名（阶段三）**：主备同口径对照；凡含 2 个及以上联立方程或分段式须用左大括号 `\left\{\begin{aligned}...\end{aligned}\right.` 或 `\begin{cases}...\end{cases}` 框合，严禁多独立方程逗号同行挤排；新推解析式先数值验算符号与量纲，经典算法逐中间量对拍，算法名与代码接口一致。
3. **求解忠实、单源计数与干净复跑（阶段四）**：跨问算法真实导入调用，独立开关解耦消融，隐性约束落实为动态违规断言，灵敏度与蒙特卡洛标称零偏差并做耦合误差传递与轮廓闭合；频数由同掩码动态聚合，全篇数值直出 `verified_ledger.json`，`04_code/` 清空环境变量独立复现。
4. **源码分离、黑白流程与 3D 精绘（阶段五）**：提交源码（`04_code/src/plot_*.py`）与审图脚本（`drafts/audit_plots.py`）分离；思路与算法流程图默认极简黑白（至多 1 支低饱和点色标终点）配圆角起止、矩形、菱形“是”“否”判断、平行四边形与圆柱框；三维构型、曲面与轨迹主动用出版级 3D 科研图配底面投影、落线、3D 防撞标注与局部放大；核对因果箭头、约束标注、等高线对比度及颜色词与 `color=` 一致。
5. **纯正文充实、单列符号表与图文解读（阶段六）**：纯正文（不含摘要、文献与附录）目标 **25 至 30 页**（总页数 28 至 35 页，合理上界 40 页），靠不跳步推导、显隐约束、单列符号表、深度图文解读与消融检验充实绝不注水；符号表一律单列纵向三列三线表（超页用 `longtable`）；相邻图表间间隔不少于 80 字定量机理解读；必求参数与决策表印入 `main.pdf`，全称宣称回溯未舍入数组逐档校验。
6. **独立对抗红队与强制返工（阶段 6.5）**：须启动全新上下文只读独立对抗审稿子代理（无子代理环境执行同等脚本化冷启动核查）完成 8 项穿透拒稿审查，全部高危及关键中危缺陷回退源头修复、重编至 `0 ERRORS | 0 WARNINGS` 且增量复核 `High = 0` 后方可交稿。

## 六阶段全自动执行流程

启动前调用 `scripts/cumcm_pipeline_init.py` 初始化目录（锁定 `problem_type`、`figure_mode`、`template_mode`），逐阶段执行 `verify --up-to <1..6>` 核验交接契约：

1. **阶段一（文献与背景）**：检索国标、权威期刊与公报，核对原表与无 DOI 文献卷期页码，建 `verified_refs.json` 与 `01_literature/literature_and_background.md`，缺项入 `knowledge_gaps`。
2. **阶段二（深度审题与数据陷阱）**：判 A 至 E 题型，产 `02_analysis/problem_restatement.md` 与 `problem_analysis.md`（子问依赖拓扑、六维《显性约束与隐性约束对照表》、十一类数据陷阱、禁用清单与指标），不提前定型模型。
3. **阶段三（数学建模与推导）**：按需索引 `shumo-knowledge-base`，产 `03_modeling/model_spec.md`（假设与依据、单列量纲自洽符号表、显隐约束转左大括号联立编号方程、推导验算用例、实名主备对照与验证方案）。
4. **阶段四（代码求解与检验）**：在 `04_code/src/` 写定种子零外链模块化源码（缺库按 `mcm-offline-fallback` 降级），落实隐性约束动态违规断言、真调用求解、单因子消融、同口径灵敏度与蒙特卡洛断言及耦合误差传递，单源聚合入 `verified_ledger.json` 与 `04_code/results_summary.md`，经 `scripts/verify_modeling_integrity.py` 与 `04_code/integrity_manifest.json` 核验。
5. **阶段五（双轨出图与双模式切换）**：`04_code/src/plot_*.py` 纯净零外链，开发审图由 `drafts/audit_plots.py` 包装。
   - **轨道 A（数据图）**：经 `scripts/cumcm_plot_kit.py` 的 `load_verified_ledger()` 与 `save_cumcm_fig()` 绑定账本与防撞联检；三维空间构型、响应曲面、帕累托前沿与地形场主动出出版级 3D 科研图。
   - **轨道 B（思路与算法图）**：经 `scripts/scifigure_bridge.py` 只读对接 SciFigureStudio `cumcm` 包与 MCP（离线降级 `scripts/cumcm_icon_kit.py` 与 `scripts/cumcm_diagram_kit.py`），遵循极简黑白风格与标准判断框，核对因果箭头、零裸下标与零穿字。`human` 模式画前三文档后停顿待选，`auto` 模式评分择优直出；均产出 `figures/final/`、`figures/editable/`、`figure_sources.json` 与 `drafts/visual_audit_log.md`。
6. **阶段六（固定模板成稿与终检）**：电子提交以 **`main.pdf` 为唯一主成品**。先写板块一至五（纯正文 25 至 30 页、单列符号表、左大括号联立方程、相邻图表间隔不少于 80 字定量解读、含 AI 声明与核实文献）并实核全称宣称，再倒推首页摘要；默认运行 `scripts/cumcm_build_paper.py build-latex` 双编 XeLaTeX 并经 `scripts/audit_cumcm_paper.py` 终检至 `0 ERRORS | 0 WARNINGS`（按需 `build-word` 或 `build-all`）。
   - **阶段 6.5（独立对抗红队复核与返工）**：支持子代理时启动全新上下文只读独立对抗审稿子代理（仅传原题附件、`main.pdf`、`main.tex`、`04_code/`、`verified_ledger.json`、`verified_refs.json`），按 8 项穿透清单排查高危项；回退源头修复全部高危与关键中危项、重编至 `0 ERRORS | 0 WARNINGS` 且增量复核 `High = 0`，将实录写入 `drafts/pre_submit_red_team_checklist.md` 后标记 `stage_06` 完成交稿（无子代理则行同等冷启动脚本核验）。
