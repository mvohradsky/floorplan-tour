#!/usr/bin/env bash
set -euo pipefail
mkdir -p models/horizonnet
cd models/horizonnet

# Sem si doplň konkrétní URL modelu (drive, release apod.)
# Příklad (fiktivní URL):
# curl -L -o horizonnet.pth "https://example.com/horizonnet.pth"

echo "👉 Doplň URL ke stažení váhy HorizonNetu do scripts/download_weights.sh"
