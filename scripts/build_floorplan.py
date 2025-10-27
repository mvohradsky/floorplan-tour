import json, math
from pathlib import Path
import svgwrite
from shapely.geometry import Polygon

OUT = Path("output")
SCENES = OUT/"scenes"; SCENES.mkdir(parents=True, exist_ok=True)

W,H = 1600, 1000  # rozměr výsledného SVG
SCALE = 1.0       # měřítko (doladíš dle prostoru)

def normalize_poly(layout):
    # očekává layout["floor_polygon"] jako list bodů v projekci do 2D (x,y v metrech nebo relativně)
    # Pokud máš rohy jen v panoramatické sféře, udělej rychlou aproximaci projekcí => TODO/už hotovo v tvém infer.py
    pts = [(p[0], p[1]) for p in layout["floor_polygon"]]
    return Polygon(pts)

def main():
    with open(OUT/"layouts_all.json", "r", encoding="utf-8") as f:
        entries = json.load(f)

    # TODO: pokud existuje input/poses.csv, přepiš pozice z něj (viz pose_import.py)
    floor = {"rooms": [], "cameras": []}
    x_cursor, y_cursor = 100, 100
    step = 300  # jednoduché rozmístění vedle sebe (doladíš ručně nebo CSV z pose_importu)

    for e in entries:
        name = e["image"]
        layout = e["layout"]
        poly = normalize_poly(layout)
        cx, cy = poly.centroid.x, poly.centroid.y

        # jednoduché položení na plátno:
        floor["rooms"].append({
            "name": name,
            "polygon": list(poly.exterior.coords),
            "offset": [x_cursor, y_cursor]
        })
        floor["cameras"].append({
            "name": name,
            "x": x_cursor,
            "y": y_cursor,
            "theta": 0.0
        })
        x_cursor += step
        if x_cursor > (W-200):
            x_cursor = 100; y_cursor += step

    # SVG vykreslení
    dwg = svgwrite.Drawing(str(OUT/"floorplan.svg"), size=(W,H))
    for r in floor["rooms"]:
        pts = [ (x*SCALE + r["offset"][0], y*SCALE + r["offset"][1]) for (x,y) in r["polygon"] ]
        dwg.add(dwg.polygon(points=pts, fill="none", stroke="black", stroke_width=2))
    for c in floor["cameras"]:
        dwg.add(dwg.circle(center=(c["x"], c["y"]), r=6, fill="red"))
    dwg.save()

    with open(OUT/"floorplan.json", "w", encoding="utf-8") as f:
        json.dump(floor, f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    main()
