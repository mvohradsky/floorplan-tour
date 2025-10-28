# floorplan-tour

Pipeline: 360° fotky → HorizonNet → (uv→půdorys) → Marzipano + SVG floorplan.

## Rychlý start
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt  # pokud máš soubor; jinak jednotlivé balíky

# (volitelně) stáhni váhy
./scripts/download_weights.sh

# inferuj HorizonNet → hnet JSON
# (tady použij svůj krok, který už máš)

# vygeneruj půdorys (v2)
python scripts/phys_floor_from_uv_v2.py

# udělej web
python scripts/generate_web.py
cd output && python -m http.server 8000
# http://127.0.0.1:8000/web/
