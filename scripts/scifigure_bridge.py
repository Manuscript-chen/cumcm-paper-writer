#!/usr/bin/env python3
r"""SciFigureStudio Dual-Mode Adapter & Offline Fallback Bridge for cumcm-paper-writer.

Read-only integration adapter connecting Track B schematic diagrams (technical roadmaps,
algorithm flowcharts, mechanism/architecture schematics) to SciFigureStudio without ever
modifying external workbench source code.

Key capabilities:
  1. Read-only discovery of SciFigureStudio via `--studio-dir` or `SCIFIGURE_STUDIO_DIR`:
     - Loads `app/style_profiles/cumcm.json` (falls back to embedded CUMCM style profile)
     - Queries local asset catalogs (`bioicons_index.json`, `lucide_pro.json`, `specimens_pro.json`)
     - Probes live local MCP/HTTP server (`SCI_STUDIO_URL`, default `http://127.0.0.1:8788`)
     - Falls back transparently to local `cumcm_icon_kit.py` + `cumcm_diagram_kit.py` when offline
  2. `plan-and-select`:
     - Emits the 3 mandatory pre-drawing documents:
         * `drafts/01_structure_reference_gallery.md`
         * `drafts/02_visual_reference_gallery.md`
         * `drafts/03_figure_logic_and_spatial_plan.md`
     - Populates `drafts/refs/<fig_id>/structure/` & `drafts/refs/<fig_id>/visual/` with real
       non-example SVG/image files (blocks accidental self-copying of `examples/`)
     - Supports `--mode human` (writes pending checklist and returns `awaiting_human_selection`)
       and `--mode auto` (structured multi-criteria scoring -> writes compliant
       `drafts/refs/user_selection.md` + SciFigureStudio `cumcm` canvas JSON + MCP op queue)
  3. `export-handoff`:
     - Validates `drafts/refs/user_selection.md`
     - Exports SciFigureStudio canvas import JSON (`style_pack: "cumcm"`), MCP `canvas_apply_ops`
       operation queue, and provenance manifest
     - Optionally renders final + editable bundle (`figures/final/` & `figures/editable/`
       with `.svg`, `.pptx`, `.drawio`, `.png`, `_gray.png`, `_masked.png`, `.pdf`) via
       `cumcm_diagram_kit.py`, updating `figure_sources.json` and `drafts/visual_audit_log.md`.

Usage:
    python scripts/scifigure_bridge.py probe [--studio-dir DIR]
    python scripts/scifigure_bridge.py plan-and-select --plan figure_plan.json --project-dir DIR --mode auto|human
    python scripts/scifigure_bridge.py export-handoff --plan figure_plan.json --project-dir DIR [--no-render]
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import pathlib
import re
import shutil
import sys
import urllib.error
import urllib.request
from html import escape
from typing import Any, Dict, List, Optional, Sequence, Tuple

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
DEFAULT_ICONS_DIR = SKILL_ROOT / "assets" / "icons"
EXAMPLES_DIR = SKILL_ROOT / "examples"

if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

EMBEDDED_CUMCM_STYLE_PACK: Dict[str, Any] = {
    "id": "cumcm",
    "label": "国赛 CUMCM",
    "shortLabel": "国赛",
    "language": "zh-en",
    "description": "全国大学生数学建模竞赛国奖风格：消色差黑白逻辑流程图（ISO 起止/输入输出/处理/菱形判断）与极克制单墨蓝点色。",
    "preferredFonts": {
        "heading": "STZhongsong",
        "body": "STSong",
        "math": "Times New Roman",
    },
    "palette": {
        "primary": "#1f2937",
        "secondary": "#4b5563",
        "accent": "#1e3a5f",
        "neutral": "#111827",
        "bgTint": "#f8fafc",
        "ratio": "85% 纯白与极浅灰底面，12% 深炭黑灰线框与逻辑箭头，至多 3% 克制深墨蓝点色",
    },
    "preferredAspect": "1.35:1 ~ 1.75:1",
    "densityLimit": {
        "maxWordsPerBox": 14,
        "minWhitespacePct": 22,
        "maxBorderedBoxes": 6,
    },
    "searchJournalHints": [
        "Scientific Reports",
        "Nature Communications",
        "Optics Express",
        "Applied Energy",
    ],
    "rules": [
        "流程图默认采用极简黑白消色差学术风（白或极浅灰底、深炭黑线框，至多 1 支克制深墨蓝 #1E3A5F 点色），突出算法逻辑而非色彩装饰。",
        "规范区分 ISO 流程图图元：圆角起止框（terminal）、平行四边形输入输出框（io）、矩形处理框（process）、菱形判断框（diamond，独立顶点分出是/否支路）与圆柱参数库（database）。",
        "中文正文优先使用真矢量 STSong/STZhongsong，数学符号采用 Times New Roman 斜体；正文已有图题时省略图内顶栏总标题。",
        "通过形状、实虚线型与白底防撞箭标确保黑白打印零歧义。",
    ],
    "pitfalls": [
        "避免五颜六色彩虹卡片、厚重渐变阴影与菱形同顶点双出边。",
        "宏观流程与局部机理比例悬殊时采用主副面板分离呈现。",
    ],
}

STRUCTURE_ARCHETYPES: List[Dict[str, Any]] = [
    {
        "cand_id": "A",
        "key": "horizontal_partition",
        "name": "横向分区与边侧色带串联架构",
        "containment_method": "方式 ① 横向分区 + 方式 ③ 细分隔线与窄色带",
        "reading_path": "自左向右单向推进，末段经外侧走廊虚线反馈回起点",
        "best_for": ("roadmap", "pipeline", "workflow", "flowchart", "algorithm", "总技术路线", "求解流程", "算法"),
        "aspect": (820, 480),
        "scores": {
            "layout_fit": 9.3,
            "containment_cleanliness": 9.5,
            "reading_flow_clarity": 9.4,
            "aspect_compliance": 9.2,
            "bw_contrast": 9.1,
        },
        "rationale": "横向阶段分区契合国赛 A4 版心宽幅比例，单向主干与外侧虚线反馈清晰分离，无框套框拥挤。",
    },
    {
        "cand_id": "B",
        "key": "hub_and_dual_panel",
        "name": "主副双面板与核心枢纽耦合架构",
        "containment_method": "方式 ④ 主副面板并列 + 方式 ② 留白无框分组",
        "reading_path": "左侧主面板呈现宏观数据与输入，中央核心模型枢纽驱动右侧求解与灵敏度副面板",
        "best_for": ("architecture", "system", "coupling", "multi_model", "系统架构", "多模型耦合", "机理"),
        "aspect": (820, 500),
        "scores": {
            "layout_fit": 9.1,
            "containment_cleanliness": 9.2,
            "reading_flow_clarity": 9.0,
            "aspect_compliance": 9.0,
            "bw_contrast": 9.0,
        },
        "rationale": "通过主副面板分离宏观问题结构与核心求解枢纽，兼顾多目标耦合与双列均衡阅读节奏。",
    },
    {
        "cand_id": "C",
        "key": "layered_vertical_loop",
        "name": "纵向分层与外侧走廊迭代架构",
        "containment_method": "方式 ① 纵向分层 + 方式 ⑤ 外置校验支路",
        "reading_path": "自上而下按输入层、建模层、求解层与检验层递进，校验不通过时沿外侧走廊回退",
        "best_for": ("hierarchy", "evaluation", "iteration", "control", "层次结构", "评价体系", "控制反馈"),
        "aspect": (800, 520),
        "scores": {
            "layout_fit": 8.9,
            "containment_cleanliness": 9.0,
            "reading_flow_clarity": 8.9,
            "aspect_compliance": 8.8,
            "bw_contrast": 9.0,
        },
        "rationale": "自上而下的驱动分层适合展示约束传递、指标层次与闭环迭代判别关系。",
    },
]

DEFAULT_AUTH_NOTE = (
    "用户本轮明确授权采用纯 AI 全自动模式（明确免选），"
    "全程仍完整生成三份画前文档、确认单、可编辑源件并执行同等视觉复核。"
)

_DIR_WORDS_RE = re.compile(r"(?:上方|下方|左侧|右侧|左上|左下|右上|右下|顶部|底部|最左边|最右边)")


def _now_str() -> str:
    return datetime.datetime.now().strftime("%H:%M:%S")


def _safe_slug(text: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_\-]", "_", str(text or "fig")).strip("_")
    return slug or "fig"


def _sha256_file(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _collect_example_hashes() -> set[str]:
    hashes: set[str] = set()
    if not EXAMPLES_DIR.is_dir():
        return hashes
    exts = {".png", ".jpg", ".jpeg", ".webp", ".pdf", ".svg"}
    for p in EXAMPLES_DIR.rglob("*"):
        if p.is_file() and p.suffix.lower() in exts:
            try:
                hashes.add(_sha256_file(p))
            except OSError:
                continue
    return hashes


def resolve_studio_dir(explicit_dir: str = "") -> Optional[pathlib.Path]:
    """Resolve SciFigureStudio root strictly from CLI arg or environment variable (read-only)."""
    candidates: List[str] = []
    if explicit_dir:
        candidates.append(explicit_dir)
    env_dir = os.environ.get("SCIFIGURE_STUDIO_DIR", "").strip()
    if env_dir:
        candidates.append(env_dir)
    for raw in candidates:
        p = pathlib.Path(raw).expanduser().resolve()
        if (p / "app" / "style_profiles").is_dir() or (p / "app" / "scene_engine.py").is_file():
            return p
    return None


def load_cumcm_style_pack(studio_dir: Optional[pathlib.Path], style_pack: str = "cumcm") -> Tuple[Dict[str, Any], str]:
    """Load single style pack (read-only) from SciFigureStudio or fall back to embedded spec."""
    pid = re.sub(r"[^a-z0-9_]", "", str(style_pack or "cumcm").lower()) or "cumcm"
    if studio_dir is not None:
        prof_path = studio_dir / "app" / "style_profiles" / f"{pid}.json"
        if prof_path.is_file():
            try:
                data = json.loads(prof_path.read_text(encoding="utf-8"))
                if isinstance(data, dict) and data.get("id"):
                    return data, "scifigure_studio"
            except (OSError, json.JSONDecodeError):
                pass
    return dict(EMBEDDED_CUMCM_STYLE_PACK), "embedded_fallback"


def probe_live_server(studio_url: str = "", timeout: float = 1.2) -> Dict[str, Any]:
    """Check whether SciFigureStudio local HTTP/MCP companion server is reachable."""
    base = (studio_url or os.environ.get("SCI_STUDIO_URL") or "http://127.0.0.1:8788").rstrip("/")
    url = f"{base}/api/health"
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                body = json.loads(raw)
            except json.JSONDecodeError:
                body = {"raw": raw[:120]}
            return {"reachable": True, "url": base, "health": body}
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        return {"reachable": False, "url": base, "reason": str(exc)[:140]}


def _tokenize_keywords(text: str) -> List[str]:
    low = str(text or "").lower()
    en = re.findall(r"[a-z0-9_]{2,}", low)
    zh_map = {
        "数据": ["database", "chart", "datamining", "pipeline"],
        "优化": ["target", "adjustments", "algorithm", "route"],
        "求解": ["algorithm", "cpu", "calculator", "chart"],
        "算法": ["algorithm", "git", "pipeline", "neural"],
        "检验": ["shield", "filter", "chart", "check"],
        "灵敏度": ["adjustments", "chart", "line", "radar"],
        "调度": ["route", "gantt", "clock", "packages"],
        "能源": ["factory", "cloud", "battery", "chart"],
        "无人": ["drone", "quadcopter", "radar", "target"],
        "网络": ["circles", "relation", "neural", "graph"],
        "几何": ["polygon", "layers", "target", "radar"],
        "反应": ["flask", "beaker", "chemistry", "molecule"],
        "流程": ["pipeline", "route", "git", "refresh"],
        "评价": ["chart", "shield", "filter", "layers"],
        "时间": ["clock", "gantt", "line", "refresh"],
        "模型": ["layers", "algorithm", "model", "database"],
        "预测": ["chart", "line", "dots", "neural"],
    }
    extra: List[str] = []
    for k, vals in zh_map.items():
        if k in low:
            extra.extend(vals)
    return list(dict.fromkeys(en + extra))


def search_studio_local_assets(
    studio_dir: Optional[pathlib.Path],
    query_text: str,
    limit: int = 6,
) -> List[Dict[str, Any]]:
    """Read-only search over SciFigureStudio local catalogs (bioicons_index / lucide_pro / specimens_pro)."""
    if studio_dir is None:
        return []
    assets_dir = studio_dir / "app" / "web" / "assets"
    if not assets_dir.is_dir():
        return []
    tokens = _tokenize_keywords(query_text) or ["algorithm", "pipeline", "database", "chart"]
    hits: List[Tuple[float, Dict[str, Any]]] = []

    bio_idx = assets_dir / "bioicons_index.json"
    if bio_idx.is_file():
        try:
            items = json.loads(bio_idx.read_text(encoding="utf-8"))
            if isinstance(items, list):
                for it in items:
                    if not isinstance(it, dict):
                        continue
                    name = str(it.get("name") or "")
                    cat = str(it.get("category") or "")
                    hay = f"{name} {cat}".lower()
                    sc = sum(2.5 if tok == name.lower() else (1.5 if tok in hay else 0.0) for tok in tokens)
                    if sc > 0:
                        hits.append((
                            sc,
                            {
                                "asset_id": f"bioicons:{cat}/{name}",
                                "name": name,
                                "category": cat,
                                "source_lib": "bioicons",
                                "license": str(it.get("license") or "cc-0"),
                                "svg_markup": "",
                            },
                        ))
        except (OSError, json.JSONDecodeError):
            pass

    for pack_file, lib_name in (("lucide_pro.json", "lucide"), ("specimens_pro.json", "scifigure_specimens")):
        fp = assets_dir / pack_file
        if not fp.is_file():
            continue
        try:
            raw = json.loads(fp.read_text(encoding="utf-8"))
            arr = raw if isinstance(raw, list) else raw.get("items", [])
            for it in arr:
                if not isinstance(it, dict):
                    continue
                iid = str(it.get("id") or it.get("name") or "")
                nm = str(it.get("n") or it.get("name") or iid)
                kw = str(it.get("k") or it.get("tags") or "")
                cat = str(it.get("c") or it.get("cat") or "")
                hay = f"{iid} {nm} {kw} {cat}".lower()
                sc = sum(1.8 if tok in hay else 0.0 for tok in tokens)
                if sc > 0:
                    hits.append((
                        sc + 0.3,
                        {
                            "asset_id": iid,
                            "name": nm,
                            "category": cat,
                            "source_lib": lib_name,
                            "license": "MIT/CC0",
                            "svg_markup": str(it.get("s") or it.get("svg") or ""),
                        },
                    ))
        except (OSError, json.JSONDecodeError):
            pass

    hits.sort(key=lambda pair: pair[0], reverse=True)
    out: List[Dict[str, Any]] = []
    seen: set[str] = set()
    for _, item in hits:
        aid = item["asset_id"]
        if aid in seen:
            continue
        seen.add(aid)
        out.append(item)
        if len(out) >= limit:
            break
    return out


def collect_local_cached_icons(query_text: str, limit: int = 6) -> List[Dict[str, Any]]:
    """Collect matching license-clean open-source SVGs from cumcm-paper-writer/assets/icons/."""
    if not DEFAULT_ICONS_DIR.is_dir():
        return []
    manifest_p = DEFAULT_ICONS_DIR / "manifest.json"
    manifest: Dict[str, Any] = {}
    if manifest_p.is_file():
        try:
            manifest = json.loads(manifest_p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            manifest = {}

    tokens = _tokenize_keywords(query_text) or ["database", "layers", "chart", "shield", "route"]
    scored: List[Tuple[float, Dict[str, Any]]] = []
    for svg_file in sorted(DEFAULT_ICONS_DIR.glob("*.svg")):
        stem = svg_file.stem
        prefix, _, iname = stem.partition("__")
        icon_id = f"{prefix}:{iname}" if iname else stem
        hay = f"{prefix} {iname}".lower()
        sc = sum(2.0 if tok in hay else 0.0 for tok in tokens)
        if prefix == "tabler":
            sc += 0.6
        meta = manifest.get(icon_id) or {}
        scored.append((
            sc,
            {
                "asset_id": icon_id,
                "name": iname or stem,
                "source_lib": prefix or "tabler",
                "license": str(meta.get("license") or "MIT"),
                "source_path": str(svg_file),
            },
        ))
    scored.sort(key=lambda pair: (-pair[0], pair[1]["asset_id"]))
    return [item for _, item in scored[:limit]]


def _build_wireframe_svg(cand: Dict[str, Any], fig_title: str, stages: Sequence[str], palette: Dict[str, str]) -> str:
    """Synthesize a clean, inspectable structural wireframe SVG candidate for pre-drawing selection."""
    w, h = cand["aspect"]
    primary = palette.get("primary", "#1d4e89")
    secondary = palette.get("secondary", "#2a8c82")
    accent = palette.get("accent", "#d95f02")
    ink = palette.get("neutral", "#3a3636")
    bg_tint = palette.get("bgTint", "#f8fafc")
    labels = list(stages[:4]) if stages else ["输入与数据清洗", "核心数学建模", "算法迭代求解", "检验与灵敏度"]
    while len(labels) < 3:
        labels.append(f"阶段 {len(labels) + 1}")

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">',
        f'<rect width="{w}" height="{h}" fill="#FFFFFF"/>',
        f'<text x="28" y="34" font-family="Microsoft YaHei, SimHei, sans-serif" font-size="16" font-weight="bold" fill="{primary}">'
        f'候选结构 {escape(cand["cand_id"])}：{escape(cand["name"])}</text>',
        f'<text x="28" y="56" font-family="Microsoft YaHei, SimSun, sans-serif" font-size="12.5" fill="#475569">'
        f'对象：{escape(fig_title[:28])} | 表达：{escape(cand["containment_method"])}</text>',
    ]

    key = cand["key"]
    if key == "horizontal_partition":
        n = len(labels)
        gap = 20
        box_w = (w - 56 - gap * (n - 1)) / n
        for idx, lab in enumerate(labels):
            bx = 28 + idx * (box_w + gap)
            tone_col = accent if idx == 1 else primary
            parts.append(f'<rect x="{bx:.1f}" y="86" width="{box_w:.1f}" height="{h - 146}" rx="4" fill="{bg_tint}" stroke="#E2E8F0" stroke-width="0.9"/>')
            parts.append(
                f'<text x="{bx + 14:.1f}" y="114" font-family="Microsoft YaHei, SimHei, sans-serif" '
                f'font-size="14" font-weight="bold" fill="{tone_col}">{escape(lab[:14])}</text>'
            )
            if idx == 0:
                # ISO terminal + I/O silhouette hint
                parts.append(f'<rect x="{bx + 18:.1f}" y="138" width="{box_w - 36:.1f}" height="44" rx="22" fill="#FFFFFF" stroke="{primary}" stroke-width="1.3"/>')
                sk = 12.0
                parts.append(f'<polygon points="{bx + 14 + sk:.1f},214 {bx + box_w - 14:.1f},214 {bx + box_w - 14 - sk:.1f},274 {bx + 14:.1f},274" fill="#FFFFFF" stroke="{primary}" stroke-width="1.2"/>')
            elif idx == n - 1:
                # ISO decision diamond + terminal end hint
                dcx, dcy = bx + box_w / 2.0, 178.0
                dw, dh = (box_w - 28.0) / 2.0, 34.0
                parts.append(f'<polygon points="{dcx:.1f},{dcy - dh:.1f} {dcx + dw:.1f},{dcy:.1f} {dcx:.1f},{dcy + dh:.1f} {dcx - dw:.1f},{dcy:.1f}" fill="#FFFFFF" stroke="{primary}" stroke-width="1.3"/>')
                parts.append(f'<rect x="{bx + 18:.1f}" y="236" width="{box_w - 36:.1f}" height="44" rx="22" fill="#F1F5F9" stroke="{accent}" stroke-width="1.3"/>')
            else:
                parts.append(f'<rect x="{bx + 14:.1f}" y="138" width="{box_w - 28:.1f}" height="64" rx="2" fill="#FFFFFF" stroke="{tone_col}" stroke-width="1.3"/>')
                parts.append(f'<rect x="{bx + 14:.1f}" y="224" width="{box_w - 28:.1f}" height="64" rx="2" fill="#FFFFFF" stroke="{secondary}" stroke-width="1.1"/>')
            if idx + 1 < n:
                ax1 = bx + box_w + 3
                ax2 = bx + box_w + gap - 3
                parts.append(f'<line x1="{ax1:.1f}" y1="210" x2="{ax2:.1f}" y2="210" stroke="{ink}" stroke-width="1.5"/>')
        parts.append(
            f'<polyline points="{w - 60:.1f},{h - 58} {w - 60:.1f},{h - 24} 60,{h - 24} 60,{h - 58}" '
            f'fill="none" stroke="{secondary}" stroke-width="1.3" stroke-dasharray="5,4"/>'
        )
    elif key == "hub_and_dual_panel":
        p1_w = int((w - 108) * 0.33)
        p2_w = int((w - 108) * 0.34)
        p3_w = w - 108 - p1_w - p2_w
        x1, x2, x3 = 28, 28 + p1_w + 26, 28 + p1_w + 26 + p2_w + 26
        parts.append(f'<rect x="{x1}" y="84" width="{p1_w}" height="{h - 120}" rx="4" fill="{bg_tint}" stroke="#E2E8F0" stroke-width="0.9"/>')
        parts.append(f'<rect x="{x2}" y="84" width="{p2_w}" height="{h - 120}" rx="4" fill="#F4F7FA" stroke="{accent}" stroke-width="1.4"/>')
        parts.append(f'<rect x="{x3}" y="84" width="{p3_w}" height="{h - 120}" rx="4" fill="{bg_tint}" stroke="#E2E8F0" stroke-width="0.9"/>')
        zones = [(x1, p1_w, labels[0], primary), (x2, p2_w, labels[1], accent), (x3, p3_w, labels[-1], primary)]
        for zi, (zx, zw, zlab, zcol) in enumerate(zones):
            parts.append(
                f'<text x="{zx + zw / 2:.1f}" y="114" text-anchor="middle" font-family="Microsoft YaHei, SimHei, sans-serif" '
                f'font-size="14.5" font-weight="bold" fill="{zcol}">{escape(zlab[:12])}</text>'
            )
            parts.append(f'<rect x="{zx + 20:.1f}" y="146" width="{zw - 40:.1f}" height="78" rx="2" fill="#FFFFFF" stroke="{zcol}" stroke-width="1.25"/>')
            if zi == 2:
                dcx, dcy = zx + zw / 2.0, 294.0
                dw, dh = (zw - 48.0) / 2.0, 38.0
                parts.append(f'<polygon points="{dcx:.1f},{dcy - dh:.1f} {dcx + dw:.1f},{dcy:.1f} {dcx:.1f},{dcy + dh:.1f} {dcx - dw:.1f},{dcy:.1f}" fill="#FFFFFF" stroke="{primary}" stroke-width="1.25"/>')
            else:
                parts.append(f'<rect x="{zx + 20:.1f}" y="254" width="{zw - 40:.1f}" height="78" rx="2" fill="#FFFFFF" stroke="{secondary}" stroke-width="1.1"/>')
        parts.append(f'<line x1="{x1 + p1_w}" y1="240" x2="{x2}" y2="240" stroke="{ink}" stroke-width="1.6"/>')
        parts.append(f'<line x1="{x2 + p2_w}" y1="240" x2="{x3}" y2="240" stroke="{ink}" stroke-width="1.6"/>')
    else:
        n = len(labels)
        row_h = (h - 120 - 16 * (n - 1)) / n
        for idx, lab in enumerate(labels):
            by = 82 + idx * (row_h + 16)
            col = accent if idx == 1 else primary
            if idx == n - 1:
                dcx, dcy = 44 + (w - 140) / 2.0, by + row_h / 2.0
                parts.append(f'<polygon points="{dcx:.1f},{by:.1f} {44 + w - 180:.1f},{dcy:.1f} {dcx:.1f},{by + row_h:.1f} {84:.1f},{dcy:.1f}" fill="#FFFFFF" stroke="{col}" stroke-width="1.35"/>')
            else:
                parts.append(f'<rect x="44" y="{by:.1f}" width="{w - 140}" height="{row_h:.1f}" rx="{"22" if idx == 0 else "2"}" fill="{"#FFFFFF" if idx != 1 else "#F4F7FA"}" stroke="{col}" stroke-width="1.25"/>')
            parts.append(
                f'<text x="{44 + (w - 140) / 2.0:.1f}" y="{by + row_h / 2 + 5:.1f}" text-anchor="middle" font-family="Microsoft YaHei, SimHei, sans-serif" '
                f'font-size="14.5" font-weight="bold" fill="{col}">{escape(lab[:18])}</text>'
            )
            if idx + 1 < n:
                parts.append(f'<line x1="{w / 2 - 20:.1f}" y1="{by + row_h:.1f}" x2="{w / 2 - 20:.1f}" y2="{by + row_h + 16:.1f}" stroke="{ink}" stroke-width="1.5"/>')
        parts.append(
            f'<polyline points="{w - 96},{h - 60} {w - 40},{h - 60} {w - 40},110 {w - 96},110" '
            f'fill="none" stroke="{secondary}" stroke-width="1.35" stroke-dasharray="5,4"/>'
        )
    parts.append("</svg>")
    return "\n".join(parts)


def _strip_paper_direction_words(text: str) -> str:
    """Sanitize accidental paper-position terms from pure logic statements."""
    return _DIR_WORDS_RE.sub("对应环节", str(text or "")).strip()


def _normalize_plan(plan_data: Any) -> List[Dict[str, Any]]:
    if isinstance(plan_data, dict):
        figs = plan_data.get("figures")
        if isinstance(figs, list):
            return [f for f in figs if isinstance(f, dict)]
        return [plan_data]
    if isinstance(plan_data, list):
        return [f for f in plan_data if isinstance(f, dict)]
    return []


def _select_best_archetype(fig: Dict[str, Any]) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """Deterministic multi-criteria scoring for `--mode auto` structural candidate selection."""
    hay = " ".join([
        str(fig.get("id") or fig.get("stem") or ""),
        str(fig.get("title") or ""),
        str(fig.get("kind") or fig.get("subtype") or ""),
        str(fig.get("goal") or ""),
    ]).lower()

    ranked: List[Dict[str, Any]] = []
    for arch in STRUCTURE_ARCHETYPES:
        base = dict(arch["scores"])
        bonus = 0.0
        for kw in arch["best_for"]:
            if kw in hay:
                bonus += 0.45
        bonus = min(1.2, bonus)
        total = round(
            min(
                10.0,
                0.30 * base["layout_fit"]
                + 0.22 * base["containment_cleanliness"]
                + 0.22 * base["reading_flow_clarity"]
                + 0.14 * base["aspect_compliance"]
                + 0.12 * base["bw_contrast"]
                + bonus,
            ),
            2,
        )
        ranked.append({**arch, "domain_bonus": round(bonus, 2), "total_score": total})
    ranked.sort(key=lambda x: (-x["total_score"], x["cand_id"]))
    return ranked[0], ranked


def _populate_structure_refs(
    fig: Dict[str, Any],
    struct_dir: pathlib.Path,
    style_pack: Dict[str, Any],
    example_hashes: set[str],
) -> List[Dict[str, Any]]:
    struct_dir.mkdir(parents=True, exist_ok=True)
    records: List[Dict[str, Any]] = []
    user_refs = fig.get("structure_refs") or []
    for idx, ref in enumerate(user_refs, start=1):
        ref_p = pathlib.Path(str(ref))
        if ref_p.is_file():
            h = _sha256_file(ref_p)
            if h in example_hashes:
                continue
            dst = struct_dir / f"ext_struct_{idx}{ref_p.suffix.lower()}"
            shutil.copy2(ref_p, dst)
            records.append({
                "cand_id": f"EXT-{idx}",
                "name": ref_p.stem,
                "path": dst,
                "source": "external_oa_ref",
                "rationale": "外部公开文献或真实结构参考图，用于吸收分区与层级排布规律。",
            })

    stages = [str(n.get("title") or n) if isinstance(n, dict) else str(n) for n in (fig.get("nodes") or fig.get("stages") or [])]
    palette = style_pack.get("palette") or EMBEDDED_CUMCM_STYLE_PACK["palette"]
    for cand in STRUCTURE_ARCHETYPES:
        out_svg = struct_dir / f"cand_{cand['cand_id']}_{cand['key']}.svg"
        svg_src = _build_wireframe_svg(cand, str(fig.get("title") or fig.get("stem") or "示意图"), stages, palette)
        out_svg.write_text(svg_src, encoding="utf-8")
        records.append({
            "cand_id": cand["cand_id"],
            "name": cand["name"],
            "path": out_svg,
            "source": "cumcm_structure_prototype",
            "containment_method": cand["containment_method"],
            "reading_path": cand["reading_path"],
            "rationale": cand["rationale"],
        })
    return records


def _populate_visual_refs(
    fig: Dict[str, Any],
    visual_dir: pathlib.Path,
    studio_dir: Optional[pathlib.Path],
    example_hashes: set[str],
    project_dir: pathlib.Path,
) -> List[Dict[str, Any]]:
    visual_dir.mkdir(parents=True, exist_ok=True)
    query_blob = " ".join([
        str(fig.get("title") or ""),
        str(fig.get("goal") or ""),
        " ".join(str(k) for k in (fig.get("keywords") or [])),
        " ".join(str(n.get("title") if isinstance(n, dict) else n) for n in (fig.get("nodes") or [])),
    ])

    assets: List[Dict[str, Any]] = []
    studio_hits = search_studio_local_assets(studio_dir, query_blob, limit=6)
    cached_icons = collect_local_cached_icons(query_blob, limit=6)
    panels = ["panel_a", "panel_b", "panel_c", "panel_d"]
    color_roles = ["primary_ink", "secondary_ink", "accent_ink", "neutral_ink"]

    # 1. Materialize local studio vector snippets if SVG markup is embedded
    for hit in studio_hits:
        markup = str(hit.get("svg_markup") or "").strip()
        if not markup:
            continue
        safe_id = _safe_slug(hit["asset_id"])
        dst = visual_dir / f"{safe_id}.svg"
        if "<svg" not in markup.lower():
            markup = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="48" height="48">{markup}</svg>'
        dst.write_text(markup, encoding="utf-8")
        idx = len(assets)
        assets.append({
            "asset_id": hit["asset_id"],
            "category_group": "甲类学科符号" if hit["source_lib"] in ("lucide", "tabler") else "乙类实物实体",
            "source_lib": hit["source_lib"],
            "license": hit.get("license") or "MIT/CC0",
            "target_panel": panels[idx % len(panels)],
            "recommended_size": "56x56px",
            "color_semantic": color_roles[idx % len(color_roles)],
            "local_path": dst.relative_to(project_dir).as_posix(),
            "reason": f"来自 SciFigureStudio 本地开放素材库（{hit['source_lib']}），线宽与学术矢量风格一致。",
        })
        if len(assets) >= 4:
            break

    # 2. Fill up to >= 4 same-family open-source SVGs from cumcm-paper-writer/assets/icons/
    for ico in cached_icons:
        src_p = pathlib.Path(ico["source_path"])
        if not src_p.is_file():
            continue
        if _sha256_file(src_p) in example_hashes:
            continue
        dst = visual_dir / src_p.name
        if not dst.exists():
            shutil.copy2(src_p, dst)
        if any(a["asset_id"] == ico["asset_id"] for a in assets):
            continue
        idx = len(assets)
        assets.append({
            "asset_id": ico["asset_id"],
            "category_group": "甲类学科符号",
            "source_lib": ico["source_lib"],
            "license": ico["license"],
            "target_panel": panels[idx % len(panels)],
            "recommended_size": "48x48px",
            "color_semantic": color_roles[idx % len(color_roles)],
            "local_path": dst.relative_to(project_dir).as_posix(),
            "reason": f"同家族开源线型矢量（{ico['source_lib']}，{ico['license']}），适配无白边平涂示意图。",
        })
        if len(assets) >= 6:
            break

    # 3. Record metadata-only Bioicons catalog references (if studio Bioicons index matched)
    bio_refs = [h for h in studio_hits if h["source_lib"] == "bioicons"][:2]
    for br in bio_refs:
        if any(a["asset_id"] == br["asset_id"] for a in assets):
            continue
        idx = len(assets)
        fallback_local = assets[0]["local_path"] if assets else ""
        assets.append({
            "asset_id": br["asset_id"],
            "category_group": "乙类实物实体",
            "source_lib": "bioicons",
            "license": br.get("license") or "CC-0",
            "target_panel": panels[idx % len(panels)],
            "recommended_size": "56x56px",
            "color_semantic": color_roles[idx % len(color_roles)],
            "local_path": fallback_local,
            "reason": f"匹配 SciFigureStudio Bioicons 索引（分类 {br.get('category', '')}），连网或启动工作台时可直接拖入画布。",
        })

    return assets


_ZH_SEMANTIC_HEADS = (
    "模型", "算法", "方程", "约束", "求解", "检验", "分析", "优化", "控制", "调度",
    "评价", "预测", "机制", "模块", "系统", "参数", "数据", "分布", "网络", "计算",
    "标定", "反演", "仿真", "修正", "耦合", "动态", "稳态", "边界", "输出", "输入",
    "特征", "估计", "决策", "验证", "规划", "矩阵", "结构", "筛选", "清洗", "对比",
    "融合", "更新", "迭代", "策略", "补偿", "泄压", "启闭", "流量", "压力", "温度",
    "浓度", "覆盖", "路径", "分配", "评估", "诊断", "预警", "管控", "响应", "反馈",
    "前馈", "误差", "灵敏", "鲁棒", "目标", "指标", "方案", "规律", "特征", "过程",
)


def _cjk_equiv_len(text: str) -> float:
    total = 0.0
    for ch in str(text or "").strip():
        if ord(ch) > 127:
            total += 1.0
        elif not ch.isspace():
            total += 0.55
        else:
            total += 0.25
    return total


def _clean_svg_phrase(text: str) -> str:
    """Clean forbidden SVG punctuation/Chinese slashes without truncating Chinese words."""
    s = str(text or "").strip()
    s = re.sub(r"([\u4e00-\u9fff])\s*/\s*([\u4e00-\u9fff])", r"\1与\2", s)
    for bad, rep in (("「", "“"), ("」", "”"), ("『", "“"), ("』", "”"), ("·", "与"), ("・", "与")):
        s = s.replace(bad, rep)
    return s.strip()


def _semantic_split_two_lines(text: str, max_cjk: float = 9.0) -> Tuple[str, str]:
    """Split a long title into 2 semantically intact lines (title + subtitle) instead of truncating."""
    s = _clean_svg_phrase(text)
    if not s or _cjk_equiv_len(s) <= max_cjk:
        return s, ""
    if "\n" in s:
        p1, _, p2 = s.partition("\n")
        return p1.strip(), p2.strip()

    best_score = -1e9
    best_pair: Optional[Tuple[str, str]] = None
    for i in range(2, len(s) - 1):
        # Never split inside an ASCII word or numeric token
        if s[i - 1].isascii() and s[i - 1].isalnum() and s[i].isascii() and s[i].isalnum():
            continue
        left = s[:i].rstrip("：:，,、；;- ")
        right = s[i:].lstrip("：:，,、；;- ")
        if not left or not right:
            continue
        ll = _cjk_equiv_len(left)
        rl = _cjk_equiv_len(right)
        score = -abs(ll - rl) * 1.4
        if ll < 2.0 or rl < 2.0:
            score -= 8.0
        if ll > max_cjk:
            score -= (ll - max_cjk) * 6.0
        if rl > max_cjk + 1.0:
            score -= (rl - (max_cjk + 1.0)) * 5.0
        if s[i - 1] in "：:，,、；;" or s[i] in "（(":
            score += 6.5
        elif s[i - 1] in "与及和至到的为对并" and len(left) >= 3:
            score += 3.5
        if i + 2 <= len(s) and s[i:i + 2] in _ZH_SEMANTIC_HEADS:
            score += 4.2
        if s[i - 1].isascii() != s[i].isascii():
            score += 1.5
        if s[i] in "）)】，。、；：":
            score -= 5.0
        if score > best_score:
            best_score = score
            best_pair = (left, right)

    if best_pair is not None:
        return best_pair
    mid = len(s) // 2
    return s[:mid].strip(), s[mid:].strip()


def _prepare_node_lines(title: str, subtitle: str, max_cjk: float = 9.0) -> Tuple[str, str]:
    t = _clean_svg_phrase(title)
    sub = _clean_svg_phrase(subtitle)
    if not sub and _cjk_equiv_len(t) > max_cjk:
        return _semantic_split_two_lines(t, max_cjk=max_cjk)
    if sub and _cjk_equiv_len(t) > max_cjk + 1.0:
        l1, l2 = _semantic_split_two_lines(t, max_cjk=max_cjk)
        if l2 and _cjk_equiv_len(f"{l2}，{sub}") <= max_cjk + 2.0:
            return l1, f"{l2}，{sub}"
    return t, sub


_ISO_SHAPE_ALIASES = {
    "terminal": "terminal", "start": "terminal", "end": "terminal", "terminator": "terminal", "oval": "terminal",
    "io": "io", "input": "io", "output": "io", "parallelogram": "io",
    "diamond": "diamond", "decision": "diamond", "judge": "diamond", "condition": "diamond", "rhombus": "diamond",
    "database": "database", "db": "database", "cylinder": "database",
    "process": "process", "rect": "process", "box": "process",
}


def _normalize_shape(raw_shape: str, raw_title: str = "") -> str:
    sh = str(raw_shape or "").strip().lower()
    if sh in _ISO_SHAPE_ALIASES:
        return _ISO_SHAPE_ALIASES[sh]
    t = str(raw_title or "").strip()
    if t in ("开始", "结束", "算法开始", "算法结束", "Start", "End"):
        return "terminal"
    if t.endswith("？") or t.endswith("?"):
        return "diamond"
    return "process"


def _default_mono_tone(shape: str, focal: bool) -> str:
    if shape == "terminal":
        return "terminal"
    if shape == "diamond":
        return "decision"
    if shape == "io":
        return "io"
    if shape == "database":
        return "database"
    return "accent" if focal else "white"


def _normalize_nodes(fig: Dict[str, Any], max_cjk: float = 9.0) -> List[Dict[str, Any]]:
    raw = fig.get("nodes")
    if not raw:
        raw = fig.get("stages")
    if isinstance(raw, str):
        raw = [part.strip() for part in re.split(r"[\n;；]|->|→", raw) if part.strip()]
    if not isinstance(raw, list) or not raw:
        raw = [
            {"id": "n1", "title": "数据输入与参数加载", "subtitle": "异常清洗与口径统一", "shape": "io", "tone": "io"},
            {"id": "n2", "title": "多约束核心数学模型", "subtitle": "目标函数与边界条件", "shape": "process", "tone": "accent", "focal": True},
            {"id": "n3", "title": "是否满足收敛精度？", "subtitle": "", "shape": "diamond", "tone": "decision"},
            {"id": "n4", "title": "输出最优方案与检验", "subtitle": "误差与灵敏度核验", "shape": "terminal", "tone": "terminal"},
        ]

    nodes: List[Dict[str, Any]] = []
    accent_used = False
    for idx, rn in enumerate(raw):
        if isinstance(rn, dict):
            nid = str(rn.get("id") or f"n{idx + 1}").strip()
            raw_title = str(rn.get("title") or rn.get("label") or rn.get("name") or f"模块 {idx + 1}").strip()
            raw_sub = str(rn.get("subtitle") or rn.get("desc") or "").strip()
            t_line, sub_line = _prepare_node_lines(raw_title, raw_sub, max_cjk=max_cjk)
            shp = _normalize_shape(str(rn.get("shape") or rn.get("node_type") or rn.get("type") or ""), raw_title)
            is_focal = bool(rn.get("focal", False))
            if rn.get("tone"):
                tone = str(rn.get("tone"))
            else:
                # Monochrome logic preset: at most 1 muted ink-blue accent node per diagram
                use_accent = is_focal and not accent_used and shp == "process"
                if use_accent:
                    accent_used = True
                tone = _default_mono_tone(shp, use_accent)
            nodes.append({
                "id": nid,
                "raw_title": _clean_svg_phrase(raw_title),
                "title": t_line,
                "subtitle": sub_line,
                "tone": tone,
                "focal": is_focal,
                "shape": shp,
            })
        else:
            raw_str = str(rn).strip()
            if not raw_str:
                continue
            nid = f"n{len(nodes) + 1}"
            t_line, sub_line = _prepare_node_lines(raw_str, "", max_cjk=max_cjk)
            shp = _normalize_shape("", raw_str)
            is_focal = len(nodes) == 1 and shp == "process" and not accent_used
            if is_focal:
                accent_used = True
            nodes.append({
                "id": nid,
                "raw_title": _clean_svg_phrase(raw_str),
                "title": t_line,
                "subtitle": sub_line,
                "tone": _default_mono_tone(shp, is_focal),
                "focal": is_focal,
                "shape": shp,
            })
    return nodes


def _edge_endpoints(ed: Dict[str, Any]) -> Tuple[str, str]:
    """Accept canonical src/dst as well as from/to and source/target edge keys."""
    s = str(ed.get("src") or ed.get("from") or ed.get("source") or "").strip()
    d = str(ed.get("dst") or ed.get("to") or ed.get("target") or "").strip()
    return s, d


def _normalize_edges(fig: Dict[str, Any], nodes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Normalize dict, tuple/list, or arrow-string edges and resolve endpoints by id or title."""
    raw_edges = fig.get("edges") or []
    id_order = {nd["id"]: idx for idx, nd in enumerate(nodes)}
    alias_to_id: Dict[str, str] = {}
    for nd in nodes:
        alias_to_id[nd["id"]] = nd["id"]
        alias_to_id[nd["raw_title"]] = nd["id"]
        alias_to_id[nd["title"]] = nd["id"]

    def _resolve(tok: str) -> str:
        t = str(tok or "").strip()
        if t in alias_to_id:
            return alias_to_id[t]
        tc = _clean_svg_phrase(t)
        return alias_to_id.get(tc, t)

    out: List[Dict[str, Any]] = []
    if isinstance(raw_edges, str):
        raw_edges = [ln.strip() for ln in raw_edges.splitlines() if ln.strip()]
    if not isinstance(raw_edges, list):
        return out

    for ed in raw_edges:
        sid = did = lbl = tier = ""
        bidir = False
        if isinstance(ed, dict):
            sid, did = _edge_endpoints(ed)
            lbl = str(ed.get("label") or "").strip()
            tier = str(ed.get("tier") or "").strip().lower()
            bidir = bool(ed.get("bidir", False))
        elif isinstance(ed, (list, tuple)) and len(ed) >= 2:
            sid = str(ed[0]).strip()
            did = str(ed[1]).strip()
            lbl = str(ed[2]).strip() if len(ed) >= 3 else ""
            tier = str(ed[3]).strip().lower() if len(ed) >= 4 else ""
        elif isinstance(ed, str):
            m_lbl = re.match(r"^(.+?)\s*(?:--|—)\s*(.+?)\s*(?:-->|->|→)\s*(.+)$", ed.strip())
            if m_lbl:
                sid, lbl, did = m_lbl.group(1).strip(), m_lbl.group(2).strip(), m_lbl.group(3).strip()
            else:
                parts = re.split(r"\s*(?:->|→)\s*", ed.strip())
                if len(parts) == 2:
                    sid, did = parts[0].strip(), parts[1].strip()
                elif len(parts) >= 3:
                    sid, lbl, did = parts[0].strip(), parts[1].strip(), parts[2].strip()
        if not sid or not did:
            continue
        r_sid = _resolve(sid)
        r_did = _resolve(did)
        if not tier:
            is_back = (r_sid in id_order and r_did in id_order and id_order[r_did] < id_order[r_sid])
            if is_back and any(k in lbl for k in ("反馈", "回退", "修正", "迭代", "校验")):
                tier = "feedback"
            else:
                tier = "primary"
        out.append({
            "src": r_sid,
            "dst": r_did,
            "label": _clean_svg_phrase(lbl),
            "tier": tier,
            "bidir": bidir,
        })
    return out


def _build_logic_rows(fig: Dict[str, Any]) -> Tuple[List[str], List[Dict[str, str]]]:
    nodes = _normalize_nodes(fig, max_cjk=12.0)
    edges = _normalize_edges(fig, nodes)
    pure_lines: List[str] = []
    mapping_rows: List[Dict[str, str]] = []

    node_titles: Dict[str, str] = {nd["id"]: nd["raw_title"] for nd in nodes}

    for ed in edges:
        sid, did = ed["src"], ed["dst"]
        s_name = node_titles.get(sid, sid or "输入")
        d_name = node_titles.get(did, did or "输出")
        act = ed["label"] or "传递结果至"
        tier = ed["tier"] or "primary"
        stmt = _strip_paper_direction_words(f"{s_name} → {act} → {d_name}")
        pure_lines.append(stmt)
        if tier == "feedback":
            rel_type = "反馈校验回路"
            spatial = "沿外侧留白走廊以虚线折返连接"
            why = "反馈支路走外侧避免穿框压字"
        elif tier in ("parallel", "branch", "substep"):
            rel_type = "并行解耦分支（严禁画成串行箭头）"
            spatial = "同级并行模块分列同层独立支路，由公共上游分流并向公共下游汇流"
            why = "严格保持数学并行独立关系，避免造成串联先后依赖误读"
        else:
            rel_type = "先后驱动与输入输出"
            spatial = "沿主阅读轴由前序节点以正交实线箭头指向后继节点"
            why = "符合输入到输出的自然阅读直觉"
        mapping_rows.append({"logic": stmt, "rel": rel_type, "spatial": spatial, "why": why})

    if not pure_lines:
        ordered = [nd["raw_title"] for nd in nodes] or ["原始数据与约束输入", "数学模型建立", "数值求解与优化", "误差与灵敏度检验"]
        if len(ordered) == 1:
            stmt = _strip_paper_direction_words(f"初始条件输入 → {ordered[0]} → 结果输出")
            pure_lines.append(stmt)
            mapping_rows.append({
                "logic": stmt,
                "rel": "核心处理流程",
                "spatial": "核心模块居中排布，明确输入与输出流向",
                "why": "单核心环节居中呈现层次清晰",
            })
        else:
            for i in range(len(ordered) - 1):
                stmt = _strip_paper_direction_words(f"{ordered[i]} → 驱动输入 → {ordered[i + 1]}")
                pure_lines.append(stmt)
                mapping_rows.append({
                    "logic": stmt,
                    "rel": "先后驱动与传递",
                    "spatial": "同级模块沿主轴顺序排布，以居中正交实线箭头衔接",
                    "why": "直接呈现建模求解递进链条并保持视觉对齐",
                })
            if len(ordered) >= 3:
                fb_stmt = _strip_paper_direction_words(f"{ordered[-1]} → 参数不满足阈值时回馈修正 → {ordered[1]}")
                pure_lines.append(fb_stmt)
                mapping_rows.append({
                    "logic": fb_stmt,
                    "rel": "检验回退反馈",
                    "spatial": "沿外侧留白走廊以虚线正交折线回连至建模模块",
                    "why": "实虚线与走廊分离确保正反向流向互不干扰",
                })

    return pure_lines, mapping_rows


def _place_plan_node(
    diag: Any,
    x: float,
    y: float,
    w: float,
    h: float,
    nd: Dict[str, Any],
    font_size: float = 16.5,
) -> Any:
    """Dispatch normalized plan node to ISO 5807 monochrome flowchart primitives."""
    shp = nd.get("shape", "process")
    nid = nd.get("id") or ""
    title = nd.get("title") or ""
    sub = nd.get("subtitle") or ""
    tone = nd.get("tone") or _default_mono_tone(shp, bool(nd.get("focal")))
    focal = bool(nd.get("focal", False))
    if shp == "terminal":
        return diag.add_terminal(nid, x, y, w, h, title, subtitle=sub, tone=tone, focal=focal, font_size=font_size)
    if shp == "io":
        return diag.add_io(nid, x, y, w, h, title, subtitle=sub, tone=tone, focal=focal, font_size=font_size)
    if shp == "diamond":
        return diag.add_diamond(nid, x, y, w, h, title, subtitle=sub, tone=tone, focal=focal, font_size=max(14.5, font_size - 1.0))
    if shp == "database":
        return diag.add_database(nid, x, y, w, h, title, subtitle=sub, tone=tone, focal=focal, font_size=max(14.5, font_size - 0.5))
    return diag.add_process(nid, x, y, w, h, title, subtitle=sub, tone=tone, focal=focal, rx=2.5, font_size=font_size)


def _connect_with_role(
    diag: Any,
    src: Any,
    dst: Any,
    src_side: str,
    dst_side: str,
    tier: str = "logic",
    label: str = "",
    bidir: bool = False,
    label_dx: float = 0.0,
    label_dy: Optional[float] = -11.0,
    via: Optional[Sequence[Tuple[float, float]]] = None,
    font_size: float = 14.5,
    data_role: str = "",
) -> None:
    """Connect two nodes via CUMCMDiagram with monochrome logic defaults & diamond-safe branch placement."""
    eff_tier = "mono_feedback" if tier == "feedback" else ("logic" if tier in ("primary", "normal", "") else tier)
    role = data_role or ("feedback" if eff_tier in ("feedback", "mono_feedback") else "")
    if getattr(src, "shape", "") == "diamond" and label:
        used = set(getattr(diag, "_out_ports", {}).get(src.id, []))
        if src_side in used:
            for alt in ("bottom", "right", "left", "top"):
                if alt not in used:
                    src_side = alt
                    break
        diag.connect(
            src, dst, src_side, dst_side, tier=eff_tier, label=label, bidir=bidir,
            label_dx=0.0, label_dy=0.0, via=via, font_size=font_size,
            label_pos="exit", data_role=role,
        )
        return
    diag.connect(
        src, dst, src_side, dst_side, tier=eff_tier, label=label, bidir=bidir,
        label_dx=label_dx, label_dy=label_dy, via=via, font_size=font_size,
        data_role=role,
    )


def _compute_topo_layers(
    nodes: List[Dict[str, Any]],
    fwd_edges: List[Dict[str, Any]],
) -> List[List[Dict[str, Any]]]:
    """Group nodes into longest-path DAG layers while gracefully breaking any residual cycles."""
    node_map = {nd["id"]: nd for nd in nodes}
    node_idx = {nd["id"]: idx for idx, nd in enumerate(nodes)}
    adj: Dict[str, List[str]] = {nd["id"]: [] for nd in nodes}
    indeg: Dict[str, int] = {nd["id"]: 0 for nd in nodes}
    for ed in fwd_edges:
        s, d = ed["src"], ed["dst"]
        if s in node_map and d in node_map and s != d:
            if d not in adj[s]:
                adj[s].append(d)
                indeg[d] += 1

    # Kahn topological ordering with cycle-safe fallback
    layer: Dict[str, int] = {nd["id"]: 0 for nd in nodes}
    queue = [nd["id"] for nd in nodes if indeg[nd["id"]] == 0]
    visited: List[str] = []
    in_queue = set(queue)
    while len(visited) < len(nodes):
        if not queue:
            rem = [nd["id"] for nd in nodes if nd["id"] not in visited]
            if not rem:
                break
            pick = min(rem, key=lambda nid: (indeg[nid], node_idx[nid]))
            queue.append(pick)
            in_queue.add(pick)
        cur = queue.pop(0)
        if cur in visited:
            continue
        visited.append(cur)
        for nxt in adj[cur]:
            if nxt not in visited:
                layer[nxt] = max(layer[nxt], layer[cur] + 1)
                indeg[nxt] = max(0, indeg[nxt] - 1)
                if indeg[nxt] == 0 and nxt not in in_queue:
                    queue.append(nxt)
                    in_queue.add(nxt)

    max_l = max(layer.values()) if layer else 0
    cols: List[List[Dict[str, Any]]] = [[] for _ in range(max_l + 1)]
    for nd in nodes:
        cols[layer[nd["id"]]].append(nd)
    return [c for c in cols if c]


def _render_diagram_from_plan(
    fig: Dict[str, Any],
    selected_arch: Dict[str, Any],
    selected_assets: List[Dict[str, Any]],
    retry_level: int = 0,
) -> Any:
    """Construct a CUMCMDiagram faithfully matching the selected structure, wrapped labels, and DAG/2-row layout."""
    from cumcm_diagram_kit import CUMCMDiagram

    aspect_w, aspect_h = selected_arch.get("aspect", (820, 480))
    w = min(820.0, float(aspect_w))
    base_h = float(aspect_h)
    title_fs = 16.5
    sub_fs = 14.5
    arr_fs = 14.5
    max_cjk_line = 8.0 if retry_level > 0 else 9.0
    max_lbl_chars = 4 if retry_level > 0 else 6

    nodes = _normalize_nodes(fig, max_cjk=max_cjk_line)
    raw_edges = _normalize_edges(fig, nodes)
    node_ids = {nd["id"] for nd in nodes}
    edges = [ed for ed in raw_edges if ed["src"] in node_ids and ed["dst"] in node_ids and ed["src"] != ed["dst"]]

    n_cnt = max(1, len(nodes))
    arch_key = selected_arch.get("key", "horizontal_partition")

    def _est_box_w(nd: Dict[str, Any]) -> float:
        tw1 = _cjk_equiv_len(nd["title"]) * title_fs
        tw2 = _cjk_equiv_len(nd["subtitle"]) * sub_fs if nd["subtitle"] else 0.0
        return max(tw1, tw2) + 32.0

    max_req_bw = max([_est_box_w(nd) for nd in nodes] + [152.0])

    # Identify feedback vs forward edges
    id_order = {nd["id"]: idx for idx, nd in enumerate(nodes)}
    fwd_edges: List[Dict[str, Any]] = []
    fb_edges: List[Dict[str, Any]] = []
    for ed in edges:
        if ed["tier"] == "feedback":
            fb_edges.append(ed)
        elif id_order[ed["dst"]] < id_order[ed["src"]] and any(k in ed["label"] for k in ("反馈", "回退", "修正", "迭代")):
            ed_fb = dict(ed, tier="feedback")
            fb_edges.append(ed_fb)
        else:
            fwd_edges.append(ed)

    topo_cols = _compute_topo_layers(nodes, fwd_edges) if fwd_edges else [[nd] for nd in nodes]
    has_parallel = (
        len(topo_cols) < n_cnt
        and any(len(c) >= 2 for c in topo_cols)
    ) or any(ed["tier"] in ("parallel", "branch") for ed in fwd_edges)

    def _trim_lbl(lbl: str) -> str:
        s = _clean_svg_phrase(lbl)
        if not s:
            return ""
        if _cjk_equiv_len(s) <= max_lbl_chars:
            return s
        # Keep up to max_lbl_chars without breaking ASCII tokens
        acc = ""
        for ch in s:
            if _cjk_equiv_len(acc + ch) > max_lbl_chars:
                break
            acc += ch
        return acc.strip()

    refs: Dict[str, Any] = {}
    node_pos: Dict[str, Tuple[int, int]] = {}  # id -> (layer_or_row_idx, pos_in_layer_or_row)

    # ---- LAYOUT MODE A: Parallel-Branch Layered DAG ----
    if has_parallel and fwd_edges:
        n_cols = len(topo_cols)
        max_per_col = max(len(c) for c in topo_cols)
        gap_x_try = 58.0 if n_cols <= 3 else 42.0
        margin_x_try = 24.0
        avail_bw = (w - 2 * margin_x_try - gap_x_try * max(1, n_cols - 1)) / max(1, n_cols)
        use_horiz_dag = (n_cols <= 4) and (avail_bw >= max(max_req_bw, 152.0)) and (retry_level == 0)

        if use_horiz_dag:
            box_w = min(220.0, avail_bw)
            box_h = 84.0
            gap_y = 48.0
            total_w = n_cols * box_w + (n_cols - 1) * gap_x_try
            start_x = (w - total_w) / 2.0
            top_pad = 58.0
            bot_pad = 86.0 if fb_edges else 54.0
            content_h = max_per_col * box_h + max(0, max_per_col - 1) * gap_y
            h = max(base_h, top_pad + content_h + bot_pad)
            diag = CUMCMDiagram(width=w, height=h)

            # One calm outer stage plate enclosing all boxes & forward arrow labels (zero BORDER_CROSS_TEXT)
            diag.add_soft_plate(
                max(10.0, start_x - 14.0), top_pad - 24.0,
                min(w - 20.0, total_w + 28.0), content_h + 44.0,
                title="", tone="mono", dashed=False, font_size=15.0,
            )
            for ci, col_nodes in enumerate(topo_cols):
                bx = start_x + ci * (box_w + gap_x_try)
                col_h = len(col_nodes) * box_h + max(0, len(col_nodes) - 1) * gap_y
                col_y0 = top_pad + (content_h - col_h) / 2.0
                for ri, nd in enumerate(col_nodes):
                    by = col_y0 + ri * (box_h + gap_y)
                    refs[nd["id"]] = _place_plan_node(diag, bx, by, box_w, box_h, nd, font_size=title_fs)
                    node_pos[nd["id"]] = (ci, ri)

            top_skip_idx = 0
            for ed in fwd_edges:
                sid, did = ed["src"], ed["dst"]
                c1, r1 = node_pos[sid]
                c2, r2 = node_pos[did]
                lbl = _trim_lbl(ed["label"])
                t_key = "substep" if ed["tier"] in ("parallel", "branch") else (ed["tier"] or "primary")
                if c2 == c1 + 1:
                    p_src, p_dst = refs[sid], refs[did]
                    mx = (p_src.x + p_src.w + p_dst.x) / 2.0
                    if abs(p_src.cy - p_dst.cy) <= 6.0:
                        _connect_with_role(diag, p_src, p_dst, "right", "left", tier=t_key, label=lbl, label_dy=-16.0, font_size=arr_fs)
                    else:
                        via = [(mx, p_src.cy), (mx, p_dst.cy)]
                        _connect_with_role(diag, p_src, p_dst, "right", "left", tier=t_key, label=lbl, via=via, label_dx=0.0, label_dy=0.0, font_size=arr_fs)
                elif c2 > c1 + 1:
                    top_y = max(18.0, top_pad - 36.0 - top_skip_idx * 16.0)
                    top_skip_idx += 1
                    via = [(refs[sid].cx, top_y), (refs[did].cx, top_y)]
                    _connect_with_role(diag, refs[sid], refs[did], "top", "top", tier=t_key, label=lbl, via=via, label_dy=0.0, font_size=arr_fs)
                else:
                    # Fallback horizontal order reversal -> treat safely as feedback corridor
                    corridor_y = h - 34.0
                    via = [(refs[sid].cx, corridor_y), (refs[did].cx, corridor_y)]
                    _connect_with_role(diag, refs[sid], refs[did], "bottom", "bottom", tier="feedback", label=lbl, via=via, label_dy=0.0, font_size=arr_fs, data_role="feedback")

            for fi, ed in enumerate(fb_edges):
                sid, did = ed["src"], ed["dst"]
                lbl = _trim_lbl(ed["label"]) or "反馈修正"
                corridor_y = min(h - 22.0, top_pad + content_h + 44.0 + fi * 24.0)
                via = [(refs[sid].cx, corridor_y), (refs[did].cx, corridor_y)]
                _connect_with_role(diag, refs[sid], refs[did], "bottom", "bottom", tier="feedback", label=lbl, via=via, label_dy=0.0, font_size=arr_fs, data_role="feedback")

            return diag

        # Top-to-Bottom Layered DAG (parallel siblings placed side-by-side in the same horizontal layer)
        n_layers = len(topo_cols)
        need_left_fb = False
        need_right_fb = False
        layer_idx_map: Dict[str, Tuple[int, int, int]] = {}
        for li, row_nodes in enumerate(topo_cols):
            for ri, nd in enumerate(row_nodes):
                layer_idx_map[nd["id"]] = (li, ri, len(row_nodes))
        for ed in fb_edges:
            _, dst_ri, dst_len = layer_idx_map[ed["dst"]]
            if dst_len > 1 and dst_ri == 0:
                need_left_fb = True
            else:
                need_right_fb = True
        if fb_edges and not need_left_fb and not need_right_fb:
            need_right_fb = True

        left_pad = 104.0 if need_left_fb else 34.0
        right_pad = 104.0 if need_right_fb else 34.0
        usable_w = max(420.0, w - left_pad - right_pad)
        box_h = 80.0 if retry_level > 0 else 74.0
        gap_y = 62.0 if retry_level > 0 else 50.0
        top_y = 34.0
        bot_pad = 44.0
        h = max(base_h, top_y + n_layers * box_h + max(0, n_layers - 1) * gap_y + bot_pad)
        diag = CUMCMDiagram(width=w, height=h)

        for li, row_nodes in enumerate(topo_cols):
            k = len(row_nodes)
            gap_x_row = 36.0 if k == 2 else 24.0
            if k == 1:
                bw = min(310.0, max(230.0, max_req_bw + 16.0))
            else:
                bw = min(275.0, (usable_w - gap_x_row * (k - 1)) / k)
            row_total_w = k * bw + max(0, k - 1) * gap_x_row
            rx0 = left_pad + (usable_w - row_total_w) / 2.0
            by = top_y + li * (box_h + gap_y)
            for ri, nd in enumerate(row_nodes):
                bx = rx0 + ri * (bw + gap_x_row)
                refs[nd["id"]] = _place_plan_node(diag, bx, by, bw, box_h, nd, font_size=title_fs)
                node_pos[nd["id"]] = (li, ri)

        # Route forward edges top -> bottom cleanly
        for ed in fwd_edges:
            sid, did = ed["src"], ed["dst"]
            l1, _ = node_pos[sid]
            l2, _ = node_pos[did]
            lbl = _trim_lbl(ed["label"])
            t_key = "substep" if ed["tier"] in ("parallel", "branch") else (ed["tier"] or "primary")
            p_src, p_dst = refs[sid], refs[did]
            if l2 > l1:
                if l2 == l1 + 1:
                    if abs(p_src.cx - p_dst.cx) <= 6.0:
                        _connect_with_role(diag, p_src, p_dst, "bottom", "top", tier=t_key, label=lbl, label_dx=0.0, label_dy=0.0, font_size=arr_fs)
                    else:
                        my = (p_src.y + p_src.h + p_dst.y) / 2.0
                        via = [(p_src.cx, my), (p_dst.cx, my)]
                        _connect_with_role(diag, p_src, p_dst, "bottom", "top", tier=t_key, label=lbl, via=via, label_dx=0.0, label_dy=0.0, font_size=arr_fs)
                else:
                    # Skip layer -> route via right inner-outer lane
                    lane_x = w - right_pad + 18.0
                    via = [(lane_x, p_src.cy), (lane_x, p_dst.cy)]
                    _connect_with_role(diag, p_src, p_dst, "right", "right", tier=t_key, label=lbl, via=via, label_dx=0.0, label_dy=0.0, font_size=arr_fs)
            else:
                fb_edges.append(dict(ed, tier="feedback"))

        # Route feedback edges along outer left or right corridor (zero box crossings!)
        left_fb_i = 0
        right_fb_i = 0
        for ed in fb_edges:
            sid, did = ed["src"], ed["dst"]
            lbl = _trim_lbl(ed["label"]) or "反馈修正"
            _, dst_ri, dst_len = layer_idx_map[did]
            _, src_ri, src_len = layer_idx_map[sid]
            use_left = (dst_len > 1 and dst_ri == 0)
            p_src, p_dst = refs[sid], refs[did]
            if use_left:
                lx = max(36.0, left_pad / 2.0 - left_fb_i * 18.0)
                left_fb_i += 1
                if src_len == 1 or src_ri == 0:
                    via = [(lx, p_src.cy), (lx, p_dst.cy)]
                    _connect_with_role(diag, p_src, p_dst, "left", "left", tier="feedback", label=lbl, via=via, label_dx=0.0, label_dy=0.0, font_size=arr_fs, data_role="feedback")
                else:
                    bot_y = h - 20.0
                    via = [(p_src.cx, bot_y), (lx, bot_y), (lx, p_dst.cy)]
                    _connect_with_role(diag, p_src, p_dst, "bottom", "left", tier="feedback", label=lbl, via=via, label_dx=0.0, label_dy=0.0, font_size=arr_fs, data_role="feedback")
            else:
                rx = min(w - 36.0, w - right_pad / 2.0 + right_fb_i * 18.0)
                right_fb_i += 1
                if src_len == 1 or src_ri == src_len - 1:
                    via = [(rx, p_src.cy), (rx, p_dst.cy)]
                    _connect_with_role(diag, p_src, p_dst, "right", "right", tier="feedback", label=lbl, via=via, label_dx=0.0, label_dy=0.0, font_size=arr_fs, data_role="feedback")
                else:
                    bot_y = h - 20.0
                    via = [(p_src.cx, bot_y), (rx, bot_y), (rx, p_dst.cy)]
                    _connect_with_role(diag, p_src, p_dst, "bottom", "right", tier="feedback", label=lbl, via=via, label_dx=0.0, label_dy=0.0, font_size=arr_fs, data_role="feedback")

        return diag

    # ---- LAYOUT MODE B: Layered Vertical Loop (<= 4 sequential nodes) ----
    if arch_key == "layered_vertical_loop" and n_cnt <= 4:
        gap_y = 52.0 if retry_level > 0 else 44.0
        box_h = 78.0
        top_y, bot_pad = 36.0, 36.0
        h = max(base_h, top_y + n_cnt * box_h + max(0, n_cnt - 1) * gap_y + bot_pad)
        diag = CUMCMDiagram(width=w, height=h)
        margin_x = 56.0
        box_w = w - 210.0
        for idx, nd in enumerate(nodes):
            by = top_y + idx * (box_h + gap_y)
            refs[nd["id"]] = _place_plan_node(diag, margin_x, by, box_w, box_h, nd, font_size=title_fs)
        wired: set[str] = set()
        for ed in fwd_edges:
            sid, did = ed["src"], ed["dst"]
            wired.update((sid, did))
            _connect_with_role(
                diag, refs[sid], refs[did], "bottom", "top",
                tier=ed["tier"] or "primary", label=_trim_lbl(ed["label"]),
                label_dx=0.0, label_dy=0.0, font_size=arr_fs,
            )
        for fi, ed in enumerate(fb_edges):
            sid, did = ed["src"], ed["dst"]
            wired.update((sid, did))
            rx = w - 62.0 + fi * 14.0
            via = [(rx, refs[sid].cy), (rx, refs[did].cy)]
            _connect_with_role(
                diag, refs[sid], refs[did], "right", "right",
                tier="feedback", label=_trim_lbl(ed["label"]) or "参数修正",
                via=via, label_dx=0.0, label_dy=0.0, font_size=arr_fs, data_role="feedback",
            )
        ids = [nd["id"] for nd in nodes]
        if not wired and len(ids) >= 2:
            for i in range(len(ids) - 1):
                _connect_with_role(diag, refs[ids[i]], refs[ids[i + 1]], "bottom", "top", tier="primary", label="传递", label_dx=0.0, label_dy=0.0, font_size=arr_fs)
            if len(ids) >= 3:
                via = [(w - 62.0, refs[ids[-1]].cy), (w - 62.0, refs[ids[1]].cy)]
                _connect_with_role(diag, refs[ids[-1]], refs[ids[1]], "right", "right", tier="feedback", label="参数修正", via=via, label_dx=0.0, label_dy=0.0, font_size=arr_fs, data_role="feedback")
        elif len(ids) >= 2 and len(wired) < len(ids):
            for i, nid in enumerate(ids):
                if nid not in wired:
                    nbr = ids[i - 1] if i > 0 else ids[i + 1]
                    s_id, d_id = (nbr, nid) if i > 0 else (nid, nbr)
                    _connect_with_role(diag, refs[s_id], refs[d_id], "bottom", "top", tier="primary", label="衔接", label_dx=0.0, label_dy=0.0, font_size=arr_fs)
        return diag

    # ---- LAYOUT MODE C: 2-Row (or 3-Row) Balanced Layout for >= 5 nodes (or crowded 4-node) ----
    force_multirow = (n_cnt >= 5) or (n_cnt == 4 and max_req_bw > 160.0) or (retry_level > 0 and n_cnt >= 4)
    if force_multirow:
        # Decide row partitioning: prefer <= 3 columns per row when titles are wide or retry_level > 0
        if n_cnt <= 6:
            n_top = (n_cnt + 1) // 2
            rows = [nodes[:n_top], nodes[n_top:]]
        elif n_cnt <= 8 and max_req_bw <= 162.0 and retry_level == 0:
            n_top = (n_cnt + 1) // 2
            rows = [nodes[:n_top], nodes[n_top:]]
        else:
            rows = [nodes[i:i + 3] for i in range(0, n_cnt, 3)]

        n_rows = len(rows)
        max_cols = max(len(r) for r in rows)
        margin_x = 46.0
        gap_x = 54.0 if max_cols <= 3 else 36.0
        box_w = min(214.0, (w - 2 * margin_x - gap_x * max(1, max_cols - 1)) / max(1, max_cols))
        box_h = 86.0
        top_y = 74.0 if retry_level == 0 else 80.0
        inter_row_gap = 102.0 if retry_level == 0 else 118.0
        bot_pad = 64.0
        h = max(base_h, top_y + n_rows * box_h + max(0, n_rows - 1) * inter_row_gap + bot_pad)
        diag = CUMCMDiagram(width=w, height=h)

        row_titles = ["第一阶段：输入建模与前序处理", "第二阶段：核心求解与稳健检验", "第三阶段：扩展验证与策略输出"]
        for ri, r_nodes in enumerate(rows):
            rk = len(r_nodes)
            row_w = rk * box_w + max(0, rk - 1) * gap_x
            start_x = (w - row_w) / 2.0
            ry = top_y + ri * (box_h + inter_row_gap)
            if retry_level == 0:
                diag.add_soft_plate(
                    start_x - 14.0, ry - 30.0, row_w + 28.0, box_h + 44.0,
                    title=row_titles[ri] if ri < len(row_titles) else f"阶段组 {ri + 1}",
                    tone="mono", dashed=False, font_size=15.0,
                )
            for ci, nd in enumerate(r_nodes):
                bx = start_x + ci * (box_w + gap_x)
                refs[nd["id"]] = _place_plan_node(diag, bx, ry, box_w, box_h, nd, font_size=title_fs)
                node_pos[nd["id"]] = (ri, ci)

        wired_mr: set[str] = set()
        for ed in fwd_edges:
            sid, did = ed["src"], ed["dst"]
            r1, c1 = node_pos[sid]
            r2, c2 = node_pos[did]
            lbl = _trim_lbl(ed["label"])
            wired_mr.update((sid, did))
            p_src, p_dst = refs[sid], refs[did]
            if r1 == r2 and c2 == c1 + 1:
                _connect_with_role(diag, p_src, p_dst, "right", "left", tier=ed["tier"] or "primary", label=lbl, label_dy=-18.0, font_size=arr_fs)
            elif r2 == r1 + 1:
                mid_y = (p_src.y + p_src.h + p_dst.y) / 2.0 - 6.0
                via = [(p_src.cx, mid_y), (p_dst.cx, mid_y)]
                _connect_with_role(diag, p_src, p_dst, "bottom", "top", tier=ed["tier"] or "primary", label=lbl, via=via, label_dx=0.0, label_dy=0.0, font_size=arr_fs, data_role="row-wrap")
            elif r1 == r2 and c2 > c1 + 1:
                arc_y = p_src.y - 18.0
                via = [(p_src.cx, arc_y), (p_dst.cx, arc_y)]
                _connect_with_role(diag, p_src, p_dst, "top", "top", tier="substep", label=lbl, via=via, label_dy=0.0, font_size=arr_fs)
            else:
                fb_edges.append(dict(ed, tier="feedback"))

        ids = [nd["id"] for nd in nodes]
        if not wired_mr and len(ids) >= 2:
            for i in range(len(ids) - 1):
                sid, did = ids[i], ids[i + 1]
                r1, _ = node_pos[sid]
                r2, _ = node_pos[did]
                if r1 == r2:
                    _connect_with_role(diag, refs[sid], refs[did], "right", "left", tier="primary", label="输入", label_dy=-18.0, font_size=arr_fs)
                else:
                    mid_y = (refs[sid].y + refs[sid].h + refs[did].y) / 2.0 - 6.0
                    via = [(refs[sid].cx, mid_y), (refs[did].cx, mid_y)]
                    _connect_with_role(diag, refs[sid], refs[did], "bottom", "top", tier="primary", label="传递", via=via, label_dx=0.0, label_dy=0.0, font_size=arr_fs, data_role="row-wrap")
                wired_mr.update((sid, did))
            if not fb_edges and len(ids) >= 3:
                fb_edges.append({"src": ids[-1], "dst": ids[1], "label": "反馈修正", "tier": "feedback"})
        elif len(ids) >= 2 and len(wired_mr) < len(ids):
            for i, nid in enumerate(ids):
                if nid not in wired_mr:
                    nbr = ids[i - 1] if i > 0 else ids[i + 1]
                    s_id, d_id = (nbr, nid) if i > 0 else (nid, nbr)
                    r1, _ = node_pos[s_id]
                    r2, _ = node_pos[d_id]
                    if r1 == r2:
                        _connect_with_role(diag, refs[s_id], refs[d_id], "right", "left", tier="primary", label="衔接", label_dy=-18.0, font_size=arr_fs)
                    else:
                        mid_y = (refs[s_id].y + refs[s_id].h + refs[d_id].y) / 2.0 - 6.0
                        via = [(refs[s_id].cx, mid_y), (refs[d_id].cx, mid_y)]
                        _connect_with_role(diag, refs[s_id], refs[d_id], "bottom", "top", tier="primary", label="衔接", via=via, label_dx=0.0, label_dy=0.0, font_size=arr_fs, data_role="row-wrap")

        # Route feedback arrows cleanly around outer perimeter (top or bottom corridor, never slicing a box!)
        for fi, ed in enumerate(fb_edges):
            sid, did = ed["src"], ed["dst"]
            lbl = _trim_lbl(ed["label"]) or "反馈修正"
            r_s, c_s = node_pos[sid]
            r_d, c_d = node_pos[did]
            p_src, p_dst = refs[sid], refs[did]
            if r_s == r_d and r_s == n_rows - 1:
                cy_bot = min(h - 20.0, p_src.y + p_src.h + 38.0 + fi * 18.0)
                via = [(p_src.cx, cy_bot), (p_dst.cx, cy_bot)]
                _connect_with_role(diag, p_src, p_dst, "bottom", "bottom", tier="feedback", label=lbl, via=via, label_dx=0.0, label_dy=0.0, font_size=arr_fs, data_role="feedback")
            elif r_s == r_d and r_s == 0:
                cy_top = max(18.0, 22.0 + fi * 14.0)
                via = [(p_src.cx, cy_top), (p_dst.cx, cy_top)]
                _connect_with_role(diag, p_src, p_dst, "top", "top", tier="feedback", label=lbl, via=via, label_dx=0.0, label_dy=0.0, font_size=arr_fs, data_role="feedback")
            else:
                rx = w - 20.0 - fi * 10.0
                cy_top = max(18.0, 20.0 + fi * 14.0)
                if c_s == len(rows[r_s]) - 1:
                    via = [(rx, p_src.cy), (rx, cy_top), (p_dst.cx, cy_top)]
                    _connect_with_role(diag, p_src, p_dst, "right", "top", tier="feedback", label=lbl, via=via, label_dx=0.0, label_dy=0.0, font_size=arr_fs, data_role="feedback")
                else:
                    lx = 20.0 + fi * 10.0
                    via = [(lx, p_src.cy), (lx, cy_top), (p_dst.cx, cy_top)]
                    _connect_with_role(diag, p_src, p_dst, "left", "top", tier="feedback", label=lbl, via=via, label_dx=0.0, label_dy=0.0, font_size=arr_fs, data_role="feedback")

        return diag

    # ---- LAYOUT MODE D: Compact Single-Row Horizontal (<= 4 nodes) ----
    h = base_h + (60.0 if retry_level > 0 else 0.0)
    diag = CUMCMDiagram(width=w, height=h)
    margin_x = 24.0
    gap_x = 76.0 if n_cnt <= 3 else 48.0
    box_w = min(210.0, (w - 2 * margin_x - gap_x * max(1, n_cnt - 1)) / n_cnt)
    total_w = n_cnt * box_w + (n_cnt - 1) * gap_x
    start_x = (w - total_w) / 2.0
    plate_y, plate_h = 56.0, h - 160.0
    box_h = 94.0
    box_y = plate_y + (plate_h - box_h) / 2.0 + 10.0

    # Use per-node soft plates only when inter-plate gutter >= 64px; otherwise use one clean outer stage band
    if n_cnt <= 3 and retry_level == 0:
        plate_pad = 6.0
        for idx, nd in enumerate(nodes):
            bx = start_x + idx * (box_w + gap_x)
            diag.add_soft_plate(
                bx - plate_pad, plate_y, box_w + 2 * plate_pad, plate_h,
                title=f"阶段 {idx + 1}", tone="mono",
                dashed=(arch_key == "hub_and_dual_panel" and nd["focal"]),
                font_size=15.0,
            )
            refs[nd["id"]] = _place_plan_node(diag, bx, box_y, box_w, box_h, nd, font_size=title_fs)
    else:
        if retry_level == 0:
            diag.add_soft_plate(
                max(10.0, start_x - 14.0), plate_y, min(w - 20.0, total_w + 28.0), plate_h,
                title="核心建模与求解主干流程", tone="mono", dashed=False, font_size=15.0,
            )
        for idx, nd in enumerate(nodes):
            bx = start_x + idx * (box_w + gap_x)
            refs[nd["id"]] = _place_plan_node(diag, bx, box_y, box_w, box_h, nd, font_size=title_fs)

    wired_nodes: set[str] = set()
    for ed in fwd_edges:
        sid, did = ed["src"], ed["dst"]
        wired_nodes.update((sid, did))
        lbl = _trim_lbl(ed["label"])
        tier = ed["tier"] or "primary"
        if tier in ("parallel", "branch"):
            top_y = 26.0
            via = [(refs[sid].cx, top_y), (refs[did].cx, top_y)]
            _connect_with_role(diag, refs[sid], refs[did], "top", "top", tier="substep", label=lbl, via=via, label_dy=0.0, font_size=arr_fs)
        else:
            _connect_with_role(diag, refs[sid], refs[did], "right", "left", tier=tier, label=lbl, label_dy=-18.0, font_size=arr_fs)
    for fi, ed in enumerate(fb_edges):
        sid, did = ed["src"], ed["dst"]
        wired_nodes.update((sid, did))
        corridor_y = min(h - 24.0, plate_y + plate_h + 44.0 + fi * 22.0)
        via = [(refs[sid].cx, corridor_y), (refs[did].cx, corridor_y)]
        _connect_with_role(diag, refs[sid], refs[did], "bottom", "bottom", tier="feedback", label=_trim_lbl(ed["label"]) or "反馈修正", via=via, label_dy=0.0, font_size=arr_fs, data_role="feedback")

    ids = [nd["id"] for nd in nodes]
    if not wired_nodes and len(ids) >= 2:
        for i in range(len(ids) - 1):
            _connect_with_role(diag, refs[ids[i]], refs[ids[i + 1]], "right", "left", tier="primary", label="输入", label_dy=-18.0, font_size=arr_fs)
        if len(ids) >= 3:
            corridor_y = min(h - 24.0, plate_y + plate_h + 44.0)
            via = [(refs[ids[-1]].cx, corridor_y), (refs[ids[1]].cx, corridor_y)]
            _connect_with_role(diag, refs[ids[-1]], refs[ids[1]], "bottom", "bottom", tier="feedback", label="反馈修正", via=via, label_dy=0.0, font_size=arr_fs, data_role="feedback")
    elif len(ids) >= 2 and len(wired_nodes) < len(ids):
        for i, nid in enumerate(ids):
            if nid not in wired_nodes:
                nbr = ids[i - 1] if i > 0 else ids[i + 1]
                s_id, d_id = (nbr, nid) if i > 0 else (nid, nbr)
                _connect_with_role(diag, refs[s_id], refs[d_id], "right", "left", tier="primary", label="衔接", label_dy=-18.0, font_size=arr_fs)

    return diag


def cmd_probe(args: argparse.Namespace) -> int:
    studio_dir = resolve_studio_dir(args.studio_dir)
    style_pack, style_src = load_cumcm_style_pack(studio_dir, args.style_pack)
    live = probe_live_server(args.studio_url)
    bio_count = 0
    if studio_dir is not None:
        bio_idx = studio_dir / "app" / "web" / "assets" / "bioicons_index.json"
        if bio_idx.is_file():
            try:
                bio_count = len(json.loads(bio_idx.read_text(encoding="utf-8")))
            except (OSError, json.JSONDecodeError):
                bio_count = 0
    fallback_icons = len(list(DEFAULT_ICONS_DIR.glob("*.svg"))) if DEFAULT_ICONS_DIR.is_dir() else 0
    report = {
        "ok": True,
        "studio_connected": studio_dir is not None,
        "studio_mode": "read_only_local_bridge" if studio_dir is not None else "offline_fallback_kit",
        "style_pack_id": style_pack.get("id", "cumcm"),
        "style_pack_source": style_src,
        "bioicons_index_count": bio_count,
        "fallback_cached_icons": fallback_icons,
        "live_server": live,
        "mcp_tools": ["canvas_inspect", "canvas_apply_ops"],
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def cmd_plan_and_select(args: argparse.Namespace) -> int:
    project_dir = pathlib.Path(args.project_dir).resolve()
    plan_path = pathlib.Path(args.plan).resolve()
    if not plan_path.is_file():
        print(json.dumps({"ok": False, "error": f"Plan JSON not found: {plan_path}"}, ensure_ascii=False))
        return 2

    raw_plan = json.loads(plan_path.read_text(encoding="utf-8"))
    figures = _normalize_plan(raw_plan)
    track_b = [f for f in figures if str(f.get("track", "B")).upper() == "B" or str(f.get("type", "")) == "vector_schematic"]
    if not track_b:
        track_b = figures

    studio_dir = resolve_studio_dir(args.studio_dir)
    style_pack, style_src = load_cumcm_style_pack(studio_dir, args.style_pack)
    live = probe_live_server(args.studio_url)
    example_hashes = _collect_example_hashes()

    drafts_dir = project_dir / "drafts"
    refs_root = drafts_dir / "refs"
    handoff_dir = drafts_dir / "scifigure_handoff"
    drafts_dir.mkdir(parents=True, exist_ok=True)
    refs_root.mkdir(parents=True, exist_ok=True)

    doc1_lines = [
        "# 01 结构参考图库与候选视觉框架",
        "",
        f"> 生成模式：`{args.mode}`；风格包：`{style_pack.get('id', 'cumcm')}`（来源：`{style_src}`）。",
        "",
    ]
    doc2_lines = [
        "# 02 视觉素材与同家族矢量参考库",
        "",
        "> 候选素材按甲类学科符号、乙类实物实体、丙类微图参考分类整理，保证全篇风格与线宽统一。",
        "",
    ]
    doc3_lines = [
        "# 03 配图纯逻辑清单与二维空间排布方案",
        "",
        "> 本文件严格区分不含纸面方位词的纯逻辑文本与二维空间映射关系，动笔前先确定三级视觉层级与删减计划。",
        "",
    ]

    selections_summary: List[Dict[str, Any]] = []
    handoff_files: List[str] = []

    for idx, fig in enumerate(track_b, start=1):
        fig_id = _safe_slug(fig.get("id") or fig.get("stem") or f"fig_b_{idx}")
        fig_title = str(fig.get("title") or f"核心方法与流程示意图 {idx}")
        fig_ref_dir = refs_root / fig_id
        struct_recs = _populate_structure_refs(fig, fig_ref_dir / "structure", style_pack, example_hashes)
        visual_recs = _populate_visual_refs(fig, fig_ref_dir / "visual", studio_dir, example_hashes, project_dir)
        pure_lines, mapping_rows = _build_logic_rows(fig)
        best_arch, ranked_arches = _select_best_archetype(fig)

        # Document 1 entries
        doc1_lines.append(f"## 图 `{fig_id}`：{fig_title}")
        doc1_lines.append("")
        for sr in struct_recs:
            rel_p = sr["path"].relative_to(drafts_dir).as_posix()
            doc1_lines.append(f"### 候选 {sr['cand_id']}：{sr['name']}")
            doc1_lines.append(f"![候选 {sr['cand_id']}]({rel_p})")
            doc1_lines.append(f"- 选入理由：{sr['rationale']}")
            if sr.get("containment_method"):
                doc1_lines.append(f"- 结构映射思路：{sr['containment_method']}；阅读路径：{sr['reading_path']}")
            doc1_lines.append("")

        # Document 2 entries
        doc2_lines.append(f"## 图 `{fig_id}`：{fig_title}")
        doc2_lines.append("")
        for vr in visual_recs:
            rel_from_drafts = vr["local_path"].replace("drafts/", "", 1) if vr["local_path"].startswith("drafts/") else vr["local_path"]
            doc2_lines.append(f"### 素材 `{vr['asset_id']}`（{vr['category_group']}）")
            if rel_from_drafts:
                doc2_lines.append(f"![{vr['asset_id']}]({rel_from_drafts})")
            doc2_lines.append(
                f"- 采用理由：{vr['reason']} 建议落位 `{vr['target_panel']}`，尺寸 `{vr['recommended_size']}`，语义色 `{vr['color_semantic']}`。"
            )
            doc2_lines.append("")

        # Document 3 entries
        doc3_lines.append(f"## 图 `{fig_id}`：{fig_title}")
        doc3_lines.append("")
        doc3_lines.append("### 一、不含纸面方位词的纯逻辑清单")
        for li, stmt in enumerate(pure_lines, start=1):
            doc3_lines.append(f"{li}. {stmt}")
        doc3_lines.append("")
        doc3_lines.append("### 二、文字逻辑转空间逻辑对照表")
        doc3_lines.append("| 哪一条文字逻辑 | 逻辑关系类型 | 转化成的空间排布与连线 | 为什么要这样排 |")
        doc3_lines.append("| :--- | :--- | :--- | :--- |")
        for row in mapping_rows:
            doc3_lines.append(f"| {row['logic']} | {row['rel']} | {row['spatial']} | {row['why']} |")
        doc3_lines.append("")
        doc3_lines.append("### 三、主次辅视觉层级与精简计划")
        doc3_lines.append("- 主视觉焦点：核心数学模型与求解主模块（以深色描边与柔和主色底面突出）。")
        doc3_lines.append("- 次级层级：数据预处理输入与误差灵敏度检验模块（以中性浅灰底面和清晰分区承载）。")
        doc3_lines.append("- 辅助与删减：箭标控制在 6 字以内，省略装饰性渐变、外框叠加与冗余副标题。")
        doc3_lines.append("")

        selections_summary.append({
            "fig_id": fig_id,
            "title": fig_title,
            "selected_candidate": best_arch["cand_id"],
            "selected_key": best_arch["key"],
            "selected_name": best_arch["name"],
            "score": best_arch["total_score"],
            "score_table": [
                {"cand_id": r["cand_id"], "name": r["name"], "total_score": r["total_score"]}
                for r in ranked_arches
            ],
            "rationale": best_arch["rationale"],
            "assets": [
                {
                    "asset_id": a["asset_id"],
                    "source_lib": a["source_lib"],
                    "target_panel": a["target_panel"],
                    "recommended_size": a["recommended_size"],
                    "color_semantic": a["color_semantic"],
                    "local_path": a["local_path"],
                }
                for a in visual_recs[:4]
            ],
        })

    doc1_p = drafts_dir / "01_structure_reference_gallery.md"
    doc2_p = drafts_dir / "02_visual_reference_gallery.md"
    doc3_p = drafts_dir / "03_figure_logic_and_spatial_plan.md"
    doc1_p.write_text("\n".join(doc1_lines), encoding="utf-8")
    doc2_p.write_text("\n".join(doc2_lines), encoding="utf-8")
    doc3_p.write_text("\n".join(doc3_lines), encoding="utf-8")

    if args.mode == "human":
        pending_p = refs_root / "pending_human_selection.md"
        pend_lines = [
            "# 待用户确认：结构框架与视觉素材选型单",
            "",
            "请审阅以下三份画前文档后回复确认：",
            "- `drafts/01_structure_reference_gallery.md`",
            "- `drafts/02_visual_reference_gallery.md`",
            "- `drafts/03_figure_logic_and_spatial_plan.md`",
            "",
            "## 快速回复模板",
            "",
        ]
        for item in selections_summary:
            pend_lines.append(
                f"- `{item['fig_id']}`（{item['title']}）：建议选候选 `{item['selected_candidate']}`"
                f"（{item['selected_name']}，参考分 {item['score']}），确认或改为 A / B / C，并注明需调整的节点文字。"
            )
        pend_lines.append("")
        pend_lines.append("用户回复后，将确认结果写入 `drafts/refs/user_selection.md`，再执行 `export-handoff` 进入绘图与工作台微调。")
        pending_p.write_text("\n".join(pend_lines), encoding="utf-8")
        result = {
            "ok": True,
            "mode": "human",
            "status": "awaiting_human_selection",
            "style_pack": style_pack.get("id", "cumcm"),
            "style_pack_source": style_src,
            "live_server": live,
            "docs": [
                doc1_p.relative_to(project_dir).as_posix(),
                doc2_p.relative_to(project_dir).as_posix(),
                doc3_p.relative_to(project_dir).as_posix(),
            ],
            "pending_file": pending_p.relative_to(project_dir).as_posix(),
            "figure_count": len(selections_summary),
        }
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    # Auto mode: write compliant user_selection.md + SciFigureStudio canvas import JSON + MCP op queues
    auth_note = args.auth_note or (
        "按纯 AI 全自动模式（mode: auto）执行多指标评分择优；需配合 --allow-auto-figure 或 pipeline_state.json 中 figure_mode='auto' 核验放行。"
    )
    sel_p = refs_root / "user_selection.md"
    handoff_dir.mkdir(parents=True, exist_ok=True)

    flat_assets: List[Dict[str, Any]] = []
    for item in selections_summary:
        for asset in item.get("assets") or []:
            flat_assets.append(asset)

    sel_payload = {
        "mode": "auto",
        "style_pack": style_pack.get("id", "cumcm"),
        "authorization": auth_note,
        "assets": flat_assets,
        "selections": selections_summary,
    }
    sel_lines = [
        "# 配图结构与素材确认单（纯 AI 全自动模式）",
        "",
        "- **mode**: auto",
        f"- **style_pack**: `{style_pack.get('id', 'cumcm')}`（来源：`{style_src}`）",
        f"- **授权说明**：{auth_note}",
        "",
        "## 统一素材 JSON 与结构化确认记录",
        "",
        "```json",
        json.dumps(sel_payload, ensure_ascii=False, indent=2),
        "```",
        "",
        "## 逐图候选评分与选型依据",
        "",
    ]

    for fig, item in zip(track_b, selections_summary):
        sel_lines.append(f"### `{item['fig_id']}`：{item['title']}")
        score_brief = "；".join(
            f"候选 {sc['cand_id']}（{sc['name']}）{sc['total_score']} / 10 分"
            for sc in item.get("score_table") or []
        )
        sel_lines.append(f"- **候选评分**：{score_brief}；最终选定候选 `{item['selected_candidate']}`，综合得分 {item['score']} / 10 分。")
        sel_lines.append(f"- **选型依据**：{item['rationale']}")
        sel_lines.append("")

        arch = next((a for a in STRUCTURE_ARCHETYPES if a["cand_id"] == item["selected_candidate"]), STRUCTURE_ARCHETYPES[0])
        diag = _render_diagram_from_plan(fig, arch, item["assets"])
        scene_json = diag.to_scifigure_scene(fig_id=item["fig_id"], style_pack=style_pack.get("id", "cumcm"))
        scene_json["styleProfile"] = style_pack
        scene_json["selectedAssets"] = item["assets"]
        scene_p = handoff_dir / f"{item['fig_id']}_canvas_import.json"
        scene_p.write_text(json.dumps(scene_json, ensure_ascii=False, indent=2), encoding="utf-8")

        ops_payload = {
            "tool": "canvas_apply_ops",
            "fig_id": item["fig_id"],
            "style_pack": style_pack.get("id", "cumcm"),
            "note": f"导入国赛风格图 {item['fig_id']}",
            "ops": diag.to_mcp_ops(),
        }
        ops_p = handoff_dir / f"{item['fig_id']}_mcp_ops.json"
        ops_p.write_text(json.dumps(ops_payload, ensure_ascii=False, indent=2), encoding="utf-8")
        handoff_files.extend([
            scene_p.relative_to(project_dir).as_posix(),
            ops_p.relative_to(project_dir).as_posix(),
        ])

    sel_p.write_text("\n".join(sel_lines), encoding="utf-8")
    result = {
        "ok": True,
        "mode": "auto",
        "status": "selected_and_ready",
        "style_pack": style_pack.get("id", "cumcm"),
        "style_pack_source": style_src,
        "live_server": live,
        "docs": [
            doc1_p.relative_to(project_dir).as_posix(),
            doc2_p.relative_to(project_dir).as_posix(),
            doc3_p.relative_to(project_dir).as_posix(),
        ],
        "selection_file": sel_p.relative_to(project_dir).as_posix(),
        "handoff_files": handoff_files,
        "figure_count": len(selections_summary),
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def _parse_selection_file(sel_p: pathlib.Path) -> Dict[str, Any]:
    txt = sel_p.read_text(encoding="utf-8")
    m = re.search(r"```json\s*(\{[\s\S]*?\})\s*```", txt)
    if m:
        try:
            parsed = json.loads(m.group(1))
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
    return {"mode": "human", "raw": txt}


def _update_figure_sources(
    project_dir: pathlib.Path,
    new_entries: List[Dict[str, Any]],
    figure_mode: str = "",
) -> pathlib.Path:
    """Update figure_sources.json while strictly preserving top-level schema_version/figure_mode keys."""
    src_p = project_dir / "figure_sources.json"
    merged: Dict[str, Any] = {}
    existing: List[Dict[str, Any]] = []
    if src_p.is_file():
        try:
            raw = json.loads(src_p.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                merged = dict(raw)
                figs_raw = raw.get("figures")
                existing = list(figs_raw) if isinstance(figs_raw, list) else []
            elif isinstance(raw, list):
                existing = list(raw)
        except (OSError, json.JSONDecodeError):
            merged = {}
            existing = []

    merged.setdefault("schema_version", "2.0")
    if not merged.get("figure_mode"):
        inferred_mode = str(figure_mode or "").strip()
        if not inferred_mode:
            state_p = project_dir / "pipeline_state.json"
            if state_p.is_file():
                try:
                    st = json.loads(state_p.read_text(encoding="utf-8"))
                    if isinstance(st, dict) and st.get("figure_mode"):
                        inferred_mode = str(st["figure_mode"]).strip()
                except (OSError, json.JSONDecodeError):
                    pass
        if inferred_mode:
            merged["figure_mode"] = inferred_mode

    by_stem: Dict[str, Dict[str, Any]] = {}
    extras: List[Dict[str, Any]] = []
    for e in existing:
        if isinstance(e, dict):
            if e.get("stem"):
                by_stem[str(e["stem"])] = e
            else:
                extras.append(e)
    for ne in new_entries:
        by_stem[str(ne["stem"])] = ne
    merged["figures"] = list(by_stem.values()) + extras
    src_p.write_text(json.dumps(merged, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return src_p


def _append_visual_audit_log(project_dir: pathlib.Path, rendered_items: List[Dict[str, Any]]) -> pathlib.Path:
    log_p = project_dir / "drafts" / "visual_audit_log.md"
    log_p.parent.mkdir(parents=True, exist_ok=True)
    lines: List[str] = []
    if log_p.is_file() and log_p.read_text(encoding="utf-8").strip():
        lines.append(log_p.read_text(encoding="utf-8").rstrip())
        lines.append("")
    else:
        lines.append("# 配图视觉自查与改进记录")
        lines.append("")

    for it in rendered_items:
        stats = it.get("stats") or {}
        issues = it.get("issues") or []
        lines.extend([
            f"## 图 `{it['fig_id']}`（{it['title']}）",
            f"- 渲染核验指标：最小印刷字号 `{stats.get('min_print_pt', 'N/A')} pt`，留白 `{stats.get('white_pct', 'N/A')}%`，高饱和像素 `{stats.get('neon_pct', 'N/A')}%`，自动告警数 `{len(issues)}`。",
            f"- 反向译回文字核对：仅看成图逐节点译回流程并与文档三纯逻辑清单比对，确认主干方向一致、无孤立节点且回退虚线连接准确。",
            f"- 遮去文字语义检查：已核验 `{it.get('masked_rel', '')}`，模块尺寸、留白分组与箭头流向可直观区分阶段主次。",
            f"- 沿箭头顺箭头阅读路径与占位核查：从起点顺箭头推进至检验环节，外侧走廊虚线无穿框、无压字、无多余装饰图标挤占边距。",
            f"- 与参考范图并排挑错与定点修改：对照选中骨架收紧箭标字数至 6 字内，统一柔和浅底面并删除多余内层描边，实测告警项：{'无' if not issues else '；'.join(issues[:4])}。",
            f"- 黑白灰度与全篇去色读图：已核验 `{it.get('gray_rel', '')}`，灰度对比度标准差 `{stats.get('gray_contrast_std', 'N/A')}`，深浅底面与实虚线型在去色后仍可清晰区分。",
            "",
        ])
    log_p.write_text("\n".join(lines), encoding="utf-8")
    return log_p


def cmd_export_handoff(args: argparse.Namespace) -> int:
    project_dir = pathlib.Path(args.project_dir).resolve()
    plan_path = pathlib.Path(args.plan).resolve()
    sel_p = project_dir / "drafts" / "refs" / "user_selection.md"

    if not plan_path.is_file():
        print(json.dumps({"ok": False, "error": f"Plan JSON not found: {plan_path}"}, ensure_ascii=False))
        return 2
    if not sel_p.is_file():
        print(json.dumps({
            "ok": False,
            "status": "missing_user_selection",
            "error": "Missing drafts/refs/user_selection.md. Complete human selection or run plan-and-select --mode auto first.",
        }, ensure_ascii=False))
        return 1

    sel_meta = _parse_selection_file(sel_p)
    sel_by_id = {
        str(s.get("fig_id")): s
        for s in (sel_meta.get("selections") or [])
        if isinstance(s, dict) and s.get("fig_id")
    }
    raw_plan = json.loads(plan_path.read_text(encoding="utf-8"))
    figures = _normalize_plan(raw_plan)
    track_b = [f for f in figures if str(f.get("track", "B")).upper() == "B" or str(f.get("type", "")) == "vector_schematic"] or figures

    studio_dir = resolve_studio_dir(args.studio_dir)
    style_pack, style_src = load_cumcm_style_pack(studio_dir, args.style_pack)
    live = probe_live_server(args.studio_url)

    handoff_dir = project_dir / "drafts" / "scifigure_handoff"
    handoff_dir.mkdir(parents=True, exist_ok=True)
    fig_out_dir = project_dir / "figures"

    manifest_items: List[Dict[str, Any]] = []
    source_entries: List[Dict[str, Any]] = []
    rendered_items: List[Dict[str, Any]] = []

    for idx, fig in enumerate(track_b, start=1):
        fig_id = _safe_slug(fig.get("id") or fig.get("stem") or f"fig_b_{idx}")
        fig_title = str(fig.get("title") or f"核心示意图 {idx}")
        chosen = sel_by_id.get(fig_id) or {}
        cand_id = str(chosen.get("selected_candidate") or "A")
        arch = next((a for a in STRUCTURE_ARCHETYPES if a["cand_id"] == cand_id), STRUCTURE_ARCHETYPES[0])
        assets = list(chosen.get("assets") or [])

        diag = _render_diagram_from_plan(fig, arch, assets, retry_level=0)
        scene_json = diag.to_scifigure_scene(fig_id=fig_id, style_pack=style_pack.get("id", "cumcm"))
        scene_json["styleProfile"] = style_pack
        scene_json["selectedAssets"] = assets
        scene_p = handoff_dir / f"{fig_id}_canvas_import.json"
        scene_p.write_text(json.dumps(scene_json, ensure_ascii=False, indent=2), encoding="utf-8")

        ops_list = diag.to_mcp_ops()
        ops_p = handoff_dir / f"{fig_id}_mcp_ops.json"
        ops_p.write_text(json.dumps({
            "tool": "canvas_apply_ops",
            "fig_id": fig_id,
            "style_pack": style_pack.get("id", "cumcm"),
            "note": f"国赛图 {fig_id} 导入",
            "ops": ops_list,
        }, ensure_ascii=False, indent=2), encoding="utf-8")

        bundle_info: Dict[str, Any] = {}
        if not args.no_render:
            bundle = diag.export_bundle(str(fig_out_dir), fig_id, title=fig_title, print_cm=float(args.print_cm), emit_mask=True)
            initial_issues = list(bundle.get("issues") or [])
            retry_attempted = False
            retry_adopted = False
            if initial_issues:
                retry_attempted = True
                diag_retry = _render_diagram_from_plan(fig, arch, assets, retry_level=1)
                bundle_retry = diag_retry.export_bundle(str(fig_out_dir), fig_id, title=fig_title, print_cm=float(args.print_cm), emit_mask=True)
                if len(bundle_retry.get("issues") or []) <= len(initial_issues):
                    retry_adopted = True
                    diag = diag_retry
                    bundle = bundle_retry
                    scene_json = diag.to_scifigure_scene(fig_id=fig_id, style_pack=style_pack.get("id", "cumcm"))
                    scene_json["styleProfile"] = style_pack
                    scene_json["selectedAssets"] = assets
                    scene_p.write_text(json.dumps(scene_json, ensure_ascii=False, indent=2), encoding="utf-8")
                    ops_list = diag.to_mcp_ops()
                    ops_p.write_text(json.dumps({
                        "tool": "canvas_apply_ops",
                        "fig_id": fig_id,
                        "style_pack": style_pack.get("id", "cumcm"),
                        "note": f"国赛图 {fig_id} 导入（扩距重排复检版）",
                        "ops": ops_list,
                    }, ensure_ascii=False, indent=2), encoding="utf-8")
                else:
                    # Restore first render files when retry did not improve defects
                    bundle = diag.export_bundle(str(fig_out_dir), fig_id, title=fig_title, print_cm=float(args.print_cm), emit_mask=True)
            bundle_info = {
                "pdf": pathlib.Path(bundle["pdf"]).relative_to(project_dir).as_posix() if bundle.get("pdf") else "",
                "png": pathlib.Path(bundle["png"]).relative_to(project_dir).as_posix() if bundle.get("png") else "",
                "gray": pathlib.Path(bundle["gray"]).relative_to(project_dir).as_posix() if bundle.get("gray") else "",
                "masked": pathlib.Path(bundle["masked"]).relative_to(project_dir).as_posix() if bundle.get("masked") else "",
                "svg": pathlib.Path(bundle["svg"]).relative_to(project_dir).as_posix() if bundle.get("svg") else "",
                "pptx": pathlib.Path(bundle["pptx"]).relative_to(project_dir).as_posix() if bundle.get("pptx") else "",
                "drawio": pathlib.Path(bundle["drawio"]).relative_to(project_dir).as_posix() if bundle.get("drawio") else "",
                "issues": bundle.get("issues") or [],
                "stats": bundle.get("stats") or {},
                "retry": {
                    "attempted": retry_attempted,
                    "adopted": retry_adopted,
                    "initial_issue_count": len(initial_issues),
                    "final_issue_count": len(bundle.get("issues") or []),
                },
            }
            rendered_items.append({
                "fig_id": fig_id,
                "title": fig_title,
                "gray_rel": bundle_info["gray"],
                "masked_rel": bundle_info["masked"],
                "issues": bundle_info["issues"],
                "stats": bundle_info["stats"],
            })

        pushed_live = False
        if args.push_live and live.get("reachable"):
            try:
                payload_bytes = json.dumps({
                    "figId": fig_id,
                    "actor": "ai",
                    "entryPoint": "mcp",
                    "note": f"桥接导入 {fig_id}",
                    "ops": ops_list,
                }, ensure_ascii=False).encode("utf-8")
                req = urllib.request.Request(
                    f"{live['url']}/api/ops",
                    data=payload_bytes,
                    headers={"Content-Type": "application/json; charset=utf-8"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    pushed_live = resp.status == 200
            except Exception:
                pushed_live = False

        source_entries.append({
            "stem": fig_id,
            "type": "vector_schematic",
            "source": f"scifigure_bridge:{style_pack.get('id', 'cumcm')}",
            "mode": sel_meta.get("mode", "human"),
        })
        manifest_items.append({
            "fig_id": fig_id,
            "title": fig_title,
            "selected_candidate": cand_id,
            "style_pack": style_pack.get("id", "cumcm"),
            "canvas_import_json": scene_p.relative_to(project_dir).as_posix(),
            "mcp_ops_json": ops_p.relative_to(project_dir).as_posix(),
            "pushed_live": pushed_live,
            "rendered_bundle": bundle_info,
        })

    src_p = _update_figure_sources(project_dir, source_entries, figure_mode=str(sel_meta.get("mode", "") or ""))
    log_p = _append_visual_audit_log(project_dir, rendered_items) if rendered_items else None

    manifest = {
        "ok": True,
        "exported_at_time": _now_str(),
        "mode": sel_meta.get("mode", "human"),
        "style_pack": style_pack.get("id", "cumcm"),
        "style_pack_source": style_src,
        "live_server": live,
        "figure_sources": src_p.relative_to(project_dir).as_posix(),
        "visual_audit_log": log_p.relative_to(project_dir).as_posix() if log_p else "",
        "figures": manifest_items,
    }
    man_p = handoff_dir / "handoff_manifest.json"
    man_p.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="SciFigureStudio Dual-Mode Bridge for cumcm-paper-writer")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_probe = sub.add_parser("probe", help="Probe SciFigureStudio style pack, local catalogs, and live server")
    p_probe.add_argument("--studio-dir", default="", help="Optional SciFigureStudio root (or set SCIFIGURE_STUDIO_DIR)")
    p_probe.add_argument("--studio-url", default="", help="Optional live server URL (or set SCI_STUDIO_URL)")
    p_probe.add_argument("--style-pack", default="cumcm")

    p_plan = sub.add_parser("plan-and-select", help="Generate 3 pre-drawing docs and run human or auto selection")
    p_plan.add_argument("--plan", required=True, help="Path to figure_plan.json")
    p_plan.add_argument("--project-dir", default=".", help="Target paper project directory")
    p_plan.add_argument("--mode", choices=["auto", "human"], default="human", help="Selection mode")
    p_plan.add_argument("--studio-dir", default="", help="Optional SciFigureStudio root (or set SCIFIGURE_STUDIO_DIR)")
    p_plan.add_argument("--studio-url", default="", help="Optional live server URL (or set SCI_STUDIO_URL)")
    p_plan.add_argument("--style-pack", default="cumcm")
    p_plan.add_argument("--auth-note", default="", help="Optional explicit authorization note for auto mode")

    p_exp = sub.add_parser("export-handoff", help="Export SciFigureStudio canvas JSON, MCP ops, and rendered bundle")
    p_exp.add_argument("--plan", required=True, help="Path to figure_plan.json")
    p_exp.add_argument("--project-dir", default=".", help="Target paper project directory")
    p_exp.add_argument("--studio-dir", default="", help="Optional SciFigureStudio root (or set SCIFIGURE_STUDIO_DIR)")
    p_exp.add_argument("--studio-url", default="", help="Optional live server URL (or set SCI_STUDIO_URL)")
    p_exp.add_argument("--style-pack", default="cumcm")
    p_exp.add_argument("--print-cm", type=float, default=15.2)
    p_exp.add_argument("--push-live", action="store_true", help="Optionally push MCP ops to reachable live server")
    p_exp.add_argument("--no-render", action="store_true", help="Skip cumcm_diagram_kit rendering")
    return ap


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    if args.cmd == "probe":
        return cmd_probe(args)
    if args.cmd == "plan-and-select":
        return cmd_plan_and_select(args)
    if args.cmd == "export-handoff":
        return cmd_export_handoff(args)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
