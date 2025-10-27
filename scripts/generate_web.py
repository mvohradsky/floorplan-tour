# scripts/generate_web.py
import shutil
import glob
import itertools
from pathlib import Path

IN = Path("input/panos")
OUT = Path("output/web"); OUT.mkdir(parents=True, exist_ok=True)
SCENES = Path("output/scenes"); SCENES.mkdir(parents=True, exist_ok=True)
TPL = Path("templates")

def main():
    # zkopíruj panoramata (case-insensitive přípony)
    patterns = ["*.jpg", "*.jpeg", "*.png", "*.JPG", "*.JPEG", "*.PNG"]
    files = itertools.chain.from_iterable(glob.glob(str(IN / p)) for p in patterns)
    for p in files:
        shutil.copy(p, SCENES / Path(p).name)

    # šablony
    for f in ["index.html", "app.js", "style.css"]:
        shutil.copy(TPL / f, OUT / f)

    print("Web vygenerován do output/web/")

if __name__ == "__main__":
    main()
