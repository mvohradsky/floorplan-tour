import json, itertools
from pathlib import Path

ROOT = Path('~/floorplan-tour').expanduser()
IN_PANOS = ROOT/'input/panos'
HNET = ROOT/'output/hnet'
OUT = ROOT/'output'
OUT.mkdir(parents=True, exist_ok=True)

def monotone_chain(points):
    """Konvexní obal (Andrew's monotone chain). Vstup: list [(x,y),...]."""
    pts = sorted(set(points))
    if len(pts) <= 2:
        return pts
    def cross(o,a,b):
        return (a[0]-o[0])*(b[1]-o[1]) - (a[1]-o[1])*(b[0]-o[0])
    lower=[]
    for p in pts:
        while len(lower)>=2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    upper=[]
    for p in reversed(pts):
        while len(upper)>=2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]

def try_from_uv(d):
    """vezme klíč 'uv' → body (0..1), udělá konvexní obal → polygon v px"""
    uv = d.get("uv")
    if not isinstance(uv, list) or len(uv) < 3:
        return None
    pts=[]
    for p in uv:
        if isinstance(p, (list,tuple)) and len(p)>=2:
            u,v = float(p[0]), float(p[1])
            # obrátime Y, ať to na SVG „roste dolů“ méně
            pts.append((u, 1.0-v))
    hull = monotone_chain(pts)
    if len(hull) < 3:
        return None
    SCALE = 600.0  # zvětšíme z jednotkového čtverce
    return [(x*SCALE, y*SCALE) for x,y in hull]

def extract_polygon(d):
    # 1) pokus z 'uv'
    poly = try_from_uv(d)
    if poly: return poly

    # 2) další běžné klíče (kdyby se objevily)
    for k in ["floor_polygon","polygon","poly","floor","corners","floor_corners","corners_2d","corners2d"]:
        v = d.get(k)
        if isinstance(v, list) and len(v)>=3:
            if all(isinstance(t,(int,float)) for t in v):
                v = list(zip(v[::2], v[1::2]))
            if all(isinstance(t,(list,tuple)) and len(t)>=2 for t in v):
                return [(float(a), float(b)) for a,b in v]
    # nic → None
    return None

def main():
    # posbírej panos podle názvů
    pats = ["*.jpg","*.jpeg","*.png","*.JPG","*.JPEG","*.PNG"]
    panos = list(itertools.chain.from_iterable((IN_PANOS.glob(p) for p in pats)))
    panos = sorted(panos, key=lambda p: p.name)

    rooms, cameras = [], []
    x,y = 100,100
    step = 320

    for p in panos:
        stem = p.stem
        # najdi JSON stejného jména (nebo s prefixem)
        cands = list(HNET.glob(stem + ".json")) or list(HNET.glob(stem + "_*.json")) or list(HNET.glob(stem + "*"))
        poly = None
        for cj in cands:
            if cj.suffix.lower() != ".json":
                continue
            try:
                data = json.loads(cj.read_text(encoding="utf-8"))
            except Exception:
                continue
            poly = extract_polygon(data)
            if poly: break

        if not poly:
            # fallback – malý čtverec, ať je něco vidět
            poly = [(-50,-50),(50,-50),(50,50),(-50,50)]

# centrování všech polygonů kolem (300,300)
offset_x, offset_y = 300, 300
rooms.append({"name": p.name, "polygon": poly, "offset":[offset_x, offset_y]})

        cameras.append({"name": p.name, "x": x, "y": y, "theta": 0.0})

        x += step
        if x > 1500:
            x = 100; y += step

    out = {"rooms": rooms, "cameras": cameras}
    (OUT/"floorplan.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"OK -> {OUT/'floorplan.json'} ({len(cameras)} scén)")
if __name__ == "__main__":
    main()
