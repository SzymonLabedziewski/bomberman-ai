#!/usr/bin/env bash
# Trening czystej polityki Q (Faza 4) — kierunkowe cechy encode_state, kick_score, knockback, anty-looping.
# Uruchom w osobnym terminalu Linux / WSL:
#   cd /mnt/c/Users/DELL/Documents/Bomberman && bash docs/train_pure_q.sh
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -f ".venv/bin/activate" ]; then
  source .venv/bin/activate
fi

WORKERS="${WORKERS:-$(nproc)}"
EP_NO_PHYS="${EP_NO_PHYS:-15000}"
EP_PHYS="${EP_PHYS:-20000}"

echo "=================================================================="
echo " Start treningu Q-Learning (AI) | rdzenie (workers): ${WORKERS}"
echo "=================================================================="

echo "=== 1/2: q_pure.json (bez fizyki, ${EP_NO_PHYS} epizodów, vs MonteCarlo + self-play) ==="
python -m bomberman train \
  --episodes "${EP_NO_PHYS}" \
  --workers "${WORKERS}" \
  --opponent montecarlo \
  --out bomberman/ai/models/q_pure.json

echo "=== 2/2: q_pure_physics.json (fizyka: kopanie + odrzut bez przeszkód, ${EP_PHYS} epizodów, vs MonteCarlo + self-play) ==="
python -m bomberman train \
  --episodes "${EP_PHYS}" \
  --workers "${WORKERS}" \
  --opponent montecarlo \
  --physics --no-obstacles \
  --out bomberman/ai/models/q_pure_physics.json

echo "=================================================================="
echo " Gotowe! Modele zapisane w: bomberman/ai/models/q_pure*.json"
echo " Metadane treningu:         bomberman/ai/models/*.train.meta.json"
echo " Ledger kosztów energii:    results/ai_cost_ledger.json"
echo "=================================================================="
