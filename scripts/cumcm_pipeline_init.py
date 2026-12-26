#!/usr/bin/env python3
"""CUMCM Six-Stage Engineering Workspace Initializer & Contract Verifier.

Pure Python 3.9+ standard library implementation (zero third-party dependencies).
Initializes the unified six-stage project layout, manages verified references,
knowledge gaps, and quantitative ledger entries, and enforces stage-by-stage
contract verification with non-zero exit codes on blocking violations.

CLI Usage:
    python scripts/cumcm_pipeline_init.py init <project_dir>
        --problem-type <A|B|C|D|E> --figure-mode <auto|human>
        [--template-mode <cumcm|cumcmthesis|word>] [--force]

    python scripts/cumcm_pipeline_init.py verify <project_dir> --up-to <1..6>

    python scripts/cumcm_pipeline_init.py verify-integrity <project_dir>
        [--tex <main.tex>] [--require-manifest] [--json]

    python scripts/cumcm_pipeline_init.py mark-stage <project_dir>
        --stage <1..6> --status <pending|in_progress|done>
"""

from __future__ import annotations

import argparse
import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
import pathlib
import re
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

SCHEMA_VERSION = "2.0"

VALID_PROBLEM_TYPES = ("A", "B", "C", "D", "E")
VALID_FIGURE_MODES = ("auto", "human")
VALID_TEMPLATE_MODES = ("cumcm", "cumcmthesis", "word")
VALID_STAGE_STATUSES = ("pending", "in_progress", "done")
VALID_LEDGER_KINDS = ("measured", "simulated", "planned")
VALID_FIGURE_TYPES = (
    "problem_stem",
    "real_photo",
    "real_map",
    "literature_fig",
    "data_plot",
    "vector_schematic",
    "annotated_external",
)
SELF_MADE_FIGURE_TYPES = ("data_plot", "vector_schematic", "annotated_external")
EXTERNAL_FIGURE_TYPES = (
    "problem_stem",
    "real_photo",
    "real_map",
    "literature_fig",
    "annotated_external",
)
ATTACHMENT_SOURCE_TOKENS = {
    "problem_attachment",
    "attachment",
    "problem_statement",
    "verified_literature",
}
CODE_EXTS = {".py", ".m", ".r", ".jl", ".cpp", ".c"}
IMAGE_EXTS = (".pdf", ".png", ".jpg", ".jpeg", ".svg")

STAGE_KEYS = tuple(f"stage_{i:02d}" for i in range(1, 7))

PROJECT_SUBDIRS = (
    "01_literature",
    "02_analysis",
    "03_modeling",
    "04_code/src",
    "drafts/refs",
    "figures/final",
    "figures/editable",
    "word_export",
)

UNDECLARED_PLACEHOLDER_RE = re.compile(
    r"(?:\[(?:待补充|待定|TODO|TBD)\]|待补位|待填写|(?<![A-Za-z])(?:TODO|FIXME)\s*[:：]|占位符)"
)
PREMATURE_MODEL_RE = re.compile(
    r"(?:选定主模型为|最终主模型为|决定采用.{0,12}(?:神经网络|遗传算法|粒子群|随机森林|XGBoost|LSTM))"
)
CODE_PRIVATE_PATH_RE = re.compile(
    r"(?:[A-Za-z]:[/\\]+Us" r"ers[/\\]|/Us" r"ers/|/ho" r"me/|科研配图人机协同工作台)",
    re.I,
)
PRIVATE_PATH_SCAN_EXTS = {".py", ".m", ".r", ".jl"}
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
_BARE_SCI_CELL_RE = re.compile(r"^([+-−]?)(\d+(?:\.\d+)?)[eE]([+-−]?\d+)$")
_PURE_NEG_NUM_CELL_RE = re.compile(r"^[-−](\d+(?:,\d{3})*(?:\.\d+)?)(\\%|%)?$")


def _utc_now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def _write_json(path: pathlib.Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _load_json(path: pathlib.Path) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    if not path.is_file():
        return None, f"Missing required JSON file: {path.name}"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return None, f"Failed to parse {path.name}: {exc}"
    if not isinstance(data, dict):
        return None, f"Root of {path.name} must be a JSON object."
    return data, None


def _check_markdown_doc(
    path: pathlib.Path,
    min_chars: int,
    label: str,
    errors: List[str],
) -> str:
    if not path.is_file():
        errors.append(f"MISSING_DOC: Required deliverable '{label}' not found.")
        return ""
    text = path.read_text(encoding="utf-8", errors="ignore")
    stripped = text.strip()
    if len(stripped) < min_chars:
        errors.append(
            f"DOC_TOO_SHORT: '{label}' has {len(stripped)} chars (< {min_chars} minimum)."
        )
    hits = UNDECLARED_PLACEHOLDER_RE.findall(text)
    if hits:
        errors.append(
            f"UNDECLARED_PLACEHOLDER: '{label}' contains unfinished placeholder(s): {hits[:4]}"
        )
    return text


def init_project(
    project_dir: str | pathlib.Path,
    problem_type: str,
    figure_mode: str = "auto",
    template_mode: str = "cumcm",
    force: bool = False,
) -> Dict[str, Any]:
    """Initialize the unified six-stage CUMCM workspace and JSON contract skeletons."""
    ptype = problem_type.strip().upper()
    fmode = figure_mode.strip().lower()
    tmode = template_mode.strip().lower()

    if ptype not in VALID_PROBLEM_TYPES:
        raise ValueError(
            f"Invalid problem_type '{problem_type}'. Must be one of {VALID_PROBLEM_TYPES}."
        )
    if fmode not in VALID_FIGURE_MODES:
        raise ValueError(
            f"Invalid figure_mode '{figure_mode}'. Must be one of {VALID_FIGURE_MODES}."
        )
    if tmode not in VALID_TEMPLATE_MODES:
        raise ValueError(
            f"Invalid template_mode '{template_mode}'. Must be one of {VALID_TEMPLATE_MODES}."
        )

    root = pathlib.Path(project_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)

    created_dirs: List[str] = []
    for rel_dir in PROJECT_SUBDIRS:
        target = root / rel_dir
        if not target.exists():
            created_dirs.append(rel_dir)
        target.mkdir(parents=True, exist_ok=True)

    now_iso = _utc_now_iso()
    skeletons: Dict[str, Dict[str, Any]] = {
        "pipeline_state.json": {
            "schema_version": SCHEMA_VERSION,
            "problem_type": ptype,
            "figure_mode": fmode,
            "template_mode": tmode,
            "current_stage": 1,
            "stages": {k: "pending" for k in STAGE_KEYS},
        },
        "verified_refs.json": {
            "schema_version": SCHEMA_VERSION,
            "references": [],
            "knowledge_gaps": [],
        },
        "verified_ledger.json": {
            "schema_version": SCHEMA_VERSION,
            "meta": {
                "problem_type": ptype,
                "python_version": "",
                "environment_notes": "",
                "updated_at": now_iso,
            },
            "random_seeds": {},
            "entries": [],
        },
        "figure_sources.json": {
            "schema_version": SCHEMA_VERSION,
            "figure_mode": fmode,
            "figures": [],
        },
    }

    written_files: List[str] = []
    skipped_files: List[str] = []
    for fname, payload in skeletons.items():
        fpath = root / fname
        if fpath.exists() and not force:
            skipped_files.append(fname)
            continue
        _write_json(fpath, payload)
        written_files.append(fname)

    return {
        "project_dir": str(root),
        "problem_type": ptype,
        "figure_mode": fmode,
        "template_mode": tmode,
        "created_dirs": created_dirs,
        "written_files": written_files,
        "skipped_files": skipped_files,
    }


def update_stage_status(
    project_dir: str | pathlib.Path,
    stage_num: int,
    status: str = "done",
) -> Dict[str, Any]:
    """Update a stage status inside pipeline_state.json and advance current_stage."""
    if not isinstance(stage_num, int) or stage_num < 1 or stage_num > 6:
        raise ValueError("stage_num must be an integer between 1 and 6.")
    if status not in VALID_STAGE_STATUSES:
        raise ValueError(f"status must be one of {VALID_STAGE_STATUSES}.")

    root = pathlib.Path(project_dir).resolve()
    state_path = root / "pipeline_state.json"
    state, err = _load_json(state_path)
    if err or state is None:
        raise FileNotFoundError(err or "pipeline_state.json not found.")

    stages = state.setdefault("stages", {k: "pending" for k in STAGE_KEYS})
    stages[f"stage_{stage_num:02d}"] = status

    if status == "done":
        next_stage = min(6, stage_num + 1)
        prev_cur = state.get("current_stage", 1)
        state["current_stage"] = max(prev_cur, next_stage) if isinstance(prev_cur, int) else next_stage
    elif status == "in_progress":
        state["current_stage"] = stage_num

    _write_json(state_path, state)
    return state


def register_verified_ref(
    project_dir: str | pathlib.Path,
    key: str,
    author: str,
    title: str,
    year: str,
    raw: str,
    source_type: str = "journal",
    url_or_doi: str = "",
    verified: bool = True,
    relevance: str = "",
    overwrite: bool = True,
) -> Dict[str, Any]:
    """Register or update a verified reference entry in verified_refs.json."""
    key_s = key.strip()
    title_s = title.strip()
    raw_s = raw.strip()
    if not key_s or not title_s or not raw_s:
        raise ValueError("Reference key, title, and raw GB/T 7714 citation must be non-empty.")

    root = pathlib.Path(project_dir).resolve()
    refs_path = root / "verified_refs.json"
    data, err = _load_json(refs_path)
    if err or data is None:
        data = {"schema_version": SCHEMA_VERSION, "references": [], "knowledge_gaps": []}

    refs = data.setdefault("references", [])
    entry: Dict[str, Any] = {
        "key": key_s,
        "author": author.strip(),
        "title": title_s,
        "year": str(year).strip(),
        "source_type": source_type.strip() or "journal",
        "raw": raw_s,
        "url_or_doi": url_or_doi.strip(),
        "verified": bool(verified),
        "relevance": relevance.strip(),
    }

    for idx, existing in enumerate(refs):
        if isinstance(existing, dict) and str(existing.get("key", "")).strip() == key_s:
            if not overwrite:
                raise ValueError(f"Duplicate reference key '{key_s}' with overwrite=False.")
            refs[idx] = entry
            _write_json(refs_path, data)
            return entry

    refs.append(entry)
    _write_json(refs_path, data)
    return entry


def register_knowledge_gap(
    project_dir: str | pathlib.Path,
    gap_id: str,
    topic: str,
    impact: str,
    fallback_strategy: str,
    status: str = "open",
    overwrite: bool = True,
) -> Dict[str, Any]:
    """Register or update an explicit knowledge gap entry in verified_refs.json."""
    gid = gap_id.strip()
    topic_s = topic.strip()
    fb_s = fallback_strategy.strip()
    if not gid or not topic_s or not fb_s:
        raise ValueError("gap_id, topic, and fallback_strategy must be non-empty.")

    root = pathlib.Path(project_dir).resolve()
    refs_path = root / "verified_refs.json"
    data, err = _load_json(refs_path)
    if err or data is None:
        data = {"schema_version": SCHEMA_VERSION, "references": [], "knowledge_gaps": []}

    gaps = data.setdefault("knowledge_gaps", [])
    entry = {
        "id": gid,
        "topic": topic_s,
        "impact": impact.strip(),
        "fallback_strategy": fb_s,
        "status": status.strip() or "open",
    }

    for idx, existing in enumerate(gaps):
        if isinstance(existing, dict) and str(existing.get("id", "")).strip() == gid:
            if not overwrite:
                raise ValueError(f"Duplicate knowledge gap id '{gid}' with overwrite=False.")
            gaps[idx] = entry
            _write_json(refs_path, data)
            return entry

    gaps.append(entry)
    _write_json(refs_path, data)
    return entry


def register_ledger_entry(
    project_dir: str | pathlib.Path,
    key: str,
    value: Any,
    unit: str,
    precision: int,
    kind: str,
    source_script: str,
    question: str,
    table_or_section: str,
    notes: str = "",
    overwrite: bool = True,
) -> Dict[str, Any]:
    """Register or update a single verified quantitative fact in verified_ledger.json."""
    key_s = key.strip()
    kind_s = kind.strip().lower()
    src_s = source_script.strip()
    q_s = question.strip()
    loc_s = table_or_section.strip()

    if not key_s:
        raise ValueError("Ledger entry 'key' must be non-empty.")
    if value is None or (isinstance(value, str) and not value.strip()):
        raise ValueError("Ledger entry 'value' must not be None or empty.")
    if not isinstance(unit, str):
        raise ValueError("Ledger entry 'unit' must be a string (use '' or '无量纲' if dimensionless).")
    if not isinstance(precision, int) or isinstance(precision, bool) or precision < 0:
        raise ValueError("Ledger entry 'precision' must be a non-negative integer.")
    if kind_s not in VALID_LEDGER_KINDS:
        raise ValueError(f"Ledger entry 'kind' must be one of {VALID_LEDGER_KINDS}.")
    if not src_s or not q_s or not loc_s:
        raise ValueError("source_script, question, and table_or_section must be non-empty.")

    root = pathlib.Path(project_dir).resolve()
    ledger_path = root / "verified_ledger.json"
    data, err = _load_json(ledger_path)
    if err or data is None:
        data = {
            "schema_version": SCHEMA_VERSION,
            "meta": {"problem_type": "", "python_version": "", "environment_notes": "", "updated_at": ""},
            "random_seeds": {},
            "entries": [],
        }

    meta = data.setdefault("meta", {})
    if isinstance(meta, dict):
        meta["updated_at"] = _utc_now_iso()
        if not meta.get("python_version"):
            meta["python_version"] = sys.version.split()[0]

    entries = data.setdefault("entries", [])
    record: Dict[str, Any] = {
        "key": key_s,
        "value": value,
        "unit": unit,
        "precision": precision,
        "kind": kind_s,
        "source_script": src_s,
        "question": q_s,
        "table_or_section": loc_s,
    }
    if notes.strip():
        record["notes"] = notes.strip()

    for idx, existing in enumerate(entries):
        if isinstance(existing, dict) and str(existing.get("key", "")).strip() == key_s:
            if not overwrite:
                raise ValueError(f"Duplicate ledger key '{key_s}' with overwrite=False.")
            entries[idx] = record
            _write_json(ledger_path, data)
            return record

    entries.append(record)
    _write_json(ledger_path, data)
    return record


def _format_numeric_math_cell(s: str) -> str:
    """Format bare scientific notation and pure negative numeric strings into LaTeX math mode."""
    if not s or (s.startswith("$") and s.endswith("$")):
        return s
    m_sci = _BARE_SCI_CELL_RE.match(s)
    if m_sci:
        sign_raw, mant, exp_raw = m_sci.group(1), m_sci.group(2), m_sci.group(3)
        try:
            if Decimal(mant) == 0:
                return mant
        except InvalidOperation:
            pass
        sign = "-" if sign_raw in ("-", "−") else sign_raw
        exp_int = int(exp_raw.replace("−", "-"))
        return f"${sign}{mant}\\times 10^{{{exp_int}}}$"
    m_neg = _PURE_NEG_NUM_CELL_RE.match(s)
    if m_neg:
        body, pct = m_neg.group(1), m_neg.group(2) or ""
        pct_tex = r"\%" if pct else ""
        return f"$-{body}{pct_tex}$"
    return s


def _format_table_cell(val: Any, prec: Optional[int]) -> str:
    if val is None:
        return "—"
    if isinstance(val, bool):
        return "是" if val else "否"
    if isinstance(val, (int, float, Decimal)):
        if prec is not None:
            try:
                d = Decimal(str(val))
                if d.is_finite():
                    quant = Decimal(10) ** (-prec) if prec > 0 else Decimal("1")
                    q = d.quantize(quant, rounding=ROUND_HALF_UP)
                    if q == 0:
                        q = abs(q)
                    return _format_numeric_math_cell(str(q))
            except InvalidOperation:
                pass
        if val == 0:
            if isinstance(val, Decimal):
                return str(abs(val))
            return "0.0" if isinstance(val, float) else "0"
        return _format_numeric_math_cell(str(val))
    s = str(val).strip()
    s = re.sub(r"(?<![0-9A-Za-z])[-−]0(\.0+)(?![0-9])", r"0\1", s)
    if s in ("-0", "−0", "-0%", "−0%", "-0\\%", "−0\\%"):
        s = s.lstrip("-−")
    return _format_numeric_math_cell(s)


def export_verified_latex_table(
    headers: Sequence[str],
    rows: Sequence[Sequence[Any]],
    caption: str,
    label: str,
    out_path: Union[str, pathlib.Path],
    note: str = "",
    col_spec: str = "",
    precision_map: Optional[Dict[Union[int, str], int]] = None,
) -> pathlib.Path:
    """Export computed results directly to a standard vertical-rule-free booktabs + threeparttable .tex snippet.

    Intended to be called from Stage 4 Python scripts (e.g. writing to 04_code/tables/tab_*.tex)
    and referenced via \\input{...} in main.tex to eliminate manual number transcription drift.
    """
    hdrs = [str(h).strip() for h in headers]
    if not hdrs:
        raise ValueError("headers must be a non-empty sequence.")
    cap_s = str(caption).strip()
    lbl_s = str(label).strip()
    if not cap_s or not lbl_s:
        raise ValueError("caption and label must be non-empty strings.")

    ncols = len(hdrs)
    spec_s = str(col_spec).strip()
    if spec_s:
        if "|" in spec_s:
            raise ValueError("col_spec must NOT contain vertical rule '|' (CUMCM three-line booktabs standard).")
    else:
        col_aligns = []
        for ci in range(ncols):
            if ci == 0:
                col_aligns.append("l")
                continue
            num_cnt, non_empty = 0, 0
            for row in rows:
                if ci < len(row) and row[ci] is not None and str(row[ci]).strip() != "":
                    non_empty += 1
                    v = row[ci]
                    if isinstance(v, (int, float, Decimal)) and not isinstance(v, bool):
                        num_cnt += 1
                    elif re.fullmatch(r"[+-−]?\d+(?:,\d{3})*(?:\.\d+)?(?:[eE][+-−]?\d+)?(?:\\%|%)?", str(v).strip()):
                        num_cnt += 1
            col_aligns.append("r" if (non_empty > 0 and num_cnt * 2 >= non_empty) else "c")
        spec_s = " ".join(col_aligns)

    pmap = precision_map or {}
    col_precs: List[Optional[int]] = []
    for ci, hname in enumerate(hdrs):
        p_val = pmap.get(ci, pmap.get(hname))
        if p_val is not None:
            if not isinstance(p_val, int) or isinstance(p_val, bool) or p_val < 0:
                raise ValueError(f"precision_map value for column {ci} ('{hname}') must be int >= 0.")
        col_precs.append(p_val)

    lines = [
        r"\begin{table}[!htbp]",
        r"  \centering",
        r"  \begin{threeparttable}",
        f"    \\caption{{{cap_s}}}",
        f"    \\label{{{lbl_s}}}",
        f"    \\begin{{tabular}}{{{spec_s}}}",
        r"      \toprule",
        "      " + " & ".join(hdrs) + r" \\",
        r"      \midrule",
    ]
    for row in rows:
        row_cells = []
        for ci in range(ncols):
            raw_v = row[ci] if ci < len(row) else None
            row_cells.append(_format_table_cell(raw_v, col_precs[ci]))
        lines.append("      " + " & ".join(row_cells) + r" \\")
    lines.append(r"      \bottomrule")
    lines.append(r"    \end{tabular}")
    note_s = str(note).strip()
    if note_s:
        prefix = "" if re.match(r"^(?:注\s*[:：]|Note\s*:)", note_s, re.I) else "注："
        lines.extend(
            [
                r"    \begin{tablenotes}[flushleft]",
                r"      \footnotesize",
                f"      \\item {prefix}{note_s}",
                r"    \end{tablenotes}",
            ]
        )
    lines.extend([r"  \end{threeparttable}", r"\end{table}"])

    out_file = pathlib.Path(out_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_file


def _verify_pipeline_state(root: pathlib.Path, errors: List[str]) -> Optional[Dict[str, Any]]:
    state, err = _load_json(root / "pipeline_state.json")
    if err or state is None:
        errors.append(f"STATE_INVALID: {err}")
        return None
    if str(state.get("schema_version", "")) != SCHEMA_VERSION:
        errors.append(
            f"STATE_SCHEMA: pipeline_state.json schema_version must be '{SCHEMA_VERSION}'."
        )
    if state.get("problem_type") not in VALID_PROBLEM_TYPES:
        errors.append(f"STATE_PROBLEM_TYPE: invalid problem_type '{state.get('problem_type')}'.")
    if state.get("figure_mode") not in VALID_FIGURE_MODES:
        errors.append(f"STATE_FIGURE_MODE: invalid figure_mode '{state.get('figure_mode')}'.")
    if state.get("template_mode") not in VALID_TEMPLATE_MODES:
        errors.append(f"STATE_TEMPLATE_MODE: invalid template_mode '{state.get('template_mode')}'.")
    cur = state.get("current_stage")
    if not isinstance(cur, int) or isinstance(cur, bool) or cur < 1 or cur > 6:
        errors.append(f"STATE_CURRENT_STAGE: current_stage must be integer 1..6, got '{cur}'.")
    stages = state.get("stages")
    if not isinstance(stages, dict):
        errors.append("STATE_STAGES: 'stages' must be an object mapping stage_01..stage_06.")
    else:
        for sk in STAGE_KEYS:
            if stages.get(sk) not in VALID_STAGE_STATUSES:
                errors.append(
                    f"STATE_STAGE_VAL: '{sk}' has invalid status '{stages.get(sk)}'."
                )
    return state


def _verify_stage_01(root: pathlib.Path, errors: List[str], warnings: List[str]) -> None:
    _check_markdown_doc(
        root / "01_literature" / "literature_and_background.md",
        min_chars=100,
        label="01_literature/literature_and_background.md",
        errors=errors,
    )
    refs_data, err = _load_json(root / "verified_refs.json")
    if err or refs_data is None:
        errors.append(f"REFS_INVALID: {err}")
        return

    refs = refs_data.get("references")
    gaps = refs_data.get("knowledge_gaps", [])
    if not isinstance(refs, list):
        errors.append("REFS_SCHEMA: verified_refs.json 'references' must be a list.")
        return
    if not isinstance(gaps, list):
        errors.append("REFS_SCHEMA: verified_refs.json 'knowledge_gaps' must be a list.")
        return

    seen_keys = set()
    for idx, item in enumerate(refs, start=1):
        if not isinstance(item, dict):
            errors.append(f"REF_ITEM_INVALID: reference #{idx} must be a JSON object.")
            continue
        rkey = str(item.get("key", "")).strip()
        rtitle = str(item.get("title", "")).strip()
        rraw = str(item.get("raw", "")).strip()
        if not rkey:
            errors.append(f"REF_KEY_MISSING: reference #{idx} missing non-empty 'key'.")
        elif rkey in seen_keys:
            errors.append(f"REF_KEY_DUP: duplicate reference key '{rkey}'.")
        else:
            seen_keys.add(rkey)
        if not rtitle:
            errors.append(f"REF_TITLE_MISSING: reference '{rkey or idx}' missing 'title'.")
        if not rraw:
            errors.append(f"REF_RAW_MISSING: reference '{rkey or idx}' missing 'raw' GB/T 7714 string.")
        if item.get("verified") is False:
            errors.append(f"REF_UNVERIFIED: reference '{rkey or idx}' is marked verified=false.")
        blob = f"{rtitle} {rraw} {item.get('author', '')}"
        if UNDECLARED_PLACEHOLDER_RE.search(blob):
            errors.append(f"REF_PLACEHOLDER: reference '{rkey or idx}' contains placeholder text.")

    for idx, gap in enumerate(gaps, start=1):
        if not isinstance(gap, dict):
            errors.append(f"GAP_INVALID: knowledge_gaps #{idx} must be a JSON object.")
            continue
        if not str(gap.get("topic", "")).strip() or not str(gap.get("fallback_strategy", "")).strip():
            errors.append(
                f"GAP_INCOMPLETE: knowledge_gaps #{idx} requires non-empty 'topic' and 'fallback_strategy'."
            )

    if len(refs) == 0 and len(gaps) == 0:
        errors.append(
            "REFS_EMPTY: verified_refs.json has 0 references and 0 knowledge_gaps "
            "(register verified sources or explicitly declare knowledge_gaps)."
        )
    elif len(refs) == 0:
        warnings.append(
            "REFS_ZERO_WITH_GAPS: verified_refs.json has 0 references (relying solely on declared knowledge_gaps)."
        )


def _verify_stage_02(root: pathlib.Path, errors: List[str], warnings: List[str]) -> None:
    restate_txt = _check_markdown_doc(
        root / "02_analysis" / "problem_restatement.md",
        min_chars=80,
        label="02_analysis/problem_restatement.md",
        errors=errors,
    )
    analysis_txt = _check_markdown_doc(
        root / "02_analysis" / "problem_analysis.md",
        min_chars=150,
        label="02_analysis/problem_analysis.md",
        errors=errors,
    )
    if restate_txt and PREMATURE_MODEL_RE.search(restate_txt):
        warnings.append(
            "STAGE02_PREMATURE_MODEL: problem_restatement.md appears to lock a concrete model too early."
        )
    if analysis_txt:
        checks = (
            ("STAGE02_NO_TOPOLOGY", ("拓扑", "依赖", "串行", "并行", "嵌套"), "sub-problem dependency topology"),
            ("STAGE02_NO_DATA_TRAPS", ("陷阱", "约束", "缺失", "异常", "禁用"), "data trap screening"),
            ("STAGE02_NO_METRICS", ("指标", "评价", "度量"), "quantifiable evaluation metrics"),
        )
        for code, kws, desc in checks:
            if not any(kw in analysis_txt for kw in kws):
                errors.append(
                    f"{code}: 02_analysis/problem_analysis.md missing required section/content for {desc}."
                )


def _verify_stage_03(root: pathlib.Path, errors: List[str], warnings: List[str]) -> None:
    spec_txt = _check_markdown_doc(
        root / "03_modeling" / "model_spec.md",
        min_chars=200,
        label="03_modeling/model_spec.md",
        errors=errors,
    )
    if not spec_txt:
        return
    required_topics = (
        ("STAGE03_NO_ASSUMPTIONS", ("假设",), "modeling assumptions and boundaries"),
        ("STAGE03_NO_SYMBOLS", ("符号",), "global unique symbol table"),
        ("STAGE03_NO_PRIMARY_MODEL", ("主模型", "目标函数", "控制方程", "递推"), "primary mathematical model"),
        ("STAGE03_NO_BACKUP_MODEL", ("备选", "备用", "对照"), "backup or comparison model"),
        ("STAGE03_NO_VALIDATION_PLAN", ("检验", "灵敏度", "鲁棒"), "verification and sensitivity plan"),
    )
    for code, kws, desc in required_topics:
        if not any(kw in spec_txt for kw in kws):
            errors.append(
                f"{code}: 03_modeling/model_spec.md missing required section/content for {desc}."
            )
    if "泄露" not in spec_txt and "泄漏" not in spec_txt and "划分" not in spec_txt:
        warnings.append(
            "STAGE03_LEAKAGE_NOTE: 03_modeling/model_spec.md does not explicitly mention leakage or split hygiene."
        )


def _scan_code_private_paths(root: pathlib.Path, errors: List[str]) -> None:
    """Recursively scan 04_code/src/ scripts for hardcoded local/private absolute paths."""
    src_dir = root / "04_code" / "src"
    if not src_dir.is_dir():
        return
    leaks: List[str] = []
    for p in sorted(src_dir.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in PRIVATE_PATH_SCAN_EXTS:
            continue
        if any(part in {"__pycache__", ".git", ".venv", "venv"} for part in p.parts):
            continue
        try:
            txt = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        m = CODE_PRIVATE_PATH_RE.search(txt)
        if m:
            rel = str(p.relative_to(root)).replace("\\", "/")
            leaks.append(f"{rel}('{m.group(0)[:36]}')")
    if leaks:
        errors.append(
            f"CODE_PRIVATE_PATH_LEAK: {len(leaks)} source file(s) under 04_code/src/ contain hardcoded private path(s): {leaks[:6]}"
        )


def _scan_code_skill_dependencies(root: pathlib.Path, errors: List[str]) -> None:
    """Recursively scan 04_code/**/*.py (skipping drafts/) for external Skill dependencies or workflow tags."""
    code_dir = root / "04_code"
    if not code_dir.is_dir():
        return
    skip_dirs = {"drafts", "__pycache__", ".git", ".venv", "venv"}
    hits: List[str] = []
    for p in sorted(code_dir.rglob("*.py")):
        if not p.is_file():
            continue
        rel_parts = p.relative_to(code_dir).parts[:-1]
        if any(part in skip_dirs for part in rel_parts):
            continue
        rel = str(p.relative_to(root)).replace("\\", "/")
        try:
            txt = p.read_text(encoding="utf-8", errors="ignore")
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


def _load_integrity_verifier():
    """Safely load sibling scripts/verify_modeling_integrity.py without breaking standalone usage."""
    mod_path = pathlib.Path(__file__).resolve().parent / "verify_modeling_integrity.py"
    if not mod_path.is_file():
        return None
    try:
        import importlib.util

        spec = importlib.util.spec_from_file_location("_cumcm_verify_modeling_integrity", str(mod_path))
        if spec is None or spec.loader is None:
            return None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception:
        return None


def _run_stage04_integrity_checks(root: pathlib.Path, errors: List[str], warnings: List[str]) -> None:
    """Invoke Stage-4 integrity probes non-destructively (blocking on failed integrity_manifest.json)."""
    vmi = _load_integrity_verifier()
    if vmi is None:
        return
    try:
        res = vmi.verify_modeling_integrity(
            root,
            probes=("callgraph", "ablation", "uncertainty", "manifest"),
        )
    except Exception:
        return
    probes = res.get("probes", {})
    man = probes.get("manifest", {})
    errors.extend(man.get("errors", []))
    warnings.extend(man.get("warnings", []))
    for pname in ("callgraph", "ablation", "uncertainty"):
        p_res = probes.get(pname, {})
        for msg in p_res.get("errors", []):
            if msg not in warnings:
                warnings.append(msg)
        for msg in p_res.get("warnings", []):
            if msg not in warnings:
                warnings.append(msg)


def _run_stage06_integrity_checks(root: pathlib.Path, errors: List[str], warnings: List[str]) -> None:
    """Invoke Stage-6 cross-table/prose count & uncertainty probes non-destructively."""
    vmi = _load_integrity_verifier()
    if vmi is None:
        return
    tex_path = root / "main.tex"
    if not tex_path.is_file():
        return
    try:
        res = vmi.verify_modeling_integrity(
            root,
            tex_path=tex_path,
            probes=("uncertainty", "counts", "manifest"),
        )
    except Exception:
        return
    probes = res.get("probes", {})
    # Manifest errors (incl. dynamic_counts vs main.tex table drift) block Stage 6 cleanly without duplicates
    for msg in probes.get("manifest", {}).get("errors", []):
        if msg not in errors:
            errors.append(msg)
    for pname in ("uncertainty", "counts"):
        p_res = probes.get(pname, {})
        for msg in p_res.get("errors", []):
            if msg not in warnings:
                warnings.append(msg)
        for msg in p_res.get("warnings", []):
            if msg not in warnings:
                warnings.append(msg)


def _verify_stage_04(root: pathlib.Path, errors: List[str], warnings: List[str]) -> None:
    src_dir = root / "04_code" / "src"
    if not src_dir.is_dir():
        errors.append("STAGE04_SRC_DIR_MISSING: 04_code/src/ directory does not exist.")
    else:
        code_files = [
            p for p in src_dir.rglob("*") if p.is_file() and p.suffix.lower() in CODE_EXTS
        ]
        if not code_files:
            errors.append("STAGE04_NO_CODE_FILES: 04_code/src/ contains no modeling source scripts.")
        _scan_code_private_paths(root, errors)
    _scan_code_skill_dependencies(root, errors)
    _run_stage04_integrity_checks(root, errors, warnings)

    _check_markdown_doc(
        root / "04_code" / "results_summary.md",
        min_chars=120,
        label="04_code/results_summary.md",
        errors=errors,
    )
    _check_markdown_doc(
        root / "04_code" / "code_report.md",
        min_chars=80,
        label="04_code/code_report.md",
        errors=errors,
    )

    ledger, err = _load_json(root / "verified_ledger.json")
    if err or ledger is None:
        errors.append(f"LEDGER_INVALID: {err}")
        return

    if not isinstance(ledger.get("meta"), dict):
        errors.append("LEDGER_SCHEMA: verified_ledger.json missing 'meta' object.")
    if not isinstance(ledger.get("random_seeds"), dict):
        errors.append("LEDGER_SCHEMA: verified_ledger.json missing 'random_seeds' object.")
    elif len(ledger["random_seeds"]) == 0:
        warnings.append(
            "LEDGER_SEEDS_EMPTY: verified_ledger.json 'random_seeds' is empty (record seeds if any stochastic step is used)."
        )

    entries = ledger.get("entries")
    if not isinstance(entries, list) or len(entries) == 0:
        errors.append("LEDGER_EMPTY: verified_ledger.json 'entries' must be a non-empty list.")
        return

    seen_keys = set()
    for idx, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict):
            errors.append(f"LEDGER_ENTRY_INVALID: entry #{idx} must be a JSON object.")
            continue
        ekey = str(entry.get("key", "")).strip()
        if not ekey:
            errors.append(f"LEDGER_KEY_MISSING: entry #{idx} missing 'key'.")
        elif ekey in seen_keys:
            errors.append(f"LEDGER_KEY_DUP: duplicate ledger key '{ekey}'.")
        else:
            seen_keys.add(ekey)

        val = entry.get("value")
        if val is None or (isinstance(val, str) and (not val.strip() or UNDECLARED_PLACEHOLDER_RE.search(val))):
            errors.append(f"LEDGER_VALUE_INVALID: entry '{ekey or idx}' has empty or placeholder 'value'.")

        if not isinstance(entry.get("unit"), str):
            errors.append(f"LEDGER_UNIT_INVALID: entry '{ekey or idx}' missing string 'unit'.")

        prec = entry.get("precision")
        if not isinstance(prec, int) or isinstance(prec, bool) or prec < 0:
            errors.append(f"LEDGER_PRECISION_INVALID: entry '{ekey or idx}' requires integer precision >= 0.")

        kind = str(entry.get("kind", "")).strip().lower()
        if kind not in VALID_LEDGER_KINDS:
            errors.append(
                f"LEDGER_KIND_INVALID: entry '{ekey or idx}' has invalid kind '{kind}' "
                f"(must be one of {VALID_LEDGER_KINDS})."
            )

        src = str(entry.get("source_script", "")).strip()
        if not src:
            errors.append(f"LEDGER_SOURCE_MISSING: entry '{ekey or idx}' missing 'source_script'.")
        elif src.lower() not in ATTACHMENT_SOURCE_TOKENS:
            candidate = root / src
            if not candidate.is_file():
                errors.append(
                    f"LEDGER_SOURCE_NOT_FOUND: entry '{ekey or idx}' source_script '{src}' does not exist."
                )

        if not str(entry.get("question", "")).strip():
            errors.append(f"LEDGER_QUESTION_MISSING: entry '{ekey or idx}' missing 'question'.")
        if not str(entry.get("table_or_section", "")).strip():
            errors.append(
                f"LEDGER_LOCATION_MISSING: entry '{ekey or idx}' missing 'table_or_section'."
            )


def _find_figure_file(root: pathlib.Path, stem: str, subdir: str) -> Optional[pathlib.Path]:
    base = root / subdir
    if not base.is_dir():
        return None
    for ext in IMAGE_EXTS:
        cand = base / f"{stem}{ext}"
        if cand.is_file():
            return cand
    return None


def _verify_stage_05(
    root: pathlib.Path,
    state: Optional[Dict[str, Any]],
    errors: List[str],
    warnings: List[str],
) -> None:
    fig_data, err = _load_json(root / "figure_sources.json")
    if err or fig_data is None:
        errors.append(f"FIG_SOURCES_INVALID: {err}")
        return

    figures = fig_data.get("figures")
    if not isinstance(figures, list):
        errors.append("FIG_SOURCES_SCHEMA: figure_sources.json 'figures' must be a list.")
        return

    if len(figures) == 0:
        warnings.append("FIG_SOURCES_EMPTY: figure_sources.json has 0 registered figures.")
        return

    has_self_made = False
    has_schematic = False
    seen_stems = set()
    for idx, fig in enumerate(figures, start=1):
        if not isinstance(fig, dict):
            errors.append(f"FIG_ENTRY_INVALID: figure #{idx} must be a JSON object.")
            continue
        stem = str(fig.get("stem", "")).strip()
        ftype = str(fig.get("type", "")).strip()
        source = str(fig.get("source", "")).strip()

        if not stem:
            errors.append(f"FIG_STEM_MISSING: figure #{idx} missing 'stem'.")
            continue
        if stem in seen_stems:
            errors.append(f"FIG_STEM_DUP: duplicate figure stem '{stem}'.")
        seen_stems.add(stem)

        if ftype not in VALID_FIGURE_TYPES:
            errors.append(f"FIG_TYPE_INVALID: figure '{stem}' has invalid type '{ftype}'.")
            continue

        if ftype in EXTERNAL_FIGURE_TYPES and not source:
            errors.append(f"FIG_SOURCE_MISSING: external figure '{stem}' missing 'source' attribution.")

        rendered = _find_figure_file(root, stem, "figures/final") or _find_figure_file(root, stem, "figures")
        if rendered is None:
            errors.append(f"FIG_RENDERED_MISSING: figure '{stem}' not found in figures/final/ or figures/.")

        if ftype in SELF_MADE_FIGURE_TYPES:
            has_self_made = True
            if ftype == "vector_schematic":
                has_schematic = True
            edit_dir = root / "figures" / "editable"
            has_edit = any((edit_dir / f"{stem}{ext}").is_file() for ext in (".svg", ".pptx", ".drawio"))
            if not has_edit:
                errors.append(
                    f"FIG_EDITABLE_MISSING: self-made figure '{stem}' lacks editable file in figures/editable/."
                )

    if has_self_made:
        audit_log = root / "drafts" / "visual_audit_log.md"
        if not audit_log.is_file() or len(audit_log.read_text(encoding="utf-8", errors="ignore").strip()) < 40:
            errors.append("FIG_AUDIT_LOG_MISSING: drafts/visual_audit_log.md is missing or incomplete.")

    fmode = (state or {}).get("figure_mode", fig_data.get("figure_mode", "auto"))
    if has_schematic and fmode == "human":
        sel_path = root / "drafts" / "refs" / "user_selection.md"
        if not sel_path.is_file() or len(sel_path.read_text(encoding="utf-8", errors="ignore").strip()) < 20:
            errors.append(
                "FIG_USER_SELECTION_MISSING: figure_mode='human' requires drafts/refs/user_selection.md."
            )


def _verify_stage_06(
    root: pathlib.Path,
    state: Optional[Dict[str, Any]],
    errors: List[str],
    warnings: List[str],
) -> None:
    tmode = (state or {}).get("template_mode", "cumcm")
    if tmode in ("cumcm", "cumcmthesis"):
        tex_path = root / "main.tex"
        if not tex_path.is_file():
            errors.append("STAGE06_TEX_MISSING: main.tex not found in project root.")
        else:
            tex_txt = tex_path.read_text(encoding="utf-8", errors="ignore")
            if len(tex_txt.strip()) < 300:
                errors.append("STAGE06_TEX_SHORT: main.tex appears incomplete (< 300 chars).")
            hits = UNDECLARED_PLACEHOLDER_RE.findall(tex_txt)
            if hits:
                errors.append(f"STAGE06_TEX_PLACEHOLDER: main.tex contains placeholders: {hits[:4]}")
        pdf_path = root / "main.pdf"
        if not pdf_path.is_file() or pdf_path.stat().st_size == 0:
            errors.append("STAGE06_PDF_MISSING: compiled main.pdf not found or empty.")
    elif tmode == "word":
        word_dir = root / "word_export"
        docx_files = list(word_dir.glob("*.docx")) if word_dir.is_dir() else []
        if not docx_files:
            errors.append("STAGE06_WORD_MISSING: word_export/ contains no .docx deliverable.")
    else:
        warnings.append(f"STAGE06_UNKNOWN_TEMPLATE: unrecognized template_mode '{tmode}'.")

    drafts_dir = root / "drafts"
    stages_map = (state or {}).get("stages") if isinstance((state or {}).get("stages"), dict) else {}
    cur_stage = (state or {}).get("current_stage", 0)
    entered_s6 = (
        (isinstance(cur_stage, int) and not isinstance(cur_stage, bool) and cur_stage >= 6)
        or stages_map.get("stage_06") in ("in_progress", "done")
        or (root / "main.tex").is_file()
        or (root / "main.pdf").is_file()
    )
    if drafts_dir.is_dir() and entered_s6:
        checklist_p = drafts_dir / "pre_submit_red_team_checklist.md"
        if not checklist_p.is_file() or len(checklist_p.read_text(encoding="utf-8", errors="ignore").strip()) < 40:
            warnings.append(
                "PRE_SUBMIT_CHECKLIST_MISSING: Stage 6 entered with drafts/ present, but "
                "drafts/pre_submit_red_team_checklist.md is missing or incomplete."
            )
    _run_stage06_integrity_checks(root, errors, warnings)


def verify_stage_artifacts(
    project_dir: str | pathlib.Path,
    up_to: int = 1,
) -> Tuple[List[str], List[str]]:
    """Verify all mandatory deliverables and JSON contracts from Stage 1 up to `up_to`."""
    if not isinstance(up_to, int) or isinstance(up_to, bool) or up_to < 1 or up_to > 6:
        raise ValueError("up_to must be an integer between 1 and 6.")

    root = pathlib.Path(project_dir).resolve()
    errors: List[str] = []
    warnings: List[str] = []

    if not root.is_dir():
        return [f"PROJECT_DIR_MISSING: Project directory '{root}' does not exist."], warnings

    state = _verify_pipeline_state(root, errors)

    if up_to >= 1:
        _verify_stage_01(root, errors, warnings)
    if up_to >= 2:
        _verify_stage_02(root, errors, warnings)
    if up_to >= 3:
        _verify_stage_03(root, errors, warnings)
    if up_to >= 4:
        _verify_stage_04(root, errors, warnings)
    if up_to >= 5:
        _verify_stage_05(root, state, errors, warnings)
    if up_to >= 6:
        _verify_stage_06(root, state, errors, warnings)

    if state and isinstance(state.get("stages"), dict):
        for s_idx in range(1, up_to + 1):
            s_key = f"stage_{s_idx:02d}"
            if state["stages"].get(s_key) != "done" and not errors:
                warnings.append(
                    f"STATE_NOT_MARKED_DONE: artifacts pass for {s_key}, "
                    f"but pipeline_state.json still lists '{state['stages'].get(s_key)}'."
                )

    return errors, warnings


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Initialize and verify a six-stage CUMCM modeling & paper workspace."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Initialize workspace directories and JSON skeletons.")
    p_init.add_argument("project_dir", help="Target project root directory.")
    p_init.add_argument(
        "--problem-type",
        required=True,
        choices=VALID_PROBLEM_TYPES,
        help="CUMCM problem type (A, B, C, D, or E).",
    )
    p_init.add_argument(
        "--figure-mode",
        required=True,
        choices=VALID_FIGURE_MODES,
        help="Figure workflow mode ('auto' for headless or 'human' for interactive review).",
    )
    p_init.add_argument(
        "--template-mode",
        default="cumcm",
        choices=VALID_TEMPLATE_MODES,
        help="Output template mode (default: cumcm).",
    )
    p_init.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing JSON skeleton files if already present.",
    )

    p_verify = sub.add_parser("verify", help="Verify stage deliverables and JSON contracts.")
    p_verify.add_argument("project_dir", help="Target project root directory.")
    p_verify.add_argument(
        "--up-to",
        type=int,
        required=True,
        choices=range(1, 7),
        help="Verify all stages cumulatively from Stage 1 up to this stage (1..6).",
    )

    p_vi = sub.add_parser(
        "verify-integrity",
        help="Run end-to-end modeling code, table, prose, uncertainty, and manifest integrity probes.",
    )
    p_vi.add_argument("project_dir", help="Target project root directory.")
    p_vi.add_argument("--tex", default="", help="Optional explicit path to main .tex file.")
    p_vi.add_argument(
        "--require-manifest",
        action="store_true",
        help="Treat missing 04_code/integrity_manifest.json as a hard ERROR.",
    )
    p_vi.add_argument(
        "--probes",
        default="",
        help="Optional comma-separated subset of probes: callgraph,ablation,uncertainty,counts,manifest.",
    )
    p_vi.add_argument("--json", action="store_true", help="Output machine-readable JSON report.")

    p_mark = sub.add_parser("mark-stage", help="Update stage status in pipeline_state.json.")
    p_mark.add_argument("project_dir", help="Target project root directory.")
    p_mark.add_argument("--stage", type=int, required=True, choices=range(1, 7))
    p_mark.add_argument("--status", required=True, choices=VALID_STAGE_STATUSES)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "init":
        summary = init_project(
            project_dir=args.project_dir,
            problem_type=args.problem_type,
            figure_mode=args.figure_mode,
            template_mode=args.template_mode,
            force=args.force,
        )
        print(f"Initialized CUMCM workspace: {summary['project_dir']}")
        print(
            f"Config: problem_type={summary['problem_type']} | "
            f"figure_mode={summary['figure_mode']} | "
            f"template_mode={summary['template_mode']}"
        )
        print(f"Created dirs ({len(summary['created_dirs'])}): {', '.join(summary['created_dirs']) or 'none'}")
        print(f"Written JSON ({len(summary['written_files'])}): {', '.join(summary['written_files']) or 'none'}")
        if summary["skipped_files"]:
            print(f"Skipped existing JSON: {', '.join(summary['skipped_files'])}")
        return 0

    if args.command == "verify":
        errors, warnings = verify_stage_artifacts(args.project_dir, up_to=args.up_to)
        print(f"CUMCM Pipeline Verify (stages 1..{args.up_to}): {pathlib.Path(args.project_dir).resolve()}")
        print(f"Errors: {len(errors)} | Warnings: {len(warnings)}")
        for err in errors:
            print(f"  [ERROR] {err}")
        for warn in warnings:
            print(f"  [WARN]  {warn}")
        return 1 if errors else 0

    if args.command == "verify-integrity":
        vmi = _load_integrity_verifier()
        if vmi is None:
            print("ERROR: scripts/verify_modeling_integrity.py not found.", file=sys.stderr)
            return 2
        probe_list = [p.strip() for p in args.probes.split(",") if p.strip()] if args.probes else None
        res = vmi.verify_modeling_integrity(
            project_dir=args.project_dir,
            tex_path=args.tex or None,
            require_manifest=args.require_manifest,
            probes=probe_list,
        )
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            errs = res["errors"]
            warns = res["warnings"]
            print(f"CUMCM Modeling Integrity Verify: {pathlib.Path(args.project_dir).resolve()}")
            print(f"Errors: {len(errs)} | Warnings: {len(warns)}")
            for err in errs:
                print(f"  [ERROR] {err}")
            for warn in warns:
                print(f"  [WARN]  {warn}")
        return 1 if res["errors"] else 0

    if args.command == "mark-stage":
        state = update_stage_status(args.project_dir, stage_num=args.stage, status=args.status)
        print(
            f"Updated stage_{args.stage:02d}={args.status} "
            f"(current_stage={state['current_stage']})"
        )
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
