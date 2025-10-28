#!/usr/bin/env python3
import json, math, os
from pathlib import Path

OUT = Path("output/debug"); OUT.mkdir(parents=True, exist_ok=True)

def svg_poly(points, color="#333", dash=False, width=2):
    pts = " ".join(f"{x:.1f},{y:.1f}" for x,y in points)
    dashattr = ' stroke-dasharray="6,4"' if dash else ""
    return f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="{width}"{dashattr}/>\n'

def svg_circle(x,y,r=3, color="#c00"):
    return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{color}" />\n'

def to_px(p, off):
    return [(p[0]+off[0], p[1]+off[1])]

def render_debug(fp_json):
    data = json.loads(Path(fp_json).read_text(encoding="utf-8"))
    W,H = 1200,900
    for r in data.get("rooms", []):
        name = r["name"]
        off = r["offset"]
        poly = r["polygon"]
        status = r.get("status","?")
        svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">']
        svg.append('<rect x="0" y="0" width="100%" height="100%" fill="#fff"/>')
        # polygon
        pts = [(x+off[0],y+off[1]) for x,y in poly]
        svg.append(svg_poly(pts+[pts[0]], color="#333" if status=="ok" else "#999", dash=(status!="ok")))
        # střed pokojové ikonky
        svg.append(svg_circle(off[0], off[1], r=4, color="#06f"))
        svg.append(f'<text x="{off[0]+8}" y="{off[1]-8}" font-size="14" fill="#333">{name} ({status})</text>')
        svg.append("</svg>")
        (OUT/f"{name}.svg").write_text("".join(svg), encoding="utf-8")
    # souhrn
    (OUT/"_summary.json").write_text(json.dumps({
        "rooms": len(data.get("rooms",[])),
        "unplaced": data.get("unplaced",[])
    }, indent=2, ensure_ascii=False), encoding="utf-8")

if __name__ == "__main__":
    render_debug("output/floorplan.json")
    print("OK -> output/debug/*.svg")
