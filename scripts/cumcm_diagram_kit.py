r"""CUMCM Flat-Matte Vector Schematic & Editable Bundle Kit.

Upgraded from Round 1 blind-reconstruction diagnostics:
  - Default canvas width=880 px with readable print fonts (title=18px -> 8.8pt,
    subtitle=15px -> 7.3pt, arrow=14.5px -> 7.1pt on 15.2 cm A4 width!)
  - True bidirectional arrows (`bidir=True`) for charge/discharge & two-way coupling
  - Non-box structural primitives (`add_bus_bar`, `add_light_strip`, `add_dashed_circle`, `add_geom_wedge`)
  - Automatic orphan-node gate (catches floating boxes with zero arrows) & multi-exit branch warning
  - Unclipped 1-page vector PDF + 600 DPI PNG + B&W gray PNG + WPS `.pptx` / `.drawio` / `.svg` bundle
"""

import math
import os
from html import escape
from typing import Dict, List, Optional, Sequence, Tuple

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_LINE_DASH_STYLE
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

from render_cumcm_figure import render_svg

CUMCM_DIAGRAM_PALETTE = {
    "navy": {"stroke": "#1D446B", "fill": "#EDF4FA", "focal_fill": "#C9DEF2", "plate": "#F7FAFD"},
    "teal": {"stroke": "#246E5F", "fill": "#EAF6F3", "focal_fill": "#C5E7DE", "plate": "#F5FBFA"},
    "coral": {"stroke": "#B94833", "fill": "#FBF0ED", "focal_fill": "#F3D3CA", "plate": "#FDF8F7"},
    "ochre": {"stroke": "#A66D1A", "fill": "#FBF5E8", "focal_fill": "#F3E1BC", "plate": "#FDFBF5"},
    "indigo": {"stroke": "#4B4E91", "fill": "#F1F1FA", "focal_fill": "#D5D6F0", "plate": "#F9F9FD"},
    "slate": {"stroke": "#4A5568", "fill": "#F4F6F8", "focal_fill": "#DCE2E8", "plate": "#F9FAFB"},
}

ARROW_TIERS = {
    "primary": {"color": "#334155", "width": 1.65, "dash": ""},
    "accent": {"color": "#1D446B", "width": 1.75, "dash": ""},
    "normal": {"color": "#64748B", "width": 1.35, "dash": ""},
    "substep": {"color": "#94A3B8", "width": 1.15, "dash": ""},
    "feedback": {"color": "#64748B", "width": 1.30, "dash": "5,4"},
}

FONT_STACK = "'Microsoft YaHei','PingFang SC','SimHei','Arial','Helvetica',sans-serif"


def _hex_rgb(hex_color: str) -> RGBColor:
    c = (hex_color or "#1F2933").strip().lstrip("#")
    if len(c) != 6:
        return RGBColor(0x1F, 0x29, 0x33)
    return RGBColor(int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16))


def _svg_rich_text(text: str) -> str:
    """Convert lightweight math/chemical sub/superscript markup (R^2, K_2O, X_{ij}) to SVG tspan."""
    import re as _re
    s = escape(text)
    s = _re.sub(r"\^\{([^}]+)\}", r'<tspan baseline-shift="super" font-size="72%">\1</tspan>', s)
    s = _re.sub(r"_\{([^}]+)\}", r'<tspan baseline-shift="sub" font-size="72%">\1</tspan>', s)
    s = _re.sub(r"(?<=[A-Za-z0-9)])\^([0-9+\-*]+)", r'<tspan baseline-shift="super" font-size="72%">\1</tspan>', s)
    s = _re.sub(r"(?<=[A-Za-z0-9)])_([A-Za-z0-9]+)", r'<tspan baseline-shift="sub" font-size="72%">\1</tspan>', s)
    return s


class NodeRef:
    """Geometry handle for center-to-center exact arrow routing."""
    def __init__(self, nid: str, x: float, y: float, w: float, h: float, shape: str = "rect"):
        self.id = nid
        self.x, self.y, self.w, self.h = x, y, w, h
        self.shape = shape

    @property
    def cx(self) -> float:
        return self.x + self.w / 2.0

    @property
    def cy(self) -> float:
        return self.y + self.h / 2.0

    def anchor(self, side: str) -> Tuple[float, float]:
        if side == "top":
            return (self.cx, self.y)
        if side == "bottom":
            return (self.cx, self.y + self.h)
        if side == "left":
            return (self.x, self.cy)
        if side == "right":
            return (self.x + self.w, self.cy)
        return (self.cx, self.cy)


class CUMCMDiagram:
    """Flat-matte 4-layer SVG schematic builder with PPTX/Drawio/PDF bundle export."""

    def __init__(self, width: float = 880, height: float = 480, bg: str = "#FFFFFF"):
        self.width = float(width)
        self.height = float(height)
        self.bg = bg
        self._layers = {"plates": [], "shapes": [], "arrows": [], "labels": []}
        self._records = {"plates": [], "nodes": [], "arrows": [], "glyphs": []}
        self._seq = 0

    def _next_id(self, prefix: str) -> str:
        self._seq += 1
        return f"{prefix}_{self._seq}"

    def add_soft_plate(self, x: float, y: float, w: float, h: float, title: str = "",
                       tone: str = "slate", dashed: bool = False, font_size: float = 15.5) -> NodeRef:
        nid = self._next_id("plate")
        pal = CUMCM_DIAGRAM_PALETTE.get(tone, CUMCM_DIAGRAM_PALETTE["slate"])
        dash_attr = ' stroke-dasharray="6,4"' if dashed else ""
        stroke = pal["stroke"] if dashed else "none"
        sw = 1.15 if dashed else 0.0
        parts = [f'<g id="{nid}">']
        parts.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="4" '
            f'fill="{pal["plate"]}" stroke="{stroke}" stroke-width="{sw}"{dash_attr}/>'
        )
        if title:
            parts.append(
                f'<text x="{x + 12:.1f}" y="{y + 22:.1f}" font-family="{FONT_STACK}" '
                f'font-size="{font_size:.1f}" font-weight="bold" fill="{pal["stroke"]}" data-text-role="subtitle">{escape(title)}</text>'
            )
        parts.append("</g>")
        self._layers["plates"].append("\n".join(parts))
        self._records["plates"].append({"id": nid, "x": x, "y": y, "w": w, "h": h, "title": title,
                                        "fill": pal["plate"], "stroke": stroke, "dashed": dashed})
        return NodeRef(nid, x, y, w, h, "plate")

    def add_light_strip(self, x: float, y: float, w: float, h: float, title: str, subtitle: str = "",
                        tone: str = "navy", font_size: float = 17.5) -> NodeRef:
        """Borderless soft-tinted strip primitive (non-box visual differentiation)."""
        nid = self._next_id("strip")
        pal = CUMCM_DIAGRAM_PALETTE.get(tone, CUMCM_DIAGRAM_PALETTE["navy"])
        cx, cy = x + w / 2.0, y + h / 2.0
        parts = [f'<g id="{nid}">']
        parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="4" fill="{pal["fill"]}" stroke="none"/>')
        if subtitle:
            parts.append(f'<text x="{cx:.1f}" y="{cy - 9:.1f}" text-anchor="middle" dominant-baseline="central" font-family="{FONT_STACK}" font-size="{font_size:.1f}" font-weight="bold" fill="{pal["stroke"]}">{escape(title)}</text>')
            parts.append(f'<text x="{cx:.1f}" y="{cy + 13:.1f}" text-anchor="middle" dominant-baseline="central" font-family="{FONT_STACK}" font-size="{max(14.5, font_size - 2.5):.1f}" fill="#334155">{escape(subtitle)}</text>')
        else:
            parts.append(f'<text x="{cx:.1f}" y="{cy:.1f}" text-anchor="middle" dominant-baseline="central" font-family="{FONT_STACK}" font-size="{font_size:.1f}" font-weight="bold" fill="{pal["stroke"]}">{escape(title)}</text>')
        parts.append("</g>")
        self._layers["shapes"].append("\n".join(parts))
        self._records["nodes"].append({
            "id": nid, "shape": "rect", "x": x, "y": y, "w": w, "h": h,
            "title": title, "subtitle": subtitle, "fill": pal["fill"], "stroke": pal["fill"],
            "sw": 0.5, "font_size": font_size, "focal": False,
        })
        return NodeRef(nid, x, y, w, h, "strip")

    def add_bus_bar(self, x: float, y: float, w: float, h: float, title: str,
                    tone: str = "navy", font_size: float = 16.5) -> NodeRef:
        """Continuous heavy academic bus bar (energy/data hub backbone)."""
        nid = self._next_id("bus")
        pal = CUMCM_DIAGRAM_PALETTE.get(tone, CUMCM_DIAGRAM_PALETTE["navy"])
        cx, cy = x + w / 2.0, y + h / 2.0
        svg = (
            f'<g id="{nid}">'
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="3" fill="{pal["focal_fill"]}" stroke="{pal["stroke"]}" stroke-width="2.0"/>'
            f'<text x="{cx:.1f}" y="{cy:.1f}" text-anchor="middle" dominant-baseline="central" font-family="{FONT_STACK}" font-size="{font_size:.1f}" font-weight="bold" fill="#1F2933">{escape(title)}</text>'
            f'</g>'
        )
        self._layers["shapes"].append(svg)
        self._records["nodes"].append({
            "id": nid, "shape": "rect", "x": x, "y": y, "w": w, "h": h,
            "title": title, "subtitle": "", "fill": pal["focal_fill"], "stroke": pal["stroke"],
            "sw": 2.0, "font_size": font_size, "focal": True,
        })
        return NodeRef(nid, x, y, w, h, "bus")

    def add_box(self, x: float, y: float, w: float, h: float, title: str, subtitle: str = "",
                tone: str = "navy", focal: bool = False, white_fill: bool = False,
                border: bool = True, text_dx: float = 0.0,
                rx: float = 6.0, font_size: float = 18.0) -> NodeRef:
        nid = self._next_id("box")
        pal = CUMCM_DIAGRAM_PALETTE.get(tone, CUMCM_DIAGRAM_PALETTE["navy"])
        fill = "#FFFFFF" if white_fill else (pal["focal_fill"] if focal else pal["fill"])
        sw = (1.55 if focal else 1.05) if border else 0.0
        stroke = pal["stroke"] if border else "none"
        rx = min(rx, 8.0)
        sub_fs = max(14.5, font_size - 3.0)
        parts = [f'<g id="{nid}">']
        parts.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx:.1f}" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="{sw:.2f}"/>'
        )
        cx, cy = x + w / 2.0 + text_dx, y + h / 2.0
        if subtitle:
            parts.append(
                f'<text x="{cx:.1f}" y="{cy - 10:.1f}" text-anchor="middle" dominant-baseline="central" '
                f'font-family="{FONT_STACK}" font-size="{font_size:.1f}" font-weight="600" fill="#0F172A">{_svg_rich_text(title)}</text>'
            )
            parts.append(
                f'<text x="{cx:.1f}" y="{cy + 13:.1f}" text-anchor="middle" dominant-baseline="central" '
                f'font-family="{FONT_STACK}" font-size="{sub_fs:.1f}" font-weight="400" fill="#475569">{_svg_rich_text(subtitle)}</text>'
            )
        else:
            parts.append(
                f'<text x="{cx:.1f}" y="{cy:.1f}" text-anchor="middle" dominant-baseline="central" '
                f'font-family="{FONT_STACK}" font-size="{font_size:.1f}" font-weight="{"600" if focal else "500"}" fill="#0F172A">{_svg_rich_text(title)}</text>'
            )
        parts.append("</g>")
        self._layers["shapes"].append("\n".join(parts))
        self._records["nodes"].append({
            "id": nid, "shape": "rect", "x": x, "y": y, "w": w, "h": h,
            "title": title, "subtitle": subtitle, "fill": fill, "stroke": pal["stroke"],
            "sw": sw, "font_size": font_size, "focal": focal,
        })
        return NodeRef(nid, x, y, w, h, "rect")

    def add_diamond(self, x: float, y: float, w: float, h: float, title: str,
                    tone: str = "ochre", font_size: float = 16.0) -> NodeRef:
        nid = self._next_id("dia")
        pal = CUMCM_DIAGRAM_PALETTE.get(tone, CUMCM_DIAGRAM_PALETTE["ochre"])
        cx, cy = x + w / 2.0, y + h / 2.0
        pts = f"{cx:.1f},{y:.1f} {x+w:.1f},{cy:.1f} {cx:.1f},{y+h:.1f} {x:.1f},{cy:.1f}"
        svg = (
            f'<g id="{nid}">'
            f'<polygon points="{pts}" fill="{pal["fill"]}" stroke="{pal["stroke"]}" stroke-width="1.45"/>'
            f'<text x="{cx:.1f}" y="{cy:.1f}" text-anchor="middle" dominant-baseline="central" '
            f'font-family="{FONT_STACK}" font-size="{font_size:.1f}" font-weight="bold" fill="#1F2933">{escape(title)}</text>'
            f'</g>'
        )
        self._layers["shapes"].append(svg)
        self._records["nodes"].append({
            "id": nid, "shape": "diamond", "x": x, "y": y, "w": w, "h": h,
            "title": title, "subtitle": "", "fill": pal["fill"], "stroke": pal["stroke"],
            "sw": 1.45, "font_size": font_size, "focal": False,
        })
        return NodeRef(nid, x, y, w, h, "diamond")

    def add_circle_node(self, cx: float, cy: float, r: float, title: str, subtitle: str = "",
                        tone: str = "teal", focal: bool = True, font_size: float = 17.0) -> NodeRef:
        nid = self._next_id("cir")
        pal = CUMCM_DIAGRAM_PALETTE.get(tone, CUMCM_DIAGRAM_PALETTE["teal"])
        fill = pal["focal_fill"] if focal else pal["fill"]
        sub_fs = max(14.5, font_size - 2.5)
        parts = [f'<g id="{nid}">']
        parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{fill}" stroke="{pal["stroke"]}" stroke-width="1.7"/>')
        if subtitle:
            parts.append(f'<text x="{cx:.1f}" y="{cy - 9:.1f}" text-anchor="middle" dominant-baseline="central" font-family="{FONT_STACK}" font-size="{font_size:.1f}" font-weight="bold" fill="#1F2933">{escape(title)}</text>')
            parts.append(f'<text x="{cx:.1f}" y="{cy + 13:.1f}" text-anchor="middle" dominant-baseline="central" font-family="{FONT_STACK}" font-size="{sub_fs:.1f}" fill="#334155">{escape(subtitle)}</text>')
        else:
            parts.append(f'<text x="{cx:.1f}" y="{cy:.1f}" text-anchor="middle" dominant-baseline="central" font-family="{FONT_STACK}" font-size="{font_size:.1f}" font-weight="bold" fill="#1F2933">{escape(title)}</text>')
        parts.append("</g>")
        self._layers["shapes"].append("\n".join(parts))
        self._records["nodes"].append({
            "id": nid, "shape": "ellipse", "x": cx - r, "y": cy - r, "w": 2 * r, "h": 2 * r,
            "title": title, "subtitle": subtitle, "fill": fill, "stroke": pal["stroke"],
            "sw": 1.7, "font_size": font_size, "focal": focal,
        })
        return NodeRef(nid, cx - r, cy - r, 2 * r, 2 * r, "circle")

    def add_dashed_circle(self, cx: float, cy: float, r: float, label: str = "", tone: str = "slate") -> None:
        """Lightweight 2D geometric coverage/boundary circle primitive."""
        pal = CUMCM_DIAGRAM_PALETTE.get(tone, CUMCM_DIAGRAM_PALETTE["slate"])
        parts = [
            f'<g data-role="graphic">',
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{pal["plate"]}" fill-opacity="0.45" '
            f'stroke="{pal["stroke"]}" stroke-width="1.35" stroke-dasharray="6,4"/>',
        ]
        if label:
            parts.append(
                f'<text x="{cx:.1f}" y="{cy - r + 18:.1f}" text-anchor="middle" font-family="{FONT_STACK}" '
                f'font-size="14.5" fill="{pal["stroke"]}" data-text-role="note">{escape(label)}</text>'
            )
        parts.append("</g>")
        self._layers["plates"].append("\n".join(parts))

    def add_geom_wedge(self, cx: float, cy: float, r: float, deg_start: float, deg_end: float,
                       tone: str = "ochre", label: str = "") -> None:
        """Lightweight 2D angular wedge/sector primitive for B/A geometric schematics."""
        pal = CUMCM_DIAGRAM_PALETTE.get(tone, CUMCM_DIAGRAM_PALETTE["ochre"])
        a1, a2 = math.radians(deg_start), math.radians(deg_end)
        x1, y1 = cx + r * math.cos(a1), cy - r * math.sin(a1)
        x2, y2 = cx + r * math.cos(a2), cy - r * math.sin(a2)
        large = 1 if abs(deg_end - deg_start) > 180 else 0
        d = f"M {cx:.1f},{cy:.1f} L {x1:.1f},{y1:.1f} A {r:.1f},{r:.1f} 0 {large},0 {x2:.1f},{y2:.1f} Z"
        parts = [
            f'<g data-role="graphic">',
            f'<path d="{d}" fill="{pal["fill"]}" fill-opacity="0.6" stroke="{pal["stroke"]}" stroke-width="1.3"/>',
        ]
        if label:
            am = math.radians((deg_start + deg_end) / 2.0)
            lx, ly = cx + r * 0.68 * math.cos(am), cy - r * 0.68 * math.sin(am)
            parts.append(
                f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="middle" font-family="{FONT_STACK}" '
                f'font-size="14.5" fill="{pal["stroke"]}" data-text-role="note">{escape(label)}</text>'
            )
        parts.append("</g>")
        self._layers["plates"].append("\n".join(parts))

    def add_sourced_icon(self, icon_id: str, x: float, y: float, size: float = 36.0,
                         tone: str = "navy", color: str = "", stroke_width: Optional[float] = 1.75,
                         flip_x: bool = False, badge_bg: bool = False) -> None:
        """Embed a license-clean open-source SVG icon fetched via cumcm_icon_kit (never crude hand-coded polygons)."""
        from cumcm_icon_kit import build_inline_svg_group
        pal = CUMCM_DIAGRAM_PALETTE.get(tone, CUMCM_DIAGRAM_PALETTE["navy"])
        col = color or pal["stroke"]
        if badge_bg:
            pad = 7.0
            self._layers["shapes"].append(
                f'<g data-role="domain-visual"><rect x="{x - pad:.1f}" y="{y - pad:.1f}" '
                f'width="{size + 2*pad:.1f}" height="{size + 2*pad:.1f}" rx="8" fill="{pal["fill"]}" stroke="none"/></g>'
            )
        grp = build_inline_svg_group(icon_id, x, y, size, color=col, stroke_width=stroke_width, flip_x=flip_x)
        self._layers["shapes"].append(grp)
        self._records["glyphs"].append({"x": x, "y": y, "w": size, "h": size, "kind": icon_id, "stroke": col, "fill": pal["fill"]})

    def add_domain_mini_visual(self, x: float, y: float, w: float, h: float,
                               kind: str = "sector_intersect", tone: str = "navy") -> None:
        """Embed a domain-specific minimalist schematic visual (passes Text-Masking Audit; never generic icons)."""
        pal = CUMCM_DIAGRAM_PALETTE.get(tone, CUMCM_DIAGRAM_PALETTE["navy"])
        sc = pal["stroke"]
        fc = pal["fill"]
        cx, cy = x + w / 2.0, y + h / 2.0
        parts = [f'<g data-role="domain-visual" data-kind="{escape(kind)}">']
        if kind == "sector_intersect":
            parts.append(f'<line x1="{x+4:.1f}" y1="{y+h-6:.1f}" x2="{x+w-4:.1f}" y2="{y+6:.1f}" stroke="{sc}" stroke-width="1.3"/>')
            parts.append(f'<line x1="{x+4:.1f}" y1="{y+h-6:.1f}" x2="{x+w-4:.1f}" y2="{y+h-16:.1f}" stroke="{sc}" stroke-width="1.3"/>')
            parts.append(f'<polygon points="{cx-4:.1f},{cy+3:.1f} {cx+10:.1f},{cy-7:.1f} {cx+14:.1f},{cy+5:.1f} {cx+1:.1f},{cy+10:.1f}" fill="{fc}" stroke="#B94833" stroke-width="1.2"/>')
            parts.append(f'<circle cx="{x+4:.1f}" cy="{y+h-6:.1f}" r="3" fill="#B94833"/>')
        elif kind == "coverage_circles":
            r = min(w, h) * 0.30
            parts.append(f'<circle cx="{cx-r*0.55:.1f}" cy="{cy-r*0.25:.1f}" r="{r:.1f}" fill="{fc}" fill-opacity="0.55" stroke="{sc}" stroke-width="1.15" stroke-dasharray="3,2"/>')
            parts.append(f'<circle cx="{cx+r*0.55:.1f}" cy="{cy-r*0.25:.1f}" r="{r:.1f}" fill="{fc}" fill-opacity="0.55" stroke="{sc}" stroke-width="1.15" stroke-dasharray="3,2"/>')
            parts.append(f'<circle cx="{cx:.1f}" cy="{cy+r*0.48:.1f}" r="{r:.1f}" fill="{fc}" fill-opacity="0.55" stroke="{sc}" stroke-width="1.15" stroke-dasharray="3,2"/>')
            parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="3.2" fill="#B94833"/>')
        elif kind == "search_path":
            parts.append(f'<rect x="{x+3:.1f}" y="{y+3:.1f}" width="{w-6:.1f}" height="{h-6:.1f}" rx="2" fill="{fc}" stroke="{sc}" stroke-width="0.9"/>')
            parts.append(f'<polyline points="{x+10:.1f},{y+h-10:.1f} {cx-6:.1f},{y+11:.1f} {cx+8:.1f},{y+h-12:.1f} {x+w-10:.1f},{y+11:.1f}" fill="none" stroke="{sc}" stroke-width="1.5"/>')
            parts.append(f'<circle cx="{x+w-10:.1f}" cy="{y+11:.1f}" r="3.2" fill="#B94833"/>')
        elif kind == "convex_hull":
            parts.append(f'<polygon points="{x+9:.1f},{cy+6:.1f} {cx-4:.1f},{y+6:.1f} {x+w-8:.1f},{cy-4:.1f} {cx+8:.1f},{y+h-6:.1f}" fill="{fc}" stroke="{sc}" stroke-width="1.2"/>')
            for px, py in [(x+9, cy+6), (cx-4, y+6), (x+w-8, cy-4), (cx+8, y+h-6), (cx, cy)]:
                parts.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="2.6" fill="{sc}"/>')
        elif kind == "time_series":
            parts.append(f'<line x1="{x+4:.1f}" y1="{y+h-6:.1f}" x2="{x+w-4:.1f}" y2="{y+h-6:.1f}" stroke="{sc}" stroke-width="1.0"/>')
            parts.append(f'<polyline points="{x+6:.1f},{cy+6:.1f} {cx-10:.1f},{cy-6:.1f} {cx+2:.1f},{cy+3:.1f} {x+w-6:.1f},{y+8:.1f}" fill="none" stroke="{sc}" stroke-width="1.5"/>')
            parts.append(f'<circle cx="{x+w-6:.1f}" cy="{y+8:.1f}" r="2.8" fill="#B94833"/>')
        else:
            cw, ch = (w - 8) / 3.0, (h - 8) / 2.0
            shades = [fc, "#CBDCEB", sc, "#E2EBF3", fc, "#94B3CE"]
            for ri in range(2):
                for ci in range(3):
                    parts.append(f'<rect x="{x+4+ci*cw:.1f}" y="{y+4+ri*ch:.1f}" width="{cw-1.5:.1f}" height="{ch-1.5:.1f}" fill="{shades[ri*3+ci]}" stroke="none"/>')
        parts.append("</g>")
        self._layers["shapes"].append("\n".join(parts))
        self._records["glyphs"].append({"x": x, "y": y, "w": w, "h": h, "kind": kind, "stroke": sc, "fill": fc})

    def connect(self, src: NodeRef, dst: NodeRef, src_side: str, dst_side: str,
                tier: str = "normal", label: str = "", bidir: bool = False,
                label_dx: float = 0.0, label_dy: float = -11.0,
                via: Optional[Sequence[Tuple[float, float]]] = None,
                font_size: float = 16.0) -> None:
        tier_key = tier if tier in ARROW_TIERS else "normal"
        st = ARROW_TIERS[tier_key]
        p0 = src.anchor(src_side)
        p1 = dst.anchor(dst_side)
        raw_pts = [p0] + (list(via) if via else []) + [p1]
        if not via and abs(p0[0] - p1[0]) > 2 and abs(p0[1] - p1[1]) > 2:
            if src_side in ("left", "right") and dst_side in ("left", "right"):
                mx = (p0[0] + p1[0]) / 2.0
                raw_pts = [p0, (mx, p0[1]), (mx, p1[1]), p1]
            elif src_side in ("top", "bottom") and dst_side in ("top", "bottom"):
                my = (p0[1] + p1[1]) / 2.0
                raw_pts = [p0, (p0[0], my), (p1[0], my), p1]
            elif src_side in ("left", "right") and dst_side in ("top", "bottom"):
                raw_pts = [p0, (p1[0], p0[1]), p1]
            else:
                raw_pts = [p0, (p0[0], p1[1]), p1]
        # Deduplicate consecutive waypoints closer than 2px to prevent zero-length terminal segment arrowhead twist!
        pts = [raw_pts[0]]
        for pt in raw_pts[1:]:
            if math.hypot(pt[0] - pts[-1][0], pt[1] - pts[-1][1]) >= 2.0:
                pts.append(pt)
        if len(pts) < 2:
            pts = [p0, p1]

        arr_id = self._next_id("arr")
        pt_str = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        dash_attr = f' stroke-dasharray="{st["dash"]}"' if st["dash"] else ""
        mid_key = f"arr_{tier_key}"
        start_attr = f' marker-start="url(#{mid_key})"' if bidir else ""
        self._layers["arrows"].append(
            f'<g id="{arr_id}"><polyline points="{pt_str}" fill="none" stroke="{st["color"]}" '
            f'stroke-width="{st["width"]:.2f}"{dash_attr}{start_attr} marker-end="url(#{mid_key})"/></g>'
        )
        lbl_meta = None
        if label:
            seg_i = (len(pts) - 1) // 2
            lx = (pts[seg_i][0] + pts[seg_i + 1][0]) / 2.0 + label_dx
            ly = (pts[seg_i][1] + pts[seg_i + 1][1]) / 2.0 + label_dy
            cjk_w = sum(1.08 if ord(ch) > 127 else 0.62 for ch in label)
            tw = max(40.0, cjk_w * font_size + 10.0)
            th = font_size + 7.0
            lbl_meta = {"lx": lx, "ly": ly, "tw": tw, "th": th, "font_size": font_size}
            self._layers["labels"].append(
                f'<rect x="{lx - tw/2:.1f}" y="{ly - th/2:.1f}" width="{tw:.1f}" height="{th:.1f}" rx="2" fill="#FFFFFF" fill-opacity="0.98" data-role="graphic" data-arrow-owner="{arr_id}"/>'
                f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="middle" dominant-baseline="central" '
                f'font-family="{FONT_STACK}" font-size="{font_size:.1f}" fill="{st["color"]}" data-text-role="arrow-label">{_svg_rich_text(label)}</text>'
            )
        self._records["arrows"].append({
            "id": arr_id, "src": src.id, "dst": dst.id, "pts": pts, "tier": tier, "bidir": bidir,
            "color": st["color"], "width": st["width"], "dash": bool(st["dash"]),
            "label": label, "label_meta": lbl_meta,
        })

    def check_topology(self) -> List[str]:
        """Catch floating orphan nodes, unlabeled diamond multi-exits & macro/micro flow direction clashes."""
        issues = []
        connected = set()
        out_arrows: Dict[str, List[dict]] = {}
        lr_count, rl_count = 0, 0
        for ar in self._records["arrows"]:
            connected.add(ar["src"])
            connected.add(ar["dst"])
            out_arrows.setdefault(ar["src"], []).append(ar)
            pts = ar["pts"]
            if not ar.get("bidir") and not ar.get("dash"):
                dx = pts[-1][0] - pts[0][0]
                dy = pts[-1][1] - pts[0][1]
                if abs(dy) < 20 and abs(dx) >= 30:
                    if dx > 0:
                        lr_count += 1
                    else:
                        rl_count += 1
        if lr_count >= 2 and rl_count >= 1:
            issues.append(f"FLOW_REVERSAL_CLASH: diagram mixes {lr_count} L->R and {rl_count} R->L solid horizontal flows (align reading flow cleanly).")
        for nd in self._records["nodes"]:
            if nd["id"] not in connected and len(self._records["nodes"]) > 1:
                issues.append(f"ORPHAN_NODE: '{nd['title']}' has zero connected arrows.")
            if nd["shape"] == "diamond":
                outs = out_arrows.get(nd["id"], [])
                if len(outs) >= 2 and any(not a["label"] for a in outs):
                    issues.append(f"UNLABELED_BRANCH: diamond '{nd['title']}' has outgoing branch without label.")
        return issues

    def to_svg(self) -> str:
        defs = ["<defs>"]
        for tier, st in ARROW_TIERS.items():
            defs.append(
                f'<marker id="arr_{tier}" viewBox="0 0 10 10" refX="8.5" refY="5" '
                f'markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">'
                f'<path d="M 0 1.2 L 9 5 L 0 8.8 z" fill="{st["color"]}"/></marker>'
            )
        defs.append("</defs>")
        body = (
            [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.width:g} {self.height:g}" width="{self.width:g}" height="{self.height:g}">']
            + defs
            + [f'<rect width="{self.width:g}" height="{self.height:g}" fill="{self.bg}" data-role="graphic"/>']
            + ['<g id="layer_plates">'] + self._layers["plates"] + ["</g>"]
            + ['<g id="layer_shapes">'] + self._layers["shapes"] + ["</g>"]
            + ['<g id="layer_arrows">'] + self._layers["arrows"] + ["</g>"]
            + ['<g id="layer_labels">'] + self._layers["labels"] + ["</g>"]
            + ["</svg>"]
        )
        return "\n".join(body)

    def _export_drawio(self, path: str) -> None:
        cells = ['<mxCell id="0"/>', '<mxCell id="1" parent="0"/>']
        for pl in self._records["plates"]:
            dash = "dashed=1;" if pl["dashed"] else ""
            style = f"rounded=1;whiteSpace=wrap;html=1;fillColor={pl['fill']};strokeColor={pl['stroke']};{dash}verticalAlign=top;align=left;spacingLeft=8;fontFamily=SimSun;fontStyle=1;"
            cells.append(
                f'<mxCell id="{pl["id"]}" value="{escape(pl["title"])}" style="{style}" vertex="1" parent="1">'
                f'<mxGeometry x="{pl["x"]:.1f}" y="{pl["y"]:.1f}" width="{pl["w"]:.1f}" height="{pl["h"]:.1f}" as="geometry"/></mxCell>'
            )
        for nd in self._records["nodes"]:
            sh = "rhombus;" if nd["shape"] == "diamond" else ("ellipse;" if nd["shape"] == "ellipse" else "rounded=1;")
            val = escape(nd["title"]) + (f"&#10;{escape(nd['subtitle'])}" if nd["subtitle"] else "")
            style = f"{sh}whiteSpace=wrap;html=1;fillColor={nd['fill']};strokeColor={nd['stroke']};strokeWidth={nd['sw']:.1f};fontFamily=SimSun;fontSize={int(nd['font_size'])};"
            cells.append(
                f'<mxCell id="{nd["id"]}" value="{val}" style="{style}" vertex="1" parent="1">'
                f'<mxGeometry x="{nd["x"]:.1f}" y="{nd["y"]:.1f}" width="{nd["w"]:.1f}" height="{nd["h"]:.1f}" as="geometry"/></mxCell>'
            )
        for idx, ar in enumerate(self._records["arrows"], start=1):
            dash = "dashed=1;" if ar["dash"] else ""
            st_arr = "startArrow=block;startFill=1;" if ar.get("bidir") else ""
            style = f"edgeStyle=orthogonalEdgeStyle;rounded=0;html=1;strokeColor={ar['color']};strokeWidth={ar['width']:.1f};{dash}{st_arr}endArrow=block;endFill=1;fontFamily=SimSun;"
            mid_pts = ar["pts"][1:-1] if len(ar.get("pts", [])) > 2 else []
            if mid_pts:
                arr_xml = '<Array as="points">' + "".join(f'<mxPoint x="{px:.1f}" y="{py:.1f}"/>' for px, py in mid_pts) + "</Array>"
                geom_xml = f'<mxGeometry relative="1" as="geometry">{arr_xml}</mxGeometry>'
            else:
                geom_xml = '<mxGeometry relative="1" as="geometry"/>'
            cells.append(
                f'<mxCell id="edge_{idx}" value="{escape(ar["label"])}" style="{style}" edge="1" parent="1" source="{ar["src"]}" target="{ar["dst"]}">'
                f'{geom_xml}</mxCell>'
            )
        xml = (
            '<mxfile host="cumcm-paper-writer"><diagram name="Schematic">'
            f'<mxGraphModel dx="{int(self.width)}" dy="{int(self.height)}" grid="1" gridSize="10">'
            "<root>" + "".join(cells) + "</root></mxGraphModel></diagram></mxfile>"
        )
        with open(path, "w", encoding="utf-8") as f:
            f.write(xml)

    def _export_pptx(self, path: str, title: str = "") -> None:
        prs = Presentation()
        prs.slide_width = Inches(13.333)
        prs.slide_height = Inches(7.500)
        blank = prs.slide_layouts[6]
        s1 = prs.slides.add_slide(blank)

        margin_x, margin_y = 0.45, 0.55
        avail_w = 13.333 - 2 * margin_x
        avail_h = 7.500 - 2 * margin_y
        scale = min(avail_w / self.width, avail_h / self.height)
        ox = margin_x + (avail_w - self.width * scale) / 2.0
        oy = margin_y + (avail_h - self.height * scale) / 2.0

        def px_in(x, y):
            return Inches(ox + x * scale), Inches(oy + y * scale)

        def _style_run(run, pt, bold=False, color="#1F2933"):
            run.font.name = "Times New Roman"
            run.font.size = Pt(max(8.5, pt))
            run.font.bold = bold
            run.font.color.rgb = _hex_rgb(color)
            rPr = run._r.get_or_add_rPr()
            el = etree.SubElement(rPr, qn("a:ea"))
            el.set("typeface", "宋体")

        for pl in self._records["plates"]:
            lx, ty = px_in(pl["x"], pl["y"])
            shp = s1.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, lx, ty, Inches(pl["w"] * scale), Inches(pl["h"] * scale))
            shp.fill.solid()
            shp.fill.fore_color.rgb = _hex_rgb(pl["fill"])
            if pl["stroke"] == "none":
                shp.line.fill.background()
            else:
                shp.line.color.rgb = _hex_rgb(pl["stroke"])
                shp.line.width = Pt(1.0)
                if pl["dashed"]:
                    shp.line.dash_style = MSO_LINE_DASH_STYLE.DASH
            if pl["title"]:
                tf = shp.text_frame
                tf.vertical_anchor = MSO_ANCHOR.TOP
                r = tf.paragraphs[0].add_run()
                r.text = pl["title"]
                _style_run(r, 11.0, bold=True, color=pl["stroke"] if pl["stroke"] != "none" else "#1D446B")

        for nd in self._records["nodes"]:
            lx, ty = px_in(nd["x"], nd["y"])
            st = MSO_SHAPE.DIAMOND if nd["shape"] == "diamond" else (MSO_SHAPE.OVAL if nd["shape"] == "ellipse" else MSO_SHAPE.ROUNDED_RECTANGLE)
            shp = s1.shapes.add_shape(st, lx, ty, Inches(nd["w"] * scale), Inches(nd["h"] * scale))
            shp.fill.solid()
            shp.fill.fore_color.rgb = _hex_rgb(nd["fill"])
            shp.line.color.rgb = _hex_rgb(nd["stroke"])
            shp.line.width = Pt(nd["sw"] * 0.85)
            tf = shp.text_frame
            tf.word_wrap = True
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER
            r = p.add_run()
            r.text = nd["title"]
            _style_run(r, nd["font_size"] * 0.72, bold=True)
            if nd["subtitle"]:
                p2 = tf.add_paragraph()
                p2.alignment = PP_ALIGN.CENTER
                r2 = p2.add_run()
                r2.text = nd["subtitle"]
                _style_run(r2, max(12.0, nd["font_size"] - 2.8) * 0.72, bold=False, color="#334155")

        for gl in self._records.get("glyphs", []):
            gx, gy = px_in(gl["x"], gl["y"])
            gshp = s1.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, gx, gy, Inches(gl["w"] * scale), Inches(gl["h"] * scale))
            gshp.fill.solid()
            gshp.fill.fore_color.rgb = _hex_rgb(gl["fill"])
            gshp.line.color.rgb = _hex_rgb(gl["stroke"])
            gshp.line.width = Pt(0.9)

        for ar in self._records["arrows"]:
            pts = ar["pts"]
            for i in range(len(pts) - 1):
                x1, y1 = px_in(*pts[i])
                x2, y2 = px_in(*pts[i + 1])
                conn = s1.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, x1, y1, x2, y2)
                conn.line.color.rgb = _hex_rgb(ar["color"])
                conn.line.width = Pt(ar["width"] * 0.85)
                if ar["dash"]:
                    conn.line.dash_style = MSO_LINE_DASH_STYLE.DASH
                ln = conn.line._get_or_add_ln()
                if ar.get("bidir") and i == 0:
                    hd = etree.SubElement(ln, qn("a:headEnd"))
                    hd.set("type", "triangle"); hd.set("w", "med"); hd.set("len", "med")
                if i == len(pts) - 2:
                    tl = etree.SubElement(ln, qn("a:tailEnd"))
                    tl.set("type", "triangle"); tl.set("w", "med"); tl.set("len", "med")
            if ar.get("label") and ar.get("label_meta"):
                lm = ar["label_meta"]
                bx, by = px_in(lm["lx"] - lm["tw"] / 2.0, lm["ly"] - lm["th"] / 2.0)
                lshp = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, bx, by, Inches(lm["tw"] * scale), Inches(lm["th"] * scale))
                lshp.fill.solid()
                lshp.fill.fore_color.rgb = _hex_rgb("#FFFFFF")
                lshp.line.fill.background()
                ltf = lshp.text_frame
                ltf.margin_left = ltf.margin_right = ltf.margin_top = ltf.margin_bottom = Inches(0.01)
                ltf.vertical_anchor = MSO_ANCHOR.MIDDLE
                lp = ltf.paragraphs[0]
                lp.alignment = PP_ALIGN.CENTER
                lr = lp.add_run()
                lr.text = ar["label"]
                _style_run(lr, lm["font_size"] * 0.70, bold=False, color=ar["color"])

        s2 = prs.slides.add_slide(blank)
        tb = s2.shapes.add_textbox(Inches(0.5), Inches(0.35), Inches(10.0), Inches(0.5))
        r = tb.text_frame.paragraphs[0].add_run()
        r.text = f"可拆卸零件库（{title or '国赛示意图标准构件'}）"
        _style_run(r, 14, bold=True, color="#1D446B")
        for idx, (tname, pal) in enumerate(CUMCM_DIAGRAM_PALETTE.items()):
            col_x = Inches(0.5 + idx * 2.05)
            b = s2.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, col_x, Inches(1.1), Inches(1.8), Inches(0.75))
            b.fill.solid()
            b.fill.fore_color.rgb = _hex_rgb(pal["fill"])
            b.line.color.rgb = _hex_rgb(pal["stroke"])
            b.line.width = Pt(1.2)
            r0 = b.text_frame.paragraphs[0].add_run()
            r0.text = f"模块({tname})"
            _style_run(r0, 10, bold=True)
        prs.save(path)

    def to_scifigure_scene(self, fig_id: str = "fig_cumcm_1", style_pack: str = "cumcm") -> Dict[str, object]:
        """Export current schematic primitives to a SciFigureStudio scene-v1 JSON payload."""
        added: List[Dict[str, object]] = []
        for idx, pl in enumerate(self._records["plates"], start=1):
            added.append({
                "id": pl["id"],
                "isAdded": True,
                "addType": "shape",
                "kind": "plate",
                "shapeType": "dashed_frame" if pl["dashed"] else "roundrect",
                "label": pl["title"] or f"分区{idx}",
                "x": round(float(pl["x"]), 1),
                "y": round(float(pl["y"]), 1),
                "w": round(float(pl["w"]), 1),
                "h": round(float(pl["h"]), 1),
                "rx": 4.0,
                "fillMode": "solid",
                "fillHex": pl["fill"],
                "fillOpacity": 1.0,
                "strokeMode": "solid" if pl["stroke"] != "none" else "none",
                "strokeHex": pl["stroke"] if pl["stroke"] != "none" else pl["fill"],
                "strokeWidth": 1.15 if pl["dashed"] else 0.0,
                "strokeDash": "6,4" if pl["dashed"] else "none",
                "zOffset": 1,
                "locked": False,
            })
            if pl["title"]:
                added.append({
                    "id": f"{pl['id']}_title",
                    "isAdded": True,
                    "addType": "text",
                    "kind": "text",
                    "label": pl["title"][:24],
                    "x": round(float(pl["x"]) + 10.0, 1),
                    "y": round(float(pl["y"]) + 6.0, 1),
                    "w": round(max(120.0, float(pl["w"]) - 20.0), 1),
                    "h": 24.0,
                    "text": pl["title"],
                    "fontFamily": "STZhongsong",
                    "fontSize": 14.5,
                    "bold": True,
                    "textAlign": "start",
                    "colorHex": pl["stroke"] if pl["stroke"] != "none" else "#1D446B",
                    "zOffset": 28,
                    "locked": False,
                })
        for nd in self._records["nodes"]:
            shp_type = "diamond" if nd["shape"] == "diamond" else ("ellipse" if nd["shape"] == "ellipse" else "roundrect")
            body_text = nd["title"] + (f"\n{nd['subtitle']}" if nd.get("subtitle") else "")
            added.append({
                "id": nd["id"],
                "isAdded": True,
                "addType": "shape",
                "kind": "module",
                "shapeType": shp_type,
                "label": nd["title"][:28],
                "x": round(float(nd["x"]), 1),
                "y": round(float(nd["y"]), 1),
                "w": round(float(nd["w"]), 1),
                "h": round(float(nd["h"]), 1),
                "rx": 6.0,
                "fillMode": "solid",
                "fillHex": nd["fill"],
                "fillOpacity": 1.0,
                "strokeMode": "solid" if nd["sw"] > 0 else "none",
                "strokeHex": nd["stroke"],
                "strokeWidth": round(float(nd["sw"]), 2),
                "strokeDash": "none",
                "innerText": body_text,
                "text": body_text,
                "zOffset": 10,
                "locked": False,
            })
        for ar in self._records["arrows"]:
            pts = ar.get("pts") or []
            if len(pts) < 2:
                continue
            added.append({
                "id": ar["id"],
                "isAdded": True,
                "addType": "connector",
                "kind": "connector",
                "connStyle": "elbow" if len(pts) > 2 else "straight",
                "label": ar.get("label") or f"连线·{ar['id']}",
                "x": round(float(pts[0][0]), 1),
                "y": round(float(pts[0][1]), 1),
                "x2": round(float(pts[-1][0]), 1),
                "y2": round(float(pts[-1][1]), 1),
                "waypoints": [[round(float(p[0]), 1), round(float(p[1]), 1)] for p in pts],
                "colorHex": ar["color"],
                "strokeWidth": round(float(ar["width"]), 2),
                "strokeDash": "5,4" if ar["dash"] else "none",
                "startMarker": "arrow" if ar.get("bidir") else "none",
                "endMarker": "arrow",
                "zOffset": 18,
                "locked": False,
            })
            if ar.get("label") and ar.get("label_meta"):
                lm = ar["label_meta"]
                added.append({
                    "id": f"{ar['id']}_lbl",
                    "isAdded": True,
                    "addType": "text",
                    "kind": "text",
                    "label": str(ar["label"])[:20],
                    "x": round(float(lm["lx"] - lm["tw"] / 2.0), 1),
                    "y": round(float(lm["ly"] - lm["th"] / 2.0), 1),
                    "w": round(float(lm["tw"]), 1),
                    "h": round(float(lm["th"]), 1),
                    "text": str(ar["label"]),
                    "fontFamily": "STSong",
                    "fontSize": round(float(lm["font_size"]), 1),
                    "bold": False,
                    "textAlign": "middle",
                    "colorHex": ar["color"],
                    "whiteHalo": True,
                    "zOffset": 30,
                    "locked": False,
                })
        return {
            "schema": "sci-figure-studio-scene-v1",
            "figId": fig_id,
            "style_pack": style_pack,
            "width": round(self.width, 1),
            "height": round(self.height, 1),
            "viewBox": f"0 0 {self.width:g} {self.height:g}",
            "paletteId": "original",
            "canvasBgId": "pure_white",
            "blocks": {},
            "addedItems": added,
            "groups": [],
            "aiRegions": [],
            "geometry": {},
        }

    def to_mcp_ops(self) -> List[Dict[str, object]]:
        """Build a SciFigureStudio canvas_apply_ops-compatible atomic operation queue."""
        ops: List[Dict[str, object]] = [
            {
                "op": "set_canvas",
                "width": int(round(self.width)),
                "height": int(round(self.height)),
                "bg_id": "pure_white",
                "clear_added": True,
            }
        ]
        for pl in self._records["plates"]:
            ops.append({
                "op": "add_shape",
                "shape": "dashed_frame" if pl["dashed"] else "roundrect",
                "label": pl["title"] or pl["id"],
                "x": round(float(pl["x"]), 1),
                "y": round(float(pl["y"]), 1),
                "w": round(float(pl["w"]), 1),
                "h": round(float(pl["h"]), 1),
                "rx": 4.0,
                "fill": pl["fill"],
                "fill_opacity": 1.0,
                "stroke": pl["stroke"] if pl["stroke"] != "none" else pl["fill"],
                "stroke_mode": "solid" if pl["stroke"] != "none" else "none",
                "stroke_width": 1.15 if pl["dashed"] else 0.0,
                "dash": "6,4" if pl["dashed"] else "none",
                "z_offset": 1,
            })
            if pl["title"]:
                ops.append({
                    "op": "add_text",
                    "text": pl["title"],
                    "x": round(float(pl["x"]) + 10.0, 1),
                    "y": round(float(pl["y"]) + 6.0, 1),
                    "w": round(max(120.0, float(pl["w"]) - 20.0), 1),
                    "h": 24.0,
                    "font_family": "STZhongsong",
                    "font_size": 14.5,
                    "bold": True,
                    "align": "left",
                    "color": pl["stroke"] if pl["stroke"] != "none" else "#1D446B",
                    "z_offset": 28,
                })
        for nd in self._records["nodes"]:
            shp_type = "diamond" if nd["shape"] == "diamond" else ("ellipse" if nd["shape"] == "ellipse" else "roundrect")
            body_text = nd["title"] + (f"\n{nd['subtitle']}" if nd.get("subtitle") else "")
            ops.append({
                "op": "add_shape",
                "shape": shp_type,
                "label": nd["title"][:28],
                "x": round(float(nd["x"]), 1),
                "y": round(float(nd["y"]), 1),
                "w": round(float(nd["w"]), 1),
                "h": round(float(nd["h"]), 1),
                "rx": 6.0,
                "fill": nd["fill"],
                "fill_opacity": 1.0,
                "stroke": nd["stroke"],
                "stroke_width": round(float(nd["sw"]), 2),
                "text": body_text,
                "z_offset": 10,
            })
        for ar in self._records["arrows"]:
            pts = ar.get("pts") or []
            if len(pts) < 2:
                continue
            ops.append({
                "op": "add_connector",
                "style": "elbow" if len(pts) > 2 else "straight",
                "label": ar.get("label") or ar["id"],
                "x1": round(float(pts[0][0]), 1),
                "y1": round(float(pts[0][1]), 1),
                "x2": round(float(pts[-1][0]), 1),
                "y2": round(float(pts[-1][1]), 1),
                "waypoints": [[round(float(p[0]), 1), round(float(p[1]), 1)] for p in pts],
                "color": ar["color"],
                "width": round(float(ar["width"]), 2),
                "dash": "5,4" if ar["dash"] else "none",
                "start_marker": "arrow" if ar.get("bidir") else "none",
                "end_marker": "arrow",
                "z_offset": 18,
            })
            if ar.get("label") and ar.get("label_meta"):
                lm = ar["label_meta"]
                ops.append({
                    "op": "add_text",
                    "text": str(ar["label"]),
                    "x": round(float(lm["lx"] - lm["tw"] / 2.0), 1),
                    "y": round(float(lm["ly"] - lm["th"] / 2.0), 1),
                    "w": round(float(lm["tw"]), 1),
                    "h": round(float(lm["th"]), 1),
                    "font_family": "STSong",
                    "font_size": round(float(lm["font_size"]), 1),
                    "align": "center",
                    "color": ar["color"],
                    "white_halo": True,
                    "z_offset": 30,
                })
        return ops

    def export_bundle(self, out_dir: str, stem: str, title: str = "", print_cm: float = 15.2,
                      emit_mask: bool = True) -> Dict[str, object]:
        final_dir = os.path.join(out_dir, "final")
        edit_dir = os.path.join(out_dir, "editable")
        os.makedirs(final_dir, exist_ok=True)
        os.makedirs(edit_dir, exist_ok=True)

        svg_path = os.path.join(edit_dir, f"{stem}.svg")
        drawio_path = os.path.join(edit_dir, f"{stem}.drawio")
        pptx_path = os.path.join(edit_dir, f"{stem}.pptx")
        png_path = os.path.join(final_dir, f"{stem}.png")
        gray_path = os.path.join(final_dir, f"{stem}_gray.png")
        mask_path = os.path.join(final_dir, f"{stem}_masked.png") if emit_mask else ""
        pdf_path = os.path.join(final_dir, f"{stem}.pdf")

        with open(svg_path, "w", encoding="utf-8") as f:
            f.write(self.to_svg())
        self._export_drawio(drawio_path)
        self._export_pptx(pptx_path, title=title)

        topo_issues = self.check_topology()
        issues, stats = render_svg(
            svg_path, png_path, pdf_out=pdf_path, gray_out=gray_path,
            mask_out=mask_path, print_cm=print_cm
        )
        all_issues = topo_issues + issues
        return {
            "pdf": pdf_path,
            "png": png_path,
            "gray": gray_path,
            "masked": mask_path or None,
            "svg": svg_path,
            "drawio": drawio_path,
            "pptx": pptx_path,
            "issues": all_issues,
            "stats": stats,
        }
