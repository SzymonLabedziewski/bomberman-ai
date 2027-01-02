#!/usr/bin/env bash
# ==============================================================================
# Skrypt dogrywający WYŁĄCZNIE nowe eksperymenty z ruchomymi przeszkodami:
#   - E1_obs: bez fizyki (kopania/odrzutu) + ruchome przeszkody
#   - E2_obs: z fizyką (kopanie + odrzut) + ruchome przeszkody
#   - E5:     500 sytuacji ucieczki we wszystkich 4 wariantach środowiska
#
# NIE usuwa już policzonych wyników E1.csv, E2.csv ani E4.csv!
# Po zakończeniu od razu uruchamia `python -m bomberman analyze`, tworząc pełne
# zestawienia i wykresy:
#   - (bez fizyki, bez przeszkód) vs (bez fizyki + ruchome przeszkody)
#   - (z fizyką, bez przeszkód)   vs (z fizyką + ruchome przeszkody)
#   - pełne porównanie 4-wariantowe (macierz 2x2)
#
# Uruchomienie w terminalu Linux / WSL:
#   cd "$(dirname "$0")/.."
#   bash docs/run_obstacles_experiments.sh
# ==============================================================================

set -euo pipefail
cd "$(dirname "$0")/.."

if [ -f ".venv/bin/activate" ]; then
  source .venv/bin/activate
fi

WORKERS="${WORKERS:-$(nproc)}"
SCALE="${SCALE:-1.0}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --scale)
      if [[ $# -lt 2 || -z "$2" || "$2" == --* ]]; then
        echo "Błąd: opcja --scale wymaga wartości <float>." >&2
        exit 1
      fi
      SCALE="$2"
      shift 2
      ;;
    --workers)
      if [[ $# -lt 2 || -z "$2" || "$2" == --* ]]; then
        echo "Błąd: opcja --workers wymaga wartości <int>." >&2
        exit 1
      fi
      WORKERS="$2"
      shift 2
      ;;
    *)
      echo "Nieznana opcja: $1 (dostępne: --scale <float> --workers <int>)" >&2
      exit 1
      ;;
  esac
done

mkdir -p results results/plots
LOG_FILE="results/benchmark_obstacles.log"

log() {
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" | tee -a "${LOG_FILE}"
}

log "========================================================================"
log " START EKSPERYMENTÓW Z RUCHOMYMI PRZESZKODAMI (E1_obs, E2_obs, E5)"
log " Procesy robocze (workers): ${WORKERS} | Skala: ${SCALE}"
log " (Istniejące pliki E1.csv, E2.csv, E4.csv zostają zachowane do porównań)"
log "========================================================================"

T_START=$(date +%s)

for EXP_CFG in configs/experiments/E1_obs.json configs/experiments/E2_obs.json configs/experiments/E5.json; do
  log " -> Uruchamianie ${EXP_CFG} (workers=${WORKERS}, scale=${SCALE})..."
  T_E0=$(date +%s)
  python -m bomberman experiment "${EXP_CFG}" --workers "${WORKERS}" --scale "${SCALE}" --out results 2>&1 | tee -a "${LOG_FILE}"
  T_E1=$(date +%s)
  log " -> Zakończono ${EXP_CFG} w $((T_E1 - T_E0)) s."
done

log "------------------------------------------------------------------------"
log " Generowanie wykresów i tabel porównawczych (E1 vs E1_obs, E2 vs E2_obs, 4 warianty)"
log "------------------------------------------------------------------------"
python -m bomberman analyze --out results 2>&1 | tee -a "${LOG_FILE}"

T_END=$(date +%s)
log "========================================================================"
log " ZAKOŃCZONO W $((T_END - T_START)) s ($(((T_END - T_START) / 60)) min)"
log " Nowe pliki CSV:      results/E1_obs.csv, results/E2_obs.csv, results/E5.csv"
log " Tabele porównawcze:  results/tables.md"
log " Nowe wykresy PNG:    results/plots/E1_vs_E1_obs_*.png, E2_vs_E2_obs_*.png, all4_variants_*.png"
log "========================================================================"
