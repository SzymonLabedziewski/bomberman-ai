#!/usr/bin/env bash
# ==============================================================================
# Pełny skrypt Linux / WSL:
#   1. Trening modeli Q-Learning (AI) vs MonteCarlo + self-play
#      (bez fizyki oraz z fizyką: kopanie + odrzut, bez ruchomych przeszkód).
#   2. Turniej każdy z każdym (E1 bez fizyki + E2 z fizyką), 5 botów,
#      domyślnie ~200 gier/parę, max_ticks=200, losowe ziarna map.
#   3. Eksperymenty E4 (siatka K, D) i E5 (ucieczka).
#   4. Wykresy PNG, tables.md, summary.json, analiza Break-Even.
#
# WAŻNE: jeśli trening już się udał, uruchamiaj z --skip-train
# (sam turniej na i7-6600U 4 wątki: zwykle ~45–90 min).
#
# Użycie w terminalu Linux / WSL:
#   cd /mnt/c/Users/DELL/Documents/Bomberman
#   bash docs/run_full_benchmark.sh --skip-train
#
# Opcje:
#   bash docs/run_full_benchmark.sh --skip-train      # pomiń trening (zalecane, gdy modele już są)
#   bash docs/run_full_benchmark.sh --only-train      # tylko trening Q-Learning
#   bash docs/run_full_benchmark.sh --scale 0.25      # szybki przebieg (~25% gier, ~15–25 min)
#   bash docs/run_full_benchmark.sh --workers 4       # liczba procesów
# ==============================================================================

set -euo pipefail
cd "$(dirname "$0")/.."

if [ -f ".venv/bin/activate" ]; then
  source .venv/bin/activate
fi

WORKERS="$(nproc)"
SCALE="1.0"
DO_TRAIN=1
DO_TOURNAMENT=1
EP_NO_PHYS="${EP_NO_PHYS:-15000}"
EP_PHYS="${EP_PHYS:-20000}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --skip-train)
      DO_TRAIN=0
      shift
      ;;
    --only-train)
      DO_TOURNAMENT=0
      shift
      ;;
    --scale)
      SCALE="$2"
      shift 2
      ;;
    --workers)
      WORKERS="$2"
      shift 2
      ;;
    *)
      echo "Nieznana opcja: $1"
      echo "Dostępne: --skip-train | --only-train | --scale <float> | --workers <int>"
      exit 1
      ;;
  esac
done

mkdir -p results results/plots results/replays
LOG_FILE="results/benchmark_run.log"

log() {
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" | tee -a "${LOG_FILE}"
}

log "========================================================================"
log " START PEŁNEGO BENCHMARKU BOMBERMAN AI (Linux / WSL)"
log " Procesy robocze (workers): ${WORKERS} (z $(nproc) dostępnych rdzeni)"
log " Skala eksperymentów:       ${SCALE} (1.0 = pełne E1/E2 z configs, zwykle ~200 gier/parę)"
log "========================================================================"

if command -v lscpu >/dev/null 2>&1; then
  lscpu | grep -E "Model name|CPU\(s\)|Thread|Core" | tee -a "${LOG_FILE}" || true
fi
if command -v free >/dev/null 2>&1; then
  free -h | tee -a "${LOG_FILE}" || true
fi

T_START=$(date +%s)

if [[ "${DO_TRAIN}" -eq 1 ]]; then
  log "------------------------------------------------------------------------"
  log " ETAP 1/3: Trening modeli Q-Learning (AI) na ${WORKERS} procesach"
  log "------------------------------------------------------------------------"
  T_TR0=$(date +%s)

  log " -> Trening modelu bez fizyki (q_pure.json, ${EP_NO_PHYS} epizodów vs MonteCarlo + self-play)..."
  python -m bomberman train \
    --episodes "${EP_NO_PHYS}" \
    --workers "${WORKERS}" \
    --opponent montecarlo \
    --out bomberman/ai/models/q_pure.json 2>&1 | tee -a "${LOG_FILE}"

  log " -> Trening modelu z fizyką: kopanie + odrzut, bez przeszkód (q_pure_physics.json, ${EP_PHYS} epizodów)..."
  python -m bomberman train \
    --episodes "${EP_PHYS}" \
    --workers "${WORKERS}" \
    --opponent montecarlo \
    --physics --no-obstacles \
    --out bomberman/ai/models/q_pure_physics.json 2>&1 | tee -a "${LOG_FILE}"

  T_TR1=$(date +%s)
  log " Etap 1 zakończony w $((T_TR1 - T_TR0)) s."
fi

if [[ "${DO_TOURNAMENT}" -eq 1 ]]; then
  log "------------------------------------------------------------------------"
  log " ETAP 2/3: Czyszczenie starych plików wynikowych i uruchamianie turniejów"
  log "------------------------------------------------------------------------"
  rm -f results/E1.csv results/E1_obs.csv results/E2.csv results/E2_obs.csv results/E3.csv results/E4.csv results/E5.csv results/E6.csv
  rm -f results/E1.meta.json results/E1_obs.meta.json results/E2.meta.json results/E2_obs.meta.json results/E3.meta.json results/E4.meta.json results/E5.meta.json results/E6.meta.json
  rm -f results/plots/*.png

  for EXP_CFG in configs/experiments/E1.json configs/experiments/E1_obs.json configs/experiments/E2.json configs/experiments/E2_obs.json configs/experiments/E4.json configs/experiments/E5.json; do
    log " -> Uruchamianie ${EXP_CFG} (workers=${WORKERS}, scale=${SCALE})..."
    T_E0=$(date +%s)
    python -m bomberman experiment "${EXP_CFG}" --workers "${WORKERS}" --scale "${SCALE}" --out results 2>&1 | tee -a "${LOG_FILE}"
    T_E1=$(date +%s)
    log " -> Zakończono ${EXP_CFG} w $((T_E1 - T_E0)) s."
  done

  log "------------------------------------------------------------------------"
  log " ETAP 3/3: Analiza statystyczna, wykresy PNG, tabele i analiza Break-Even"
  log "------------------------------------------------------------------------"
  python -m bomberman analyze --out results 2>&1 | tee -a "${LOG_FILE}"
fi

T_END=$(date +%s)
log "========================================================================"
log " ZAKOŃCZONO CAŁY PROCES W $((T_END - T_START)) s ($(((T_END - T_START) / 60)) min)"
log " Wyniki CSV:          results/E1.csv, E2.csv, E4.csv, E5.csv"
log " Tabele i zasoby:     results/tables.md"
log " Podsumowanie Godot:  results/summary.json"
log " Wykresy PNG:         results/plots/"
log " Log przebiegu:       ${LOG_FILE}"
log "========================================================================"
