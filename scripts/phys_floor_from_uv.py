import json, math, itertools
from pathlib import Path
import numpy as np

ROOT = Path('~/floorplan-tour').expanduser()
IN_PANOS = ROOT/'input/panos'
HNET = ROOT/'output/hnet'
OUT = ROOT/'output'
OUT.mkdir(parents=True, exist_ok=True)

# Parametry
CAM_HEIGHT_M = 1.6          # výška kamery (m)
PPM = 100.0                 # px na metr (měřítko pro kreslení)
SIMPLIFY_EPS = 0.10         # tolerance Douglas-Peucker (m)
SNAP_DEG = 8.0              # ortogonalizace ± stupně
GRID_CELL = 600             # rozteč mřížky pro rozmístění scén
GRID_COLS = 3

def douglas_peucker(points, eps):
    # jednoduché zredukování bodů (v metrech)
    pts = np.array(points, float)
    if len(pts) <= 3: return points
    keep = [0, len(pts)-1]
    stack = [(0, len(pts)-1)]
    def dist(p, a, b):
        # vzdálenost bodu p od úsečky ab
        if (a==b).all(): return np.linalg.norm(p-a)
        t = np.clip(((p-a) @ (b-a))/np.dot(b-a, b-a), 0.0, 1.0)
        proj = a + t*(b-a)
        return np.linalg.norm(p - proj)
    while stack:
        i, j = stack.pop()
        a, b = pts[i], pts[j]
        idx, dmax = None, -1.0
        for k in range(i+1, j):
            d = dist(pts[k], a, b)
            if d > dmax: dmax, idx = d, k
        if dmax > eps:
            keep.append(idx)
            stack.append((i, idx)); stack.append((idx, j))
    keep = sorted(set(keep))
    return [tuple(pts[i]) for i in keep]

def orthogonalize(poly, snap_deg=SNAP_DEG):
    P = np.array(poly, float)
    Q = [P[0]]
    for i in range(1, len(P)):
        dx, dy = P[i] - Q[-1]
        ang = math.degrees(math.atan2(dy, dx)) % 180.0
        if min(abs(ang-0), abs(ang-180)) < snap_deg:
            Q.append([Q[-1][0] + dx, Q[-1][1]])
        elif abs(ang-90) < snap_deg:
            Q.append([Q[-1][0], Q[-1][1] + dy])
        else:
            Q.append(P[i])
    return [(float(x), float(y)) for x,y in Q]

def load_uv(stem):
    # najdi odpovídající JSON
    H = ROOT/'output/hnet'
    cands = list(H.glob(stem + ".json")) or list(H.glob(stem + "_*.json")) or list(H.glob(stem + "*"))
    for cj in cands:
        if cj.suffix.lower() != ".json": continue
        try:
            d = json.loads(cj.read_text(encoding='utf-8'))
        except Exception:
            continue
        uv = d.get("uv")
        if isinstance(uv, list) and len(uv) >= 3:
            return uv
    return None

def uv_to_floor_xy(uv):
    """Z každého u vezmi větší v (podlaha), spočítej r = H / tan(-phi), kde phi=(v-0.5)*pi."""
    by_u = {}
    for p in uv:
        if not (isinstance(p, (list,tuple)) and len(p)>=2): continue
        u = float(p[0]); v = float(p[1])
        by_u.setdefault(u, []).append(v)
    pts = []
    for u, vs in sorted(by_u.items()):
        v_floor = max(vs)                   # spodní průsečík = podlaha
        theta = u * 2.0 * math.pi          # azimut
        phi   = (v_floor - 0.5) * math.pi  # vertikální odchylka od horizontu
        # vyhnout se tan(0)
        if -1e-3 < math.tan(-phi) < 1e-3:
            continue
        r = CAM_HEIGHT_M / math.tan(-phi)  # vzdálenost k patě stěny
        if r <= 0 or r > 30:               # omez šílené hodnoty (30 m stěna už je dost)
            continue
        x = r * math.sin(theta)
        y = r * math.cos(theta)
        pts.append((x, y))
    # uzavři – a zjednoduš
    if len(pts) < 3: return None
    pts.append(pts[0])
    pts = douglas_peucker(pts, SIMPLIFY_EPS)
    pts = orthogonalize(pts)
    return pts

def main():
    # posbírej panoramata
    P = ROOT/'input/panos'
    pats = ["*.jpg","*.jpeg","*.png","*.JPG","*.JPEG","*.PNG"]
    panos = sorted(itertools.chain.from_iterable(P.glob(p) for p in pats), key=lambda p: p.name)

    rooms=[]; cams=[]
    for idx, p in enumerate(panos):
        uv = load_uv(p.stem)
        poly_m = uv_to_floor_xy(uv) if uv else None
        if not poly_m:
            poly_m = [(-0.5,-0.5),(0.5,-0.5),(0.5,0.5),(-0.5,0.5)]
        # metry → px
        poly_px = [(x*PPM, y*PPM) for (x,y) in poly_m]
        # rozmístění do mřížky, ať jsou vedle sebe (dokud neuděláme graph layout)
        cx = 300 + (idx % GRID_COLS)*GRID_CELL
        cy = 300 + (idx // GRID_COLS)*GRID_CELL
        rooms.append({"name": p.name, "polygon": poly_px, "offset":[cx, cy]})
        cams.append({"name": p.name, "x": cx, "y": cy, "theta": 0.0})

    out = {"rooms": rooms, "cameras": cams}
    (OUT/'floorplan.json').write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
    print("OK ->", OUT/'floorplan.json', f"({len(cams)} scén)")
