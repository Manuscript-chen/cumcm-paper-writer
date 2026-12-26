# 国赛论文全局配图核心规则：双轨协同、正向视觉文法与双模式协议

> **常驻核心层（严格控制在 4,000 字符以内）**：统一约束 A 至 E 五类题型的双轨出图分工、正向视觉文法及 SciFigureStudio 双模式协议。制图细则、多工具衔接与可编辑交付见 [figure-craft-and-delivery.md](./figure-craft-and-delivery.md)，阶段实操见 [stage-05-dual-track-figures-and-scifigure.md](./pipeline/stage-05-dual-track-figures-and-scifigure.md)。

---

## 一、双轨出图分工与双模式开关（常驻核心）

全篇配图（约 10 至 26 幅）按媒介与职责拆分为**双轨协作**（现实场景优先复用赛题原图、自有实拍或免版权真图，默认不调用 AI 扩散生图伪造实拍与示意图件）：

1. **轨道 A（科学数据图主力，占 65% 至 80%）**：由模型求解数值驱动，统一经 `scripts/cumcm_plot_kit.py` 的 `load_verified_ledger()` 绑定 `verified_ledger.json`（禁止脚本硬编码假数组），调用出版画幅函数（宽 5.2 至 8.0 英寸）或按需衔接 `modelviz-skill` 模板适配，经 `save_cumcm_fig()` 同步导出 `figures/final/`（600 DPI 彩灰稿与矢量 PDF）和 `figures/editable/`（未转曲 `.svg` 与原生可拆改 `.pptx`）。
2. **轨道 B（思路、算法、机理与架构矢量图，占 10% 至 25%）**：由 `scripts/scifigure_bridge.py` 驱动，对接 SciFigureStudio（只读加载单风格包 `cumcm`、查询本地 Bioicons 与开源素材索引、导出画布 JSON 并联动 MCP 工具 `canvas_inspect` 与 `canvas_apply_ops` 微调），离线时自动降级至 `scripts/cumcm_icon_kit.py` 与 `scripts/cumcm_diagram_kit.py`，交付 `.svg`、`.pptx`、`.drawio` 原生可拆改源件。
3. **双模式开关（`figure_mode = auto` 与 `figure_mode = human`）**：
   - **`human`（人机协同介入模式，交互默认）**：完成三份画前文档与待确认单后强制停顿（返回 `awaiting_human_selection`），待用户勾选骨架与素材并写入 `drafts/refs/user_selection.md` 后再导入工作台或执行渲染。
   - **`auto`（纯 AI 全自动模式，无人值守或用户明确免选）**：同样完整生成三份画前文档，按结构契合度、包含简洁度、阅读路径、画幅比例与灰度对比度自动择优写入合规 `drafts/refs/user_selection.md`（标注 `"mode": "auto"`、明确授权说明与选型理由），并直出 `cumcm` 画布 JSON 与渲染交付包。
   - **同等质量铁律**：两种模式均须完整产出三份画前文档、`drafts/refs/user_selection.md`、`drafts/visual_audit_log.md`、原生可编辑源件并经 `scripts/audit_cumcm_paper.py` 验收，唯一差异仅在于是否在画前文档后停顿等待人工勾选。

---

## 二、正向视觉文法（常驻核心）

### 1. 真刊版式先行、视觉主导与五种非嵌套包含法
动笔前先从同域真实发表的顶刊原图或经真刊验证的成熟版式库检索 2 至 3 张优美版式并目视拆解，锁定成熟几何骨架后按赛题适配改造。全图纯白留白 `≥ 55%`、具象视觉几何 `≥ 65%`、短锚标贴附图元，远离浅底色条多行文字卡片墙。模块包含按逻辑择一：① **横向或纵向分区**；② **留白与对齐的无框分组**（组内距约组间距的 `1/2` 至 `1/3`）；③ **细分隔线**（`0.5–0.75 pt` 浅灰线）；④ **主副面板并列**（标号 `a`、`b`、`c`）；⑤ **外置局部放大与细引导线**。**硬约束**：带完整描边的容器至多一层；浅色分区底面内部零卡片边框。

### 2. 微尺度精绘、实体分流与 200% 放大核验
1. **印幅与微标尺**：对照单栏 `89 mm`、A4 `154 mm`、通栏 `183 mm` 固定 `≤ 3` 档字号（正文 `≥ 6 pt`、国赛目标 `≥ 7 pt`、刻度 `≥ 5 pt`）与 `3` 档线宽（均 `≥ 0.25 pt`），统一光影朝向，精细矢量优先路径构造避内叠描边框；
2. **实体四轨分流**：三维结构、地图与实拍取真实坐标或真图源；标准学科符号取同家族开源矢量并目视核对；机理与工程剖面按“物理边界载体、内部微结构分室、活性界面与学科标记”三层深描；`< 25 mm` 辅标精简或外置放大；
3. **先骨架后微精修与 200% 复核**：先定宏观骨架与数据图再分批精绘核心微区；初稿后抽检 2 至 3 个核心微区做 200% 放大核验（结构真实性、三层深度、微标尺统一、内部净空），完成 1 轮定点修正。

### 3. 其余六条核心正向文法
① **唯一视觉锚点与具体对象**（随赛题变化，不堆砌空洞占位线框）；② **消色差墨线优先与高语义点色**（`≥ 80%` 白底炭墨，解释文字裸排白底、模块仅用中性灰白，2 至 3 支高对比油墨仅涂数据与流向，拒绝粉彩网页卡片墙）；③ **可信连续数据纹理**（高密曲线、等值场与分布）；④ **全篇风格统一与轻盈字重**（仅面板标加粗，其余常规体）；⑤ **留白与引导线分组**；⑥ **人眼对标真刊审美先于机械绿灯**。

---

## 三、SciFigureStudio 四步协同协议与板块摘要

1. **定底层框架（`stage="plan"`）**：给出 1 至 3 套候选框架，留存结构参考至 `drafts/refs/<图号>/structure/`（拦截复制 `examples/`），产出 **`drafts/01_structure_reference_gallery.md`** 与 **`drafts/03_figure_logic_and_spatial_plan.md`**（不含纸面方位词的纯逻辑清单、四列空间映射表与主次辅层级计划）。
2. **检索同域视觉素材（`stage="retrieve"`）**：调用 SciFigureStudio 本地素材库（Bioicons、标本、线性图标、CC0 实拍）与 `scripts/cumcm_icon_kit.py`，分类存至 `drafts/refs/<图号>/visual/`（每张核心示意图至少 4 项），产出 **`drafts/02_visual_reference_gallery.md`**；`human` 模式在此停顿，`auto` 模式依评分规则自动择优。
3. **单风格包导入画布与交付**：按统一素材 JSON 写入 **`drafts/refs/user_selection.md`**，传入单风格包 **`cumcm`** 经 `scripts/scifigure_bridge.py` 导出画布导入 JSON 与 `canvas_apply_ops` 操作队列（或直接渲染 `figures/final/` 与 `figures/editable/`）。
4. **板块分布与核验索引**：板块零、二、五原则 0 幅，板块一 1 至 2 幅，板块三 8 至 18 幅，板块四 2 至 4 幅；全图登记于 `figure_sources.json`，自查实录记入 `drafts/visual_audit_log.md`，细则见 [figure-craft-and-delivery.md](./figure-craft-and-delivery.md)。
