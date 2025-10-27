# scripts/smart_refine.py  (V2)
import json, math, itertools
from pathlib import Path
import numpy as np
from shapely.geometry import Polygon as SPoly

ROOT = Path('~/floorplan-tour').expanduser()
IN_PANOS = ROOT/'input/panos'
HNET = ROOT/'output/hnet'
OUT = ROOT/'output'
OUT.mkdir(parents=True, exist_ok=True)

# --- laditelné parametry ---
RADIUS_PX = 520.0     # projekční poloměr z UV -> XY (větší = větší půdorys)
SIMPLIFY_TOL = 6.0    # Shapely simplify (px) pro uhlazení
SNAP_DEG = 8.0        # kolik stupňů povolit odchylku pro zarovnání na 0/90
GRID_CELL = 520       # rozteč mřížky pro clustery
GRID_COLS = 3

def monotone_chain(points):
    pts = sorted(set(points))
    if len(pts) <= 2: return pts
    def cross(o,a,b): return (a[0]-o[0])*(b[1]-o[1]) - (a[1]-o[1])*(b[0]-o[0])
    lower=[]
    for p in pts:
        while len(lower)>=2 and cross(lower[-2], lower[-1], p) <= 0: lower.pop()
        lower.append(p)
    upper=[]
    for p in reversed(pts):
        while len(upper)>=2 and cross(upper[-2], upper[-1], p) <= 0: upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]

def uv_to_xy(u, v):
    # v zatím ignorujeme; u (0..1) mapujeme na úhel 0..2π
    theta = u * 2.0 * math.pi
    return (RADIUS_PX * math.sin(theta), RADIUS_PX * math.cos(theta))

def polygon_from_uv(uv_list):
    if not isinstance(uv_list, list) or len(uv_list) < 3: return None
    # zprůměruj v pro stejné u (sníží šum)
    buckets = {}
    for p in uv_list:
        if not (isinstance(p,(list,tuple)) and len(p)>=2): continue
        u=float(p[0]); v=float(p[1])
        buckets.setdefault(u, []).append(v)
    pts=[uv_to_xy(u, sum(vs)/len(vs)) for u,vs in buckets.items()]
    if len(pts)<3: return None
    hull=monotone_chain(pts)
    return hull if len(hull)>=3 else None

def load_poly_for(stem):
    cands = list(HNET.glob(stem + ".json")) or list(HNET.glob(stem + "_*.json")) or list(HNET.glob(stem + "*"))
    for cj in cands:
        if cj.suffix.lower() != ".json": continue
        try:
            d = json.loads(cj.read_text(encoding='utf-8'))
        except Exception:
            continue
        if "uv" in d:
            poly = polygon_from_uv(d["uv"])
            if poly: return poly
    return None

def simplify_poly(poly):
    try:
        sp = SPoly(poly)
        sp2 = sp.simplify(SIMPLIFY_TOL, preserve_topology=True)
        coords = list(sp2.exterior.coords)[:-1]
        return coords if len(coords) >= 3 else poly
    except Exception:
        return poly

def orthogonalize(poly):
    """Zarovná hrany na 0/90° s tolerancí SNAP_DEG a znovu zavře polygon."""
    P = np.array(poly, float)
    Q = [P[0]]
    for i in range(1, len(P)):
        dx, dy = P[i] - Q[-1]
        ang = math.degrees(math.atan2(dy, dx)) % 180.0
        if min(abs(ang-0), abs(ang-180)) < SNAP_DEG:
            Q.append([Q[-1][0] + dx, Q[-1][1]])
        elif abs(ang-90) < SNAP_DEG:
            Q.append([Q[-1][0], Q[-1][1] + dy])
        else:
            Q.append(P[i])
    # zavřít polygon
    if (Q[0][0],Q[0][1]) != (Q[-1][0],Q[-1][1]):
        Q.append(Q[0])
    return [(float(x), float(y)) for x,y in Q[:-1]]

def edge_midpoints(poly):
    mids=[]
    for a,b in zip(poly, poly[1:]+poly[:1]):
        mids.append(((a[0]+b[0])/2, (a[1]+b[1])/2))
    return mids

def main():
    # načti clustery (když nejsou, každá fotka zvlášť)
    clusters_path = OUT/'clusters.json'
    if clusters_path.exists():
        cj = json.loads(clusters_path.read_text(encoding='utf-8'))
        clusters = list(cj.get("clusters", {}).values())
        unplaced = cj.get("unplaced", [])
    else:
        clusters = []
        unplaced = []

    # seznam panos a jejich polygony
    pats = ["*.jpg","*.jpeg","*.png","*.JPG","*.JPEG","*.PNG"]
    panos = sorted(itertools.chain.from_iterable(IN_PANOS.glob(p) for p in pats), key=lambda p: p.name)

    name2poly = {}
    for p in panos:
        poly = load_poly_for(p.stem)
        if not poly:
            poly = [(-50,-50),(50,-50),(50,50),(-50,50)]
        poly = simplify_poly(poly)
        poly = orthogonalize(poly)
        name2poly[p.name] = poly

    if not clusters:
        clusters = [[p.name] for p in panos]

    # rozmístění clusterů do mřížky
    rooms=[]; cams=[]; doors=[]
    for k, items in enumerate(clusters):
        cx = 300 + (k % GRID_COLS)*GRID_CELL
        cy = 300 + (k // GRID_COLS)*GRID_CELL
        for nm in items:
            poly = name2poly.get(nm)
            rooms.append({"name": nm, "polygon": poly, "offset":[cx, cy]})
            cams.append({"name": nm, "x": cx, "y": cy, "theta": 0.0})

    # „dveře“: nejbližší střed hran mezi dvojicemi ve stejném clusteru
    for items in clusters:
        if len(items) < 2: continue
        for i in range(len(items)):
            for j in range(i+1, len(items)):
                A = name2poly[items[i]]; B = name2poly[items[j]]
                Am = edge_midpoints(A); Bm = edge_midpoints(B)
                best=None; dmin=1e12
                for a in Am:
                    for b in Bm:
                        d = (a[0]-b[0])**2 + (a[1]-b[1])**2
                        if d < dmin:
                            dmin=d; best=((a[0]+b[0])/2, (a[1]+b[1])/2)
                if best:
                    doors.append({"between":[items[i], items[j]], "pos":[best[0], best[1]]})

    out = {"rooms": rooms, "cameras": cams, "doors": doors, "unplaced": unplaced}
    (OUT/'floorplan.json').write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
    print("OK ->", OUT/'floorplan.json', f"| rooms:{len(rooms)} doors:{len(doors)} clusters:{len(clusters)}")

if __name__ == "__main__":
    main()
