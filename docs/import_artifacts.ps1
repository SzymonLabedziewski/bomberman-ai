# ==============================================================================
# Import / weryfikacja znaczących artefaktów projektu Bomberman AI (Windows).
#
# Po sklonowaniu repozytorium:
#   cd C:\Users\...\Bomberman
#   powershell -ExecutionPolicy Bypass -File docs\import_artifacts.ps1
#   powershell -ExecutionPolicy Bypass -File docs\import_artifacts.ps1 -Setup -Analyze -Test
#
# Pełny trening i turnieje nadal zalecane w WSL:
#   wsl -e bash -lc 'cd /mnt/c/Users/.../Bomberman && bash docs/run_full_benchmark.sh'
# ==============================================================================

param(
    [switch]$Setup,
    [switch]$Analyze,
    [switch]$TrainIfMissing,
    [switch]$Test,
    [int]$Workers = 0
)

$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

function Write-Ok($msg)   { Write-Host "  [OK]   $msg" -ForegroundColor Green }
function Write-Miss($msg) { Write-Host "  [BRAK] $msg" -ForegroundColor Yellow }
function Write-Info($msg) { Write-Host "  ·      $msg" -ForegroundColor Gray }

Write-Host "========================================================================"
Write-Host " Bomberman AI — import / weryfikacja artefaktów (Windows)"
Write-Host " Katalog: $(Get-Location)"
Write-Host "========================================================================"

$py = $null
foreach ($c in @("py -3.12", "py -3", "python")) {
    try {
        $null = Invoke-Expression "$c --version" 2>$null
        $py = $c
        break
    } catch { }
}
if (-not $py) {
    throw "Nie znaleziono Pythona. Zainstaluj 3.12 i dodaj do PATH (py launcher)."
}

if ($Setup) {
    if (-not (Test-Path .venv)) {
        Write-Host "-> Tworzenie .venv..."
        Invoke-Expression "$py -m venv .venv"
    }
    & .\.venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    Write-Ok "zależności z requirements.txt"
} elseif (Test-Path .\.venv\Scripts\Activate.ps1) {
    & .\.venv\Scripts\Activate.ps1
    Write-Ok "aktywowano istniejące .venv"
} else {
    Write-Info "brak .venv — uruchom z -Setup"
}

$models = @(
    "bomberman\ai\models\q_pure.json",
    "bomberman\ai\models\q_pure.train.meta.json",
    "bomberman\ai\models\q_pure_physics.json",
    "bomberman\ai\models\q_pure_physics.train.meta.json"
)
Write-Host ""
Write-Host "--- Modele AI ---"
$modelsOk = $true
foreach ($f in $models) {
    if (Test-Path $f) { Write-Ok $f } else { Write-Miss $f; $modelsOk = $false }
}

if (-not $modelsOk -and $TrainIfMissing) {
    Write-Host "-> Brak modeli. Trening w PowerShellu (długo)..."
    if ($Workers -le 0) { $Workers = [Environment]::ProcessorCount }
    python -m bomberman train --episodes 15000 --workers $Workers --opponent montecarlo --out bomberman/ai/models/q_pure.json
    python -m bomberman train --episodes 20000 --workers $Workers --opponent montecarlo --physics --no-obstacles --out bomberman/ai/models/q_pure_physics.json
} elseif (-not $modelsOk) {
    Write-Info "Wytrenuj w WSL: bash docs/train_pure_q.sh  albo  -TrainIfMissing"
}

$results = @(
    "results\E1.csv", "results\E1.meta.json",
    "results\E1_obs.csv", "results\E1_obs.meta.json",
    "results\E2.csv", "results\E2.meta.json",
    "results\E2_obs.csv", "results\E2_obs.meta.json",
    "results\E4.csv", "results\E4.meta.json",
    "results\E5.csv", "results\E5.meta.json",
    "results\ai_cost_ledger.json",
    "results\tables.md",
    "results\summary.json"
)
Write-Host ""
Write-Host "--- Wyniki turniejów ---"
$resultsOk = $true
foreach ($f in $results) {
    if (Test-Path $f) { Write-Ok $f } else { Write-Miss $f; $resultsOk = $false }
}

$plots = @(
    "E1_matchups.png", "E1_obs_matchups.png",
    "E2_matchups.png", "E2_obs_matchups.png",
    "E1_E2_winrate.png", "E1_E2_escape.png", "E1_E2_suicides.png",
    "E1_vs_E1_obs_winrate.png", "E1_vs_E1_obs_escape.png", "E1_vs_E1_obs_cost.png",
    "E2_vs_E2_obs_winrate.png", "E2_vs_E2_obs_escape.png", "E2_vs_E2_obs_cost.png",
    "all4_variants_winrate.png", "all4_variants_escape.png", "all4_variants_suicides.png", "all4_variants_cost.png",
    "E4_grid.png", "E5_all.png", "E5_escapable.png",
    "E6_winrate.png", "E6_cost.png", "bot_efficiency_cost.png"
)
Write-Host ""
Write-Host "--- Wykresy ---"
$plotsOk = $true
foreach ($name in $plots) {
    $f = "results\plots\$name"
    if (Test-Path $f) { Write-Ok $f } else { Write-Miss $f; $plotsOk = $false }
}

if ($Analyze) {
    Write-Host ""
    Write-Host "-> Regeneracja tables.md / plots / summary.json..."
    python -m bomberman analyze --out results
    Write-Ok "analyze zakończone"
}

if ($Test) {
    Write-Host ""
    Write-Host "-> pytest..."
    python -m pytest -q
}

Write-Host ""
Write-Host "========================================================================"
Write-Host " INWENTARZ (skrót)"
Write-Host "========================================================================"
Write-Host @"
Modele:     bomberman\ai\models\q_pure*.json (+ *.train.meta.json)
Wyniki:     results\E1*.csv, E2*.csv, E4.csv, E5.csv, tables.md, summary.json
Wykresy:    results\plots\ (E1–E6, porównania obs, Break-Even)
Trening:    docs\train_pure_q.sh (WSL) albo -TrainIfMissing
Benchmark:  docs\run_full_benchmark.sh + docs\run_obstacles_experiments.sh (WSL)
Dokumentacja faz AI: docs\ai_evolution.md, docs\qlearning.md
"@

if ($modelsOk -and $resultsOk -and $plotsOk) {
    Write-Host "Status: wszystkie kluczowe artefakty obecne." -ForegroundColor Green
    exit 0
} else {
    Write-Host "Status: czegoś brakuje (patrz [BRAK])." -ForegroundColor Yellow
    exit 1
}
