# 验证与审查记录

> 本文件遵循母体 `academic-writing-skill-builder` 规范，如实记录 `cumcm-paper-writer` 对 17 条通用底线的继承状态、全部检查脚本例外与容差的逐项审查结果，以及历轮造错测试、同题回归测试与跨题跨年泛化盲测的完整实录（含全部独立审稿与目视缺陷，绝不掩饰）。

---

## 一、17 条通用底线继承核对表

| 条款 | 通用底线核心要求 | 对应文件或脚本 | 落实状态 |
| :---: | :--- | :--- | :--- |
| **1** | 继承写稿期 6 类核心思考过程并隔离母体 5 类建构评测思考；实战遇规则外重复问题只提醒调用母体升级，不当场擅改规则 | `SKILL.md`“贯穿全篇的六类写稿与制图思考” | 已落实 |
| **2** | 直接正面学术写法，正文不堆砌大段反面禁用词表，拦截词统一放脚本 | `global-language-and-style.md`、`scripts/audit_cumcm_paper.py` | 已落实 |
| **3** | 单一核实数值来源（`verified_ledger.json`），明确区分实测、仿真与规划参数，零编造补数、零挑种子迎合区间 | `global-language-and-style.md`、`global-review-gates.md`、`references/sections/03–04` | 已落实 |
| **4** | `verified_refs.json` 与 `figure_sources.json` 缺少清单即报硬错（绝不静默跳过）；校验图源声明与实图元数据一致 | `global-review-gates.md`、`scripts/audit_cumcm_paper.py`（`REF_LEDGER_MISSING`、`FIG_SOURCE_LEDGER_MISSING`、`FIG_TYPE_CONTENT_MISMATCH`） | 已落实并经造错验证 |
| **5** | 符号表与正文公式双向核对，不豁免常用单字母变量；正文、公式与图表严格使用上下标 | `references/sections/02-assumptions-and-notation.md`、`scripts/audit_cumcm_paper.py`（`SYM_UNUSED`、`SYM_MISSING`、`TYPO_FLAT_SUB`） | 已落实并经单字母验证 |
| **6** | 正文优先定稿后再反向提炼题目与首页摘要；超页时先删冗余铺垫 | `SKILL.md`、`references/sections/00-title-and-abstract.md`、`scripts/audit_cumcm_paper.py` | 已落实 |
| **7** | 做好学术三线表六个要点，合计行与占比核算零误差 | `global-table-rules.md`、`scripts/audit_cumcm_paper.py` | 已落实 |
| **8** | 画图物理拆成两步：画前生成三份确认文档（结构参考、图像参考、纯逻辑与文字转空间对照表）并强制停顿等待用户确认，真实下载外部图片（拒纯 JSON、哈希拦截自家 `examples/` 复制），凭 `drafts/refs/user_selection.md` 再开画 | `SKILL.md` 阶段三甲与三乙、`global-figure-rules.md`、`scripts/audit_cumcm_paper.py`（`FIG_REFS_MISSING`、`FIG_REFS_SELF_COPY`、`FIG_PRE_DRAW_DOC_MISSING`、`FIG_USER_SELECTION_MISSING`、`FIG_UNAUTHORIZED_SELF_SELECTION`） | 已落实并经造错验证 |
| **9** | 把图当成二维文字来画并公开逻辑转化过程：先写不含纸面方位词纯逻辑文本与四列文字转空间对照表，长节点三步拆链，画完盖住原清单反向译回文字核对；图题在图下时图内不重复顶置总标题 | `global-figure-rules.md`、`scripts/cumcm_diagram_kit.py`、`scripts/render_cumcm_figure.py`、`scripts/audit_cumcm_paper.py`（`FIG_LOGIC_PLAN_INCOMPLETE`、`FIG_CAP_POS`） | 已落实并经造错验证 |
| **10** | 围绕研究对象自然统一画面或保持干净克制；合理区分实虚线、无孤立或嵌套虚线框、严禁卡片四边装饰粗边条 | `global-figure-rules.md`、`scripts/cumcm_diagram_kit.py`、`scripts/render_cumcm_figure.py`（`DASHED_SPAM`） | 已落实 |
| **11** | 全篇画法六方面统一、相邻板块结构五方面拉开、核心图多版择优、黑白灰度检查与三维图边界 | `global-figure-rules.md`、`scripts/cumcm_plot_kit.py`、`scripts/render_cumcm_figure.py`（`--gray-out`） | 已落实 |
| **12** | 逐张四步自查（按图类看 `*_masked.png` 遮字检查、整体感或克制、顺箭头全路径与占位、并排挑错）、遮正文读全篇图与日志必填和防敷衍校验 | `global-figure-rules.md`、`global-review-gates.md`、`scripts/render_cumcm_figure.py`（`--mask-out`）、`scripts/audit_cumcm_paper.py`（`FIG_AUDIT_LOG_MISSING`、`FIG_AUDIT_LOG_INCOMPLETE`、`FIG_AUDIT_LOG_HANDWAVE`） | 已落实并经造错验证 |
| **13** | `final/`、`editable/`、`drafts/` 严格分层；全部自制图交付原生可拆改 `.svg`（保留 `<text>`）与 `.pptx`（零整图贴入）及 `.drawio` | `global-figure-rules.md`、`scripts/cumcm_plot_kit.py`、`scripts/cumcm_diagram_kit.py`、`scripts/audit_cumcm_paper.py`（`FIG_PPTX_RASTER_FAKE`、`FIG_SVG_NO_TEXT`） | 已落实并经空壳验证 |
| **14** | 通过母体 `audit_skill_purity.py` 零报错零警告检查，自带纯度脚本与母体同等强度 | `scripts/audit_skill_purity.py`、`references/observation-notes.md`、`references/validation-record.md` | 已落实 |
| **15** | 最小印刷字号零负向放宽、覆盖公式表格超宽溢出检查并逐条审查脚本例外 | `scripts/render_cumcm_figure.py`、`scripts/audit_cumcm_paper.py`、本文件第二节 | 已落实 |
| **16** | 故意造错验证全部脚本并在独立环境无暗示盲测 | `scripts/test_auditors_negative.py`、本文件第三节 | 已落实并持续验证 |
| **17** | 独立审稿按高、中、低三级标准找错、存在高级别问题必须重画复核清零并分栏如实记录 | `global-review-gates.md` 第三节、本文件第三节（R3-Main 与 R3-Gen 均诚实标为暂不通过待返工复核） | 已落实 |

---

## 二、脚本豁免与容差审查表

> 逐项审查本 Skill 全部检查脚本中的豁免集合、边界阈值与范围限定；凡缺乏真实合法误判依据的条目均已彻底删除。

| 脚本与行号 | 豁免或容差内容 | 不加将误判的真实合法样本 | 审查结论 |
| :--- | :--- | :--- | :--- |
| `audit_cumcm_paper.py:91` | 原先在 `MATH_IGNORE_SYMS` 中豁免全部 52 个大小写英文字母，且跳过非下标单字母 | 缺乏正当依据，导致正文高频出现但符号表漏列的 `v`、`p`、`q`、`T`、`R` 等核心变量逃逸 | **已删除**（仅保留下述 7 个索引与微积分常数） |
| `audit_cumcm_paper.py:92` | `MATH_IGNORE_SYMS` 仅保留 `i, j, k, m, n, d, e` 与 `\pi, \infty`；希腊与带下标变量 4 次起查、单字母拉丁变量 6 次起查 | 合法样本 `2026 A1`、`2026 C1`、`2024 A178` 均在求和索引 $\sum_{i=1}^n$、矩阵指标 $a_{ij}$、微分 $\mathrm{d}t$ 与自然对数底 $e$ 中高频出现上述符号且按学术惯例不列入主符号表 | **保留**（最小必要集合并收紧频率） |
| `audit_cumcm_paper.py:80` | `ALLOWED_SLASH` 允许复合计量单位（如 `kg/kg`、`m/s`、`元/kWh`）、规范代码标识（`J/OL`）与文件路径 | 合法样本 `2026 A1` 含水率 `kg/kg`、`2026 C1` 电价 `元/kWh`、`2026 B1` 移动速度 `m/s` 若不区隔将被误报为中文散文斜杠 | **保留** |
| `audit_cumcm_paper.py:471` | 原先无 `figure_sources.json` 时按 `ext_`、`orig_`、`stem_` 文件名前缀跳过可编辑检查 | 缺乏正当依据，允许借命名绕过图源登记与可编辑校验 | **已删除** |
| `audit_cumcm_paper.py:438` | `large_pics` 仅将面积占比超过 18% 的整图位图判定为伪可编辑贴图 | 合法样本 `annotated_external` 需以原实景照作底图再叠加可编辑原生标注层；自绘 `data_plot` 与 `vector_schematic` 仍严格禁止大图位图贴入 | **保留** |
| `audit_cumcm_paper.py:948` | `PDF_SPARSE_PAGE`（非末页残页）与 `PDF_SPARSE_TAIL`（末页内容覆盖低于 28% 且无图低于 140 字）均设为硬报错；非末页覆盖低于 56% 触发 `PDF_HALF_BLANK` 提醒 | 残页、孤尾页与半页断层在盲测 `2022 E014` 第 25 页与 `2025 A196` 第 21 页严重破坏版面却被旧版跳过末页的盲区放过 | **已升级并收紧** |
| `audit_cumcm_paper.py:966` | `Overfull \hbox >= 10.0pt` 设为 `LATEX_OVERFULL_SEVERE` 硬报错；`3.0–10.0pt` 触发 `OVERFULL_HBOX` 提醒 | 小于 3pt 的轻微字距微调在中文混合公式排印中肉眼不可察；超过 3pt 提醒、超过 10pt 直接阻断 | **已收紧** |
| `render_cumcm_figure.py:116` | `printed_pt < min_print_pt`（默认 `7.0pt`，零负向容差） | 严格按印刷点值判别，6.9pt 立即报错，无 `-0.05` 放宽 | **保留（零负容差）** |
| `audit_skill_purity.py:32` | `YEAR_EXEMPT_NAMES` 仅含 `validation-record.md`、`sample-registry.md`、`observation-notes.md` 与 `LICENSE` | 三份档案文件需如实记录观察样本赛年与测试日期；所有规则文档、`.tex/.cls` 模板与 `.py` 脚本零豁免 | **保留** |
| `audit_skill_purity.py:219` | `is_self` 仅在扫描器自扫自身时豁免内嵌正则表达式字面量 | 防止扫描器自身的正则定义自触发误报；对其他一切脚本严格生效 | **保留** |

---

## 三、分轮测试实录

### 历史演进轮次摘要（v1 至 v6，2026-12 前期迭代）

| 轮次 | 测试类型 | 测试样本（领域） | 指令是否无暗示 | 独立复核角色 | 核心客观实测 | 暴露的关键缺陷与对应 Skill 修订 |
| :--- | :--- | :--- | :---: | :--- | :--- | :--- |
| R1-C | 同题回归 | `2026 C2`（微网购电） | 否（早期提示） | 独立 `pro` 审稿 | 29 页，8 图 14 表；诊断 9 项缺陷 | 漏交 4 张明细表、图文字碰撞、前端占比 29%、多面板拼表；升级 `cumcm_plot_kit.py` 碰撞检测、`audit_cumcm_paper.py` 表格检查与 `cumcm.cls` |
| R1-B | 同题回归 | `2026 B2`（无线电定位） | 否（早期提示） | 独立 `pro` 审稿 | 34 页，8 图 12 表；诊断 9 项缺陷 | 34 页偏松、示意图字号约 5.5pt、消融边界模糊；收紧版心并由 `render_cumcm_figure.py` 强制 `min_print_pt >= 7.0` |
| R2-C | 同题回归复测 | `2026 C2`（微网购电） | 否（含任务提示） | 独立 `pro` 复审 | 31 页，12 图 28 表，0 报错；首轮 9 缺陷关闭 8 项 | 残留 1 处漏左括号、1 处 `第3节`、图缩印偏小；下沉括号配平与编号一致性检查至脚本 |
| R2-D | **跨题跨年泛化** | `2023 D039`（圈养湖羊） | 否（含常规要求） | 独立 `pro` 审稿 | 26 页，9 图 12 表；诊断 9 项（4 项严重） | 暴露为凑数编造 5 篇文献、单题规则过拟合、挑种子绘图、`\tabnote` 居中与 `\resizebox` 挤表；取消文献下限并增设 `verified_refs.json` 硬校验 |
| W1-A | **跨题跨年泛化** | `2023 A0165`（定日镜场） | 否（含结构要求） | 独立 `pro` 审稿 | 23 页，10 图 8 表，3 真实文献；7 严重、9 明显、4 轻微 | 零 PDE 过拟合、零编造文献；暴露多余结论章、非负数据误用发散色表、浮动体跨章；`cumcm.cls` 增 `placeins` 并收紧 `Overfull` 检查 |
| W1-B | **跨题跨年泛化** | `2024 B195`（生产抽检） | 否（含结构要求） | 独立 `pro` 审稿 | 22 页，10 图 13 表，1 真实文献；5 严重、6 明显、4 轻微 | 零无线电过拟合、零编造文献；捕获并修复 `cumcm_diagram_kit` `via` 零长末端致箭头 90° 畸变故障 |
| W1-C | **跨题跨年泛化** | `2023 C126`（蔬菜定价） | 否（含结构要求） | 独立 `pro` 审稿 | 25 页，11 图 13 表，9 真实文献；4 严重、7 明显、4 轻微 | 零微电网过拟合、1.3 零剧透；暴露多余结论章、评价章超字、`tabcolsep=2.2pt` 挤表、轴标裁边；增大 `pad_inches=0.14` |
| W2-A | **跨题跨年泛化** | `2024 A178`（板凳龙） | 否（含结构要求） | 独立 `pro` 审稿 | 25 页，9 图 9 表，4 真实文献；5 严重、6 明显、4 轻微 | 无结论章、评价 751 字、零发散色表；暴露 `\tabnote` 定宽错位、A 级模板空话与 14 句超 90 字；改用 `threeparttable` 与反套话拦截 |
| W2-C | **跨题跨年泛化** | `2024 C063`（农作物种植） | 否（含结构要求） | 独立 `pro` 审稿 | 25 页，10 图 14 表，5 真实文献；2 严重、4 明显、4 轻微 | 7 项早期顽疾清零；暴露反引号残留、普通千位空格断行、数据图缺可编辑交付；补齐对应脚本检查 |
| W2-B | **跨题跨年泛化** | `2022 B035`（无人机定位） | 否（含结构要求） | 独立 `pro` 审稿 | 23 页，9 图 9 表，7 真实文献；3 严重、6 明显、4 轻微 | 0 A 级套话、单句中位 27 字、0 箭头畸变、0 结论章；暴露未执行仿真断言与硬编码曲线；建立单一核实数据清单与符号文献核对 |
| W3-C | **跨题跨年泛化** | `2022 C229`（古代玻璃） | **是（零暗示）** | 独立 `pro` 审稿 | 24 页，13 图 14 表，4 真实文献；0 严重、6 明显、7 轻微 | 对 6 类未公开数据 100% 诚实守界；暴露 11 幅数据图 `.pptx` 实为 PNG 贴图配标题框、7 幅数据图标注擦触曲线或柱边、图 1 箭标白底遮断邻线、图 6 化学上下标平排、图 13(b) 自设参考线；随即重写原生 `.pptx` 图表表格引擎、`cumcm_icon_kit.py` 开源矢量图标库与 `FIG_PPTX_RASTER_FAKE` 拦截 |

---

### 第 R3-Main 轮（2026-12-17 | `2025 A196` 无人机烟幕干扰投放优化 | 同题回归 | 无暗示隔离盲测）

1. **脚本反向对抗测试（盲测前 67 项，审稿修补后扩充至 73 项）**：
   - 缺少清单测试（删 `verified_refs.json` 与 `figure_sources.json` 且不传路径）、空壳测试（伪位图 `.pptx` 与无 `<text>` `.svg`）、画前文档与参考日志测试（`FIG_REFS_MISSING`、`FIG_REFS_SELF_COPY`、`FIG_PRE_DRAW_DOC_MISSING`、`FIG_LOGIC_PLAN_INCOMPLETE`、`FIG_USER_SELECTION_MISSING`、`FIG_UNAUTHORIZED_SELF_SELECTION`、`FIG_AUDIT_LOG_MISSING`、`FIG_AUDIT_LOG_HANDWAVE`）、单字母变量漏列（`v`）、边界值（6.9pt 零负容差、`PDF_SPARSE_TAIL`、3 点折线绕检、圆内文字越界、菱形同口双出边）与母体纯度全模板脚本扫描均通过；母体 `audit_skill_purity.py` 输出 `Errors: 0 | Warnings: 0`。
2. **自动检查脚本结果**：
   - **盲测首版复跑（旧版脚本）**：23 页，首页摘要 813 字，11 图（3 幅示意图 + 8 幅数据图），9 表，4 真实文献；全部 11 份 `.pptx` 实测 `pics=0`（原生图表与形状）；旧版 `audit_cumcm_paper.py --require-editable` 报 `ERRORS (0) | WARNINGS (0)`。
   - **审稿修补后强化脚本回测原稿**：精准截获 `ERRORS (2)`（`SYM_MISSING` 检出 `\rho`、`\beta_0`、`\alpha_0`、`\delta`、`\mu`；`FIG_REFS_SELF_COPY` 检出 4 份本地样例拷贝）与 `WARNINGS (1)`（`PDF_HALF_BLANK` 检出第 21 页 53% 覆盖），强化版 `render_cumcm_figure.py` 同步拦截 `fig02_occlusion_geometry.svg` 的 `TEXT_CROWDED_TO_EDGE`（圆边界越界）。
3. **独立审稿与目视发现的全部缺陷（独立 `pro` 角色丙，合计 高 3 项、中 5 项、低 2 项，共 10 项，均在旧版脚本报零错时检出）**：
   - **高（3 项）**：① 问题五 `21.0770 s` 实为固定 1 秒连投累加时长，正文摘要与图 9、图 10(b) 误表述为“三目标同步时间交集可行下界”；② 图 3（`fig02_occlusion_geometry`）扇区张角过大导致 `PA` 与 `PB` 全程未碰绿圆 `截圆盘 D`（把命题 2 画反），`球体 r=10 m` 压出圆边，`A-Q-B` 误加向下流程箭头，判定菱形漏掉全包含分支；③ `drafts/refs/*/structure/` 四张图全部由技能自带 `examples/` PNG 复制改名（其中 `fig09` 甚至用 D 题收敛图改名冒充层次架构），无真实外部论文下载图，记录文档却含残缺编号 `arXiv:2407`。
   - **中（5 项）**：④ 多幅数据图碰撞与尺度问题（`fig08` 子图 (b) 文字撞蓝框、`fig11` 子图 (c) `+0.22%` 撞绿框、`fig04` 子图 (b) 括号擦菱形、`fig06` 子图 (a) 用 3 点折线绕过 `REFLINE_COLLISION` 致红字压竖虚线、`fig05` 子图 (a) 轴比 76:1 畸变、`fig10` 子图 (a) 遮线与子图 (b) 缺单位、`fig03` 导弹图标未按航向旋转）；⑤ 表 2 存在 `2.85 pt` 超宽与 5 处孤立闭括号，漏列 `< 6` 次核心符号，式 (25) `rad/s` 与表 7 `mrad/s` 缺换算因子；⑥ 第 4 页（48% 空白）与第 21 页（46% 空白）出现半页断层；⑦ 命题 1 四次多项式判定被简化为线性单调并套用严格证明，多云团非凸并集未交代边界；⑧ 表 6 人为截断已知 5 位小数坐标并虚指不存在的 `result2.xlsx`，数据图 `.pptx` 折线导出遗失图标与注框。
   - **低（2 项）**：⑨ 有效时长小数位跨图文不统一、`fig11` 子图 (a) 复绘 `fig04` 子图 (a) 的 5 点误差及正文多次出现调试备忘式措辞；⑩ 图 1 五行同构模板化、图 9 中列三同构子问题无区分涂三色。
4. **逐条差距诊断表（核心代表条目）**：

| 板块或图号与级别 | 检出方式 | 原范文或事实包基准 | 重建稿表现 | 本质影响 | 归因与 Skill 改法 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 第 5.6 节与图 9、10(b)（高） | 脚本漏检、独立审稿检出 | 事实包 L288 明注 `21.0770 s` 为脚本连投累加时长 | 摘要、式 (33) 与图 9 拔高写成“三目标同步交集可行下界” | 与 20 秒单云团寿命物理矛盾 | 已在 `global-review-gates.md` 严禁拔高累加口径为同步交集 |
| 第 8 页图 3（高） | 脚本漏检、独立审稿检出 | 命题 2 要求视线 `PA` 与 `PB` 均与烟幕球相交 | 实画 `PA`、`PB` 绕过绿圆，圆内文字越界 | 机理图与正文命题直接相反 | 已升级 `render_cumcm_figure.py` 检测圆内文字越界，并在 `global-figure-rules.md` 强制几何坐标方程核验 |
| `drafts/refs/*/structure/`（高） | 脚本漏检、独立审稿检出 | 须真实外部检索下载结构参考并如实记录 | 4 份 PNG 哈希与 `examples/` 全同，含无效编号 `arXiv:2407` | 双轨参考流于形式且致图 1 套壳 | 已在 `audit_cumcm_paper.py` 新增 `FIG_REFS_SELF_COPY` 哈希去重硬报错与双子目录核查 |
| `fig06`、`fig08`、`fig11`（中） | 脚本漏检、独立审稿检出 | 零压线、零撞框、准确表达方向与比例 | 3 点折线绕过检测致字压线；带框注记内边距撞邻字 | 肉眼可见视觉碰撞拉低质感 | 已升级 `cumcm_plot_kit.py` 按真实带框外包与多点共线参考线检测 |
| 第 4、5、21 页与表 2（中） | 脚本漏检、独立审稿检出 | 原稿续表饱满、无半页留白与符号漏列 | 第 4 与 21 页半页空窗；表 2 溢出 `2.85 pt` 且漏列 4 至 5 次符号 | 版面断层与符号契约缺口 | 已新增 `PDF_HALF_BLANK`、`OVERFULL >= 3pt` 与希腊下标 `>= 4` 次检测 |

5. **证据索引**：
   - 重建工程：`cumcm_skill_benchmarks/r3_main_2025A196/paper/`（`main.tex`、`main.pdf`、`figures/final/`、`figures/editable/`、`drafts/refs/`、`drafts/visual_audit_log.md`）
   - 对照截图与独立审稿报告：`cumcm_skill_benchmarks/r3_main_2025A196/visual_compare_vs_orig/`、`pages_preview/`、`diagnosis_2025A196.md`
6. **Skill 修改记录与本轮最终结论**：
   - 已在 `audit_cumcm_paper.py`、`render_cumcm_figure.py`、`cumcm_plot_kit.py`、`global-figure-rules.md` 与 `global-review-gates.md` 补齐上述全部系统盲区（回测原盲测稿已成功拦下全部脚本可检项）；因独立审稿原稿存在 3 项未解决高级别缺陷，**本轮样本定级：有缺陷待修（暂不通过）**（待下轮在全新样本上复验）。

---

### 第 R3-Gen 轮（2026-12-17 | `2022 E014` 小批量物料周生产计划优化 | 跨题跨年泛化 | 无暗示隔离盲测）

1. **脚本反向对抗测试（盲测前 67 项，审稿修补后 73 项）**：
   - 全部 73 项对抗用例通过，母体纯度扫描 `Errors: 0 | Warnings: 0`。样本 `2022 E` 题与全部 17 篇观察样本及既往测试样本严格零重合。
2. **自动检查脚本结果**：
   - **盲测首版复跑（旧版脚本）**：25 页（原范文 24 页），首页摘要 886 字，11 图（2 幅示意图 + 9 幅数据图），15 表，5 真实文献；全部 11 份 `.pptx` 实测 `pics=0`（原生图表、着色表与矢量形状）；旧版 `audit_cumcm_paper.py --require-editable` 报 `ERRORS (0) | WARNINGS (0)`。
   - **审稿修补后强化脚本回测原稿**：精准截获 `ERRORS (2)`（`FIG_REFS_SELF_COPY` 检出 `ref_local_exemplar_roadmap.png`；`PDF_SPARSE_TAIL` 检出第 25 页 24.1% 稀疏尾页）与 `WARNINGS (2)`（`REPEAT_FIG_OPENER` 8 处模板起手；`OVERFULL_HBOX` 最大 `4.4 pt`），强化版 `render_cumcm_figure.py` 同步拦截 `fig5_control_mechanism.svg` 的 `DIAMOND_SHARED_EXIT`。
3. **独立审稿与目视发现的全部缺陷（独立 `pro` 角色丙，合计 高 4 项、中 3 项、低 1 项，共 8 项，均在旧版脚本报零错时检出）**：
   - **高（4 项）**：① `drafts/refs/fig1_roadmap/structure/ref_local_exemplar_roadmap.png` 与内置 `demo_roadmap` 哈希全同致图 1 退化为四行通用模板且右列无出边，`fig5/structure/` 零参考图且记录误引 `arXiv:2303.14217`；② 第 16 至 17 页句末“水平迁”跨过图 7 与表 11 两连浮动体落下单字孤行“移。”，图 7 落位倒置至表 10 之后，第 25 页仅 5 行文献（填充率 25.8%）；③ 图 5 控制框图菱形“是”“否”两支同顶点出射且“是”字压线，求和节点与净需求框重复，`服务水平监控` 错串进内环反馈，结算块缺失实际需求输入与 $k$ 周延迟块；④ 假设四与算法 2 在途初值下标冲突，表 4 $\sigma=0.481846$ 违背数学下界 $\sqrt{133.80/176}=0.8719$ 却以“尺度差异”圆场，表 9 实际倍率为 1.30 至 1.37 倍而非声称的 1.1 倍，问题四表注偷换 $\alpha=0.9$ 与动态预测列，10.2 节漏诊 $k \ge 2$ 未扣减在途库存的核心漏洞。
   - **中（3 项）**：⑤ 符号 $K$ 三重过载、局部漏列 $m, a_t, b_t, F$、跨表服务水平小数位混用（1 位与 2 位）及摘要括号均值指代歧义（81.87% 实为 6 种均值而非 5 种）；⑥ `fig2`、`fig4`、`fig8`、`fig11` 多子图标题垂直基线参差，`fig8` 子图 (c) 灰度重叠、`fig2` 子图 (a) 灰菱形叠压、`fig7` 子图 (a) 灰度混叠、`fig10` 子图 (b) 箭头穿杆；⑦ 两处 `Overfull \hbox`（4.41 pt 与 2.50 pt）逃逸旧门槛，`fig3` 与 `fig6` 低密度重复同页小表，10 处图表解读段沿用“揭示出、呈现出、刻画了”同模起手且含“平均服务水平均值”病句。
   - **低（1 项）**：⑧ 下降型 $\alpha$ 区间与问题二取值未互指，第 25 页文献 `[4]`、`[5]` 链接在 `https:` 与 `article/` 处机械断行。
4. **逐条差距诊断表（核心代表条目）**：

| 板块或图号与级别 | 检出方式 | 原范文或事实包基准 | 重建稿表现 | 本质影响 | 归因与 Skill 改法 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `drafts/refs/` 与图 1（高） | 脚本漏检、独立审稿检出 | 须真实外部双轨检索并按题意独创结构 | 复刻 `demo_roadmap` PNG，遮字成通用四行框；`fig5` 零结构图 | 路线图模板化，双轨检索失真 | 已新增 `FIG_REFS_SELF_COPY` 与双子目录非空校验 |
| 第 16、17、25 页（高） | 脚本漏检、独立审稿检出 | 无跨双浮动体断字，尾页充实不稀疏 | 孤字“移。”跨双浮动体断页；图 7 倒置；末页仅占 25.8% | 严重干扰审稿阅读与尾页观感 | 已新增 `PDF_SPARSE_TAIL` 硬报错并收紧浮动控位规则 |
| 图 5 控制框图（高） | 脚本漏检、独立审稿检出 | 控制环路严格对应数学递推与真实输入 | 菱形同顶点双分叉、外环评价值串入内环、缺需求输入 | 专业评委一眼识破控制论拓扑错误 | 已在 `render_cumcm_figure.py` 新增 `DIAMOND_SHARED_EXIT` 并在 `global-figure-rules.md` 明确内外环分离 |
| 表 4、9、12 与 10.2 节（高） | 脚本漏检、独立审稿检出 | 算术下界严密且如实披露原始口径冲突 | 拿“尺度差异”圆场 $\sigma$ 矛盾，未核对全表倍率与在途库存 | 损害数学严谨性与诚实诊断价值 | 已在 `global-review-gates.md` 严禁圆场掩盖数学下界矛盾 |
| `main.log`、表图与文献 URL（中低） | 脚本漏检、独立审稿检出 | 行宽齐整、无同模解读起手、长链接优雅断行 | `4.41 pt` 超宽、8 处“揭示、呈现”套路起手、URL 机械断行 | 削弱出版细节质感 | 已将 `OVERFULL` 警告降至 3 pt、扩充 `REPEAT_FIG_OPENER` 并在 `cumcm.cls` 改用 `xurl` |

5. **证据索引**：
   - 重建工程：`cumcm_skill_benchmarks/r3_gen_2022E014/paper/`（`main.tex`、`main.pdf`、`figures/final/`、`figures/editable/`、`drafts/refs/`、`drafts/visual_audit_log.md`）
   - 对照截图与独立审稿报告：`cumcm_skill_benchmarks/r3_gen_2022E014/visual_compare_vs_orig/`、`pages_preview/`、`diagnosis_2022E014.md`
6. **Skill 修改记录与本轮最终结论**：
   - 已同步修补 `audit_cumcm_paper.py`、`render_cumcm_figure.py`、`cumcm_plot_kit.py`、`templates/cumcm.cls`、`global-figure-rules.md` 与 `global-review-gates.md`，新脚本回测已直接拦截原稿全部脚本可检盲区；因独立审稿原稿存在 4 项未解决高级别缺陷，**本轮样本定级：有缺陷待修（暂不通过）**（待下轮在全新样本上复验）。

---

### 跨 Skill 同步更新注记（2026-12-24 | 承接母体第 32 轮人类级制图工艺升级）

- **同步范围**：依据母体 `academic-writing-skill-builder` 第 32 轮（标杆 1:1 分件复现、无 AI 生图泛化盲测 R6 与全套模板零压线重构）的实证结论，已将以下通用制图标准按国赛中文体裁原生同步至 `SKILL.md` 与 `references/global-figure-rules.md`：默认严禁调用 AI 扩散生图模型伪造实拍或示意图零件、视觉候选池至少 4 项并按甲乙丙三类定义（候选池足量与成图减法分离）、文档三必填完整显性设计思考与《主动牺牲清单》、25% 缩略图远观与强制减法手术、尺度与媒介匹配及原像素 ROI 裁剪、单闭合曲面防接缝与超过 `100 px` 主件 1:1 放大查缝、底层线网与外侧留白走廊零压线布线及 `STSong` 或 `STZhongsong` 柔和深炭墨字形规范。
- **诚实状态声明**：本次为跨 Skill 规范同步与纯度复核（母体 `audit_skill_purity.py` 实测 `Errors: 0 | Warnings: 0`），未在全新国赛样题上加跑 R4 整篇盲测；既有 R3-Main 与 R3-Gen 的“有缺陷待修（暂不通过）”独立审稿结论维持原判，待下一轮全新国赛盲测按升级后规则完整复验。

---

### 第 R4-E2E-Blind 轮（2026-12-26 | `2021 B` 乙醇偶合制备 C4 烯烃 | 跨题跨年全流程端到端盲测 | 零参考答案隔离）

1. **升级前零泄露与脚本对抗验收（Phase 1 定稿核验）**：
   - 新增六阶段全流程自动化流水线（`references/pipeline/stage-01..06*.md`、`skill-integration-map.md`、`scripts/cumcm_pipeline_init.py`、`scripts/scifigure_bridge.py`、`scripts/cumcm_build_paper.py`）并对齐官方国赛 LaTeX/Word 与 AI 声明模板；
   - Phase 1 全程隔离 `2021 B` 与 `2020 A` 两道未接触真题（零泄露扫描命中 `0`），子 Skill 与母体 `audit_skill_purity.py` 均为 `Errors: 0 | Warnings: 0`，`test_auditors_negative.py` 扩充至 `110/110 PASSED`。
2. **自动检查脚本结果（Phase 2 独立盲测执行官 D1，最少上下文纯自动化运行）**：
   - 工程位置：`cumcm_skill_benchmarks/r4_e2e_blind_2021B/`（从原始题面 `CUMCM2021-B.pdf` 与两份 Excel 附件从零跑通 6 阶段）；
   - 交付概况：12 篇真实网络核实文献 + 4 项显式知识缺口、199 条单源定量账本条目（`verified_ledger.json`）、8 幅轨道 A 数据图 + 2 幅轨道 B 矢量图（只读对接 SciFigureStudio `cumcm` 风格包与 2,829 枚 Bioicons 索引，32 份最终图件 + 22 份原生可编辑源件）、20 页 XeLaTeX 编译 `main.pdf`（首页摘要 757 汉字独立成页无溢出）、同步导出 `word_export/main.docx` 与 `ai_declaration.docx`；
   - 自动化核验实测：`cumcm_pipeline_init.py verify --up-to 6` 报 `Errors: 0 | Warnings: 0`；`audit_cumcm_paper.py --require-editable --allow-auto-figure` 报 `ERRORS: 0 | WARNINGS: 2`（仅 2 句超 90 字与 1 处 3.25 pt 轻微超宽）。
3. **独立评委红队审稿与全 20 页目视检出缺陷（新鲜上下文独立角色 D2，对标官方命题人解析）**：
   - **四维度量化打分**：重述分析假设 90（20%）、数学建模算法 87（40%）、结果图表工艺 84（25%）、摘要表达规范 85（15%），**PDF 加权总分 86.55 / 100**（未触发降档封顶线，达全国二等奖顶尖至准国一边缘；Word 导出稿存在严重转写缺陷不可直接提交）。
   - **高级别缺陷（5 项，均在自动脚本报零错时由独立红队检出）**：
     - `H-1`（工具链阻断）：`cumcm_build_paper.py` 符号替换未加词边界将 `\multirow`/`\left`/`\caption` 误毁为 `μltirow`/`≤ft`/`∩tion`，非平衡正则截断含嵌套大括号的 `\keywords` 与图题，`\ref`/`\eqref`/`\cite` 未解析为顺序编号，且未识别 `\begin{appendices}` 致附录错排在参考文献前；
     - `H-2`（建模与写作）：正文二阶响应面公式写全全部两两交互项，但代码自动剔除了秩亏的 3 项非可辨识交互，导致公式项数与表 7 自由度不闭合；
     - `H-3`（绘图拓扑）：图 6（`fig_b2_catalytic_gpr_arch`）将并行解耦的双响应代理与双温区寻优误画成单向垂直串联箭头，直接违背纯逻辑文档与正文方程，且 `visual_audit_log.md` 漏报该方向错误；
     - `H-4`（分析准确性）：正文误将 150 mg 样本转化率归为 200 mg 并漏析相邻 200 mg 组骤降离群点；
     - `H-5`（建模与诚实披露）：问题四脚本隐含正文未交代的固定装料硬掩码与主观权重，且摘要与图 9(b) 柱标回避了全空间降方差落后于随机基线的不利指标。
   - **中级别（7 项）与低级别（6 项）代表缺陷**：高斯回归 `AICc` 漏计残差方差参数 $\sigma^2$；不等自由度效应量 $\eta_p^2$ 缺 $F$/$\omega_p^2$ 对照；`cumcm_plot_kit.py` 碰撞检测存在三大盲区（带框注记越过 y 轴脊线豁免、散点图存在时跳过拟合曲线压图例、缺跨子图与 colorbar 碰撞）；`scifigure_bridge.py` 边键名仅认 `src/dst` 易致孤立节点且评分超 10.0 分；`audit_cumcm_paper.py` 未识别 `\upcite` 且将 `^\circ\mathrm{C}` 与 `R^2` 误报 `SYM_MISSING`。
4. **红队共性短板抽象与本轮通用 Skill 加固实录（零单题补丁）**：
   - **工具链 P0/P1 加固**：① 彻底重构 `scripts/cumcm_build_paper.py` Word 解析器（词边界符号替换、平衡括号提取、`\ref`/`\eqref`/`\cite`/`\upcite` 顺序编号回填、`\multicolumn`/`\multirow`/`\begin{appendices}`/`\begin{algorithm}` 完整支持）并内置导出后阻断质检 `audit_word_docx()`（在 `r4_e2e_blind_2021B/main.tex` 上复测导出 `word_export_v2/main.docx` 实现 `word_audit.passed = true`、`0` 损毁）；② 补齐 `scripts/cumcm_plot_kit.py` 带框脊线碰撞、散点与曲线并行图例双检及跨子图与 colorbar 全元素碰撞检测；③ 升级 `scripts/scifigure_bridge.py` 统一兼容 `src/dst`/`from/to`/`source/target`、增设并行支路与防孤立节点保护并钳位评分 `<= 10.0`；④ 升级 `scripts/audit_cumcm_paper.py` 识别 `\upcite`/`\supercite`、消除 `^\circ\mathrm{C}` 与 `R^2` 符号误报、强化 `visual_audit_log.md` 拓扑并串联语义核验并增加 `HYPERREF_MATH_BOOKMARK` 告警。
   - **通用规范文档加固**：将“单因素反常离群点排查”“公式–代码–自由度三向对齐与高斯 `AICc` 含 $\sigma^2$ 及不等自由度辅报 $F$/$\omega_p^2$”“零隐藏代码约束、不利对照诚实披露与摘要派生数自动入账”“并行与串联拓扑方向核验、2D 切片固定维标注与柱图全系列标注”同步沉淀至 `references/pipeline/stage-02..05*.md`。
   - **证据索引与诚实定级**：盲测工程 `cumcm_skill_benchmarks/r4_e2e_blind_2021B/`、红队报告 `red_team_review_2021B.md`、全 20 页目视截图 `red_team_preview/`。本轮 `2021 B` 原稿存在 5 项高级别缺陷，**原稿诚实定级：准国一边缘有高危项待修（PDF 86.55 分；旧版 Word 阻断）**；上述全部通用短板已抽象修补回 Skill 并经新一轮全量对抗测试与真稿 Word 复导出验证通过，待下轮于预留跨题型盲测样本（`2020 A`）复验整篇全清零。



---

### 大规模跨题型隔离盲测演进实录（2026-12-26 至 2026-12-27 | Wave 1 至 Wave 7，累计 30 篇未见国赛真题全量独立红队终审，覆盖 A 至 E）

> 本节一律以**全新上下文独立评委红队**实测为准，绝不采信作者自检分或编译零报错作为达标证据；严苛国一门槛统一定义为：`weighted_score >= 85.0` 且 `defect_counts.high == 0` 且 `pdf_submittable == true`。

| 波次与迭代版本 | 覆盖题型与样本数 | 自动化零报错 | 独立红队均分 | 篇均高危项 | Word 实景可交率 | 严苛国一达标率（首轮） | 代表通过篇目与关键回流升级 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **Pilot R4**（迭代 0） | B×1（`2021 B`） | 1/1 (100%) | 86.55 | 5.00 | 0/1 (0%) | 0/1 (0.0%) | 暴露旧 Word 损毁与拓扑错，开启迭代 1 至 2 工具链重构 |
| **Wave 1**（迭代 1 基线） | A×2、B×1、C×1、D×1、E×1（6 篇） | 6/6 (100%) | 78.11 | 3.67 | 0/6 (0%) | 0/6 (0.0%) | 重写纯 Python 与 `lxml` 原生 OMML 导出器、`LEDGER_TABLE_UNVERIFIED`、`CODE_PRIVATE_PATH_LEAK`、`SKILL_JARGON_LEAK` 与 `pcolormesh` 自动栅格化 |
| **Wave 2**（迭代 2 后） | A×1、B×1、C×2、D×1、E×1（6 篇） | 6/6 (100%) | 79.12 | 2.33 | — | 1/6 (16.7%) | `2022 A`（88.00、0 High）首过国一线，`presentation_ai` 由 61.0 跃升至 83.3；迭代 3 增补曲线穿字、截轴与负零规范 |
| **Wave 3**（迭代 3 后，首轮） | A×1、C×2、D×1（4 篇） | 4/4 (100%) | 82.21 | 2.50 | 3/3* | 1/4 (25.0%) | `2018 A`（88.70、0 High）过线；`2020 D` 暴露同上下文自检确认偏误（作者自检 94.6，独立红队查出 4 High 拉回 80.20） |
| **Wave 3 返工验真**（`2020 D` v2） | `2020 D` 根因返工独立复审 | 1/1 (100%) | **89.20**（+9.00） | **0**（4→0） | **1/1 (100%)** | 复审通过（W3 终态 2/4） | 四项高危全部在源码与数学层清零，独立红队评 `准国一`（PDF 与 705 处 OMML Word 双达标） |
| **Wave 4**（迭代 4 独立对抗 6.5） | A×1、B×1、C×1、D×1、E×1（5 篇全题型） | 5/5 (100%) | **85.40** | **1.00** | 2/5 (40%) | **3/5 (60.0%)** | **`2016 A`（90.40/0H）**、**`2022 C`（89.10/0H）**、**`2022 E`（86.45/0H，首过 E 题）**首轮达标；`2014 D` 与 `2016 B` 暴露未入账实体计数与 Word 细节并驱动迭代 5 至 7 彻底修补 |
| **Wave 5**（迭代 6 至 7 完整版） | B×1、C×1、D×1（3 篇） | 3/3 (100%) | **87.17** | **0.67** | **3/3 (100%)** | **2/3 (66.7%)** | **`2015 D`（91.75/0H）**与 **`2014 C`（89.75/0H）** 首轮双格式直接达标；`presentation_ai` 升至 **90.33**，真实 Word COM 可交率升至 **100%**；`2015 B` 驱动迭代 8 补齐 Probe 8 与 B 题五重防伪审查 |
| **Wave 6**（迭代 8 B 题攻坚） | B×3（`2018 B`、`2014 B`、`2011 B`） | 3/3 (100%) | **91.89** | **0.00** | **3/3 (100%)** | **3/3 (100.0%)** | **`2018 B`（92.48/0H，全批 30 篇最高分，18 表 Excel 零物理违约）**、**`2014 B`（92.40/0H）**、**`2011 B`（90.80/0H）**三篇覆盖离散调度、三维几何与城市路网三大 B 题子型全部 90+ 一次过国一线，实现 A 至 E 全五题型稳定达标 |
| **Wave 7**（迭代 9 工艺与 3D 升级） | A×1、B×1（`2014 A`、`2012 B`） | 2/2 (100%) | **87.02** | **0.50** | **2/2 (100%)** | **1/2 (50.0%)** | **`2014 A`（91.08/0H，`准国一`，纯正文 30 页、4 幅 3D 月面与轨迹图、7 项工艺全过）**；`2012 B`（82.95/1H，国二上，纯正文 27.3 页、5 项工艺过）真实暴露立面遮阳单调方向误用、3D 引线穿过坐标轴标及 Word 短表跨页拆断，随即驱动迭代 9.5 补齐全部共性防护 |

*\*注：Wave 3 三篇（`2015 C`/`2016 C`/`2018 A`）经迭代 5 `Iter5-WordPolish` 重出并通过 Word COM 逐页真渲染目检清零全部瑕疵，连同 `2020 D` v2 独立复审，Wave 3 四篇 Word 全部可提交。*

- **迭代 5 至 9.5 固化成果（面向全批 30 篇独立盲测实证修订）**：
  1. 新增 `scripts/verify_modeling_integrity.py`（八大端到端探针：AST 硬编码窗与核心函数漏调、连续超参暗绑消融、跨阶段 `u_c` 照抄与下界违背、跨表文动态计数冲突、正文未入账实体总计数 `UNLEDGERED_ENTITY_COUNT`、`STALE_RESULT_TIMESTAMPS`、`HARDCODED_ZERO_VIOLATION`、`ZERO_DUAL_BOUND_CSV` 及 `integrity_manifest.json` 契约），在返工前 `2020 D` 四项高危、`2014 D` 未入账计数 `79`、`2015 B` 硬编码零越界与 `2015 D` 零对偶下界行上 100% 精准命中，在其余真实健康盲测论文上实测 `0.0%` 误杀；
  2. 经 Microsoft Word COM 真实渲染逐页目检连续五轮精修 `scripts/cumcm_build_paper.py`（修复空 OMML 虚线框、`page_break_before` 消除空白第二页、`\text{\eqref{}}` 解析、`\Else` 与 `\State \Return` 保留及 `WORD_ALGO_EMPTY_BRANCH`、`longtable` 控制区剥离及 `WORD_LONGTABLE_CONTROL_LEAK`、`<w:br/>` 防撕裂及 `WORD_JUSTIFY_SOFT_BREAK`、OMML `\top` 与 `\substack` 垂直堆叠映射、规范 `<m:d>` 原生可伸缩左大括号联立方程组、无框双列表右对齐公式编号、内容感知非均匀宽列与多符号拆分防裁切、`<w:keepNext/>` 消除孤表头、孤立合计行及短表与算法框跨页拆断、真上标升序压缩引用、Unicode 真负号 `−`、修复 `id(cell._tc)` 指针复用、附录标题去重与净场 `ai_declaration.docx` 同步科学计数校验），推动 Wave 5 至 Wave 7 真实 Word 可交率达到连续 **`8/8 (100.0%)`**；
  3. 迭代 9 与 9.5 全面实现国赛七项核心专业工艺：消色差黑白 ISO 5807 逻辑流程图引擎（`MONO_LOGIC_PALETTE`、标准菱形“是”与“否”双出口及 `FLOWCHART_RAINBOW_OVERUSE` 告警）、单列三列纵向符号表（`NOTATION_DUAL_COL_CRAMPED` 硬拦截）、左大括号联立方程组（`EQ_COMMA_PACKED` 告警）、相邻浮动体不少于 80 汉字定量解读（`FLOAT_CLUSTER_THIN_PROSE`）、纯正文 25 至 30 页计量（`body_pages` 与 `BODY_PAGES_SHORT`）、六维显隐性约束对照表及物理单调性与全分支覆盖核验、出版级 3D 绘图工具集（`setup_cumcm_3d_ax`、`plot_3d_surface_with_contours`、`plot_3d_curve_with_droplines`、`annotate_3d_detail`、`add_3d_zoom_inset`、`Axes3D` 边距防裁与 `CALLOUT_OVER_3D_LABEL` 及 `ARROW_OVER_3D_LABEL` 碰撞检测）；
  4. 独立对抗阶段 6.5 启用后的 Wave 4 至 Wave 7 共 13 篇全五题型首轮达标率达 **`9/13 (69.2%)`**（均分 **`87.55`**），最新迭代 6 至 9（Wave 5 至 Wave 7 共 8 篇）达 **`6/8 (75.0%)`**、均分 **`88.90`**、真实 Word 可交率 **`8/8 (100.0%)`**；终态质量验证：`scripts/test_auditors_negative.py` 全绿通过 **`238/238 PASSED`**，子 Skill 与母体 `audit_skill_purity.py` 均达成 **`Errors: 0 | Warnings: 0`**，`SKILL.md` 严格控制在 5,975 / 6,000 字符内。
