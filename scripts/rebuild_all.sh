#!/usr/bin/env bash
set -euo pipefail

# --- Najdi cesty ---
SCRIPT_DIR="$(cd -- "$(dirname "${BASH_SOURCE[0]}")" &>/dev/null && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
VENV_DIR="$ROOT_DIR/.venv"

echo "🔹 ROOT_DIR: $ROOT_DIR"

# --- Aktivuj / vytvoř venv ---
if [[ -z "${VIRTUAL_ENV:-}" ]]; then
  if [[ -f "$VENV_DIR/bin/activate" ]]; then
    echo "🔹 Aktivace virtuálního prostředí z $VENV_DIR"
    # shellcheck disable=SC1090
    source "$VENV_DIR/bin/activate"
  else
    echo "🔹 Venv nenalezen, zakládám v $VENV_DIR"
    python3 -m venv "$VENV_DIR"
    # shellcheck disable=SC1090
    source "$VENV_DIR/bin/activate"
    pip install --upgrade pip
    # pokud máš requirements.txt, odkomentuj:
    # pip install -r "$ROOT_DIR/requirements.txt"
  fi
else
  echo "🔹 Venv je už aktivní: $VIRTUAL_ENV"
fi

INPUT_DIR="$ROOT_DIR/input/panos"
HNET_DIR="$ROOT_DIR/output/hnet"

mkdir -p "$HNET_DIR"

# --- Detekuj glob pro obrázky (.JPG / .jpg / .jpeg) ---
shopt -s nullglob
GLOBS=("$INPUT_DIR"/*.JPG "$INPUT_DIR"/*.jpg "$INPUT_DIR"/*.jpeg "$INPUT_DIR"/*.JPEG)
if (( ${#GLOBS[@]} == 0 )); then
  echo "❗ Nebyly nalezeny žádné 360 fotky v $INPUT_DIR (JPG/jpg/jpeg)."
  exit 1
fi
IMG_GLOB="${GLOBS[0]}"
echo "🔹 Použiji IMG_GLOB: $IMG_GLOB"

# --- HorizonNet inference (CPU) ---
echo "🔹 Spouštím HorizonNet inference (bez CUDA)…"
python "$ROOT_DIR/HorizonNet/inference.py" \
  --pth "$ROOT_DIR/models/horizonnet/horizonnet.pth" \
  --img_glob "$IMG_GLOB" \
  --output_dir "$HNET_DIR" \
  --no_cuda

# --- Půdorys ---
echo "🔹 Generuji půdorys (Manhattan)…"
python "$ROOT_DIR/scripts/build_floorplan_manhattan.py"

# --- Web ---
echo "🔹 Generuji web…"
python "$ROOT_DIR/scripts/generate_web.py"

echo "✅ Hotovo! Otevři: $ROOT_DIR/output/web/index.html (nebo spusť server: cd output && python -m http.server 8000)"
