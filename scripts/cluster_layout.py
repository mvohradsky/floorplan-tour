import json, math, itertools
from pathlib import Path
import numpy as np
from shapely.geometry import Polygon, Point
from shapely.ops import unary_union
from scipy.spatial.distance import directed_hausdorff

ROOT = Path('~/floorplan-tour').expanduser()
IN_PANOS = ROOT/'input/panos'
HNET = ROOT/'output/hnet'
OUT = ROOT/'output'
OUT.mkdir(parents=True, exist_ok=True)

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

def uv_to_xy(u, v, radius=300.0):
    theta = (u) * 2.0 * math.pi  # 0..2π
    x = radius * math.sin(theta)
    y = radius * math.cos(theta)
    return (x, y)

def polygon_from_uv_list(uv_list):
    if not isinstance(uv_list, list) or len(uv_list) < 3:
        return None
    buckets = {}
    for p in uv_list:
        if not (isinstance(p, (list,tuple)) and len(p)>=2): continue
        u = float(p[0]); v = float(p[1])
        buckets.setdefault(u, []).append(v)
    pts_xy = []
    for u, vs in buckets.items():
        v_mid = sum(vs)/len(vs)
        pts_xy.append(uv_to_xy(u, v_mid, radius=300.0))
    if len(pts_xy) < 3: return None
    hull = monotone_chain(pts_xy)
    return hull if len(hull) >= 3 else None

def load_poly_for(stem):
    cands = list(HNET.glob(stem + ".json")) or list(HNET.glob(stem + "_*.json")) or list(HNET.glob(stem + "*"))
    for cj in cands:
        if cj.suffix.lower() != ".json": continue
        try:
            d = json.loads(cj.read_text(encoding='utf-8'))
        except Exception:
            continue
        if "uv" in d:
            poly = polygon_from_uv_list(d["uv"])
            if poly: return poly
    return None

def normalize_poly(poly):
    """centroid -> (0,0), jednotkové měřítko (podle RMS vzdálenosti) + fixní počet vzorků"""
    arr = np.array(poly, dtype=float)
    c = arr.mean(axis=0)
    arr -= c
    scale = np.sqrt((arr**2).sum(axis=1).mean()) or 1.0
    arr /= scale
    # vzorkování na fixní počet bodů (interpolace po obvodu)
    N = 128
    # uzavři
    closed = np.vstack([arr, arr[0]])
    seglen = np.sqrt(((closed[1:]-closed[:-1])**2).sum(axis=1))
    L = seglen.sum()
    t = np.cumsum(np.hstack([[0], seglen]))/L
    target = np.linspace(0,1,N,endpoint=False)
    samp = []
    j = 0
    for tt in target:
        while not (t[j] <= tt <= t[j+1]): j += 1
        ratio = (tt - t[j])/(t[j+1]-t[j] + 1e-9)
        p = closed[j] + ratio*(closed[j+1]-closed[j])
        samp.append(p)
    return np.array(samp)

def hausdorff(a, b):
    return max(directed_hausdorff(a, b)[0], directed_hausdorff(b, a)[0])

def cluster_polys(names, polys, thresh=0.35):
    """jednoduchý aglomerační clustering podle Hausdorff vzdálenosti"""
    n = len(polys)
    clustered = [-1]*n
    clusters = []
    cid = 0
    for i in range(n):
        if clustered[i] != -1: continue
        clustered[i] = cid
        clusters.append([i])
        for j in range(i+1, n):
            if clustered[j] != -1: continue
            if hausdorff(polys[i], polys[j]) <= thresh:
                clustered[j] = cid
                clusters[-1].append(j)
        cid += 1
    return clusters

def main():
    # 1) načti vstupy
    pats = ["*.jpg","*.jpeg","*.png","*.JPG","*.JPEG","*.PNG"]
    panos = list(itertools.chain.from_iterable(IN_PANOS.glob(p) for p in pats))
    panos = sorted(panos, key=lambda p: p.name)

    names = []
    norm_polys = []
    raw_polys = []
    for p in panos:
        poly = load_poly_for(p.stem)
        if not poly: 
            continue
        names.append(p.name)
        raw_polys.append(poly)
        norm_polys.append(normalize_poly(poly))

    if not names:
        print("Nenalezen žádný polygon z HorizonNetu.")
        return

    # 2) clustering podle tvaru (bez ohledu na pořadí / lokaci)
    clusters = cluster_polys(names, norm_polys, thresh=0.35)

    # 3) rozmístění clusterů do prostoru (mřížka) + sběr nezařazených
    rooms = []
    cams = []
    unplaced = []

    # cluster s jedním prvkem bereme jako „nejistý“
    sure_clusters = [c for c in clusters if len(c) >= 2]
    unsure_clusters = [c for c in clusters if len(c) == 1]

    # mřížka pro jisté clustery
    cols = 3
    cell = 400
    for k, cluster in enumerate(sure_clusters):
        cx = 200 + (k % cols)*cell
        cy = 200 + (k // cols)*cell
        for idx in cluster:
            name = names[idx]
            # posuň polygon podle clusterového středu
            off = [cx, cy]
            rooms.append({"name": name, "polygon": raw_polys[idx], "offset": off})
            cams.append({"name": name, "x": off[0], "y": off[1], "theta": 0.0})

    # nejisté → unplaced (vylistujeme, dáme stranou do levého sloupce)
    for cluster in unsure_clusters:
        idx = cluster[0]
        name = names[idx]
        unplaced.append(name)
        # pro zobrazení je dáme do „parkoviště“ sešikmeně
        base = 200 + len(unplaced)*50
        off = [base, 200]
        rooms.append({"name": name, "polygon": raw_polys[idx], "offset": off})
        cams.append({"name": name, "x": off[0], "y": off[1], "theta": 0.0})

    # 4) ulož výstupy
    out = {"rooms": rooms, "cameras": cams, "unplaced": unplaced}
    (OUT/'floorplan.json').write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
    (OUT/'unplaced.txt').write_text("\n".join(unplaced), encoding='utf-8')
    print(f"OK -> {OUT/'floorplan.json'}  | clusters: {len(sure_clusters)} sure, {len(unsure_clusters)} unsure")
    if unplaced:
        print("Nezařazené soubory zapsány do:", OUT/'unplaced.txt')

if __name__ == "__main__":
    main()
