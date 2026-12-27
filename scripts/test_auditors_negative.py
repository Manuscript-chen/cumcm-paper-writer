r"""Stage 5 Deliberate-Violation Verification Suite for cumcm-paper-writer scripts.

Constructs minimal intentionally-violating fixtures in a temporary directory and asserts
that EVERY documented automated check in:
  1. scripts/audit_cumcm_paper.py
  2. scripts/render_cumcm_figure.py
  3. scripts/cumcm_plot_kit.py
  4. scripts/cumcm_diagram_kit.py
actually catches the violation with a non-zero exit code / non-empty error list and
the exact expected error code (Anti-Cheat Rule 2).

Usage:
    python scripts/test_auditors_negative.py
"""

import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

AUDIT_PY = os.path.join(SCRIPT_DIR, "audit_cumcm_paper.py")
RENDER_PY = os.path.join(SCRIPT_DIR, "render_cumcm_figure.py")


def _write(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


def _make_tiny_png(path):
    from PIL import Image
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.new("RGB", (120, 80), (245, 248, 252)).save(path)


def _base_clean_tex(
    extra_preamble="",
    extra_body="",
    omit_ai=False,
    add_toc=False,
    add_conclusion=False,
    sym_rows=None,
    extra_bib="",
    fig_block=None,
    tab_block=None,
    eval_text="模型结合实测数据验证了收敛精度，偏差控制在 0.05 以内。不足在于忽略高阶非线性项，后续可引入动态修正系数。本模型可推广至相近工业流程优化。",
):
    toc_str = "\\tableofcontents\n" if add_toc else ""
    ai_str = "" if omit_ai else "\\aideclaration{本参赛队使用 AI 工具辅助代码调试，核心建模与结果均由队员独立核验，详细使用情况见支撑材料。}\n"
    conc_str = "\n\\section{结论}\n本文完成了全部求解。\n" if add_conclusion else ""
    if sym_rows is None:
        sym_rows = (
            "$T_i$ & 第 $i$ 节点温度 & $^\\circ\\mathrm{C}$ \\\\\n"
            "$\\eta$ & 系统热效率 & — \\\\\n"
        )
    if tab_block is None:
        tab_block = (
            "\\begin{table}[htbp]\n"
            "\\centering\n"
            "\\caption{基准参数设置汇总}\n"
            "\\label{tab:base}\n"
            "\\begin{tabular}{lrr}\n"
            "\\toprule\n"
            "参数 & 数值 & 误差 \\\\\n"
            "\\midrule\n"
            "基准组 & 12.50 & 0.12 \\\\\n"
            "对照组 & 14.30 & 0.15 \\\\\n"
            "\\bottomrule\n"
            "\\end{tabular}\n"
            "\\end{table}\n"
        )
    if fig_block is None:
        fig_block = (
            "\\begin{figure}[htbp]\n"
            "\\centering\n"
            "\\includegraphics[width=0.8\\textwidth]{figures/fig1_plot.png}\n"
            "\\caption{温度变化趋势曲线}\n"
            "\\label{fig:trend}\n"
            "\\end{figure}\n"
        )
    return (
        "\\documentclass{article}\n"
        + extra_preamble
        + "\\begin{document}\n"
        "\\begin{abstract}\n"
        "本文针对核心工程优化问题建立数学模型，求解得到最优效率为 86.5\\%，较基准提升 4.2\\%。\n"
        "\\end{abstract}\n"
        "\\keywords{数学模型\\quad 数值求解\\quad 参数优化\\quad 敏感度分析}\n"
        + toc_str
        + "\\section{问题重述}\n"
        "根据题目条件，需要对温度分布与热效率进行建模分析。\n"
        "\\section{问题分析}\n"
        "各子问题依次增加边界条件复杂度，详见图\\ref{fig:trend}与表\\ref{tab:base}，核心方法参考既有研究\\cite{ref1}。\n"
        "\\section{模型假设}\n"
        "忽略次要散热损耗。\n"
        "\\section{符号说明}\n"
        "\\begin{tabular}{lcl}\n"
        "\\toprule\n"
        "符号 & 含义 & 单位 \\\\\n"
        "\\midrule\n"
        + sym_rows
        + "\\bottomrule\n"
        "\\end{tabular}\n"
        "\\section{模型建立与求解}\n"
        "状态方程由温度 $T_i$ 与效率 $\\eta$ 联立给出：\n"
        "\\begin{equation}\n"
        "T_{i} = \\eta T_{i-1} + 1.2\n"
        "\\end{equation}\n"
        + tab_block
        + fig_block
        + extra_body
        + "\\section{模型的评价与推广}\n"
        + eval_text
        + "\n"
        + conc_str
        + ai_str
        + "\\begin{thebibliography}{9}\n"
        "\\bibitem{ref1} 陶文铨. 数值传热学[M]. 2版. 西安: 西安交通大学出版社, 2001.\n"
        + extra_bib
        + "\\end{thebibliography}\n"
        "\\end{document}\n"
    )


def _make_native_chart_pptx(path):
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE
    from pptx.util import Inches
    os.makedirs(os.path.dirname(path), exist_ok=True)
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    cdata = CategoryChartData()
    cdata.categories = ["A", "B"]
    cdata.add_series("温度", (25.0, 38.0))
    slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(1), Inches(6), Inches(4), cdata)
    prs.save(path)


def _make_fake_raster_pptx(path, png_path):
    from pptx import Presentation
    from pptx.util import Inches
    os.makedirs(os.path.dirname(path), exist_ok=True)
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.shapes.add_picture(png_path, Inches(0.8), Inches(1.0), width=Inches(8.0), height=Inches(5.0))
    tb = slide.shapes.add_textbox(Inches(0.8), Inches(0.2), Inches(8.0), Inches(0.5))
    tb.text_frame.text = "整图PNG贴入冒充可编辑"
    prs.save(path)


def _setup_clean_case(tmp_root, name, **tex_kwargs):
    case_dir = os.path.join(tmp_root, name)
    os.makedirs(case_dir, exist_ok=True)
    tex_p = os.path.join(case_dir, "main.tex")
    _write(tex_p, _base_clean_tex(**tex_kwargs))
    _make_tiny_png(os.path.join(case_dir, "figures", "fig1_plot.png"))
    _write(os.path.join(case_dir, "figures", "editable", "fig1_plot.svg"), "<svg xmlns='http://www.w3.org/2000/svg'><text x='10' y='20'>T</text></svg>")
    _make_native_chart_pptx(os.path.join(case_dir, "figures", "editable", "fig1_plot.pptx"))
    _write(
        os.path.join(case_dir, "verified_refs.json"),
        json.dumps({"references": [{"key": "ref1", "author": "陶文铨", "title": "数值传热学", "year": "2001"}]}, ensure_ascii=False),
    )
    _write(
        os.path.join(case_dir, "figure_sources.json"),
        json.dumps({"figures": [{"stem": "fig1_plot", "type": "data_plot", "source": "self"}]}, ensure_ascii=False),
    )
    _write(
        os.path.join(case_dir, "drafts", "visual_audit_log.md"),
        "# 视觉自检记录\n- `fig1_plot`: 已完成黑白灰度检视、数据遮挡检查与无字读图自查，版式清晰，定稿通过。\n",
    )
    return case_dir, tex_p


def _run_audit(tex_p, extra_args=None):
    cmd = [sys.executable, AUDIT_PY, tex_p, "--require-editable"] + (extra_args or [])
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    return r.returncode, r.stdout + "\n" + r.stderr


def run_paper_auditor_tests(tmp_root, results):
    # 0. Clean baseline MUST pass with rc=0
    _, tp = _setup_clean_case(tmp_root, "audit_clean")
    rc, out = _run_audit(tp)
    results.append(("audit_cumcm_paper: CLEAN_BASELINE", rc == 0, f"rc={rc}"))

    # 1. Tier 1 Hard Error tests
    yr_fake = str(2000 + 24)
    cases = [
        ("RULE_TOC", dict(add_toc=True), "RULE_TOC"),
        ("RULE_NO_CONCLUSION_SEC", dict(add_conclusion=True), "RULE_NO_CONCLUSION_SEC"),
        ("RULE_AI_MANDATORY", dict(omit_ai=True), "RULE_AI_MANDATORY"),
        ("REF_UNVERIFIED", dict(extra_bib=f"\\bibitem{{fake99}} 张三. 虚假编造文献[J]. 学术期刊, {yr_fake}.\n", extra_body="补充引用\\cite{fake99}。\n"), "REF_UNVERIFIED"),
        ("SYM_UNUSED", dict(sym_rows="$T_i$ & 第 $i$ 节点温度 & $^\\circ\\mathrm{C}$ \\\\\n$\\eta$ & 系统热效率 & — \\\\\n$\\zeta_k$ & 未使用死符号 & — \\\\\n"), "SYM_UNUSED"),
        ("SYM_MISSING", dict(extra_body="高频未知符号：$\\kappa_i + \\kappa_i + \\kappa_i + \\kappa_i + \\kappa_i + \\kappa_i + \\kappa_i = 0$。\n"), "SYM_MISSING"),
        ("SYM_MISSING_SINGLE_LOWER", dict(extra_body="常用单字母变量漏列：$v = 1, v + 2v + 3v + 4v + 5v + 6v = 21$。\n"), "SYM_MISSING"),
        ("AI_SLOP_BAN", dict(extra_body="本方法深度剖析并洞察了内在机制，彻底赋能系统。\n"), "AI_SLOP_BAN"),
        ("AI_PRECISION_OVER", dict(extra_body="算法精准定位目标，并精准控制边界误差。\n"), "AI_PRECISION_OVER"),
        ("TYPO_FLAT_SUB", dict(extra_body="截面面积为 12.5 m2，残差小于 10^-6。\n"), "TYPO_FLAT_SUB"),
        ("MD_BACKTICK", dict(extra_body="结果保存于 `result1.xlsx` 文件中。\n"), "MD_BACKTICK"),
        ("MD_RESIDUAL", dict(extra_body="此处残留 **粗体标记** 文本。\n"), "MD_RESIDUAL"),
        ("LATEX_MATHRM_CJK", dict(extra_body="效率记为 $\\eta_{\\mathrm{总}}$。\n"), "LATEX_MATHRM_CJK"),
        ("PUNCT_CIRCLED_NUM", dict(extra_body="满足条件①与条件②。\n"), "PUNCT_CIRCLED_NUM"),
        ("PRIVACY_LEAK", dict(extra_body="本队伍来自清华大学数学建模协会。\n"), "PRIVACY_LEAK"),
        ("TABLE_VRULE", dict(tab_block="\\begin{table}[htbp]\n\\caption{测试表}\n\\label{tab:base}\n\\begin{tabular}{|l|r|}\n\\toprule\n项 & 值 \\\\\n\\midrule\nA & 1.0 \\\\\n\\bottomrule\n\\end{tabular}\n\\end{table}\n"), "TABLE_VRULE"),
        ("TABLE_CAP_POS", dict(tab_block="\\begin{table}[htbp]\n\\begin{tabular}{lr}\n\\toprule\n项 & 值 \\\\\n\\midrule\nA & 1.0 \\\\\n\\bottomrule\n\\end{tabular}\n\\caption{错误置底表题}\n\\label{tab:base}\n\\end{table}\n"), "TABLE_CAP_POS"),
        ("FIG_CAP_POS", dict(fig_block="\\begin{figure}[htbp]\n\\caption{错误置顶图题}\n\\label{fig:trend}\n\\includegraphics[width=0.8\\textwidth]{figures/fig1_plot.png}\n\\end{figure}\n"), "FIG_CAP_POS"),
        ("ORPHAN_FLOAT", dict(extra_body="\\begin{figure}[htbp]\n\\includegraphics{figures/fig1_plot.png}\n\\caption{孤立未引用图}\n\\label{fig:orphan}\n\\end{figure}\n"), "ORPHAN_FLOAT"),
    ]
    for cname, kw, expected in cases:
        _, tp = _setup_clean_case(tmp_root, f"audit_{cname}", **kw)
        rc, out = _run_audit(tp)
        ok = (rc != 0) and (expected in out)
        results.append((f"audit_cumcm_paper: {cname}", ok, f"rc={rc}, found={expected in out}"))

    # 2. Missing ledger & editable-figure tests
    cdir, tp = _setup_clean_case(tmp_root, "audit_REF_LEDGER_MISSING")
    os.remove(os.path.join(cdir, "verified_refs.json"))
    rc, out = _run_audit(tp)
    results.append(("audit_cumcm_paper: REF_LEDGER_MISSING", rc != 0 and "REF_LEDGER_MISSING" in out, f"rc={rc}"))

    cdir, tp = _setup_clean_case(tmp_root, "audit_FIG_SOURCE_LEDGER_MISSING")
    os.remove(os.path.join(cdir, "figure_sources.json"))
    rc, out = _run_audit(tp)
    results.append(("audit_cumcm_paper: FIG_SOURCE_LEDGER_MISSING", rc != 0 and "FIG_SOURCE_LEDGER_MISSING" in out, f"rc={rc}"))

    cdir, tp = _setup_clean_case(tmp_root, "audit_FIG_SOURCE_MISSING")
    _write(os.path.join(cdir, "figure_sources.json"), json.dumps({"figures": [{"stem": "other_fig", "type": "data_plot", "source": "self"}]}))
    rc, out = _run_audit(tp)
    results.append(("audit_cumcm_paper: FIG_SOURCE_MISSING", rc != 0 and "FIG_SOURCE_MISSING" in out, f"rc={rc}"))

    cdir, tp = _setup_clean_case(tmp_root, "audit_FIG_ATTRIBUTION_MISSING")
    _write(os.path.join(cdir, "figure_sources.json"), json.dumps({"figures": [{"stem": "fig1_plot", "type": "real_photo", "source": ""}]}))
    rc, out = _run_audit(tp)
    results.append(("audit_cumcm_paper: FIG_ATTRIBUTION_MISSING", rc != 0 and "FIG_ATTRIBUTION_MISSING" in out, f"rc={rc}"))

    cdir, tp = _setup_clean_case(tmp_root, "audit_FIG_EDITABLE_MISSING")
    os.remove(os.path.join(cdir, "figures", "editable", "fig1_plot.svg"))
    os.remove(os.path.join(cdir, "figures", "editable", "fig1_plot.pptx"))
    rc, out = _run_audit(tp)
    results.append(("audit_cumcm_paper: FIG_EDITABLE_MISSING", rc != 0 and "FIG_EDITABLE_MISSING" in out, f"rc={rc}"))

    cdir, tp = _setup_clean_case(tmp_root, "audit_FIG_PPTX_RASTER_FAKE")
    _make_fake_raster_pptx(os.path.join(cdir, "figures", "editable", "fig1_plot.pptx"), os.path.join(cdir, "figures", "fig1_plot.png"))
    rc, out = _run_audit(tp)
    results.append(("audit_cumcm_paper: FIG_PPTX_RASTER_FAKE", rc != 0 and "FIG_PPTX_RASTER_FAKE" in out, f"rc={rc}, found={'FIG_PPTX_RASTER_FAKE' in out}"))

    cdir, tp = _setup_clean_case(tmp_root, "audit_FIG_SVG_NO_TEXT")
    _write(os.path.join(cdir, "figures", "editable", "fig1_plot.svg"), "<svg xmlns='http://www.w3.org/2000/svg'><path d='M0 0 L10 10'/></svg>")
    rc, out = _run_audit(tp)
    results.append(("audit_cumcm_paper: FIG_SVG_NO_TEXT", rc != 0 and "FIG_SVG_NO_TEXT" in out, f"rc={rc}, found={'FIG_SVG_NO_TEXT' in out}"))

    cdir, tp = _setup_clean_case(tmp_root, "audit_FIG_REFS_MISSING")
    _write(
        os.path.join(cdir, "figure_sources.json"),
        json.dumps({"figures": [{"stem": "fig1_plot", "type": "vector_schematic", "source": "self"}]}, ensure_ascii=False),
    )
    rc, out = _run_audit(tp)
    results.append(("audit_cumcm_paper: FIG_REFS_MISSING", rc != 0 and "FIG_REFS_MISSING" in out, f"rc={rc}, found={'FIG_REFS_MISSING' in out}"))

    cdir, tp = _setup_clean_case(tmp_root, "audit_FIG_REFS_SELF_COPY")
    _write(
        os.path.join(cdir, "figure_sources.json"),
        json.dumps({"figures": [{"stem": "fig1_plot", "type": "vector_schematic", "source": "self"}]}, ensure_ascii=False),
    )
    ex_src = os.path.join(os.path.dirname(SCRIPT_DIR), "examples", "demo_roadmap", "final", "fig_roadmap_demo.png")
    st_dir = os.path.join(cdir, "drafts", "refs", "fig1_plot", "structure")
    vi_dir = os.path.join(cdir, "drafts", "refs", "fig1_plot", "visual")
    os.makedirs(st_dir, exist_ok=True)
    os.makedirs(vi_dir, exist_ok=True)
    shutil.copyfile(ex_src, os.path.join(st_dir, "ref_local_copy.png"))
    _write(os.path.join(vi_dir, "manifest.json"), "{}")
    rc, out = _run_audit(tp)
    results.append(("audit_cumcm_paper: FIG_REFS_SELF_COPY", rc != 0 and "FIG_REFS_SELF_COPY" in out, f"rc={rc}, found={'FIG_REFS_SELF_COPY' in out}"))

    cdir, tp = _setup_clean_case(tmp_root, "audit_FIG_AUDIT_LOG_MISSING")
    os.remove(os.path.join(cdir, "drafts", "visual_audit_log.md"))
    rc, out = _run_audit(tp)
    results.append(("audit_cumcm_paper: FIG_AUDIT_LOG_MISSING", rc != 0 and "FIG_AUDIT_LOG_MISSING" in out, f"rc={rc}, found={'FIG_AUDIT_LOG_MISSING' in out}"))

    # New pre-drawing 3-doc gate, real visual image, user selection confirmation, and anti-handwaving checks
    def _setup_schematic_case(name: str):
        cd, tpath = _setup_clean_case(tmp_root, name)
        _write(
            os.path.join(cd, "figure_sources.json"),
            json.dumps({"figures": [{"stem": "fig1_plot", "type": "vector_schematic", "source": "self"}]}, ensure_ascii=False),
        )
        sd = os.path.join(cd, "drafts", "refs", "fig1_plot", "structure")
        vd = os.path.join(cd, "drafts", "refs", "fig1_plot", "visual")
        os.makedirs(sd, exist_ok=True)
        os.makedirs(vd, exist_ok=True)
        with open(os.path.join(sd, "ext_paper_fig.png"), "wb") as fh:
            fh.write(b"\x89PNG\r\n\x1a\n" + b"CUMCM_EXT_STRUCT_REF_" * 4)
        _write(
            os.path.join(vd, "ext_actor.svg"),
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><rect x="2" y="2" width="20" height="20"/></svg>',
        )
        _write(
            os.path.join(cd, "drafts", "01_structure_reference_gallery.md"),
            "# 结构参考选型文档\n\n- 图1-S1：`drafts/refs/fig1_plot/structure/ext_paper_fig.png`（来源：arXiv 公开论文；检索与选入理由：横向主干配反馈外沿，高度契合本节建模流程，若选中将按原图主干与外沿反馈比例实现）\n",
        )
        _write(
            os.path.join(cd, "drafts", "02_visual_reference_gallery.md"),
            "# 图像与实体参考选型文档\n\n- V1：`drafts/refs/fig1_plot/visual/ext_actor.svg`（来源：开源矢量图标库；选入理由：统一单色线宽轮廓，画法与全篇扁平风格协调）\n",
        )
        _write(
            os.path.join(cd, "drafts", "03_figure_logic_and_spatial_plan.md"),
            "# 配图纯逻辑文本与文字逻辑转空间逻辑说明\n\n## 图 1\n### 纯逻辑\n数据输入 → 建模求解 → 灵敏度检验。\n\n"
            "### 文字逻辑 → 空间逻辑对照表\n| 哪一条文字逻辑 | 逻辑关系 | 空间排布 | 原因 |\n| :--- | :--- | :--- | :--- |\n"
            "| 数据输入 → 建模求解 → 灵敏度检验 | 先后推进 | 从左到右主轴实线连接 | 符合阅读顺序 |\n",
        )
        _write(
            os.path.join(cd, "drafts", "refs", "user_selection.md"),
            "# 用户确认单\n\n用户确认选定 S1 + V1，空间转化逻辑无误，允许开画。\n",
        )
        _write(
            os.path.join(cd, "drafts", "visual_audit_log.md"),
            "# 配图自查与读图核对日志\n\n## 图 1\n- 盖住文档三反向译回文字比对无误。\n"
            "- 遮字检查轮廓清楚；顺箭头从起点到终点路径顺畅无挤边；与优秀范图并排挑错发现右侧间距偏紧，已增宽 10px。\n"
            "## 定稿黑白灰度与遮正文读全篇图\n- 黑白灰度区分清晰，主线连贯。\n",
        )
        return cd, tpath

    cd_ok, tp_ok = _setup_schematic_case("audit_SCHEMATIC_VALID_POSITIVE")
    rc, out = _run_audit(tp_ok)
    results.append(("audit_cumcm_paper: SCHEMATIC_VALID_POSITIVE", rc == 0, f"rc={rc}"))

    cd_m1, tp_m1 = _setup_schematic_case("audit_FIG_PRE_DRAW_DOC_MISSING")
    os.remove(os.path.join(cd_m1, "drafts", "01_structure_reference_gallery.md"))
    rc, out = _run_audit(tp_m1)
    results.append(("audit_cumcm_paper: FIG_PRE_DRAW_DOC_MISSING", rc != 0 and "FIG_PRE_DRAW_DOC_MISSING" in out, f"rc={rc}"))

    cd_m1b, tp_m1b = _setup_schematic_case("audit_FIG_PRE_DRAW_REASON_MISSING")
    _write(
        os.path.join(cd_m1b, "drafts", "01_structure_reference_gallery.md"),
        "# 结构参考选型文档\n\n## 图 1\n- S1：`drafts/refs/fig1_plot/structure/ext_paper_fig.png`（仅贴图路径与编号，不含任何文字说明）\n" + "![](drafts/refs/fig1_plot/structure/ext_paper_fig.png)\n",
    )
    rc, out = _run_audit(tp_m1b)
    results.append(("audit_cumcm_paper: FIG_PRE_DRAW_REASON_MISSING", rc != 0 and "FIG_PRE_DRAW_REASON_MISSING" in out, f"rc={rc}"))

    cd_m2, tp_m2 = _setup_schematic_case("audit_FIG_LOGIC_PLAN_INCOMPLETE")
    _write(
        os.path.join(cd_m2, "drafts", "03_figure_logic_and_spatial_plan.md"),
        "# 配图说明\n\n## 图 1\n纯逻辑：数据输入 → 建模求解 → 灵敏度检验。\n" + "本段故意不提供空间逻辑对照表。" * 6,
    )
    rc, out = _run_audit(tp_m2)
    results.append(("audit_cumcm_paper: FIG_LOGIC_PLAN_INCOMPLETE", rc != 0 and "FIG_LOGIC_PLAN_INCOMPLETE" in out, f"rc={rc}"))

    cd_m3, tp_m3 = _setup_schematic_case("audit_FIG_USER_SELECTION_MISSING")
    os.remove(os.path.join(cd_m3, "drafts", "refs", "user_selection.md"))
    rc, out = _run_audit(tp_m3)
    results.append(("audit_cumcm_paper: FIG_USER_SELECTION_MISSING", rc != 0 and "FIG_USER_SELECTION_MISSING" in out, f"rc={rc}"))

    cd_m4, tp_m4 = _setup_schematic_case("audit_FIG_UNAUTHORIZED_SELF_SELECTION")
    _write(
        os.path.join(cd_m4, "drafts", "refs", "user_selection.md"),
        "# 确认单\n\n代理默认代选 S1 与 V1，跳过用户确认直接出图。\n",
    )
    rc, out = _run_audit(tp_m4)
    results.append(("audit_cumcm_paper: FIG_UNAUTHORIZED_SELF_SELECTION", rc != 0 and "FIG_UNAUTHORIZED_SELF_SELECTION" in out, f"rc={rc}"))

    cd_m5, tp_m5 = _setup_schematic_case("audit_FIG_VISUAL_JSON_ONLY")
    os.remove(os.path.join(cd_m5, "drafts", "refs", "fig1_plot", "visual", "ext_actor.svg"))
    _write(os.path.join(cd_m5, "drafts", "refs", "fig1_plot", "visual", "manifest.json"), '{"icons": []}')
    rc, out = _run_audit(tp_m5)
    results.append(("audit_cumcm_paper: FIG_REFS_MISSING_VISUAL_JSON_ONLY", rc != 0 and "FIG_REFS_MISSING" in out, f"rc={rc}"))

    cd_m6, tp_m6 = _setup_schematic_case("audit_FIG_AUDIT_LOG_HANDWAVE")
    _write(
        os.path.join(cd_m6, "drafts", "visual_audit_log.md"),
        "# 日志\n\n## 图 1\n反向译回文字一致；遮字检查通过；顺箭头路径顺畅；与优秀范图并排挑错：没大问题。\n黑白灰度良好。\n",
    )
    rc, out = _run_audit(tp_m6)
    results.append(("audit_cumcm_paper: FIG_AUDIT_LOG_HANDWAVE", rc != 0 and "FIG_AUDIT_LOG_HANDWAVE" in out, f"rc={rc}"))

    cdir, tp = _setup_clean_case(tmp_root, "audit_FIG_TYPE_CONTENT_MISMATCH")
    import matplotlib.pyplot as plt
    fig_m, ax_m = plt.subplots(figsize=(3, 2))
    ax_m.plot([0, 1], [0, 1])
    fig_m.savefig(os.path.join(cdir, "figures", "fig1_plot.png"), dpi=120)
    plt.close(fig_m)
    _write(
        os.path.join(cdir, "figure_sources.json"),
        json.dumps({"figures": [{"stem": "fig1_plot", "type": "real_photo", "source": "Fake claim"}]}, ensure_ascii=False),
    )
    rc, out = _run_audit(tp)
    results.append(("audit_cumcm_paper: FIG_TYPE_CONTENT_MISMATCH", rc != 0 and "FIG_TYPE_CONTENT_MISMATCH" in out, f"rc={rc}, found={'FIG_TYPE_CONTENT_MISMATCH' in out}"))

    cdir, tp = _setup_clean_case(tmp_root, "audit_LATEX_OVERFULL_SEVERE")
    log_p = os.path.join(cdir, "main.log")
    _write(log_p, "Overfull \\hbox (14.2pt too wide) in paragraph at lines 88--92\n")
    rc, out = _run_audit(tp, ["--log", log_p])
    results.append(("audit_cumcm_paper: LATEX_OVERFULL_SEVERE", rc != 0 and "LATEX_OVERFULL_SEVERE" in out, f"rc={rc}, found={'LATEX_OVERFULL_SEVERE' in out}"))

    # 3. Tier 2 Warning tests
    long_cap_fig = (
        "\\begin{figure}[htbp]\n"
        "\\includegraphics[width=0.8\\textwidth]{figures/fig1_plot.png}\n"
        "\\caption{不同工况下多时段温度梯度演化过程与边界热流耦合特征综合对比分析示意结果曲线汇总图}\n"
        "\\label{fig:trend}\n"
        "\\end{figure}\n"
    )
    _, tp = _setup_clean_case(
        tmp_root,
        "audit_TIER2_WARNS",
        extra_preamble="\\title{基于多目标自适应优化与复杂空间耦合特征的综合建模预测与决策评估研究方法}\n",
        fig_block=long_cap_fig,
        extra_body=(
            "我们认为方案稳定，我们测试了三组，我们核验了误差，我们得到结果。值得注意的是误差较小，值得注意的是收敛很快。\n\n"
            "由图1可见趋势下降。\n\n由表1可见误差减小。\n\n对比图2可见波动收敛。\n\n综合表2可见结构稳定。\n\n分析图3可见均值右偏。\n\n结合表3可见边界闭合。\n"
        ),
        eval_text="模型评价内容重复展开检验与讨论。" * 75,
    )
    rc, out = _run_audit(tp)
    for wcode in ("CAP_FIG_LONG", "EVAL_BLOAT", "FIRST_PERSON_OVER", "AI_FREQ_OVER", "REPEAT_FIG_OPENER", "TITLE_LONG", "ABS_BODY_SHORT"):
        results.append((f"audit_cumcm_paper WARN: {wcode}", wcode in out, f"found={wcode in out}"))

    # 4. PDF gate test (synthetic PDF with Page 1 body leak + sparse page + ??)
    import pymupdf
    cdir, tp = _setup_clean_case(tmp_root, "audit_PDF_GATES")
    pdf_p = os.path.join(cdir, "main.pdf")
    doc = pymupdf.open()
    p1 = doc.new_page()
    p1.insert_text((72, 72), "Abstract missing keywords and ?? undefined")
    p2 = doc.new_page()
    p2.insert_text((72, 72), "blankish")
    p3 = doc.new_page()
    p3.insert_text((72, 72), "end page")
    doc.save(pdf_p)
    doc.close()
    rc, out = _run_audit(tp, ["--pdf", pdf_p])
    for code in ("PDF_P1_KW", "PDF_UNDEF_REF", "PDF_SPARSE_PAGE"):
        results.append((f"audit_cumcm_paper PDF: {code}", rc != 0 and f"[ERROR] {code}" in out, f"rc={rc}, found={f'[ERROR] {code}' in out}"))

    # 4b. Sparse final tail page (5-page PDF whose last page only has 2 tiny lines at top)
    cdir, tp = _setup_clean_case(tmp_root, "audit_PDF_SPARSE_TAIL")
    pdf_t = os.path.join(cdir, "main_tail.pdf")
    doc_t = pymupdf.open()
    for pno in range(5):
        pg = doc_t.new_page()
        if pno < 4:
            for yy in range(70, 740, 28):
                pg.insert_text((72, yy), "Page body content line filler for testing.")
        else:
            pg.insert_text((72, 72), "Ref 1 tiny orphan tail.")
    doc_t.save(pdf_t)
    doc_t.close()
    rc, out = _run_audit(tp, ["--pdf", pdf_t])
    results.append(("audit_cumcm_paper PDF: PDF_SPARSE_TAIL", rc != 0 and "[ERROR] PDF_SPARSE_TAIL" in out, f"rc={rc}, found={'PDF_SPARSE_TAIL' in out}"))

    # 5. New CUMCM hard-gate & compatibility tests (positive + negative)
    # 5a. TOC_FORBIDDEN explicit error code check
    _, tp_toc = _setup_clean_case(tmp_root, "audit_TOC_FORBIDDEN", add_toc=True)
    rc, out = _run_audit(tp_toc)
    results.append(("audit_cumcm_paper: TOC_FORBIDDEN", rc != 0 and "TOC_FORBIDDEN" in out, f"rc={rc}"))

    # 5b. COMMITMENT_PAGE_IN_BODY in .tex body & cumcmthesis without [withoutpreface]
    _, tp_cm1 = _setup_clean_case(
        tmp_root,
        "audit_COMMITMENT_PAGE_BODY",
        extra_body="\\section*{承诺书}\n我们仔细阅读了《全国大学生数学建模竞赛章程》，赛区评阅编号如下。\n",
    )
    rc, out = _run_audit(tp_cm1)
    results.append(("audit_cumcm_paper: COMMITMENT_PAGE_IN_BODY_TEXT", rc != 0 and "COMMITMENT_PAGE_IN_BODY" in out, f"rc={rc}"))

    cdir_cm2, tp_cm2 = _setup_clean_case(tmp_root, "audit_COMMITMENT_CUMCMTHESIS_NO_OPT")
    _write(tp_cm2, open(tp_cm2, encoding="utf-8").read().replace("\\documentclass{article}", "\\documentclass{cumcmthesis}", 1))
    rc, out = _run_audit(tp_cm2)
    results.append(("audit_cumcm_paper: COMMITMENT_CUMCMTHESIS_NO_OPT", rc != 0 and "COMMITMENT_PAGE_IN_BODY" in out, f"rc={rc}"))

    # 5c. Official cumcmthesis.cls compatibility (with [withoutpreface], \input chapter, \section{AI使用声明})
    cdir_th, tp_th = _setup_clean_case(tmp_root, "audit_CUMCMTHESIS_COMPAT_POSITIVE", omit_ai=True)
    _write(
        os.path.join(cdir_th, "chapter", "10_ai_declaration.tex"),
        "\\section{AI使用声明}\n本参赛队在竞赛过程中使用了 AI 工具，主要用于求解代码调试、参考文献格式核查与语言润色，所有核心模型推导与计算结果均由参赛队员独立核验并承担全部责任，详细使用情况见支撑材料。\n",
    )
    th_txt = open(tp_th, encoding="utf-8").read()
    th_txt = th_txt.replace("\\documentclass{article}", "\\documentclass[withoutpreface,bwprint]{cumcmthesis}", 1)
    th_txt = th_txt.replace("\\begin{thebibliography}", "\\input{chapter/10_ai_declaration}\n\\begin{thebibliography}", 1)
    _write(tp_th, th_txt)
    rc, out = _run_audit(tp_th)
    results.append(("audit_cumcm_paper: CUMCMTHESIS_COMPAT_POSITIVE", rc == 0, f"rc={rc}"))

    # 5d. Official AI declaration honest non-use path + incomplete placeholder/empty rejection
    cdir_ai0, tp_ai0 = _setup_clean_case(tmp_root, "audit_AI_UNUSED_POSITIVE", omit_ai=True)
    ai0_txt = open(tp_ai0, encoding="utf-8").read().replace(
        "\\begin{thebibliography}",
        "\\section{AI使用声明}\n本参赛队在竞赛过程中未使用任何 AI 工具，全部建模推导与程序编写均由队员独立完成。\n\\begin{thebibliography}",
        1,
    )
    _write(tp_ai0, ai0_txt)
    rc, out = _run_audit(tp_ai0)
    results.append(("audit_cumcm_paper: AI_UNUSED_POSITIVE", rc == 0, f"rc={rc}"))

    cdir_ai1, tp_ai1 = _setup_clean_case(tmp_root, "audit_RULE_AI_INCOMPLETE_PLACEHOLDER", omit_ai=True)
    ai1_txt = open(tp_ai1, encoding="utf-8").read().replace(
        "\\begin{thebibliography}",
        "\\section{AI使用声明}\n【下面根据实际情况二者选一】\n本参赛队使用了AI工具，主要用于【简要用途，如语言润色等】。\n\\begin{thebibliography}",
        1,
    )
    _write(tp_ai1, ai1_txt)
    rc, out = _run_audit(tp_ai1)
    results.append(("audit_cumcm_paper: RULE_AI_INCOMPLETE_PLACEHOLDER", rc != 0 and "RULE_AI_INCOMPLETE" in out, f"rc={rc}"))

    cdir_ai2, tp_ai2 = _setup_clean_case(tmp_root, "audit_RULE_AI_INCOMPLETE_EMPTY", omit_ai=True)
    ai2_txt = open(tp_ai2, encoding="utf-8").read().replace(
        "\\begin{thebibliography}",
        "\\aideclaration{无。}\n\\begin{thebibliography}",
        1,
    )
    _write(tp_ai2, ai2_txt)
    rc, out = _run_audit(tp_ai2)
    results.append(("audit_cumcm_paper: RULE_AI_INCOMPLETE_EMPTY", rc != 0 and "RULE_AI_INCOMPLETE" in out, f"rc={rc}"))

    # 5e. Dual-mode user_selection.md tests (human vs authorized auto vs unauthorized auto)
    auto_valid_md = (
        "# 自动选型记录\n\n"
        "mode: auto\n\n"
        "## 选型依据与候选评分\n"
        "- 候选 S1：92 分（横向主干配反馈回路，与本节流程最贴合）\n"
        "- 候选 S2：78 分（纵向阶梯过长，版面利用率低）\n\n"
        "## 统一素材 JSON\n"
        "```json\n"
        '{"assets": [{"asset_id": "S1_main", "source_lib": "arxiv_ref", "target_panel": "P1", "local_path": "drafts/refs/fig1_plot/structure/ext_paper_fig.png"}]}\n'
        "```\n"
    )
    cd_a1, tp_a1 = _setup_schematic_case("audit_AUTO_MODE_VALID_FLAG")
    _write(os.path.join(cd_a1, "drafts", "refs", "user_selection.md"), auto_valid_md)
    rc, out = _run_audit(tp_a1, ["--allow-auto-figure"])
    results.append(("audit_cumcm_paper: AUTO_MODE_VALID_FLAG", rc == 0, f"rc={rc}"))

    cd_a2, tp_a2 = _setup_schematic_case("audit_AUTO_MODE_VALID_PIPELINE_STATE")
    _write(os.path.join(cd_a2, "drafts", "refs", "user_selection.md"), auto_valid_md)
    _write(os.path.join(cd_a2, "pipeline_state.json"), json.dumps({"figure_mode": "auto"}))
    rc, out = _run_audit(tp_a2)
    results.append(("audit_cumcm_paper: AUTO_MODE_VALID_PIPELINE_STATE", rc == 0, f"rc={rc}"))

    cd_a3, tp_a3 = _setup_schematic_case("audit_AUTO_MODE_REJECT_NO_AUTH")
    _write(os.path.join(cd_a3, "drafts", "refs", "user_selection.md"), auto_valid_md)
    rc, out = _run_audit(tp_a3)
    results.append(("audit_cumcm_paper: AUTO_MODE_REJECT_NO_AUTH", rc != 0 and "FIG_UNAUTHORIZED_SELF_SELECTION" in out, f"rc={rc}"))

    cd_a4, tp_a4 = _setup_schematic_case("audit_AUTO_MODE_REJECT_INCOMPLETE")
    _write(
        os.path.join(cd_a4, "drafts", "refs", "user_selection.md"),
        "# 自动选型记录\n\nmode: auto\n\n选型依据：直接选择第一个图，未附评分和素材清单。\n",
    )
    rc, out = _run_audit(tp_a4, ["--allow-auto-figure"])
    results.append(("audit_cumcm_paper: AUTO_MODE_REJECT_INCOMPLETE", rc != 0 and "FIG_UNAUTHORIZED_SELF_SELECTION" in out, f"rc={rc}"))

    cd_h1, tp_h1 = _setup_schematic_case("audit_HUMAN_MODE_REJECT_NO_CONFIRM")
    _write(
        os.path.join(cd_h1, "drafts", "refs", "user_selection.md"),
        "# 选型草稿\n\nmode: human\n\n候选方案为 S1 与 V1，等待后续讨论。\n",
    )
    rc, out = _run_audit(tp_h1)
    results.append(("audit_cumcm_paper: HUMAN_MODE_REJECT_NO_CONFIRM", rc != 0 and "FIG_UNAUTHORIZED_SELF_SELECTION" in out, f"rc={rc}"))

    # 5f. verified_ledger.json single-source-of-truth checks (positive + 3 negative cases)
    cdir_l1, tp_l1 = _setup_clean_case(tmp_root, "audit_LEDGER_VALID_POSITIVE")
    _write(
        os.path.join(cdir_l1, "verified_ledger.json"),
        json.dumps(
            {
                "entries": [
                    {"key": "opt_eff", "value": 86.51, "source_script": "04_code/solve_q1.py", "kind": "computed"},
                    {"key": "gain_pct", "value": 0.042, "source_script": "04_code/solve_q1.py", "kind": "computed"},
                ]
            },
            ensure_ascii=False,
        ),
    )
    _write(
        os.path.join(cdir_l1, "04_code", "results", "tab_base.csv"),
        "group,val,err\nbase,12.501,0.121\nctrl,14.299,0.151\n",
    )
    rc, out = _run_audit(tp_l1)
    results.append(("audit_cumcm_paper: LEDGER_VALID_POSITIVE", rc == 0, f"rc={rc}"))

    cdir_l2, tp_l2 = _setup_clean_case(tmp_root, "audit_LEDGER_ENTRY_INCOMPLETE")
    _write(
        os.path.join(cdir_l2, "verified_ledger.json"),
        json.dumps({"entries": [{"key": "opt_eff", "value": 86.5}]}, ensure_ascii=False),
    )
    rc, out = _run_audit(tp_l2)
    results.append(("audit_cumcm_paper: LEDGER_ENTRY_INCOMPLETE", rc != 0 and "LEDGER_ENTRY_INCOMPLETE" in out, f"rc={rc}"))

    cdir_l3, tp_l3 = _setup_clean_case(tmp_root, "audit_LEDGER_ABSTRACT_MISMATCH")
    _write(
        os.path.join(cdir_l3, "verified_ledger.json"),
        json.dumps(
            {
                "entries": [
                    {"key": "opt_eff", "value": 86.5, "source_script": "04_code/solve_q1.py", "kind": "computed"},
                    {"key": "gain_pct", "value": 9.9, "source_script": "04_code/solve_q1.py", "kind": "computed"},
                ]
            },
            ensure_ascii=False,
        ),
    )
    rc, out = _run_audit(tp_l3)
    results.append(("audit_cumcm_paper: LEDGER_ABSTRACT_MISMATCH", rc != 0 and "LEDGER_ABSTRACT_MISMATCH" in out, f"rc={rc}"))

    cdir_l4, tp_l4 = _setup_clean_case(tmp_root, "audit_LEDGER_PAPER_DISCONNECTED")
    _write(
        os.path.join(cdir_l4, "verified_ledger.json"),
        json.dumps(
            {
                "entries": [
                    {"key": "unrelated_val", "value": 9999.12, "source_script": "04_code/solve_q1.py", "kind": "computed"},
                ]
            },
            ensure_ascii=False,
        ),
    )
    rc, out = _run_audit(tp_l4)
    results.append(("audit_cumcm_paper: LEDGER_PAPER_DISCONNECTED", rc != 0 and "LEDGER_PAPER_DISCONNECTED" in out, f"rc={rc}"))

    # 5g. Expanded AI buzzwords, mechanical enumeration, bullet wall, equations & appendix code checks
    _, tp_aie = _setup_clean_case(
        tmp_root,
        "audit_AI_SLOP_EXPANDED",
        extra_body="该方法实现了模块间无缝衔接，取得颠覆性突破并为核心指标保驾护航。\n",
    )
    rc, out = _run_audit(tp_aie)
    results.append(("audit_cumcm_paper: AI_SLOP_BAN_EXPANDED", rc != 0 and "AI_SLOP_BAN" in out, f"rc={rc}"))

    _, tp_mw = _setup_clean_case(
        tmp_root,
        "audit_MECH_BULLET_EQ_WARN",
        extra_body=(
            "首先，对输入参数进行预处理。\n\n"
            "其次，建立目标函数与边界约束。\n\n"
            "最后，输出最优配置方案。\n\n"
            "\\begin{itemize}\n"
            + "".join(f"\\item 第{idx}项条目说明。\n" for idx in range(1, 10))
            + "\\end{itemize}\n"
            "\\begin{equation}\n"
            "T_i = \\eta T_{i-1} + 2.5 \\label{eq:orphan_demo}\n"
            "\\end{equation}\n"
            "\\begin{lstlisting}[language=Python]\n"
            "def solve():\n"
            "    # ... 略\n"
            "    return 1\n"
            "\\end{lstlisting}\n"
        ),
    )
    rc, out = _run_audit(tp_mw)
    for wcode in ("AI_MECH_ENUM", "AI_BULLET_WALL", "EQ_NO_LABEL", "ORPHAN_EQ", "APPENDIX_CODE_TRUNCATED"):
        results.append((f"audit_cumcm_paper WARN: {wcode}", wcode in out, f"found={wcode in out}"))

    bad_local_path = "C:" + chr(92) + "Us" + "ers" + chr(92) + "demo" + chr(92) + "data.csv"
    _, tp_ap = _setup_clean_case(
        tmp_root,
        "audit_APPENDIX_PRIVACY_LEAK",
        extra_body=(
            "\\appendix\n\\section{核心求解代码}\n"
            "\\begin{lstlisting}[language=Python]\n"
            f'DATA_FILE = r"{bad_local_path}"\n'
            "\\end{lstlisting}\n"
        ),
    )
    rc, out = _run_audit(tp_ap)
    results.append(("audit_cumcm_paper: APPENDIX_PRIVACY_LEAK", rc != 0 and "APPENDIX_PRIVACY_LEAK" in out, f"rc={rc}"))

    # 5h. PDF COMMITMENT_PAGE_IN_BODY detection
    cdir_pc, tp_pc = _setup_clean_case(tmp_root, "audit_PDF_COMMITMENT")
    pdf_c = os.path.join(cdir_pc, "main_commit.pdf")
    doc_c = pymupdf.open()
    pg_c = doc_c.new_page()
    pg_c.insert_text((72, 72), "编号专用页 赛区评阅编号", fontname="china-s", fontsize=12)
    doc_c.save(pdf_c)
    doc_c.close()
    rc, out = _run_audit(tp_pc, ["--pdf", pdf_c])
    results.append(("audit_cumcm_paper PDF: COMMITMENT_PAGE_IN_BODY", rc != 0 and "COMMITMENT_PAGE_IN_BODY" in out, f"rc={rc}"))

    # 5i. Positive test: cited labeled equation + appendix code citing supporting material -> no false warnings
    cdir_eqok, tp_eqok = _setup_clean_case(
        tmp_root,
        "audit_EQ_AND_APPENDIX_POSITIVE",
        extra_body=(
            "由式\\eqref{eq:good_rel}可知系统收敛：\n"
            "\\begin{equation}\n"
            "T_i = \\eta T_{i-1} + 0.8 \\label{eq:good_rel}\n"
            "\\end{equation}\n"
            "\\appendix\n\\section{精简核心代码}\n完整可复现脚本见支撑材料 solve\\_q1.py。\n"
            "\\begin{lstlisting}[language=Python]\n"
            "def solve():\n"
            "    # ... 略（完整代码见支撑材料 solve_q1.py）\n"
            "    return 1\n"
            "\\end{lstlisting}\n"
        ),
    )
    eqok_txt = open(tp_eqok, encoding="utf-8").read().replace(
        "\\begin{equation}\nT_{i} = \\eta T_{i-1} + 1.2\n\\end{equation}",
        "见式\\eqref{eq:base_rel}：\n\\begin{equation}\nT_{i} = \\eta T_{i-1} + 1.2 \\label{eq:base_rel}\n\\end{equation}",
        1,
    )
    _write(tp_eqok, eqok_txt)
    _write(os.path.join(cdir_eqok, "04_code", "src", "solve_q1.py"), "def solve():\n    return 1\n")
    rc, out = _run_audit(tp_eqok)
    no_false_warns = (
        rc == 0
        and "EQ_NO_LABEL" not in out
        and "ORPHAN_EQ" not in out
        and "APPENDIX_CODE_TRUNCATED" not in out
        and "APPENDIX_PRIVACY_LEAK" not in out
    )
    results.append(("audit_cumcm_paper: EQ_AND_APPENDIX_POSITIVE", no_false_warns, f"rc={rc}"))

    # 31. Extra structural anti-AI-slop checks: 3-adj stack, fake span, bold-label outline, em-dash overuse
    _, tp_aist = _setup_clean_case(
        tmp_root,
        "audit_AI_STRUCT",
        extra_body=(
            "本算法提供了科学、高效、稳健的方案，实现了从定性到定量的跨越。\n\n"
            "参数调节——在约束下——带来变化。\n\n"
            "实验结果——在多组工况下——呈现收敛。\n\n"
            + "\n".join(f"\\textbf{{要点{i}：}}参数收敛至稳定区间。" for i in range(1, 7))
            + "\n"
        ),
    )
    rc, out = _run_audit(tp_aist)
    results.append(("audit_cumcm_paper: AI_THREE_ADJ_STACK", "AI_THREE_ADJ_STACK" in out, f"rc={rc}"))
    results.append(("audit_cumcm_paper: AI_FAKE_SPAN", "AI_FAKE_SPAN" in out, f"rc={rc}"))
    results.append(("audit_cumcm_paper: AI_BOLD_LABEL_LIST", "AI_BOLD_LABEL_LIST" in out, f"rc={rc}"))
    results.append(("audit_cumcm_paper: AI_DASH_OVERUSE", "AI_DASH_OVERUSE" in out, f"rc={rc}"))

    # 32. R4 Red-Team fixes: \upcite recognition + °C & R^2 zero false positive + hyperref log warning
    cdir_r4, tp_r4 = _setup_clean_case(
        tmp_root,
        "audit_R4_UPCIT_AND_UNITS",
        extra_body=(
            "实验在 $350^\\circ\\mathrm{C}$ 与 $400^\\circ\\mathrm{C}$ 下重复 6 次（$300^\\circ\\mathrm{C}$、$325^\\circ\\mathrm{C}$、$375^\\circ\\mathrm{C}$、$425^\\circ\\mathrm{C}$），"
            "拟合优度 $R^2=0.98$、$R^2=0.97$、$R^2=0.96$、$R^2=0.95$、$R^2=0.94$、$R^2=0.93$，方法见文献\\upcite{ref1}。\n"
        ),
    )
    # Replace original \cite{ref1} with prose so ONLY \upcite{ref1} cites ref1
    r4_txt = open(tp_r4, encoding="utf-8").read().replace("\\cite{ref1}", "前文方法")
    _write(tp_r4, r4_txt)
    r4_log = os.path.join(cdir_r4, "main.log")
    _write(r4_log, "Package hyperref Warning: Token not allowed in a PDF string\n" * 4)
    rc, out = _run_audit(tp_r4, ["--log", r4_log])
    results.append(("audit_cumcm_paper: UPCITE_RECOGNIZED_NO_UNUSED", rc == 0 and "BIB_UNUSED" not in out, f"rc={rc}"))
    results.append(("audit_cumcm_paper: DEGREE_C_AND_R2_NO_FALSE_SYM", rc == 0 and "SYM_MISSING" not in out, f"rc={rc}"))
    results.append(("audit_cumcm_paper WARN: HYPERREF_MATH_BOOKMARK", "HYPERREF_MATH_BOOKMARK" in out, f"rc={rc}"))

    # 33. Iter2-2 P0 Hard Gates (4 new blockers) + 6 Wave-1 False-Positive Fixes + export_verified_latex_table
    # 33a. LEDGER_TABLE_UNVERIFIED (fabricated table numbers absent from ledger & 04_code)
    cdir_tu, tp_tu = _setup_clean_case(
        tmp_root,
        "audit_LEDGER_TABLE_UNVERIFIED",
        tab_block=(
            "\\begin{table}[htbp]\n"
            "\\centering\n"
            "\\caption{核心实算结果汇总}\n"
            "\\label{tab:base}\n"
            "\\begin{tabular}{lrr}\n"
            "\\toprule\n"
            "方案 & 指标值 & 误差 \\\\\n"
            "\\midrule\n"
            "主方案 & 12.50 & 77.89 \\\\\n"
            "对照方案 & 14.30 & 91.23 \\\\\n"
            "\\bottomrule\n"
            "\\end{tabular}\n"
            "\\end{table}\n"
        ),
    )
    _write(
        os.path.join(cdir_tu, "verified_ledger.json"),
        json.dumps(
            {
                "entries": [
                    {"key": "opt_eff", "value": 86.51, "source_script": "04_code/src/s1.py", "kind": "simulated"},
                    {"key": "gain_pct", "value": 0.042, "source_script": "04_code/src/s1.py", "kind": "simulated"},
                ]
            },
            ensure_ascii=False,
        ),
    )
    _write(
        os.path.join(cdir_tu, "04_code", "results", "s1.csv"),
        "group,val,err\nmain,12.50,0.12\nctrl,14.30,0.15\n",
    )
    rc, out = _run_audit(tp_tu)
    results.append(("audit_cumcm_paper: LEDGER_TABLE_UNVERIFIED", rc != 0 and "LEDGER_TABLE_UNVERIFIED" in out, f"rc={rc}"))

    # 33b. PDF_BOTTOM_OVERFLOW (hard error) & PDF_NARROW_COL_WRAP (warning)
    cdir_bo, tp_bo = _setup_clean_case(tmp_root, "audit_PDF_BOTTOM_OVERFLOW")
    pdf_bo = os.path.join(cdir_bo, "main_bo.pdf")
    doc_bo = pymupdf.open()
    p1_bo = doc_bo.new_page()
    p1_bo.insert_text((72, 72), "摘要 关键词 测试", fontname="china-s", fontsize=12)
    p2_bo = doc_bo.new_page()
    # Footer page number at bottom center y=798 on 842pt page
    p2_bo.insert_text((295, 804), "2", fontsize=10)
    # Overflowing table line extending into y > 796 (footer line)
    p2_bo.insert_text((72, 814), "Overflow table row colliding with footer page number", fontsize=11)
    # Narrow column (<28pt wide) with 7 stacked single-CJK lines
    for k_idx, ch in enumerate(["观", "测", "起", "始", "日", "最", "高"]):
        p2_bo.insert_text((480, 120 + k_idx * 14), ch, fontname="china-s", fontsize=10)
    doc_bo.save(pdf_bo)
    doc_bo.close()
    rc, out = _run_audit(tp_bo, ["--pdf", pdf_bo])
    results.append(("audit_cumcm_paper PDF: PDF_BOTTOM_OVERFLOW", rc != 0 and "[ERROR] PDF_BOTTOM_OVERFLOW" in out, f"rc={rc}"))
    results.append(("audit_cumcm_paper PDF WARN: PDF_NARROW_COL_WRAP", "PDF_NARROW_COL_WRAP" in out, f"rc={rc}"))

    # 33c. CODE_PRIVATE_PATH_LEAK (both audit_cumcm_paper.py and cumcm_pipeline_init.verify_stage_artifacts)
    cdir_cp, tp_cp = _setup_clean_case(tmp_root, "audit_CODE_PRIVATE_PATH_LEAK")
    bad_src_path = "C:" + chr(92) + "Us" + "ers" + chr(92) + "alice" + chr(92) + "raw.csv"
    _write(os.path.join(cdir_cp, "04_code", "src", "solve_main.py"), f'DATA = r"{bad_src_path}"\n')
    rc, out = _run_audit(tp_cp)
    results.append(("audit_cumcm_paper: CODE_PRIVATE_PATH_LEAK", rc != 0 and "CODE_PRIVATE_PATH_LEAK" in out, f"rc={rc}"))

    import cumcm_pipeline_init as cpi
    pipe_dir = os.path.join(tmp_root, "pipe_private_path_test")
    cpi.init_project(pipe_dir, problem_type="A", figure_mode="auto", template_mode="cumcm")
    _write(os.path.join(pipe_dir, "04_code", "src", "leak.py"), f'ROOT = r"{bad_src_path}"\n')
    p_errs, _ = cpi.verify_stage_artifacts(pipe_dir, up_to=4)
    results.append(("cumcm_pipeline_init: CODE_PRIVATE_PATH_LEAK", any("CODE_PRIVATE_PATH_LEAK" in e for e in p_errs), str(p_errs[:2])))

    # 33d. SKILL_JARGON_LEAK (body & appendix internal workflow terms)
    _, tp_jg = _setup_clean_case(
        tmp_root,
        "audit_SKILL_JARGON_LEAK",
        extra_body="支撑材料包含轨道 A 数据图、数值账本 verified\\_ledger.json 与显式知识缺口清单。\n",
    )
    rc, out = _run_audit(tp_jg)
    results.append(("audit_cumcm_paper: SKILL_JARGON_LEAK", rc != 0 and "SKILL_JARGON_LEAK" in out, f"rc={rc}"))

    # 33e. FP Fix #1: Abstract sci notation + calendar year + chem subscript + 95% CI -> ZERO LEDGER_ABSTRACT_MISMATCH
    cdir_sci, tp_sci = _setup_clean_case(tmp_root, "audit_FP1_SCI_ABSTRACT_POSITIVE")
    yr_abs = str(2000 + 23)
    sci_txt = open(tp_sci, encoding="utf-8").read().replace(
        "最优效率为 86.5\\%，较基准提升 4.2\\%。",
        f"基于 {yr_abs} 年 $\\mathrm{{PM}}_{{2.5}}$ 与 $\\mathrm{{C}}_4$ 监测数据，能量残差达 $1.39\\times 10^{{-9}}$，95\\% 置信区间稳定，最优效率为 86.5\\%，较基准提升 4.2\\%。",
    )
    _write(tp_sci, sci_txt)
    _write(
        os.path.join(cdir_sci, "verified_ledger.json"),
        json.dumps(
            {
                "entries": [
                    {"key": "opt_eff", "value": 86.51, "source_script": "04_code/src/s1.py", "kind": "simulated"},
                    {"key": "gain_pct", "value": 0.042, "source_script": "04_code/src/s1.py", "kind": "simulated"},
                    {"key": "energy_res", "value": 1.3924e-9, "source_script": "04_code/src/s1.py", "kind": "simulated"},
                ]
            },
            ensure_ascii=False,
        ),
    )
    _write(
        os.path.join(cdir_sci, "04_code", "results", "base.json"),
        json.dumps({"vals": [12.50, 0.12, 14.30, 0.15]}),
    )
    rc, out = _run_audit(tp_sci)
    results.append(("audit_cumcm_paper FP1: SCI_CHEM_YEAR_CI_POSITIVE", rc == 0 and "LEDGER_ABSTRACT_MISMATCH" not in out, f"rc={rc}"))

    # 33f. FP Fix #2: tablenotes \zihao{-5} before next table -> NO false TABLE_FONT_SHRINK; real body shrink STILL caught
    tab_notes_pair = (
        "\\begin{table}[htbp]\n\\centering\n\\begin{threeparttable}\n"
        "\\caption{基准参数汇总一}\n\\label{tab:base}\n"
        "\\begin{tabular}{lrr}\n\\toprule\n参数 & 数值 & 误差 \\\\\n\\midrule\n"
        "基准组 & 12.50 & 0.12 \\\\\n对照组 & 14.30 & 0.15 \\\\\n\\bottomrule\n\\end{tabular}\n"
        "\\begin{tablenotes}[flushleft]\n\\zihao{-5}\n\\item 注：表注采用小五号字属正常规范。\n\\end{tablenotes}\n"
        "\\end{threeparttable}\n\\end{table}\n"
        "\\begin{table}[htbp]\n\\centering\n\\caption{基准参数汇总二}\n\\label{tab:base2}\n"
        "\\begin{tabular}{lrr}\n\\toprule\n参数 & 数值 & 误差 \\\\\n\\midrule\n"
        "甲组 & 11.20 & 0.10 \\\\\n乙组 & 13.40 & 0.11 \\\\\n\\bottomrule\n\\end{tabular}\n\\end{table}\n"
    )
    _, tp_tn = _setup_clean_case(tmp_root, "audit_FP2_TABLENOTES_OK", tab_block=tab_notes_pair, extra_body="另见表\\ref{tab:base2}。\n")
    rc, out = _run_audit(tp_tn)
    results.append(("audit_cumcm_paper FP2: TABLENOTES_NO_SHRINK_FP", rc == 0 and "TABLE_FONT_SHRINK" not in out, f"rc={rc}"))

    tab_real_shrink = (
        "\\begin{table}[htbp]\n\\centering\n\\caption{错误缩字表}\n\\label{tab:base}\n\\zihao{-5}\n"
        "\\begin{tabular}{lrr}\n\\toprule\n参数 & 数值 & 误差 \\\\\n\\midrule\n"
        "基准组 & 12.50 & 0.12 \\\\\n对照组 & 14.30 & 0.15 \\\\\n\\bottomrule\n\\end{tabular}\n\\end{table}\n"
    )
    _, tp_ts = _setup_clean_case(tmp_root, "audit_FP2_BODY_SHRINK_CATCH", tab_block=tab_real_shrink)
    rc, out = _run_audit(tp_ts)
    results.append(("audit_cumcm_paper FP2: BODY_SHRINK_STILL_WARNED", "TABLE_FONT_SHRINK" in out, f"rc={rc}"))

    # 33g. FP Fix #3: English-heavy References page in PDF -> NO false PDF_SPARSE_PAGE
    cdir_en, tp_en = _setup_clean_case(tmp_root, "audit_FP3_ENG_REFS_PDF")
    pdf_en = os.path.join(cdir_en, "main_en_refs.pdf")
    doc_en = pymupdf.open()
    pe1 = doc_en.new_page()
    pe1.insert_text((72, 72), "摘要 关键词 " + "测试正文" * 40, fontname="china-s", fontsize=12)
    pe2 = doc_en.new_page()
    for ri in range(18):
        pe2.insert_text((72, 72 + ri * 32), f"[{ri+1}] Smith J, Doe A. Numerical Optimization and Thermal Modeling Journal, 12(3): 101-120.", fontsize=10)
    pe3 = doc_en.new_page()
    pe3.insert_text((72, 72), "附录内容说明 " + "程序验证" * 40, fontname="china-s", fontsize=12)
    doc_en.save(pdf_en)
    doc_en.close()
    rc, out = _run_audit(tp_en, ["--pdf", pdf_en])
    results.append(("audit_cumcm_paper FP3: ENG_REFS_NO_SPARSE_FP", "PDF_SPARSE_PAGE" not in out, f"rc={rc}"))

    # 33h. FP Fix #4: compound symbols v_{b,\mathrm{in}} + \mathcal{A}_t + \{A,B,C\} -> ZERO SYM_MISSING / SYM_UNUSED;
    #      legacy 6-col dual symbol table still parses both symbol columns (no SYM_MISSING/SYM_UNUSED) while being blocked by NOTATION_DUAL_COL_CRAMPED
    cdir_s6, tp_s6 = _setup_clean_case(
        tmp_root,
        "audit_FP4_SYM_6COL_AND_COMPOUND",
        extra_body=(
            "入射速度满足 $\\bm{v}_{b,\\mathrm{in}} + v_{b,\\mathrm{in}} + v_{b,\\mathrm{in}} + v_{b,\\mathrm{in}} + v_{b,\\mathrm{in}} + v_{b,\\mathrm{in}} = 0$，"
            "集合满足 $\\mathcal{A}_t \\cup \\mathcal{A}_t \\cup \\mathcal{A}_t \\cup \\mathcal{A}_t \\cup \\mathcal{A}_t$，"
            "原料类别属于 $\\{A, B, C\\}$、$\\{A,B,C\\}$、$\\{A, B, C\\}$、$\\{A, B, C\\}$、$\\{A, B, C\\}$、$\\{A, B, C\\}$、$\\{A, B, C\\}$。\n"
        ),
    )
    s6_txt = open(tp_s6, encoding="utf-8").read().replace(
        "\\begin{tabular}{lcl}\n\\toprule\n符号 & 含义 & 单位 \\\\\n\\midrule\n"
        "$T_i$ & 第 $i$ 节点温度 & $^\\circ\\mathrm{C}$ \\\\\n$\\eta$ & 系统热效率 & — \\\\\n\\bottomrule\n\\end{tabular}",
        "\\begin{tabular}{lcllcl}\n\\toprule\n符号 & 含义 & 单位 & 符号 & 含义 & 单位 \\\\\n\\midrule\n"
        "$T_i$ & 第 $i$ 节点温度 & $^\\circ\\mathrm{C}$ & $v_{b,\\mathrm{in}}$ & 排球入射速度 & m/s \\\\\n"
        "$\\eta$ & 系统热效率 & — & $\\mathcal{A}_t$ & 活跃供应商集合 & — \\\\\n\\bottomrule\n\\end{tabular}",
    )
    _write(tp_s6, s6_txt)
    rc, out = _run_audit(tp_s6)
    results.append((
        "audit_cumcm_paper FP4: SYM_6COL_COMPOUND_POSITIVE",
        rc != 0 and "NOTATION_DUAL_COL_CRAMPED" in out and "SYM_MISSING" not in out and "SYM_UNUSED" not in out,
        f"rc={rc}",
    ))
    _, tp_s3 = _setup_clean_case(
        tmp_root,
        "audit_FP4_SYM_3COL_COMPOUND_SAFE",
        sym_rows=(
            "$T_i$ & 第 $i$ 节点温度 & $^\\circ\\mathrm{C}$ \\\\\n"
            "$\\eta$ & 系统热效率 & — \\\\\n"
            "$v_{b,\\mathrm{in}}$ & 入射速度 & m/s \\\\\n"
            "$\\mathcal{A}_t$ & 活跃集合 & — \\\\\n"
        ),
        extra_body=(
            "入射速度满足 $\\bm{v}_{b,\\mathrm{in}} + v_{b,\\mathrm{in}} + v_{b,\\mathrm{in}} + v_{b,\\mathrm{in}} + v_{b,\\mathrm{in}} + v_{b,\\mathrm{in}} = 0$，"
            "集合满足 $\\mathcal{A}_t \\cup \\mathcal{A}_t \\cup \\mathcal{A}_t \\cup \\mathcal{A}_t \\cup \\mathcal{A}_t$，"
            "原料类别属于 $\\{A, B, C\\}$、$\\{A,B,C\\}$、$\\{A, B, C\\}$、$\\{A, B, C\\}$、$\\{A, B, C\\}$、$\\{A, B, C\\}$、$\\{A, B, C\\}$。\n"
        ),
    )
    rc, out = _run_audit(tp_s3)
    results.append((
        "audit_cumcm_paper FP4: SYM_3COL_COMPOUND_SAFE",
        rc == 0 and "NOTATION_DUAL_COL_CRAMPED" not in out and "SYM_MISSING" not in out and "SYM_UNUSED" not in out,
        f"rc={rc}",
    ))

    # 33i. FP Fix #5: Regression table significance stars ** / *** -> ZERO MD_RESIDUAL
    tab_reg = (
        "\\begin{table}[htbp]\n\\centering\n\\caption{回归系数显著性检验}\n\\label{tab:base}\n"
        "\\begin{tabular}{lrr}\n\\toprule\n解释变量 & 系数估计 & 稳健标准误 \\\\\n\\midrule\n"
        "核心指标 & -0.412** & (0.089)*** \\\\\n交互项 & 0.256*** & (0.041)** \\\\\n"
        "\\bottomrule\n\\end{tabular}\n\\end{table}\n"
    )
    _, tp_reg = _setup_clean_case(tmp_root, "audit_FP5_REG_STARS_OK", tab_block=tab_reg)
    rc, out = _run_audit(tp_reg)
    results.append(("audit_cumcm_paper FP5: REG_STARS_NO_MD_FP", rc == 0 and "MD_RESIDUAL" not in out, f"rc={rc}"))

    # 33j. FP Fix #6: Multi-unit pollutant table (mg/m^3 vs \mu g/m^3) -> ZERO TABLE_DEC_MIX
    tab_multi_u = (
        "\\begin{table}[htbp]\n\\centering\n\\begin{threeparttable}\n"
        "\\caption{多量纲污染物误差汇总}\n\\label{tab:base}\n"
        "\\begin{tabular}{lrr}\n\\toprule\n污染物 & 校准前 & 校准后 \\\\\n\\midrule\n"
        "$\\mathrm{PM}_{2.5}$ & 22.32 & 10.95 \\\\\n"
        "$\\mathrm{CO}$ & 0.681 & 0.458 \\\\\n"
        "\\bottomrule\n\\end{tabular}\n"
        "\\begin{tablenotes}[flushleft]\n\\footnotesize\n"
        "\\item 注：$\\mathrm{CO}$ 单位为 $\\mathrm{mg/m^3}$，其余为 $\\mathrm{\\mu g/m^3}$。\n"
        "\\end{tablenotes}\n\\end{threeparttable}\n\\end{table}\n"
    )
    _, tp_mu = _setup_clean_case(tmp_root, "audit_FP6_MULTI_UNIT_NO_DEC_MIX", tab_block=tab_multi_u)
    rc, out = _run_audit(tp_mu)
    results.append(("audit_cumcm_paper FP6: MULTI_UNIT_NO_DEC_MIX_FP", rc == 0 and "TABLE_DEC_MIX" not in out, f"rc={rc}"))

    # 33k. cumcm_pipeline_init.export_verified_latex_table positive + negative (vertical rule rejection)
    cdir_et, tp_et = _setup_clean_case(tmp_root, "audit_EXPORT_LATEX_TABLE")
    exp_tex = os.path.join(cdir_et, "04_code", "tables", "tab_exported.tex")
    out_p = cpi.export_verified_latex_table(
        headers=["模型方案", "效率指标", "稳态误差"],
        rows=[["基准组", 12.504, 0.121], ["对照组", 14.296, 0.154]],
        caption="自动导出基准对比汇总",
        label="tab:base",
        out_path=exp_tex,
        note="全部数值由求解脚本直接导出。",
        precision_map={1: 2, "稳态误差": 3},
    )
    et_content = pathlib.Path(out_p).read_text(encoding="utf-8")
    et_struct_ok = (
        "\\begin{threeparttable}" in et_content
        and "\\toprule" in et_content
        and "\\bottomrule" in et_content
        and "|" not in et_content
        and "12.50" in et_content
        and "0.121" in et_content
        and et_content.find("\\caption{") < et_content.find("\\begin{tabular}")
    )
    # Replace inline table with \input{04_code/tables/tab_exported.tex} and audit with matching ledger
    et_main = open(tp_et, encoding="utf-8").read()
    et_main = re.sub(
        r"\\begin\{table\}\[htbp\][\s\S]*?\\end\{table\}",
        r"\\input{04_code/tables/tab_exported.tex}",
        et_main,
        count=1,
    )
    _write(tp_et, et_main)
    _write(
        os.path.join(cdir_et, "verified_ledger.json"),
        json.dumps(
            {
                "entries": [
                    {"key": "opt_eff", "value": 86.51, "source_script": "04_code/src/s1.py", "kind": "simulated"},
                    {"key": "gain_pct", "value": 0.042, "source_script": "04_code/src/s1.py", "kind": "simulated"},
                ]
            },
            ensure_ascii=False,
        ),
    )
    _write(os.path.join(cdir_et, "04_code", "results", "exported.json"), json.dumps({"v": [12.504, 0.121, 14.296, 0.154]}))
    rc, out = _run_audit(tp_et)
    vrule_rejected = False
    try:
        cpi.export_verified_latex_table(["A", "B"], [[1, 2]], "违规表", "tab:bad", exp_tex + ".bad", col_spec="|l|r|")
    except ValueError:
        vrule_rejected = True
    results.append(("cumcm_pipeline_init: EXPORT_VERIFIED_LATEX_TABLE", et_struct_ok and rc == 0 and vrule_rejected, f"struct={et_struct_ok}, rc={rc}, vrule_rej={vrule_rejected}"))

    # 34. Iter3-Scripts audits: expanded jargon, AI/slang, negative zero, adjacent floats, solver timeout, pipeline checklist & cls
    # 34a. Expanded SKILL_JARGON_LEAK (plot_track_a / plot_track_b / CUMCM_SKILL / 清洗底座)
    _, tp_jg2 = _setup_clean_case(
        tmp_root,
        "audit_SKILL_JARGON_TRACK_SCRIPTS",
        extra_body="附录说明包含 plot\\_track\\_a.py、plot\\_track\\_b\\_schematics.py、CUMCM\\_SKILL 与清洗底座脚本。\n",
    )
    rc, out = _run_audit(tp_jg2)
    results.append(("audit_cumcm_paper: SKILL_JARGON_LEAK_TRACK", rc != 0 and "SKILL_JARGON_LEAK" in out, f"rc={rc}"))

    # 34b. AI_A_LEVEL_BAN ('帕累托红利', '全分布占优') & METAPHOR_SLANG ('护盾', '闭环')
    _, tp_ai3 = _setup_clean_case(
        tmp_root,
        "audit_AI_SLOP_ITER3",
        extra_body="改进算法同时获得了帕累托红利与全分布占优表现。\n",
    )
    rc, out = _run_audit(tp_ai3)
    results.append(("audit_cumcm_paper: AI_SLOP_BAN_ITER3", rc != 0 and "AI_SLOP_BAN" in out, f"rc={rc}"))

    _, tp_sl3 = _setup_clean_case(
        tmp_root,
        "audit_SLANG_ITER3",
        extra_body="冗余约束充当安全护盾并形成调度闭环。\n",
    )
    rc, out = _run_audit(tp_sl3)
    results.append(("audit_cumcm_paper WARN: SLANG_BAN_ITER3", "SLANG_BAN" in out and "护盾" in out and "闭环" in out, f"rc={rc}"))

    # 34c. NEGATIVE_ZERO_TABLE (negative + positive)
    tab_neg0 = (
        "\\begin{table}[htbp]\n\\centering\n\\caption{残差均值核验}\n\\label{tab:base}\n"
        "\\begin{tabular}{lrr}\n\\toprule\n项 & 均值 & 偏移 \\\\\n\\midrule\n"
        "方案甲 & -0.0000 & $-0.00$ \\\\\n方案乙 & 0.0012 & 0.05 \\\\\n\\bottomrule\n\\end{tabular}\n\\end{table}\n"
    )
    _, tp_n0 = _setup_clean_case(tmp_root, "audit_NEGATIVE_ZERO_TABLE", tab_block=tab_neg0)
    rc, out = _run_audit(tp_n0)
    results.append(("audit_cumcm_paper WARN: NEGATIVE_ZERO_TABLE", rc == 0 and "NEGATIVE_ZERO_TABLE" in out, f"rc={rc}"))

    tab_pos0 = (
        "\\begin{table}[htbp]\n\\centering\n\\caption{正常负值与零值表}\n\\label{tab:base}\n"
        "\\begin{tabular}{lrr}\n\\toprule\n项 & 均值 & 偏移 \\\\\n\\midrule\n"
        "方案甲 & 0.0000 & -0.001 \\\\\n方案乙 & 0.0012 & -0.050 \\\\\n\\bottomrule\n\\end{tabular}\n\\end{table}\n"
    )
    _, tp_p0 = _setup_clean_case(tmp_root, "audit_NEGATIVE_ZERO_SAFE", tab_block=tab_pos0)
    rc, out = _run_audit(tp_p0)
    results.append(("audit_cumcm_paper: NEGATIVE_ZERO_TABLE_SAFE", rc == 0 and "NEGATIVE_ZERO_TABLE" not in out, f"rc={rc}"))

    # 34d. ADJACENT_FLOATS_NO_TEXT (negative + positive)
    adj_figs = (
        "\\begin{figure}[htbp]\n\\centering\n\\includegraphics[width=0.8\\textwidth]{figures/fig1_plot.png}\n"
        "\\caption{温度变化曲线甲}\n\\label{fig:trend}\n\\end{figure}\n"
        "\\begin{figure}[htbp]\n\\centering\n\\includegraphics[width=0.8\\textwidth]{figures/fig1_plot.png}\n"
        "\\caption{温度变化曲线乙}\n\\label{fig:trend2}\n\\end{figure}\n"
    )
    _, tp_adj = _setup_clean_case(tmp_root, "audit_ADJACENT_FLOATS", fig_block=adj_figs, extra_body="补充参照图\\ref{fig:trend2}。\n")
    rc, out = _run_audit(tp_adj)
    results.append(("audit_cumcm_paper WARN: ADJACENT_FLOATS_NO_TEXT", rc == 0 and "ADJACENT_FLOATS_NO_TEXT" in out, f"rc={rc}"))

    sep_tab = (
        "\\begin{table}[htbp]\n\\centering\n\\caption{基准参数设置汇总}\n\\label{tab:base}\n"
        "\\begin{tabular}{lrr}\n\\toprule\n参数 & 数值 & 误差 \\\\\n\\midrule\n"
        "基准组 & 12.50 & 0.12 \\\\\n对照组 & 14.30 & 0.15 \\\\\n\\bottomrule\n\\end{tabular}\n\\end{table}\n\n"
        "上述基准参数对应的温度响应曲线进一步整理并绘制于下文，用于检验收敛区间。\n\n"
    )
    _, tp_sep = _setup_clean_case(tmp_root, "audit_ADJACENT_FLOATS_SAFE", tab_block=sep_tab)
    rc, out = _run_audit(tp_sep)
    results.append(("audit_cumcm_paper: ADJACENT_FLOATS_SEPARATED_SAFE", rc == 0 and "ADJACENT_FLOATS_NO_TEXT" not in out, f"rc={rc}"))

    # 34e. SOLVER_UNCHECKED_TIMEOUT (negative + positive)
    cdir_st1, tp_st1 = _setup_clean_case(tmp_root, "audit_SOLVER_UNCHECKED_TIMEOUT")
    _write(
        os.path.join(cdir_st1, "04_code", "src", "solve_mip.py"),
        "from scipy.optimize import milp\ndef run():\n    res = milp(c=[1], options={'time_limit': 2.5})\n    return res.x\n",
    )
    rc, out = _run_audit(tp_st1)
    results.append(("audit_cumcm_paper WARN: SOLVER_UNCHECKED_TIMEOUT", rc == 0 and "SOLVER_UNCHECKED_TIMEOUT" in out, f"rc={rc}"))

    cdir_st2, tp_st2 = _setup_clean_case(tmp_root, "audit_SOLVER_TIMEOUT_CHECKED_SAFE")
    _write(
        os.path.join(cdir_st2, "04_code", "src", "solve_mip_ok.py"),
        "from scipy.optimize import milp\ndef run():\n    res = milp(c=[1], options={'time_limit': 2.5})\n    if not res.success:\n        raise RuntimeError('not optimal')\n    return res.x\n",
    )
    rc, out = _run_audit(tp_st2)
    results.append(("audit_cumcm_paper: SOLVER_TIMEOUT_CHECKED_SAFE", rc == 0 and "SOLVER_UNCHECKED_TIMEOUT" not in out, f"rc={rc}"))

    # 34f. cumcm_pipeline_init: negative-zero normalization & Stage 6 pre_submit_red_team_checklist.md reminder
    nz_tex = os.path.join(tmp_root, "pipe_nz_tab", "tab_nz.tex")
    nz_p = cpi.export_verified_latex_table(
        headers=["指标", "浮点零", "截断零", "字符零"],
        rows=[["误差项", -0.0, -0.00001, "-0.00"]],
        caption="负零归一化验证",
        label="tab:nz",
        out_path=nz_tex,
        precision_map={2: 4},
    )
    nz_txt = pathlib.Path(nz_p).read_text(encoding="utf-8")
    nz_ok = ("-0.0" not in nz_txt) and ("0.0000" in nz_txt) and ("0.0 & 0.0000 & 0.00" in nz_txt)
    results.append(("cumcm_pipeline_init: EXPORT_TABLE_NO_NEG_ZERO", nz_ok, nz_txt.splitlines()[9] if len(nz_txt.splitlines()) > 9 else ""))

    p6_dir = os.path.join(tmp_root, "pipe_stage6_checklist")
    cpi.init_project(p6_dir, problem_type="C", figure_mode="auto", template_mode="cumcm")
    cpi.update_stage_status(p6_dir, 6, "in_progress")
    _write(os.path.join(p6_dir, "main.tex"), "\\documentclass{cumcm}\n" + "正文验证内容。" * 60 + "\n")
    _write(os.path.join(p6_dir, "main.pdf"), "%PDF-1.4\n%%EOF\n")
    _, p6_warns_miss = cpi.verify_stage_artifacts(p6_dir, up_to=6)
    _write(
        os.path.join(p6_dir, "drafts", "pre_submit_red_team_checklist.md"),
        "# 终稿提交前红队自查清单\n- 全部图、表、公式编号与账本数值已逐项核对，黑白灰度清晰无遮挡，满足提交标准。\n",
    )
    _, p6_warns_ok = cpi.verify_stage_artifacts(p6_dir, up_to=6)
    chk_miss_ok = any("PRE_SUBMIT_CHECKLIST_MISSING" in w for w in p6_warns_miss)
    chk_clear_ok = not any("PRE_SUBMIT_CHECKLIST_MISSING" in w for w in p6_warns_ok)
    results.append(("cumcm_pipeline_init: STAGE06_PRE_SUBMIT_CHECKLIST", chk_miss_ok and chk_clear_ok, f"miss={chk_miss_ok}, clear={chk_clear_ok}"))

    # 34g. templates/cumcm.cls: xurl + Chinese cleveref conjunctions
    cls_p = os.path.join(os.path.dirname(SCRIPT_DIR), "templates", "cumcm.cls")
    cls_txt = open(cls_p, "r", encoding="utf-8").read()
    cls_ok = all(
        tok in cls_txt
        for tok in (
            "\\RequirePackage{xurl}",
            "\\renewcommand{\\crefrangeconjunction}{ 至 }",
            "\\renewcommand{\\crefpairconjunction}{ 与 }",
            "\\renewcommand{\\crefmiddleconjunction}{、}",
            "\\renewcommand{\\creflastconjunction}{ 及 }",
        )
    )
    results.append(("templates/cumcm.cls: XURL_AND_CREF_ZH", cls_ok, f"ok={cls_ok}"))

    # 35. Iter4-Scripts audits: expanded SKILL_JARGON_LEAK, CODE_SKILL_DEPENDENCY, APPENDIX_FILE_MISSING,
    #     PDF_MID_SPARSE_PAGE, CJK_REF_SPACE, and export_verified_latex_table math-minus / sci-notation
    # 35a. Expanded SKILL_JARGON_LEAK (negative + academic safe positive)
    _, tp_jg4 = _setup_clean_case(
        tmp_root,
        "audit_SKILL_JARGON_ITER4",
        extra_body=(
            "本节采用只读体检与程序化断言，实现零触边与盒约束，"
            "并按照 A 题物理建模规范调用 verify\\_red\\_team 与 skill-scripts-dir。\n"
        ),
    )
    rc, out = _run_audit(tp_jg4)
    jg4_ok = (
        rc != 0
        and "SKILL_JARGON_LEAK" in out
        and all(tok in out for tok in ("只读体检", "程序化断言", "零触边", "verify_red_team", "skill-scripts-dir"))
    )
    results.append(("audit_cumcm_paper: SKILL_JARGON_LEAK_ITER4", jg4_ok, f"rc={rc}"))

    _, tp_jg4_ok = _setup_clean_case(
        tmp_root,
        "audit_SKILL_JARGON_ACADEMIC_SAFE",
        extra_body="优化模型引入边界约束与箱约束以界定可行域上下界，并按物理守恒律验证收敛性。\n",
    )
    rc, out = _run_audit(tp_jg4_ok)
    results.append(("audit_cumcm_paper: SKILL_JARGON_ACADEMIC_SAFE", rc == 0 and "SKILL_JARGON_LEAK" not in out, f"rc={rc}"))

    # 35b. CODE_SKILL_DEPENDENCY (audit_cumcm_paper + cumcm_pipeline_init up_to=4/5/6 + drafts/ exemption)
    cdir_csd1, tp_csd1 = _setup_clean_case(tmp_root, "audit_CODE_SKILL_DEP_BAD")
    _write(
        os.path.join(cdir_csd1, "04_code", "src", "make_figs.py"),
        "import os\n# Stage 5 Track A plotting\nSKILL = os.environ.get('CUMCM_SKILL')\nimport cumcm_plot_kit\n",
    )
    _write(
        os.path.join(cdir_csd1, "04_code", "verify_red_team.py"),
        "def run_check():\n    return True\n",
    )
    rc, out = _run_audit(tp_csd1)
    csd1_ok = rc != 0 and "CODE_SKILL_DEPENDENCY" in out and "drafts/" in out
    results.append(("audit_cumcm_paper: CODE_SKILL_DEPENDENCY", csd1_ok, f"rc={rc}"))

    cdir_csd2, tp_csd2 = _setup_clean_case(tmp_root, "audit_CODE_SKILL_DEP_DRAFTS_SAFE")
    _write(
        os.path.join(cdir_csd2, "drafts", "verify_red_team.py"),
        "import cumcm_plot_kit\n# Stage 5 Track B audit wrapper\n",
    )
    _write(
        os.path.join(cdir_csd2, "04_code", "drafts", "pre_submit_red_team.py"),
        "import scifigure_bridge\n# CUMCM_SKILL helper\n",
    )
    _write(
        os.path.join(cdir_csd2, "04_code", "src", "solve_twostage.py"),
        "# Stage 1 investment decision; Stage 2 operational dispatch\ndef solve():\n    return 42\n",
    )
    rc, out = _run_audit(tp_csd2)
    results.append(("audit_cumcm_paper: CODE_SKILL_DEP_DRAFTS_SAFE", rc == 0 and "CODE_SKILL_DEPENDENCY" not in out, f"rc={rc}"))

    pipe_csd_dir = os.path.join(tmp_root, "pipe_code_skill_dep")
    cpi.init_project(pipe_csd_dir, problem_type="B", figure_mode="auto", template_mode="cumcm")
    _write(
        os.path.join(pipe_csd_dir, "04_code", "src", "bad_dep.py"),
        "# Stage 4 helper using skill-scripts-dir\nimport cumcm_pipeline_init\n",
    )
    pipe_csd_hits = []
    for st_n in (4, 5, 6):
        pe_csd, _ = cpi.verify_stage_artifacts(pipe_csd_dir, up_to=st_n)
        pipe_csd_hits.append(any("CODE_SKILL_DEPENDENCY" in e for e in pe_csd))
    os.remove(os.path.join(pipe_csd_dir, "04_code", "src", "bad_dep.py"))
    _write(
        os.path.join(pipe_csd_dir, "04_code", "drafts", "verify_red_team.py"),
        "import cumcm_plot_kit\n# Stage 5 wrapper\n",
    )
    pe_csd_ok, _ = cpi.verify_stage_artifacts(pipe_csd_dir, up_to=4)
    results.append((
        "cumcm_pipeline_init: CODE_SKILL_DEPENDENCY_456",
        all(pipe_csd_hits) and not any("CODE_SKILL_DEPENDENCY" in e for e in pe_csd_ok),
        f"hits={pipe_csd_hits}",
    ))

    # 35c. APPENDIX_FILE_MISSING (negative + positive + wildcard/main exclusions)
    cdir_af1, tp_af1 = _setup_clean_case(
        tmp_root,
        "audit_APPENDIX_FILE_MISSING",
        extra_body=(
            "\\begin{appendices}\n"
            "\\section{支撑材料清单}\n"
            "本队提交核心求解代码 \\texttt{missing\\_solver.py}、数据表 result\\_missing.xlsx、"
            "汇总表 data\\_missing.csv 与附图 report\\_missing.pdf；"
            "正文文件为 main.pdf 与 main.tex，中间图件按 fig\\_*.png 归档。\n"
            "\\end{appendices}\n"
        ),
    )
    rc, out = _run_audit(tp_af1)
    af1_msg = "\n".join(ln for ln in out.splitlines() if "APPENDIX_FILE_MISSING" in ln)
    af1_ok = (
        rc != 0
        and bool(af1_msg)
        and "missing_solver.py" in af1_msg
        and "result_missing.xlsx" in af1_msg
        and "data_missing.csv" in af1_msg
        and "report_missing.pdf" in af1_msg
        and "main.pdf" not in af1_msg
        and "main.tex" not in af1_msg
        and "fig_*.png" not in af1_msg
    )
    results.append(("audit_cumcm_paper: APPENDIX_FILE_MISSING", af1_ok, f"rc={rc}, msg={af1_msg[:80]}"))

    cdir_af2, tp_af2 = _setup_clean_case(
        tmp_root,
        "audit_APPENDIX_FILE_PRESENT_SAFE",
        extra_body=(
            "\\begin{appendices}\n"
            "\\section{支撑材料清单}\n"
            "提交文件包含 \\texttt{solve\\_main.py}、result1.xlsx、summary.csv、main.pdf、main.tex 与 fig\\_*.png。\n"
            "\\end{appendices}\n"
        ),
    )
    _write(os.path.join(cdir_af2, "04_code", "src", "solve_main.py"), "print('ok')\n")
    _write(os.path.join(cdir_af2, "04_code", "results", "result1.xlsx"), "stub")
    _write(os.path.join(cdir_af2, "04_code", "results", "summary.csv"), "k,v\n1,2\n")
    rc, out = _run_audit(tp_af2)
    results.append(("audit_cumcm_paper: APPENDIX_FILE_PRESENT_SAFE", rc == 0 and "APPENDIX_FILE_MISSING" not in out, f"rc={rc}"))

    # 35d. PDF_MID_SPARSE_PAGE (negative sparse float mid-page + positive dense / pre-appendix pages)
    cdir_ms1, tp_ms1 = _setup_clean_case(tmp_root, "audit_PDF_MID_SPARSE_BAD")
    pdf_ms1 = os.path.join(cdir_ms1, "main_mid_sparse.pdf")
    tiny_img_p = os.path.join(cdir_ms1, "figures", "fig1_plot.png")
    doc_ms1 = pymupdf.open()
    mp1 = doc_ms1.new_page()
    mp1.insert_text((72, 72), "摘要 关键词 " + "正文说明" * 40, fontname="china-s", fontsize=12)
    mp2 = doc_ms1.new_page()
    # Centered small float image occupying only ~20% of body height (y=320..460 on 842pt page)
    mp2.insert_image(pymupdf.Rect(140, 320, 460, 460), filename=tiny_img_p)
    mp2.insert_text((240, 476), "Fig 1 small float", fontsize=10)
    mp3 = doc_ms1.new_page()
    for yy in range(80, 740, 22):
        mp3.insert_text((72, yy), "Dense body content paragraph line for middle page verification.", fontsize=10)
    mp4 = doc_ms1.new_page()
    for yy in range(80, 500, 22):
        mp4.insert_text((72, yy), "Final page content lines.", fontsize=10)
    doc_ms1.save(pdf_ms1)
    doc_ms1.close()
    rc, out = _run_audit(tp_ms1, ["--pdf", pdf_ms1])
    ms1_ok = ("PDF_MID_SPARSE_PAGE" in out) and ("p2(" in out) and ("p3(" not in out)
    results.append(("audit_cumcm_paper PDF WARN: PDF_MID_SPARSE_PAGE", ms1_ok, f"rc={rc}"))

    cdir_ms2, tp_ms2 = _setup_clean_case(tmp_root, "audit_PDF_MID_SPARSE_SAFE")
    pdf_ms2 = os.path.join(cdir_ms2, "main_mid_dense.pdf")
    doc_ms2 = pymupdf.open()
    sp1 = doc_ms2.new_page()
    sp1.insert_text((72, 72), "摘要 关键词 " + "正文说明" * 40, fontname="china-s", fontsize=12)
    sp2 = doc_ms2.new_page()
    # Compact pure table covering ~45% of body height (y=120..440 with 16 rows)
    for ri in range(16):
        sp2.insert_text((80, 120 + ri * 20), f"方案指标项{ri+1}   12.50   0.12   98.4%", fontname="china-s", fontsize=10)
    sp3 = doc_ms2.new_page()
    # Sparse page right before Appendix (legal pre-appendix page break; >= 60 eff chars so not blank error)
    for ri in range(5):
        sp3.insert_text((72, 95 + ri * 18), f"[{ri+1}] Reference entry ending main paper before appendix section.", fontsize=10)
    sp4 = doc_ms2.new_page()
    sp4.insert_text((72, 90), "附录 核心代码与支撑材料", fontname="china-s", fontsize=12)
    for yy in range(130, 520, 22):
        sp4.insert_text((72, yy), "Appendix code line listing.", fontsize=10)
    doc_ms2.save(pdf_ms2)
    doc_ms2.close()
    rc, out = _run_audit(tp_ms2, ["--pdf", pdf_ms2])
    results.append(("audit_cumcm_paper PDF: PDF_MID_SPARSE_SAFE", rc == 0 and "PDF_MID_SPARSE_PAGE" not in out, f"rc={rc}"))

    # 35e. CJK_REF_SPACE (negative + positive)
    _, tp_crs = _setup_clean_case(
        tmp_root,
        "audit_CJK_REF_SPACE",
        extra_body="详见第 \\ref{sec:m1} 节、图 \\ref{fig:trend}、表 \\ref{tab:base} 与式 \\eqref{eq:c1}。\n\\label{sec:m1}\n\\begin{equation}\nT_i = \\eta T_{i-1} + 0.5 \\label{eq:c1}\n\\end{equation}\n",
    )
    rc, out = _run_audit(tp_crs)
    results.append(("audit_cumcm_paper WARN: CJK_REF_SPACE", rc == 0 and "CJK_REF_SPACE" in out, f"rc={rc}"))

    _, tp_crs_ok = _setup_clean_case(tmp_root, "audit_CJK_REF_SPACE_SAFE")
    rc, out = _run_audit(tp_crs_ok)
    results.append(("audit_cumcm_paper: CJK_REF_SPACE_SAFE", rc == 0 and "CJK_REF_SPACE" not in out, f"rc={rc}"))

    # 35f. cumcm_pipeline_init.export_verified_latex_table: math minus & scientific notation formatting
    ms_tex = os.path.join(tmp_root, "pipe_math_sci_tab", "tab_math_sci.tex")
    ms_p = cpi.export_verified_latex_table(
        headers=["指标", "负浮点", "负百分比", "正科学计数", "负科学计数", "既有数学", "负零"],
        rows=[
            ["工况一", -7.4518, "-12.3%", "1.23e-05", "-4.56E-12", "$-5.2$", -0.0],
            ["工况二", -0.0158, "-8.5\\%", 2.5e-7, -3.14e-9, "10.0", -0.00001],
        ],
        caption="数学负号与科学计数导出核验",
        label="tab:math_sci",
        out_path=ms_tex,
        precision_map={1: 4, 6: 4},
    )
    ms_txt = pathlib.Path(ms_p).read_text(encoding="utf-8")
    ms_ok = all(
        tok in ms_txt
        for tok in (
            "$-7.4518$",
            "$-0.0158$",
            "$-12.3\\%$",
            "$-8.5\\%$",
            "$1.23\\times 10^{-5}$",
            "$-4.56\\times 10^{-12}$",
            "$2.5\\times 10^{-7}$",
            "$-3.14\\times 10^{-9}$",
            "$-5.2$",
            "0.0000",
        )
    ) and ("$$" not in ms_txt) and ("-0.0000" not in ms_txt) and ("-0.0 " not in ms_txt) and ("\\%\\%" not in ms_txt)
    results.append(("cumcm_pipeline_init: EXPORT_TABLE_MATH_MINUS_SCI", ms_ok, ms_txt.splitlines()[9] if len(ms_txt.splitlines()) > 9 else ""))

    # 36. Iter7 audits: expanded SKILL_JARGON_TERMS + word_export/ai_declaration.docx XML scan
    _, tp_jg7 = _setup_clean_case(
        tmp_root,
        "audit_SKILL_JARGON_ITER7_TEX",
        extra_body=(
            "本节引入动态布尔掩码、配图防撞与负零格式化处理，经黑白灰度稿与色表极性复查后输出双格式成稿。\n"
        ),
    )
    rc, out = _run_audit(tp_jg7)
    jg7_ok = (
        rc != 0
        and "SKILL_JARGON_LEAK" in out
        and all(
            tok in out
            for tok in ("动态布尔掩码", "配图防撞", "负零格式化", "黑白灰度稿", "双格式成稿", "色表极性")
        )
    )
    results.append(("audit_cumcm_paper: SKILL_JARGON_LEAK_ITER7_TEX", jg7_ok, f"rc={rc}"))

    cdir_aid_bad, tp_aid_bad = _setup_clean_case(tmp_root, "audit_SKILL_JARGON_AI_DOCX_BAD")
    from docx import Document as _DocxIter7
    ai_bad_p = os.path.join(cdir_aid_bad, "word_export", "ai_declaration.docx")
    os.makedirs(os.path.dirname(ai_bad_p), exist_ok=True)
    d_aid_bad = _DocxIter7()
    d_aid_bad.add_paragraph("人工智能工具使用情况说明")
    d_aid_bad.add_paragraph("辅助完成配图防撞与双格式成稿检查，并对照 verified_ledger.json 与 verified_refs.json 核验。")
    d_aid_bad.save(ai_bad_p)
    rc, out = _run_audit(tp_aid_bad)
    aid_bad_ok = (
        rc != 0
        and "SKILL_JARGON_LEAK" in out
        and "ai_declaration.docx" in out
        and all(tok in out for tok in ("配图防撞", "双格式成稿", "verified_ledger.json", "verified_refs.json"))
    )
    results.append(("audit_cumcm_paper: SKILL_JARGON_AI_DOCX_LEAK", aid_bad_ok, f"rc={rc}"))

    cdir_aid_ok, tp_aid_ok = _setup_clean_case(tmp_root, "audit_SKILL_JARGON_AI_DOCX_SAFE")
    import cumcm_build_paper as _cbp_aid
    ai_ok_p = pathlib.Path(cdir_aid_ok) / "word_export" / "ai_declaration.docx"
    _cbp_aid.generate_ai_declaration_docx(
        title="纯净声明测试论文",
        summary_text="本参赛队使用人工智能工具辅助代码调试与语法检查。\n核心建模与求解结论均由队员独立复跑确认。",
        out_docx=ai_ok_p,
        project_dir=pathlib.Path(cdir_aid_ok),
    )
    rc, out = _run_audit(tp_aid_ok)
    results.append(("audit_cumcm_paper: SKILL_JARGON_AI_DOCX_CLEAN_SAFE", rc == 0 and "SKILL_JARGON_LEAK" not in out, f"rc={rc}"))

    # 37. Iter9 deterministic audit gates: NOTATION_DUAL_COL_CRAMPED, EQ_COMMA_PACKED,
    #     FLOAT_CLUSTER_THIN_PROSE, and PDF body_pages / BODY_PAGES_SHORT / 42-page ceiling
    # 37a. NOTATION_DUAL_COL_CRAMPED (4-col tabularx with nested braces, 6-col by caption, and single-col longtable/2-col safe)
    _, tp_nd4 = _setup_clean_case(tmp_root, "audit_NOTATION_DUAL_4COL")
    nd4_txt = open(tp_nd4, encoding="utf-8").read().replace(
        "\\begin{tabular}{lcl}\n\\toprule\n符号 & 含义 & 单位 \\\\\n\\midrule\n"
        "$T_i$ & 第 $i$ 节点温度 & $^\\circ\\mathrm{C}$ \\\\\n$\\eta$ & 系统热效率 & — \\\\\n\\bottomrule\n\\end{tabular}",
        "\\begin{tabularx}{\\textwidth}{>{\\centering\\arraybackslash}p{2cm} X >{\\centering\\arraybackslash}p{2cm} X}\n"
        "\\toprule\n\\textbf{符号} & 含义 & \\textbf{符号} & 含义 \\\\\n\\midrule\n"
        "$T_i$ & 第 $i$ 节点温度 & $\\eta$ & 系统热效率 \\\\\n\\bottomrule\n\\end{tabularx}",
    )
    _write(tp_nd4, nd4_txt)
    rc, out = _run_audit(tp_nd4)
    results.append(("audit_cumcm_paper: NOTATION_DUAL_COL_CRAMPED_4COL", rc != 0 and "NOTATION_DUAL_COL_CRAMPED" in out, f"rc={rc}"))

    _, tp_nd6 = _setup_clean_case(
        tmp_root,
        "audit_NOTATION_DUAL_6COL_CAP",
        extra_body=(
            "补充汇总见表\\ref{tab:sym_extra}。\n"
            "\\begin{table}[htbp]\n\\centering\n\\caption{主要符号说明汇总}\n\\label{tab:sym_extra}\n"
            "\\begin{tabular}{lcllcl}\n\\toprule\n符号 & 含义 & 单位 & 符号 & 含义 & 单位 \\\\\n\\midrule\n"
            "$T_i$ & 节点温度 & $^\\circ\\mathrm{C}$ & $\\eta$ & 系统效率 & — \\\\\n\\bottomrule\n\\end{tabular}\n\\end{table}\n"
        ),
    )
    rc, out = _run_audit(tp_nd6)
    results.append(("audit_cumcm_paper: NOTATION_DUAL_COL_CRAMPED_6COL_CAP", rc != 0 and "NOTATION_DUAL_COL_CRAMPED" in out, f"rc={rc}"))

    _, tp_nd_ok = _setup_clean_case(tmp_root, "audit_NOTATION_SINGLE_3COL_LT_SAFE")
    nd_ok_txt = open(tp_nd_ok, encoding="utf-8").read().replace(
        "\\begin{tabular}{lcl}\n\\toprule\n符号 & 含义 & 单位 \\\\\n\\midrule\n"
        "$T_i$ & 第 $i$ 节点温度 & $^\\circ\\mathrm{C}$ \\\\\n$\\eta$ & 系统热效率 & — \\\\\n\\bottomrule\n\\end{tabular}",
        "\\begin{longtable}{c p{6cm} c}\n\\caption{主要符号说明}\\label{tab:sym_lt} \\\\\n"
        "\\toprule\n符号 & 符号含义说明 & 单位 \\\\\n\\midrule\n\\endfirsthead\n"
        "\\toprule\n符号 & 符号含义说明 & 单位 \\\\\n\\midrule\n\\endhead\n"
        "$T_i$ & 第 $i$ 节点温度 & $^\\circ\\mathrm{C}$ \\\\\n$\\eta$ & 系统热效率 & — \\\\\n"
        "\\bottomrule\n\\end{longtable}\n详见表\\ref{tab:sym_lt}。\n",
    )
    _write(tp_nd_ok, nd_ok_txt)
    rc, out = _run_audit(tp_nd_ok)
    results.append(("audit_cumcm_paper: NOTATION_SINGLE_3COL_LONGTABLE_SAFE", rc == 0 and "NOTATION_DUAL_COL_CRAMPED" not in out, f"rc={rc}"))

    # 37b. EQ_COMMA_PACKED (negative: comma-packed display eqs; positive: left-braced / cases / index enums / constants)
    _, tp_eqp_bad = _setup_clean_case(
        tmp_root,
        "audit_EQ_COMMA_PACKED_BAD",
        extra_body=(
            "由式\\eqref{eq:packed_ode}给出耦合方程：\n"
            "\\begin{equation}\n"
            "\\frac{\\mathrm{d}T_i}{\\mathrm{d}t} = -\\eta T_i + 1.0, \\quad T_i(0) = 20.0 + 0.5 \\eta \\label{eq:packed_ode}\n"
            "\\end{equation}\n"
            "\\[\n"
            "T_1 + T_2 = 100, \\quad 2T_1 - T_2 \\le 40\n"
            "\\]\n"
        ),
    )
    rc, out = _run_audit(tp_eqp_bad)
    results.append(("audit_cumcm_paper WARN: EQ_COMMA_PACKED_CAUGHT", rc == 0 and "EQ_COMMA_PACKED" in out, f"rc={rc}"))

    _, tp_eqp_ok = _setup_clean_case(
        tmp_root,
        "audit_EQ_COMMA_PACKED_SAFE",
        extra_body=(
            "耦合系统见式\\eqref{eq:braced_ok}与式\\eqref{eq:cases_ok}，下标与参数见式\\eqref{eq:enum_ok}：\n"
            "\\begin{equation}\n"
            "\\left\\{\n\\begin{aligned}\n"
            "\\frac{\\mathrm{d}T_i}{\\mathrm{d}t} &= -\\eta T_i + 1.0, \\\\\n"
            "T_i(0) &= 20.0 + 0.5\\eta,\n"
            "\\end{aligned}\n\\right. \\label{eq:braced_ok}\n"
            "\\end{equation}\n"
            "\\begin{equation}\n"
            "T_i = \\begin{cases}\n\\eta T_{i-1} + 1.2, & i \\ge 1, \\\\\n20.0, & i = 0.\n\\end{cases} \\label{eq:cases_ok}\n"
            "\\end{equation}\n"
            "\\begin{equation}\n"
            "i = 1, 2, \\dots, n, \\quad k = 1, 2, 3, \\quad T_1 = 10, \\; T_2 = 20 \\label{eq:enum_ok}\n"
            "\\end{equation}\n"
        ),
    )
    rc, out = _run_audit(tp_eqp_ok)
    results.append(("audit_cumcm_paper: EQ_COMMA_PACKED_BRACED_AND_ENUM_SAFE", rc == 0 and "EQ_COMMA_PACKED" not in out, f"rc={rc}"))

    # 37c. FLOAT_CLUSTER_THIN_PROSE (negative: 15-79 CJK chars; positive: >=80 CJK chars & single float)
    thin_tab = (
        "\\begin{table}[htbp]\n\\centering\n\\caption{基准参数设置汇总}\n\\label{tab:base}\n"
        "\\begin{tabular}{lrr}\n\\toprule\n参数 & 数值 & 误差 \\\\\n\\midrule\n"
        "基准组 & 12.50 & 0.12 \\\\\n对照组 & 14.30 & 0.15 \\\\\n\\bottomrule\n\\end{tabular}\n\\end{table}\n\n"
        "上述表格汇总了基准与对照两组的静态误差数值，图\\ref{fig:trend}进一步展示了对应温度曲线。\n\n"
    )
    _, tp_thin = _setup_clean_case(tmp_root, "audit_FLOAT_CLUSTER_THIN_PROSE", tab_block=thin_tab)
    rc, out = _run_audit(tp_thin)
    thin_ok = (
        rc == 0
        and "FLOAT_CLUSTER_THIN_PROSE" in out
        and "tab:base->fig:trend" in out
        and "ADJACENT_FLOATS_NO_TEXT" not in out
    )
    results.append(("audit_cumcm_paper WARN: FLOAT_CLUSTER_THIN_PROSE", thin_ok, f"rc={rc}"))

    rich_tab = (
        "\\begin{table}[htbp]\n\\centering\n\\caption{基准参数设置汇总}\n\\label{tab:base}\n"
        "\\begin{tabular}{lrr}\n\\toprule\n参数 & 数值 & 误差 \\\\\n\\midrule\n"
        "基准组 & 12.50 & 0.12 \\\\\n对照组 & 14.30 & 0.15 \\\\\n\\bottomrule\n\\end{tabular}\n\\end{table}\n\n"
        "由表\\ref{tab:base}的定量对比可知，对照组稳态指标较基准组提升百分之十四点四，但对应计算残差同步扩大零点零三，"
        "说明在边界散热系数变化条件下系统存在明显的精度与响应权衡。为进一步刻画动态瞬态过程中的温度梯度演化特征并检验迭代收敛边界，"
        "下文结合时间步长加密结果绘制温度响应轨迹如图\\ref{fig:trend}所示。\n\n"
    )
    _, tp_rich = _setup_clean_case(tmp_root, "audit_FLOAT_CLUSTER_RICH_PROSE_SAFE", tab_block=rich_tab)
    rc, out = _run_audit(tp_rich)
    rich_ok = rc == 0 and "FLOAT_CLUSTER_THIN_PROSE" not in out and "ADJACENT_FLOATS_NO_TEXT" not in out
    results.append(("audit_cumcm_paper: FLOAT_CLUSTER_ADEQUATE_PROSE_SAFE", rich_ok, f"rc={rc}"))

    # 37d. PDF body_pages exact measurement, BODY_PAGES_SHORT (>=10 pages only), and 42-page ceiling
    def _make_paged_pdf(pdf_out_p, total_pages, ref_pg=None, ref_y=80, app_pg=None):
        doc_bp = pymupdf.open()
        for pno in range(1, total_pages + 1):
            pg = doc_bp.new_page()
            if pno == 1:
                pg.insert_text((72, 72), "摘  要", fontname="china-s", fontsize=14)
                for li in range(28):
                    pg.insert_text((72, 102 + li * 20), "本文针对核心优化模型展开系统定量求解与灵敏度验证分析。", fontname="china-s", fontsize=11)
                pg.insert_text((72, 680), "关键词：数学建模  数值优化  敏感度检验", fontname="china-s", fontsize=11)
            elif ref_pg is not None and pno == ref_pg:
                if ref_y > 300:
                    for yy in range(80, int(ref_y) - 30, 22):
                        pg.insert_text((72, yy), "正文末段分析与参数稳健性讨论内容展示。", fontname="china-s", fontsize=10)
                pg.insert_text((72, ref_y), "参考文献", fontname="china-s", fontsize=14)
                for ri in range(1, 14):
                    if ref_y + 24 * ri < 740:
                        pg.insert_text((72, ref_y + 24 * ri), f"[{ri}] 陶文铨. 数值传热学[M]. 西安: 西安交通大学出版社, 2001.", fontname="china-s", fontsize=10)
            elif app_pg is not None and pno >= app_pg:
                if pno == app_pg:
                    pg.insert_text((72, 80), "附录 核心求解程序清单", fontname="china-s", fontsize=14)
                for yy in range(110, 720, 22):
                    pg.insert_text((72, yy), "def solve_step(x): return x * 0.95 + 1.2", fontsize=10)
            else:
                for yy in range(80, 720, 22):
                    pg.insert_text((72, yy), f"第{pno}页正文推导与定量结果分析段落内容填充。", fontname="china-s", fontsize=10)
        doc_bp.save(pdf_out_p)
        doc_bp.close()

    cdir_bp1, tp_bp1 = _setup_clean_case(tmp_root, "audit_PDF_BODY_PAGES_SHORT")
    pdf_bp1 = os.path.join(cdir_bp1, "short_15p.pdf")
    _make_paged_pdf(pdf_bp1, total_pages=15, ref_pg=12, ref_y=80, app_pg=13)
    rc, out = _run_audit(tp_bp1, ["--pdf", pdf_bp1])
    results.append((
        "audit_cumcm_paper PDF WARN: BODY_PAGES_SHORT",
        rc == 0 and "body_pages=10" in out and "BODY_PAGES_SHORT" in out,
        f"rc={rc}, bp10={'body_pages=10' in out}, warn={'BODY_PAGES_SHORT' in out}",
    ))

    cdir_bp2, tp_bp2 = _setup_clean_case(tmp_root, "audit_PDF_BODY_PAGES_MID_REF_SAFE")
    pdf_bp2 = os.path.join(cdir_bp2, "ok_30p_midref.pdf")
    _make_paged_pdf(pdf_bp2, total_pages=30, ref_pg=26, ref_y=420, app_pg=27)
    rc, out = _run_audit(tp_bp2, ["--pdf", pdf_bp2])
    results.append((
        "audit_cumcm_paper PDF: BODY_PAGES_25_MIDREF_SAFE",
        rc == 0 and "body_pages=25" in out and "BODY_PAGES_SHORT" not in out and "PDF_PAGE_OVER" not in out,
        f"rc={rc}, bp25={'body_pages=25' in out}",
    ))

    cdir_bp3, tp_bp3 = _setup_clean_case(tmp_root, "audit_PDF_CEILING_42_AND_OVER")
    pdf_39 = os.path.join(cdir_bp3, "ok_39p.pdf")
    _make_paged_pdf(pdf_39, total_pages=39, ref_pg=32, ref_y=80, app_pg=33)
    rc39, out39 = _run_audit(tp_bp3, ["--pdf", pdf_39])
    pdf_43 = os.path.join(cdir_bp3, "over_43p.pdf")
    _make_paged_pdf(pdf_43, total_pages=43, ref_pg=35, ref_y=80, app_pg=36)
    rc43, out43 = _run_audit(tp_bp3, ["--pdf", pdf_43])
    pdf_5 = os.path.join(cdir_bp3, "small_5p.pdf")
    _make_paged_pdf(pdf_5, total_pages=5, ref_pg=4, ref_y=80, app_pg=5)
    rc5, out5 = _run_audit(tp_bp3, ["--pdf", pdf_5])
    results.append((
        "audit_cumcm_paper PDF: PAGE_CEILING_42_AND_SMALL_EXEMPT",
        rc39 == 0
        and "body_pages=30" in out39
        and "PDF_PAGE_OVER" not in out39
        and rc43 != 0
        and "PDF_PAGE_OVER" in out43
        and rc5 == 0
        and "body_pages=2" in out5
        and "BODY_PAGES_SHORT" not in out5,
        f"rc39={rc39}, rc43={rc43}, rc5={rc5}",
    ))


def run_render_figure_tests(tmp_root, results):
    svg_dir = os.path.join(tmp_root, "render_tests")
    os.makedirs(svg_dir, exist_ok=True)

    def _test_svg(name, body_inner, expect_code):
        svg_p = os.path.join(svg_dir, f"{name}.svg")
        out_p = os.path.join(svg_dir, f"{name}.png")
        svg = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<svg xmlns="http://www.w3.org/2000/svg" width="800" height="400" viewBox="0 0 800 400">\n'
            '<rect width="800" height="400" fill="#FFFFFF"/>\n'
            + body_inner
            + "\n</svg>\n"
        )
        _write(svg_p, svg)
        r = subprocess.run([sys.executable, RENDER_PY, svg_p, out_p, "--print-cm", "15.0"], capture_output=True, text=True, encoding="utf-8", errors="ignore")
        out = r.stdout + "\n" + r.stderr
        ok = (r.returncode != 0) and (expect_code in out)
        results.append((f"render_cumcm_figure: {name}", ok, f"rc={r.returncode}, found={expect_code in out}"))

    # 1. Left & right decorative edge stripes
    _test_svg(
        "EDGE_STRIPE_LEFT",
        '<g id="layer_shapes"><g id="n1"><rect x="60" y="100" width="220" height="80" rx="6" fill="#EBF2F8" stroke="#1D446B"/><rect x="60" y="100" width="5" height="80" fill="#1D446B"/><text x="170" y="145" font-size="16" text-anchor="middle">节点一</text></g></g>',
        "EDGE_STRIPE_BAN",
    )
    _test_svg(
        "EDGE_STRIPE_TOP",
        '<g id="layer_shapes"><g id="n1"><rect x="60" y="100" width="220" height="80" rx="6" fill="#EBF2F8" stroke="#1D446B"/><rect x="60" y="100" width="220" height="5" fill="#1D446B"/><text x="170" y="145" font-size="16" text-anchor="middle">节点一</text></g></g>',
        "EDGE_STRIPE_BAN",
    )
    # 2. Pill shape
    _test_svg(
        "PILL_BAN",
        '<g id="layer_shapes"><g id="n1"><rect x="60" y="100" width="160" height="40" rx="20" fill="#EBF2F8" stroke="#1D446B"/><text x="140" y="125" font-size="15" text-anchor="middle">胶囊标签</text></g></g>',
        "PILL_BAN",
    )
    # 3. Gradient ban
    _test_svg(
        "FLAT_MATTE_BAN",
        '<defs><linearGradient id="g1"><stop offset="0%" stop-color="#1D446B"/><stop offset="100%" stop-color="#6492BA"/></linearGradient></defs>'
        '<g id="layer_shapes"><g id="n1"><rect x="60" y="100" width="200" height="70" rx="6" fill="url(#g1)"/><text x="160" y="140" font-size="16" fill="#FFF" text-anchor="middle">渐变节点</text></g></g>',
        "FLAT_MATTE_BAN",
    )
    # 4. Overlapping text
    _test_svg(
        "OVERLAP_TEXT",
        '<g id="layer_shapes"><g id="n1"><rect x="60" y="100" width="240" height="80" rx="6" fill="#EBF2F8" stroke="#1D446B"/>'
        '<text x="160" y="140" font-size="16" text-anchor="middle">重叠文本甲</text>'
        '<text x="165" y="142" font-size="16" text-anchor="middle">重叠文本乙</text></g></g>',
        "OVERLAP_TEXT",
    )
    # 5. Tilted arrow (4 deg)
    _test_svg(
        "TILTED_ARROW",
        '<g id="layer_shapes">'
        '<g id="n1"><rect x="40" y="120" width="160" height="70" rx="6" fill="#EBF2F8" stroke="#1D446B"/><text x="120" y="160" font-size="16" text-anchor="middle">输入节点</text></g>'
        '<g id="n2"><rect x="400" y="134" width="160" height="70" rx="6" fill="#EBF2F8" stroke="#1D446B"/><text x="480" y="174" font-size="16" text-anchor="middle">输出节点</text></g>'
        '</g><g id="layer_arrows"><polyline points="200,155 400,169" fill="none" stroke="#1D446B" stroke-width="2"/></g>',
        "TILTED_ARROW",
    )
    # 6. Detached arrow
    _test_svg(
        "DETACHED_ARROW",
        '<g id="layer_shapes">'
        '<g id="n1"><rect x="40" y="120" width="160" height="70" rx="6" fill="#EBF2F8" stroke="#1D446B"/><text x="120" y="160" font-size="16" text-anchor="middle">输入节点</text></g>'
        '<g id="n2"><rect x="460" y="120" width="160" height="70" rx="6" fill="#EBF2F8" stroke="#1D446B"/><text x="540" y="160" font-size="16" text-anchor="middle">输出节点</text></g>'
        '</g><g id="layer_arrows"><polyline points="240,155 420,155" fill="none" stroke="#1D446B" stroke-width="2"/></g>',
        "DETACHED_ARROW",
    )
    # 7. Orphan node
    _test_svg(
        "ORPHAN_NODE",
        '<g id="layer_shapes">'
        '<g id="n1"><rect x="40" y="120" width="150" height="70" rx="6" fill="#EBF2F8" stroke="#1D446B"/><text x="115" y="160" font-size="16" text-anchor="middle">节点一</text></g>'
        '<g id="n2"><rect x="290" y="120" width="150" height="70" rx="6" fill="#EBF2F8" stroke="#1D446B"/><text x="365" y="160" font-size="16" text-anchor="middle">节点二</text></g>'
        '<g id="n3"><rect x="540" y="120" width="150" height="70" rx="6" fill="#EBF2F8" stroke="#1D446B"/><text x="615" y="160" font-size="16" text-anchor="middle">孤立节点</text></g>'
        '</g><g id="layer_arrows"><polyline points="190,155 290,155" fill="none" stroke="#1D446B" stroke-width="2"/></g>',
        "ORPHAN_NODE",
    )
    # 8. Line over text
    _test_svg(
        "LINE_OVER_TEXT",
        '<g id="layer_shapes">'
        '<g id="n1"><rect x="40" y="120" width="140" height="70" rx="6" fill="#EBF2F8" stroke="#1D446B"/><text x="110" y="160" font-size="16" text-anchor="middle">起点</text></g>'
        '<g id="n2"><rect x="260" y="120" width="160" height="70" rx="6" fill="#EBF2F8" stroke="#1D446B"/><text x="340" y="160" font-size="16" text-anchor="middle">被穿过文字</text></g>'
        '<g id="n3"><rect x="500" y="120" width="140" height="70" rx="6" fill="#EBF2F8" stroke="#1D446B"/><text x="570" y="160" font-size="16" text-anchor="middle">终点</text></g>'
        '</g><g id="layer_arrows">'
        '<polyline points="180,155 500,155" fill="none" stroke="#1D446B" stroke-width="2"/>'
        '<polyline points="180,175 260,175" fill="none" stroke="#1D446B" stroke-width="2"/>'
        '</g>',
        "LINE_OVER_TEXT",
    )
    # 9. Arrow label white mask occluding a neighboring arrow
    _test_svg(
        "LABEL_MASK_OVER_ARROW",
        '<g id="layer_shapes">'
        '<g id="n1"><rect x="40" y="60" width="140" height="60" rx="6" fill="#EBF2F8" stroke="#1D446B"/><text x="110" y="95" font-size="16" text-anchor="middle">节点甲</text></g>'
        '<g id="n2"><rect x="520" y="60" width="140" height="60" rx="6" fill="#EBF2F8" stroke="#1D446B"/><text x="590" y="95" font-size="16" text-anchor="middle">节点乙</text></g>'
        '<g id="n3"><rect x="280" y="240" width="140" height="60" rx="6" fill="#EBF2F8" stroke="#1D446B"/><text x="350" y="275" font-size="16" text-anchor="middle">节点丙</text></g>'
        '</g><g id="layer_arrows">'
        '<g id="arr_top"><polyline points="180,90 520,90" fill="none" stroke="#1D446B" stroke-width="2"/></g>'
        '<g id="arr_bot"><polyline points="350,240 350,90" fill="none" stroke="#1D446B" stroke-width="2"/>'
        '<rect x="300" y="78" width="100" height="24" fill="#FFFFFF"/><text x="350" y="94" font-size="14" text-anchor="middle">遮挡标签</text></g>'
        '</g>',
        "LABEL_MASK_OVER_ARROW",
    )
    # 10. Macro snake reversal conflicting with internal L->R flows (FLOW_REVERSAL_CLASH)
    _test_svg(
        "FLOW_REVERSAL_CLASH",
        '<g id="layer_shapes">'
        '<g id="n1"><rect x="40" y="50" width="140" height="60" rx="6" fill="#EBF2F8" stroke="#1D446B"/><text x="110" y="85" font-size="16" text-anchor="middle">阶段一</text></g>'
        '<g id="n2"><rect x="260" y="50" width="140" height="60" rx="6" fill="#EBF2F8" stroke="#1D446B"/><text x="330" y="85" font-size="16" text-anchor="middle">阶段二</text></g>'
        '<g id="n3"><rect x="480" y="50" width="140" height="60" rx="6" fill="#EBF2F8" stroke="#1D446B"/><text x="550" y="85" font-size="16" text-anchor="middle">阶段三</text></g>'
        '<g id="n4"><rect x="480" y="220" width="140" height="60" rx="6" fill="#EBF2F8" stroke="#1D446B"/><text x="550" y="255" font-size="16" text-anchor="middle">阶段四</text></g>'
        '<g id="n5"><rect x="260" y="220" width="140" height="60" rx="6" fill="#EBF2F8" stroke="#1D446B"/><text x="330" y="255" font-size="16" text-anchor="middle">阶段五</text></g>'
        '</g><g id="layer_arrows">'
        '<polyline points="180,80 260,80" fill="none" stroke="#1D446B" stroke-width="2"/>'
        '<polyline points="400,80 480,80" fill="none" stroke="#1D446B" stroke-width="2"/>'
        '<polyline points="550,110 550,220" fill="none" stroke="#1D446B" stroke-width="2"/>'
        '<polyline points="480,250 400,250" fill="none" stroke="#1D446B" stroke-width="2"/>'
        '</g>',
        "FLOW_REVERSAL_CLASH",
    )
    # 11. Unconnected decorative side badge crowding text (DECORATIVE_BADGE_CLUTTER)
    _test_svg(
        "DECORATIVE_BADGE_CLUTTER",
        '<g id="layer_shapes">'
        '<g id="n1"><rect x="40" y="100" width="220" height="75" rx="6" fill="#EBF2F8" stroke="#1D446B"/>'
        '<circle cx="72" cy="137" r="22" fill="#D5E3F0" stroke="#1D446B"/>'
        '<text x="172" y="142" font-size="16" text-anchor="middle">挤边装饰阶段卡</text></g>'
        '<g id="n2"><rect x="380" y="100" width="180" height="75" rx="6" fill="#EBF2F8" stroke="#1D446B"/><text x="470" y="142" font-size="16" text-anchor="middle">后续节点</text></g>'
        '</g><g id="layer_arrows"><polyline points="260,137 380,137" fill="none" stroke="#1D446B" stroke-width="2"/></g>',
        "DECORATIVE_BADGE_CLUTTER",
    )
    # 12. Text crowded against box edge (< 5.5px horizontal padding) (TEXT_CROWDED_TO_EDGE)
    _test_svg(
        "TEXT_CROWDED_TO_EDGE",
        '<g id="layer_shapes">'
        '<g id="n1"><rect x="40" y="100" width="120" height="60" rx="6" fill="#EBF2F8" stroke="#1D446B"/>'
        '<text x="100" y="135" font-size="16" text-anchor="middle">超宽挤边节点名</text></g>'
        '<g id="n2"><rect x="300" y="100" width="160" height="60" rx="6" fill="#EBF2F8" stroke="#1D446B"/><text x="380" y="135" font-size="16" text-anchor="middle">节点二</text></g>'
        '</g><g id="layer_arrows"><polyline points="160,130 300,130" fill="none" stroke="#1D446B" stroke-width="2"/></g>',
        "TEXT_CROWDED_TO_EDGE",
    )
    # 13. Exact boundary tiny font (6.9pt < 7.0pt on 15.0cm width, zero negative tolerance!)
    # On width=800px printed at 15.0cm (425.197pt), 12.9px = 6.86pt < 7.0pt
    _test_svg(
        "TINY_FONT_BOUNDARY",
        '<g id="layer_shapes">'
        '<g id="n1"><rect x="60" y="100" width="180" height="70" rx="6" fill="#EBF2F8" stroke="#1D446B"/>'
        '<text x="150" y="140" font-size="12.9" text-anchor="middle">边界微小字号</text></g>'
        '<g id="n2"><rect x="360" y="100" width="180" height="70" rx="6" fill="#EBF2F8" stroke="#1D446B"/>'
        '<text x="450" y="140" font-size="16" text-anchor="middle">正常字号节点</text></g>'
        '</g><g id="layer_arrows"><polyline points="240,135 360,135" fill="none" stroke="#1D446B" stroke-width="2"/></g>',
        "TINY_FONT",
    )
    # 14. Text overflowing a #layer_shapes circle perimeter
    _test_svg(
        "TEXT_CROWDED_TO_CIRCLE",
        '<g id="layer_shapes">'
        '<g id="c1"><circle cx="150" cy="150" r="34" fill="#EBF2F8" stroke="#1D446B"/>'
        '<text x="150" y="155" font-size="16" text-anchor="middle">超宽越界圆内文字</text></g>'
        '<g id="n2"><rect x="340" y="120" width="160" height="60" rx="6" fill="#EBF2F8" stroke="#1D446B"/><text x="420" y="155" font-size="16" text-anchor="middle">节点二</text></g>'
        '</g><g id="layer_arrows"><polyline points="184,150 340,150" fill="none" stroke="#1D446B" stroke-width="2"/></g>',
        "TEXT_CROWDED_TO_EDGE",
    )
    # 15. Diamond decision polygon emitting 2 branches from the SAME vertex (DIAMOND_SHARED_EXIT)
    _test_svg(
        "DIAMOND_SHARED_EXIT",
        '<g id="layer_shapes">'
        '<g id="d1"><polygon points="200,110 270,150 200,190 130,150" fill="#FFF7ED" stroke="#9A3412"/>'
        '<text x="200" y="155" font-size="15" text-anchor="middle">判定?</text></g>'
        '<g id="n2"><rect x="420" y="60" width="150" height="55" rx="6" fill="#EBF2F8" stroke="#1D446B"/><text x="495" y="92" font-size="15" text-anchor="middle">分支一</text></g>'
        '<g id="n3"><rect x="420" y="190" width="150" height="55" rx="6" fill="#EBF2F8" stroke="#1D446B"/><text x="495" y="222" font-size="15" text-anchor="middle">分支二</text></g>'
        '</g><g id="layer_arrows">'
        '<polyline points="270,150 340,150 340,87 420,87" fill="none" stroke="#1D446B" stroke-width="2"/>'
        '<polyline points="270,150 340,150 340,217 420,217" fill="none" stroke="#1D446B" stroke-width="2"/>'
        '</g>',
        "DIAMOND_SHARED_EXIT",
    )

    # 16. Iter9 FLOWCHART_RAINBOW_OVERUSE (4+ distinct mid/high-saturation hues -> WARN default, FAIL under --strict-palette; monochrome + 1 accent -> SAFE)
    import render_cumcm_figure as rcf

    rainbow_svg = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<svg xmlns="http://www.w3.org/2000/svg" width="800" height="360" viewBox="0 0 800 360">\n'
        '<rect width="800" height="360" fill="#FFFFFF"/>\n'
        '<g id="layer_shapes">'
        '<g id="r1"><rect x="30" y="120" width="140" height="60" rx="6" fill="#C85A5A" stroke="#7F2F2F"/><text x="100" y="155" font-size="15" fill="#FFFFFF" text-anchor="middle">红节点</text></g>'
        '<g id="r2"><rect x="220" y="120" width="140" height="60" rx="6" fill="#C8964A" stroke="#7F5C24"/><text x="290" y="155" font-size="15" fill="#FFFFFF" text-anchor="middle">橙节点</text></g>'
        '<g id="r3"><polygon points="480,105 550,150 480,195 410,150" fill="#4B9A6E" stroke="#265A3D"/><text x="480" y="155" font-size="15" fill="#FFFFFF" text-anchor="middle">绿菱形</text></g>'
        '<g id="r4"><polygon points="615,120 765,120 745,180 595,180" fill="#4B78B4" stroke="#25446E"/><text x="680" y="155" font-size="15" fill="#FFFFFF" text-anchor="middle">蓝输出</text></g>'
        '</g><g id="layer_arrows">'
        '<polyline points="170,150 220,150" fill="none" stroke="#334155" stroke-width="2"/>'
        '<polyline points="360,150 410,150" fill="none" stroke="#334155" stroke-width="2"/>'
        '<polyline points="550,150 605,150" fill="none" stroke="#334155" stroke-width="2"/>'
        '</g></svg>\n'
    )
    rainbow_path_svg = rainbow_svg.replace(
        '<polygon points="615,120 765,120 745,180 595,180" fill="#4B78B4" stroke="#25446E"/>',
        '<path d="M 615 120 L 765 120 L 745 180 L 595 180 Z" fill="#4B78B4" stroke="#25446E"/>',
    )
    rb_svg_p = os.path.join(svg_dir, "FLOWCHART_RAINBOW_CLI.svg")
    rb_png_p = os.path.join(svg_dir, "FLOWCHART_RAINBOW_CLI.png")
    _write(rb_svg_p, rainbow_svg)
    r_rb_warn = subprocess.run([sys.executable, RENDER_PY, rb_svg_p, rb_png_p, "--print-cm", "15.0"], capture_output=True, text=True, encoding="utf-8", errors="ignore")
    r_rb_strict = subprocess.run([sys.executable, RENDER_PY, rb_svg_p, rb_png_p, "--print-cm", "15.0", "--strict-palette"], capture_output=True, text=True, encoding="utf-8", errors="ignore")
    rb_out_w = r_rb_warn.stdout + "\n" + r_rb_warn.stderr
    rb_out_s = r_rb_strict.stdout + "\n" + r_rb_strict.stderr
    rb_iss, rb_st = rcf.audit_svg_source(rainbow_path_svg, print_cm=15.0)
    rb_strict_iss, _ = rcf.audit_svg_source(rainbow_path_svg, print_cm=15.0, strict_palette=True)
    rb_ok = (
        len(rb_iss) == 0
        and rb_st.get("distinct_chromatic_hues", 0) >= 4
        and any("FLOWCHART_RAINBOW_OVERUSE" in w for w in rb_st.get("warnings", []))
        and any("FLOWCHART_RAINBOW_OVERUSE" in e for e in rb_strict_iss)
        and r_rb_warn.returncode == 0
        and "WARN: FLOWCHART_RAINBOW_OVERUSE" in rb_out_w
        and r_rb_strict.returncode != 0
        and "FAIL: FLOWCHART_RAINBOW_OVERUSE" in rb_out_s
    )
    results.append((
        "render_cumcm_figure: FLOWCHART_RAINBOW_OVERUSE",
        rb_ok,
        f"hues={rb_st.get('distinct_chromatic_hues')}, cli_w_rc={r_rb_warn.returncode}, cli_s_rc={r_rb_strict.returncode}",
    ))

    mono_svg = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<svg xmlns="http://www.w3.org/2000/svg" width="800" height="360" viewBox="0 0 800 360">\n'
        '<rect width="800" height="360" fill="#FFFFFF"/>\n'
        '<g id="layer_shapes">'
        '<g id="m1"><rect x="30" y="120" width="140" height="60" rx="6" fill="#F8FAFC" stroke="#334155"/><text x="100" y="155" font-size="15" text-anchor="middle">数据输入</text></g>'
        '<g id="m2"><rect x="220" y="120" width="140" height="60" rx="6" fill="#F1F5F9" stroke="#334155"/><text x="290" y="155" font-size="15" text-anchor="middle">特征构建</text></g>'
        '<g id="m3"><polygon points="480,105 550,150 480,195 410,150" fill="#EBF2F8" stroke="#1D446B"/><text x="480" y="155" font-size="15" text-anchor="middle">收敛判定</text></g>'
        '<g id="m4"><rect x="605" y="120" width="150" height="60" rx="6" fill="#1D446B" stroke="#1D446B"/><text x="680" y="155" font-size="15" fill="#FFFFFF" text-anchor="middle">核心输出</text></g>'
        '</g><g id="layer_arrows">'
        '<polyline points="170,150 220,150" fill="none" stroke="#334155" stroke-width="2"/>'
        '<polyline points="360,150 410,150" fill="none" stroke="#334155" stroke-width="2"/>'
        '<polyline points="550,150 605,150" fill="none" stroke="#334155" stroke-width="2"/>'
        '</g></svg>\n'
    )
    mn_iss, mn_st = rcf.audit_svg_source(mono_svg, print_cm=15.0, strict_palette=True)
    mn_ok = (
        len(mn_iss) == 0
        and mn_st.get("distinct_chromatic_hues", 99) <= 1
        and len(mn_st.get("warnings", [])) == 0
    )
    results.append((
        "render_cumcm_figure: FLOWCHART_MONOCHROME_ACCENT_SAFE",
        mn_ok,
        f"hues={mn_st.get('distinct_chromatic_hues')}, warns={len(mn_st.get('warnings', []))}",
    ))


def run_plot_and_diagram_kit_tests(tmp_root, results):
    import matplotlib.pyplot as plt
    import numpy as np
    from pptx import Presentation
    import cumcm_plot_kit as pk
    from cumcm_diagram_kit import CUMCMDiagram

    pk.apply_cumcm_style()

    # 1. TRUNCATED_BAR_AXIS
    fig, ax = plt.subplots(figsize=(5, 3))
    ax.bar(["A", "B", "C"], [80, 90, 95])
    ax.set_ylim(50, 100)
    errs = pk.check_mpl_collisions(fig)
    plt.close(fig)
    results.append(("cumcm_plot_kit: TRUNCATED_BAR_AXIS", any("TRUNCATED_BAR_AXIS" in e for e in errs), str(errs[:1])))

    # 2. DIVERGING_ON_NONNEG
    fig, ax = plt.subplots(figsize=(5, 3))
    ax.imshow(np.abs(np.arange(16).reshape(4, 4)) + 1.0, cmap="RdBu_r")
    errs = pk.check_mpl_collisions(fig)
    plt.close(fig)
    results.append(("cumcm_plot_kit: DIVERGING_ON_NONNEG", any("DIVERGING_ON_NONNEG" in e for e in errs), str(errs[:1])))

    # 3. OVERLAP_TEXT
    fig, ax = plt.subplots(figsize=(5, 3))
    ax.plot([0, 1], [0, 1])
    ax.text(0.5, 0.5, "文本一", fontsize=12)
    ax.text(0.51, 0.5, "文本二", fontsize=12)
    errs = pk.check_mpl_collisions(fig)
    plt.close(fig)
    results.append(("cumcm_plot_kit: OVERLAP_TEXT", any("OVERLAP_TEXT" in e for e in errs), str(errs[:1])))

    # 4. LEGEND_OVER_DATA
    fig, ax = plt.subplots(figsize=(5, 3))
    x = np.linspace(0, 1, 20)
    ax.plot(x, np.full_like(x, 0.5), label="水平核心曲线")
    ax.legend(loc="center")
    errs = pk.check_mpl_collisions(fig)
    plt.close(fig)
    results.append(("cumcm_plot_kit: LEGEND_OVER_DATA", any("LEGEND_OVER_DATA" in e for e in errs), str(errs[:1])))

    # 4b. Unboxed text over plotted scatter marker (TEXT_OVER_DATA)
    fig, ax = plt.subplots(figsize=(5, 3))
    ax.scatter([0.5], [0.5], s=40)
    ax.text(0.5, 0.5, "压点标注", ha="center", va="center", fontsize=10)
    errs = pk.check_mpl_collisions(fig)
    plt.close(fig)
    results.append(("cumcm_plot_kit: TEXT_OVER_DATA", any("TEXT_OVER_DATA" in e for e in errs), str(errs[:1])))

    # 4c. 3-point vertical polyline piercing unboxed text (closes 2-point REFLINE_COLLISION bypass!)
    fig, ax = plt.subplots(figsize=(5, 3))
    ax.plot([0.5, 0.5, 0.5], [0.0, 0.5, 1.0], linestyle="--")
    ax.text(0.5, 0.5, "被三点竖线穿过", ha="center", va="center", fontsize=10)
    errs = pk.check_mpl_collisions(fig)
    plt.close(fig)
    results.append(("cumcm_plot_kit: REFLINE_3PT_BYPASS", any("REFLINE_COLLISION" in e for e in errs), str(errs[:1])))

    # 4d. Boxed text padded bbox grazing adjacent text (bbox pad expansion check!)
    fig, ax = plt.subplots(figsize=(5, 3))
    ax.set_xlim(0, 10); ax.set_ylim(0, 10)
    ax.text(5.0, 5.0, "带框注记", ha="left", va="center", fontsize=10, bbox=dict(boxstyle="round,pad=0.6", fc="#EBF2F8"))
    ax.text(4.85, 5.0, "贴框左字", ha="right", va="center", fontsize=10)
    errs = pk.check_mpl_collisions(fig)
    plt.close(fig)
    results.append(("cumcm_plot_kit: BBOX_PAD_OVERLAP", any("OVERLAP_TEXT" in e for e in errs), str(errs[:1])))

    # 5. Clean save_cumcm_fig MUST emit editable text-preserved SVG + NATIVE editable PPTX chart (ZERO pasted PNGs!)
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    plot_out = os.path.join(tmp_root, "plot_editable_out")
    fig, ax = plt.subplots(figsize=(5.5, 3.2))
    ax.plot([1, 2, 3, 4], [2.1, 3.4, 4.0, 5.2], color="#1D446B", label="基准曲线")
    ax.set_xlabel("时间 (h)")
    ax.set_ylabel("温度 (°C)")
    ax.legend(loc="upper left", frameon=False)
    res = pk.save_cumcm_fig(fig, plot_out, "fig_clean_test", audit=True)
    svg_p = res.get("svg", "")
    pptx_p = res.get("pptx", "")
    svg_ok = os.path.isfile(svg_p) and ("<text" in open(svg_p, encoding="utf-8").read())
    prs_p = Presentation(pptx_p) if os.path.isfile(pptx_p) else None
    n_pics = sum(1 for sl in prs_p.slides for sh in sl.shapes if sh.shape_type == MSO_SHAPE_TYPE.PICTURE) if prs_p else 99
    n_charts = sum(1 for sl in prs_p.slides for sh in sl.shapes if sh.has_chart) if prs_p else 0
    results.append(("cumcm_plot_kit: NATIVE_PPTX_CHART_NO_PNG", svg_ok and n_pics == 0 and n_charts >= 1, f"svg_text={svg_ok}, pics={n_pics}, charts={n_charts}"))

    # 5b. Heatmap save_cumcm_fig MUST emit native colored PPTX table (ZERO pasted PNGs!)
    fig_h, ax_h = plt.subplots(figsize=(4.5, 3.8))
    ax_h.imshow(np.arange(16).reshape(4, 4) + 1.0, cmap="YlGnBu")
    res_h = pk.save_cumcm_fig(fig_h, plot_out, "fig_heat_test", audit=True)
    prs_h = Presentation(res_h["pptx"])
    h_pics = sum(1 for sl in prs_h.slides for sh in sl.shapes if sh.shape_type == MSO_SHAPE_TYPE.PICTURE)
    h_tabs = sum(1 for sl in prs_h.slides for sh in sl.shapes if sh.has_table)
    results.append(("cumcm_plot_kit: NATIVE_PPTX_HEATMAP_TABLE", h_pics == 0 and h_tabs >= 1, f"pics={h_pics}, tables={h_tabs}"))

    # 6. CUMCMDiagram PPTX MUST preserve arrow label textboxes, SVG rich sub/sup, Drawio waypoints & masked audit preview
    diag_out = os.path.join(tmp_root, "diag_pptx_out")
    d = CUMCMDiagram(width=760, height=260)
    na = d.add_box(50, 80, 200, 75, "K_2O与R^2模块", tone="slate")
    nb = d.add_box(460, 80, 200, 75, "输出模块", tone="navy")
    d.connect(na, nb, src_side="right", dst_side="left", via=[(355, 117.5)], label="实测箭标")
    bundle = d.export_bundle(diag_out, "fig_diag_test", title="测试架构", emit_mask=True)
    prs = Presentation(bundle["pptx"])
    all_texts = [sh.text for sl in prs.slides for sh in sl.shapes if sh.has_text_frame]
    has_arrow_lbl = any("实测箭标" in t for t in all_texts)
    svg_txt = open(bundle["svg"], encoding="utf-8").read()
    has_tspan = ('baseline-shift="sub"' in svg_txt) and ('baseline-shift="super"' in svg_txt)
    drawio_txt = open(bundle["drawio"], encoding="utf-8").read()
    has_waypoints = '<Array as="points">' in drawio_txt
    has_mask = bool(bundle.get("masked")) and os.path.isfile(bundle["masked"])
    clean_bundle = len(bundle["issues"]) == 0
    results.append(("cumcm_diagram_kit: PPTX_SVG_DRAWIO_MASK_ALL", has_arrow_lbl and has_tspan and has_waypoints and has_mask and clean_bundle, f"lbl={has_arrow_lbl}, tspan={has_tspan}, via={has_waypoints}, mask={has_mask}, issues={bundle['issues']}"))


    # 6b. Open-source SVG icon sourcing & vector embedding kit (cumcm_icon_kit)
    import cumcm_icon_kit as ik
    fig_ic, ax_ic = plt.subplots(figsize=(4, 3))
    ax_ic.set_xlim(0, 10); ax_ic.set_ylim(0, 10)
    patches = ik.embed_svg_icon_in_axes(ax_ic, "mdi:run-fast", 5, 5, size_data=2.0, color="#1D446B")
    plt.close(fig_ic)
    grp_svg = ik.build_inline_svg_group("tabler:radar-2", 10, 10, 32, color="#1D446B")
    icon_ok = len(patches) >= 1 and 'data-icon="tabler:radar-2"' in grp_svg
    results.append(("cumcm_icon_kit: SOURCED_SVG_MPL_AND_DIAGRAM", icon_ok, f"mpl_patches={len(patches)}"))

    # 7. R4 Red-Team plot collision fixes: boxed spine crossing, curve piercing legend even with scatter markers, cross-subplot collision
    fig_sp, ax_sp = plt.subplots(figsize=(5, 3.2))
    ax_sp.plot([0, 1, 2], [10, 20, 30])
    ax_sp.text(0.0, 20.0, "越界绿框标注", ha="center", va="center",
               bbox=dict(boxstyle="round,pad=0.35", facecolor="#E8F5E9", edgecolor="#2E7D32"))
    sp_issues = pk.check_mpl_collisions(fig_sp)
    plt.close(fig_sp)
    results.append(("cumcm_plot_kit: BOXED_SPINE_COLLISION", any("SPINE_COLLISION" in x for x in sp_issues), str(sp_issues[:1])))

    fig_lc, ax_lc = plt.subplots(figsize=(5, 3.2))
    xs_c = np.linspace(0, 10, 80)
    ax_lc.plot(xs_c, xs_c * 1.0, label="拟合主曲线")
    ax_lc.scatter([0.5, 9.5], [0.5, 9.5], label="稀疏实测点")
    ax_lc.legend(loc="center")
    lc_issues = pk.check_mpl_collisions(fig_lc)
    plt.close(fig_lc)
    results.append(("cumcm_plot_kit: LEGEND_OVER_CURVE_WITH_SCATTER", any("LEGEND_OVER_DATA" in x for x in lc_issues), str(lc_issues[:1])))

    fig_cs, (ax_t, ax_b) = plt.subplots(2, 1, figsize=(5, 3.6))
    fig_cs.subplots_adjust(hspace=0.22)
    ax_t.plot([0, 1], [0, 1]); ax_t.set_xlabel("上排很长横轴标签")
    ax_b.plot([0, 1], [0, 1]); ax_b.set_title("(b) 下排碰撞子图标题")
    cs_issues = pk.check_mpl_collisions(fig_cs)
    plt.close(fig_cs)
    results.append(("cumcm_plot_kit: CROSS_SUBPLOT_COLLISION", any("CROSS_SUBPLOT_COLLISION" in x or "AXIS_LABEL_OVER_SUBPLOT" in x for x in cs_issues), str(cs_issues[:2])))

    # 8. R4 Red-Team scifigure_bridge fixes: score <= 10.0, from/to edge compatibility & zero orphan nodes
    import scifigure_bridge as sfb
    plan_fig = {
        "id": "fig_r4_bridge",
        "title": "并行优化求解算法架构流程图",
        "kind": "roadmap pipeline workflow algorithm",
        "nodes": [
            {"id": "a", "title": "输入数据"},
            {"id": "b", "title": "分支模型一"},
            {"id": "c", "title": "分支模型二"},
            {"id": "d", "title": "综合输出"},
        ],
        "edges": [
            {"from": "a", "to": "b", "label": "分流", "tier": "parallel"},
            {"source": "a", "target": "c", "label": "分流", "tier": "parallel"},
            {"from": "b", "to": "d", "label": "汇流"},
            {"source": "c", "target": "d", "label": "汇流"},
        ],
    }
    best_a, ranked_a = sfb._select_best_archetype(plan_fig)
    max_sc = max(r["total_score"] for r in ranked_a)
    diag_b = sfb._render_diagram_from_plan(plan_fig, best_a, [])
    b_out = os.path.join(tmp_root, "r4_bridge_out")
    b_res = diag_b.export_bundle(b_out, "fig_r4_bridge", emit_mask=False)
    no_orphan = not any("ORPHAN_NODE" in x for x in b_res.get("issues", []))
    results.append(("scifigure_bridge: SCORE_CAP_AND_EDGE_ALIAS", max_sc <= 10.0 and no_orphan, f"max_score={max_sc}, issues={b_res.get('issues', [])}"))

    # 9. R4 Red-Team Word exporter fixes: no \multirow/\left/\caption mojibake, balanced braces, real xrefs, post-export gate
    import cumcm_build_paper as cbp
    wd_dir = pathlib.Path(tmp_root) / "r4_word_test"
    wd_dir.mkdir(parents=True, exist_ok=True)
    sample_tex = wd_dir / "main.tex"
    sample_tex.write_text(
        "\\documentclass{cumcm}\n"
        "\\title{基于 $\\mathrm{C}_4$ 指标与 $\\hat{Y}$ 的测试}\n"
        "\\keywords{$\\mathrm{C}_4$ 指标 \\quad 高斯过程 \\quad 优化}\n"
        "\\begin{document}\n"
        "\\begin{abstract}\n"
        "本文在 $400^\\circ\\mathrm{C}$ 下构建公式\\eqref{eq:m1}与表\\ref{tab:t1}，参考\\upcite{ref1}。\n"
        "\\end{abstract}\n"
        "\\section{模型建立}\n"
        "\\begin{equation}\n\\hat{Y} = \\exp\\left(-\\frac{x}{2}\\right) \\label{eq:m1}\n\\end{equation}\n"
        "\\begin{table}[htbp]\n\\caption{含 $\\mathrm{C}_4$ 的对比表}\\label{tab:t1}\n"
        "\\begin{tabular}{cc}\\toprule\n"
        "\\multicolumn{2}{c}{分组指标} \\\\ \\midrule\n"
        "\\multirow{2}{*}{组一} & 12.3 \\\\ \\bottomrule\n"
        "\\end{tabular}\\end{table}\n"
        "\\begin{algorithm}[htbp]\\caption{迭代求解算法}\\label{alg:a1}\n"
        "\\begin{algorithmic}\n\\State 计算 $\\ln\\det(\\mathbf{M})$\n\\end{algorithmic}\\end{algorithm}\n"
        "\\aideclaration{本队使用了人工智能辅助润色，全部公式与结果由队员独立核验，详见支撑材料。}\n"
        "\\begin{thebibliography}{9}\n\\bibitem{ref1} 张三. 数学建模方法[J]. 科学学报, 10(1): 1-5.\n\\end{thebibliography}\n"
        "\\begin{appendices}\n\\section{核心代码}\n完整脚本见支撑材料。\n\\end{appendices}\n"
        "\\end{document}\n",
        encoding="utf-8",
    )
    ms = cbp.parse_latex_manuscript(sample_tex)
    out_docx = wd_dir / "main.docx"
    cbp.generate_word_manuscript(ms, out_docx)
    wa = cbp.audit_word_docx(out_docx)
    from docx import Document as _DocxDoc
    d_chk = _DocxDoc(str(out_docx))
    all_wtxt = "\n".join([p.text for p in d_chk.paragraphs] + [c.text for t in d_chk.tables for r in t.rows for c in r.cells])
    all_xml = d_chk.element.xml
    app_after_ref = all_wtxt.find("附  录") > all_wtxt.find("参考文献") > all_wtxt.find("AI 工具使用声明")
    xref_ok = ("(1)" in all_wtxt) and ("[1]" in all_wtxt) and ("表1" in all_wtxt or "表 1" in all_wtxt)
    math_ok = (
        (("exp" in all_wtxt) or ("m:oMath" in all_xml and "exp" in all_xml))
        and (("400°C" in all_wtxt) or ("400" in all_xml and "°C" in all_xml))
        and ("μlti" not in all_wtxt) and ("μlti" not in all_xml)
        and ("≤ft" not in all_wtxt) and ("≤ft" not in all_xml)
        and ("∩tion" not in all_wtxt) and ("∩tion" not in all_xml)
    )
    results.append(("cumcm_build_paper: WORD_CLEAN_EXPORT_AND_ORDER", wa["passed"] and app_after_ref and xref_ok and math_ok, f"audit={wa['errors']}, order={app_after_ref}, xref={xref_ok}, math={math_ok}"))

    # Negative check: audit_word_docx MUST reject mojibake / unresolved refs / truncated braces
    bad_docx = wd_dir / "bad.docx"
    bd = _DocxDoc()
    bd.add_paragraph("摘  要")
    bd.add_paragraph("出现 μltirow 与 ≤ft 坏码")
    bd.add_paragraph("未解析引用 [ref1] 和 (eq:x)")
    bd.add_paragraph("截断关键词：{C_4")
    bd.add_paragraph("AI 工具使用声明")
    bd.save(str(bad_docx))
    bad_wa = cbp.audit_word_docx(bad_docx)
    results.append(("cumcm_build_paper: WORD_AUDIT_CATCHES_CORRUPTION", (not bad_wa["passed"]) and bad_wa["error_count"] >= 3, f"errs={bad_wa['error_count']}"))

    # 9b. Iter5 Word visual readability fixes: empty OMML cell, page_break_before, \text{\eqref}, \rule, quotes, tblHeader & tabularx layout
    import zipfile as _zf
    from lxml import etree as _et
    from docx.enum.text import WD_ALIGN_PARAGRAPH as _WD_ALIGN
    from docx.shared import Pt as _Pt

    i5_dir = pathlib.Path(tmp_root) / "iter5_word_polish"
    i5_dir.mkdir(parents=True, exist_ok=True)
    long_abs_chunk = "本文构建多物理场守恒求解框架并开展定量验证与参数反演分析，误差收束至千分位以内。" * 18
    i5_tex = i5_dir / "main.tex"
    i5_tex.write_text(
        "\\documentclass{cumcm}\n"
        "\\title{Iter5 Word 真实渲染可读性回归测试}\n"
        "\\keywords{守恒离散 \\quad 参数反演 \\quad 鲁棒验证}\n"
        "\\begin{document}\n"
        "\\begin{abstract}\n"
        + long_abs_chunk + "\n\n"
        "实验表明主模型与解析基准一致，各项约束均满足工程安全边界。\n"
        "\\end{abstract}\n"
        "\\section{问题重述}\n"
        "参考既有文献\\upcite{ref1}，给出控制方程\\eqref{eq:pde_a}与初始条件\\eqref{eq:init_b}。\n"
        "\\begin{equation}\n"
        "\\begin{aligned}\n"
        "U(t) ={}& U_m + a_1(1 - u) \\\\\n"
        "        & + A_1(\\mathrm{e}^{-\\lambda_1 t} - \\mathrm{e}^{-\\lambda_1 T}).\n"
        "\\end{aligned}\n"
        "\\label{eq:pde_a}\n"
        "\\end{equation}\n"
        "\\begin{equation}\n"
        "T(x, 0) = T_0.\n"
        "\\label{eq:init_b}\n"
        "\\end{equation}\n"
        "\\begin{equation}\n"
        "\\min_{L} L \\quad \\text{s.t.} \\quad\n"
        "\\begin{cases}\n"
        "0.6 \\le L \\le 25.0, \\\\\n"
        "T(x,t)\\ \\text{满足式 \\eqref{eq:pde_a}--\\eqref{eq:init_b} 且对照表 \\ref{tab:num1}}.\n"
        "\\end{cases}\n"
        "\\label{eq:opt_c}\n"
        "\\end{equation}\n"
        "\\noindent\\rule{\\textwidth}{0.8pt}\n"
        "\\noindent\\textbf{算法 1：迭代验证流程}\n"
        "\\begin{enumerate}\n"
        "\\item 初始化网格并求解。\n"
        "\\end{enumerate}\n"
        "\\noindent\\rule[-0.5ex]{4cm}{1.2pt}\n\n"
        "\\begin{table}[htbp]\n\\caption{基准对比数据}\\label{tab:num1}\n"
        "\\begin{tabular}{lrr}\\toprule\n"
        "时刻 & 模拟值 & 实测值 \\\\\n\\midrule\n"
        "0 & 37.00 & 37.00 \\\\\n30 & 37.10 & 37.10 \\\\\n"
        "\\bottomrule\n\\end{tabular}\\end{table}\n"
        "\\begin{algorithm}[htbp]\\caption{辅助算法框}\\label{alg:aux}\n"
        "\\begin{algorithmic}\n\\State 输出最终参数。\n\\end{algorithmic}\\end{algorithm}\n"
        "\\aideclaration{本参赛队使用人工智能工具辅助代码调试，全部公式与结果由队员独立核验，详细情况见支撑材料。}\n"
        "\\begin{thebibliography}{9}\n"
        "\\bibitem{ref1} Delaille A, Perrin M. Study of the ``coup de fouet'' of lead-acid cells[J]. Journal of Power Sources, 2006, 158(2): 1019--1028.\n"
        "\\end{thebibliography}\n"
        "\\begin{appendices}\n"
        "\\section{支撑材料清单}\n"
        "\\begin{table}[htbp]\n\\caption{核心文件索引}\\label{tab:files}\n"
        "\\begin{tabularx}{\\textwidth}{l Y}\\toprule\n"
        "文件名 & 功能与内容说明 \\\\\n\\midrule\n"
        "\\texttt{solver.py} & 主模型与基线模型统一求解脚本 \\\\\n"
        "\\texttt{results.csv} & 全量数值检验结果汇总表 \\\\\n"
        "\\bottomrule\n\\end{tabularx}\\end{table}\n"
        "\\end{appendices}\n"
        "\\end{document}\n",
        encoding="utf-8",
    )
    i5_ms = cbp.parse_latex_manuscript(i5_tex)
    i5_docx = i5_dir / "main.docx"
    cbp.generate_word_manuscript(i5_ms, i5_docx)
    i5_wa = cbp.audit_word_docx(i5_docx, source_stats=i5_ms["source_stats"])

    with _zf.ZipFile(str(i5_docx), "r") as zf_i5:
        i5_root = _et.fromstring(zf_i5.read("word/document.xml"))
    i5_doc = _DocxDoc(str(i5_docx))

    # Test 9b-1: Zero empty <m:mr>/<m:e> cells & zero-width space injected into aligned continuation cell
    mr_e_nodes = i5_root.xpath("//*[local-name()='mr']/*[local-name()='e']")
    empty_mr_e = [e for e in mr_e_nodes if len(e) == 0]
    zwsp_mr_e = [
        e for e in mr_e_nodes
        if "".join(t.text or "" for t in e.xpath(".//*[local-name()='t']")) == "\u200b"
    ]
    results.append((
        "cumcm_build_paper: WORD_OMML_NO_EMPTY_MR_CELL",
        i5_wa["passed"] and len(mr_e_nodes) >= 4 and len(empty_mr_e) == 0 and len(zwsp_mr_e) >= 1,
        f"total_e={len(mr_e_nodes)}, empty={len(empty_mr_e)}, zwsp={len(zwsp_mr_e)}",
    ))

    # Test 9b-2: No standalone page-break paragraph; H1 uses page_break_before=True; compact abstract line spacing
    br_page_nodes = i5_root.xpath("//*[local-name()='br' and @*[local-name()='type']='page']")
    h1_paras = [p for p in i5_doc.paragraphs if "问题重述" in p.text]
    abs_paras_i5 = [p for p in i5_doc.paragraphs if "多物理场守恒求解框架" in p.text]
    h1_pbb = bool(h1_paras and h1_paras[0].paragraph_format.page_break_before)
    abs_sp_ok = bool(
        abs_paras_i5
        and abs_paras_i5[0].paragraph_format.line_spacing is not None
        and 1.11 <= float(abs_paras_i5[0].paragraph_format.line_spacing) <= 1.16
        and abs_paras_i5[0].paragraph_format.space_after == _Pt(2)
    )
    results.append((
        "cumcm_build_paper: WORD_PAGE_BREAK_BEFORE_AND_ABS_TIGHT",
        len(br_page_nodes) == 0 and h1_pbb and abs_sp_ok,
        f"br_page={len(br_page_nodes)}, h1_pbb={h1_pbb}, abs_sp_ok={abs_sp_ok}",
    ))

    # Test 9b-3: \text{\eqref{...}} resolved inside OMML, \rule{...}{0.8pt} stripped, ``...'' -> “...”
    omml_joined = "\n".join(
        "".join(t.text or "" for t in om.xpath(".//*[local-name()='t']"))
        for om in i5_root.xpath("//*[local-name()='oMath']")
    )
    body_joined = "\n".join(p.text for p in i5_doc.paragraphs)
    xref_math_ok = ("(1)–(2)" in omml_joined) and ("eq:pde_a" not in omml_joined) and ("eq:init_b" not in omml_joined) and ("表 1" in omml_joined or "对照表 1" in omml_joined)
    rule_clean_ok = ("0.8pt" not in body_joined) and ("1.2pt" not in body_joined) and ("算法 1：迭代验证流程" in body_joined)
    quote_clean_ok = ("“coup de fouet”" in body_joined) and ("``" not in body_joined) and ("''" not in body_joined)
    results.append((
        "cumcm_build_paper: WORD_MATH_XREF_RULE_QUOTES",
        i5_wa["passed"] and xref_math_ok and rule_clean_ok and quote_clean_ok,
        f"xref_math={xref_math_ok}, rule={rule_clean_ok}, quote={quote_clean_ok}",
    ))

    # Test 9b-4: Data three-line tables carry <w:tblHeader/>; 2-col tabularx allocates ~32%/68% width & left-aligns description col
    tbl_hdr_nodes = i5_root.xpath("//*[local-name()='tblHeader']")
    file_tbl = i5_doc.tables[-1]
    grid_cols = [int(gc.get(f"{{{cbp.WML_NS}}}w")) for gc in file_tbl._tbl.xpath(".//*[local-name()='gridCol']")]
    ratio_ok = len(grid_cols) == 2 and (grid_cols[0] / sum(grid_cols)) < 0.40 and (grid_cols[1] / sum(grid_cols)) > 0.60
    desc_left_ok = file_tbl.cell(1, 1).paragraphs[0].alignment == _WD_ALIGN.LEFT
    results.append((
        "cumcm_build_paper: WORD_TBL_HEADER_AND_TABULARX_LAYOUT",
        len(tbl_hdr_nodes) == 3 and i5_wa["tbl_header_count"] == 3 and ratio_ok and desc_left_ok,
        f"tbl_headers={len(tbl_hdr_nodes)}, grid_cols={grid_cols}, desc_left={desc_left_ok}",
    ))

    # Test 9b-5: audit_word_docx blocks bare xref labels (eq:..., tab:...), isolated pt leaks (0.8pt), and empty <m:mr>/<m:e>
    bad_i5_docx = i5_dir / "bad_i5.docx"
    bd5 = _DocxDoc()
    bd5.add_paragraph("摘  要")
    bd5.add_paragraph("满足式 eq:pde_main 与表 tab:summary_1")
    bd5.add_paragraph("0.8pt")
    p_bad_omml = bd5.add_paragraph()
    bad_om = cbp._m_el("oMath")
    bad_m = cbp._m_sub(bad_om, "m")
    bad_mr = cbp._m_sub(bad_m, "mr")
    cbp._m_sub(bad_mr, "e")
    p_bad_omml._p.append(bad_om)
    bd5.add_paragraph("AI 工具使用声明")
    bd5.save(str(bad_i5_docx))
    bad5_wa = cbp.audit_word_docx(bad_i5_docx)
    bad5_errs = " | ".join(bad5_wa["errors"])
    results.append((
        "cumcm_build_paper: WORD_AUDIT_BLOCKS_BARE_XREF_PT_EMPTY_OMML",
        (not bad5_wa["passed"])
        and ("WORD_UNRESOLVED_XREF" in bad5_errs)
        and ("WORD_RAW_DIM_LEAK" in bad5_errs)
        and ("WORD_EMPTY_OMML_CELL" in bad5_errs),
        f"errs={bad5_wa['errors']}",
    ))

    # 9c. Iter6 Word visual fixes: inline \Else, unnumbered \Require/\Ensure, WORD_ALGO_EMPTY_BRANCH,
    #     wide symbol cols + comma-split OMML, <w:keepNext/> header, Unicode minus, superscript sorted cites,
    #     deduplicated Appendix A heading, and clean ai_declaration.docx
    i6_dir = pathlib.Path(tmp_root) / "iter6_word_polish"
    i6_dir.mkdir(parents=True, exist_ok=True)
    _write(str(i6_dir / "verified_ledger.json"), json.dumps({"entries": [{"key": "n", "value": 101, "source_script": "s.py", "kind": "computed"}]}))
    _write(str(i6_dir / "verified_refs.json"), json.dumps({"references": [{"key": f"r{k}", "author": f"Auth{k}", "title": f"Paper{k}", "year": "1999"} for k in range(1, 13)]}))
    bib_12 = "\n".join(f"\\bibitem{{r{k}}} Author{k}. Reference title {k}[J]. Journal, {k}(1): 1--5." for k in range(1, 13))
    i6_tex = i6_dir / "main.tex"
    i6_tex.write_text(
        "\\documentclass{cumcm}\n"
        "\\title{Iter6 Word 排版与算法完整度回归测试}\n"
        "\\keywords{精确算法 \\quad 符号宽列 \\quad 上标引用}\n"
        "\\begin{document}\n"
        "\\begin{abstract}\n"
        "本文验证算法分支保真、符号列宽与引用排序压缩\\upcite{r10,r5,r11,r12}。\n"
        "\\end{abstract}\n"
        "\\section{符号说明}\n"
        "\\begin{table}[!htbp]\n\\caption{核心符号汇总}\\label{tab:sym6}\n"
        "\\begin{tabularx}{\\textwidth}{c Y c Y}\\toprule\n"
        "符号 & 含义 & 符号 & 含义 \\\\\\midrule\n"
        "$E_{rv}, \\chi^2, V_{\\mathrm{C}}, p_{\\mathrm{exact}}$ & 统计检验量 & $n_i, D_{k,m}, a_{m,r,k}$ & 槽型需求与配置 \\\\\n"
        "$U, r_{\\mathrm{rb}}, q, z_{jk}, r_{\\mathrm{M}}, D_{\\mathrm{F}}$ & 综合检验统计量 & $\\mathcal{A}_c, \\rho_{jk}^{(c)}, \\mathbf{R}^{(c)}, T_{jk}^{(c)}$ & 相关阵与变差阵 \\\\\n"
        "\\bottomrule\\end{tabularx}\\end{table}\n"
        "\\section{模型求解}\n"
        "结合既有结论\\cite{r10,r5,r11,r12}与两篇对照\\upcite{r4,r3}，执行算法\\ref{alg:i6}并汇总于表\\ref{tab:neg6}。\n"
        "\\begin{algorithm}[!htbp]\n\\caption{含同行 Else 分支的精确动态规划}\\label{alg:i6}\n"
        "\\begin{algorithmic}[1]\n"
        "\\Require 升序下界 $\\{v_j\\}_{j=1}^M$ 与上界 $\\{\\bar{u}_j\\}$\n"
        "\\Ensure 帕累托最优解 $F^*$\n"
        "\\For{$b = 1$ \\textbf{to} $M$}\n"
        "  \\If{$v_b < \\mathrm{ub}_{\\min}$} 累算合法段代价 $C_{\\mathrm{pri}}(a,b)$\n"
        "  \\Else\\ 置 $C_{\\mathrm{pri}}(a,b) \\gets +\\infty,\\ C_{\\mathrm{sec}}(a,b) \\gets +\\infty$\n"
        "  \\EndIf\n"
        "\\EndFor\n"
        "\\Return $F^*$\n"
        "\\end{algorithmic}\\end{algorithm}\n"
        "\\begin{table}[!htbp]\n\\caption{灵敏度弹性系数汇总}\\label{tab:neg6}\n"
        "\\begin{tabular}{l r r r}\\toprule\n"
        "扰动参数 & 指标一 & 指标二 & 变化率 \\\\\\midrule\n"
        "参数甲 & $-7.45$ & -0.015 & -32.0\\% \\\\\n"
        "参数乙 & 1.25 & $-0.042$ & 12.5\\% \\\\\n"
        "\\bottomrule\\end{tabular}\\end{table}\n"
        "\\aideclaration{本参赛队使用人工智能工具辅助调试代码与润色表述，全部推导与结果均由队员独立核验，详细情况见支撑材料。}\n"
        "\\begin{thebibliography}{99}\n" + bib_12 + "\n\\end{thebibliography}\n"
        "\\begin{appendices}\n"
        "\\section*{附录 A\\quad 支撑材料文件列表}\n"
        "\\begin{table}[!htbp]\n\\caption{支撑材料清单}\\label{tab:files6}\n"
        "\\begin{tabularx}{\\textwidth}{l Y}\\toprule\n"
        "相对文件路径 & 功能说明 \\\\\\midrule\n"
        "\\texttt{04\\_code/src/selection\\_and\\_forecast.py} & 主预测与筛选脚本 \\\\\n"
        "\\texttt{data/s4\\_slot\\_demand\\_all\\_1919.csv} & 全量槽型需求明细表 \\\\\n"
        "\\bottomrule\\end{tabularx}\\end{table}\n"
        "\\end{appendices}\n"
        "\\end{document}\n",
        encoding="utf-8",
    )
    i6_ms = cbp.parse_latex_manuscript(i6_tex)
    i6_docx = i6_dir / "main.docx"
    i6_ai_docx = i6_dir / "ai_declaration.docx"
    cbp.generate_word_manuscript(i6_ms, i6_docx)
    cbp.generate_ai_declaration_docx(
        title=i6_ms["title"],
        summary_text=i6_ms.get("ai_declaration", ""),
        out_docx=i6_ai_docx,
        project_dir=i6_dir,
        manuscript=i6_ms,
    )
    i6_wa = cbp.audit_word_docx(i6_docx, source_stats=i6_ms["source_stats"])
    i6_doc = _DocxDoc(str(i6_docx))
    with _zf.ZipFile(str(i6_docx), "r") as zf_i6:
        i6_root = _et.fromstring(zf_i6.read("word/document.xml"))

    # 9c-1: Inline \Else statement preserved (including OMML +∞), \Require/\Ensure unnumbered, \Return localized to 返回
    alg_tbls = [t for t in i6_doc.tables if len(t.columns) == 1 and t.rows[0].cells[0].text.strip().startswith("算法")]
    alg_rows_full = [
        "".join(t.text or "" for t in r.cells[0]._tc.xpath(".//*[local-name()='t']")).strip()
        for r in alg_tbls[0].rows[1:]
    ] if alg_tbls else []
    alg_else_idx = next((idx for idx, rt in enumerate(alg_rows_full) if re.search(r"(?:^|\s)Else$", rt)), -1)
    alg_else_body_ok = (
        alg_else_idx >= 0
        and (alg_else_idx + 1) < len(alg_rows_full)
        and ("置" in alg_rows_full[alg_else_idx + 1])
        and ("∞" in alg_rows_full[alg_else_idx + 1])
    )
    alg_io_unnum_ok = (
        len(alg_rows_full) >= 3
        and alg_rows_full[0].startswith("输入：")
        and alg_rows_full[1].startswith("输出：")
        and alg_rows_full[2].startswith("1.")
        and any("返回" in rt for rt in alg_rows_full)
    )
    results.append((
        "cumcm_build_paper: WORD_ALGO_INLINE_ELSE_AND_IO",
        i6_wa["passed"] and alg_else_body_ok and alg_io_unnum_ok,
        f"passed={i6_wa['passed']}, else_ok={alg_else_body_ok}, io_ok={alg_io_unnum_ok}",
    ))

    # 9c-2: Negative check — audit_word_docx MUST catch empty Else -> End If (WORD_ALGO_EMPTY_BRANCH)
    bad_alg_docx = i6_dir / "bad_alg.docx"
    bd_alg = _DocxDoc()
    bd_alg.add_paragraph("摘  要")
    t_bad_alg = bd_alg.add_table(rows=5, cols=1)
    t_bad_alg.cell(0, 0).text = "算法 1　缺陷算法"
    t_bad_alg.cell(1, 0).text = "1. If x > 0 then"
    t_bad_alg.cell(2, 0).text = "2. y = 1"
    t_bad_alg.cell(3, 0).text = "3. Else"
    t_bad_alg.cell(4, 0).text = "4. End If"
    bd_alg.add_paragraph("AI 工具使用声明")
    bd_alg.save(str(bad_alg_docx))
    bad_alg_wa = cbp.audit_word_docx(bad_alg_docx)
    results.append((
        "cumcm_build_paper: WORD_ALGO_EMPTY_BRANCH_BLOCKED",
        (not bad_alg_wa["passed"]) and any("WORD_ALGO_EMPTY_BRANCH" in e for e in bad_alg_wa["errors"]),
        f"errs={bad_alg_wa['errors'][:2]}",
    ))

    # 9c-3: Symbol table col0/col2 width >= 3.4cm + comma-separated math split into multiple <m:oMath> atoms
    sym_tbl6 = i6_doc.tables[0]
    sym_grid = [int(gc.get(f"{{{cbp.WML_NS}}}w")) for gc in sym_tbl6._tbl.xpath(".//*[local-name()='gridCol']")]
    sym_w_ok = len(sym_grid) == 4 and sym_grid[0] >= 1900 and sym_grid[2] >= 1900
    cell_6sym_omaths = len(sym_tbl6.cell(2, 0)._tc.xpath(".//*[local-name()='oMath']"))
    cell_3sym_omaths = len(sym_tbl6.cell(1, 2)._tc.xpath(".//*[local-name()='oMath']"))
    results.append((
        "cumcm_build_paper: WORD_SYM_COL_WIDTH_AND_OMML_SPLIT",
        sym_w_ok and cell_6sym_omaths >= 6 and cell_3sym_omaths >= 3,
        f"grid={sym_grid}, om6={cell_6sym_omaths}, om3={cell_3sym_omaths}",
    ))

    # 9c-4: Header <w:keepNext/>, true Unicode minus, superscript sorted cites [5,10–12], dedup Appendix A, clean ai_declaration
    neg_tbl6 = i6_doc.tables[2]
    hdr_keepnext_ok = all(
        bool(neg_tbl6.cell(0, ci).paragraphs[0].paragraph_format.keep_with_next)
        for ci in range(4)
    )
    neg_tbl_txt = "\n".join(c.text for r in neg_tbl6.rows[1:] for c in r.cells)
    minus_ok = (
        ("−7.45" in neg_tbl_txt)
        and ("−0.015" in neg_tbl_txt)
        and ("−32.0%" in neg_tbl_txt)
        and ("−0.042" in neg_tbl_txt)
        and ("-7.45" not in neg_tbl_txt)
        and ("-0.015" not in neg_tbl_txt)
    )
    sup_cite_runs = [
        "".join(t.text or "" for t in r.xpath(".//*[local-name()='t']"))
        for r in i6_root.xpath("//*[local-name()='r'][.//*[local-name()='vertAlign' and @*[local-name()='val']='superscript']]")
    ]
    sup_cite_ok = ("[5,10–12]" in sup_cite_runs) and ("[3,4]" in sup_cite_runs)
    all_para_txt6 = "\n".join(p.text for p in i6_doc.paragraphs)
    app_dedup_ok = ("附录 A：支撑材料文件列表" in all_para_txt6) and ("附录 A：附录 A" not in all_para_txt6)
    ai6_doc = _DocxDoc(str(i6_ai_docx))
    ai6_txt = "\n".join([p.text for p in ai6_doc.paragraphs] + [c.text for t in ai6_doc.tables for r in t.rows for c in r.cells])
    ai6_clean_ok = ("verified_ledger.json" not in ai6_txt) and ("verified_refs.json" not in ai6_txt)
    results.append((
        "cumcm_build_paper: WORD_KEEPNEXT_MINUS_SUPCITE_APP_AI",
        hdr_keepnext_ok and minus_ok and sup_cite_ok and app_dedup_ok and ai6_clean_ok,
        f"kn={hdr_keepnext_ok}, minus={minus_ok}, sup={sup_cite_ok}, app={app_dedup_ok}, ai_clean={ai6_clean_ok}",
    ))

    # 9d. Iter7 Word fixes: longtable control stripping + WORD_LONGTABLE_CONTROL_LEAK,
    #     JUSTIFY soft-break elimination + WORD_JUSTIFY_SOFT_BREAK, OMML \top transpose & 2-col equation table
    i7_dir = pathlib.Path(tmp_root) / "iter7_word_fixes"
    i7_dir.mkdir(parents=True, exist_ok=True)
    i7_tex = i7_dir / "main.tex"
    i7_tex.write_text(
        "\\documentclass{cumcm}\n"
        "\\title{Iter7 长表控制区、软换行与转置公式回归测试}\n"
        "\\keywords{长表剥离 \\quad 两端对齐 \\quad 转置公式}\n"
        "\\begin{document}\n"
        "\\begin{abstract}\n"
        "本文验证长表控制区剥离、两端对齐段落拆分、转置符号映射与长公式编号保护。\n"
        "\\end{abstract}\n"
        "\\section{符号说明}\n"
        "\\begin{longtable}{c p{4cm} c}\n"
        "  \\caption{核心符号长表}\\label{tab:sym7} \\\\\n"
        "  \\toprule\n"
        "  符号 & 含义 & 单位 \\\\\n"
        "  \\midrule\n"
        "  \\endfirsthead\n"
        "  \\multicolumn{3}{r}{\\footnotesize 续表\\ref{tab:sym7}} \\\\\n"
        "  \\toprule\n"
        "  符号 & 含义 & 单位 \\\\\n"
        "  \\midrule\n"
        "  \\endhead\n"
        "  \\midrule\n"
        "  \\multicolumn{3}{r}{\\footnotesize （续下页）} \\\\\n"
        "  \\endfoot\n"
        "  \\bottomrule\n"
        "  \\endlastfoot\n"
        "  $\\mathbf{x}$ & 状态决策向量 & — \\\\\n"
        "  $\\mathbf{c}(\\mathbf{x})$ & 阻抗映射向量 & $\\mathrm{s}$ \\\\\n"
        "\\end{longtable}\n"
        "\\section{模型建立}\n"
        "第一段说明模型背景与假设边界。\\\\第二段给出式\\eqref{eq:vi7}与式\\eqref{eq:long7}。\n"
        "\\begin{equation}\n"
        "  \\mathbf{c}(\\mathbf{x}^*)^\\top (\\mathbf{x} - \\mathbf{x}^*) + \\mathbf{u}^{\\top} \\mathbf{v} + \\mathbf{w}^{\\mathrm{T}} \\mathbf{z} \\ge 0 \\label{eq:vi7}\n"
        "\\end{equation}\n"
        "\\begin{equation}\n"
        "  I_3 = \\frac{1}{Q_{\\mathrm{tot}}} \\left[\\sum_{a \\in \\mathcal{A}_1} x_a t_a + \\sum_{a \\in \\mathcal{A}_2} x_a d_a^{\\mathrm{sig}} + \\sum_{a \\in \\mathcal{A}_3} x_a d_a^{\\mathrm{fric}} + \\sum_{m \\in \\mathcal{M}} v_m d_m^{\\mathrm{gate}}\\right] \\label{eq:long7}\n"
        "\\end{equation}\n"
        "\\aideclaration{\n"
        "本次建模过程中，参赛队将人工智能辅助工具限定于规范范围内：\n\n"
        "（1）\\textbf{文献核查}：核对公开标准条款与页码。\n\n"
        "（2）\\textbf{代码调试}：辅助优化数值求解并独立复跑验证。\n"
        "}\n"
        "\\begin{thebibliography}{9}\n"
        "\\bibitem{r1} 张三. 交通均衡分析[M]. 北京: 科学出版社, 2001.\n"
        "\\end{thebibliography}\n"
        "\\end{document}\n",
        encoding="utf-8",
    )
    i7_ms = cbp.parse_latex_manuscript(i7_tex)
    i7_docx = i7_dir / "main.docx"
    i7_ai_docx = i7_dir / "ai_declaration.docx"
    cbp.generate_word_manuscript(i7_ms, i7_docx)
    cbp.generate_ai_declaration_docx(
        title=i7_ms["title"],
        summary_text=i7_ms.get("ai_declaration", ""),
        out_docx=i7_ai_docx,
        project_dir=i7_dir,
        manuscript=i7_ms,
    )
    i7_wa = cbp.audit_word_docx(i7_docx, source_stats=i7_ms["source_stats"])
    i7_doc = _DocxDoc(str(i7_docx))
    with _zf.ZipFile(str(i7_docx), "r") as zf_i7:
        i7_root = _et.fromstring(zf_i7.read("word/document.xml"))
    with _zf.ZipFile(str(i7_ai_docx), "r") as zf_i7a:
        i7a_root = _et.fromstring(zf_i7a.read("word/document.xml"))

    # 9d-1: longtable stripped cleanly (3 rows total: 1 header + 2 data rows; 0 续表/续下页/duplicate header)
    lt_tbl = i7_doc.tables[0]
    lt_all_txt = "\n".join(c.text for r in lt_tbl.rows for c in r.cells)
    lt_clean_ok = (
        i7_wa["passed"]
        and i7_wa["data_table_count"] == 1
        and i7_wa["longtable_control_leak_count"] == 0
        and len(lt_tbl.rows) == 3
        and ("续表" not in lt_all_txt)
        and ("续下页" not in lt_all_txt)
    )
    results.append((
        "cumcm_build_paper: WORD_LONGTABLE_STRIP_CLEAN",
        lt_clean_ok,
        f"passed={i7_wa['passed']}, rows={len(lt_tbl.rows)}, data_tabs={i7_wa['data_table_count']}",
    ))

    # 9d-2: ZERO non-page <w:br/> inside JUSTIFY paragraphs in BOTH main.docx & ai_declaration.docx
    i7_just_br = [
        p for p in i7_root.xpath("//*[local-name()='p']")
        if "both" in p.xpath("./*[local-name()='pPr']/*[local-name()='jc']/@*[local-name()='val']")
        and p.xpath(".//*[local-name()='br' and not(@*[local-name()='type']='page')]")
    ]
    i7a_just_br = [
        p for p in i7a_root.xpath("//*[local-name()='p']")
        if "both" in p.xpath("./*[local-name()='pPr']/*[local-name()='jc']/@*[local-name()='val']")
        and p.xpath(".//*[local-name()='br' and not(@*[local-name()='type']='page')]")
    ]
    i7_ai_paras = [p.text for p in i7_doc.paragraphs if "（1）文献核查" in p.text or "（2）代码调试" in p.text]
    i7_split_ok = (
        i7_wa["justify_soft_break_count"] == 0
        and len(i7_just_br) == 0
        and len(i7a_just_br) == 0
        and len(i7_ai_paras) == 2
    )
    results.append((
        "cumcm_build_paper: WORD_JUSTIFY_SPLIT_NO_SOFT_BREAK",
        i7_split_ok,
        f"main_br={len(i7_just_br)}, ai_br={len(i7a_just_br)}, ai_split={len(i7_ai_paras)}",
    ))

    # 9d-3: OMML \top -> ⊤ (for ^\top and ^{\top}) + ^{\mathrm{T}} -> T + 2-col borderless right-aligned eq table
    sup_texts_i7 = [
        "".join(t.text or "" for t in s.xpath(".//*[local-name()='t']"))
        for s in i7_root.xpath("//*[local-name()='sSup']/*[local-name()='sup']")
    ]
    eq_tbls_i7 = [t for t in i7_doc.tables if cbp._is_equation_layout_table(t)]
    eq_tbl_ok = (
        len(eq_tbls_i7) == 2
        and eq_tbls_i7[0].cell(0, 1).text.strip() == "(1)"
        and eq_tbls_i7[1].cell(0, 1).text.strip() == "(2)"
        and eq_tbls_i7[1].cell(0, 1).paragraphs[0].alignment == _WD_ALIGN.RIGHT
        and eq_tbls_i7[1].cell(0, 0).paragraphs[0].alignment == _WD_ALIGN.CENTER
        and len(eq_tbls_i7[1].cell(0, 1)._tc.xpath(".//*[local-name()='vAlign' and @*[local-name()='val']='center']")) == 1
    )
    top_ok = (sup_texts_i7.count("⊤") >= 2) and ("T" in sup_texts_i7)
    results.append((
        "cumcm_build_paper: WORD_OMML_TOP_AND_EQ_TABLE",
        top_ok and eq_tbl_ok,
        f"top_cnt={sup_texts_i7.count('⊤')}, has_T={'T' in sup_texts_i7}, eq_tbls={len(eq_tbls_i7)}",
    ))

    # 9d-4: Negative tests — audit_word_docx MUST block WORD_LONGTABLE_CONTROL_LEAK & WORD_JUSTIFY_SOFT_BREAK
    bad7_docx = i7_dir / "bad_iter7.docx"
    bd7 = _DocxDoc()
    bd7.add_paragraph("摘  要")
    p_jbr = bd7.add_paragraph()
    p_jbr.alignment = _WD_ALIGN.JUSTIFY
    p_jbr.add_run("第一行在两端对齐段落内强制软换行\n导致末行汉字撕裂拉伸。")
    t_lt_bad = bd7.add_table(rows=5, cols=3)
    t_lt_bad.cell(0, 0).text, t_lt_bad.cell(0, 1).text, t_lt_bad.cell(0, 2).text = "符号", "含义", "单位"
    t_lt_bad.cell(1, 0).text = "续表1"
    t_lt_bad.cell(2, 0).text, t_lt_bad.cell(2, 1).text, t_lt_bad.cell(2, 2).text = "符号", "含义", "单位"
    t_lt_bad.cell(3, 0).text = "（续下页）"
    t_lt_bad.cell(4, 0).text, t_lt_bad.cell(4, 1).text, t_lt_bad.cell(4, 2).text = "x", "决策变量", "—"
    bd7.add_paragraph("AI 工具使用声明")
    bd7.save(str(bad7_docx))
    bad7_wa = cbp.audit_word_docx(bad7_docx)
    bad7_errs = " | ".join(bad7_wa["errors"])
    results.append((
        "cumcm_build_paper: WORD_AUDIT_BLOCKS_LONGTABLE_AND_JUSTIFY_BR",
        (not bad7_wa["passed"])
        and ("WORD_LONGTABLE_CONTROL_LEAK" in bad7_errs)
        and ("WORD_JUSTIFY_SOFT_BREAK" in bad7_errs)
        and bad7_wa["longtable_control_leak_count"] >= 3
        and bad7_wa["justify_soft_break_count"] >= 1,
        f"lt={bad7_wa['longtable_control_leak_count']}, jbr={bad7_wa['justify_soft_break_count']}",
    ))

    # 9e. Iter8 Word polish: summary-row <w:keepNext/> anti-orphan, table->note binding,
    #     and ai_declaration.docx bare scientific notation auto-formatting & blocking audit
    i8_dir = pathlib.Path(tmp_root) / "iter8_word_polish"
    i8_dir.mkdir(parents=True, exist_ok=True)
    i8_tex = i8_dir / "main.tex"
    i8_tex.write_text(
        "\\documentclass{cumcm}\n"
        "\\title{合计行防孤立与科学计数检验}\n"
        "\\begin{document}\n"
        "\\begin{abstract}摘要说明模型与汇总结果。\\end{abstract}\n"
        "\\keywords{三线表\\quad 防孤立}\n"
        "\\section{结果汇总}\n"
        "详见表\\ref{tab:sum8}与表\\ref{tab:plain8}。\n"
        "\\begin{table}[htbp]\n"
        "  \\centering\n"
        "  \\caption{含合计行与表注三线表}\\label{tab:sum8}\n"
        "  \\begin{threeparttable}\n"
        "  \\begin{tabular}{lrr}\n"
        "    \\toprule\n"
        "    分区 & 指标甲 & 指标乙 \\\\\n"
        "    \\midrule\n"
        "    一区 & 10.0 & 20.0 \\\\\n"
        "    二区 & 15.0 & 25.0 \\\\\n"
        "    三区 & 12.0 & 18.0 \\\\\n"
        "    四区 & 11.0 & 19.0 \\\\\n"
        "    五区 & 14.0 & 21.0 \\\\\n"
        "    六区 & 13.0 & 22.0 \\\\\n"
        "    七区 & 16.0 & 24.0 \\\\\n"
        "    八区 & 17.0 & 23.0 \\\\\n"
        "    合计 & 108.0 & 172.0 \\\\\n"
        "    \\bottomrule\n"
        "  \\end{tabular}\n"
        "  \\begin{tablenotes}[flushleft]\n"
        "    \\item 注：所有数值均来自实算结果。\n"
        "  \\end{tablenotes}\n"
        "  \\end{threeparttable}\n"
        "\\end{table}\n"
        "\\begin{table}[htbp]\n"
        "  \\centering\n"
        "  \\caption{普通无合计无表注长三线表}\\label{tab:plain8}\n"
        "  \\begin{tabular}{lrr}\n"
        "    \\toprule\n"
        "    方案 & 耗时 & 成本 \\\\\n"
        "    \\midrule\n"
        "    基准 & 5.2 & 100 \\\\\n"
        "    方案一 & 4.9 & 98 \\\\\n"
        "    方案二 & 4.7 & 97 \\\\\n"
        "    方案三 & 4.5 & 96 \\\\\n"
        "    方案四 & 4.3 & 95 \\\\\n"
        "    方案五 & 4.2 & 94 \\\\\n"
        "    方案六 & 4.1 & 93 \\\\\n"
        "    方案七 & 3.9 & 92 \\\\\n"
        "    方案八 & 3.8 & 91 \\\\\n"
        "    \\bottomrule\n"
        "  \\end{tabular}\n"
        "\\end{table}\n"
        "\\aideclaration{本参赛队使用人工智能工具辅助代码排错，数值均独立复跑。}\n"
        "\\begin{thebibliography}{9}\n"
        "\\bibitem{r1} 李四. 运筹学导论[M]. 北京: 高等教育出版社, 2001.\n"
        "\\end{thebibliography}\n"
        "\\end{document}\n",
        encoding="utf-8",
    )
    i8_ms = cbp.parse_latex_manuscript(i8_tex)
    i8_docx = i8_dir / "main.docx"
    i8_ai_docx = i8_dir / "ai_declaration.docx"
    cbp.generate_word_manuscript(i8_ms, i8_docx)
    cbp.generate_ai_declaration_docx(
        title=i8_ms["title"],
        summary_text="最大相对误差 1.53e-10，收容差 1e-06，辅助核验均已完成。",
        out_docx=i8_ai_docx,
        ai_meta={
            "key_interactions": [
                ["环节", "输入问题摘要", "采纳与人工复核说明"],
                ["建模验算", "核验残差 2.4E-08", r"独立完成有限差分验算（最大相对误差 1.53e-10，收敛界 $5.0\times 10^{-7}$）"],
            ]
        },
        project_dir=i8_dir,
        manuscript=i8_ms,
    )
    i8_wa = cbp.audit_word_docx(i8_docx, source_stats=i8_ms["source_stats"], ai_docx_path=i8_ai_docx)
    i8_doc = _DocxDoc(str(i8_docx))

    def _row_has_keep_next(row_obj):
        return all(bool(c._tc.xpath(".//*[local-name()='keepNext']")) for c in cbp._unique_row_cells(row_obj))

    t_sum8 = i8_doc.tables[0]
    t_plain8 = i8_doc.tables[1]
    keep_next_ok = (
        len(t_sum8.rows) == 10
        and _row_has_keep_next(t_sum8.rows[0])       # header -> row 1
        and (not _row_has_keep_next(t_sum8.rows[1])) # middle row free
        and (not _row_has_keep_next(t_sum8.rows[7])) # middle row free
        and _row_has_keep_next(t_sum8.rows[8])       # penultimate -> 合计 row
        and _row_has_keep_next(t_sum8.rows[9])       # last row -> 注： note
        and _row_has_keep_next(t_plain8.rows[0])     # header -> row 1
        and (not _row_has_keep_next(t_plain8.rows[8]))
        and (not _row_has_keep_next(t_plain8.rows[9]))
    )
    results.append((
        "cumcm_build_paper: WORD_SUMMARY_ROW_AND_NOTE_KEEP_NEXT",
        keep_next_ok and i8_wa["passed"],
        f"keep_ok={keep_next_ok}, audit_pass={i8_wa['passed']}",
    ))

    # 9e-2: ai_declaration.docx auto-formats 1.53e-10 / 1e-06 / 2.4E-08 / $5.0\times 10^{-7}$ cleanly
    i8_ai_doc = _DocxDoc(str(i8_ai_docx))
    i8_ai_all = "\n".join(
        [p.text for p in i8_ai_doc.paragraphs]
        + [c.text for tbl in i8_ai_doc.tables for r in tbl.rows for c in cbp._unique_row_cells(r)]
    )
    ai_fmt_ok = (
        i8_wa["passed"]
        and i8_wa["ai_declaration_audit"]["passed"]
        and i8_wa["ai_declaration_audit"]["bare_sci_count"] == 0
        and ("1.53×10⁻¹⁰" in i8_ai_all)
        and ("1×10⁻⁶" in i8_ai_all)
        and ("2.4×10⁻⁸" in i8_ai_all)
        and ("5.0×10⁻⁷" in i8_ai_all)
        and ("1.53e-10" not in i8_ai_all)
        and ("1e-06" not in i8_ai_all)
    )
    results.append((
        "cumcm_build_paper: WORD_AI_DECL_AUTO_FORMAT_SCI_SAFE",
        ai_fmt_ok,
        f"passed={i8_wa['ai_declaration_audit']['passed']}, bare_sci={i8_wa['ai_declaration_audit']['bare_sci_count']}",
    ))

    # 9e-3: Negative — raw bare scientific notation in ai_declaration.docx table cell MUST be blocked
    i8_ai_bad = i8_dir / "ai_declaration_bad.docx"
    d_aib = _DocxDoc()
    d_aib.add_paragraph("人工智能工具使用情况说明")
    tb_aib = d_aib.add_table(rows=3, cols=3)
    tb_aib.cell(0, 0).text, tb_aib.cell(0, 1).text, tb_aib.cell(0, 2).text = "环节", "问题", "复核"
    tb_aib.cell(1, 0).text, tb_aib.cell(1, 1).text, tb_aib.cell(1, 2).text = "求解", "收敛检验", "最大相对误差 1.53e-10"
    tb_aib.cell(2, 0).text, tb_aib.cell(2, 1).text, tb_aib.cell(2, 2).text = "排版", "核查", "通过"
    d_aib.save(str(i8_ai_bad))
    ai_bad_res = cbp.audit_ai_declaration_docx(i8_ai_bad)
    main_with_bad_ai = cbp.audit_word_docx(i8_docx, source_stats=i8_ms["source_stats"], ai_docx_path=i8_ai_bad)
    results.append((
        "cumcm_build_paper: WORD_AI_DECL_BLOCKS_BARE_SCI",
        (not ai_bad_res["passed"])
        and ai_bad_res["bare_sci_count"] == 1
        and any("WORD_AI_BARE_SCI_NOTATION" in e for e in ai_bad_res["errors"])
        and (not main_with_bad_ai["passed"])
        and any("WORD_AI_BARE_SCI_NOTATION" in e for e in main_with_bad_ai["errors"]),
        f"ai_pass={ai_bad_res['passed']}, cnt={ai_bad_res['bare_sci_count']}, main_pass={main_with_bad_ai['passed']}",
    ))

    # 9f. Iter9 Word OMML left-brace coupled equations (\left\{\begin{aligned}...\end{aligned}\right. and \begin{cases})
    i9_dir = pathlib.Path(tmp_root) / "iter9_word_braced_omml"
    i9_dir.mkdir(parents=True, exist_ok=True)
    i9_tex = i9_dir / "main.tex"
    i9_tex.write_text(
        "\\documentclass{cumcm}\n"
        "\\title{Iter9 Word 左大括号联立方程 OMML 渲染测试}\n"
        "\\keywords{联立方程 \\quad 左大括号 \\quad 分段函数}\n"
        "\\begin{document}\n"
        "\\begin{abstract}\n"
        "本文验证左大括号联立方程组与分段函数在 Word OMML 中的原生渲染质量。\n"
        "\\end{abstract}\n"
        "\\section{模型建立}\n"
        "热传导定解问题由式\\eqref{eq:i9_pde}给出，线性约束由式\\eqref{eq:i9_leftamp}给出，"
        "分段函数与二元联立系统分别由式\\eqref{eq:i9_cases2}与式\\eqref{eq:i9_cases1}给出。\n"
        "\\begin{equation}\n"
        "\\left\\{\n"
        "\\begin{aligned}\n"
        "\\frac{\\partial T}{\\partial t} &= \\alpha \\frac{\\partial^2 T}{\\partial x^2}, \\\\\n"
        "T(x, 0) &= T_0, \\\\\n"
        "-\\lambda \\left.\\frac{\\partial T}{\\partial x}\\right|_{x=0} &= q_0.\n"
        "\\end{aligned}\n"
        "\\right. \\label{eq:i9_pde}\n"
        "\\end{equation}\n"
        "\\begin{equation}\n"
        "\\left\\{\n"
        "\\begin{aligned}\n"
        "& x_1 + x_2 \\le 10, \\\\\n"
        "& 2 x_1 - x_2 \\ge 3.\n"
        "\\end{aligned}\n"
        "\\right. \\label{eq:i9_leftamp}\n"
        "\\end{equation}\n"
        "\\begin{equation}\n"
        "f(x) = \\begin{cases}\n"
        "x^2 + 1, & x \\ge 0, \\\\\n"
        "-x, & x < 0.\n"
        "\\end{cases} \\label{eq:i9_cases2}\n"
        "\\end{equation}\n"
        "\\begin{equation}\n"
        "\\begin{cases}\n"
        "u + v = 5, \\\\\n"
        "u - v = 1.\n"
        "\\end{cases} \\label{eq:i9_cases1}\n"
        "\\end{equation}\n"
        "\\aideclaration{本参赛队使用人工智能工具辅助代码调试，全部公式推导与数值结果由队员独立核验，详细情况见支撑材料。}\n"
        "\\begin{thebibliography}{9}\n"
        "\\bibitem{r1} 陶文铨. 数值传热学[M]. 2版. 西安: 西安交通大学出版社, 2001.\n"
        "\\end{thebibliography}\n"
        "\\end{document}\n",
        encoding="utf-8",
    )
    i9_ms = cbp.parse_latex_manuscript(i9_tex)
    i9_docx = i9_dir / "main.docx"
    cbp.generate_word_manuscript(i9_ms, i9_docx)
    i9_wa = cbp.audit_word_docx(i9_docx, source_stats=i9_ms["source_stats"])
    i9_doc = _DocxDoc(str(i9_docx))
    with _zf.ZipFile(str(i9_docx), "r") as zf_i9:
        i9_root = _et.fromstring(zf_i9.read("word/document.xml"))

    brace_d_nodes = []
    for d_node in i9_root.xpath("//*[local-name()='d']"):
        begs = d_node.xpath("./*[local-name()='dPr']/*[local-name()='begChr']/@*[local-name()='val']")
        ends = d_node.xpath("./*[local-name()='dPr']/*[local-name()='endChr']/@*[local-name()='val']")
        grows = d_node.xpath("./*[local-name()='dPr']/*[local-name()='grow']/@*[local-name()='val']")
        inner_ms = d_node.xpath("./*[local-name()='e']/*[local-name()='m']")
        if begs == ["{"] and ends == [""] and grows == ["1"] and inner_ms:
            mrs = inner_ms[0].xpath("./*[local-name()='mr']")
            if len(mrs) >= 2:
                brace_d_nodes.append((d_node, inner_ms[0], len(mrs)))

    empty_e_i9 = [
        e for e in i9_root.xpath("//*[local-name()='mr']/*[local-name()='e'] | //*[local-name()='d']/*[local-name()='e']")
        if len(e) == 0
    ]
    eq_tbls_i9 = [t for t in i9_doc.tables if cbp._is_equation_layout_table(t)]
    eq_nums_i9 = [t.cell(0, 1).text.strip() for t in eq_tbls_i9]
    eq_right_ok = all(t.cell(0, 1).paragraphs[0].alignment == _WD_ALIGN.RIGHT for t in eq_tbls_i9)
    # Check matrix column alignments: eq1 (aligned =) has [right, left]; eq2 (leading &) has [left]
    mc_jc_eq1 = brace_d_nodes[0][1].xpath(".//*[local-name()='mcJc']/@*[local-name()='val']") if len(brace_d_nodes) >= 1 else []
    mc_jc_eq2 = brace_d_nodes[1][1].xpath(".//*[local-name()='mcJc']/@*[local-name()='val']") if len(brace_d_nodes) >= 2 else []
    i9_ok = (
        i9_wa["passed"]
        and i9_wa["error_count"] == 0
        and i9_wa["empty_omml_cell_count"] == 0
        and len(empty_e_i9) == 0
        and len(brace_d_nodes) == 4
        and [x[2] for x in brace_d_nodes] == [3, 2, 2, 2]
        and mc_jc_eq1 == ["right", "left"]
        and mc_jc_eq2 == ["left"]
        and eq_nums_i9 == ["(1)", "(2)", "(3)", "(4)"]
        and eq_right_ok
    )
    results.append((
        "cumcm_build_paper: WORD_OMML_LEFT_BRACE_ALIGNED_AND_CASES",
        i9_ok,
        f"passed={i9_wa['passed']}, brace_m={len(brace_d_nodes)}, rows={[x[2] for x in brace_d_nodes]}, jc1={mc_jc_eq1}, jc2={mc_jc_eq2}, nums={eq_nums_i9}",
    ))

    # 9m. Iter9.5: compact non-longtable tables (<=8 data rows) & compact algorithms (<=22 lines) stay intact via keepNext
    kt_dir = pathlib.Path(tmp_root) / "word_compact_keep"
    kt_dir.mkdir(parents=True, exist_ok=True)
    long_rows_tex = "\n".join(f"R{k} & 参数{k} & {k}.0 \\\\" for k in range(1, 15))
    kt_tex = (
        r"\documentclass{cumcm}" "\n"
        r"\title{短表与算法框防断页测试}" "\n"
        r"\begin{document}" "\n"
        r"\maketitle" "\n"
        r"\begin{abstract}" "\n"
        r"测试紧凑三线表与算法框在 Word 导出时整体保持同页。" "\n"
        r"\keywords{防断页；三线表；算法框}" "\n"
        r"\end{abstract}" "\n"
        r"\section{方法与表格}" "\n"
        r"\begin{algorithm}[H]" "\n"
        r"\caption{紧凑算法示例}" "\n"
        r"\begin{algorithmic}[1]" "\n"
        r"\Require 初始参数 $x_0$" "\n"
        r"\Ensure 最优解 $x^*$" "\n"
        r"\State 初始化 $k \gets 0$" "\n"
        r"\State 计算目标函数 $f(x_k)$" "\n"
        r"\State \Return $x_k$" "\n"
        r"\end{algorithmic}" "\n"
        r"\end{algorithm}" "\n"
        r"\begin{table}[htbp]" "\n"
        r"\centering\caption{紧凑四行参数表}" "\n"
        r"\begin{tabular}{lcc}\toprule" "\n"
        r"指标 & 数值 & 单位 \\\midrule" "\n"
        r"推力 & 7500 & N \\" "\n"
        r"比冲 & 308 & s \\" "\n"
        r"初质量 & 2400 & kg \\" "\n"
        r"安全裕度 & 6.51 & kg \\\bottomrule" "\n"
        r"\end{tabular}\end{table}" "\n"
        r"\begin{table}[htbp]" "\n"
        r"\centering\caption{长十四行对比表}" "\n"
        r"\begin{tabular}{lcc}\toprule" "\n"
        r"编号 & 名称 & 指标值 \\\midrule" "\n"
        + long_rows_tex + "\n"
        r"\bottomrule\end{tabular}\end{table}" "\n"
        r"\end{document}" "\n"
    )
    kt_tex_p = kt_dir / "main.tex"
    kt_tex_p.write_text(kt_tex, encoding="utf-8")
    kt_docx_p = kt_dir / "main.docx"
    kt_ms = cbp.parse_latex_manuscript(kt_tex_p)
    cbp.generate_word_manuscript(kt_ms, kt_docx_p)
    kt_wa = cbp.audit_word_docx(kt_docx_p, source_stats=kt_ms["source_stats"])
    kt_doc = _DocxDoc(str(kt_docx_p))
    data_tbls_kt = [t for t in kt_doc.tables if not cbp._is_equation_layout_table(t)]
    alg_tbl_kt, short_tbl_kt, long_tbl_kt = data_tbls_kt[0], data_tbls_kt[1], data_tbls_kt[2]
    alg_keep_ok = all(alg_tbl_kt.cell(r, 0).paragraphs[0].paragraph_format.keep_with_next for r in range(len(alg_tbl_kt.rows) - 1))
    short_keep_ok = all(short_tbl_kt.cell(r, 0).paragraphs[0].paragraph_format.keep_with_next for r in range(len(short_tbl_kt.rows) - 1))
    long_mid_free = not bool(long_tbl_kt.cell(5, 0).paragraphs[0].paragraph_format.keep_with_next)
    results.append((
        "cumcm_build_paper: WORD_COMPACT_TABLE_AND_ALGO_KEEP_TOGETHER",
        kt_wa["passed"] and alg_keep_ok and short_keep_ok and long_mid_free,
        f"passed={kt_wa['passed']}, alg={alg_keep_ok}, short={short_keep_ok}, long_mid_free={long_mid_free}",
    ))

    # 10. Iter3-Scripts plot_kit upgrades: TEXT_OVER_LINE_SEGMENT, DATA_CLIPPED_YLIM, RAW_ASCII_MATH_LABEL
    # 10a. Steep red polyline piercing "min" & diagonal polyline piercing "41.2"
    fig_ls1, ax_ls1 = plt.subplots(figsize=(5.0, 3.2))
    ax_ls1.plot([0, 1, 2, 3, 4], [2, 3, 5, 90, 98], color="#B94833", lw=1.8)
    ax_ls1.text(2.5, 47.5, "min", ha="center", va="center", fontsize=9.0)
    ls1_errs = pk.check_mpl_collisions(fig_ls1)
    plt.close(fig_ls1)
    results.append(("cumcm_plot_kit: TEXT_OVER_LINE_SEG_STEEP", any("TEXT_OVER_LINE_SEGMENT" in e for e in ls1_errs), str(ls1_errs[:2])))

    fig_ls2, ax_ls2 = plt.subplots(figsize=(5.0, 3.2))
    ax_ls2.plot([0, 2, 4, 6], [10, 30, 50, 70], color="#1D446B", lw=1.6)
    ax_ls2.text(3.0, 40.0, "41.2", ha="center", va="center", fontsize=9.0)
    ls2_errs = pk.check_mpl_collisions(fig_ls2)
    plt.close(fig_ls2)
    results.append(("cumcm_plot_kit: TEXT_OVER_LINE_SEG_DIAG", any("TEXT_OVER_LINE_SEGMENT" in e for e in ls2_errs), str(ls2_errs[:2])))

    # 10b. Positive: add_direct_curve_labels near curve endpoints -> ZERO TEXT_OVER_LINE_SEGMENT
    fig_ep, ax_ep = plt.subplots(figsize=(5.2, 3.2))
    xs_ep = np.linspace(0, 10, 40)
    ax_ep.plot(xs_ep, np.sin(xs_ep * 0.3) + 2.0, color="#1D446B")
    ax_ep.plot(xs_ep, np.cos(xs_ep * 0.3) + 0.5, color="#B94833")
    pk.add_direct_curve_labels(ax_ep, 10.0, [float(np.sin(3.0) + 2.0), float(np.cos(3.0) + 0.5)], ["方案一", "方案二"])
    ep_errs = pk.check_mpl_collisions(fig_ep)
    plt.close(fig_ep)
    results.append(("cumcm_plot_kit: ENDPOINT_LABEL_NO_LINE_FP", not any("TEXT_OVER_LINE_SEGMENT" in e for e in ep_errs), str(ep_errs[:2])))

    # 10c. DATA_CLIPPED_YLIM (line peak clipped + bar clipped + zoom/log safe positive)
    fig_cl1, ax_cl1 = plt.subplots(figsize=(5.0, 3.0))
    ax_cl1.plot(np.arange(10), [5, 8, 12, 14, 77.19, 15, 11, 9, 8, 7])
    ax_cl1.set_ylim(0, 30)
    cl1_errs = pk.check_mpl_collisions(fig_cl1)
    plt.close(fig_cl1)
    results.append(("cumcm_plot_kit: DATA_CLIPPED_YLIM_LINE", any("DATA_CLIPPED_YLIM" in e for e in cl1_errs), str(cl1_errs[:2])))

    fig_cl2, ax_cl2 = plt.subplots(figsize=(5.0, 3.0))
    ax_cl2.bar(["A", "B", "C", "D"], [12, 20, 88, 15])
    ax_cl2.set_ylim(0, 40)
    cl2_errs = pk.check_mpl_collisions(fig_cl2)
    plt.close(fig_cl2)
    results.append(("cumcm_plot_kit: DATA_CLIPPED_YLIM_BAR", any("DATA_CLIPPED_YLIM" in e for e in cl2_errs), str(cl2_errs[:2])))

    fig_cl_ok, (ax_z, ax_lg) = plt.subplots(1, 2, figsize=(6.4, 3.0))
    ax_z.plot(np.arange(10), [5, 8, 12, 14, 15, 11, 9, 80, 90, 95])
    ax_z.set_xlim(0, 5)
    ax_z.set_ylim(0, 20)
    ax_lg.semilogy(np.arange(1, 10), [1, 10, 100, 1e4, 1e6, 1e3, 1e2, 10, 1])
    ax_lg.set_ylim(1, 1e3)
    cl_ok_errs = pk.check_mpl_collisions(fig_cl_ok)
    plt.close(fig_cl_ok)
    results.append(("cumcm_plot_kit: DATA_CLIPPED_YLIM_SAFE", not any("DATA_CLIPPED_YLIM" in e for e in cl_ok_errs), str(cl_ok_errs[:2])))

    # 10d. RAW_ASCII_MATH_LABEL (negative: σ_P, β_res, p_crit, r*(p); positive: LaTeX $...$ & filenames)
    fig_rm, ax_rm = plt.subplots(figsize=(5.2, 3.2))
    ax_rm.plot([0, 1, 2], [1, 2, 3], label="最优利率 r*(p)")
    ax_rm.set_xlabel("阈值 p_crit")
    ax_rm.set_ylabel("残差 β_res")
    ax_rm.set_title("波动率 σ_P 敏感度")
    ax_rm.legend(loc="upper left")
    rm_errs = pk.check_mpl_collisions(fig_rm)
    plt.close(fig_rm)
    rm_joined = " | ".join(e for e in rm_errs if "RAW_ASCII_MATH_LABEL" in e)
    rm_all_hit = all(tok in rm_joined for tok in ("σ_P", "β_res", "p_crit", "r*(p)"))
    results.append(("cumcm_plot_kit: RAW_ASCII_MATH_LABEL", rm_all_hit, rm_joined[:120]))

    fig_rm_ok, ax_rm_ok = plt.subplots(figsize=(5.2, 3.2))
    ax_rm_ok.plot([0, 1, 2], [1, 2, 3], label="最优利率 $r^*(p)$")
    ax_rm_ok.set_xlabel("阈值 $p_{\\mathrm{crit}}$")
    ax_rm_ok.set_ylabel("残差 $\\beta_{\\mathrm{res}}$")
    ax_rm_ok.set_title("波动率 $\\sigma_P$ 对比")
    ax_rm_ok.text(0.2, 2.5, "数据源 a_data.csv", fontsize=8.5)
    ax_rm_ok.legend(loc="lower right")
    rm_ok_errs = pk.check_mpl_collisions(fig_rm_ok)
    plt.close(fig_rm_ok)
    results.append(("cumcm_plot_kit: RAW_ASCII_MATH_LATEX_SAFE", not any("RAW_ASCII_MATH_LABEL" in e for e in rm_ok_errs), str(rm_ok_errs[:2])))

    # 10e. Built-in archetypes regression guard: ZERO false positives from Iter3 & Iter4 checks
    r_g = np.linspace(0, 1, 24)
    t_g = np.linspace(0, 10, 16)
    fld_g = np.outer(np.linspace(1.0, 2.0, 16), np.exp(-r_g))
    arch_figs = [
        pk.plot_profile_and_spacetime(r_g, t_g, fld_g, [0, 7, 15], ["t=0", "t=5", "t=10"], "r (m)", "T", "t (s)", "T"),
        pk.plot_stacked_ablation(["基准", "改进"], {"阶段一": [30, 20], "阶段二": [40, 25]}),
        pk.plot_sync_dispatch(np.linspace(0, 24, 25), np.full(25, 200.0), np.full(25, 50.0), np.full(25, 40.0), np.linspace(20, 80, 25), (10, 90), np.full(25, 0.8)),
        pk.plot_evsi_waterfall(["S0", "S1", "S2", "S3"], [120, 112, 105, 98], ["-8", "-7", "-7"]),
        pk.plot_grouped_comparison_bars(["组1", "组2"], {"方案A": [10, 15], "方案B": [12, 18]}, "指标"),
        pk.plot_tornado_sensitivity(["参数1", "参数2"], [-5.0, -3.0], [6.0, 4.0]),
        pk.plot_bound_convergence(["约束1", "约束2", "约束3", "约束4"], [20, 16, 14, 13], 12),
        pk.plot_eval_quadrant_and_weights(np.array([1.0, 2.0, 3.0, 4.0]), np.array([2.0, 3.0, 1.0, 4.0]), ["A", "A", "B", "B"], 2.5, 2.5, ["指标1", "指标2", "指标3", "指标4"], [35, 28, 22, 15]),
    ]
    arch_new_hits = []
    for af in arch_figs:
        a_errs = pk.check_mpl_collisions(af)
        arch_new_hits.extend(
            e for e in a_errs if any(
                k in e
                for k in (
                    "TEXT_OVER_LINE_SEGMENT",
                    "DATA_CLIPPED_YLIM",
                    "RAW_ASCII_MATH_LABEL",
                    "RAW_DOUBLE_HYPHEN",
                    "CONTOUR_LABEL_DUPLICATE",
                    "BAR_LABEL_OVER_ADJ_BAR",
                    "TEXT_DARK_BG_CONTRAST",
                )
            )
        )
        plt.close(af)
    results.append(("cumcm_plot_kit: ARCHETYPES_ZERO_NEW_FP", len(arch_new_hits) == 0, str(arch_new_hits[:2])))

    # 11. Iter4-Scripts plot_kit upgrades: RAW_DOUBLE_HYPHEN, CONTOUR_LABEL_DUPLICATE,
    #     BAR_LABEL_OVER_ADJ_BAR, TEXT_DARK_BG_CONTRAST
    # 11a. RAW_DOUBLE_HYPHEN (negative + positive with en-dash / math mode)
    fig_dh, ax_dh = plt.subplots(figsize=(5.0, 3.2))
    ax_dh.plot([0, 1, 2], [1, 2, 3], label="基准--对照组")
    ax_dh.set_xlabel("时间区间 10--20")
    ax_dh.set_ylabel("波动幅度")
    ax_dh.set_title("方案A--方案B")
    ax_dh.set_xticks([0, 1, 2])
    ax_dh.set_xticklabels(["0--1", "1--2", "2--3"])
    ax_dh.text(0.5, 2.6, "阶段1--3", fontsize=8.5)
    ax_dh.legend(loc="lower right")
    dh_errs = pk.check_mpl_collisions(fig_dh)
    plt.close(fig_dh)
    dh_hits = [e for e in dh_errs if "RAW_DOUBLE_HYPHEN" in e]
    results.append(("cumcm_plot_kit: RAW_DOUBLE_HYPHEN", len(dh_hits) >= 4, f"hits={len(dh_hits)}"))

    fig_dh_ok, ax_dh_ok = plt.subplots(figsize=(5.0, 3.2))
    ax_dh_ok.plot([0, 1, 2], [1, 2, 3], label="基准–对照")
    ax_dh_ok.set_xlabel("区间 10–20")
    ax_dh_ok.set_ylabel("差值 $a--b$")
    ax_dh_ok.set_title("阶段一—阶段三")
    ax_dh_ok.legend(loc="upper left")
    dh_ok_errs = pk.check_mpl_collisions(fig_dh_ok)
    plt.close(fig_dh_ok)
    results.append(("cumcm_plot_kit: RAW_DOUBLE_HYPHEN_SAFE", not any("RAW_DOUBLE_HYPHEN" in e for e in dh_ok_errs), str(dh_ok_errs[:2])))

    # 11b. CONTOUR_LABEL_DUPLICATE (negative precision collapse + bimodal repeat; positive distinct & bar chart)
    Xc, Yc = np.meshgrid(np.linspace(-2, 2, 40), np.linspace(-2, 2, 40))
    Zc_mono = Xc**2 + Yc**2
    fig_cl_dup, ax_cl_dup = plt.subplots(figsize=(4.8, 3.6))
    cs_dup = ax_cl_dup.contour(Xc, Yc, Zc_mono, levels=[0.2, 0.35, 0.45, 1.5])
    ax_cl_dup.clabel(cs_dup, inline=True, fmt="%.0f", fontsize=8.0)
    cl_dup_errs = pk.check_mpl_collisions(fig_cl_dup)
    plt.close(fig_cl_dup)
    results.append(("cumcm_plot_kit: CONTOUR_LABEL_DUPLICATE_PREC", any("CONTOUR_LABEL_DUPLICATE" in e for e in cl_dup_errs), str(cl_dup_errs[:2])))

    Zc_bi = np.exp(-((Xc - 1.1) ** 2 + Yc**2)) + np.exp(-((Xc + 1.1) ** 2 + Yc**2))
    fig_cl_bi, ax_cl_bi = plt.subplots(figsize=(4.8, 3.6))
    cs_bi = ax_cl_bi.contour(Xc, Yc, Zc_bi, levels=[0.5, 0.8])
    ax_cl_bi.clabel(cs_bi, inline=True, fmt="%.1f", fontsize=8.0)
    cl_bi_errs = pk.check_mpl_collisions(fig_cl_bi)
    plt.close(fig_cl_bi)
    results.append(("cumcm_plot_kit: CONTOUR_LABEL_DUPLICATE_BIMODAL", any("CONTOUR_LABEL_DUPLICATE" in e for e in cl_bi_errs), str(cl_bi_errs[:2])))

    Xg, Yg = np.meshgrid(np.linspace(0, 2, 30), np.linspace(0, 2, 30))
    Zg_ok = Xg**2 + Yg**2
    fig_cl_ok2, ax_cl_ok2 = plt.subplots(figsize=(4.8, 3.6))
    cs_ok = ax_cl_ok2.contour(Xg, Yg, Zg_ok, levels=[0.5, 1.5, 2.5])
    ax_cl_ok2.clabel(cs_ok, inline=True, fmt="%.1f", fontsize=8.0)
    cl_ok2_errs = pk.check_mpl_collisions(fig_cl_ok2)
    plt.close(fig_cl_ok2)
    results.append(("cumcm_plot_kit: CONTOUR_LABEL_DISTINCT_SAFE", not any("CONTOUR_LABEL_DUPLICATE" in e for e in cl_ok2_errs), str(cl_ok2_errs[:2])))

    fig_bar_same, ax_bar_same = plt.subplots(figsize=(5.0, 3.2))
    xs_bs = np.arange(2)
    ax_bar_same.bar(xs_bs - 0.18, [12.5, 12.5], width=0.30, label="甲组")
    ax_bar_same.bar(xs_bs + 0.18, [12.5, 15.0], width=0.30, label="乙组")
    ax_bar_same.set_ylim(0, 20)
    for x_p, v_p in [(-0.18, 12.5), (0.18, 12.5), (0.82, 12.5), (1.18, 15.0)]:
        ax_bar_same.text(x_p, v_p + 0.6, f"{v_p:.1f}", ha="center", va="bottom", fontsize=8.0)
    bar_same_errs = pk.check_mpl_collisions(fig_bar_same)
    plt.close(fig_bar_same)
    results.append(("cumcm_plot_kit: CONTOUR_LABEL_BAR_NO_FP", not any("CONTOUR_LABEL_DUPLICATE" in e for e in bar_same_errs), str(bar_same_errs[:2])))

    # 11c. BAR_LABEL_OVER_ADJ_BAR (negative short bar wide label hitting tall neighbor + positive own bar safe)
    fig_ba_bad, ax_ba_bad = plt.subplots(figsize=(4.6, 3.2))
    xs_ba = np.arange(2)
    ax_ba_bad.bar(xs_ba - 0.10, [10.0, 12.0], width=0.18, label="方案A")
    ax_ba_bad.bar(xs_ba + 0.10, [85.0, 90.0], width=0.18, label="方案B")
    ax_ba_bad.set_ylim(0, 105)
    ax_ba_bad.text(-0.10, 12.0, "10.0000 (低)", ha="center", va="bottom", fontsize=9.5)
    ba_bad_errs = pk.check_mpl_collisions(fig_ba_bad)
    plt.close(fig_ba_bad)
    results.append(("cumcm_plot_kit: BAR_LABEL_OVER_ADJ_BAR", any("BAR_LABEL_OVER_ADJ_BAR" in e for e in ba_bad_errs), str(ba_bad_errs[:2])))

    fig_ba_ok, ax_ba_ok = plt.subplots(figsize=(5.6, 3.2))
    ax_ba_ok.bar(xs_ba - 0.22, [45.0, 50.0], width=0.34, label="方案A")
    ax_ba_ok.bar(xs_ba + 0.22, [52.0, 58.0], width=0.34, label="方案B")
    ax_ba_ok.set_ylim(0, 72)
    for x_p, v_p in [(-0.22, 45.0), (0.22, 52.0), (0.78, 50.0), (1.22, 58.0)]:
        ax_ba_ok.text(x_p, v_p + 0.3, f"{v_p:.0f}", ha="center", va="bottom", fontsize=8.0)
    ba_ok_errs = pk.check_mpl_collisions(fig_ba_ok)
    plt.close(fig_ba_ok)
    results.append(("cumcm_plot_kit: BAR_LABEL_OWN_BAR_SAFE", not any("BAR_LABEL_OVER_ADJ_BAR" in e for e in ba_ok_errs), str(ba_ok_errs[:2])))

    # 11d. TEXT_DARK_BG_CONTRAST (imshow dark cell + pcolormesh dark cell + white/boxed safe positive)
    fig_dk1, ax_dk1 = plt.subplots(figsize=(4.4, 3.6))
    mat_dk = np.array([[0.1, 0.2], [0.9, 1.0]])
    ax_dk1.imshow(mat_dk, cmap="YlGnBu", vmin=0.0, vmax=1.0, origin="lower")
    ax_dk1.text(1, 1, "1.00", ha="center", va="center", color="black", fontsize=9.5)
    dk1_errs = pk.check_mpl_collisions(fig_dk1)
    plt.close(fig_dk1)
    results.append(("cumcm_plot_kit: TEXT_DARK_BG_CONTRAST_IMSHOW", any("TEXT_DARK_BG_CONTRAST" in e for e in dk1_errs), str(dk1_errs[:2])))

    fig_dk2, ax_dk2 = plt.subplots(figsize=(4.4, 3.6))
    Xp, Yp = np.meshgrid(np.linspace(0, 2, 3), np.linspace(0, 2, 3))
    Zp = np.array([[0.05, 0.15, 0.25], [0.5, 0.85, 0.95], [0.7, 0.95, 1.0]])
    ax_dk2.pcolormesh(Xp, Yp, Zp, shading="auto", cmap="Reds", vmin=0.0, vmax=1.0)
    ax_dk2.text(2.0, 2.0, "1.00", ha="center", va="center", color="#111111", fontsize=9.5)
    dk2_errs = pk.check_mpl_collisions(fig_dk2)
    plt.close(fig_dk2)
    results.append(("cumcm_plot_kit: TEXT_DARK_BG_CONTRAST_PCOLORMESH", any("TEXT_DARK_BG_CONTRAST" in e for e in dk2_errs), str(dk2_errs[:2])))

    fig_dk_ok, ax_dk_ok = plt.subplots(figsize=(4.4, 3.6))
    ax_dk_ok.imshow(mat_dk, cmap="YlGnBu", vmin=0.0, vmax=1.0, origin="lower")
    ax_dk_ok.text(1, 1, "1.00", ha="center", va="center", color="white", fontsize=9.5)
    ax_dk_ok.text(0, 1, "0.90", ha="center", va="center", color="black", fontsize=9.5,
                  bbox=dict(facecolor="white", edgecolor="none", pad=1.2, alpha=0.92))
    ax_dk_ok.text(0, 0, "0.10", ha="center", va="center", color="black", fontsize=9.5)
    dk_ok_errs = pk.check_mpl_collisions(fig_dk_ok)
    plt.close(fig_dk_ok)
    results.append(("cumcm_plot_kit: TEXT_DARK_BG_CONTRAST_SAFE", not any("TEXT_DARK_BG_CONTRAST" in e for e in dk_ok_errs), str(dk_ok_errs[:2])))

    # 11e. Iter9.5 3D callout box & curved arrow vs 3D axis labels + clean 3D positive
    fig_3d_box = plt.figure(figsize=(6.2, 4.4))
    ax_3d_box = fig_3d_box.add_subplot(111, projection="3d")
    pk.setup_cumcm_3d_ax(ax_3d_box, xlabel="东西向距离 $x$ (m)", ylabel="南北向距离 $y$ (m)", zlabel="高程 $z$ (m)")
    X3, Y3 = np.meshgrid(np.linspace(-2, 2, 16), np.linspace(-2, 2, 16))
    Z3 = np.exp(-0.4 * (X3**2 + Y3**2)) * 5.0
    pk.plot_3d_surface_with_contours(ax_3d_box, X3, Y3, Z3, cmap="viridis", add_colorbar=False)
    fig_3d_box.canvas.draw()
    _r_box = fig_3d_box.canvas.get_renderer()
    _xl_bb = ax_3d_box.xaxis.label.get_window_extent(_r_box)
    _ax_bb3 = ax_3d_box.get_window_extent(_r_box)
    _u_xl = ((0.5 * (_xl_bb.x0 + _xl_bb.x1)) - _ax_bb3.x0) / max(1.0, _ax_bb3.width)
    _v_xl = ((0.5 * (_xl_bb.y0 + _xl_bb.y1)) - _ax_bb3.y0) / max(1.0, _ax_bb3.height)
    pk.annotate_3d_detail(ax_3d_box, (0.0, 0.0, 5.0), (_u_xl, _v_xl), "重叠标签框", ha="center", va="center")
    e_3d_box = pk.check_mpl_collisions(fig_3d_box)
    plt.close(fig_3d_box)
    results.append(("cumcm_plot_kit: 3D_CALLOUT_OVER_AXIS_LABEL", any("CALLOUT_OVER_3D_LABEL" in e for e in e_3d_box), str(e_3d_box[:2])))

    fig_3d_arr = plt.figure(figsize=(6.2, 4.4))
    ax_3d_arr = fig_3d_arr.add_subplot(111, projection="3d")
    pk.setup_cumcm_3d_ax(ax_3d_arr, xlabel="东西向距离 $x$ (m)", ylabel="南北向距离 $y$ (m)", zlabel="高程 $z$ (m)")
    pk.plot_3d_surface_with_contours(ax_3d_arr, X3, Y3, Z3, cmap="viridis", add_colorbar=False)
    fig_3d_arr.canvas.draw()
    _r_arr = fig_3d_arr.canvas.get_renderer()
    _xl_bb2 = ax_3d_arr.xaxis.label.get_window_extent(_r_arr)
    _ax_bb4 = ax_3d_arr.get_window_extent(_r_arr)
    _u_below = ((0.5 * (_xl_bb2.x0 + _xl_bb2.x1)) - _ax_bb4.x0) / max(1.0, _ax_bb4.width) - 0.06
    _v_below = ((_xl_bb2.y0 - 38.0) - _ax_bb4.y0) / max(1.0, _ax_bb4.height)
    pk.annotate_3d_detail(ax_3d_arr, (0.0, 0.0, 5.0), (_u_below, _v_below), "底端引线穿过轴标", rad=0.0, ha="center", va="top")
    e_3d_arr = pk.check_mpl_collisions(fig_3d_arr)
    plt.close(fig_3d_arr)
    results.append(("cumcm_plot_kit: 3D_ARROW_OVER_AXIS_LABEL", any("ARROW_OVER_3D_LABEL" in e for e in e_3d_arr), str(e_3d_arr[:2])))

    fig_3d_ok = plt.figure(figsize=(6.4, 4.5))
    ax_3d_ok = fig_3d_ok.add_subplot(111, projection="3d")
    pk.setup_cumcm_3d_ax(ax_3d_ok, xlabel="变量 $x_1$", ylabel="变量 $x_2$", zlabel="响应 $J$")
    pk.plot_3d_surface_with_contours(ax_3d_ok, X3, Y3, Z3, cmap="YlGnBu", add_colorbar=False)
    pk.annotate_3d_detail(ax_3d_ok, (0.0, 0.0, 5.0), (0.04, 0.88), "全局最优峰", rad=-0.12)
    e_3d_ok = pk.check_mpl_collisions(fig_3d_ok)
    plt.close(fig_3d_ok)
    results.append(("cumcm_plot_kit: 3D_CLEAN_CALLOUT_SAFE", len(e_3d_ok) == 0, str(e_3d_ok[:2])))


def run_purity_auditor_tests(tmp_root, results):
    # Verify purity script rejects hardcoded years in generic .md [C] citation, .tex template, AND banned Chinese jargon!
    fake_skill = os.path.join(tmp_root, "fake_skill_root")
    os.makedirs(os.path.join(fake_skill, "references"), exist_ok=True)
    os.makedirs(os.path.join(fake_skill, "templates"), exist_ok=True)
    os.makedirs(os.path.join(fake_skill, "scripts"), exist_ok=True)
    yr_a, yr_b = str(2000 + 23), str(2000 + 24)
    _write(os.path.join(fake_skill, "SKILL.md"), "---\nname: fake\ndescription: demo\n---\n# 演示\n")
    _write(os.path.join(fake_skill, "references", "demo.md"), f"- 会议论文：[1] DOE J. Demo[C]//Conf, {yr_a}: 1--2.\n- 本节采用硬核闭环门禁。\n")
    _write(os.path.join(fake_skill, "templates", "tpl.tex"), f"\\bibitem{{r1}} Demo, {yr_b}.\n")

    purity_py = os.path.join(SCRIPT_DIR, "audit_skill_purity.py")
    r = subprocess.run([sys.executable, purity_py, fake_skill, "--lang", "zh"], capture_output=True, text=True, encoding="utf-8", errors="ignore")
    out = r.stdout + "\n" + r.stderr
    results.append(("audit_skill_purity: ZERO_EXEMPT_YEAR_MD_C", r.returncode != 0 and "[YEAR]" in out, f"rc={r.returncode}"))
    results.append(("audit_skill_purity: ZERO_EXEMPT_YEAR_TEX", r.returncode != 0 and "[TEMPLATE_YEAR]" in out, f"rc={r.returncode}"))
    results.append(("audit_skill_purity: BANNED_JARGON_TERM", r.returncode != 0 and "[BANNED_TERM]" in out, f"rc={r.returncode}"))


def run_modeling_integrity_tests(tmp_root, results):
    """Positive & negative unit tests for all 5 probes in verify_modeling_integrity.py + CLI/pipeline/audit hooks."""
    import cumcm_pipeline_init as cpi
    import verify_modeling_integrity as vmi

    vmi_py = os.path.join(SCRIPT_DIR, "verify_modeling_integrity.py")
    cpi_py = os.path.join(SCRIPT_DIR, "cumcm_pipeline_init.py")

    def _run_vmi(proj_dir, extra=None):
        cmd = [sys.executable, vmi_py, "verify", proj_dir] + (extra or [])
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
        return r.returncode, r.stdout + "\n" + r.stderr

    # --- Probe 1: AST Call-Graph & Hardcoded Coordinate-Window Detection ---
    p1_bad, tp_p1 = _setup_clean_case(tmp_root, "vmi_p1_hardcoded_bad")
    _write(
        os.path.join(p1_bad, "04_code", "src", "core_algo.py"),
        "def segment_profile(x, z):\n"
        "    return [(0, len(x))]\n\n"
        "def fit_line_primary(x, z):\n"
        "    return (1.0, 0.0)\n\n"
        "def fit_line_ols(x, z):\n"
        "    return (1.0, 0.0)\n",
    )
    _write(
        os.path.join(p1_bad, "04_code", "src", "solve_q1.py"),
        "from core_algo import segment_profile, fit_line_primary, fit_line_ols\n\n"
        "def run_q1(x, z):\n"
        "    segs = segment_profile(x, z)\n"
        "    a = fit_line_primary(x, z)\n"
        "    b = fit_line_ols(x, z)\n"
        "    return segs, a, b\n",
    )
    _write(
        os.path.join(p1_bad, "04_code", "src", "solve_q2.py"),
        "def run_q2(x, z, xw, val):\n"
        "    m1 = (x > 38.0) & (x < 46.2)\n"
        "    m2 = (x > xw + 0.42) & (x < xw + 0.77)\n"
        "    m3 = (x > xw + 1.32) & (x < xw + 1.77)\n"
        "    m4 = (z > -2.40) & (z < -1.90)\n"
        "    hit = 1 if 12.5 <= val <= 18.3 else 0\n"
        "    return m1, m2, m3, m4, hit\n",
    )
    rc1, out1 = _run_vmi(p1_bad)
    rc1_aud, out1_aud = _run_audit(tp_p1)
    results.append(
        (
            "verify_integrity P1: HARDCODED_WINDOW_SUSPECT",
            rc1 != 0 and "HARDCODED_WINDOW_SUSPECT" in out1 and rc1_aud != 0 and "HARDCODED_WINDOW_SUSPECT" in out1_aud,
            f"vmi_rc={rc1}, aud_rc={rc1_aud}",
        )
    )
    results.append(
        (
            "verify_integrity P1: SOLVER_CALLGRAPH_ORPHAN",
            "SOLVER_CALLGRAPH_ORPHAN" in out1,
            f"found={'SOLVER_CALLGRAPH_ORPHAN' in out1}",
        )
    )

    p1_ok = os.path.join(tmp_root, "vmi_p1_safe_exclusions")
    _write(
        os.path.join(p1_ok, "04_code", "src", "core_algo.py"),
        "def segment_profile(x, z):\n"
        "    return [(0, len(x))]\n\n"
        "def fit_line_primary(x, z):\n"
        "    return (1.0, 0.0)\n\n"
        "def fit_line_ols(x, z):\n"
        "    return (1.0, 0.0)\n",
    )
    _write(
        os.path.join(p1_ok, "04_code", "src", "solve_q1.py"),
        "from core_algo import segment_profile, fit_line_primary, fit_line_ols\n\n"
        "def run_q1(x, z):\n"
        "    return segment_profile(x, z), fit_line_primary(x, z), fit_line_ols(x, z)\n",
    )
    # Calls shared core segment_profile & fit_line_primary, omits only backup fit_line_ols, plus excluded ranges
    _write(
        os.path.join(p1_ok, "04_code", "src", "solve_q2.py"),
        "from core_algo import segment_profile, fit_line_primary\n\n"
        "def run_q2(x, z, s, s_tot, p, ang, i):\n"
        "    segs = segment_profile(x, z)\n"
        "    m_prob = (p >= 0.0) & (p <= 1.0)\n"
        "    m_ang = (ang >= -90.0) & (ang <= 90.0)\n"
        "    m_ang2 = (ang >= 0.0) & (ang <= 360.0)\n"
        "    m_rel = (s > 0.12 * s_tot) & (s < 0.88 * s_tot)\n"
        "    ok_idx = 0 <= i < 12\n"
        "    return segs, fit_line_primary(x, z), m_prob, m_ang, m_ang2, m_rel, ok_idx\n",
    )
    rc1_ok, out1_ok = _run_vmi(p1_ok)
    results.append(
        (
            "verify_integrity P1: SAFE_CALLGRAPH_AND_EXCLUSIONS",
            rc1_ok == 0 and "HARDCODED_WINDOW_SUSPECT" not in out1_ok and "SOLVER_CALLGRAPH_ORPHAN" not in out1_ok,
            f"rc={rc1_ok}",
        )
    )

    # --- Probe 2: Multi-Mechanism Ablation Coupled-Gate Detection ---
    p2_bad1, tp_p2 = _setup_clean_case(tmp_root, "vmi_p2_coupled_huber")
    _write(
        os.path.join(p2_bad1, "04_code", "src", "robust_core.py"),
        "def mad_sigma(r):\n"
        "    return 1.0\n\n"
        "def fit_line_irls(x, y, huber_k=1.345, ransac_prefilter=True):\n"
        "    if ransac_prefilter and huber_k < 50.0:\n"
        "        sig = mad_sigma(y)\n"
        "        return sig\n"
        "    return 0.0\n",
    )
    rc2a, out2a = _run_vmi(p2_bad1)
    rc2a_aud, out2a_aud = _run_audit(tp_p2)
    results.append(
        (
            "verify_integrity P2: ABLATION_COUPLED_GATE_BOOL",
            rc2a != 0 and "ABLATION_COUPLED_GATE_SUSPECT" in out2a and rc2a_aud != 0 and "ABLATION_COUPLED_GATE_SUSPECT" in out2a_aud,
            f"vmi_rc={rc2a}, aud_rc={rc2a_aud}",
        )
    )

    p2_bad2 = os.path.join(tmp_root, "vmi_p2_coupled_nobool")
    _write(
        os.path.join(p2_bad2, "04_code", "src", "robust_core.py"),
        "def trim_outliers(x):\n"
        "    return x\n\n"
        "def solve_robust(x, delta=2.0):\n"
        "    if delta <= 15.0:\n"
        "        x = trim_outliers(x)\n"
        "    return x\n",
    )
    rc2b, out2b = _run_vmi(p2_bad2)
    results.append(
        (
            "verify_integrity P2: ABLATION_COUPLED_GATE_DIRECT",
            rc2b != 0 and "ABLATION_COUPLED_GATE_SUSPECT" in out2b,
            f"rc={rc2b}",
        )
    )

    p2_ok = os.path.join(tmp_root, "vmi_p2_decoupled_safe")
    _write(
        os.path.join(p2_ok, "04_code", "src", "robust_core.py"),
        "def mad_sigma(r):\n"
        "    return 1.0\n\n"
        "def fit_line_irls(x, y, huber_k=1.345, use_ransac=True, use_huber=True):\n"
        "    if use_ransac:\n"
        "        s0 = mad_sigma(y)\n"
        "    if use_huber and huber_k < 50.0:\n"
        "        sig = mad_sigma(y)\n"
        "        thr = huber_k * sig\n"
        "        return thr\n"
        "    return 0.0\n",
    )
    rc2_ok, out2_ok = _run_vmi(p2_ok)
    results.append(
        (
            "verify_integrity P2: DECOUPLED_SWITCH_AND_SELF_SCALE_SAFE",
            rc2_ok == 0 and "ABLATION_COUPLED_GATE_SUSPECT" not in out2_ok,
            f"rc={rc2_ok}",
        )
    )

    # --- Probe 3: Cross-Stage Coupled Uncertainty Copy & Lower-Bound Detection ---
    p3_bad1 = os.path.join(tmp_root, "vmi_p3_copied_cols")
    _write(
        os.path.join(p3_bad1, "04_code", "tables", "tab_fusion.tex"),
        "\\begin{table}[!htbp]\n"
        "  \\caption{两阶段融合参数对照}\n"
        "  \\label{tab:fusion_bad}\n"
        "  \\begin{tabular}{l r r r r c}\n"
        "    \\toprule\n"
        "    几何参数 & 阶段一 & $u_c$(一) & 阶段二 & $u_c$(二) & 来源 \\\\\n"
        "    \\midrule\n"
        "    中段长度 $x_M$ & 2.6363 & 0.0009 & 2.6932 & 0.0009 & 全局耦合 \\\\\n"
        "    总距 $x_{tot}$ & 2.9591 & 0.0005 & 2.9711 & 0.0005 & 全局耦合 \\\\\n"
        "    双圆弧水平圆心距 $c_{12}$ & 7.6516 & 0.0007 & 7.6773 & 0.0043 & 全局耦合 \\\\\n"
        "    双圆弧欧氏圆心距 $d_{12}$ & 9.7506 & 0.0007 & 9.7551 & 0.0007 & 全局耦合 \\\\\n"
        "    \\bottomrule\n"
        "  \\end{tabular}\n"
        "\\end{table}\n",
    )
    rc3a, out3a = _run_vmi(p3_bad1)
    results.append(
        (
            "verify_integrity P3: COPIED_UNCERTAINTY_AND_BOUND",
            rc3a != 0 and out3a.count("COPIED_UNCERTAINTY_SUSPECT") >= 2,
            f"rc={rc3a}, hits={out3a.count('COPIED_UNCERTAINTY_SUSPECT')}",
        )
    )

    p3_bad2 = os.path.join(tmp_root, "vmi_p3_copied_pm")
    _write(
        os.path.join(p3_bad2, "04_code", "tables", "tab_pm.tex"),
        "\\begin{table}[!htbp]\n"
        "  \\caption{融合前后估计值与不确定度}\n"
        "  \\label{tab:pm_bad}\n"
        "  \\begin{tabular}{l c c}\n"
        "    \\toprule\n"
        "    指标 & 融合前 & 融合后 \\\\\n"
        "    \\midrule\n"
        "    半径 $R_1$ & $5.795 \\pm 0.009$ & $5.812 \\pm 0.017$ \\\\\n"
        "    中段长 $x_M$ & $2.636 \\pm 0.004$ & $2.693 \\pm 0.004$ \\\\\n"
        "    总跨度 $L_0$ & $13.939 \\pm 0.012$ & $13.921 \\pm 0.012$ \\\\\n"
        "    \\bottomrule\n"
        "  \\end{tabular}\n"
        "\\end{table}\n",
    )
    rc3b, out3b = _run_vmi(p3_bad2)
    results.append(
        (
            "verify_integrity P3: COPIED_UNCERTAINTY_INLINE_PM",
            rc3b != 0 and "COPIED_UNCERTAINTY_SUSPECT" in out3b,
            f"rc={rc3b}",
        )
    )

    p3_ok = os.path.join(tmp_root, "vmi_p3_propagated_safe")
    _write(
        os.path.join(p3_ok, "04_code", "tables", "tab_fusion_ok.tex"),
        "\\begin{table}[!htbp]\n"
        "  \\caption{完整误差传递后参数对照}\n"
        "  \\label{tab:fusion_ok}\n"
        "  \\begin{tabular}{l r r r r c}\n"
        "    \\toprule\n"
        "    几何参数 & 阶段一 & $u_c$(一) & 阶段二 & $u_c$(二) & 来源 \\\\\n"
        "    \\midrule\n"
        "    中段长度 $x_M$ & 2.6363 & 0.0009 & 2.6932 & 0.0567 & 全局耦合 \\\\\n"
        "    总距 $x_{tot}$ & 2.9591 & 0.0005 & 2.9711 & 0.0105 & 全局耦合 \\\\\n"
        "    双圆弧水平圆心距 $c_{12}$ & 7.6516 & 0.0007 & 7.6773 & 0.0043 & 全局耦合 \\\\\n"
        "    双圆弧欧氏圆心距 $d_{12}$ & 9.7506 & 0.0007 & 9.7551 & 0.0151 & 全局耦合 \\\\\n"
        "    \\bottomrule\n"
        "  \\end{tabular}\n"
        "\\end{table}\n",
    )
    rc3_ok, out3_ok = _run_vmi(p3_ok)
    results.append(
        (
            "verify_integrity P3: PROPAGATED_UNCERTAINTY_SAFE",
            rc3_ok == 0 and "COPIED_UNCERTAINTY_SUSPECT" not in out3_ok,
            f"rc={rc3_ok}",
        )
    )

    # --- Probe 4: Cross-Table & Table-Text Dynamic Classification Count Reconciliation ---
    detail_tab_tex = (
        "\\begin{table}[!htbp]\n"
        "  \\centering\n"
        "  \\caption{附件 2 十次扫描状态明细}\n"
        "  \\label{tab:scan_status}\n"
        "  \\begin{tabular}{l c r}\n"
        "    \\toprule\n"
        "    扫描编号 & 左肩状态 & 残差 \\\\\n"
        "    \\midrule\n"
        "    S1 & 左肩完整 & 1.01 \\\\\n"
        "    S2 & 左肩完整 & 1.02 \\\\\n"
        "    S3 & 左肩缺失 & 1.03 \\\\\n"
        "    S4 & 左肩缺失 & 1.04 \\\\\n"
        "    S5 & 左肩缺失 & 1.05 \\\\\n"
        "    S6 & 左肩缺失 & 1.06 \\\\\n"
        "    S7 & 左肩完整 & 1.07 \\\\\n"
        "    S8 & 左肩完整 & 1.08 \\\\\n"
        "    S9 & 左肩完整 & 1.09 \\\\\n"
        "    S10 & 左肩缺失 & 1.10 \\\\\n"
        "    \\bottomrule\n"
        "  \\end{tabular}\n"
        "\\end{table}\n"
    )
    p4_bad, tp_p4 = _setup_clean_case(
        tmp_root,
        "vmi_p4_count_mismatch",
        extra_body=(
            "\\input{04_code/tables/tab_scan_status}\n"
            "由表\\ref{tab:scan_status}可知，附件 2 的 10 次测量中共有 4 次缺左肩与 6 次含左肩。\n"
            "\\begin{table}[!htbp]\n"
            "\\centering\n"
            "\\caption{原始附件汇总}\n"
            "\\label{tab:summary_audit}\n"
            "\\begin{tabular}{l r l}\n"
            "\\toprule\n"
            "来源 & 表数 & 异常特征 \\\\\n"
            "\\midrule\n"
            "附件 2 & 10 & 4 表缺左肩 \\\\\n"
            "\\bottomrule\n"
            "\\end{tabular}\n"
            "\\end{table}\n"
            "详见表\\ref{tab:summary_audit}。\n"
        ),
    )
    _write(os.path.join(p4_bad, "04_code", "tables", "tab_scan_status.tex"), detail_tab_tex)
    rc4a, out4a = _run_vmi(p4_bad)
    rc4a_aud, out4a_aud = _run_audit(tp_p4)
    results.append(
        (
            "verify_integrity P4: TABLE_TEXT_COUNT_MISMATCH_ENTITY",
            rc4a != 0 and "TABLE_TEXT_COUNT_MISMATCH" in out4a and rc4a_aud != 0 and "TABLE_TEXT_COUNT_MISMATCH" in out4a_aud,
            f"vmi_rc={rc4a}, aud_rc={rc4a_aud}",
        )
    )

    p4_gen_bad, tp_p4g = _setup_clean_case(
        tmp_root,
        "vmi_p4_count_mismatch_generic",
        extra_body=(
            "\\begin{table}[!htbp]\n"
            "\\centering\n"
            "\\caption{批次 1 质检达标明细}\n"
            "\\label{tab:qc_detail}\n"
            "\\begin{tabular}{l c r}\n"
            "\\toprule\n"
            "样本 & 质检判定 & 偏差 \\\\\n"
            "\\midrule\n"
            "A1 & 达标 & 0.1 \\\\\n"
            "A2 & 未达标 & 0.8 \\\\\n"
            "A3 & 达标 & 0.2 \\\\\n"
            "A4 & 未达标 & 0.9 \\\\\n"
            "A5 & 达标 & 0.1 \\\\\n"
            "A6 & 未达标 & 0.7 \\\\\n"
            "\\bottomrule\n"
            "\\end{tabular}\n"
            "\\end{table}\n"
            "结合表\\ref{tab:qc_detail}统计，批次 1 仅有 2 个未达标样本。\n"
        ),
    )
    rc4b, out4b = _run_vmi(p4_gen_bad)
    results.append(
        (
            "verify_integrity P4: TABLE_TEXT_COUNT_MISMATCH_GENERIC",
            rc4b != 0 and "TABLE_TEXT_COUNT_MISMATCH" in out4b,
            f"rc={rc4b}",
        )
    )

    p4_ok, tp_p4ok = _setup_clean_case(
        tmp_root,
        "vmi_p4_count_consistent_safe",
        extra_body=(
            "\\input{04_code/tables/tab_scan_status}\n"
            "由表\\ref{tab:scan_status}可知，附件 2 的 10 次测量包含 5 次缺左肩与 5 次含左肩，其中 2 次缺左肩伴随截断。\n"
        ),
    )
    _write(os.path.join(p4_ok, "04_code", "tables", "tab_scan_status.tex"), detail_tab_tex)
    rc4_ok, out4_ok = _run_vmi(p4_ok)
    rc4_ok_aud, out4_ok_aud = _run_audit(tp_p4ok)
    results.append(
        (
            "verify_integrity P4: COUNT_MATCH_AND_SUBSET_SAFE",
            rc4_ok == 0 and rc4_ok_aud == 0 and "TABLE_TEXT_COUNT_MISMATCH" not in out4_ok,
            f"vmi_rc={rc4_ok}, aud_rc={rc4_ok_aud}",
        )
    )

    # --- Probe 5: Stage-4 Integrity Manifest Contract + API/CLI + Pipeline Integration ---
    p5_ok, tp_p5ok = _setup_clean_case(tmp_root, "vmi_p5_manifest_all_pass")
    cpi.init_project(p5_ok, problem_type="A", figure_mode="auto", template_mode="cumcm", force=True)
    _write(os.path.join(p5_ok, "01_literature", "literature_and_background.md"), "# 文献与背景\n" + "核实基础物理机理与参考标准。" * 10)
    cpi.register_verified_ref(p5_ok, "ref1", "陶文铨", "数值传热学", "2001", "陶文铨. 数值传热学[M]. 西安: 西安交通大学出版社, 2001.")
    _write(os.path.join(p5_ok, "02_analysis", "problem_restatement.md"), "# 问题重述\n" + "依据题意梳理已知条件与目标边界。" * 8)
    _write(os.path.join(p5_ok, "02_analysis", "problem_analysis.md"), "# 问题分析\n子问题呈串行拓扑依赖，需排查缺失与异常陷阱并确立评价指标。" * 10)
    _write(os.path.join(p5_ok, "03_modeling", "model_spec.md"), "# 建模方案\n模型假设清晰，全局符号唯一，建立主模型与备选对照模型，制定灵敏度检验与防泄露划分计划。" * 10)
    _write(os.path.join(p5_ok, "04_code", "src", "solve_s1.py"), "def solve():\n    return 86.5\n")
    _write(os.path.join(p5_ok, "04_code", "results_summary.md"), "# 求解结果摘要\n主备模型同口径对比收敛，数据档案与图表需求清单齐备。" * 10)
    _write(os.path.join(p5_ok, "04_code", "code_report.md"), "# 代码运行报告\n固定随机种子，通过冒烟测试与防泄露核查。" * 10)
    cpi.register_ledger_entry(p5_ok, "opt_eff", 86.5, "%", 1, "simulated", "04_code/src/solve_s1.py", "S1", "摘要")
    cpi.register_ledger_entry(p5_ok, "gain_pct", 4.2, "%", 1, "simulated", "04_code/src/solve_s1.py", "S1", "摘要")
    _write(os.path.join(p5_ok, "04_code", "results", "base.csv"), "group,val,err\nbase,12.50,0.12\nctrl,14.30,0.15\n")

    # Record 4 checks via Python API and 1 check via CLI
    vmi.record_integrity_check(p5_ok, "nominal_parity", True, details={"max_diff": 0.0, "tol": 1e-6}, source_script="04_code/src/solve_s1.py")
    vmi.record_integrity_check(p5_ok, "ablation_decoupled", True, details={"switches": ["use_ransac", "use_huber"], "coupled_count": 0}, source_script="04_code/src/solve_s1.py")
    vmi.record_integrity_check(p5_ok, "uncertainty_propagation", True, details={"method": "jacobian", "copied_count": 0}, source_script="04_code/src/solve_s1.py")
    vmi.record_integrity_check(p5_ok, "analytical_formula_fd", True, details={"sign_match": True, "rel_err": 1e-7, "tol": 1e-4}, source_script="04_code/src/solve_s1.py")
    r_rec = subprocess.run(
        [
            sys.executable,
            vmi_py,
            "record",
            p5_ok,
            "--check",
            "dynamic_counts",
            "--passed",
            "--source-script",
            "04_code/src/solve_s1.py",
            "--details",
            '{"mismatch_count": 0}',
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
    )
    rc5_vmi, out5_vmi = _run_vmi(p5_ok, ["--require-manifest"])
    r_cpi_vi = subprocess.run([sys.executable, cpi_py, "verify-integrity", p5_ok, "--require-manifest"], capture_output=True, text=True, encoding="utf-8", errors="ignore")
    r_cpi_s4 = subprocess.run([sys.executable, cpi_py, "verify", p5_ok, "--up-to", "4"], capture_output=True, text=True, encoding="utf-8", errors="ignore")
    rc5_aud, out5_aud = _run_audit(tp_p5ok)
    results.append(
        (
            "verify_integrity P5: MANIFEST_ALL_PASS_AND_PIPELINE_COMPAT",
            r_rec.returncode == 0 and rc5_vmi == 0 and r_cpi_vi.returncode == 0 and r_cpi_s4.returncode == 0 and rc5_aud == 0,
            f"rec={r_rec.returncode}, vmi={rc5_vmi}, cpi_vi={r_cpi_vi.returncode}, s4={r_cpi_s4.returncode}, aud={rc5_aud}",
        )
    )

    # Negative: failed manifest item MUST block Stage 4 verify, verify-integrity, AND audit_cumcm_paper
    vmi.record_integrity_check(p5_ok, "nominal_parity", False, details={"max_diff": 3.0, "tol": 1e-6}, notes="phase diagram differs from main table")
    rc5_fail, out5_fail = _run_vmi(p5_ok)
    r_s4_fail = subprocess.run([sys.executable, cpi_py, "verify", p5_ok, "--up-to", "4"], capture_output=True, text=True, encoding="utf-8", errors="ignore")
    rc5_aud_fail, out5_aud_fail = _run_audit(tp_p5ok)
    results.append(
        (
            "verify_integrity P5: MANIFEST_FAILED_BLOCKS_S4_AND_S6",
            rc5_fail != 0
            and "INTEGRITY_MANIFEST_FAILED" in out5_fail
            and r_s4_fail.returncode != 0
            and "INTEGRITY_MANIFEST_FAILED" in (r_s4_fail.stdout + r_s4_fail.stderr)
            and rc5_aud_fail != 0
            and "INTEGRITY_MANIFEST_FAILED" in out5_aud_fail,
            f"vmi={rc5_fail}, s4={r_s4_fail.returncode}, aud={rc5_aud_fail}",
        )
    )

    # Negative: anti-cheat contradiction (passed=True but details violate tol / sign_match=False)
    p5_cheat = os.path.join(tmp_root, "vmi_p5_anticheat")
    vmi.record_integrity_check(p5_cheat, "nominal_parity", True, details={"max_diff": 2.5, "tol": 1e-6})
    vmi.record_integrity_check(p5_cheat, "analytical_formula_fd", True, details={"sign_match": False, "rel_err": 0.5, "tol": 1e-3})
    rc5_ch, out5_ch = _run_vmi(p5_cheat)
    results.append(
        (
            "verify_integrity P5: MANIFEST_ANTICHEAT_CONTRADICTION",
            rc5_ch != 0 and out5_ch.count("INTEGRITY_MANIFEST_FAILED") >= 2,
            f"rc={rc5_ch}, hits={out5_ch.count('INTEGRITY_MANIFEST_FAILED')}",
        )
    )

    # Negative: dynamic_counts snapshot in manifest contradicts detail table in main.tex
    p5_drift, tp_p5d = _setup_clean_case(
        tmp_root,
        "vmi_p5_dynamic_counts_drift",
        extra_body="\\input{04_code/tables/tab_scan_status}\n详见表\\ref{tab:scan_status}。\n",
    )
    _write(os.path.join(p5_drift, "04_code", "tables", "tab_scan_status.tex"), detail_tab_tex)
    vmi.record_integrity_check(p5_drift, "dynamic_counts", True, details={"counts": {"左肩缺失": 4, "左肩完整": 6}})
    rc5_dr, out5_dr = _run_vmi(p5_drift)
    results.append(
        (
            "verify_integrity P5: MANIFEST_DYNAMIC_COUNTS_TABLE_DRIFT",
            rc5_dr != 0 and "INTEGRITY_MANIFEST_FAILED" in out5_dr,
            f"rc={rc5_dr}",
        )
    )

    # --- Probe 6: Unledgered Entity Total-Count Assertions (UNLEDGERED_ENTITY_COUNT) ---
    p6_bad, tp_p6b = _setup_clean_case(
        tmp_root,
        "vmi_p6_unledgered_entity_count",
        extra_body=(
            "柜内标准接口汇总表明，全库活跃槽型 79 种满足约束。"
            "独立校验显示，全部 79 种活跃槽型供需与全部 1\\,919 种药品均闭合。\n"
        ),
    )
    _write(
        os.path.join(p6_bad, "verified_ledger.json"),
        json.dumps(
            {
                "entries": [
                    {"key": "opt_eff", "value": 86.5, "source_script": "04_code/src/s1.py", "kind": "computed"},
                    {"key": "gain_pct", "value": 4.2, "source_script": "04_code/src/s1.py", "kind": "computed"},
                    {"key": "n_items", "value": 1919, "source_script": "04_code/src/s1.py", "kind": "measured"},
                    {"key": "n_layers", "value": 33, "source_script": "04_code/src/s1.py", "kind": "computed"},
                ]
            },
            ensure_ascii=False,
        ),
    )
    # Put 101 nonzeros in 14x8 demand_matrix AND a long sweep curve containing k=79 (must NOT mask fabricated 79!)
    mat_101 = [[1 if (r * 8 + c) < 101 else 0 for c in range(8)] for r in range(14)]
    _write(
        os.path.join(p6_bad, "04_code", "outputs", "res.json"),
        json.dumps(
            {
                "demand_matrix": mat_101,
                "sweep_curve": [{"k": idx, "loss": float(idx) * 0.1} for idx in range(1, 100)],
            },
            ensure_ascii=False,
        ),
    )
    _write(
        os.path.join(p6_bad, "04_code", "results", "tab_base.csv"),
        "group,val,err\nbase,12.50,0.12\nctrl,14.30,0.15\n",
    )
    rc6_b, out6_b = _run_vmi(p6_bad)
    rc6_aud_b, out6_aud_b = _run_audit(tp_p6b)
    results.append(
        (
            "verify_integrity P6: UNLEDGERED_ENTITY_COUNT_CAUGHT",
            rc6_b != 0
            and "UNLEDGERED_ENTITY_COUNT" in out6_b
            and "`79`" in out6_b
            and rc6_aud_b != 0
            and "UNLEDGERED_ENTITY_COUNT" in out6_aud_b,
            f"vmi_rc={rc6_b}, aud_rc={rc6_aud_b}",
        )
    )

    p6_ok, tp_p6ok = _setup_clean_case(
        tmp_root,
        "vmi_p6_ledgered_entity_count_safe",
        extra_body=(
            "全库活跃槽型 101 种与全部 1\\,919 种药品、全部 33 层、全部 4 组方案均闭合；"
            "同时检验了全部 66 个端点，并利用截断电压以上全部 128 个观测点完成拟合。\n"
        ),
    )
    _write(
        os.path.join(p6_ok, "verified_ledger.json"),
        json.dumps(
            {
                "entries": [
                    {"key": "opt_eff", "value": 86.5, "source_script": "04_code/src/s1.py", "kind": "computed"},
                    {"key": "gain_pct", "value": 4.2, "source_script": "04_code/src/s1.py", "kind": "computed"},
                    {"key": "n_items", "value": 1919, "source_script": "04_code/src/s1.py", "kind": "measured"},
                    {"key": "n_layers", "value": 33, "source_script": "04_code/src/s1.py", "kind": "computed"},
                ]
            },
            ensure_ascii=False,
        ),
    )
    _write(
        os.path.join(p6_ok, "04_code", "outputs", "res.json"),
        json.dumps({"demand_matrix": mat_101}, ensure_ascii=False),
    )
    _write(
        os.path.join(p6_ok, "04_code", "results", "tab_base.csv"),
        "group,val,err\nbase,12.50,0.12\nctrl,14.30,0.15\n",
    )
    rc6_ok, out6_ok = _run_vmi(p6_ok)
    rc6_aud_ok, out6_aud_ok = _run_audit(tp_p6ok)
    results.append(
        (
            "verify_integrity P6: LEDGERED_AND_FILTERED_SAFE",
            rc6_ok == 0 and rc6_aud_ok == 0 and "UNLEDGERED_ENTITY_COUNT" not in out6_ok,
            f"vmi_rc={rc6_ok}, aud_rc={rc6_aud_ok}",
        )
    )

    # --- Probe 7: Stale Result Timestamps Warning (STALE_RESULT_TIMESTAMPS) ---
    import time as _time
    now_ts = _time.time()

    p7_stale, tp_p7s = _setup_clean_case(tmp_root, "vmi_p7_stale_timestamps")
    py_s1 = os.path.join(p7_stale, "04_code", "src", "solve_s1.py")
    led_p7 = os.path.join(p7_stale, "verified_ledger.json")
    csv_p7 = os.path.join(p7_stale, "04_code", "results", "summary.csv")
    _write(py_s1, "def solve():\n    return 86.5\n")
    _write(
        led_p7,
        json.dumps(
            {
                "entries": [
                    {"key": "opt_eff", "value": 86.5, "source_script": "04_code/src/solve_s1.py", "kind": "simulated"},
                    {"key": "gain_pct", "value": 4.2, "source_script": "04_code/src/solve_s1.py", "kind": "simulated"},
                ]
            },
            ensure_ascii=False,
        ),
    )
    _write(csv_p7, "group,val,err\nbase,12.50,0.12\nctrl,14.30,0.15\n")
    os.utime(led_p7, (now_ts - 400, now_ts - 400))
    os.utime(csv_p7, (now_ts - 350, now_ts - 350))
    os.utime(py_s1, (now_ts, now_ts))
    rc7_s, out7_s = _run_vmi(p7_stale)
    rc7_aud, out7_aud = _run_audit(tp_p7s)
    results.append(
        (
            "verify_integrity P7: STALE_RESULT_TIMESTAMPS_WARN",
            rc7_s == 0
            and "[WARN]  STALE_RESULT_TIMESTAMPS" in out7_s
            and rc7_aud == 0
            and "STALE_RESULT_TIMESTAMPS" in out7_aud,
            f"vmi_rc={rc7_s}, aud_rc={rc7_aud}",
        )
    )

    p7_ok = os.path.join(tmp_root, "vmi_p7_fresh_and_plot_excluded")
    py_ok = os.path.join(p7_ok, "04_code", "src", "solve_s1.py")
    py_plot = os.path.join(p7_ok, "04_code", "src", "plot_figures.py")
    led_ok = os.path.join(p7_ok, "verified_ledger.json")
    csv_ok = os.path.join(p7_ok, "04_code", "results", "summary.csv")
    _write(py_ok, "def solve():\n    return 86.5\n")
    _write(py_plot, "def plot():\n    pass\n")
    _write(led_ok, json.dumps({"entries": [{"key": "a", "value": 1, "source_script": "04_code/src/solve_s1.py", "kind": "simulated"}]}))
    _write(csv_ok, "k,v\na,1\n")
    os.utime(py_ok, (now_ts - 300, now_ts - 300))
    os.utime(led_ok, (now_ts - 200, now_ts - 200))
    os.utime(csv_ok, (now_ts - 200, now_ts - 200))
    # plot_*.py modified MUCH later must be excluded and emit zero warning
    os.utime(py_plot, (now_ts + 500, now_ts + 500))
    rc7_ok, out7_ok = _run_vmi(p7_ok)
    results.append(
        (
            "verify_integrity P7: FRESH_AND_PLOT_EXCLUDED_SAFE",
            rc7_ok == 0 and "STALE_RESULT_TIMESTAMPS" not in out7_ok,
            f"rc={rc7_ok}",
        )
    )

    # --- Probe 8a: Hardcoded Zero-Violation Counters (HARDCODED_ZERO_VIOLATION) ---
    p8_bad, tp_p8b = _setup_clean_case(tmp_root, "vmi_p8_hardcoded_zero_bad")
    _write(
        os.path.join(p8_bad, "04_code", "src", "validation.py"),
        "import numpy as np\n\n"
        "def run_coupled_mc(n_trials=200, seed=42):\n"
        "    rng = np.random.default_rng(seed)\n"
        "    arr = rng.normal(0.0, 1.0, size=n_trials)\n"
        "    return {\n"
        "        'n_trials': n_trials,\n"
        "        'mean': float(np.mean(arr)),\n"
        "        'bound_violations': 0,\n"
        "    }\n\n"
        "def write_manifest(record_integrity_check, proj):\n"
        "    record_integrity_check(proj, 'feas', True, details={'constraint_violations': 0})\n"
        "    return dict(infeasible_count=0)\n",
    )
    rc8a_b, out8a_b = _run_vmi(p8_bad)
    rc8a_aud, out8a_aud = _run_audit(tp_p8b)
    results.append(
        (
            "verify_integrity P8a: HARDCODED_ZERO_VIOLATION_CAUGHT",
            rc8a_b != 0
            and out8a_b.count("HARDCODED_ZERO_VIOLATION") == 3
            and rc8a_aud != 0
            and "HARDCODED_ZERO_VIOLATION" in out8a_aud,
            f"vmi_rc={rc8a_b}, hits={out8a_b.count('HARDCODED_ZERO_VIOLATION')}, aud_rc={rc8a_aud}",
        )
    )

    p8_ok, tp_p8ok = _setup_clean_case(tmp_root, "vmi_p8_dynamic_violation_safe")
    _write(
        os.path.join(p8_ok, "04_code", "src", "validation.py"),
        "import numpy as np\n\n"
        "def run_coupled_mc(items, n_trials=200, seed=42):\n"
        "    if len(items) == 0:\n"
        "        return {'violations': 0}\n"
        "    rng = np.random.default_rng(seed)\n"
        "    arr = rng.normal(0.0, 1.0, size=n_trials)\n"
        "    violations = 0\n"
        "    acc = {'bound_violations': 0}\n"
        "    for x in arr:\n"
        "        if x > 5.0:\n"
        "            violations += 1\n"
        "            acc['bound_violations'] += 1\n"
        "    n_bad = int(np.sum(arr < -5.0))\n"
        "    return {\n"
        "        'violations': violations,\n"
        "        'bound_violations': acc['bound_violations'],\n"
        "        'constraint_violations': n_bad,\n"
        "        'infeasible_count': len([v for v in arr if v > 9.0]),\n"
        "        'infeasible': False,\n"
        "    }\n",
    )
    rc8a_ok, out8a_ok = _run_vmi(p8_ok)
    rc8a_aud_ok, _ = _run_audit(tp_p8ok)
    results.append(
        (
            "verify_integrity P8a: DYNAMIC_AND_ACCUMULATOR_SAFE",
            rc8a_ok == 0 and rc8a_aud_ok == 0 and "HARDCODED_ZERO_VIOLATION" not in out8a_ok,
            f"vmi_rc={rc8a_ok}, aud_rc={rc8a_aud_ok}",
        )
    )

    # --- Probe 8b: Escaped Zero Dual Lower Bound in CSV (ZERO_DUAL_BOUND_CSV) ---
    p8b_bad, tp_p8bb = _setup_clean_case(tmp_root, "vmi_p8_zero_dual_csv_bad")
    _write(
        os.path.join(p8b_bad, "04_code", "outputs", "pareto_frontier.csv"),
        "roi_target,l1_dev,dual_lb_l1,profit\n"
        "0.2200,0.005983,0.005983,5.42\n"
        "0.2500,0.144363,0.141540,6.28\n"
        "0.2700,0.262372,0.000000,6.93\n"
        "0.3000,0.618153,0.613780,7.97\n",
    )
    rc8b_b, out8b_b = _run_vmi(p8b_bad)
    rc8b_aud, out8b_aud = _run_audit(tp_p8bb)
    results.append(
        (
            "verify_integrity P8b: ZERO_DUAL_BOUND_CSV_CAUGHT",
            rc8b_b != 0
            and "ZERO_DUAL_BOUND_CSV" in out8b_b
            and "0.2700" in out8b_b
            and rc8b_aud != 0
            and "ZERO_DUAL_BOUND_CSV" in out8b_aud,
            f"vmi_rc={rc8b_b}, aud_rc={rc8b_aud}",
        )
    )

    p8b_ok, tp_p8bok = _setup_clean_case(tmp_root, "vmi_p8_zero_dual_csv_safe")
    # Row with true zero objective (l1_dev=0.0, dual_lb_l1=0.0) and CI lower bound CSV MUST NOT false-positive
    _write(
        os.path.join(p8b_ok, "04_code", "outputs", "pareto_clean.csv"),
        "roi_target,l1_dev,dual_lb_l1,profit\n"
        "0.2000,0.000000,0.000000,5.00\n"
        "0.2500,0.144363,0.141540,6.28\n"
        "0.3000,0.618153,0.613780,7.97\n",
    )
    _write(
        os.path.join(p8b_ok, "04_code", "results", "ci_summary.csv"),
        "metric,mean,ci_lower_bound,ci_upper_bound\n"
        "m1,0.50,0.00,1.00\n"
        "m2,1.20,0.80,1.60\n"
        "m3,2.50,2.10,2.90\n",
    )
    rc8b_ok, out8b_ok = _run_vmi(p8b_ok)
    rc8b_aud_ok, _ = _run_audit(tp_p8bok)
    results.append(
        (
            "verify_integrity P8b: TRUE_ZERO_OBJ_AND_CI_BOUND_SAFE",
            rc8b_ok == 0 and rc8b_aud_ok == 0 and "ZERO_DUAL_BOUND_CSV" not in out8b_ok,
            f"vmi_rc={rc8b_ok}, aud_rc={rc8b_aud_ok}",
        )
    )


def main():
    tmp_root = tempfile.mkdtemp(prefix="cumcm_neg_tests_")
    results = []
    try:
        run_paper_auditor_tests(tmp_root, results)
        run_render_figure_tests(tmp_root, results)
        run_plot_and_diagram_kit_tests(tmp_root, results)
        run_purity_auditor_tests(tmp_root, results)
        run_modeling_integrity_tests(tmp_root, results)
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)

    passed = sum(1 for _, ok, _ in results if ok)
    total = len(results)
    print("=" * 68)
    print(f"CUMCM DELIBERATE-VIOLATION SELF-TEST: {passed}/{total} PASSED")
    print("=" * 68)
    for name, ok, info in results:
        tag = "PASS" if ok else "FAIL"
        print(f"  [{tag}] {name:<48} ({info})")
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
