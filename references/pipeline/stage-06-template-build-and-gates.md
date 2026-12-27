# 阶段六：国赛固定模板一键成稿、合规终检与材料打包规范

> **阶段定位**：国赛官方电子提交的唯一主成品为 **PDF（`main.pdf`）**。本阶段将前序产出的正文文稿、三线表、双轨高清插图、核实文献与数值清单装配至国赛固定 LaTeX 模板，默认执行 `build-latex` 完成 XeLaTeX 双编直出 `main.pdf` 与自动合规终检，随后强制启动**阶段 6.5 独立对抗红队八项穿透复核与强制返工环**（确认 `High = 0` 且机器终检 `0 ERRORS | 0 WARNINGS`）后再打包提交；仅在参赛队确需 `.docx` 二次编辑稿时按需调用可选 `build-word` 或 `build-all`。终检全部规则基线见 [global-review-gates.md](../global-review-gates.md)。

---

## 一、国赛固定模板选型与目录约定

按参赛队交付偏好选择以下固定模板形态之一（均强制遵循匿名要求：电子版论文无封面承诺书、无编号专用页、无目录、首页独立呈现题目与摘要关键词）：

| 模板形态 | 适用场景 | 模板来源与环境参数 | 结构要点 |
| :--- | :--- | :--- | :--- |
| **内置标准 LaTeX（`cumcm` 模式，默认）** | 追求稳定单主文件与国奖校准版式 | 内置 `templates/cumcm.cls`（脚本自动复制到工程目录） | A4 页、四号黑体居中中文一级标题、小四宋体正文、独立首页、booktabs 三线表、`\aideclaration` |
| **官方分章 LaTeX（`cumcmthesis` 模式）** | 沿用官方多章拆分工程协作 | 外部目录经 `--official-tpl-dir` 或 `CUMCM_OFFICIAL_TPL_DIR` 传入 `cumcmthesis.cls` | 须启用 `\documentclass[withoutpreface]{cumcmthesis}` 去除承诺书与编号页，按 `chapter/*.tex` 顺序通过 `\input` 组织 |
| **标准 Word 同步版（`build-word`，可选辅助）** | 仅当参赛队需要 `.docx` 二次编辑稿或独立 AI 说明 Word 时按需导出，不作 PDF 路径强制项 | 由 `scripts/cumcm_build_paper.py` 直接解析 `main.tex`（自动展开 `\input`）或结构化 JSON 生成 | 严格对齐国赛 Word 标准：A4、25 mm 页边距、黑体三号居中题目、黑体四号居中摘要与一级标题、宋体小四 1.25 倍行距、原生 OMML 公式、三线表顶置表题、居中插图底置图题、独立首页分页、附带 `ai_declaration.docx` |

---

## 二、跨副本与跨模板安全块同步（`latex-copy-block-sync`）

当队员维护多份论文副本，或需把参考版本中的某个三线表、插图浮动体、公式组形式同步至当前主稿时，遵循 `latex-copy-block-sync` 安全原则：
1. **先比较差异再动手**：检查目录与内部文件修改时间并比对两份主文件差异，辨明参考版究竟修改了哪一维度，避免把旧版已淘汰的数据或未规范术语回退覆盖当前主稿；
2. **按标签配对与数值指纹校验**：以 `\label{tab:...}` 或 `\label{fig:...}` 配对目标块而非行号；替换表格前先比对两边提取出的小数与整数指纹集合，指纹不一致则停止替换并核实数据源；
3. **保内容换形式与倒序替换**：默认保留当前主稿已补全单位的 `\caption{...}`，仅替换表结构或浮动排布，并按文本偏移从后往前写入防止位置错位；
4. **局部编译与目视核查**：替换后对主文件执行两遍 `xelatex` 编译，渲染改动页确认版式对齐且未新增 `Overfull \hbox` 告警。

---

## 三、一键成稿与终检驱动（`scripts/cumcm_build_paper.py`）

### 1. XeLaTeX 双编与自动终检（`build-latex`）

```bash
# 默认内置 cumcm.cls 模板一键编译并自动调用 audit_cumcm_paper.py
python scripts/cumcm_build_paper.py build-latex \
  --project-dir . \
  --tex main.tex \
  --template-mode cumcm \
  --require-editable \
  --refs-ledger verified_refs.json \
  --fig-sources figure_sources.json \
  --ledger verified_ledger.json

# 纯 AI 自动出图模式下追加透传开关
python scripts/cumcm_build_paper.py build-latex \
  --project-dir . \
  --tex main.tex \
  --require-editable \
  --allow-auto-figure

# 使用外部官方 cumcmthesis.cls 分章工程（先设置环境变量 CUMCM_OFFICIAL_TPL_DIR 或传入 --official-tpl-dir）
python scripts/cumcm_build_paper.py build-latex \
  --project-dir . \
  --tex main.tex \
  --template-mode cumcmthesis \
  --require-editable
```

脚本自动完成四项动作并输出 `build_audit_report.json`：
1. 自动就位 `cumcm.cls`（或校验 `cumcmthesis.cls`、`withoutpreface` 匿名选项与 `chapter/*.tex` 引用完整性）；
2. 连续执行两遍 `xelatex -interaction=nonstopmode -halt-on-error`，解析 `.log` 中的编译报错、缺字警告、未定义引用及超宽溢出；
3. 自动调用同目录 `scripts/audit_cumcm_paper.py`（自动探测并安全透传 `--require-editable`、`--allow-auto-figure`、`--ledger`、`--refs-ledger`、`--fig-sources` 等参数）；
4. 如需叠加外部 `shumo-tools-kit` 复核，设置环境变量 `SHUMO_TOOLS_DIR` 后追加 `--run-shumo-tools`，同步执行 `check_tex.py` 与 `pdf_audit.py`。

### 2. 标准 Word 论文与 AI 声明伴随文档一键生成（`build-word`，可选）

```bash
# 从 main.tex（含 \input 分章）或结构化 manuscript.json 一键生成 Word 论文与伴随 AI 说明
python scripts/cumcm_build_paper.py build-word \
  --project-dir . \
  --input main.tex \
  --out-dir word_export
```

产出两份符合官方排版口径的 Word 文件：
- `word_export/main.docx`：完整论文正文（无目录、无承诺书封面、独立首页、三线表自动生成 OOXML 顶底粗线与表头细线、PDF 插图自动 300 DPI 光栅化嵌入、含正文 AI 工具使用声明与 GB/T 7714 参考文献）；
- `word_export/ai_declaration.docx`：独立伴随《人工智能工具使用情况说明》（涵盖参赛基本信息、所用 AI 工具清单三线表、分阶段使用与人工核验明细表、关键交互说明与诚信承诺，可通过 `--ai-meta` 传入定制 JSON）；该声明必须如实反映本题实际发生的建模与写作环节，严禁机械套用通用模板词句（例如无数据附件的纯机理或几何赛题不得套写数据清洗与缺失插补），并与正文 AI 声明逐项一致。

### 3. 双通道全流程一键构建（`build-all`）

```bash
python scripts/cumcm_build_paper.py build-all \
  --project-dir . \
  --tex main.tex \
  --template-mode cumcm \
  --require-editable \
  --refs-ledger verified_refs.json \
  --fig-sources figure_sources.json \
  --ledger verified_ledger.json
```

一次性串联 XeLaTeX 双编、Word 双文档导出、合规终检与支撑材料完整性清点，统一汇总至 `build_audit_report.json`。

---

## 四、终检放行标准与目视复核

`build_audit_report.json` 与最终交付前须全部满足以下条件：
1. **自动核验归零**：`scripts/audit_cumcm_paper.py` 返回退出码 0（`0 ERRORS`），并逐条核查清理全部合理告警（首页摘要字数、图题表题长度、表列小数位一致、中等超宽行与版面留白比例），确保终稿交稿前达成 `0 ERRORS | 0 WARNINGS`；
2. **PDF 纯正文篇幅、版面密度与关键页初检**：使用 `pymupdf` 先行渲染第 1 页、符号表页、核心多图多表页与末页确认——第 1 页仅含题目、摘要与关键词且版面饱满，正文从第 2 页起；核实**纯正文页数**（自“一、问题重述”起至“模型的评价与推广”止，扣除摘要、参考文献与附录）达到 **25 至 30 页**目标区间（含首页、AI 声明、参考文献与精简附录总页数通常为 **28 至 35 页**，合理上界放宽至 40 页不机械截断），且靠推导深度、显隐约束、单列符号表、每图每表实质解读与详尽消融检验充实、零注水；无稀疏空白页与末页孤尾行，无缺字豆腐块与公式表格裁切（全页逐页深度目视审查于阶段 6.5 强制执行）；
3. **Word 双文档打开验证**：使用 Word 或 WPS 打开 `word_export/main.docx` 与 `word_export/ai_declaration.docx` 抽查三线表边框、插图清晰度、页码连续性与段落缩进；
4. **成稿内容真实性、排版硬规与学术表达口径终核**：
   - **单列三线符号表与左大括号联立方程核验**：确认符号说明表采用单列纵向标准三列三线表（`符号`、`含义说明`、`单位`，超单页自然以 `longtable` 重复表头，无左右四列双栏挤排）；确认凡含 2 个及以上联立方程或分段式均采用左大括号 `\left\{\begin{aligned}...\end{aligned}\right.` 或 `\begin{cases}...\end{cases}` 规范框合，无多独立方程逗号同行挤排现象；
   - **每图每表实质解读与禁堆砌核验**：逐节核对是否严守“表前引出、图前定位，表后解规律、图后析机理”，确认任意两幅图、两张表或一图一表之间均间隔不少于 80 汉字的实质性定量分析与机理解读段落，零连续堆叠；
   - **PDF 独立自洽交付律**：赛题要求求解的全部解析式必需参数、完整决策表或关键日程，必须印于 `main.pdf` 正文或附录三线表中（允许紧凑规范排版），确保单凭 PDF 即可完整还原求值，严禁仅外包至 JSON 或 CSV 导致脱离附件无法核验；
   - **全称与比较宣称数组实核律**：正文、摘要与图注凡出现“全部、均最低、严格单调、位于区间之间、压缩至某范围内、峰值为”等绝对化或比较陈述，必须用代码回溯全量未舍入数组逐档校验；若有子档劣于基线或存在逆序例外，须如实披露边界；
   - **严禁泄露内部工作流术语与工具脚本名**：参赛论文正文、摘要、图注、表注与附录表中严禁出现任何技能内部名称、内部环节代称、阶段编号或辅助脚本文件名，全篇只使用规范学术语言与真实模型方法名；
   - **严禁对代码未导出列臆造填数或照抄主模型值**：装配正文三线表与对照表时，每一列数值必须对应阶段四真实计算并导出的输出字段；若对照脚本尚未导出某指标列，须回退阶段四补算后导出，严禁在写作期臆造填数，亦严禁把主模型数值直接照抄至备选模型或对照组列；
   - **严格复核中文倍数与百分比口径**：逐句核对摘要与正文中的增减表述，严格区分“增至 $k$ 倍”（终值与初值之比为 $k$）与“增长 $(k-1)$ 倍”（增量与初值之比为 $k-1$），以及“百分点”与“相对变化率”的差异，杜绝倍数口径多算或混用；
5. **转入阶段 6.5 独立对抗红队复核签收**：自动终检通过仅代表进入独立对抗审查的准入关口，必须完成第五节全新上下文独立对抗红队八项穿透复核、返工修复与增量确认 `High = 0` 后，方可标记 `stage_06` 完成并打包交稿。

---

## 五、阶段 6.5：独立对抗红队复核与强制返工环

**核心架构铁律**：作者自身在同一对话上下文中的自检存在严重确认偏误，**不足以作为终稿放行依据**。在 `build-latex` 与 `scripts/audit_cumcm_paper.py` 达成 `0 ERRORS | 0 WARNINGS` 后、正式交付前，按运行环境能力执行独立对抗红队复核：

- **独立子代理强制模式（环境支持 `invoke_subagent` 等子代理能力时必选）**：必须启动一个**全新上下文的只读独立对抗审稿子代理**，仅向其传入原始赛题与附件、`main.pdf`、`main.tex`、`04_code/`、`verified_ledger.json` 与 `verified_refs.json`，**严禁携带作者前序推导上下文**。该子代理专门围绕下表 **8 项穿透拒稿清单**寻找高危拒稿缺陷与关键中危缺陷，输出附定位证据的整改清单。
- **无子代理环境回退模式**：若当前运行环境不支持子代理，必须执行同等 8 项脚本化穿透核查（含清空环境变量复跑、未舍入数组全称宣称核验、逐页 PDF 渲染与附录文件实盘存在性检查）并按冷启动逐项核验清单如实记录命令输出证据。

| 穿透拒稿核查项 | 核心对抗核验动作（完整细则见 [global-review-gates.md](../global-review-gates.md)） | 缺陷回退目标层 |
| :--- | :--- | :--- |
| **1. 原表与文献实源** | 抽核国标与参数表原表列标题、分位数及量纲；核验无 DOI 文献年份、卷期、起止页码及零未读原件错位挂靠 | 文献与审题层或写作层 |
| **2. PDF 全参数自洽** | 核查赛题必求的全部解析式参数、完整决策表或关键日程均已印入 `main.pdf` 正文或附录三线表，单凭 PDF 可还原求值 | 代码层或写作层 |
| **3. 调用图忠实、消融公平与仿真守恒隔离** | 核查跨问推广的核心算法均真实导入调用、多组件按独立开关解耦消融、主备共有容差与超参同口径且仅对紧约束作归因；对仿真、调度与政策评估题额外逐条核验：①实体与流量守恒（进流、服务、出流与库存及在途平衡，严禁多通道重复注入或遗漏实体）；②政策激励对象隔离与跨方案对称性（零激励单元与不可触及群体不可响应，历史对照同类机制对称开启）；⑤最差或负向案例逐单元溯源与全指标无隐瞒（须打印瓶颈单元真实属性并披露全部正向与反向核心指标） | 建模层或代码层 |
| **4. 推导验算、反事实恒等与同口径误差传递** | 逆向代入最优解验算编号方程、核对新推解析式符号与量纲及算法实名；校验灵敏度与蒙特卡洛标称零偏差、未冻结上游超参、耦合误差传递与轮廓闭合；对仿真、调度与政策评估题额外逐条核验：③定理定义域与代码输入域逐参数一致（固定界定理严禁喂入变动均值）；④零干预反事实恒等与零扰动同构蒙特卡洛恒等（差值 `< 10^{-9}`），并排查常量零越界计数与 CSV 对偶下界零值逃逸 | 建模层或代码层 |
| **5. 动态计数与全称宣称对账** | 核验汇总频数由同掩码动态聚合；代码回溯全量未舍入数组逐档校验“全部、均最低、严格单调”等宣称与跨表图同源一致 | 代码层或写作层 |
| **6. 全页渲染、大括号联立、图文间隔与颜色词** | 逐页渲染 `main.pdf` 排查折线穿字、截峰、参考线漏标、等高线低对比、3D 标注重叠出界、黑白流程图规范符号、单列三线符号表、左大括号联立方程、相邻图表间不少于 80 汉字实质解读、纯正文 25 至 30 页充实度、空白孤尾页及正文颜色词与 `color=` 一致 | 绘图层或写作层 |
| **7. 干净环境复跑与零内部泄露** | 清空自定义环境变量独立运行 `04_code/` 复现（零外链导入、审图脚本隔离于 `drafts/`），全篇零校名、路径、内部代号与阶段编号 | 代码层或写作层 |
| **8. 附录文件清单实盘存在性** | 逐条核对论文附录与支撑材料清单所列全部代码、数据及图表文件在磁盘实盘存在、命名一致且非空，且无目录、赛务页与缺 AI 声明 | 代码层或写作层 |

**强制返工与增量复核放行规则**：作者必须对独立对抗审稿检出的**全部高危缺陷（以及关键中危排版、图表与推导缺陷）**按五层归属路由回退源头修复（严禁仅改文字遮掩源头错误），重新双编 XeLaTeX 并重跑 `verify --up-to 6` 与 `scripts/audit_cumcm_paper.py` 至 `0 ERRORS | 0 WARNINGS`；随后交由独立对抗审稿开展增量复核确认 **`High = 0`**，并将完整缺陷、返工动作与复验结论写入 **`drafts/pre_submit_red_team_checklist.md`** 后，方可标记 `stage_06` 为 `done` 并正式交稿。

---

## 六、国赛电子提交与支撑材料打包清单

提交前按竞赛匿名规范清理中间缓存，核对以下文件完整归位（严禁出现学校名称、队员姓名、指导教师或本机私有路径）：

- [ ] **主论文电子版**：`main.pdf`（匿名，无承诺书与编号页，第 1 页为独立摘要页）；如需 Word 提交另附 `word_export/main.docx`；
- [ ] **AI 工具使用说明伴随文件**：`word_export/ai_declaration.docx`（与正文 AI 声明口径完全一致）；
- [ ] **支撑材料压缩包**（逐条与论文附录文件清单实盘核对存在且非空）：
  - `code/`：全部自包含、清空环境变量可独立复现的纯净求解、检验与绘图源码（不含开发期 `drafts/audit_plots.py` 或外部技能路径依赖）及运行说明；
  - `data/`：清洗后的中间数据、核心结果表与 `verified_ledger.json`；
  - `figures/editable/`：全部自制图原生可编辑源文件（`.svg`、`.pptx`、`.drawio`），以及 `figure_sources.json`；
  - `docs/`：核实文献清单 `verified_refs.json`、视觉自查实录 `drafts/visual_audit_log.md`、交稿前红队自检清单 `drafts/pre_submit_red_team_checklist.md` 与终检报告 `build_audit_report.json`。
