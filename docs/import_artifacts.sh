#!/usr/bin/env bash
# ==============================================================================
# Import / weryfikacja znaczących artefaktów projektu Bomberman AI.
#
# Po sklonowaniu repozytorium (albo po pullu z PR) ten skrypt:
#   1. aktywuje .venv i doinstalowuje requirements.txt (opcjonalnie),
#   2. sprawdza obecność modeli Q, CSV wyników, wykresów i dokumentacji,
#   3. opcjonalnie odtwarza tabele/wykresy z już wygenerowanych CSV (--analyze),
#   4. opcjonalnie dotrenowuje brakujące modele (--train-if-missing),
#   5. wypisuje inwentarz tego, co zostało wygenerowane w benchmarku.
#
# Użycie (Linux / WSL):
#   cd /ścieżka/do/Bomberman
#   bash docs/import_artifacts.sh
#   bash docs/import_artifacts.sh --setup --analyze
#   bash docs/import_artifacts.sh --train-if-missing --workers 4
#
# Opcje:
#   --setup              utwórz .venv (jeśli brak) i pip install -r requirements.txt
#   --analyze            python -m bomberman analyze  (tables.md, plots, summary.json)
#   --train-if-missing   wytrenuj q_pure*.json gdy ich nie ma
#   --test               uruchom pytest
#   --workers N          procesy treningu (domyślnie: nproc)
# ==============================================================================

set -euo pipefail
cd "$(dirname "$0")/.."

DO_SETUP=0
DO_ANALYZE=0
DO_TRAIN_IF_MISSING=0
DO_TEST=0
WORKERS="$(nproc 2>/dev/null || echo 2)"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --setup) DO_SETUP=1; shift ;;
    --analyze) DO_ANALYZE=1; shift ;;
    --train-if-missing) DO_TRAIN_IF_MISSING=1; shift ;;
    --test) DO_TEST=1; shift ;;
    --workers) WORKERS="$2"; shift 2 ;;
    -h|--help)
      sed -n '2,30p' "$0"
      exit 0
      ;;
    *)
      echo "Nieznana opcja: $1 (użyj --help)"
      exit 1
      ;;
  esac
done

ok()   { printf "  [OK]   %s\n" "$*"; }
miss() { printf "  [BRAK] %s\n" "$*"; }
info() { printf "  ·      %s\n" "$*"; }

echo "========================================================================"
echo " Bomberman AI — import / weryfikacja artefaktów"
echo " Katalog: $(pwd)"
echo "========================================================================"

# --- 1. Środowisko Python ---
if [[ "${DO_SETUP}" -eq 1 ]]; then
  if [[ ! -d .venv ]]; then
    echo "-> Tworzenie .venv (python3.12 lub python3)..."
    if command -v python3.12 >/dev/null 2>&1; then
      python3.12 -m venv .venv
    else
      python3 -m venv .venv
    fi
  fi
  # shellcheck disable=SC1091
  source .venv/bin/activate
  pip install -q -r requirements.txt
  ok "zależności z requirements.txt"
elif [[ -f .venv/bin/activate ]]; then
  # shellcheck disable=SC1091
  source .venv/bin/activate
  ok "aktywowano istniejące .venv"
else
  info "brak .venv — uruchom z --setup albo aktywuj własne środowisko"
fi

# --- 2. Modele Q-Learning (wygenerowane treningiem) ---
echo
echo "--- Modele AI (bomberman/ai/models/) ---"
MODELS_OK=1
for f in \
  bomberman/ai/models/q_pure.json \
  bomberman/ai/models/q_pure.train.meta.json \
  bomberman/ai/models/q_pure_physics.json \
  bomberman/ai/models/q_pure_physics.train.meta.json
do
  if [[ -f "$f" ]]; then ok "$f ($(du -h "$f" | cut -f1))"
  else miss "$f"; MODELS_OK=0
  fi
done

if [[ "${MODELS_OK}" -eq 0 && "${DO_TRAIN_IF_MISSING}" -eq 1 ]]; then
  echo "-> Brak modeli — uruchamiam docs/train_pure_q.sh (workers=${WORKERS})..."
  WORKERS="${WORKERS}" bash docs/train_pure_q.sh
elif [[ "${MODELS_OK}" -eq 0 ]]; then
  info "Modele brakujące. Wytrenuj: bash docs/train_pure_q.sh"
  info "  albo: bash docs/import_artifacts.sh --train-if-missing"
fi

# --- 3. Wyniki eksperymentów (CSV + meta) ---
echo
echo "--- Wyniki turniejów (results/*.csv) ---"
RESULTS_OK=1
for f in \
  results/E1.csv results/E1.meta.json \
  results/E1_obs.csv results/E1_obs.meta.json \
  results/E2.csv results/E2.meta.json \
  results/E2_obs.csv results/E2_obs.meta.json \
  results/E4.csv results/E4.meta.json \
  results/E5.csv results/E5.meta.json \
  results/ai_cost_ledger.json \
  results/tables.md \
  results/summary.json
do
  if [[ -f "$f" ]]; then ok "$f"
  else miss "$f"; RESULTS_OK=0
  fi
done

# --- 4. Wykresy ---
echo
echo "--- Wykresy (results/plots/) ---"
PLOTS=(
  E1_matchups.png E1_obs_matchups.png
  E2_matchups.png E2_obs_matchups.png
  E1_E2_winrate.png E1_E2_escape.png E1_E2_suicides.png
  E1_vs_E1_obs_winrate.png E1_vs_E1_obs_escape.png E1_vs_E1_obs_cost.png
  E2_vs_E2_obs_winrate.png E2_vs_E2_obs_escape.png E2_vs_E2_obs_cost.png
  all4_variants_winrate.png all4_variants_escape.png all4_variants_suicides.png all4_variants_cost.png
  E4_grid.png E5_all.png E5_escapable.png
  E6_winrate.png E6_cost.png bot_efficiency_cost.png
)
PLOTS_OK=1
for name in "${PLOTS[@]}"; do
  f="results/plots/${name}"
  if [[ -f "$f" ]]; then ok "$f"
  else miss "$f"; PLOTS_OK=0
  fi
done

# --- 5. Opcjonalna regeneracja analizy z CSV ---
if [[ "${DO_ANALYZE}" -eq 1 ]]; then
  echo
  echo "-> Regeneracja tables.md / plots / summary.json z CSV..."
  python -m bomberman analyze --out results
  ok "analyze zakończone"
fi

# --- 6. Testy ---
if [[ "${DO_TEST}" -eq 1 ]]; then
  echo
  echo "-> pytest..."
  python -m pytest -q
fi

# --- 7. Inwentarz: co znaczące i skąd pochodzi ---
echo
echo "========================================================================"
echo " INWENTARZ WYGENEROWANYCH / ZNACZĄCYCH ARTEFAKTÓW"
echo "========================================================================"
cat <<'EOF'
Kod (logika):
  bomberman/ai/qlearner_bot.py, q_table.py, features.py, train.py, telemetry.py
  — tabular Q-learning, czysta polityka w runtime (bez BFS w act)
  bomberman/ai/baselines.py, planner_bot.py, danger.py — poprawki baseline
  bomberman/experiments/analyze.py — E1/E2 ± przeszkody, E6 z turniejów, Break-Even
  configs/experiments/E1.json, E2.json, E1_obs.json, E2_obs.json, E4.json, E5.json
  — E3 usunięte; E2 = kick+knockback BEZ przeszkód; *_obs = warianty z przeszkodami

Modele (trening offline, docs/train_pure_q.sh lub run_full_benchmark.sh):
  bomberman/ai/models/q_pure.json (+ .train.meta.json)           — bez fizyki
  bomberman/ai/models/q_pure_physics.json (+ .train.meta.json) — kick+knock, bez przeszkód
  results/ai_cost_ledger.json — historia kosztów energii treningu

Wyniki benchmarku (docs/run_full_benchmark.sh + run_obstacles_experiments.sh):
  results/E1.csv / E1_obs.csv  — turniej 5 botów, bez fizyki ± przeszkody
  results/E2.csv / E2_obs.csv  — turniej 5 botów, fizyka ± przeszkody
  results/E4.csv               — siatka MonteCarlo K×D vs Planner
  results/E5.csv               — ucieczka, 4 warianty środowiska
  results/tables.md, summary.json, plots/*.png — wygenerowane przez analyze
  E6_* wykresy                 — wyodrębnione pojedynki Q vs inni z E1/E2

Dokumentacja:
  docs/qlearning.md, docs/ai_evolution.md — metryki i historia faz AI
  docs/run_full_benchmark.sh, docs/run_obstacles_experiments.sh, docs/train_pure_q.sh
  report/sprawozdanie.md, report/prezentacja.md

Pełne odtworzenie od zera (długo):
  bash docs/run_full_benchmark.sh
  bash docs/run_obstacles_experiments.sh   # jeśli pełny benchmark bez *_obs
Szybki smoke:
  python -m bomberman reproduce --quick
EOF

echo
if [[ "${MODELS_OK}" -eq 1 && "${RESULTS_OK}" -eq 1 && "${PLOTS_OK}" -eq 1 ]]; then
  echo "Status: wszystkie kluczowe artefakty obecne."
  exit 0
else
  echo "Status: czegoś brakuje (patrz [BRAK] powyżej)."
  echo "  Modele:  bash docs/train_pure_q.sh"
  echo "  Turnieje: bash docs/run_full_benchmark.sh --skip-train"
  echo "  Przeszkody: bash docs/run_obstacles_experiments.sh"
  echo "  Analiza:  bash docs/import_artifacts.sh --analyze"
  exit 1
fi
