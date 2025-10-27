import json, math, itertools, random
from pathlib import Path
import numpy as np
import cv2
import networkx as nx

ROOT = Path('~/floorplan-tour').expanduser()
IN_PANOS = ROOT/'input/panos'
HNET = ROOT/'output/hnet'
OUT = ROOT/'output'
OUT.mkdir(parents=True, exist_ok=True)

# ---- laditelné parametry ----
CAM_HEIGHT_M = 1.60   # výška kamery
PPM = 120.0           # px/metr ve výstupu
SIMPLIFY_EPS = 0.10   # m – zjednodušení obrysu
SNAP_DEG = 8.0        # ortho snapping ± stupně
SIM_THRESH = 22       # min. počet inlierů ORB, aby vznikla hrana v grafu
EDGE_LEN = 520.0      # preferovaná délka „pružin“ (škála layoutu)
SEED = 42

random.seed(SEED); np.random.seed(SEED)

# ---------- pomocné ------------
def douglas_peucker(points, eps):
    pts = np.array(points, float)
    if len(pts) <= 3: return points
    keep = [0, len(pts)-1]
    stack = [(0, len(pts)-1)]
    def dist(p,a,b):
        if (a==b).all(): return np.linalg.norm(p-a)
        t = np.clip(((p-a)@(b-a))/np.dot(b-a,b-a),0.0,1.0)
        proj = a + t*(b-a)
        return np.linalg.norm(p-proj)
    while stack:
        i,j=stack.pop(); a,b=pts[i],pts[j]
        idx,dmax=None,-1.0
        for k in range(i+1,j):
            d=dist(pts[k],a,b)
            if d>dmax: dmax,idx=d,k
        if dmax>eps:
            keep.append(idx)
            stack.append((i,idx)); stack.append((idx,j))
    keep=sorted(set(keep))
    return [tuple(pts[i]) for i in keep]

def orthogonalize(poly, snap_deg=SNAP_DEG):
    P=np.array(poly,float); Q=[P[0]]
    for i in range(1,len(P)):
        dx,dy=P[i]-Q[-1]
        ang=abs((math.degrees(math.atan2(dy,dx)) % 180.0))
        if min(abs(ang-0),abs(ang-180))<snap_deg:
            Q.append([Q[-1][0]+dx, Q[-1][1]])
        elif abs(ang-90)<snap_deg:
            Q.append([Q[-1][0], Q[-1][1]+dy])
        else:
            Q.append(P[i])
    return [(float(x),float(y)) for x,y in Q]

def load_uv(stem):
    cands=list(HNET.glob(stem+'*.json'))
    for cj in cands:
        try:
            d=json.loads(cj.read_text(encoding='utf-8'))
            if isinstance(d.get('uv'), list) and len(d['uv'])>3:
                return d['uv']
        except: pass
    return None

def uv_to_floor_xy(uv):
    by_u={}
    for p in uv:
        if not (isinstance(p,(list,tuple)) and len(p)>=2): continue
        u,v=float(p[0]), float(p[1])
        by_u.setdefault(u, []).append(v)
    pts=[]
    for u,vs in sorted(by_u.items()):
        v_floor=max(vs)                  # podlaha
        theta = u*2.0*math.pi            # azimut
        phi   = (v_floor-0.5)*math.pi    # vert. úhel od horizontu
        t = math.tan(-phi)
        if abs(t)<1e-3: 
            continue
        r = CAM_HEIGHT_M / t
        if r<=0 or r>30:                 # sanity
            continue
        x = r*math.sin(theta)
        y = r*math.cos(theta)
        pts.append((x,y))
    if len(pts)<3: return None
    pts.append(pts[0])
    pts = douglas_peucker(pts, SIMPLIFY_EPS)
    pts = orthogonalize(pts)
    return pts

def orb_inliers(a, b):
    img1=cv2.imread(str(a)); img2=cv2.imread(str(b))
    if img1 is None or img2 is None: return 0
    img1=cv2.resize(img1,(800,400)); img2=cv2.resize(img2,(800,400))
    orb=cv2.ORB_create(3000)
    k1,d1=orb.detectAndCompute(img1,None)
    k2,d2=orb.detectAndCompute(img2,None)
    if d1 is None or d2 is None: return 0
    # FLANN pro ORB (LSH)
    index_params=dict(algorithm=6, table_number=6, key_size=12, multi_probe_level=1)
    search_params=dict(checks=50)
    flann=cv2.FlannBasedMatcher(index_params, search_params)
    matches=flann.knnMatch(np.uint8(d1), np.uint8(d2), k=2)
    good=[m for m,n in matches if n is not None and m.distance < 0.75*n.distance]
    if len(good) < 8: return 0
    src=np.float32([k1[m.queryIdx].pt for m in good]).reshape(-1,1,2)
    dst=np.float32([k2[m.trainIdx].pt for m in good]).reshape(-1,1,2)
    try:
        H, mask = cv2.findHomography(src, dst, cv2.RANSAC, 5.0)
    except cv2.error:
        return 0
    return int(mask.sum()) if mask is not None else 0

def edge_midpoints(poly):
    mids=[]
    for a,b in zip(poly, poly[1:]+poly[:1]):
        mids.append(((a[0]+b[0])/2, (a[1]+b[1])/2))
    return mids

# ---------- hlavní pipeline ----------
def main():
 pg","*.jpeg","*.png","*.JPG","*.JPEG","*.PNG"]
    panos = sorted(itertools.chain.from_iterable(IN_PANOS.glob(p) for p in pats), key=lambda p: p.name)
    if not panos:
        print("Nenalezeny žádné snímky v input/panos"); return

    # 1) polygon pro každou scénu
    name2poly={}
    for p in panos:
        uv = load_uv(p.stem)
        poly_m = uv_to_floor_xy(uv) if uv else None
        if not poly_m:
            poly_m=[(-0.8,-0.8),(0.8,-0.8),(0.8,0.8),(-0.8,0.8)]
        name2poly[p.name] = [(x*PPM, y*PPM) for (x,y) in poly_m]

    # 2) graf sousednosti z ORB inliers
    G = nx.Graph()
    for p in panos: G.add_node(p.name)
    for i in range(len(panos)):
        for j in range(i+1,len(panos)):
            a,b = panos[i], panos[j]
            inl = orb_inliers(a,b)
            if inl >= SIM_THRESH:
                # silnější hrana = kratší pružina (edge_weight)
                G.add_edge(a.name, b.name, weight=float(inl))

    # 3) layout (vážený spring); bez hran padnou uzly kolem nuly
    # převrátíme váhu na délku: vyšší inliers -> kratší cílová délka
    pos = nx.spring_layout(
        G,
        k=EDGE_LEN/PPM if len(G)>1 else 1.0,   # základní rozteč
        weight='weight',
        iterations=300,
        seed=SEED,
        scale=EDGE_LEN*2
    )

    # fallback: izolované uzly rozprostřít do kruhu
    if len(pos) < len(panos):
        iso = [p.name for p in panos if p.name not in pos]
        R = EDGE_LEN*1.2
        for t, nm in enumerate(iso):
            ang = 2*math.pi*t/max(1,len(iso))
            pos[nm] = (R*math.cos(ang), R*math.sin(ang))

    # 4) sestav JSON (rooms + cameras + doors)
    rooms=[]; cams=[]; doors=[]
    name2off={}
    for nm, (x,y) in pos.items():
        off = [float(x+600), float(y+600)]  # posun do viditelné oblasti
        name2off[nm]=off

    for nm, poly in name2poly.items():
        off = name2off.get(nm, [600.0, 600.0])
        rooms.append({"name": nm, "polygon": poly, "offset": off})
        cams.append({"name": nm, "x": off[0], "y": off[1], "theta": 0.0})

    # dveře jen mezi uzly, které mají hranu v grafu
    for a,b,data in G.edges(data=True):
        A = name2poly[a]; B = name2poly[b]
        Am = edge_midpoints(A); Bm = edge_midpoints(B)
        best=None; dmin=1e12
        for pa in Am:
            for pb in Bm:
                d=(pa[0]-pb[0])**2 + (pa[1]-pb[1])**2
                if d<dmin: dmin=d; best=((pa[0]+pb[0])/2, (pa[1]+pb[1])/2)
        if best:
            # umístíme do světových souřadnic (přičti offset jedné z místností)
            off = name2off[a]
            doors.append({"between":[a,b], off[0], best[1]+off[1]]})

    out = {"rooms": rooms, "cameras": cams, "doors": doors}
    (OUT/'floorplan.json').write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"OK -> {OUT/'floorplan.json'} | rooms:{len(rooms)} edges:{G.number_of_edges()} doors:{len(doors)}")

if __name__ == "__main__":
    main()
