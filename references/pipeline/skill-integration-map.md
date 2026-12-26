# 全流程六阶段 Skill 与外部工具能力映射表

> **集成总原则**：① **只调用不拷贝**：所有外部 Skill 与本机工具仅通过逻辑名称、相对接口契约与环境变量衔接，不在本 Skill 文档中重复搬运外部大段手册；② **源码只读边界**：严禁改动 SciFigureStudio 工作台与任何外部 Skill 源码；③ **零私有路径**：全部外部目录通过 CLI 参数或环境变量传入，绝不硬编码个人目录与具体年份；④ **离线可降级**：任一外部可选工具未配置或服务离线时，内置脚本仍可独立跑通全流程。

---

## 一、六阶段 × 复用工具与交接契约矩阵

| 流水线阶段 | 核心目标 | 内置主责模块与脚本 | 复用外部 Skill 或工作台（按需） | 入口参数或协议 | 标准产出与下游交接件 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **阶段一：文献检索与背景查证** | 核清领域背景、常用方法谱系与权威数据口径，杜绝编造引用 | [stage-01-literature-and-background.md](./stage-01-literature-and-background.md)、`scripts/cumcm_pipeline_init.py` | `mcm-analysis`（文献清单红线）、`shumo-knowledge-base`（领域背景按需索引） | 环境变量 `SHUMO_KB_DIR`、公开学术源检索 | `pipeline_state.json`、`verified_refs.json`、`01_literature/literature_and_background.md` |
| **阶段二：深度审题与数据陷阱排查** | 判定 A 至 E 题型、提纯问题重述、建立子问依赖拓扑与十一类数据陷阱排查 | [stage-02-problem-analysis-and-data-traps.md](./stage-02-problem-analysis-and-data-traps.md)、`references/problem-types/` | `mcm-analysis`（子问拓扑与禁用操作清单）、`shumo-tools-kit`（可选 `mine_examiner_points.py`）、历届命题人解析与数据处理陷阱通用规律 | 环境变量 `SHUMO_TOOLS_DIR` | `02_analysis/problem_restatement.md`、`02_analysis/problem_analysis.md` |
| **阶段三：数学建模与严密推导** | 形成假设依据、全局唯一符号表、主备递进模型推导与验证计划 | [stage-03-modeling-and-derivation.md](./stage-03-modeling-and-derivation.md)、`references/sections/02–03` | `mcm-modeling`、`shumo-knowledge-base`（建模与算法条目按需查阅）、`shumo-expert`（方法论引导） | 环境变量 `SHUMO_KB_DIR` | `03_modeling/model_spec.md` |
| **阶段四：代码实现、求解与检验** | 模块化可复现求解、防数据泄露、误差与灵敏度验证、固化唯一数值源 | [stage-04-implementation-and-verification.md](./stage-04-implementation-and-verification.md)、`scripts/cumcm_pipeline_init.py` | `mcm-implementation`、全自动数模求解唯一数值源范式、`mcm-offline-fallback`（无第三方库标准库降级） | 项目相对路径 `04_code/src/` | `04_code/src/`、`04_code/results_summary.md`、`04_code/code_report.md`、`verified_ledger.json` |
| **阶段五：双轨出图与 SciFigureStudio 集成** | 轨道 A 科学数据图批量精绘 + 轨道 B 双模式（`auto` 或 `human`）思路、算法与架构图绘制与自查 | [stage-05-dual-track-figures-and-scifigure.md](./stage-05-dual-track-figures-and-scifigure.md)、`scripts/cumcm_plot_kit.py`、`scripts/cumcm_diagram_kit.py`、`scripts/cumcm_icon_kit.py`、`scripts/scifigure_bridge.py`、`scripts/render_cumcm_figure.py` | **SciFigureStudio**（`cumcm` 风格包与本地素材库）；**`modelviz-skill`**（特种复合数据图）；**`cumcm-visual-skill`**（可编辑结构图参考）；**`mcm-visualization`**；**`mcm-figure-remediation`**（六问定位与脚本修复）；**`figure-grid-split`**（多子图拆分）；**`shumo-tools-kit`**（`check_fig.py`、`check_font.py`） | `SCIFIGURE_STUDIO_DIR`、`SCI_STUDIO_URL`、MCP 工具 `canvas_inspect` 与 `canvas_apply_ops`、`SHUMO_TOOLS_DIR` | `figure_plan.json`、`drafts/01..03` 三文档、`drafts/refs/user_selection.md`、`drafts/scifigure_handoff/`、`figures/final/`、`figures/editable/`、`figure_sources.json`、`drafts/visual_audit_log.md` |
| **阶段六：固定模板成稿、终检与红队审稿** | 固定模板回填、XeLaTeX 双编、标准 Word 与 AI 声明导出、合规终检与评委红队复核 | [stage-06-template-build-and-gates.md](./stage-06-template-build-and-gates.md)、`templates/cumcm.cls`、`scripts/cumcm_build_paper.py`、`scripts/audit_cumcm_paper.py`、[global-review-gates.md](../global-review-gates.md) | **官方 `cumcmthesis.cls`** 分章模板（可选）；**`mcm-writing`**；**`latex-copy-block-sync`**（跨副本块同步）；**`shumo-tools-kit`**（`check_tex.py`、`pdf_audit.py`）；**`mcm-review`**（盲审评分与五层缺陷归属路由） | `CUMCM_OFFICIAL_TPL_DIR`、`SHUMO_TOOLS_DIR` | `main.tex`、`main.pdf`、`word_export/main.docx`、`word_export/ai_declaration.docx`、`build_audit_report.json` 与支撑材料包 |

---

## 二、核心交接文件契约说明

| 交接文件（相对工程根目录） | 生产阶段 | 消费阶段与脚本 | 核心契约约束 |
| :--- | :--- | :--- | :--- |
| `pipeline_state.json` | 阶段一初 | 全阶段 `scripts/cumcm_pipeline_init.py`、`scripts/audit_cumcm_paper.py` | 锁定 `problem_type`、`figure_mode`（`auto` 或 `human`）、`template_mode` 与各阶段状态 |
| `verified_refs.json` | 阶段一（动态补录） | 阶段六 `scripts/audit_cumcm_paper.py` | 每条 `\bibitem` 须可在清单中匹配核实，缺失来源记入 `knowledge_gaps` |
| `02_analysis/problem_analysis.md` | 阶段二 | 阶段三建模与阶段六板块一写作 | 含子问依赖拓扑、隐含约束、十一类数据陷阱排查与禁用操作清单 |
| `03_modeling/model_spec.md` | 阶段三 | 阶段四编码与阶段六板块二、三写作 | 含假设依据、全局符号表、完整推导、主备对照与验证计划 |
| `verified_ledger.json` | 阶段四 | 阶段五 `load_verified_ledger()`、阶段六 `scripts/cumcm_build_paper.py` 与 `scripts/audit_cumcm_paper.py` | 唯一数值来源，每条含 `key`、`value`、`source_script` 与 `kind` 字段 |
| `figure_plan.json` | 阶段五初 | `scripts/scifigure_bridge.py`、轨道 A 绘图脚本 | 明确 `id`、`title`、`track`（A 或 B）、`type`、`data_source` 与节点连线 |
| `drafts/01..03` 三份画前文档 | 阶段五 | 用户确认（`human`）或自动评分（`auto`）、`scripts/audit_cumcm_paper.py` | 含结构参考与理由、视觉素材清单与理由、不含方位词纯逻辑与四列空间映射表 |
| `drafts/refs/user_selection.md` | 阶段五 | `scripts/scifigure_bridge.py`、`scripts/audit_cumcm_paper.py` | 记录确认骨架、统一素材 JSON 与模式（`human` 人工确认或 `auto` 明确授权） |
| `figure_sources.json` 与 `drafts/visual_audit_log.md` | 阶段五 | 阶段六 `scripts/audit_cumcm_paper.py` | 全量登记插图类型来源，如实记录五项视觉自查与具体修改动作 |
| `build_audit_report.json` | 阶段六 | 最终放行与红队复核 | 汇总 XeLaTeX 编译日志、Word 导出结果、合规终检错误警告与支撑材料清点 |

---

## 三、环境变量与协议接口汇总

| 变量名或接口 | 作用 | 缺省或离线降级策略 |
| :--- | :--- | :--- |
| `SHUMO_KB_DIR` | 指向外部 `shumo-knowledge-base` 方法论知识库根目录 | 未设置时依据阶段一至四内置方法规范执行 |
| `SCIFIGURE_STUDIO_DIR` | 指向 SciFigureStudio 根目录，只读加载 `cumcm` 风格包与本地素材索引 | 未设置时自动使用内置 `cumcm` 风格规格与 `assets/icons/` 开源缓存图标 |
| `SCI_STUDIO_URL` | SciFigureStudio 本地回环服务地址（默认 `http://127.0.0.1:8788`） | 服务未启动时离线导出画布 JSON 与操作队列，并由 `scripts/cumcm_diagram_kit.py` 直接渲染 |
| MCP：`canvas_inspect`、`canvas_apply_ops` | 在线读取画布元件坐标与锁定态、施加原子编辑操作并保留撤销点 | 离线时改为生成操作队列 JSON 供后续打开工作台一键导入 |
| `CUMCM_OFFICIAL_TPL_DIR` | 外部官方 `cumcmthesis.cls` 分章模板目录（仅 `--template-mode cumcmthesis` 使用） | 默认采用内置 `templates/cumcm.cls`，无需外部配置 |
| `SHUMO_TOOLS_DIR` | 外部 `shumo-tools-kit` 辅助校验脚本目录（可选补充核查） | 未设置时仅运行内置 `scripts/render_cumcm_figure.py` 与 `scripts/audit_cumcm_paper.py` |
