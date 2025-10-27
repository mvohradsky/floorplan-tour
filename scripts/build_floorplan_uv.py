# scripts/build_floorplan_uv.py
import json, math, itertools
from pathlib import Path

ROOT = Path('~/floorplan-tour').expanduser()
IN_PANOS = ROOT/'input/panos'
HNET = ROOT/'output/hnet'
OUT = ROOT/'output'
OUT.mkdir(parents=True, exist_ok=True)

def monotone_chain(points):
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

def uv_to_xy(u, v, radius=300.0):
    # u ∈ [0,1] → úhel kolem dokola; v ignorujeme (používáme střed mezi dvojicí)
    theta = (u) * 2.0 * math.pi  # 0..2π
    x = radius * math.sin(theta)
    y = radius * math.cos(theta)
    return (x, y)

def polygon_from_uv_list(uv_list):
    """
    HorizonNet dává uv páry jako [ [u, v1], [u, v2], [u2, v3], [u2, v4], ... ].
    Vezmeme pro každý unikátní u průměr v a promítneme na podlahu.
    Pak vytvoříme konvexní obal.
    """
    if not isinstance(uv_list, list) or len(uv_list) < 3:
        return None
    buckets = {}
    for p in uv_list:
        if not (isinstance(p, (list, tuple)) and len(p) >= 2):
            continue
        u = float(p[0]); v = float(p[1])
        buckets.setdefault(u, []).append(v)
    pts_xy = []
    for u, vs in buckets.items():
        v_mid = sum(vs)/len(vs)
        pts_xy.append(uv_to_xy(u, v_mid, radius=300.0))
    if len(pts_xy) < 3:
        return None
    hull = monotone_chain(pts_xy)
    return hull if len(hull) >= 3 else None

def extract_poly(d):
    # preferuj 'uv'
    if "uv" in d:
        poly = polygon_from_uv_list(d["uv"])
        if poly: return poly
    # jiné možné klíče (fallback)
    for k in ["floor_polygon","polygon","poly","corners","corners2d","corners_2d","floor"]:
        v = d.get(k)
        if isinstance(v, list) and len(v) >= 3:
            if all(isinstance(t,(int,float)) for t in v):
                v = list(zip(v[::2], v[1::2]))
            if all(isinstance(t,(list,tuple)) and len(t)>=2 for t in v):
                return [(float(a), float(b)) for a,b in v]
    return None

def main():
    # posbírej panos podle názvů (aby seděla jména)
    pats = ["*.jpg","*.jpeg","*.png","*.JPG","*.JPEG","*.PNG"]
    panos = list(itertools.chain.from_iterable(IN_PANOS.glob(p) for p in pats))
    panos = sorted(panos, key=lambda p: p.name)

    rooms, cameras = [], []

    # vše centrované na stejné místo – ať se tvar místností překrývá (Matterport feeling)
    offset_x = 300
    offset_y = 300

    for p in panos:
        stem = p.stem
        cands = list(HNET.glob(stem + ".json")) or list(HNET.glob(stem + "_*.json")) or list(HNET.glob(stem + "*"))
        poly = None
        for cj in cands:
            if cj.suffix.lower() != ".json":
                continue
            try:
                data = json.loads(cj.read_text(encoding="utf-8"))
            except Exception:
                continue
            poly = extract_poly(data)
            if poly: break

        if not poly:
            poly = [(-50,-50),(50,-50),(50,50),(-50,50)]

        rooms.append({"name": p.name, "polygon": poly, "offset":[offset_x, offset_y]})
        cameras.append({"name": p.name, "x": offset_x, "y": offset_y, "theta": 0.0})

    out = {"rooms": rooms, "cameras": cameras}
    (OUT/"floorplan.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"OK -> {OUT/'floorplan.json'} ({len(cameras)} scén)")

if __name__ == "__main__":
    main()
