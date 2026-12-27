r"""CUMCM Automated Paper Quality & Compliance Auditor (.tex + .pdf + .log).

Universal year-agnostic national-award CUMCM paper compliance gates:
  TIER 1 HARD ERRORS (non-zero exit code):
    1. Anonymity & mandatory structure: NO \tableofcontents (TOC_FORBIDDEN / RULE_TOC),
       NO Commitment Letter / Numbering Page in body (COMMITMENT_PAGE_IN_BODY),
       NO standalone '结论' section, mandatory substantive AI Tool Usage Declaration
       (compatible with both cumcm.cls \aideclaration and official cumcmthesis.cls sections),
       abstract + keywords, references
    2. Single-source-of-truth numeric ledger gate (verified_ledger.json / --ledger):
       enforces schema completeness (key, value, source_script, kind) & abstract metric traceability
    3. Verified bibliography gate (verified_refs.json): blocks any unverified/fabricated \bibitem
    4. Bidirectional Symbol Table <-> Body Equations checker (SYM_UNUSED & SYM_MISSING,
       covering Greek, subscripted, AND single-letter Latin variables)
    5. Figure source registry, declaration-vs-content check (FIG_TYPE_CONTENT_MISMATCH),
       dual-mode user_selection.md check (human vs authorized auto mode),
       reference & visual audit log checks (FIG_REFS_MISSING, FIG_AUDIT_LOG_MISSING),
       and 100% native editable-file pairing check for all self-made figures
    6. Typography & XeLaTeX glyph safety: \mathrm{CJK} tofu, circled digits ①-⑩, Markdown **/` residuals,
       plain-text flat subscripts/units (m2/m3/kW/m2/10^-), PDF \ufffd tofu, .log missing glyphs
    7. Anti-AI language hard ban: expanded A-level AI buzzwords, '精准' > 1, exaggerated inflation terms,
       corner brackets, fact-pack memo leaks, appendix code identity/path leaks (APPENDIX_PRIVACY_LEAK)
    8. Float & table structural hard gates: table caption ABOVE, zero '|', figure caption BELOW,
       zero missing graphic files, zero orphan float labels, zero undefined citations/references,
       standalone Page 1 (abstract + keywords on Page 1, zero body leak)
  TIER 2 REFERENCE REMINDERS (warnings):
    - B-level AI frequency caps, subjective clichés, mechanical enumeration (AI_MECH_ENUM),
      excessive bullet walls (AI_BULLET_WALL), first-person > 3, consecutive '本文',
      long sentences (> 90 CJK chars / > 6 commas), 3+ '的' stacks
    - Numbered equation label & prose citation reminders (EQ_NO_LABEL, ORPHAN_EQ),
      appendix code unexplained truncation reminder (APPENDIX_CODE_TRUNCATED)
    - Empirical length ranges: front matter <= 22%, core >= 55%, eval <= 1050 chars,
      figure caption <= 28 chars, table caption <= 26 chars, total pages <= 31, sparse blank pages
    - Table formatting: decimal consistency, mixed 元/万元, slash smashing, \resizebox,
      tight \tabcolsep < 3pt, manual \zihao{-5} shrink, \textbf{$...$}, breakable thousand spaces,
      Overfull \hbox >= 3pt

Usage:
    python audit_cumcm_paper.py <paper.tex> [--pdf <paper.pdf>] [--log <paper.log>]
                                [--ledger verified_ledger.json] [--refs-ledger verified_refs.json]
                                [--fig-sources figure_sources.json] [--allow-auto-figure]
"""

import argparse
import csv
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN, ROUND_HALF_UP
import hashlib
import json
import os
import re
import sys
from collections import Counter

INFLATION_TERMS = [
    "国际领先", "世界一流", "填补国际空白", "完美解决", "100%消除误差", "史无前例",
    "极具创新性", "达到极高水平", "全工况绝对最优", "完美吻合",
]
AI_A_LEVEL_BAN = [
    "洞察", "彻底", "赋能", "加持", "深度融合", "有机结合", "精准刻画", "精准捕捉",
    "深度剖析", "深入剖析", "深度挖掘", "全面揭示", "有效破解", "不言而喻", "毋庸置疑",
    "毫无疑问", "值得一提的是", "不可否认", "从本质上讲", "归根结底", "核心引擎",
    "双轮驱动", "闭环生态", "痛点直击", "最具决定性", "绝对主导",
    "全方位赋能", "高质量赋能", "无缝衔接", "完美契合", "极致优化", "颠覆性突破",
    "质的飞跃", "淋漓尽致", "相得益彰", "如虎添翼", "保驾护航", "不可或缺的基石",
    "强有力的支撑", "焕发活力",
    "精准赋能", "心智负担", "一站式", "降维打击", "组合拳", "护城河",
    "双向奔赴", "价值跃迁", "思维跃迁", "底层逻辑", "顶层设计", "画龙点睛",
    "让我们一起", "让我们深入", "毫无疑问的是", "不可置否", "显而易见的是",
    "帕累托红利", "全分布占优",
]
SUBJECTIVE_BAN = [
    "效果良好", "效果极佳", "结果优异", "显而易见", "不难发现", "不难看出",
    "综上所述", "总而言之", "关键观察：", "说白了", "构思巧妙",
    "时间仓促略有瑕疵", "未来有待进一步完善", "极度鲁棒", "模型鲁棒性极佳",
    "具有极高的参考价值", "具有重要的现实意义和理论价值", "取得了令人满意的效果",
    "表现出了极佳的性能", "展现出卓越的", "极大地提升了", "具有广阔的应用前景",
    "为相关领域提供了新的思路",
]
AI_B_CAPS = [
    ("值得注意的是", ["值得注意的是"], 1),
    ("需要指出的是", ["需要指出的是"], 2),
    ("由此可见", ["由此可见"], 3),
    ("换言之", ["换言之"], 2),
    ("泛化虚饰词", ["全方位", "至关重要", "尤为关键", "深刻揭示", "充分体现", "充分证明"], 2),
    ("空腔收尾词", ["理论支撑", "科学依据", "重要参考", "决策支撑", "坚实基础"], 2),
    ("泛化程度词", ["显著提升", "大幅提升", "极大提高", "有效降低"], 3),
    ("进行了官腔", ["进行了"], 6),
    ("宏大空泛起手", ["随着时代的不断发展", "在当今社会", "在此背景下", "众所周知"], 1),
    ("空洞意义拔高", ["具有重要意义", "具有重要的现实意义", "提供了有力支撑", "具有广泛的应用前景", "值得进一步深入研究"], 1),
]
METAPHOR_SLANG = [
    "底座", "基座", "抓手", "套娃", "破局", "护栏", "底盘", "剧本",
    "翻车", "套壳", "硬核", "打法", "天花板", "靶心", "点穴", "锁死", "写死",
    "护盾", "闭环",
]
META_LEAKS = [
    "此处为总领首段", "此处交代", "TODO", "占位符", "原始项目事实包",
    "在此用平实准确", "在此点明", "此处插入图片", "核查备忘", "原始记录中",
]
META_LEAK_RE = re.compile(r"待补充\s*[\]）】]|待补位|待必填")
SKILL_JARGON_TERMS = (
    "轨道 A", "轨道 B", "轨道A", "轨道B", "双轨出图", "工作台同步",
    "数值账本", "账本自动同步", "可编辑源件",
    "scifigure_bridge", "cumcm_plot_kit", "cumcm_diagram_kit", "cumcm_pipeline_init",
    "verified_ledger.json", "figure_sources.json", "verified_refs.json",
    "显式知识缺口", "remediate_track_b", "SciFigureStudio",
    "plot_track_a", "plot_track_b", "make_track_a", "make_track_b", "draw_track_b",
    "track_a_", "track_b_", "CUMCM_SKILL", "清洗底座",
    "只读体检", "只读扫描", "程序化断言", "零触边",
    "verify_red_team", "pre_submit_red_team", "skill-scripts-dir", "skill_scripts_dir",
    "动态布尔掩码", "配图防撞", "负零格式化", "黑白灰度稿", "双格式成稿", "色表极性",
    "多维防伪", "防伪验证", "盲测",
)
SKILL_JARGON_REGEXES = (
    re.compile(r"(?<!沙)盒约束"),
    re.compile(r"按照\s*[A-E]\s*题[^，。；\n]{0,16}规范"),
)
CODE_SKILL_DEP_PATTERNS = (
    ("CUMCM_SKILL", re.compile(r"\bCUMCM_SKILL\b", re.I)),
    ("skill_scripts_dir", re.compile(r"\bskill[-_]scripts[-_]dir\b", re.I)),
    ("cumcm_plot_kit", re.compile(r"\bcumcm_plot_kit\b", re.I)),
    ("cumcm_diagram_kit", re.compile(r"\bcumcm_diagram_kit\b", re.I)),
    ("cumcm_pipeline_init", re.compile(r"\bcumcm_pipeline_init\b", re.I)),
    ("scifigure_bridge", re.compile(r"\bscifigure_bridge\b", re.I)),
    ("verify_red_team", re.compile(r"\bverify_red_team\b", re.I)),
    ("pre_submit_red_team", re.compile(r"\bpre_submit_red_team\b", re.I)),
    (
        "Track A/B",
        re.compile(
            r"\bTrack[\s-]+[AB]\b|\bTrack[AB]\b|\bTrack_[AB]\b|\b(?:plot|make|draw|remediate)_track_[ab]\b",
            re.I,
        ),
    ),
    (
        "Stage [1-6]",
        re.compile(
            r"\bstage_0[1-6]\b"
            r"|\bStage\s+0?[4-6]\b"
            r"|\bStage\s+[1-6]\s*(?:-|–|—|/|\.\.)\s*[1-6]\b"
            r"|(?:#|\"\"\"|''')[^\n]{0,40}\bStage\s+[1-3]\b[^\n]{0,60}(?:pipeline|workflow|skill|ledger|audit|deliverable|artifact|literature|restatement|analysis|modeling|spec|script|流水线|工作流|文献|破题|重述|分析|建模|规格|账本|交付|校验|脚本)"
            r"|(?:pipeline|workflow|skill|ledger|audit|deliverable|artifact|流水线|工作流|账本|交付|校验)[^\n]{0,40}\bStage\s+[1-3]\b",
            re.I,
        ),
    ),
)
CJK_REF_SPACE_RE = re.compile(
    r"(?:第|图|表|式|公式|算法|附录|节|章)[ \t]+\\(?:eqref|ref|cref|Cref)\{[^}]+\}"
)
APPENDIX_DELIVERABLE_EXT_RE = r"(?:py|xlsx|xls|csv|pdf|docx|zip|json|mat|ipynb|pptx|svg|png|tex|m|jl|cpp)"
APPENDIX_ASCII_FILE_RE = re.compile(
    rf"(?<![A-Za-z0-9_./\\*?<>-])([A-Za-z0-9_./\\*?<>-]+\.{APPENDIX_DELIVERABLE_EXT_RE})(?![A-Za-z0-9_*?])"
)
APPENDIX_ANY_FILE_RE = re.compile(
    rf"([A-Za-z0-9_\u4e00-\u9fff./\\*?<>-]+\.{APPENDIX_DELIVERABLE_EXT_RE})(?![A-Za-z0-9_*?])"
)
APPENDIX_TABLE_CAP_RE = re.compile(r"(?:附录|支撑材料|交付文件|文件清单|程序清单|代码清单|附件清单)")
NEG_ZERO_TABLE_RE = re.compile(r"(?<![0-9A-Za-z])[-−]0\.0+(?![0-9])")
SOLVER_TIMELIMIT_RE = re.compile(r"\b(?:time_limit|timeLimit|TimeLimit)\b")
SOLVER_STATUS_CHECK_RE = re.compile(
    r"(?:\.success\b|\.status\b|\boptimal\b|\bTerminationCondition\b|\bLpStatus\b)",
    re.I,
)
CODE_PRIVATE_PATH_RE = re.compile(
    r"(?:[A-Za-z]:[/\\]+Us" r"ers[/\\]|/Us" r"ers/|/ho" r"me/|科研配图人机协同工作台)",
    re.I,
)
CHEM_SUB_RE = re.compile(
    r"(?:(?:PM|NO|SO|CO|CH|NH|SiO|Fe|Al|Ca|Mg|Na|K|H|O|N|C|S)\s*_\s*\{?\d+(?:\.\d+)?\}?|\bPM\s*2\.5\b|\bPM\s*10\b)"
)
SCI_TEX_RE = re.compile(r"([+-]?\d+(?:\.\d+)?)\s*(?:\\times|×)\s*10\^\{?([+-]?\d+)\}?")
SCI_E_RE = re.compile(r"(?<![A-Za-z0-9_.])([+-]?\d+(?:\.\d+)?)[eE]([+-]?\d+)(?![A-Za-z0-9_.])")
RAW_DUMP_CSV_RE = re.compile(
    r"(?:oof|preds?|trajector|curve|hourly|aligned_hourly|timeseries|time_series|raw_data|cleaned)",
    re.I,
)
DATA_TABLE_SKIP_CAP_RE = re.compile(
    r"(?:符号|变量说明|变量定义|支撑材料|文件清单|代码清单|程序清单|附件清单|模型假设|假设条件|文献|参数符号|名词|术语|算法|流程)"
)
DATA_TABLE_SKIP_HDR_RE = re.compile(
    r"(?:符号.*含义|变量.*含义|文件名.*说明|附件.*内容|假设.*依据|文献.*方法)"
)
PRIVACY_PATTERNS = [
    re.compile(r"(?:清华大学|北京大学|复旦大学|上海交通大学|浙江大学|武汉大学|中山大学|华中科技大学|四川大学|哈尔滨工业大学)(?!出版社)"),
    re.compile(r"(?:指导教师|队员姓名|参赛队员|学号)\s*[:：]\s*[\u4e00-\u9fff]{2,4}"),
]
CLICHE_CONTRAST_RE = re.compile(r"(?:并不是|不是|并非)[^。！？\n]{1,40}而是|(?:不只是|不仅是)[^。！？\n]{1,35}更是")
AI_THREE_ADJ_RE = re.compile(
    r"(?:高效|精准|科学|合理|可靠|稳健|全面|系统|灵活|优越|强大)的?"
    r"(?:、|，)(?:高效|精准|科学|合理|可靠|稳健|全面|系统|灵活|优越|强大)的?"
    r"(?:、|和|与|及)(?:高效|精准|科学|合理|可靠|稳健|全面|系统|灵活|优越|强大)"
)
AI_FAKE_SPAN_RE = re.compile(r"从[\u4e00-\u9fff]{2,6}到[\u4e00-\u9fff]{2,6}的(?:跨越|跃迁|飞跃|升华|蜕变)")
ALLOWED_SLASH = re.compile(
    r"(kg/kg|m/s|元/kWh|秒/源|次/天|栏/天|h/°C|h/\^\{\\circ\}C|BDF/NDF|A/B|J/OL|M/OL|EB/OL|CP/OL|http://|https://|figures/|fig/|images/|result\d|evidence/)",
    re.I,
)
PURE_NUM_RE = re.compile(r"^[+-]?\d+(?:,\d{3})*(?:\.\d+)?%?$")
FLAT_UNIT_RE = re.compile(
    r"(?<![A-Za-z0-9\\])(?:\d+(?:\.\d+)?\s*(?:m2|m3|km2|cm2|mm2|kW/m2|W/m2)|(?:kW|MW|W|kg|g)/m[23]|\s(?:m2|m3|km2|cm2|mm2)|10\^-?\d+)(?![A-Za-z0-9])"
)

# Minimal justified non-variable math indices & calculus/Euler constants ONLY.
# Common single-letter variables (v, q, p, r, t, T, P, Q, R, C, x, y, ...) are NOT exempted!
MATH_IGNORE_SYMS = {
    "i", "j", "k", "m", "n", "d", "e",
    r"\pi", r"\infty",
    r"\mathcal{N}", r"\mathcal{O}",
    r"\mathbb{R}", r"\mathbb{Z}", r"\mathbb{N}", r"\mathbb{E}", r"\mathbb{P}",
}

GREEK_CMDS = (
    r"alpha|beta|gamma|delta|epsilon|varepsilon|zeta|eta|theta|vartheta|"
    r"kappa|lambda|mu|nu|xi|rho|sigma|tau|phi|varphi|chi|psi|omega|"
    r"Gamma|Delta|Theta|Lambda|Xi|Pi|Sigma|Phi|Psi|Omega"
)


def strip_tex_comments(tex: str) -> str:
    lines = []
    for ln in tex.splitlines():
        m = re.search(r"(?<!\\)%", ln)
        lines.append(ln[:m.start()] if m else ln)
    return "\n".join(lines)


def resolve_tex_inputs(tex: str, base_dir: str, _depth: int = 0, _seen=None) -> str:
    """Expand existing local \\input{...} chapter files (e.g. official cumcmthesis multi-file layout)."""
    if _depth >= 3:
        return tex
    seen = set(_seen or ())

    def _repl(m):
        rel = m.group(1).strip()
        for cand_rel in (rel, rel + ".tex"):
            cand = os.path.normpath(os.path.join(base_dir, cand_rel))
            if os.path.isfile(cand) and cand not in seen:
                try:
                    sub_txt = open(cand, "r", encoding="utf-8", errors="ignore").read()
                    return "\n" + resolve_tex_inputs(sub_txt, os.path.dirname(cand), _depth + 1, seen | {cand}) + "\n"
                except Exception:
                    return m.group(0)
        return m.group(0)

    return re.sub(r"\\input\{([^}]+)\}", _repl, tex)


def _extract_braced_arg(text: str, open_brace_idx: int) -> str:
    """Extract balanced {...} content starting at open_brace_idx."""
    if open_brace_idx < 0 or open_brace_idx >= len(text) or text[open_brace_idx] != "{":
        return ""
    depth = 0
    out = []
    for idx in range(open_brace_idx, len(text)):
        ch = text[idx]
        if ch == "{" and (idx == 0 or text[idx - 1] != "\\"):
            depth += 1
            if depth == 1:
                continue
        elif ch == "}" and (idx == 0 or text[idx - 1] != "\\"):
            depth -= 1
            if depth == 0:
                return "".join(out)
        if depth >= 1:
            out.append(ch)
    return "".join(out)


def _extract_decimals_from_value(val):
    """Extract exact Decimal numbers from a ledger entry value (number or numeric string, incl. sci notation)."""
    out = []
    if isinstance(val, bool) or val is None:
        return out
    if isinstance(val, (int, float)):
        try:
            d = Decimal(str(val))
            if d.is_finite():
                out.append(d)
        except InvalidOperation:
            pass
        return out
    s = str(val).strip()
    s_clean = re.sub(r"(?<=\d)[, ](?=\d{3}(?!\d))", "", s)
    for m in SCI_TEX_RE.finditer(s_clean):
        try:
            d = Decimal(f"{m.group(1)}e{m.group(2)}")
            if d.is_finite():
                out.append(d)
        except InvalidOperation:
            pass
    s_clean = SCI_TEX_RE.sub(" ", s_clean)
    for m in SCI_E_RE.finditer(s_clean):
        try:
            d = Decimal(f"{m.group(1)}e{m.group(2)}")
            if d.is_finite():
                out.append(d)
        except InvalidOperation:
            pass
    s_clean = SCI_E_RE.sub(" ", s_clean)
    for m in re.finditer(r"[+-]?\d+(?:\.\d+)?", s_clean):
        try:
            d = Decimal(m.group(0))
            if d.is_finite():
                out.append(d)
        except InvalidOperation:
            pass
    return out


def _build_decimal_pool_index(vals):
    """Build exact-rounding lookup buckets over finite Decimal magnitudes for O(1) verification."""
    big_buckets = {}
    small_buckets = {}
    has_zero = False
    seen = set()
    for lv in vals:
        if not isinstance(lv, Decimal) or not lv.is_finite():
            continue
        alv = abs(lv)
        if alv in seen:
            continue
        seen.add(alv)
        if alv == 0:
            has_zero = True
        elif alv < 1:
            small_buckets.setdefault(alv.adjusted(), []).append(alv)
        else:
            big_buckets.setdefault(int(alv), []).append(alv)
    return (big_buckets, small_buckets, has_zero)


def _matches_decimal_quantized(target_dec: Decimal, quant: Decimal, is_pct: bool, is_wanyuan: bool, pool_index) -> bool:
    """Exact ROUND_HALF_UP / ROUND_HALF_EVEN match of target_dec against indexed Decimal pool."""
    big_buckets, small_buckets, has_zero = pool_index
    target = abs(target_dec)
    scales = [Decimal("1")]
    if is_pct:
        scales.extend([Decimal("100"), Decimal("0.01")])
    if is_wanyuan:
        scales.extend([Decimal("0.0001"), Decimal("10000")])

    half = Decimal("0.5")
    for scale in scales:
        center = target / scale
        hw = (quant * half) / scale
        lo = center - hw
        hi = center + hw
        if has_zero and lo <= 0 <= hi:
            try:
                if Decimal("0").quantize(quant, rounding=ROUND_HALF_UP) == target:
                    return True
            except InvalidOperation:
                pass

        cands = []
        if hi > 0 and lo < 1:
            if lo <= 0:
                hi_k = min(-1, hi.adjusted())
                for k, lst in small_buckets.items():
                    if k <= hi_k:
                        cands.extend(lst)
            else:
                lo_k = lo.adjusted()
                hi_k = min(-1, hi.adjusted())
                for k in range(lo_k, hi_k + 1):
                    if k in small_buckets:
                        cands.extend(small_buckets[k])
        if hi >= 1:
            lo_b = 1 if lo < 1 else int(lo)
            hi_b = int(hi)
            if hi_b - lo_b <= 24:
                for b in range(lo_b, hi_b + 1):
                    if b in big_buckets:
                        cands.extend(big_buckets[b])
            else:
                for b, lst in big_buckets.items():
                    if lo_b <= b <= hi_b:
                        cands.extend(lst)

        for alv in cands:
            scaled = alv * scale
            try:
                if scaled.quantize(quant, rounding=ROUND_HALF_UP) == target:
                    return True
                if scaled.quantize(quant, rounding=ROUND_HALF_EVEN) == target:
                    return True
            except InvalidOperation:
                continue
    return False


def _matches_ledger_decimal(num_str: str, is_pct: bool, is_wanyuan: bool, ledger_vals, pool_index=None) -> bool:
    """Exact rounded match between a displayed paper number and a ledger Decimal value."""
    try:
        target = Decimal(num_str)
    except InvalidOperation:
        return True
    dec_places = len(num_str.split(".")[1]) if "." in num_str else 0
    quant = Decimal(10) ** (-dec_places) if dec_places > 0 else Decimal("1")
    idx = pool_index if pool_index is not None else _build_decimal_pool_index(ledger_vals)
    return _matches_decimal_quantized(target, quant, is_pct, is_wanyuan, idx)


def _normalize_numeric_prose(text: str) -> str:
    """Normalize LaTeX wrappers, spaces, dates, chemical subscripts, and dimensions before numeric audit."""
    s = text
    for _ in range(2):
        s = re.sub(r"\\(?:textbf|emph|mathrm|text|bm|mathbf|makecell)\{([^{}]*)\}", r"\1", s)
        s = re.sub(r"\\multicolumn\{[^}]*\}\{[^}]*\}\{([^{}]*)\}", r"\1", s)
    s = re.sub(r"\\[,; ]|~", "", s)
    s = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", s)
    s = re.sub(r"(?<=\d) (?=\d{3}(?!\d))", "", s)
    # Strip ISO/slash dates (YYYY-MM-DD or YYYY/MM)
    s = re.sub(r"\b\d{4}[-/]\d{1,2}(?:[-/]\d{1,2})?\b", " ", s)
    # Strip chemical & pollutant formula subscripts (PM_{2.5}, C_4, NO_2, SO_2, O_3, ...)
    s = CHEM_SUB_RE.sub(" ", s)
    # Strip matrix/grid dimensions (e.g. 2x2, 3\times 4) without touching scientific notation (\times 10^...)
    s = re.sub(r"\b\d+\s*(?:\\times|×|[xX])\s*(?!10\^)\d+\b", " ", s)
    return s


def _extract_numeric_tokens_for_audit(
    text: str,
    is_table_cell: bool = False,
    ctx_is_pct: bool = False,
    ctx_is_wanyuan: bool = False,
):
    """Extract (display_token, target_dec, quant, is_pct, is_wanyuan) skipping non-metric numbers."""
    s = _normalize_numeric_prose(text)
    tokens = []
    yr_max = 2000 + 35

    # 1. Scientific notation (\times 10^{...} and e/E notation) parsed holistically FIRST
    for pat in (SCI_TEX_RE, SCI_E_RE):
        for m in pat.finditer(s):
            m_str, e_str = m.group(1), m.group(2)
            try:
                target = Decimal(f"{m_str}e{e_str}")
                if not target.is_finite():
                    continue
                m_dec = len(m_str.split(".")[1]) if "." in m_str else 0
                quant = Decimal(10) ** (int(e_str) - m_dec)
                disp = f"{m_str}e{e_str}"
                tokens.append((disp, target, quant, False, False))
            except (InvalidOperation, ValueError):
                continue
        s = pat.sub(" ", s)

    # 2. Standard decimal / integer / percentage / wanyuan values
    for m in re.finditer(r"(?<![A-Za-z0-9_.\^])([+-]?\d+(?:\.\d+)?)(\s*(?:\\%|%|万元))?", s):
        ns_signed = m.group(1)
        ns = ns_signed.lstrip("+-")
        tail = m.group(2) or ""
        has_pct_lit = "%" in tail
        has_wy_lit = "万元" in tail
        is_int = "." not in ns

        # Exclude 4-digit calendar years (1990..yr_max) when plain integers
        if is_int and not has_pct_lit and not has_wy_lit:
            iv = int(ns)
            if 1990 <= iv <= yr_max:
                continue
            if is_table_cell and iv <= 100:
                continue
            if len(ns) < 4:
                continue

        # Exclude statistical confidence levels 95% / 99% when adjacent to CI / 置信
        if has_pct_lit and ns in ("95", "99", "95.0", "99.0"):
            ctx_win = s[max(0, m.start() - 18):min(len(s), m.end() + 18)]
            if re.search(r"CI|置信", ctx_win, re.I):
                continue

        if not is_table_cell:
            is_key_metric = ("." in ns) or has_pct_lit or has_wy_lit or (len(ns) >= 4)
            if not is_key_metric:
                continue

        try:
            target = Decimal(ns)
        except InvalidOperation:
            continue
        dp = len(ns.split(".")[1]) if "." in ns else 0
        quant = Decimal(10) ** (-dp) if dp > 0 else Decimal("1")
        disp = ns + ("%" if has_pct_lit else ("万元" if has_wy_lit else ""))
        tokens.append((disp, target, quant, has_pct_lit or ctx_is_pct, has_wy_lit or ctx_is_wanyuan))
    return tokens


def _collect_json_decimals(obj, out_list):
    """Recursively collect finite Decimal values from parsed JSON output files."""
    if isinstance(obj, bool) or obj is None:
        return
    if isinstance(obj, (int, float)):
        try:
            d = Decimal(str(obj))
            if d.is_finite():
                out_list.append(d)
        except InvalidOperation:
            pass
    elif isinstance(obj, str):
        out_list.extend(_extract_decimals_from_value(obj))
    elif isinstance(obj, list):
        for item in obj:
            _collect_json_decimals(item, out_list)
    elif isinstance(obj, dict):
        for v in obj.values():
            _collect_json_decimals(v, out_list)


def _collect_code_result_decimals(project_dirs):
    """Collect numeric outputs from 04_code/ summary .json and .csv files (<= 5 MB each)."""
    out = []
    seen_dirs = set()
    max_bytes = 5 * 1024 * 1024
    for pdir in project_dirs:
        if not pdir:
            continue
        code_dir = os.path.normpath(os.path.join(pdir, "04_code"))
        if code_dir in seen_dirs or not os.path.isdir(code_dir):
            continue
        seen_dirs.add(code_dir)
        for dp, dnames, fnames in os.walk(code_dir):
            dnames[:] = [d for d in dnames if d not in {"__pycache__", ".git", ".venv", "venv"}]
            for fn in fnames:
                ext = os.path.splitext(fn)[1].lower()
                if ext not in {".json", ".csv"}:
                    continue
                fp = os.path.join(dp, fn)
                try:
                    if os.path.getsize(fp) > max_bytes:
                        continue
                except OSError:
                    continue
                if ext == ".json":
                    try:
                        obj = json.loads(open(fp, "r", encoding="utf-8", errors="ignore").read())
                        _collect_json_decimals(obj, out)
                    except Exception:
                        continue
                elif ext == ".csv":
                    # Skip dense raw time-series / OOF prediction / curve dumps that would create accidental collisions
                    if RAW_DUMP_CSV_RE.search(fn):
                        continue
                    try:
                        with open(fp, "r", encoding="utf-8-sig", errors="ignore", newline="") as fh:
                            rows = []
                            for r_idx, row in enumerate(csv.reader(fh)):
                                if r_idx > 850:
                                    rows = None
                                    break
                                rows.append(row)
                        if rows is None:
                            continue
                        for row in rows:
                            for cell in row:
                                c = cell.strip()
                                if not c:
                                    continue
                                try:
                                    d = Decimal(c)
                                    if d.is_finite():
                                        out.append(d)
                                except InvalidOperation:
                                    out.extend(_extract_decimals_from_value(c))
                    except Exception:
                        continue
    return out


def _audit_tables_against_verified_pool(clean: str, pool_index):
    """Reverse-trace all main-body quantitative data tables against verified_ledger + 04_code outputs."""
    errors = []
    main_part = re.split(r"\\begin\{thebibliography\}|\\appendix\b|\\begin\{appendices\}", clean)[0]
    table_blocks = re.findall(r"\\begin\{table\*?\}([\s\S]*?)\\end\{table\*?\}", main_part)
    # Also capture standalone longtables outside table environments
    no_table = re.sub(r"\\begin\{table\*?\}[\s\S]*?\\end\{table\*?\}", " ", main_part)
    long_blocks = re.findall(r"\\begin\{longtable\}([\s\S]*?)\\end\{longtable\}", no_table)

    all_blocks = [(i + 1, tb, False) for i, tb in enumerate(table_blocks)] + [
        (len(table_blocks) + j + 1, lb, True) for j, lb in enumerate(long_blocks)
    ]

    per_table_unmatched = []
    total_unique_unmatched = 0
    for ti, tb, is_long in all_blocks:
        cap_m = re.search(r"\\caption\{([^}]+)\}", tb)
        cap = cap_m.group(1).strip() if cap_m else ""
        if cap and DATA_TABLE_SKIP_CAP_RE.search(cap):
            continue
        if is_long:
            body_txt = tb
        else:
            bm = re.search(r"\\begin\{tabularx?\*?\}(?:\{[^}]*\})?\{[^}]+\}([\s\S]*?)\\end\{tabularx?\*?\}", tb)
            if not bm:
                continue
            body_txt = bm.group(1)

        raw_rows = [r.strip() for r in body_txt.split(r"\\") if "&" in r]
        if len(raw_rows) < 2:
            continue
        hdr_row = raw_rows[0]
        if DATA_TABLE_SKIP_HDR_RE.search(hdr_row):
            continue
        hdr_cells = [c.strip() for c in hdr_row.split("&")]
        col_is_pct = [bool(re.search(r"%|率|占比|比例|降幅|增幅|良率|弹性", hc)) for hc in hdr_cells]
        col_is_wy = [bool(re.search(r"万元", hc)) for hc in hdr_cells]

        checked_count = 0
        unmatched_vals = []
        seen_unmatched = set()
        for row in raw_rows[1:]:
            row_c = re.sub(
                r"\\(?:topbookrule|midbookrule|botbookrule|toprule|midrule|bottomrule|cmidrule(?:\([^)]*\))?\{[^}]*\}|hline|endfirsthead|endhead|endfoot|endlastfoot)(?:\[[^\]]*\])?",
                "",
                row,
            ).strip()
            if not row_c or "&" not in row_c:
                continue
            cells = row_c.split("&")
            row_is_pct = bool(re.search(r"%|率|占比|比例|降幅|增幅|良率|弹性", cells[0]))
            row_is_wy = bool(re.search(r"万元", cells[0]))
            for ci, cell in enumerate(cells):
                c_pct = (col_is_pct[ci] if ci < len(col_is_pct) else False) or row_is_pct
                c_wy = (col_is_wy[ci] if ci < len(col_is_wy) else False) or row_is_wy
                toks = _extract_numeric_tokens_for_audit(
                    cell,
                    is_table_cell=True,
                    ctx_is_pct=c_pct,
                    ctx_is_wanyuan=c_wy,
                )
                for disp, target, quant, is_p, is_w in toks:
                    checked_count += 1
                    if not _matches_decimal_quantized(target, quant, is_p, is_w, pool_index):
                        if disp not in seen_unmatched:
                            seen_unmatched.add(disp)
                            unmatched_vals.append(disp)
        if checked_count < 2:
            continue
        if unmatched_vals:
            total_unique_unmatched += len(unmatched_vals)
            per_table_unmatched.append((ti, cap[:28], unmatched_vals))

    flagged_tables = [(ti, cap, vals) for ti, cap, vals in per_table_unmatched if len(vals) >= 2]
    if flagged_tables:
        for ti, cap, vals in flagged_tables[:6]:
            label_s = f"Table #{ti} ('{cap}')" if cap else f"Table #{ti}"
            errors.append(
                f"LEDGER_TABLE_UNVERIFIED: {label_s} has {len(vals)} value(s) not traceable to "
                f"verified_ledger.json or 04_code/ outputs (export tables from code instead of hand-typing!): {vals[:8]}"
            )
    elif total_unique_unmatched >= 3:
        brief = [f"T#{ti}:{vals[:3]}" for ti, _, vals in per_table_unmatched[:5]]
        errors.append(
            f"LEDGER_TABLE_UNVERIFIED: {total_unique_unmatched} quantitative table value(s) across "
            f"{len(per_table_unmatched)} table(s) not traceable to verified_ledger.json or 04_code/ outputs: {brief}"
        )
    return errors


def audit_verified_ledger(clean: str, tex_dir: str, ledger_path: str = ""):
    """Validate verified_ledger.json schema completeness & trace abstract + body data tables."""
    errors, warnings, stats = [], [], {}
    explicit = bool(ledger_path)
    lp = ledger_path or os.path.join(tex_dir, "verified_ledger.json")
    if not os.path.isfile(lp):
        if explicit:
            return [f"LEDGER_MISSING: Specified verified_ledger.json not found at {lp}."], warnings, stats
        return errors, warnings, stats

    try:
        data = json.load(open(lp, "r", encoding="utf-8"))
    except Exception as e:
        return [f"LEDGER_PARSE: Failed to parse {lp}: {e}"], warnings, stats

    entries = None
    if isinstance(data, list):
        entries = data
    elif isinstance(data, dict):
        for k in ("entries", "metrics", "ledger", "items"):
            if isinstance(data.get(k), list):
                entries = data[k]
                break
    if not isinstance(entries, list) or not entries:
        return [f"LEDGER_SCHEMA_INVALID: {os.path.basename(lp)} must contain a non-empty list of ledger entries."], warnings, stats

    required_fields = ("key", "value", "source_script", "kind")
    incomplete = []
    ledger_vals = []
    entry_num_groups = []
    for idx, ent in enumerate(entries, start=1):
        if not isinstance(ent, dict):
            incomplete.append(f"entry#{idx}(not-object)")
            continue
        miss = []
        for fld in required_fields:
            if fld not in ent or ent[fld] is None:
                miss.append(fld)
            elif fld != "value" and not str(ent[fld]).strip():
                miss.append(fld)
            elif fld == "value" and isinstance(ent[fld], str) and not ent[fld].strip():
                miss.append(fld)
        if miss:
            incomplete.append(f"entry#{idx}({ent.get('key', '?')}:missing {','.join(miss)})")
            continue
        nums = _extract_decimals_from_value(ent["value"])
        if nums:
            ledger_vals.extend(nums)
            entry_num_groups.append((str(ent["key"]), nums))

    stats["ledger_entries"] = len(entries)
    if incomplete:
        errors.append(
            f"LEDGER_ENTRY_INCOMPLETE: {len(incomplete)} ledger entry(ies) missing required fields "
            f"(key, value, source_script, kind): {incomplete[:5]}"
        )
    if not ledger_vals:
        return errors, warnings, stats

    ledger_index = _build_decimal_pool_index(ledger_vals)

    # Normalize full paper text (keeping scientific notation & standard numbers)
    paper_body = re.split(r"\\begin\{thebibliography\}", clean)[0]
    paper_norm = re.sub(r"\\[,; ]|~", "", paper_body)
    paper_norm = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", paper_norm)
    paper_norm = re.sub(r"(?<=\d) (?=\d{3}(?!\d))", "", paper_norm)
    paper_num_tokens = []
    for pat in (SCI_TEX_RE, SCI_E_RE):
        for m in pat.finditer(paper_norm):
            try:
                m_str, e_str = m.group(1), m.group(2)
                dv = Decimal(f"{m_str}e{e_str}")
                m_dec = len(m_str.split(".")[1]) if "." in m_str else 0
                q = Decimal(10) ** (int(e_str) - m_dec)
                paper_num_tokens.append((dv, q, False, False))
            except (InvalidOperation, ValueError):
                pass
        paper_norm = pat.sub(" ", paper_norm)
    for m in re.finditer(r"(\d+(?:\.\d+)?)(\s*(?:\\%|%|万元))?", paper_norm):
        ns = m.group(1)
        tail = m.group(2) or ""
        try:
            dv = Decimal(ns)
            dp = len(ns.split(".")[1]) if "." in ns else 0
            q = Decimal(10) ** (-dp) if dp > 0 else Decimal("1")
            paper_num_tokens.append((dv, q, "%" in tail, "万元" in tail))
        except InvalidOperation:
            pass

    matched_entries = 0
    for _, nums in entry_num_groups:
        ent_idx = _build_decimal_pool_index(nums)
        if any(_matches_decimal_quantized(dv, q, is_p, is_w, ent_idx) for dv, q, is_p, is_w in paper_num_tokens):
            matched_entries += 1
    stats["ledger_matched"] = matched_entries
    if matched_entries == 0:
        errors.append(
            "LEDGER_PAPER_DISCONNECTED: None of the numeric values in verified_ledger.json appear in the paper text."
        )
    elif len(entry_num_groups) >= 2 and matched_entries * 2 < len(entry_num_groups):
        warnings.append(
            f"LEDGER_PARTIAL_COVERAGE: Only {matched_entries}/{len(entry_num_groups)} numeric ledger entries appear in paper text."
        )

    # Trace key quantitative metrics reported in the Abstract (with sci-notation & non-metric exclusions)
    abs_m = re.search(r"\\begin\{abstract\}([\s\S]*?)\\end\{abstract\}", clean)
    if abs_m:
        unmatched_abs = []
        seen_tok = set()
        for disp, target, quant, is_p, is_w in _extract_numeric_tokens_for_audit(
            abs_m.group(1), is_table_cell=False
        ):
            if disp in seen_tok:
                continue
            seen_tok.add(disp)
            if not _matches_decimal_quantized(target, quant, is_p, is_w, ledger_index):
                unmatched_abs.append(disp)
        if unmatched_abs:
            errors.append(
                f"LEDGER_ABSTRACT_MISMATCH: Abstract key metric value(s) not traceable to verified_ledger.json: {unmatched_abs[:6]}"
            )

    # Reverse-trace ALL main-body data tables against merged verified_pool (ledger + 04_code/ JSON/CSV)
    code_vals = _collect_code_result_decimals([tex_dir, os.path.dirname(os.path.abspath(lp))])
    verified_pool_index = _build_decimal_pool_index(ledger_vals + code_vals)
    errors.extend(_audit_tables_against_verified_pool(clean, verified_pool_index))

    return errors, warnings, stats


def audit_code_private_paths(tex_dir: str):
    """Recursively scan 04_code/src/ scripts for hardcoded private/local absolute paths."""
    errors = []
    src_dir = os.path.join(tex_dir, "04_code", "src")
    if not os.path.isdir(src_dir):
        return errors
    leaks = []
    for dp, dnames, fnames in os.walk(src_dir):
        dnames[:] = [d for d in dnames if d not in {"__pycache__", ".git", ".venv", "venv"}]
        for fn in sorted(fnames):
            if os.path.splitext(fn)[1].lower() not in {".py", ".m", ".r", ".jl"}:
                continue
            fp = os.path.join(dp, fn)
            try:
                txt = open(fp, "r", encoding="utf-8", errors="ignore").read()
            except OSError:
                continue
            m = CODE_PRIVATE_PATH_RE.search(txt)
            if m:
                rel = os.path.relpath(fp, tex_dir).replace("\\", "/")
                leaks.append(f"{rel}('{m.group(0)[:36]}')")
    if leaks:
        errors.append(
            f"CODE_PRIVATE_PATH_LEAK: {len(leaks)} source file(s) in 04_code/src/ contain hardcoded private path(s): {leaks[:6]}"
        )
    return errors


def audit_code_solver_hygiene(tex_dir: str):
    """Static check on 04_code/src/*.py for solver time_limit without status/optimality inspection."""
    warnings = []
    src_dir = os.path.join(tex_dir, "04_code", "src")
    if not os.path.isdir(src_dir):
        return warnings
    unchecked = []
    for dp, dnames, fnames in os.walk(src_dir):
        dnames[:] = [d for d in dnames if d not in {"__pycache__", ".git", ".venv", "venv"}]
        for fn in sorted(fnames):
            if os.path.splitext(fn)[1].lower() != ".py":
                continue
            fp = os.path.join(dp, fn)
            try:
                raw_txt = open(fp, "r", encoding="utf-8", errors="ignore").read()
            except OSError:
                continue
            code_lines = [ln for ln in raw_txt.splitlines() if not ln.lstrip().startswith("#")]
            code_txt = "\n".join(code_lines)
            if SOLVER_TIMELIMIT_RE.search(code_txt) and not SOLVER_STATUS_CHECK_RE.search(code_txt):
                rel = os.path.relpath(fp, tex_dir).replace("\\", "/")
                unchecked.append(rel)
    if unchecked:
        warnings.append(
            f"SOLVER_UNCHECKED_TIMEOUT: {len(unchecked)} script(s) in 04_code/src/ set time_limit without checking "
            f".success/.status/optimal/TerminationCondition/LpStatus: {unchecked[:6]}"
        )
    return warnings


def audit_code_skill_dependencies(tex_dir: str):
    """Scan 04_code/**/*.py (skipping drafts/) for external Skill dependencies or internal workflow tags."""
    errors = []
    code_dir = os.path.join(tex_dir, "04_code")
    if not os.path.isdir(code_dir):
        return errors
    skip_dirs = {"drafts", "__pycache__", ".git", ".venv", "venv"}
    hits = []
    for dp, dnames, fnames in os.walk(code_dir):
        dnames[:] = [d for d in sorted(dnames) if d not in skip_dirs]
        for fn in sorted(fnames):
            if os.path.splitext(fn)[1].lower() != ".py":
                continue
            fp = os.path.join(dp, fn)
            rel = os.path.relpath(fp, tex_dir).replace("\\", "/")
            try:
                txt = open(fp, "r", encoding="utf-8", errors="ignore").read()
            except OSError:
                continue
            matched_tags = []
            for label, pat in CODE_SKILL_DEP_PATTERNS:
                m = pat.search(rel) or pat.search(txt)
                if m:
                    matched_tags.append(f"{label}:'{m.group(0).strip()[:28]}'")
            if matched_tags:
                hits.append(f"{rel}({', '.join(matched_tags[:3])})")
    if hits:
        errors.append(
            f"CODE_SKILL_DEPENDENCY: {len(hits)} script(s) under 04_code/ reference external Skill dependencies or "
            f"internal workflow tags: {hits[:6]} "
            f"(支撑代码须脱离 Skill 独立可运行，审图/校验包装脚本请放 drafts/)."
        )
    return errors


def audit_modeling_integrity(tex_path: str, tex_dir: str, ledger_path: str = ""):
    """Run sibling verify_modeling_integrity probes (code callgraph/ablation, copied u_c, table-text counts, manifest, entity counts)."""
    errors, warnings = [], []
    mod_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "verify_modeling_integrity.py")
    if not os.path.isfile(mod_path):
        return errors, warnings
    try:
        import importlib.util

        spec = importlib.util.spec_from_file_location("_cumcm_vmi_audit", mod_path)
        if spec is None or spec.loader is None:
            return errors, warnings
        vmi = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(vmi)
        res = vmi.verify_modeling_integrity(tex_dir, tex_path=tex_path, ledger_path=ledger_path or None)
        errors.extend(res.get("errors", []))
        warnings.extend(res.get("warnings", []))
    except Exception:
        return errors, warnings
    return errors, warnings


def audit_appendix_files(clean: str, tex_dir: str):
    """Verify explicit deliverable filenames declared in appendices or supporting-material tables exist on disk."""
    errors = []
    segments = []
    for m in re.finditer(r"\\begin\{appendices\}([\s\S]*?)\\end\{appendices\}", clean):
        segments.append(m.group(1))
    app_cmd = re.search(r"\\appendix\b([\s\S]*?)(?=\\end\{document\}|\Z)", clean)
    if app_cmd:
        segments.append(app_cmd.group(1))
    for sm in re.finditer(r"\\section\*?\{[^}]*(?:附录|支撑材料)[^}]*\}([\s\S]*?)(?=\\section\*?\{|\\end\{document\}|\Z)", clean):
        segments.append(sm.group(1))
    for tm in re.finditer(r"\\begin\{(?:table\*?|longtable)\}([\s\S]*?)\\end\{(?:table\*?|longtable)\}", clean):
        blk = tm.group(1)
        cap_m = re.search(r"\\caption\{([^}]+)\}", blk)
        if cap_m and APPENDIX_TABLE_CAP_RE.search(cap_m.group(1)):
            segments.append(blk)

    if not segments:
        return errors

    raw_app = "\n".join(segments)
    raw_app = re.sub(r"\\begin\{(?:lstlisting|verbatim|thebibliography)\}(?:\[[^\]]*\])?(?:\{[^}]*\})?[\s\S]*?\\end\{(?:lstlisting|verbatim|thebibliography)\}", " ", raw_app)
    raw_app = re.sub(r"\\includegraphics(?:\[[^\]]*\])?\{[^}]*\}", " ", raw_app)
    raw_app = re.sub(r"\\(?:url|href)\{[^}]*\}", " ", raw_app)
    raw_app = re.sub(r"https?://\S+", " ", raw_app)
    raw_app = raw_app.replace(r"\_", "_").replace(r"\textunderscore{}", "_").replace(r"\textunderscore", "_")
    raw_app = re.sub(r"\\(?:allowbreak|hspace\{0pt\}|-)\b", "", raw_app)

    declared = []
    seen_decl = set()

    def _add_candidate(tok: str):
        t = tok.strip().strip("`'\".,;:()[]{}<>，。；：（）【】")
        if not t or any(ch in t for ch in "*?<>[]") or ".." in t:
            return
        t_norm = t.replace("\\", "/").lstrip("./")
        base = os.path.basename(t_norm)
        if not base or base.lower() in {"main.pdf", "main.tex"}:
            return
        stem, ext = os.path.splitext(base)
        if not stem or not re.search(r"[A-Za-z\u4e00-\u9fff]", stem):
            return
        if ext.lower() == ".m" and (ext != ".m" or len(stem) < 2):
            return
        if t_norm not in seen_decl:
            seen_decl.add(t_norm)
            declared.append(t_norm)

    # 1. Explicit \texttt / \path / \nolinkurl filenames (supports both ASCII and CJK filenames)
    for cm in re.finditer(r"\\(?:texttt|path|nolinkurl)\{([^}]+)\}", raw_app):
        for m in APPENDIX_ANY_FILE_RE.finditer(cm.group(1)):
            _add_candidate(m.group(1))

    # 2. Filenames inside appendix tables (supports both ASCII and CJK filenames in cells)
    for tb in re.findall(r"\\begin\{(?:tabularx?\*?|longtable)\}(?:\{[^}]*\})?\{[^}]+\}([\s\S]*?)\\end\{(?:tabularx?\*?|longtable)\}", raw_app):
        for row in tb.split(r"\\"):
            for cell in row.split("&"):
                c_txt = re.sub(r"\\(?:textbf|emph|mathrm|text|texttt|path)\{([^{}]*)\}", r"\1", cell).strip()
                for m in APPENDIX_ANY_FILE_RE.finditer(c_txt):
                    _add_candidate(m.group(1))

    # 3. Bare ASCII filenames in appendix prose/lists
    for m in APPENDIX_ASCII_FILE_RE.finditer(raw_app):
        _add_candidate(m.group(1))

    if not declared:
        return errors

    existing_rel = set()
    existing_base = set()
    skip_dirs = {".git", "__pycache__", ".venv", "venv"}
    for dp, dnames, fnames in os.walk(tex_dir):
        dnames[:] = [d for d in dnames if d not in skip_dirs]
        for fn in fnames:
            rel = os.path.relpath(os.path.join(dp, fn), tex_dir).replace("\\", "/")
            existing_rel.add(rel)
            existing_rel.add(rel.lower())
            existing_base.add(fn)
            existing_base.add(fn.lower())

    missing = []
    for item in declared:
        base = os.path.basename(item)
        if item in existing_rel or item.lower() in existing_rel or base in existing_base or base.lower() in existing_base:
            continue
        missing.append(item)

    if missing:
        errors.append(
            f"APPENDIX_FILE_MISSING: {len(missing)} deliverable file(s) declared in appendix/supporting-material "
            f"list do not exist in project directory: {missing[:8]}"
        )
    return errors


def _strip_balanced_text_cmds(math_str: str) -> str:
    """Remove \\text{...}, \\mbox{...}, \\textrm{...}, \\textbf{...}, \\label{...}, \\tag{...} with balanced braces."""
    pat = re.compile(r"\\(?:text|mbox|textrm|textbf|label|tag)(?![A-Za-z])\s*\{")
    out = []
    pos = 0
    while True:
        m = pat.search(math_str, pos)
        if not m:
            out.append(math_str[pos:])
            break
        out.append(math_str[pos:m.start()])
        depth = 0
        cur = m.end() - 1
        while cur < len(math_str):
            ch = math_str[cur]
            if ch == "{" and (cur == 0 or math_str[cur - 1] != "\\"):
                depth += 1
            elif ch == "}" and (cur == 0 or math_str[cur - 1] != "\\"):
                depth -= 1
                if depth == 0:
                    cur += 1
                    break
            cur += 1
        out.append(" ")
        pos = cur
    return "".join(out)


def _mask_braced_equation_systems(block: str) -> str:
    """Remove \\begin{cases}...\\end{cases} and \\left\\{...\\right. blocks; unwrap unbraced aligned/split."""
    skip_envs = {
        "cases", "dcases", "rcases", "numcases", "subnumcases",
        "matrix", "pmatrix", "bmatrix", "Bmatrix", "vmatrix", "Vmatrix", "smallmatrix",
    }
    unwrap_envs = {"aligned", "alignedat", "split", "gathered"}

    # Pass 1: mask skip_envs and unwrap unbraced aligned/split tags (tracking depth)
    out = []
    i = 0
    n = len(block)
    skip_depth = 0
    left_stack = []  # stack of (is_lbrace, out_start_idx)

    while i < n:
        if block.startswith(r"\begin{", i) and (i == 0 or block[i - 1] != "\\"):
            env_m = re.match(r"\\begin\{([^}]+)\}", block[i:])
            if env_m:
                env_name = env_m.group(1).strip()
                j = i + env_m.end()
                if env_name in skip_envs:
                    skip_depth += 1
                    i = j
                    continue
                if skip_depth == 0 and env_name in unwrap_envs:
                    # Skip optional [t]/[b]/[c] or {n} arg
                    while j < n and block[j] in " \t":
                        j += 1
                    if j < n and block[j] == "[":
                        k = block.find("]", j)
                        if k != -1:
                            j = k + 1
                    if env_name == "alignedat" and j < n and block[j] == "{":
                        k = block.find("}", j)
                        if k != -1:
                            j = k + 1
                    out.append(" ")
                    i = j
                    continue
        if block.startswith(r"\end{", i) and (i == 0 or block[i - 1] != "\\"):
            env_m = re.match(r"\\end\{([^}]+)\}", block[i:])
            if env_m:
                env_name = env_m.group(1).strip()
                j = i + env_m.end()
                if env_name in skip_envs:
                    skip_depth = max(0, skip_depth - 1)
                    out.append(" ")
                    i = j
                    continue
                if skip_depth == 0 and env_name in unwrap_envs:
                    out.append(" ")
                    i = j
                    continue

        if skip_depth > 0:
            i += 1
            continue

        # Track \left ... \right to mask \left\{ ... \right. (left-braced equation system)
        if re.match(r"\\left(?![A-Za-z])", block[i:]) and (i == 0 or block[i - 1] != "\\"):
            j = i + 5
            while j < n and block[j] in " \t\r\n":
                j += 1
            is_lb = False
            if block.startswith(r"\{", j):
                is_lb = True
                tok_end = j + 2
            elif re.match(r"\\lbrace(?![A-Za-z])", block[j:]):
                is_lb = True
                tok_end = j + 7
            else:
                tok_end = j + 1 if j < n else j
            left_stack.append((is_lb, len(out)))
            out.append(block[i:tok_end])
            i = tok_end
            continue

        if re.match(r"\\right(?![A-Za-z])", block[i:]) and (i == 0 or block[i - 1] != "\\"):
            j = i + 6
            while j < n and block[j] in " \t\r\n":
                j += 1
            is_dot = (j < n and block[j] == ".")
            if block.startswith(r"\}", j):
                tok_end = j + 2
            elif re.match(r"\\rbrace(?![A-Za-z])", block[j:]):
                tok_end = j + 7
            else:
                tok_end = j + 1 if j < n else j
            if left_stack:
                was_lb, start_out_idx = left_stack.pop()
                if was_lb and is_dot:
                    del out[start_out_idx:]
                    out.append(" ")
                    i = tok_end
                    continue
            out.append(block[i:tok_end])
            i = tok_end
            continue

        out.append(block[i])
        i += 1

    return "".join(out)


def _split_top_level_math_lines(block: str):
    """Split a display math block into lines on top-level \\\\ (ignoring \\\\ inside braces)."""
    lines = []
    buf = []
    brace_d = 0
    i = 0
    n = len(block)
    while i < n:
        ch = block[i]
        esc = (i > 0 and block[i - 1] == "\\")
        if ch == "{" and not esc:
            brace_d += 1
            buf.append(ch)
            i += 1
            continue
        if ch == "}" and not esc:
            brace_d = max(0, brace_d - 1)
            buf.append(ch)
            i += 1
            continue
        if brace_d == 0 and block.startswith(r"\\", i) and not esc:
            i += 2
            if i < n and block[i] == "*":
                i += 1
            j = i
            while j < n and block[j] in " \t":
                j += 1
            if j < n and block[j] == "[":
                k = block.find("]", j)
                if k != -1:
                    i = k + 1
            lines.append("".join(buf))
            buf = []
            continue
        buf.append(ch)
        i += 1
    if buf:
        lines.append("".join(buf))
    return lines


def _split_top_level_commas_math(line: str):
    """Split a math line on top-level commas (outside braces/parens/brackets/\\left...\\right)."""
    parts = []
    buf = []
    brace_d = paren_d = brack_d = esc_brace_d = left_d = 0
    i = 0
    n = len(line)
    while i < n:
        esc = (i > 0 and line[i - 1] == "\\")
        if re.match(r"\\left(?![A-Za-z])", line[i:]) and not esc:
            left_d += 1
            buf.append(r"\left")
            i += 5
            continue
        if re.match(r"\\right(?![A-Za-z])", line[i:]) and not esc:
            left_d = max(0, left_d - 1)
            buf.append(r"\right")
            i += 6
            continue
        if line.startswith(r"\{", i) and not esc:
            esc_brace_d += 1
            buf.append(r"\{")
            i += 2
            continue
        if line.startswith(r"\}", i) and not esc:
            esc_brace_d = max(0, esc_brace_d - 1)
            buf.append(r"\}")
            i += 2
            continue
        ch = line[i]
        if not esc:
            if ch == "{":
                brace_d += 1
            elif ch == "}":
                brace_d = max(0, brace_d - 1)
            elif ch == "(":
                paren_d += 1
            elif ch == ")":
                paren_d = max(0, paren_d - 1)
            elif ch == "[":
                brack_d += 1
            elif ch == "]":
                brack_d = max(0, brack_d - 1)
            elif ch in (",", "，") and (brace_d == paren_d == brack_d == esc_brace_d == left_d == 0):
                parts.append("".join(buf))
                buf = []
                i += 1
                continue
        buf.append(ch)
        i += 1
    parts.append("".join(buf))
    return parts


def _split_first_top_level_relation(frag: str):
    """Return (lhs, rhs) split at the first top-level relational operator, or None if none."""
    rel_cmd_re = re.compile(r"\\(?:leq|geq|leqslant|geqslant|le|ge|approx|equiv)(?![A-Za-z])")
    brace_d = paren_d = brack_d = esc_brace_d = left_d = 0
    i = 0
    n = len(frag)
    while i < n:
        esc = (i > 0 and frag[i - 1] == "\\")
        if re.match(r"\\left(?![A-Za-z])", frag[i:]) and not esc:
            left_d += 1
            i += 5
            continue
        if re.match(r"\\right(?![A-Za-z])", frag[i:]) and not esc:
            left_d = max(0, left_d - 1)
            i += 6
            continue
        if frag.startswith(r"\{", i) and not esc:
            esc_brace_d += 1
            i += 2
            continue
        if frag.startswith(r"\}", i) and not esc:
            esc_brace_d = max(0, esc_brace_d - 1)
            i += 2
            continue
        ch = frag[i]
        if not esc:
            if ch == "{":
                brace_d += 1
                i += 1
                continue
            if ch == "}":
                brace_d = max(0, brace_d - 1)
                i += 1
                continue
            if ch == "(":
                paren_d += 1
                i += 1
                continue
            if ch == ")":
                paren_d = max(0, paren_d - 1)
                i += 1
                continue
            if ch == "[":
                brack_d += 1
                i += 1
                continue
            if ch == "]":
                brack_d = max(0, brack_d - 1)
                i += 1
                continue
            if brace_d == paren_d == brack_d == esc_brace_d == left_d == 0:
                if ch in ("=", "<", ">"):
                    return frag[:i].strip(), frag[i + 1:].strip()
                m_rel = rel_cmd_re.match(frag, i)
                if m_rel:
                    return frag[:i].strip(), frag[m_rel.end():].strip()
        i += 1
    return None


def _side_has_expr_structure(side: str) -> bool:
    """Return True if an equation side contains arithmetic, calculus, or function structure."""
    s = side.strip()
    if not s:
        return False
    # Pure optionally signed number -> constant, not expression structure
    if re.fullmatch(r"[+-]?\s*\d+(?:\.\d+)?", s):
        return False
    # Calculus / algebraic / function constructs
    if re.search(
        r"\\(?:frac|dfrac|tfrac|sum|prod|int|iint|iiint|oint|partial|dot|ddot|nabla|sqrt|times|cdot|sin|cos|tan|exp|ln|log|max|min)(?![A-Za-z])",
        s,
    ):
        return True
    if any(ch in s for ch in ("*", "/", "^", "(")):
        return True
    # Strip braced subscripts before checking +/- so index shifts like a_{i-1} = 0 are not misclassified
    s_no_sub = re.sub(r"_\{(?:[^{}]|\{[^{}]*\})*\}", "", s).strip()
    if re.fullmatch(r"[+-]?\s*\d+(?:\.\d+)?", s_no_sub):
        return False
    # Any '+' (except lone leading unary '+') or binary '-' (after position 0)
    if "+" in s_no_sub.lstrip("+"):
        return True
    if "-" in s_no_sub[1:]:
        return True
    return False


def audit_comma_packed_equations(main_part: str):
    """Warn when a non-braced display-math line packs >= 2 substantive equations separated by commas."""
    warnings = []
    src = re.sub(
        r"\\begin\{(?:lstlisting|verbatim)\}(?:\[[^\]]*\])?[\s\S]*?\\end\{(?:lstlisting|verbatim)\}",
        " ",
        main_part,
    )
    disp_blocks = []
    for env in ("equation", "equation*", "align", "align*", "gather", "gather*", "multline", "multline*"):
        for m in re.finditer(rf"\\begin\{{{re.escape(env)}\}}([\s\S]*?)\\end\{{{re.escape(env)}\}}", src):
            disp_blocks.append(m.group(1))
    for m in re.finditer(r"\\\[([\s\S]*?)\\\]", src):
        disp_blocks.append(m.group(1))
    for m in re.finditer(r"\$\$([\s\S]*?)\$\$", src):
        disp_blocks.append(m.group(1))

    packed_hits = []
    for blk in disp_blocks:
        unbraced = _mask_braced_equation_systems(blk)
        for raw_ln in _split_top_level_math_lines(unbraced):
            ln = _strip_balanced_text_cmds(raw_ln)
            ln = re.sub(r"\\(?:qquad|quad|nonumber|notag|displaystyle|textstyle)\b", " ", ln)
            ln = re.sub(r"\\[,;:! ]", " ", ln)
            ln = re.sub(r"(?<!\\)&", " ", ln)
            ln = re.sub(r"\s+", " ", ln).strip()
            if not ln or ("," not in ln and "，" not in ln):
                continue
            frags = _split_top_level_commas_math(ln)
            substantive = 0
            for frag in frags:
                f = frag.strip()
                if not f:
                    continue
                rel_split = _split_first_top_level_relation(f)
                if rel_split is None:
                    continue
                lhs, rhs = rel_split
                if not lhs or not rhs:
                    continue
                if _side_has_expr_structure(lhs) or _side_has_expr_structure(rhs):
                    substantive += 1
            if substantive >= 2:
                packed_hits.append(ln[:60])

    if packed_hits:
        warnings.append(
            f"EQ_COMMA_PACKED: {len(packed_hits)} non-braced display-math line(s) pack >= 2 substantive equations "
            f"separated by commas (wrap coupled equations in \\left\\{{\\begin{{aligned}}...\\end{{aligned}}\\right. "
            f"or \\begin{{cases}}...\\end{{cases}}): {packed_hits[:4]}"
        )
    return warnings


def audit_equations_and_appendix(clean: str, raw_expanded: str = ""):
    """Check numbered equation label/citation consistency and appendix code compliance."""
    errors, warnings = [], []
    # 1. Numbered equation/align/gather environments before appendix & bibliography
    main_part = re.split(r"\\begin\{thebibliography\}|\\appendix\b|\\begin\{appendices\}", clean)[0]
    all_refs = set()
    for m in re.finditer(r"\\(?:eqref|ref|cref|Cref)\{([^}]+)\}", main_part):
        for part in m.group(1).split(","):
            if part.strip():
                all_refs.add(part.strip())

    unlabeled_eqs = 0
    orphan_eq_labels = []
    for env in ("equation", "align", "gather"):
        for blk in re.findall(rf"\\begin\{{{env}\}}([\s\S]*?)\\end\{{{env}\}}", main_part):
            eq_labels = re.findall(r"\\label\{([^}]+)\}", blk)
            if not eq_labels:
                if not re.search(r"\\(?:nonumber|notag)\b", blk):
                    unlabeled_eqs += 1
            else:
                for lb in eq_labels:
                    lbs = lb.strip()
                    if lbs and lbs not in all_refs:
                        orphan_eq_labels.append(lbs)
    if unlabeled_eqs:
        warnings.append(
            f"EQ_NO_LABEL: {unlabeled_eqs} numbered equation/align environment(s) lack \\label{{eq:...}}."
        )
    if orphan_eq_labels:
        warnings.append(
            f"ORPHAN_EQ: {len(orphan_eq_labels)} numbered equation label(s) never cited via \\eqref/\\ref/\\cref: {orphan_eq_labels[:5]}"
        )

    # 1b. Comma-packed multi-equation line check (outside \begin{cases} and \left\{...\right.)
    warnings.extend(audit_comma_packed_equations(main_part))

    # 2. Appendix & code listing compliance (use raw_expanded so MATLAB '%' comments inside lstlisting are preserved)
    src_for_code = raw_expanded or clean
    local_path_re = re.compile(
        r"(?:[A-Za-z]:[/\\]+Us" r"ers[/\\]+|/Us" r"ers/[A-Za-z0-9_.-]+/|/ho" r"me/[A-Za-z0-9_.-]+/)",
        re.I,
    )
    author_tag_re = re.compile(
        r"(?:@author\b|\bAuthor\s*[:：]|作者\s*[:：]|姓名\s*[:：]|学校\s*[:：]|队号\s*[:：]|学号\s*[:：])\s*[^\s\n,;]{2,}",
        re.I,
    )
    trunc_re = re.compile(
        r"(?:此处省略|以下省略|中间省略|代码略|[#%]\s*\.\.\.\s*略|[#%]\s*略\s*$|\.\.\.\s*（?省略)",
        re.M,
    )
    support_ptr_re = re.compile(r"(?:支撑材料|完整代码|完整程序|完整脚本|详见[^\n]{0,20}\.(?:py|m|cpp|jl|R))")

    code_spans = list(re.finditer(r"\\begin\{(lstlisting|verbatim)\}(?:\[[^\]]*\])?([\s\S]*?)\\end\{\1\}", src_for_code))
    privacy_reported = False
    for cm in code_spans:
        blk = cm.group(2)
        for pat in PRIVACY_PATTERNS + [author_tag_re, local_path_re]:
            pm = pat.search(blk)
            if pm:
                errors.append(
                    f"APPENDIX_PRIVACY_LEAK: Identifying info or local path leaked inside code listing: '{pm.group(0)[:45]}'"
                )
                privacy_reported = True
                break
        if trunc_re.search(blk):
            # Restrict pointer check to the listing itself + immediate same-section intro (never cross \section/\aideclaration)
            pre_raw = src_for_code[max(0, cm.start() - 180):cm.start()]
            pre_same_sec = re.split(r"\\(?:section|subsection|aideclaration|begin\{thebibliography\})", pre_raw)[-1]
            post_raw = src_for_code[cm.end():min(len(src_for_code), cm.end() + 140)]
            post_same_sec = re.split(r"\\(?:section|subsection|aideclaration|begin\{thebibliography\})", post_raw)[0]
            if not support_ptr_re.search(pre_same_sec + "\n" + blk + "\n" + post_same_sec):
                warnings.append(
                    "APPENDIX_CODE_TRUNCATED: Code listing contains unexplained truncation ('省略/略') without pointing to full script in supporting materials."
                )

    app_m = re.search(r"(?:\\appendix\b|\\begin\{appendices\})([\s\S]*)$", clean)
    if app_m and not privacy_reported:
        app_txt = app_m.group(1)
        for pat in PRIVACY_PATTERNS + [author_tag_re, local_path_re]:
            pm = pat.search(app_txt)
            if pm:
                errors.append(
                    f"APPENDIX_PRIVACY_LEAK: Identifying info or local path leaked in appendix section: '{pm.group(0)[:45]}'"
                )
                break

    return errors, warnings


def strip_math_and_commands(text: str) -> str:
    s = re.sub(r"\$\$[\s\S]*?\$\$", " ", text)
    s = re.sub(r"\\begin\{(?:equation|align|gather|multline)\*?\}[\s\S]*?\\end\{(?:equation|align|gather|multline)\*?\}", " ", s)
    s = re.sub(r"\\begin\{lstlisting\}[\s\S]*?\\end\{lstlisting\}", " ", s)
    s = re.sub(r"\$[^$\n]+\$", " ", s)
    s = re.sub(r"\\(?:label|ref|cref|eqref|cite|upcite|supercite|includegraphics|url|href|bibitem|usepackage|documentclass|graphicspath|texttt)\{[^}]*\}", " ", s)
    return s


def _parse_latex_num(cell: str):
    s = re.sub(r"\\textbf\{([^}]*)\}", r"\1", cell)
    s = re.sub(r"\\[,; ]|\$|\\|%|\s|,", "", s).strip()
    if not s or not PURE_NUM_RE.match(s):
        return None
    core = s[:-1] if s.endswith("%") else s
    dec = len(core.split(".")[1]) if "." in core else 0
    return (core, dec, s.endswith("%"))


def _extract_math_fragments(tex: str):
    frags = []
    frags.extend(re.findall(r"\$([^$\n]+)\$", tex))
    for env in ("equation", "equation*", "align", "align*", "gather", "gather*", "multline", "multline*"):
        frags.extend(re.findall(rf"\\begin\{{{re.escape(env)}\}}([\s\S]*?)\\end\{{{re.escape(env)}\}}", tex))
    return frags


def _normalize_sym(raw: str) -> str:
    s = raw.strip()
    s = re.sub(r"\\(?:bm|mathbf|boldsymbol|vec|hat|bar|tilde)\{([^}]+)\}", r"\1", s)
    s = re.sub(r"\s+", "", s)
    return s


def _extract_symbol_bases(math_str: str):
    """Extract canonical symbol identifiers (base + optional subscript, e.g., E_y, \\eta_i, \\mathcal{A}_t, v_{b,in})."""
    cleaned = math_str
    # Strip structural LaTeX environments and cross-ref arguments that are not math variables
    cleaned = re.sub(r"\\(?:begin|end)\{[^}]*\}(?:\[[^\]]*\])?(?:\{[^}]*\})?", " ", cleaned)
    cleaned = re.sub(r"\\(?:label|ref|eqref|tag|cite|color|textcolor|hspace|vspace)\{[^}]*\}", " ", cleaned)
    # Strip literal enumerated uppercase category sets like \{A, B, C\} so they do not become bare variables
    cleaned = re.sub(r"\\\{\s*[A-Z](?:\s*,\s*[A-Z]){1,5}\s*\\\}", " ", cleaned)
    # Normalize whitespace inside \mathcal{A} / \mathbb{R} while keeping them as holistic symbols (not bare A/R)
    cleaned = re.sub(r"\\(mathcal|mathbb)\{\s*([A-Z])\s*\}", r"\\\1{\2}", cleaned)

    # Normalize compound braced subscripts (e.g., v_{b,\mathrm{in}} -> v_{b,in}, v_{d,\max} -> v_{d,max}) BEFORE stripping \mathrm
    # Preserve relation operators inside \sum_{q \neq p} so summation index variables remain visible
    def _norm_braced_sub(m):
        inner = m.group(1)
        if re.search(r"\\(?:neq|ne|in|notin|le|leq|ge|geq|subset|subseteq)\b|[=<>]", inner):
            return "_{" + inner + "}"
        inner = re.sub(r"\\(?:text|mathrm|operatorname|mathbf)\{([A-Za-z0-9,._ -]+)\}", r"\1", inner)
        inner = re.sub(r"\\([A-Za-z]+)", r"\1", inner)
        inner = re.sub(r"\s+", "", inner)
        return "_{" + inner + "}"

    cleaned = re.sub(r"_\{((?:[^{}]|\{[^{}]*\})+)\}", _norm_braced_sub, cleaned)

    # Unwrap single-variable style wrappers WITHOUT inserting trailing space before _ or ^ (prevents detaching subscripts!)
    cleaned = re.sub(
        rf"\\(?:bm|mathbf|boldsymbol|vec|hat|bar|tilde|overline|underline|dot|ddot|check|breve)\{{\s*([A-Za-z]|\\(?:{GREEK_CMDS}))\s*\}}(?=[_^])",
        r" \1",
        cleaned,
    )
    cleaned = re.sub(
        rf"\\(?:bm|mathbf|boldsymbol|vec|hat|bar|tilde|overline|underline|dot|ddot|check|breve)\{{\s*([A-Za-z]|\\(?:{GREEK_CMDS}))\s*\}}",
        r" \1 ",
        cleaned,
    )
    # Strip standalone upright words/units (\mathrm{kWh}, \text{万元}, \operatorname{min}), physical degree °C, and goodness-of-fit R^2
    cleaned = re.sub(r"\^\s*\{?\s*\\circ\s*\}?\s*(?:\\(?:mathrm|text)\{)?\s*[CFK]\s*\}?", " ", cleaned)
    cleaned = re.sub(r"(?<![A-Za-z\\])R\s*\^\s*\{?\s*2\s*\}?(?:_\{\\?(?:text|mathrm)?\{?[A-Za-z]+\}?\})?", " ", cleaned)
    cleaned = re.sub(r"\\(?:text|mathrm|operatorname|mathbf)\{[^}]*\}", " ", cleaned)
    # Remove emptied superscripts (e.g., ^{ }) and reorder superscript-before-subscript so base stays attached to _{...}
    cleaned = re.sub(r"\^\{\s*\}", "", cleaned)
    cleaned = re.sub(r"(\^(?:\{[^{}]*\}|[0-9*+'\\-]+))(_(?:\{[^{}]*\}|[A-Za-z0-9]))", r"\2\1", cleaned)
    # Strip optimization 's.t.' and non-Greek/non-mathcal/non-mathbb LaTeX operator commands
    cleaned = re.sub(r"\bs\s*\.\s*t\s*\.", " ", cleaned)
    cleaned = re.sub(
        rf"\\(?!(?:{GREEK_CMDS})(?![A-Za-z])|(?:mathcal|mathbb)\{{[A-Z]\}})[A-Za-z]+",
        " ",
        cleaned,
    )
    # Match holistic \mathcal{X}/\mathbb{X}, Greek command, OR standalone single Latin variable, optionally with subscript
    pat = re.compile(
        rf"(\\(?:mathcal|mathbb)\{{[A-Z]\}}|\\(?:{GREEK_CMDS})(?![A-Za-z])|(?<![A-Za-z\\])[A-Za-z](?![A-Za-z]))(?:_(\{{[^}}]+\}}|[A-Za-z0-9]))?"
    )
    out = []
    for m in pat.finditer(cleaned):
        base = m.group(1)
        sub = m.group(2) or ""
        if sub:
            sub_clean = sub.strip("{}")
            out.append((f"{base}_{sub_clean}", base))
        else:
            out.append((base, base))
    return out


def audit_symbols_bidirectional(body_only: str):
    """Bidirectional check between Symbol Table and body equations."""
    errors, warnings = [], []
    sec_m = re.search(r"\\section\{[^}]*符号[^}]*\}([\s\S]*?)(?=\\section\{|\Z)", body_only)
    if not sec_m:
        return errors, warnings
    sec_txt = sec_m.group(1)
    after_sym = body_only[sec_m.end():]
    tab_m = re.search(r"\\begin\{tabularx?\}(?:\{[^}]*\})?\{[^}]+\}([\s\S]*?)\\end\{tabularx?\}", sec_txt)
    if not tab_m:
        tab_m = re.search(r"\\begin\{longtable\}\{[^}]+\}([\s\S]*?)\\end\{longtable\}", sec_txt)
    if not tab_m:
        return errors, warnings

    declared_syms = []  # list of (full_token, base_token, raw_display)
    declared_bases = set()
    declared_fulls = set()
    rows = [r.strip() for r in tab_m.group(1).split(r"\\") if "&" in r]
    sym_cols = [0]
    if rows:
        hdr_cells = [c.strip() for c in rows[0].split("&")]
        if len(hdr_cells) >= 6 and ("符号" in hdr_cells[3] or "变量" in hdr_cells[3]):
            sym_cols = [0, 3]
        elif len(hdr_cells) >= 4 and ("符号" in hdr_cells[2] or "变量" in hdr_cells[2]):
            sym_cols = [0, 2]
    for ri, row in enumerate(rows):
        if ri == 0 and ("符号" in row or "含义" in row):
            continue
        cells = [c.strip() for c in row.split("&")]
        for ci in sym_cols:
            if ci >= len(cells):
                continue
            cell = cells[ci]
            for mf in re.findall(r"\$([^$\n]+)\$", cell):
                # Split top-level comma-separated lists like $x_i, y_i$ WITHOUT splitting inside braced subscripts $v_{b,in}$
                parts = []
                buf, depth = [], 0
                for ch in mf:
                    if ch == "{":
                        depth += 1
                    elif ch == "}":
                        depth = max(0, depth - 1)
                    if ch in (",", "，") and depth == 0:
                        parts.append("".join(buf))
                        buf = []
                    else:
                        buf.append(ch)
                parts.append("".join(buf))
                for part in parts:
                    part = part.strip()
                    if not part:
                        continue
                    extracted = _extract_symbol_bases(part)
                    if extracted:
                        full_tok, base_tok = extracted[0]
                        declared_syms.append((full_tok, base_tok, part))
                        declared_fulls.add(full_tok)
                        declared_bases.add(base_tok)
                    else:
                        # Support multi-letter acronyms declared in Symbol Table (e.g., SOC_t, Bi, EVSI)
                        acr = re.match(r"^(?:\\(?:mathrm|text|mathbf)\{)?([A-Za-z]{2,8})\}?(?:_(\{[^}]+\}|[A-Za-z0-9]))?", part)
                        if acr:
                            b_acr = acr.group(1)
                            s_acr = (acr.group(2) or "").strip("{}")
                            f_acr = f"{b_acr}_{s_acr}" if s_acr else b_acr
                            declared_syms.append((f_acr, b_acr, part))
                            declared_fulls.add(f_acr)
                            declared_bases.add(b_acr)

    if not declared_syms:
        return errors, warnings

    # Scan all body equations (everything outside the symbol section)
    non_sym_body = body_only[:sec_m.start()] + "\n" + after_sym
    math_frags = _extract_math_fragments(non_sym_body)
    all_math_joined = "\n".join(math_frags)
    used_fulls = Counter()
    used_bases = Counter()
    for mf in math_frags:
        for full_tok, base_tok in _extract_symbol_bases(mf):
            used_fulls[full_tok] += 1
            used_bases[base_tok] += 1

    # 1. Symbols in table but NEVER used anywhere in body math
    unused = []
    for full_tok, base_tok, raw_disp in declared_syms:
        if used_fulls[full_tok] == 0 and used_bases[base_tok] == 0:
            if len(base_tok) >= 2 and not base_tok.startswith("\\") and re.search(rf"\b{re.escape(base_tok)}\b", all_math_joined):
                continue
            if len(base_tok) == 1 and base_tok.isalpha() and re.search(
                rf"_(?:\{{[^}}]*\b{re.escape(base_tok)}\b[^}}]*\}}|{re.escape(base_tok)}(?![A-Za-z]))",
                all_math_joined,
            ):
                continue
            unused.append(raw_disp)
    if unused:
        errors.append(f"SYM_UNUSED: {len(unused)} symbol(s) in Symbol Table never appear in body math: {unused[:5]}")

    # 2. High-frequency symbols (Greek/subscripted >= 4x, bare single-letter Latin >= 6x) missing from Symbol Table
    missing = []
    seen_miss = set()
    for full_tok, cnt in used_fulls.most_common(60):
        base_tok = full_tok.split("_")[0]
        is_greek_or_sub = ("_" in full_tok) or base_tok.startswith("\\")
        if is_greek_or_sub and cnt >= 4 and base_tok not in declared_bases and base_tok not in MATH_IGNORE_SYMS:
            if base_tok not in seen_miss:
                seen_miss.add(base_tok)
                missing.append(f"{full_tok}({cnt}x)")
    for base_tok, cnt in used_bases.most_common(50):
        min_cnt = 4 if base_tok.startswith("\\") else 6
        if cnt >= min_cnt and base_tok not in declared_bases and base_tok not in MATH_IGNORE_SYMS:
            if base_tok not in seen_miss:
                seen_miss.add(base_tok)
                missing.append(f"{base_tok}({cnt}x)")
    if missing:
        errors.append(f"SYM_MISSING: High-frequency equation symbol(s) absent from Symbol Table: {missing[:6]}")

    return errors, warnings


def _clean_notation_hdr_cell(cell: str) -> str:
    """Normalize a LaTeX table header cell to plain text for symbol-table layout auditing."""
    s = re.sub(
        r"\\(?:topbookrule|midbookrule|botbookrule|toprule|midrule|bottomrule|hline|"
        r"cmidrule(?:\([^)]*\))?\{[^}]*\}|cline\{[^}]*\}|"
        r"endfirsthead|endhead|endfoot|endlastfoot)(?:\[[^\]]*\])?",
        " ",
        cell,
    )
    for _ in range(3):
        s = re.sub(r"\\multicolumn\{[^}]*\}\{[^}]*\}\{([^{}]*)\}", r"\1", s)
        s = re.sub(r"\\(?:textbf|text|mathrm|thead|makecell|emph|mathbf|centering)\{([^{}]*)\}", r"\1", s)
    s = re.sub(r"\\[A-Za-z]+\*?", " ", s)
    s = re.sub(r"[\s${}]", "", s)
    return s


def _iter_tabular_envs_balanced(text: str, start: int = 0, end: int = -1):
    """Yield (match_start, match_end, env_name, inner_body) for tabular/tabularx/tabular*/longtable with balanced spec args."""
    if end < 0:
        end = len(text)
    begin_re = re.compile(r"\\begin\{(tabularx|tabular\*|tabular|longtable)\}")
    pos = start
    while pos < end:
        m = begin_re.search(text, pos, end)
        if not m:
            break
        env = m.group(1)
        cur = m.end()

        def _skip_ws_opt(idx: int) -> int:
            while idx < end and text[idx] in " \t\r\n":
                idx += 1
            while idx < end and text[idx] == "[":
                d = 0
                while idx < end:
                    if text[idx] == "[" and (idx == 0 or text[idx - 1] != "\\"):
                        d += 1
                    elif text[idx] == "]" and (idx == 0 or text[idx - 1] != "\\"):
                        d -= 1
                        if d == 0:
                            idx += 1
                            break
                    idx += 1
                while idx < end and text[idx] in " \t\r\n":
                    idx += 1
            return idx

        def _skip_braced(idx: int) -> int:
            if idx >= end or text[idx] != "{":
                return idx
            d = 0
            while idx < end:
                if text[idx] == "{" and (idx == 0 or text[idx - 1] != "\\"):
                    d += 1
                elif text[idx] == "}" and (idx == 0 or text[idx - 1] != "\\"):
                    d -= 1
                    if d == 0:
                        return idx + 1
                idx += 1
            return idx

        cur = _skip_ws_opt(cur)
        # tabularx and tabular* take {width} before optional [pos] and {col_spec}
        if env in ("tabularx", "tabular*"):
            cur = _skip_braced(cur)
            cur = _skip_ws_opt(cur)
        # All 4 environments take balanced {col_spec}
        cur = _skip_braced(cur)

        end_tok = rf"\end{{{env}}}"
        end_idx = text.find(end_tok, cur, end)
        if end_idx == -1:
            pos = m.end()
            continue
        yield (m.start(), end_idx + len(end_tok), env, text[cur:end_idx])
        pos = end_idx + len(end_tok)


def audit_notation_table_layout(body_only: str):
    """Block dual-column cramped symbol tables (e.g. 4-col or 6-col repeated '符号' headers)."""
    errors = []
    # 1. Collect section spans whose title contains '符号'
    sym_sec_spans = []
    sec_iter = list(re.finditer(r"\\section\*?\{([^}]+)\}", body_only))
    for idx, sm in enumerate(sec_iter):
        if "符号" in sm.group(1):
            st = sm.end()
            en = sec_iter[idx + 1].start() if idx + 1 < len(sec_iter) else len(body_only)
            sym_sec_spans.append((st, en, sm.group(1).strip()))

    notation_cap_re = re.compile(r"(?:符号说明|主要符号|常用符号|符号定义|核心符号|符号表|变量符号)")

    candidates = []  # list of (start, end, env, inner, desc)
    seen_spans = set()

    # Tables inside any '符号' section
    for st, en, sname in sym_sec_spans:
        for t_st, t_en, env, inner in _iter_tabular_envs_balanced(body_only, st, en):
            sp = (t_st, t_en)
            if sp not in seen_spans:
                seen_spans.add(sp)
                candidates.append((t_st, t_en, env, inner, f"section '{sname}'"))

    # Standalone table/longtable anywhere in body whose caption denotes a symbol table
    for bm in re.finditer(r"\\begin\{table\*?\}([\s\S]*?)\\end\{table\*?\}", body_only):
        cap_m = re.search(r"\\caption\{([^}]+)\}", bm.group(1))
        if not cap_m or not notation_cap_re.search(cap_m.group(1)):
            continue
        cap_s = cap_m.group(1).strip()[:24]
        for t_st, t_en, env, inner in _iter_tabular_envs_balanced(body_only, bm.start(), bm.end()):
            sp = (t_st, t_en)
            if sp not in seen_spans:
                seen_spans.add(sp)
                candidates.append((t_st, t_en, env, inner, f"caption '{cap_s}'"))

    for t_st, t_en, env, inner in _iter_tabular_envs_balanced(body_only, 0, len(body_only)):
        if env != "longtable":
            continue
        cap_m = re.search(r"\\caption\{([^}]+)\}", inner)
        if not cap_m or not notation_cap_re.search(cap_m.group(1)):
            continue
        sp = (t_st, t_en)
        if sp not in seen_spans:
            seen_spans.add(sp)
            candidates.append((t_st, t_en, "longtable", inner, f"caption '{cap_m.group(1).strip()[:24]}'"))

    for _, _, env, inner, desc in candidates:
        hdr_zone = inner.split(r"\endfirsthead", 1)[0] if env == "longtable" and r"\endfirsthead" in inner else inner
        # Isolate header section strictly BEFORE first \midrule / \midbookrule (or second \hline)
        if re.search(r"\\(?:midrule|midbookrule)\b", hdr_zone):
            hdr_zone = re.split(r"\\(?:midrule|midbookrule)\b", hdr_zone, maxsplit=1)[0]
        else:
            amp_idx = hdr_zone.find("&")
            if amp_idx != -1:
                hl_m = re.search(r"\\hline\b", hdr_zone[amp_idx:])
                if hl_m:
                    hdr_zone = hdr_zone[:amp_idx + hl_m.start()]
        raw_rows = re.split(r"\\\\(?:\[[^\]]*\])?", hdr_zone)
        hdr_rows = [rr for rr in raw_rows if "&" in rr][:2]
        for hr in hdr_rows:
            cells = [_clean_notation_hdr_cell(c) for c in re.split(r"(?<!\\)&", hr)]
            if len(cells) < 4:
                continue
            sym_hdr_hits = sum(
                1
                for c in cells
                if "符号" in c and not any(ex in c for ex in ("含义", "说明", "解释", "意义", "定义", "描述"))
            )
            if sym_hdr_hits >= 2:
                errors.append(
                    f"NOTATION_DUAL_COL_CRAMPED: Symbol table ({desc}) repeats '符号' header {sym_hdr_hits} times "
                    f"across {len(cells)} columns (cramped dual-column layout); switch to a single-column 3-column "
                    f"booktabs table (符号 | 含义说明 | 单位; use longtable if spanning pages)."
                )
                break
    return errors


def audit_latex_tables(clean_tex: str):
    errors, warnings = [], []
    table_blocks = re.findall(r"\\begin\{table\*?\}([\s\S]*?)\\end\{table\*?\}", clean_tex)
    long_blocks = re.findall(r"\\begin\{longtable\}([\s\S]*?)\\end\{longtable\}", clean_tex)

    for ti, tb in enumerate(table_blocks, start=1):
        cap_m = re.search(r"\\caption\{([^}]+)\}", tb)
        tab_m = re.search(r"\\begin\{tabular", tb)
        if cap_m and tab_m and cap_m.start() > tab_m.start():
            errors.append(f"TABLE_CAP_POS: Table #{ti} caption is BELOW tabular (must be ABOVE).")
        if cap_m:
            cap_txt = strip_math_and_commands(cap_m.group(1))
            cap_len = len(re.findall(r"[\u4e00-\u9fffA-Za-z0-9]", cap_txt))
            if cap_len > 26:
                warnings.append(f"CAP_TAB_LONG: Table #{ti} caption has {cap_len} chars (> 26; typical award range 8-22).")
        spec_m = re.search(r"\\begin\{tabularx?\}(?:\{[^}]*\})?\{([^}]+)\}", tb)
        if spec_m and "|" in spec_m.group(1):
            errors.append(f"TABLE_VRULE: Table #{ti} contains vertical rule '|' in column spec.")
        if not re.search(r"\\(?:toprule|topbookrule)", tb):
            warnings.append(f"TABLE_BOOKTABS: Table #{ti} does not use booktabs \\toprule/\\topbookrule.")

        body_m = re.search(r"\\begin\{tabularx?\}(?:\{[^}]*\})?\{[^}]+\}([\s\S]*?)\\end\{tabularx?\}", tb)
        if body_m:
            neg_zeros = NEG_ZERO_TABLE_RE.findall(body_m.group(1))
            if neg_zeros:
                warnings.append(
                    f"NEGATIVE_ZERO_TABLE: Table #{ti} contains signed negative zero(s) {neg_zeros[:4]} (normalize -0.0 to 0.0)."
                )
            raw_rows = [r.strip() for r in body_m.group(1).split(r"\\") if r.strip()]
            grid = []
            for rr in raw_rows:
                rr_clean = re.sub(r"\\(?:topbookrule|midbookrule|botbookrule|toprule|midrule|bottomrule|cmidrule(?:\([^)]*\))?\{[^}]*\}|hline)(?:\[[^\]]*\])?", "", rr).strip()
                if not rr_clean or rr_clean.startswith(r"\multicolumn"):
                    continue
                if "&" not in rr_clean:
                    continue
                grid.append([c.strip() for c in rr_clean.split("&")])
            if len(grid) >= 3:
                ncols = max(len(r) for r in grid)
                # Detect multi-unit / cross-dimension summary tables (e.g., mg/m^3 vs ug/m^3 rows, or (%) vs physical-unit rows)
                unit_tokens = set()
                for uname, upat in (
                    ("mg/m", r"(?<![a-zA-Z\\])mg\s*/\s*m"),
                    ("ug/m", r"(?:\\mu\s*g|μg|ug)\s*/\s*m"),
                    ("g/m", r"(?<![a-zA-Z\\mμu])g\s*/\s*m"),
                    ("degC", r"(?:°C|\\circ\s*(?:\\mathrm\{)?C)"),
                    ("cm/min", r"cm\s*/\s*min"),
                    ("m/s", r"(?<![a-zA-Z])m\s*/\s*s"),
                    ("r/min", r"r\s*/\s*min|rpm"),
                    ("rad/ms", r"rad\s*/\s*m?s"),
                    ("MPa", r"\b[Mk]?Pa\b"),
                    ("kWh", r"\bkWh\b"),
                    ("wanyuan", r"万元"),
                ):
                    if re.search(upat, tb):
                        unit_tokens.add(uname)
                first_col_cells = [row[0] for row in grid[1:] if row]
                has_pct_row = any(re.search(r"%|（%|\(%", fc) for fc in first_col_cells)
                has_nonpct_stat_row = any(
                    not re.search(r"%|（%|\(%", fc) and re.search(r"均值|标准差|RMSE|MAE|残差|误差|温度|压力|速度", fc)
                    for fc in first_col_cells
                )
                has_multi_pollutant_units = (
                    any(re.search(r"(?:^|[^A-Za-z])CO(?:[^A-Za-z0-9]|$)", fc) for fc in first_col_cells)
                    and any(re.search(r"PM\}?_?\{?2\.5|PM\}?_?\{?10|NO\}?_?\{?2|SO\}?_?\{?2|O\}?_?\{?3", fc) for fc in first_col_cells)
                )
                table_multi_dim = (len(unit_tokens) >= 2) or (has_pct_row and has_nonpct_stat_row) or has_multi_pollutant_units

                slash_cells = 0
                for row in grid[1:]:
                    for cell in row:
                        if re.search(r"\d\s*/\s*\d", cell) and not re.search(r"(?:202\d/\d|\d+/\d+\s*$)", cell):
                            slash_cells += 1
                if slash_cells >= 3:
                    warnings.append(f"TABLE_SLASH_SMASH: Table #{ti} has {slash_cells} multi-number '/' smashed cells (use separate columns).")
                for ci in range(1, ncols):
                    decs = set()
                    has_yuan, has_wanyuan = False, False
                    for row in grid[1:]:
                        if ci >= len(row):
                            continue
                        cell = row[ci]
                        if "万元" in cell:
                            has_wanyuan = True
                        elif "元" in cell and "万元" not in cell and "/kWh" not in cell:
                            has_yuan = True
                        pn = _parse_latex_num(cell)
                        if pn and pn[1] > 0:
                            decs.add(pn[1])
                    if has_yuan and has_wanyuan:
                        warnings.append(f"TABLE_MIXED_UNIT: Table #{ti} col {ci+1} mixes '元' and '万元'.")
                    if len(decs) > 1 and not table_multi_dim:
                        warnings.append(f"TABLE_DEC_MIX: Table #{ti} col {ci+1} mixes decimal precisions {sorted(decs)}.")

    for li, lb in enumerate(long_blocks, start=len(table_blocks) + 1):
        lb_body = re.sub(r"\\caption\{[^}]*\}", " ", lb)
        neg_zeros = NEG_ZERO_TABLE_RE.findall(lb_body)
        if neg_zeros:
            warnings.append(
                f"NEGATIVE_ZERO_TABLE: Longtable #{li} contains signed negative zero(s) {neg_zeros[:4]} (normalize -0.0 to 0.0)."
            )

    return errors, warnings, len(table_blocks) + len(long_blocks)


def audit_refs_ledger(clean: str, tex_dir: str, refs_ledger_path: str = ""):
    errors = []
    bib_m = re.search(r"\\begin\{thebibliography\}\{[^}]*\}([\s\S]*?)\\end\{thebibliography\}", clean)
    if not bib_m:
        return errors
    items = re.findall(r"\\bibitem(?:\[[^\]]*\])?\{([^}]+)\}([\s\S]*?)(?=\\bibitem|\Z)", bib_m.group(1))
    if not items:
        return errors
    ledger_p = refs_ledger_path or os.path.join(tex_dir, "verified_refs.json")
    if not os.path.isfile(ledger_p):
        return [f"REF_LEDGER_MISSING: Paper has {len(items)} \\bibitem(s) but verified_refs.json not found at {ledger_p}."]
    try:
        data = json.load(open(ledger_p, "r", encoding="utf-8"))
        entries = data.get("references", data) if isinstance(data, dict) else data
    except Exception as e:
        return [f"REF_LEDGER_PARSE: Failed to parse {ledger_p}: {e}"]

    verified_keys = set()
    verified_tokens = []
    for item in entries:
        if isinstance(item, dict):
            if item.get("key"):
                verified_keys.add(str(item["key"]).strip())
            toks = [str(item.get(k, "")).strip() for k in ("title", "author", "year", "raw") if item.get(k)]
            verified_tokens.append(toks)
        elif isinstance(item, str):
            verified_tokens.append([item.strip()])

    for key, text in items:
        key_s = key.strip()
        txt_s = re.sub(r"\s+", " ", text).strip()
        if key_s in verified_keys:
            continue
        matched = False
        for toks in verified_tokens:
            for tok in toks:
                if len(tok) >= 4 and tok.lower() in txt_s.lower():
                    matched = True
                    break
            if matched:
                break
        if not matched:
            errors.append(f"REF_UNVERIFIED: Reference '{key_s}' ('{txt_s[:45]}...') not found in {os.path.basename(ledger_p)} (never fabricate references!).")
    return errors


def audit_figure_sources_and_editable(
    inc_paths,
    tex_dir: str,
    fig_sources_path: str = "",
    require_editable: bool = False,
    allow_auto_figure: bool = False,
):
    errors = []
    if not inc_paths:
        return errors
    src_p = fig_sources_path or os.path.join(tex_dir, "figure_sources.json")
    src_map = {}
    if os.path.isfile(src_p):
        try:
            raw = json.load(open(src_p, "r", encoding="utf-8"))
            items = raw.get("figures", raw) if isinstance(raw, dict) else raw
            for it in items:
                if isinstance(it, dict) and it.get("stem"):
                    src_map[it["stem"].strip()] = it
        except Exception as e:
            errors.append(f"FIG_SOURCE_PARSE: Failed to parse {src_p}: {e}")
    else:
        errors.append(f"FIG_SOURCE_LEDGER_MISSING: Paper includes {len(inc_paths)} figure(s) but figure_sources.json not found at {src_p}.")

    VALID_TYPES = {"problem_stem", "real_photo", "real_map", "literature_fig", "data_plot", "vector_schematic", "annotated_external"}
    SELF_MADE_TYPES = {"data_plot", "vector_schematic", "annotated_external"}
    EXTERNAL_TYPES = {"problem_stem", "real_photo", "real_map", "literature_fig", "annotated_external"}

    def _find_editable(stem: str, ext: str) -> str:
        candidates = [
            os.path.join(tex_dir, "figures", "editable", f"{stem}.{ext}"),
            os.path.join(tex_dir, "figures", stem, "editable", f"{stem}.{ext}"),
            os.path.join(tex_dir, "editable", f"{stem}.{ext}"),
        ]
        for c in candidates:
            if os.path.isfile(c):
                return c
        fig_root = os.path.join(tex_dir, "figures")
        if os.path.isdir(fig_root):
            for dp, _, fns in os.walk(fig_root):
                if os.path.basename(dp).lower() == "editable" and f"{stem}.{ext}" in fns:
                    return os.path.join(dp, f"{stem}.{ext}")
        return ""

    def _audit_pptx_true_editability(pptx_path: str, stem: str, ftype: str):
        """Verify PPTX contains native editable charts/tables/shapes rather than a pasted raster PNG."""
        try:
            from pptx import Presentation
            from pptx.enum.shapes import MSO_SHAPE_TYPE
        except Exception as e:
            return [f"FIG_PPTX_CHECK_FAIL: Cannot import python-pptx to verify '{stem}.pptx': {e}"]
        try:
            prs = Presentation(pptx_path)
        except Exception as e:
            return [f"FIG_PPTX_CORRUPT: Failed to open '{stem}.pptx': {e}"]
        slide_area = max(1.0, float(prs.slide_width) * float(prs.slide_height))
        n_charts, n_tables, n_native_shapes, large_pics = 0, 0, 0, 0
        for slide in prs.slides:
            for shp in slide.shapes:
                if shp.has_chart:
                    n_charts += 1
                elif shp.has_table:
                    n_tables += 1
                elif shp.shape_type == MSO_SHAPE_TYPE.PICTURE:
                    area_ratio = (float(shp.width) * float(shp.height)) / slide_area
                    if area_ratio > 0.18:
                        large_pics += 1
                else:
                    n_native_shapes += 1
        if ftype in ("data_plot", "vector_schematic"):
            if large_pics > 0:
                return [
                    f"FIG_PPTX_RASTER_FAKE: Self-made {ftype} '{stem}.pptx' embeds {large_pics} large raster picture(s) "
                    f"(pasted PNG posing as editable PPTX; must use native editable charts/tables/vector shapes!)."
                ]
            if n_charts == 0 and n_tables == 0 and n_native_shapes < 3:
                return [
                    f"FIG_PPTX_RASTER_FAKE: Self-made {ftype} '{stem}.pptx' lacks native editable charts/tables/shapes "
                    f"(charts={n_charts}, tables={n_tables}, shapes={n_native_shapes})."
                ]
        elif ftype == "annotated_external":
            if n_native_shapes < 2:
                return [
                    f"FIG_PPTX_RASTER_FAKE: Annotated external figure '{stem}.pptx' has < 2 editable annotation layers "
                    f"(shapes={n_native_shapes})."
                ]
        return []

    def _check_self_made_editable(stem: str, ftype: str):
        errs = []
        svg_p = _find_editable(stem, "svg")
        pptx_p = _find_editable(stem, "pptx")
        if ftype in ("data_plot", "vector_schematic"):
            if not svg_p and not pptx_p:
                errs.append(f"FIG_EDITABLE_MISSING: Self-made figure '{stem}' ({ftype}) lacks editable .svg and .pptx files.")
            elif not pptx_p:
                errs.append(f"FIG_EDITABLE_MISSING: Self-made figure '{stem}' ({ftype}) lacks native editable .pptx deliverable.")
            else:
                errs.extend(_audit_pptx_true_editability(pptx_p, stem, ftype))
            if svg_p:
                svg_txt = open(svg_p, "r", encoding="utf-8", errors="ignore").read()
                if "<text" not in svg_txt:
                    errs.append(f"FIG_SVG_NO_TEXT: Editable SVG '{stem}.svg' contains no <text> nodes (text converted to paths!).")
        elif ftype == "annotated_external":
            if not svg_p and not pptx_p:
                errs.append(f"FIG_EDITABLE_MISSING: Annotated external figure '{stem}' lacks editable .pptx/.svg.")
            elif pptx_p:
                errs.extend(_audit_pptx_true_editability(pptx_p, stem, ftype))
        return errs

    def _resolve_fig_file(fpath: str) -> str:
        for base_sub in ["", "figures", "fig", "images"]:
            for ext in ["", ".pdf", ".png", ".jpg", ".jpeg", ".svg"]:
                cand = os.path.join(tex_dir, base_sub, fpath + ext)
                if os.path.isfile(cand):
                    return cand
        return ""

    def _audit_external_content_consistency(fpath: str, stem: str, ftype: str):
        """Verify external figure declarations match actual file metadata (block code-drawn plots posing as photos/stem figs)."""
        errs = []
        actual_p = _resolve_fig_file(fpath)
        if not actual_p:
            return errs
        ext = os.path.splitext(actual_p)[1].lower()
        if ftype == "real_photo" and ext == ".svg":
            errs.append(f"FIG_TYPE_CONTENT_MISMATCH: Figure '{stem}' declared as 'real_photo' is a vector .svg file.")
        if ext in (".png", ".jpg", ".jpeg"):
            try:
                from PIL import Image
                with Image.open(actual_p) as im:
                    meta_blob = " ".join(str(v) for v in (im.info or {}).values()).lower()
                    if "matplotlib" in meta_blob:
                        errs.append(
                            f"FIG_TYPE_CONTENT_MISMATCH: Figure '{stem}' declared as '{ftype}' contains Matplotlib PNG metadata "
                            f"(do not pass self-plotted graphics off as external photos or stem figures!)."
                        )
            except Exception:
                pass
        elif ext == ".pdf":
            try:
                import pymupdf
                doc = pymupdf.open(actual_p)
                md = doc.metadata or {}
                doc.close()
                meta_blob = f"{md.get('creator', '')} {md.get('producer', '')}".lower()
                if "matplotlib" in meta_blob:
                    errs.append(
                        f"FIG_TYPE_CONTENT_MISMATCH: Figure '{stem}' declared as '{ftype}' was generated by Matplotlib."
                    )
            except Exception:
                pass
        if ftype in ("real_photo", "problem_stem"):
            svg_p = _find_editable(stem, "svg")
            if svg_p:
                svg_txt = open(svg_p, "r", encoding="utf-8", errors="ignore").read()
                if 'id="layer_shapes"' in svg_txt or 'id="layer_arrows"' in svg_txt:
                    errs.append(
                        f"FIG_TYPE_CONTENT_MISMATCH: Figure '{stem}' declared as '{ftype}' has self-drawn CUMCMDiagram editable SVG."
                    )
        return errs

    has_vector_schematic = False
    has_self_made = False
    for fpath in inc_paths:
        stem = os.path.splitext(os.path.basename(fpath))[0]
        if src_map:
            if stem not in src_map:
                errors.append(f"FIG_SOURCE_MISSING: Figure '{stem}' is not registered in figure_sources.json.")
            else:
                meta = src_map[stem]
                ftype = meta.get("type", "")
                if ftype not in VALID_TYPES:
                    errors.append(f"FIG_SOURCE_INVALID: Figure '{stem}' has invalid type '{ftype}'.")
                if ftype in EXTERNAL_TYPES and not str(meta.get("source", "")).strip():
                    errors.append(f"FIG_ATTRIBUTION_MISSING: External figure '{stem}' ({ftype}) missing source attribution.")
                if ftype in {"problem_stem", "real_photo", "literature_fig"}:
                    errors.extend(_audit_external_content_consistency(fpath, stem, ftype))
                if ftype in SELF_MADE_TYPES:
                    has_self_made = True
                    if ftype == "vector_schematic":
                        has_vector_schematic = True
                    errors.extend(_check_self_made_editable(stem, ftype))
        elif require_editable:
            has_self_made = True
            errors.extend(_check_self_made_editable(stem, "data_plot"))

    # Rule 8, 9, 12: Pre-drawing 3 documents, user confirmation lock, real external image refs (anti-self-copy), & visual audit log
    if has_vector_schematic:
        skill_examples_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")
        example_hashes = set()
        if os.path.isdir(skill_examples_dir):
            for dp, _, fns in os.walk(skill_examples_dir):
                for fn in fns:
                    if os.path.splitext(fn)[1].lower() in {".png", ".jpg", ".jpeg", ".webp", ".pdf", ".svg"}:
                        ep = os.path.join(dp, fn)
                        try:
                            example_hashes.add(hashlib.sha256(open(ep, "rb").read()).hexdigest())
                        except Exception:
                            pass
        ref_dirs = [os.path.join(tex_dir, "drafts", "refs"), os.path.join(tex_dir, "figures", "drafts", "refs")]
        ref_files, struct_imgs, visual_imgs, self_copied = [], [], [], []
        img_exts = {".png", ".jpg", ".jpeg", ".webp", ".pdf", ".svg"}
        for rd in ref_dirs:
            if os.path.isdir(rd):
                for dp, _, fns in os.walk(rd):
                    rel_parts = [p.lower() for p in os.path.relpath(dp, rd).split(os.sep)]
                    for fn in fns:
                        fp = os.path.join(dp, fn)
                        if os.path.getsize(fp) <= 32:
                            continue
                        ref_files.append(fp)
                        ext = os.path.splitext(fn)[1].lower()
                        if ext in img_exts:
                            try:
                                h = hashlib.sha256(open(fp, "rb").read()).hexdigest()
                                if h in example_hashes:
                                    self_copied.append(os.path.relpath(fp, tex_dir))
                            except Exception:
                                pass
                        if "structure" in rel_parts and ext in img_exts:
                            struct_imgs.append(fp)
                        if "visual" in rel_parts and ext in img_exts:
                            visual_imgs.append(fp)
        if not ref_files or not struct_imgs or not visual_imgs:
            errors.append(
                f"FIG_REFS_MISSING: Core vector_schematic figure(s) declared, but drafts/refs/ lacks required real external images "
                f"(files={len(ref_files)}, structure_imgs={len(struct_imgs)}, visual_imgs={len(visual_imgs)}; "
                f"must populate BOTH structure/ and visual/ with real image/SVG files, not JSON-only stubs)."
            )
        if self_copied:
            errors.append(
                f"FIG_REFS_SELF_COPY: Reference cache copies built-in Skill examples/ file(s) instead of external references: {self_copied[:4]}"
            )

        # Pre-drawing 3 user-facing documents & user confirmation lock
        drafts_bases = [os.path.join(tex_dir, "drafts"), os.path.join(tex_dir, "figures", "drafts")]

        def _find_draft_file(*rel_parts):
            for db in drafts_bases:
                cand = os.path.join(db, *rel_parts)
                if os.path.isfile(cand):
                    return cand
            return ""

        doc1_p = _find_draft_file("01_structure_reference_gallery.md")
        doc2_p = _find_draft_file("02_visual_reference_gallery.md")
        doc3_p = _find_draft_file("03_figure_logic_and_spatial_plan.md")
        sel_p = _find_draft_file("refs", "user_selection.md")

        for doc_name, dp_found, reason_pat in (
            ("drafts/01_structure_reference_gallery.md", doc1_p, r"(?:理由|选入|借鉴|为何|为什么|契合|对应|适用)"),
            ("drafts/02_visual_reference_gallery.md", doc2_p, r"(?:理由|选入|为何|为什么|画法|风格|协调|适用|采用)"),
        ):
            if not dp_found:
                errors.append(f"FIG_PRE_DRAW_DOC_MISSING: Core vector_schematic requires pre-drawing selection doc {doc_name}.")
            else:
                dt = open(dp_found, "r", encoding="utf-8", errors="ignore").read()
                if len(dt.strip()) < 80 or not re.search(r"(!\[|\.(?:png|jpg|jpeg|webp|svg|pdf)|refs/)", dt, re.I):
                    errors.append(f"FIG_PRE_DRAW_DOC_INCOMPLETE: {doc_name} lacks real image previews or reference paths.")
                elif not re.search(reason_pat, dt):
                    errors.append(f"FIG_PRE_DRAW_REASON_MISSING: {doc_name} must state the retrieval/selection reason under each candidate image.")

        if not doc3_p:
            errors.append(
                "FIG_PRE_DRAW_DOC_MISSING: Core vector_schematic requires drafts/03_figure_logic_and_spatial_plan.md "
                "(direction-free pure logic text + text-logic to spatial-logic mapping table)."
            )
        else:
            d3 = open(doc3_p, "r", encoding="utf-8", errors="ignore").read()
            has_logic = bool(re.search(r"纯逻辑", d3))
            has_spatial = bool(re.search(r"空间逻辑|空间排布|二维映射|文字逻辑", d3))
            has_table = bool(re.search(r"(?m)^\|.*\|.*\|", d3))
            if len(d3.strip()) < 100 or not (has_logic and has_spatial and has_table):
                errors.append(
                    "FIG_LOGIC_PLAN_INCOMPLETE: drafts/03_figure_logic_and_spatial_plan.md must contain both "
                    "direction-free pure logic text and a Markdown text-logic to spatial-logic mapping table."
                )

        if not sel_p:
            errors.append(
                "FIG_USER_SELECTION_MISSING: Missing drafts/refs/user_selection.md "
                "(must record user selection confirmation or explicit authorized auto-figure rationale before drawing)."
            )
        else:
            stxt = open(sel_p, "r", encoding="utf-8", errors="ignore").read()
            pipeline_auto = False
            for ps_cand in (
                os.path.join(tex_dir, "pipeline_state.json"),
                os.path.join(tex_dir, "drafts", "pipeline_state.json"),
            ):
                if os.path.isfile(ps_cand):
                    try:
                        ps_obj = json.load(open(ps_cand, "r", encoding="utf-8"))
                        if isinstance(ps_obj, dict) and str(ps_obj.get("figure_mode", "")).strip().lower() == "auto":
                            pipeline_auto = True
                            break
                    except Exception:
                        pass
            auto_authorized = bool(allow_auto_figure or pipeline_auto)

            mode_m = re.search(r"(?im)^\s*(?:[-*]\s*)?(?:\*\*)?mode(?:\*\*)?\s*[:：]\s*(human|auto)\b", stxt)
            declared_mode = mode_m.group(1).lower() if mode_m else ""
            has_legacy_waiver = bool(
                re.search(r"(?:无人隔离盲测|无人盲测|用户本轮明确授权|明确免选|不用让我选图|直接出终稿)", stxt)
            )
            has_self_select_phrase = bool(
                re.search(r"(?:代理默认代选|自动替用户选择|代用户默认选定|跳过用户直接自选|全自动选型|自动选型)", stxt)
            )

            if len(stxt.strip()) < 20:
                errors.append("FIG_USER_SELECTION_MISSING: drafts/refs/user_selection.md is empty or incomplete.")
            elif declared_mode == "auto" or (has_self_select_phrase and not has_legacy_waiver):
                if not auto_authorized and not has_legacy_waiver:
                    errors.append(
                        "FIG_UNAUTHORIZED_SELF_SELECTION: drafts/refs/user_selection.md uses auto/agent self-selection "
                        "without explicit --allow-auto-figure flag or pipeline_state.json figure_mode='auto' authorization."
                    )
                elif auto_authorized and not has_legacy_waiver:
                    missing_auto = []
                    if declared_mode != "auto":
                        missing_auto.append("mode: auto")
                    if not re.search(r"(?:选型依据|选择理由|选定理由|决策依据|选型理由)", stxt):
                        missing_auto.append("选型依据")
                    if not (
                        re.search(r"(?:候选评分|评分|打分|得分|总分)", stxt)
                        and re.search(r"\d+(?:\.\d+)?\s*(?:分|/\s*\d+)", stxt)
                    ):
                        missing_auto.append("候选评分")
                    valid_asset_json = False
                    for jb in re.findall(r"```(?:json)?\s*([\s\S]*?)```", stxt, re.I):
                        try:
                            parsed = json.loads(jb.strip())
                            items_j = parsed if isinstance(parsed, list) else (
                                parsed.get("assets", parsed.get("selected_assets", [parsed]))
                                if isinstance(parsed, dict)
                                else []
                            )
                            if isinstance(items_j, list) and any(
                                isinstance(it, dict)
                                and it.get("asset_id")
                                and any(it.get(k) for k in ("source_lib", "target_panel", "local_path"))
                                for it in items_j
                            ):
                                valid_asset_json = True
                                break
                        except Exception:
                            continue
                    if not valid_asset_json and re.search(r'"asset_id"\s*:', stxt) and re.search(
                        r'"(?:source_lib|target_panel|local_path)"\s*:', stxt
                    ):
                        valid_asset_json = True
                    if not valid_asset_json:
                        missing_auto.append("统一素材JSON(asset_id/target_panel/local_path)")
                    if missing_auto:
                        errors.append(
                            f"FIG_UNAUTHORIZED_SELF_SELECTION: Authorized auto figure mode still requires complete "
                            f"user_selection.md audit record; missing {missing_auto}."
                        )
            elif declared_mode == "human":
                if not re.search(r"(?:用户确认|已确认|用户选定|确认选定|同意开画|允许开画|确认无误|人工确认)", stxt):
                    errors.append(
                        "FIG_UNAUTHORIZED_SELF_SELECTION: drafts/refs/user_selection.md declares mode: human "
                        "but lacks explicit user confirmation marker."
                    )

    if has_self_made:
        log_cands = [
            os.path.join(tex_dir, "drafts", "visual_audit_log.md"),
            os.path.join(tex_dir, "figures", "drafts", "visual_audit_log.md"),
        ]
        log_found = next((p for p in log_cands if os.path.isfile(p)), "")
        log_txt = open(log_found, "r", encoding="utf-8", errors="ignore").read() if log_found else ""
        if not log_found or len(log_txt.strip()) < 40:
            errors.append(
                "FIG_AUDIT_LOG_MISSING: Self-made figure(s) declared, but drafts/visual_audit_log.md is missing or empty "
                "(must log visual self-checks & reference selection decisions)."
            )
        else:
            if re.search(
                r"(?:并排挑错|挑错|差距|改进)[^。\n]{0,12}(?:没大问题|没有大问题|无明显问题|整体没问题|基本没问题|都很满意|无需修改)(?:\s|$|[。；;])",
                log_txt,
            ):
                errors.append(
                    "FIG_AUDIT_LOG_HANDWAVE: drafts/visual_audit_log.md uses superficial '没大问题/无明显问题' phrasing "
                    "instead of concrete side-by-side gap findings."
                )
            if has_vector_schematic:
                missing_sec = []
                for lbl, kws in (
                    ("反向译回文字核对", ("反向", "译回文字", "还原", "比对", "文字逻辑")),
                    ("遮字检查", ("遮去文字", "遮字", "masked")),
                    ("路径方向与拓扑并串联核验", ("阅读路径", "起点到终点", "沿箭头", "顺箭头", "占位", "路径核验", "箭头方向", "并串联", "并行", "拓扑")),
                    ("并排挑错", ("并排", "范图", "挑错", "对比复查", "目视核查")),
                    ("黑白灰度与全篇读图", ("黑白", "灰度", "去色", "gray")),
                ):
                    if not any(kw in log_txt for kw in kws):
                        missing_sec.append(lbl)
                if missing_sec:
                    errors.append(
                        f"FIG_AUDIT_LOG_INCOMPLETE: drafts/visual_audit_log.md missing mandatory schematic audit section(s): {missing_sec}"
                    )

    return errors


def audit_tex(
    tex_path: str,
    refs_ledger: str = "",
    fig_sources: str = "",
    require_editable: bool = False,
    ledger_path: str = "",
    allow_auto_figure: bool = False,
):
    tex_dir = os.path.dirname(os.path.abspath(tex_path))
    raw = open(tex_path, "r", encoding="utf-8").read()
    raw_expanded = resolve_tex_inputs(raw, tex_dir)
    clean = strip_tex_comments(raw_expanded)
    prose = strip_math_and_commands(clean)
    body_only = re.split(r"\\begin\{thebibliography\}", clean)[0]
    body_prose = re.split(r"\\begin\{thebibliography\}", prose)[0]

    errors, warnings, stats = [], [], {}

    # 1. Structure & mandatory CUMCM items
    if re.search(r"\\tableofcontents\b", clean):
        errors.append("TOC_FORBIDDEN (RULE_TOC): \\tableofcontents detected (CUMCM forbids Table of Contents).")

    # Official external forms check: Commitment Letter & Numbering Page must NOT appear in paper body
    doccls_m = re.search(r"\\documentclass(?:\[([^\]]*)\])?\{([^}]+)\}", clean)
    doccls_opts = (doccls_m.group(1) or "") if doccls_m else ""
    doccls_name = doccls_m.group(2).strip() if doccls_m else ""
    if doccls_name == "cumcmthesis" and "withoutpreface" not in doccls_opts:
        errors.append(
            "COMMITMENT_PAGE_IN_BODY: \\documentclass{cumcmthesis} lacks [withoutpreface] option "
            "(electronic submission must NOT include Commitment Letter or Numbering Page)."
        )
    commit_markers = [
        "全国大学生数学建模竞赛章程", "报名参赛队号", "赛区评阅编号",
        "送全国评阅统一编号", "赛区评阅记录", "纸质论文的封面", "指导教师签名意味着",
    ]
    commit_hits = [mk for mk in commit_markers if mk in clean]
    has_commit_sec = bool(
        re.search(r"\\(?:section|subsection|chapter)\*?\{[^}]*(?:承诺书|编号专用页)[^}]*\}", clean)
        or re.search(
            r"\\begin\{center\}[\s\S]{0,160}(?:承\s*(?:\\hspace\{[^}]*\})?\s*诺\s*(?:\\hspace\{[^}]*\})?\s*书|"
            r"编\s*(?:\\hspace\{[^}]*\})?\s*号\s*(?:\\hspace\{[^}]*\})?\s*专\s*(?:\\hspace\{[^}]*\})?\s*用\s*(?:\\hspace\{[^}]*\})?\s*页)",
            clean,
        )
    )
    if has_commit_sec or ("编号专用页" in clean and ("承诺书" in clean or len(commit_hits) >= 1)) or (
        "承诺书" in clean and len(commit_hits) >= 1
    ) or len(commit_hits) >= 2:
        errors.append(
            "COMMITMENT_PAGE_IN_BODY: Commitment Letter / Numbering Page content detected in paper body "
            "(external competition forms must NOT appear in electronic submission body)."
        )

    # Mandatory AI Tool Usage Declaration (supports both cumcm.cls \aideclaration and cumcmthesis.cls section)
    ai_decl_text = ""
    ai_decl_pos = -1
    ai_cmd_m = re.search(r"\\aideclaration\s*\{", clean)
    ai_sec_m = re.search(
        r"\\(?:section|subsection)\*?\{[^}]*(?:AI|人工智能)[^}]*(?:使用声明|使用说明|工具声明)[^}]*\}",
        clean,
        re.I,
    )
    if ai_cmd_m:
        ai_decl_pos = ai_cmd_m.start()
        ai_decl_text = _extract_braced_arg(clean, ai_cmd_m.end() - 1)
    elif ai_sec_m:
        ai_decl_pos = ai_sec_m.start()
        after_ai = clean[ai_sec_m.end():]
        end_m = re.search(r"(?:\\section\*?\{|\\begin\{thebibliography\}|\\appendix\b|\\begin\{appendices\}|\\end\{document\})", after_ai)
        ai_decl_text = after_ai[:end_m.start()] if end_m else after_ai
    elif re.search(r"(?:AI\s*工具使用声明|人工智能工具使用声明|AI\s*工具使用说明|AI\s*使用声明)", clean):
        m_fb = re.search(r"(?:AI\s*工具使用声明|人工智能工具使用声明|AI\s*工具使用说明|AI\s*使用声明)", clean)
        ai_decl_pos = m_fb.start()
        after_fb = clean[m_fb.end():]
        end_m = re.search(r"(?:\\section\*?\{|\\begin\{thebibliography\}|\\appendix\b|\\end\{document\})", after_fb)
        ai_decl_text = after_fb[:end_m.start()] if end_m else after_fb[:400]
    else:
        errors.append(
            "RULE_AI_MANDATORY: Missing mandatory AI Tool Usage Declaration (\\aideclaration{...} or \\section{AI使用声明})."
        )

    if ai_decl_pos >= 0:
        ai_prose = strip_math_and_commands(ai_decl_text)
        ai_cjk = len(re.findall(r"[\u4e00-\u9fff]", ai_prose))
        if re.search(r"二者选一|简要用途|【[^】]{2,35}】", ai_prose):
            errors.append(
                "RULE_AI_INCOMPLETE: AI Tool Usage Declaration still contains unfilled template placeholder text."
            )
        else:
            is_unused_decl = bool(
                re.search(r"(?:未使用|没有使用|未采用)[^。；\n]{0,12}(?:AI|人工智能)", ai_prose, re.I)
            ) and ai_cjk >= 12
            has_usage = bool(
                re.search(r"(?:调试|润色|代码|绘图|文献|核查|构思|预处理|写作|排版|翻译|辅助|梳理|检索)", ai_prose)
            )
            has_verify = bool(
                re.search(r"(?:核验|核对|审核|独立完成|独立|负责|承担|自主|修改|复核)", ai_prose)
            )
            has_support = bool(re.search(r"(?:支撑材料|附件|附录|详细使用)", ai_prose))
            is_used_decl = (ai_cjk >= 25) and (sum([has_usage, has_verify, has_support]) >= 2)
            if not (is_unused_decl or is_used_decl):
                errors.append(
                    f"RULE_AI_INCOMPLETE: AI Tool Usage Declaration is empty or lacks substantive elements "
                    f"(cjk={ai_cjk}; must state unused honestly or specify usage scope, human verification, and supporting material reference)."
                )
        bib_pos_m = re.search(r"\\begin\{thebibliography\}|\\bibliography\{", clean)
        if bib_pos_m and ai_decl_pos > bib_pos_m.start():
            warnings.append("AI_DECL_POSITION: AI Tool Usage Declaration should appear immediately ABOVE References.")

    if not (re.search(r"\\begin\{thebibliography\}", clean) or re.search(r"\\bibliography\{", clean)):
        errors.append("RULE_BIB: Missing References section (thebibliography).")
    abs_raw_content = ""
    if not re.search(r"\\begin\{abstract\}", clean):
        errors.append("RULE_ABS: Missing abstract environment.")
    else:
        abs_m = re.search(r"\\begin\{abstract\}([\s\S]*?)\\end\{abstract\}", clean)
        if abs_m:
            abs_raw_content = abs_m.group(1)
            abs_cjk = len(re.findall(r"[\u4e00-\u9fff]", strip_math_and_commands(abs_raw_content)))
            stats["abs_body_cjk"] = abs_cjk
            if abs_cjk < 680:
                warnings.append(f"ABS_BODY_SHORT: Abstract body has {abs_cjk} CJK chars (< 680 reference floor).")
            elif abs_cjk > 1150:
                warnings.append(f"ABS_BODY_LONG: Abstract body has {abs_cjk} CJK chars (> 1150 reference ceiling).")
    tit_m = re.search(r"\\title\{([^}]+)\}", clean)
    if tit_m:
        tit_cjk = len(re.findall(r"[\u4e00-\u9fff]", strip_math_and_commands(tit_m.group(1))))
        if tit_cjk > 30:
            warnings.append(f"TITLE_LONG: Paper title has {tit_cjk} CJK chars (> 30; recommended 16-28).")
    has_kw_cmd = bool(re.search(r"\\keywords\{", clean))
    has_kw_inline = bool(re.search(r"(?:关键词|关键字)\s*[:：]", abs_raw_content))
    if not (has_kw_cmd or has_kw_inline):
        errors.append("RULE_KW: Missing \\keywords{...}.")

    secs = re.findall(r"\\section\*?\{([^}]+)\}", clean)
    stats["sections"] = secs
    sec_joined = " ".join(secs)
    for key, label in [("重述", "问题重述"), ("分析", "问题分析"), ("假设", "模型假设"), ("符号", "符号说明"), ("评价", "模型评价")]:
        if key not in sec_joined and not (key == "假设" and "规定" in sec_joined):
            warnings.append(f"SEC_MISSING: Expected core section containing '{label}'.")
    if any(re.fullmatch(r"\s*(?:结论|总结|总结与结论|研究结论)\s*", s) for s in secs):
        errors.append("RULE_NO_CONCLUSION_SEC: Standalone '结论' section detected (86/87 CUMCM award papers do NOT add a separate conclusion chapter; close inside '模型的评价与推广').")

    # 2. XeLaTeX glyph safety, Markdown residuals & typography subscripts
    mathrm_cjk = re.findall(r"\\mathrm\{[^}]*[\u4e00-\u9fff][^}]*\}", clean)
    if mathrm_cjk:
        errors.append(f"LATEX_MATHRM_CJK: Found {len(mathrm_cjk)} \\mathrm{{CJK}} (renders as tofu box in XeLaTeX; use \\text{{...}}): {mathrm_cjk[:3]}")
    if re.search(r"[①②③④⑤⑥⑦⑧⑨⑩]", body_only):
        errors.append("PUNCT_CIRCLED_NUM: Found Unicode circled digits ①-⑩ (missing glyph in SimSun/XeLaTeX; use （1）（2）).")
    # Strip statistical significance stars (** / ***) following numbers/parens inside tables before Markdown bold check
    def _strip_table_sig_stars(m):
        return re.sub(r"([\d\)\]}])(?:\$?\^\{?\*{2,3}\}?\$?|\*{2,3})", r"\1", m.group(0))

    body_for_md = re.sub(
        r"\\begin\{(?:tabularx?\*?|longtable)\}[\s\S]*?\\end\{(?:tabularx?\*?|longtable)\}",
        _strip_table_sig_stars,
        body_only,
    )
    md_bold = re.findall(r"\*\*[^*\n]{2,30}\*\*", body_for_md)
    if md_bold:
        errors.append(f"MD_RESIDUAL: Found Markdown bold '**...**' inside .tex: {md_bold[:3]}")
    md_bt = re.findall(r"`[^`\n]{2,30}`", body_only)
    if md_bt:
        errors.append(f"MD_BACKTICK: Found Markdown backtick '`...`' inside .tex (use \\texttt{{...}}): {md_bt[:3]}")
    flat_units = FLAT_UNIT_RE.findall(body_prose)
    if flat_units:
        errors.append(f"TYPO_FLAT_SUB: Unformatted flat superscript/unit in prose (use math superscripts e.g. $\\mathrm{{m}}^2$): {flat_units[:4]}")
    tb_math = re.findall(r"\\textbf\{\$[^$]+\$\}", body_only)
    if tb_math:
        warnings.append(f"TEXTBF_MATH: Found {len(tb_math)} '\\textbf{{$...$}}' (does not bold math; use $\\mathbf{{...}}$ or $\\bm{{...}}$).")
    brk_num = re.findall(r"(?<![A-Za-z0-9])\d{1,3} \d{3}(?:\.\d+)?(?![A-Za-z0-9])", body_prose)
    if len(brk_num) >= 2:
        warnings.append(f"NUM_BREAKABLE_SPACE: Found {len(brk_num)} plain space thousand-separators e.g. '{brk_num[0]}' (use non-breaking '\\,' or omit space).")

    # 3. Privacy & Meta-leaks
    for pat in PRIVACY_PATTERNS:
        m = pat.search(body_prose)
        if m:
            errors.append(f"PRIVACY_LEAK: Potential identifying text '{m.group(0)}'")
    for term in META_LEAKS:
        if term in clean:
            errors.append(f"META_LEAK: Placeholder or fact-pack memo phrase '{term}' leaked into paper.")
    m_ml = META_LEAK_RE.search(clean)
    if m_ml:
        errors.append(f"META_LEAK: Placeholder pattern '{m_ml.group(0)}' present.")
    # Internal skill-pipeline jargon / script-name leak check across body, appendix & word_export/ai_declaration.docx
    def _find_skill_jargon_hits(raw_txt: str):
        norm_txt = raw_txt.replace(r"\_", "_")
        hits = []
        for jterm in SKILL_JARGON_TERMS:
            if jterm.isascii():
                if re.search(re.escape(jterm), norm_txt, re.I):
                    hits.append(jterm)
            else:
                if jterm in norm_txt:
                    hits.append(jterm)
        for jpat in SKILL_JARGON_REGEXES:
            jm = jpat.search(norm_txt)
            if jm:
                hits.append(jm.group(0))
        return hits

    jargon_hits = _find_skill_jargon_hits(clean)
    if jargon_hits:
        errors.append(
            f"SKILL_JARGON_LEAK: Internal workflow jargon or script/ledger name(s) leaked into paper ({len(jargon_hits)}): {jargon_hits[:8]}"
        )
    ai_docx_path = os.path.join(tex_dir, "word_export", "ai_declaration.docx")
    if os.path.isfile(ai_docx_path):
        try:
            import xml.etree.ElementTree as _ET
            import zipfile as _zf

            with _zf.ZipFile(ai_docx_path, "r") as zf_ai:
                xml_bytes = zf_ai.read("word/document.xml")
            ai_root = _ET.fromstring(xml_bytes)
            para_lines = []
            for el in ai_root.iter():
                if el.tag.endswith("}p") or el.tag == "p":
                    ptxt = "".join(t.text or "" for t in el.iter() if t.tag.endswith("}t") or t.tag == "t")
                    if ptxt:
                        para_lines.append(ptxt)
            ai_docx_text = "\n".join(para_lines)
            ai_jargon_hits = _find_skill_jargon_hits(ai_docx_text)
            if ai_jargon_hits:
                errors.append(
                    f"SKILL_JARGON_LEAK: Internal workflow jargon or internal file name(s) leaked into "
                    f"word_export/ai_declaration.docx ({len(ai_jargon_hits)}): {ai_jargon_hits[:8]}"
                )
        except Exception:
            pass
    # 04_code/ hardcoded private path, external Skill dependency, modeling integrity, solver timeout & appendix checks
    errors.extend(audit_code_private_paths(tex_dir))
    errors.extend(audit_code_skill_dependencies(tex_dir))
    errors.extend(audit_appendix_files(clean, tex_dir))
    warnings.extend(audit_code_solver_hygiene(tex_dir))
    mi_e, mi_w = audit_modeling_integrity(tex_path, tex_dir, ledger_path=ledger_path)
    errors.extend(mi_e)
    warnings.extend(mi_w)

    # Extra half-width space between CJK label and \ref/\eqref
    body_for_ref_space = re.sub(
        r"\\begin\{(?:lstlisting|verbatim)\}(?:\[[^\]]*\])?[\s\S]*?\\end\{(?:lstlisting|verbatim)\}",
        " ",
        body_only,
    )
    cjk_ref_spaces = CJK_REF_SPACE_RE.findall(body_for_ref_space)
    if cjk_ref_spaces:
        warnings.append(
            f"CJK_REF_SPACE: {len(cjk_ref_spaces)} extra half-width space(s) between CJK label and \\ref/\\eqref "
            f"(remove space or use \\cref{{}}): {cjk_ref_spaces[:5]}"
        )

    # 4. Language, Anti-AI buzzwords & punctuation hygiene
    for ch in ("「", "」", "『", "』"):
        if ch in body_prose:
            errors.append(f"PUNCT_CORNER: Found forbidden '{ch}' in Chinese prose.")
    if re.search(r"[\u4e00-\u9fff]\s*[·・]\s*[\u4e00-\u9fff]", body_prose):
        warnings.append("PUNCT_MIDDOT: Middle dot between Chinese words (check if non-name separator).")
    hw_hits = re.findall(r"[\u4e00-\u9fff][,:]", body_prose)
    if hw_hits:
        warnings.append(f"PUNCT_HALFWIDTH: {len(hw_hits)} half-width comma/colon next to Chinese, e.g. {hw_hits[:4]}")
    for m in re.finditer(r"[\u4e00-\u9fff]+/[\u4e00-\u9fff]+", body_prose):
        if not ALLOWED_SLASH.search(m.group(0)):
            warnings.append(f"PROSE_SLASH: Chinese prose slash '{m.group(0)}' (prefer '与' or '或').")
    for m in CLICHE_CONTRAST_RE.finditer(body_prose):
        warnings.append(f"CLICHE_CONTRAST: '{m.group(0)[:35]}'")
    for term in INFLATION_TERMS:
        if term in body_prose:
            errors.append(f"INFLATION_BAN: Exaggerated claim '{term}'.")
    ai_a_hits = [w for w in AI_A_LEVEL_BAN if w in body_prose]
    if ai_a_hits:
        errors.append(f"AI_SLOP_BAN: Forbidden AI buzzword(s) detected ({len(ai_a_hits)}): {ai_a_hits[:6]}")
    prec_cnt = body_prose.count("精准")
    if prec_cnt > 1:
        errors.append(f"AI_PRECISION_OVER: '精准' appeared {prec_cnt} times (> 1 hard limit; use exact error/metric instead).")
    for term in SUBJECTIVE_BAN:
        if term in body_prose:
            warnings.append(f"SUBJECTIVE_BAN: Subjective/cliche phrasing '{term}'.")
    for grp_name, words, cap in AI_B_CAPS:
        cnt = sum(body_prose.count(w) for w in words)
        if cnt > cap:
            warnings.append(f"AI_FREQ_OVER: '{grp_name}' appeared {cnt} times (> {cap} cap).")
    fp_cnt = body_prose.count("我们") + len(re.findall(r"我(?!们)", body_prose))
    if fp_cnt > 3:
        warnings.append(f"FIRST_PERSON_OVER: Found {fp_cnt} first-person pronoun(s) '我们/我' (> 3).")
    for term in METAPHOR_SLANG:
        if term in body_prose:
            warnings.append(f"SLANG_BAN: Informal metaphor/slang '{term}'.")

    if not re.search(r"\\documentclass\[[^\]]*arabicsec[^\]]*\]", clean):
        hc_sec = re.findall(r"第\s*\d+\s*[章节]", body_prose)
        if hc_sec:
            warnings.append(f"SEC_STYLE_MIX: Hardcoded Arabic '{hc_sec[0]}' under Chinese section numbering.")

    prev_benwen = False
    long_comma_hits, long_sent_hits, de_stack_hits = 0, 0, 0
    for pi, para in enumerate(re.split(r"\n\s*\n", body_prose), start=1):
        ps = para.strip()
        if not ps:
            continue
        if ps.count("（") != ps.count("）"):
            warnings.append(f"PAREN_UNBALANCED: Paragraph #{pi} has mismatched Chinese parentheses ({ps.count('（')} vs {ps.count('）')}): '{ps[:35]}'")
        is_benwen = ps.startswith("本文")
        if is_benwen and prev_benwen:
            warnings.append(f"CONSECUTIVE_BENWEN: Consecutive paragraphs starting with '本文' near para #{pi}.")
        prev_benwen = is_benwen
        for sent in re.split(r"[。！？；\n]", ps):
            if sent.count("，") > 6:
                long_comma_hits += 1
            if len(re.findall(r"[\u4e00-\u9fff]", sent)) > 90:
                long_sent_hits += 1
            if re.search(r"(?:[\u4e00-\u9fff]{2,6}的){3,}", sent):
                de_stack_hits += 1
    if long_comma_hits:
        warnings.append(f"LONG_SENT_COMMAS: {long_comma_hits} sentence(s) contain > 6 commas.")
    if long_sent_hits:
        warnings.append(f"LONG_SENT_CHARS: {long_sent_hits} sentence(s) exceed 90 CJK chars (award-paper p50~27, p90~55).")
    if de_stack_hits:
        warnings.append(f"DE_STACK_AI: {de_stack_hits} chained 3+ '的' modifier stack(s).")
    # Check repetitive figure/table interpretation openers
    fig_openers = re.findall(r"(?:^|\n\s*\n)\s*(?:由|对比|综合|分析|结合|从)?\s*(?:图|表)[^\n。]{0,18}(?:可见|可知|可以看出|揭示|呈现|刻画|暴露)", body_prose)
    if len(fig_openers) >= 6:
        warnings.append(f"REPEAT_FIG_OPENER: {len(fig_openers)} paragraphs repeat '图/表 可见/揭示/呈现' template opener (vary analytical openings).")

    # Mechanical enumeration ('首先/其次/再次/最后') & bullet-list wall checks
    mech_run, max_mech_run, inline_mech_chains = 0, 0, 0
    lead_cmd_re = re.compile(
        r"^(?:\\(?:begin|end|section|subsection|subsubsection|paragraph)\*?\{[^}]*\}(?:\[[^\]]*\])?\s*|\\noindent\s*)+"
    )
    for para in re.split(r"\n\s*\n", body_prose):
        ps = lead_cmd_re.sub("", para.strip()).strip()
        if not ps:
            continue
        if re.match(r"^(?:首先|其次|再次|再者|最后|此外|另外)[，,：:]", ps):
            mech_run += 1
            max_mech_run = max(max_mech_run, mech_run)
        else:
            mech_run = 0
        if re.search(r"首先[^。\n]{0,80}其次[^。\n]{0,80}(?:再次|此外|再者)[^。\n]{0,80}最后", ps):
            inline_mech_chains += 1
    if max_mech_run >= 3 or inline_mech_chains >= 2:
        warnings.append(
            f"AI_MECH_ENUM: Mechanical '首先/其次/再次/最后' sequence detected (consecutive_paras={max_mech_run}, chained_paras={inline_mech_chains})."
        )

    # Check bullet-list walls outside assumptions & evaluation sections
    sec_list_iter = list(re.finditer(r"\\section\*?\{([^}]+)\}", body_only))
    bullet_wall_blocks = 0
    for si, sm in enumerate(sec_list_iter):
        sname = sm.group(1)
        if any(k in sname for k in ("假设", "规定", "评价", "推广", "优缺点")):
            continue
        st = sm.end()
        en = sec_list_iter[si + 1].start() if si + 1 < len(sec_list_iter) else len(body_only)
        seg = body_only[st:en]
        for lb in re.findall(r"\\begin\{(?:itemize|enumerate)\}([\s\S]*?)\\end\{(?:itemize|enumerate)\}", seg):
            if len(re.findall(r"\\item\b", lb)) >= 8:
                bullet_wall_blocks += 1
    if bullet_wall_blocks > 0:
        warnings.append(
            f"AI_BULLET_WALL: {bullet_wall_blocks} excessive bullet/enumerate block(s) (>= 8 items) outside assumptions/evaluation sections (convert to analytical prose)."
        )

    # Extra structural anti-AI-slop checks: 3-adjective stacks, abstract fake spans, bold-label outlines, dash overuse
    three_adj_hits = AI_THREE_ADJ_RE.findall(body_prose)
    if three_adj_hits:
        warnings.append(f"AI_THREE_ADJ_STACK: Hollow 3-adjective parallel stack(s): {three_adj_hits[:3]}")
    fake_span_hits = AI_FAKE_SPAN_RE.findall(body_prose)
    if fake_span_hits:
        warnings.append(f"AI_FAKE_SPAN: Abstract rhetorical span inflation: {fake_span_hits[:3]}")
    bold_label_cnt = 0
    for si, sm in enumerate(sec_list_iter):
        sname = sm.group(1)
        if any(k in sname for k in ("假设", "规定", "符号", "评价", "推广", "优缺点")):
            continue
        st = sm.end()
        en = sec_list_iter[si + 1].start() if si + 1 < len(sec_list_iter) else len(body_only)
        bold_label_cnt += len(
            re.findall(r"(?:^|\n)\s*(?:\\item\s*)?\\textbf\{[\u4e00-\u9fffA-Za-z0-9]{2,12}[：:]\}", body_only[st:en])
        )
    if bold_label_cnt >= 6:
        warnings.append(
            f"AI_BOLD_LABEL_LIST: {bold_label_cnt} outline-style bold-label paragraphs in core modeling sections (use continuous academic prose)."
        )
    dash_total = body_prose.count("——")
    dash_dense_paras = sum(1 for p in re.split(r"\n\s*\n", body_prose) if p.count("——") >= 2)
    if dash_total > 10 or dash_dense_paras >= 2:
        warnings.append(
            f"AI_DASH_OVERUSE: Overuse of Chinese em-dash '——' (total={dash_total}, dense_paras={dash_dense_paras}; split into direct sentences)."
        )

    # Table shrink checks
    resize_tabs = len(re.findall(r"\\resizebox\{[^}]+\}\{[^}]+\}\{\s*\\begin\{tabular", clean))
    if resize_tabs:
        warnings.append(f"TABLE_RESIZEBOX: {resize_tabs} table(s) shrunk via \\resizebox.")
    tight_colsep = [float(x) for x in re.findall(r"\\setlength\{\\tabcolsep\}\{([0-9.]+)pt\}", clean) if float(x) < 3.0]
    if tight_colsep:
        warnings.append(f"TABLE_TIGHT_COLSEP: \\tabcolsep squeezed to {min(tight_colsep):.1f}pt (< 3.0pt).")
    tab_shrink = 0
    for tb_blk in re.findall(r"\\begin\{table\*?\}([\s\S]*?)\\end\{table\*?\}", clean):
        tb_no_notes = re.sub(r"\\begin\{tablenotes\}[\s\S]*?\\end\{tablenotes\}", " ", tb_blk)
        tb_no_notes = re.sub(r"\\tabnote\{(?:[^{}]|\{[^{}]*\})*\}", " ", tb_no_notes)
        if re.search(r"\\(?:zihao\{-5\}|scriptsize|tiny)(?![A-Za-z])", tb_no_notes):
            tab_shrink += 1
    if tab_shrink:
        warnings.append(f"TABLE_FONT_SHRINK: {tab_shrink} table(s) manually shrunk below 5-hao font.")

    # Section word-share balance (Tier 2 empirical reference reminders; exclude AI declaration from eval count)
    body_before_ai = re.split(
        r"\\aideclaration\b|\\(?:section|subsection)\*?\{[^}]*(?:AI|人工智能)[^}]*(?:使用声明|使用说明|工具声明)[^}]*\}",
        body_only,
    )[0]
    sec_splits = list(re.finditer(r"\\section\{([^}]+)\}", body_before_ai))
    if len(sec_splits) >= 5:
        front_chars, core_chars, eval_chars, total_sec_chars = 0, 0, 0, 0
        for idx, sm in enumerate(sec_splits):
            st = sm.end()
            en = sec_splits[idx + 1].start() if idx + 1 < len(sec_splits) else len(body_before_ai)
            sname = sm.group(1)
            seg_cjk = len(re.findall(r"[\u4e00-\u9fff]", strip_math_and_commands(body_before_ai[st:en])))
            total_sec_chars += seg_cjk
            if idx < 4 and any(k in sname for k in ("重述", "分析", "假设", "规定", "符号")):
                front_chars += seg_cjk
            elif any(k in sname for k in ("评价", "推广", "优缺点")):
                eval_chars += seg_cjk
            elif not any(k in sname for k in ("结论",)):
                core_chars += seg_cjk
        if total_sec_chars > 2000:
            fpct = front_chars / total_sec_chars * 100.0
            cpct = core_chars / total_sec_chars * 100.0
            stats["front_pct"] = round(fpct, 1)
            stats["core_pct"] = round(cpct, 1)
            if fpct > 22.0:
                warnings.append(f"FRONT_BLOAT: Front matter (Sec 1-4) is {fpct:.1f}% of body (> 22% reference ceiling).")
            if cpct < 55.0:
                warnings.append(f"CORE_THIN: Core modeling & validation is {cpct:.1f}% of body (< 55% reference floor).")
        if eval_chars > 1050:
            warnings.append(f"EVAL_BLOAT: Evaluation & Promotion has {eval_chars} CJK chars (> 1050; empirical range 350-950).")

    # 5. Bidirectional Symbol Table <-> Equations audit & single-column notation layout gate
    se, sw = audit_symbols_bidirectional(body_only)
    errors.extend(se)
    warnings.extend(sw)
    errors.extend(audit_notation_table_layout(body_only))

    # 6. Tables
    te, tw, tcnt = audit_latex_tables(clean)
    errors.extend(te)
    warnings.extend(tw)
    stats["table_count"] = tcnt

    # 7. Figures, Caption lengths, Sources & Editable Pairing
    main_no_app = re.split(r"\\begin\{thebibliography\}|\\appendix\b|\\begin\{appendices\}", clean)[0]
    float_pat = re.compile(r"\\begin\{(figure\*?|table\*?|longtable)\}([\s\S]*?)\\end\{\1\}")
    float_spans = []
    last_end = -1
    for fidx, fm in enumerate(float_pat.finditer(main_no_app), start=1):
        if fm.start() < last_end:
            continue
        last_end = fm.end()
        env_base = fm.group(1).rstrip("*")
        lb_m = re.search(r"\\label\{([^}]+)\}", fm.group(2))
        lbl = lb_m.group(1).strip() if lb_m else f"{env_base}#{fidx}"
        float_spans.append((fm.start(), fm.end(), env_base, lbl))

    adj_floats = []
    thin_prose_floats = []
    for prev_f, next_f in zip(float_spans, float_spans[1:]):
        between = main_no_app[prev_f[1]:next_f[0]]
        between_prose = re.sub(r"\\(?:section|subsection|subsubsection|paragraph)\*?\{[^}]*\}", " ", between)
        between_prose = re.sub(
            r"\\(?:FloatBarrier|clearpage|newpage|pagebreak|noindent|par|medskip|bigskip|smallskip)\b",
            " ",
            between_prose,
        )
        between_prose = re.sub(r"\\(?:vspace|hspace)\*?\{[^}]*\}", " ", between_prose)
        between_prose = strip_math_and_commands(between_prose)
        n_cjk_between = len(re.findall(r"[\u4e00-\u9fff]", between_prose))
        pair_tag = f"{prev_f[3]}->{next_f[3]}({n_cjk_between}字)"
        if n_cjk_between < 15:
            adj_floats.append(pair_tag)
        elif n_cjk_between < 80:
            thin_prose_floats.append(pair_tag)
    if adj_floats:
        warnings.append(
            f"ADJACENT_FLOATS_NO_TEXT: {len(adj_floats)} adjacent float pair(s) lack intervening analytical prose "
            f"(< 15 CJK chars: {adj_floats[:5]}; insert transition text between consecutive figures/tables)."
        )
    if thin_prose_floats:
        warnings.append(
            f"FLOAT_CLUSTER_THIN_PROSE: {len(thin_prose_floats)} adjacent float pair(s) have thin intervening prose "
            f"(15-79 CJK chars; add substantive quantitative analysis between floats): {thin_prose_floats[:5]}"
        )

    fig_blocks = re.findall(r"\\begin\{figure\*?\}([\s\S]*?)\\end\{figure\*?\}", clean)
    stats["figure_count"] = len(fig_blocks)
    all_inc_paths = []
    for fi, fb in enumerate(fig_blocks, start=1):
        cap_m = re.search(r"\\caption\{([^}]+)\}", fb)
        inc_ms = list(re.finditer(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", fb))
        if cap_m and inc_ms and cap_m.start() < inc_ms[-1].start():
            errors.append(f"FIG_CAP_POS: Figure #{fi} main caption appears ABOVE \\includegraphics (must be BELOW).")
        if cap_m:
            cap_txt = strip_math_and_commands(cap_m.group(1))
            cap_len = len(re.findall(r"[\u4e00-\u9fffA-Za-z0-9]", cap_txt))
            if cap_len > 28:
                warnings.append(f"CAP_FIG_LONG: Figure #{fi} caption has {cap_len} chars (> 28; empirical award range 8-24).")
        for im in inc_ms:
            fpath = im.group(1).strip()
            all_inc_paths.append(fpath)
            found = False
            for base_sub in ["", "figures", "fig", "images"]:
                for ext in ["", ".pdf", ".png", ".jpg"]:
                    if os.path.isfile(os.path.join(tex_dir, base_sub, fpath + ext)):
                        found = True
                        break
                if found:
                    break
            if not found:
                errors.append(f"FIG_MISSING: Included graphic '{fpath}' not found relative to {tex_dir}.")

    errors.extend(
        audit_figure_sources_and_editable(
            all_inc_paths,
            tex_dir,
            fig_sources_path=fig_sources,
            require_editable=require_editable,
            allow_auto_figure=allow_auto_figure,
        )
    )

    # 8. Labels vs References, Equations & Appendix Code
    labels = re.findall(r"\\label\{((?:fig|tab|alg):[^}]+)\}", clean)
    refs = set(re.findall(r"\\(?:ref|cref|Cref|pageref)\{([^}]+)\}", clean))
    expanded_refs = {part.strip() for r in refs for part in r.split(",")}
    for lb in labels:
        if lb not in expanded_refs:
            errors.append(f"ORPHAN_FLOAT: Label '{lb}' is never referenced in prose.")

    eq_e, eq_w = audit_equations_and_appendix(clean, raw_expanded=raw_expanded)
    errors.extend(eq_e)
    warnings.extend(eq_w)

    # 8b. Single-source-of-truth numeric ledger check (verified_ledger.json)
    ld_e, ld_w, ld_s = audit_verified_ledger(clean, tex_dir, ledger_path=ledger_path)
    errors.extend(ld_e)
    warnings.extend(ld_w)
    stats.update(ld_s)

    # 9. Bibliography, verified_refs.json & citation order
    bib_keys = re.findall(r"\\bibitem(?:\[[^\]]*\])?\{([^}]+)\}", clean)
    cited_order = []
    for m in re.finditer(r"\\(?:upcite|supercite|cite)(?:\[[^\]]*\])?\{([^}]+)\}", clean):
        for k in m.group(1).split(","):
            ks = k.strip()
            if ks and ks not in cited_order:
                cited_order.append(ks)
    stats["bib_count"] = len(bib_keys)
    for k in cited_order:
        if k not in bib_keys:
            errors.append(f"CITE_UNDEF: Citation key '{k}' not defined in thebibliography.")
    for k in bib_keys:
        if k not in cited_order:
            warnings.append(f"BIB_UNUSED: Reference '{k}' is never cited in prose.")
    if bib_keys and cited_order:
        idx_map = {k: i for i, k in enumerate(bib_keys)}
        prev = -1
        for k in cited_order:
            if k in idx_map:
                if idx_map[k] < prev:
                    warnings.append(f"CITE_ORDER: Citation '{k}' appears out of sequential order.")
                    break
                prev = idx_map[k]
    errors.extend(audit_refs_ledger(clean, tex_dir, refs_ledger_path=refs_ledger))

    stats["cjk_chars"] = len(re.findall(r"[\u4e00-\u9fff]", body_prose))
    return errors, warnings, stats


def audit_pdf(pdf_path: str):
    import pymupdf
    errors, warnings, stats = [], [], {}
    doc = pymupdf.open(pdf_path)
    stats["pages"] = len(doc)
    if len(doc) > 42:
        errors.append(f"PDF_PAGE_OVER: Paper has {len(doc)} pages (> 42 hard ceiling).")
    elif len(doc) > 38:
        warnings.append(f"PAGE_OVER: Paper has {len(doc)} pages (> 38 reference ceiling).")
    p1_txt = doc[0].get_text("text") if len(doc) > 0 else ""
    p1_cjk = len(re.findall(r"[\u4e00-\u9fff]", p1_txt))
    stats["p1_cjk"] = p1_cjk
    if "摘" not in p1_txt or "要" not in p1_txt:
        errors.append("PDF_P1_ABS: Page 1 does not show Abstract heading.")
    if "关键词" not in p1_txt and "关键字" not in p1_txt:
        errors.append("PDF_P1_KW: Page 1 missing Keywords line (abstract overflowed to Page 2!).")
    if "问题重述" in p1_txt:
        errors.append("PDF_P1_MIX: Section 1 ('问题重述') leaked onto Page 1.")
    if p1_cjk < 680:
        warnings.append(f"PDF_P1_THIN: Page 1 abstract has only {p1_cjk} CJK chars (< 680).")
    undef_pages, tofu_pages, sparse_pages, half_blank_pages, commit_pages = [], [], [], [], []
    bottom_overflow_pages, narrow_wrap_pages, mid_sparse_pages = [], [], []
    sparse_tail = False
    ref_page = None
    ref_y0 = 0.0
    ref_pg_h = 842.0
    app_page = None
    app_y0 = 0.0
    app_pg_h = 842.0
    ref_hdr_re = re.compile(r"^(?:[一二三四五六七八九十\d]+[、.．]?)?(?:参考文献|References?)[：:]?$", re.I)
    app_hdr_re = re.compile(r"^(?:附\s*录(?:\s*[A-Z\d一二三四五六七八九十：:\-—].*)?|Appendix(?:\s*[A-Z\d:.\-].*)?)$", re.I)
    for idx, pg in enumerate(doc, start=1):
        t = pg.get_text("text")
        t_nospace = re.sub(r"\s+", "", t)
        if "编号专用页" in t_nospace or (
            "承诺书" in t_nospace
            and any(k in t_nospace for k in ("赛区评阅编号", "全国大学生数学建模竞赛章程", "报名参赛队号", "送全国评阅"))
        ):
            commit_pages.append(idx)
        if "??" in t:
            undef_pages.append(idx)
        if "\ufffd" in t:
            tofu_pages.append(idx)
        pg_h = max(1.0, float(pg.rect.height))
        pg_w = max(1.0, float(pg.rect.width))
        pg_cjk = len(re.findall(r"[\u4e00-\u9fff]", t))
        eff_chars = pg_cjk + len(re.findall(r"[A-Za-z]{2,}", t)) * 2
        n_imgs = len(pg.get_images())
        drawings = pg.get_drawings()
        n_draws = len(drawings)
        img_infos = pg.get_image_info(xrefs=False)
        blks = pg.get_text("blocks")

        # Bottom overflow detection: identify footer page-number block in bottom 12%
        footer_indices = set()
        footer_y0s = []
        for bi, blk in enumerate(blks):
            btxt = str(blk[4]).strip()
            if not btxt or blk[1] < pg_h * 0.88:
                continue
            if re.fullmatch(r"[-–—\s]*\d+[-–—\s]*", btxt) or re.fullmatch(r"第\s*\d+\s*页", btxt):
                cx = 0.5 * (float(blk[0]) + float(blk[2]))
                is_centered = abs(cx - 0.5 * pg_w) <= pg_w * 0.18
                is_deep_margin = float(blk[1]) >= pg_h * 0.92
                if is_centered or is_deep_margin:
                    footer_indices.add(bi)
                    footer_y0s.append(float(blk[1]))
        limit_y = min(max(footer_y0s) - 2.0, pg_h - 36.0) if footer_y0s else (pg_h - 36.0)
        has_bottom_over = False
        for bi, blk in enumerate(blks):
            if bi in footer_indices or not str(blk[4]).strip():
                continue
            if float(blk[3]) > limit_y:
                has_bottom_over = True
                break
        if not has_bottom_over:
            for dr in drawings:
                r = dr.get("rect")
                if r and float(r.y0) > pg_h * 0.50 and float(r.y1) > limit_y:
                    has_bottom_over = True
                    break
        if has_bottom_over:
            bottom_overflow_pages.append(idx)

        # Narrow-column single-CJK vertical wrap detection (width < 28pt, >= 6 stacked 1-2 CJK lines)
        img_bboxes = [im.get("bbox") for im in img_infos if im.get("bbox")]
        narrow_lines = []
        pg_dict = pg.get_text("dict")
        if idx >= 2 and (ref_page is None or app_page is None):
            for blk_d in pg_dict.get("blocks", []):
                if blk_d.get("type") != 0:
                    continue
                for ln in blk_d.get("lines", []):
                    ltxt = "".join(sp.get("text", "") for sp in ln.get("spans", [])).strip()
                    if not ltxt:
                        continue
                    lclean = re.sub(r"\s+", "", ltxt)
                    bb_h = ln.get("bbox")
                    ly0 = float(bb_h[1]) if bb_h else 0.0
                    if ref_page is None and ref_hdr_re.fullmatch(lclean):
                        ref_page = idx
                        ref_y0 = ly0
                        ref_pg_h = pg_h
                    if app_page is None and len(lclean) <= 28 and app_hdr_re.match(ltxt):
                        app_page = idx
                        app_y0 = ly0
                        app_pg_h = pg_h
        for blk_d in pg_dict.get("blocks", []):
            if blk_d.get("type") != 0:
                continue
            for ln in blk_d.get("lines", []):
                ldir = ln.get("dir", (1.0, 0.0))
                if abs(float(ldir[0])) < 0.8:
                    continue  # Exclude vertical/rotated figure y-axis labels
                bb = ln.get("bbox")
                if not bb:
                    continue
                lw = float(bb[2]) - float(bb[0])
                if lw >= 28.0:
                    continue
                ltxt = "".join(sp.get("text", "") for sp in ln.get("spans", [])).strip()
                cjk_in_ln = re.findall(r"[\u4e00-\u9fff]", ltxt)
                if not (1 <= len(cjk_in_ln) <= 2 and len(re.sub(r"\s+", "", ltxt)) <= 3):
                    continue
                cx = 0.5 * (float(bb[0]) + float(bb[2]))
                cy = 0.5 * (float(bb[1]) + float(bb[3]))
                if any(ib[0] <= cx <= ib[2] and ib[1] <= cy <= ib[3] for ib in img_bboxes):
                    continue
                narrow_lines.append((float(bb[0]), float(bb[1]), float(bb[2]), float(bb[3])))
        if len(narrow_lines) >= 6:
            narrow_lines.sort(key=lambda r: (r[0], r[1]))
            x_clusters = []
            for item in narrow_lines:
                placed = False
                for cl in x_clusters:
                    if abs(item[0] - cl[0][0]) < 18.0:
                        min_x = min(min(c[0] for c in cl), item[0])
                        max_x = max(max(c[2] for c in cl), item[2])
                        if max_x - min_x < 28.0:
                            cl.append(item)
                            placed = True
                            break
                if not placed:
                    x_clusters.append([item])
            best_stack = 0
            for cl in x_clusters:
                cl.sort(key=lambda r: r[1])
                cur_stack = 1
                for prev_it, cur_it in zip(cl, cl[1:]):
                    dy = cur_it[1] - prev_it[1]
                    if 0.0 < dy < 26.0:
                        cur_stack += 1
                    else:
                        best_stack = max(best_stack, cur_stack)
                        cur_stack = 1
                best_stack = max(best_stack, cur_stack)
            if best_stack >= 6:
                narrow_wrap_pages.append(f"p{idx}({best_stack}lines)")

        # Compute vertical content coverage ratio excluding bottom page number footer (y0 > 0.90*h)
        max_y = 0.0
        for blk in blks:
            if blk[1] < pg_h * 0.90 and str(blk[4]).strip():
                max_y = max(max_y, float(blk[3]))
        for dr in drawings:
            r = dr.get("rect")
            if r and r.y0 < pg_h * 0.90:
                max_y = max(max_y, float(r.y1))
        for im in img_infos:
            bb = im.get("bbox")
            if bb and bb[1] < pg_h * 0.90:
                max_y = max(max_y, float(bb[3]))
        cov_ratio = max_y / pg_h
        if 2 <= idx < len(doc):
            if eff_chars < 60 and n_imgs == 0 and n_draws < 5:
                sparse_pages.append(idx)
            elif cov_ratio < 0.56 and n_imgs == 0:
                half_blank_pages.append(f"p{idx}({cov_ratio*100:.0f}%)")
            # Mid-page effective vertical union fill ratio (excluding header y<0.08H & footer y>0.92H)
            if len(doc) >= 4:
                next_head = doc[idx].get_text("text")[:160]
                is_pre_appendix = bool(re.search(r"(?:附\s*录|Appendix)", next_head, re.I))
                if not is_pre_appendix:
                    body_top = 0.08 * pg_h
                    body_bot = 0.92 * pg_h
                    body_h = max(1.0, body_bot - body_top)
                    y_intervals = []
                    for bi, blk in enumerate(blks):
                        if bi in footer_indices or not str(blk[4]).strip():
                            continue
                        by0 = max(body_top, float(blk[1]))
                        by1 = min(body_bot, float(blk[3]))
                        if by1 > by0:
                            y_intervals.append((by0, by1))
                    for im in img_infos:
                        bb = im.get("bbox")
                        if not bb:
                            continue
                        iy0 = max(body_top, float(bb[1]))
                        iy1 = min(body_bot, float(bb[3]))
                        if iy1 > iy0:
                            y_intervals.append((iy0, iy1))
                    for dr in drawings:
                        r = dr.get("rect")
                        if not r:
                            continue
                        if (float(r.width) >= 0.95 * pg_w) and (float(r.height) >= 0.95 * pg_h):
                            continue
                        dy0 = max(body_top, float(r.y0))
                        dy1 = min(body_bot, float(r.y1))
                        if dy1 > dy0:
                            y_intervals.append((dy0, dy1))
                    union_h = 0.0
                    if y_intervals:
                        y_intervals.sort()
                        cur_s, cur_e = y_intervals[0]
                        for s_y, e_y in y_intervals[1:]:
                            if s_y <= cur_e + 10.0:
                                if e_y > cur_e:
                                    cur_e = e_y
                            else:
                                union_h += (cur_e - cur_s)
                                cur_s, cur_e = s_y, e_y
                        union_h += (cur_e - cur_s)
                    mid_fill = union_h / body_h
                    if mid_fill < 0.35:
                        mid_sparse_pages.append(f"p{idx}({mid_fill*100:.0f}%)")
        elif idx == len(doc) and len(doc) >= 5:
            if eff_chars < 140 and n_imgs == 0 and cov_ratio < 0.28:
                sparse_tail = (idx, eff_chars, round(cov_ratio * 100.0, 1))
    if commit_pages:
        errors.append(
            f"COMMITMENT_PAGE_IN_BODY: Commitment Letter / Numbering Page detected in compiled PDF on page(s) {commit_pages}."
        )
    if undef_pages:
        errors.append(f"PDF_UNDEF_REF: Undefined '??' reference marker on page(s) {undef_pages}.")
    if tofu_pages:
        errors.append(f"PDF_TOFU: Replacement tofu character (U+FFFD) detected on page(s) {tofu_pages}.")
    if bottom_overflow_pages:
        errors.append(
            f"PDF_BOTTOM_OVERFLOW: Content/table extends into page-number footer or past bottom margin on page(s) {bottom_overflow_pages}."
        )
    if sparse_pages:
        errors.append(f"PDF_SPARSE_PAGE: Sparse/nearly blank non-final page(s) detected: {sparse_pages}.")
    if sparse_tail:
        errors.append(f"PDF_SPARSE_TAIL: Final page p{sparse_tail[0]} has only {sparse_tail[1]} effective chars and {sparse_tail[2]}% vertical fill (tighten spacing to eliminate orphan tail page).")
    if narrow_wrap_pages:
        warnings.append(
            f"PDF_NARROW_COL_WRAP: Narrow column (<28pt) vertical single/double-CJK stacking detected on {narrow_wrap_pages[:6]} (widen tabularx column or switch to landscape/longtable)."
        )
    if half_blank_pages:
        warnings.append(f"PDF_HALF_BLANK: Non-final page(s) with >44% lower blank gap (check float sizing/longtable): {half_blank_pages[:5]}")
    if mid_sparse_pages:
        warnings.append(
            f"PDF_MID_SPARSE_PAGE: Intermediate page(s) have <35% effective vertical content fill "
            f"(typical of sparse float-only pages; adjust float placement/sizing): {mid_sparse_pages[:6]}"
        )
    if ref_page is not None:
        body_pages = (ref_page - 1) if (ref_y0 > 0.35 * ref_pg_h) else (ref_page - 2)
    elif app_page is not None:
        body_pages = (app_page - 1) if (app_y0 > 0.35 * app_pg_h) else (app_page - 2)
    else:
        body_pages = max(0, len(doc) - 1)
    body_pages = max(0, body_pages)
    stats["body_pages"] = body_pages
    if ref_page is not None:
        stats["ref_page"] = ref_page
    if len(doc) >= 10 and body_pages < 24:
        warnings.append(
            f"BODY_PAGES_SHORT: Pure body has only {body_pages} pages (< 24; target 25-30 pure body pages excluding Page 1 abstract, references, and appendices)."
        )
    doc.close()
    return errors, warnings, stats


def audit_log(log_path: str):
    errors, warnings = [], []
    if not os.path.isfile(log_path):
        return errors, warnings
    txt = open(log_path, "r", encoding="utf-8", errors="ignore").read()
    if re.search(r"^! ", txt, re.M):
        errs = re.findall(r"^! .+$", txt, re.M)[:5]
        errors.append(f"LATEX_ERROR: {errs}")
    miss_chars = re.findall(r"Missing character: There is no .+ in font .+", txt)
    if miss_chars:
        errors.append(f"LATEX_MISSING_GLYPH: {len(miss_chars)} missing glyph(s), e.g. {miss_chars[0][:70]}")
    overfulls = [float(x) for x in re.findall(r"Overfull \\hbox \(([0-9.]+)pt too wide\)", txt)]
    hard_over = [x for x in overfulls if x >= 10.0]
    mild_over = [x for x in overfulls if 3.0 <= x < 10.0]
    if hard_over:
        errors.append(f"LATEX_OVERFULL_SEVERE: {len(hard_over)} severe overfull line(s) >= 10pt (max {max(hard_over):.1f}pt).")
    if mild_over:
        warnings.append(f"OVERFULL_HBOX: {len(mild_over)} mild overfull line(s) 3-10pt (max {max(mild_over):.1f}pt).")
    bad10k = len(re.findall(r"Underfull \\hbox \(badness 10000\)", txt))
    if bad10k >= 5:
        warnings.append(f"BADNESS_10000: {bad10k} Underfull \\hbox (badness 10000) warnings.")
    if "There were undefined references" in txt or "There were undefined citations" in txt:
        errors.append("LATEX_UNDEF: Undefined references or citations in compile log.")
    href_math = len(re.findall(r"Token not allowed in a PDF string", txt))
    if href_math >= 3:
        warnings.append(
            f"HYPERREF_MATH_BOOKMARK: {href_math} PDF bookmark math-token warning(s) (wrap math in section titles with \\texorpdfstring{{...}}{{...}})."
        )
    return errors, warnings


def main():
    ap = argparse.ArgumentParser(description="CUMCM Automated Paper Auditor")
    ap.add_argument("tex", help="Path to main .tex file")
    ap.add_argument("--pdf", default="", help="Optional compiled .pdf file")
    ap.add_argument("--log", default="", help="Optional .log file")
    ap.add_argument("--ledger", default="", help="Optional verified_ledger.json single-source numeric ledger path")
    ap.add_argument("--refs-ledger", default="", help="Optional verified_refs.json ledger path")
    ap.add_argument("--fig-sources", default="", help="Optional figure_sources.json registry path")
    ap.add_argument("--require-editable", action="store_true", help="Require editable .svg/.pptx for all figures even without figure_sources.json")
    ap.add_argument("--allow-auto-figure", action="store_true", help="Allow authorized mode: auto figure selection when full pre-drawing docs and audit record exist")
    args = ap.parse_args()

    errs, warns, stats = audit_tex(
        args.tex,
        refs_ledger=args.refs_ledger,
        fig_sources=args.fig_sources,
        require_editable=args.require_editable,
        ledger_path=args.ledger,
        allow_auto_figure=args.allow_auto_figure,
    )
    pdf_p = args.pdf or (args.tex[:-4] + ".pdf" if args.tex.endswith(".tex") else "")
    if pdf_p and os.path.isfile(pdf_p):
        pe, pw, ps = audit_pdf(pdf_p)
        errs.extend(pe)
        warns.extend(pw)
        stats.update(ps)
    log_p = args.log or (args.tex[:-4] + ".log" if args.tex.endswith(".tex") else "")
    if log_p and os.path.isfile(log_p):
        le, lw = audit_log(log_p)
        errs.extend(le)
        warns.extend(lw)

    print("============================================================")
    print(f"CUMCM AUDIT REPORT: {os.path.basename(args.tex)}")
    print(f"Stats: pages={stats.get('pages','?')} | body_pages={stats.get('body_pages','?')} | p1_cjk={stats.get('p1_cjk','?')} | CJK={stats.get('cjk_chars',0)} | "
          f"figs={stats.get('figure_count',0)} | tabs={stats.get('table_count',0)} | refs={stats.get('bib_count',0)}")
    print("============================================================")
    print(f"ERRORS ({len(errs)}):")
    for e in errs:
        print("  [ERROR]", e)
    print(f"WARNINGS ({len(warns)}):")
    for w in warns:
        print("  [WARN] ", w)
    sys.exit(1 if errs else 0)


if __name__ == "__main__":
    main()
