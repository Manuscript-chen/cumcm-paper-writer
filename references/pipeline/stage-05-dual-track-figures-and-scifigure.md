# 阶段五：双轨出图与 SciFigureStudio 协同实操规范

> **阶段定位**：承接阶段三模型规格与阶段四实算结果，完成全篇科学数据图（轨道 A）与思路、算法、架构矢量图（轨道 B）的策划、选型、绘制、渲染核验与缺陷修复，向阶段六论文总装交付完整图像与原生可编辑源件。全局正向视觉规则见 [global-figure-rules.md](../global-figure-rules.md)，细则见 [figure-craft-and-delivery.md](../figure-craft-and-delivery.md)。

---

## 一、阶段输入与图表规划表

进入阶段五前，确认工程目录已具备以下三类上游输入（缺失任一项须先补齐，禁止凭空构造数据绘图）：
1. `verified_ledger.json`（或阶段四导出的结构化结果表）：全部核心定量指标、最优解、灵敏度区间与误差数据的唯一真实数值来源；
2. `03_modeling/model_spec.md`：各子问题的变量定义、目标函数、约束结构与模型间耦合关系；
3. `04_code/results_summary.md`：全部求解脚本输出文件路径、收敛记录与待可视化结果清单。

首先在工程根目录编制 `figure_plan.json`（图表规划表），覆盖现状、建模过程、求解结果与灵敏度对比四个环节，并为每张图固定以下字段：
- `id`（稳定英文短名，严禁手写“图 1”字样）、`title`（8 至 24 字图题）、`section`（所属论文板块）；
- `track`（`A` 表示科学数据图，`B` 表示思路、算法、机理或架构矢量图）；
- `type`（对应 `figure_sources.json` 允许取值：`data_plot`、`vector_schematic`、`real_photo`、`real_map`、`problem_stem`、`annotated_external`）；
- `data_source`（轨道 A 必填：对应 `verified_ledger.json` 键名或真实 CSV 与 XLSX 数据文件路径）；
- `nodes` 与 `edges`（轨道 B 必填：模块清单、主从关系、反馈路径与核心关键词）。

---

## 二、轨道 A：模型求解数据图批量出图与数值同源校验

轨道 A 负责全篇 65% 至 80% 的核心定量配图，按五步执行：

1. **统一取数与同源绑定**：
   - 提交版绘图脚本直接读取 `verified_ledger.json` 或阶段四实算结果表（开发期审图包装脚本经 `scripts/cumcm_plot_kit.py` 的 `load_verified_ledger()` 联检）；
   - 核对图内标注、坐标轴单位与小数位和 `verified_ledger.json` 完全一致，严禁手写猜测数组或擅自修改算法超参。
2. **图类选型、出版级 3D 科研图与模板复用**：
   - 优先选用 `scripts/cumcm_plot_kit.py` 中对应题型的内置 2D 函数（如 `plot_profile_and_spacetime()`、`plot_geometric_regions()`、`plot_stacked_ablation()`、`plot_paired_sensitivity()`、`plot_sync_dispatch()`、`plot_evsi_waterfall()`、`plot_param_grid_heatmap()`、`plot_tornado_sensitivity()`、`plot_global_zoom_gantt()`、`plot_bound_convergence()`、`plot_eval_quadrant_and_weights()`）；
   - **出版级 3D 科研绘图与精细局部细节标注规范**：凡涉及**三维空间构型、双变量响应曲面、三维帕累托前沿、三维轨迹或地形高程场**的赛题，应主动高质量运用 3D 科研图呈现立体结构，**严禁以扁平 2D 图敷衍替代**，并逐项落实五要素（对应 `scripts/cumcm_plot_kit.py` 专用工具）：① 纯白或微灰背板加清晰浅灰虚线网格与无遮挡优选视角（`setup_cumcm_3d_ax`）；② 光照着色栅格曲面叠加底面等高线填充投影 `contourf`（`plot_3d_surface_with_contours`），或 3D 曲线加垂直虚线落线与底面阴影（`plot_3d_curve_with_droplines`）；③ 关键极值点、鞍点、临界交点与微小间隙采用精确 3D 投影引线加纯白底防撞标注框（`annotate_3d_detail`）；④ 关键局部微结构配合角落 2D 或 3D 局部放大插图（`add_3d_zoom_inset`）；⑤ 经 `check_mpl_collisions` 核查标注框零重叠、零出界；
   - 若需超出内置集合的特种科研复合图，按 `modelviz-skill` 工作流从本地模板目录召回候选、绑定真实数据列并生成独立适配脚本（不改动原模板），随后统一套用 `apply_cumcm_style()` 低饱和色板与宋体、Times New Roman 字族。
3. **双层脚本分离、统一出口与防撞校验**：
   - **提交源码与开发审图双层分离**：面向提交的绘图源码（`04_code/src/plot_*.py`）必须保持纯净零外链，仅依赖标准科学计算与绘图库独立运行出图，严禁导入外部技能脚本路径；开发期调用 `scripts/cumcm_plot_kit.py`、`scripts/render_cumcm_figure.py` 等可视化审计工具的包装脚本，须统一置于 `drafts/audit_plots.py`；
   - 开发期经 `drafts/audit_plots.py` 调用 `save_cumcm_fig()` 保存至 `figures/final/`，自动执行 `check_mpl_collisions()` 检查文字重叠、标注压图例、图例压标题、标签压数据点与参考线、极值标记被顶右坐标脊线半裁切、截断柱基线与非负数据误用发散色表等问题；
   - 多曲线折线图与多组散点图除低饱和颜色区分外，强制同步采用线型与点形双重编码（如实线、虚线、点划线配圆点、方块、三角、菱形），确保黑白灰度打印稿 `_gray.png` 清晰可辨；
   - 同步生成 600 DPI 彩稿 `.png`、黑白灰度稿 `_gray.png`、矢量 `.pdf`，以及 `figures/editable/` 下未转曲 `.svg` 与原生可拆改 `.pptx`（非位图贴入）；导出 `.svg` 前自动对高密度网格与热力图图像片元启用局部栅格化，并统一修正对数坐标轴负号字体，确保单张 `.svg` 体积控制在 `5 MB` 以内且无负号缺字。
4. **科学数据图视觉、标注与颜色对账底线**：
   - **禁止折线段穿切文字标签**：曲线、辅助线与标注框之间保持清晰净空，严禁折线段斜穿文字标签或图例；
   - **禁止压低纵轴上限截断主数据峰**：纵轴范围须完整包络全部主峰与误差棒顶端，严禁为放大局部细节人为压低纵轴上限截断主数据峰；
   - **多面板共享纵轴须同分母可通约**：多面板并列共享纵轴时，各子图纵坐标须量纲一致且统计分母口径可通约，异口径指标须分轴独立标度；
   - **严禁图内硬编码游离数字与未定义内部编号**：图内数值标注须直接读取当前绘图数组变量，严禁硬编码脱离绘图数组的静态数字，亦严禁残留未在正文定义的内部编号（如 `S1` 至 `S4`）；
   - **图面数学变量规范排版**：坐标轴标题、图例与注记中的全部数学变量与上下标须按规范数学格式排版渲染，严禁残留原始纯字符下划线（如 `x_max` 或 `T_0`）；
   - **硬约束参考线必配标注与等高线高对比度**：代表工程红线、阈值或约束边界的参考线必须配备图例项或清晰线上标注；等高线数值标注须核对层级唯一完整，落在深色底图上的文字须配浅色或高对比度描边；
   - **正文颜色词与脚本参数逐一对应**：论文正文与图注提及的曲线或标记颜色词，必须与绘图脚本真实传入的 `color=` 参数一一核对一致，杜绝图文颜色错配。
5. **登记图源**：将每张轨道 A 配图以 `type: "data_plot"`、脚本路径及数据来源写入 `figure_sources.json`。

---

## 三、轨道 B：思路、算法与架构图双模式执行流

轨道 B 通过 `scripts/scifigure_bridge.py` 衔接 SciFigureStudio（只读加载单风格包 `cumcm` 与本地素材索引，绝不修改工作台源码），支持 **`human`** 与 **`auto`** 双模式无缝切换：

### 第一步：探测环境与生成画前文档（`plan-and-select`）

```bash
# 可选：探测 SciFigureStudio 本地风格包、Bioicons 索引与桌面服务状态
python scripts/scifigure_bridge.py probe

# 模式一：人机协同介入模式（默认，在画前文档完成后停顿等待用户确认）
python scripts/scifigure_bridge.py plan-and-select --plan figure_plan.json --project-dir . --mode human

# 模式二：纯 AI 全自动模式（用户明确免选或无人值守，完整生成三文档并自动择优）
python scripts/scifigure_bridge.py plan-and-select --plan figure_plan.json --project-dir . --mode auto
```

执行后均会完整产出以下基础产物（严禁跳过任何一份，且自动哈希拦截复制 `examples/`）：
- `drafts/refs/<图号>/structure/` 与 `drafts/refs/<图号>/visual/` 真实参考与同家族开源矢量文件；
- `drafts/01_structure_reference_gallery.md`（2 至 3 套候选框架与选入理由）；
- `drafts/02_visual_reference_gallery.md`（甲乙丙分类视觉素材与统一素材 JSON）；
- `drafts/03_figure_logic_and_spatial_plan.md`（不含纸面方位词的纯逻辑清单、四列文字逻辑转空间逻辑对照表与视觉层级精简计划）。

### 第二步：双模式分支决策
- **`human` 模式（人机协同路径）**：
  1. 脚本生成 `drafts/refs/pending_human_selection.md` 并输出 `"status": "awaiting_human_selection"` 后立即停顿；
  2. 向用户呈交三份画前文档与快速回复模板，等待用户勾选骨架编号、素材取舍或文字修订意见；
  3. 收到确认后写入 `drafts/refs/user_selection.md`，再进入第三步导出与工作台交互。
- **`auto` 模式（纯 AI 全自动路径）**：
  1. 脚本按结构契合度、包含层次简洁度、阅读路径顺畅度、画幅比例与黑白对比度五项规则自动评分择优，生成合规 `drafts/refs/user_selection.md`（记录 `"mode": "auto"`、用户明确授权说明、评分表、选型理由与统一素材 JSON）；
  2. 同步产出 `drafts/scifigure_handoff/<图号>_canvas_import.json`（含 `style_pack: "cumcm"`）与 `<图号>_mcp_ops.json`（兼容 `canvas_apply_ops`）。

### 第三步：工作台导入、MCP 实时微调或离线降级出图（`export-handoff`）

```bash
# 导出 SciFigureStudio 画布交接包，并经 cumcm_diagram_kit.py 渲染交付包
python scripts/scifigure_bridge.py export-handoff --plan figure_plan.json --project-dir .
```

- **在线桌面协同**：若本机已启动 SciFigureStudio 桌面服务（默认地址由环境变量 `SCI_STUDIO_URL` 指定），可传入 `--push-live` 或直接通过 MCP 工具 `canvas_inspect` 检视当前画布元件坐标与人工锁定标记，再调用 `canvas_apply_ops` 执行精细移动、对齐分布、文本编辑、替换开源素材与连线调整，保留用户单步撤销点；
- **离线无缝降级**：若未设置 `SCIFIGURE_STUDIO_DIR` 或桌面服务未运行，适配器自动回退至内置 `cumcm` 风格配置、`scripts/cumcm_icon_kit.py` 缓存图标库与 `scripts/cumcm_diagram_kit.py` 渲染引擎，保证整套流程图、机理图与可编辑包持续生成不中断；
- **按需补充工具**：需要五区模型结构图或纯离线网页编辑页时衔接 `cumcm-visual-skill`；多子图拼版需拆单图用于局部复用时衔接 `figure-grid-split`（输出至独立子目录，不覆盖原图）。
- **国赛思路图与算法流程图黑白逻辑风格与标准判断框纪律**：
  - 国赛思路图与算法流程图的核心在于清晰呈现建模逻辑与分支控制，而非色彩多样化；**默认采用极简黑白或消色差学术风格**（深炭黑线框、纯白或极浅灰填充，全图至多允许 1 支极克制的低饱和点色标示关键终点，严禁五颜六色或粉彩卡片墙）；
  - 当逻辑含条件判定、收敛检验或迭代回环时，规范采用**标准流程图五类符号**：① 圆角起止框（开始与结束）；② 矩形步骤框（建模与求解计算）；③ **菱形判断框**（条件判定，且不同顶点分别引出并清晰标注“是”与“否”出口分支）；④ 平行四边形（输入输出数据）；⑤ 圆柱框（参数数据库与外部附件表）；
- **物理因果边语义核对与排版完整性纪律**：
  - 架构图与机理示意图的每一条有向箭头必须逐边核对物理因果语义，与正文方程的自变量到因变量映射方向及算法真实执行顺序（例如离散组装 → 求解 → 后处理重构）严格一致；图内公式变量严禁出现裸 ASCII 下划线下标，严禁任何箭杆、连线穿切文字标签；
  - 严禁靠硬截断中文词尾规避边界碰撞（避免产生残缺词组）；节点文字偏长时必须按语义折为两行（主标题加副标题）、采用两行平衡排布或适度加高画布与拉宽间距解决；
  - 示意图画幅须紧贴内容包围盒裁剪紧凑，避免底部留白超过画幅总高的 20%（两成）造成版面空洞；
  - 同篇论文中相邻出现的多张轨道 B 示意图必须采用差异化视觉骨架（例如横向分区、主副双面板与纵向分层交错选用，并与几何机理图形成形态区分），同时严禁在节点外侧或留白处摆放无连线关联的悬浮小图标。

---

## 四、统一渲染自检、缺陷回退修复与阶段交付

### 1. 渲染与机械核查（统一由 `drafts/audit_plots.py` 调度）
- 对每张轨道 B 矢量图调用 `scripts/render_cumcm_figure.py` 生成 600 DPI `.png`、矢量 `.pdf`、黑白灰度图 `_gray.png` 与遮字图 `_masked.png`，核查零裁切、零重叠、零微倾箭头、零孤立节点、零连线压字、零方向反折、实印字号 `≥ 7.0 pt` 与高饱和像素占比达标；
- 对每张轨道 A 科学数据图经 `drafts/audit_plots.py` 调用 `scripts/render_cumcm_figure.py --audit-raster <plot.png>` 核查宽度、留白与去霓虹指标，严禁将审图调用硬编码入 `04_code/src/plot_*.py` 提交源码；
- 若配置了环境变量 `SHUMO_TOOLS_DIR`，可补充执行 `check_fig.py` 与 `check_font.py` 做二次机械核查。

### 2. 缺陷定位与脚本级回退修复（`mcm-figure-remediation`）
若视觉目检发现难以读懂、与参考范图结构偏差明显或脚本报错但根因不明，触发 `mcm-figure-remediation` 修复流程：
1. 按六问定位法明确故障文件、具体症状与出现时点；
2. 将根因唯一归类至 A（数据侧）、B（图表类别侧）、C（绘制参数侧）、D（视觉可读性侧）或 E（定量契约侧）并说明排除其余四类的依据；
3. 备份原绘图脚本后仅修改脚本源码或画布操作参数（严禁直接涂改 `figures/final/` 位图，严禁放宽检验阈值）；
4. 重新渲染并执行机械质检、字体核查、目视读图与清单对账四项复验，若根因位于数值侧则回退阶段四重算。

### 3. 全篇视觉自查记录与阶段交付清单
逐图审视遮字图、200% 核心微区放大图与全篇黑白灰度图，在 `drafts/visual_audit_log.md` 写明反向译回文字核对、遮去文字语义检查、沿箭头阅读路径与**并行或串联拓扑方向一致性核验**（凡数学上并行解耦的双支路或多目标模型，图中必须采用公共上游分流、独立并行支路与下游汇流表达，严禁误画为单向串联箭头）、与参考范图并排复查的具体差距及改进动作、以及黑白灰度与全篇去色读图结论（严禁敷衍好评）。同时须逐张开展三项专项复核：
- **架构图因果边与算法伪代码逐行拓扑互校**：逐边核对示意图有向箭头是否与正文方程自变量到因变量方向及算法执行顺序（离散组装 → 求解 → 后处理重构）逐行一致，排查裸 ASCII 下标、箭杆穿字与前后置反转，核对结论记入 `drafts/visual_audit_log.md`；
- **矢量图物理方向与控制流箭头人工复核**：逐项核验力学与机电示意图中的受力方向、速度与恢复力矩指向、场梯度方向，以及控制框图中的单向输入、输出、前馈与反馈箭头指向（严禁将单向控制流误绘为双向箭头），确认无误后记入 `drafts/visual_audit_log.md`；
- **轨道 A 数据图完整性与颜色对账复核**：① 二维等值面或截面响应图须在图注或子图副标中明确注明其余固定维度的取值；② 硬约束参考线具明确图例或线上标注，等高线层级唯一完整且深底文字高对比度；③ 柱状对比图对同一系列全部对比策略执行完整数据标注，严禁跳过数值高于主策略的基线柱；④ 正文颜色词与脚本 `color=` 参数逐一核对一致。

阶段五完成时，核验以下交付物齐全后再交接至阶段六：
- [ ] `04_code/src/plot_*.py` 与 `drafts/audit_plots.py`：提交版纯净零外链绘图源码与开发期审图包装脚本清晰分离；
- [ ] `figures/final/`：全部配图 600 DPI 彩稿 `.png`、灰度稿 `_gray.png`、矢量 `.pdf`（轨道 B 附 `_masked.png`）；
- [ ] `figures/editable/`：全部自制图原生可拆改 `.svg`（保留 `<text>`）、`.pptx`（原生图表或形状，零整图位图冒充），轨道 B 另含 `.drawio`；
- [ ] `drafts/`：三份画前文档、`drafts/refs/user_selection.md`、`drafts/visual_audit_log.md` 与 `drafts/scifigure_handoff/handoff_manifest.json`；
- [ ] `figure_sources.json`：覆盖论文将引用的全部图像文件且类型、出处与实图内容一致。
