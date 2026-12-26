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

本规范面向全国大学生数学建模竞赛（高教社杯）全流程参赛与自动化成稿，不局限单一赛年，覆盖本科组 **A、B、C、D** 与专科组 **E** 五类题型。全流程遵循**六阶段契约驱动**、**国赛专属结构**（无目录主干、独立一页纸高密度摘要、无独立结论章、永久必含 AI 工具使用声明、承诺书与编号页属提交系统外部赛务材料不入正文）、**单一数值源**与**双模式双轨出图**。

## 规范分层与按需加载索引

- **六阶段端到端流水线（按执行进度逐阶段读取）**
  - [阶段一：文献检索与背景查证](./references/pipeline/stage-01-literature-and-background.md) | [阶段二：深度审题与数据陷阱排查](./references/pipeline/stage-02-problem-analysis-and-data-traps.md)
  - [阶段三：数学建模与严密推导](./references/pipeline/stage-03-modeling-and-derivation.md) | [阶段四：代码实现、求解与检验](./references/pipeline/stage-04-implementation-and-verification.md)
  - [阶段五：双轨出图与 SciFigureStudio 集成](./references/pipeline/stage-05-dual-track-figures-and-scifigure.md) | [阶段六：固定模板成稿与终检](./references/pipeline/stage-06-template-build-and-gates.md)
  - [外部 Skill 与工具复用映射表](./references/pipeline/skill-integration-map.md)
- **全局核心规范（写作与制图按需读取）**
  - 国赛版式、双模板对齐与 XeLaTeX 排版：[global-format-and-latex.md](./references/global-format-and-latex.md)
  - 正面立论、中文去 AI 味、语体与数据口径：[global-language-and-style.md](./references/global-language-and-style.md)
  - 双轨出图、正向视觉文法与双模式协议：[global-figure-rules.md](./references/global-figure-rules.md)
  - 制图工艺、多工具衔接与可编辑交付细则：[figure-craft-and-delivery.md](./references/figure-craft-and-delivery.md)
  - 学术三线表六要点与单源溯源：[global-table-rules.md](./references/global-table-rules.md)
  - 自动检查脚本、盲审评分与评委红队复核：[global-review-gates.md](./references/global-review-gates.md)
  - 观察记录、样本归档、验证记录与标杆示例：[observation-notes.md](./references/observation-notes.md) | [sample-registry.md](./references/sample-registry.md) | [validation-record.md](./references/validation-record.md) | [examples/README.md](./examples/README.md)
- **分题型风格规范（选定赛题后仅读取对应一份）**
  - [A 题机理连续](./references/problem-types/type-A-mechanism-pde.md) | [B 题几何运筹](./references/problem-types/type-B-geometry-optimization.md) | [C 题大数据预测](./references/problem-types/type-C-data-forecast-decision.md) | [D 题复杂排程](./references/problem-types/type-D-scheduling-engineering.md) | [E 题专科评价](./references/problem-types/type-E-applied-evaluation.md)
- **独立板块规范（阶段六成稿逐块读取）**
  - [板块零：题目与首页摘要](./references/sections/00-title-and-abstract.md) | [板块一：重述与分析](./references/sections/01-restatement-and-analysis.md) | [板块二：假设与符号](./references/sections/02-assumptions-and-notation.md)
  - [板块三：建模与求解](./references/sections/03-modeling-and-solving.md) | [板块四：检验与灵敏度](./references/sections/04-validation-and-sensitivity.md) | [板块五：评价、AI 声明与文献](./references/sections/05-evaluation-ai-and-references.md)

## 贯穿全篇的六大科学严谨性与写稿铁律

1. **一手原表与实源破题（阶段一、二）**：实时核对国标与参数表的原表列标题、分位数与量纲，无 DOI 经典文献核准年份、卷期与页码且禁未读原件错位挂靠，缺项标 `[知识缺口]`。
2. **解析验算与算法实名（阶段三）**：机理主备递进并同口径对照；新推解析式与无量纲准则须先数值验算正负号、不等式方向与量纲，经典算法设逐中间量对拍，优化器与算法名称须与代码实调接口一致。
3. **求解忠实、单源计数与干净复跑（阶段四）**：跨问推广算法须真实导入调用，多组件消融按独立开关解耦，灵敏度与蒙特卡洛同口径锁并断言标称零偏差、执行耦合误差传递与轮廓闭合；频数由同一掩码动态聚合，全篇数值直出 `verified_ledger.json`，`04_code/` 须在清空环境变量的干净环境脱离外链独立复现。
4. **源码分离、因果拓扑与色彩对账（阶段五）**：提交绘图源码（`04_code/src/plot_*.py`）与开发审图脚本（`drafts/audit_plots.py`）双层分离；画前先写纯逻辑与空间计划，核对示意图因果箭头与算法顺序、硬约束线标注、等高线对比度及正文颜色词与 `color=` 一致。
5. **PDF 独立自洽与数组实核（阶段六）**：赛题必求参数、完整决策表或日程须印入 `main.pdf` 正文或附录三线表；全称与比较宣称须回溯未舍入数组逐档校验，正面直给去套话。
6. **独立对抗红队与强制返工（阶段 6.5）**：同上下文自检存在确认偏误，不足以放行；须启动全新上下文只读独立对抗审稿子代理（无子代理环境则执行同等脚本化冷启动核查）完成 8 项穿透拒稿审查，全部高危及关键中危缺陷回退源头修复、重编至 `0 ERRORS | 0 WARNINGS` 且增量复核确认 `High = 0` 后方可交稿。

## 六阶段全自动执行流程

启动前调用 `scripts/cumcm_pipeline_init.py` 初始化统一工程目录（锁定 `problem_type`、`figure_mode` 与 `template_mode`），并逐阶段执行 `verify --up-to <1..6>` 核验交接契约：

1. **阶段一（文献与背景）**：检索国标、权威期刊与公报，核对原表列项、分位数与无 DOI 文献卷期页码，建立 `verified_refs.json` 与 `01_literature/literature_and_background.md`，缺项录入 `knowledge_gaps`。
2. **阶段二（深度审题与数据陷阱）**：判定 A 至 E 题型，产出 `02_analysis/problem_restatement.md` 与 `problem_analysis.md`（子问依赖拓扑、隐含约束、十一类数据陷阱、禁用操作与指标），不提前定型模型。
3. **阶段三（数学建模与推导）**：按需索引 `shumo-knowledge-base`，产出 `03_modeling/model_spec.md`（假设与依据、量纲自洽符号表、完整推导与数值验算用例、实名主备对照与验证计划）。
4. **阶段四（代码求解与检验）**：在 `04_code/src/` 编写固定随机种子且可脱离外部目录独立运行的模块化源码（缺库按 `mcm-offline-fallback` 降级），完成真实调用求解、单因子解耦消融、同口径灵敏度与蒙特卡洛标称断言及耦合误差传递，单源动态聚合写入 `verified_ledger.json` 与 `04_code/results_summary.md`，并经 `scripts/verify_modeling_integrity.py`（或 `verify-integrity`）与 `04_code/integrity_manifest.json` 一致性核验。
5. **阶段五（双轨出图与双模式切换）**：提交版绘图源码（`04_code/src/plot_*.py`）保持纯净零外链，开发期审图统一由 `drafts/audit_plots.py` 包装调用审计工具。
   - **轨道 A（数据图）**：读取 `verified_ledger.json` 或实算结果表出图，经 `scripts/cumcm_plot_kit.py` 的 `load_verified_ledger()` 与 `save_cumcm_fig()` 联检防撞并核对参考线标注、等高线对比度与 `color=` 对账。
   - **轨道 B（思路、算法与架构图）**：经 `scripts/scifigure_bridge.py` 只读对接 SciFigureStudio 单风格包 `cumcm` 与 MCP 工具（离线降级至 `scripts/cumcm_icon_kit.py` 与 `scripts/cumcm_diagram_kit.py`），核对物理因果箭头与算法行序、零裸下标与箭杆穿字。`human` 模式生成三份画前文档后停顿待选；`auto` 模式评分择优写入 `drafts/refs/user_selection.md` 并直出交付。两模式均产出 `figures/final/`、原生可编辑 `figures/editable/`、`figure_sources.json` 与 `drafts/visual_audit_log.md`。
6. **阶段六（固定模板成稿与终检）**：电子提交以 **`main.pdf` 为唯一主成品**且须独立自洽印全赛题必求参数与决策表。先写板块一至五（含强制 AI 声明与核实文献）并代码实核全称宣称，再倒推首页摘要；默认运行 `scripts/cumcm_build_paper.py build-latex` 双编 XeLaTeX 并经 `scripts/audit_cumcm_paper.py` 终检至 `0 ERRORS | 0 WARNINGS`（需 Word 时按需运行 `build-word` 或 `build-all`）。
   - **阶段 6.5（独立对抗红队复核与强制返工）**：具备子代理能力（如 `invoke_subagent`）时必须启动全新上下文只读独立对抗审稿子代理（仅传入赛题附件、`main.pdf`、`main.tex`、`04_code/`、`verified_ledger.json` 与 `verified_refs.json`，不含作者推导上下文），按 8 项穿透拒稿清单排查高危缺陷；作者回退源头修复全部高危及关键中危缺陷、重编至 `0 ERRORS | 0 WARNINGS` 并由独立审稿增量复核确认 `High = 0`，将实录写入 `drafts/pre_submit_red_team_checklist.md` 后方可标记 `stage_06` 完成并交稿（无子代理环境须执行同等 8 项脚本化穿透与冷启动核验）。
