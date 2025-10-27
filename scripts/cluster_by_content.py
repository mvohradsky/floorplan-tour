import os, json, math, itertools
from pathlib import Path
import numpy as np
import cv2
import torch
import torch.nn as nn
from torchvision import models, transforms
from PIL import Image
from sklearn.cluster import AgglomerativeClustering

ROOT = Path('~/floorplan-tour').expanduser()
PANOS_IN = ROOT/'input/panos'
HNET = ROOT/'output/hnet'
OUT = ROOT/'output'
OUT.mkdir(parents=True, exist_ok=True)

# --- image encoder (ResNet18, 512-D embedding) ---
device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
model = models.resnet18(weights=models.ResNet18_Weights.DEFAULT)
model.fc = nn.Identity()
model.eval().to(device)

pre = transforms.Compose([
  transforms.Resize(256),
  transforms.CenterCrop(224),
  transforms.ToTensor(),
  transforms.Normalize(mean=[0.485,0.456,0.406], std=[0.229,0.224,0.225]),
])

def embed(path):
    img = Image.open(path).convert('RGB')
    with torch.no_grad():
        x = pre(img).unsqueeze(0).to(device)
        v = model(x).cpu().numpy()[0]
    v = v / (np.linalg.norm(v) + 1e-9)
    return v

# ORB verifikace (hrubě – zda se dvě fotky „vidí“)
def orb_match_ok(a, b, min_inliers=10):
    img1 = cv2.imread(str(a)); img2 = cv2.imread(str(b))
    if img1 is None or img2 is None: return False
    orb = cv2.ORB_create(2000)
    k1, d1 = orb.detectAndCompute(img1, None)
    k2, d2 = orb.detectAndCompute(img2, None)
    if d1 is None or d2 is None: return False
    bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=False)
    matches = bf.knnMatch(d1, d2, k=2)
    good = [m for m,n in matches if m.distance < 0.75*(n.distance if n else 1e9)]
    if len(good) < min_inliers: return False
    src = np.float32([k1[m.queryIdx].pt for m in good]).reshape(-1,1,2)
    dst = np.float32([k2[m.trainIdx].pt for m in good]).reshape(-1,1,2)
    try:
        H, mask = cv2.findHomography(src, dst, cv2.RANSAC, 5.0)
    except cv2.error:
        return False
    return mask is not None and mask.sum() >= min_inliers

def main():
    pats = ["*.jpg","*.jpeg","*.png","*.JPG","*.JPEG","*.PNG"]
    files = list(itertools.chain.from_iterable(PANOS_IN.glob(p) for p in pats))
    files = sorted(files, key=lambda p: p.name)
    if not files:
        print("Nenalezeny panos v input/panos"); return

    # embeddings
    emb = np.stack([embed(f) for f in files], 0)

    # hierarchický clustering s prahovanou vzdáleností (cosine → euclid na norm. vektorech)
    # threshold ~ 0.6–0.8 (menší = přísnější)
    clustering = AgglomerativeClustering(
        n_clusters=None, distance_threshold=0.8, metric='euclidean', linkage='average'
    )
    labels = clustering.fit_predict(emb)

    groups = {}
    for f, lab in zip(files, labels):
        groups.setdefault(int(lab), []).append(f)

    # volitelná verifikace v rámci clusteru (vyhodí zjevné outliery)
    refined = {}
    unplaced = []
    for gid, lst in groups.items():
        core = [lst[0]]
        kept = [lst[0]]
        for f in lst[1:]:
            ok = any(orb_match_ok(f, ref) for ref in core[:3])  # stačí shoda s některým ze 3 „seedů“
            if ok:
                kept.append(f)
            else:
                unplaced.append(f.name)
        if kept:
            refined[gid] = kept

    # výstup
    out = {"clusters": {int(k): [p.name for p in v] for k,v in refined.items()},
           "unplaced": unplaced}
    (OUT/"clusters.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
    print("OK ->", OUT/"clusters.json", "| clusters:", len(refined), "| unplaced:", len(unplaced))

if __name__ == "__main__":
    main()
