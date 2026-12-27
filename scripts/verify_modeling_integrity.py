#!/usr/bin/env python3
"""End-to-End Modeling, Ledger, Table, Prose & Uncertainty Integrity Verifier.

Pure Python 3.9+ standard library implementation (zero third-party dependencies).
Designed to catch structural discrepancies between Stage 4 solver code, exported
LaTeX tables, main paper prose, and error-propagation claims both immediately at
Stage 4 (before figure generation) and during Stage 6 final auditing.

Eight Core Integrity Probes:
  1. AST Algorithm Call-Graph & Hardcoded Coordinate-Window Detection
     (HARDCODED_WINDOW_SUSPECT / SOLVER_CALLGRAPH_ORPHAN)
  2. Multi-Mechanism Ablation Coupled-Gate Detection
     (ABLATION_COUPLED_GATE_SUSPECT)
  3. Cross-Stage Coupled Uncertainty Copy & Lower-Bound Violation Detection
     (COPIED_UNCERTAINTY_SUSPECT)
  4. Cross-Table & Table-Text Dynamic Classification Count Reconciliation
     (TABLE_TEXT_COUNT_MISMATCH)
  5. Stage-4 Integrity Manifest Contract Verification & Recorder API/CLI
     (04_code/integrity_manifest.json -> INTEGRITY_MANIFEST_FAILED /
      INTEGRITY_MANIFEST_INVALID / INTEGRITY_MANIFEST_MISSING)
  6. Unledgered Entity Total-Count Assertions (UNLEDGERED_ENTITY_COUNT)
  7. Stale Solver-to-Result Timestamp Check (STALE_RESULT_TIMESTAMPS)
  8. Hardcoded Zero-Violation & Zero Dual-Bound CSV Guards
     (HARDCODED_ZERO_VIOLATION / ZERO_DUAL_BOUND_CSV)

CLI Usage:
    python scripts/verify_modeling_integrity.py verify <project_dir>
        [--tex <main.tex>] [--require-manifest] [--json]

    python scripts/verify_modeling_integrity.py record <project_dir>
        --check <nominal_parity|ablation_decoupled|uncertainty_propagation|
                 analytical_formula_fd|dynamic_counts|custom>
        (--passed | --failed) [--source-script <rel>] [--details '<json>'] [--notes <str>]
"""

from __future__ import annotations

import argparse
import ast
from collections import Counter
import csv
import datetime
import json
import math
import pathlib
import re
import sys
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple, Union

MANIFEST_SCHEMA_VERSION = "1.0"

CANONICAL_INTEGRITY_CHECKS = (
    "nominal_parity",
    "ablation_decoupled",
    "uncertainty_propagation",
    "analytical_formula_fd",
    "dynamic_counts",
)

SKIP_CODE_DIRS = {
    "drafts",
    "__pycache__",
    ".git",
    ".venv",
    "venv",
    "cache",
    "results",
    "outputs",
    "tables",
}

SKIP_CODE_PREFIXES = (
    "plot_",
    "table_",
    "draw_",
    "make_fig",
    "export_table",
    "audit_",
    "verify_red_team",
)

IO_FUNC_PREFIXES = (
    "load_",
    "read_",
    "save_",
    "write_",
    "export_",
    "dump_",
    "fmt_",
    "format_",
    "print_",
    "plot_",
    "draw_",
    "make_table",
    "build_table",
    "write_verified",
)

BACKUP_BASELINE_FUNC_RE = re.compile(
    r"(?:_ols$|_ransac(?:_tls)?$|_kasa$|_pratt$|_baseline$|_backup$|_naive$|_alt$|_ablation$|_b[1-9]$|_compare$)",
    re.I,
)
CORE_ALGO_FUNC_RE = re.compile(
    r"(?:segment|detect|extract|classify|cluster|decomp|savgol|curv|arc_length|"
    r"geometry|featur|partition|split|locate|track|identify|solve|model|simul|"
    r"propagat|integrat|infer|reconstruct|pipeline|kernel|filter|smooth|resample|param|optimi)",
    re.I,
)

UTILITY_MOD_STEMS = {
    "data_loader",
    "loader",
    "io_utils",
    "utils",
    "report_utils",
    "config",
    "constants",
    "table_export",
    "table_exporter",
    "__init__",
}

SOLVER_SCRIPT_RE = re.compile(
    r"^(?:solve|subproblem|problem|task|q\d+|s\d+|part\d+|run_)",
    re.I,
)

# Canonical non-magic angle/quadrant values and trivial [0, 1] bounds
CANONICAL_ANGLES = {-360.0, -270.0, -180.0, -90.0, 0.0, 90.0, 180.0, 270.0, 360.0}
INDEX_OR_CALENDAR_NAMES = {
    "i", "j", "k", "m", "n", "idx", "index", "cnt", "count",
    "step", "iter", "iteration", "epoch", "year", "month", "day",
    "hour", "minute", "second", "sec", "week", "weekday",
    "len", "length", "size", "dim", "rank", "degree", "order",
    "level", "grade", "stage", "row", "col", "group", "gid",
}

# Probe 2: penalty/tolerance hyperparameters & robust prefilter/screening stage cues
PENALTY_PARAM_RE = re.compile(
    r"(?:^|_)(?:"
    r"huber(?:_?k)?|k_?h(?:uber)?|delta|tol(?:erance)?|eps(?:ilon)?|"
    r"lam(?:bda)?|alpha|beta|gamma|weight|w_[a-z0-9]+|"
    r"pen(?:alty)?|reg(?:_[a-z0-9]+)?|tau|rho|mu|sigma|thresh(?:old)?"
    r")(?:$|\d)",
    re.I,
)
ROBUST_STAGE_KW_RE = re.compile(
    r"(?:ransac|outlier|inlier|trim|prefilter|filter|screen|clip|mad|winsor|prune|reject|denoise|consensus)",
    re.I,
)
STRONG_STAGE_KW_RE = re.compile(
    r"(?:ransac|outlier|inlier|trim|prefilter|filter|screen|winsor|prune|reject|denoise|consensus)",
    re.I,
)

# Probe 3: paired uncertainty columns & inline +/- cells
UNC_HDR_RE = re.compile(
    r"(?:u_\{?[cA-Za-z0-9]+\}?|\bu_c\b|\\sigma|不确定度|标准误|标准差|\bSE\b|\bSD\b|\bStd\b)",
    re.I,
)
UNC_HDR_EXCLUDE_RE = re.compile(
    r"(?:RMSE|MAE|MAPE|MRE|MSE|残差|相对误差|绝对误差|最大误差)",
    re.I,
)
PM_CELL_RE = re.compile(
    r"([+-−]?\d+(?:,\d{3})*(?:\.\d+)?)\s*(?:±|\\pm)\s*(\d+(?:,\d{3})*(?:\.\d+)?)"
)
FUSION_REDUCTION_RE = re.compile(
    r"(?:加权|融合|逆方差|逆残差|贝叶斯|卡尔曼|滤波|合并估计|pool)"
)
DERIVED_NORM_QUAL_RE = re.compile(r"(?:欧氏|斜边|空间|合成|合矢量|总)")
COMP_QUAL_RE = re.compile(r"(?:水平|垂直|竖直|横向|纵向|径向|轴向|分量)")

# Probe 4: Chinese discrete status lexicon (longest-match ordered!)
STATUS_ROOTS: Tuple[str, ...] = (
    "严重风化",
    "未风化",
    "无风化",
    "未达标",
    "不达标",
    "不可行",
    "不合格",
    "未截断",
    "缺失",
    "完整",
    "完好",
    "达标",
    "异常",
    "正常",
    "可行",
    "违约",
    "履约",
    "越界",
    "合规",
    "违规",
    "风化",
    "合格",
    "失败",
    "成功",
    "失效",
    "无效",
    "有效",
    "截断",
    "剔除",
    "保留",
    "淘汰",
    "入选",
)

POSITIVE_NEG_LOOKBEHIND = {
    "达标": r"(?<![未不])",
    "可行": r"(?<!不)",
    "合格": r"(?<!不)",
    "风化": r"(?<![无未重])",
    "截断": r"(?<!未)",
    "有效": r"(?<!无)",
}

SUMMARY_ROW_PREFIX_RE = re.compile(
    r"^(?:合计|总计|小计|平均|均值|汇总|极差|标准差|中位数|全体|总体|总和)"
)
EXCERPT_CAPTION_RE = re.compile(r"(?:部分|示例|节选|典型|代表|抽样|前\s*\d+)")
SUBSET_PREFIX_RE = re.compile(
    r"(?:其中|至少|不少于|不超过|不低于|超过|大于|小于|高于|低于|多于|少于|"
    r"约|近|大约|前|后|另|另有|尚有|剩余|随机|抽取|选取|抽样|最差|最好|"
    r"每|各|连续|分别|至多|最多|高达|低至|仅第|第)\s*$"
)
SUBJECT_TAG_RE = re.compile(
    r"(?:附件\s*\d+|工件\s*\d+|样本集\s*[A-Za-z0-9]+|数据集\s*[A-Za-z0-9]+|"
    r"问题\s*[一二三四五1-5]|子问\s*\d+|阶段\s*[一二三四五1-5]|场景\s*[A-Za-z0-9]+|"
    r"批次\s*\d+|工况\s*[A-Za-z0-9]+)"
)
COUNT_UNIT_RE = r"(?:次|个|组|条|张|表|项|类|份|件|台|家|批|处|例|天|日|行|块|段|颗|支|站)"

# Probe 6: Unledgered total entity count assertions in main prose
ENTITY_COUNT_PATTERNS: Tuple[re.Pattern[str], ...] = (
    re.compile(
        r"全部\s*(\d+(?:,\d{3})*)\s*(?:种|类|台|座|层|个|条|家|名|件|组|批|项|点|站|套|处|例)([^，。；\n]{0,12})"
    ),
    re.compile(
        r"全库[^，。；\n\d]{0,10}(\d+(?:,\d{3})*)\s*(?:种|类|个|条|件|槽|层|台)([^，。；\n]{0,8})"
    ),
    re.compile(
        r"共计\s*(\d+(?:,\d{3})*)\s*(?:种|类|层|台|座|家|名|件|条|套|组|项)([^，。；\n]{0,10})"
    ),
)
ENTITY_FILTER_PREFIX_RE = re.compile(r"(?:以上|以下|以内|以外|高于|低于|大于|小于|超过|不足|之中|之内)\s*$")
ENTITY_REF_PREFIX_RE = re.compile(r"(?:第|图|表|式|公式|节|章|附录|附件|问题)\s*$")
ENTITY_POST_NUM_EXCLUDE_RE = re.compile(r"^(?:\.\d|\\%|%|倍|年|月|日|小时|分钟|秒|mm|cm|km|kg|m/s|kW|MW|hPa)", re.I)
CSV_ID_COL_RE = re.compile(r"^(?:id|idx|index|no|row|num|seq|k|i|j|layer|编号|序号|层号|行号)$", re.I)
APPENDIX_TABLE_FILE_RE = re.compile(r"(?:app_|appendix|cab\d+|layout|detail|pred_part)", re.I)

# Probe 8: Hardcoded zero violation counters & escaped zero dual lower bounds in CSVs
VIOLATION_KEY_RE = re.compile(
    r"(?:^|_)(?:"
    r"(?:bound|constraint|feasib\w*|conserv\w*|cap\w*|box|limit|domain|range|sla|soc|thermal|power|flow)_?violations?(?:_count|_num|_cnt)?|"
    r"violations?(?:_count|_num|_cnt)?|"
    r"(?:n|num)_violations?|"
    r"infeasible(?:_count|_num|_cnt|_cases|_trials|_steps)?|"
    r"(?:n|num)_infeasible|"
    r"out_of_bounds?(?:_count|_num|_cnt)?|"
    r"bound_breach(?:es)?(?:_count)?"
    r")$",
    re.I,
)
MC_OR_VALIDATION_CUE_RE = re.compile(
    r"(?:^|_)(?:rng|random|default_rng|n_trials|n_sim|n_mc|monte_carlo|bootstrap|"
    r"validate|validation|verify|integrity_manifest|record_integrity_check|simulate|check_feasib)(?:$|_)",
    re.I,
)
DUAL_BOUND_COL_RE = re.compile(
    r"(?:dual_bound|dual_lb|lower_bound|lb_l1|mip_bound|best_bound|relax_lb|lp_lb)",
    re.I,
)
EXPLICIT_DUAL_BOUND_COL_RE = re.compile(
    r"(?:dual_bound|dual_lb|lb_l1|mip_bound|best_bound|relax_lb|lp_lb)",
    re.I,
)
NON_DUAL_LOWER_BOUND_RE = re.compile(
    r"(?:^|_)(?:ci|conf|confidence|p0?5|q0?5|quantile|param|var|box|x|y|z|temp|price|cost|speed|demand|flow)_lower_bound",
    re.I,
)
PRIMAL_OBJ_COL_RE = re.compile(
    r"(?:^|_)(?:obj|objective|primal|opt_val|best_val|best_obj|incumbent|upper_bound|ub|"
    r"l1_dev|l2_dev|dev|cost|loss|profit|revenue|z_opt|f_opt|sol_val|gap_ub)(?:$|_)",
    re.I,
)
DUAL_GENERIC_TOKENS = {"dual", "bound", "lb", "lower", "mip", "best", "relax", "lp"}


def _utc_now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def _iter_modeling_py_files(project_dir: pathlib.Path) -> List[pathlib.Path]:
    code_dir = project_dir / "04_code"
    if not code_dir.is_dir():
        return []
    files: List[pathlib.Path] = []
    for p in sorted(code_dir.rglob("*.py")):
        if not p.is_file():
            continue
        rel_parts = p.relative_to(code_dir).parts
        if any(part in SKIP_CODE_DIRS for part in rel_parts[:-1]):
            continue
        stem_low = p.stem.lower()
        if any(stem_low.startswith(pref) for pref in SKIP_CODE_PREFIXES):
            continue
        files.append(p)
    return files


def _ast_const_number(node: ast.AST) -> Optional[float]:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        val = float(node.value)
        return val if math.isfinite(val) else None
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        inner = _ast_const_number(node.operand)
        if inner is None:
            return None
        return -inner if isinstance(node.op, ast.USub) else inner
    return None


def _ast_expr_sig(node: ast.AST) -> str:
    try:
        return ast.unparse(node).strip()
    except Exception:
        return ""


def _is_edge_extrema_expr(node: ast.AST) -> Optional[str]:
    """Detect dynamic array edge expressions like x.min(), x.max(), np.min(x), np.max(x)."""
    if isinstance(node, ast.Call):
        fn = node.func
        if isinstance(fn, ast.Attribute) and fn.attr in ("min", "max", "nanmin", "nanmax"):
            return f"__EDGE_{fn.attr.upper()}__"
        if isinstance(fn, ast.Name) and fn.id in ("min", "max"):
            return f"__EDGE_{fn.id.upper()}__"
    return None


def _extract_affine_bound(node: ast.AST) -> Optional[Tuple[str, float]]:
    """Extract (anchor_key, numeric_offset) for a literal or anchor +/- literal expression.

    Returns None for purely dynamic or scaled expressions (e.g. `0.12 * s_total`, `g_wall`).
    """
    lit = _ast_const_number(node)
    if lit is not None:
        return ("__LITERAL__", lit)
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub)):
        r_num = _ast_const_number(node.right)
        if r_num is not None:
            if isinstance(node.left, ast.BinOp) and isinstance(node.left.op, (ast.Mult, ast.Div)):
                return None
            edge_tag = _is_edge_extrema_expr(node.left)
            anchor = edge_tag if edge_tag else _ast_expr_sig(node.left)
            if anchor:
                signed = r_num if isinstance(node.op, ast.Add) else -r_num
                return (anchor, signed)
        l_num = _ast_const_number(node.left)
        if l_num is not None and isinstance(node.op, ast.Add):
            if isinstance(node.right, ast.BinOp) and isinstance(node.right.op, (ast.Mult, ast.Div)):
                return None
            edge_tag = _is_edge_extrema_expr(node.right)
            anchor = edge_tag if edge_tag else _ast_expr_sig(node.right)
            if anchor:
                return (anchor, l_num)
    return None


def _target_leaf_name(sig: str) -> str:
    m = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", sig)
    return m[-1].lower() if m else ""


def _is_excluded_interval(target_sig: str, anchor: str, lo: float, hi: float) -> bool:
    if hi <= lo or abs(hi - lo) <= 1e-9:
        return True
    if anchor == "__LITERAL__":
        # Exclude [0, 1] probability / normalized fraction ranges
        if lo in (0.0, -1.0) and hi == 1.0:
            return True
        if 0.0 <= lo and hi <= 1.0 and (lo == 0.0 or hi == 1.0):
            return True
        # Exclude canonical angles (0/90/180/270/360 and negatives)
        if lo in CANONICAL_ANGLES and hi in CANONICAL_ANGLES:
            return True
        # Exclude symmetric tiny zero-centered numerical tolerance bands
        if abs(lo + hi) < 1e-9 and hi <= 1e-2:
            return True
        # Exclude loop indices, counts, and calendar ranges with integer bounds
        leaf = _target_leaf_name(target_sig)
        if leaf in INDEX_OR_CALENDAR_NAMES and lo == int(lo) and hi == int(hi):
            return True
        if target_sig.startswith("len(") and lo == int(lo) and hi == int(hi):
            return True
    else:
        # Exclude dynamic array edge trimming (min() + eps .. max() - eps handled by anchor mismatch)
        if anchor.startswith("__EDGE_"):
            return True
    return False


def _flatten_conjuncts(expr: ast.AST) -> List[ast.AST]:
    if isinstance(expr, ast.BoolOp) and isinstance(expr.op, ast.And):
        out: List[ast.AST] = []
        for v in expr.values:
            out.extend(_flatten_conjuncts(v))
        return out
    if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.BitAnd):
        return _flatten_conjuncts(expr.left) + _flatten_conjuncts(expr.right)
    return [expr]


def _extract_windows_from_expr(expr: ast.AST) -> List[Tuple[str, str, float, float]]:
    """Extract qualifying hardcoded numeric interval windows from a boolean/mask expression."""
    found: List[Tuple[str, str, float, float]] = []
    seen_targets: Set[Tuple[str, str, float, float]] = set()

    # 1. Direct chained comparisons: a <= x <= b or b >= x >= a
    for node in ast.walk(expr):
        if isinstance(node, ast.Compare) and len(node.ops) == 2 and len(node.comparators) == 2:
            op1, op2 = node.ops
            left, mid, right = node.left, node.comparators[0], node.comparators[1]
            if isinstance(op1, (ast.Lt, ast.LtE)) and isinstance(op2, (ast.Lt, ast.LtE)):
                b_lo = _extract_affine_bound(left)
                b_hi = _extract_affine_bound(right)
            elif isinstance(op1, (ast.Gt, ast.GtE)) and isinstance(op2, (ast.Gt, ast.GtE)):
                b_lo = _extract_affine_bound(right)
                b_hi = _extract_affine_bound(left)
            else:
                continue
            if b_lo and b_hi and b_lo[0] == b_hi[0]:
                tsig = _ast_expr_sig(mid)
                if tsig and not _is_excluded_interval(tsig, b_lo[0], b_lo[1], b_hi[1]):
                    key = (tsig, b_lo[0], b_lo[1], b_hi[1])
                    if key not in seen_targets:
                        seen_targets.add(key)
                        found.append(key)

    # 2. Conjunctive masks: (x > lo) & (x < hi) or (x >= lo) and (x <= hi)
    conjunct_roots: List[ast.AST] = []
    for node in ast.walk(expr):
        if (isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitAnd)) or (
            isinstance(node, ast.BoolOp) and isinstance(node.op, ast.And)
        ):
            conjunct_roots.append(node)

    # Process maximal conjunction roots cleanly (still deduplicated by seen_targets)
    for root in conjunct_roots:
        atoms = _flatten_conjuncts(root)
        bounds_by_target: Dict[str, Dict[str, List[Tuple[str, float]]]] = {}
        for atom in atoms:
            if not isinstance(atom, ast.Compare) or len(atom.ops) != 1 or len(atom.comparators) != 1:
                continue
            op = atom.ops[0]
            lhs, rhs = atom.left, atom.comparators[0]
            b_rhs = _extract_affine_bound(rhs)
            b_lhs = _extract_affine_bound(lhs)
            if b_rhs is not None and b_lhs is None:
                tsig = _ast_expr_sig(lhs)
                if not tsig:
                    continue
                if isinstance(op, (ast.Gt, ast.GtE)):
                    bounds_by_target.setdefault(tsig, {}).setdefault("lo", []).append(b_rhs)
                elif isinstance(op, (ast.Lt, ast.LtE)):
                    bounds_by_target.setdefault(tsig, {}).setdefault("hi", []).append(b_rhs)
            elif b_lhs is not None and b_rhs is None:
                tsig = _ast_expr_sig(rhs)
                if not tsig:
                    continue
                if isinstance(op, (ast.Lt, ast.LtE)):
                    bounds_by_target.setdefault(tsig, {}).setdefault("lo", []).append(b_lhs)
                elif isinstance(op, (ast.Gt, ast.GtE)):
                    bounds_by_target.setdefault(tsig, {}).setdefault("hi", []).append(b_lhs)

        for tsig, dirs in bounds_by_target.items():
            for a_lo, v_lo in dirs.get("lo", []):
                for a_hi, v_hi in dirs.get("hi", []):
                    if a_lo == a_hi and not _is_excluded_interval(tsig, a_lo, v_lo, v_hi):
                        key = (tsig, a_lo, v_lo, v_hi)
                        if key not in seen_targets:
                            seen_targets.add(key)
                            found.append(key)

    return found


def _is_validation_guard_if(stmt: ast.If) -> bool:
    """True when `if ...:` only raises an exception or returns early as an argument guard."""
    if stmt.orelse:
        return False
    if len(stmt.body) == 1 and isinstance(stmt.body[0], ast.Raise):
        return True
    return False


def _collect_file_hardcoded_windows(tree: ast.AST) -> List[Dict[str, Any]]:
    """Collect independent hardcoded numeric interval windows (deduplicated per statement line)."""
    windows_by_line: Dict[int, Dict[str, Any]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assert):
            continue
        expr_to_scan: Optional[ast.AST] = None
        if isinstance(node, ast.If):
            if _is_validation_guard_if(node):
                continue
            expr_to_scan = node.test
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            expr_to_scan = node.value
        elif isinstance(node, ast.Subscript):
            expr_to_scan = node.slice
        elif isinstance(node, ast.Return):
            expr_to_scan = node.value
        if expr_to_scan is None:
            continue
        hits = _extract_windows_from_expr(expr_to_scan)
        if hits:
            ln = getattr(node, "lineno", 0)
            if ln not in windows_by_line:
                tsig, anc, lo, hi = hits[0]
                anc_txt = "" if anc == "__LITERAL__" else f"{anc}"
                windows_by_line[ln] = {
                    "line": ln,
                    "target": tsig,
                    "anchor": anc_txt,
                    "lo": lo,
                    "hi": hi,
                }
    return sorted(windows_by_line.values(), key=lambda x: x["line"])


def _parse_code_modules(project_dir: pathlib.Path) -> Tuple[Dict[str, Dict[str, Any]], List[str]]:
    py_files = _iter_modeling_py_files(project_dir)
    modules: Dict[str, Dict[str, Any]] = {}
    parse_warnings: List[str] = []

    for pf in py_files:
        rel = str(pf.relative_to(project_dir)).replace("\\", "/")
        try:
            src = pf.read_text(encoding="utf-8", errors="ignore")
            tree = ast.parse(src, filename=str(pf))
        except SyntaxError as exc:
            parse_warnings.append(f"CODE_AST_PARSE_ERROR: Failed to parse {rel}:{exc.lineno} ({exc.msg}).")
            continue
        stem = pf.stem
        key = stem if stem not in modules else rel
        modules[key] = {
            "key": key,
            "stem": stem,
            "rel": rel,
            "path": pf,
            "dir": pf.parent,
            "tree": tree,
            "src": src,
        }
    return modules, parse_warnings


def probe_ast_callgraph_and_windows(
    project_dir: pathlib.Path,
    modules: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Tuple[List[str], List[str], Dict[str, Any]]:
    """Probe 1: AST module call graph & hardcoded coordinate-window bypass detection."""
    errors: List[str] = []
    warnings: List[str] = []
    if modules is None:
        modules, pwarns = _parse_code_modules(project_dir)
        warnings.extend(pwarns)

    stats: Dict[str, Any] = {
        "scanned_py_files": len(modules),
        "hardcoded_window_counts": {},
        "callgraph_edges": 0,
    }
    if not modules:
        return errors, warnings, stats

    stem_to_keys: Dict[str, List[str]] = {}
    for k, info in modules.items():
        stem_to_keys.setdefault(info["stem"], []).append(k)

    def _resolve_local_mod(mod_name: str, cur_dir: pathlib.Path) -> Optional[str]:
        if not mod_name:
            return None
        tail = mod_name.split(".")[-1]
        cands = stem_to_keys.get(tail, [])
        if not cands:
            return None
        for c in cands:
            if modules[c]["dir"] == cur_dir:
                return c
        return cands[0]

    defined_core_funcs: Dict[str, Set[str]] = {}
    all_defined_funcs: Dict[str, Set[str]] = {}
    imported_funcs: Dict[str, Set[Tuple[str, str]]] = {}
    called_funcs: Dict[str, Set[Tuple[str, str]]] = {}
    imported_mods: Dict[str, Set[str]] = {}
    windows_by_mod: Dict[str, List[Dict[str, Any]]] = {}

    for k, info in modules.items():
        tree = info["tree"]
        cur_dir = info["dir"]
        pubs: Set[str] = set()
        core_pubs: Set[str] = set()
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                fname = node.name
                if not fname.startswith("_"):
                    pubs.add(fname)
                    if not any(fname.lower().startswith(pref) for pref in IO_FUNC_PREFIXES):
                        core_pubs.add(fname)
        all_defined_funcs[k] = pubs
        defined_core_funcs[k] = core_pubs

        alias_to_fn: Dict[str, Tuple[str, str]] = {}
        alias_to_mod: Dict[str, str] = {}
        imp_f: Set[Tuple[str, str]] = set()
        imp_m: Set[str] = set()

        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                target = _resolve_local_mod(node.module or "", cur_dir)
                if target and target != k:
                    imp_m.add(target)
                    for al in node.names:
                        if al.name == "*":
                            for fn in all_defined_funcs.get(target, set()):
                                alias_to_fn[fn] = (target, fn)
                                imp_f.add((target, fn))
                        else:
                            local_alias = al.asname or al.name
                            alias_to_fn[local_alias] = (target, al.name)
                            imp_f.add((target, al.name))
            elif isinstance(node, ast.Import):
                for al in node.names:
                    target = _resolve_local_mod(al.name, cur_dir)
                    if target and target != k:
                        imp_m.add(target)
                        local_alias = al.asname or al.name.split(".")[-1]
                        alias_to_mod[local_alias] = target

        called: Set[Tuple[str, str]] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                fn_node = node.func
                if isinstance(fn_node, ast.Name) and fn_node.id in alias_to_fn:
                    called.add(alias_to_fn[fn_node.id])
                elif (
                    isinstance(fn_node, ast.Attribute)
                    and isinstance(fn_node.value, ast.Name)
                    and fn_node.value.id in alias_to_mod
                ):
                    called.add((alias_to_mod[fn_node.value.id], fn_node.attr))

        imported_funcs[k] = imp_f
        called_funcs[k] = called
        imported_mods[k] = imp_m
        stats["callgraph_edges"] += len(called)

        win_list = _collect_file_hardcoded_windows(tree)
        windows_by_mod[k] = win_list
        if win_list:
            stats["hardcoded_window_counts"][info["rel"]] = len(win_list)

    # Identify shared core modeling modules (non-utility, non-subproblem-solver modules called by >= 1 other script)
    core_callers_by_mod: Dict[str, Dict[str, Set[str]]] = {}  # core_mod -> {caller_mod -> set(core_fn)}
    for caller_k, calls in called_funcs.items():
        for target_k, fn in calls:
            t_stem = modules[target_k]["stem"]
            if t_stem.lower() in UTILITY_MOD_STEMS or SOLVER_SCRIPT_RE.search(t_stem):
                continue
            if fn in defined_core_funcs.get(target_k, set()):
                core_callers_by_mod.setdefault(target_k, {}).setdefault(caller_k, set()).add(fn)

    # Evaluate each module for HARDCODED_WINDOW_SUSPECT and SOLVER_CALLGRAPH_ORPHAN
    for k, info in modules.items():
        wins = windows_by_mod.get(k, [])
        cur_dir = info["dir"]
        is_solver_name = bool(SOLVER_SCRIPT_RE.search(info["stem"]))
        is_utility = info["stem"].lower() in UTILITY_MOD_STEMS

        # Find core module functions called by sibling scripts in the same directory that `k` never imports/calls
        omitted_by_core: Dict[str, List[str]] = {}
        my_used = imported_funcs.get(k, set()) | called_funcs.get(k, set())
        for core_k, caller_map in core_callers_by_mod.items():
            if core_k == k:
                continue
            if modules[core_k]["dir"] != cur_dir:
                continue
            peer_callers = [ck for ck in caller_map if ck != k and modules[ck]["dir"] == cur_dir]
            if not peer_callers:
                continue
            # Require either: `k` already imports from `core_k` (shared domain) OR `k` is a sibling solver script
            k_shares_core_mod = core_k in imported_mods.get(k, set())
            has_solver_peer = any(
                bool(SOLVER_SCRIPT_RE.search(modules[ck]["stem"])) or (len(called_funcs.get(ck, set())) >= 1)
                for ck in peer_callers
            )
            if not (k_shares_core_mod or (is_solver_name and has_solver_peer)):
                continue
            peer_fns: Set[str] = set()
            for ck in peer_callers:
                peer_fns |= caller_map[ck]
            # Exclude secondary backup/baseline comparison functions; focus on core algorithm/segmentation/solver functions
            missing_core_fns = sorted(
                fn
                for fn in peer_fns
                if (core_k, fn) not in my_used
                and not BACKUP_BASELINE_FUNC_RE.search(fn)
                and (not k_shares_core_mod or CORE_ALGO_FUNC_RE.search(fn))
            )
            if missing_core_fns:
                omitted_by_core[modules[core_k]["stem"]] = missing_core_fns

        if len(wins) >= 4 and omitted_by_core:
            sample_w = [
                f"L{w['line']}:{w['target']} in [{w['anchor']}{'+' if w['anchor'] and w['lo'] >= 0 else ''}{w['lo']},"
                f"{w['anchor']}{'+' if w['anchor'] and w['hi'] >= 0 else ''}{w['hi']}]"
                for w in wins[:4]
            ]
            omitted_desc = [
                f"{cmod}.{{{', '.join(fns[:4])}}}" for cmod, fns in sorted(omitted_by_core.items())
            ]
            errors.append(
                f"HARDCODED_WINDOW_SUSPECT: {info['rel']} contains {len(wins)} hardcoded numeric interval "
                f"slice mask(s) ({'; '.join(sample_w)}) while never importing/calling shared core "
                f"module function(s) used by sibling solver(s): {', '.join(omitted_desc)}."
            )

        # SOLVER_CALLGRAPH_ORPHAN: sibling solver script completely detached from ALL shared core modules
        if is_solver_name and not is_utility:
            local_cores_in_dir = [
                ck
                for ck, cmap in core_callers_by_mod.items()
                if ck != k
                and modules[ck]["dir"] == cur_dir
                and any(
                    pk != k
                    and modules[pk]["dir"] == cur_dir
                    and bool(SOLVER_SCRIPT_RE.search(modules[pk]["stem"]))
                    for pk in cmap
                )
            ]
            if local_cores_in_dir:
                direct_or_trans = set(imported_mods.get(k, set()))
                for mid in list(direct_or_trans):
                    direct_or_trans |= imported_mods.get(mid, set())
                if not any(ck in direct_or_trans for ck in local_cores_in_dir):
                    core_names = [modules[ck]["stem"] for ck in sorted(local_cores_in_dir)]
                    warnings.append(
                        f"SOLVER_CALLGRAPH_ORPHAN: Sibling solver {info['rel']} imports zero functions from "
                        f"shared core module(s) {core_names} used by peer solver script(s) "
                        f"(verify algorithm consistency across sub-problems)."
                    )

    return errors, warnings, stats


def _collect_names_and_calls(node: ast.AST) -> Tuple[Set[str], Set[str]]:
    """Collect (all_identifiers, called_func_names) inside an AST subtree."""
    names: Set[str] = set()
    calls: Set[str] = set()
    for sub in ast.walk(node):
        if isinstance(sub, ast.Name):
            names.add(sub.id)
        elif isinstance(sub, ast.Attribute):
            names.add(sub.attr)
        elif isinstance(sub, ast.Call):
            if isinstance(sub.func, ast.Name):
                calls.add(sub.func.id)
            elif isinstance(sub.func, ast.Attribute):
                calls.add(sub.func.attr)
    return names, calls


def _extract_param_threshold_comparisons(test_node: ast.AST, penalty_params: Set[str]) -> List[Tuple[str, str]]:
    """Find numeric threshold comparisons on penalty/tolerance params inside an `if` condition."""
    hits: List[Tuple[str, str]] = []
    for sub in ast.walk(test_node):
        if not isinstance(sub, ast.Compare):
            continue
        chain = [sub.left] + list(sub.comparators)
        for op, lhs, rhs in zip(sub.ops, chain[:-1], chain[1:]):
            if not isinstance(op, (ast.Lt, ast.LtE, ast.Gt, ast.GtE)):
                continue
            # Match `param <op> const` or `const <op> param` (and `abs(param) <op> const`)
            p_name: Optional[str] = None
            c_val: Optional[float] = None
            if isinstance(lhs, ast.Name) and lhs.id in penalty_params:
                c_val = _ast_const_number(rhs)
                if c_val is not None:
                    p_name = lhs.id
            elif isinstance(rhs, ast.Name) and rhs.id in penalty_params:
                c_val = _ast_const_number(lhs)
                if c_val is not None:
                    p_name = rhs.id
            elif (
                isinstance(lhs, ast.Call)
                and isinstance(lhs.func, ast.Name)
                and lhs.func.id == "abs"
                and len(lhs.args) == 1
                and isinstance(lhs.args[0], ast.Name)
                and lhs.args[0].id in penalty_params
            ):
                c_val = _ast_const_number(rhs)
                if c_val is not None:
                    p_name = lhs.args[0].id
            if p_name is not None and c_val is not None:
                hits.append((p_name, _ast_expr_sig(sub)))
    return hits


def probe_ablation_coupled_gates(
    project_dir: pathlib.Path,
    modules: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Tuple[List[str], List[str], Dict[str, Any]]:
    """Probe 2: Detect continuous penalty/tolerance params secretly gating independent robust stages."""
    errors: List[str] = []
    warnings: List[str] = []
    if modules is None:
        modules, pwarns = _parse_code_modules(project_dir)
        warnings.extend(pwarns)

    stats: Dict[str, Any] = {"functions_scanned": 0, "coupled_gates_found": 0}
    if not modules:
        return errors, warnings, stats

    for _, info in modules.items():
        tree = info["tree"]
        rel = info["rel"]
        for fn in ast.walk(tree):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            stats["functions_scanned"] += 1

            # Map parameter names to default values & annotations
            args = fn.args
            pos_args = list(args.posonlyargs) + list(args.args)
            n_pos = len(pos_args)
            n_def = len(args.defaults)
            param_defaults: Dict[str, Optional[ast.AST]] = {}
            param_annots: Dict[str, str] = {}
            for idx, arg in enumerate(pos_args):
                def_idx = idx - (n_pos - n_def)
                param_defaults[arg.arg] = args.defaults[def_idx] if def_idx >= 0 else None
                param_annots[arg.arg] = _ast_expr_sig(arg.annotation) if arg.annotation else ""
            for kw_arg, kw_def in zip(args.kwonlyargs, args.kw_defaults):
                param_defaults[kw_arg.arg] = kw_def
                param_annots[kw_arg.arg] = _ast_expr_sig(kw_arg.annotation) if kw_arg.annotation else ""

            penalty_params: Set[str] = set()
            bool_params: Set[str] = set()
            for pname, pdef in param_defaults.items():
                ann = param_annots.get(pname, "").lower()
                is_bool_param = (
                    "bool" in ann
                    or (isinstance(pdef, ast.Constant) and isinstance(pdef.value, bool))
                )
                if is_bool_param:
                    bool_params.add(pname)
                    continue
                if PENALTY_PARAM_RE.search(pname):
                    penalty_params.add(pname)

            if not penalty_params:
                continue

            for stmt in ast.walk(fn):
                if not isinstance(stmt, ast.If):
                    continue
                if _is_validation_guard_if(stmt):
                    continue
                cmp_hits = _extract_param_threshold_comparisons(stmt.test, penalty_params)
                if not cmp_hits:
                    continue

                test_names, test_calls = _collect_names_and_calls(stmt.test)
                body_names: Set[str] = set()
                body_calls: Set[str] = set()
                for bstmt in stmt.body:
                    bn, bc = _collect_names_and_calls(bstmt)
                    body_names |= bn
                    body_calls |= bc

                stage_hits_body = sorted(
                    tok for tok in (body_names | body_calls) if ROBUST_STAGE_KW_RE.search(tok)
                )
                strong_calls_body = sorted(
                    tok for tok in body_calls if STRONG_STAGE_KW_RE.search(tok)
                )
                stage_hits_test = sorted(
                    tok
                    for tok in (test_names | test_calls)
                    if ROBUST_STAGE_KW_RE.search(tok) and tok not in penalty_params
                )
                coupled_stage_bools = sorted(
                    b for b in bool_params if b in test_names and STRONG_STAGE_KW_RE.search(b)
                )

                all_stage_cues = sorted(set(stage_hits_body + stage_hits_test))
                if not all_stage_cues:
                    continue

                for p_name, cmp_src in cmp_hits:
                    param_used_in_body = p_name in body_names
                    is_coupled = (
                        (not param_used_in_body)
                        or bool(coupled_stage_bools)
                        or bool(strong_calls_body)
                    )
                    if is_coupled:
                        stats["coupled_gates_found"] += 1
                        errors.append(
                            f"ABLATION_COUPLED_GATE_SUSPECT: {rel}:{stmt.lineno} in {fn.name}() gates "
                            f"independent robust/prefilter stage ({all_stage_cues[:5]}) using continuous "
                            f"hyperparameter threshold `{cmp_src}` (use an independent boolean switch for "
                            f"single-factor ablation instead of coupling to `{p_name}`)."
                        )
                        break

    return errors, warnings, stats


# ---------------------------------------------------------------------------
# Shared LaTeX table & document parsing utilities (for Probes 3 & 4)
# ---------------------------------------------------------------------------

def _strip_tex_comments(tex: str) -> str:
    lines = []
    for ln in tex.splitlines():
        m = re.search(r"(?<!\\)%", ln)
        lines.append(ln[: m.start()] if m else ln)
    return "\n".join(lines)


def _resolve_tex_inputs(tex: str, base_dir: pathlib.Path, _depth: int = 0, _seen: Optional[Set[str]] = None) -> str:
    if _depth >= 3:
        return tex
    seen = set(_seen or ())

    def _repl(m: re.Match[str]) -> str:
        rel = m.group(1).strip()
        for cand_rel in (rel, rel + ".tex"):
            cand = (base_dir / cand_rel).resolve()
            key = str(cand)
            if cand.is_file() and key not in seen:
                try:
                    sub_txt = cand.read_text(encoding="utf-8", errors="ignore")
                    return "\n" + _resolve_tex_inputs(sub_txt, cand.parent, _depth + 1, seen | {key}) + "\n"
                except OSError:
                    return m.group(0)
        return m.group(0)

    return re.sub(r"\\input\{([^}]+)\}", _repl, tex)


def _clean_tex_cell(cell: str) -> str:
    s = cell
    for _ in range(3):
        s = re.sub(r"\\(?:textbf|emph|mathrm|text|bm|mathbf|texttt|makecell)\{([^{}]*)\}", r"\1", s)
        s = re.sub(r"\\textcolor\{[^}]*\}\{([^{}]*)\}", r"\1", s)
        s = re.sub(r"\\multicolumn\{[^}]*\}\{[^}]*\}\{([^{}]*)\}", r"\1", s)
        s = re.sub(r"\\multirow\{[^}]*\}\{[^}]*\}\{([^{}]*)\}", r"\1", s)
    s = re.sub(r"\\[,; ]|~", "", s)
    s = s.replace("$", "")
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _parse_plain_float(cell: str) -> Optional[Tuple[float, str]]:
    s = _clean_tex_cell(cell)
    s = s.replace("−", "-").replace(",", "").replace(r"\%", "").replace("%", "").strip()
    if re.fullmatch(r"[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?", s):
        try:
            v = float(s)
            if math.isfinite(v):
                return (v, s)
        except ValueError:
            return None
    return None


def _parse_latex_table_blocks(tex_clean: str, source_tag: str = "main.tex") -> List[Dict[str, Any]]:
    """Extract structured table objects from comment-stripped LaTeX text."""
    tables: List[Dict[str, Any]] = []

    # Build section map for scoping
    sec_spans: List[Tuple[int, str]] = []
    for sm in re.finditer(r"\\section\*?\{([^}]+)\}", tex_clean):
        sec_spans.append((sm.start(), _clean_tex_cell(sm.group(1))))

    def _section_at(pos: int) -> Tuple[int, str]:
        sec_idx, sec_title = -1, ""
        for idx, (spos, stitle) in enumerate(sec_spans):
            if spos <= pos:
                sec_idx, sec_title = idx, stitle
            else:
                break
        return sec_idx, sec_title

    raw_matches: List[Tuple[int, int, str, bool]] = []
    for tm in re.finditer(r"\\begin\{table\*?\}([\s\S]*?)\\end\{table\*?\}", tex_clean):
        raw_matches.append((tm.start(), tm.end(), tm.group(1), False))
    for lm in re.finditer(r"\\begin\{longtable\}([\s\S]*?)\\end\{longtable\}", tex_clean):
        # Skip if already inside a table environment
        if any(s <= lm.start() and lm.end() <= e for s, e, _, _ in raw_matches):
            continue
        raw_matches.append((lm.start(), lm.end(), lm.group(1), True))
    raw_matches.sort(key=lambda x: x[0])

    rule_re = re.compile(
        r"\\(?:topbookrule|midbookrule|botbookrule|toprule|midrule|bottomrule|"
        r"cmidrule(?:\([^)]*\))?\{[^}]*\}|hline|endfirsthead|endhead|endfoot|endlastfoot)(?:\[[^\]]*\])?"
    )

    for ti, (st, en, blk, is_long) in enumerate(raw_matches, start=1):
        cap_m = re.search(r"\\caption\{((?:[^{}]|\{[^{}]*\})+)\}", blk)
        lbl_m = re.search(r"\\label\{([^}]+)\}", blk)
        cap = _clean_tex_cell(cap_m.group(1)) if cap_m else ""
        lbl = lbl_m.group(1).strip() if lbl_m else ""

        if is_long:
            body = blk
        else:
            bm = re.search(
                r"\\begin\{tabularx?\*?\}(?:\{[^}]*\})?\{[^}]+\}([\s\S]*?)\\end\{tabularx?\*?\}",
                blk,
            )
            if not bm:
                continue
            body = bm.group(1)

        # Split header and data rows around \midrule if present
        mid_split = re.split(r"\\(?:midbookrule|midrule)\b", body, maxsplit=1)
        if len(mid_split) == 2:
            hdr_part, data_part = mid_split[0], mid_split[1]
            hdr_rows_raw = [r for r in hdr_part.split(r"\\") if "&" in r]
            data_rows_raw = [r for r in data_part.split(r"\\") if "&" in r]
        else:
            all_rows = [r for r in body.split(r"\\") if "&" in r]
            if len(all_rows) < 2:
                continue
            hdr_rows_raw = [all_rows[0]]
            data_rows_raw = all_rows[1:]

        if not hdr_rows_raw or not data_rows_raw:
            continue

        # Use the bottom-most header row as column headers
        hdr_clean_row = rule_re.sub("", hdr_rows_raw[-1]).strip()
        headers = [c.strip() for c in hdr_clean_row.split("&")]
        data_rows: List[List[str]] = []
        for rr in data_rows_raw:
            rc = rule_re.sub("", rr).strip()
            if not rc or "&" not in rc:
                continue
            cells = [c.strip() for c in rc.split("&")]
            if all(not _clean_tex_cell(c) for c in cells):
                continue
            data_rows.append(cells)

        if not data_rows:
            continue

        sec_idx, sec_title = _section_at(st)
        tables.append(
            {
                "index": ti,
                "source": source_tag,
                "caption": cap,
                "label": lbl,
                "start": st,
                "end": en,
                "section_idx": sec_idx,
                "section_title": sec_title,
                "headers": headers,
                "rows": data_rows,
            }
        )

    return tables


def _load_all_project_tables(
    project_dir: pathlib.Path,
    tex_path: Optional[pathlib.Path] = None,
) -> Tuple[List[Dict[str, Any]], str]:
    """Load tables from main.tex (expanded) plus any standalone 04_code/tables/*.tex."""
    tables: List[Dict[str, Any]] = []
    seen_ids: Set[str] = set()
    main_clean = ""

    tp = tex_path or (project_dir / "main.tex")
    if tp and tp.is_file():
        raw = tp.read_text(encoding="utf-8", errors="ignore")
        expanded = _resolve_tex_inputs(raw, tp.parent)
        main_clean = _strip_tex_comments(expanded)
        main_body = re.split(r"\\begin\{thebibliography\}|\\appendix\b|\\begin\{appendices\}", main_clean)[0]
        for tb in _parse_latex_table_blocks(main_body, source_tag=tp.name):
            tid = tb["label"] or f"cap:{tb['caption']}"
            seen_ids.add(tid)
            tables.append(tb)

    tab_dir = project_dir / "04_code" / "tables"
    if tab_dir.is_dir():
        for tf in sorted(tab_dir.glob("*.tex")):
            try:
                raw_t = tf.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            clean_t = _strip_tex_comments(raw_t)
            for tb in _parse_latex_table_blocks(clean_t, source_tag=f"04_code/tables/{tf.name}"):
                tid = tb["label"] or f"cap:{tb['caption']}"
                if tid in seen_ids:
                    continue
                seen_ids.add(tid)
                tables.append(tb)

    return tables, main_clean


def _cjk_core_stem(label: str) -> str:
    s = _clean_tex_cell(label)
    s = re.sub(r"\([^)]*\)|（[^）]*）", "", s)
    s = DERIVED_NORM_QUAL_RE.sub("", s)
    s = COMP_QUAL_RE.sub("", s)
    cjk = "".join(re.findall(r"[\u4e00-\u9fff]", s))
    return cjk


def probe_copied_uncertainties(
    project_dir: pathlib.Path,
    tex_path: Optional[pathlib.Path] = None,
    tables: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[List[str], List[str], Dict[str, Any]]:
    """Probe 3: Detect copied cross-stage uncertainties and derived-vs-component lower-bound violations."""
    errors: List[str] = []
    warnings: List[str] = []
    if tables is None:
        tables, _ = _load_all_project_tables(project_dir, tex_path=tex_path)

    stats: Dict[str, Any] = {
        "tables_scanned": len(tables),
        "copied_uncertainty_tables": 0,
        "bound_violation_tables": 0,
    }

    for tb in tables:
        hdrs = tb["headers"]
        rows = tb["rows"]
        if len(rows) < 2 or len(hdrs) < 3:
            continue
        t_label = tb["label"] or tb["caption"][:28] or f"{tb['source']}#{tb['index']}"

        # --- Mode A: Paired separate (estimate_col, uncertainty_col) columns ---
        paired_cols: List[Tuple[int, int]] = []
        for ci, h in enumerate(hdrs):
            if ci == 0:
                continue
            h_clean = _clean_tex_cell(h)
            if UNC_HDR_RE.search(h) and not UNC_HDR_EXCLUDE_RE.search(h_clean):
                v_ci = ci - 1
                if v_ci >= 1:
                    num_hits = sum(1 for r in rows if v_ci < len(r) and _parse_plain_float(r[v_ci]) is not None)
                    if num_hits >= max(2, len(rows) // 2):
                        paired_cols.append((v_ci, ci))

        flagged_table_copy = False
        if len(paired_cols) >= 2:
            for pi in range(len(paired_cols)):
                for pj in range(pi + 1, len(paired_cols)):
                    v1_c, u1_c = paired_cols[pi]
                    v2_c, u2_c = paired_cols[pj]
                    u1_distinct: Set[str] = set()
                    copied_hits: List[str] = []
                    for r in rows:
                        if max(v1_c, u1_c, v2_c, u2_c) >= len(r):
                            continue
                        p_v1 = _parse_plain_float(r[v1_c])
                        p_u1 = _parse_plain_float(r[u1_c])
                        p_v2 = _parse_plain_float(r[v2_c])
                        p_u2 = _parse_plain_float(r[u2_c])
                        if not (p_v1 and p_u1 and p_v2 and p_u2):
                            continue
                        v1, _ = p_v1
                        u1, u1_s = p_u1
                        v2, _ = p_v2
                        u2, u2_s = p_u2
                        if u1 > 0:
                            u1_distinct.add(u1_s)
                        if abs(v2 - v1) > 1e-4 and u1 > 0 and u1_s == u2_s:
                            row_name = _clean_tex_cell(r[0])[:18]
                            copied_hits.append(f"{row_name}({v1}->{v2}, u={u1_s})")
                    if len(u1_distinct) >= 2 and len(copied_hits) >= 2:
                        flagged_table_copy = True
                        stats["copied_uncertainty_tables"] += 1
                        errors.append(
                            f"COPIED_UNCERTAINTY_SUSPECT: Table '{t_label}' ({tb['source']}) has "
                            f"{len(copied_hits)} row(s) whose downstream point estimate changed (>1e-4) "
                            f"while uncertainty remained character-for-character identical: {copied_hits[:5]}."
                        )

        # --- Mode B: Paired inline `val +/- unc` columns ---
        pm_cols: List[int] = []
        for ci in range(1, len(hdrs)):
            pm_hits = sum(
                1 for r in rows if ci < len(r) and PM_CELL_RE.search(_clean_tex_cell(r[ci])) is not None
            )
            if pm_hits >= max(2, len(rows) // 2):
                pm_cols.append(ci)

        if not flagged_table_copy and len(pm_cols) >= 2:
            for pi in range(len(pm_cols)):
                for pj in range(pi + 1, len(pm_cols)):
                    c1, c2 = pm_cols[pi], pm_cols[pj]
                    u1_distinct_pm: Set[str] = set()
                    copied_pm: List[str] = []
                    for r in rows:
                        if max(c1, c2) >= len(r):
                            continue
                        m1 = PM_CELL_RE.search(_clean_tex_cell(r[c1]))
                        m2 = PM_CELL_RE.search(_clean_tex_cell(r[c2]))
                        if not (m1 and m2):
                            continue
                        try:
                            v1 = float(m1.group(1).replace("−", "-").replace(",", ""))
                            v2 = float(m2.group(1).replace("−", "-").replace(",", ""))
                            u1_s = m1.group(2).replace(",", "")
                            u2_s = m2.group(2).replace(",", "")
                            u1 = float(u1_s)
                        except ValueError:
                            continue
                        if u1 > 0:
                            u1_distinct_pm.add(u1_s)
                        if abs(v2 - v1) > 1e-4 and u1 > 0 and u1_s == u2_s:
                            row_name = _clean_tex_cell(r[0])[:18]
                            copied_pm.append(f"{row_name}({v1}->{v2}, pm={u1_s})")
                    if len(u1_distinct_pm) >= 2 and len(copied_pm) >= 2:
                        stats["copied_uncertainty_tables"] += 1
                        errors.append(
                            f"COPIED_UNCERTAINTY_SUSPECT: Table '{t_label}' ({tb['source']}) has "
                            f"{len(copied_pm)} row(s) with changed point estimates (>1e-4) yet "
                            f"character-identical +/- uncertainties across stages: {copied_pm[:5]}."
                        )

        # --- Mode C: Derived-vs-Component Uncertainty Lower-Bound Violation ---
        target_u_cols = [u_c for _, u_c in paired_cols[-1:]] if paired_cols else pm_cols[-1:]
        for u_ci in target_u_cols:
            row_records: List[Tuple[str, str, float, bool]] = []
            for r in rows:
                if u_ci >= len(r):
                    continue
                rname = _clean_tex_cell(r[0])
                note_col = _clean_tex_cell(r[-1]) if len(r) > u_ci + 1 else ""
                is_weighted = bool(FUSION_REDUCTION_RE.search(note_col) or FUSION_REDUCTION_RE.search(rname))
                u_val: Optional[float] = None
                if paired_cols:
                    pu = _parse_plain_float(r[u_ci])
                    u_val = pu[0] if pu else None
                else:
                    mp = PM_CELL_RE.search(_clean_tex_cell(r[u_ci]))
                    if mp:
                        try:
                            u_val = float(mp.group(2).replace(",", ""))
                        except ValueError:
                            u_val = None
                if u_val is not None and u_val > 0:
                    row_records.append((rname, _cjk_core_stem(rname), u_val, is_weighted))

            bound_hits: List[str] = []
            for d_name, d_stem, d_u, d_weighted in row_records:
                if d_weighted or len(d_stem) < 2 or not DERIVED_NORM_QUAL_RE.search(d_name):
                    continue
                for c_name, c_stem, c_u, _ in row_records:
                    if c_name == d_name or len(c_stem) < 2 or not COMP_QUAL_RE.search(c_name):
                        continue
                    if d_stem == c_stem or (len(c_stem) >= 3 and (c_stem in d_stem or d_stem in c_stem)):
                        if d_u < 0.8 * c_u:
                            bound_hits.append(f"{d_name}(u={d_u:g}) < {c_name}(u={c_u:g})")
            if bound_hits:
                stats["bound_violation_tables"] += 1
                errors.append(
                    f"COPIED_UNCERTAINTY_SUSPECT: Table '{t_label}' ({tb['source']}) violates derived-quantity "
                    f"uncertainty lower bound (derived u_c strictly below orthogonal component): {bound_hits[:4]}."
                )

    return errors, warnings, stats


# ---------------------------------------------------------------------------
# Probe 4: Cross-Table & Table-Text Dynamic Classification Count Reconciliation
# ---------------------------------------------------------------------------

def _parse_status_label(val: str) -> Optional[Tuple[str, str]]:
    """Split a Chinese status cell into (entity_prefix, state_root) if it carries a known status root."""
    s = re.sub(r"\s+", "", val)
    if not s or len(s) > 10:
        return None
    for root in STATUS_ROOTS:
        if s.endswith(root):
            ent = s[: -len(root)]
            if ent and not re.fullmatch(r"[\u4e00-\u9fff]{1,5}", ent):
                return None
            return (ent, root)
    return None


def _build_status_match_patterns(entity: str, root: str) -> List[str]:
    """Build compositional Chinese regex patterns matching a status label in prose or summary tables."""
    neg_lb = POSITIVE_NEG_LOOKBEHIND.get(root, "")
    pats: List[str] = []
    if entity:
        e_esc = re.escape(entity)
        r_esc = re.escape(root)
        pats.append(f"{e_esc}\\s*{r_esc}")
        if root == "缺失":
            pats.append(f"(?<![未无不])缺\\s*{e_esc}")
            pats.append(f"{e_esc}\\s*缺")
        elif root in ("完整", "完好"):
            pats.append(f"(?:含|有|带|具备)\\s*{e_esc}")
        elif root == "异常":
            pats.append(f"异常\\s*{e_esc}")
        elif root in ("未达标", "不达标"):
            pats.append(f"(?:未|不)达标\\s*{e_esc}")
        elif root == "不可行":
            pats.append(f"不可行\\s*{e_esc}")
        elif root == "风化":
            pats.append(f"(?<![无未])风化\\s*{e_esc}")
        elif root in ("无风化", "未风化"):
            pats.append(f"(?:无|未)风化\\s*{e_esc}")
        elif root == "截断":
            pats.append(f"(?<!未)截断\\s*{e_esc}")
        elif root == "未截断":
            pats.append(f"未截断\\s*{e_esc}")
    else:
        pats.append(f"{neg_lb}{re.escape(root)}")
        if root in ("未达标", "不达标"):
            pats.append(r"(?:未|不)达标")
        elif root in ("无风化", "未风化"):
            pats.append(r"(?:无|未)风化")
    return pats


def _extract_subject_tags(text: str) -> Set[str]:
    tags: Set[str] = set()
    for m in SUBJECT_TAG_RE.finditer(text):
        tags.add(re.sub(r"\s+", "", m.group(0)))
    return tags


def _strip_tex_for_prose_scan(tex_seg: str) -> str:
    s = re.sub(r"\\begin\{(?:table\*?|longtable|figure\*?|lstlisting|verbatim|equation\*?|align\*?)\}[\s\S]*?\\end\{(?:table\*?|longtable|figure\*?|lstlisting|verbatim|equation\*?|align\*?)\}", "\n", tex_seg)
    s = re.sub(r"\\(?:textbf|emph|texttt|mathrm|text)\{([^{}]*)\}", r"\1", s)
    s = re.sub(r"\\[,; ]|~", "", s)
    return s


def _extract_count_assertions(text: str, status_patterns: List[str]) -> List[Tuple[int, str, int]]:
    """Extract (claimed_count, matched_snippet, char_offset) for status assertions in text."""
    pat_alt = "|".join(f"(?:{p})" for p in status_patterns)
    # Tightly bind number + optional classifier + at most 4 non-clause-breaking chars + status keyword
    rx = re.compile(
        rf"(?<![0-9A-Za-z.\-~至到第表图式章节题组])"
        rf"(\d{{1,4}})\s*{COUNT_UNIT_RE}?\s*"
        rf"(?:[^\s，。；！？、与和及或()（）\n\d]{{0,4}}?)"
        rf"({pat_alt})"
    )
    out: List[Tuple[int, str, int]] = []
    for m in rx.finditer(text):
        num_s = m.group(1)
        pos = m.start(1)
        end_num = m.end(1)
        # Guard against decimals, percentages, years/dates, and physical units attached to number
        pre_ctx = text[max(0, pos - 12) : pos]
        post_num = text[end_num : min(len(text), end_num + 6)]
        if SUBSET_PREFIX_RE.search(pre_ctx):
            continue
        if re.search(r"(?:附件|工件|问题|阶段|方案|表|图|式|组|第)\s*$", pre_ctx):
            continue
        if re.match(r"^\s*(?:\.\d|\\%|%|倍|年|月|阶|维|级|层|mm|cm|km|kg|min|hPa|m/s|\^)", post_num, re.I):
            continue
        val = int(num_s)
        out.append((val, m.group(0).strip(), pos))
    return out


def probe_table_text_counts(
    project_dir: pathlib.Path,
    tex_path: Optional[pathlib.Path] = None,
    tables: Optional[List[Dict[str, Any]]] = None,
    main_clean: Optional[str] = None,
) -> Tuple[List[str], List[str], Dict[str, Any]]:
    """Probe 4: Reconcile detail-table status label counts against prose & summary tables."""
    errors: List[str] = []
    warnings: List[str] = []
    if tables is None or main_clean is None:
        tables, main_clean = _load_all_project_tables(project_dir, tex_path=tex_path)

    stats: Dict[str, Any] = {
        "detail_status_tables": 0,
        "status_groups_checked": 0,
        "count_mismatches": 0,
    }
    if not main_clean or not tables:
        return errors, warnings, stats

    main_body = re.split(r"\\begin\{thebibliography\}|\\appendix\b|\\begin\{appendices\}", main_clean)[0]
    sec_matches = list(re.finditer(r"\\section\*?\{([^}]+)\}", main_body))
    abs_m = re.search(r"\\begin\{abstract\}([\s\S]*?)\\end\{abstract\}", main_body)
    abs_prose = _strip_tex_for_prose_scan(abs_m.group(1)) if abs_m else ""

    def _section_text(sec_idx: int) -> str:
        if sec_idx < 0 or sec_idx >= len(sec_matches):
            return ""
        st = sec_matches[sec_idx].end()
        en = sec_matches[sec_idx + 1].start() if sec_idx + 1 < len(sec_matches) else len(main_body)
        return _strip_tex_for_prose_scan(main_body[st:en])

    # Step 1: Discover all detail status columns across main-body tables
    detail_specs: List[Dict[str, Any]] = []
    entity_root_owners: Counter[Tuple[str, str]] = Counter()

    for tb in tables:
        if tb["source"].startswith("04_code/tables/"):
            # Only reconcile tables that actually appear in main.tex
            continue
        if EXCERPT_CAPTION_RE.search(tb["caption"]):
            continue
        clean_rows = [
            r for r in tb["rows"] if not SUMMARY_ROW_PREFIX_RE.match(_clean_tex_cell(r[0]))
        ]
        n_rows = len(clean_rows)
        if n_rows < 4:
            continue

        hdrs = tb["headers"]
        subj_tags = _extract_subject_tags(tb["caption"] + " " + tb["section_title"])

        for ci in range(1, len(hdrs)):
            col_vals = [_clean_tex_cell(r[ci]) if ci < len(r) else "" for r in clean_rows]
            non_empty = [v for v in col_vals if v and v not in ("—", "-", "--", "无", "N/A")]
            if len(non_empty) < max(4, int(0.8 * n_rows)):
                continue
            # Skip predominantly numeric columns
            num_cnt = sum(1 for v in non_empty if _parse_plain_float(v) is not None)
            if num_cnt * 4 > len(non_empty):
                continue

            val_counter = Counter(non_empty)
            if not (1 <= len(val_counter) <= 6):
                continue

            parsed_map: Dict[str, Tuple[str, str]] = {}
            hdr_clean = _clean_tex_cell(hdrs[ci])
            for v in val_counter:
                ps = _parse_status_label(v)
                if ps:
                    parsed_map[v] = ps
                elif v in ("是", "否") and any(rt in hdr_clean for rt in STATUS_ROOTS):
                    # Header like "是否缺失" + cell "是"
                    if v == "是":
                        for rt in STATUS_ROOTS:
                            if rt in hdr_clean:
                                ent_h = re.sub(r"是否|状态|情况|标记|标志", "", hdr_clean)
                                ent_h = ent_h.replace(rt, "").strip()
                                if not re.fullmatch(r"[\u4e00-\u9fff]{0,5}", ent_h):
                                    ent_h = ""
                                parsed_map[v] = (ent_h, rt)
                                break

            if not parsed_map:
                continue

            # Ensure at least half the rows carry recognized status values
            recognized_rows = sum(val_counter[v] for v in parsed_map)
            if recognized_rows < int(0.5 * n_rows):
                continue

            hdr_entity = re.sub(r"(?:状态|情况|判定|结果|标记|标志|分类|等级|是否)", "", hdr_clean).strip()
            if not re.fullmatch(r"[\u4e00-\u9fff]{1,5}", hdr_entity):
                hdr_entity = ""

            for orig_lbl, (ent, root) in parsed_map.items():
                entity_root_owners[(ent, root)] += 1

            detail_specs.append(
                {
                    "table": tb,
                    "col_idx": ci,
                    "col_hdr": hdr_clean,
                    "hdr_entity": hdr_entity,
                    "n_rows": n_rows,
                    "subj_tags": subj_tags,
                    "counts": val_counter,
                    "parsed_map": parsed_map,
                }
            )

    stats["detail_status_tables"] = len({id(sp["table"]) for sp in detail_specs})
    mismatch_evidence: Dict[Tuple[str, str, str, int, int, int], List[str]] = {}

    # Step 2: Reconcile each detail status table against prose and summary tables
    for spec in detail_specs:
        tb = spec["table"]
        t_lbl = tb["label"] or tb["caption"][:24] or f"Table#{tb['index']}"
        n_rows = spec["n_rows"]
        subj_tags = spec["subj_tags"]
        sec_prose = _section_text(tb["section_idx"])

        # Sentences anywhere in main_body that explicitly cite \ref{tb['label']}
        ref_sentences: List[str] = []
        if tb["label"]:
            ref_rx = re.compile(rf"\\(?:ref|cref|Cref)\{{{re.escape(tb['label'])}\}}")
            for para in re.split(r"\n\s*\n", _strip_tex_for_prose_scan(main_body)):
                if ref_rx.search(para):
                    ref_sentences.append(para)

        for orig_lbl, (ent, root) in spec["parsed_map"].items():
            actual_n = spec["counts"][orig_lbl]
            stats["status_groups_checked"] += 1
            pats = _build_status_match_patterns(ent, root)
            is_specific_unique = bool(ent) and entity_root_owners[(ent, root)] == 1

            # Build scoped search targets: list of (scope_name, text_chunk, strict_row_bound)
            scopes: List[Tuple[str, str, bool]] = []
            if sec_prose:
                scopes.append((f"section '{tb['section_title'] or tb['section_idx']}'", sec_prose, True))
            for rs in ref_sentences:
                scopes.append((f"prose citing \\ref{{{tb['label']}}}", rs, False))
            if is_specific_unique and abs_prose:
                scopes.append(("abstract", abs_prose, True))

            # Also check other summary tables in main.tex whose row matches subject tags or count == n_rows
            for other_tb in tables:
                if other_tb is tb or other_tb["source"].startswith("04_code/tables/"):
                    continue
                other_lbl = other_tb["label"] or other_tb["caption"][:20] or f"Table#{other_tb['index']}"
                for orow in other_tb["rows"]:
                    row_txt = " ".join(_clean_tex_cell(c) for c in orow)
                    row_tags = _extract_subject_tags(row_txt)
                    row_has_same_subj = bool(subj_tags and (subj_tags & row_tags))
                    row_has_same_n = any(
                        (_parse_plain_float(c) or (None, ""))[0] == float(n_rows) for c in orow[1:]
                    )
                    if (is_specific_unique and (row_has_same_subj or row_has_same_n)) or (
                        row_has_same_subj and row_has_same_n
                    ):
                        scopes.append((f"summary table '{other_lbl}'", row_txt, True))

            for scope_name, chunk, enforce_bound in scopes:
                # For generic (entity-less) labels, require column-header entity or table ref in the sentence
                if not ent:
                    sentences = re.split(r"[。！？\n]", chunk)
                    filtered_sents = []
                    for snt in sentences:
                        if (
                            (tb["label"] and tb["label"] in snt)
                            or (spec["hdr_entity"] and spec["hdr_entity"] in snt)
                            or (subj_tags and any(tg in re.sub(r"\s+", "", snt) for tg in subj_tags))
                        ):
                            filtered_sents.append(snt)
                    scan_txt = "\n".join(filtered_sents)
                else:
                    scan_txt = chunk

                if not scan_txt:
                    continue

                for claimed_n, snippet, _ in _extract_count_assertions(scan_txt, pats):
                    max_allowed = n_rows if enforce_bound else (n_rows + 2)
                    if claimed_n > max_allowed:
                        continue
                    if claimed_n != actual_n:
                        rkey = (t_lbl, spec["col_hdr"], orig_lbl, actual_n, n_rows, claimed_n)
                        ev_str = f"{scope_name}: '{snippet}'"
                        ev_list = mismatch_evidence.setdefault(rkey, [])
                        if ev_str not in ev_list:
                            ev_list.append(ev_str)

    for (t_lbl, col_hdr, orig_lbl, actual_n, n_rows, claimed_n), ev_list in mismatch_evidence.items():
        stats["count_mismatches"] += 1
        errors.append(
            f"TABLE_TEXT_COUNT_MISMATCH: Detail table '{t_lbl}' col '{col_hdr}' "
            f"actually has {actual_n}/{n_rows} row(s) labeled '{orig_lbl}', but "
            f"claimed {claimed_n} in {'; '.join(ev_list[:4])}."
        )

    stats["detail_table_count_snapshots"] = [
        {
            "label": sp["table"]["label"] or sp["table"]["caption"][:24],
            "col_hdr": sp["col_hdr"],
            "n_rows": sp["n_rows"],
            "counts": dict(sp["counts"]),
        }
        for sp in detail_specs
    ]
    return errors, warnings, stats


# ---------------------------------------------------------------------------
# Probe 5: Stage-4 Integrity Manifest Contract (04_code/integrity_manifest.json)
# ---------------------------------------------------------------------------

def record_integrity_check(
    project_dir: Union[str, pathlib.Path],
    check_name: str,
    passed: bool,
    details: Optional[Dict[str, Any]] = None,
    source_script: str = "",
    notes: str = "",
    overwrite: bool = True,
) -> Dict[str, Any]:
    """Record or update a Stage-4 self-check item in 04_code/integrity_manifest.json."""
    cname = str(check_name).strip()
    if not cname:
        raise ValueError("check_name must be a non-empty string.")
    if not isinstance(passed, bool):
        raise ValueError("passed must be a boolean (True or False).")
    if details is not None and not isinstance(details, dict):
        raise ValueError("details must be a dict or None.")

    root = pathlib.Path(project_dir).resolve()
    manifest_path = root / "04_code" / "integrity_manifest.json"
    if manifest_path.is_file():
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                data = {}
        except Exception:
            data = {}
    else:
        data = {}

    data.setdefault("schema_version", MANIFEST_SCHEMA_VERSION)
    data["updated_at"] = _utc_now_iso()
    checks = data.setdefault("checks", {})
    if not isinstance(checks, dict):
        checks = {}
        data["checks"] = checks

    if cname in checks and not overwrite:
        raise ValueError(f"Integrity check '{cname}' already exists with overwrite=False.")

    entry: Dict[str, Any] = {
        "passed": passed,
        "recorded_at": _utc_now_iso(),
    }
    if source_script.strip():
        entry["source_script"] = source_script.strip()
    if details:
        entry["details"] = details
    if notes.strip():
        entry["notes"] = notes.strip()

    checks[cname] = entry
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return entry


def probe_integrity_manifest(
    project_dir: pathlib.Path,
    require_manifest: bool = False,
    detail_table_counts: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[List[str], List[str], Dict[str, Any]]:
    """Probe 5: Validate 04_code/integrity_manifest.json when present (or required)."""
    errors: List[str] = []
    warnings: List[str] = []
    manifest_path = project_dir / "04_code" / "integrity_manifest.json"
    stats: Dict[str, Any] = {
        "manifest_present": manifest_path.is_file(),
        "manifest_checks_total": 0,
        "manifest_checks_passed": 0,
        "manifest_checks_failed": 0,
    }

    if not manifest_path.is_file():
        if require_manifest:
            errors.append(
                "INTEGRITY_MANIFEST_MISSING: Required 04_code/integrity_manifest.json not found."
            )
        return errors, warnings, stats

    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:
        errors.append(f"INTEGRITY_MANIFEST_INVALID: Failed to parse 04_code/integrity_manifest.json: {exc}")
        return errors, warnings, stats

    if not isinstance(data, dict) or not isinstance(data.get("checks"), dict):
        errors.append(
            "INTEGRITY_MANIFEST_INVALID: 04_code/integrity_manifest.json must be a JSON object with a 'checks' dict."
        )
        return errors, warnings, stats

    checks: Dict[str, Any] = data["checks"]
    stats["manifest_checks_total"] = len(checks)
    if len(checks) == 0:
        warnings.append("INTEGRITY_MANIFEST_EMPTY: 04_code/integrity_manifest.json contains 0 recorded checks.")
        return errors, warnings, stats

    for cname, rec in checks.items():
        if not isinstance(rec, dict) or not isinstance(rec.get("passed"), bool):
            stats["manifest_checks_failed"] += 1
            errors.append(
                f"INTEGRITY_MANIFEST_INVALID: check '{cname}' must be an object with boolean 'passed'."
            )
            continue

        passed = rec["passed"]
        details = rec.get("details") if isinstance(rec.get("details"), dict) else {}
        src = str(rec.get("source_script", "")).strip()
        src_tag = f" ({src})" if src else ""

        if not passed:
            stats["manifest_checks_failed"] += 1
            note_s = str(rec.get("notes", "")).strip()
            extra = f" | {note_s}" if note_s else (f" | details={details}" if details else "")
            errors.append(
                f"INTEGRITY_MANIFEST_FAILED: Stage-4 integrity check '{cname}'{src_tag} has passed=false{extra}."
            )
            continue

        # Anti-cheat consistency cross-check on reported numeric details even when passed=true
        contradiction = ""
        if cname == "nominal_parity":
            md = details.get("max_diff", details.get("diff"))
            tl = details.get("tol")
            if isinstance(md, (int, float)) and isinstance(tl, (int, float)) and abs(float(md)) > float(tl):
                contradiction = f"|max_diff|={abs(float(md))} > tol={float(tl)}"
        elif cname == "ablation_decoupled":
            cc = details.get("coupled_count")
            if isinstance(cc, int) and cc > 0:
                contradiction = f"coupled_count={cc} > 0"
        elif cname == "uncertainty_propagation":
            cp = details.get("copied_count")
            bv = details.get("bound_violations")
            if isinstance(cp, int) and cp > 0:
                contradiction = f"copied_count={cp} > 0"
            elif isinstance(bv, int) and bv > 0:
                contradiction = f"bound_violations={bv} > 0"
        elif cname == "analytical_formula_fd":
            sm = details.get("sign_match")
            re_v = details.get("rel_err")
            tl = details.get("tol")
            if sm is False:
                contradiction = "sign_match=false"
            elif isinstance(re_v, (int, float)) and isinstance(tl, (int, float)) and abs(float(re_v)) > float(tl):
                contradiction = f"|rel_err|={abs(float(re_v))} > tol={float(tl)}"
        elif cname == "dynamic_counts":
            mc = details.get("mismatch_count")
            if isinstance(mc, int) and mc > 0:
                contradiction = f"mismatch_count={mc} > 0"
            elif isinstance(details.get("counts"), dict) and detail_table_counts:
                snap = {
                    str(k).strip(): int(v)
                    for k, v in details["counts"].items()
                    if isinstance(v, int) and not isinstance(v, bool)
                }
                if snap:
                    snap_keys = set(snap.keys())
                    for dt_info in detail_table_counts:
                        tab_counts = dt_info.get("counts", {})
                        if snap_keys and snap_keys.issubset(set(tab_counts.keys())):
                            diffs = [
                                f"{k}:manifest={snap[k]} vs table={tab_counts[k]}"
                                for k in sorted(snap_keys)
                                if snap[k] != tab_counts[k]
                            ]
                            if diffs:
                                contradiction = f"table '{dt_info.get('label', '?')}' drift ({'; '.join(diffs[:3])})"
                                break

        if contradiction:
            stats["manifest_checks_failed"] += 1
            errors.append(
                f"INTEGRITY_MANIFEST_FAILED: Stage-4 integrity check '{cname}'{src_tag} claims "
                f"passed=true but details contradict ({contradiction})."
            )
        else:
            stats["manifest_checks_passed"] += 1

    return errors, warnings, stats


# ---------------------------------------------------------------------------
# Probe 6: Unledgered Entity Total-Count Assertions (UNLEDGERED_ENTITY_COUNT)
# ---------------------------------------------------------------------------

def _extract_ledger_integers(ledger_data: Any) -> Set[int]:
    """Extract exact integer magnitudes stored in verified_ledger.json entries."""
    out: Set[int] = set()
    entries: List[Any] = []
    if isinstance(ledger_data, list):
        entries = ledger_data
    elif isinstance(ledger_data, dict):
        for k in ("entries", "metrics", "ledger", "items"):
            if isinstance(ledger_data.get(k), list):
                entries = ledger_data[k]
                break
    for ent in entries:
        if not isinstance(ent, dict):
            continue
        v = ent.get("value")
        if isinstance(v, int) and not isinstance(v, bool):
            out.add(abs(v))
        elif isinstance(v, float) and math.isfinite(v) and abs(v - round(v)) < 1e-9:
            out.add(abs(int(round(v))))
        elif isinstance(v, str):
            vs = re.sub(r"(?<=\d)[, ](?=\d{3}(?!\d))", "", v)
            for m in re.finditer(r"(?<![0-9.])(\d+)(?![0-9.])", vs):
                out.add(int(m.group(1)))
    return out


def _collect_trusted_integer_pool(
    project_dir: pathlib.Path,
    ledger_data: Optional[Any] = None,
    ledger_path: Optional[pathlib.Path] = None,
) -> Tuple[Set[int], bool, bool]:
    """Collect trusted aggregate/count integers from verified_ledger.json & 04_code/ outputs."""
    pool: Set[int] = set()
    has_ledger = False
    has_code_outputs = False

    if ledger_data is not None:
        has_ledger = True
        pool |= _extract_ledger_integers(ledger_data)
    else:
        lp = ledger_path or (project_dir / "verified_ledger.json")
        if lp.is_file():
            has_ledger = True
            try:
                loaded = json.loads(lp.read_text(encoding="utf-8", errors="ignore"))
                pool |= _extract_ledger_integers(loaded)
            except Exception:
                pass

    code_dir = project_dir / "04_code"
    if not code_dir.is_dir():
        return pool, has_ledger, has_code_outputs

    max_bytes = 5 * 1024 * 1024

    def _walk_json_counts(obj: Any, in_long_list: bool = False) -> None:
        if isinstance(obj, bool) or obj is None:
            return
        if isinstance(obj, dict):
            pool.add(len(obj))
            for _, v in obj.items():
                if isinstance(v, int) and not isinstance(v, bool):
                    if not in_long_list:
                        pool.add(abs(v))
                elif isinstance(v, float) and math.isfinite(v):
                    if not in_long_list and abs(v - round(v)) < 1e-9:
                        pool.add(abs(int(round(v))))
                elif isinstance(v, dict):
                    _walk_json_counts(v, in_long_list=in_long_list)
                elif isinstance(v, list):
                    pool.add(len(v))
                    if v and all(isinstance(r, list) for r in v) and v[0]:
                        pool.add(len(v[0]))
                        pool.add(len(v) * len(v[0]))
                        nz = sum(
                            1
                            for r in v
                            for x in r
                            if isinstance(x, (int, float))
                            and not isinstance(x, bool)
                            and math.isfinite(x)
                            and x != 0
                        )
                        pool.add(nz)
                    # Recurse into compact summary record lists (<= 25 rows), skipping dense sweep curves
                    if len(v) <= 25 and all(isinstance(r, dict) for r in v):
                        for r in v:
                            _walk_json_counts(r, in_long_list=False)
        elif isinstance(obj, list):
            pool.add(len(obj))

    for fp in sorted(code_dir.rglob("*")):
        if not fp.is_file():
            continue
        rel_parts = fp.relative_to(code_dir).parts
        if any(p in {"drafts", "__pycache__", ".git", ".venv", "venv"} for p in rel_parts[:-1]):
            continue
        try:
            if fp.stat().st_size > max_bytes:
                continue
        except OSError:
            continue

        ext = fp.suffix.lower()
        if ext == ".json" and fp.name not in {"integrity_manifest.json", "worker_telemetry.json"}:
            try:
                parsed = json.loads(fp.read_text(encoding="utf-8", errors="ignore"))
                has_code_outputs = True
                _walk_json_counts(parsed)
            except Exception:
                continue
        elif ext == ".csv":
            try:
                rows: List[List[str]] = []
                with fp.open("r", encoding="utf-8-sig", errors="ignore", newline="") as fh:
                    for ri, row in enumerate(csv.reader(fh)):
                        if ri > 2500:
                            break
                        rows.append(row)
                if len(rows) > 1:
                    has_code_outputs = True
                    n_data = len(rows) - 1
                    pool.add(n_data)
                    hdr = rows[0]
                    pool.add(len(hdr))
                    if n_data <= 60:
                        for ci, h in enumerate(hdr):
                            if CSV_ID_COL_RE.match(h.strip()):
                                continue
                            for r in rows[1:]:
                                if ci < len(r):
                                    cs = r[ci].strip().replace(",", "")
                                    if re.fullmatch(r"[+-]?\d+", cs):
                                        pool.add(abs(int(cs)))
            except Exception:
                continue
        elif ext == ".tex" and "tables" in rel_parts:
            if APPENDIX_TABLE_FILE_RE.search(fp.stem):
                continue
            try:
                t_raw = fp.read_text(encoding="utf-8", errors="ignore")
                m_mid = re.search(
                    r"\\(?:midbookrule|midrule)\b([\s\S]*?)(?:\\(?:botbookrule|bottomrule)|\\end\{tabular)",
                    t_raw,
                )
                if m_mid:
                    has_code_outputs = True
                    rlist = [r.strip() for r in m_mid.group(1).split(r"\\") if "&" in r]
                    pool.add(len(rlist))
                    for r in rlist:
                        cells = r.split("&")
                        for c in cells[1:]:
                            cs = re.sub(
                                r"\\[,; ]|~|,|\$|\\textbf\{([^}]*)\}",
                                lambda mm: mm.group(1) or "",
                                c,
                            )
                            for nm in re.finditer(r"(?<![0-9A-Za-z_.])(\d+)(?![0-9A-Za-z_.])", cs):
                                pool.add(int(nm.group(1)))
            except Exception:
                continue

    return pool, has_ledger, has_code_outputs


def audit_unledgered_entity_counts(
    project_dir: Union[str, pathlib.Path],
    tex_text: Optional[str] = None,
    ledger_data: Optional[Any] = None,
    *,
    tex_path: Optional[Union[str, pathlib.Path]] = None,
    ledger_path: Optional[Union[str, pathlib.Path]] = None,
) -> Tuple[List[str], List[str], Dict[str, Any]]:
    """Probe 6: Detect high-confidence full-corpus entity count claims absent from ledger and 04_code outputs."""
    errors: List[str] = []
    warnings: List[str] = []
    root = pathlib.Path(project_dir).resolve()
    stats: Dict[str, Any] = {
        "entity_counts_checked": 0,
        "entity_counts_unledgered": 0,
        "trusted_int_pool_size": 0,
    }

    clean_tex = tex_text
    if clean_tex is None:
        tp = pathlib.Path(tex_path).resolve() if tex_path else (root / "main.tex")
        if tp.is_file():
            raw = tp.read_text(encoding="utf-8", errors="ignore")
            clean_tex = _strip_tex_comments(_resolve_tex_inputs(raw, tp.parent))
        else:
            clean_tex = ""
    else:
        clean_tex = _strip_tex_comments(clean_tex)

    if not clean_tex.strip():
        return errors, warnings, stats

    lp_obj = pathlib.Path(ledger_path).resolve() if ledger_path else None
    pool, has_ledger, has_code_outputs = _collect_trusted_integer_pool(
        root, ledger_data=ledger_data, ledger_path=lp_obj
    )
    stats["trusted_int_pool_size"] = len(pool)
    if not (has_ledger or has_code_outputs):
        return errors, warnings, stats

    # Isolate main body prose (exclude abstract, bibliography, appendices, listings, tables)
    body = re.split(r"\\begin\{thebibliography\}|\\appendix\b|\\begin\{appendices\}", clean_tex)[0]
    body = re.sub(
        r"\\begin\{(?:lstlisting|verbatim|abstract|table\*?|longtable)\}[\s\S]*?"
        r"\\end\{(?:lstlisting|verbatim|abstract|table\*?|longtable)\}",
        " ",
        body,
    )
    for _ in range(2):
        body = re.sub(r"\\(?:textbf|emph|mathrm|text|mathbf|bm)\{([^{}]*)\}", r"\1", body)
    body = re.sub(r"\\[,; ]|~", "", body)

    yr_max = 2000 + 35
    unmatched: Dict[int, List[str]] = {}

    for pat in ENTITY_COUNT_PATTERNS:
        for m in pat.finditer(body):
            raw_num = m.group(1)
            nval = int(raw_num.replace(",", ""))
            if nval < 10:
                continue
            if 1990 <= nval <= yr_max:
                continue
            pre_ctx = body[max(0, m.start() - 16) : m.start()]
            if ENTITY_FILTER_PREFIX_RE.search(pre_ctx) or ENTITY_REF_PREFIX_RE.search(pre_ctx):
                continue
            post_num = body[m.end(1) : min(len(body), m.end(1) + 8)]
            if ENTITY_POST_NUM_EXCLUDE_RE.match(post_num):
                continue
            tail = m.group(2) or ""
            # Interval/window endpoints naturally equal 2 * N_intervals
            if "端点" in tail and (nval % 2 == 0) and ((nval // 2) in pool):
                continue

            stats["entity_counts_checked"] += 1
            if nval not in pool:
                snip = re.sub(r"\s+", " ", m.group(0)).strip()
                lst = unmatched.setdefault(nval, [])
                if snip not in lst:
                    lst.append(snip)

    stats["entity_counts_unledgered"] = len(unmatched)
    for nval, snips in sorted(unmatched.items()):
        msg = (
            f"UNLEDGERED_ENTITY_COUNT: Body prose claims total entity count `{nval}` "
            f"({'; '.join(repr(s) for s in snips[:3])}), which is absent from "
            f"verified_ledger.json and all 04_code/ exported JSON/CSV/table summary outputs "
            f"(verify count from code and record it in verified_ledger.json)."
        )
        if has_ledger:
            errors.append(msg)
        else:
            warnings.append(msg)

    return errors, warnings, stats


def probe_stale_result_timestamps(
    project_dir: Union[str, pathlib.Path],
    *,
    ledger_path: Optional[Union[str, pathlib.Path]] = None,
    threshold_sec: float = 120.0,
) -> Tuple[List[str], List[str], Dict[str, Any]]:
    """Probe 7: Warn when 04_code/src/*.py (excluding plot_*.py) is strictly newer than
    verified_ledger.json or 04_code/results/*.csv by more than threshold_sec seconds."""
    errors: List[str] = []
    warnings: List[str] = []
    root = pathlib.Path(project_dir).resolve()
    stats: Dict[str, Any] = {
        "stale_timestamp_checked": False,
        "stale_targets": [],
    }

    src_dir = root / "04_code" / "src"
    if not src_dir.is_dir():
        return errors, warnings, stats

    solver_pys: List[pathlib.Path] = []
    for p in sorted(src_dir.rglob("*.py")):
        if not p.is_file():
            continue
        rel_parts = p.relative_to(src_dir).parts
        if any(part in SKIP_CODE_DIRS for part in rel_parts[:-1]):
            continue
        if p.name.lower().startswith("plot_"):
            continue
        solver_pys.append(p)
    if not solver_pys:
        return errors, warnings, stats

    try:
        newest_py = max(solver_pys, key=lambda p: p.stat().st_mtime)
        newest_py_mtime = newest_py.stat().st_mtime
    except OSError:
        return errors, warnings, stats

    newest_py_rel = str(newest_py.relative_to(root)).replace("\\", "/")
    stats["stale_timestamp_checked"] = True
    stats["newest_solver_script"] = newest_py_rel

    stale_items: List[str] = []

    lp = pathlib.Path(ledger_path).resolve() if ledger_path else (root / "verified_ledger.json")
    if lp.is_file():
        try:
            lag = newest_py_mtime - lp.stat().st_mtime
            if lag > threshold_sec:
                stale_items.append(f"{lp.name} (older by {int(round(lag))}s)")
        except OSError:
            pass

    res_dir = root / "04_code" / "results"
    if res_dir.is_dir():
        csv_files = [p for p in sorted(res_dir.glob("*.csv")) if p.is_file()]
        if csv_files:
            try:
                newest_csv = max(csv_files, key=lambda p: p.stat().st_mtime)
                lag = newest_py_mtime - newest_csv.stat().st_mtime
                if lag > threshold_sec:
                    csv_rel = str(newest_csv.relative_to(root)).replace("\\", "/")
                    stale_items.append(f"{csv_rel} (latest CSV older by {int(round(lag))}s)")
            except OSError:
                pass

    stats["stale_targets"] = stale_items
    if stale_items:
        warnings.append(
            f"STALE_RESULT_TIMESTAMPS: Solver source `{newest_py_rel}` was modified more than "
            f"{int(threshold_sec)}s after persisted output(s) [{'; '.join(stale_items)}]; "
            f"re-run solvers so verified_ledger.json and 04_code/results/*.csv stay strictly synced with source code."
        )

    return errors, warnings, stats


# ---------------------------------------------------------------------------
# Probe 8: Hardcoded Zero-Violation & Escaped Zero Dual-Bound CSV Guards
# ---------------------------------------------------------------------------

def _is_hardcoded_zero_expr(node: ast.AST) -> bool:
    """Return True iff AST node is a literal numeric zero (0, 0.0, int(0), float(0)), excluding bool."""
    if isinstance(node, ast.Constant):
        return (
            not isinstance(node.value, bool)
            and isinstance(node.value, (int, float))
            and node.value == 0
        )
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        return _is_hardcoded_zero_expr(node.operand)
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in ("int", "float")
        and len(node.args) == 1
        and not node.keywords
    ):
        return _is_hardcoded_zero_expr(node.args[0])
    return False


def _is_empty_input_guard_test(test: ast.AST) -> bool:
    """Detect simple emptiness early-return guards like `if not items:` or `if len(x) == 0:`."""
    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
        return True
    if isinstance(test, ast.Compare) and len(test.ops) == 1 and len(test.comparators) == 1:
        op = test.ops[0]
        if isinstance(op, (ast.Eq, ast.LtE)):
            if _is_hardcoded_zero_expr(test.comparators[0]):
                lhs = test.left
                if isinstance(lhs, ast.Call) and isinstance(lhs.func, ast.Name) and lhs.func.id == "len":
                    return True
                if isinstance(lhs, ast.Attribute) and lhs.attr == "size":
                    return True
                if isinstance(lhs, ast.Name) and lhs.id.lower() in {"n", "m", "count", "cnt", "size", "length", "n_items", "n_rows"}:
                    return True
    return False


def _collect_scope_mutations(
    stmts: Sequence[ast.stmt],
) -> Tuple[Set[Tuple[str, str]], Set[Tuple[str, str]], bool]:
    """Collect mutated (var, key) subscripts, (var, attr) attributes, and MC/validation cues in a scope."""
    mut_keys: Set[Tuple[str, str]] = set()
    mut_attrs: Set[Tuple[str, str]] = set()
    has_cue = False

    def _visit(node: ast.AST) -> None:
        nonlocal has_cue
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return
        if isinstance(node, ast.Name) and MC_OR_VALIDATION_CUE_RE.search(node.id):
            has_cue = True
        elif isinstance(node, ast.Attribute) and MC_OR_VALIDATION_CUE_RE.search(node.attr):
            has_cue = True
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and "integrity_manifest" in node.value:
            has_cue = True

        targets: List[ast.AST] = []
        if isinstance(node, ast.Assign):
            targets = list(node.targets)
        elif isinstance(node, (ast.AugAssign, ast.AnnAssign)) and node.target is not None:
            targets = [node.target]

        for tgt in targets:
            if (
                isinstance(tgt, ast.Subscript)
                and isinstance(tgt.value, ast.Name)
                and isinstance(tgt.slice, ast.Constant)
                and isinstance(tgt.slice.value, str)
            ):
                mut_keys.add((tgt.value.id, tgt.slice.value))
            elif isinstance(tgt, ast.Attribute) and isinstance(tgt.value, ast.Name):
                mut_attrs.add((tgt.value.id, tgt.attr))

        for ch in ast.iter_child_nodes(node):
            _visit(ch)

    for st in stmts:
        _visit(st)
    return mut_keys, mut_attrs, has_cue


def probe_hardcoded_zero_violations(
    project_dir: pathlib.Path,
    modules: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Tuple[List[str], List[str], Dict[str, Any]]:
    """Probe 8a: Block violation/out-of-bounds counter keys hardcoded to literal 0 in dicts/kwargs."""
    errors: List[str] = []
    warnings: List[str] = []
    if modules is None:
        modules, pwarns = _parse_code_modules(project_dir)
        warnings.extend(pwarns)

    stats: Dict[str, Any] = {
        "hardcoded_zero_violations_scanned_files": len(modules),
        "hardcoded_zero_violations_found": 0,
    }
    if not modules:
        return errors, warnings, stats

    seen_hits: Set[Tuple[str, int, str]] = set()

    for _, info in modules.items():
        tree = info["tree"]
        rel = info["rel"]

        scopes: List[Tuple[str, List[ast.stmt], bool]] = []
        top_stmts = [
            st for st in tree.body if not isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]
        if top_stmts:
            scopes.append(("<module>", top_stmts, False))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                fn_cue = bool(MC_OR_VALIDATION_CUE_RE.search(node.name))
                for arg in list(node.args.posonlyargs) + list(node.args.args) + list(node.args.kwonlyargs):
                    if MC_OR_VALIDATION_CUE_RE.search(arg.arg):
                        fn_cue = True
                scopes.append((f"{node.name}()", list(node.body), fn_cue))

        for scope_name, stmts, fn_name_cue in scopes:
            mut_keys, mut_attrs, body_cue = _collect_scope_mutations(stmts)
            has_mc_cue = fn_name_cue or body_cue

            def _scan_expr(
                expr: ast.AST,
                *,
                ctx_label: str,
                assigned_var: Optional[str] = None,
                in_empty_guard: bool = False,
            ) -> None:
                if isinstance(expr, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    return
                if isinstance(expr, ast.Dict):
                    for k_node, v_node in zip(expr.keys, expr.values):
                        if (
                            isinstance(k_node, ast.Constant)
                            and isinstance(k_node.value, str)
                            and VIOLATION_KEY_RE.search(k_node.value)
                            and _is_hardcoded_zero_expr(v_node)
                        ):
                            key_s = k_node.value
                            if in_empty_guard:
                                continue
                            if assigned_var is not None and (assigned_var, key_s) in mut_keys:
                                continue
                            ln = getattr(v_node, "lineno", getattr(expr, "lineno", 0))
                            hkey = (rel, ln, key_s)
                            if hkey not in seen_hits:
                                seen_hits.add(hkey)
                                stats["hardcoded_zero_violations_found"] += 1
                                cue_note = " in MC/validation scope" if has_mc_cue else ""
                                errors.append(
                                    f"HARDCODED_ZERO_VIOLATION: {rel}:{ln} in {scope_name} hardcodes "
                                    f"`{key_s!r}: 0` inside {ctx_label}{cue_note} instead of computing a "
                                    f"dynamic violation count (e.g., `int(np.sum(...))` or local variable)."
                                )
                        if v_node is not None:
                            _scan_expr(
                                v_node,
                                ctx_label=ctx_label,
                                assigned_var=None,
                                in_empty_guard=in_empty_guard,
                            )
                    return

                if isinstance(expr, ast.Call):
                    call_name = ""
                    if isinstance(expr.func, ast.Name):
                        call_name = expr.func.id
                    elif isinstance(expr.func, ast.Attribute):
                        call_name = expr.func.attr
                    child_ctx = ctx_label
                    if call_name in ("record_integrity_check", "dumps", "dump", "write_text"):
                        child_ctx = f"`{call_name}(...)`"
                    for kw in expr.keywords:
                        if kw.arg and VIOLATION_KEY_RE.search(kw.arg) and _is_hardcoded_zero_expr(kw.value):
                            if not in_empty_guard:
                                is_mut_init = (
                                    assigned_var is not None
                                    and (
                                        (assigned_var, kw.arg) in mut_attrs
                                        or (assigned_var, kw.arg) in mut_keys
                                    )
                                )
                                if not is_mut_init:
                                    ln = getattr(kw.value, "lineno", getattr(expr, "lineno", 0))
                                    hkey = (rel, ln, kw.arg)
                                    if hkey not in seen_hits:
                                        seen_hits.add(hkey)
                                        stats["hardcoded_zero_violations_found"] += 1
                                        cue_note = " in MC/validation scope" if has_mc_cue else ""
                                        errors.append(
                                            f"HARDCODED_ZERO_VIOLATION: {rel}:{ln} in {scope_name} hardcodes "
                                            f"`{kw.arg}=0` in {child_ctx}{cue_note} instead of passing a "
                                            f"dynamically computed violation count."
                                        )
                        _scan_expr(
                            kw.value,
                            ctx_label=child_ctx,
                            assigned_var=None,
                            in_empty_guard=in_empty_guard,
                        )
                    for arg_n in expr.args:
                        _scan_expr(
                            arg_n,
                            ctx_label=child_ctx,
                            assigned_var=None,
                            in_empty_guard=in_empty_guard,
                        )
                    return

                for ch in ast.iter_child_nodes(expr):
                    _scan_expr(
                        ch,
                        ctx_label=ctx_label,
                        assigned_var=None,
                        in_empty_guard=in_empty_guard,
                    )

            def _scan_stmts(stmt_list: Sequence[ast.stmt], in_empty_guard: bool = False) -> None:
                for st in stmt_list:
                    if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                        continue
                    if isinstance(st, ast.Return) and st.value is not None:
                        _scan_expr(st.value, ctx_label="return dict", in_empty_guard=in_empty_guard)
                    elif isinstance(st, ast.Assign):
                        avar = (
                            st.targets[0].id
                            if len(st.targets) == 1 and isinstance(st.targets[0], ast.Name)
                            else None
                        )
                        c_lbl = f"dict `{avar}`" if avar else "dict literal"
                        _scan_expr(st.value, ctx_label=c_lbl, assigned_var=avar, in_empty_guard=in_empty_guard)
                    elif isinstance(st, ast.AnnAssign) and st.value is not None:
                        avar = st.target.id if isinstance(st.target, ast.Name) else None
                        c_lbl = f"dict `{avar}`" if avar else "dict literal"
                        _scan_expr(st.value, ctx_label=c_lbl, assigned_var=avar, in_empty_guard=in_empty_guard)
                    elif isinstance(st, ast.Expr):
                        _scan_expr(st.value, ctx_label="call expression", in_empty_guard=in_empty_guard)
                    elif isinstance(st, ast.If):
                        guard_flag = in_empty_guard or _is_empty_input_guard_test(st.test)
                        _scan_stmts(st.body, in_empty_guard=guard_flag)
                        _scan_stmts(st.orelse, in_empty_guard=in_empty_guard)
                    elif isinstance(st, (ast.For, ast.AsyncFor, ast.While)):
                        _scan_stmts(st.body, in_empty_guard=in_empty_guard)
                        _scan_stmts(st.orelse, in_empty_guard=in_empty_guard)
                    elif isinstance(st, (ast.With, ast.AsyncWith)):
                        _scan_stmts(st.body, in_empty_guard=in_empty_guard)
                    elif isinstance(st, ast.Try):
                        _scan_stmts(st.body, in_empty_guard=in_empty_guard)
                        for hdl in st.handlers:
                            _scan_stmts(hdl.body, in_empty_guard=in_empty_guard)
                        _scan_stmts(st.orelse, in_empty_guard=in_empty_guard)
                        _scan_stmts(st.finalbody, in_empty_guard=in_empty_guard)

            _scan_stmts(stmts, in_empty_guard=False)

    return errors, warnings, stats


def _try_parse_csv_float(cell: str) -> Optional[float]:
    s = cell.strip().replace(",", "")
    if not s:
        return None
    try:
        v = float(s)
        return v if math.isfinite(v) else None
    except ValueError:
        return None


def probe_zero_dual_bound_csv(
    project_dir: pathlib.Path,
) -> Tuple[List[str], List[str], Dict[str, Any]]:
    """Probe 8b: Catch exact 0.0 dual lower-bound rows when sibling rows & paired primal obj are > 1e-4."""
    errors: List[str] = []
    warnings: List[str] = []
    stats: Dict[str, Any] = {
        "dual_bound_csvs_scanned": 0,
        "zero_dual_bound_hits": 0,
    }

    csv_files: List[pathlib.Path] = []
    seen_paths: Set[pathlib.Path] = set()
    for sub in ("outputs", "results"):
        d = project_dir / "04_code" / sub
        if not d.is_dir():
            continue
        for cf in sorted(d.rglob("*.csv")):
            if not cf.is_file():
                continue
            if "drafts" in cf.relative_to(d).parts:
                continue
            rcf = cf.resolve()
            if rcf not in seen_paths:
                seen_paths.add(rcf)
                csv_files.append(cf)

    stats["dual_bound_csvs_scanned"] = len(csv_files)

    for cf in csv_files:
        try:
            rows: List[List[str]] = []
            with cf.open("r", encoding="utf-8-sig", errors="ignore", newline="") as fh:
                for ri, row in enumerate(csv.reader(fh)):
                    if ri > 5000:
                        break
                    if any(c.strip() for c in row):
                        rows.append(row)
        except OSError:
            continue

        if len(rows) < 4:
            continue

        hdr = [c.strip() for c in rows[0]]
        data_rows = rows[1:]
        ncols = len(hdr)
        rel = str(cf.relative_to(project_dir)).replace("\\", "/")

        col_nums: List[List[Optional[float]]] = []
        for ci in range(ncols):
            col_nums.append([
                _try_parse_csv_float(r[ci]) if ci < len(r) else None
                for r in data_rows
            ])

        for ci, db_hdr in enumerate(hdr):
            if not db_hdr or not DUAL_BOUND_COL_RE.search(db_hdr):
                continue
            if NON_DUAL_LOWER_BOUND_RE.search(db_hdr):
                continue

            db_vals = col_nums[ci]
            pos_idx = [ri for ri, v in enumerate(db_vals) if v is not None and v > 1e-4]
            zero_idx = [ri for ri, v in enumerate(db_vals) if v is not None and abs(v) <= 1e-12]
            if len(pos_idx) < 2 or not zero_idx:
                continue

            db_tokens = {
                tok.lower()
                for tok in re.findall(r"[A-Za-z0-9]+", db_hdr)
                if tok.lower() not in DUAL_GENERIC_TOKENS
            }
            is_explicit_dual = bool(EXPLICIT_DUAL_BOUND_COL_RE.search(db_hdr))

            tier1: List[int] = []
            tier2: List[int] = []
            tier3: List[int] = []
            for oj, ohdr in enumerate(hdr):
                if oj == ci or not ohdr or CSV_ID_COL_RE.match(ohdr):
                    continue
                ovals = col_nums[oj]
                paired_pos = [
                    (ovals[ri], db_vals[ri])
                    for ri in pos_idx
                    if ovals[ri] is not None and db_vals[ri] is not None
                ]
                if len(paired_pos) < 2:
                    continue
                n_ge = sum(1 for ov, dv in paired_pos if (ov + 1e-5) >= dv)
                obeys_order = (n_ge == len(paired_pos))
                mostly_ge = (n_ge * 5 >= len(paired_pos) * 4)
                otokens = {tok.lower() for tok in re.findall(r"[A-Za-z0-9]+", ohdr)}
                shares_domain = bool(db_tokens and (db_tokens & otokens))
                is_obj_name = bool(PRIMAL_OBJ_COL_RE.search(ohdr))

                if shares_domain and (is_obj_name or obeys_order):
                    tier1.append(oj)
                elif is_obj_name and mostly_ge:
                    tier2.append(oj)
                elif is_explicit_dual and (is_obj_name or obeys_order):
                    tier3.append(oj)

            obj_cols = tier1 or tier2 or tier3
            if not obj_cols:
                continue

            bad_rows: List[str] = []
            for ri in zero_idx:
                matched_obj: Optional[Tuple[str, float]] = None
                for oj in obj_cols:
                    ov = col_nums[oj][ri]
                    if ov is not None and ov > 1e-4:
                        matched_obj = (hdr[oj], ov)
                        break
                if matched_obj is None:
                    continue
                row_tag = f"{hdr[0]}={data_rows[ri][0].strip()}" if data_rows[ri] else f"row#{ri + 2}"
                bad_rows.append(
                    f"row {ri + 2} ({row_tag}, {matched_obj[0]}={matched_obj[1]:.6g}, {db_hdr}=0.0)"
                )

            if bad_rows:
                stats["zero_dual_bound_hits"] += len(bad_rows)
                errors.append(
                    f"ZERO_DUAL_BOUND_CSV: {rel} column '{db_hdr}' has exact 0.0 on {len(bad_rows)} row(s) "
                    f"whose paired primal objective is strictly positive (>1e-4) while {len(pos_idx)} sibling "
                    f"row(s) report positive dual bounds: {'; '.join(bad_rows[:4])} "
                    f"(check solver node/time-limit dual bound aggregation)."
                )

    return errors, warnings, stats


# ---------------------------------------------------------------------------
# Unified Orchestrator & CLI
# ---------------------------------------------------------------------------

def verify_modeling_integrity(
    project_dir: Union[str, pathlib.Path],
    tex_path: Optional[Union[str, pathlib.Path]] = None,
    require_manifest: bool = False,
    probes: Optional[Sequence[str]] = None,
    ledger_path: Optional[Union[str, pathlib.Path]] = None,
) -> Dict[str, Any]:
    """Run all (or selected) end-to-end modeling integrity probes on a CUMCM project.

    Args:
        project_dir: Root directory of the CUMCM modeling workspace.
        tex_path: Optional explicit path to main .tex file (defaults to <project_dir>/main.tex).
        require_manifest: If True, missing 04_code/integrity_manifest.json is reported as ERROR.
        probes: Optional subset of ('callgraph', 'ablation', 'uncertainty', 'counts', 'manifest', 'entity_counts', 'timestamps', 'zero_violations', 'dual_bounds').
        ledger_path: Optional explicit path to verified_ledger.json.

    Returns:
        Dict containing 'errors', 'warnings', 'stats', and per-probe results in 'probes'.
    """
    root = pathlib.Path(project_dir).resolve()
    tp = pathlib.Path(tex_path).resolve() if tex_path else (root / "main.tex")
    selected = (
        set(probes)
        if probes
        else {
            "callgraph",
            "ablation",
            "uncertainty",
            "counts",
            "manifest",
            "entity_counts",
            "timestamps",
            "zero_violations",
            "dual_bounds",
        }
    )

    errors: List[str] = []
    warnings: List[str] = []
    stats: Dict[str, Any] = {"project_dir": str(root)}
    probe_out: Dict[str, Dict[str, Any]] = {}

    if not root.is_dir():
        return {
            "errors": [f"PROJECT_DIR_MISSING: Project directory '{root}' does not exist."],
            "warnings": [],
            "stats": stats,
            "probes": probe_out,
        }

    modules: Optional[Dict[str, Dict[str, Any]]] = None
    if selected & {"callgraph", "ablation", "zero_violations"}:
        modules, parse_warns = _parse_code_modules(root)
        warnings.extend(parse_warns)

    tables: Optional[List[Dict[str, Any]]] = None
    main_clean: Optional[str] = None
    if selected & {"uncertainty", "counts", "entity_counts"}:
        tables, main_clean = _load_all_project_tables(root, tex_path=tp)

    if "callgraph" in selected:
        e, w, s = probe_ast_callgraph_and_windows(root, modules=modules)
        errors.extend(e)
        warnings.extend(w)
        stats.update(s)
        probe_out["callgraph"] = {"errors": e, "warnings": w, "stats": s}

    if "ablation" in selected:
        e, w, s = probe_ablation_coupled_gates(root, modules=modules)
        errors.extend(e)
        warnings.extend(w)
        stats.update(s)
        probe_out["ablation"] = {"errors": e, "warnings": w, "stats": s}

    if "uncertainty" in selected:
        e, w, s = probe_copied_uncertainties(root, tex_path=tp, tables=tables)
        errors.extend(e)
        warnings.extend(w)
        stats.update(s)
        probe_out["uncertainty"] = {"errors": e, "warnings": w, "stats": s}

    detail_snapshots: Optional[List[Dict[str, Any]]] = None
    if "counts" in selected:
        e, w, s = probe_table_text_counts(root, tex_path=tp, tables=tables, main_clean=main_clean)
        errors.extend(e)
        warnings.extend(w)
        detail_snapshots = s.pop("detail_table_count_snapshots", None)
        stats.update(s)
        probe_out["counts"] = {"errors": e, "warnings": w, "stats": s}

    if "manifest" in selected:
        e, w, s = probe_integrity_manifest(
            root,
            require_manifest=require_manifest,
            detail_table_counts=detail_snapshots,
        )
        errors.extend(e)
        warnings.extend(w)
        stats.update(s)
        probe_out["manifest"] = {"errors": e, "warnings": w, "stats": s}

    if "entity_counts" in selected:
        e, w, s = audit_unledgered_entity_counts(
            root,
            tex_text=main_clean,
            tex_path=tp,
            ledger_path=ledger_path,
        )
        errors.extend(e)
        warnings.extend(w)
        stats.update(s)
        probe_out["entity_counts"] = {"errors": e, "warnings": w, "stats": s}

    if "timestamps" in selected:
        e, w, s = probe_stale_result_timestamps(root, ledger_path=ledger_path)
        errors.extend(e)
        warnings.extend(w)
        stats.update(s)
        probe_out["timestamps"] = {"errors": e, "warnings": w, "stats": s}

    if "zero_violations" in selected:
        e, w, s = probe_hardcoded_zero_violations(root, modules=modules)
        errors.extend(e)
        warnings.extend(w)
        stats.update(s)
        probe_out["zero_violations"] = {"errors": e, "warnings": w, "stats": s}

    if "dual_bounds" in selected:
        e, w, s = probe_zero_dual_bound_csv(root)
        errors.extend(e)
        warnings.extend(w)
        stats.update(s)
        probe_out["dual_bounds"] = {"errors": e, "warnings": w, "stats": s}

    return {
        "errors": errors,
        "warnings": warnings,
        "stats": stats,
        "probes": probe_out,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Verify end-to-end modeling code, table, prose, uncertainty, and manifest integrity."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_ver = sub.add_parser("verify", help="Run all 8 modeling integrity probes on a project directory.")
    p_ver.add_argument("project_dir", help="CUMCM project root directory.")
    p_ver.add_argument("--tex", default="", help="Optional explicit path to main .tex file.")
    p_ver.add_argument("--ledger", default="", help="Optional explicit path to verified_ledger.json.")
    p_ver.add_argument(
        "--require-manifest",
        action="store_true",
        help="Treat missing 04_code/integrity_manifest.json as a hard ERROR.",
    )
    p_ver.add_argument(
        "--probes",
        default="",
        help="Optional comma-separated subset of probes: callgraph,ablation,uncertainty,counts,manifest,entity_counts,timestamps,zero_violations,dual_bounds.",
    )
    p_ver.add_argument("--json", action="store_true", help="Output full machine-readable JSON report.")

    p_rec = sub.add_parser("record", help="Record a Stage-4 self-check item into 04_code/integrity_manifest.json.")
    p_rec.add_argument("project_dir", help="CUMCM project root directory.")
    p_rec.add_argument(
        "--check",
        required=True,
        help=f"Check name (recommended canonical keys: {', '.join(CANONICAL_INTEGRITY_CHECKS)}).",
    )
    grp = p_rec.add_mutually_exclusive_group(required=True)
    grp.add_argument("--passed", action="store_true", help="Mark check as passed (true).")
    grp.add_argument("--failed", action="store_true", help="Mark check as failed (false).")
    p_rec.add_argument("--source-script", default="", help="Relative path of the script that executed the check.")
    p_rec.add_argument("--details", default="", help="Optional JSON object string with quantitative evidence.")
    p_rec.add_argument("--notes", default="", help="Optional concise explanation.")

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    # Ergonomic shorthand: allow `verify_modeling_integrity.py <project_dir> [...]`
    if raw_argv and raw_argv[0] not in ("verify", "record", "-h", "--help"):
        raw_argv = ["verify"] + raw_argv

    parser = _build_parser()
    args = parser.parse_args(raw_argv)

    if args.command == "record":
        details_obj: Optional[Dict[str, Any]] = None
        if args.details.strip():
            try:
                parsed = json.loads(args.details)
            except Exception as exc:
                print(f"ERROR: Invalid JSON for --details: {exc}", file=sys.stderr)
                return 2
            if not isinstance(parsed, dict):
                print("ERROR: --details must be a JSON object.", file=sys.stderr)
                return 2
            details_obj = parsed
        entry = record_integrity_check(
            project_dir=args.project_dir,
            check_name=args.check,
            passed=bool(args.passed),
            details=details_obj,
            source_script=args.source_script,
            notes=args.notes,
        )
        print(
            f"Recorded integrity check '{args.check}' (passed={entry['passed']}) "
            f"-> {pathlib.Path(args.project_dir).resolve() / '04_code' / 'integrity_manifest.json'}"
        )
        return 0

    if args.command == "verify":
        probe_list = [p.strip() for p in args.probes.split(",") if p.strip()] if args.probes else None
        res = verify_modeling_integrity(
            project_dir=args.project_dir,
            tex_path=args.tex or None,
            require_manifest=args.require_manifest,
            probes=probe_list,
            ledger_path=args.ledger or None,
        )
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            errs = res["errors"]
            warns = res["warnings"]
            st = res["stats"]
            print("=" * 64)
            print(f"CUMCM MODELING INTEGRITY REPORT: {pathlib.Path(args.project_dir).resolve().name}")
            print(
                f"Scanned: py={st.get('scanned_py_files', 0)} | funcs={st.get('functions_scanned', 0)} | "
                f"tables={st.get('tables_scanned', 0)} | detail_status_tabs={st.get('detail_status_tables', 0)} | "
                f"manifest={'present' if st.get('manifest_present') else 'absent'}"
            )
            print(f"Errors: {len(errs)} | Warnings: {len(warns)}")
            print("=" * 64)
            for e in errs:
                print(f"  [ERROR] {e}")
            for w in warns:
                print(f"  [WARN]  {w}")
        return 1 if res["errors"] else 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
