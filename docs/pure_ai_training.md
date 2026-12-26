# Pure AI V2 (realtime): Recurrent Maskable PPO

W meczu bot wybiera akcję wyłącznie siecią (`argmax`), z maską reguł silnika. Nie ma BFS, `escape_path` ani innych
heurystyk. Planner i MonteCarlo występują tylko w treningu: jako nauczyciele (BC), sparingpartnerzy i w ewaluacji.

| Moduł | Rola |
|---|---|
| `obs_rt.py` | obserwacja 23×15×15 + 48 skalarów, wspólna dla treningu i meczu |
| `rewards_rt.py` | nagrody i shaping (tylko trening) |
| `nn_ppo.py`, `nn_model.py` | sieć ResNet + GRU w PyTorchu i jej inferencja w NumPy |
| `vec_env_rt.py` | równoległe gry, liga, demonstracje |
| `train_ppo.py` | BC, PPO, walidacja; parametry w `configs/train_ppo_rt.json` |
| `weights_gate.py` | ewaluacja na osobnych ziarnach i awans wag do produkcji |

## Komendy

```bash
source .venv/bin/activate && mkdir -p logs

# 1. Próba całego procesu
python -u -m bomberman train --realtime --ppo --run-id proba --total-steps 300000 --bc-steps 30000 --workers 12

# 2. Pełny trening
python -u -m bomberman train --realtime --ppo --run-id v2 --workers 12 2>&1 | tee logs/ppo_v2.txt

# 3. Wznowienie (Ctrl+C zapisuje latest.pt); --total-steps może być większe
python -u -m bomberman train --realtime --ppo --resume models/rt_pure_ai/runs/v2/latest.pt 2>&1 | tee -a logs/ppo_v2.txt

# 4. Ewaluacja wag
python -m bomberman.realtime.weights_gate --weights models/rt_pure_ai/runs/v2/best.npz --games 50
```

Wagi trafiają do gry (`models/rt_pure_ai/pure_ai_rt.npz`) dopiero po przejściu bramki; poprzednie są kopiowane do
`models/rt_pure_ai/backup_promotions/`.

## Co obserwować w logu

- `aWR` (aktywne wygrane) i jego rozbicie na przeciwników powinno rosnąć, a `sk` (samobójstwa) spadać.
- `b` (bomby na grę) poniżej 1,5 oznacza powrót do biernej gry.
- `kl` stale powyżej 0,08 lub `ent` poniżej 0,15 przed 40% treningu: obniż `lr_start` albo podnieś `ent_coef_start`.
- `ev` (jakość krytyka) powinno iść w stronę 1.
- `shaping_share` w `metrics.jsonl` powyżej 0,6 po 30% treningu: bot optymalizuje premie zamiast wygranych.

## Zmiany względem audytu

| Audyt | Tutaj | Powód |
|---|---|---|
| BC na pojedynczych klatkach z `h = 0` | BC na sekwencjach z ciągłym stanem GRU | inaczej GRU trafia do PPO bez nauki korzystania z pamięci |
| BC uczy tylko polityki | BC uczy też krytyka | losowy krytyk psuje sklonowaną politykę w pierwszych aktualizacjach |
| naśladowanie wszystkich akcji | bez 2,5 s przed samobójstwem nauczyciela | Planner i MonteCarlo w realtime też wysadzają same siebie |
| bez kary KL do nauczyciela | KL do modelu BC, wygasa do 0 po 3 mln kroków | *kickstarting* (Schmitt i in., 2018); po wygaśnięciu nie ogranicza bota |
| gamma 0,99 | 0,995 | przy 15 decyzjach/s 0,99 daje półokres 4,6 s, a 0,995 9,2 s |
| self-play tylko z ligą | dodatkowo gry lustrzane z danymi z obu stron | więcej próbek z tej samej symulacji |
| stała liczba epok PPO | przerwanie po przekroczeniu `target_kl` | ogranicza zbyt duże zmiany polityki |
| ruch w ścianę zawsze zamaskowany | dozwolony, gdy gracz ma rzut i obraca się | rzut leci w stronę `face`, także nad ścianą |
| cofnięcie po 3 walidacjach poniżej rekordu | dopiero 0,15 poniżej rekordu | rekord to maksimum z zaszumionych pomiarów |
| próg z dowolnego `.meta.json` | tylko z tego samego protokołu | wynik starego DQN nie jest porównywalny |

Nagrody liczbowo są takie jak w audycie, poza `gamma`.

---

# Starszy trening (Dueling DQN, `--master`)

Zostawiony dla porównań. Domyślny `n_step` to teraz 3, a losowe bomby nie są już wymuszane.

Cel: bot, który **w meczu** wybiera akcję wyłącznie z sieci (`argmax Q`), bez BFS / escape / `bomb_is_useful` / loot-heurystyk.  
Algorytmy (Planner, MonteCarlo) służą tylko jako **przeciwnicy w części treningu i w benchmarku**.

Mierzymy: **wygrane aktywne** (≥1 bomba), bomb_rate, self_kill, WR vs Planner/MC — remis nie może być tańszy niż śmierć.

---

## Co jest „czystym AI” w runtime

| Warstwa | Dozwolone? |
|---------|------------|
| `NumpyPolicy` / `DuelingDQN` → `argmax Q` | tak |
| `legal_actions` (ściana/skrzynia) | tak |
| `extract_observation` / `raw_obs` | tak |
| `BotDriver` (centrowanie, lód) | tak (siłownik) |
| `escape_path`, `bomb_is_useful`, `seek_item` | **nie** |

---

## Curriculum (train_master)

| Faza | Progress | Treść |
|------|----------|-------|
| **bootcamp** | 0–8% | gym_nav/box/sniper + mirror |
| **selfplay** | 8–62% | liga 50% live / 25% świeży ckpt / 25% historyczne |
| **diversity** | 62–82% | vs Planner / MC / 3P |
| **consolidate** | 82–100% | znowu self-play |

Przy **resume** (istniejący `.pt`, bez `--fresh`): auto **`skip_bootcamp`** (progress mapowany od selfplay).

Domain randomization: trawa/lód/piasek/mixed, gęstość skrzyń, powerup_rate.  
Loadouty startowe: `--loadout-prob` od `--loadouts-from` progress.

---

## Learner (Bieg A — domyślne)

| Param | Wartość |
|-------|---------|
| train-steps / ep | 12 |
| batch | 512 |
| burst | 16 |
| workers | 12 (z 18 wątków; reszta dla systemu) |
| PER buffer | 250 000 |
| lr | 3e-4 (opcjonalnie `--lr-end` decay) |
| n_step | 8 |
| gamma | 0.99 |
| tau | 0.0015 |
| publish live weights | co 120 SGD |

`val_score` = active_wins / bomb_rate / self_kill (metryki meczu, **nie** suma rewardów).

---

## Nagrody (hierarchia terminalna)

| Wynik | Nagroda |
|-------|---------|
| Aktywna wygrana | +3.5 (`--` Bieg C może +4.0 przez kod) |
| Kill | +2.0 |
| Bierna wygrana | +0.05 |
| Remis (timeout) | **−1.5** |
| Śmierć od wroga | **−1.5** |
| Self-kill | **−1.8** + clawback **−0.4** ≈ **−2.2** |
| Survive own blast | **+0.20** tylko useful (box/threat), max 4/ep |
| Skrzynia / threat / kick | skalowane przez `--shaping-scale` |

---

## Jak trenować

```bash
mkdir -p logs
pip install -r requirements-train.txt

# Legion Pro 5: profil zrównoważony (PL1 75 W), nie tryb-trening / max-power.
# Cel długotrwały: CPU ≤ 85°C (Tjmax 105°C), GPU ≤ 75°C i wyraźnie poniżej 115 W.
powerprofilesctl set balanced
sudo nvidia-smi -pm 1

# Smoke
OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
python -u -m bomberman train --realtime --master --fresh --device auto \
  --episodes 200 --workers 4 --threads 2 --train-steps 12

# Bieg A — 12 SGD/ep, batch 512, 12 workerów
OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
python -u -m bomberman train --realtime --master --fresh --device auto \
  --episodes 60000 --workers 12 --threads 2 \
  --train-steps 12 --batch-size 512 --burst 16 --buffer 250000 --lr 3e-4 \
  --n-step 8 --gamma 0.99 --tau 0.0015 --publish-every 120 \
  --sparring-ratio 0.15 --eval-interval 500 --seed 42 \
  2>&1 | tee logs/logs_pure_ai_A_60k.txt

python -m bomberman.experiments.benchmark_pure_ai
```

Learner: wektorowy PER na CPU, SGD w bf16 na RTX 5060, wagi live przez shared memory. Symulacja i mecz zostają na CPU (NumPy). Jeśli piki CPU idą w okolice 95°C, zejdź na `--workers 8`.

---

## Anty-przeuczenie

1. Liga + opcjonalnie `--pfsp` (starsze ckpt).
2. Held-out walidacja bez loadoutów.
3. Zapis wag tylko przy poprawie `val_score` (≥200 ep.).
4. Diversity max ~20% budżetu faz.
