# cumcm-paper-writer

面向全国大学生数学建模竞赛（CUMCM，覆盖 A 至 E 全部五类题型）的通用全流程建模求解、双轨科研配图、XeLaTeX 与原生可编辑 Word 双通道成稿及独立对抗审校 Agent Skill。

## 核心架构与特性

1. **六阶段端到端自动化建模与写稿流水线**：
   - 覆盖真实文献检索与原表核验（阶段一）、深度破题与数据陷阱排查（阶段二）、数学机理与优化建模推导（阶段三）、可复现代码求解与一致性校验（阶段四）、双轨科研配图与原生可编辑源件交付（阶段五），以及固定模板自动编译、自动化终检与独立对抗复核返工（阶段六与阶段 6.5）；
   - 通过 [cumcm_pipeline_init.py](./scripts/cumcm_pipeline_init.py) 维护阶段状态文件与单一数值来源账本（`verified_ledger.json`），支持断点续跑、数据三线表自动导出（含自动数学负号与规范科学计数法）与跨阶段硬校验。
2. **求解期端到端一致性核验引擎（防“正文、代码、表格各写一套”）**：
   - [verify_modeling_integrity.py](./scripts/verify_modeling_integrity.py) 内置六大程序化探针，在求解与成稿阶段自动拦截：① 子问题脚本绕过核心算法模块改用硬编码坐标窗；② 连续超参数暗绑第二鲁棒机制导致消融混杂；③ 跨阶段点估计变动但耦合不确定度照抄上游或违背分量下界；④ 明细三线表实际分类频数与正文或汇总表宣称计数冲突；⑤ 正文高确信度全量实体计数未入账编造；⑥ 求解自检清单（`integrity_manifest.json`）标称同口径或有限差分失败；
   - 强制提交用源码目录 `04_code/` 零外部技能依赖、零本机私有路径，可在清空环境变量的干净环境中一键独立复现。
3. **双轨配图、黑白流程、出版级 3D 与双模式协同**：
   - 轨道 A 数据图由 [cumcm_plot_kit.py](./scripts/cumcm_plot_kit.py) 提供学术配色、600 DPI 彩灰双稿、非转曲矢量 SVG、原生可编辑图表 PPTX，并支持**出版级 3D 科研绘图**（白或微灰背板网格与优选视角 `setup_cumcm_3d_ax`、光照着色曲面叠底面等高线投影 `plot_3d_surface_with_contours`、3D 曲线垂直落线与底面阴影 `plot_3d_curve_with_droplines`、3D 投影引线白底防撞标注 `annotate_3d_detail` 及角落局部放大插图 `add_3d_zoom_inset`），内置 `check_mpl_collisions` 拦截碰撞、曲线穿字、等高线重复标签、邻柱侵入、深底文字 WCAG 对比度与原始双连字符；
   - 轨道 B 思路与算法流程图由 [scifigure_bridge.py](./scripts/scifigure_bridge.py)、[cumcm_diagram_kit.py](./scripts/cumcm_diagram_kit.py) 与 [render_cumcm_figure.py](./scripts/render_cumcm_figure.py) 驱动，**默认采用极简黑白或消色差学术风格**（深炭黑线框、纯白或极浅灰底，全图至多允许 1 支低饱和点色标示关键终点），规范支持**圆角起止框、矩形步骤框、带“是”与“否”出口的菱形判断框、平行四边形输入输出框与圆柱参数框**；只读对接本机 SciFigureStudio 与离线内置矢量库自动回退，支持 `auto` 与 `human` 双模式，硬性检查印刷字号不低于 7 pt、零连线穿字与物理因果拓扑。
4. **国赛固定模板双通道成稿（主交付 PDF 与可编辑原生 OMML Word）**：
   - [templates/cumcm.cls](./templates/cumcm.cls) 与 [templates/cumcm_template.tex](./templates/cumcm_template.tex) 严格遵循国赛规范：无目录、无独立结论章、一页独立高密度摘要、纯正文目标 25 至 30 页（总页数通常 28 至 35 页）、单列纵向三线符号表（超页用 `longtable`）、联立方程左大括号框合、相邻图表间不少于 80 字定量机理解读、必含 AI 工具使用声明、图题在下表题在上、标准三线表与内核级文献引用升序压缩；
   - [cumcm_build_paper.py](./scripts/cumcm_build_paper.py) 支持 `build-latex`、`build-word` 与 `build-all`：纯 Python 与 `lxml` 生成原生可编辑 Word 公式（`<m:oMath>` 与 `<m:oMathPara>`）、跨页自动重复表头三线表（`<w:tblHeader/>` 与 `<w:keepNext/>`）、内容感知自适应列宽、上标升序压缩引文与独立 `ai_declaration.docx`，并经 `audit_word_docx` 自动拦截空公式单元、算法空分支与原始代码残留。
5. **阶段 6.5 独立对抗红队复核与全套确定性审计**：
   - 为消除同上下文确认偏误，阶段 6.5 强制启动全新上下文的只读独立对抗审稿子代理，按八项穿透清单对原题、代码、PDF 全页与 Word 实景渲染做独立核查，检出高危项必须回退源头修复并增量复核确认清零；
   - [audit_cumcm_paper.py](./scripts/audit_cumcm_paper.py) 覆盖摘要单页、符号双向一致、账本与文献溯源、三线表与附录文件实盘存在性、中间稀疏页、去 AI 味表达与代码零外链审计；[test_auditors_negative.py](./scripts/test_auditors_negative.py) 含超过两百项正反对照回归测试，并通过 [audit_skill_purity.py](./scripts/audit_skill_purity.py) 零报错零警告纯度验收。

## 目录结构

```text
cumcm-paper-writer/
├── SKILL.md                                # 六阶段全流程总入口与核心规范路由
├── references/
│   ├── pipeline/                           # 阶段一至阶段六及集成映射规范文档
│   ├── sections/                           # 摘要、问题重述、假设符号、建模、验证、评价与附录分节规范
│   ├── problem-types/                      # A 至 E 五类题型差异化建模与图表范式
│   ├── global-format-and-latex.md          # 国赛版式与 XeLaTeX 排版规范
│   ├── global-language-and-style.md        # 中文数模学术语体与去 AI 味规范
│   ├── global-figure-rules.md              # 双轨配图文法与视觉审计核心约束
│   ├── figure-craft-and-delivery.md        # 制图工艺与原生可编辑交付细则
│   ├── global-table-rules.md               # 三线表六要点与数值溯源规则
│   ├── global-review-gates.md              # 交稿前综合核验与阶段 6.5 独立对抗复核流程
│   ├── sample-registry.md                  # 观察样本、回归样本与隔离独立测试样本登记清单
│   └── validation-record.md                # 通用底线核对、脚本例外审查与历轮实测记录
├── scripts/
│   ├── cumcm_pipeline_init.py              # 工程初始化、阶段验签与三线表自动导出工具
│   ├── verify_modeling_integrity.py        # 六大端到端代码、账本、表格与误差一致性探针
│   ├── scifigure_bridge.py                 # SciFigureStudio 只读桥接与双模式方案规划脚本
│   ├── cumcm_plot_kit.py                   # 600 DPI 科学数据图引擎与多维视觉碰撞审计器
│   ├── cumcm_diagram_kit.py                # 出版级矢量架构与机理图绘制工具包
│   ├── cumcm_icon_kit.py                   # 开源矢量图标与缩略构件工具包
│   ├── render_cumcm_figure.py              # 600 DPI 矢量渲染、灰度与遮字拓扑审计脚本
│   ├── cumcm_build_paper.py                # XeLaTeX 与原生 OMML Word 双通道编译构建器
│   ├── audit_cumcm_paper.py                # 国赛论文 LaTeX、PDF、账本、文献与源码综合审计器
│   ├── audit_skill_purity.py               # Skill 文档、模板与脚本纯度审计器
│   └── test_auditors_negative.py           # 正反对照回归测试套件
├── templates/                              # 国赛 XeLaTeX 类文件与论文模板
├── assets/                                 # 开源矢量图标资源
└── examples/                               # 通用示范配图与可编辑源文件样例
```

## 快速命令示例

```bash
# 1. 初始化国赛论文工程（指定题型 A 至 E 与配图模式 auto 或 human）
python scripts/cumcm_pipeline_init.py init --project-dir project_root --type A --figure-mode auto

# 2. 阶段四运行端到端代码、账本与表格一致性校验
python scripts/verify_modeling_integrity.py verify project_root

# 3. 阶段五按自动或协同模式规划配图并与 SciFigureStudio 对接
python scripts/scifigure_bridge.py plan-and-select --project-dir project_root --mode auto

# 4. 阶段六一键编译国赛 PDF 与原生可编辑 Word 双产物并运行全量终检
python scripts/cumcm_build_paper.py build-all --project-dir project_root --allow-auto-figure

# 5. 运行全流程契约验签、回归单测与纯度审计
python scripts/cumcm_pipeline_init.py verify project_root --up-to 6
python scripts/test_auditors_negative.py
python scripts/audit_skill_purity.py .
```

## License

MIT
