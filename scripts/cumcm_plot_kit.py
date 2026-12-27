r"""CUMCM Publication-Grade Scientific Plotting Engine (Matplotlib/Seaborn).

Upgraded from Round 1 cross-model diagnostics:
  - Automatic Matplotlib geometric collision detector `check_mpl_collisions(fig)` run inside
    `save_cumcm_fig()` (catches overlapping annotations/labels & axes overflow before saving!)
  - Auto-sanitizes Unicode minus U+2212 -> ASCII '-' under SimSun font so minus signs never vanish
  - Calibrated B&W grayscale luminance separation + vector hatching (`""`, `"///"`, `"..."`) for
    adjacent bars & tornado charts
  - Added `plot_tornado_sensitivity()` & `plot_grouped_comparison_bars()` alongside A/B/C/D archetypes
  - Exports vector PDF + 600 DPI color PNG + 600 DPI B&W gray PNG + objective metrics & collision log
"""

import os
import re
from typing import Dict, List, Optional, Sequence, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import matplotlib.ticker as mticker
from matplotlib.patches import Polygon as MplPolygon, Circle as MplCircle, Rectangle
import numpy as np
from PIL import Image

CM_TO_IN = 1.0 / 2.54
FULL_W_CM = 15.2
COMPACT_W_CM = 12.6
HALF_W_CM = 7.4

# Calibrated CUMCM Muted Academic Palette (high B&W grayscale luminance separation!)
CUMCM_COLORS = {
    "navy": "#1D446B",      # L~60  (darkest primary)
    "steel": "#6492BA",     # L~140 (light cool partner for B&W separation!)
    "coral": "#B94833",     # L~102 (accent / threshold / emergency)
    "teal": "#2B7A69",      # L~96  (secondary series / feasible bound)
    "ochre": "#D68C32",     # L~154 (bright warm partner / C class / Oracle)
    "indigo": "#4B4E91",    # L~84  (quaternary)
    "slate": "#5C6773",     # L~102 (neutral baseline / grid)
    "dark": "#1F2933",      # L~40  (ink / axes)
    "light_gray": "#D9DFE6",
    "soft_blue": "#DCE8F4",
    "soft_teal": "#D8EFE9",
    "soft_coral": "#F6DFDA",
    "soft_ochre": "#F5E8CE",
    "soft_gray": "#EEF1F4",
}

SERIES_CYCLE = [
    CUMCM_COLORS["navy"],
    CUMCM_COLORS["ochre"],
    CUMCM_COLORS["coral"],
    CUMCM_COLORS["steel"],
    CUMCM_COLORS["teal"],
    CUMCM_COLORS["slate"],
]

HATCH_CYCLE = ["", "///", "...", "\\\\\\", "xxx"]

CMAPS = {
    "temp": "RdYlBu_r",
    "conc": "YlGnBu",
    "cost": "GnBu",
    "error": "magma_r",
    "sens": "RdBu_r",
}

_RAW_ASCII_MATH_RE = re.compile(
    r"(?<![A-Za-z0-9_])(?:[α-ωΑ-Ω]_[A-Za-z0-9]+|[a-zA-Z]_[a-zA-Z]{2,}(?![A-Za-z0-9_])|[a-zA-Z]\*\([a-zA-Z0-9,\s]+\))"
)
_RAW_DOUBLE_HYPHEN_RE = re.compile(r"--+")
_CONTOUR_NUM_TEXT_RE = re.compile(r"^[+-−]?\d+(?:\.\d+)?%?$")
_FILE_EXT_RE = re.compile(r"\.(?:py|csv|json|xlsx|xls|png|pdf|svg|pptx|tex|md|txt|m|jl|r)\b", re.I)


def _wcag_relative_luminance(rgb) -> float:
    def _lin(ch: float) -> float:
        c = max(0.0, min(1.0, float(ch)))
        if c <= 0.04045:
            return c / 12.92
        return ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * _lin(rgb[0]) + 0.7152 * _lin(rgb[1]) + 0.0722 * _lin(rgb[2])


def _wcag_contrast_ratio(rgb1, rgb2) -> float:
    l1 = _wcag_relative_luminance(rgb1)
    l2 = _wcag_relative_luminance(rgb2)
    hi, lo = (l1, l2) if l1 >= l2 else (l2, l1)
    num = hi + 0.05
    den = lo + 0.05
    return num / den


def _sample_bg_rgba_at_point(ax, x_data: float, y_data: float, max_zorder: float):
    """Sample rendered RGBA of the topmost QuadMesh/AxesImage under (x_data, y_data)."""
    candidates = []
    for im in ax.images:
        if im.get_visible() and im.get_zorder() <= max_zorder:
            candidates.append((im.get_zorder(), 1, "image", im))
    for col in ax.collections:
        if col.get_visible() and col.__class__.__name__ == "QuadMesh" and col.get_zorder() <= max_zorder:
            candidates.append((col.get_zorder(), 0, "mesh", col))
    if not candidates:
        return None
    candidates.sort(key=lambda it: (it[0], it[1]), reverse=True)

    for _, _, kind, artist in candidates:
        try:
            if kind == "image":
                arr = artist.get_array()
                if arr is None or arr.ndim < 2:
                    continue
                ny, nx = arr.shape[0], arr.shape[1]
                if ny <= 0 or nx <= 0:
                    continue
                left, right, bottom, top = [float(v) for v in artist.get_extent()]
                if abs(right - left) < 1e-12 or abs(top - bottom) < 1e-12:
                    continue
                u = (x_data - left) / (right - left)
                if getattr(artist, "origin", "upper") == "lower":
                    v = (y_data - bottom) / (top - bottom)
                else:
                    v = (y_data - top) / (bottom - top)
                if not (0.0 <= u <= 1.0 and 0.0 <= v <= 1.0):
                    continue
                ix = int(np.clip(np.floor(u * nx), 0, nx - 1))
                iy = int(np.clip(np.floor(v * ny), 0, ny - 1))
                val = arr[iy, ix]
                if np.ma.is_masked(val):
                    continue
                if arr.ndim == 2:
                    fval = float(val)
                    if not np.isfinite(fval):
                        continue
                    rgba = list(artist.cmap(artist.norm(fval)))
                else:
                    px = np.asarray(val, dtype=float)
                    if np.issubdtype(arr.dtype, np.integer):
                        px = px / 255.0
                    rgba = [float(px[0]), float(px[1]), float(px[2]), float(px[3]) if len(px) >= 4 else 1.0]
                alpha_m = artist.get_alpha()
                if alpha_m is not None:
                    rgba[3] *= float(alpha_m)
                return tuple(rgba)
            else:
                arr = artist.get_array()
                if arr is None or not hasattr(artist, "get_coordinates"):
                    continue
                coords = np.asarray(artist.get_coordinates(), dtype=float)
                if coords.ndim != 3 or coords.shape[2] < 2:
                    continue
                x_all = coords[..., 0]
                y_all = coords[..., 1]
                xmin_m, xmax_m = float(np.nanmin(x_all)), float(np.nanmax(x_all))
                ymin_m, ymax_m = float(np.nanmin(y_all)), float(np.nanmax(y_all))
                if not (xmin_m <= x_data <= xmax_m and ymin_m <= y_data <= ymax_m):
                    continue
                ny_v, nx_v = coords.shape[0], coords.shape[1]
                if arr.ndim == 2:
                    ny_a, nx_a = arr.shape
                elif arr.ndim == 1 and (ny_v - 1) * (nx_v - 1) == arr.size:
                    ny_a, nx_a = ny_v - 1, nx_v - 1
                    arr = arr.reshape(ny_a, nx_a)
                elif arr.ndim == 1 and ny_v * nx_v == arr.size:
                    ny_a, nx_a = ny_v, nx_v
                    arr = arr.reshape(ny_a, nx_a)
                else:
                    continue
                if ny_a == ny_v - 1 and nx_a == nx_v - 1:
                    cx = 0.25 * (x_all[:-1, :-1] + x_all[:-1, 1:] + x_all[1:, :-1] + x_all[1:, 1:])
                    cy = 0.25 * (y_all[:-1, :-1] + y_all[:-1, 1:] + y_all[1:, :-1] + y_all[1:, 1:])
                elif ny_a == ny_v and nx_a == nx_v:
                    cx, cy = x_all, y_all
                else:
                    continue
                x_span = max(1e-12, xmax_m - xmin_m)
                y_span = max(1e-12, ymax_m - ymin_m)
                dist2 = ((cx - x_data) / x_span) ** 2 + ((cy - y_data) / y_span) ** 2
                iy, ix = np.unravel_index(int(np.nanargmin(dist2)), cx.shape)
                val = arr[iy, ix]
                if np.ma.is_masked(val):
                    continue
                fval = float(val)
                if not np.isfinite(fval):
                    continue
                rgba = list(artist.cmap(artist.norm(fval)))
                alpha_m = artist.get_alpha()
                if alpha_m is not None:
                    rgba[3] *= float(alpha_m)
                return tuple(rgba)
        except Exception:
            continue
    return None


def _pt_to_bbox_dist(px: float, py: float, bb) -> float:
    dx = max(bb.x0 - px, 0.0, px - bb.x1)
    dy = max(bb.y0 - py, 0.0, py - bb.y1)
    return float(np.hypot(dx, dy))


def sanitize_label(s: str) -> str:
    """Prevent missing Unicode minus (U+2212) glyphs under SimSun in Matplotlib."""
    if not isinstance(s, str):
        return str(s)
    return s.replace("\u2212", "-")


class _SafeMathtextFormatter(mticker.Formatter):
    """Wrap log/scientific formatters so minus signs render via STIX \\mathrm instead of SimSun \\mathdefault."""

    def __init__(self, orig):
        self._orig = orig

    def set_locs(self, locs):
        super().set_locs(locs)
        if hasattr(self._orig, "set_locs"):
            self._orig.set_locs(locs)

    def set_axis(self, axis):
        super().set_axis(axis)
        if hasattr(self._orig, "set_axis"):
            self._orig.set_axis(axis)

    def get_offset(self):
        if hasattr(self._orig, "get_offset"):
            s = self._orig.get_offset()
            if isinstance(s, str):
                return s.replace("\\mathdefault", "\\mathrm").replace("\u2212", "-")
            return s
        return ""

    def __call__(self, x, pos=None):
        s = self._orig(x, pos)
        if not isinstance(s, str) or not s:
            return s
        return s.replace("\\mathdefault", "\\mathrm").replace("\u2212", "-")


def sanitize_log_axes(fig) -> None:
    """Ensure log/symlog & math-text tick formatters never emit SimSun U+2212 tofu glyphs."""
    for ax in fig.axes:
        axes_objs = [ax.xaxis, ax.yaxis]
        if hasattr(ax, "zaxis"):
            axes_objs.append(ax.zaxis)
        for axis in axes_objs:
            is_log = axis.get_scale() in ("log", "symlog")
            for getter, setter in (
                (axis.get_major_formatter, axis.set_major_formatter),
                (axis.get_minor_formatter, axis.set_minor_formatter),
            ):
                orig = getter()
                if orig is None or isinstance(orig, _SafeMathtextFormatter):
                    continue
                is_math_fmt = isinstance(orig, mticker.LogFormatter) or (
                    isinstance(orig, mticker.ScalarFormatter) and getattr(orig, "_useMathText", False)
                )
                if is_log or is_math_fmt:
                    setter(_SafeMathtextFormatter(orig))
            off_txt = axis.get_offset_text()
            if off_txt is not None and off_txt.get_text():
                cur = off_txt.get_text()
                cleaned = cur.replace("\\mathdefault", "\\mathrm").replace("\u2212", "-")
                if cleaned != cur:
                    off_txt.set_text(cleaned)


def _rasterize_dense_artists_for_svg(fig, face_threshold: int = 1000) -> int:
    """Rasterize high-density meshes/3D surfaces/images before SVG save while preserving all axes/text as vectors."""
    rasterized_count = 0
    for ax in fig.axes:
        for img in ax.images:
            if not img.get_rasterized():
                img.set_rasterized(True)
                rasterized_count += 1
        for col in ax.collections:
            cls_name = col.__class__.__name__
            if cls_name in ("QuadContourSet", "QuadContourSet3D"):
                continue
            is_dense = cls_name in ("QuadMesh", "Poly3DCollection")
            if not is_dense and hasattr(col, "get_paths"):
                try:
                    paths = col.get_paths()
                    if len(paths) > face_threshold:
                        is_dense = True
                    else:
                        v_total = 0
                        for p in paths:
                            v_total += len(p.vertices)
                            if v_total > face_threshold * 4:
                                is_dense = True
                                break
                except Exception:
                    pass
            if not is_dense and hasattr(col, "get_array"):
                try:
                    arr = col.get_array()
                    if arr is not None and np.size(arr) > face_threshold:
                        is_dense = True
                except Exception:
                    pass
            if is_dense and not col.get_rasterized():
                col.set_rasterized(True)
                rasterized_count += 1
        if len(ax.patches) > face_threshold:
            for p in ax.patches:
                if not p.get_rasterized():
                    p.set_rasterized(True)
                    rasterized_count += 1
    return rasterized_count


def load_verified_ledger(ledger_path: str) -> Dict[str, object]:
    """Load verified_ledger.json (canonical entries list or key-value dict) for single-source Track A plotting."""
    import json
    if not os.path.isfile(ledger_path):
        raise FileNotFoundError(f"Verified ledger not found: {ledger_path}")
    with open(ledger_path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    entries = []
    if isinstance(data, list):
        entries = data
    elif isinstance(data, dict):
        for k in ("entries", "metrics", "ledger", "items"):
            if isinstance(data.get(k), list):
                entries = data[k]
                break
    else:
        raise ValueError(f"Verified ledger must be a JSON object or list: {ledger_path}")
    by_key = {}
    for ent in entries:
        if isinstance(ent, dict) and ent.get("key") is not None:
            by_key[str(ent["key"])] = ent.get("value")
    out: Dict[str, object] = dict(data) if isinstance(data, dict) else {}
    out["entries"] = entries
    out["by_key"] = by_key
    return out


def apply_cumcm_style(base_font_pt: float = 9.2) -> None:
    """Configure Matplotlib rcParams harmonized with cumcm.cls XeLaTeX body."""
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["SimSun", "Microsoft YaHei", "SimHei", "DejaVu Sans"],
        "font.serif": ["Times New Roman", "SimSun", "DejaVu Serif"],
        "mathtext.fontset": "stix",
        "axes.unicode_minus": False,
        "svg.fonttype": "none",
        "font.size": base_font_pt,
        "axes.titlesize": base_font_pt + 0.8,
        "axes.titleweight": "normal",
        "axes.titlepad": 6.5,
        "axes.labelsize": base_font_pt,
        "axes.labelpad": 4.5,
        "axes.edgecolor": CUMCM_COLORS["dark"],
        "axes.linewidth": 0.8,
        "axes.prop_cycle": plt.cycler(color=SERIES_CYCLE),
        "xtick.labelsize": base_font_pt - 0.9,
        "ytick.labelsize": base_font_pt - 0.9,
        "xtick.direction": "out",
        "ytick.direction": "out",
        "xtick.major.width": 0.75,
        "ytick.major.width": 0.75,
        "xtick.major.size": 3.2,
        "ytick.major.size": 3.2,
        "legend.frameon": False,
        "legend.fontsize": base_font_pt - 0.9,
        "grid.color": CUMCM_COLORS["light_gray"],
        "grid.linestyle": "--",
        "grid.linewidth": 0.55,
        "grid.alpha": 0.65,
        "lines.linewidth": 1.65,
        "lines.markersize": 4.8,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "savefig.facecolor": "white",
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
    })


def despine(ax, keep_box: bool = False, grid: Optional[str] = "y") -> None:
    if not keep_box:
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
    else:
        for side in ("top", "right", "bottom", "left"):
            ax.spines[side].set_visible(True)
            ax.spines[side].set_linewidth(0.75)
    ax.set_axisbelow(True)
    if grid in ("x", "y", "both"):
        ax.grid(True, axis=grid, zorder=0)
    else:
        ax.grid(False)


def sync_3d_annotations(fig) -> None:
    """Refresh all dynamic 3D-to-2D projected callouts & 3D zoom-inset connectors before layout/save."""
    for ax in fig.axes:
        for txt in ax.texts:
            if hasattr(txt, "sync_projection"):
                try:
                    txt.sync_projection()
                except Exception:
                    pass
    for ln in list(getattr(fig, "lines", [])) + list(getattr(fig, "artists", [])):
        if hasattr(ln, "sync_endpoints"):
            try:
                ln.sync_endpoints()
            except Exception:
                pass


def check_mpl_collisions(fig) -> List[str]:
    """Automated renderer-based bounding-box audit for 2D & 3D Matplotlib text overlaps & clipping."""
    # Auto-sanitize log-axis formatters and any U+2212 in all figure texts first
    sanitize_log_axes(fig)
    sync_3d_annotations(fig)
    for ax in fig.axes:
        ax_lbls = [ax.title, ax.xaxis.label, ax.yaxis.label]
        if hasattr(ax, "zaxis"):
            ax_lbls.append(ax.zaxis.label)
        for t in list(ax.texts) + ax_lbls:
            if t.get_text() and "\u2212" in t.get_text():
                t.set_text(sanitize_label(t.get_text()))
    fig.canvas.draw()
    sync_3d_annotations(fig)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    fig_bbox = fig.get_window_extent(renderer)
    collisions = []
    inset_axes_bbs = [
        (oi, oax.get_window_extent(renderer))
        for oi, oax in enumerate(fig.axes)
        if oax.get_visible() and getattr(oax, "_cumcm_3d_inset", False)
    ]
    cbar_axes_bbs = [
        (oi, oax.get_window_extent(renderer))
        for oi, oax in enumerate(fig.axes)
        if oax.get_visible() and _is_colorbar_axes(oax, fig)
    ]

    for ai, ax in enumerate(fig.axes):
        is_3d = hasattr(ax, "get_proj")
        boxes = []
        text_entries = []
        for t in ax.texts:
            txt = t.get_text().strip()
            if not txt or not t.get_visible():
                continue
            bb_patch = t.get_bbox_patch()
            bb = bb_patch.get_window_extent(renderer) if bb_patch is not None else t.get_window_extent(renderer)
            if bb.width <= 0 or bb.height <= 0:
                continue
            if t.get_fontsize() < 6.8:
                collisions.append(f"TINY_MPL_FONT[ax{ai}]: '{txt[:14]}' fontsize={t.get_fontsize():.1f}pt (<6.8pt)")
            boxes.append((txt[:14], bb, bb_patch is not None))
            text_entries.append((t, txt, bb, bb_patch))
            # Check overflow outside figure canvas
            if bb.x0 < fig_bbox.x0 - 2 or bb.x1 > fig_bbox.x1 + 2 or bb.y0 < fig_bbox.y0 - 2 or bb.y1 > fig_bbox.y1 + 2:
                collisions.append(f"CLIP_FIG[ax{ai}]: '{txt[:16]}'")
        # Pairwise text-text overlap inside same axes (covers both 2D texts & 3D annotate_3d_detail boxes)
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                n1, b1, _ = boxes[i]
                n2, b2, _ = boxes[j]
                ox = min(b1.x1, b2.x1) - max(b1.x0, b2.x0)
                oy = min(b1.y1, b2.y1) - max(b1.y0, b2.y0)
                if ox > 2.5 and oy > 2.5:
                    collisions.append(f"OVERLAP_TEXT[ax{ai}]: '{n1}' <> '{n2}'")

        # Dedicated Axes3D collision & quality audit branch
        if is_3d:
            # Check 3D callout boxes against inset axes, colorbars, and 3D axis/tick labels
            lbl_bbs_3d = []
            for lname, lobj in (("xlabel", ax.xaxis.label), ("ylabel", ax.yaxis.label), ("zlabel", ax.zaxis.label)):
                if lobj is not None and lobj.get_visible() and lobj.get_text().strip():
                    lbb = lobj.get_window_extent(renderer)
                    if lbb.width > 1.0 and lbb.height > 1.0:
                        lbl_bbs_3d.append((lname, lobj.get_text().strip()[:14], lbb))
            tick_bbs_3d = []
            for t_axis in (ax.xaxis, ax.yaxis, ax.zaxis):
                for tl in t_axis.get_ticklabels():
                    if tl is not None and tl.get_visible() and tl.get_text().strip():
                        tbb = tl.get_window_extent(renderer)
                        if tbb.width > 1.0 and tbb.height > 1.0:
                            tick_bbs_3d.append((tl.get_text().strip()[:10], tbb))
            for n1, b1, _ in boxes:
                for oi, ibb in inset_axes_bbs:
                    ox = min(b1.x1, ibb.x1) - max(b1.x0, ibb.x0)
                    oy = min(b1.y1, ibb.y1) - max(b1.y0, ibb.y0)
                    if ox > 2.5 and oy > 2.5:
                        collisions.append(f"CALLOUT_OVER_INSET[ax{ai}]: 3D callout '{n1}' overlaps inset ax{oi}")
                        break
                for oi, cbb in cbar_axes_bbs:
                    ox = min(b1.x1, cbb.x1) - max(b1.x0, cbb.x0)
                    oy = min(b1.y1, cbb.y1) - max(b1.y0, cbb.y0)
                    if ox > 2.5 and oy > 2.5:
                        collisions.append(f"CALLOUT_OVER_COLORBAR[ax{ai}]: 3D callout '{n1}' overlaps colorbar ax{oi}")
                        break
                for lname, ltxt, lbb in lbl_bbs_3d:
                    ox = min(b1.x1, lbb.x1) - max(b1.x0, lbb.x0)
                    oy = min(b1.y1, lbb.y1) - max(b1.y0, lbb.y0)
                    if ox > 2.5 and oy > 2.5:
                        collisions.append(f"CALLOUT_OVER_3D_LABEL[ax{ai}]: 3D callout '{n1}' overlaps {lname} '{ltxt}'")
                        break
                for ttxt, tbb in tick_bbs_3d:
                    ox = min(b1.x1, tbb.x1) - max(b1.x0, tbb.x0)
                    oy = min(b1.y1, tbb.y1) - max(b1.y0, tbb.y0)
                    if ox > 3.0 and oy > 3.0:
                        collisions.append(f"CALLOUT_OVER_3D_TICK[ax{ai}]: 3D callout '{n1}' overlaps 3D tick '{ttxt}'")
                        break
            # Check 3D callout leader arrows slicing across 3D axis labels
            for tobj, ttxt_full, _, _ in text_entries:
                ap = getattr(tobj, "arrow_patch", None)
                if ap is None or not ap.get_visible() or not lbl_bbs_3d:
                    continue
                try:
                    ap_path = ap.get_path()
                    if ap_path is None or len(ap_path.vertices) < 2:
                        continue
                    interp = ap_path.interpolated(24)
                    pts_a = ap.get_transform().transform(interp.vertices)
                    if len(pts_a) >= 6:
                        trim = max(1, len(pts_a) // 10)
                        interior = pts_a[trim:-trim]
                    else:
                        interior = pts_a
                    for lname, ltxt, lbb in lbl_bbs_3d:
                        inside_a = (
                            (interior[:, 0] > lbb.x0 + 1.0) & (interior[:, 0] < lbb.x1 - 1.0)
                            & (interior[:, 1] > lbb.y0 + 1.0) & (interior[:, 1] < lbb.y1 - 1.0)
                        )
                        if int(np.sum(inside_a)) >= 2:
                            collisions.append(
                                f"ARROW_OVER_3D_LABEL[ax{ai}]: 3D callout '{ttxt_full[:14]}' leader crosses {lname} '{ltxt}'"
                            )
                            break
                except Exception:
                    pass
            # Check legend overlap with 3D callout boxes & title
            leg_3d = ax.get_legend()
            if leg_3d is not None and leg_3d.get_visible():
                lbb = leg_3d.get_window_extent(renderer)
                for n1, b1, _ in boxes:
                    ox = min(b1.x1, lbb.x1) - max(b1.x0, lbb.x0)
                    oy = min(b1.y1, lbb.y1) - max(b1.y0, lbb.y0)
                    if ox > 2.5 and oy > 2.5:
                        collisions.append(f"TEXT_OVER_LEGEND[ax{ai}]: 3D callout '{n1}' overlaps legend")
                if ax.title.get_text().strip() and ax.title.get_visible():
                    tbb = ax.title.get_window_extent(renderer)
                    if tbb.width > 0 and tbb.height > 0:
                        ox = min(tbb.x1, lbb.x1) - max(tbb.x0, lbb.x0)
                        oy = min(tbb.y1, lbb.y1) - max(tbb.y0, lbb.y0)
                        if ox > 2.5 and oy > 2.0:
                            collisions.append(f"LEGEND_OVER_TITLE[ax{ai}]: legend overlaps 3D title")
            # Check raw ASCII math & '--' across 3D annotations, title, and x/y/z axis labels
            leg_texts_3d = list(leg_3d.get_texts()) if (leg_3d is not None and leg_3d.get_visible()) else []
            text_objs_3d = list(ax.texts) + [ax.title, ax.xaxis.label, ax.yaxis.label, ax.zaxis.label] + leg_texts_3d
            for tobj in text_objs_3d:
                if tobj is None or not tobj.get_visible():
                    continue
                raw_txt = tobj.get_text().strip()
                if not raw_txt:
                    continue
                non_math = re.sub(r"\$[^$\n]+\$", " ", raw_txt)
                m_dh = _RAW_DOUBLE_HYPHEN_RE.search(non_math)
                if m_dh:
                    collisions.append(
                        f"RAW_DOUBLE_HYPHEN[ax{ai}]: literal '{m_dh.group(0)}' in '{raw_txt[:22]}' "
                        f"(replace '--' with en-dash '–' or em-dash '—')"
                    )
                if _FILE_EXT_RE.search(raw_txt):
                    continue
                m_raw = _RAW_ASCII_MATH_RE.search(non_math)
                if m_raw:
                    collisions.append(
                        f"RAW_ASCII_MATH_LABEL[ax{ai}]: unrendered ASCII math '{m_raw.group(0)}' in '{raw_txt[:22]}' (wrap in LaTeX $...$)"
                    )
            # Check diverging colormap misused on strictly non-negative 3D surfaces/contours
            DIVERGING_CMAPS_3D = {"coolwarm", "RdYlBu", "RdYlBu_r", "bwr", "seismic", "PiYG", "PRGn", "BrBG", "RdBu", "RdBu_r"}
            for mappable in list(ax.collections):
                if hasattr(mappable, "get_cmap") and hasattr(mappable, "get_clim"):
                    cname = getattr(mappable.get_cmap(), "name", "")
                    if cname in DIVERGING_CMAPS_3D:
                        cmin, cmax = mappable.get_clim()
                        if cmin is not None and cmax is not None and cmin >= 0 and cmax > cmin:
                            collisions.append(f"DIVERGING_ON_NONNEG[ax{ai}]: diverging cmap '{cname}' used on non-negative 3D data [{cmin:g},{cmax:g}]")
            continue
        # Check boxed callouts overlapping tall bar patches OR covering plotted marker/scatter data points
        bar_bbs = []
        hatched_bar_bbs = []
        all_bar_records = []
        vbar_cnt, hbar_cnt = 0, 0
        from matplotlib.container import BarContainer
        bar_containers = [c for c in ax.containers if isinstance(c, BarContainer)]
        bar_patches = [p for c in bar_containers for p in c.patches]
        for c in bar_containers:
            c_orient = getattr(c, "orientation", None)
            for p in c.patches:
                if isinstance(p, Rectangle) and p.get_visible():
                    pb = p.get_window_extent(renderer)
                    if pb.width > 1.0 and pb.height > 1.0:
                        is_h = (c_orient == "horizontal") if c_orient in ("horizontal", "vertical") else (
                            p.get_width() > 0 and p.get_x() == 0 and p.get_y() != 0
                        )
                        all_bar_records.append((p, pb, is_h))
                    if pb.width > 8 and pb.height > 18:
                        bar_bbs.append(pb)
                        if p.get_hatch():
                            hatched_bar_bbs.append(pb)
                    if p.get_height() > 0 and p.get_y() == 0 and p.get_width() > 0:
                        vbar_cnt += 1
                    if p.get_width() > 0 and p.get_x() == 0 and p.get_height() > 0:
                        hbar_cnt += 1
        # Flag truncated non-zero baseline on plain bar/barh charts
        if vbar_cnt >= 3 and ax.get_ylim()[0] > 0:
            collisions.append(f"TRUNCATED_BAR_AXIS[ax{ai}]: vertical bar y-axis starts at {ax.get_ylim()[0]:g} (>0, exaggerates differences)")
        if hbar_cnt >= 3 and ax.get_xlim()[0] > 0:
            collisions.append(f"TRUNCATED_BAR_AXIS[ax{ai}]: horizontal bar x-axis starts at {ax.get_xlim()[0]:g} (>0, exaggerates differences)")

        # Check bar labels colliding with ADJACENT other bars (excluding the label's own bar)
        if len(all_bar_records) >= 2 and text_entries:
            for tobj, txt, bb, _ in text_entries:
                if tobj.get_transform() == ax.transAxes:
                    continue
                try:
                    if hasattr(tobj, "xy") and getattr(tobj, "xycoords", None) == "data":
                        anchor_pt = ax.transData.transform(tobj.xy)
                    else:
                        anchor_pt = tobj.get_transform().transform(tobj.get_position())
                    ax_px, ay_px = float(anchor_pt[0]), float(anchor_pt[1])
                except Exception:
                    ax_px, ay_px = 0.5 * (bb.x0 + bb.x1), 0.5 * (bb.y0 + bb.y1)
                own_idx = None
                best_own_dist = float("inf")
                for bi_idx, (_, pb, is_h) in enumerate(all_bar_records):
                    if not is_h:
                        if pb.x0 - 2.0 <= ax_px <= pb.x1 + 2.0:
                            vdist = max(pb.y0 - ay_px, 0.0, ay_px - pb.y1)
                            if vdist < best_own_dist:
                                best_own_dist = vdist
                                own_idx = bi_idx
                    else:
                        if pb.y0 - 2.0 <= ay_px <= pb.y1 + 2.0:
                            hdist = max(pb.x0 - ax_px, 0.0, ax_px - pb.x1)
                            if hdist < best_own_dist:
                                best_own_dist = hdist
                                own_idx = bi_idx
                if own_idx is None or best_own_dist > 36.0:
                    continue
                bb_area = max(1.0, float(bb.width) * float(bb.height))
                for bj_idx, (_, pb_other, _) in enumerate(all_bar_records):
                    if bj_idx == own_idx:
                        continue
                    ox = min(bb.x1, pb_other.x1) - max(bb.x0, pb_other.x0)
                    oy = min(bb.y1, pb_other.y1) - max(bb.y0, pb_other.y0)
                    if ox > 2.5 and oy > 2.5:
                        if (ox * oy) / bb_area >= 0.04 or (ox > 4.0 and oy > 4.0):
                            collisions.append(
                                f"BAR_LABEL_OVER_ADJ_BAR[ax{ai}]: bar label '{txt[:14]}' intrudes into adjacent bar #{bj_idx}"
                            )
                            break

        ax_bb = ax.get_window_extent(renderer)
        # Collect plotted marker vertices (Line2D with markers + scatter PathCollections) in display pixels
        line_marker_pts = []
        scatter_pts = []
        clipped_spine_cnt = 0
        for ln in ax.lines:
            if ln.get_visible() and ln.get_marker() not in (None, "", "None"):
                xd, yd = ln.get_xdata(), ln.get_ydata()
                if len(xd) > 0 and len(xd) <= 200:
                    try:
                        pts = ax.transData.transform(np.column_stack([np.asarray(xd, float), np.asarray(yd, float)]))
                        pts_list = pts.tolist()
                        line_marker_pts.extend(pts_list)
                        if ln.get_clip_on():
                            for px, py in pts_list:
                                if not (np.isfinite(px) and np.isfinite(py)):
                                    continue
                                near_top = (ax_bb.y1 - 2.0 < py <= ax_bb.y1 + 2.0) and (ax_bb.x0 - 1.0 <= px <= ax_bb.x1 + 1.0)
                                near_right = (ax_bb.x1 - 2.0 < px <= ax_bb.x1 + 2.0) and (ax_bb.y0 - 1.0 <= py <= ax_bb.y1 + 1.0)
                                if near_top or near_right:
                                    clipped_spine_cnt += 1
                    except Exception:
                        pass
        for col in ax.collections:
            if col.get_visible() and col.__class__.__name__ == "PathCollection" and hasattr(col, "get_offsets"):
                offs = col.get_offsets()
                if len(offs) > 0 and len(offs) <= 200:
                    try:
                        pts = ax.transData.transform(np.asarray(offs, float))
                        pts_list = pts.tolist()
                        scatter_pts.extend(pts_list)
                        if col.get_clip_on():
                            for px, py in pts_list:
                                if not (np.isfinite(px) and np.isfinite(py)):
                                    continue
                                near_top = (ax_bb.y1 - 2.0 < py <= ax_bb.y1 + 2.0) and (ax_bb.x0 - 1.0 <= px <= ax_bb.x1 + 1.0)
                                near_right = (ax_bb.x1 - 2.0 < px <= ax_bb.x1 + 2.0) and (ax_bb.y0 - 1.0 <= py <= ax_bb.y1 + 1.0)
                                if near_top or near_right:
                                    clipped_spine_cnt += 1
                    except Exception:
                        pass
        if clipped_spine_cnt >= 1:
            collisions.append(
                f"MARKER_CLIPPED_SPINE[ax{ai}]: {clipped_spine_cnt} marker(s) within 2px of top/right spine with clip_on=True"
            )
        marker_pts = line_marker_pts + scatter_pts

        for n1, b1, has_box in boxes:
            if has_box and len(bar_bbs) >= 2:
                hit_bars = sum(
                    1 for pb in bar_bbs
                    if (min(b1.x1, pb.x1) - max(b1.x0, pb.x0)) > 4.0 and (min(b1.y1, pb.y1) - max(b1.y0, pb.y0)) > 4.0
                )
                if hit_bars >= 2:
                    collisions.append(f"BOX_OVER_BARS[ax{ai}]: boxed text '{n1}' spans across {hit_bars} bar patches")
            covered = 0
            if line_marker_pts:
                pad_l = 5.0 if has_box else 1.5
                covered += sum(
                    1 for px, py in line_marker_pts
                    if (b1.x0 - pad_l < px < b1.x1 + pad_l) and (b1.y0 - pad_l < py < b1.y1 + pad_l)
                )
            if scatter_pts:
                # Add +3.5px scatter marker radius tolerance to catch callouts grazing scatter squares/markers
                pad_s = 6.5 if has_box else 3.5
                covered += sum(
                    1 for px, py in scatter_pts
                    if (b1.x0 - pad_s < px < b1.x1 + pad_s) and (b1.y0 - pad_s < py < b1.y1 + pad_s)
                )
            if covered >= 1:
                code = "BOX_OVER_DATA" if has_box else "TEXT_OVER_DATA"
                collisions.append(f"{code}[ax{ai}]: text '{n1}' covers/grazes {covered} plotted data marker(s)")
            # Unboxed text over hatched bar interior (unreadable over diagonal hatch strokes)
            if not has_box and hatched_bar_bbs:
                for pb in hatched_bar_bbs:
                    ox = min(b1.x1, pb.x1) - max(b1.x0, pb.x0)
                    oy = min(b1.y1, pb.y1) - max(b1.y0, pb.y0)
                    if ox > 2.5 and oy > 2.5:
                        collisions.append(f"TEXT_OVER_DATA[ax{ai}]: unboxed label '{n1}' overlaps hatched bar body")
                        break
            # Unboxed text straddling a bar boundary (not cleanly inside bar, not cleanly outside)
            if not has_box and bar_bbs:
                for pb in bar_bbs:
                    ox = min(b1.x1, pb.x1) - max(b1.x0, pb.x0)
                    oy = min(b1.y1, pb.y1) - max(b1.y0, pb.y0)
                    wholly_inside = (b1.x0 >= pb.x0 - 1 and b1.x1 <= pb.x1 + 1 and b1.y0 >= pb.y0 - 1 and b1.y1 <= pb.y1 + 1)
                    if ox > 1.5 and oy > 2.5 and not wholly_inside:
                        collisions.append(f"TEXT_OVER_BAR_EDGE[ax{ai}]: label '{n1}' straddles/grazes bar boundary")
                        break

        # Check axis labels colliding with neighboring axes tick labels (note: outer edges expand via bbox_inches='tight')
        is_inset_ax = bool(getattr(ax, "_cumcm_3d_inset", False))
        for lbl_obj in (ax.xaxis.label, ax.yaxis.label):
            ltxt = lbl_obj.get_text().strip()
            if ltxt and lbl_obj.get_visible():
                lbb = lbl_obj.get_window_extent(renderer)
                if lbb.width > 0:
                    for oj, oax in enumerate(fig.axes):
                        if oj == ai:
                            continue
                        # An intentional 3D zoom inset sits inside the quiet corner of its parent 3D axes viewport
                        if is_inset_ax and hasattr(oax, "get_proj"):
                            continue
                        obb = oax.get_window_extent(renderer)
                        if (min(lbb.x1, obb.x1) - max(lbb.x0, obb.x0)) > 4.0 and (min(lbb.y1, obb.y1) - max(lbb.y0, obb.y0)) > 4.0:
                            collisions.append(f"AXIS_LABEL_OVER_SUBPLOT[ax{ai}]: '{ltxt[:16]}' intrudes into ax{oj}")
                            break

        # Check text colliding with left/right axis spines & vertical/horizontal reference lines
        vref_segs, href_segs = [], []
        ref_line_ids = set()
        min_v_span = max(12.0, ax_bb.height * 0.25)
        min_h_span = max(12.0, ax_bb.width * 0.25)
        for ln in ax.lines:
            if not ln.get_visible():
                continue
            try:
                xd, yd = np.asarray(ln.get_xdata(), float), np.asarray(ln.get_ydata(), float)
                mask = np.isfinite(xd) & np.isfinite(yd)
                xd, yd = xd[mask], yd[mask]
                if len(xd) < 2:
                    continue
                pts_disp = ln.get_transform().transform(np.column_stack([xd, yd]))
                px_min, px_max = float(np.min(pts_disp[:, 0])), float(np.max(pts_disp[:, 0]))
                py_min, py_max = float(np.min(pts_disp[:, 1])), float(np.max(pts_disp[:, 1]))
                if (px_max - px_min) < 1.5 and (py_max - py_min) >= min_v_span:
                    vref_segs.append(((px_min + px_max) / 2.0, py_min, py_max))
                    ref_line_ids.add(id(ln))
                elif (py_max - py_min) < 1.5 and (px_max - px_min) >= min_h_span:
                    href_segs.append(((py_min + py_max) / 2.0, px_min, px_max))
                    ref_line_ids.add(id(ln))
            except Exception:
                pass
        vref_xs = [vx for vx, _, _ in vref_segs]

        # Sample interior points along visible non-reference polylines for TEXT_OVER_LINE_SEGMENT
        curve_samples = []
        for ln in ax.lines:
            if not ln.get_visible() or id(ln) in ref_line_ids:
                continue
            if ln.get_linestyle() in ("None", "none", "", " ") or (ln.get_linewidth() or 0) <= 0:
                continue
            try:
                xd = np.asarray(ln.get_xdata(), float)
                yd = np.asarray(ln.get_ydata(), float)
                if len(xd) < 2 or len(xd) != len(yd):
                    continue
                finite = np.isfinite(xd) & np.isfinite(yd)
                if int(np.sum(finite)) < 2:
                    continue
                tr = ln.get_transform()
                pts_all = np.full((len(xd), 2), np.nan, dtype=float)
                pts_all[finite] = tr.transform(np.column_stack([xd[finite], yd[finite]]))
                fin_idx = np.flatnonzero(finite)
                start_pt = pts_all[fin_idx[0]]
                end_pt = pts_all[fin_idx[-1]]
                valid_pairs = finite[:-1] & finite[1:]
                if not np.any(valid_pairs):
                    continue
                p0 = pts_all[:-1][valid_pairs]
                p1 = pts_all[1:][valid_pairs]
                seg_lens = np.hypot(p1[:, 0] - p0[:, 0], p1[:, 1] - p0[:, 1])
                total_len = float(np.sum(seg_lens))
                if total_len < 6.0:
                    continue
                step_px = max(3.5, total_len / 300.0)
                sampled_chunks = []
                for a, b, slen in zip(p0, p1, seg_lens):
                    if slen < 1.0:
                        continue
                    n_sub = max(1, int(np.ceil(slen / step_px)))
                    ts = np.linspace(0.0, 1.0, n_sub + 1)[:-1]
                    sampled_chunks.append(a[None, :] + ts[:, None] * (b - a)[None, :])
                if not sampled_chunks:
                    continue
                sampled_chunks.append(p1[-1:])
                spts = np.vstack(sampled_chunks)
                if len(spts) > 300:
                    spts = spts[np.linspace(0, len(spts) - 1, 300, dtype=int)]
                if ln.get_clip_on():
                    in_ax = (
                        (spts[:, 0] >= ax_bb.x0) & (spts[:, 0] <= ax_bb.x1)
                        & (spts[:, 1] >= ax_bb.y0) & (spts[:, 1] <= ax_bb.y1)
                    )
                    spts = spts[in_ax]
                if len(spts) >= 2:
                    curve_samples.append((start_pt, end_pt, spts))
            except Exception:
                pass

        for n1, b1, has_box in boxes:
            # Both unboxed and boxed callouts must NEVER cross/slice left, right, or top axis spines
            if (b1.x0 < ax_bb.x0 - 1.0 and b1.x1 > ax_bb.x0 + 2.0 and b1.y1 > ax_bb.y0 and b1.y0 < ax_bb.y1):
                collisions.append(f"SPINE_COLLISION[ax{ai}]: '{n1}' crosses left axis spine")
            if (b1.x0 < ax_bb.x1 - 2.0 and b1.x1 > ax_bb.x1 + 2.0 and b1.y1 > ax_bb.y0 and b1.y0 < ax_bb.y1):
                collisions.append(f"SPINE_COLLISION[ax{ai}]: '{n1}' crosses right axis spine")
            if (b1.y0 < ax_bb.y1 - 2.0 and b1.y1 > ax_bb.y1 + 2.0 and b1.x1 > ax_bb.x0 and b1.x0 < ax_bb.x1):
                collisions.append(f"SPINE_COLLISION[ax{ai}]: '{n1}' crosses top axis boundary")
            # Both boxed and unboxed labels hitting horizontal/vertical reference lines trigger REFLINE_COLLISION
            for vx, vy0, vy1 in vref_segs:
                if b1.x0 + 0.5 < vx < b1.x1 - 0.5 and b1.y1 > vy0 + 1.0 and b1.y0 < vy1 - 1.0:
                    tag_b = "boxed" if has_box else "unboxed"
                    collisions.append(f"REFLINE_COLLISION[ax{ai}]: {tag_b} '{n1}' pierced/grazed by vertical ref line")
                    break
            for hy, hx0, hx1 in href_segs:
                if b1.y0 + 0.5 < hy < b1.y1 - 0.5 and b1.x1 > hx0 + 1.0 and b1.x0 < hx1 - 1.0:
                    tag_b = "boxed" if has_box else "unboxed"
                    collisions.append(f"REFLINE_COLLISION[ax{ai}]: {tag_b} '{n1}' pierced/grazed by horizontal ref line")
                    break
            # Check non-endpoint polyline segments piercing interior of text bounding box (shrunk 2px inward)
            if curve_samples:
                pad_x = min(2.0, b1.width * 0.25)
                pad_y = min(2.0, b1.height * 0.25)
                ix0, ix1 = b1.x0 + pad_x, b1.x1 - pad_x
                iy0, iy1 = b1.y0 + pad_y, b1.y1 - pad_y
                if ix1 > ix0 and iy1 > iy0:
                    for start_pt, end_pt, spts in curve_samples:
                        if (
                            _pt_to_bbox_dist(start_pt[0], start_pt[1], b1) < 10.0
                            or _pt_to_bbox_dist(end_pt[0], end_pt[1], b1) < 10.0
                        ):
                            continue
                        inside = (
                            (spts[:, 0] > ix0) & (spts[:, 0] < ix1)
                            & (spts[:, 1] > iy0) & (spts[:, 1] < iy1)
                        )
                        hits = int(np.sum(inside))
                        if hits >= 2:
                            collisions.append(
                                f"TEXT_OVER_LINE_SEGMENT[ax{ai}]: text '{n1}' pierced by line segment ({hits} sample pts)"
                            )
                            break

        # Check severe y-axis clipping of visible primary data lines (>=5 pts) or vertical bars on linear axes
        if ax.name == "rectilinear" and ax.get_yscale() == "linear":
            y_lo, y_hi = ax.get_ylim()
            if np.isfinite(y_lo) and np.isfinite(y_hi) and y_hi > y_lo:
                x_lo, x_hi = sorted(ax.get_xlim())
                data_ymaxes = []
                for ln in ax.lines:
                    if not ln.get_visible() or ln.get_transform() != ax.transData:
                        continue
                    try:
                        xd = np.asarray(ln.get_xdata(), float)
                        yd = np.asarray(ln.get_ydata(), float)
                        mask = np.isfinite(xd) & np.isfinite(yd) & (xd >= x_lo) & (xd <= x_hi)
                        if int(np.sum(mask)) >= 5:
                            data_ymaxes.append(float(np.max(yd[mask])))
                    except Exception:
                        pass
                if vbar_cnt >= 1 and hbar_cnt == 0:
                    for p in bar_patches:
                        if isinstance(p, Rectangle) and p.get_visible():
                            xc = p.get_x() + 0.5 * p.get_width()
                            if x_lo <= xc <= x_hi and p.get_height() > 0:
                                top_y = float(p.get_y() + p.get_height())
                                if np.isfinite(top_y):
                                    data_ymaxes.append(top_y)
                if data_ymaxes:
                    data_ymax = max(data_ymaxes)
                    y_span = y_hi - y_lo
                    over_abs = data_ymax > y_hi + 0.15 * y_span
                    over_rel = (data_ymax > y_hi * 1.15) if y_hi > 0 else True
                    if over_abs and over_rel:
                        collisions.append(
                            f"DATA_CLIPPED_YLIM[ax{ai}]: data ymax={data_ymax:.4g} clipped by ylim upper bound {y_hi:.4g}"
                        )

        # Check contour clabel duplicate strings (precision collapse or repeated level labels; skips bar charts)
        from matplotlib.contour import ContourSet
        from matplotlib.collections import LineCollection
        contour_sets = [c for c in ax.collections if isinstance(c, ContourSet) and c.get_visible()]
        has_contour_lines = any(not getattr(cs, "filled", False) for cs in contour_sets) or any(
            isinstance(c, LineCollection) and c.get_visible() for c in ax.collections
        )
        if contour_sets or (has_contour_lines and not bar_containers):
            clabel_objs = []
            seen_cl_ids = set()
            for cs in contour_sets:
                for lt in getattr(cs, "labelTexts", []) or []:
                    if lt is not None and lt.get_visible() and lt.get_text().strip() and id(lt) not in seen_cl_ids:
                        seen_cl_ids.add(id(lt))
                        clabel_objs.append(lt)
            if has_contour_lines and not bar_containers:
                for tobj, txt, _, _ in text_entries:
                    if id(tobj) in seen_cl_ids:
                        continue
                    rot = abs(float(tobj.get_rotation()) % 360.0)
                    if rot > 0.5 and rot < 359.5 and _CONTOUR_NUM_TEXT_RE.match(txt):
                        seen_cl_ids.add(id(tobj))
                        clabel_objs.append(tobj)
            if len(clabel_objs) >= 2:
                cl_counts: Dict[str, int] = {}
                for lt in clabel_objs:
                    s_lbl = lt.get_text().strip()
                    cl_counts[s_lbl] = cl_counts.get(s_lbl, 0) + 1
                dup_lbls = {k: v for k, v in cl_counts.items() if v >= 2}
                if dup_lbls:
                    dup_desc = [f"'{k}'x{v}" for k, v in sorted(dup_lbls.items())[:4]]
                    collisions.append(
                        f"CONTOUR_LABEL_DUPLICATE[ax{ai}]: duplicate contour label(s) {dup_desc} "
                        f"(increase clabel fmt precision or remove repeated level labels)"
                    )

        # Check text contrast against underlying QuadMesh (pcolormesh) or AxesImage (imshow) background
        has_bg_raster = bool(ax.images) or any(
            col.get_visible() and col.__class__.__name__ == "QuadMesh" for col in ax.collections
        )
        if has_bg_raster and text_entries:
            ax_fc = matplotlib.colors.to_rgba(ax.get_facecolor())
            for tobj, txt, bb, bb_patch in text_entries:
                try:
                    txt_rgba = matplotlib.colors.to_rgba(tobj.get_color())
                except Exception:
                    continue
                if bb_patch is not None and bb_patch.get_visible():
                    try:
                        p_fc = matplotlib.colors.to_rgba(bb_patch.get_facecolor())
                    except Exception:
                        p_fc = (1.0, 1.0, 1.0, 0.0)
                    if p_fc[3] >= 0.75 and _wcag_relative_luminance(p_fc[:3]) >= 0.5:
                        continue
                else:
                    p_fc = (1.0, 1.0, 1.0, 0.0)
                cx_disp = 0.5 * (float(bb.x0) + float(bb.x1))
                cy_disp = 0.5 * (float(bb.y0) + float(bb.y1))
                if not (ax_bb.x0 <= cx_disp <= ax_bb.x1 and ax_bb.y0 <= cy_disp <= ax_bb.y1):
                    continue
                try:
                    x_dat, y_dat = ax.transData.inverted().transform((cx_disp, cy_disp))
                except Exception:
                    continue
                bg_rgba = _sample_bg_rgba_at_point(ax, float(x_dat), float(y_dat), float(tobj.get_zorder()))
                if bg_rgba is None:
                    continue
                a_bg = max(0.0, min(1.0, float(bg_rgba[3])))
                eff_bg = [a_bg * bg_rgba[c] + (1.0 - a_bg) * ax_fc[c] for c in range(3)]
                if p_fc[3] > 0.0:
                    a_p = max(0.0, min(1.0, float(p_fc[3])))
                    eff_bg = [a_p * p_fc[c] + (1.0 - a_p) * eff_bg[c] for c in range(3)]
                contrast = _wcag_contrast_ratio(txt_rgba[:3], eff_bg)
                if contrast < 3.0:
                    collisions.append(
                        f"TEXT_DARK_BG_CONTRAST[ax{ai}]: text '{txt[:14]}' WCAG contrast={contrast:.2f} (<3.0) "
                        f"on heatmap/image cell (use white text or opaque light bbox)"
                    )

        # Check unrendered raw ASCII math notation (e.g. σ_P, β_res, p_crit, r*(p)) & raw '--' outside $...$
        seen_raw_math = set()
        seen_double_hyphen = set()
        leg_obj = ax.get_legend()
        leg_texts = list(leg_obj.get_texts()) if (leg_obj is not None and leg_obj.get_visible()) else []
        text_objs = (
            list(ax.texts)
            + [ax.title, ax.xaxis.label, ax.yaxis.label]
            + list(ax.get_xticklabels())
            + list(ax.get_yticklabels())
            + leg_texts
        )
        for tobj in text_objs:
            if tobj is None or not tobj.get_visible():
                continue
            raw_txt = tobj.get_text().strip()
            if not raw_txt:
                continue
            non_math = re.sub(r"\$[^$\n]+\$", " ", raw_txt)
            m_dh = _RAW_DOUBLE_HYPHEN_RE.search(non_math)
            if m_dh:
                dh_key = raw_txt[:22]
                if dh_key not in seen_double_hyphen:
                    seen_double_hyphen.add(dh_key)
                    collisions.append(
                        f"RAW_DOUBLE_HYPHEN[ax{ai}]: literal '{m_dh.group(0)}' in '{dh_key}' "
                        f"(replace '--' with en-dash '–' or em-dash '—')"
                    )
            if _FILE_EXT_RE.search(raw_txt):
                continue
            m_raw = _RAW_ASCII_MATH_RE.search(non_math)
            if m_raw:
                tok = m_raw.group(0)
                key = (tok, raw_txt[:22])
                if key not in seen_raw_math:
                    seen_raw_math.add(key)
                    collisions.append(
                        f"RAW_ASCII_MATH_LABEL[ax{ai}]: unrendered ASCII math '{tok}' in '{raw_txt[:22]}' (wrap in LaTeX $...$)"
                    )

        # Check legend overlapping plotted markers, curves, texts/annotations, and title
        leg = ax.get_legend()
        if leg is not None and leg.get_visible():
            lbb = leg.get_window_extent(renderer)
            for n1, b1, _ in boxes:
                ox = min(b1.x1, lbb.x1) - max(b1.x0, lbb.x0)
                oy = min(b1.y1, lbb.y1) - max(b1.y0, lbb.y0)
                if ox > 2.5 and oy > 2.5:
                    collisions.append(f"TEXT_OVER_LEGEND[ax{ai}]: text/annotation '{n1}' overlaps legend box")
            if ax.title.get_text().strip() and ax.title.get_visible():
                tbb = ax.title.get_window_extent(renderer)
                if tbb.width > 0 and tbb.height > 0:
                    ox = min(tbb.x1, lbb.x1) - max(tbb.x0, lbb.x0)
                    oy = min(tbb.y1, lbb.y1) - max(tbb.y0, lbb.y0)
                    if ox > 2.5 and oy > 2.0:
                        collisions.append(
                            f"LEGEND_OVER_TITLE[ax{ai}]: legend overlaps title '{ax.title.get_text().strip()[:16]}'"
                        )
            if marker_pts:
                hit_m = sum(1 for px, py in marker_pts if (lbb.x0 + 2 < px < lbb.x1 - 2 and lbb.y0 + 2 < py < lbb.y1 - 2))
                if hit_m >= 1:
                    collisions.append(f"LEGEND_OVER_DATA[ax{ai}]: legend overlaps {hit_m} plotted data marker(s)")
            curve_hits = 0
            for ln in ax.lines:
                if not ln.get_visible():
                    continue
                try:
                    xd, yd = np.asarray(ln.get_xdata(), float), np.asarray(ln.get_ydata(), float)
                    mask = np.isfinite(xd) & np.isfinite(yd)
                    xd, yd = xd[mask], yd[mask]
                    if len(xd) >= 3:
                        pts = ax.transData.transform(np.column_stack([xd, yd]))
                        curve_hits += sum(1 for px, py in pts if (lbb.x0 + 2 < px < lbb.x1 - 2 and lbb.y0 + 2 < py < lbb.y1 - 2))
                except Exception:
                    pass
            if curve_hits >= 2:
                collisions.append(f"LEGEND_OVER_DATA[ax{ai}]: legend overlaps {curve_hits} plotted curve point(s)")
            for vx in vref_xs:
                if lbb.x0 + 4.0 < vx < lbb.x1 - 4.0 and lbb.y1 > ax_bb.y0 and lbb.y0 < ax_bb.y1:
                    collisions.append(f"LEGEND_OVER_REFLINE[ax{ai}]: vertical reference line pierces legend box")
                    break

        # Check diverging colormap misused on strictly non-negative data (grayscale dark-light-dark inversion)
        DIVERGING_CMAPS = {"coolwarm", "RdYlBu", "RdYlBu_r", "bwr", "seismic", "PiYG", "PRGn", "BrBG", "RdBu", "RdBu_r"}
        for mappable in list(ax.images) + list(ax.collections):
            if hasattr(mappable, "get_cmap") and hasattr(mappable, "get_clim"):
                cname = getattr(mappable.get_cmap(), "name", "")
                if cname in DIVERGING_CMAPS:
                    cmin, cmax = mappable.get_clim()
                    if cmin is not None and cmax is not None and cmin >= 0 and cmax > cmin:
                        collisions.append(f"DIVERGING_ON_NONNEG[ax{ai}]: diverging cmap '{cname}' used on non-negative data [{cmin:g},{cmax:g}] (use sequential cmap)")

        # Check efficiency/ratio y-axis physically overshooting 1.0 or 100%
        yl = ax.get_ylabel()
        if any(k in yl for k in ("效率", "占比", "比例")) and ax.lines:
            ymaxes = []
            for ln in ax.lines:
                try:
                    yd = np.asarray(ln.get_ydata(), float)
                    if len(yd) > 0:
                        ymaxes.append(float(np.nanmax(yd)))
                except Exception:
                    pass
            if ymaxes:
                dmax = max(ymaxes)
                y_hi = ax.get_ylim()[1]
                if 0 < dmax <= 1.0 and y_hi > 1.045:
                    collisions.append(f"EFFICIENCY_AXIS_OVER[ax{ai}]: y-axis upper limit {y_hi:.2f} exceeds 1.0 for '{yl[:12]}'")
                elif 1.0 < dmax <= 100.0 and "%" in yl and y_hi > 106.0:
                    collisions.append(f"EFFICIENCY_AXIS_OVER[ax{ai}]: y-axis upper limit {y_hi:.1f}% exceeds 100% for '{yl[:12]}'")
        # Check text colliding with tick labels
        tick_bbs = []
        for tl in ax.get_xticklabels() + ax.get_yticklabels():
            if tl.get_text().strip() and tl.get_visible():
                tb = tl.get_window_extent(renderer)
                if tb.width > 0 and tb.height > 0:
                    tick_bbs.append((tl.get_text().strip()[:10], tb))
        for n1, b1, _ in boxes:
            for tn, tb in tick_bbs:
                ox = min(b1.x1, tb.x1) - max(b1.x0, tb.x0)
                oy = min(b1.y1, tb.y1) - max(b1.y0, tb.y0)
                if ox > 2.0 and oy > 2.0:
                    collisions.append(f"TICK_COLLISION[ax{ai}]: '{n1}' <> tick '{tn}'")
        # Check pairwise x-tick label overlap (e.g. long rotated labels colliding)
        xt_bbs = [
            (tl.get_text().strip()[:12], tl.get_window_extent(renderer))
            for tl in ax.get_xticklabels()
            if tl.get_text().strip() and tl.get_visible()
        ]
        for i in range(len(xt_bbs) - 1):
            n1, b1 = xt_bbs[i]
            n2, b2 = xt_bbs[i + 1]
            if b1.width > 0 and b2.width > 0:
                ox = min(b1.x1, b2.x1) - max(b1.x0, b2.x0)
                oy = min(b1.y1, b2.y1) - max(b1.y0, b2.y0)
                if ox > 2.0 and oy > 2.0:
                    collisions.append(f"XTICK_OVERLAP[ax{ai}]: '{n1}' <> '{n2}'")

    # Cross-subplot & colorbar full-element collision check (xlabel vs lower title, colorbar vs adjacent ylabel, figure legend vs title)
    if len(fig.axes) >= 2:
        ax_elems = []
        for ai, ax in enumerate(fig.axes):
            is_3d_ax = hasattr(ax, "get_proj")
            lbl_pairs = [("title", ax.title), ("xlabel", ax.xaxis.label), ("ylabel", ax.yaxis.label)]
            if is_3d_ax and hasattr(ax, "zaxis"):
                lbl_pairs.append(("zlabel", ax.zaxis.label))
            for kind, obj in lbl_pairs:
                txt = obj.get_text().strip()
                if txt and obj.get_visible():
                    bb = obj.get_window_extent(renderer)
                    if bb.width > 0 and bb.height > 0:
                        ax_elems.append((ai, kind, txt[:14], bb))
            if not is_3d_ax:
                for tl in ax.get_xticklabels() + ax.get_yticklabels():
                    txt = tl.get_text().strip()
                    if txt and tl.get_visible():
                        bb = tl.get_window_extent(renderer)
                        if bb.width > 0 and bb.height > 0:
                            ax_elems.append((ai, "tick", txt[:10], bb))
        seen_cross = set()
        for i in range(len(ax_elems)):
            ai, k1, t1, b1 = ax_elems[i]
            for j in range(i + 1, len(ax_elems)):
                aj, k2, t2, b2 = ax_elems[j]
                if ai == aj:
                    continue
                if k1 == "tick" and k2 == "tick":
                    continue
                ox = min(b1.x1, b2.x1) - max(b1.x0, b2.x0)
                oy = min(b1.y1, b2.y1) - max(b1.y0, b2.y0)
                if ox > 2.5 and oy > 2.5:
                    pair_key = (min(ai, aj), max(ai, aj), k1, k2)
                    if pair_key not in seen_cross:
                        seen_cross.add(pair_key)
                        collisions.append(
                            f"CROSS_SUBPLOT_COLLISION[ax{ai}.{k1}<>ax{aj}.{k2}]: '{t1}' overlaps '{t2}'"
                        )
        # Check figure-level legends & suptitle against subplot titles
        fig_floaters = []
        for fl in getattr(fig, "legends", []):
            if fl.get_visible():
                fig_floaters.append(("fig_legend", fl.get_window_extent(renderer)))
        sup = getattr(fig, "_suptitle", None)
        if sup is not None and sup.get_visible() and sup.get_text().strip():
            fig_floaters.append(("suptitle", sup.get_window_extent(renderer)))
        for fk, fbb in fig_floaters:
            for ai, k1, t1, b1 in ax_elems:
                if k1 != "title":
                    continue
                ox = min(fbb.x1, b1.x1) - max(fbb.x0, b1.x0)
                oy = min(fbb.y1, b1.y1) - max(fbb.y0, b1.y0)
                if ox > 2.5 and oy > 2.0:
                    collisions.append(f"CROSS_SUBPLOT_COLLISION[{fk}<>ax{ai}.title]: overlaps '{t1}'")

    # Check figure-level suptitle & legends for unrendered raw ASCII math notation
    fig_text_objs = []
    sup_obj = getattr(fig, "_suptitle", None)
    if sup_obj is not None and sup_obj.get_visible():
        fig_text_objs.append(sup_obj)
    for fl in getattr(fig, "legends", []):
        if fl.get_visible():
            fig_text_objs.extend(fl.get_texts())
    for tobj in fig_text_objs:
        raw_txt = tobj.get_text().strip()
        if not raw_txt:
            continue
        non_math = re.sub(r"\$[^$\n]+\$", " ", raw_txt)
        m_dh = _RAW_DOUBLE_HYPHEN_RE.search(non_math)
        if m_dh:
            collisions.append(
                f"RAW_DOUBLE_HYPHEN[fig]: literal '{m_dh.group(0)}' in '{raw_txt[:22]}' "
                f"(replace '--' with en-dash '–' or em-dash '—')"
            )
        if _FILE_EXT_RE.search(raw_txt):
            continue
        m_raw = _RAW_ASCII_MATH_RE.search(non_math)
        if m_raw:
            collisions.append(
                f"RAW_ASCII_MATH_LABEL[fig]: unrendered ASCII math '{m_raw.group(0)}' in '{raw_txt[:22]}' (wrap in LaTeX $...$)"
            )
    return collisions


def add_direct_curve_labels(ax, x_end: float, y_vals: Sequence[float], labels: Sequence[str],
                            colors: Optional[Sequence[str]] = None, x_offset: float = 0.02,
                            min_gap_frac: float = 0.06, fontsize: float = 7.8) -> None:
    ymin, ymax = ax.get_ylim()
    xmin, xmax = ax.get_xlim()
    min_gap = (ymax - ymin) * min_gap_frac
    order = np.argsort(y_vals)
    adjusted = np.array(y_vals, dtype=float)
    for k in range(1, len(order)):
        prev_i, cur_i = order[k - 1], order[k]
        if adjusted[cur_i] - adjusted[prev_i] < min_gap:
            adjusted[cur_i] = adjusted[prev_i] + min_gap
    x_txt = x_end + (xmax - xmin) * x_offset
    for idx, (y_adj, lab) in enumerate(zip(adjusted, labels)):
        col = colors[idx] if colors is not None else CUMCM_COLORS["dark"]
        ax.text(x_txt, y_adj, sanitize_label(lab), va="center", ha="left", fontsize=fontsize, color=col)
    ax.set_xlim(xmin, max(xmax, x_end + (xmax - xmin) * (x_offset + 0.17)))


def audit_raster_metrics(png_path: str) -> Dict[str, float]:
    im = Image.open(png_path).convert("RGB")
    arr = np.asarray(im, dtype=np.float32) / 255.0
    flat = arr.reshape(-1, 3)
    if len(flat) > 300000:
        flat = flat[np.linspace(0, len(flat) - 1, 300000, dtype=int)]
    mx = flat.max(axis=1)
    mn = flat.min(axis=1)
    sat = np.where(mx > 1e-6, (mx - mn) / np.maximum(mx, 1e-6), 0.0)
    neon_ratio = float(np.mean((sat > 0.78) & (mx > 0.72)) * 100.0)
    white_ratio = float(np.mean((flat[:, 0] > 0.97) & (flat[:, 1] > 0.97) & (flat[:, 2] > 0.97)) * 100.0)
    gray = 0.299 * flat[:, 0] + 0.587 * flat[:, 1] + 0.114 * flat[:, 2]
    non_white_gray = gray[gray < 0.96]
    gray_std = float(np.std(non_white_gray) * 255.0) if len(non_white_gray) > 50 else 0.0
    return {
        "width_px": im.width,
        "height_px": im.height,
        "neon_pct": round(neon_ratio, 3),
        "white_pct": round(white_ratio, 2),
        "gray_contrast_std": round(gray_std, 2),
    }


def _rgba_to_hex(rgba, fallback: str = "#1D446B") -> str:
    try:
        r, g, b = [int(round(max(0.0, min(1.0, float(c))) * 255)) for c in rgba[:3]]
        return f"#{r:02X}{g:02X}{b:02X}"
    except Exception:
        return fallback


def _is_colorbar_axes(ax, fig) -> bool:
    if ax.get_label() == "<colorbar>":
        return True
    bb = ax.get_position()
    if bb.width < 0.055 or bb.height < 0.055:
        return True
    return False


def _downsample_xy(xs, ys, max_pts: int = 80):
    n = len(xs)
    if n <= max_pts:
        return list(xs), list(ys)
    idx = np.unique(np.concatenate([
        np.linspace(0, n - 1, max_pts - 2, dtype=int),
        np.array([int(np.nanargmin(ys)), int(np.nanargmax(ys))], dtype=int),
    ]))
    idx = np.clip(idx, 0, n - 1)
    return [float(xs[i]) for i in idx], [float(ys[i]) for i in idx]


def _export_plot_pptx(fig, pptx_path: str, title: str = "") -> None:
    """Export 100% NATIVE editable PPTX charts, colored tables, or vector primitives (ZERO pasted PNGs!)."""
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData, XyChartData
    from pptx.dml.color import RGBColor
    from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
    from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
    from pptx.oxml.ns import qn
    from pptx.util import Inches, Pt
    from lxml import etree
    from matplotlib.container import BarContainer
    from matplotlib.patches import Rectangle, Polygon, Wedge, Circle, FancyBboxPatch

    def _rgb(hex_c: str) -> RGBColor:
        h = hex_c.lstrip("#")
        return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))

    def _style_run(r, pt=10.0, bold=False, color="#1F2933", ea="宋体"):
        r.font.name = "Times New Roman"
        r.font.size = Pt(pt)
        r.font.bold = bold
        r.font.color.rgb = _rgb(color)
        el = etree.SubElement(r._r.get_or_add_rPr(), qn("a:ea"))
        el.set("typeface", ea)

    def _set_chart_fonts(chart, base_pt=9.5):
        chart.font.name = "Times New Roman"
        chart.font.size = Pt(base_pt)

    fig.canvas.draw()
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.500)
    slide = prs.slides.add_slide(prs.slide_layouts[6])

    # Top editable title textbox
    tb = slide.shapes.add_textbox(Inches(0.55), Inches(0.18), Inches(12.2), Inches(0.42))
    r_hdr = tb.text_frame.paragraphs[0].add_run()
    r_hdr.text = title or "科学数据图（原生可编辑图表）"
    _style_run(r_hdr, pt=13.5, bold=True, color="#1D446B", ea="黑体")

    data_axes = [ax for ax in fig.axes if ax.get_visible() and not _is_colorbar_axes(ax, fig)]
    if not data_axes:
        data_axes = [ax for ax in fig.axes if ax.get_visible()]

    # Compute normalized bounding box across all data axes to fill the slide cleanly
    if data_axes:
        x0_all = min(ax.get_position().x0 for ax in data_axes)
        y0_all = min(ax.get_position().y0 for ax in data_axes)
        x1_all = max(ax.get_position().x1 for ax in data_axes)
        y1_all = max(ax.get_position().y1 for ax in data_axes)
    else:
        x0_all, y0_all, x1_all, y1_all = 0.0, 0.0, 1.0, 1.0
    span_x = max(0.05, x1_all - x0_all)
    span_y = max(0.05, y1_all - y0_all)

    sl_left, sl_top, sl_w, sl_h = 0.55, 0.72, 12.20, 6.40

    for ai, ax in enumerate(data_axes):
        pos = ax.get_position()
        ax_l = sl_left + ((pos.x0 - x0_all) / span_x) * sl_w
        ax_w = max(2.2, (pos.width / span_x) * sl_w - (0.20 if len(data_axes) > 1 else 0.0))
        # Matplotlib y=0 is bottom, PPT y=0 is top
        ax_t = sl_top + ((y1_all - pos.y1) / span_y) * sl_h
        ax_h = max(1.7, (pos.height / span_y) * sl_h - (0.16 if len(data_axes) > 1 else 0.0))
        ax_l = min(ax_l, 13.0 - ax_w)
        ax_t = min(ax_t, 7.25 - ax_h)

        # ---- CASE 0: Native Editable 3D Projection Frame + Vector Curves & Callouts (Axes3D, ZERO PNGs!) ----
        if hasattr(ax, "get_proj"):
            from mpl_toolkits.mplot3d import proj3d as _proj3d
            sub_tb = slide.shapes.add_textbox(Inches(ax_l), Inches(ax_t), Inches(ax_w), Inches(0.32))
            rr = sub_tb.text_frame.paragraphs[0].add_run()
            rr.text = ax.get_title() or f"三维空间视图 {ai + 1}"
            _style_run(rr, pt=10.5, bold=True, color="#1D446B", ea="黑体")

            frame = slide.shapes.add_shape(
                MSO_SHAPE.RECTANGLE,
                Inches(ax_l), Inches(ax_t + 0.34),
                Inches(ax_w), Inches(max(1.2, ax_h - 0.62)),
            )
            frame.fill.solid()
            frame.fill.fore_color.rgb = _rgb("#FAFCFE")
            frame.line.color.rgb = _rgb("#CBD5E1")
            frame.line.width = Pt(0.8)

            ax_bb_3d = ax.get_window_extent(fig.canvas.get_renderer())
            bw_3d = max(1.0, float(ax_bb_3d.width))
            bh_3d = max(1.0, float(ax_bb_3d.height))

            def _disp_to_slide(px_d, py_d):
                u = max(0.02, min(0.98, (float(px_d) - float(ax_bb_3d.x0)) / bw_3d))
                v = max(0.02, min(0.98, (float(py_d) - float(ax_bb_3d.y0)) / bh_3d))
                sx = ax_l + u * ax_w
                sy = ax_t + 0.34 + (1.0 - v) * max(1.2, ax_h - 0.62)
                return sx, sy

            # Project 3D polylines into native editable straight connectors
            for ln in ax.lines[:20]:
                if not ln.get_visible() or not hasattr(ln, "get_data_3d"):
                    continue
                try:
                    x3, y3, z3 = ln.get_data_3d()
                    x3 = np.asarray(x3, float)
                    y3 = np.asarray(y3, float)
                    z3 = np.asarray(z3, float)
                    m3 = np.isfinite(x3) & np.isfinite(y3) & np.isfinite(z3)
                    x3, y3, z3 = x3[m3], y3[m3], z3[m3]
                    if len(x3) < 2:
                        continue
                    step = max(1, len(x3) // 24)
                    idx_s = list(range(0, len(x3), step))
                    if idx_s[-1] != len(x3) - 1:
                        idx_s.append(len(x3) - 1)
                    x2, y2, _ = _proj3d.proj_transform(x3[idx_s], y3[idx_s], z3[idx_s], ax.get_proj())
                    pts_d = ax.transData.transform(np.column_stack([x2, y2]))
                    hx = _rgba_to_hex(plt.matplotlib.colors.to_rgba(ln.get_color()), "#1D446B")
                    for k in range(len(pts_d) - 1):
                        p1x, p1y = _disp_to_slide(pts_d[k, 0], pts_d[k, 1])
                        p2x, p2y = _disp_to_slide(pts_d[k + 1, 0], pts_d[k + 1, 1])
                        conn = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(p1x), Inches(p1y), Inches(p2x), Inches(p2y))
                        conn.line.color.rgb = _rgb(hx)
                        conn.line.width = Pt(max(0.8, float(ln.get_linewidth() or 1.2) * 0.75))
                except Exception:
                    continue

            # Export 3D callouts & texts as native editable PPTX textboxes + leader connectors
            rend_3d = fig.canvas.get_renderer()
            for txt_obj in ax.texts[:24]:
                ts = txt_obj.get_text().strip()
                if not ts or not txt_obj.get_visible():
                    continue
                try:
                    tbb = txt_obj.get_window_extent(rend_3d)
                    tcx, tcy = _disp_to_slide(0.5 * (tbb.x0 + tbb.x1), 0.5 * (tbb.y0 + tbb.y1))
                    box_w_in = max(1.15, min(2.6, (tbb.width / bw_3d) * ax_w + 0.25))
                    box_h_in = max(0.32, min(0.85, (tbb.height / bh_3d) * ax_h + 0.14))
                    bx = max(ax_l + 0.05, min(ax_l + ax_w - box_w_in - 0.05, tcx - box_w_in / 2.0))
                    by = max(ax_t + 0.36, min(ax_t + ax_h - 0.32 - box_h_in, tcy - box_h_in / 2.0))
                    if getattr(txt_obj, "_cumcm_3d_callout", False) and hasattr(txt_obj, "_target_xyz"):
                        x2, y2, _ = _proj3d.proj_transform(*txt_obj._target_xyz, ax.get_proj())
                        tx_d, ty_d = ax.transData.transform((x2, y2))
                        pt_sx, pt_sy = _disp_to_slide(tx_d, ty_d)
                        ldr = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(tcx), Inches(tcy), Inches(pt_sx), Inches(pt_sy))
                        ldr.line.color.rgb = _rgb("#475569")
                        ldr.line.width = Pt(0.9)
                    shp_t = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(bx), Inches(by), Inches(box_w_in), Inches(box_h_in))
                    shp_t.fill.solid()
                    shp_t.fill.fore_color.rgb = _rgb("#FFFFFF")
                    shp_t.line.color.rgb = _rgb("#475569")
                    shp_t.line.width = Pt(0.75)
                    shp_t.text_frame.word_wrap = True
                    shp_t.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
                    for li, line_s in enumerate(ts.splitlines()):
                        p_t = shp_t.text_frame.paragraphs[0] if li == 0 else shp_t.text_frame.add_paragraph()
                        p_t.alignment = PP_ALIGN.CENTER
                        r_t = p_t.add_run()
                        r_t.text = line_s
                        _style_run(r_t, pt=8.0, bold=False, color="#1F2933")
                except Exception:
                    continue

            axes_note = " | ".join(
                s for s in (ax.get_xlabel(), ax.get_ylabel(), ax.get_zlabel()) if str(s or "").strip()
            )
            if axes_note:
                xlb = slide.shapes.add_textbox(Inches(ax_l), Inches(ax_t + ax_h - 0.25), Inches(ax_w), Inches(0.24))
                xlb.text_frame.paragraphs[0].alignment = PP_ALIGN.CENTER
                xr = xlb.text_frame.paragraphs[0].add_run()
                xr.text = axes_note
                _style_run(xr, pt=8.2, bold=False, color="#334155")
            continue

        bar_containers = [c for c in ax.containers if isinstance(c, BarContainer) and len(c.patches) > 0]
        has_images = len(ax.images) > 0
        # Detect QuadMesh / pcolormesh
        qmesh = None
        for col in ax.collections:
            if col.__class__.__name__ == "QuadMesh" and hasattr(col, "get_array"):
                qmesh = col
                break
        data_lines = []
        for ln in ax.lines:
            if not ln.get_visible():
                continue
            try:
                xd, yd = np.asarray(ln.get_xdata(), float), np.asarray(ln.get_ydata(), float)
                mask = np.isfinite(xd) & np.isfinite(yd)
                if np.sum(mask) >= 2:
                    data_lines.append((ln, xd[mask], yd[mask]))
            except Exception:
                pass
        scatter_cols = []
        for col in ax.collections:
            if col.get_visible() and col.__class__.__name__ == "PathCollection":
                offs = np.asarray(col.get_offsets(), float)
                if offs.ndim == 2 and len(offs) >= 1 and offs.shape[1] == 2:
                    scatter_cols.append((col, offs))

        # Detect custom geometry / Gantt patches (non-bar Polygon/Wedge/Circle/Rectangle)
        custom_patches = []
        bar_patch_ids = {id(p) for bc in bar_containers for p in bc.patches}
        for p in ax.patches:
            if id(p) in bar_patch_ids or not p.get_visible():
                continue
            if isinstance(p, (Rectangle, Polygon, Wedge, Circle, FancyBboxPatch)):
                custom_patches.append(p)

        # ---- CASE 1: Native Editable Bar / Stacked Bar Chart ----
        if bar_containers:
            first_patches = list(bar_containers[0].patches)
            # Determine orientation: barh has varying y0 and aligned x0 (or left starts), bar has varying x0
            xs_b = [p.get_x() for p in first_patches]
            ys_b = [p.get_y() for p in first_patches]
            is_barh = (np.ptp(ys_b) > np.ptp(xs_b) * 1.1) or (len(first_patches) == 1 and first_patches[0].get_width() > first_patches[0].get_height())
            is_stacked = False
            if len(bar_containers) >= 2:
                b0 = bar_containers[0].patches[0]
                b1 = bar_containers[1].patches[0]
                if is_barh and abs(b1.get_x() - (b0.get_x() + b0.get_width())) < max(1e-3, abs(b0.get_width()) * 0.25) and abs(b1.get_y() - b0.get_y()) < 0.2:
                    is_stacked = True
                elif (not is_barh) and abs(b1.get_y() - (b0.get_y() + b0.get_height())) < max(1e-3, abs(b0.get_height()) * 0.25) and abs(b1.get_x() - b0.get_x()) < 0.2:
                    is_stacked = True

            n_cat = len(first_patches)
            if is_barh:
                raw_cats = [t.get_text().strip() for t in ax.get_yticklabels() if t.get_text().strip()]
            else:
                raw_cats = [t.get_text().strip() for t in ax.get_xticklabels() if t.get_text().strip()]
            if len(raw_cats) == n_cat:
                cats = raw_cats
            else:
                cats = [f"类别{k+1}" for k in range(n_cat)]

            cdata = CategoryChartData()
            cdata.categories = cats
            ser_colors = []
            for ci, bc in enumerate(bar_containers):
                vals = []
                for pi in range(n_cat):
                    if pi < len(bc.patches):
                        p = bc.patches[pi]
                        vals.append(float(p.get_width() if is_barh else p.get_height()))
                    else:
                        vals.append(0.0)
                lbl = bc.get_label()
                if not lbl or lbl.startswith("_"):
                    lbl = f"系列{ci+1}"
                cdata.add_series(lbl, vals)
                ser_colors.append(_rgba_to_hex(bc.patches[0].get_facecolor()))

            if is_barh:
                ctype = XL_CHART_TYPE.BAR_STACKED if is_stacked else XL_CHART_TYPE.BAR_CLUSTERED
            else:
                ctype = XL_CHART_TYPE.COLUMN_STACKED if is_stacked else XL_CHART_TYPE.COLUMN_CLUSTERED

            cshape = slide.shapes.add_chart(ctype, Inches(ax_l), Inches(ax_t), Inches(ax_w), Inches(ax_h), cdata)
            chart = cshape.chart
            _set_chart_fonts(chart, 9.0)
            if ax.get_title():
                chart.has_title = True
                chart.chart_title.text_frame.text = ax.get_title()
                _style_run(chart.chart_title.text_frame.paragraphs[0].runs[0], pt=10.5, bold=True, color="#1D446B", ea="黑体")
            chart.has_legend = len(bar_containers) > 1
            if chart.has_legend:
                chart.legend.position = XL_LEGEND_POSITION.TOP
                chart.legend.include_in_layout = False
            for si, ser in enumerate(chart.series):
                ser.format.fill.solid()
                ser.format.fill.fore_color.rgb = _rgb(ser_colors[si])
            if ax.get_xlabel():
                target_ax = chart.value_axis if is_barh else chart.category_axis
                target_ax.has_title = True
                target_ax.axis_title.text_frame.text = ax.get_xlabel()
            if ax.get_ylabel():
                target_ax = chart.category_axis if is_barh else chart.value_axis
                target_ax.has_title = True
                target_ax.axis_title.text_frame.text = ax.get_ylabel()

        # ---- CASE 2: Native Editable Heatmap / 2D Matrix Colored Table ----
        elif has_images or qmesh is not None:
            mappable = ax.images[0] if has_images else qmesh
            raw_arr = np.asarray(mappable.get_array(), float)
            if raw_arr.ndim == 1:
                side = int(round(np.sqrt(len(raw_arr))))
                raw_arr = raw_arr[: side * side].reshape(side, side) if side >= 2 else raw_arr.reshape(1, -1)
            elif raw_arr.ndim == 3:
                raw_arr = np.mean(raw_arr[..., :3], axis=-1)
            nr, nc = raw_arr.shape
            max_r, max_c = 10, 10
            if nr > max_r or nc > max_c:
                r_bins = np.array_split(np.arange(nr), min(nr, max_r))
                c_bins = np.array_split(np.arange(nc), min(nc, max_c))
                grid = np.zeros((len(r_bins), len(c_bins)), float)
                for ri, rb in enumerate(r_bins):
                    for ci, cb in enumerate(c_bins):
                        grid[ri, ci] = float(np.nanmean(raw_arr[np.ix_(rb, cb)]))
            else:
                grid = raw_arr
            gr, gc = grid.shape
            cmap = mappable.get_cmap()
            cmin, cmax = mappable.get_clim()
            if cmin is None or cmax is None or cmax <= cmin:
                cmin, cmax = float(np.nanmin(grid)), float(np.nanmax(grid) + 1e-9)

            # Axis title header above table
            sub_tb = slide.shapes.add_textbox(Inches(ax_l), Inches(ax_t), Inches(ax_w), Inches(0.32))
            rr = sub_tb.text_frame.paragraphs[0].add_run()
            rr.text = ax.get_title() or f"{ax.get_xlabel()} × {ax.get_ylabel()}"
            _style_run(rr, pt=10.5, bold=True, color="#1D446B", ea="黑体")

            tshape = slide.shapes.add_table(gr + 1, gc + 1, Inches(ax_l), Inches(ax_t + 0.34), Inches(ax_w), Inches(max(1.3, ax_h - 0.38)))
            tbl = tshape.table
            xt_raw = [t.get_text().strip() for t in ax.get_xticklabels() if t.get_text().strip()]
            yt_raw = [t.get_text().strip() for t in ax.get_yticklabels() if t.get_text().strip()]
            x0_lim, x1_lim = ax.get_xlim()
            y0_lim, y1_lim = ax.get_ylim()
            col_hdrs = xt_raw if len(xt_raw) == gc else [f"{v:.2g}" for v in np.linspace(x0_lim, x1_lim, gc)]
            row_hdrs = yt_raw if len(yt_raw) == gr else [f"{v:.2g}" for v in np.linspace(y0_lim, y1_lim, gr)]

            tbl.cell(0, 0).text = (ax.get_ylabel()[:6] or "Y") + "\\" + (ax.get_xlabel()[:6] or "X")
            for ci in range(gc):
                c = tbl.cell(0, ci + 1)
                c.text = col_hdrs[ci]
                c.fill.solid()
                c.fill.fore_color.rgb = _rgb("#EBF2F8")
                c.text_frame.paragraphs[0].alignment = PP_ALIGN.CENTER
                if c.text_frame.paragraphs[0].runs:
                    _style_run(c.text_frame.paragraphs[0].runs[0], pt=8.0, bold=True, color="#1D446B")
            for ri in range(gr):
                rh = tbl.cell(ri + 1, 0)
                rh.text = row_hdrs[ri]
                rh.fill.solid()
                rh.fill.fore_color.rgb = _rgb("#EBF2F8")
                rh.text_frame.paragraphs[0].alignment = PP_ALIGN.CENTER
                if rh.text_frame.paragraphs[0].runs:
                    _style_run(rh.text_frame.paragraphs[0].runs[0], pt=8.0, bold=True, color="#1D446B")
                for ci in range(gc):
                    val = float(grid[ri, ci])
                    norm_v = max(0.0, min(1.0, (val - cmin) / max(1e-12, cmax - cmin)))
                    rgba = cmap(norm_v)
                    hx = _rgba_to_hex(rgba)
                    lum = 0.299 * rgba[0] + 0.587 * rgba[1] + 0.114 * rgba[2]
                    cell = tbl.cell(ri + 1, ci + 1)
                    cell.fill.solid()
                    cell.fill.fore_color.rgb = _rgb(hx)
                    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
                    cell.text = f"{val:.3g}"
                    cell.text_frame.paragraphs[0].alignment = PP_ALIGN.CENTER
                    if cell.text_frame.paragraphs[0].runs:
                        _style_run(cell.text_frame.paragraphs[0].runs[0], pt=7.5, bold=False, color="#FFFFFF" if lum < 0.52 else "#1F2933")

        # ---- CASE 3: Native Editable XY Line / Scatter Chart ----
        elif (data_lines or scatter_cols) and len(custom_patches) < 6:
            xydata = XyChartData()
            ser_meta = []
            for li, (ln, xd, yd) in enumerate(data_lines):
                xs_s, ys_s = _downsample_xy(xd, yd, max_pts=80)
                lbl = ln.get_label()
                if not lbl or lbl.startswith("_"):
                    lbl = f"曲线{li+1}"
                s = xydata.add_series(lbl)
                for xv, yv in zip(xs_s, ys_s):
                    s.add_data_point(float(xv), float(yv))
                ser_meta.append(("line", _rgba_to_hex(ln.get_color() if isinstance(ln.get_color(), tuple) else plt.matplotlib.colors.to_rgba(ln.get_color())), ln.get_linewidth()))
            for si, (col, offs) in enumerate(scatter_cols):
                xs_s, ys_s = _downsample_xy(offs[:, 0], offs[:, 1], max_pts=80)
                lbl = col.get_label()
                if not lbl or lbl.startswith("_"):
                    lbl = f"散点{si+1}"
                s = xydata.add_series(lbl)
                for xv, yv in zip(xs_s, ys_s):
                    s.add_data_point(float(xv), float(yv))
                fcs = col.get_facecolors()
                hx = _rgba_to_hex(fcs[0]) if len(fcs) > 0 else "#B94833"
                ser_meta.append(("scatter", hx, 1.0))

            ctype = XL_CHART_TYPE.XY_SCATTER_LINES_NO_MARKERS if data_lines else XL_CHART_TYPE.XY_SCATTER
            cshape = slide.shapes.add_chart(ctype, Inches(ax_l), Inches(ax_t), Inches(ax_w), Inches(ax_h), xydata)
            chart = cshape.chart
            _set_chart_fonts(chart, 9.0)
            if ax.get_title():
                chart.has_title = True
                chart.chart_title.text_frame.text = ax.get_title()
                _style_run(chart.chart_title.text_frame.paragraphs[0].runs[0], pt=10.5, bold=True, color="#1D446B", ea="黑体")
            chart.has_legend = len(ser_meta) > 1 and len(ser_meta) <= 8
            if chart.has_legend:
                chart.legend.position = XL_LEGEND_POSITION.TOP
                chart.legend.include_in_layout = False
            for idx_s, ser in enumerate(chart.series):
                kind, hx, lw = ser_meta[idx_s]
                if kind == "line":
                    ser.format.line.color.rgb = _rgb(hx)
                    ser.format.line.width = Pt(max(1.0, float(lw)))
                else:
                    ser.format.line.fill.background()
            if ax.get_xlabel():
                chart.category_axis.has_title = True
                chart.category_axis.axis_title.text_frame.text = ax.get_xlabel()
            if ax.get_ylabel():
                chart.value_axis.has_title = True
                chart.value_axis.axis_title.text_frame.text = ax.get_ylabel()

        # ---- CASE 4: Native Editable Vector Shapes & Textboxes (Geometry / Gantt / Scene Plots) ----
        else:
            x0_lim, x1_lim = ax.get_xlim()
            y0_lim, y1_lim = ax.get_ylim()
            dx_lim = max(1e-9, x1_lim - x0_lim)
            dy_lim = max(1e-9, y1_lim - y0_lim)

            def _map_pt(xv, yv):
                px = ax_l + ((xv - x0_lim) / dx_lim) * ax_w
                py = ax_t + 0.34 + ((y1_lim - yv) / dy_lim) * max(1.0, ax_h - 0.56)
                return max(ax_l, min(ax_l + ax_w, px)), max(ax_t + 0.34, min(ax_t + ax_h - 0.20, py))

            # Frame box + title
            sub_tb = slide.shapes.add_textbox(Inches(ax_l), Inches(ax_t), Inches(ax_w), Inches(0.30))
            rr = sub_tb.text_frame.paragraphs[0].add_run()
            rr.text = ax.get_title() or f"面板 {ai+1}"
            _style_run(rr, pt=10.5, bold=True, color="#1D446B", ea="黑体")
            frame = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(ax_l), Inches(ax_t + 0.34), Inches(ax_w), Inches(max(1.0, ax_h - 0.56)))
            frame.fill.solid()
            frame.fill.fore_color.rgb = _rgb(_rgba_to_hex(ax.get_facecolor(), "#FFFFFF"))
            frame.line.color.rgb = _rgb("#334155")
            frame.line.width = Pt(0.8)

            # Native vector patches (cap at 120 editable shapes per panel for fast WPS rendering)
            for p in custom_patches[:120]:
                fc = _rgba_to_hex(p.get_facecolor(), "#6492BA")
                ec = _rgba_to_hex(p.get_edgecolor(), "#1D446B")
                if isinstance(p, Rectangle):
                    px0, py1 = _map_pt(p.get_x(), p.get_y())
                    px1, py0 = _map_pt(p.get_x() + p.get_width(), p.get_y() + p.get_height())
                    w_s, h_s = max(0.04, abs(px1 - px0)), max(0.04, abs(py1 - py0))
                    shp = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(min(px0, px1)), Inches(min(py0, py1)), Inches(w_s), Inches(h_s))
                elif isinstance(p, Circle):
                    cx, cy = p.center
                    r_v = p.radius
                    px0, py1 = _map_pt(cx - r_v, cy - r_v)
                    px1, py0 = _map_pt(cx + r_v, cy + r_v)
                    shp = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(min(px0, px1)), Inches(min(py0, py1)), Inches(max(0.06, abs(px1 - px0))), Inches(max(0.06, abs(py1 - py0))))
                else:
                    bb_p = p.get_extents().transformed(ax.transData.inverted())
                    px0, py1 = _map_pt(bb_p.x0, bb_p.y0)
                    px1, py0 = _map_pt(bb_p.x1, bb_p.y1)
                    shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(min(px0, px1)), Inches(min(py0, py1)), Inches(max(0.06, abs(px1 - px0))), Inches(max(0.06, abs(py1 - py0))))
                if p.get_facecolor()[3] > 0.02:
                    shp.fill.solid()
                    shp.fill.fore_color.rgb = _rgb(fc)
                else:
                    shp.fill.background()
                if p.get_edgecolor()[3] > 0.02 and p.get_linewidth() > 0:
                    shp.line.color.rgb = _rgb(ec)
                    shp.line.width = Pt(max(0.5, float(p.get_linewidth()) * 0.75))
                else:
                    shp.line.fill.background()

            # Native connectors for lines & ovals for scatter markers
            for ln, xd, yd in data_lines[:20]:
                hx = _rgba_to_hex(plt.matplotlib.colors.to_rgba(ln.get_color()))
                xs_s, ys_s = _downsample_xy(xd, yd, max_pts=25)
                for k in range(len(xs_s) - 1):
                    p1x, p1y = _map_pt(xs_s[k], ys_s[k])
                    p2x, p2y = _map_pt(xs_s[k + 1], ys_s[k + 1])
                    conn = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(p1x), Inches(p1y), Inches(p2x), Inches(p2y))
                    conn.line.color.rgb = _rgb(hx)
                    conn.line.width = Pt(1.2)
            for col, offs in scatter_cols[:10]:
                fcs = col.get_facecolors()
                hx = _rgba_to_hex(fcs[0]) if len(fcs) > 0 else "#B94833"
                dot_r = 0.06
                for xv, yv in offs[:40]:
                    px, py = _map_pt(xv, yv)
                    dot = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(px - dot_r), Inches(py - dot_r), Inches(2 * dot_r), Inches(2 * dot_r))
                    dot.fill.solid()
                    dot.fill.fore_color.rgb = _rgb(hx)
                    dot.line.fill.background()

            # Native editable textboxes for in-plot labels & axis labels
            for txt_obj in ax.texts[:25]:
                ts = txt_obj.get_text().strip()
                if not ts:
                    continue
                tx, ty = txt_obj.get_position()
                px, py = _map_pt(tx, ty)
                ntb = slide.shapes.add_textbox(Inches(max(ax_l, px - 0.7)), Inches(max(ax_t + 0.34, py - 0.14)), Inches(1.4), Inches(0.28))
                nr = ntb.text_frame.paragraphs[0].add_run()
                nr.text = ts
                _style_run(nr, pt=8.5, bold=False, color="#1F2933")
            if ax.get_xlabel():
                xlb = slide.shapes.add_textbox(Inches(ax_l), Inches(ax_t + ax_h - 0.22), Inches(ax_w), Inches(0.22))
                xlb.text_frame.paragraphs[0].alignment = PP_ALIGN.CENTER
                xr = xlb.text_frame.paragraphs[0].add_run()
                xr.text = ax.get_xlabel()
                _style_run(xr, pt=8.5, bold=False, color="#334155")

    prs.save(pptx_path)


def save_cumcm_fig(fig, out_dir: str, stem: str, dpi: int = 600,
                   save_pdf: bool = True, save_gray: bool = True,
                   save_editable: bool = True, editable_dir: str = "",
                   audit: bool = True) -> Dict[str, object]:
    """Export vector PDF + 600 DPI PNG + B&W gray PNG + editable SVG (text preserved) & native editable PPTX."""
    os.makedirs(out_dir, exist_ok=True)
    sanitize_log_axes(fig)
    sync_3d_annotations(fig)
    collisions = check_mpl_collisions(fig) if audit else []

    pdf_path = os.path.join(out_dir, f"{stem}.pdf")
    png_path = os.path.join(out_dir, f"{stem}.png")
    gray_path = os.path.join(out_dir, f"{stem}_gray.png")
    if not editable_dir:
        base_name = os.path.basename(os.path.normpath(out_dir)).lower()
        editable_dir = os.path.join(os.path.dirname(os.path.normpath(out_dir)), "editable") if base_name == "final" else os.path.join(out_dir, "editable")
    svg_path = os.path.join(editable_dir, f"{stem}.svg")
    pptx_path = os.path.join(editable_dir, f"{stem}.pptx")

    has_3d = any(hasattr(ax, "get_proj") for ax in fig.axes)
    eff_pad = 0.28 if has_3d else 0.14
    extra_artists = []
    if has_3d:
        for ax in fig.axes:
            if hasattr(ax, "get_proj"):
                for lbl_obj in (ax.xaxis.label, ax.yaxis.label, ax.zaxis.label):
                    if lbl_obj is not None and lbl_obj.get_visible() and lbl_obj.get_text().strip():
                        extra_artists.append(lbl_obj)
    save_kw = {"bbox_inches": "tight", "pad_inches": eff_pad, "facecolor": "white"}
    if extra_artists:
        save_kw["bbox_extra_artists"] = extra_artists

    if save_pdf:
        fig.savefig(pdf_path, format="pdf", **save_kw)
    fig.savefig(png_path, format="png", dpi=dpi, **save_kw)
    if save_gray:
        Image.open(png_path).convert("L").save(gray_path)
    if save_editable:
        os.makedirs(editable_dir, exist_ok=True)
        _rasterize_dense_artists_for_svg(fig, face_threshold=1000)
        plt.rcParams["svg.fonttype"] = "none"
        fig.savefig(svg_path, format="svg", dpi=300, **save_kw)
        if os.path.isfile(svg_path):
            svg_bytes = os.path.getsize(svg_path)
            if svg_bytes > 5 * 1024 * 1024:
                collisions.append(
                    f"FIG_SVG_BLOAT: editable SVG '{stem}.svg' is {svg_bytes / (1024 * 1024):.2f} MB (> 5.00 MB)"
                )
        _export_plot_pptx(fig, pptx_path, title=stem)

    metrics = audit_raster_metrics(png_path) if audit else {}
    if collisions:
        print(f"  [COLLISION WARN] {stem}: {len(collisions)} hit(s) -> {collisions[:5]}")
    plt.close(fig)
    return {
        "pdf": pdf_path if save_pdf else None,
        "png": png_path,
        "gray": gray_path if save_gray else None,
        "svg": svg_path if save_editable else None,
        "pptx": pptx_path if save_editable else None,
        "metrics": metrics,
        "collisions": collisions,
    }


# =============================================================================
# A-TYPE ARCHETYPES
# =============================================================================

def plot_profile_and_spacetime(
    r_vals: np.ndarray, t_vals: np.ndarray, field_2d: np.ndarray,
    profile_t_indices: Sequence[int], profile_labels: Sequence[str],
    xlabel_r: str, ylabel_val: str, ylabel_t: str, cbar_label: str,
    title_left: str = "(a) 不同时刻的径向分布",
    title_right: str = "(b) 物理场的时空分布与等值线",
    cmap: str = "YlGnBu", contour_levels: Optional[Sequence[float]] = None,
    width_cm: float = FULL_W_CM, height_cm: float = 6.2,
):
    apply_cumcm_style(9.0)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(width_cm * CM_TO_IN, height_cm * CM_TO_IN),
                                   gridspec_kw={"width_ratios": [1.0, 1.12], "wspace": 0.30})
    n_c = len(profile_t_indices)
    palette = plt.get_cmap("Blues" if cmap in ("YlGnBu", "GnBu", "Blues") else "RdYlBu_r")(
        np.linspace(0.48, 0.94, n_c)
    )
    end_y = []
    for idx, ti in enumerate(profile_t_indices):
        y = field_2d[ti, :]
        ax1.plot(r_vals, y, color=palette[idx], lw=1.65)
        end_y.append(y[-1])
    despine(ax1, keep_box=False, grid="both")
    ax1.set_xlabel(xlabel_r)
    ax1.set_ylabel(ylabel_val)
    ax1.set_title(title_left)
    add_direct_curve_labels(ax1, r_vals[-1], end_y, profile_labels, colors=palette, fontsize=7.6)

    R, T = np.meshgrid(r_vals, t_vals)
    pcm = ax2.pcolormesh(R, T, field_2d, shading="auto", cmap=cmap)
    if contour_levels:
        cs = ax2.contour(R, T, field_2d, levels=contour_levels, colors="#1F2933", linewidths=0.85, linestyles="--")
        ax2.clabel(cs, inline=True, fontsize=7.5, fmt="%.2f")
    despine(ax2, keep_box=True, grid=None)
    ax2.set_xlabel(xlabel_r)
    ax2.set_ylabel(ylabel_t)
    ax2.set_title(title_right)
    cbar = fig.colorbar(pcm, ax=ax2, pad=0.03, fraction=0.05)
    cbar.set_label(cbar_label, fontsize=8.5)
    cbar.ax.tick_params(labelsize=7.8)
    return fig


def plot_polar_cross_section_pair(
    r_vals: np.ndarray, field_left_1d: np.ndarray, field_right_1d: np.ndarray,
    title_left: str, title_right: str, cbar_left: str, cbar_right: str,
    cmap_left: str = "RdYlBu_r", cmap_right: str = "YlGnBu",
    width_cm: float = FULL_W_CM, height_cm: float = 6.2,
):
    apply_cumcm_style(9.0)
    theta = np.linspace(0, 2 * np.pi, 180)
    TH, RR = np.meshgrid(theta, r_vals)
    Z1 = np.repeat(field_left_1d[:, None], len(theta), axis=1)
    Z2 = np.repeat(field_right_1d[:, None], len(theta), axis=1)
    fig, axes = plt.subplots(1, 2, subplot_kw={"projection": "polar"},
                             figsize=(width_cm * CM_TO_IN, height_cm * CM_TO_IN),
                             gridspec_kw={"wspace": 0.38})
    for ax, Z, ttl, clab, cm in [
        (axes[0], Z1, title_left, cbar_left, cmap_left),
        (axes[1], Z2, title_right, cbar_right, cmap_right),
    ]:
        cf = ax.contourf(TH, RR, Z, levels=24, cmap=cm)
        ax.set_xticklabels([])
        ax.set_rlabel_position(22)
        ax.tick_params(axis="y", labelsize=7.5, colors="#222222")
        ax.grid(color="white", alpha=0.45, linestyle="--", linewidth=0.55)
        ax.set_title(ttl, pad=8)
        cb = fig.colorbar(cf, ax=ax, pad=0.08, fraction=0.05, shrink=0.82)
        cb.set_label(clab, fontsize=8.2)
        cb.ax.tick_params(labelsize=7.5)
    return fig


# =============================================================================
# B-TYPE ARCHETYPES
# =============================================================================

def plot_geometric_regions(
    polygons: Sequence[Dict], circles: Sequence[Dict] = (),
    points: Sequence[Dict] = (), annotations: Sequence[Dict] = (),
    xlabel: str = "东向坐标 $x$ (m)", ylabel: str = "北向坐标 $y$ (m)",
    title: str = "", xlim: Optional[Tuple[float, float]] = None,
    ylim: Optional[Tuple[float, float]] = None,
    width_cm: float = COMPACT_W_CM, height_cm: float = 8.4,
):
    apply_cumcm_style(9.0)
    fig, ax = plt.subplots(figsize=(width_cm * CM_TO_IN, height_cm * CM_TO_IN))
    for poly in polygons:
        ax.add_patch(MplPolygon(
            poly["xy"], closed=True,
            facecolor=poly.get("facecolor", CUMCM_COLORS["soft_blue"]),
            edgecolor=poly.get("edgecolor", CUMCM_COLORS["navy"]),
            linewidth=poly.get("lw", 1.3), linestyle=poly.get("ls", "-"),
            alpha=poly.get("alpha", 0.35), label=poly.get("label"), zorder=poly.get("zorder", 2),
        ))
    for cir in circles:
        ax.add_patch(MplCircle(
            cir["center"], cir["radius"],
            facecolor=cir.get("facecolor", "none"),
            edgecolor=cir.get("edgecolor", CUMCM_COLORS["coral"]),
            linewidth=cir.get("lw", 1.3), linestyle=cir.get("ls", "--"),
            alpha=cir.get("alpha", 0.9), label=cir.get("label"), zorder=cir.get("zorder", 3),
        ))
    for pt in points:
        ax.scatter(
            pt["x"], pt["y"], marker=pt.get("marker", "*"), s=pt.get("s", 70),
            color=pt.get("color", CUMCM_COLORS["dark"]), edgecolors=pt.get("edgecolor", "white"),
            linewidths=0.6, label=pt.get("label"), zorder=pt.get("zorder", 5),
        )
    for ann in annotations:
        ax.text(
            ann["x"], ann["y"], sanitize_label(ann["text"]),
            fontsize=ann.get("fontsize", 8.2), color=ann.get("color", CUMCM_COLORS["dark"]),
            ha=ann.get("ha", "center"), va=ann.get("va", "center"),
            bbox=dict(facecolor="white", edgecolor="none", pad=1.0, alpha=0.75) if ann.get("bg", False) else None,
            zorder=6,
        )
    ax.set_aspect("equal", adjustable="box")
    despine(ax, keep_box=True, grid="both")
    if xlim:
        ax.set_xlim(*xlim)
    if ylim:
        ax.set_ylim(*ylim)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    if title:
        ax.set_title(title)
    _, labels = ax.get_legend_handles_labels()
    if labels:
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.15), ncol=min(4, len(labels)), frameon=False)
    return fig


def plot_stacked_ablation(
    configs: Sequence[str], components: Dict[str, Sequence[float]],
    xlabel: str = "平均总虚拟时间及其构成 (s)", title: str = "",
    colors: Optional[Sequence[str]] = None, use_hatch: bool = True,
    width_cm: float = COMPACT_W_CM, height_cm: float = 5.4,
):
    apply_cumcm_style(9.0)
    fig, ax = plt.subplots(figsize=(width_cm * CM_TO_IN, height_cm * CM_TO_IN))
    y = np.arange(len(configs))
    left = np.zeros(len(configs))
    cols = colors or [CUMCM_COLORS["navy"], CUMCM_COLORS["ochre"], CUMCM_COLORS["coral"], CUMCM_COLORS["steel"]]
    hatches = ["", "///", "", "..."] if use_hatch else [""] * 4
    for idx, (comp_name, vals) in enumerate(components.items()):
        v = np.asarray(vals, dtype=float)
        ax.barh(y, v, left=left, height=0.52, color=cols[idx % len(cols)],
                hatch=hatches[idx % len(hatches)], edgecolor="white", linewidth=0.7, label=comp_name)
        for bi, val in enumerate(v):
            if val > 0.09 * np.max(left + v + 1e-6):
                ax.text(left[bi] + val / 2.0, y[bi], f"{val:.1f}" if val < 100 else f"{val:.0f}",
                        ha="center", va="center", color="white", fontsize=8.0, fontweight="bold",
                        bbox=dict(facecolor=cols[idx % len(cols)], edgecolor="none", pad=0.6, alpha=0.85))
        left += v
    max_total = float(np.max(left))
    for bi, tot in enumerate(left):
        ax.text(tot + max_total * 0.018, y[bi], f"{tot:.1f}", va="center", ha="left",
                color=CUMCM_COLORS["dark"], fontsize=8.4, fontweight="bold")
    ax.set_yticks(y)
    ax.set_yticklabels(configs)
    ax.invert_yaxis()
    ax.set_xlim(0, max_total * 1.16)
    ax.set_xlabel(xlabel)
    if title:
        ax.set_title(title, pad=18)
    despine(ax, keep_box=False, grid="x")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, 1.16), ncol=len(components), frameon=False)
    return fig


def plot_paired_sensitivity(
    x_labels: Sequence[str], instance_matrix: np.ndarray,
    ylabel: str = "总虚拟时间 (s)", title: str = "", highlight_idx: int = 0,
    width_cm: float = COMPACT_W_CM, height_cm: float = 5.8,
):
    apply_cumcm_style(9.0)
    fig, ax = plt.subplots(figsize=(width_cm * CM_TO_IN, height_cm * CM_TO_IN))
    n_inst, n_cond = instance_matrix.shape
    xs = np.arange(n_cond)
    for row in instance_matrix:
        ax.plot(xs, row, color="#B8C2CC", lw=0.65, alpha=0.55, zorder=1)
    for j in range(n_cond):
        col = CUMCM_COLORS["coral"] if j == highlight_idx else CUMCM_COLORS["navy"]
        ax.scatter(np.full(n_inst, xs[j]), instance_matrix[:, j], s=16, color=col, alpha=0.45, zorder=2)
    means = np.mean(instance_matrix, axis=0)
    p10 = np.percentile(instance_matrix, 10, axis=0)
    p90 = np.percentile(instance_matrix, 90, axis=0)
    ax.errorbar(xs, means, yerr=[means - p10, p90 - means], fmt="D-", color=CUMCM_COLORS["dark"],
                ecolor=CUMCM_COLORS["navy"], elinewidth=1.2, capsize=3.2, markersize=5.2,
                linewidth=1.5, label="均值与 10%–90% 分位区间", zorder=4)
    ax.set_xticks(xs)
    ax.set_xticklabels(x_labels, rotation=15 if len(x_labels) > 5 else 0)
    ax.set_ylabel(ylabel)
    if title:
        ax.set_title(title)
    despine(ax, keep_box=False, grid="y")
    ax.legend(loc="upper right", frameon=False)
    return fig


# =============================================================================
# C-TYPE & GENERAL DECISION ARCHETYPES
# =============================================================================

def plot_sync_dispatch(
    hours: np.ndarray, power_buy: np.ndarray, power_charge: np.ndarray,
    power_discharge: np.ndarray, soc: np.ndarray, soc_bounds: Tuple[float, float],
    price: np.ndarray, width_cm: float = COMPACT_W_CM, height_cm: float = 9.4,
):
    apply_cumcm_style(8.8)
    fig, axes = plt.subplots(3, 1, sharex=True, figsize=(width_cm * CM_TO_IN, height_cm * CM_TO_IN),
                             gridspec_kw={"height_ratios": [1.15, 1.0, 0.85], "hspace": 0.16})
    axes[0].fill_between(hours, 0, power_charge, step="mid", color=CUMCM_COLORS["ochre"], alpha=0.55, label="充电")
    axes[0].fill_between(hours, 0, -np.abs(power_discharge), step="mid", color=CUMCM_COLORS["steel"], alpha=0.60, label="放电(负)")
    axes[0].plot(hours, power_buy, color=CUMCM_COLORS["navy"], lw=1.65, label="购电功率")
    axes[0].axhline(0, color=CUMCM_COLORS["slate"], lw=0.7)
    p_lo = min(-float(np.max(np.abs(power_discharge))) * 1.18, -100.0)
    p_max_buy = float(np.max(power_buy))
    p_hi = max(p_max_buy + max(40.0, (p_max_buy - p_lo) * 0.30), 100.0)
    axes[0].set_ylim(p_lo, p_hi)
    axes[0].set_ylabel("功率 (kW)")
    axes[0].text(0.015, 0.94, "(a)", transform=axes[0].transAxes, va="top", fontweight="bold",
                 bbox=dict(facecolor="white", edgecolor="none", pad=1.0, alpha=0.88))
    axes[0].legend(loc="upper center", bbox_to_anchor=(0.5, 1.25), ncol=3, frameon=False, fontsize=8.2)
    despine(axes[0], keep_box=True, grid="y")

    axes[1].plot(hours, soc, color=CUMCM_COLORS["navy"], lw=1.7)
    axes[1].axhline(soc_bounds[1], color=CUMCM_COLORS["coral"], ls="--", lw=1.0)
    axes[1].axhline(soc_bounds[0], color=CUMCM_COLORS["coral"], ls="--", lw=1.0)
    soc_span = max(1.0, soc_bounds[1] - soc_bounds[0])
    axes[1].set_ylim(soc_bounds[0] - soc_span * 0.14, soc_bounds[1] + soc_span * 0.30)
    axes[1].set_ylabel("储能电量 (kWh)")
    axes[1].text(0.015, 0.94, "(b)", transform=axes[1].transAxes, va="top", fontweight="bold",
                 bbox=dict(facecolor="white", edgecolor="none", pad=1.0, alpha=0.88))
    despine(axes[1], keep_box=True, grid="y")

    axes[2].step(hours, price, where="post", color=CUMCM_COLORS["coral"], lw=1.55)
    axes[2].set_ylabel("电价 (元/kWh)")
    axes[2].set_xlabel("时刻 (h)")
    p_min, p_max = float(np.min(price)), float(np.max(price))
    p_span = max(0.2, p_max - p_min)
    axes[2].set_ylim(max(0.0, p_min - p_span * 0.15), p_max + p_span * 0.38)
    if hours[-1] <= 24.5 and hours[0] >= 0:
        axes[2].set_xlim(0, 24)
        axes[2].set_xticks([0, 4, 8, 12, 16, 20, 24])
    axes[2].text(0.015, 0.93, "(c)", transform=axes[2].transAxes, va="top", fontweight="bold",
                 bbox=dict(facecolor="white", edgecolor="none", pad=1.0, alpha=0.88))
    despine(axes[2], keep_box=True, grid="y")
    return fig


def plot_evsi_waterfall(
    stage_labels: Sequence[str], costs: Sequence[float], delta_labels: Sequence[str],
    ylabel: str = "全年费用 (万元)", oracle_idx: int = -1,
    width_cm: float = COMPACT_W_CM, height_cm: float = 6.2,
):
    apply_cumcm_style(9.0)
    fig, ax = plt.subplots(figsize=(width_cm * CM_TO_IN, height_cm * CM_TO_IN))
    xs = np.arange(len(stage_labels))
    vals = np.asarray(costs, dtype=float)
    n = len(vals)
    cols = ["#7BA3C7", "#4D7DA8", "#2B5C8F", "#16385C", CUMCM_COLORS["ochre"]][:n]
    rng_v = max(1.0, float(np.max(vals) - np.min(vals)))
    ymin = max(0.0, float(np.min(vals)) - rng_v * 0.25)
    ymax = float(np.max(vals)) + rng_v * 0.42
    ax.set_ylim(ymin, ymax)
    if ymin == 0.0:
        ax.bar(xs, vals, width=0.50, color=cols, edgecolor="white", linewidth=0.7, zorder=3)
    else:
        # Non-zero zoom: use marker-lollipop + stepped cascade to avoid truncated-bar length distortion
        ax.plot(xs, vals, color=CUMCM_COLORS["slate"], lw=1.3, ls="--", zorder=2)
        ax.vlines(xs, ymin, vals, color=cols, lw=3.2, alpha=0.35, zorder=2)
        for xi, vi, ci in zip(xs, vals, cols):
            mk = "D" if (oracle_idx < 0 and xi == n + oracle_idx) or (xi == oracle_idx) else "o"
            ax.scatter([xi], [vi], s=76, color=ci, edgecolor="white", linewidth=0.9, marker=mk, zorder=4)
        ax.set_xlim(-0.55, n - 0.45)
    span = ymax - ymin
    for x, v in zip(xs, vals):
        ax.text(x, v - span * 0.045, f"{v:.1f}", ha="center", va="top",
                fontsize=8.0, fontweight="bold", color=CUMCM_COLORS["dark"],
                bbox=dict(facecolor="white", edgecolor="none", pad=0.8, alpha=0.88), zorder=5)
    for i, dlab in enumerate(delta_labels):
        if i + 1 < n and dlab:
            y0 = vals[i] + span * 0.085
            y1 = vals[i + 1] + span * 0.085
            ax.annotate("", xy=(xs[i + 1] - 0.12, y1), xytext=(xs[i] + 0.12, y0),
                        arrowprops=dict(arrowstyle="->", color=CUMCM_COLORS["coral"], lw=1.05,
                                        connectionstyle="arc3,rad=-0.12"))
            y_txt = max(y0, y1) + span * 0.055
            ax.text((xs[i] + xs[i + 1]) / 2.0, y_txt, sanitize_label(dlab), ha="center", va="bottom",
                    fontsize=7.5, color=CUMCM_COLORS["coral"],
                    bbox=dict(facecolor="white", edgecolor="none", pad=0.8, alpha=0.90))
    if oracle_idx != 0:
        ax.axhline(vals[oracle_idx], color=CUMCM_COLORS["slate"], ls=":", lw=1.0, zorder=2)
    ax.set_xticks(xs)
    ax.set_xticklabels(stage_labels)
    ax.set_ylabel(ylabel)
    despine(ax, keep_box=False, grid="y")
    return fig


def plot_param_grid_heatmap(
    grid_vals: np.ndarray, x_ticks: Sequence[float], y_ticks: Sequence[float],
    xlabel: str, ylabel: str, cbar_label: str,
    opt_xy: Optional[Tuple[int, int]] = None, opt_label: str = "",
    base_xy: Optional[Tuple[int, int]] = None, base_label: str = "",
    cmap: str = "GnBu", width_cm: float = 8.4, height_cm: float = 6.6,
):
    apply_cumcm_style(8.8)
    fig, ax = plt.subplots(figsize=(width_cm * CM_TO_IN, height_cm * CM_TO_IN))
    im = ax.imshow(grid_vals, origin="lower", aspect="auto", cmap=cmap)
    ax.set_xticks(np.arange(len(x_ticks)))
    ax.set_xticklabels([f"{v:g}" for v in x_ticks])
    ax.set_yticks(np.arange(len(y_ticks)))
    ax.set_yticklabels([f"{v:g}" for v in y_ticks])
    if opt_xy is not None:
        ox, oy = opt_xy
        ax.scatter([ox], [oy], marker="*", s=95, color=CUMCM_COLORS["dark"], edgecolors="white", lw=0.6, zorder=5)
        if opt_label:
            ax.text(ox + 0.18, oy, sanitize_label(opt_label), va="center", ha="left", fontsize=8.0, fontweight="bold", color=CUMCM_COLORS["dark"])
    if base_xy is not None:
        bx, by = base_xy
        ax.scatter([bx], [by], marker="o", s=48, facecolors="none", edgecolors=CUMCM_COLORS["coral"], lw=1.5, zorder=5)
        if base_label:
            ax.text(bx + 0.18, by, sanitize_label(base_label), va="center", ha="left", fontsize=7.8, color=CUMCM_COLORS["coral"])
    despine(ax, keep_box=True, grid=None)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    cb = fig.colorbar(im, ax=ax, pad=0.04, fraction=0.055)
    cb.set_label(cbar_label, fontsize=8.3)
    return fig


def plot_grouped_comparison_bars(
    categories: Sequence[str], series_dict: Dict[str, Sequence[float]],
    ylabel: str, title: str = "", fmt: str = "{:.1f}", use_hatch: bool = True,
    width_cm: float = COMPACT_W_CM, height_cm: float = 5.8,
):
    """Collision-safe grouped bar chart with B&W luminance + hatch differentiation."""
    apply_cumcm_style(8.8)
    fig, ax = plt.subplots(figsize=(width_cm * CM_TO_IN, height_cm * CM_TO_IN))
    n_cat = len(categories)
    n_ser = len(series_dict)
    xs = np.arange(n_cat)
    bar_w = min(0.28, 0.72 / max(n_ser, 1))
    cols = [CUMCM_COLORS["navy"], CUMCM_COLORS["ochre"], CUMCM_COLORS["steel"], CUMCM_COLORS["coral"]]
    max_v = max(max(v) for v in series_dict.values())
    for si, (sname, vals) in enumerate(series_dict.items()):
        offset = (si - (n_ser - 1) / 2.0) * (bar_w + 0.03)
        hpat = HATCH_CYCLE[si % len(HATCH_CYCLE)] if use_hatch else ""
        ax.bar(xs + offset, vals, width=bar_w, color=cols[si % len(cols)],
               hatch=hpat, edgecolor="white", lw=0.7, label=sname, zorder=3)
        for xi, v in zip(xs + offset, vals):
            ax.text(xi, v + max_v * 0.022, sanitize_label(fmt.format(v)),
                    ha="center", va="bottom", fontsize=7.5, color=CUMCM_COLORS["dark"])
    ax.set_ylim(0, max_v * 1.22)
    ax.set_xticks(xs)
    ax.set_xticklabels(categories)
    ax.set_ylabel(ylabel)
    if title:
        ax.set_title(title, pad=16)
    despine(ax, keep_box=False, grid="y")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, 1.15), ncol=n_ser, frameon=False)
    return fig


def plot_tornado_sensitivity(
    param_names: Sequence[str], neg_deltas: Sequence[float], pos_deltas: Sequence[float],
    xlabel: str = "目标变化量", neg_label: str = "参数下调", pos_label: str = "参数上调",
    title: str = "", width_cm: float = COMPACT_W_CM, height_cm: float = 5.6,
):
    """B&W-safe horizontal tornado sensitivity chart with zero bar-edge text overlap."""
    apply_cumcm_style(8.8)
    fig, ax = plt.subplots(figsize=(width_cm * CM_TO_IN, height_cm * CM_TO_IN))
    y = np.arange(len(param_names))
    n_arr = np.asarray(neg_deltas, dtype=float)
    p_arr = np.asarray(pos_deltas, dtype=float)
    ax.barh(y, n_arr, height=0.52, color=CUMCM_COLORS["navy"], edgecolor="white", lw=0.7, label=neg_label, zorder=3)
    ax.barh(y, p_arr, height=0.52, color=CUMCM_COLORS["ochre"], hatch="///", edgecolor="white", lw=0.7, label=pos_label, zorder=3)
    ax.axvline(0, color=CUMCM_COLORS["dark"], lw=0.9, zorder=4)
    span = max(1e-6, float(max(np.max(np.abs(n_arr)), np.max(np.abs(p_arr)))))
    for yi, nv, pv in zip(y, n_arr, p_arr):
        if abs(nv) > 1e-9:
            ax.text(nv - span * 0.03 if nv < 0 else nv + span * 0.03, yi, sanitize_label(f"{nv:+.1f}"),
                    va="center", ha="right" if nv < 0 else "left", fontsize=7.8, color=CUMCM_COLORS["dark"])
        if abs(pv) > 1e-9:
            ax.text(pv + span * 0.03 if pv >= 0 else pv - span * 0.03, yi, sanitize_label(f"{pv:+.1f}"),
                    va="center", ha="left" if pv >= 0 else "right", fontsize=7.8, color=CUMCM_COLORS["dark"])
    ax.set_xlim(-span * 1.32, span * 1.32)
    ax.set_yticks(y)
    ax.set_yticklabels(param_names)
    ax.invert_yaxis()
    ax.set_xlabel(xlabel)
    if title:
        ax.set_title(title, pad=16)
    despine(ax, keep_box=False, grid="x")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, 1.15), ncol=2, frameon=False)
    return fig


# =============================================================================
# D-TYPE ARCHETYPES
# =============================================================================

def plot_global_zoom_gantt(
    blocks: Sequence[Tuple[float, float, float, float, str]],
    class_colors: Dict[str, str], zoom_xlim: Tuple[float, float],
    zoom_ylim: Tuple[float, float], full_xlim: Tuple[float, float],
    full_ylim: Tuple[float, float], xlabel: str = "时间 / $\\Delta t$",
    ylabel: str = "频率 / $\\Delta f$", title_left: str = "(a) 全局安排",
    title_right: str = "(b) 虚线区域放大", width_cm: float = FULL_W_CM, height_cm: float = 5.8,
):
    apply_cumcm_style(8.8)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(width_cm * CM_TO_IN, height_cm * CM_TO_IN),
                                   gridspec_kw={"wspace": 0.24})
    for x0, w, y0, h, cls in blocks:
        col = class_colors.get(cls, CUMCM_COLORS["navy"])
        ax1.add_patch(Rectangle((x0, y0), w, h, facecolor=col, edgecolor="none", alpha=0.88))
        ax2.add_patch(Rectangle((x0, y0), w, h, facecolor=col, edgecolor="white", linewidth=0.35, alpha=0.90))
    zx0, zx1 = zoom_xlim
    zy0, zy1 = zoom_ylim
    ax1.add_patch(Rectangle((zx0, zy0), zx1 - zx0, zy1 - zy0, facecolor="none",
                            edgecolor=CUMCM_COLORS["coral"], linestyle="--", linewidth=1.1, zorder=5))
    ax1.set_xlim(*full_xlim)
    ax1.set_ylim(*full_ylim)
    ax2.set_xlim(*zoom_xlim)
    ax2.set_ylim(*zoom_ylim)
    for ax, ttl in [(ax1, title_left), (ax2, title_right)]:
        despine(ax, keep_box=True, grid=None)
        ax.set_xlabel(xlabel)
        ax.set_ylabel(ylabel)
        ax.set_title(ttl)
    handles = [mpatches.Patch(facecolor=c, label=k) for k, c in class_colors.items()]
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, -0.14),
               ncol=len(class_colors), frameon=False)
    return fig


def plot_bound_convergence(
    step_names: Sequence[str], upper_bounds: Sequence[float], lower_bound: float,
    lower_label: str = "可行构造下界", zoom_last_k: int = 3,
    xlabel_left: str = "新增数量上界 (台)", title_left: str = "(a) 各种结构约束给出的上界",
    title_right: str = "(b) 最后三步的上下界收敛", width_cm: float = FULL_W_CM, height_cm: float = 5.8,
):
    apply_cumcm_style(8.8)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(width_cm * CM_TO_IN, height_cm * CM_TO_IN),
                                   gridspec_kw={"width_ratios": [1.25, 1.0], "wspace": 0.30})
    y = np.arange(len(step_names))
    ub = np.asarray(upper_bounds, dtype=float)
    bar_cols = [CUMCM_COLORS["navy"] if i < len(ub) - 1 else CUMCM_COLORS["ochre"] for i in range(len(ub))]
    ax1.barh(y, ub, height=0.52, color=bar_cols, edgecolor="none")
    for yi, v in zip(y, ub):
        ax1.text(v + max(ub) * 0.02, yi, f"{v:g}", va="center", ha="left", fontsize=8.2, color=CUMCM_COLORS["dark"])
    ax1.set_yticks(y)
    ax1.set_yticklabels(step_names)
    ax1.invert_yaxis()
    ax1.set_xlim(0, max(ub) * 1.18)
    ax1.set_xlabel(xlabel_left)
    ax1.set_title(title_left)
    despine(ax1, keep_box=False, grid="x")

    k = min(zoom_last_k, len(ub))
    zk_x = np.arange(k)
    zk_y = ub[-k:]
    zk_lab = [s if len(s) <= 6 else (s[:3] + "\n" + s[3:]) for s in step_names[-k:]]
    ax2.plot(zk_x, zk_y, marker="o", color=CUMCM_COLORS["navy"], lw=1.8, label="理论资源上界")
    ax2.axhline(lower_bound, color=CUMCM_COLORS["teal"], ls="--", lw=1.4, label=f"{lower_label}：{lower_bound:g}")
    for x, v in zip(zk_x, zk_y):
        ax2.annotate(f"{v:g}", xy=(x, v), xytext=(7, 5), textcoords="offset points",
                     ha="left", va="bottom", fontsize=8.3, fontweight="bold", color=CUMCM_COLORS["navy"])
    ax2.set_xticks(zk_x)
    ax2.set_xticklabels(zk_lab, fontsize=8.0)
    ax2.set_xlim(-0.35, k - 0.45)
    pad = max(2.4, (max(zk_y) - lower_bound) * 0.34)
    ax2.set_ylim(lower_bound - pad * 0.85, max(zk_y) + pad)
    ax2.set_title(title_right)
    despine(ax2, keep_box=False, grid="y")
    ax2.legend(loc="upper right", frameon=False, fontsize=8.0)
    return fig


# =============================================================================
# DOMAIN-CONCRETIZED SCENE HELPERS & E-TYPE ARCHETYPES
# =============================================================================

def add_scene_context(
    ax, xlim: Tuple[float, float], ylim: Tuple[float, float],
    surface_color: str = "#F5F1E8", border_color: str = "#8C9AA8",
    zones: Optional[Sequence[Dict[str, object]]] = None,
    grid_alpha: float = 0.16,
):
    """Apply a domain-grounded low-saturation scene surface and optional geometric zones."""
    ax.set_facecolor(surface_color)
    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)
    for sp in ax.spines.values():
        sp.set_visible(True)
        sp.set_color(border_color)
        sp.set_linewidth(1.0)
    if zones:
        for z in zones:
            ztype = z.get("type", "rect")
            ec = str(z.get("edgecolor", border_color))
            fc = str(z.get("facecolor", "none"))
            lw = float(z.get("lw", 0.9))
            ls = str(z.get("ls", "-"))
            if ztype == "rect":
                x0, y0, w, h = z["xywh"]
                ax.add_patch(Rectangle((x0, y0), w, h, facecolor=fc, edgecolor=ec, lw=lw, ls=ls, zorder=1))
            elif ztype == "circle":
                cx, cy = z["center"]
                ax.add_patch(mpatches.Circle((cx, cy), float(z["r"]), facecolor=fc, edgecolor=ec, lw=lw, ls=ls, zorder=1))
            elif ztype == "line":
                (x1, y1), (x2, y2) = z["pts"]
                ax.plot([x1, x2], [y1, y2], color=ec, lw=lw, ls=ls, zorder=1)
    if grid_alpha > 0:
        ax.grid(True, linestyle=":", linewidth=0.5, color=border_color, alpha=grid_alpha, zorder=0)


def draw_entity_marker(
    ax, x: float, y: float, kind: str = "person",
    color: str = "#1D446B", scale: float = 1.0, label: str = "",
    label_offset: Tuple[float, float] = (0.0, 0.0), zorder: int = 6,
    icon_id: str = "", flip_x: bool = False,
):
    """Draw a crisp open-source SVG vector silhouette on Matplotlib axes via cumcm_icon_kit (no crude hand-coded polygons!)."""
    from cumcm_icon_kit import embed_svg_icon_in_axes

    DEFAULT_ICONS = {
        "person": "mdi:run-fast",
        "player": "mdi:run-fast",
        "basketball": "mdi:basketball",
        "vehicle": "mdi:truck-outline",
        "drone": "mdi:quadcopter",
        "sensor": "mdi:radar",
        "facility": "mdi:factory",
    }
    chosen_icon = icon_id or DEFAULT_ICONS.get(kind, "mdi:map-marker")
    xr = abs(ax.get_xlim()[1] - ax.get_xlim()[0]) or 10.0
    yr = abs(ax.get_ylim()[1] - ax.get_ylim()[0]) or 10.0
    size_data = min(xr, yr) * 0.115 * scale

    embed_svg_icon_in_axes(
        ax, chosen_icon, x, y, size_data=size_data,
        color=color, edge_color="white", flip_x=flip_x, alpha=0.96, zorder=zorder,
    )
    if label:
        ox, oy = label_offset
        if ox == 0.0 and oy == 0.0:
            oy = -0.68 * size_data
        ax.text(x + ox, y + oy, sanitize_label(label), ha="center", va="top",
                fontsize=7.8, fontweight="bold", color=CUMCM_COLORS["dark"],
                bbox=dict(facecolor="white", edgecolor="#D8DEE6", lw=0.45, pad=1.4, alpha=0.92), zorder=zorder + 1)


def plot_eval_quadrant_and_weights(
    item_x: np.ndarray, item_y: np.ndarray, item_groups: Sequence[str],
    x_thresh: float, y_thresh: float,
    indicator_names: Sequence[str], weights: Sequence[float],
    xlabel_left: str = "投入成本指数", ylabel_left: str = "综合效益指数",
    xlabel_right: str = "组合评价权重 (%)",
    title_left: str = "(a) 指标四象限分级分布", title_right: str = "(b) 核心指标组合权重排序",
    width_cm: float = FULL_W_CM, height_cm: float = 6.2,
):
    """E-type dual-panel archetype: business quadrant classification + indicator weight ranking."""
    apply_cumcm_style(8.8)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(width_cm * CM_TO_IN, height_cm * CM_TO_IN),
                                   gridspec_kw={"width_ratios": [1.15, 1.0], "wspace": 0.34})
    uniq = list(dict.fromkeys(item_groups))
    mk_list = ["o", "s", "^", "D"]
    seq_cols = [CUMCM_COLORS["navy"], CUMCM_COLORS["teal"], CUMCM_COLORS["ochre"], CUMCM_COLORS["coral"], CUMCM_COLORS["steel"]]
    for idx, g in enumerate(uniq):
        m = np.array([ig == g for ig in item_groups])
        ax1.scatter(item_x[m], item_y[m], s=36, color=seq_cols[idx % len(seq_cols)],
                    marker=mk_list[idx % len(mk_list)], edgecolor="white", lw=0.5, alpha=0.88, label=g, zorder=4)
    ax1.axvline(x_thresh, color=CUMCM_COLORS["coral"], ls="--", lw=1.0, zorder=2)
    ax1.axhline(y_thresh, color=CUMCM_COLORS["coral"], ls="--", lw=1.0, zorder=2)
    ax1.set_xlabel(xlabel_left)
    ax1.set_ylabel(ylabel_left)
    ax1.set_title(title_left, pad=22)
    despine(ax1, keep_box=True, grid="both")
    ax1.legend(loc="upper center", bbox_to_anchor=(0.5, 1.13), ncol=min(4, len(uniq)), frameon=False, fontsize=7.4, columnspacing=0.8, handletextpad=0.3)

    y_pos = np.arange(len(indicator_names))
    w_arr = np.asarray(weights, dtype=float)
    cols = [CUMCM_COLORS["navy"] if i < 3 else CUMCM_COLORS["steel"] for i in range(len(w_arr))]
    hatches = ["" if i < 3 else "///" for i in range(len(w_arr))]
    bars = ax2.barh(y_pos, w_arr, height=0.58, color=cols, edgecolor="white", lw=0.6)
    for b, h in zip(bars, hatches):
        if h:
            b.set_hatch(h)
    for yi, wv in zip(y_pos, w_arr):
        ax2.text(wv + max(w_arr) * 0.025, yi, f"{wv:.1f}%", va="center", ha="left", fontsize=7.8, color=CUMCM_COLORS["dark"])
    ax2.set_yticks(y_pos)
    ax2.set_yticklabels(indicator_names)
    ax2.invert_yaxis()
    ax2.set_xlim(0, max(w_arr) * 1.24)
    ax2.set_xlabel(xlabel_right)
    ax2.set_title(title_right)
    despine(ax2, keep_box=False, grid="x")
    return fig


# =============================================================================
# PUBLICATION-GRADE 3D SCIENTIFIC PLOTTING & PRECISION DETAIL CALLOUT TOOLKIT
# =============================================================================

class _Live3DAnnotation(matplotlib.text.Annotation):
    """3D-anchored 2D annotation whose leader tip tracks proj3d.proj_transform live at every draw."""

    def __init__(self, text: str, xyz: Tuple[float, float, float], *args, **kwargs):
        self._target_xyz = (float(xyz[0]), float(xyz[1]), float(xyz[2]))
        self._cumcm_3d_callout = True
        super().__init__(text, xy=(0.0, 0.0), *args, **kwargs)

    def sync_projection(self) -> None:
        if self.axes is not None and hasattr(self.axes, "get_proj"):
            from mpl_toolkits.mplot3d import proj3d
            x2, y2, _ = proj3d.proj_transform(*self._target_xyz, self.axes.get_proj())
            self.xy = (float(x2), float(y2))

    def draw(self, renderer) -> None:
        self.sync_projection()
        super().draw(renderer)


class _Live3DInsetConnector(matplotlib.lines.Line2D):
    """Figure-level dashed zoom leader dynamically linking a 3D point to a 2D inset frame corner."""

    def __init__(self, ax3d, inset_ax, target_xyz: Tuple[float, float, float], corner_slot: int = 0,
                 explicit_corner: str = "", **kwargs):
        self._ax3d = ax3d
        self._inset_ax = inset_ax
        self._target_xyz = (float(target_xyz[0]), float(target_xyz[1]), float(target_xyz[2]))
        self._corner_slot = int(corner_slot)
        self._explicit_corner = str(explicit_corner or "")
        super().__init__([0.0, 0.0], [0.0, 0.0], **kwargs)

    def _pick_corner(self, fx: float, fy: float, pos) -> Tuple[float, float]:
        corners = {
            "tl": (pos.x0, pos.y1),
            "tr": (pos.x1, pos.y1),
            "bl": (pos.x0, pos.y0),
            "br": (pos.x1, pos.y0),
        }
        if self._explicit_corner in corners:
            return corners[self._explicit_corner]
        # Tangent magnifying-cone corners so dashed leaders never cut across inset content
        if fx < pos.x0:
            if fy < pos.y0:
                pair = ("tl", "br")
            elif fy > pos.y1:
                pair = ("tr", "bl")
            else:
                pair = ("tl", "bl")
        elif fx > pos.x1:
            if fy < pos.y0:
                pair = ("tr", "bl")
            elif fy > pos.y1:
                pair = ("tl", "br")
            else:
                pair = ("tr", "br")
        else:
            pair = ("bl", "br") if fy < pos.y0 else ("tl", "tr")
        return corners[pair[self._corner_slot % 2]]

    def sync_endpoints(self) -> None:
        if self.figure is None or self._ax3d is None or self._inset_ax is None:
            return
        from mpl_toolkits.mplot3d import proj3d
        x2, y2, _ = proj3d.proj_transform(*self._target_xyz, self._ax3d.get_proj())
        px_d, py_d = self._ax3d.transData.transform((float(x2), float(y2)))
        fx, fy = self.figure.transFigure.inverted().transform((float(px_d), float(py_d)))
        pos = self._inset_ax.get_position()
        cx, cy = self._pick_corner(float(fx), float(fy), pos)
        self.set_data([float(fx), float(cx)], [float(fy), float(cy)])

    def draw(self, renderer) -> None:
        self.sync_endpoints()
        super().draw(renderer)


def _ensure_3d_draw_hook(fig) -> None:
    """Attach an idempotent draw_event callback so interactive/non-kit saves also refresh 3D callouts."""
    if fig is None or getattr(fig, "_cumcm_3d_draw_hooked", False):
        return
    def _on_draw(_event):
        sync_3d_annotations(fig)
    try:
        fig.canvas.mpl_connect("draw_event", _on_draw)
        fig._cumcm_3d_draw_hooked = True
    except Exception:
        pass


def setup_cumcm_3d_ax(
    ax,
    xlabel: str = "",
    ylabel: str = "",
    zlabel: str = "",
    elev: float = 26,
    azim: float = -56,
    box_aspect: Tuple[float, float, float] = (1.18, 1.0, 0.78),
    grid_alpha: float = 0.45,
    pane_color: Tuple[float, float, float, float] = (0.985, 0.99, 0.995, 0.85),
    pane_edgecolor: str = "#CBD5E1",
    labelpad: Tuple[float, float, float] = (8.0, 8.0, 7.0),
    tick_pad: Tuple[float, float, float] = (2.0, 2.0, 3.0),
    tick_labelsize: float = 8.0,
    label_fontsize: float = 9.0,
    max_ticks: Optional[int] = 5,
):
    """Configure a Matplotlib Axes3D with clean near-white panes, crisp light grid, and non-overlapping 3D labels."""
    ax.set_facecolor("white")
    for axis in (ax.xaxis, ax.yaxis, ax.zaxis):
        axis.pane.set_facecolor(pane_color)
        axis.pane.set_edgecolor(pane_edgecolor)
        axis.pane.set_linewidth(0.75)
        axis.line.set_color("#334155")
        axis.line.set_linewidth(0.85)
        axis._axinfo["grid"].update({
            "color": "#CBD5E1",
            "linestyle": "--",
            "linewidth": 0.55,
            "alpha": float(grid_alpha),
        })
        if max_ticks is not None and max_ticks >= 3:
            axis.set_major_locator(mticker.MaxNLocator(nbins=int(max_ticks)))

    ax.view_init(elev=float(elev), azim=float(azim))
    if box_aspect is not None:
        ax.set_box_aspect(box_aspect)

    lp = labelpad if isinstance(labelpad, (tuple, list)) and len(labelpad) == 3 else (float(labelpad),) * 3
    tp = tick_pad if isinstance(tick_pad, (tuple, list)) and len(tick_pad) == 3 else (float(tick_pad),) * 3
    if xlabel:
        ax.set_xlabel(sanitize_label(xlabel), fontsize=label_fontsize, labelpad=lp[0], color=CUMCM_COLORS["dark"])
    if ylabel:
        ax.set_ylabel(sanitize_label(ylabel), fontsize=label_fontsize, labelpad=lp[1], color=CUMCM_COLORS["dark"])
    if zlabel:
        ax.set_zlabel(sanitize_label(zlabel), fontsize=label_fontsize, labelpad=lp[2], color=CUMCM_COLORS["dark"])

    ax.tick_params(axis="x", pad=tp[0], labelsize=tick_labelsize, colors=CUMCM_COLORS["dark"])
    ax.tick_params(axis="y", pad=tp[1], labelsize=tick_labelsize, colors=CUMCM_COLORS["dark"])
    ax.tick_params(axis="z", pad=tp[2], labelsize=tick_labelsize, colors=CUMCM_COLORS["dark"])
    return ax


def plot_3d_surface_with_contours(
    ax,
    X: np.ndarray,
    Y: np.ndarray,
    Z: np.ndarray,
    cmap: str = "viridis",
    z_offset: Optional[float] = None,
    add_contours: bool = True,
    add_colorbar: bool = True,
    cb_label: str = "",
    shade: bool = True,
    rstride: int = 1,
    cstride: int = 1,
    alpha: float = 0.92,
    edgecolor: str = "none",
    rasterized: bool = True,
    levels: int = 14,
    light_azdeg: float = 315.0,
    light_altdeg: float = 45.0,
    cb_shrink: float = 0.64,
    cb_pad: float = 0.08,
    cb_aspect: int = 18,
) -> Dict[str, object]:
    """Plot a shaded, SVG-safe 3D surface with base contourf+contour projection and compact colorbar."""
    from matplotlib.colors import LightSource, Normalize
    from matplotlib.cm import ScalarMappable

    Xa, Ya, Za = np.asarray(X, float), np.asarray(Y, float), np.asarray(Z, float)
    zmin = float(np.nanmin(Za))
    zmax = float(np.nanmax(Za))
    z_span = max(1e-9, zmax - zmin)
    cm_obj = plt.get_cmap(cmap) if isinstance(cmap, str) else cmap
    norm = Normalize(vmin=zmin, vmax=zmax)

    lw_edge = 0.25 if edgecolor not in (None, "none", "") else 0.0
    if shade:
        ls = LightSource(azdeg=float(light_azdeg), altdeg=float(light_altdeg))
        rgb = ls.shade(Za, cmap=cm_obj, vert_exag=0.30, blend_mode="soft", vmin=zmin, vmax=zmax)
        if alpha < 1.0:
            rgb[..., 3] = float(alpha)
        surf = ax.plot_surface(
            Xa, Ya, Za,
            facecolors=rgb,
            rstride=rstride,
            cstride=cstride,
            shade=False,
            edgecolor=edgecolor,
            linewidth=lw_edge,
            antialiased=True,
            zorder=4,
        )
    else:
        surf = ax.plot_surface(
            Xa, Ya, Za,
            cmap=cm_obj,
            norm=norm,
            rstride=rstride,
            cstride=cstride,
            alpha=float(alpha),
            edgecolor=edgecolor,
            linewidth=lw_edge,
            antialiased=True,
            zorder=4,
        )
    if rasterized:
        surf.set_rasterized(True)

    eff_z_offset = float(z_offset) if z_offset is not None else (zmin - 0.26 * z_span)
    cf = cl = None
    if add_contours:
        cf = ax.contourf(
            Xa, Ya, Za,
            zdir="z",
            offset=eff_z_offset,
            levels=int(levels),
            cmap=cm_obj,
            vmin=zmin,
            vmax=zmax,
            alpha=0.72,
            zorder=1,
        )
        cl = ax.contour(
            Xa, Ya, Za,
            zdir="z",
            offset=eff_z_offset,
            levels=max(6, int(levels) // 2),
            colors="#334155",
            linewidths=0.55,
            alpha=0.65,
            zorder=2,
        )
        cur_lo, cur_hi = ax.get_zlim()
        ax.set_zlim(min(cur_lo, eff_z_offset), max(cur_hi, zmax + 0.08 * z_span))

    mappable = ScalarMappable(norm=norm, cmap=cm_obj)
    mappable.set_array(Za)
    cb = None
    if add_colorbar:
        cb = ax.figure.colorbar(mappable, ax=ax, shrink=cb_shrink, aspect=cb_aspect, pad=cb_pad)
        cb.outline.set_linewidth(0.65)
        cb.outline.set_edgecolor("#475569")
        cb.ax.tick_params(labelsize=7.8, colors=CUMCM_COLORS["dark"])
        if cb_label:
            cb.set_label(sanitize_label(cb_label), fontsize=8.6, labelpad=6.0, color=CUMCM_COLORS["dark"])

    return {
        "surface": surf,
        "contourf": cf,
        "contour": cl,
        "colorbar": cb,
        "z_offset": eff_z_offset,
        "mappable": mappable,
    }


def plot_3d_curve_with_droplines(
    ax,
    x: Sequence[float],
    y: Sequence[float],
    z: Sequence[float],
    color: Optional[str] = None,
    linewidth: float = 2.0,
    dropline_indices: Optional[Sequence[int]] = None,
    shadow_z: Optional[float] = None,
    marker_indices: Optional[Sequence[int]] = None,
    label: Optional[str] = None,
    shadow_color: str = "#94A3B8",
    dropline_color: str = "#64748B",
    marker_color: Optional[str] = None,
    marker: str = "o",
    markersize: float = 34.0,
    zorder: int = 6,
) -> Dict[str, object]:
    """Plot a 3D trajectory/Pareto curve with floor shadow projection, vertical dashed droplines, and key markers."""
    xa = np.asarray(x, float).ravel()
    ya = np.asarray(y, float).ravel()
    za = np.asarray(z, float).ravel()
    n = len(xa)
    col = color or CUMCM_COLORS["navy"]
    zmin, zmax = float(np.nanmin(za)), float(np.nanmax(za))
    z_span = max(1e-9, zmax - zmin)
    if shadow_z is None:
        cur_lo, _ = ax.get_zlim()
        min_drop = zmin - z_span * 0.05
        max_drop = zmin - z_span * 2.0
        eff_shadow_z = cur_lo if (max_drop < cur_lo < min_drop) else (zmin - 0.20 * z_span)
    else:
        eff_shadow_z = float(shadow_z)

    shadow_line, = ax.plot(
        xa, ya, np.full_like(za, eff_shadow_z),
        color=shadow_color, linewidth=max(1.0, linewidth * 0.62),
        linestyle="-", alpha=0.68, zorder=2,
    )
    main_line, = ax.plot(
        xa, ya, za,
        color=col, linewidth=float(linewidth),
        label=sanitize_label(label) if label else None,
        zorder=zorder,
    )

    if dropline_indices is None and n >= 2:
        k_drop = min(5, n)
        drop_idx = [int(i) for i in np.linspace(0, n - 1, k_drop, dtype=int)]
    else:
        drop_idx = [int(i) for i in (dropline_indices or []) if 0 <= int(i) < n]

    drop_lines = []
    if drop_idx:
        for idx in drop_idx:
            dl, = ax.plot(
                [xa[idx], xa[idx]], [ya[idx], ya[idx]], [eff_shadow_z, za[idx]],
                color=dropline_color, linestyle="--", linewidth=0.85, alpha=0.75, zorder=3,
            )
            drop_lines.append(dl)
        ax.scatter(
            xa[drop_idx], ya[drop_idx], np.full(len(drop_idx), eff_shadow_z),
            s=18.0, facecolors="white", edgecolors=dropline_color, linewidths=1.0,
            depthshade=False, zorder=4,
        )

    mk_idx = drop_idx if marker_indices is None else [int(i) for i in marker_indices if 0 <= int(i) < n]
    mk_artist = None
    if mk_idx:
        mk_artist = ax.scatter(
            xa[mk_idx], ya[mk_idx], za[mk_idx],
            s=float(markersize), color=marker_color or col, marker=marker,
            edgecolors="white", linewidths=0.9, depthshade=False, zorder=zorder + 2,
        )

    cur_lo, cur_hi = ax.get_zlim()
    ax.set_zlim(min(cur_lo, eff_shadow_z), max(cur_hi, zmax + 0.08 * z_span))
    return {
        "line": main_line,
        "shadow": shadow_line,
        "droplines": drop_lines,
        "markers": mk_artist,
        "shadow_z": eff_shadow_z,
    }


def annotate_3d_detail(
    ax,
    xyz: Tuple[float, float, float],
    xytext_ax: Tuple[float, float],
    text: str,
    color: str = "#1F2937",
    marker_color: str = "#C0392B",
    fontsize: float = 8.5,
    rad: float = 0.14,
    highlight_point: bool = True,
    box_fc: str = "white",
    box_ec: str = "#475569",
    marker: str = "o",
    marker_size: float = 48.0,
    ha: str = "auto",
    va: str = "auto",
    arrow_lw: float = 1.05,
    drop_to_z: Optional[float] = None,
    drop_color: str = "#64748B",
):
    """Anchor a collision-safe white-boxed 2D detail callout to an exact 3D point via live proj3d projection."""
    tx, ty, tz = float(xyz[0]), float(xyz[1]), float(xyz[2])
    ax_u, ax_v = float(xytext_ax[0]), float(xytext_ax[1])

    if drop_to_z is not None:
        dz = float(drop_to_z)
        ax.plot([tx, tx], [ty, ty], [dz, tz], color=drop_color, linestyle="--", linewidth=0.9, alpha=0.82, zorder=8)
        ax.scatter([tx], [ty], [dz], s=22.0, facecolors="white", edgecolors=marker_color, linewidths=1.1, depthshade=False, zorder=9)

    if highlight_point:
        ax.scatter(
            [tx], [ty], [tz],
            s=float(marker_size), color=marker_color, marker=marker,
            edgecolors="white", linewidths=1.1, depthshade=False, zorder=20,
        )

    eff_ha = ("left" if ax_u < 0.35 else ("right" if ax_u > 0.65 else "center")) if ha == "auto" else ha
    eff_va = ("top" if ax_v > 0.72 else ("bottom" if ax_v < 0.28 else "center")) if va == "auto" else va

    ann = _Live3DAnnotation(
        sanitize_label(text),
        xyz=(tx, ty, tz),
        xycoords="data",
        xytext=(ax_u, ax_v),
        textcoords="axes fraction",
        ha=eff_ha,
        va=eff_va,
        fontsize=float(fontsize),
        color=color,
        bbox=dict(
            boxstyle="round,pad=0.32",
            facecolor=box_fc,
            edgecolor=box_ec,
            linewidth=0.85,
            alpha=0.96,
        ),
        arrowprops=dict(
            arrowstyle="-|>,head_length=0.45,head_width=0.22",
            color=box_ec,
            linewidth=float(arrow_lw),
            shrinkA=2.0,
            shrinkB=4.5,
            connectionstyle=f"arc3,rad={float(rad)}",
        ),
        zorder=25,
    )
    ann.set_clip_on(False)
    ax._add_text(ann)
    ann.sync_projection()
    _ensure_3d_draw_hook(ax.figure)
    return ann


def add_3d_zoom_inset(
    fig,
    ax3d,
    target_xyz: Tuple[float, float, float],
    inset_rect: Sequence[float],
    connector_corners: object = "auto",
    line_color: str = "#475569",
    line_style: str = "--",
    line_width: float = 0.95,
    frame_edgecolor: str = "#334155",
    frame_linewidth: float = 0.95,
    highlight_point: bool = True,
    marker_color: str = "#C0392B",
    marker_size: float = 52.0,
    title: str = "",
    title_fontsize: float = 8.0,
):
    """Create a framed 2D local-detail zoom inset connected to an exact 3D point via live dashed leaders."""
    tx, ty, tz = float(target_xyz[0]), float(target_xyz[1]), float(target_xyz[2])
    if highlight_point:
        ax3d.scatter(
            [tx], [ty], [tz],
            s=float(marker_size) * 2.1, facecolors="none", edgecolors=marker_color,
            linewidths=1.25, depthshade=False, zorder=19,
        )
        ax3d.scatter(
            [tx], [ty], [tz],
            s=float(marker_size) * 0.72, color=marker_color, edgecolors="white",
            linewidths=0.9, depthshade=False, zorder=20,
        )

    inset_ax = fig.add_axes(list(inset_rect), facecolor="white", zorder=15)
    inset_ax._cumcm_3d_inset = True
    inset_ax._cumcm_parent_3d = ax3d
    for sp in inset_ax.spines.values():
        sp.set_visible(True)
        sp.set_edgecolor(frame_edgecolor)
        sp.set_linewidth(float(frame_linewidth))
    inset_ax.tick_params(labelsize=7.2, length=2.5, width=0.65, pad=2.0, colors=CUMCM_COLORS["dark"])
    if title:
        inset_ax.set_title(sanitize_label(title), fontsize=float(title_fontsize), pad=3.5, color=CUMCM_COLORS["dark"])

    explicit_list: List[str] = ["", ""]
    if isinstance(connector_corners, (tuple, list)) and len(connector_corners) >= 2:
        explicit_list = [str(connector_corners[0]), str(connector_corners[1])]

    for slot in (0, 1):
        conn = _Live3DInsetConnector(
            ax3d,
            inset_ax,
            target_xyz=(tx, ty, tz),
            corner_slot=slot,
            explicit_corner=explicit_list[slot],
            color=line_color,
            linestyle=line_style,
            linewidth=float(line_width),
            alpha=0.82,
            transform=fig.transFigure,
            clip_on=False,
            zorder=14,
        )
        fig.add_artist(conn)
        conn.sync_endpoints()

    _ensure_3d_draw_hook(fig)
    return inset_ax
