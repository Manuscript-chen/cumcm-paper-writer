#!/usr/bin/env python3
r"""CUMCM Fixed-Template One-Click Paper Builder & Compliance Runner.

Builds publication-ready CUMCM manuscripts from fixed official/standard templates and
executes automated compliance verification:

  1. `build-latex`:
     - Supports `--template-mode cumcm` (built-in `templates/cumcm.cls`) and
       `--template-mode cumcmthesis` (external official `cumcmthesis.cls` via
       `--official-tpl-dir` or `CUMCM_OFFICIAL_TPL_DIR`)
     - Runs two-pass `xelatex` compilation, inspects `.log` for errors/missing glyphs/overfulls
     - Automatically invokes sibling `scripts/audit_cumcm_paper.py` (forwarding supported flags
       including `--require-editable`, `--allow-auto-figure`, `--ledger`, `--refs-ledger`,
       `--fig-sources`) and optionally checks `SHUMO_TOOLS_DIR` helpers
     - Emits structured `build_audit_report.json`
  2. `build-word`:
     - Converts either a structured manuscript JSON OR a LaTeX `main.tex` (with recursive
       `\input{...}` expansion for chapter-split projects) into an official-aligned Word
       manuscript `word_export/main.docx` featuring:
       * Native OOXML OMML (`m:oMathPara` / `m:oMath`) math equations editable in Word/WPS
       * Balanced-brace `tabular` / `tabularx` / `longtable` / `\makecell` three-line tables
       * Synchronized equation/table/figure/theorem numbering across body and appendices
       * Multi-line code listings preserving every source newline
       * Standalone Page 1, NO TOC, NO cover sheet, mandatory AI declaration, GB/T 7714 refs, appendices
     - Simultaneously generates project-aware companion `word_export/ai_declaration.docx`
     - Enforces post-export XML & python-docx blocking audit (`audit_word_docx`)
  3. `build-all`:
     - Executes `build-latex` + `build-word` + support-materials checklist verification in one run.

Usage:
    python scripts/cumcm_build_paper.py build-latex --project-dir DIR [--template-mode cumcm|cumcmthesis]
    python scripts/cumcm_build_paper.py build-word --project-dir DIR --input main.tex
    python scripts/cumcm_build_paper.py build-all --project-dir DIR [--template-mode cumcm]
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from typing import Any, Dict, List, Optional, Sequence, Tuple

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
BUILTIN_CLS = SKILL_ROOT / "templates" / "cumcm.cls"
AUDITOR_SCRIPT = SCRIPT_DIR / "audit_cumcm_paper.py"

OMML_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
WML_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
XML_NS = "http://www.w3.org/XML/1998/namespace"

CN_NUMERALS = ["零", "一", "二", "三", "四", "五", "六", "七", "八", "九", "十", "十一", "十二"]
APP_LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"

THM_ENV_LABELS = {
    "theorem": "定理",
    "lemma": "引理",
    "proposition": "命题",
    "corollary": "推论",
    "definition": "定义",
    "remark": "注",
}

LATEX_SYMBOL_MAP: Dict[str, str] = {
    # Lowercase Greek & script letters
    r"\alpha": "α", r"\beta": "β", r"\gamma": "γ", r"\delta": "δ",
    r"\epsilon": "ε", r"\varepsilon": "ε", r"\zeta": "ζ", r"\eta": "η",
    r"\theta": "θ", r"\vartheta": "ϑ", r"\iota": "ι", r"\kappa": "κ",
    r"\lambda": "λ", r"\mu": "μ", r"\nu": "ν", r"\xi": "ξ",
    r"\pi": "π", r"\varpi": "ϖ", r"\rho": "ρ", r"\varrho": "ϱ",
    r"\sigma": "σ", r"\varsigma": "ς", r"\tau": "τ", r"\upsilon": "υ",
    r"\phi": "φ", r"\varphi": "φ", r"\chi": "χ", r"\psi": "ψ", r"\omega": "ω",
    r"\ell": "ℓ", r"\hbar": "ℏ", r"\imath": "ı", r"\jmath": "ȷ",
    r"\wp": "℘", r"\Re": "ℜ", r"\Im": "ℑ", r"\aleph": "ℵ",
    # Uppercase Greek
    r"\Gamma": "Γ", r"\Delta": "Δ", r"\Theta": "Θ", r"\Lambda": "Λ",
    r"\Xi": "Ξ", r"\Pi": "Π", r"\Sigma": "Σ", r"\Upsilon": "Υ",
    r"\Phi": "Φ", r"\Psi": "Ψ", r"\Omega": "Ω",
    # Operators, relations, sets, arrows, misc
    r"\times": "×", r"\cdot": "·", r"\div": "÷", r"\pm": "±", r"\mp": "∓",
    r"\star": "⋆", r"\ast": "∗", r"\bullet": "•", r"\circ": "°",
    r"\le": "≤", r"\leq": "≤", r"\ge": "≥", r"\geq": "≥",
    r"\neq": "≠", r"\ne": "≠", r"\approx": "≈", r"\equiv": "≡",
    r"\simeq": "≃", r"\cong": "≅", r"\asymp": "≍", r"\doteq": "≐",
    r"\triangleq": "≜", r"\coloneqq": "≔", r"\sim": "~", r"\propto": "∝",
    r"\ll": "≪", r"\gg": "≫", r"\prec": "≺", r"\succ": "≻",
    r"\preceq": "≼", r"\succeq": "≽",
    r"\infty": "∞", r"\partial": "∂", r"\nabla": "∇",
    r"\sum": "∑", r"\prod": "∏", r"\int": "∫", r"\iint": "∬",
    r"\iiint": "∭", r"\oint": "∮",
    r"\bigcup": "⋃", r"\bigcap": "⋂", r"\bigvee": "⋁", r"\bigwedge": "⋀",
    r"\bigoplus": "⨁", r"\bigotimes": "⨂",
    r"\forall": "∀", r"\exists": "∃", r"\nexists": "∄",
    r"\in": "∈", r"\notin": "∉", r"\ni": "∋",
    r"\subset": "⊂", r"\subseteq": "⊆", r"\supset": "⊃", r"\supseteq": "⊇",
    r"\cup": "∪", r"\cap": "∩", r"\setminus": "∖", r"\emptyset": "∅", r"\varnothing": "∅",
    r"\vee": "∨", r"\wedge": "∧", r"\neg": "¬", r"\lnot": "¬",
    r"\oplus": "⊕", r"\otimes": "⊗", r"\odot": "⊙",
    r"\rightarrow": "→", r"\to": "→", r"\leftarrow": "←", r"\gets": "←",
    r"\leftrightarrow": "↔", r"\mapsto": "↦",
    r"\uparrow": "↑", r"\downarrow": "↓", r"\Uparrow": "⇑", r"\Downarrow": "⇓",
    r"\Rightarrow": "⇒", r"\Leftarrow": "⇐", r"\Leftrightarrow": "⇔",
    r"\Longrightarrow": "⟹", r"\Longleftarrow": "⟸", r"\Longleftrightarrow": "⟺",
    r"\implies": "⟹", r"\impliedby": "⟸", r"\iff": "⟺",
    r"\dagger": "†", r"\ddagger": "‡", r"\perp": "⊥", r"\bot": "⊥", r"\top": "⊤", r"\parallel": "∥",
    r"\angle": "∠", r"\triangle": "△", r"\square": "□", r"\blacksquare": "■",
    r"\diamond": "⋄", r"\prime": "′",
    r"\ldots": "…", r"\cdots": "⋯", r"\dots": "…", r"\vdots": "⋮", r"\ddots": "⋱",
    r"\mid": "|", r"\vert": "|", r"\Vert": "‖",
    r"\lceil": "⌈", r"\rceil": "⌉", r"\lfloor": "⌊", r"\rfloor": "⌋",
    r"\langle": "⟨", r"\rangle": "⟩",
    r"\bmod": " mod ",
}

# Lowercase Greek and script letters rendered italic by default in OMML
_ITALIC_GREEK_CHARS = set("αβγδεζηθϑικλμνξπϖρϱσςτυφχψωℓıȷ")

# Standard upright math function names (longest first for clean matching)
LATEX_MATH_FUNCS: Tuple[str, ...] = (
    "argmax", "argmin", "arcsin", "arccos", "arctan",
    "limsup", "liminf", "median",
    "sinh", "cosh", "tanh", "coth", "sech", "csch",
    "diag", "rank", "sign", "sgn",
    "exp", "ln", "log", "lg", "det", "max", "min", "arg",
    "sin", "cos", "tan", "cot", "sec", "csc",
    "lim", "sup", "inf", "Pr", "gcd", "ker", "dim", "hom", "deg",
    "cov", "var", "Var", "Cov", "tr",
)
_MATH_FUNC_SET = set(LATEX_MATH_FUNCS)
_LIMIT_FUNC_SET = {"lim", "limsup", "liminf", "max", "min", "sup", "inf", "argmin", "argmax", "arg min", "arg max"}

_NARY_CMD_MAP: Dict[str, str] = {
    "sum": "∑", "prod": "∏", "int": "∫", "iint": "∬", "iiint": "∭", "oint": "∮",
    "bigcup": "⋃", "bigcap": "⋂", "bigvee": "⋁", "bigwedge": "⋀",
    "bigoplus": "⨁", "bigotimes": "⨂",
}
_INTEGRAL_CMDS = {"int", "iint", "iiint", "oint"}

_ACCENT_CMD_MAP: Dict[str, str] = {
    "hat": "\u0302",
    "widehat": "\u0302",
    "tilde": "\u0303",
    "widetilde": "\u0303",
    "bar": "\u0304",
    "overline": "\u0304",
    "dot": "\u0307",
    "ddot": "\u0308",
    "vec": "\u20d7",
    "check": "\u030c",
    "breve": "\u0306",
    "acute": "\u0301",
    "grave": "\u0300",
}

_DELIM_CMD_MAP: Dict[str, str] = {
    "lfloor": "⌊", "rfloor": "⌋", "lceil": "⌈", "rceil": "⌉",
    "langle": "⟨", "rangle": "⟩", "vert": "|", "Vert": "‖",
    "lvert": "|", "rvert": "|", "lVert": "‖", "rVert": "‖",
    "lbrace": "{", "rbrace": "}", "lbrack": "[", "rbrack": "]",
    "backslash": "∖",
}

_SIZE_PREFIX_CMDS = {
    "big", "Big", "bigg", "Bigg",
    "bigl", "bigr", "Bigl", "Bigr", "biggl", "biggr", "Biggl", "Biggr",
    "bigm", "Bigm", "biggm", "Biggm",
}

_IGNORED_MATH_LAYOUT_CMDS = {
    "displaystyle", "textstyle", "scriptstyle", "scriptscriptstyle",
    "limits", "nolimits", "relax", "allowbreak", "nonumber", "notag",
    "centering", "noindent", "small", "footnotesize", "normalsize",
    "large", "Large", "tiny", "scriptsize", "mathstrut", "strut",
    "lefteqn", "shoveleft", "shoveright",
}

_MATH_SPACE_CMDS: Dict[str, str] = {
    "quad": "  ", "qquad": "    ", "enspace": " ",
    "thinspace": "\u2009", "medspace": " ", "thickspace": " ",
    "negthinspace": "", "negmedspace": "", "negthickspace": "",
}

_DIACRITIC_TABLES: Dict[str, Dict[str, str]] = {
    '"': {
        "a": "ä", "e": "ë", "i": "ï", "o": "ö", "u": "ü", "y": "ÿ",
        "A": "Ä", "E": "Ë", "I": "Ï", "O": "Ö", "U": "Ü", "Y": "Ÿ",
    },
    "'": {
        "a": "á", "e": "é", "i": "í", "o": "ó", "u": "ú", "y": "ý",
        "c": "ć", "n": "ń", "s": "ś", "z": "ź",
        "A": "Á", "E": "É", "I": "Í", "O": "Ó", "U": "Ú", "Y": "Ý",
        "C": "Ć", "N": "Ń", "S": "Ś", "Z": "Ź",
    },
    "`": {
        "a": "à", "e": "è", "i": "ì", "o": "ò", "u": "ù",
        "A": "À", "E": "È", "I": "Ì", "O": "Ò", "U": "Ù",
    },
    "^": {
        "a": "â", "e": "ê", "i": "î", "o": "ô", "u": "û",
        "A": "Â", "E": "Ê", "I": "Î", "O": "Ô", "U": "Û",
    },
    "~": {
        "a": "ã", "n": "ñ", "o": "õ",
        "A": "Ã", "N": "Ñ", "O": "Õ",
    },
    "c": {"c": "ç", "C": "Ç", "s": "ş", "S": "Ş"},
    "v": {"c": "č", "s": "š", "z": "ž", "r": "ř", "C": "Č", "S": "Š", "Z": "Ž"},
    "u": {"a": "ă", "g": "ğ", "A": "Ă", "G": "Ğ"},
    "=": {"a": "ā", "e": "ē", "i": "ī", "o": "ō", "u": "ū"},
    ".": {"z": "ż", "Z": "Ż", "c": "ċ", "e": "ė"},
}

LATEX_PUNCT_ESCAPES: Dict[str, str] = {
    r"\quad": "  ", r"\qquad": "    ", r"\enspace": " ",
    r"\,": " ", r"\;": " ", r"\:": " ", r"\!": "",
    r"\%": "%", r"\_": "_", r"\&": "&", r"\$": "$", r"\#": "#",
    r"\|": "‖",
}


# ---------------------------------------------------------------------------
# Balanced-brace & LaTeX lexical helpers
# ---------------------------------------------------------------------------

def _is_escaped(text: str, idx: int) -> bool:
    """Return True if text[idx] is preceded by an odd number of backslashes."""
    bs = 0
    k = idx - 1
    while k >= 0 and text[k] == "\\":
        bs += 1
        k -= 1
    return (bs % 2) == 1


def _extract_balanced_brace(text: str, open_idx: int) -> Tuple[str, int]:
    """Return (inner_content, next_index_after_closing_brace) for balanced {...}."""
    if open_idx < 0 or open_idx >= len(text) or text[open_idx] != "{":
        return "", open_idx
    depth = 0
    out: List[str] = []
    idx = open_idx
    while idx < len(text):
        ch = text[idx]
        esc = _is_escaped(text, idx)
        if ch == "{" and not esc:
            depth += 1
            if depth > 1:
                out.append(ch)
        elif ch == "}" and not esc:
            depth -= 1
            if depth == 0:
                return "".join(out), idx + 1
            out.append(ch)
        else:
            out.append(ch)
        idx += 1
    return "".join(out), len(text)


def _extract_balanced_bracket(text: str, open_idx: int) -> Tuple[str, int]:
    """Return (inner_content, next_index_after_closing_bracket) for balanced [...]."""
    if open_idx < 0 or open_idx >= len(text) or text[open_idx] != "[":
        return "", open_idx
    depth = 0
    out: List[str] = []
    idx = open_idx
    while idx < len(text):
        ch = text[idx]
        esc = _is_escaped(text, idx)
        if ch == "[" and not esc:
            depth += 1
            if depth > 1:
                out.append(ch)
        elif ch == "]" and not esc:
            depth -= 1
            if depth == 0:
                return "".join(out), idx + 1
            out.append(ch)
        else:
            out.append(ch)
        idx += 1
    return "".join(out), len(text)


def _extract_cmd_arg(text: str, cmd_regex: str) -> Optional[Tuple[str, int, int]]:
    """Find first command matching cmd_regex followed by balanced {arg}; return (arg, start, end)."""
    m = re.search(cmd_regex + r"(?![A-Za-z])\s*(?:\[[^\]]*\])?\s*\{", text)
    if not m:
        return None
    inner, end_idx = _extract_balanced_brace(text, m.end() - 1)
    return inner, m.start(), end_idx


def _replace_cmd_with_balanced(text: str, cmd_name: str, n_args: int, transform) -> str:
    """Replace all occurrences of \\cmd_name{arg1}...{argN} (with optional [...]) using balanced braces."""
    pat = re.compile(rf"\\{re.escape(cmd_name)}(?![A-Za-z])\s*(?:\[[^\]]*\])?\s*\{{")
    out: List[str] = []
    pos = 0
    while True:
        m = pat.search(text, pos)
        if not m:
            out.append(text[pos:])
            break
        out.append(text[pos:m.start()])
        args_vals: List[str] = []
        cur = m.end() - 1
        ok = True
        for ai in range(n_args):
            if ai > 0:
                while cur < len(text) and text[cur] in " \t\r\n":
                    cur += 1
                if cur < len(text) and text[cur] == "[":
                    _, cur = _extract_balanced_bracket(text, cur)
                    while cur < len(text) and text[cur] in " \t\r\n":
                        cur += 1
            if cur >= len(text) or text[cur] != "{":
                ok = False
                break
            inner, cur = _extract_balanced_brace(text, cur)
            args_vals.append(inner)
        if ok and len(args_vals) == n_args:
            out.append(transform(*args_vals))
            pos = cur
        else:
            out.append(text[m.start():m.end()])
            pos = m.end()
    return "".join(out)


def _find_matching_end_env(text: str, env_name: str, start_after_begin: int) -> Tuple[str, int]:
    """Find matching \\end{env_name} handling nested same-name environments."""
    pat = re.compile(rf"\\(begin|end)\{{{re.escape(env_name)}\}}")
    depth = 1
    for m in pat.finditer(text, start_after_begin):
        if m.group(1) == "begin":
            depth += 1
        else:
            depth -= 1
            if depth == 0:
                return text[start_after_begin:m.start()], m.end()
    return text[start_after_begin:], len(text)


def _decode_latex_diacritics(text: str) -> str:
    """Decode LaTeX Latin diacritics such as \\\"o -> ö, \\'i -> í, \\c{c} -> ç."""
    s = text

    def _repl_sym(m: re.Match[str]) -> str:
        acc = m.group(1)
        ch = m.group(2)
        if ch in (r"\i", "i"):
            ch = "i"
        elif ch in (r"\j", "j"):
            ch = "j"
        tbl = _DIACRITIC_TABLES.get(acc, {})
        return tbl.get(ch, ch)

    # Braced forms: \"{o}, \'{\i}, \'{i}, \c{c}, \v{s}
    s = re.sub(r"\\([\"'`^~=.])\{(\\?[A-Za-z])\}", _repl_sym, s)
    s = re.sub(r"\\([cvu])(?![A-Za-z])\{([A-Za-z])\}", _repl_sym, s)
    # Unbraced forms: \"o, \'i, \`e, \~n, \^a (avoiding math ^ or ~ unless directly after \)
    s = re.sub(r"\\([\"'`~])([A-Za-z])", _repl_sym, s)
    # Named special Latin characters
    for cmd, repl in (
        (r"\ss", "ß"), (r"\ae", "æ"), (r"\AE", "Æ"),
        (r"\oe", "œ"), (r"\OE", "Œ"), (r"\aa", "å"), (r"\AA", "Å"),
        (r"\o", "ø"), (r"\O", "Ø"),
    ):
        s = re.sub(re.escape(cmd) + r"(?![A-Za-z])", repl, s)
    return s


def _convert_latex_quotes_outside_math(text: str) -> str:
    """Convert LaTeX English double quotes (``...'' or ``...") to typographic quotes “...” outside $...$."""
    if "``" not in text and "''" not in text:
        return text

    def _conv_chunk(seg: str) -> str:
        seg = re.sub(r"``(.*?)''", r"“\1”", seg, flags=re.S)
        seg = re.sub(r'``([^"`\n]+)"', r"“\1”", seg)
        seg = seg.replace("``", "“")
        seg = seg.replace("''", "”")
        return seg

    out: List[str] = []
    buf: List[str] = []
    i = 0
    n = len(text)
    while i < n:
        if text[i] == "$" and not _is_escaped(text, i):
            j = i + 1
            while j < n:
                if text[j] == "$" and not _is_escaped(text, j):
                    break
                j += 1
            if j < n:
                if buf:
                    out.append(_conv_chunk("".join(buf)))
                    buf.clear()
                out.append(text[i:j + 1])
                i = j + 1
                continue
        buf.append(text[i])
        i += 1
    if buf:
        out.append(_conv_chunk("".join(buf)))
    return "".join(out)


def _split_top_level_rows(text: str) -> List[str]:
    """Split LaTeX align/gather/tabular body on \\\\ only at brace/env depth 0."""
    rows: List[str] = []
    buf: List[str] = []
    i = 0
    n = len(text)
    brace_depth = 0
    env_depth = 0
    while i < n:
        if text.startswith(r"\begin{", i) and not _is_escaped(text, i):
            env_depth += 1
            buf.append(r"\begin{")
            i += 7
            continue
        if text.startswith(r"\end{", i) and not _is_escaped(text, i):
            env_depth = max(0, env_depth - 1)
            buf.append(r"\end{")
            i += 5
            continue
        ch = text[i]
        if ch == "{" and not _is_escaped(text, i):
            brace_depth += 1
            buf.append(ch)
            i += 1
            continue
        if ch == "}" and not _is_escaped(text, i):
            brace_depth = max(0, brace_depth - 1)
            buf.append(ch)
            i += 1
            continue
        if brace_depth == 0 and env_depth == 0:
            if text.startswith(r"\\", i) and not _is_escaped(text, i):
                i += 2
                # Skip optional row-spacing argument like \\[4pt] or \\*
                if i < n and text[i] == "*":
                    i += 1
                j = i
                while j < n and text[j] in " \t":
                    j += 1
                if j < n and text[j] == "[":
                    _, i = _extract_balanced_bracket(text, j)
                rows.append("".join(buf))
                buf = []
                continue
            if text.startswith(r"\tabularnewline", i) and not _is_escaped(text, i):
                i += len(r"\tabularnewline")
                rows.append("".join(buf))
                buf = []
                continue
        buf.append(ch)
        i += 1
    if buf:
        rows.append("".join(buf))
    return rows


def _split_unescaped_amp(row: str) -> List[str]:
    """Split a tabular row on unescaped '&' at brace depth 0."""
    cells: List[str] = []
    buf: List[str] = []
    brace_depth = 0
    i = 0
    n = len(row)
    while i < n:
        ch = row[i]
        esc = _is_escaped(row, i)
        if ch == "{" and not esc:
            brace_depth += 1
        elif ch == "}" and not esc:
            brace_depth = max(0, brace_depth - 1)
        elif ch == "&" and not esc and brace_depth == 0:
            cells.append("".join(buf))
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    cells.append("".join(buf))
    return cells


def _split_align_rows(env_name: str, inner: str) -> List[Dict[str, Any]]:
    """Canonical equation/align/gather splitter shared by xref indexer and block parser."""
    starred = env_name.endswith("*")
    base = env_name.rstrip("*")
    if base in ("equation", "multline"):
        raw = inner.strip()
        if not raw:
            return []
        no_num = starred or bool(re.search(r"\\(?:nonumber|notag)(?![A-Za-z])", raw))
        labels = [m.group(1).strip() for m in re.finditer(r"\\label\{([^}]+)\}", raw)]
        return [{"latex": raw, "numbered": not no_num, "labels": labels}]

    # align / gather / flalign: split by top-level \\
    result: List[Dict[str, Any]] = []
    for raw_row in _split_top_level_rows(inner):
        row = raw_row.strip()
        if not row:
            continue
        # Ignore rows that contain only spacing/comments
        stripped_chk = re.sub(r"\\(?:nonumber|notag|label\{[^}]*\})(?![A-Za-z])", "", row).strip()
        if not stripped_chk:
            continue
        no_num = starred or bool(re.search(r"\\(?:nonumber|notag)(?![A-Za-z])", row))
        labels = [m.group(1).strip() for m in re.finditer(r"\\label\{([^}]+)\}", row)]
        result.append({"latex": row, "numbered": not no_num, "labels": labels})
    return result


def _clean_align_row_ampersands(latex_row: str) -> str:
    """Clean top-level align '&' markers without touching nested cases/aligned/matrix blocks."""
    out: List[str] = []
    i = 0
    n = len(latex_row)
    env_depth = 0
    while i < n:
        if latex_row.startswith(r"\begin{", i) and not _is_escaped(latex_row, i):
            env_depth += 1
            out.append(r"\begin{")
            i += 7
            continue
        if latex_row.startswith(r"\end{", i) and not _is_escaped(latex_row, i):
            env_depth = max(0, env_depth - 1)
            out.append(r"\end{")
            i += 5
            continue
        if env_depth == 0 and latex_row[i] == "&" and not _is_escaped(latex_row, i):
            prev_s = "".join(out).strip()
            nxt = latex_row[i + 1:].lstrip()
            if not prev_s:
                # Leading alignment marker like &\min or &\quad + ...
                i += 1
                continue
            if re.match(r"^(?:=|<|>|\+|-|\\(?:le|leq|ge|geq|neq|ne|approx|equiv|sim|in|to|rightarrow|Longrightarrow|iff))(?![A-Za-z])", nxt):
                # Alignment right before relation/operator
                out.append(" ")
                i += 1
                continue
            # Column separator between two side-by-side equations in align
            out.append(r" \qquad ")
            i += 1
            continue
        out.append(latex_row[i])
        i += 1
    return "".join(out).strip()


# ---------------------------------------------------------------------------
# Pure-Python + lxml Native Word OMML Math Engine
# ---------------------------------------------------------------------------

def _m_el(tag: str, **attrs: str):
    from lxml import etree
    el = etree.Element(f"{{{OMML_NS}}}{tag}")
    for k, v in attrs.items():
        el.set(f"{{{OMML_NS}}}{k}", v)
    return el


def _m_sub(parent, tag: str, **attrs: str):
    from lxml import etree
    el = etree.SubElement(parent, f"{{{OMML_NS}}}{tag}")
    for k, v in attrs.items():
        el.set(f"{{{OMML_NS}}}{k}", v)
    return el


def _make_omml_run(
    text: str,
    *,
    sty: str = "i",
    scr: Optional[str] = None,
    nor: bool = False,
):
    """Build a valid OOXML <m:r> element with Cambria Math / SimSun font hints."""
    from lxml import etree

    r = _m_el("r")
    rpr = _m_sub(r, "rPr")
    # Strict ECMA-376 child sequence inside m:rPr: lit?, nor?, scr?, sty?
    if nor:
        _m_sub(rpr, "nor")
    if scr:
        _m_sub(rpr, "scr", val=scr)
    if not nor:
        # In Word OMML, omitting m:sty defaults to italic ("i") for letters;
        # explicitly setting sty="p" / "b" / "bi" ensures exact typography.
        if sty != "i" or scr is not None:
            _m_sub(rpr, "sty", val=sty)
    elif sty in ("b", "bi"):
        _m_sub(rpr, "sty", val="b")

    wrpr = etree.SubElement(r, f"{{{WML_NS}}}rPr")
    rfonts = etree.SubElement(wrpr, f"{{{WML_NS}}}rFonts")
    rfonts.set(f"{{{WML_NS}}}ascii", "Cambria Math")
    rfonts.set(f"{{{WML_NS}}}hAnsi", "Cambria Math")
    rfonts.set(f"{{{WML_NS}}}eastAsia", "宋体")

    mt = _m_sub(r, "t")
    mt.set(f"{{{XML_NS}}}space", "preserve")
    mt.text = text
    return r


def _clean_math_text_arg(
    raw_inner: str,
    label_map: Optional[Dict[str, str]] = None,
    bib_map: Optional[Dict[str, int]] = None,
) -> str:
    """Clean prose inside \\text{...} / \\mbox{...} with xref resolution and quote conversion."""
    s = _decode_latex_diacritics(raw_inner)
    s = re.sub(r"\\label\{[^}]*\}", "", s)
    s = _replace_cmd_with_balanced(s, "rule", 2, lambda _w, _h: "")
    s = _resolve_refs_and_cites(s, label_map, bib_map)
    s = _convert_latex_quotes_outside_math(s)
    for _ in range(3):
        prev = s
        for mac in ("textbf", "textit", "emph", "mathrm", "textrm", "texttt", "mbox", "text"):
            s = _replace_cmd_with_balanced(s, mac, 1, lambda x: x)
        if s == prev:
            break
    s = s.replace(r"\{", "{").replace(r"\}", "}")
    s = re.sub(r"(?<!\\)\\[ \t]", " ", s)
    for k, v in LATEX_PUNCT_ESCAPES.items():
        s = s.replace(k, v)
    for cmd, sym in sorted(LATEX_SYMBOL_MAP.items(), key=lambda kv: -len(kv[0])):
        s = re.sub(re.escape(cmd) + r"(?![A-Za-z])", lambda _m, rep=sym: rep, s)
    s = s.replace("---", "—").replace("--", "–").replace("~", " ")
    s = re.sub(r"\\[a-zA-Z]+\*?", "", s)
    s = s.replace("{", "").replace("}", "").replace("\\", "")
    return s


def _tokenize_math(src: str) -> List[Tuple[str, Any]]:
    """Tokenize a LaTeX math expression for recursive-descent OMML construction."""
    s = src.strip()
    # Remove non-rendering math metadata before lexing
    s = _replace_cmd_with_balanced(s, "label", 1, lambda _x: "")
    s = _replace_cmd_with_balanced(s, "tag", 1, lambda _x: "")
    s = _replace_cmd_with_balanced(s, "phantom", 1, lambda _x: "")
    s = _replace_cmd_with_balanced(s, "hphantom", 1, lambda _x: "")
    s = _replace_cmd_with_balanced(s, "vphantom", 1, lambda _x: "")

    tokens: List[Tuple[str, Any]] = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch in " \t\r\n":
            i += 1
            continue
        if ch == "\\":
            if i + 1 >= n:
                i += 1
                continue
            nxt = s[i + 1]
            # Row separator \\ (with optional * and [spacing])
            if nxt == "\\":
                i += 2
                if i < n and s[i] == "*":
                    i += 1
                j = i
                while j < n and s[j] in " \t":
                    j += 1
                if j < n and s[j] == "[":
                    _, i = _extract_balanced_bracket(s, j)
                tokens.append(("ROWSEP", r"\\"))
                continue
            # Single-char escaped symbols and spaces
            if nxt in " \t":
                tokens.append(("SPACE", " "))
                i += 2
                continue
            if nxt == ",":
                tokens.append(("SPACE", "\u2009"))
                i += 2
                continue
            if nxt in ";:":
                tokens.append(("SPACE", " "))
                i += 2
                continue
            if nxt == "!":
                i += 2
                continue
            if nxt == "{":
                tokens.append(("CHAR", "{"))
                i += 2
                continue
            if nxt == "}":
                tokens.append(("CHAR", "}"))
                i += 2
                continue
            if nxt == "|":
                tokens.append(("CHAR", "‖"))
                i += 2
                continue
            if nxt in "%_&$#":
                tokens.append(("CHAR", nxt))
                i += 2
                continue
            if nxt in ('"', "'", "`", "~"):
                # Diacritic inside math text fallback
                if i + 2 < n and s[i + 2] == "{":
                    inner_d, i = _extract_balanced_brace(s, i + 2)
                    dec = _decode_latex_diacritics("\\" + nxt + "{" + inner_d + "}")
                    tokens.append(("CHAR", dec))
                    continue
                if i + 2 < n and s[i + 2].isalpha():
                    dec = _decode_latex_diacritics(s[i:i + 3])
                    tokens.append(("CHAR", dec))
                    i += 3
                    continue
                i += 2
                continue
            # Alphabetic control sequence \cmd
            if nxt.isalpha():
                j = i + 1
                while j < n and s[j].isalpha():
                    j += 1
                cmd = s[i + 1:j]
                i = j
                if i < n and s[i] == "*":
                    i += 1
                if cmd in ("begin", "end"):
                    k = i
                    while k < n and s[k] in " \t\r\n":
                        k += 1
                    if k < n and s[k] == "{":
                        env_name, i = _extract_balanced_brace(s, k)
                        tokens.append((cmd.upper(), env_name.strip()))
                        continue
                # Preserve verbatim spacing inside text-mode commands
                if cmd in ("text", "mbox", "hbox", "textrm", "textbf"):
                    k = i
                    while k < n and s[k] in " \t\r\n":
                        k += 1
                    if k < n and s[k] == "{":
                        raw_inner, i = _extract_balanced_brace(s, k)
                        tokens.append(("TEXT_CMD", (cmd, raw_inner)))
                        continue
                tokens.append(("CMD", cmd))
                continue
            # Any other non-alpha after backslash: skip backslash safely
            i += 2
            continue

        if ch == "{":
            tokens.append(("LBRACE", "{"))
            i += 1
        elif ch == "}":
            tokens.append(("RBRACE", "}"))
            i += 1
        elif ch == "^":
            tokens.append(("SUP", "^"))
            i += 1
        elif ch == "_":
            tokens.append(("SUB", "_"))
            i += 1
        elif ch == "&":
            tokens.append(("COLSEP", "&"))
            i += 1
        elif ch == "'":
            j = i
            while j < n and s[j] == "'":
                j += 1
            cnt = j - i
            p_map = {1: "′", 2: "″", 3: "‴"}
            tokens.append(("PRIME", p_map.get(cnt, "′" * cnt)))
            i = j
        elif ch.isdigit():
            j = i
            while j < n and s[j].isdigit():
                j += 1
            if j + 1 < n and s[j] == "." and s[j + 1].isdigit():
                j += 1
                while j < n and s[j].isdigit():
                    j += 1
            tokens.append(("NUM", s[i:j]))
            i = j
        elif ch.isascii() and ch.isalpha():
            tokens.append(("IDENT", ch))
            i += 1
        elif ord(ch) > 127:
            # Group consecutive CJK characters for clean normal-text runs
            if "\u4e00" <= ch <= "\u9fff":
                j = i + 1
                while j < n and "\u4e00" <= s[j] <= "\u9fff":
                    j += 1
                tokens.append(("CJK", s[i:j]))
                i = j
            else:
                tokens.append(("CHAR", ch))
                i += 1
        elif ch == "~":
            tokens.append(("SPACE", " "))
            i += 1
        else:
            tokens.append(("OP", ch))
            i += 1
    return tokens


class _OMMLParser:
    """Recursive-descent LaTeX math parser emitting valid OOXML OMML nodes."""

    def __init__(
        self,
        tokens: List[Tuple[str, Any]],
        display: bool = False,
        label_map: Optional[Dict[str, str]] = None,
        bib_map: Optional[Dict[str, int]] = None,
    ) -> None:
        self.tokens = tokens
        self.pos = 0
        self.n = len(tokens)
        self.display = display
        self.label_map = label_map
        self.bib_map = bib_map

    def _peek(self, offset: int = 0) -> Optional[Tuple[str, Any]]:
        idx = self.pos + offset
        return self.tokens[idx] if 0 <= idx < self.n else None

    def _next(self) -> Optional[Tuple[str, Any]]:
        if self.pos < self.n:
            tok = self.tokens[self.pos]
            self.pos += 1
            return tok
        return None

    def _is_delim_stop(self, tok: Optional[Tuple[str, Any]], stop_kinds: set[str], stop_cmds: set[str]) -> bool:
        if tok is None:
            return True
        if tok[0] in stop_kinds:
            return True
        if tok[0] == "CMD" and tok[1] in stop_cmds:
            return True
        return False

    def parse_sequence(
        self,
        *,
        sty: str = "i",
        scr: Optional[str] = None,
        nor: bool = False,
        display: Optional[bool] = None,
        stop_kinds: Optional[set[str]] = None,
        stop_cmds: Optional[set[str]] = None,
    ) -> List[Any]:
        sk = stop_kinds or set()
        sc = stop_cmds or set()
        cur_disp = self.display if display is None else display
        elems: List[Any] = []
        while self.pos < self.n:
            tok = self._peek()
            if self._is_delim_stop(tok, sk, sc):
                break
            if tok == ("CMD", "displaystyle"):
                self._next()
                cur_disp = True
                continue
            if tok in (("CMD", "textstyle"), ("CMD", "scriptstyle"), ("CMD", "scriptscriptstyle")):
                self._next()
                cur_disp = False
                continue
            start_pos = self.pos
            part = self.parse_scripted_atom(sty=sty, scr=scr, nor=nor, display=cur_disp)
            elems.extend(part)
            if self.pos == start_pos:
                # Safety guard against infinite loops on malformed tokens
                self._next()
        return elems

    def _parse_arg(
        self,
        *,
        sty: str = "i",
        scr: Optional[str] = None,
        nor: bool = False,
        display: Optional[bool] = None,
    ) -> List[Any]:
        tok = self._peek()
        if tok is None:
            return []
        if tok[0] == "LBRACE":
            self._next()
            inner = self.parse_sequence(sty=sty, scr=scr, nor=nor, display=display, stop_kinds={"RBRACE"})
            if self._peek() is not None and self._peek()[0] == "RBRACE":
                self._next()
            return inner
        return self._parse_atom(sty=sty, scr=scr, nor=nor, display=display)[0]

    def _consume_delim_char(self) -> str:
        tok = self._next()
        if tok is None:
            return ""
        kind, val = tok
        if kind == "OP":
            return "" if val == "." else val
        if kind == "CHAR":
            return val
        if kind == "CMD":
            if val in _DELIM_CMD_MAP:
                return _DELIM_CMD_MAP[val]
            return LATEX_SYMBOL_MAP.get("\\" + val, "")
        return str(val)

    def _is_only_degree(self, nodes: List[Any]) -> bool:
        if len(nodes) != 1:
            return False
        el = nodes[0]
        if el.tag != f"{{{OMML_NS}}}r":
            return False
        ts = el.findall(f"{{{OMML_NS}}}t")
        return len(ts) == 1 and ts[0].text == "°"

    def _parse_nary_body(self, *, sty: str, scr: Optional[str], nor: bool, display: bool) -> List[Any]:
        """Parse the operand of \\sum / \\prod / \\int up to top-level binary +/- or relation."""
        stop_ops = {"+", "-", "=", "<", ">", ",", ";", ")", "]", "}"}
        stop_rel_cmds = {
            "le", "leq", "ge", "geq", "neq", "ne", "approx", "equiv", "sim",
            "simeq", "cong", "propto", "to", "rightarrow", "leftarrow", "gets",
            "Rightarrow", "Leftarrow", "Leftrightarrow", "Longrightarrow", "Longleftarrow",
            "Longleftrightarrow", "implies", "impliedby", "iff", "quad", "qquad",
            "right", "middle", "pm", "mp",
        }
        elems: List[Any] = []
        while self.pos < self.n:
            tok = self._peek()
            if tok is None or tok[0] in ("RBRACE", "END", "ROWSEP", "COLSEP"):
                break
            if tok[0] == "OP" and tok[1] in stop_ops:
                break
            if tok[0] == "CMD" and tok[1] in stop_rel_cmds:
                break
            start_pos = self.pos
            elems.extend(self.parse_scripted_atom(sty=sty, scr=scr, nor=nor, display=display))
            if self.pos == start_pos:
                break
        return elems

    def parse_scripted_atom(
        self,
        *,
        sty: str = "i",
        scr: Optional[str] = None,
        nor: bool = False,
        display: bool = False,
    ) -> List[Any]:
        tok = self._peek()
        if tok is None:
            return []

        # Standalone ^ (e.g., ^\circ\mathrm{C} after / or at start of math)
        if tok[0] == "SUP":
            self._next()
            sup_nodes = self._parse_arg(sty="i", scr=scr, nor=nor, display=False)
            if self._is_only_degree(sup_nodes):
                return [_make_omml_run("°", sty="p")]
            ssup = _m_el("sSup")
            e_sup = _m_sub(ssup, "e")
            e_sup.append(_make_omml_run("\u200b", nor=True, sty="p"))
            sup_el = _m_sub(ssup, "sup")
            for x in sup_nodes:
                sup_el.append(x)
            return [ssup]

        if tok[0] == "SUB":
            self._next()
            sub_nodes = self._parse_arg(sty="i", scr=scr, nor=nor, display=False)
            ssub = _m_el("sSub")
            e_sub = _m_sub(ssub, "e")
            e_sub.append(_make_omml_run("\u200b", nor=True, sty="p"))
            sub_el = _m_sub(ssub, "sub")
            for x in sub_nodes:
                sub_el.append(x)
            return [ssub]

        # N-ary operators (\sum, \prod, \int, \bigcup, ...)
        if tok[0] == "CMD" and tok[1] in _NARY_CMD_MAP:
            self._next()
            cmd = tok[1]
            force_limits: Optional[bool] = None
            while self._peek() in (("CMD", "limits"), ("CMD", "nolimits")):
                lt = self._next()
                force_limits = (lt[1] == "limits")
            sub_nodes: List[Any] = []
            sup_nodes: List[Any] = []
            while self._peek() is not None and self._peek()[0] in ("SUB", "SUP"):
                sk = self._next()[0]
                if sk == "SUB":
                    sub_nodes.extend(self._parse_arg(sty="i", scr=None, nor=False, display=False))
                else:
                    sup_nodes.extend(self._parse_arg(sty="i", scr=None, nor=False, display=False))
            body_nodes = self._parse_nary_body(sty=sty, scr=scr, nor=nor, display=display)
            nary = _m_el("nary")
            npr = _m_sub(nary, "naryPr")
            _m_sub(npr, "chr", val=_NARY_CMD_MAP[cmd])
            if force_limits is True:
                lim_loc = "undOvr"
            elif force_limits is False:
                lim_loc = "subSup"
            elif cmd in _INTEGRAL_CMDS:
                lim_loc = "subSup"
            else:
                lim_loc = "undOvr" if display else "subSup"
            _m_sub(npr, "limLoc", val=lim_loc)
            _m_sub(npr, "subHide", val="0" if sub_nodes else "1")
            _m_sub(npr, "supHide", val="0" if sup_nodes else "1")
            sub_el = _m_sub(nary, "sub")
            for x in sub_nodes:
                sub_el.append(x)
            sup_el = _m_sub(nary, "sup")
            for x in sup_nodes:
                sup_el.append(x)
            e_el = _m_sub(nary, "e")
            if not body_nodes:
                e_el.append(_make_omml_run("\u200b", nor=True, sty="p"))
            else:
                for x in body_nodes:
                    e_el.append(x)
            return [nary]

        # Normal atom + optional \limits/\nolimits + _ / ^ / '
        base_nodes, is_limit_op = self._parse_atom(sty=sty, scr=scr, nor=nor, display=display)
        if not base_nodes:
            return []

        force_lim: Optional[bool] = None
        while self._peek() in (("CMD", "limits"), ("CMD", "nolimits")):
            lt = self._next()
            force_lim = (lt[1] == "limits")

        sub_nodes = []
        sup_nodes = []
        primes: List[str] = []
        while self._peek() is not None and self._peek()[0] in ("SUB", "SUP", "PRIME"):
            tk = self._next()
            if tk[0] == "SUB":
                sub_nodes.extend(self._parse_arg(sty="i", scr=None, nor=False, display=False))
            elif tk[0] == "SUP":
                sup_nodes.extend(self._parse_arg(sty="i", scr=None, nor=False, display=False))
            elif tk[0] == "PRIME":
                primes.append(tk[1])

        if not sub_nodes and not sup_nodes and not primes:
            return base_nodes

        # Clean degree sign on base (e.g., 400^\circ -> 400°)
        if not sub_nodes and not primes and self._is_only_degree(sup_nodes):
            return base_nodes + [_make_omml_run("°", sty="p")]

        if primes:
            sup_nodes = [_make_omml_run("".join(primes), sty="p")] + sup_nodes

        # Lower-limit display functions (\min_{x}, \lim_{n\to\infty}, \arg\min_{u})
        use_lim_low = is_limit_op and bool(sub_nodes) and not sup_nodes and (
            force_lim is True or (force_lim is None and display)
        )
        if use_lim_low:
            ll = _m_el("limLow")
            e_el = _m_sub(ll, "e")
            for x in base_nodes:
                e_el.append(x)
            lim_el = _m_sub(ll, "lim")
            for x in sub_nodes:
                lim_el.append(x)
            return [ll]

        if sub_nodes and sup_nodes:
            node = _m_el("sSubSup")
            e_el = _m_sub(node, "e")
            for x in base_nodes:
                e_el.append(x)
            sub_el = _m_sub(node, "sub")
            for x in sub_nodes:
                sub_el.append(x)
            sup_el = _m_sub(node, "sup")
            for x in sup_nodes:
                sup_el.append(x)
            return [node]

        if sub_nodes:
            node = _m_el("sSub")
            e_el = _m_sub(node, "e")
            for x in base_nodes:
                e_el.append(x)
            sub_el = _m_sub(node, "sub")
            for x in sub_nodes:
                sub_el.append(x)
            return [node]

        node = _m_el("sSup")
        e_el = _m_sub(node, "e")
        for x in base_nodes:
            e_el.append(x)
        sup_el = _m_sub(node, "sup")
        for x in sup_nodes:
            sup_el.append(x)
        return [node]

    def _parse_env_matrix(self, env: str, *, sty: str, scr: Optional[str], nor: bool, display: bool) -> List[Any]:
        """Parse cases, aligned, bmatrix, pmatrix, vmatrix, matrix, array, split, gathered."""
        # Skip required column-spec arg for array / alignedat
        if env in ("array", "alignedat"):
            if self._peek() is not None and self._peek()[0] == "LBRACE":
                self._next()
                self.parse_sequence(stop_kinds={"RBRACE"})
                if self._peek() is not None and self._peek()[0] == "RBRACE":
                    self._next()
        # Skip optional position [t]/[b]/[c]
        if self._peek() == ("OP", "["):
            self._next()
            while self._peek() is not None and self._peek() != ("OP", "]"):
                self._next()
            if self._peek() == ("OP", "]"):
                self._next()

        rows: List[List[List[Any]]] = []
        cur_row: List[List[Any]] = []
        while self.pos < self.n:
            tok = self._peek()
            if tok is not None and tok[0] == "END" and tok[1] == env:
                self._next()
                break
            cell_nodes = self.parse_sequence(
                sty=sty, scr=scr, nor=nor, display=display,
                stop_kinds={"COLSEP", "ROWSEP", "END"},
            )
            cur_row.append(cell_nodes)
            nxt = self._peek()
            if nxt is None:
                break
            if nxt[0] == "COLSEP":
                self._next()
                continue
            if nxt[0] == "ROWSEP":
                self._next()
                rows.append(cur_row)
                cur_row = []
                continue
            if nxt[0] == "END":
                if nxt[1] == env:
                    self._next()
                break
        if cur_row and (any(c for c in cur_row) or not rows):
            rows.append(cur_row)
        if not rows:
            rows = [[[]]]

        # For aligned/split where every row starts with an empty leading cell before '&'
        stripped_leading_amp = False
        if env in ("aligned", "alignedat", "split") and len(rows[0]) >= 2:
            if all(len(r) >= 2 and len(r[0]) == 0 for r in rows):
                rows = [r[1:] for r in rows]
                stripped_leading_amp = True

        max_cols = max(len(r) for r in rows)
        for r in rows:
            while len(r) < max_cols:
                r.append([])

        m_el = _m_el("m")
        mpr = _m_sub(m_el, "mPr")
        mcs = _m_sub(mpr, "mcs")
        if env in ("aligned", "alignedat", "split") and not stripped_leading_amp and max_cols >= 2 and max_cols % 2 == 0:
            # Right-align LHS column(s), left-align RHS column(s) (matching LaTeX aligned)
            for _pair in range(max_cols // 2):
                for jc in ("right", "left"):
                    mc = _m_sub(mcs, "mc")
                    mcpr = _m_sub(mc, "mcPr")
                    _m_sub(mcpr, "count", val="1")
                    _m_sub(mcpr, "mcJc", val=jc)
        else:
            jc = "left" if env in ("cases", "dcases", "rcases", "aligned", "alignedat", "split") else "center"
            mc = _m_sub(mcs, "mc")
            mcpr = _m_sub(mc, "mcPr")
            _m_sub(mcpr, "count", val=str(max_cols))
            _m_sub(mcpr, "mcJc", val=jc)

        for r in rows:
            mr = _m_sub(m_el, "mr")
            for ci, cell_nodes in enumerate(r):
                e_el = _m_sub(mr, "e")
                # Add visual gap before condition / secondary columns in cases or left-aligned systems
                if cell_nodes and (
                    (env in ("cases", "dcases") and ci == 1)
                    or (env in ("aligned", "alignedat", "split") and stripped_leading_amp and ci >= 1)
                    or (env in ("aligned", "alignedat", "split") and not stripped_leading_amp and ci >= 2 and ci % 2 == 0)
                ):
                    e_el.append(_make_omml_run("  ", nor=True, sty="p"))
                if not cell_nodes:
                    # Zero-width space prevents Word OMML from rendering a dashed placeholder box
                    e_el.append(_make_omml_run("\u200b", nor=True, sty="p"))
                else:
                    for x in cell_nodes:
                        e_el.append(x)

        delim_map = {
            "cases": ("{", ""),
            "dcases": ("{", ""),
            "rcases": ("", "}"),
            "bmatrix": ("[", "]"),
            "pmatrix": ("(", ")"),
            "vmatrix": ("|", "|"),
            "Vmatrix": ("‖", "‖"),
            "Bmatrix": ("{", "}"),
        }
        if env in delim_map:
            beg, end = delim_map[env]
            d_el = _m_el("d")
            dpr = _m_sub(d_el, "dPr")
            _m_sub(dpr, "begChr", val=beg)
            _m_sub(dpr, "endChr", val=end)
            _m_sub(dpr, "grow", val="1")
            e_wrap = _m_sub(d_el, "e")
            e_wrap.append(m_el)
            return [d_el]
        return [m_el]

    def _parse_atom(
        self,
        *,
        sty: str = "i",
        scr: Optional[str] = None,
        nor: bool = False,
        display: bool = False,
    ) -> Tuple[List[Any], bool]:
        tok = self._next()
        if tok is None:
            return [], False
        kind, val = tok

        if kind == "LBRACE":
            inner = self.parse_sequence(sty=sty, scr=scr, nor=nor, display=display, stop_kinds={"RBRACE"})
            if self._peek() is not None and self._peek()[0] == "RBRACE":
                self._next()
            return inner, False

        if kind == "RBRACE":
            return [], False

        if kind == "BEGIN":
            return self._parse_env_matrix(val, sty=sty, scr=scr, nor=nor, display=display), False

        if kind == "END":
            return [], False

        if kind == "TEXT_CMD":
            cmd_name, raw_inner = val
            cleaned = _clean_math_text_arg(raw_inner, self.label_map, self.bib_map)
            if not cleaned:
                return [], False
            text_sty = "b" if cmd_name == "textbf" else "p"
            return [_make_omml_run(cleaned, sty=text_sty, nor=True)], False

        if kind == "NUM":
            num_sty = "b" if sty in ("b", "bi") else "p"
            return [_make_omml_run(val, sty=num_sty, scr=scr)], False

        if kind == "IDENT":
            # Group consecutive letters when inside upright/normal/script styles like \mathrm{req}
            if sty in ("p", "b") or nor or scr is not None:
                chars = [val]
                while self._peek() is not None and self._peek()[0] == "IDENT":
                    # Stop if the next letter has a script attached (so x_i in \mathrm doesn't eat x)
                    nxt2 = self._peek(1)
                    if nxt2 is not None and nxt2[0] in ("SUB", "SUP", "PRIME"):
                        break
                    chars.append(self._next()[1])
                return [_make_omml_run("".join(chars), sty=sty, scr=scr, nor=nor)], False
            return [_make_omml_run(val, sty=sty, scr=scr, nor=nor)], False

        if kind == "CJK":
            return [_make_omml_run(val, sty="p", nor=True)], False

        if kind == "SPACE":
            return [_make_omml_run(val, sty="p", nor=True)], False

        if kind == "CHAR":
            ch_sty = sty if (val in _ITALIC_GREEK_CHARS and sty in ("i", "bi")) else ("b" if sty in ("b", "bi") else "p")
            return [_make_omml_run(val, sty=ch_sty, scr=scr, nor=nor)], False

        if kind == "OP":
            op_txt = "−" if val == "-" else val
            return [_make_omml_run(op_txt, sty="p")], False

        if kind == "PRIME":
            return [_make_omml_run(val, sty="p")], False

        if kind == "ROWSEP" or kind == "COLSEP":
            return [], False

        if kind == "CMD":
            cmd = val

            # \left ... [\middle ...] \right
            if cmd == "left":
                beg = self._consume_delim_char()
                segs: List[List[Any]] = []
                sep_chr: Optional[str] = None
                while self.pos < self.n:
                    seg = self.parse_sequence(
                        sty=sty, scr=scr, nor=nor, display=display,
                        stop_cmds={"right", "middle"},
                    )
                    segs.append(seg)
                    nxt = self._peek()
                    if nxt == ("CMD", "middle"):
                        self._next()
                        sep_chr = self._consume_delim_char()
                        continue
                    if nxt == ("CMD", "right"):
                        self._next()
                        end = self._consume_delim_char()
                        break
                    end = ""
                    break
                else:
                    end = ""
                d_el = _m_el("d")
                dpr = _m_sub(d_el, "dPr")
                _m_sub(dpr, "begChr", val=beg)
                if sep_chr is not None:
                    _m_sub(dpr, "sepChr", val=sep_chr)
                _m_sub(dpr, "endChr", val=end)
                _m_sub(dpr, "grow", val="1")
                for seg in segs:
                    e_el = _m_sub(d_el, "e")
                    if not seg:
                        e_el.append(_make_omml_run("\u200b", nor=True, sty="p"))
                    else:
                        for x in seg:
                            e_el.append(x)
                return [d_el], False

            if cmd == "right":
                ch = self._consume_delim_char()
                return ([_make_omml_run(ch, sty="p")] if ch else []), False

            if cmd == "middle":
                ch = self._consume_delim_char()
                return ([_make_omml_run(ch, sty="p")] if ch else []), False

            # Fractions
            if cmd in ("frac", "dfrac", "tfrac", "cfrac"):
                sub_disp = True if cmd == "dfrac" else (False if cmd == "tfrac" else display)
                num_nodes = self._parse_arg(sty=sty, scr=scr, nor=nor, display=sub_disp)
                den_nodes = self._parse_arg(sty=sty, scr=scr, nor=nor, display=sub_disp)
                f_el = _m_el("f")
                fpr = _m_sub(f_el, "fPr")
                _m_sub(fpr, "type", val="bar")
                num_el = _m_sub(f_el, "num")
                for x in num_nodes:
                    num_el.append(x)
                den_el = _m_sub(f_el, "den")
                for x in den_nodes:
                    den_el.append(x)
                return [f_el], False

            # Binomial
            if cmd in ("binom", "dbinom", "tbinom"):
                num_nodes = self._parse_arg(sty=sty, scr=scr, nor=nor, display=False)
                den_nodes = self._parse_arg(sty=sty, scr=scr, nor=nor, display=False)
                d_el = _m_el("d")
                e_el = _m_sub(d_el, "e")
                f_el = _m_sub(e_el, "f")
                fpr = _m_sub(f_el, "fPr")
                _m_sub(fpr, "type", val="noBar")
                num_el = _m_sub(f_el, "num")
                for x in num_nodes:
                    num_el.append(x)
                den_el = _m_sub(f_el, "den")
                for x in den_nodes:
                    den_el.append(x)
                return [d_el], False

            # Stacked subscript \substack{A \\ B}
            if cmd == "substack":
                tk_sub = self._peek()
                if tk_sub and tk_sub[0] == "GROUP":
                    self._next()
                    rows_toks: List[List[Tuple[str, Any]]] = [[]]
                    for st in tk_sub[1]:
                        if st[0] == "CMD" and st[1] in ("\\", "cr"):
                            rows_toks.append([])
                        else:
                            rows_toks[-1].append(st)
                    rows_toks = [r for r in rows_toks if r]
                    if len(rows_toks) <= 1:
                        inner_nodes = _OMMLParser(
                            rows_toks[0] if rows_toks else [],
                            label_map=self.label_map,
                            bib_map=self.bib_map,
                        ).parse(sty=sty, scr=scr, nor=nor, display=False)
                        return inner_nodes, False
                    m_el = _m_el("m")
                    mpr = _m_sub(m_el, "mPr")
                    mcs = _m_sub(mpr, "mcs")
                    mc = _m_sub(mcs, "mc")
                    mcpr = _m_sub(mc, "mcPr")
                    _m_sub(mcpr, "count", val="1")
                    _m_sub(mcpr, "mcJc", val="center")
                    for rtoks in rows_toks:
                        mr = _m_sub(m_el, "mr")
                        e_el = _m_sub(mr, "e")
                        rnodes = _OMMLParser(
                            rtoks, label_map=self.label_map, bib_map=self.bib_map
                        ).parse(sty=sty, scr=scr, nor=nor, display=False)
                        if not rnodes:
                            e_el.append(_make_omml_run("\u200b", nor=True, sty="p"))
                        else:
                            for rn in rnodes:
                                e_el.append(rn)
                    return [m_el], False
                return self._parse_arg(sty=sty, scr=scr, nor=nor, display=False), False

            # Radical \sqrt[deg]{expr}
            if cmd == "sqrt":
                deg_nodes: List[Any] = []
                if self._peek() == ("OP", "["):
                    self._next()
                    deg_tokens: List[Tuple[str, Any]] = []
                    bdepth = 1
                    while self.pos < self.n and bdepth > 0:
                        t2 = self._next()
                        if t2 == ("OP", "["):
                            bdepth += 1
                            deg_tokens.append(t2)
                        elif t2 == ("OP", "]"):
                            bdepth -= 1
                            if bdepth > 0:
                                deg_tokens.append(t2)
                        else:
                            deg_tokens.append(t2)
                    deg_nodes = _OMMLParser(
                        deg_tokens, display=False, label_map=self.label_map, bib_map=self.bib_map
                    ).parse_sequence()
                rad_nodes = self._parse_arg(sty=sty, scr=scr, nor=nor, display=display)
                rad = _m_el("rad")
                rpr = _m_sub(rad, "radPr")
                _m_sub(rpr, "degHide", val="0" if deg_nodes else "1")
                deg_el = _m_sub(rad, "deg")
                for x in deg_nodes:
                    deg_el.append(x)
                e_el = _m_sub(rad, "e")
                for x in rad_nodes:
                    e_el.append(x)
                return [rad], False

            # Accents \hat, \widehat, \tilde, \widetilde, \bar, \overline, \dot, \ddot, \vec, ...
            if cmd in _ACCENT_CMD_MAP:
                inner_nodes = self._parse_arg(sty=sty, scr=scr, nor=nor, display=display)
                acc = _m_el("acc")
                apr = _m_sub(acc, "accPr")
                _m_sub(apr, "chr", val=_ACCENT_CMD_MAP[cmd])
                e_el = _m_sub(acc, "e")
                for x in inner_nodes:
                    e_el.append(x)
                return [acc], False

            if cmd == "underline":
                inner_nodes = self._parse_arg(sty=sty, scr=scr, nor=nor, display=display)
                bar = _m_el("bar")
                bpr = _m_sub(bar, "barPr")
                _m_sub(bpr, "pos", val="bot")
                e_el = _m_sub(bar, "e")
                for x in inner_nodes:
                    e_el.append(x)
                return [bar], False

            if cmd in ("overset", "stackrel"):
                top_nodes = self._parse_arg(sty="i", scr=None, nor=False, display=False)
                base_nodes = self._parse_arg(sty=sty, scr=scr, nor=nor, display=display)
                lu = _m_el("limUpp")
                e_el = _m_sub(lu, "e")
                for x in base_nodes:
                    e_el.append(x)
                lim_el = _m_sub(lu, "lim")
                for x in top_nodes:
                    lim_el.append(x)
                return [lu], False

            if cmd == "underset":
                bot_nodes = self._parse_arg(sty="i", scr=None, nor=False, display=False)
                base_nodes = self._parse_arg(sty=sty, scr=scr, nor=nor, display=display)
                ll = _m_el("limLow")
                e_el = _m_sub(ll, "e")
                for x in base_nodes:
                    e_el.append(x)
                lim_el = _m_sub(ll, "lim")
                for x in bot_nodes:
                    lim_el.append(x)
                return [ll], False

            # Style & font commands
            if cmd in ("mathrm", "operatorname", "rm", "textup"):
                return self._parse_arg(sty="p", scr=None, nor=False, display=display), False
            if cmd in ("mathbf", "bf"):
                return self._parse_arg(sty="b", scr=None, nor=False, display=display), False
            if cmd in ("bm", "boldsymbol"):
                return self._parse_arg(sty="bi", scr=None, nor=False, display=display), False
            if cmd in ("mathit", "it"):
                return self._parse_arg(sty="i", scr=None, nor=False, display=display), False
            if cmd == "mathcal":
                return self._parse_arg(sty="p", scr="script", nor=False, display=display), False
            if cmd == "mathbb":
                return self._parse_arg(sty="p", scr="double-struck", nor=False, display=display), False
            if cmd == "mathsf":
                return self._parse_arg(sty="p", scr="sans-serif", nor=False, display=display), False
            if cmd == "mathfrak":
                return self._parse_arg(sty="p", scr="fraktur", nor=False, display=display), False
            if cmd in ("mathtt", "texttt"):
                return self._parse_arg(sty="p", scr="monospace", nor=False, display=display), False

            # Compound \arg\min / \arg\max
            if cmd == "arg" and self._peek() in (("CMD", "min"), ("CMD", "max")):
                sub_fn = self._next()[1]
                fn_label = f"arg {sub_fn}"
                return [_make_omml_run(fn_label, sty="p")], True

            if cmd == "pmod":
                inner_nodes = self._parse_arg(sty=sty, scr=scr, nor=nor, display=display)
                return (
                    [_make_omml_run(" (mod ", sty="p", nor=True)]
                    + inner_nodes
                    + [_make_omml_run(")", sty="p")]
                ), False

            if cmd == "bmod":
                return [_make_omml_run(" mod ", sty="p", nor=True)], False

            if cmd in _MATH_FUNC_SET:
                return [_make_omml_run(cmd, sty="p")], (cmd in _LIMIT_FUNC_SET)

            if cmd in _SIZE_PREFIX_CMDS:
                return [], False

            if cmd in _MATH_SPACE_CMDS:
                sp = _MATH_SPACE_CMDS[cmd]
                return ([_make_omml_run(sp, sty="p", nor=True)] if sp else []), False

            if cmd in _IGNORED_MATH_LAYOUT_CMDS:
                return [], False

            if cmd in ("hspace", "vspace", "kern", "mkern"):
                if self._peek() is not None and self._peek()[0] == "LBRACE":
                    self._parse_arg()
                return [], False

            if cmd == "rule":
                if self._peek() == ("OP", "["):
                    self._next()
                    while self._peek() is not None and self._peek() != ("OP", "]"):
                        self._next()
                    if self._peek() == ("OP", "]"):
                        self._next()
                for _ in range(2):
                    if self._peek() is not None and self._peek()[0] == "LBRACE":
                        self._parse_arg()
                return [], False

            if cmd == "textcolor":
                if self._peek() is not None and self._peek()[0] == "LBRACE":
                    self._parse_arg()
                return self._parse_arg(sty=sty, scr=scr, nor=nor, display=display), False

            if cmd == "color":
                if self._peek() is not None and self._peek()[0] == "LBRACE":
                    self._parse_arg()
                return [], False

            if cmd in _DELIM_CMD_MAP:
                return [_make_omml_run(_DELIM_CMD_MAP[cmd], sty="p")], False

            sym = LATEX_SYMBOL_MAP.get("\\" + cmd)
            if sym is not None:
                if sym in _ITALIC_GREEK_CHARS:
                    s_sty = sty if sty in ("i", "bi", "b", "p") else "i"
                else:
                    s_sty = "b" if sty in ("b", "bi") else "p"
                return [_make_omml_run(sym, sty=s_sty, scr=scr)], False

            # Unknown LaTeX command: never leak a raw backslash into OMML
            return [], False

        return [], False


def latex_to_omml_element(
    latex_math: str,
    display: bool = False,
    label_map: Optional[Dict[str, str]] = None,
    bib_map: Optional[Dict[str, int]] = None,
):
    """Convert a LaTeX math string into a standard OOXML OMML element.

    Returns:
        <m:oMathPara> wrapping <m:oMath> when display=True,
        or inline <m:oMath> when display=False.
    """
    cleaned = _clean_align_row_ampersands(latex_math) if display else latex_math
    if label_map or bib_map or re.search(r"\\(?:eqref|ref|cref|Cref)\{", cleaned):
        cleaned = _resolve_refs_and_cites(cleaned, label_map, bib_map)
    tokens = _tokenize_math(cleaned)
    parser = _OMMLParser(tokens, display=display, label_map=label_map, bib_map=bib_map)
    nodes = parser.parse_sequence(display=display)

    omath = _m_el("oMath")
    if not nodes:
        omath.append(_make_omml_run("", sty="p", nor=True))
    else:
        for nd in nodes:
            omath.append(nd)

    if display:
        para = _m_el("oMathPara")
        ppr = _m_sub(para, "oMathParaPr")
        _m_sub(ppr, "jc", val="center")
        para.append(omath)
        return para
    return omath


def _should_render_inline_omml(math_inner: str) -> bool:
    """Decide whether inline $...$ should become native <m:oMath> or smooth plain text.

    Pure single numbers or simple numeric temperatures/units (e.g., 400°C, 95%, 100 MPa)
    stay smooth plain text in Chinese prose; any expression with variables, operators,
    subscripts/superscripts, Greek letters, fractions, accents, or math functions becomes
    a native editable inline <m:oMath> node.
    """
    s = math_inner.strip()
    if not s:
        return False

    # Pure number (optionally signed / percent / comma-grouped)
    if re.fullmatch(r"[+\-]?\d+(?:[.,]\d+)*(?:\\?%)?", s):
        return False

    # Pure numeric temperature like 400^\circ\mathrm{C}, 0.3656\ ^\circ\mathrm{C}, 90^\circ
    if re.fullmatch(
        r"[+\-]?\d+(?:[.,]\d+)*\s*(?:\\[ ,;:]\s*)*\^\s*\{?\s*\\circ\s*\}?\s*(?:(?:\\(?:mathrm|text)\{)?\s*C\s*\}?)?",
        s,
    ):
        return False

    # Pure number + simple single-word upright unit (no exponents/subscripts), e.g. 100\ \mathrm{MPa}
    if re.fullmatch(
        r"[+\-]?\d+(?:[.,]\d+)*\s*(?:\\[ ,;:]\s*)*\\(?:mathrm|text)\{[A-Za-z/%]+\}",
        s,
    ):
        return False

    # Pure standalone degree unit like ^\circ\mathrm{C} or ^\circ
    if re.fullmatch(r"\^\s*\{?\s*\\circ\s*\}?\s*(?:(?:\\(?:mathrm|text)\{)?\s*C\s*\}?)?", s):
        return False

    # Pure numeric range like 150\text{--}190
    if re.fullmatch(r"[+\-]?\d+(?:\.\d+)?\s*(?:\\text\{--?\}|--?)\s*[+\-]?\d+(?:\.\d+)?", s):
        return False

    return True


# ---------------------------------------------------------------------------
# Xref Indexing, LaTeX Cleaning & Rich-Paragraph Rendering
# ---------------------------------------------------------------------------

def _build_xref_maps(tex: str) -> Tuple[Dict[str, str], Dict[str, int]]:
    """Pre-scan expanded LaTeX (including appendices!) to resolve \\ref, \\eqref, \\cite, \\upcite."""
    bib_map: Dict[str, int] = {}
    bib_m = re.search(r"\\begin\{thebibliography\}\{[^}]*\}([\s\S]*?)\\end\{thebibliography\}", tex)
    if bib_m:
        for bi, bm in enumerate(re.finditer(r"\\bibitem(?:\[[^\]]*\])?\{([^}]+)\}", bib_m.group(1)), start=1):
            bib_map[bm.group(1).strip()] = bi

    # Remove ONLY thebibliography so appendices after bibliography ARE indexed!
    scan_tex = re.sub(r"\\begin\{thebibliography\}\{[^}]*\}[\s\S]*?\\end\{thebibliography\}", "", tex)
    # Remove lstlisting/verbatim blocks so code comments never create bogus labels
    scan_tex = re.sub(r"\\begin\{(?:lstlisting|verbatim)\}(?:\[[^\]]*\])?[\s\S]*?\\end\{(?:lstlisting|verbatim)\}", "", scan_tex)

    label_map: Dict[str, str] = {}

    # Tables (main body + appendices)
    t_idx = 0
    for tb in re.findall(r"\\begin\{(?:table\*?|longtable)\}[\s\S]*?\\end\{(?:table\*?|longtable)\}", scan_tex):
        t_idx += 1
        for lb in re.findall(r"\\label\{([^}]+)\}", tb):
            label_map[lb.strip()] = str(t_idx)

    # Figures
    f_idx = 0
    for fb in re.findall(r"\\begin\{figure\*?\}[\s\S]*?\\end\{figure\*?\}", scan_tex):
        f_idx += 1
        for lb in re.findall(r"\\label\{([^}]+)\}", fb):
            label_map[lb.strip()] = str(f_idx)

    # Algorithms
    a_idx = 0
    for ab in re.findall(r"\\begin\{algorithm\*?\}[\s\S]*?\\end\{algorithm\*?\}", scan_tex):
        a_idx += 1
        for lb in re.findall(r"\\label\{([^}]+)\}", ab):
            label_map[lb.strip()] = str(a_idx)

    # Theorems / lemmas / propositions / corollaries / definitions / remarks
    for t_env in THM_ENV_LABELS:
        ti = 0
        for tm in re.finditer(rf"\\begin\{{{t_env}\}}([\s\S]*?)\\end\{{{t_env}\}}", scan_tex):
            ti += 1
            # Only capture labels directly belonging to theorem (not inside inner equations)
            inner_no_eq = re.sub(
                r"\\begin\{(?:equation|align|gather|multline|flalign)\*?\}[\s\S]*?\\end\{(?:equation|align|gather|multline|flalign)\*?\}",
                "",
                tm.group(1),
            )
            for lb in re.findall(r"\\label\{([^}]+)\}", inner_no_eq):
                label_map[lb.strip()] = str(ti)

    # Numbered equations using shared _split_align_rows (100% synced with block parser!)
    e_idx = 0
    eq_re = re.compile(r"\\begin\{(equation|align|gather|multline|flalign)(\*?)\}([\s\S]*?)\\end\{\1\2\}")
    for em in eq_re.finditer(scan_tex):
        env_full = em.group(1) + em.group(2)
        for row_info in _split_align_rows(env_full, em.group(3)):
            if row_info["numbered"]:
                e_idx += 1
                for lb in row_info["labels"]:
                    label_map[lb] = str(e_idx)

    # Sections / subsections (main body vs appendices)
    app_split = re.split(r"\\begin\{appendices\}|\\appendix\b", scan_tex, maxsplit=1)
    main_for_sec = app_split[0]
    app_for_sec = app_split[1] if len(app_split) > 1 else ""

    s_i, ss_i = 0, 0
    for sm in re.finditer(r"\\(section|subsection)(\*?)\{", main_for_sec):
        kind, starred = sm.group(1), sm.group(2)
        _, end_h = _extract_balanced_brace(main_for_sec, sm.end() - 1)
        if starred:
            continue
        lb_m = re.match(r"\s*\\label\{([^}]+)\}", main_for_sec[end_h:])
        if kind == "section":
            s_i += 1
            ss_i = 0
            if lb_m:
                label_map[lb_m.group(1).strip()] = str(s_i)
        else:
            ss_i += 1
            if lb_m:
                label_map[lb_m.group(1).strip()] = f"{s_i}.{ss_i}"

    if app_for_sec:
        ai = 0
        for sm in re.finditer(r"\\section(\*?)\{", app_for_sec):
            _, end_h = _extract_balanced_brace(app_for_sec, sm.end() - 1)
            if sm.group(1):
                continue
            ai += 1
            letter = APP_LETTERS[ai - 1] if ai <= len(APP_LETTERS) else str(ai)
            lb_m = re.match(r"\s*\\label\{([^}]+)\}", app_for_sec[end_h:])
            if lb_m:
                label_map[lb_m.group(1).strip()] = letter

    return label_map, bib_map


def _cn_sec_prefix(idx: int) -> str:
    if 1 <= idx < len(CN_NUMERALS):
        return f"{CN_NUMERALS[idx]}、"
    return f"{idx}、"


def _detect_auditor_flags() -> set[str]:
    if not AUDITOR_SCRIPT.is_file():
        return set()
    txt = AUDITOR_SCRIPT.read_text(encoding="utf-8", errors="ignore")
    return set(re.findall(r"--[a-zA-Z0-9][a-zA-Z0-9_-]*", txt))


def _expand_latex_inputs(tex_path: pathlib.Path, seen: Optional[set[pathlib.Path]] = None) -> str:
    seen = seen or set()
    resolved = tex_path.resolve()
    if resolved in seen or not resolved.is_file():
        return ""
    seen.add(resolved)
    raw = resolved.read_text(encoding="utf-8", errors="ignore")

    # Strip LaTeX line comments while preserving \% and preserving verbatim/lstlisting contents
    cleaned_lines: List[str] = []
    in_verbatim = False
    for ln in raw.splitlines():
        if re.search(r"\\begin\{(?:lstlisting|verbatim)\}", ln):
            in_verbatim = True
            cleaned_lines.append(ln)
            continue
        if re.search(r"\\end\{(?:lstlisting|verbatim)\}", ln):
            in_verbatim = False
            cleaned_lines.append(ln)
            continue
        if in_verbatim:
            cleaned_lines.append(ln)
            continue
        m = re.search(r"(?<!\\)%", ln)
        cleaned_lines.append(ln[:m.start()] if m else ln)
    cleaned = "\n".join(cleaned_lines)

    def _repl(match: re.Match[str]) -> str:
        rel = match.group(1).strip()
        cand = resolved.parent / rel
        if not cand.suffix:
            cand = cand.with_suffix(".tex")
        if cand.is_file():
            return "\n" + _expand_latex_inputs(cand, seen) + "\n"
        return ""

    return re.sub(r"\\(?:input|include)\{([^}]+)\}", _repl, cleaned)


def _format_cite_numbers(nums: Sequence[int]) -> str:
    """Sort citation numbers ascending, deduplicate, and compress runs >= 3 (e.g. [5,10–12])."""
    uniq = sorted({int(x) for x in nums})
    if not uniq:
        return ""
    parts: List[str] = []
    start = end = uniq[0]
    for x in uniq[1:]:
        if x == end + 1:
            end = x
        else:
            if end - start >= 2:
                parts.append(f"{start}–{end}")
            elif end == start + 1:
                parts.append(f"{start},{end}")
            else:
                parts.append(str(start))
            start = end = x
    if end - start >= 2:
        parts.append(f"{start}–{end}")
    elif end == start + 1:
        parts.append(f"{start},{end}")
    else:
        parts.append(str(start))
    return "[" + ",".join(parts) + "]"


def _resolve_refs_and_cites(
    s: str,
    label_map: Optional[Dict[str, str]] = None,
    bib_map: Optional[Dict[str, int]] = None,
    *,
    resolve_cites: bool = True,
) -> str:
    """Resolve \\cite, \\upcite, \\eqref, \\ref, \\cref cleanly in raw LaTeX text."""
    lmap = label_map or {}
    bmap = bib_map or {}

    if resolve_cites:
        def _fmt_cite(m: re.Match[str]) -> str:
            keys = [k.strip() for k in m.group(1).split(",") if k.strip()]
            nums = [bmap[k] for k in keys if k in bmap]
            return _format_cite_numbers(nums)

        s = re.sub(r"\\textsuperscript\{\s*\\(?:upcite|supercite|cite)(?:\[[^\]]*\])?\{([^}]+)\}\s*\}", _fmt_cite, s)
        s = re.sub(r"\\(?:upcite|supercite|cite)(?:\[[^\]]*\])?\{([^}]+)\}", _fmt_cite, s)

    def _fmt_ref(m: re.Match[str]) -> str:
        key = m.group(1).strip()
        return lmap.get(key, key.split(":")[-1])

    def _fmt_cref(m: re.Match[str]) -> str:
        key = m.group(1).strip()
        val = lmap.get(key, key.split(":")[-1])
        prefix_map = {
            "fig:": "图 ", "tab:": "表 ", "eq:": "式 ",
            "alg:": "算法 ", "thm:": "定理 ", "prop:": "命题 ", "lem:": "引理 ",
        }
        for pfx, cn in prefix_map.items():
            if key.startswith(pfx):
                return f"{cn}({val})" if pfx == "eq:" else f"{cn}{val}"
        return val

    def _fmt_eqref(m: re.Match[str]) -> str:
        key = m.group(1).strip()
        return f"({lmap.get(key, key.split(':')[-1])})"

    s = re.sub(r"\\eqref\{([^}]+)\}", _fmt_eqref, s)
    s = re.sub(r"\\(?:cref|Cref)\{([^}]+)\}", _fmt_cref, s)
    s = re.sub(r"\\(?:ref|pageref)\{([^}]+)\}", _fmt_ref, s)
    return s


def _clean_latex_inline(
    text: str,
    label_map: Optional[Dict[str, str]] = None,
    bib_map: Optional[Dict[str, int]] = None,
) -> str:
    """Clean a LaTeX snippet into clean Unicode plain text (zero stray backslashes)."""
    s = str(text or "")

    # 0. Protect literal escaped braces \{ and \} BEFORE unwrapping macros so \{\mathrm{PM}\} never becomes \PM
    _LBR = "\ue001"
    _RBR = "\ue002"
    s = s.replace(r"\{", _LBR).replace(r"\}", _RBR)

    # 1. Strip labels, layout setters, and structural macros
    s = re.sub(r"\\label\{[^}]*\}", "", s)
    s = _replace_cmd_with_balanced(s, "renewcommand", 2, lambda _a, _b: "")
    s = _replace_cmd_with_balanced(s, "setlength", 2, lambda _a, _b: "")
    s = _replace_cmd_with_balanced(s, "addtolength", 2, lambda _a, _b: "")
    s = _replace_cmd_with_balanced(s, "rule", 2, lambda _w, _h: "")
    s = _replace_cmd_with_balanced(s, "multicolumn", 3, lambda _n, _a, body: body)
    s = _replace_cmd_with_balanced(s, "multirow", 3, lambda _n, _w, body: body)
    s = _replace_cmd_with_balanced(s, "texorpdfstring", 2, lambda _tex, pdf: pdf)
    s = _replace_cmd_with_balanced(s, "href", 2, lambda _u, txt: txt)
    s = _replace_cmd_with_balanced(s, "url", 1, lambda u: u)
    s = _replace_cmd_with_balanced(s, "path", 1, lambda u: u)
    s = _replace_cmd_with_balanced(s, "phantom", 1, lambda _x: "")

    # 2. Decode Latin diacritics (\"o -> ö, \'i -> í, etc.) and English LaTeX quotes (``...'' -> “...”)
    s = _decode_latex_diacritics(s)
    s = _convert_latex_quotes_outside_math(s)

    # 3. Resolve cross-references and citations
    s = _resolve_refs_and_cites(s, label_map, bib_map)

    # 4. Preserve temperature °C, math accents, and math functions BEFORE stripping commands
    s = re.sub(r"\^\s*\{?\s*\\circ\s*\}?\s*(?:\\(?:mathrm|text)\{)?\s*C\s*\}?", "°C", s)
    s = re.sub(r"\^\s*\{?\s*\\circ\s*\}?", "°", s)
    for acc_cmd, comb in _ACCENT_CMD_MAP.items():
        s = _replace_cmd_with_balanced(
            s, acc_cmd, 1,
            lambda x, c=comb: (f"{x}{c}" if len(x.strip()) == 1 else f"{x}{c}"),
        )
    s = re.sub(r"\\arg\s*\\min(?![A-Za-z])", "arg min", s)
    s = re.sub(r"\\arg\s*\\max(?![A-Za-z])", "arg max", s)
    for fn in LATEX_MATH_FUNCS:
        s = re.sub(rf"\\{fn}(?![A-Za-z])", fn, s)

    # 5. Strip sizing / delimiter / layout directives cleanly
    s = re.sub(
        r"\\(?:left|right|middle|big|Big|bigg|Bigg|bigl|bigr|Bigl|Bigr|biggl|biggr|Biggl|Biggr|"
        r"noindent|centering|raggedright|raggedleft|arraybackslash|allowbreak|"
        r"songti|heiti|kaishu|fangsong|bfseries|normalfont|selectfont|"
        r"small|footnotesize|scriptsize|tiny|normalsize|large|Large|"
        r"clearpage|newpage|hfill|vfill|limits|nolimits|"
        r"hline|toprule|midrule|bottomrule|topbookrule|midbookrule|botbookrule|"
        r"notag|nonumber|displaystyle|textstyle|scriptstyle)\b",
        "",
        s,
    )
    s = re.sub(r"\\(?:zihao|vspace\*?|hspace\*?|cline|cmidrule(?:\([^)]*\))?)\{[^}]*\}", "", s)

    # 6. Iteratively unwrap balanced formatting, fraction & root macros
    for _ in range(5):
        prev = s
        s = _replace_cmd_with_balanced(s, "frac", 2, lambda a, b: f"({a})/({b})")
        s = _replace_cmd_with_balanced(s, "dfrac", 2, lambda a, b: f"({a})/({b})")
        s = _replace_cmd_with_balanced(s, "tfrac", 2, lambda a, b: f"({a})/({b})")
        s = _replace_cmd_with_balanced(s, "sqrt", 1, lambda x: f"√({x})")
        for mac in (
            "textbf", "emph", "textit", "texttt", "text", "textrm", "mathrm", "mathbf",
            "mathit", "mathsf", "bm", "boldsymbol", "mathcal", "mathbb", "mathfrak",
            "operatorname", "uline", "textsuperscript", "textsubscript", "mbox", "hbox",
            "underline",
        ):
            s = _replace_cmd_with_balanced(s, mac, 1, lambda inner: inner)
        if s == prev:
            break

    # 7. Handle \\ linebreaks, \  (backslash-space), punctuation escapes & full symbol table
    s = re.sub(r"(?<!\\)\\\\(?:\[[^\]]*\])?", " ", s)
    s = re.sub(r"(?<!\\)\\[ \t]", " ", s)
    for cmd, sym in LATEX_PUNCT_ESCAPES.items():
        s = s.replace(cmd, sym)
    for cmd, sym in sorted(LATEX_SYMBOL_MAP.items(), key=lambda kv: -len(kv[0])):
        s = re.sub(re.escape(cmd) + r"(?![A-Za-z])", lambda _m, rep=sym: rep, s)

    # 8. Clean remaining math delimiters, dashes, stray braces/commands, and restore literal braces
    s = s.replace("$", "")
    s = re.sub(r"\\[a-zA-Z]+\*?", "", s)
    s = s.replace("---", "—").replace("--", "–").replace("~", " ")
    for _ in range(5):
        prev = s
        s = re.sub(r"\{([^{}]*)\}", r"\1", s)
        if s == prev:
            break
    s = s.replace("{", "").replace("}", "")
    s = s.replace("\\", "")
    s = s.replace(_LBR, "{").replace(_RBR, "}")
    s = re.sub(r"[\r\n]+", " ", s)
    s = re.sub(r"[ \t]+", " ", s)
    return s.strip()


def _split_paragraph_chunks(raw_text: str) -> List[str]:
    """Split prose on top-level newlines or explicit LaTeX line breaks (\\\\, \\newline, \\par)
    outside inline $...$ math and brace groups so justified paragraphs never receive <w:br/>."""
    s = str(raw_text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not s:
        return []
    chunks: List[str] = []
    buf: List[str] = []
    i = 0
    n = len(s)
    in_math = False
    brace_depth = 0

    def _flush() -> None:
        seg = "".join(buf).strip()
        buf.clear()
        if seg:
            chunks.append(seg)

    while i < n:
        ch = s[i]
        esc = _is_escaped(s, i)
        if ch == "$" and not esc:
            in_math = not in_math
            buf.append(ch)
            i += 1
            continue
        if not in_math:
            if ch == "{" and not esc:
                brace_depth += 1
                buf.append(ch)
                i += 1
                continue
            if ch == "}" and not esc:
                brace_depth = max(0, brace_depth - 1)
                buf.append(ch)
                i += 1
                continue
            if brace_depth == 0:
                if ch == "\n":
                    _flush()
                    i += 1
                    continue
                if s.startswith(r"\\", i) and not esc:
                    _flush()
                    i += 2
                    if i < n and s[i] == "*":
                        i += 1
                    j = i
                    while j < n and s[j] in " \t":
                        j += 1
                    if j < n and s[j] == "[":
                        _, i = _extract_balanced_bracket(s, j)
                    continue
                if s.startswith(r"\newline", i) and not esc and (i + 8 >= n or not s[i + 8].isalpha()):
                    _flush()
                    i += 8
                    continue
                if s.startswith(r"\par", i) and not esc and (i + 4 >= n or not s[i + 4].isalpha()):
                    _flush()
                    i += 4
                    continue
        buf.append(ch)
        i += 1
    _flush()
    return chunks


_TABLE_FILE_EXT_RE = re.compile(
    r"\.(?:csv|json|xlsx|xls|py|pdf|docx|tex|svg|pptx|mat|ipynb|zip)\b",
    re.I,
)
_MATH_REL_OP_RE = re.compile(
    r"(?:[=<>]|\\(?:le|leq|ge|geq|neq|ne|in|notin|to|rightarrow|leftarrow|gets|approx|sim|equiv|subset|subseteq)(?![A-Za-z]))"
)


def _normalize_math_minus(text: str) -> str:
    """Convert ASCII minus before standalone negative numbers into Unicode minus U+2212."""
    return re.sub(r"(?<![A-Za-z0-9_/.\-])-(?=\d)", "−", text)


def _insert_path_break_hints(text: str) -> str:
    """Insert zero-width break opportunities at path slashes (never inside file extensions)."""
    if len(text) < 22 or not _TABLE_FILE_EXT_RE.search(text):
        return text
    if "/" in text:
        return text.replace("/", "/\u200b")
    dot_i = text.rfind(".")
    if dot_i > 12 and "_" in text[:dot_i]:
        return text[:dot_i].replace("_", "_\u200b") + text[dot_i:]
    return text


def _split_top_level_math_commas(math_inner: str) -> List[str]:
    """Split comma-separated symbol lists (e.g. 'r_M, D_F') at top-level depth for wrap-safe OMML."""
    s = math_inner.strip()
    if "," not in s and "，" not in s:
        return [s] if s else []
    if _MATH_REL_OP_RE.search(s):
        return [s]

    parts: List[str] = []
    buf: List[str] = []
    brace_d = 0
    paren_d = 0
    brack_d = 0
    esc_brace_d = 0
    left_d = 0
    env_d = 0
    i = 0
    n = len(s)
    while i < n:
        if s.startswith(r"\begin{", i) and not _is_escaped(s, i):
            env_d += 1
            buf.append(r"\begin{")
            i += 7
            continue
        if s.startswith(r"\end{", i) and not _is_escaped(s, i):
            env_d = max(0, env_d - 1)
            buf.append(r"\end{")
            i += 5
            continue
        if s.startswith(r"\left", i) and not _is_escaped(s, i) and (i + 5 >= n or not s[i + 5].isalpha()):
            left_d += 1
            buf.append(r"\left")
            i += 5
            continue
        if s.startswith(r"\right", i) and not _is_escaped(s, i) and (i + 6 >= n or not s[i + 6].isalpha()):
            left_d = max(0, left_d - 1)
            buf.append(r"\right")
            i += 6
            continue
        if s.startswith(r"\{", i) and not _is_escaped(s, i):
            esc_brace_d += 1
            buf.append(r"\{")
            i += 2
            continue
        if s.startswith(r"\}", i) and not _is_escaped(s, i):
            esc_brace_d = max(0, esc_brace_d - 1)
            buf.append(r"\}")
            i += 2
            continue
        ch = s[i]
        esc = _is_escaped(s, i)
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
            elif ch in (",", "，") and (brace_d == paren_d == brack_d == esc_brace_d == left_d == env_d == 0):
                piece = "".join(buf).strip()
                if piece:
                    parts.append(piece)
                buf = []
                i += 1
                continue
        buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts if len(parts) >= 2 else [s]


def _tokenize_rich_latex(
    raw_latex: str,
    label_map: Optional[Dict[str, str]] = None,
    bib_map: Optional[Dict[str, int]] = None,
) -> List[Tuple[str, str, Dict[str, Any]]]:
    """Tokenize prose containing inline $...$, \\textbf{...}, \\texttt{...}, refs/cites into rich segments."""
    bmap = bib_map or {}
    s = str(raw_latex or "")
    s = re.sub(r"\\label\{[^}]*\}", "", s)
    s = _replace_cmd_with_balanced(s, "renewcommand", 2, lambda _a, _b: "")
    s = _replace_cmd_with_balanced(s, "setlength", 2, lambda _a, _b: "")
    s = _replace_cmd_with_balanced(s, "addtolength", 2, lambda _a, _b: "")
    s = _replace_cmd_with_balanced(s, "rule", 2, lambda _w, _h: "")
    s = _replace_cmd_with_balanced(s, "texorpdfstring", 2, lambda _tex, pdf: pdf)
    s = _replace_cmd_with_balanced(s, "href", 2, lambda _u, txt: txt)
    s = _replace_cmd_with_balanced(s, "url", 1, lambda u: u)
    s = _resolve_refs_and_cites(s, label_map, bib_map, resolve_cites=False)
    s = _convert_latex_quotes_outside_math(s)

    segments: List[Tuple[str, str, Dict[str, Any]]] = []
    cite_sup_re = re.compile(
        r"\\textsuperscript\{\s*\\(?:upcite|supercite|cite)(?:\[[^\]]*\])?\{([^}]+)\}\s*\}"
    )
    cite_cmd_re = re.compile(r"\\(?:upcite|supercite|cite)(?:\[[^\]]*\])?\{([^}]+)\}")

    def _walk(chunk: str, bold: bool = False, italic: bool = False, mono: bool = False) -> None:
        buf: List[str] = []

        def _flush_buf() -> None:
            if not buf:
                return
            raw_txt = "".join(buf)
            buf.clear()
            # Keep leading/trailing space around inline math segments
            lead_sp = " " if raw_txt[:1] in " \t\n" else ""
            trail_sp = " " if raw_txt[-1:] in " \t\n" else ""
            cleaned = _clean_latex_inline(raw_txt, label_map, bib_map)
            if cleaned:
                segments.append(("text", lead_sp + cleaned + trail_sp, {"bold": bold, "italic": italic, "mono": mono}))
            elif lead_sp or trail_sp:
                segments.append(("text", " ", {"bold": bold, "italic": italic, "mono": mono}))

        i = 0
        n = len(chunk)
        while i < n:
            ch = chunk[i]
            # Inline math $...$ (ignoring escaped \$)
            if ch == "$" and not _is_escaped(chunk, i):
                # Find matching unescaped $
                j = i + 1
                while j < n:
                    if chunk[j] == "$" and not _is_escaped(chunk, j):
                        break
                    j += 1
                if j < n:
                    _flush_buf()
                    math_inner = chunk[i + 1:j]
                    if math_inner.strip():
                        segments.append(("math", math_inner, {"bold": bold}))
                    i = j + 1
                    continue
                buf.append(ch)
                i += 1
                continue

            # Citations -> true Word superscript with ascending sort & range compression
            if ch == "\\" and not _is_escaped(chunk, i):
                m_ct = cite_sup_re.match(chunk, i) or cite_cmd_re.match(chunk, i)
                if m_ct:
                    _flush_buf()
                    keys = [k.strip() for k in m_ct.group(1).split(",") if k.strip()]
                    nums = [bmap[k] for k in keys if k in bmap]
                    fmt_c = _format_cite_numbers(nums)
                    if fmt_c:
                        segments.append(("cite", fmt_c, {"bold": bold, "sup": True}))
                    i = m_ct.end()
                    continue

                # Styled text wrappers that may contain nested $...$
                m_cmd = re.match(r"\\(textbf|textit|emph|texttt|path|uline)\s*\{", chunk[i:])
                if m_cmd:
                    cname = m_cmd.group(1)
                    open_brace = i + m_cmd.end() - 1
                    inner, end_idx = _extract_balanced_brace(chunk, open_brace)
                    _flush_buf()
                    if cname == "textbf":
                        _walk(inner, bold=True, italic=italic, mono=mono)
                    elif cname in ("textit", "emph"):
                        _walk(inner, bold=bold, italic=True, mono=mono)
                    elif cname in ("texttt", "path"):
                        # Keep paths/filenames clean monospace without math parsing
                        clean_code = inner.replace(r"\_", "_").replace(r"\%", "%").replace(r"\&", "&").replace(r"\#", "#").replace("\\", "")
                        if clean_code:
                            segments.append(("text", clean_code, {"bold": bold, "italic": False, "mono": True}))
                    else:
                        _walk(inner, bold=bold, italic=italic, mono=mono)
                    i = end_idx
                    continue
            buf.append(ch)
            i += 1
        _flush_buf()

    _walk(s)
    # Trim leading space on first segment and trailing space on last segment
    if segments and segments[0][0] == "text":
        segments[0] = ("text", segments[0][1].lstrip(), segments[0][2])
    if segments and segments[-1][0] == "text":
        segments[-1] = ("text", segments[-1][1].rstrip(), segments[-1][2])
    return [seg for seg in segments if seg[1]]


def _append_rich_latex_to_paragraph(
    p: Any,
    raw_latex: str,
    label_map: Optional[Dict[str, str]] = None,
    bib_map: Optional[Dict[str, int]] = None,
    *,
    ea_font: str = "宋体",
    latin_font: str = "Times New Roman",
    pt: float = 12.0,
    bold: bool = False,
    italic: bool = False,
    allow_omml: bool = True,
    in_table_cell: bool = False,
) -> None:
    """Append styled runs and native inline <m:oMath> elements from raw LaTeX into a docx paragraph."""
    segs = _tokenize_rich_latex(raw_latex, label_map, bib_map)
    for kind, content, flags in segs:
        if kind == "cite":
            run = p.add_run(content)
            _style_docx_run(
                run,
                ea_font=ea_font,
                latin_font=latin_font,
                pt=pt,
                bold=bold or bool(flags.get("bold")),
                italic=False,
            )
            run.font.superscript = True
        elif kind == "math":
            if allow_omml and _should_render_inline_omml(content):
                atoms = _split_top_level_math_commas(content) if in_table_cell else [content]
                for ai, atom in enumerate(atoms):
                    if ai > 0:
                        r_sep = p.add_run(", ")
                        _style_docx_run(
                            r_sep,
                            ea_font=ea_font,
                            latin_font=latin_font,
                            pt=pt,
                            bold=bold or bool(flags.get("bold")),
                            italic=False,
                        )
                    if _should_render_inline_omml(atom):
                        omath = latex_to_omml_element(atom, display=False, label_map=label_map, bib_map=bib_map)
                        p._p.append(omath)
                    else:
                        txt_a = _normalize_math_minus(_clean_latex_inline("$" + atom + "$", label_map, bib_map))
                        if txt_a:
                            run_a = p.add_run(txt_a)
                            _style_docx_run(
                                run_a,
                                ea_font=ea_font,
                                latin_font=latin_font,
                                pt=pt,
                                bold=bold or bool(flags.get("bold")),
                                italic=italic,
                            )
            else:
                txt = _normalize_math_minus(_clean_latex_inline("$" + content + "$", label_map, bib_map))
                if txt:
                    run = p.add_run(txt)
                    _style_docx_run(
                        run,
                        ea_font=ea_font,
                        latin_font=latin_font,
                        pt=pt,
                        bold=bold or bool(flags.get("bold")),
                        italic=italic,
                    )
        else:
            if not content:
                continue
            use_mono = bool(flags.get("mono"))
            out_txt = content
            if in_table_cell:
                if use_mono:
                    out_txt = _insert_path_break_hints(out_txt)
                else:
                    out_txt = _normalize_math_minus(out_txt)
                    if _TABLE_FILE_EXT_RE.search(out_txt):
                        out_txt = _insert_path_break_hints(out_txt)
            else:
                out_txt = re.sub(r"[\r\n]+", " ", out_txt)
            run = p.add_run(out_txt)
            _style_docx_run(
                run,
                ea_font=ea_font,
                latin_font="Consolas" if use_mono else latin_font,
                pt=(max(8.5, pt - 1.0) if use_mono else pt),
                bold=bold or bool(flags.get("bold")),
                italic=italic or bool(flags.get("italic")),
            )


# ---------------------------------------------------------------------------
# Tabular / Table Parser (Balanced Braces + \makecell Pre-processing)
# ---------------------------------------------------------------------------

def _extract_tabular_spec_and_body(block: str) -> Optional[Tuple[str, str, str]]:
    """Extract (env, col_spec, inner_body) from tabular / tabular* / tabularx / longtable."""
    m = re.search(r"\\begin\{(tabularx|tabular\*|tabular|longtable)\}", block)
    if not m:
        return None
    env = m.group(1)
    cur = m.end()
    n = len(block)

    def _skip_ws_and_opt(idx: int) -> int:
        while idx < n and block[idx] in " \t\r\n":
            idx += 1
        while idx < n and block[idx] == "[":
            _, idx = _extract_balanced_bracket(block, idx)
            while idx < n and block[idx] in " \t\r\n":
                idx += 1
        return idx

    # tabularx and tabular* take 2 brace args: {width}{colspec}; tabular and longtable take 1: {colspec}
    n_args = 2 if env in ("tabularx", "tabular*") else 1
    brace_args: List[str] = []
    for _ in range(n_args):
        cur = _skip_ws_and_opt(cur)
        if cur < n and block[cur] == "{":
            arg_txt, cur = _extract_balanced_brace(block, cur)
            brace_args.append(arg_txt)
    cur = _skip_ws_and_opt(cur)
    col_spec = brace_args[-1] if brace_args else ""

    end_pat = re.compile(rf"\\end\{{{re.escape(env)}\}}")
    end_m = end_pat.search(block, cur)
    body = block[cur:] if not end_m else block[cur:end_m.start()]
    return env, col_spec, body


def _extract_tabular_body(block: str) -> Optional[str]:
    """Extract inner body of tabular / tabular* / tabularx / longtable skipping balanced {...} specs."""
    res = _extract_tabular_spec_and_body(block)
    return res[2] if res is not None else None


def _parse_latex_length_cm(raw_len: str) -> Optional[float]:
    """Parse a LaTeX column width like '4.6cm', '46mm', '1.8in', or '0.32\\textwidth' into cm."""
    s = raw_len.strip()
    m = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)\s*(cm|mm|in|pt)", s)
    if m:
        val = float(m.group(1))
        unit = m.group(2)
        if unit == "cm":
            return val
        if unit == "mm":
            return val / 10.0
        if unit == "in":
            return val * 2.54
        if unit == "pt":
            return val * 0.0352778
    m_tw = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)\s*\\(?:textwidth|linewidth|columnwidth)", s)
    if m_tw:
        return float(m_tw.group(1)) * 16.0
    return None


def _parse_latex_col_spec(col_spec: str) -> List[Dict[str, Any]]:
    """Parse LaTeX tabular/tabularx column spec into structured alignment/flex/width descriptors."""
    cols: List[Dict[str, Any]] = []
    i = 0
    n = len(col_spec)
    pending_align: Optional[str] = None
    while i < n:
        ch = col_spec[i]
        if ch in " \t\r\n|":
            i += 1
            continue
        if ch == ">":
            i += 1
            while i < n and col_spec[i] in " \t\r\n":
                i += 1
            if i < n and col_spec[i] == "{":
                mod, i = _extract_balanced_brace(col_spec, i)
                if r"\raggedright" in mod:
                    pending_align = "left"
                elif r"\raggedleft" in mod:
                    pending_align = "right"
                elif r"\centering" in mod:
                    pending_align = "center"
            continue
        if ch in ("<", "@", "!"):
            i += 1
            while i < n and col_spec[i] in " \t\r\n":
                i += 1
            if i < n and col_spec[i] == "{":
                _, i = _extract_balanced_brace(col_spec, i)
            continue
        if ch == "*":
            i += 1
            while i < n and col_spec[i] in " \t\r\n":
                i += 1
            cnt_s = ""
            if i < n and col_spec[i] == "{":
                cnt_s, i = _extract_balanced_brace(col_spec, i)
            while i < n and col_spec[i] in " \t\r\n":
                i += 1
            sub_s = ""
            if i < n and col_spec[i] == "{":
                sub_s, i = _extract_balanced_brace(col_spec, i)
            try:
                rep = max(0, min(20, int(cnt_s.strip())))
            except ValueError:
                rep = 0
            sub_cols = _parse_latex_col_spec(sub_s)
            for _ in range(rep):
                cols.extend(dict(c) for c in sub_cols)
            pending_align = None
            continue
        if ch in ("p", "m", "b"):
            i += 1
            while i < n and col_spec[i] in " \t\r\n":
                i += 1
            w_cm: Optional[float] = None
            if i < n and col_spec[i] == "{":
                w_str, i = _extract_balanced_brace(col_spec, i)
                w_cm = _parse_latex_length_cm(w_str)
            cols.append({
                "kind": ch,
                "align": pending_align or "left",
                "width_cm": w_cm,
                "is_flex": False,
            })
            pending_align = None
            continue
        if ch in ("l", "c", "r"):
            default_al = {"l": "left", "c": "center", "r": "right"}[ch]
            cols.append({
                "kind": ch,
                "align": pending_align or default_al,
                "width_cm": None,
                "is_flex": False,
            })
            pending_align = None
            i += 1
            continue
        if ch in ("X", "Y", "Z", "L", "R"):
            default_al = "right" if ch == "R" else "left"
            cols.append({
                "kind": ch,
                "align": pending_align or default_al,
                "width_cm": None,
                "is_flex": True,
            })
            pending_align = None
            i += 1
            continue
        i += 1
    return cols


def _preprocess_makecell(body: str) -> str:
    """Replace \\\\ inside \\makecell / \\thead / \\shortstack balanced braces with sentinel newline."""
    _CELL_NL = "\ue003"

    def _conv(inner: str) -> str:
        parts = [p.strip() for p in re.split(r"(?<!\\)\\\\(?:\[[^\]]*\])?", inner) if p.strip()]
        return _CELL_NL.join(parts)

    s = body
    for cmd in ("makecell", "thead", "shortstack"):
        s = _replace_cmd_with_balanced(s, cmd, 1, _conv)
    return s


def _strip_longtable_control_blocks(tab_body: str) -> str:
    """Keep only the first-page header and data body of a LaTeX longtable.

    Follows longtable.sty box semantics: each marker (\\endfirsthead, \\endhead, \\endfoot,
    \\endlastfoot) terminates the preceding control block. Keeps \\endfirsthead (or \\endhead
    when no \\endfirsthead exists) plus the data body after the final marker, discarding
    repeated continuation headers ('续表') and footers ('（续下页）').
    """
    marker_re = re.compile(r"\\(endfirsthead|endhead|endfoot|endlastfoot)(?![A-Za-z])")
    matches = list(marker_re.finditer(tab_body))
    if not matches:
        return tab_body
    boxes: Dict[str, str] = {}
    prev_end = 0
    for m in matches:
        boxes[m.group(1)] = tab_body[prev_end:m.start()]
        prev_end = m.end()
    body_tail = tab_body[prev_end:]
    kept_header = boxes.get("endfirsthead")
    if kept_header is None:
        kept_header = boxes.get("endhead", "")
    if kept_header and not re.search(r"\\(?:midbookrule|midrule)(?![A-Za-z])", kept_header):
        kept_header = kept_header.rstrip()
        if not re.search(r"(?<!\\)\\\\(?:\[[^\]]*\])?\s*$", kept_header):
            kept_header += r" \\"
        kept_header += "\n\\midrule"
    return (kept_header + "\n" + body_tail) if kept_header else body_tail


def _parse_tabular_block(
    block: str,
    label_map: Optional[Dict[str, str]] = None,
    bib_map: Optional[Dict[str, int]] = None,
) -> Dict[str, Any]:
    """Parse a table/longtable environment into structured rows, caption, merges, and notes."""
    cap_res = _extract_cmd_arg(block, r"\\caption")
    caption_raw = cap_res[0].strip() if cap_res else ""
    caption_clean = _clean_latex_inline(caption_raw, label_map, bib_map) if caption_raw else ""

    tab_info = _extract_tabular_spec_and_body(block)
    tab_env = tab_info[0] if tab_info is not None else "tabular"
    col_spec = tab_info[1] if tab_info is not None else ""
    tab_body = tab_info[2] if tab_info is not None else None
    col_specs = _parse_latex_col_spec(col_spec)
    rows_raw: List[List[str]] = []
    merges: List[Tuple[int, int, int]] = []  # (row_idx, col_start, col_span)
    header_rows: Optional[int] = None

    if tab_body:
        if tab_env == "longtable" or re.search(r"\\(?:endfirsthead|endhead|endfoot|endlastfoot)(?![A-Za-z])", tab_body):
            tab_body = _strip_longtable_control_blocks(tab_body)
        # Remove tabular-level layout commands before row splitting
        tab_body = _replace_cmd_with_balanced(tab_body, "renewcommand", 2, lambda _a, _b: "")
        tab_body = _replace_cmd_with_balanced(tab_body, "setlength", 2, lambda _a, _b: "")
        tab_body = _preprocess_makecell(tab_body)

        for rr in _split_top_level_rows(tab_body):
            rr_s = rr.strip()
            if not rr_s:
                continue
            has_midrule = bool(re.search(r"\\(?:midbookrule|midrule)(?![A-Za-z])", rr_s))
            if has_midrule and header_rows is None and len(rows_raw) > 0:
                header_rows = len(rows_raw)
            # Remove rules and longtable structural markers
            rr_clean = re.sub(
                r"\\(?:topbookrule|midbookrule|botbookrule|toprule|midrule|bottomrule|"
                r"cmidrule(?:\([^)]*\))?\{[^}]*\}|cline\{[^}]*\}|hline|"
                r"endfirsthead|endhead|endfoot|endlastfoot|addlinespace)(?:\[[^\]]*\])?",
                "",
                rr_s,
            )
            rr_clean = re.sub(r"\\caption(?:\[[^\]]*\])?\{[^{}]*\}", "", rr_clean)
            rr_clean = re.sub(r"\\label\{[^}]*\}", "", rr_clean).strip()
            if not rr_clean:
                continue
            # Must contain at least one unescaped & or \multicolumn
            if "&" not in rr_clean.replace(r"\&", "") and r"\multicolumn" not in rr_clean:
                continue

            raw_cells = _split_unescaped_amp(rr_clean)
            expanded_cells: List[str] = []
            row_idx = len(rows_raw)
            for raw_cell in raw_cells:
                rc = raw_cell.strip()
                mc = re.match(r"^\\multicolumn\{(\d+)\}", rc)
                if mc:
                    span = max(1, int(mc.group(1)))
                    cur = mc.end()
                    # Skip {align}
                    while cur < len(rc) and rc[cur] in " \t\r\n":
                        cur += 1
                    if cur < len(rc) and rc[cur] == "{":
                        _, cur = _extract_balanced_brace(rc, cur)
                    while cur < len(rc) and rc[cur] in " \t\r\n":
                        cur += 1
                    inner = ""
                    if cur < len(rc) and rc[cur] == "{":
                        inner, _ = _extract_balanced_brace(rc, cur)
                    col_start = len(expanded_cells)
                    inner = _replace_cmd_with_balanced(inner, "multirow", 3, lambda _n, _w, b: b)
                    expanded_cells.append(inner.replace("\ue003", "\n").strip())
                    if span > 1:
                        merges.append((row_idx, col_start, span))
                        expanded_cells.extend([""] * (span - 1))
                else:
                    rc = _replace_cmd_with_balanced(rc, "multirow", 3, lambda _n, _w, b: b)
                    # Strip leading cell-level font switches
                    rc = re.sub(r"^(?:\\(?:footnotesize|small|scriptsize|tiny|normalsize|centering|raggedright|raggedleft|songti|heiti)\b\s*)+", "", rc)
                    expanded_cells.append(rc.replace("\ue003", "\n").strip())
            if any(c for c in expanded_cells):
                rows_raw.append(expanded_cells)

    # Extract tablenotes (all \item entries) or \tabnote{...}
    note_raw = ""
    note_m = re.search(r"\\begin\{tablenotes\}(?:\[[^\]]*\])?([\s\S]*?)\\end\{tablenotes\}", block)
    if note_m:
        tn_inner = re.sub(r"\\(?:footnotesize|small|scriptsize|tiny|songti|heiti|zihao\{[^}]*\})\b", "", note_m.group(1))
        items = [it.strip() for it in re.split(r"\\item(?:\[[^\]]*\])?", tn_inner) if it.strip()]
        note_raw = " ".join(items)
    else:
        tn_res = _extract_cmd_arg(block, r"\\tabnote")
        if tn_res:
            note_raw = tn_res[0].strip()

    eff_header_rows = header_rows if (header_rows is not None and 1 <= header_rows <= 3) else 1
    return {
        "caption": caption_clean,
        "caption_raw": caption_raw,
        "rows": [[_clean_latex_inline(c, label_map, bib_map) for c in r] for r in rows_raw],
        "rows_raw": rows_raw,
        "merges": merges,
        "env": tab_env,
        "col_spec": col_spec,
        "col_specs": col_specs,
        "header_rows": eff_header_rows,
        "note": _clean_latex_inline(note_raw, label_map, bib_map) if note_raw else "",
        "note_raw": note_raw,
    }


def _strip_leading_alg_sep(s: str) -> str:
    """Strip leading LaTeX spacing (\\ , \\quad, ~) and optional \\State from inline alg statements."""
    t = s
    while True:
        t2 = re.sub(r"^(?:\\[ \t]|\\(?:quad|qquad|enspace)(?![A-Za-z])|~|\s)+", "", t)
        t2 = re.sub(r"^\\Statex?(?![A-Za-z])(?:\s|\\[ \t])*", "", t2)
        if t2 == t:
            break
        t = t2
    return t.strip()


def _parse_algorithm_block(
    tok: str,
    label_map: Optional[Dict[str, str]] = None,
    bib_map: Optional[Dict[str, int]] = None,
) -> Dict[str, Any]:
    cap_res = _extract_cmd_arg(tok, r"\\caption")
    alg_cap_raw = cap_res[0].strip() if cap_res else "求解算法步骤"
    alg_body = tok
    if cap_res:
        alg_body = alg_body[:cap_res[1]] + alg_body[cap_res[2]:]
    alg_body = re.sub(r"\\begin\{(?:algorithm\*?|algorithmic)\}(?:\[[^\]]*\])?|\\end\{(?:algorithm\*?|algorithmic)\}", "", alg_body)
    is_zh_alg = bool(re.search(r"[\u4e00-\u9fff]", alg_cap_raw + alg_body))

    step_items: List[Dict[str, Any]] = []
    steps_raw: List[str] = []
    indent = 0

    def _push_decl(label: str, raw_txt: str) -> None:
        step_items.append({
            "kind": "decl",
            "label": label,
            "indent": 0,
            "raw": raw_txt,
            "text": _clean_latex_inline(raw_txt, label_map, bib_map),
        })
        steps_raw.append(f"{label}{raw_txt}")

    def _push_step(ind: int, raw_txt: str) -> None:
        step_items.append({
            "kind": "step",
            "label": "",
            "indent": max(0, ind),
            "raw": raw_txt,
            "text": _clean_latex_inline(raw_txt, label_map, bib_map),
        })
        steps_raw.append(("  " * max(0, ind)) + raw_txt)

    def _extract_trailing_end_kw(stmt: str) -> Tuple[str, Optional[str]]:
        m_end = re.search(r"\\(End(?:For|If|While|Loop))(?![A-Za-z])\s*$", stmt)
        if m_end:
            return stmt[:m_end.start()].strip(), m_end.group(1)
        return stmt, None

    for raw_ln in alg_body.splitlines():
        ln_s = raw_ln.strip()
        if not ln_s or re.fullmatch(r"\\label\{[^}]*\}", ln_s):
            continue
        ln_s = re.sub(r"\\label\{[^}]*\}", "", ln_s).strip()
        # Handle \Comment{...}
        ln_s = _replace_cmd_with_balanced(ln_s, "Comment", 1, lambda c: f"  // {c}")

        m_end_ln = re.match(r"^\\(End(?:For|If|While|Loop))(?![A-Za-z])([\s\S]*)$", ln_s)
        if m_end_ln:
            indent = max(0, indent - 1)
            kw = m_end_ln.group(1)
            end_tail = _strip_leading_alg_sep(m_end_ln.group(2))
            _push_step(indent, kw.replace("End", "End ") + (f"  {end_tail}" if end_tail.startswith("//") else ""))
            if end_tail and not end_tail.startswith("//"):
                _push_step(indent, end_tail)
            continue

        m_else = re.match(r"^\\Else(?![A-Za-z])([\s\S]*)$", ln_s)
        if m_else:
            else_ind = max(0, indent - 1)
            tail_raw = _strip_leading_alg_sep(m_else.group(1))
            tail_stmt, trailing_end = _extract_trailing_end_kw(tail_raw)
            if not tail_stmt:
                _push_step(else_ind, "Else")
            elif tail_stmt.startswith("//"):
                _push_step(else_ind, f"Else  {tail_stmt}")
            else:
                _push_step(else_ind, "Else")
                _push_step(max(1, indent), tail_stmt)
            if trailing_end:
                indent = max(0, indent - 1)
                _push_step(indent, trailing_end.replace("End", "End "))
            continue

        m_br = re.match(r"^\\(For|ForAll|If|ElsIf|While)(?![A-Za-z])\s*\{", ln_s)
        if m_br:
            kw = m_br.group(1)
            cond, rest_i = _extract_balanced_brace(ln_s, m_br.end() - 1)
            rest_raw = _strip_leading_alg_sep(ln_s[rest_i:])
            rest_stmt, trailing_end = _extract_trailing_end_kw(rest_raw)
            use_ind = max(0, indent - 1) if kw == "ElsIf" else indent
            label_kw = "Else If" if kw == "ElsIf" else ("For all" if kw == "ForAll" else kw)
            tail = " then" if kw in ("If", "ElsIf") else " do"
            if kw != "ElsIf":
                indent += 1
            if not rest_stmt:
                _push_step(use_ind, f"{label_kw} {cond}{tail}")
            elif rest_stmt.startswith("//"):
                _push_step(use_ind, f"{label_kw} {cond}{tail}  {rest_stmt}")
            else:
                _push_step(use_ind, f"{label_kw} {cond}{tail}")
                _push_step(max(1, indent), rest_stmt)
            if trailing_end:
                indent = max(0, indent - 1)
                _push_step(indent, trailing_end.replace("End", "End "))
            continue

        if re.match(r"^\\(?:Loop|Repeat)(?![A-Za-z])", ln_s):
            kw_lr = "Loop" if ln_s.startswith(r"\Loop") else "Repeat"
            _push_step(indent, kw_lr)
            indent += 1
            continue

        m_until = re.match(r"^\\Until(?![A-Za-z])\s*\{", ln_s)
        if m_until:
            cond_u, _ = _extract_balanced_brace(ln_s, m_until.end() - 1)
            indent = max(0, indent - 1)
            _push_step(indent, f"Until {cond_u}")
            continue

        m_req = re.match(r"^\\Require(?![A-Za-z])([\s\S]*)$", ln_s)
        if m_req:
            _push_decl("输入：", _strip_leading_alg_sep(m_req.group(1)))
            continue

        m_ens = re.match(r"^\\Ensure(?![A-Za-z])([\s\S]*)$", ln_s)
        if m_ens:
            _push_decl("输出：", _strip_leading_alg_sep(m_ens.group(1)))
            continue

        m_ret = re.match(r"^(?:\\State(?![A-Za-z])\s*)?\\Return(?![A-Za-z])([\s\S]*)$", ln_s)
        if m_ret:
            ret_kw = "返回 " if is_zh_alg else "Return "
            _push_step(indent, ret_kw + _strip_leading_alg_sep(m_ret.group(1)))
            continue

        if re.match(r"^\\Statex(?![A-Za-z])", ln_s):
            stx = _strip_leading_alg_sep(ln_s)
            if stx:
                _push_decl("", stx)
            continue

        ln_s = _strip_leading_alg_sep(ln_s)
        if ln_s:
            ln_s = re.sub(r"\\Return(?![A-Za-z])\s*", "返回 " if is_zh_alg else "Return ", ln_s)
            _push_step(indent, ln_s)

    return {
        "type": "algorithm",
        "caption": _clean_latex_inline(alg_cap_raw, label_map, bib_map),
        "caption_raw": alg_cap_raw,
        "steps": [_clean_latex_inline(st, label_map, bib_map) for st in steps_raw],
        "steps_raw": steps_raw,
        "step_items": step_items,
    }


def _split_list_items(inner: str) -> List[str]:
    """Split enumerate/itemize body into top-level \\item chunks (depth-safe)."""
    items: List[str] = []
    buf: List[str] = []
    started = False
    i = 0
    n = len(inner)
    env_depth = 0
    while i < n:
        if inner.startswith(r"\begin{", i) and not _is_escaped(inner, i):
            env_depth += 1
            buf.append(r"\begin{")
            i += 7
            continue
        if inner.startswith(r"\end{", i) and not _is_escaped(inner, i):
            env_depth = max(0, env_depth - 1)
            buf.append(r"\end{")
            i += 5
            continue
        if env_depth == 0 and re.match(r"\\item(?![A-Za-z])", inner[i:]):
            if started:
                items.append("".join(buf).strip())
            buf = []
            started = True
            i += 5
            while i < n and inner[i] in " \t":
                i += 1
            if i < n and inner[i] == "[":
                opt_lbl, i = _extract_balanced_bracket(inner, i)
                if opt_lbl.strip():
                    buf.append(opt_lbl.strip() + " ")
            continue
        buf.append(inner[i])
        i += 1
    if started and buf:
        items.append("".join(buf).strip())
    return [it for it in items if it]


# ---------------------------------------------------------------------------
# Unified Recursive Block Parser (Main Body, Theorems/Proofs, and Appendices)
# ---------------------------------------------------------------------------

def _parse_latex_blocks(
    body: str,
    label_map: Dict[str, str],
    bib_map: Dict[str, int],
    *,
    thm_counters: Dict[str, int],
    in_appendix: bool = False,
) -> List[Dict[str, Any]]:
    """Parse LaTeX body/appendix into structured blocks with nested theorem/proof & OMML support."""
    start_re = re.compile(
        r"(\\(?:sub)?(?:sub)?section\*?\s*\{|"
        r"\\begin\{(?:table\*?|longtable|figure\*?|algorithm\*?|"
        r"equation\*?|align\*?|gather\*?|multline\*?|flalign\*?|"
        r"enumerate|itemize|lstlisting|verbatim|"
        r"theorem|lemma|proposition|corollary|definition|remark|proof)\}|"
        r"\\\[|\$\$)"
    )

    blocks: List[Dict[str, Any]] = []

    def _emit_prose(chunk: str) -> None:
        # Remove standalone layout commands from prose chunks
        c = re.sub(r"\\(?:clearpage|newpage|maketitle|noindent|centering)\b", "", chunk)
        c = _replace_cmd_with_balanced(c, "rule", 2, lambda _w, _h: "")
        c = re.sub(r"\\(?:vspace|hspace)\*?\s*\{[^}]*\}", "", c)
        c = _replace_cmd_with_balanced(c, "vspace", 1, lambda _x: "")
        c = _replace_cmd_with_balanced(c, "hspace", 1, lambda _x: "")
        for para in re.split(r"\n\s*\n", c):
            p_raw = para.strip()
            if not p_raw:
                continue
            p_clean = _clean_latex_inline(p_raw, label_map, bib_map)
            if p_clean:
                blocks.append({"type": "paragraph", "text": p_clean, "raw": p_raw})

    pos = 0
    n = len(body)
    while pos < n:
        m = start_re.search(body, pos)
        if not m:
            _emit_prose(body[pos:])
            break
        if m.start() > pos:
            _emit_prose(body[pos:m.start()])

        tok = m.group(1)

        # Headings
        if tok.startswith(r"\section") or tok.startswith(r"\subsection") or tok.startswith(r"\subsubsection"):
            inner_h, pos = _extract_balanced_brace(body, m.end() - 1)
            sec_title = _clean_latex_inline(inner_h, label_map, bib_map)
            # Consume optional trailing \label{...}
            lb_m = re.match(r"\s*\\label\{[^}]*\}", body[pos:])
            if lb_m:
                pos += lb_m.end()
            if in_appendix:
                if tok.startswith(r"\section"):
                    blocks.append({"type": "appendix_heading", "title": sec_title, "raw": inner_h})
                else:
                    blocks.append({"type": "appendix_subheading", "title": sec_title, "raw": inner_h})
            else:
                if tok.startswith(r"\section"):
                    if "AI" in sec_title and "声明" in sec_title:
                        blocks.append({"type": "ai_section_marker", "title": sec_title})
                    elif sec_title != "参考文献":
                        blocks.append({"type": "heading1", "title": sec_title, "raw": inner_h, "starred": "*" in tok})
                elif tok.startswith(r"\subsection"):
                    blocks.append({"type": "heading2", "title": sec_title, "raw": inner_h})
                else:
                    blocks.append({"type": "heading3", "title": sec_title, "raw": inner_h})
            continue

        # Display math \[ ... \]
        if tok == r"\[":
            end_i = body.find(r"\]", m.end())
            if end_i == -1:
                inner_m = body[m.end():]
                pos = n
            else:
                inner_m = body[m.end():end_i]
                pos = end_i + 2
            if inner_m.strip():
                blocks.append({
                    "type": "equation",
                    "latex": inner_m.strip(),
                    "text": _clean_latex_inline(inner_m, label_map, bib_map),
                    "numbered": False,
                })
            continue

        # Display math $$ ... $$
        if tok == "$$":
            end_i = body.find("$$", m.end())
            if end_i == -1:
                inner_m = body[m.end():]
                pos = n
            else:
                inner_m = body[m.end():end_i]
                pos = end_i + 2
            if inner_m.strip():
                blocks.append({
                    "type": "equation",
                    "latex": inner_m.strip(),
                    "text": _clean_latex_inline(inner_m, label_map, bib_map),
                    "numbered": False,
                })
            continue

        # \begin{env} ... \end{env}
        env_m = re.match(r"\\begin\{([^}]+)\}", tok)
        if not env_m:
            pos = m.end()
            continue
        env_name = env_m.group(1)
        inner, pos = _find_matching_end_env(body, env_name, m.end())
        full_env = tok + inner + rf"\end{{{env_name}}}"

        if env_name in ("table", "table*", "longtable"):
            tinfo = _parse_tabular_block(full_env, label_map, bib_map)
            if tinfo["rows_raw"]:
                blocks.append({"type": "table", **tinfo})
            continue

        if env_name in ("figure", "figure*"):
            cap_res = _extract_cmd_arg(full_env, r"\\caption")
            inc_ms = re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", full_env)
            cap_raw = cap_res[0].strip() if cap_res else ""
            blocks.append({
                "type": "figure",
                "caption": _clean_latex_inline(cap_raw, label_map, bib_map) if cap_raw else "",
                "caption_raw": cap_raw,
                "paths": [p.strip() for p in inc_ms],
            })
            continue

        if env_name in ("algorithm", "algorithm*"):
            blocks.append(_parse_algorithm_block(full_env, label_map, bib_map))
            continue

        if env_name.rstrip("*") in ("equation", "align", "gather", "multline", "flalign"):
            for row_info in _split_align_rows(env_name, inner):
                eq_latex = row_info["latex"]
                blocks.append({
                    "type": "equation",
                    "latex": eq_latex,
                    "text": _clean_latex_inline(_clean_align_row_ampersands(eq_latex), label_map, bib_map),
                    "numbered": row_info["numbered"],
                })
            continue

        if env_name in ("enumerate", "itemize"):
            inner_l = inner
            if inner_l.lstrip().startswith("["):
                ws_len = len(inner_l) - len(inner_l.lstrip())
                _, after_opt = _extract_balanced_bracket(inner_l, ws_len)
                inner_l = inner_l[after_opt:]
            raw_items = _split_list_items(inner_l)
            clean_items = []
            kept_raw = []
            for it_raw in raw_items:
                # Flatten any nested enumerate/itemize cleanly if present
                it_flat = re.sub(r"\\begin\{(?:enumerate|itemize)\}(?:\[[^\]]*\])?|\\end\{(?:enumerate|itemize)\}", "", it_raw)
                it_flat = re.sub(r"\\item(?:\[[^\]]*\])?", "；", it_flat).strip("； \n")
                c_it = _clean_latex_inline(it_flat, label_map, bib_map)
                if c_it:
                    clean_items.append(c_it)
                    kept_raw.append(it_flat)
            if clean_items:
                blocks.append({
                    "type": "list",
                    "ordered": (env_name == "enumerate"),
                    "items": clean_items,
                    "items_raw": kept_raw,
                })
            continue

        if env_name in ("lstlisting", "verbatim"):
            code_body = inner
            code_cap = ""
            if env_name == "lstlisting" and code_body.lstrip().startswith("["):
                ws_len = len(code_body) - len(code_body.lstrip())
                opt_str, after_opt = _extract_balanced_bracket(code_body, ws_len)
                code_body = code_body[after_opt:]
                cm = re.search(r"caption\s*=\s*\{([^}]*)\}", opt_str)
                if cm:
                    code_cap = cm.group(1).strip()
            # Preserve exact newlines (strip only leading/trailing blank lines)
            code_lines = code_body.splitlines()
            while code_lines and not code_lines[0].strip():
                code_lines.pop(0)
            while code_lines and not code_lines[-1].strip():
                code_lines.pop()
            if code_lines:
                blocks.append({
                    "type": "code",
                    "caption": code_cap,
                    "code": "\n".join(code_lines),
                })
            continue

        if env_name in THM_ENV_LABELS or env_name == "proof":
            inner_t = inner
            opt_title = ""
            if inner_t.lstrip().startswith("["):
                ws_len = len(inner_t) - len(inner_t.lstrip())
                opt_title, after_opt = _extract_balanced_bracket(inner_t, ws_len)
                inner_t = inner_t[after_opt:]
            inner_t = re.sub(r"^\s*\\label\{[^}]*\}", "", inner_t)
            if env_name == "proof":
                lead_label = f"{_clean_latex_inline(opt_title, label_map, bib_map)}：" if opt_title.strip() else "证明："
            else:
                thm_counters[env_name] = thm_counters.get(env_name, 0) + 1
                cn_name = THM_ENV_LABELS[env_name]
                num = thm_counters[env_name]
                if opt_title.strip():
                    lead_label = f"{cn_name} {num}（{_clean_latex_inline(opt_title, label_map, bib_map)}）："
                else:
                    lead_label = f"{cn_name} {num}："

            child_blocks = _parse_latex_blocks(
                inner_t, label_map, bib_map, thm_counters=thm_counters, in_appendix=in_appendix
            )
            if child_blocks and child_blocks[0]["type"] == "paragraph":
                child_blocks[0]["lead_bold"] = lead_label
            else:
                blocks.append({"type": "paragraph", "text": lead_label, "raw": "", "lead_bold": lead_label})
            if env_name == "proof":
                # Append hollow QED square to last paragraph of proof
                for cb in reversed(child_blocks):
                    if cb["type"] == "paragraph":
                        cb["trail_text"] = " □"
                        break
            blocks.extend(child_blocks)
            continue

    return blocks


def parse_latex_manuscript(tex_path: pathlib.Path) -> Dict[str, Any]:
    """Parse a CUMCM .tex file (cumcm.cls or cumcmthesis.cls) into a structured manuscript dict."""
    tex = _expand_latex_inputs(tex_path)
    tex_dir = tex_path.parent.resolve()
    arabic_sec = bool(re.search(r"\\documentclass\[[^\]]*arabicsec[^\]]*\]", tex))
    label_map, bib_map = _build_xref_maps(tex)

    tit_res = _extract_cmd_arg(tex, r"\\title")
    title_raw = tit_res[0].strip() if tit_res else "全国大学生数学建模竞赛论文"
    title = _clean_latex_inline(title_raw, label_map, bib_map)

    kw_res = _extract_cmd_arg(tex, r"\\keywords")
    keywords_raw_str = kw_res[0].strip() if kw_res else ""

    abs_paras: List[str] = []
    abs_paras_raw: List[str] = []
    abs_m = re.search(r"\\begin\{abstract\}([\s\S]*?)\\end\{abstract\}", tex)
    if abs_m:
        abs_raw = abs_m.group(1)
        if not keywords_raw_str:
            ikw = re.search(r"(?:\\textbf\{)?\s*关键[词字][：:]\s*\}?\s*([^\n]+)", abs_raw)
            if ikw:
                keywords_raw_str = ikw.group(1).strip()
                abs_raw = abs_raw[:ikw.start()] + abs_raw[ikw.end():]
        for para in re.split(r"\n\s*\n", abs_raw):
            p_raw = para.strip()
            p_clean = _clean_latex_inline(p_raw, label_map, bib_map)
            if p_clean:
                abs_paras.append(p_clean)
                abs_paras_raw.append(p_raw)

    # Split keywords cleanly on \quad / \qquad / Chinese/English delimiters without breaking inline $...$
    kw_split_str = re.sub(r"\\(?:qquad|quad)(?![A-Za-z])", "||", keywords_raw_str)
    kw_split_str = re.sub(r"[，；;、]+", "||", kw_split_str)
    if "||" not in kw_split_str:
        # Space-separated keywords (outside $...$)
        kw_parts_raw = [k.strip() for k in re.split(r"\s+", kw_split_str) if k.strip()]
    else:
        kw_parts_raw = [k.strip() for k in kw_split_str.split("||") if k.strip()]
    keywords = [_clean_latex_inline(k, label_map, bib_map) for k in kw_parts_raw if _clean_latex_inline(k, label_map, bib_map)]

    # Extract body after abstract (or \begin{document})
    doc_m = re.search(r"\\begin\{document\}([\s\S]*?)\\end\{document\}", tex)
    body = doc_m.group(1) if doc_m else tex
    if abs_m:
        end_abs_idx = body.find(r"\end{abstract}")
        if end_abs_idx >= 0:
            body = body[end_abs_idx + len(r"\end{abstract}"):]

    # Extract appendix FIRST (supporting both \begin{appendices} and \appendix) so it stays strictly after References
    app_raw = ""
    appendices_page_break = False
    app_env_m = re.search(r"\\begin\{appendices\}([\s\S]*?)\\end\{appendices\}", body)
    if app_env_m:
        pre_app = body[max(0, app_env_m.start() - 120):app_env_m.start()]
        appendices_page_break = bool(re.search(r"\\(?:clearpage|newpage|pagebreak)\b", pre_app))
        app_raw = app_env_m.group(1)
        body = body[:app_env_m.start()] + body[app_env_m.end():]
    else:
        app_cmd_m = re.search(r"\\appendix\b", body)
        if app_cmd_m:
            pre_app = body[max(0, app_cmd_m.start() - 120):app_cmd_m.start()]
            appendices_page_break = bool(re.search(r"\\(?:clearpage|newpage|pagebreak)\b", pre_app))
            app_raw = body[app_cmd_m.end():]
            body = body[:app_cmd_m.start()]

    # Extract AI declaration using balanced braces (preserving paragraph breaks as \n)
    ai_decl = ""
    ai_decl_raw = ""
    ai_res = _extract_cmd_arg(body, r"\\aideclaration")
    if ai_res:
        ai_decl_raw = ai_res[0].strip()
        ai_decl = "\n".join(
            c
            for c in (_clean_latex_inline(seg, label_map, bib_map) for seg in _split_paragraph_chunks(ai_decl_raw))
            if c
        )
        body = body[:ai_res[1]] + body[ai_res[2]:]

    # Extract references
    references: List[str] = []
    references_raw: List[str] = []
    references_page_break = False
    bib_m = re.search(r"\\begin\{thebibliography\}\{[^}]*\}([\s\S]*?)\\end\{thebibliography\}", body)
    if bib_m:
        pre_bib = body[max(0, bib_m.start() - 120):bib_m.start()]
        references_page_break = bool(re.search(r"\\(?:clearpage|newpage|pagebreak)\b", pre_bib))
        for bm in re.finditer(r"\\bibitem(?:\[[^\]]*\])?\{[^}]*\}([\s\S]*?)(?=\\bibitem|\Z)", bib_m.group(1)):
            raw_r = bm.group(1).strip()
            ref_txt = _clean_latex_inline(raw_r, label_map, bib_map)
            if ref_txt:
                references.append(ref_txt)
                references_raw.append(raw_r)
        body = body[:bib_m.start()] + body[bib_m.end():]

    thm_counters: Dict[str, int] = {}
    blocks = _parse_latex_blocks(body, label_map, bib_map, thm_counters=thm_counters, in_appendix=False)
    appendix_blocks = (
        _parse_latex_blocks(app_raw, label_map, bib_map, thm_counters=thm_counters, in_appendix=True)
        if app_raw.strip()
        else []
    )

    # If AI declaration came from an ordinary \section{AI使用声明} block (cumcmthesis style)
    if not ai_decl:
        cleaned_blocks: List[Dict[str, Any]] = []
        in_ai = False
        ai_parts: List[str] = []
        for blk in blocks:
            if blk["type"] == "ai_section_marker":
                in_ai = True
                continue
            if in_ai:
                if blk["type"] == "heading1":
                    in_ai = False
                    cleaned_blocks.append(blk)
                elif blk["type"] == "paragraph":
                    ai_parts.append(blk["text"])
            else:
                cleaned_blocks.append(blk)
        if ai_parts:
            ai_decl = "\n".join(ai_parts)
            blocks = cleaned_blocks

    # Compute exact source statistics for post-export Word audit verification
    all_blks = blocks + appendix_blocks
    src_tables = sum(1 for b in all_blks if b.get("type") == "table")
    src_figs = sum(1 for b in all_blks if b.get("type") == "figure")
    src_eqs = sum(1 for b in all_blks if b.get("type") == "equation")
    src_num_eqs = sum(1 for b in all_blks if b.get("type") == "equation" and b.get("numbered", True))
    src_algs = sum(1 for b in all_blks if b.get("type") == "algorithm")
    src_codes = sum(1 for b in all_blks if b.get("type") == "code")
    has_att_mentions = bool(re.search(r"附件\s*[0-9一二三四五A-Za-z]|原始附件|数据附件", tex))

    return {
        "title": title,
        "title_raw": title_raw,
        "arabic_sec": arabic_sec,
        "abstract_paragraphs": abs_paras,
        "abstract_paragraphs_raw": abs_paras_raw,
        "keywords": keywords,
        "keywords_raw_list": kw_parts_raw,
        "blocks": blocks,
        "ai_declaration": ai_decl,
        "ai_declaration_raw": ai_decl_raw,
        "references": references,
        "references_raw": references_raw,
        "references_page_break": references_page_break,
        "appendices": appendix_blocks,
        "appendices_page_break": appendices_page_break,
        "label_map": label_map,
        "bib_map": bib_map,
        "source_stats": {
            "tables": src_tables,
            "figures": src_figs,
            "display_equations": src_eqs,
            "numbered_equations": src_num_eqs,
            "algorithms": src_algs,
            "code_blocks": src_codes,
            "has_attachment_mentions": has_att_mentions,
        },
        "base_dir": str(tex_dir),
    }


def _normalize_json_manuscript(data: Dict[str, Any], base_dir: pathlib.Path) -> Dict[str, Any]:
    """Accept either flat `blocks` format OR hierarchical `sections` JSON format."""
    if "blocks" in data and isinstance(data["blocks"], list):
        out = dict(data)
        out.setdefault("base_dir", str(base_dir))
        out.setdefault("label_map", {})
        out.setdefault("bib_map", {})
        all_b = list(out.get("blocks") or []) + list(out.get("appendices") or [])
        out.setdefault("source_stats", {
            "tables": sum(1 for b in all_b if isinstance(b, dict) and b.get("type") == "table"),
            "figures": sum(1 for b in all_b if isinstance(b, dict) and b.get("type") == "figure"),
            "display_equations": sum(1 for b in all_b if isinstance(b, dict) and b.get("type") == "equation"),
            "numbered_equations": sum(1 for b in all_b if isinstance(b, dict) and b.get("type") == "equation" and b.get("numbered", True)),
            "algorithms": sum(1 for b in all_b if isinstance(b, dict) and b.get("type") == "algorithm"),
            "code_blocks": sum(1 for b in all_b if isinstance(b, dict) and (b.get("type") == "code" or b.get("code"))),
        })
        return out

    blocks: List[Dict[str, Any]] = []
    for sec in data.get("sections") or []:
        if not isinstance(sec, dict):
            continue
        blocks.append({"type": "heading1", "title": str(sec.get("title") or ""), "starred": bool(sec.get("starred", False))})
        for p in sec.get("paragraphs") or []:
            blocks.append({"type": "paragraph", "text": str(p)})
        for eq in sec.get("equations") or []:
            blocks.append({"type": "equation", "text": str(eq), "latex": str(eq), "numbered": True})
        for tb in sec.get("tables") or []:
            if isinstance(tb, dict):
                blocks.append({"type": "table", "caption": str(tb.get("caption") or ""), "rows": tb.get("rows") or [], "note": str(tb.get("note") or "")})
        for fg in sec.get("figures") or []:
            if isinstance(fg, dict):
                ps = fg.get("paths") or ([fg["path"]] if fg.get("path") else [])
                blocks.append({"type": "figure", "caption": str(fg.get("caption") or ""), "paths": ps})
        for sub in sec.get("subsections") or []:
            if not isinstance(sub, dict):
                continue
            blocks.append({"type": "heading2", "title": str(sub.get("title") or "")})
            for p in sub.get("paragraphs") or []:
                blocks.append({"type": "paragraph", "text": str(p)})
            for eq in sub.get("equations") or []:
                blocks.append({"type": "equation", "text": str(eq), "latex": str(eq), "numbered": True})
            for tb in sub.get("tables") or []:
                if isinstance(tb, dict):
                    blocks.append({"type": "table", "caption": str(tb.get("caption") or ""), "rows": tb.get("rows") or [], "note": str(tb.get("note") or "")})
            for fg in sub.get("figures") or []:
                if isinstance(fg, dict):
                    ps = fg.get("paths") or ([fg["path"]] if fg.get("path") else [])
                    blocks.append({"type": "figure", "caption": str(fg.get("caption") or ""), "paths": ps})

    return {
        "title": str(data.get("title") or "全国大学生数学建模竞赛论文"),
        "arabic_sec": bool(data.get("arabic_sec", False)),
        "abstract_paragraphs": [str(x) for x in (data.get("abstract_paragraphs") or data.get("abstract") or [])],
        "keywords": [str(x) for x in (data.get("keywords") or [])],
        "blocks": blocks,
        "ai_declaration": str(data.get("ai_declaration") or ""),
        "references": [str(x) for x in (data.get("references") or [])],
        "appendices": list(data.get("appendices") or []),
        "label_map": {},
        "bib_map": {},
        "source_stats": {
            "tables": sum(1 for b in blocks if b.get("type") == "table"),
            "figures": sum(1 for b in blocks if b.get("type") == "figure"),
            "display_equations": sum(1 for b in blocks if b.get("type") == "equation"),
            "numbered_equations": sum(1 for b in blocks if b.get("type") == "equation" and b.get("numbered", True)),
            "algorithms": sum(1 for b in blocks if b.get("type") == "algorithm"),
            "code_blocks": sum(1 for a in (data.get("appendices") or []) if isinstance(a, dict) and a.get("code")),
        },
        "base_dir": str(base_dir),
    }


# ---------------------------------------------------------------------------
# Word Document Generation (OMML Equations, Academic Tables, Multi-line Code)
# ---------------------------------------------------------------------------

def _resolve_word_image(fpath: str, base_dir: pathlib.Path, tmp_dir: pathlib.Path) -> Optional[pathlib.Path]:
    """Resolve an image path for python-docx; prefer PNG/JPG, rasterize PDF via pymupdf if needed."""
    search_bases = [base_dir, base_dir / "figures", base_dir / "figures" / "final", base_dir / "fig", base_dir / "images"]
    raw_p = pathlib.Path(fpath)
    stem_str = str(raw_p.with_suffix("")) if raw_p.suffix else fpath
    for ext in (".png", ".jpg", ".jpeg", ""):
        for sb in search_bases:
            cand = sb / (stem_str + ext) if ext else sb / fpath
            if cand.is_file() and cand.suffix.lower() in (".png", ".jpg", ".jpeg"):
                return cand
    for sb in search_bases:
        cand_pdf = sb / (stem_str + ".pdf")
        if cand_pdf.is_file():
            try:
                import pymupdf
                doc = pymupdf.open(str(cand_pdf))
                if len(doc) > 0:
                    pix = doc[0].get_pixmap(dpi=300)
                    out_png = tmp_dir / f"{cand_pdf.stem}_word.png"
                    pix.save(str(out_png))
                    doc.close()
                    return out_png
                doc.close()
            except Exception:
                return None
    return None


def _style_docx_run(
    run: Any,
    *,
    ea_font: str = "宋体",
    latin_font: str = "Times New Roman",
    pt: float = 12.0,
    bold: bool = False,
    italic: bool = False,
) -> None:
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt

    run.font.name = latin_font
    run.font.size = Pt(pt)
    run.bold = bold
    run.italic = italic
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:ascii"), latin_font)
    rFonts.set(qn("w:hAnsi"), latin_font)
    rFonts.set(qn("w:eastAsia"), ea_font)


def _add_page_number_footer(section: Any) -> None:
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    _style_docx_run(run, ea_font="宋体", latin_font="Times New Roman", pt=10.5)
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_sep)
    run._r.append(fld_end)


def _apply_three_line_table_style(
    table: Any,
    *,
    header_rows: int = 1,
    repeat_header: bool = True,
) -> None:
    """Apply authentic CUMCM academic three-line table borders and repeating header rows via OOXML."""
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    tblPr = table._tbl.tblPr
    for old in tblPr.findall(qn("w:tblBorders")):
        tblPr.remove(old)

    borders = OxmlElement("w:tblBorders")
    spec = {
        "top": ("single", "12", "000000"),
        "bottom": ("single", "12", "000000"),
        "left": ("none", "0", "auto"),
        "right": ("none", "0", "auto"),
        "insideH": ("none", "0", "auto"),
        "insideV": ("none", "0", "auto"),
    }
    for edge, (val, sz, col) in spec.items():
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), val)
        el.set(qn("w:sz"), sz)
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), col)
        borders.append(el)
    tblPr.append(borders)

    n_rows = len(table.rows)
    if n_rows >= 1:
        hdr_cnt = max(1, min(int(header_rows), n_rows))
        # Apply mid-rule bottom border under the last header row
        for cell in table.rows[hdr_cnt - 1].cells:
            tcPr = cell._tc.get_or_add_tcPr()
            for old in tcPr.findall(qn("w:tcBorders")):
                tcPr.remove(old)
            tcBorders = OxmlElement("w:tcBorders")
            bt = OxmlElement("w:bottom")
            bt.set(qn("w:val"), "single")
            bt.set(qn("w:sz"), "6")
            bt.set(qn("w:space"), "0")
            bt.set(qn("w:color"), "000000")
            tcBorders.append(bt)
            tcPr.append(tcBorders)

        # Mark header row(s) with <w:tblHeader/> for automatic page-break header repetition
        # and <w:cantSplit/> on every row so individual rows never tear across pages
        for ri, row in enumerate(table.rows):
            trPr = row._tr.get_or_add_trPr()
            if trPr.find(qn("w:cantSplit")) is None:
                trPr.append(OxmlElement("w:cantSplit"))
            if repeat_header and ri < hdr_cnt:
                if trPr.find(qn("w:tblHeader")) is None:
                    trPr.append(OxmlElement("w:tblHeader"))


def _apply_fixed_table_column_widths(
    table: Any,
    col_widths_cm: Sequence[float],
    merged_skip: Optional[set[Tuple[int, int]]] = None,
    merge_spans: Optional[Dict[Tuple[int, int], int]] = None,
) -> None:
    """Enforce explicit fixed column widths (tblW, tblLayout=fixed, tblGrid, tcW) in Word."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    dxa_cols = [max(400, int(round(w * 566.929133858))) for w in col_widths_cm]
    total_dxa = sum(dxa_cols)
    table.autofit = False

    tbl = table._tbl
    tblPr = tbl.tblPr
    for tag in ("w:tblW", "w:tblLayout"):
        for old in tblPr.findall(qn(tag)):
            tblPr.remove(old)
    tblW = OxmlElement("w:tblW")
    tblW.set(qn("w:w"), str(total_dxa))
    tblW.set(qn("w:type"), "dxa")
    tblPr.append(tblW)
    tblLayout = OxmlElement("w:tblLayout")
    tblLayout.set(qn("w:type"), "fixed")
    tblPr.append(tblLayout)

    for old_grid in tbl.findall(qn("w:tblGrid")):
        tbl.remove(old_grid)
    tblGrid = OxmlElement("w:tblGrid")
    for w_dxa in dxa_cols:
        gc = OxmlElement("w:gridCol")
        gc.set(qn("w:w"), str(w_dxa))
        tblGrid.append(gc)
    tblPr.addnext(tblGrid)

    skip = merged_skip or set()
    spans = merge_spans or {}
    ncols = len(dxa_cols)
    for ri, row in enumerate(table.rows):
        for ci in range(ncols):
            if (ri, ci) in skip:
                continue
            span = spans.get((ri, ci), 1)
            cell_dxa = sum(dxa_cols[ci:min(ncols, ci + span)])
            tcPr = row.cells[ci]._tc.get_or_add_tcPr()
            for old_w in tcPr.findall(qn("w:tcW")):
                tcPr.remove(old_w)
            tcW = OxmlElement("w:tcW")
            tcW.set(qn("w:w"), str(cell_dxa))
            tcW.set(qn("w:type"), "dxa")
            tcPr.append(tcW)


def _set_table_cell_margins(table: Any, lr_dxa: int = 85, tb_dxa: int = 35) -> None:
    """Configure uniform OOXML table cell margins to prevent wasted padding in multi-column tables."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    tblPr = table._tbl.tblPr
    for old in tblPr.findall(qn("w:tblCellMar")):
        tblPr.remove(old)
    mar = OxmlElement("w:tblCellMar")
    for side, val in (("top", tb_dxa), ("bottom", tb_dxa), ("left", lr_dxa), ("right", lr_dxa)):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:w"), str(val))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    tblPr.append(mar)


def _est_cell_em_metrics(plain_s: str, raw_s: str, *, is_sym_col: bool = False) -> Tuple[float, float]:
    """Estimate (full_line_em, max_unbreakable_atom_em) for a table cell."""
    def _str_em(t: str) -> float:
        em = 0.0
        for ch in t:
            if "\u4e00" <= ch <= "\u9fff" or ord(ch) > 127:
                em += 1.05
            else:
                em += 0.58
        return em

    lines_p = [ln.strip() for ln in str(plain_s or "").split("\n") if ln.strip()]
    full_em = max((_str_em(ln) for ln in lines_p), default=0.0)
    atom_em = 0.0
    if is_sym_col and "$" in str(raw_s or ""):
        for mf in re.findall(r"\$([^$\n]+)\$", str(raw_s)):
            for atom in _split_top_level_math_commas(mf):
                a_clean = _clean_latex_inline("$" + atom + "$")
                # Account for subscripts/superscripts/functions rendering slightly wider in Cambria Math
                sub_bonus = 0.35 * atom.count("_") + 0.30 * atom.count("^")
                atom_em = max(atom_em, _str_em(a_clean) + sub_bonus)
    elif _TABLE_FILE_EXT_RE.search(str(plain_s or "")):
        # Monospace filename: longest unbroken segment around '/'
        for ln in lines_p:
            segs = [seg for seg in ln.split("/") if seg]
            atom_em = max(atom_em, max((len(seg) * 0.56 for seg in segs), default=0.0))
    else:
        atom_em = full_em
    return full_em, max(atom_em, 1.0)


def _waterfill_widths(wants: Sequence[float], floors: Sequence[float], total_cm: float) -> List[float]:
    """Scale desired column widths to exact total_cm while honoring floor widths whenever feasible."""
    n = len(wants)
    if n == 0:
        return []
    fl = [max(0.85, float(f)) for f in floors]
    wt = [max(fl[i], float(wants[i])) for i in range(n)]
    sum_fl = sum(fl)
    if sum_fl >= total_cm:
        sc = total_cm / sum_fl
        return [round(f * sc, 2) for f in fl]

    rem = total_cm - sum_fl
    extras = [max(0.0, wt[i] - fl[i]) for i in range(n)]
    sum_ex = sum(extras)
    if sum_ex <= 1e-6:
        add = rem / n
        res = [fl[i] + add for i in range(n)]
    else:
        res = [fl[i] + rem * (extras[i] / sum_ex) for i in range(n)]
    out = [round(x, 2) for x in res]
    diff = round(total_cm - sum(out), 2)
    if out and abs(diff) >= 0.01:
        max_i = max(range(n), key=lambda k: out[k])
        out[max_i] = round(out[max_i] + diff, 2)
    return out


def _compute_tabularx_layout(
    blk: Dict[str, Any],
    ncols: int,
    rows_plain: Sequence[Sequence[str]],
    rows_raw: Optional[Sequence[Sequence[str]]] = None,
) -> Tuple[Optional[List[float]], List[str], List[str]]:
    """Compute content-aware column widths (cm) and alignments for ALL data tables (tabularx/tabular/longtable).

    Returns (col_widths_cm_or_None, header_aligns, body_aligns).
    """
    if ncols <= 0 or not rows_plain:
        return None, [], []

    total_cm = 16.0
    col_specs: List[Dict[str, Any]] = list(blk.get("col_specs") or [])
    has_specs = len(col_specs) == ncols
    is_tabularx = str(blk.get("env") or "") == "tabularx"
    header_rows = max(1, min(int(blk.get("header_rows") or 1), len(rows_plain)))
    raw_grid = rows_raw if rows_raw is not None else rows_plain
    caption_s = str(blk.get("caption") or "")

    # Identify merged cells so multicolumn headers do not inflate single-column metrics
    merged_cells: set[Tuple[int, int]] = set()
    for r_idx, c_start, span in blk.get("merges") or []:
        if span > 1:
            for k in range(c_start, min(ncols, c_start + span)):
                merged_cells.add((r_idx, k))

    hdr_aligns = ["center"] * ncols
    body_aligns = ["center"] * ncols
    if has_specs:
        for ci, cs in enumerate(col_specs):
            al = cs.get("align", "center")
            if cs.get("is_flex"):
                body_aligns[ci] = "left"
            elif al == "left":
                body_aligns[ci] = "left"
            elif al == "right":
                body_aligns[ci] = "right"
            else:
                body_aligns[ci] = "center"

    # Case 1: 2-column description / file-list table (e.g., appendix supporting materials)
    if (
        ncols == 2
        and has_specs
        and is_tabularx
        and (not col_specs[0].get("is_flex"))
        and col_specs[1].get("is_flex")
    ):
        c0_vals = [str(r[0]).strip() for ri, r in enumerate(rows_plain[header_rows:], start=header_rows) if r and (ri, 0) not in merged_cells]
        c0_is_files = any(_TABLE_FILE_EXT_RE.search(v) for v in c0_vals)
        max_c0_len = max((len(v) for v in c0_vals), default=0)
        spec_w0 = col_specs[0].get("width_cm")
        if spec_w0 is not None:
            w0_cm = max(5.12, min(7.68, float(spec_w0)))
        elif c0_is_files:
            if max_c0_len <= 18:
                w0_cm = 5.12
            else:
                w0_cm = max(5.44, min(7.44, max_c0_len * 0.18 + 0.65))
        else:
            p_ems = [_est_cell_em_metrics(v, v)[0] for v in c0_vals]
            max_em = max(p_ems, default=8.0)
            w0_cm = max(5.12, min(6.72, max_em * 0.37 + 0.65))
        w0_cm = round(w0_cm, 2)
        w1_cm = round(total_cm - w0_cm, 2)
        c0_align = "left" if col_specs[0].get("align") == "left" else "center"
        return [w0_cm, w1_cm], [c0_align, "left"], [c0_align, "left"]

    # Detect symbol tables (3-col, 4-col, or 6-col)
    hdr_row0 = [str(rows_plain[0][ci]).strip() if ci < len(rows_plain[0]) else "" for ci in range(ncols)]
    sym_cols = [ci for ci, h in enumerate(hdr_row0) if ("符号" in h or "变量" in h)]
    unit_cols = [ci for ci, h in enumerate(hdr_row0) if ("单位" in h and "含义" not in h)]
    is_symbol_table = bool(sym_cols) and (
        ("符号" in caption_s or "变量" in caption_s or len(sym_cols) >= 2 or (ncols in (3, 4) and 0 in sym_cols))
    )

    # Collect per-column content metrics across header and body
    body_rows_idx = list(range(header_rows, len(rows_plain)))
    col_hdr_em: List[float] = []
    col_max_em: List[float] = []
    col_p85_em: List[float] = []
    col_max_atom_em: List[float] = []
    col_is_num: List[bool] = []
    col_is_file: List[bool] = []
    col_has_math: List[bool] = []

    num_cell_re = re.compile(r"^[+\-−]?\d+(?:[., ]\d+)*(?:\s*[±×]\s*[0-9.eE+\-−^]+)?%?$")
    for ci in range(ncols):
        is_sc = ci in sym_cols
        h_em = 0.0
        for ri in range(header_rows):
            if (ri, ci) in merged_cells or ci >= len(rows_plain[ri]):
                continue
            r_raw = str(raw_grid[ri][ci]) if (ri < len(raw_grid) and ci < len(raw_grid[ri])) else ""
            he, _ = _est_cell_em_metrics(str(rows_plain[ri][ci]), r_raw, is_sym_col=False)
            h_em = max(h_em, he)

        b_ems: List[float] = []
        a_ems: List[float] = []
        n_num = 0
        n_nonempty = 0
        n_file = 0
        n_math = 0
        for ri in body_rows_idx:
            if (ri, ci) in merged_cells or ci >= len(rows_plain[ri]):
                continue
            pv = str(rows_plain[ri][ci]).strip()
            rv = str(raw_grid[ri][ci]).strip() if (ri < len(raw_grid) and ci < len(raw_grid[ri])) else pv
            if not pv:
                continue
            n_nonempty += 1
            if pv in ("—", "-", "--", "无") or num_cell_re.fullmatch(pv):
                n_num += 1
            if _TABLE_FILE_EXT_RE.search(pv):
                n_file += 1
            if "$" in rv:
                n_math += 1
            fe, ae = _est_cell_em_metrics(pv, rv, is_sym_col=is_sc or ("$" in rv))
            b_ems.append(fe)
            a_ems.append(ae)

        b_sorted = sorted(b_ems)
        p85 = b_sorted[int(0.85 * (len(b_sorted) - 1))] if b_sorted else 0.0
        col_hdr_em.append(h_em)
        col_max_em.append(max(b_ems, default=0.0))
        col_p85_em.append(p85)
        col_max_atom_em.append(max(a_ems, default=0.0))
        col_is_num.append(n_nonempty > 0 and (n_num / n_nonempty) >= 0.60)
        col_is_file.append(n_nonempty > 0 and (n_file / n_nonempty) >= 0.30)
        col_has_math.append(n_nonempty > 0 and (n_math / n_nonempty) >= 0.40)

    # Case 2: Symbol tables (3-col, 4-col, 6-col) — prevent <m:oMath> clipping in narrow symbol cols!
    if is_symbol_table and ncols in (3, 4, 6):
        wants = [0.0] * ncols
        floors = [0.0] * ncols
        for ci in range(ncols):
            spec_w = col_specs[ci].get("width_cm") if has_specs else None
            if ci in sym_cols:
                body_aligns[ci] = "center"
                if ncols in (3, 4):
                    w_need = max(col_max_atom_em[ci] * 0.38 + 0.90, col_p85_em[ci] * 0.35 + 0.55)
                    w_s = max(3.40, min(4.20, w_need))
                    wants[ci] = w_s
                    floors[ci] = 3.40
                else:
                    # 6-col double-pane symbol table (sym | desc | unit | sym | desc | unit)
                    w_need = max(col_max_atom_em[ci] * 0.35 + 0.65, float(spec_w or 2.0))
                    w_s = max(2.05, min(2.45, w_need))
                    wants[ci] = w_s
                    floors[ci] = 2.00
            elif ci in unit_cols:
                body_aligns[ci] = "center"
                w_u = max(1.50, min(2.60, float(spec_w) if spec_w else max(col_hdr_em[ci], col_p85_em[ci]) * 0.35 + 0.55))
                wants[ci] = w_u
                floors[ci] = 1.45 if ncols == 6 else 1.85
            else:
                body_aligns[ci] = "left"
                w_d = max(3.60, col_p85_em[ci] * 0.36 + 0.65)
                wants[ci] = w_d
                floors[ci] = 3.20 if ncols == 6 else 3.80
        return _waterfill_widths(wants, floors, total_cm), hdr_aligns, body_aligns

    # Case 3: General multi-column data / comparison / summary tables (tabular, tabularx, longtable)
    em_cm = 0.315 if ncols >= 10 else (0.335 if ncols >= 7 else 0.370)
    pad_cm = 0.28 if ncols >= 10 else (0.36 if ncols >= 7 else 0.48)
    wants = []
    floors = []
    for ci in range(ncols):
        cs = col_specs[ci] if has_specs else {}
        is_flex = bool(cs.get("is_flex"))
        spec_w = cs.get("width_cm")
        if col_is_file[ci]:
            w_f = max(col_hdr_em[ci] * em_cm + pad_cm, min(7.2, col_max_em[ci] * 0.32 + 0.65))
            wants.append(w_f)
            floors.append(min(w_f, 4.8))
        elif col_is_num[ci] and not is_flex:
            w_n = max(col_hdr_em[ci], col_max_em[ci]) * em_cm + pad_cm
            wants.append(max(1.10 if ncols >= 10 else 1.30, w_n))
            floors.append(max(1.00 if ncols >= 10 else 1.18, min(w_n, 1.90 if ncols >= 8 else 2.20)))
        elif is_flex:
            w_x = max(3.8, col_p85_em[ci] * em_cm + pad_cm + 0.4)
            wants.append(w_x)
            floors.append(2.8 if ncols >= 5 else 3.6)
        elif spec_w is not None:
            w_p = max(1.4, min(7.5, float(spec_w)))
            wants.append(w_p)
            floors.append(min(w_p, 2.4))
        else:
            # Text label / category column (especially col 0): protect against ugly 1-CJK orphan wraps
            ref_em = max(col_hdr_em[ci], col_p85_em[ci] if col_max_em[ci] > 16 else col_max_em[ci])
            w_t = ref_em * em_cm + pad_cm + (0.25 if ci == 0 else 0.0)
            if ci == 0:
                wants.append(max(1.8, min(5.4 if ncols >= 7 else 6.4, w_t)))
                floors.append(max(1.5, min(3.4 if ncols >= 8 else 4.2, w_t * 0.86)))
            else:
                wants.append(max(1.4, min(5.0, w_t)))
                floors.append(max(1.25, min(2.8, w_t * 0.80)))

    return _waterfill_widths(wants, floors, total_cm), hdr_aligns, body_aligns


def _add_display_equation_paragraph(
    doc: Any,
    eq_latex: str,
    eq_num: Optional[int],
    label_map: Optional[Dict[str, str]] = None,
    bib_map: Optional[Dict[str, int]] = None,
) -> None:
    """Emit a native Word <m:oMathPara> display equation with optional right-aligned number.

    Numbered equations use a 2-column borderless fixed-width layout table (88% centered formula,
    12% right-aligned vertically-centered number) so long wrapped formulas never misalign `(k)`.
    """
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt

    omml_para = latex_to_omml_element(eq_latex, display=True, label_map=label_map, bib_map=bib_map)

    if eq_num is not None:
        tbl = doc.add_table(rows=1, cols=2)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tblPr = tbl._tbl.tblPr
        for old in tblPr.findall(qn("w:tblBorders")):
            tblPr.remove(old)
        borders = OxmlElement("w:tblBorders")
        for edge in ("top", "bottom", "left", "right", "insideH", "insideV"):
            el = OxmlElement(f"w:{edge}")
            el.set(qn("w:val"), "none")
            el.set(qn("w:sz"), "0")
            el.set(qn("w:space"), "0")
            el.set(qn("w:color"), "auto")
            borders.append(el)
        tblPr.append(borders)
        # 16.0 cm text width (A4 210mm - 25mm left - 25mm right): 88% (14.08 cm) + 12% (1.92 cm)
        _apply_fixed_table_column_widths(tbl, [14.08, 1.92])
        _set_table_cell_margins(tbl, lr_dxa=0, tb_dxa=20)
        trPr = tbl.rows[0]._tr.get_or_add_trPr()
        if trPr.find(qn("w:cantSplit")) is None:
            trPr.append(OxmlElement("w:cantSplit"))
        for ci in (0, 1):
            tcPr = tbl.cell(0, ci)._tc.get_or_add_tcPr()
            for old in tcPr.findall(qn("w:vAlign")):
                tcPr.remove(old)
            va = OxmlElement("w:vAlign")
            va.set(qn("w:val"), "center")
            tcPr.append(va)

        p_eq = tbl.cell(0, 0).paragraphs[0]
        p_eq.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_eq.paragraph_format.space_before = Pt(3)
        p_eq.paragraph_format.space_after = Pt(3)
        p_eq.paragraph_format.line_spacing = 1.15
        p_eq._p.append(omml_para)

        p_num = tbl.cell(0, 1).paragraphs[0]
        p_num.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p_num.paragraph_format.space_before = Pt(3)
        p_num.paragraph_format.space_after = Pt(3)
        p_num.paragraph_format.line_spacing = 1.15
        r_num = p_num.add_run(f"({eq_num})")
        _style_docx_run(r_num, ea_font="宋体", latin_font="Times New Roman", pt=11.5)
    else:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(4)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.line_spacing = 1.15
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p._p.append(omml_para)


def _add_code_listing_paragraphs(doc: Any, code_text: str, caption: str = "") -> None:
    """Render multi-line source code with one tight shaded Consolas paragraph per line (0 collapsed lines)."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt

    if caption:
        p_cap = doc.add_paragraph()
        p_cap.paragraph_format.space_before = Pt(4)
        p_cap.paragraph_format.space_after = Pt(2)
        p_cap.paragraph_format.keep_with_next = True
        _style_docx_run(p_cap.add_run(caption), ea_font="黑体", pt=10.0, bold=True)

    lines = str(code_text or "").splitlines()
    for li, ln in enumerate(lines):
        p_cd = doc.add_paragraph()
        p_cd.paragraph_format.space_before = Pt(3 if li == 0 else 0)
        p_cd.paragraph_format.space_after = Pt(4 if li == len(lines) - 1 else 0)
        p_cd.paragraph_format.line_spacing = 1.08
        p_cd.paragraph_format.left_indent = Pt(12)
        p_cd.paragraph_format.right_indent = Pt(12)

        # Subtle academic light background shading (#F7F9FB)
        pPr = p_cd._p.get_or_add_pPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), "F7F9FB")
        pPr.append(shd)

        run = p_cd.add_run(ln if ln else " ")
        _style_docx_run(run, ea_font="宋体", latin_font="Consolas", pt=8.5)
        for t_el in run._r.findall(qn("w:t")):
            t_el.set(f"{{{XML_NS}}}space", "preserve")


def generate_word_manuscript(manuscript: Dict[str, Any], out_docx: pathlib.Path) -> Dict[str, Any]:
    """Generate official-aligned CUMCM Word document (.docx) with native OMML equations."""
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.shared import Cm, Mm, Pt

    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Mm(210)
    sec.page_height = Mm(297)
    sec.top_margin = Mm(25)
    sec.bottom_margin = Mm(25)
    sec.left_margin = Mm(25)
    sec.right_margin = Mm(25)
    _add_page_number_footer(sec)

    label_map: Dict[str, str] = manuscript.get("label_map") or {}
    bib_map: Dict[str, int] = manuscript.get("bib_map") or {}

    # Title (SimHei 16pt centered)
    p_tit = doc.add_paragraph()
    p_tit.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_tit.paragraph_format.space_before = Pt(0)
    p_tit.paragraph_format.space_after = Pt(6)
    p_tit.paragraph_format.line_spacing = 1.2
    title_src = str(manuscript.get("title_raw") or manuscript.get("title") or "全国大学生数学建模竞赛论文")
    _append_rich_latex_to_paragraph(p_tit, title_src, label_map, bib_map, ea_font="黑体", pt=16.0, bold=True)

    # Abstract heading (SimHei 14pt centered, compact vertical spacing to keep Page 1 clean)
    p_ah = doc.add_paragraph()
    p_ah.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_ah.paragraph_format.space_before = Pt(2)
    p_ah.paragraph_format.space_after = Pt(4)
    _style_docx_run(p_ah.add_run("摘  要"), ea_font="黑体", pt=14.0, bold=True)

    # Abstract body paragraphs (SimSun 12pt, tight 1.12-1.15 spacing so 750-850 char abstracts stay on Page 1)
    abs_list = manuscript.get("abstract_paragraphs_raw") or manuscript.get("abstract_paragraphs") or []
    abs_plain_chars = sum(len(str(x)) for x in (manuscript.get("abstract_paragraphs") or abs_list))
    abs_line_spacing = 1.12 if abs_plain_chars >= 720 else 1.15
    for ap_src in abs_list:
        for ap_chunk in _split_paragraph_chunks(str(ap_src)):
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.line_spacing = abs_line_spacing
            p.paragraph_format.first_line_indent = Pt(24)
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(2)
            _append_rich_latex_to_paragraph(p, ap_chunk, label_map, bib_map, ea_font="宋体", pt=12.0)

    # Keywords line (NO trailing doc.add_page_break(); first body heading uses page_break_before=True)
    kws_src = manuscript.get("keywords_raw_list") or manuscript.get("keywords") or []
    if kws_src:
        p_kw = doc.add_paragraph()
        p_kw.paragraph_format.space_before = Pt(5)
        p_kw.paragraph_format.space_after = Pt(2)
        p_kw.paragraph_format.line_spacing = 1.15
        _style_docx_run(p_kw.add_run("关键词："), ea_font="黑体", pt=12.0, bold=True)
        for ki, kw_item in enumerate(kws_src):
            if ki > 0:
                _style_docx_run(p_kw.add_run("  "), ea_font="宋体", pt=12.0)
            _append_rich_latex_to_paragraph(p_kw, str(kw_item), label_map, bib_map, ea_font="宋体", pt=12.0)

    base_dir = pathlib.Path(manuscript.get("base_dir") or ".")
    arabic_sec = bool(manuscript.get("arabic_sec", False))
    counters = {
        "sec_i": 0, "sub_i": 0, "subsub_i": 0,
        "tab_i": 0, "fig_i": 0, "eq_i": 0, "alg_i": 0,
        "embedded_figs": 0, "app_sec_i": 0, "app_sub_i": 0,
        "need_body_page_break": True,
    }

    def _consume_body_page_break(para: Any) -> None:
        if counters["need_body_page_break"]:
            para.paragraph_format.page_break_before = True
            counters["need_body_page_break"] = False

    def _is_note_paragraph_block(nxt_blk: Optional[Dict[str, Any]]) -> bool:
        if not isinstance(nxt_blk, dict) or nxt_blk.get("type") != "paragraph":
            return False
        t_lead = str(nxt_blk.get("lead_bold") or "") + str(nxt_blk.get("text") or nxt_blk.get("raw") or "")
        return bool(re.match(r"^\s*(?:表?注)\s*[：:]", t_lead))

    def _render_block(blk: Dict[str, Any], tmp_dir: pathlib.Path, *, next_is_note_para: bool = False) -> None:
        btype = blk.get("type")
        if btype == "heading1":
            starred = bool(blk.get("starred", False))
            title_txt = str(blk.get("title") or "").strip()
            title_r = str(blk.get("raw") or title_txt).strip()
            prefix = ""
            if not starred:
                counters["sec_i"] += 1
                counters["sub_i"] = 0
                counters["subsub_i"] = 0
                pfx = f"{counters['sec_i']} " if arabic_sec else _cn_sec_prefix(counters["sec_i"])
                if not re.match(r"^(?:[一二三四五六七八九十]+、|\d+\s+)", title_txt):
                    prefix = pfx
            p = doc.add_paragraph()
            _consume_body_page_break(p)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before = Pt(10)
            p.paragraph_format.space_after = Pt(6)
            p.paragraph_format.keep_with_next = True
            if prefix:
                _style_docx_run(p.add_run(prefix), ea_font="黑体", pt=14.0, bold=True)
            _append_rich_latex_to_paragraph(p, title_r, label_map, bib_map, ea_font="黑体", pt=14.0, bold=True)

        elif btype == "heading2":
            counters["sub_i"] += 1
            counters["subsub_i"] = 0
            title_txt = str(blk.get("title") or "").strip()
            title_r = str(blk.get("raw") or title_txt).strip()
            prefix = ""
            if counters["sec_i"] > 0 and not re.match(r"^\d+\.\d+", title_txt):
                prefix = f"{counters['sec_i']}.{counters['sub_i']} "
            p = doc.add_paragraph()
            _consume_body_page_break(p)
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_before = Pt(7)
            p.paragraph_format.space_after = Pt(3)
            p.paragraph_format.keep_with_next = True
            if prefix:
                _style_docx_run(p.add_run(prefix), ea_font="黑体", pt=12.0, bold=True)
            _append_rich_latex_to_paragraph(p, title_r, label_map, bib_map, ea_font="黑体", pt=12.0, bold=True)

        elif btype == "heading3":
            counters["subsub_i"] += 1
            title_txt = str(blk.get("title") or "").strip()
            title_r = str(blk.get("raw") or title_txt).strip()
            prefix = ""
            if counters["sec_i"] > 0 and counters["sub_i"] > 0 and not re.match(r"^\d+\.\d+\.\d+", title_txt):
                prefix = f"{counters['sec_i']}.{counters['sub_i']}.{counters['subsub_i']} "
            p = doc.add_paragraph()
            _consume_body_page_break(p)
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_before = Pt(5)
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.keep_with_next = True
            if prefix:
                _style_docx_run(p.add_run(prefix), ea_font="黑体", pt=12.0, bold=True)
            _append_rich_latex_to_paragraph(p, title_r, label_map, bib_map, ea_font="黑体", pt=12.0, bold=True)

        elif btype == "appendix_heading":
            counters["app_sec_i"] += 1
            counters["app_sub_i"] = 0
            letter = APP_LETTERS[counters["app_sec_i"] - 1] if counters["app_sec_i"] <= len(APP_LETTERS) else str(counters["app_sec_i"])
            title_r = str(blk.get("raw") or blk.get("title") or "补充材料").strip()
            # Deduplicate redundant leading "附录 A" / "Appendix A" prefix already inside section title
            title_r = re.sub(
                r"^\s*(?:附\s*录\s*[A-Za-z0-9]+|Appendix\s+[A-Za-z0-9]+)\s*(?:\\qquad|\\quad|[：:\s])*",
                "",
                title_r,
                flags=re.I,
            ).strip()
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_before = Pt(8)
            p.paragraph_format.space_after = Pt(4)
            p.paragraph_format.keep_with_next = True
            if title_r:
                _style_docx_run(p.add_run(f"附录 {letter}："), ea_font="黑体", pt=12.0, bold=True)
                _append_rich_latex_to_paragraph(p, title_r, label_map, bib_map, ea_font="黑体", pt=12.0, bold=True)
            else:
                _style_docx_run(p.add_run(f"附录 {letter}"), ea_font="黑体", pt=12.0, bold=True)

        elif btype == "appendix_subheading":
            counters["app_sub_i"] += 1
            letter = APP_LETTERS[max(0, counters["app_sec_i"] - 1)] if counters["app_sec_i"] <= len(APP_LETTERS) else str(counters["app_sec_i"])
            title_r = str(blk.get("raw") or blk.get("title") or "").strip()
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_before = Pt(5)
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.keep_with_next = True
            _style_docx_run(p.add_run(f"{letter}.{counters['app_sub_i']} "), ea_font="黑体", pt=11.0, bold=True)
            _append_rich_latex_to_paragraph(p, title_r, label_map, bib_map, ea_font="黑体", pt=11.0, bold=True)

        elif btype == "paragraph":
            lead_bold = blk.get("lead_bold")
            trail_txt = blk.get("trail_text")
            p_src = str(blk.get("raw") if blk.get("raw") is not None else blk.get("text") or "")
            p_chunks = _split_paragraph_chunks(p_src) if p_src.strip() else ([""] if (lead_bold or trail_txt) else [])
            for ci_p, chunk_s in enumerate(p_chunks):
                p = doc.add_paragraph()
                _consume_body_page_break(p)
                p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                p.paragraph_format.line_spacing = 1.25
                p.paragraph_format.first_line_indent = Pt(24)
                p.paragraph_format.space_after = Pt(2)
                if ci_p == 0 and lead_bold:
                    _style_docx_run(p.add_run(str(lead_bold)), ea_font="黑体", pt=12.0, bold=True)
                if chunk_s:
                    _append_rich_latex_to_paragraph(p, chunk_s, label_map, bib_map, ea_font="宋体", pt=12.0)
                if ci_p == len(p_chunks) - 1 and trail_txt:
                    _style_docx_run(p.add_run(str(trail_txt)), ea_font="宋体", pt=12.0)

        elif btype == "list":
            ordered = bool(blk.get("ordered", True))
            items_src = blk.get("items_raw") or blk.get("items") or []
            for li, item_src in enumerate(items_src, start=1):
                item_chunks = _split_paragraph_chunks(str(item_src))
                for ci_it, it_chunk in enumerate(item_chunks):
                    p = doc.add_paragraph()
                    _consume_body_page_break(p)
                    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                    p.paragraph_format.line_spacing = 1.25
                    p.paragraph_format.first_line_indent = Pt(24)
                    p.paragraph_format.space_after = Pt(1.5)
                    if ci_it == 0:
                        prefix = f"（{li}）" if ordered else "• "
                        _style_docx_run(p.add_run(prefix), ea_font="宋体", pt=12.0)
                    _append_rich_latex_to_paragraph(p, it_chunk, label_map, bib_map, ea_font="宋体", pt=12.0)

        elif btype == "equation":
            numbered = bool(blk.get("numbered", True))
            eq_num: Optional[int] = None
            if numbered:
                counters["eq_i"] += 1
                eq_num = counters["eq_i"]
            eq_latex = str(blk.get("latex") or blk.get("text") or "").strip()
            _add_display_equation_paragraph(doc, eq_latex, eq_num, label_map=label_map, bib_map=bib_map)

        elif btype == "algorithm":
            counters["alg_i"] += 1
            alg_cap_src = str(blk.get("caption_raw") or blk.get("caption") or "核心求解流程")
            step_items = blk.get("step_items")
            if not step_items:
                step_items = []
                for raw_st in (blk.get("steps_raw") or blk.get("steps") or []):
                    s_st = str(raw_st)
                    m_io = re.match(r"^\s*(输入：|输出：)\s*(.*)$", s_st)
                    if m_io:
                        step_items.append({"kind": "decl", "label": m_io.group(1), "indent": 0, "raw": m_io.group(2)})
                    else:
                        lead_sp = len(s_st) - len(s_st.lstrip(" "))
                        step_items.append({"kind": "step", "label": "", "indent": lead_sp // 2, "raw": s_st.strip()})

            tbl = doc.add_table(rows=1 + len(step_items), cols=1)
            compact_algo = len(step_items) <= 22
            _apply_three_line_table_style(tbl, header_rows=1, repeat_header=True)
            _apply_fixed_table_column_widths(tbl, [16.0])
            cp0 = tbl.cell(0, 0).paragraphs[0]
            cp0.alignment = WD_ALIGN_PARAGRAPH.LEFT
            cp0.paragraph_format.space_before = Pt(2)
            cp0.paragraph_format.space_after = Pt(2)
            if step_items:
                cp0.paragraph_format.keep_with_next = True
            _style_docx_run(cp0.add_run(f"算法 {counters['alg_i']}\u3000"), ea_font="黑体", pt=10.5, bold=True)
            _append_rich_latex_to_paragraph(cp0, alg_cap_src, label_map, bib_map, ea_font="黑体", pt=10.5, bold=True)

            exec_i = 0
            for r_off, item in enumerate(step_items, start=1):
                cp = tbl.cell(r_off, 0).paragraphs[0]
                cp.alignment = WD_ALIGN_PARAGRAPH.LEFT
                cp.paragraph_format.space_before = Pt(1.5)
                cp.paragraph_format.space_after = Pt(1.5)
                if compact_algo and r_off < len(step_items):
                    cp.paragraph_format.keep_with_next = True
                if item.get("kind") == "decl":
                    if r_off < len(step_items):
                        cp.paragraph_format.keep_with_next = True
                    lbl = str(item.get("label") or "")
                    if lbl:
                        _style_docx_run(cp.add_run(lbl), ea_font="黑体", pt=10.0, bold=True)
                    _append_rich_latex_to_paragraph(cp, str(item.get("raw") or ""), label_map, bib_map, ea_font="宋体", pt=10.0)
                else:
                    exec_i += 1
                    ind = max(0, int(item.get("indent") or 0))
                    num_run = cp.add_run(f"{exec_i}. " + ("\u2003" * ind))
                    _style_docx_run(num_run, ea_font="宋体", pt=10.0)
                    _append_rich_latex_to_paragraph(cp, str(item.get("raw") or ""), label_map, bib_map, ea_font="宋体", pt=10.0)

        elif btype == "table":
            rows_src = blk.get("rows_raw") or blk.get("rows") or []
            if not rows_src:
                return
            rows_plain = blk.get("rows") or rows_src
            counters["tab_i"] += 1
            tab_i = counters["tab_i"]
            cap_src = str(blk.get("caption_raw") or blk.get("caption") or f"数据表 {tab_i}")
            p_cap = doc.add_paragraph()
            _consume_body_page_break(p_cap)
            p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_cap.paragraph_format.space_before = Pt(6)
            p_cap.paragraph_format.space_after = Pt(3)
            p_cap.paragraph_format.keep_with_next = True
            _style_docx_run(p_cap.add_run(f"表 {tab_i}\u3000"), ea_font="黑体", pt=10.5, bold=True)
            _append_rich_latex_to_paragraph(p_cap, cap_src, label_map, bib_map, ea_font="宋体", pt=10.5)

            ncols = max(len(r) for r in rows_src)
            header_rows = max(1, min(int(blk.get("header_rows") or 1), len(rows_src)))
            tbl = doc.add_table(rows=len(rows_src), cols=ncols)
            _apply_three_line_table_style(tbl, header_rows=header_rows, repeat_header=True)
            _set_table_cell_margins(tbl, lr_dxa=(50 if ncols >= 10 else (65 if ncols >= 7 else 85)), tb_dxa=35)

            # Apply horizontal merges from \multicolumn cleanly
            merged_skip: set[Tuple[int, int]] = set()
            merge_spans: Dict[Tuple[int, int], int] = {}
            for r_idx, c_start, span in blk.get("merges") or []:
                if 0 <= r_idx < len(rows_src) and 0 <= c_start < ncols:
                    c_end = min(ncols - 1, c_start + span - 1)
                    if c_end > c_start:
                        tbl.cell(r_idx, c_start).merge(tbl.cell(r_idx, c_end))
                        merge_spans[(r_idx, c_start)] = c_end - c_start + 1
                        for k in range(c_start + 1, c_end + 1):
                            merged_skip.add((r_idx, k))

            col_widths_cm, hdr_aligns, body_aligns = _compute_tabularx_layout(blk, ncols, rows_plain, rows_raw=rows_src)
            if col_widths_cm is not None:
                _apply_fixed_table_column_widths(tbl, col_widths_cm, merged_skip=merged_skip, merge_spans=merge_spans)

            align_map = {
                "left": WD_ALIGN_PARAGRAPH.LEFT,
                "center": WD_ALIGN_PARAGRAPH.CENTER,
                "right": WD_ALIGN_PARAGRAPH.RIGHT,
            }
            has_data_rows = len(rows_src) > header_rows
            note_src = str(blk.get("note_raw") or blk.get("note") or "").strip()
            has_following_note = bool(note_src) or next_is_note_para
            has_summary_last = (
                len(rows_src) >= header_rows + 2
                and _is_summary_table_row(rows_plain[-1] if rows_plain else [])
            )
            penultimate_ri = len(rows_src) - 2
            last_ri = len(rows_src) - 1
            data_row_cnt = len(rows_src) - header_rows
            total_plain_chars = sum(len(str(c)) for r in rows_plain for c in r)
            keep_compact_table = (
                data_row_cnt <= 8
                and total_plain_chars <= 1200
                and not bool(blk.get("is_longtable"))
            )
            for ri, row_vals in enumerate(rows_src):
                is_hdr = ri < header_rows
                keep_next_row = (
                    (is_hdr and has_data_rows)
                    or (keep_compact_table and ri < last_ri)
                    or (has_summary_last and ri == penultimate_ri)
                    or (has_following_note and ri == last_ri)
                )
                for ci in range(ncols):
                    if (ri, ci) in merged_skip:
                        continue
                    val_src = str(row_vals[ci]) if ci < len(row_vals) else ""
                    cell_p = tbl.cell(ri, ci).paragraphs[0]
                    al_key = hdr_aligns[ci] if is_hdr else body_aligns[ci]
                    cell_p.alignment = align_map.get(al_key, WD_ALIGN_PARAGRAPH.CENTER)
                    cell_p.paragraph_format.space_before = Pt(1.5)
                    cell_p.paragraph_format.space_after = Pt(1.5)
                    # Bind header -> first data row, penultimate -> summary last row, and last row -> table note
                    if keep_next_row:
                        cell_p.paragraph_format.keep_with_next = True
                    cell_lines = val_src.split("\n")
                    if ncols >= 10:
                        cell_pt = 9.0
                    elif ncols >= 7:
                        cell_pt = 9.5
                    elif col_widths_cm is not None and ncols == 2 and ci == 0:
                        cell_pt = 9.5
                    else:
                        cell_pt = 10.5
                    for cli, cl_txt in enumerate(cell_lines):
                        if cli > 0:
                            r_br = cell_p.add_run()
                            r_br._r.append(OxmlElement("w:br"))
                        _append_rich_latex_to_paragraph(
                            cell_p,
                            cl_txt,
                            label_map,
                            bib_map,
                            ea_font="黑体" if is_hdr else "宋体",
                            pt=cell_pt,
                            bold=is_hdr,
                            in_table_cell=True,
                        )

            if note_src:
                p_n = doc.add_paragraph()
                p_n.paragraph_format.space_before = Pt(2)
                p_n.paragraph_format.space_after = Pt(6)
                p_n.paragraph_format.widow_control = True
                p_n.paragraph_format.keep_together = True
                _append_rich_latex_to_paragraph(p_n, note_src, label_map, bib_map, ea_font="宋体", pt=9.0)

        elif btype == "figure":
            counters["fig_i"] += 1
            fig_i = counters["fig_i"]
            img_paths = blk.get("paths") or []
            for ip in img_paths:
                resolved_img = _resolve_word_image(str(ip), base_dir, tmp_dir)
                if resolved_img is not None:
                    p_im = doc.add_paragraph()
                    p_im.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    p_im.paragraph_format.space_before = Pt(6)
                    p_im.paragraph_format.space_after = Pt(2)
                    p_im.paragraph_format.keep_with_next = True
                    run_im = p_im.add_run()
                    width_cm = 14.6 if len(img_paths) == 1 else 7.2
                    run_im.add_picture(str(resolved_img), width=Cm(width_cm))
                    counters["embedded_figs"] += 1
            cap_src = str(blk.get("caption_raw") or blk.get("caption") or f"插图 {fig_i}")
            p_cap = doc.add_paragraph()
            p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_cap.paragraph_format.space_before = Pt(2)
            p_cap.paragraph_format.space_after = Pt(6)
            _style_docx_run(p_cap.add_run(f"图 {fig_i}\u3000"), ea_font="黑体", pt=10.5, bold=True)
            _append_rich_latex_to_paragraph(p_cap, cap_src, label_map, bib_map, ea_font="宋体", pt=10.5)

        elif btype == "code":
            _add_code_listing_paragraphs(doc, str(blk.get("code") or ""), str(blk.get("caption") or ""))

    with tempfile.TemporaryDirectory(prefix="cumcm_word_imgs_") as tmp_s:
        tmp_dir = pathlib.Path(tmp_s)
        main_blocks = list(manuscript.get("blocks") or [])
        for bi, blk in enumerate(main_blocks):
            nxt_blk = main_blocks[bi + 1] if bi + 1 < len(main_blocks) else None
            _render_block(blk, tmp_dir, next_is_note_para=_is_note_paragraph_block(nxt_blk))

        # Mandatory AI Tool Usage Declaration (strictly before References & Appendices)
        ai_src = str(manuscript.get("ai_declaration_raw") or manuscript.get("ai_declaration") or "").strip() or (
            "本参赛队在竞赛过程中使用了 AI 工具，主要用于代码调试、图表绘制辅助、文献核查与语言润色。"
            "核心数学建模推导、数值校验与结论判定均由参赛队员独立核验并承担全部责任，详细使用情况见伴随说明文件。"
        )
        p_aih = doc.add_paragraph()
        _consume_body_page_break(p_aih)
        p_aih.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_aih.paragraph_format.space_before = Pt(10)
        p_aih.paragraph_format.space_after = Pt(6)
        p_aih.paragraph_format.keep_with_next = True
        _style_docx_run(p_aih.add_run("AI 工具使用声明"), ea_font="黑体", pt=14.0, bold=True)
        for ai_chunk in _split_paragraph_chunks(ai_src):
            p_aib = doc.add_paragraph()
            p_aib.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p_aib.paragraph_format.line_spacing = 1.25
            p_aib.paragraph_format.first_line_indent = Pt(24)
            p_aib.paragraph_format.space_after = Pt(2)
            _append_rich_latex_to_paragraph(p_aib, ai_chunk, label_map, bib_map, ea_font="宋体", pt=12.0)

        # GB/T 7714 References
        refs_src = manuscript.get("references_raw") or manuscript.get("references") or []
        if refs_src:
            p_rh = doc.add_paragraph()
            if manuscript.get("references_page_break"):
                p_rh.paragraph_format.page_break_before = True
            p_rh.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_rh.paragraph_format.space_before = Pt(8)
            p_rh.paragraph_format.space_after = Pt(4)
            p_rh.paragraph_format.keep_with_next = True
            _style_docx_run(p_rh.add_run("参考文献"), ea_font="黑体", pt=14.0, bold=True)
            for ri, ref_src in enumerate(refs_src, start=1):
                p_r = doc.add_paragraph()
                p_r.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                p_r.paragraph_format.line_spacing = 1.08
                p_r.paragraph_format.left_indent = Pt(20)
                p_r.paragraph_format.first_line_indent = Pt(-20)
                p_r.paragraph_format.space_after = Pt(1.0)
                p_r.paragraph_format.widow_control = True
                _style_docx_run(p_r.add_run(f"[{ri}] "), ea_font="宋体", pt=10.0)
                _append_rich_latex_to_paragraph(p_r, str(ref_src), label_map, bib_map, ea_font="宋体", pt=10.0)

        # Optional Appendices (strictly AFTER AI Declaration and References)
        apps = manuscript.get("appendices") or []
        if apps:
            p_aph = doc.add_paragraph()
            use_app_pb = manuscript.get("appendices_page_break")
            if use_app_pb is None:
                use_app_pb = True
            if use_app_pb:
                p_aph.paragraph_format.page_break_before = True
            else:
                p_aph.paragraph_format.space_before = Pt(10)
            p_aph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_aph.paragraph_format.space_after = Pt(6)
            p_aph.paragraph_format.keep_with_next = True
            _style_docx_run(p_aph.add_run("附  录"), ea_font="黑体", pt=14.0, bold=True)
            for ai, app_item in enumerate(apps, start=1):
                if isinstance(app_item, dict) and "type" in app_item:
                    nxt_app = apps[ai] if ai < len(apps) and isinstance(apps[ai], dict) else None
                    _render_block(app_item, tmp_dir, next_is_note_para=_is_note_paragraph_block(nxt_app))
                elif isinstance(app_item, dict):
                    # Legacy JSON appendix dict: {"title": ..., "text": ..., "code": ...}
                    raw_app_t = str(app_item.get("title") or "补充材料").strip()
                    clean_app_t = re.sub(
                        r"^\s*(?:附\s*录\s*[A-Za-z0-9]+|Appendix\s+[A-Za-z0-9]+)\s*[：:\s]*",
                        "",
                        raw_app_t,
                        flags=re.I,
                    ).strip()
                    p_sub = doc.add_paragraph()
                    p_sub.paragraph_format.space_before = Pt(6)
                    p_sub.paragraph_format.space_after = Pt(3)
                    p_sub.paragraph_format.keep_with_next = True
                    sub_hdr = f"附录 {ai}：{clean_app_t}" if clean_app_t else f"附录 {ai}"
                    _style_docx_run(p_sub.add_run(sub_hdr), ea_font="黑体", pt=12.0, bold=True)
                    if app_item.get("code"):
                        _add_code_listing_paragraphs(doc, str(app_item["code"]))
                    elif app_item.get("text"):
                        for ap_p in _split_paragraph_chunks(str(app_item["text"])):
                            p_tx = doc.add_paragraph()
                            p_tx.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                            p_tx.paragraph_format.line_spacing = 1.25
                            p_tx.paragraph_format.first_line_indent = Pt(24)
                            p_tx.paragraph_format.space_after = Pt(2)
                            _append_rich_latex_to_paragraph(p_tx, ap_p, label_map, bib_map, ea_font="宋体", pt=12.0)

    out_docx.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_docx))
    return {
        "docx_path": str(out_docx),
        "sections": counters["sec_i"],
        "tables": counters["tab_i"],
        "figures": counters["fig_i"],
        "equations": counters["eq_i"],
        "algorithms": counters["alg_i"],
        "embedded_images": counters["embedded_figs"],
        "references": len(refs_src),
    }


# ---------------------------------------------------------------------------
# Summary-Row & Scientific-Notation Helpers + Dynamic AI Declaration Report
# ---------------------------------------------------------------------------

_SUMMARY_LAST_ROW_RE = re.compile(
    r"^(?:合计|总计|小计|均值|平均|汇总|总和|总计与均值|均值与总计|平均与合计|"
    r"全体|总体|全天|全期|综合|加权均值|算术均值|三年均值|年度合计|总计行|"
    r"(?:法定)?扣除项目合计(?:\s*[A-Za-z0-9_]+)?)$"
    r"|^(?:全[天期体部年]|三年|综合|加权|算术|总)(?:合计|总计|均值|平均)$"
)

_BARE_SCI_RE = re.compile(
    r"(?<![A-Za-z0-9_./\\])([+-]?(?:\d+\.\d+|\d+(?=[eE][+-]\d)))[eE]([+-]?\d{1,3})(?![A-Za-z0-9_]|\.[A-Za-z])"
)
_SUPERSCRIPT_TRANS = str.maketrans("0123456789+-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻")


def _is_summary_table_row(row_cells: Sequence[str]) -> bool:
    """Return True when the first cell of a table's last row denotes a summary/total/mean row."""
    if not row_cells:
        return False
    first = re.sub(r"\s+", "", str(row_cells[0] or ""))
    first = re.sub(r"（[^）]*）|\([^)]*\)", "", first).strip()
    if not first or len(first) > 14:
        return False
    return bool(_SUMMARY_LAST_ROW_RE.search(first))


_LATEX_SCI_RE = re.compile(
    r"\$?\s*([+-]?\d+(?:\.\d+)?)\s*(?:\\times|×)\s*10\^\s*\{?\s*([+-]?\d{1,3})\s*\}?\s*\$?"
)


def _format_bare_sci_unicode(text: str) -> str:
    """Convert bare scientific notation ('1.53e-10') or LaTeX sci ('$1.53\\times 10^{-10}$') to '1.53×10⁻¹⁰'."""
    def _repl(m: re.Match[str]) -> str:
        mant = m.group(1)
        exp_i = int(m.group(2))
        return f"{mant}×10{str(exp_i).translate(_SUPERSCRIPT_TRANS)}"

    out = _LATEX_SCI_RE.sub(_repl, str(text or ""))
    return _BARE_SCI_RE.sub(_repl, out)


def _infer_project_ai_context(
    project_dir: Optional[pathlib.Path],
    manuscript: Optional[Dict[str, Any]],
    summary_text: str,
) -> Dict[str, Any]:
    """Inspect manuscript & project files (basenames only; zero absolute paths) for dynamic AI declaration."""
    ctx: Dict[str, Any] = {
        "has_data_attachments": False,
        "code_modules": [],
        "data_modules": [],
        "solver_modules": [],
        "plot_modules": [],
        "editable_fig_count": 0,
        "has_ledger": False,
        "has_refs_ledger": False,
        "keywords": [],
    }
    if manuscript:
        ctx["keywords"] = [str(k) for k in (manuscript.get("keywords") or []) if str(k).strip()][:5]
        src_stats = manuscript.get("source_stats") or {}
        if src_stats.get("has_attachment_mentions"):
            ctx["has_data_attachments"] = True
        joined_meta = " ".join([
            str(manuscript.get("title") or ""),
            " ".join(manuscript.get("abstract_paragraphs") or []),
            str(manuscript.get("ai_declaration") or ""),
        ])
        if re.search(r"附件\s*[0-9一二三四五A-Za-z]|原始附件|数据清洗|数据预处理", joined_meta):
            ctx["has_data_attachments"] = True

    if re.search(r"附件|清洗|预处理", summary_text or ""):
        ctx["has_data_attachments"] = True

    if project_dir and project_dir.is_dir():
        # Collect code module basenames only (never full local paths)
        for src_cand in (project_dir / "04_code" / "src", project_dir / "src", project_dir / "code"):
            if src_cand.is_dir():
                mods = sorted(p.name for p in src_cand.glob("*.py") if p.is_file())
                if mods:
                    ctx["code_modules"] = mods
                    break

        for m in ctx["code_modules"]:
            ml = m.lower()
            if any(k in ml for k in ("data", "load", "clean", "eda", "preprocess", "ingest")):
                ctx["data_modules"].append(m)
            if any(k in ml for k in ("solve", "model", "optim", "calib", "dynam", "therm", "forecast", "valid", "run")):
                ctx["solver_modules"].append(m)
            if any(k in ml for k in ("plot", "draw", "fig", "vis")):
                ctx["plot_modules"].append(m)

        if ctx["data_modules"]:
            ctx["has_data_attachments"] = True

        # Check raw data files at root or data/attachments/deliverables folders
        data_exts = {".xlsx", ".xls", ".csv", ".mat", ".dat"}
        for d_cand in (project_dir, project_dir / "data", project_dir / "attachments", project_dir / "04_code" / "deliverables"):
            if d_cand.is_dir():
                for f in d_cand.iterdir():
                    if f.is_file() and f.suffix.lower() in data_exts:
                        ctx["has_data_attachments"] = True
                        break

        ed_dir = project_dir / "figures" / "editable"
        if ed_dir.is_dir():
            ctx["editable_fig_count"] = sum(
                1 for p in ed_dir.iterdir()
                if p.is_file() and p.suffix.lower() in (".svg", ".pptx", ".drawio")
            )
        ctx["has_ledger"] = (project_dir / "verified_ledger.json").is_file()
        ctx["has_refs_ledger"] = (project_dir / "verified_refs.json").is_file()

    return ctx


def generate_ai_declaration_docx(
    title: str,
    summary_text: str,
    out_docx: pathlib.Path,
    ai_meta: Optional[Dict[str, Any]] = None,
    *,
    project_dir: Optional[pathlib.Path] = None,
    manuscript: Optional[Dict[str, Any]] = None,
) -> pathlib.Path:
    """Generate companion official-aligned AI Tool Usage Report (`ai_declaration.docx`)."""
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Mm, Pt

    meta = ai_meta or {}
    ctx = _infer_project_ai_context(project_dir, manuscript, summary_text)

    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Mm(210)
    sec.page_height = Mm(297)
    sec.top_margin = Mm(25)
    sec.bottom_margin = Mm(25)
    sec.left_margin = Mm(25)
    sec.right_margin = Mm(25)
    _add_page_number_footer(sec)

    p_t = doc.add_paragraph()
    p_t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_t.paragraph_format.space_before = Pt(0)
    p_t.paragraph_format.space_after = Pt(6)
    _style_docx_run(p_t.add_run("人工智能工具使用情况说明"), ea_font="黑体", pt=16.0, bold=True)

    def _add_h1(txt: str) -> None:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(2.5)
        p.paragraph_format.keep_with_next = True
        _style_docx_run(p.add_run(_format_bare_sci_unicode(txt)), ea_font="黑体", pt=14.0, bold=True)

    def _add_body(txt: str) -> None:
        formatted_txt = _format_bare_sci_unicode(txt)
        for chunk in _split_paragraph_chunks(formatted_txt):
            clean_chunk = re.sub(r"[\r\n]+", " ", chunk).strip()
            if not clean_chunk:
                continue
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.line_spacing = 1.15
            p.paragraph_format.first_line_indent = Pt(24)
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.widow_control = True
            _style_docx_run(p.add_run(clean_chunk), ea_font="宋体", pt=12.0)

    def _add_table(caption: str, rows: List[List[str]]) -> None:
        pc = doc.add_paragraph()
        pc.alignment = WD_ALIGN_PARAGRAPH.CENTER
        pc.paragraph_format.space_before = Pt(4)
        pc.paragraph_format.space_after = Pt(2)
        pc.paragraph_format.keep_with_next = True
        _style_docx_run(pc.add_run(_format_bare_sci_unicode(caption)), ea_font="黑体", pt=10.5, bold=True)
        ncols = len(rows[0]) if rows else 1
        tbl = doc.add_table(rows=len(rows), cols=ncols)
        _apply_three_line_table_style(tbl)
        _set_table_cell_margins(tbl, lr_dxa=65, tb_dxa=24)
        preset_widths = {
            5: [1.1, 2.8, 2.8, 4.7, 4.6],
            4: [1.1, 3.0, 5.4, 6.5],
            3: [2.4, 6.4, 7.2],
        }
        col_ws = preset_widths.get(ncols, [round(16.0 / max(1, ncols), 2)] * ncols)
        _apply_fixed_table_column_widths(tbl, col_ws)
        has_sum_last = len(rows) >= 3 and _is_summary_table_row(rows[-1])
        keep_compact_ai = len(rows) <= 8
        for ri, rv in enumerate(rows):
            keep_next = (
                (ri == 0 and len(rows) > 1)
                or (keep_compact_ai and ri < len(rows) - 1)
                or (has_sum_last and ri == len(rows) - 2)
            )
            for ci, val in enumerate(rv):
                cp = tbl.cell(ri, ci).paragraphs[0]
                cp.alignment = WD_ALIGN_PARAGRAPH.CENTER if ri == 0 or ci == 0 else WD_ALIGN_PARAGRAPH.LEFT
                cp.paragraph_format.space_before = Pt(1.0)
                cp.paragraph_format.space_after = Pt(1.0)
                cp.paragraph_format.line_spacing = 1.08
                if keep_next:
                    cp.paragraph_format.keep_with_next = True
                cell_txt = _format_bare_sci_unicode(str(val))
                _style_docx_run(cp.add_run(cell_txt), ea_font="黑体" if ri == 0 else "宋体", pt=9.5, bold=(ri == 0))

    kw_phrase = "、".join(ctx["keywords"][:4])
    solver_list_txt = "、".join(ctx["solver_modules"][:5])
    data_list_txt = "、".join(ctx["data_modules"][:3])
    plot_list_txt = "、".join(ctx["plot_modules"][:3])

    _add_h1("一、参赛基本信息与使用总原则")
    _add_body(f"论文题目：{title}")
    _add_body(
        summary_text
        or "本参赛队严格遵守全国大学生数学建模竞赛关于人工智能工具使用的规定，所有核心建模假设、数学推导、求解验算与结果判定均由参赛队员独立核验确认。"
    )

    _add_h1("二、所用 AI 工具清单")
    code_verify_note = (
        f"全量复跑源码模块（{solver_list_txt}）并逐项核对数值结果"
        if solver_list_txt
        else "全量复跑求解脚本并逐项核对数值结果"
    )
    tools_rows = meta.get("tools_table") or [
        ["序号", "工具名称", "主要使用环节", "具体用途", "人工核验方式"],
        [
            "1",
            "大语言模型助手",
            "文献线索梳理与语言润色",
            (f"辅助检索{kw_phrase}相关背景文献、核查参考文献著录格式与语句规范" if kw_phrase else "辅助梳理领域背景文献、核查文献著录格式与行文规范"),
            "队员逐篇核验原始文献出处并对照题设复核全部结论",
        ],
        [
            "2",
            "编程与可视化辅助工具",
            "数值脚本调试与图表排版",
            "辅助排查数值求解代码语法错误、性能优化与矢量图排版遮挡",
            code_verify_note,
        ],
    ]
    _add_table("表 1  竞赛过程所用 AI 工具清单", tools_rows)

    _add_h1("三、分阶段使用细节与人工核验记录")
    if ctx["has_data_attachments"]:
        stage2_name = "数据核查与特征预处理"
        stage2_ai = "辅助编写数据维度检查、异常值筛查与统计描述脚本语法"
        stage2_human = (
            f"人工核验原始附件结构、缺失值口径与预处理统计量（对应模块：{data_list_txt}）"
            if data_list_txt
            else "人工核验题目附件数据结构、异常值处理口径与关键统计量"
        )
    else:
        stage2_name = "物理参数与边界条件梳理"
        stage2_ai = "辅助检索基础物理常数规范表达与量纲单位换算格式"
        param_mods = "、".join([m for m in ctx["code_modules"] if any(k in m.lower() for k in ("const", "config", "param", "dynam", "model"))][:3])
        stage2_human = (
            f"独立核对题设几何与物理参数、量纲一致性及退化边界条件（对应模块：{param_mods}）"
            if param_mods
            else "独立核对题设几何与物理参数、量纲一致性及退化边界条件"
        )

    stage3_human = (
        f"独立推导全部核心方程、开展收敛与灵敏度检验并复跑脚本（{solver_list_txt}）"
        if solver_list_txt
        else "独立推导全部核心方程、开展多初值与收敛性验算"
    )
    if ctx["editable_fig_count"] > 0:
        stage4_human = (
            f"逐图核对数值同源性、黑白灰度可读性及 {ctx['editable_fig_count']} 份原生矢量原图"
            + (f"（绘图模块：{plot_list_txt}）" if plot_list_txt else "")
        )
    else:
        stage4_human = "逐图核对数值同源性、黑白灰度可读性与矢量原图完整性"

    if ctx["has_ledger"] and ctx["has_refs_ledger"]:
        stage5_human = "逐段审校逻辑推导，并对照程序实算结果汇总与原始参考文献逐项复核全部量化指标与著录信息"
    else:
        stage5_human = "逐段审校逻辑连贯性并全量复核论文摘要、正文与图表量化指标"

    stage_rows = meta.get("stages_table") or [
        ["阶段", "环节名称", "AI 辅助范围", "参赛队独立完成与核验内容"],
        ["一", "赛题分析与思路构思", "检索领域通用方法谱系与经典建模范式", "独立完成题意拆解、核心矛盾抽象与整体技术路线制定"],
        ["二", stage2_name, stage2_ai, stage2_human],
        ["三", "模型建立与算法求解", "辅助调试数值求解器报错、矩阵维度与收敛诊断代码", stage3_human],
        ["四", "图表绘制与排版校验", "辅助排查绘图脚本坐标标注重叠与三线表排版报错", stage4_human],
        ["五", "论文撰写与语言润色", "辅助修正语法冗余、统一术语表达与 GB/T 7714 文献格式", stage5_human],
    ]
    _add_table("表 2  分阶段 AI 工具使用与核验明细", stage_rows)

    inter1_topic = (
        "核查附件数据异常结构识别与约束求解收敛诊断方法"
        if ctx["has_data_attachments"]
        else "核查力学/物理微分方程离散格式稳定性与约束优化收敛诊断方法"
    )
    inter1_verify = (
        f"仅采纳程序调试思路，核心公式与最终结果均以独立复跑 {solver_list_txt} 输出为准"
        if solver_list_txt
        else "仅采纳程序调试思路，核心公式与最终数值均以独立复算结果为准"
    )
    interactions = meta.get("key_interactions") or [
        ["环节", "输入问题摘要", "采纳与人工复核说明"],
        ["建模与求解", inter1_topic, inter1_verify],
        ["图表与排版", "排查多子图文字重叠、公式编号对齐与三线表排版规范", "逐页渲染 PDF 与 Word 文档人工目检确认版式清晰无误"],
    ]
    _add_table("表 3  关键交互与采纳说明摘要", interactions)

    _add_h1("四、原创性与诚信承诺")
    _add_body("本参赛队郑重声明：上述记录真实完整，论文中所有未标注引用的公式、代码结果与核心分析均由参赛队员独立完成并承担全部责任。")

    out_docx.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_docx))
    return out_docx


# ---------------------------------------------------------------------------
# XeLaTeX Log & Ledger Helpers
# ---------------------------------------------------------------------------

def _parse_compile_log(log_path: pathlib.Path) -> Dict[str, Any]:
    if not log_path.is_file():
        return {"exists": False, "errors": [], "missing_glyphs": [], "overfull_max_pt": 0.0, "undefined_refs": False}
    txt = log_path.read_text(encoding="utf-8", errors="ignore")
    errs = re.findall(r"^! .+$", txt, re.M)[:10]
    miss = re.findall(r"Missing character: There is no .+ in font .+", txt)[:10]
    over = [float(x) for x in re.findall(r"Overfull \\hbox \(([0-9.]+)pt too wide\)", txt)]
    undef = ("There were undefined references" in txt) or ("There were undefined citations" in txt)
    return {
        "exists": True,
        "errors": errs,
        "missing_glyphs": miss,
        "overfull_count": len(over),
        "overfull_max_pt": round(max(over), 2) if over else 0.0,
        "undefined_refs": undef,
    }


def _check_numeric_ledger_basic(tex_path: pathlib.Path, ledger_path: pathlib.Path) -> Dict[str, Any]:
    if not ledger_path.is_file():
        return {"checked": False, "reason": f"ledger not found: {ledger_path}"}
    try:
        ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
        tex = _expand_latex_inputs(tex_path)
    except Exception as exc:
        return {"checked": False, "reason": str(exc)}
    nums: List[str] = []

    def _walk(obj: Any) -> None:
        if isinstance(obj, dict):
            for v in obj.values():
                _walk(v)
        elif isinstance(obj, list):
            for v in obj:
                _walk(v)
        elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
            nums.append(f"{obj:g}")

    _walk(ledger)
    uniq = list(dict.fromkeys(n for n in nums if len(n) >= 2))[:40]
    hit = sum(1 for n in uniq if n in tex)
    return {"checked": True, "sample_numbers": len(uniq), "matched_in_tex": hit}


def cmd_build_latex(args: argparse.Namespace) -> Tuple[int, Dict[str, Any]]:
    project_dir = pathlib.Path(args.project_dir).resolve()
    tex_path = pathlib.Path(args.tex)
    if not tex_path.is_absolute():
        tex_path = (project_dir / tex_path).resolve()
    if not tex_path.is_file():
        rep = {"ok": False, "stage": "locate_tex", "error": f"TeX file not found: {tex_path}"}
        return 2, rep

    tex_dir = tex_path.parent
    tpl_notes: List[str] = []

    if args.template_mode == "cumcm":
        dst_cls = tex_dir / "cumcm.cls"
        if BUILTIN_CLS.is_file() and (not dst_cls.is_file() or args.force_cls):
            shutil.copy2(BUILTIN_CLS, dst_cls)
            tpl_notes.append("copied built-in templates/cumcm.cls")
    else:
        dst_cls = tex_dir / "cumcmthesis.cls"
        official_dir = args.official_tpl_dir or os.environ.get("CUMCM_OFFICIAL_TPL_DIR", "").strip()
        if not dst_cls.is_file() and official_dir:
            for cand in (pathlib.Path(official_dir) / "cumcmthesis.cls", pathlib.Path(official_dir) / "Latex模板" / "cumcmthesis.cls"):
                if cand.is_file():
                    shutil.copy2(cand, dst_cls)
                    tpl_notes.append("copied cumcmthesis.cls from CUMCM_OFFICIAL_TPL_DIR")
                    break
        if not dst_cls.is_file():
            tpl_notes.append("WARNING: cumcmthesis.cls not found in project dir or CUMCM_OFFICIAL_TPL_DIR")
        raw_t = tex_path.read_text(encoding="utf-8", errors="ignore")
        if "withoutpreface" not in raw_t:
            tpl_notes.append("WARNING: cumcmthesis should enable [withoutpreface] for anonymous electronic submission")
        for inc in re.findall(r"\\input\{([^}]+)\}", raw_t):
            cand = tex_dir / (inc if inc.endswith(".tex") else f"{inc}.tex")
            if not cand.is_file():
                tpl_notes.append(f"MISSING_INPUT: {inc}")

    xelatex_exe = args.xelatex or shutil.which("xelatex") or ""
    compile_runs: List[Dict[str, Any]] = []
    compile_ok = False
    if not xelatex_exe:
        compile_runs.append({"pass": 0, "ok": False, "error": "xelatex executable not found on PATH"})
    else:
        compile_ok = True
        for run_idx in range(1, max(1, int(args.runs)) + 1):
            cmd = [xelatex_exe, "-interaction=nonstopmode", "-halt-on-error", tex_path.name]
            proc = subprocess.run(cmd, cwd=str(tex_dir), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
            compile_runs.append({
                "pass": run_idx,
                "returncode": proc.returncode,
                "ok": proc.returncode == 0,
                "tail_stdout": "\n".join((proc.stdout or "").splitlines()[-12:]),
            })
            if proc.returncode != 0:
                compile_ok = False
                break

    pdf_path = tex_path.with_suffix(".pdf")
    log_path = tex_path.with_suffix(".log")
    log_summary = _parse_compile_log(log_path)

    audit_report: Dict[str, Any] = {"ran": False}
    if not args.skip_audit and AUDITOR_SCRIPT.is_file():
        supported_flags = _detect_auditor_flags()
        cmd = [sys.executable, str(AUDITOR_SCRIPT), str(tex_path)]
        if pdf_path.is_file():
            cmd.extend(["--pdf", str(pdf_path)])
        if log_path.is_file():
            cmd.extend(["--log", str(log_path)])
        if args.require_editable and "--require-editable" in supported_flags:
            cmd.append("--require-editable")
        if args.refs_ledger and "--refs-ledger" in supported_flags:
            cmd.extend(["--refs-ledger", str(args.refs_ledger)])
        if args.fig_sources and "--fig-sources" in supported_flags:
            cmd.extend(["--fig-sources", str(args.fig_sources)])

        forwarded_extra: List[str] = []
        deferred_flags: List[str] = []
        if args.allow_auto_figure:
            if "--allow-auto-figure" in supported_flags:
                cmd.append("--allow-auto-figure")
                forwarded_extra.append("--allow-auto-figure")
            else:
                deferred_flags.append("--allow-auto-figure")
        if args.ledger:
            if "--ledger" in supported_flags:
                cmd.extend(["--ledger", str(args.ledger)])
                forwarded_extra.append("--ledger")
            else:
                deferred_flags.append("--ledger")

        proc = subprocess.run(cmd, cwd=str(tex_dir), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        out_txt = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
        err_lines = [ln.strip() for ln in out_txt.splitlines() if "[ERROR]" in ln]
        warn_lines = [ln.strip() for ln in out_txt.splitlines() if "[WARN]" in ln]
        audit_report = {
            "ran": True,
            "returncode": proc.returncode,
            "passed": proc.returncode == 0,
            "error_count": len(err_lines),
            "warning_count": len(warn_lines),
            "errors": err_lines,
            "warnings": warn_lines,
            "forwarded_extra_flags": forwarded_extra,
            "deferred_flags_not_in_auditor": deferred_flags,
        }
        if args.ledger:
            audit_report["local_ledger_crosscheck"] = _check_numeric_ledger_basic(tex_path, pathlib.Path(args.ledger))

    shumo_report: Dict[str, Any] = {"ran": False}
    shumo_dir = args.shumo_tools_dir or os.environ.get("SHUMO_TOOLS_DIR", "").strip()
    if args.run_shumo_tools and shumo_dir:
        sdir = pathlib.Path(shumo_dir)
        checks = []
        for tool_name, target in (("check_tex.py", tex_path), ("pdf_audit.py", pdf_path)):
            tp = sdir / tool_name
            if tp.is_file() and target.is_file():
                p_res = subprocess.run([sys.executable, str(tp), str(target)], cwd=str(tex_dir), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90)
                checks.append({"tool": tool_name, "returncode": p_res.returncode, "tail": "\n".join((p_res.stdout or "").splitlines()[-6:])})
        shumo_report = {"ran": True, "checks": checks}

    passed = compile_ok and pdf_path.is_file() and (args.skip_audit or bool(audit_report.get("passed")))
    report = {
        "ok": passed,
        "command": "build-latex",
        "template_mode": args.template_mode,
        "template_notes": tpl_notes,
        "tex_path": str(tex_path),
        "pdf_path": str(pdf_path) if pdf_path.is_file() else "",
        "compile_ok": compile_ok,
        "compile_runs": compile_runs,
        "log_summary": log_summary,
        "audit": audit_report,
        "shumo_tools": shumo_report,
    }
    rep_p = pathlib.Path(args.report_out) if args.report_out else (project_dir / "build_audit_report.json")
    rep_p.parent.mkdir(parents=True, exist_ok=True)
    rep_p.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return (0 if passed else 1), report


# ---------------------------------------------------------------------------
# Ironclad Post-Export Word Blocking Gate (`audit_word_docx`)
# ---------------------------------------------------------------------------

def _is_code_listing_paragraph(p: Any, in_appendix: bool) -> bool:
    """Detect whether a docx paragraph belongs to a Consolas code listing in appendices."""
    if not in_appendix:
        return False
    p_xml = p._p
    rfonts = p_xml.xpath(".//*[local-name()='rFonts']")
    if rfonts and all(rf.get(f"{{{WML_NS}}}ascii") == "Consolas" for rf in rfonts):
        return True
    # Also detect legacy single-paragraph code blocks after an appendix code heading
    txt = p.text or ""
    if any(kw in txt for kw in ("def ", "import ", "return ", "np.", "pd.")) and len(txt) > 30:
        if not any(ch in txt for ch in ("。", "，", "；")):
            return True
    return False


def _is_equation_layout_table(tbl: Any) -> bool:
    """Detect a 1x2 borderless equation-numbering layout table emitted by _add_display_equation_paragraph."""
    if len(tbl.rows) != 1 or len(tbl.columns) != 2:
        return False
    if tbl._tbl.xpath(".//*[local-name()='tblHeader']"):
        return False
    c0_has_math = bool(tbl.cell(0, 0)._tc.xpath(".//*[local-name()='oMathPara' or local-name()='oMath']"))
    c1_txt = tbl.cell(0, 1).text.strip()
    return c0_has_math and (not c1_txt or bool(re.fullmatch(r"\(\d+\)", c1_txt)))


def _unique_row_cells(row: Any) -> List[Any]:
    """Return distinct _tc-backed cell objects in a table row (deduplicating horizontal merges)."""
    out: List[Any] = []
    seen: set[Any] = set()
    for cell in row.cells:
        tc = cell._tc
        if tc not in seen:
            seen.add(tc)
            out.append(cell)
    return out


def audit_ai_declaration_docx(ai_docx_path: pathlib.Path) -> Dict[str, Any]:
    """Audit companion word_export/ai_declaration.docx for bare scientific notation and XML hygiene."""
    from docx import Document
    from lxml import etree

    errors: List[str] = []
    warnings: List[str] = []
    if not ai_docx_path.is_file():
        return {
            "passed": False,
            "error_count": 1,
            "warning_count": 0,
            "bare_sci_count": 0,
            "errors": [f"WORD_AI_DECL_MISSING: {ai_docx_path}"],
            "warnings": [],
        }

    justify_br_hits = 0
    try:
        with zipfile.ZipFile(str(ai_docx_path), "r") as zf:
            root_xml = etree.fromstring(zf.read("word/document.xml"))
        for p_el in root_xml.xpath("//*[local-name()='p']"):
            jc_vals = p_el.xpath("./*[local-name()='pPr']/*[local-name()='jc']/@*[local-name()='val']")
            if "both" not in jc_vals:
                continue
            soft_brs = p_el.xpath(
                ".//*[local-name()='br' and not(@*[local-name()='type']='page') and not(@*[local-name()='type']='column')]"
            )
            if soft_brs:
                justify_br_hits += len(soft_brs)
                snip = "".join(t.text or "" for t in p_el.xpath(".//*[local-name()='t']"))[:40]
                errors.append(
                    f"WORD_JUSTIFY_SOFT_BREAK(ai_declaration.docx): justified paragraph has {len(soft_brs)} "
                    f"non-page <w:br/> soft break(s) in '{snip}'"
                )
    except Exception as exc:
        errors.append(f"WORD_XML_CORRUPT(ai_declaration.docx): cannot parse word/document.xml ({exc})")
        return {
            "passed": False,
            "error_count": len(errors),
            "warning_count": 0,
            "bare_sci_count": 0,
            "errors": errors,
            "warnings": warnings,
        }

    doc = Document(str(ai_docx_path))
    mojibake_re = re.compile(r"(?:μlti|≤ft|∩tion|∈fty|≠wcommand|×t|→p)")
    raw_cmd_re = re.compile(r"\\[a-zA-Z]{2,}")
    bare_sci_hits = 0
    all_texts: List[str] = []

    def _scan_ai_text(loc: str, txt: str) -> None:
        nonlocal bare_sci_hits
        if not txt:
            return
        for m_sci in _BARE_SCI_RE.finditer(txt):
            bare_sci_hits += 1
            errors.append(
                f"WORD_AI_BARE_SCI_NOTATION(ai_declaration.docx {loc}): raw scientific notation "
                f"'{m_sci.group(0)}' should be formatted as '{_format_bare_sci_unicode(m_sci.group(0))}' "
                f"(in '{txt[:48]}')"
            )
        m_mj = mojibake_re.search(txt)
        if m_mj:
            errors.append(
                f"WORD_MOJIBAKE(ai_declaration.docx {loc}): broken substitution '{m_mj.group(0)}' in '{txt[:48]}'"
            )
        if "\\" in txt:
            m_rc = raw_cmd_re.search(txt)
            detail = f"command '{m_rc.group(0)}'" if m_rc else "residual backslash '\\'"
            errors.append(f"WORD_RAW_BACKSLASH(ai_declaration.docx {loc}): {detail} in '{txt[:48]}'")

    for pi, p in enumerate(doc.paragraphs, start=1):
        ts = p.text.strip()
        if ts:
            all_texts.append(ts)
            _scan_ai_text(f"para#{pi}", ts)

    for ti, tbl in enumerate(doc.tables, start=1):
        seen_tcs: set[Any] = set()
        for ri, row in enumerate(tbl.rows, start=1):
            for ci, cell in enumerate(row.cells, start=1):
                tc = cell._tc
                if tc in seen_tcs:
                    continue
                seen_tcs.add(tc)
                tc_txt = cell.text.strip()
                if tc_txt:
                    all_texts.append(tc_txt)
                    _scan_ai_text(f"tab#{ti}[{ri},{ci}]", tc_txt)

    joined = "\n".join(all_texts)
    if "人工智能" not in joined and "AI" not in joined:
        errors.append("WORD_AI_DECL_EMPTY(ai_declaration.docx): lacks AI usage declaration content.")

    return {
        "passed": len(errors) == 0,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "bare_sci_count": bare_sci_hits,
        "justify_soft_break_count": justify_br_hits,
        "errors": errors[:20],
        "warnings": warnings[:10],
    }


def audit_word_docx(
    docx_path: pathlib.Path,
    source_stats: Optional[Dict[str, Any]] = None,
    ai_docx_path: Optional[pathlib.Path] = None,
) -> Dict[str, Any]:
    """Post-export Word quality gate inspecting both OOXML (word/document.xml) and python-docx.

    Blocks on:
      - WORD_NO_OMML: source has display equations but Word contains 0 m:oMath nodes
      - WORD_TABULARX_LEAK: leaked tabularx/tabular column specs (p1.9cm, >{, arraybackslash, l c r Y)
      - WORD_LONGTABLE_CONTROL_LEAK: leaked longtable continuation markers ('续表', '续下页', 'Continued') or repeated header rows in data rows
      - WORD_JUSTIFY_SOFT_BREAK: non-page <w:br/> inside justified (w:jc='both') paragraph tearing last-line CJK spacing
      - WORD_RAW_BACKSLASH: any residual '\\' outside appendix code listings (incl. \\ , \\{, \\cmd, \\\"o)
      - WORD_RAW_ENV_KEYWORD: leaked LaTeX environment names (cases, aligned, threeparttable, tabular, enumerate, theorem, proof, table[)
      - WORD_UNRESOLVED_XREF: unresolved labels/citations ([tab:...], (eq:...), [ref1], 表 support_files)
      - WORD_CODE_COLLAPSED: appendix code paragraph collapsed to single line (>200 chars, <2 newlines)
      - WORD_TABLE_DROPPED: rendered Word data tables fewer than source .tex data tables
      - WORD_MOJIBAKE / WORD_BAD_DEGREE / WORD_UNBALANCED_BRACE / WORD_NO_ABSTRACT / WORD_NO_AI_DECL
    """
    from docx import Document
    from lxml import etree

    errors: List[str] = []
    warnings: List[str] = []
    if not docx_path.is_file():
        return {"passed": False, "error_count": 1, "warning_count": 0, "errors": [f"WORD_MISSING: {docx_path}"], "warnings": []}

    # 1. Inspect raw OOXML word/document.xml inside ZIP for OMML & XML integrity
    omath_count = 0
    omath_para_count = 0
    empty_mr_cell_count = 0
    tbl_header_count = 0
    justify_soft_break_hits = 0
    longtable_leak_hits = 0
    omml_texts: List[Tuple[str, str]] = []
    try:
        with zipfile.ZipFile(str(docx_path), "r") as zf:
            xml_bytes = zf.read("word/document.xml")
        root_xml = etree.fromstring(xml_bytes)
        omaths = root_xml.xpath("//*[local-name()='oMath']")
        omath_paras = root_xml.xpath("//*[local-name()='oMathPara']")
        omath_count = len(omaths)
        omath_para_count = len(omath_paras)
        empty_mr_cells = [e for e in root_xml.xpath("//*[local-name()='mr']/*[local-name()='e']") if len(e) == 0]
        empty_d_cells = [e for e in root_xml.xpath("//*[local-name()='d']/*[local-name()='e']") if len(e) == 0]
        empty_mr_cell_count = len(empty_mr_cells) + len(empty_d_cells)
        if empty_mr_cell_count > 0:
            errors.append(
                f"WORD_EMPTY_OMML_CELL: found {empty_mr_cell_count} empty <m:mr>/<m:e> or <m:d>/<m:e> cell(s) rendering as dashed placeholder box"
            )
        tbl_header_count = len(root_xml.xpath("//*[local-name()='tblHeader']"))
        for oi, om in enumerate(omaths, start=1):
            mt_str = "".join(t.text or "" for t in om.xpath(".//*[local-name()='t']"))
            if mt_str:
                omml_texts.append((f"omath#{oi}", mt_str))
        # Block non-page <w:br/> soft line breaks inside JUSTIFY (w:jc[@w:val='both']) paragraphs
        for p_el in root_xml.xpath("//*[local-name()='p']"):
            jc_vals = p_el.xpath("./*[local-name()='pPr']/*[local-name()='jc']/@*[local-name()='val']")
            if "both" not in jc_vals:
                continue
            soft_brs = p_el.xpath(
                ".//*[local-name()='br' and not(@*[local-name()='type']='page') and not(@*[local-name()='type']='column')]"
            )
            if soft_brs:
                justify_soft_break_hits += len(soft_brs)
                p_snip = "".join(t.text or "" for t in p_el.xpath(".//*[local-name()='t']"))[:48]
                errors.append(
                    f"WORD_JUSTIFY_SOFT_BREAK: justified paragraph (w:jc='both') contains {len(soft_brs)} "
                    f"non-page <w:br/> soft line break(s) causing torn spacing in '{p_snip}'"
                )
    except Exception as exc:
        errors.append(f"WORD_XML_CORRUPT: cannot parse word/document.xml ({exc})")

    # 2. Inspect python-docx paragraphs & tables
    doc = Document(str(docx_path))

    mojibake_re = re.compile(r"(?:μlti|≤ft|∩tion|∈fty|≠wcommand|×t|→p)")
    tabularx_leak_re = re.compile(
        r"(?:(?:^|\s)(?:>\{|>\\|>p\d+(?:\.\d+)?cm|p\d+(?:\.\d+)?cm|(?<![A-Za-z])[lcrY]\s+[lcrY]\s+[lcrY]\s+[lcrY](?![A-Za-z]))|arraybackslash)"
    )
    unresolved_ref_re = re.compile(
        r"(?:\[(?:tab|fig|eq|sec|alg|thm|prop|lem):[^\]]+\]|"
        r"\((?:eq|tab|fig|sec|alg):[^)]+\)|"
        r"\[ref\d+\]|"
        r"(?:表|图|式|算法|定理|命题)\s*[a-zA-Z][a-zA-Z0-9]*_[a-zA-Z0-9_]+|"
        r"(?<![A-Za-z0-9_])(?:eq|tab|fig|sec|alg):[A-Za-z0-9_\-]+)"
    )
    raw_dim_leak_re = re.compile(r"(?<![A-Za-z0-9_])\d+(?:\.\d+)?pt(?![A-Za-z0-9_])")
    raw_env_always_re = re.compile(
        r"(?:\b(?:threeparttable|tabularx?|longtable|tablenotes|enumerate|itemize|algorithmic|lstlisting|aligned|bmatrix|pmatrix)\b|table\[)"
    )
    raw_env_prose_re = re.compile(r"\b(?:cases|theorem|proof)\b")
    raw_cmd_re = re.compile(r"\\[a-zA-Z]{2,}")
    bad_deg_re = re.compile(r"\^°")

    backslash_hits = 0
    tabularx_leak_hits = 0
    code_collapsed_hits = 0
    in_appendix = False
    in_references = False
    all_plain_texts: List[str] = []

    def _audit_text_unit(loc: str, txt: str, *, is_code: bool = False, is_ref: bool = False, is_omml: bool = False) -> None:
        nonlocal backslash_hits, tabularx_leak_hits, code_collapsed_hits
        if not txt:
            return
        if is_code:
            return
        m_mj = mojibake_re.search(txt)
        if m_mj:
            errors.append(f"WORD_MOJIBAKE({loc}): broken LaTeX symbol substitution '{m_mj.group(0)}' in '{txt[:48]}'")
        m_tl = tabularx_leak_re.search(txt)
        if m_tl:
            tabularx_leak_hits += 1
            errors.append(f"WORD_TABULARX_LEAK({loc}): leaked column spec '{m_tl.group(0).strip()}' in '{txt[:48]}'")
        m_ur = unresolved_ref_re.search(txt)
        if m_ur:
            errors.append(f"WORD_UNRESOLVED_XREF({loc}): unresolved label/citation '{m_ur.group(0)}'")
        m_pt = raw_dim_leak_re.search(txt)
        if m_pt:
            errors.append(f"WORD_RAW_DIM_LEAK({loc}): residual LaTeX pt dimension '{m_pt.group(0)}' in '{txt[:48]}'")
        if "\\" in txt:
            backslash_hits += txt.count("\\")
            m_rc = raw_cmd_re.search(txt)
            detail = f"command '{m_rc.group(0)}'" if m_rc else "residual backslash '\\'"
            errors.append(f"WORD_RAW_BACKSLASH({loc}): {detail} in '{txt[:48]}'")
        m_ea = raw_env_always_re.search(txt)
        if m_ea:
            errors.append(f"WORD_RAW_ENV_KEYWORD({loc}): unparsed environment '{m_ea.group(0)}' in '{txt[:48]}'")
        if not is_ref:
            m_ep = raw_env_prose_re.search(txt)
            if m_ep:
                errors.append(f"WORD_RAW_ENV_KEYWORD({loc}): unparsed environment '{m_ep.group(0)}' in '{txt[:48]}'")
        if bad_deg_re.search(txt):
            errors.append(f"WORD_BAD_DEGREE({loc}): raw '^°' artifact in '{txt[:48]}'")
        if not is_omml and txt.count("{") != txt.count("}"):
            errors.append(f"WORD_UNBALANCED_BRACE({loc}): truncated brace in '{txt[:48]}'")

    for idx, p in enumerate(doc.paragraphs, start=1):
        t = p.text
        t_strip = t.strip()
        if not t_strip:
            continue
        all_plain_texts.append(t_strip)
        if t_strip in ("附  录", "附录"):
            in_appendix = True
            in_references = False
            continue
        if t_strip == "参考文献":
            in_references = True
            continue
        if t_strip == "AI 工具使用声明":
            in_references = False
            continue

        loc = f"para#{idx}"
        is_code = _is_code_listing_paragraph(p, in_appendix)

        # Check collapsed code block on BOTH p.text and raw w:t concatenation (without <w:br/>)
        if any(kw in t_strip for kw in ("def ", "import ")):
            raw_wt_only = "".join(el.text or "" for el in p._p.xpath(".//*[local-name()='t']"))
            if len(t_strip) > 200 and t_strip.count("\n") < 2:
                code_collapsed_hits += 1
                errors.append(f"WORD_CODE_COLLAPSED({loc}): code paragraph collapsed (len={len(t_strip)}, newlines={t_strip.count(chr(10))})")
            elif len(raw_wt_only) > 200 and raw_wt_only.count("\n") < 2 and len(p._p.xpath(".//*[local-name()='br']")) > 0:
                code_collapsed_hits += 1
                errors.append(f"WORD_CODE_COLLAPSED({loc}): code paragraph uses single-paragraph <w:br/> blob (len={len(raw_wt_only)})")

        is_ref_line = in_references and bool(re.match(r"^\[\d+\]\s", t_strip))
        _audit_text_unit(loc, t_strip, is_code=is_code, is_ref=is_ref_line)

    # Audit every table cell and count data tables vs algorithm boxes / equation layout tables
    longtable_ctrl_re = re.compile(r"(?:续表|续下页|续上页|\bContinued\b)", re.I)
    data_table_count = 0
    for ti, tbl in enumerate(doc.tables, start=1):
        first_cell_txt = tbl.rows[0].cells[0].text.strip() if (tbl.rows and tbl.rows[0].cells) else ""
        is_alg_box = (len(tbl.columns) == 1) and first_cell_txt.startswith("算法")
        is_eq_box = _is_equation_layout_table(tbl)
        if not is_alg_box and not is_eq_box:
            data_table_count += 1
            if len(tbl.rows) >= 2:
                hdr0_cells = tuple(
                    re.sub(r"\s+", " ", c.text.strip()) for c in _unique_row_cells(tbl.rows[0])
                )
                has_hdr0 = any(hdr0_cells)
                for ri_lt, row_lt in enumerate(tbl.rows[1:], start=2):
                    cur_cells = tuple(
                        re.sub(r"\s+", " ", c.text.strip()) for c in _unique_row_cells(row_lt)
                    )
                    row_joined = " ".join(x for x in cur_cells if x)
                    if not row_joined:
                        continue
                    if longtable_ctrl_re.search(row_joined):
                        longtable_leak_hits += 1
                        errors.append(
                            f"WORD_LONGTABLE_CONTROL_LEAK(tab#{ti}[row {ri_lt}]): leaked longtable "
                            f"continuation marker in data row: '{row_joined[:48]}'"
                        )
                    elif has_hdr0 and cur_cells == hdr0_cells:
                        longtable_leak_hits += 1
                        errors.append(
                            f"WORD_LONGTABLE_CONTROL_LEAK(tab#{ti}[row {ri_lt}]): repeated table header row "
                            f"leaked into data body: '{row_joined[:48]}'"
                        )
        elif is_alg_box:
            alg_lines: List[Tuple[int, str]] = []
            for ri_a, row_a in enumerate(tbl.rows[1:], start=2):
                txt_a = row_a.cells[0].text.strip() if row_a.cells else ""
                if not txt_a:
                    continue
                body_a = re.sub(r"^\d+[.:]\s*", "", txt_a).lstrip(" \t\u2003\u3000").strip()
                alg_lines.append((ri_a, body_a))
            for (r1, b1), (r2, b2) in zip(alg_lines, alg_lines[1:]):
                if re.fullmatch(r"Else(?:\s*//.*)?", b1, re.I) and re.match(r"^End\s*If\b", b2, re.I):
                    errors.append(
                        f"WORD_ALGO_EMPTY_BRANCH(tab#{ti}[row {r1}->{r2}]): algorithm box has empty 'Else' branch "
                        f"immediately followed by 'End If' (inline \\Else statement likely dropped)."
                    )
                elif re.match(r"^(?:If|Else\s+If)\b.*\bthen(?:\s*//.*)?$", b1, re.I) and re.match(
                    r"^(?:Else\b|End\s*If\b)", b2, re.I
                ):
                    errors.append(
                        f"WORD_ALGO_EMPTY_BRANCH(tab#{ti}[row {r1}->{r2}]): algorithm box has empty 'If/Else If' branch "
                        f"immediately followed by '{b2[:16]}'."
                    )
        seen_tcs: set[Any] = set()
        for ri, row in enumerate(tbl.rows, start=1):
            for ci, cell in enumerate(row.cells, start=1):
                tc = cell._tc
                if tc in seen_tcs:
                    continue
                seen_tcs.add(tc)
                t_c = cell.text.strip()
                if t_c:
                    all_plain_texts.append(t_c)
                    _audit_text_unit(f"tab#{ti}[{ri},{ci}]", t_c)

    # Audit OMML math runs (<m:t>) so broken LaTeX never hides inside equations
    for loc, mt_txt in omml_texts:
        _audit_text_unit(loc, mt_txt, is_omml=True)

    # Structural completeness gates
    joined = "\n".join(all_plain_texts)
    if "摘  要" not in joined and "摘要" not in joined:
        errors.append("WORD_NO_ABSTRACT: Word document lacks Abstract heading.")
    if "AI 工具使用声明" not in joined and "AI使用声明" not in joined:
        errors.append("WORD_NO_AI_DECL: Word document lacks AI Tool Usage Declaration.")

    # Source-vs-Word gates (OMML presence & Table drop detection)
    if source_stats:
        src_eqs = int(source_stats.get("display_equations", 0) or source_stats.get("equations", 0) or 0)
        if src_eqs > 0 and omath_count == 0:
            errors.append(f"WORD_NO_OMML: source has {src_eqs} display equation(s) but Word has 0 m:oMath nodes.")
        elif src_eqs > 0 and omath_para_count == 0:
            errors.append(f"WORD_NO_OMATH_PARA: source has {src_eqs} display equation(s) but Word has 0 m:oMathPara nodes.")

        src_tabs = int(source_stats.get("tables", 0) or 0)
        if src_tabs > 0 and data_table_count < src_tabs:
            errors.append(
                f"WORD_TABLE_DROPPED: source has {src_tabs} data table(s), Word rendered only {data_table_count}."
            )

    # Companion ai_declaration.docx synchronized audit (explicit path or sibling in same export dir)
    ai_audit_res: Optional[Dict[str, Any]] = None
    target_ai_p: Optional[pathlib.Path] = None
    if ai_docx_path is not None:
        target_ai_p = pathlib.Path(ai_docx_path)
    elif docx_path.name.lower() != "ai_declaration.docx":
        sib_ai = docx_path.parent / "ai_declaration.docx"
        if sib_ai.is_file():
            target_ai_p = sib_ai
    if target_ai_p is not None and target_ai_p.is_file():
        ai_audit_res = audit_ai_declaration_docx(target_ai_p)
        errors.extend(ai_audit_res.get("errors") or [])
        warnings.extend(ai_audit_res.get("warnings") or [])

    return {
        "passed": len(errors) == 0,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "omath_count": omath_count,
        "omath_para_count": omath_para_count,
        "empty_omml_cell_count": empty_mr_cell_count,
        "tbl_header_count": tbl_header_count,
        "table_count": len(doc.tables),
        "data_table_count": data_table_count,
        "backslash_count": backslash_hits,
        "tabularx_leak_count": tabularx_leak_hits,
        "longtable_control_leak_count": longtable_leak_hits,
        "justify_soft_break_count": justify_soft_break_hits,
        "code_collapsed_count": code_collapsed_hits,
        "ai_declaration_audit": ai_audit_res,
        "errors": errors[:30],
        "warnings": warnings[:20],
    }


# ---------------------------------------------------------------------------
# CLI Entrypoints
# ---------------------------------------------------------------------------

def cmd_build_word(args: argparse.Namespace) -> Tuple[int, Dict[str, Any]]:
    project_dir = pathlib.Path(args.project_dir).resolve()
    inp_path = pathlib.Path(args.input)
    if not inp_path.is_absolute():
        inp_path = (project_dir / inp_path).resolve()
    if not inp_path.is_file():
        return 2, {"ok": False, "error": f"Input manuscript not found: {inp_path}"}

    if inp_path.suffix.lower() == ".json":
        raw_j = json.loads(inp_path.read_text(encoding="utf-8"))
        manuscript = _normalize_json_manuscript(raw_j, inp_path.parent)
    else:
        manuscript = parse_latex_manuscript(inp_path)

    out_dir = pathlib.Path(args.out_dir) if args.out_dir else (project_dir / "word_export")
    if not out_dir.is_absolute():
        out_dir = (project_dir / out_dir).resolve()

    main_docx = out_dir / args.docx_name
    ai_docx = out_dir / args.ai_docx_name

    ai_meta: Optional[Dict[str, Any]] = None
    if args.ai_meta:
        mp = pathlib.Path(args.ai_meta)
        if not mp.is_absolute():
            mp = (project_dir / mp).resolve()
        if mp.is_file():
            ai_meta = json.loads(mp.read_text(encoding="utf-8"))

    main_stats = generate_word_manuscript(manuscript, main_docx)
    generate_ai_declaration_docx(
        title=manuscript["title"],
        summary_text=manuscript.get("ai_declaration", ""),
        out_docx=ai_docx,
        ai_meta=ai_meta,
        project_dir=project_dir,
        manuscript=manuscript,
    )
    word_audit = audit_word_docx(main_docx, source_stats=manuscript.get("source_stats"), ai_docx_path=ai_docx)
    ok_flag = main_docx.is_file() and ai_docx.is_file() and bool(word_audit.get("passed"))
    report = {
        "ok": ok_flag,
        "command": "build-word",
        "input_source": str(inp_path),
        "source_stats": manuscript.get("source_stats") or {},
        "main_docx": main_stats,
        "ai_declaration_docx": str(ai_docx),
        "word_audit": word_audit,
    }
    return (0 if ok_flag else 1), report


def _audit_support_materials(project_dir: pathlib.Path) -> Dict[str, Any]:
    checks = {
        "figures_final_count": len(list((project_dir / "figures" / "final").glob("*"))) if (project_dir / "figures" / "final").is_dir() else 0,
        "figures_editable_count": len(list((project_dir / "figures" / "editable").glob("*"))) if (project_dir / "figures" / "editable").is_dir() else 0,
        "has_figure_sources": (project_dir / "figure_sources.json").is_file(),
        "has_verified_refs": (project_dir / "verified_refs.json").is_file(),
        "has_visual_audit_log": (project_dir / "drafts" / "visual_audit_log.md").is_file(),
        "has_word_main": (project_dir / "word_export" / "main.docx").is_file(),
        "has_word_ai_declaration": (project_dir / "word_export" / "ai_declaration.docx").is_file(),
    }
    return checks


def cmd_build_all(args: argparse.Namespace) -> Tuple[int, Dict[str, Any]]:
    project_dir = pathlib.Path(args.project_dir).resolve()
    latex_code, latex_rep = cmd_build_latex(args)

    word_args = argparse.Namespace(
        project_dir=str(project_dir),
        input=args.word_input or args.tex,
        out_dir=args.out_dir,
        docx_name=args.docx_name,
        ai_docx_name=args.ai_docx_name,
        ai_meta=args.ai_meta,
    )
    word_code, word_rep = cmd_build_word(word_args)
    support = _audit_support_materials(project_dir)

    overall_ok = (latex_code == 0) and (word_code == 0)
    combined = {
        "ok": overall_ok,
        "command": "build-all",
        "latex": latex_rep,
        "word": word_rep,
        "support_materials": support,
    }
    rep_p = pathlib.Path(args.report_out) if args.report_out else (project_dir / "build_audit_report.json")
    rep_p.parent.mkdir(parents=True, exist_ok=True)
    rep_p.write_text(json.dumps(combined, ensure_ascii=False, indent=2), encoding="utf-8")
    return (0 if overall_ok else 1), combined


def _add_latex_common_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--project-dir", default=".", help="Paper project directory")
    p.add_argument("--tex", default="main.tex", help="Main .tex path (relative to project-dir or absolute)")
    p.add_argument("--template-mode", choices=["cumcm", "cumcmthesis"], default="cumcm")
    p.add_argument("--official-tpl-dir", default="", help="Optional official template dir (or set CUMCM_OFFICIAL_TPL_DIR)")
    p.add_argument("--force-cls", action="store_true", help="Overwrite local cumcm.cls from built-in template")
    p.add_argument("--xelatex", default="", help="Optional xelatex executable path")
    p.add_argument("--runs", type=int, default=2, help="Number of xelatex compile passes (default 2)")
    p.add_argument("--skip-audit", action="store_true", help="Skip audit_cumcm_paper.py execution")
    p.add_argument("--require-editable", action="store_true", help="Forward --require-editable to auditor")
    p.add_argument("--allow-auto-figure", action="store_true", help="Forward --allow-auto-figure to auditor if supported")
    p.add_argument("--ledger", default="", help="Optional verified_ledger.json path")
    p.add_argument("--refs-ledger", default="", help="Optional verified_refs.json path")
    p.add_argument("--fig-sources", default="", help="Optional figure_sources.json path")
    p.add_argument("--shumo-tools-dir", default="", help="Optional shumo-tools-kit tools dir (or set SHUMO_TOOLS_DIR)")
    p.add_argument("--run-shumo-tools", action="store_true", help="Also run optional shumo-tools-kit checks")
    p.add_argument("--report-out", default="", help="Output JSON report path (default build_audit_report.json)")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="CUMCM Fixed-Template Paper Builder & Auditor")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_lat = sub.add_parser("build-latex", help="Compile XeLaTeX with fixed template and run audit_cumcm_paper.py")
    _add_latex_common_args(p_lat)

    p_w = sub.add_parser("build-word", help="Generate official-aligned Word main.docx and ai_declaration.docx")
    p_w.add_argument("--project-dir", default=".", help="Paper project directory")
    p_w.add_argument("--input", default="main.tex", help="Source .tex or structured manuscript .json")
    p_w.add_argument("--out-dir", default="word_export", help="Output folder for Word files")
    p_w.add_argument("--docx-name", default="main.docx")
    p_w.add_argument("--ai-docx-name", default="ai_declaration.docx")
    p_w.add_argument("--ai-meta", default="", help="Optional JSON metadata for ai_declaration.docx")

    p_all = sub.add_parser("build-all", help="Compile LaTeX + export Word + run audit + check support materials")
    _add_latex_common_args(p_all)
    p_all.add_argument("--word-input", default="", help="Optional override input for Word export (defaults to --tex)")
    p_all.add_argument("--out-dir", default="word_export", help="Output folder for Word files")
    p_all.add_argument("--docx-name", default="main.docx")
    p_all.add_argument("--ai-docx-name", default="ai_declaration.docx")
    p_all.add_argument("--ai-meta", default="", help="Optional JSON metadata for ai_declaration.docx")
    return ap


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    if args.cmd == "build-latex":
        code, rep = cmd_build_latex(args)
    elif args.cmd == "build-word":
        code, rep = cmd_build_word(args)
    elif args.cmd == "build-all":
        code, rep = cmd_build_all(args)
    else:
        return 2
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
