import json, math, itertools
from pathlib import Path
import numpy as np

ROOT = Path('~/floorplan-tour').expanduser()
IN_PANOS = ROOT/'input/panos'
HNET = ROOT/'output/hnet'
OUT = ROOT/'output'
OUT.mkdir(parents=True, exist_ok=True)

CAM_HEIGHT_M = 1.60   # výška kamery (m) – můžeš doladit 1.5–1.7
PPM = 120.0           # px/metr
R_MIN, R_MAX = 0.3, 20.0  # sanity filtr vzdáleností (m)
ORTHO_SNAP_DEG = 10.0

def load_hnet(stem):
    # vezme první odpovídající JSON z output/hnet
    for cj in HNET.glob(stem + "*.json"):
        try:
            d = json.loads(cj.read_text(encoding='utf-8'))
            uv = d.get("uv")
            z0 = d.get("z0"); z1 = d.get("z1")
            if isinstance(uv, list) and len(uv) >= 3:
                return {"uv": uv, "z0": z0, "z1": z1}
        except Exception:
            pass
    return None

def group_by_u(uv):
    """seskupí v hodnoty podle stejného u a vrátí list (u, v_floor)"""
    by = {}
    for p in uv:
        if not (isinstance(p,(list,tuple)) and len(p)>=2): continue
        u=float(p[0]); v=float(p[1])
        by.setdefault(u, []).append(v)
    pairs = []
    for u, vs in by.items():
        v_floor = max(vs)  # spodní průsečík = podlaha
        pairs.append((u, v_floor))
    pairs.sort(key=lambda t: t[0])
    return pairs

def uv_pair_to_rtheta(u, v):
    theta = u * 2.0 * math.pi                  # azimut
    phi   = (v - 0.5) * math.pi                # vertikální odchylka od horizontu
    t = math.tan(-phi)
    if abs(t) < 1e-3: 
        return None
    r = CAM_HEIGHT_M / t                        # vzdálenost k patě stěny (m)
    if not (R_MIN <= r <= R_MAX):
        return None
    return (r, theta)

def unwrap_angles(a):
    """cirkulární rozvinutí na rostoucí posloupnost (kvůli derivaci/segmentaci)"""
    arr = np.unwrap(np.array(a))
    return arr

def estimate_global_yaw(thetas):
    """najdi globální otočení tak, aby hlavní směry padly na 0/90°."""
    # převeď na mod 90° a hledej maximum histogramu
    ang = (np.array(thetas) * 180.0 / math.pi) % 90.0
    hist, edges = np.histogram(ang, bins=90, range=(0,90))
    bin_center = (edges[:-1] + edges[1:]) / 2
    yaw = bin_center[hist.argmax()]            # stupně
    return -yaw * math.pi / 180.0              # otočíme o -yaw

def line_from_sample(r, theta):
    """
    Z paprsku (r,theta) odvodíme podpůrnou přímku stěny.
    Pokud stěna leží v azimutu ~theta_w, tak paprsek v úhlu theta protíná stěnu tak,
    že kolmá vzdálenost ρ a normálový směr α splní r = ρ / cos(theta - α).
    => z více vzorků s podobným theta odhadneme α a ρ LSQ fittem.
    Tady použijeme zjednodušení: α ≈ round(theta na 0/90°), ρ = r * cos(theta - α).
    """
    return r, theta

def fit_walls(rs, thetas):
    """Seskup theta do dvou ortogonálních směrů a odhadni linie stěn (ρ, α)."""
    if len(rs) < 4:
        return []
    thetas_u = np.unwrap(np.array(thetas))
    yaw = estimate_global_yaw(thetas_u)
    th_rot = thetas_u + yaw

    A_idx, B_idx = [], []
    for i, t in enumerate(th_rot):
        deg = (t * 180.0 / math.pi) % 180.0
        if min(abs(deg-0), abs(deg-180)) <= ORTHO_SNAP_DEG:
            A_idx.append(i)
        elif min(abs(deg-90), abs(deg-270)) <= ORTHO_SNAP_DEG:
            B_idx.append(i)

    walls = []

    def add_pair(alpha_deg, idxs):
        if len(idxs) < 2:
            return
        alpha = (alpha_deg * math.pi / 180.0) - yaw
        proj = [rs[i] * math.cos(thetas[i] - alpha) for i in idxs]
        lo, hi = np.percentile(proj, 20), np.percentile(proj, 80)
        walls.append((float(lo), alpha))
        walls.append((float(hi), alpha))

    add_pair(0.0, A_idx)
    add_pair(90.0, B_idx)

    return walls

def intersect_lines(l1, l2):
    """průsečík dvou přímek v normálové formě:  x*cosα + y*sinα = ρ"""
    rho1, a1 = l1; rho2, a2 = l2
    c1, s1 = math.cos(a1), math.sin(a1)
    c2, s2 = math.cos(a2), math.sin(a2)
    det = c1*s2 - s1*c2
    if abs(det) < 1e-6:
        return None
    x = (rho1*s2 - s1*rho2)/det
    y = (-rho1*c2 + c1*rho2)/det
    return (x, y)


def polygon_from_walls(walls):
    """
    walls: list (rho, alpha) – očekáváme dvě ortogonální orientace (0/90°).
    Vrátí ortogonální polygon (typicky obdélník) z průsečíků krajních dvojic stěn.
    """
    if not walls or len(walls) < 2:
        return None

    # Rozdělení stěn na dvě orientace: ~0/180° a ~90/270°
    def ang_deg(a): 
        return (a*180.0/math.pi) % 180.0

    A = [w for w in walls if min(abs(ang_deg(w[1])-0),   abs(ang_deg(w[1])-180)) < 30.0]
    B = [w for w in walls if min(abs(ang_deg(w[1])-90),  abs(ang_deg(w[1])-270)) < 30.0]

    pts = []

    # Vyber krajní (min/max rho) pro každou orientaci
    if len(A) >= 2: 
        A_sorted = sorted(A, key=lambda w: w[0])
        A0, A1 = A_sorted[0], A_sorted[-1]
    else:
        A0 = A1 = None

    if len(B) >= 2:
        B_sorted = sorted(B, key=lambda w: w[0])
        B0, B1 = B_sorted[0], B_sorted[-1]
    else:
        B0 = B1 = None

    def intersect_lines(l1, l2):
        rho1, a1 = l1; rho2, a2 = l2
        c1, s1 = math.cos(a1), math.sin(a1)
        c2, s2 = math.cos(a2), math.sin(a2)
        det = c1*s2 - s1*c2
        if abs(det) < 1e-6:
            return None
        x = (rho1*s2 - s1*rho2)/det
        y = (-rho1*c2 + c1*rho2)/det
        return (x, y)

    # Když máme 2×A a 2×B, slož klasický obdélník
    if A0 and A1 and B0 and B1:
        for l,r in [(A0,B0),(B0,A1),(A1,B1),(B1,A0)]:
            P = intersect_lines(l,r)
            if P: pts.append(P)
        if len(pts) >= 3:
            # Seřaď body kolem středu
            pts_np = np.array(pts, float)
            c = pts_np.mean(axis=0)
            ang = np.arctan2(pts_np[:,1]-c[1], pts_np[:,0]-c[0])
            order = np.argsort(ang)
            return [(float(pts_np[i,0]), float(pts_np[i,1])) for i in order]

    # Fallback: průsečíky všech dvojic → konvexní pořadí
    for i in range(len(walls)):
        for j in range(i+1,len(walls)):
            P = intersect_lines(walls[i], walls[j])
            if P: pts.append(P)
    if len(pts) < 3:
        return None
    pts_np = np.array(pts, float)
    c = pts_np.mean(axis=0)
    ang = np.arctan2(pts_np[:,1]-c[1], pts_np[:,0]-c[0])
    order = np.argsort(ang)
    return [(float(pts_np[i,0]), float(pts_np[i,1])) for i in order]

def process_one(stem):
    data = load_hnet(stem)
    if not data: 
        return None
    uv = data["uv"]
    pairs = group_by_u(uv)
    rs, thetas = [], []
    for u, v in pairs:
        rt = uv_pair_to_rtheta(u, v)
        if rt:
            r, t = rt
            rs.append(r); thetas.append(t)
    if len(rs) < 4:
        return None
    walls = fit_walls(rs, thetas)
    poly_m = polygon_from_walls(walls) if walls else None
    if not poly_m:
        # nouzově vrátíme malý čtverec
        poly_m = [(-1.0,-1.0),(1.0,-1.0),(1.0,1.0),(-1.0,1.0)]
    # metry -> px
    poly_px = [(x*PPM, y*PPM) for (x,y) in poly_m]
    return poly_px

def main():
    pats = ["*.jpg","*.jpeg","*.png","*.JPG","*.JPEG","*.PNG"]
    panos = sorted(itertools.chain.from_iterable(IN_PANOS.glob(p) for p in pats), key=lambda p: p.name)
    rooms=[]; cams=[]
    # jednoduché rozmístění po mřížce (než děláme sofistikovaný graf-layout)
    GRID_COLS, CELL = 3, 600
    for idx, p in enumerate(panos):
        poly = process_one(p.stem)
        cx = 400 + (idx % GRID_COLS)*CELL
        cy = 400 + (idx // GRID_COLS)*CELL
        rooms.append({"name": p.name, "polygon": poly, "offset":[cx, cy]})
        cams.append({"name": p.name, "x": cx, "y": cy, "theta": 0.0})
    out = {"rooms": rooms, "cameras": cams}
    (OUT/'floorplan.json').write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
    print("OK ->", OUT/'floorplan.json', f"({len(cams)} scén)")
if __name__ == "__main__":
    main()
    # auto-render debug náhledů
    try:
        import subprocess
        subprocess.run(["python","scripts/vis_debug_rooms.py"], check=False)
    except Exception:
        pass

