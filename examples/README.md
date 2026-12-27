# 国赛论文写作与可视化标杆示例目录

本目录收录通过 `scripts/cumcm_plot_kit.py`、`scripts/cumcm_diagram_kit.py` 与 `scripts/render_cumcm_figure.py` 实测生成并通过全部几何碰撞、原生可编辑与视觉自检的标杆样例，完整覆盖 **A、B、C、D、E 五类题型**主力科学数据图、领域具象化场景轨迹图、内嵌领域微图元的扁平哑光矢量技术路线图与 XeLaTeX 排版构件集。

## 一、五类题型标杆科学数据图与场景图（全含矢量 PDF、600 DPI 彩稿、灰度稿，并在 `editable/` 同步提供未转曲 `.svg` 与原生可拆改 `.pptx`）

| 题型 | 文件名 | 展示视觉形态 | 对应工具函数 |
| :--- | :--- | :--- | :--- |
| **A 题** | `demo_A_spacetime_contour.*` | 1D 直接标注径向剖面曲线 + 2D 时空场阈值等值线云图 | `plot_profile_and_spacetime()` |
| **B 题** | `demo_B_geometry_region.*` | 等比例二维目标扇区、保证接收圆与质量候选域几何图 | `plot_geometric_regions()` |
| **B 题** | `demo_B_stacked_ablation.*` | 水平堆叠动作时间消融分解条形图（段内白字直标） | `plot_stacked_ablation()` |
| **C 题** | `demo_C_sync_dispatch.*` | 三行共享横轴同步调度图（功率、SOC 上下界、阶梯电价） | `plot_sync_dispatch()` |
| **C 题** | `demo_C_evsi_ladder.*` | 四级信息价值 EVSI 阶梯连线图（零箭穿文字、带 Oracle 基准线） | `plot_evsi_waterfall()` |
| **C 题** | `demo_C_param_heatmap.*` | 二维分位参数网格热力图（原生着色 PPTX 表、带最优点与基准点） | `plot_param_grid_heatmap()` |
| **D 题** | `demo_D_global_zoom_gantt.*` | 全局安排加赤陶虚线局部放大时频甘特图 | `plot_global_zoom_gantt()` |
| **D 题** | `demo_D_bound_convergence.*` | 水平逐步收紧上界条形图加末三步上下界收敛折线双联图（零标签截断） | `plot_bound_convergence()` |
| **E 题** | `demo_E_eval_quadrant.*` | 业务四象限分级散点图 + 核心评价指标组合权重条形图 | `plot_eval_quadrant_and_weights()` |
| **通用 3D 响应曲面** | `demo_3d_surface_callouts.*` | 浅灰透明三背板 + 柔光 3D 曲面与底面等高线投影 + 精准 `proj3d` 引线落线 + 2D 局部放大插图 | `setup_cumcm_3d_ax()` + `plot_3d_surface_with_contours()` + `annotate_3d_detail()` + `add_3d_zoom_inset()` |
| **通用 3D 轨迹与前沿** | `demo_3d_geometry_inset.*` | 三维帕累托曲线与可行点云 + 底面阴影与垂直落线 + 膝点精准标注与 2D 权衡放大窗 | `setup_cumcm_3d_ax()` + `plot_3d_curve_with_droplines()` + `annotate_3d_detail()` + `add_3d_zoom_inset()` |
| **通用场景具象化** | `demo_scene_trajectory.*` | 参照 `mplbasketball` 学术排版与 FIBA 28m×15m 标准场线、渐隐时序轨迹及开源矢量轮廓（`mdi:run-fast`、`mdi:basketball`） | `add_scene_context()` + `draw_entity_marker()` + `cumcm_icon_kit.py` |

## 二、国赛默认黑白逻辑流程图与矢量示意图交付包

- `demo_flowchart_mono_logic.*`（主推默认样式，同步提供 `editable\demo_flowchart_mono_logic.{svg,pptx,drawio}`）：消色差黑白学术逻辑流程图，规范采用圆角起止框、平行四边形输入输出框、圆柱参数数据库、双菱形判断框（独立顶点引出并标注“是”“否”）及单点深墨蓝核心求解框；
- `demo_roadmap/final/`：`fig_roadmap_demo.pdf`（矢量直插 XeLaTeX）、`fig_roadmap_demo.png`（600 DPI 彩稿，采用无衬线现代字体 + 60-30-10 浅灰轨道 + 同套 MIT `tabler` 统一线宽矢量图标）、`fig_roadmap_demo_gray.png`（黑白去色检视图）、`fig_roadmap_demo_masked.png`（遮字检视图：遮掉全部文字后仍可从雷达、交集圆、搜索路径与凸包图标辨识空间定位与覆盖递进关系）；
- `demo_roadmap/editable/`：`fig_roadmap_demo.pptx`（原生形状与完整箭标双页可拆卸工作台）、`fig_roadmap_demo.drawio`（保留折线拐点自动跟随源文件）、`fig_roadmap_demo.svg`（组件分组矢量图）。
- `assets/icons/`：通过 `scripts/cumcm_icon_kit.py` 联网缓存的开源免版权 SVG 图标库与 `manifest.json` 授权溯源清单。

## 三、LaTeX 排版代码片段集

- [latex_snippets_ABCD.tex](./latex_snippets_ABCD.tex)：收录国赛高频排版构件——双图 `minipage` 并排、跨页 `longtable` 符号表、带 `threeparttable` 齐边表注的三线策略对照表、定理证明环境与三线算法伪代码。
