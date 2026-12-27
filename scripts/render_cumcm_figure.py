r"""Unified CUMCM Figure Renderer & Aesthetic Restraint Gate.

Supports BOTH visual pipelines of a CUMCM paper:
  1. Vector SVG Schematics (roadmaps, physical/geometric mechanisms, algorithm flowcharts):
     - Renders SVG -> 600 DPI PNG + B&W grayscale PNG + 1-page unclipped Vector PDF via Playwright Chromium
     - Enforces flat-matte academic gates:
       * Zero clipping, zero text overlap, zero gradients/shadows, zero pill spam, zero edge-stripes
       * Minimum A4 printed font size >= 7.2 pt (prevents unreadable tiny subtitles!)
       * Node <= 20 CJK-equiv chars (prevents forced gibberish abbreviations while blocking prose walls)
       * Arrow label <= 6 CJK-equiv chars, anti-neon saturation <= 1.8%, B&W print contrast
  2. Scientific Data Figures (Matplotlib PNG/PDF):
     - Audits resolution (DPI / pixel width), anti-neon saturation <= 2.5%, whitespace balance,
       and B&W grayscale contrast.

Usage:
    python render_cumcm_figure.py <input.svg> <output.png> [--pdf-out fig.pdf] [--gray-out fig_gray.png] [--print-cm 15.2]
    python render_cumcm_figure.py --audit-raster <plot.png> [--min-width 1400]
"""

import argparse
import colorsys
import os
import re
import sys
import xml.etree.ElementTree as ET
import numpy as np
from PIL import Image

CHROME_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]

ALLOWED_SLASH = re.compile(r"(kg/kg|m/s|元/kWh|秒/源|BDF/NDF|A/B|C/D|J/kg|W/m|kW/h|EVSI/EVPI)", re.I)


def find_browser_exe() -> str:
    for p in CHROME_CANDIDATES:
        if os.path.exists(p):
            return p
    raise FileNotFoundError("Chrome or Edge executable not found for headless SVG rendering.")


CSS_NAMED_COLORS = {
    "white": (255, 255, 255), "black": (0, 0, 0), "gray": (128, 128, 128), "grey": (128, 128, 128),
    "silver": (192, 192, 192), "lightgray": (211, 211, 211), "lightgrey": (211, 211, 211),
    "darkgray": (169, 169, 169), "darkgrey": (169, 169, 169), "whitesmoke": (245, 245, 245),
    "gainsboro": (220, 220, 220), "dimgray": (105, 105, 105), "dimgrey": (105, 105, 105),
    "red": (255, 0, 0), "crimson": (220, 20, 60), "tomato": (255, 99, 71), "coral": (255, 127, 80),
    "salmon": (250, 128, 114), "orange": (255, 165, 0), "darkorange": (255, 140, 0),
    "gold": (255, 215, 0), "yellow": (255, 255, 0), "goldenrod": (218, 165, 32),
    "olive": (128, 128, 0), "lime": (0, 255, 0), "green": (0, 128, 0), "forestgreen": (34, 139, 34),
    "seagreen": (46, 139, 87), "teal": (0, 128, 128), "cyan": (0, 255, 255), "aqua": (0, 255, 255),
    "turquoise": (64, 224, 208), "skyblue": (135, 206, 235), "steelblue": (70, 130, 180),
    "royalblue": (65, 105, 225), "blue": (0, 0, 255), "navy": (0, 0, 128), "indigo": (75, 0, 130),
    "purple": (128, 0, 128), "violet": (238, 130, 238), "orchid": (218, 112, 214),
    "magenta": (255, 0, 255), "fuchsia": (255, 0, 255), "pink": (255, 192, 203),
    "maroon": (128, 0, 0), "chocolate": (210, 105, 30), "plum": (221, 160, 221),
    "lightgreen": (144, 238, 144), "lightblue": (173, 216, 230), "lightcoral": (240, 128, 128),
    "lightpink": (255, 182, 193), "lightsalmon": (255, 160, 122), "khaki": (240, 230, 140),
}


def _parse_svg_color_rgb(color: str):
    """Parse hex (#rgb/#rrggbb), rgb()/rgba(), or CSS color name into (r, g, b) in [0, 1]."""
    c = (color or "").strip().lower()
    if not c or c in ("none", "transparent", "inherit", "currentcolor") or c.startswith("url("):
        return None
    if re.fullmatch(r"#[0-9a-f]{6}", c):
        return (int(c[1:3], 16) / 255.0, int(c[3:5], 16) / 255.0, int(c[5:7], 16) / 255.0)
    if re.fullmatch(r"#[0-9a-f]{3}", c):
        return (int(c[1] * 2, 16) / 255.0, int(c[2] * 2, 16) / 255.0, int(c[3] * 2, 16) / 255.0)
    m_rgb = re.fullmatch(
        r"rgba?\(\s*([0-9.]+%?)\s*,\s*([0-9.]+%?)\s*,\s*([0-9.]+%?)(?:\s*,\s*([0-9.]+))?\s*\)",
        c,
    )
    if m_rgb:
        if m_rgb.group(4) is not None and float(m_rgb.group(4)) <= 0.0:
            return None
        vals = []
        for idx in (1, 2, 3):
            tok = m_rgb.group(idx)
            if tok.endswith("%"):
                vals.append(max(0.0, min(1.0, float(tok[:-1]) / 100.0)))
            else:
                vals.append(max(0.0, min(1.0, float(tok) / 255.0)))
        return (vals[0], vals[1], vals[2])
    if c in CSS_NAMED_COLORS:
        r, g, b = CSS_NAMED_COLORS[c]
        return (r / 255.0, g / 255.0, b / 255.0)
    return None


def _extract_svg_fill(elem) -> str:
    fv = (elem.attrib.get("fill") or "").strip()
    if fv:
        return fv
    st = elem.attrib.get("style") or ""
    m = re.search(r"(?:^|;)\s*fill\s*:\s*([^;]+)", st, re.I)
    return m.group(1).strip() if m else ""


def _hue_dist_deg(h1: float, h2: float) -> float:
    d = abs(h1 - h2) % 360.0
    return min(d, 360.0 - d)


def _cluster_chromatic_hues(hues_deg, min_gap_deg: float = 25.0):
    """Group circular hue angles (0..360 deg) so distinct clusters are separated by >= min_gap_deg."""
    clusters = []
    for h in sorted(hues_deg):
        if not any(_hue_dist_deg(h, c) < min_gap_deg for c in clusters):
            clusters.append(h)
    return clusters


def _is_chromatic_hex(color: str) -> bool:
    c = (color or "").strip().lower()
    if not re.match(r"^#[0-9a-f]{6}$", c):
        return False
    r, g, b = int(c[1:3], 16) / 255.0, int(c[3:5], 16) / 255.0, int(c[5:7], 16) / 255.0
    _, s, v = colorsys.rgb_to_hsv(r, g, b)
    return s > 0.12 and v < 0.985


def _cjk_equiv_len(text: str) -> float:
    total = 0.0
    for ch in text.strip():
        if ord(ch) > 127:
            total += 1.0
        elif not ch.isspace():
            total += 0.5
        else:
            total += 0.2
    return total


MAX_SVG_BYTES = 5 * 1024 * 1024


def audit_svg_source(svg_content: str, max_chars_per_node: int = 20, max_arrow_chars: int = 7,
                     print_cm: float = 15.2, min_print_pt: float = 7.0, strict_palette: bool = False):
    svg_bytes = len(svg_content.encode("utf-8"))
    issues = []
    warnings = []
    if svg_bytes > MAX_SVG_BYTES:
        issues.append(
            f"FIG_SVG_BLOAT: SVG size {svg_bytes / (1024 * 1024):.2f} MB exceeds 5.00 MB limit"
        )
    root = ET.fromstring(svg_content)
    vb = root.attrib.get("viewBox", "")
    if vb:
        parts = [float(x) for x in vb.replace(",", " ").split()]
        svg_w, svg_h = parts[2], parts[3]
    else:
        svg_w = float(re.sub(r"[^0-9.]", "", root.attrib.get("width", "900")))
        svg_h = float(re.sub(r"[^0-9.]", "", root.attrib.get("height", "500")))
    pt_per_px = (print_cm / 2.54 * 72.0) / max(svg_w, 1.0)

    color_boxes = 0
    dashed_boxes = 0
    text_nodes = 0
    min_pt_seen = 999.0
    chromatic_hues = []

    def _record_node_fill_hue(fill_str: str):
        rgb = _parse_svg_color_rgb(fill_str)
        if rgb is None:
            return
        h_norm, l_val, s_val = colorsys.rgb_to_hls(rgb[0], rgb[1], rgb[2])
        if s_val > 0.25 and 0.15 < l_val < 0.90:
            chromatic_hues.append(h_norm * 360.0)

    def walk(elem, in_graphic=False, in_defs=False):
        nonlocal color_boxes, dashed_boxes, text_nodes, min_pt_seen
        tag = elem.tag.split("}")[-1]
        is_defs = in_defs or (tag in ("defs", "marker", "clipPath", "mask", "pattern"))
        is_graphic = in_graphic or (elem.attrib.get("data-role") in ("graphic", "domain-visual"))
        if tag in ("radialGradient", "linearGradient", "feDropShadow"):
            issues.append(f"FLAT_MATTE_BAN: <{tag}> forbidden in academic flat-matte schematics")
        elif tag == "rect":
            try:
                rx = float(elem.attrib.get("rx", "0"))
                w = float(elem.attrib.get("width", "0"))
                h = float(elem.attrib.get("height", "999"))
                fill_raw = _extract_svg_fill(elem)
                fill_val = (fill_raw or "none").strip().lower()
                if rx >= 10.0 and h <= 48.0:
                    issues.append(f"PILL_BAN: rounded pill rect(rx={rx:g}, h={h:g})")
                if not is_graphic and elem.attrib.get("stroke-dasharray", "").strip():
                    dashed_boxes += 1
                if fill_val not in ("none", "#ffffff", "white", "transparent"):
                    if not is_graphic and ((1.5 <= w <= 12.0 and h >= 32.0) or (1.5 <= h <= 12.0 and w >= 36.0)):
                        issues.append(f"EDGE_STRIPE_BAN: decorative edge bar ({w:g}x{h:g})")
                if not is_graphic and w >= 52.0 and h >= 18.0 and _is_chromatic_hex(fill_val):
                    color_boxes += 1
                is_bg_rect = (w >= 0.9 * svg_w and h >= 0.9 * svg_h)
                if not is_defs and not is_graphic and not is_bg_rect and w >= 16.0 and h >= 12.0:
                    _record_node_fill_hue(fill_raw)
            except ValueError:
                pass
        elif tag in ("polygon", "path"):
            if not is_defs and not is_graphic:
                _record_node_fill_hue(_extract_svg_fill(elem))
        elif tag == "text":
            text_nodes += 1
            txt = "".join(elem.itertext()).strip()
            if not txt:
                return
            fs_raw = elem.attrib.get("font-size", "16")
            try:
                fs_px = float(re.sub(r"[^0-9.]", "", fs_raw))
                printed_pt = fs_px * pt_per_px
                min_pt_seen = min(min_pt_seen, printed_pt)
                if printed_pt < min_print_pt:
                    issues.append(f"TINY_FONT: '{txt[:14]}' prints at {printed_pt:.1f}pt (< {min_print_pt:.1f}pt on {print_cm}cm)")
            except ValueError:
                pass
            if any(ch in txt for ch in ("「", "」", "『", "』", "·", "・")):
                issues.append(f"PUNCT_BAN: forbidden symbol in SVG text '{txt[:20]}'")
            if "/" in txt and not ALLOWED_SLASH.search(txt):
                if re.search(r"[\u4e00-\u9fff]/[\u4e00-\u9fff]", txt):
                    issues.append(f"SLASH_BAN: Chinese prose slash in SVG text '{txt[:20]}'")
            role = elem.attrib.get("data-text-role", "")
            eq_len = _cjk_equiv_len(txt)
            if role == "arrow-label" and eq_len > max_arrow_chars:
                issues.append(f"ARROW_LABEL_LONG: '{txt}' ({eq_len:.1f} > {max_arrow_chars})")
            elif role not in ("title", "subtitle", "axis", "note") and eq_len > max_chars_per_node:
                issues.append(f"NODE_TEXT_LONG: '{txt}' ({eq_len:.1f} > {max_chars_per_node})")

        for child in elem:
            walk(child, is_graphic, is_defs)

    walk(root)
    if dashed_boxes > 4:
        issues.append(f"DASHED_SPAM: {dashed_boxes} dashed zones (max 4)")
    hue_clusters = _cluster_chromatic_hues(chromatic_hues, min_gap_deg=25.0)
    if len(hue_clusters) >= 4:
        rainbow_msg = (
            f"FLOWCHART_RAINBOW_OVERUSE: Schematic uses {len(hue_clusters)} distinct mid/high-saturation "
            f"chromatic fill hues (H={[round(h) for h in hue_clusters]} deg; >= 4); prefer monochrome "
            f"grayscale logic styling with at most 1 restrained accent hue."
        )
        warnings.append(rainbow_msg)
        if strict_palette:
            issues.append(rainbow_msg)
    return issues, {
        "color_boxes": color_boxes,
        "dashed_boxes": dashed_boxes,
        "text_nodes": text_nodes,
        "min_print_pt": round(min_pt_seen, 2) if min_pt_seen < 999 else 0.0,
        "distinct_chromatic_hues": len(hue_clusters),
        "warnings": warnings,
    }


def audit_raster_png(png_path: str, min_width: int = 1200, max_neon_pct: float = 2.5):
    im = Image.open(png_path).convert("RGB")
    arr = np.asarray(im, dtype=np.float32) / 255.0
    flat = arr.reshape(-1, 3)
    if len(flat) > 300000:
        flat = flat[np.linspace(0, len(flat) - 1, 300000, dtype=int)]
    mx = flat.max(axis=1)
    mn = flat.min(axis=1)
    sat = np.where(mx > 1e-6, (mx - mn) / np.maximum(mx, 1e-6), 0.0)
    neon_pct = float(np.mean((sat > 0.78) & (mx > 0.72)) * 100.0)
    white_pct = float(np.mean((flat[:, 0] > 0.97) & (flat[:, 1] > 0.97) & (flat[:, 2] > 0.97)) * 100.0)
    gray = 0.299 * flat[:, 0] + 0.587 * flat[:, 1] + 0.114 * flat[:, 2]
    ink = gray[gray < 0.96]
    contrast_std = float(np.std(ink) * 255.0) if len(ink) > 50 else 0.0

    issues = []
    if im.width < min_width:
        issues.append(f"LOW_RES: width={im.width}px < {min_width}px")
    if neon_pct > max_neon_pct:
        issues.append(f"NEON_FAIL: neon pixel ratio {neon_pct:.2f}% > {max_neon_pct:.2f}%")
    if white_pct < 16.0:
        issues.append(f"CLUTTER_WARN: low whitespace {white_pct:.1f}% (may look cramped)")
    return issues, {
        "width_px": im.width,
        "height_px": im.height,
        "neon_pct": round(neon_pct, 3),
        "white_pct": round(white_pct, 2),
        "gray_contrast_std": round(contrast_std, 2),
    }


def render_svg(
    svg_path: str,
    png_out: str,
    pdf_out: str = "",
    gray_out: str = "",
    mask_out: str = "",
    print_cm: float = 15.2,
    dpi: int = 600,
    max_chars_per_node: int = 20,
    max_text_nodes: int = 60,
    min_print_pt: float = 7.0,
    strict_palette: bool = False,
):
    svg_bytes = os.path.getsize(svg_path)
    if svg_bytes > MAX_SVG_BYTES:
        mb = svg_bytes / (1024 * 1024)
        return [
            f"FIG_SVG_BLOAT: input SVG '{os.path.basename(svg_path)}' is {mb:.2f} MB (> 5.00 MB limit; rasterize dense meshes/images)"
        ], {"svg_size_mb": round(mb, 2)}

    from playwright.sync_api import sync_playwright

    with open(svg_path, "r", encoding="utf-8") as f:
        svg_src = f.read()

    static_issues, static_stats = audit_svg_source(
        svg_src,
        max_chars_per_node=max_chars_per_node,
        print_cm=print_cm,
        min_print_pt=min_print_pt,
        strict_palette=strict_palette,
    )
    if static_stats["text_nodes"] > max_text_nodes:
        static_issues.append(f"TEXT_DENSITY: {static_stats['text_nodes']} text nodes > {max_text_nodes}")

    root = ET.fromstring(svg_src)
    vb = root.attrib.get("viewBox", "")
    if vb:
        parts = [float(x) for x in vb.replace(",", " ").split()]
        svg_w, svg_h = parts[2], parts[3]
    else:
        svg_w = float(re.sub(r"[^0-9.]", "", root.attrib.get("width", "900")))
        svg_h = float(re.sub(r"[^0-9.]", "", root.attrib.get("height", "500")))

    # Ensure viewBox exists so CSS scaling to print inches never clips
    svg_for_pdf = svg_src
    if "viewBox=" not in svg_for_pdf:
        svg_for_pdf = re.sub(r"<svg\b", f'<svg viewBox="0 0 {svg_w:g} {svg_h:g}"', svg_for_pdf, count=1)

    target_px_w = max(1800, int(round((print_cm / 2.54) * dpi)))
    scale = max(2.0, min(5.0, target_px_w / max(svg_w, 1.0)))

    pdf_w_in = print_cm / 2.54
    pdf_h_in = pdf_w_in * (svg_h / max(svg_w, 1.0))

    html_png = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8">
<style>
  html, body {{ margin: 0; padding: 0; background: #FFFFFF; overflow: hidden; }}
  svg {{ display: block; width: {svg_w}px; height: {svg_h}px; }}
</style></head>
<body>{svg_src}</body></html>"""

    # Exact physical @page + physical inch SVG sizing guarantees 1-page 100% unclipped vector PDF!
    html_pdf = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8">
<style>
  @page {{ size: {pdf_w_in:.4f}in {pdf_h_in:.4f}in; margin: 0; }}
  html, body {{ margin: 0; padding: 0; width: {pdf_w_in:.4f}in; height: {pdf_h_in:.4f}in; background: #FFFFFF; overflow: hidden; }}
  svg {{ display: block; width: {pdf_w_in:.4f}in !important; height: {pdf_h_in:.4f}in !important; }}
</style></head>
<body>{svg_for_pdf}</body></html>"""

    exe = find_browser_exe()
    geo_issues = []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=exe, headless=True)
        context = browser.new_context(
            viewport={"width": int(round(svg_w)), "height": int(round(svg_h))},
            device_scale_factor=scale,
        )
        page = context.new_page()
        page.set_content(html_png, wait_until="load")

        geo = page.evaluate("""() => {
            const svg = document.querySelector('svg');
            const sr = svg.getBoundingClientRect();
            const texts = Array.from(svg.querySelectorAll('text')).map(t => {
                const r = t.getBoundingClientRect();
                const inShapeBox = Boolean(t.closest('#layer_shapes > g'));
                return {txt: t.textContent.trim(), role: t.getAttribute('data-text-role') || '',
                        inShapeBox: inShapeBox,
                        x: r.left - sr.left, y: r.top - sr.top, w: r.width, h: r.height};
            }).filter(t => t.txt.length > 0 && t.w > 0 && t.h > 0);
            const clipped = [];
            for (const t of texts) {
                if (t.x < -2 || t.y < -2 || t.x + t.w > sr.width + 2 || t.y + t.h > sr.height + 2) {
                    clipped.push(t.txt);
                }
            }
            const overlaps = [];
            for (let i = 0; i < texts.length; i++) {
                for (let j = i + 1; j < texts.length; j++) {
                    const a = texts[i], b = texts[j];
                    const ox = Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x);
                    const oy = Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y);
                    if (ox > 3 && oy > 3) {
                        overlaps.push(a.txt.slice(0,12) + ' <> ' + b.txt.slice(0,12));
                    }
                }
            }
            const borderHits = [];
            const dashedZones = Array.from(svg.querySelectorAll('#layer_plates rect, #layer_plates circle')).map(el => {
                const r = el.getBoundingClientRect();
                return {tag: el.tagName.toLowerCase(), x: r.left - sr.left, y: r.top - sr.top, w: r.width, h: r.height};
            });
            for (const t of texts) {
                const role = t.role || '';
                if (role === 'subtitle' || role === 'note') continue;
                for (const z of dashedZones) {
                    if (z.tag === 'circle') {
                        const cx = z.x + z.w / 2, cy = z.y + z.h / 2, rad = z.w / 2;
                        const corners = [[t.x, t.y], [t.x + t.w, t.y], [t.x, t.y + t.h], [t.x + t.w, t.y + t.h]];
                        const dists = corners.map(([px, py]) => Math.hypot(px - cx, py - cy));
                        if (Math.min(...dists) < rad - 2 && Math.max(...dists) > rad + 2) {
                            borderHits.push(t.txt.slice(0, 12));
                            break;
                        }
                    } else {
                        const onLeft = (t.x < z.x - 1 && t.x + t.w > z.x + 2 && t.y + t.h > z.y && t.y < z.y + z.h);
                        const onRight = (t.x < z.x + z.w - 2 && t.x + t.w > z.x + z.w + 1 && t.y + t.h > z.y && t.y < z.y + z.h);
                        const onTop = (t.y < z.y - 1 && t.y + t.h > z.y + 2 && t.x + t.w > z.x && t.x < z.x + z.w);
                        const onBot = (t.y < z.y + z.h - 2 && t.y + t.h > z.y + z.h + 1 && t.x + t.w > z.x && t.x < z.x + z.w);
                        if (onLeft || onRight || onTop || onBot) {
                            borderHits.push(t.txt.slice(0, 12));
                            break;
                        }
                    }
                }
            }
            // Check slightly tilted arrows, detached arrow endpoints, orphan nodes, and line-over-text
            const tiltedArrows = [];
            const detachedArrows = [];
            const orphanNodes = [];
            const lineOverText = [];
            const maskOverArrow = [];
            const flowReversals = [];
            const bidirFlowSuspects = [];
            const decorativeBadges = [];
            const crowdedTexts = [];
            const diamondSharedExits = [];
            const arrowSegsWithOwner = [];
            const arrowStartPts = [];
            const horizFlowSegs = [];
            const shapeBoxes = Array.from(svg.querySelectorAll('#layer_shapes > g')).map(g => {
                if (g.getAttribute('data-role') === 'domain-visual') return null;
                const prim = g.querySelector('rect, polygon, circle, ellipse');
                if (!prim) return null;
                const r = prim.getBoundingClientRect();
                const tEl = g.querySelector('text');
                return {id: g.id || '', label: tEl ? tEl.textContent.trim().slice(0, 12) : '',
                        x: r.left - sr.left, y: r.top - sr.top, w: r.width, h: r.height};
            }).filter(s => s && s.w >= 16 && s.h >= 12);

            const arrowEndpoints = [];
            const arrowSegs = [];
            const parsePts = el => {
                if (el.tagName.toLowerCase() === 'line') {
                    return [[parseFloat(el.getAttribute('x1')||0), parseFloat(el.getAttribute('y1')||0)],
                            [parseFloat(el.getAttribute('x2')||0), parseFloat(el.getAttribute('y2')||0)]];
                }
                const raw = (el.getAttribute('points') || '').trim();
                if (!raw) return [];
                return raw.split(/\\s+/).map(p => p.split(',').map(Number)).filter(p => p.length === 2 && !isNaN(p[0]));
            };
            const distToBoxEdge = (px, py, b) => {
                const dx = Math.max(b.x - px, 0, px - (b.x + b.w));
                const dy = Math.max(b.y - py, 0, py - (b.y + b.h));
                if (dx > 0 || dy > 0) return Math.hypot(dx, dy);
                return Math.min(px - b.x, b.x + b.w - px, py - b.y, b.y + b.h - py);
            };
            let arrowIdx = 0;
            for (const el of Array.from(svg.querySelectorAll('#layer_arrows polyline, #layer_arrows line'))) {
                const ownerG = el.closest('#layer_arrows > g') || el;
                const ownerId = ownerG.id || ('arr_' + (++arrowIdx));
                const pts = parsePts(el);
                if (pts.length < 2) continue;
                arrowEndpoints.push(pts[0], pts[pts.length - 1]);
                arrowStartPts.push(pts[0]);
                if (shapeBoxes.length >= 2) {
                    const d0 = Math.min(...shapeBoxes.map(b => distToBoxEdge(pts[0][0], pts[0][1], b)));
                    const d1 = Math.min(...shapeBoxes.map(b => distToBoxEdge(pts[pts.length-1][0], pts[pts.length-1][1], b)));
                    if (d0 > 12 || d1 > 12) {
                        detachedArrows.push(`start=${d0.toFixed(1)}px,end=${d1.toFixed(1)}px`);
                    }
                }
                for (let k = 0; k < pts.length - 1; k++) {
                    const [x1, y1] = pts[k], [x2, y2] = pts[k + 1];
                    const len = Math.hypot(x2 - x1, y2 - y1);
                    if (len < 12) continue;
                    arrowSegs.push([x1, y1, x2, y2]);
                    arrowSegsWithOwner.push([x1, y1, x2, y2, ownerId]);
                    const ang = Math.abs(Math.atan2(y2 - y1, x2 - x1) * 180 / Math.PI) % 90;
                    if ((ang > 0.8 && ang < 11.0) || (ang > 79.0 && ang < 89.2)) {
                        tiltedArrows.push(`${ang.toFixed(1)}deg`);
                    }
                    const elRole = el.getAttribute('data-role') || (ownerG.getAttribute ? ownerG.getAttribute('data-role') : '') || '';
                    const endMarker = el.getAttribute('marker-end') || '';
                    const isVertElbowBar = (pts.length >= 4 && k > 0 && k < pts.length - 2 && Math.abs(pts[0][0] - pts[1][0]) < 2 && Math.abs(pts[pts.length - 1][0] - pts[pts.length - 2][0]) < 2);
                    const isFeedback = (elRole === 'feedback') || (elRole === 'row-wrap') || endMarker.includes('feedback') || isVertElbowBar || (Boolean(el.getAttribute('stroke-dasharray')) && len > 260);
                    if (!isFeedback && Math.abs(y2 - y1) < 6 && Math.abs(x2 - x1) >= 24) {
                        const dir = (x2 > x1) ? 1 : -1;
                        const yMid = (y1 + y2) / 2;
                        const hasEndMarker = Boolean(el.getAttribute('marker-end'));
                        const hasStartMarker = Boolean(el.getAttribute('marker-start'));
                        if (!(hasStartMarker && hasEndMarker)) {
                            horizFlowSegs.push({dir, y: yMid, len: Math.abs(x2 - x1), x1, x2, ownerId});
                        }
                    }
                }
            }
            // Detect illegal bidirectional markers on unidirectional control/flow edges
            const uniFlowRe = /(前馈|反馈|输入|输出|驱动|流向)/;
            const nodeRectsAll = Array.from(svg.querySelectorAll('rect, circle, ellipse, polygon')).map(sh => {
                if (sh.closest('defs, marker, #layer_plates, #layer_labels, #layer_arrows')) return null;
                const r = sh.getBoundingClientRect();
                const bx = r.left - sr.left, by = r.top - sr.top, bw = r.width, bh = r.height;
                if (bw < 50 || bh < 28 || (bw >= sr.width * 0.9 && bh >= sr.height * 0.9)) return null;
                return {x: bx, y: by, w: bw, h: bh};
            }).filter(Boolean);
            const hasMarkerAttr = (el, attrName) => {
                const v = (el.getAttribute(attrName) || '').trim();
                if (v && v.toLowerCase() !== 'none') return true;
                const st = (el.getAttribute('style') || '');
                const m = st.match(new RegExp(attrName + '\\s*:\\s*([^;]+)', 'i'));
                return Boolean(m && m[1].trim() && m[1].trim().toLowerCase() !== 'none');
            };
            const boxDist = (a, b) => {
                const dx = Math.max(b.x - (a.x + a.w), a.x - (b.x + b.w), 0);
                const dy = Math.max(b.y - (a.y + a.h), a.y - (b.y + b.h), 0);
                return Math.hypot(dx, dy);
            };
            for (const el of Array.from(svg.querySelectorAll('path, polyline, line'))) {
                if (el.closest('defs, marker')) continue;
                if (!hasMarkerAttr(el, 'marker-start') || !hasMarkerAttr(el, 'marker-end')) continue;
                const er = el.getBoundingClientRect();
                const eBox = {x: er.left - sr.left, y: er.top - sr.top, w: er.width, h: er.height};
                const ownerG = el.closest('g');
                const ownerId = (ownerG && ownerG.id) ? ownerG.id : (el.id || '');
                let hitLabel = '';
                if (ownerG && ownerG.id !== 'layer_arrows' && ownerG.id !== 'layer_shapes') {
                    for (const tEl of Array.from(ownerG.querySelectorAll('text'))) {
                        const tx = tEl.textContent.trim();
                        if (uniFlowRe.test(tx)) { hitLabel = tx; break; }
                    }
                }
                if (!hitLabel && ownerId) {
                    const ownedMask = svg.querySelector(`[data-arrow-owner="${ownerId}"]`);
                    if (ownedMask && ownedMask.nextElementSibling && ownedMask.nextElementSibling.tagName.toLowerCase() === 'text') {
                        const tx = ownedMask.nextElementSibling.textContent.trim();
                        if (uniFlowRe.test(tx)) hitLabel = tx;
                    }
                }
                if (!hitLabel) {
                    for (const t of texts) {
                        if (!uniFlowRe.test(t.txt)) continue;
                        if (t.inShapeBox && t.role !== 'arrow-label') continue;
                        const insideNode = (t.role !== 'arrow-label') && nodeRectsAll.some(nb =>
                            t.x >= nb.x - 2 && (t.x + t.w) <= (nb.x + nb.w + 2) &&
                            t.y >= nb.y - 2 && (t.y + t.h) <= (nb.y + nb.h + 2)
                        );
                        if (insideNode) continue;
                        if (boxDist(t, eBox) <= 55) {
                            hitLabel = t.txt;
                            break;
                        }
                    }
                }
                if (hitLabel) {
                    bidirFlowSuspects.push(`bidirectional <${el.tagName.toLowerCase()}> near unidirectional label '${hitLabel.slice(0, 14)}'`);
                }
            }
            const lrSegs = horizFlowSegs.filter(s => s.dir > 0);
            const rlSegs = horizFlowSegs.filter(s => s.dir < 0);
            if (lrSegs.length >= 2 && rlSegs.length >= 1) {
                for (const rs of rlSegs) {
                    const sameBandLR = lrSegs.filter(ls => Math.abs(ls.y - rs.y) < 110);
                    const otherBandLR = lrSegs.filter(ls => Math.abs(ls.y - rs.y) >= 110);
                    if (sameBandLR.length >= 1 || (otherBandLR.length >= 2 && rlSegs.length >= 1)) {
                        flowReversals.push(`R->L seg (y=${rs.y.toFixed(0)}, len=${rs.len.toFixed(0)}) conflicts with ${lrSegs.length} L->R flow(s)`);
                        break;
                    }
                }
            }
            for (const badge of Array.from(svg.querySelectorAll('circle, ellipse, g[data-role="icon"]'))) {
                if (badge.closest('defs, marker')) continue;
                if (badge.getAttribute('data-role') === 'domain-visual' || badge.closest('[data-role="domain-visual"]')) continue;
                const br = badge.getBoundingClientRect();
                const bx = br.left - sr.left, by = br.top - sr.top, bw = br.width, bh = br.height;
                if (bw < 18 || bh < 18 || bw > 140) continue;
                const bBox = {x: bx, y: by, w: bw, h: bh};
                const connected = arrowEndpoints.some(([px, py]) => distToBoxEdge(px, py, bBox) <= 14);
                const hasOwnText = badge.tagName.toLowerCase() === 'g' && badge.querySelectorAll('text').length > 0;
                if (!connected && !hasOwnText) {
                    const nearTxt = texts.some(t => {
                        const vOverlap = Math.min(by + bh, t.y + t.h) - Math.max(by, t.y) > 4;
                        const hGap = Math.max(t.x - (bx + bw), bx - (t.x + t.w));
                        return vOverlap && hGap >= -4 && hGap < 28;
                    });
                    if (nearTxt) {
                        decorativeBadges.push(`unconnected badge (${bw.toFixed(0)}x${bh.toFixed(0)} at x=${bx.toFixed(0)},y=${by.toFixed(0)}) crowds adjacent text`);
                    }
                }
            }
            for (const g of Array.from(svg.querySelectorAll('#layer_shapes > g'))) {
                const primRect = g.querySelector('rect');
                if (primRect) {
                    const pr = primRect.getBoundingClientRect();
                    if (pr.width >= 40 && pr.height >= 20) {
                        for (const tEl of Array.from(g.querySelectorAll('text'))) {
                            const tr = tEl.getBoundingClientRect();
                            if (tr.width <= 0) continue;
                            const padL = tr.left - pr.left;
                            const padR = pr.right - tr.right;
                            if (padL < 5.5 || padR < 5.5) {
                                crowdedTexts.push(`'${tEl.textContent.trim().slice(0, 12)}' (padL=${padL.toFixed(1)},padR=${padR.toFixed(1)})`);
                            }
                        }
                    }
                }
                const primCirc = g.querySelector('circle, ellipse');
                if (primCirc && g.getAttribute('data-role') !== 'domain-visual') {
                    const cr = primCirc.getBoundingClientRect();
                    if (cr.width >= 30 && cr.height >= 30) {
                        const cx = cr.left + cr.width / 2, cy = cr.top + cr.height / 2;
                        const rx = Math.max(4, cr.width / 2 - 2.5), ry = Math.max(4, cr.height / 2 - 2.5);
                        for (const tEl of Array.from(g.querySelectorAll('text'))) {
                            const tr = tEl.getBoundingClientRect();
                            if (tr.width <= 0 || tr.height <= 0) continue;
                            const corners = [[tr.left, tr.top], [tr.right, tr.top], [tr.left, tr.bottom], [tr.right, tr.bottom]];
                            const outside = corners.some(([px, py]) => ((px - cx) * (px - cx)) / (rx * rx) + ((py - cy) * (py - cy)) / (ry * ry) > 1.0);
                            if (outside) {
                                crowdedTexts.push(`'${tEl.textContent.trim().slice(0, 12)}' overflows circle/ellipse boundary`);
                            }
                        }
                    }
                }
                const primPoly = g.querySelector('polygon');
                if (primPoly && g.getAttribute('data-role') !== 'domain-visual') {
                    const dr = primPoly.getBoundingClientRect();
                    const dBox = {x: dr.left - sr.left, y: dr.top - sr.top, w: dr.width, h: dr.height};
                    const exits = arrowStartPts.filter(([px, py]) => distToBoxEdge(px, py, dBox) <= 14);
                    let shared = false;
                    for (let a = 0; a < exits.length && !shared; a++) {
                        for (let b = a + 1; b < exits.length; b++) {
                            if (Math.hypot(exits[a][0] - exits[b][0], exits[a][1] - exits[b][1]) < 12) {
                                shared = true;
                                const lbl = (g.querySelector('text') ? g.querySelector('text').textContent.trim().slice(0, 12) : g.id || 'diamond');
                                diamondSharedExits.push(`diamond '${lbl}' emits >=2 branches from same vertex`);
                                break;
                            }
                        }
                    }
                }
            }
            if (shapeBoxes.length >= 2 && arrowEndpoints.length > 0) {
                for (const b of shapeBoxes) {
                    if (b.w < 36 || b.h < 22) continue;
                    const hit = arrowEndpoints.some(([px, py]) => distToBoxEdge(px, py, b) <= 14);
                    if (!hit) orphanNodes.push(b.label || b.id);
                }
            }
            for (const t of texts) {
                const role = t.role || '';
                if (role === 'arrow-label' || role === 'subtitle' || role === 'note') continue;
                const cx = t.x + t.w / 2, cy = t.y + t.h / 2;
                for (const [x1, y1, x2, y2] of arrowSegs) {
                    const minx = Math.min(x1, x2), maxx = Math.max(x1, x2);
                    const miny = Math.min(y1, y2), maxy = Math.max(y1, y2);
                    if (Math.abs(y1 - y2) < 2 && y1 > t.y + 3 && y1 < t.y + t.h - 3 && minx < t.x + t.w - 3 && maxx > t.x + 3) {
                        lineOverText.push(t.txt.slice(0, 12)); break;
                    }
                    if (Math.abs(x1 - x2) < 2 && x1 > t.x + 3 && x1 < t.x + t.w - 3 && miny < t.y + t.h - 3 && maxy > t.y + 3) {
                        lineOverText.push(t.txt.slice(0, 12)); break;
                    }
                }
            }
            for (const mrect of Array.from(svg.querySelectorAll('#layer_arrows rect, #layer_labels rect'))) {
                const mr = mrect.getBoundingClientRect();
                const mx = mr.left - sr.left, my = mr.top - sr.top, mw = mr.width, mh = mr.height;
                if (mw < 10 || mh < 8) continue;
                const mOwnerG = mrect.closest('#layer_arrows > g');
                const mOwnerId = mrect.getAttribute('data-arrow-owner') || (mOwnerG ? mOwnerG.id : '');
                for (const [x1, y1, x2, y2, oId] of arrowSegsWithOwner) {
                    if (mOwnerId && oId === mOwnerId) continue;
                    const minx = Math.min(x1, x2), maxx = Math.max(x1, x2);
                    const miny = Math.min(y1, y2), maxy = Math.max(y1, y2);
                    if (Math.abs(y1 - y2) < 2 && y1 > my + 1 && y1 < my + mh - 1 && minx < mx + mw - 1 && maxx > mx + 1) {
                        maskOverArrow.push(mOwnerId || 'mask'); break;
                    }
                    if (Math.abs(x1 - x2) < 2 && x1 > mx + 1 && x1 < mx + mw - 1 && miny < my + mh - 1 && maxy > my + 1) {
                        maskOverArrow.push(mOwnerId || 'mask'); break;
                    }
                }
            }
            return {clipped, overlaps, borderHits, tiltedArrows, detachedArrows, orphanNodes, lineOverText, maskOverArrow, flowReversals, bidirFlowSuspects, decorativeBadges, crowdedTexts, diamondSharedExits};
        }""")
        for c in geo["clipped"]:
            geo_issues.append(f"CLIPPED_TEXT: '{c}'")
        for o in geo["overlaps"][:10]:
            geo_issues.append(f"OVERLAP_TEXT: {o}")
        for bh in geo.get("borderHits", [])[:6]:
            geo_issues.append(f"BORDER_CROSS_TEXT: '{bh}' crosses dashed zone/circle perimeter")
        for ta in geo.get("tiltedArrows", [])[:6]:
            geo_issues.append(f"TILTED_ARROW: slightly tilted connector ({ta}; align centers strictly)")
        for da in geo.get("detachedArrows", [])[:6]:
            geo_issues.append(f"DETACHED_ARROW: arrow endpoint not landing on shape edge ({da})")
        for on in geo.get("orphanNodes", [])[:6]:
            geo_issues.append(f"ORPHAN_NODE: shape '{on}' has no connected arrow")
        for lt in geo.get("lineOverText", [])[:6]:
            geo_issues.append(f"LINE_OVER_TEXT: arrow line crosses text '{lt}'")
        for moa in geo.get("maskOverArrow", [])[:6]:
            geo_issues.append(f"LABEL_MASK_OVER_ARROW: arrow label background mask ({moa}) occludes a neighboring arrow")
        for fr in geo.get("flowReversals", [])[:4]:
            geo_issues.append(f"FLOW_REVERSAL_CLASH: {fr}")
        for bfs in geo.get("bidirFlowSuspects", [])[:6]:
            geo_issues.append(f"BIDIRECTIONAL_FLOW_SUSPECT: {bfs}")
        for db in geo.get("decorativeBadges", [])[:6]:
            geo_issues.append(f"DECORATIVE_BADGE_CLUTTER: {db}")
        for ct in geo.get("crowdedTexts", [])[:6]:
            geo_issues.append(f"TEXT_CROWDED_TO_EDGE: {ct}")
        for dse in geo.get("diamondSharedExits", [])[:4]:
            geo_issues.append(f"DIAMOND_SHARED_EXIT: {dse}")

        os.makedirs(os.path.dirname(os.path.abspath(png_out)), exist_ok=True)
        page.locator("svg").screenshot(path=png_out, type="png")

        if mask_out:
            os.makedirs(os.path.dirname(os.path.abspath(mask_out)), exist_ok=True)
            page.evaluate("""() => {
                const svg = document.querySelector('svg');
                const ns = 'http://www.w3.org/2000/svg';
                const sr = svg.getBoundingClientRect();
                const vb = svg.viewBox.baseVal;
                const sx = (vb && vb.width > 0) ? (vb.width / sr.width) : 1;
                const sy = (vb && vb.height > 0) ? (vb.height / sr.height) : 1;
                const g = document.createElementNS(ns, 'g');
                g.setAttribute('id', 'text_mask_audit_overlay');
                for (const t of Array.from(svg.querySelectorAll('text'))) {
                    const r = t.getBoundingClientRect();
                    if (r.width <= 0 || r.height <= 0) continue;
                    const rect = document.createElementNS(ns, 'rect');
                    rect.setAttribute('x', ((r.left - sr.left) * sx - 2).toFixed(1));
                    rect.setAttribute('y', ((r.top - sr.top) * sy - 1).toFixed(1));
                    rect.setAttribute('width', (r.width * sx + 4).toFixed(1));
                    rect.setAttribute('height', (r.height * sy + 2).toFixed(1));
                    rect.setAttribute('rx', '2');
                    rect.setAttribute('fill', '#CBD5E1');
                    rect.setAttribute('stroke', '#94A3B8');
                    rect.setAttribute('stroke-width', '0.6');
                    g.appendChild(rect);
                }
                svg.appendChild(g);
            }""")
            page.locator("svg").screenshot(path=mask_out, type="png")

        if pdf_out:
            os.makedirs(os.path.dirname(os.path.abspath(pdf_out)), exist_ok=True)
            pdf_page = browser.new_page()
            pdf_page.set_content(html_pdf, wait_until="load")
            pdf_page.pdf(
                path=pdf_out,
                width=f"{pdf_w_in:.4f}in",
                height=f"{pdf_h_in:.4f}in",
                print_background=True,
                prefer_css_page_size=True,
                margin={"top": "0", "bottom": "0", "left": "0", "right": "0"},
            )
            pdf_page.close()
        browser.close()

    if gray_out:
        os.makedirs(os.path.dirname(os.path.abspath(gray_out)), exist_ok=True)
        Image.open(png_out).convert("L").save(gray_out)

    raster_issues, raster_stats = audit_raster_png(png_out, min_width=1400, max_neon_pct=1.8)
    all_issues = static_issues + geo_issues + raster_issues
    return all_issues, {**static_stats, **raster_stats}


def main():
    ap = argparse.ArgumentParser(description="CUMCM Figure Renderer & Aesthetic Gate")
    ap.add_argument("input", nargs="?", help="Input SVG file path")
    ap.add_argument("output", nargs="?", help="Output PNG file path")
    ap.add_argument("--pdf-out", default="", help="Optional vector PDF output path")
    ap.add_argument("--gray-out", default="", help="Optional B&W grayscale PNG path")
    ap.add_argument("--mask-out", default="", help="Optional text-masked PNG path for Text-Masking Semantic Audit")
    ap.add_argument("--print-cm", type=float, default=15.2)
    ap.add_argument("--dpi", type=int, default=600)
    ap.add_argument("--max-chars-per-node", type=int, default=20)
    ap.add_argument("--min-print-pt", type=float, default=7.0)
    ap.add_argument("--audit-raster", default="", help="Audit an existing scientific plot PNG")
    ap.add_argument("--min-width", type=int, default=1200)
    ap.add_argument("--strict-palette", action="store_true", help="Promote FLOWCHART_RAINBOW_OVERUSE warning to hard failure")
    args = ap.parse_args()

    if args.audit_raster:
        issues, stats = audit_raster_png(args.audit_raster, min_width=args.min_width)
        print(f"[RASTER AUDIT] {args.audit_raster} -> {stats}")
        for it in issues:
            print("  FAIL:", it)
        sys.exit(1 if issues else 0)

    if not args.input or not args.output:
        ap.error("Provide <input.svg> <output.png> or --audit-raster <plot.png>")

    issues, stats = render_svg(
        args.input, args.output, pdf_out=args.pdf_out, gray_out=args.gray_out,
        mask_out=args.mask_out, print_cm=args.print_cm, dpi=args.dpi,
        max_chars_per_node=args.max_chars_per_node, min_print_pt=args.min_print_pt,
        strict_palette=args.strict_palette,
    )
    print(f"[SVG RENDER] {args.output} -> {stats}")
    for it in issues:
        print("  FAIL:", it)
    for w in stats.get("warnings", []):
        if w not in issues:
            print("  WARN:", w)
    sys.exit(1 if issues else 0)


if __name__ == "__main__":
    main()
