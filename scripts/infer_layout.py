import json, subprocess, tempfile, os, glob
from pathlib import Path

INPUT = Path("input/panos")
OUT = Path("output"); OUT.mkdir(parents=True, exist_ok=True)
MODELS = Path("models/horizonnet")

def run_horizonnet(img_path: Path, out_json: Path):
    """
    Očekává, že v MODELS je infer skript HorizonNetu s CLI:
    python infer.py --img <path> --weights horizonnet.pth --out <json>
    Pokud máš jiný interface, uprav řádek níže.
    """
    cmd = [
        "python", str(MODELS/"infer.py"),
        "--img", str(img_path),
        "--weights", str(MODELS/"horizonnet.pth"),
        "--out", str(out_json)
    ]
    subprocess.run(cmd, check=True)

def main():
    results = []
    for img in sorted(glob.glob(str(INPUT/"*.jpg")) + glob.glob(str(INPUT/"*.png"))):
        img_path = Path(img)
        base = img_path.stem
        out_json = OUT/f"{base}.layout.json"
        run_horizonnet(img_path, out_json)
        # očekáváme JSON se seznamem 2D bodů v equirect (např. u,v nebo lon,lat)
        with open(out_json, "r", encoding="utf-8") as f:
            layout = json.load(f)
        results.append({"image": img_path.name, "layout": layout})
    with open(OUT/"layouts_all.json", "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    main()
