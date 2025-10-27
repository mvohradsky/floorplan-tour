import json, math, itertools
from pathlib import Path
import numpy as np
import cv2
import networkx as nx

ROOT = Path('~/floorplan-tour').expanduser()
IN_PANOS = ROOT/'input/panos'
HNET = ROOT/'output/hnet'
OUT = ROOT/'output'
OUT.mkdir(parents=True, exist_ok=True)

CAM_HEIGHT_M = 1.6
PPM = 120.0
SIMPLIFY_EPS = 0.1
SNAP_DEG = 8.0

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

def orthogonalize(poly,snap_deg=SNAP_DEG):
    P=np.array(poly,float); Q=[P[0]]
    for i in range(1,len(P)):
        dx,dy=P[i]-Q[-1]
        ang=math.degrees(math.atan2(dy,dx))%180.0
        if min(abs(ang-0),abs(ang-180))<snap_deg:
            Q.append([Q[-1][0]+dx,Q[-1][1]])
        elif abs(ang-90)<snap_deg:
            Q.append([Q[-1][0],Q[-1][1]+dy])
        else:
            Q.append(P[i])
    return [(float(x),float(y)) for x,y in Q]

def load_uv(stem):
    cands=list(HNET.glob(stem+"*.json"))
    for cj in cands:
        try:
            d=json.loads(cj.read_text(encoding='utf-8'))
            uv=d.get("uv")
            if isinstance(uv,list) and len(uv)>3: return uv
        except: pass
    return None

def uv_to_floor_xy(uv):
    by_u={}
    for p in uv:
        if not (isinstance(p,(list,tuple)) and len(p)>=2): continue
        u,v=float(p[0]),float(p[1])
        by_u.setdefault(u,[]).append(v)
    pts=[]
    for u,vs in sorted(by_u.items()):
        v_floor=max(vs)
        theta=u*2.0*math.pi
        phi=(v_floor-0.5)*math.pi
        if -1e-3<math.tan(-phi)<1e-3: continue
        r=CAM_HEIGHT_M/math.tan(-phi)
        if r<=0 or r>30: continue
        x=r*math.sin(theta)
        y=r*math.cos(theta)
        pts.append((x,y))
    if len(pts)<3: return None
    pts.append(pts[0])
    pts=douglas_peucker(pts,SIMPLIFY_EPS)
    pts=orthogonalize(pts)
    return pts

def hist_similarity(a,b):
    img1=cv2.imread(str(a)); img2=cv2.imread(str(b))
    if img1 is None or img2 is None: return 0.0
    img1=cv2.resize(img1,(128,128)); img2=cv2.resize(img2,(128,128))
    h1=cv2.calcHist([img1],[0,1,2],None,[8,8,8],[0,256,0,256,0,256])
    h2=cv2.calcHist([img2],[0,1,2],None,[8,8,8],[0,256,0,256,0,256])
    cv2.normalize(h1,h1); cv2.normalize(h2,h2)
    return cv2.compareHist(h1,h2,cv2.HISTCMP_CORREL)

def build_layout(files):
    G=nx.Graph()
    for i,f in enumerate(files):
        G.add_node(f.name)
    # podobnost -> hrany
    for i in range(len(files)):
        for j in range(i+1,len(files)):
            s=hist_similarity(files[i],files[j])
            if s>0.8:  # silná podobnost = spojení (např. přilehlé dveře)
                G.add_edge(files[i].name,files[j].name,weight=1.0)
    pos=nx.spring_layout(G,scale=500.0,iterations=200)
    return {n:(float(x+300),float(y+300)) for n,(x,y) in pos.items()}

def main():
    pats=["*.jpg","*.jpeg","*.png","*.JPG","*.JPEG","*.PNG"]
    panos=sorted(itertools.chain.from_iterable(IN_PANOS.glob(p) for p in pats),key=lambda p:p.name)
    if not panos:
        print("Žádné snímky"); return

    layout=build_layout(panos)
    rooms=[]; cams=[]
    for p in panos:
        uv=load_uv(p.stem)
        poly_m=uv_to_floor_xy(uv) if uv else None
        if not poly_m:
            poly_m=[(-0.5,-0.5),(0.5,-0.5),(0.5,0.5),(-0.5,0.5)]
        poly_px=[(x*PPM,y*PPM) for x,y in poly_m]
        cx,cy=layout.get(p.name,(300,300))
        rooms.append({"name":p.name,"polygon":poly_px,"offset":[cx,cy]})
        cams.append({"name":p.name,"x":cx,"y":cy,"theta":0.0})

    out={"rooms":rooms,"cameras":cams}
    (OUT/'floorplan.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    print("OK ->", OUT/'floorplan.json', f"| {len(cams)} scén")
