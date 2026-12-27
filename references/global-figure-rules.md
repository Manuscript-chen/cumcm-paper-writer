# 国赛论文全局配图核心规则：双轨协同、正向视觉文法与双模式协议

> **常驻核心层（严格控制在 4,000 字符以内）**：统一约束 A 至 E 五类题型的双轨出图、正向视觉文法及双模式协议。工艺细则见 [figure-craft-and-delivery.md](./figure-craft-and-delivery.md)，阶段实操见 [stage-05-dual-track-figures-and-scifigure.md](./pipeline/stage-05-dual-track-figures-and-scifigure.md)。

---

## 一、双轨出图分工与双模式开关

全篇配图（10 至 26 幅）拆分为**双轨协作**（现实场景优先复用题图、实拍或免版权真图，不用 AI 扩散伪造实拍与图件）：

1. **轨道 A（科学数据图，65% 至 80%）**：由 `scripts/cumcm_plot_kit.py` 的 `load_verified_ledger()` 绑定 `verified_ledger.json`（禁硬编码数组），选出版画幅（5.2 至 8.0 英寸）或衔接 `modelviz-skill`，经 `save_cumcm_fig()` 同步输出 `figures/final/`（600 DPI 彩灰稿与 PDF）与 `figures/editable/`（未转曲 `.svg`、原生 `.pptx`）。
   - **出版级 3D 科研图规范**：涉及三维构型、双变量响应曲面、三维帕累托前沿、三维轨迹或地形高程场时，主动高质量运用 3D 科研图，严禁扁平 2D 敷衍替代；落实五要素：① 白或微灰背板网格与优选视角（`setup_cumcm_3d_ax`）；② 光照曲面叠底面等高线投影 `contourf`（`plot_3d_surface_with_contours`）或 3D 曲线配垂直落线阴影（`plot_3d_curve_with_droplines`）；③ 关键极值、鞍点与微间隙用 3D 投影引线加白底防撞框（`annotate_3d_detail`）；④ 关键局部微结构配角落 2D 或 3D 放大插图（`add_3d_zoom_inset`）；⑤ 经 `check_mpl_collisions` 核查标注零重叠出界。
2. **轨道 B（思路、算法与架构图，10% 至 25%）**：由 `scripts/scifigure_bridge.py` 只读对接 SciFigureStudio（加载 `cumcm` 包、检索本地开源素材、联动 MCP `canvas_inspect` 与 `canvas_apply_ops`），离线降级至 `scripts/cumcm_icon_kit.py` 与 `scripts/cumcm_diagram_kit.py`，交付 `.svg`、`.pptx`、`.drawio` 原生源件。
   - **黑白逻辑风格与标准判断框**：国赛思路图与算法流程图重在逻辑与分支控制而非色彩多样，默认**极简黑白或消色差风格**（深炭黑线框、纯白或极浅灰底，全图至多 1 支低饱和点色标关键终点，严禁彩色卡片墙）；含条件判定或迭代回环时规范用**圆角起止框**、**矩形步骤框**、**标“是”与“否”出口的菱形判断框**、**平行四边形输入输出框**与**圆柱参数框**。
3. **双模式开关（`auto` 与 `human`）**：`human`（默认）在三份画前文档后停顿（`awaiting_human_selection`），待用户写入 `drafts/refs/user_selection.md` 后再渲染；`auto` 完整生成三文档并依结构、简洁、路径、比例与灰度对比评分择优写入确认单（`"mode": "auto"`）直出。两者均产出全套可编辑源件与 `drafts/visual_audit_log.md`，经 `scripts/audit_cumcm_paper.py` 验收。

---

## 二、正向视觉文法（常驻核心）

### 1. 真刊版式先行、视觉主导与五种非嵌套包含法
动笔前先从同域真实发表的顶刊原图或经真刊验证的成熟版式库检索 2 至 3 张优美版式并目视拆解，锁定成熟几何骨架后按赛题适配改造。全图纯白留白 `≥ 55%`、具象视觉几何 `≥ 65%`、短锚标贴附图元，远离浅底色条多行文字卡片墙。模块包含按逻辑择一：① **横向或纵向分区**；② **留白与对齐的无框分组**（组内距约组间距的 `1/2` 至 `1/3`）；③ **细分隔线**（`0.5–0.75 pt` 浅灰线）；④ **主副面板并列**（标号 `a`、`b`、`c`）；⑤ **外置局部放大与细引导线**。**硬约束**：带完整描边的容器至多一层；浅色分区底面内部零卡片边框。

### 2. 微尺度精绘、实体分流与 200% 放大核验
1. **印幅与微标尺**：对照单栏 `89 mm`、A4 `154 mm`、通栏 `183 mm` 固定 `≤ 3` 档字号（正文 `≥ 6 pt`、国赛目标 `≥ 7 pt`、刻度 `≥ 5 pt`）与 `3` 档线宽（均 `≥ 0.25 pt`），统一光影朝向，精细矢量优先路径构造避内叠描边框；
2. **实体四轨分流**：三维结构、地图与实拍取真实坐标或真图源；标准学科符号取同家族开源矢量并目视核对；机理与工程剖面按“物理边界载体、内部微结构分室、活性界面与学科标记”三层深描；`< 25 mm` 辅标精简或外置放大；
3. **先骨架后微精修与 200% 复核**：先定宏观骨架与数据图再分批精绘核心微区；初稿后抽检 2 至 3 个核心微区做 200% 放大核验（结构真实性、三层深度、微标尺统一、内部净空），完成 1 轮定点修正。

### 3. 其余六条核心正向文法
① **唯一视觉锚点与具体对象**（随赛题变化，不堆砌空洞占位线框）；② **消色差墨线优先与克制点色**（流程图默认黑白消色差、至多 1 支低饱和点色标关键终点；数据图以白底炭墨配 2 至 3 支低饱和高对比油墨，拒绝粉彩卡片墙）；③ **可信连续数据纹理**（高密曲线、等值场、3D 响应面与分布）；④ **全篇风格统一与轻盈字重**（仅面板标加粗，其余常规体）；⑤ **留白与引导线分组**；⑥ **人眼对标真刊审美先于机械绿灯**。

---

## 三、SciFigureStudio 四步协同协议与图文互配

1. **定骨架（`stage="plan"`）**：出 1 至 3 套候选框架，存参考至 `drafts/refs/<图号>/structure/`（拦截复制 `examples/`），产 `drafts/01_structure_reference_gallery.md` 与 `drafts/03_figure_logic_and_spatial_plan.md`（无纸面方位词逻辑清单与四列空间映射表）。
2. **检素材（`stage="retrieve"`）**：调本地素材库（Bioicons、标本、线性图标、CC0 实拍）与 `scripts/cumcm_icon_kit.py`，存至 `drafts/refs/<图号>/visual/`（核心图至少 4 项），产 `drafts/02_visual_reference_gallery.md`；`human` 停顿待选，`auto` 评分择优。
3. **单风格包交付**：按统一素材 JSON 写 `drafts/refs/user_selection.md`，以单风格包 `cumcm` 经 `scripts/scifigure_bridge.py` 导出画布 JSON 与 `canvas_apply_ops` 队列（或直出 `figures/final/` 与 `figures/editable/`）。
4. **板块分布与图文间隔铁律**：板块零、二、五 0 幅，板块一 1 至 2 幅，板块三 8 至 18 幅，板块四 2 至 4 幅；严守“表前引出、图前定位，表后解规律、图后析机理”，任意两幅图、两张表或一图一表间须间隔不少于 80 汉字实质定量与机理解读，严禁堆叠；全图登记 `figure_sources.json`，自查记入 `drafts/visual_audit_log.md`，细则见 [figure-craft-and-delivery.md](./figure-craft-and-delivery.md)。
