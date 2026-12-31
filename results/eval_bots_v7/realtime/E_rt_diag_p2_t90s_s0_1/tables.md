# Raport diagnostyczny i statystyczny Realtime (`E_rt_diag_p2_t90s_s0_1`)

Źródło CSV: `E_rt_diag_p2_t90s_s0_1.csv`.
Łącznie gier: **5544**, wierszy graczy: **11088**.
Wyniki zapisane w: `results/eval_bots_v7/realtime/E_rt_diag_p2_t90s_s0_1` (oddzielnie od klasycznego trybu).

## 1. Ogólny ranking botów (wszystkie rozgrywki łącznie)

| bot | gry | W | R | P | wygrane | CI od | CI do | śr. miejsce | czas przeżycia [s] | śmierć od własnej bomby | bomby/grę | skrzynie/grę | kopnięcia/grę | rzuty/grę | nagrody/grę | BombUp/grę | FireUp/grę | SpeedUp/grę | Kick/grę | Throw/grę | decyzja śr. [ms] | CPU/grę [ms] | ops/ruch | energia/grę [mWh] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| RandomSafe | 3696 | 355 | 2275 | 1066 | 9.6% | 8.7% | 10.6% | 1.29 | 68.95 | 22.4% | 12.63 | 6.77 | 1.52 | 0.22 | 2.23 | 0.56 | 0.52 | 0.54 | 0.34 | 0.27 | 0.57 | 232.42 | 4.02 | 0.97 |
| Planner | 3696 | 767 | 2389 | 540 | 20.8% | 19.5% | 22.1% | 1.15 | 71.82 | 12.3% | 33.76 | 6.95 | 1.17 | 1.79 | 2.81 | 0.74 | 0.72 | 0.75 | 0.24 | 0.36 | 1.00 | 380.46 | 5.87 | 1.59 |
| MonteCarlo | 3696 | 821 | 2538 | 337 | 22.2% | 20.9% | 23.6% | 1.09 | 74.87 | 5.2% | 8.20 | 2.07 | 0.54 | 0.12 | 1.81 | 0.48 | 0.47 | 0.48 | 0.15 | 0.23 | 3.10 | 1015.29 | 77.03 | 4.23 |

## 2. Wyniki head-to-head w składach (kto z kim)

| gracze | skład | bot | gry | W | R | P | wygrane | remisy | śr. miejsce | czas przeżycia [s] | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2 | Planner vs MonteCarlo | Planner | 1848 | 221 | 1326 | 301 | 12.0% | 71.8% | 1.16 | 77.74 | 1.03 |
| 2 | Planner vs MonteCarlo | MonteCarlo | 1848 | 301 | 1326 | 221 | 16.3% | 71.8% | 1.12 | 77.74 | 3.13 |
| 2 | RandomSafe vs MonteCarlo | RandomSafe | 1848 | 116 | 1212 | 520 | 6.3% | 65.6% | 1.28 | 72.00 | 0.51 |
| 2 | RandomSafe vs MonteCarlo | MonteCarlo | 1848 | 520 | 1212 | 116 | 28.1% | 65.6% | 1.06 | 72.00 | 3.08 |
| 2 | RandomSafe vs Planner | RandomSafe | 1848 | 239 | 1063 | 546 | 12.9% | 57.5% | 1.30 | 65.90 | 0.62 |
| 2 | RandomSafe vs Planner | Planner | 1848 | 546 | 1063 | 239 | 29.5% | 57.5% | 1.13 | 65.90 | 0.97 |

### Macierz zwycięstw 2p (odsetek wygranych wiersza przeciw kolumnie)

| bot \ przeciwnik | RandomSafe | Planner | MonteCarlo |
|---|---|---|---|
| RandomSafe | — | 12.9% | 6.3% |
| Planner | 29.5% | — | 12.0% |
| MonteCarlo | 28.1% | 16.3% | — |

## 2b. Skuteczność bota, gdy w meczu uczestniczy dany rywal (2p / 3p / 4p)

| gracze | bot | przeciwnik | gry | W | R | P | wygrane | remisy | śr. miejsce | czas przeżycia [s] | śmierć od własnej bomby | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2 | MonteCarlo | Planner | 1848 | 301 | 1326 | 221 | 16.3% | 71.8% | 1.12 | 77.74 | 7.1% | 3.13 |
| 2 | MonteCarlo | RandomSafe | 1848 | 520 | 1212 | 116 | 28.1% | 65.6% | 1.06 | 72.00 | 3.3% | 3.08 |
| 2 | Planner | MonteCarlo | 1848 | 221 | 1326 | 301 | 12.0% | 71.8% | 1.16 | 77.74 | 12.1% | 1.03 |
| 2 | Planner | RandomSafe | 1848 | 546 | 1063 | 239 | 29.5% | 57.5% | 1.13 | 65.90 | 12.5% | 0.97 |
| 2 | RandomSafe | MonteCarlo | 1848 | 116 | 1212 | 520 | 6.3% | 65.6% | 1.28 | 72.00 | 24.9% | 0.51 |
| 2 | RandomSafe | Planner | 1848 | 239 | 1063 | 546 | 12.9% | 57.5% | 1.30 | 65.90 | 19.9% | 0.62 |

## 3. Skuteczność wg liczby graczy (2 / 3 / 4)

| gracze | bot | gry | W | R | P | wygrane | remisy | śr. miejsce | czas przeżycia [s] | śmierć od własnej bomby | bomby/grę | nagrody/grę |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2 | Planner | 3696 | 767 | 2389 | 540 | 20.8% | 64.6% | 1.15 | 71.82 | 12.3% | 33.76 | 2.81 |
| 2 | MonteCarlo | 3696 | 821 | 2538 | 337 | 22.2% | 68.7% | 1.09 | 74.87 | 5.2% | 8.20 | 1.81 |
| 2 | RandomSafe | 3696 | 355 | 2275 | 1066 | 9.6% | 61.6% | 1.29 | 68.95 | 22.4% | 12.63 | 2.23 |

## 4. Wpływ podłoża (grass / ice / sand / mixed)

| podłoże | bot | gry | wygrane | remisy | śr. miejsce | czas przeżycia [s] | śmierć od własnej bomby | kopnięcia/grę | rzuty/grę | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|---|---|
| grass | Planner | 924 | 14.0% | 75.2% | 1.11 | 77.38 | 10.8% | 2.08 | 2.45 | 1.10 |
| grass | MonteCarlo | 924 | 14.4% | 77.8% | 1.08 | 79.56 | 5.1% | 0.95 | 0.18 | 3.40 |
| ice | Planner | 924 | 24.4% | 47.3% | 1.28 | 63.42 | 21.6% | 1.01 | 1.02 | 0.85 |
| ice | MonteCarlo | 924 | 32.4% | 54.3% | 1.13 | 69.30 | 6.6% | 0.36 | 0.11 | 2.87 |
| sand | Planner | 924 | 26.1% | 70.5% | 1.03 | 73.16 | 2.8% | 0.27 | 1.97 | 1.00 |
| sand | MonteCarlo | 924 | 19.7% | 74.5% | 1.06 | 74.91 | 3.9% | 0.22 | 0.0628 | 2.86 |
| mixed | Planner | 924 | 18.6% | 65.6% | 1.16 | 73.34 | 13.9% | 1.34 | 1.72 | 1.06 |
| mixed | MonteCarlo | 924 | 22.4% | 68.1% | 1.10 | 75.71 | 5.3% | 0.65 | 0.12 | 3.28 |
| grass | RandomSafe | 924 | 7.3% | 75.8% | 1.17 | 77.22 | 11.8% | 3.07 | 0.28 | 0.67 |
| ice | RandomSafe | 924 | 18.3% | 48.4% | 1.33 | 62.98 | 24.4% | 0.69 | 0.17 | 0.55 |
| sand | RandomSafe | 924 | 1.8% | 59.8% | 1.38 | 64.60 | 33.5% | 0.52 | 0.17 | 0.42 |
| mixed | RandomSafe | 924 | 11.0% | 62.2% | 1.27 | 71.01 | 20.0% | 1.80 | 0.27 | 0.63 |

## 5. Wpływ rozmiaru planszy (7×7 – 15×15): wyniki, przeżycie, koszt decyzji

| plansza | bot | gry | wygrane | remisy | czas przeżycia [s] | czas meczu [s] | śmierć od własnej bomby | decyzja śr. [ms] | CPU/grę [ms] | ops/ruch |
|---|---|---|---|---|---|---|---|---|---|---|
| 9 | MonteCarlo | 3696 | 22.2% | 68.7% | 74.87 | 74.87 | 5.2% | 3.10 | 1015.29 | 77.03 |
| 9 | Planner | 3696 | 20.8% | 64.6% | 71.82 | 71.82 | 12.3% | 1.00 | 380.46 | 5.87 |
| 9 | RandomSafe | 3696 | 9.6% | 61.6% | 68.95 | 68.95 | 22.4% | 0.57 | 232.42 | 4.02 |

## 5b. Średni czas przeżycia i wygrane na danym rozmiarze względem obecnego w meczu przeciwnika (2p/3p/4p)

| gracze | plansza | bot | przeciwnik | gry | wygrane | śr. miejsce | czas przeżycia [s] | czas meczu [s] | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|---|
| 2 | 9 | MonteCarlo | Planner | 1848 | 16.3% | 1.12 | 77.74 | 77.74 | 3.13 |
| 2 | 9 | MonteCarlo | RandomSafe | 1848 | 28.1% | 1.06 | 72.00 | 72.00 | 3.08 |
| 2 | 9 | Planner | MonteCarlo | 1848 | 12.0% | 1.16 | 77.74 | 77.74 | 1.03 |
| 2 | 9 | Planner | RandomSafe | 1848 | 29.5% | 1.13 | 65.90 | 65.90 | 0.97 |
| 2 | 9 | RandomSafe | MonteCarlo | 1848 | 6.3% | 1.28 | 72.00 | 72.00 | 0.51 |
| 2 | 9 | RandomSafe | Planner | 1848 | 12.9% | 1.30 | 65.90 | 65.90 | 0.62 |

## 6. Wpływ zapalnika (3/4/5) i promienia startowego (1/2)

| zapalnik | promień | bot | gry | wygrane | remisy | śmierć od własnej bomby | czas przeżycia [s] | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|
| 3 | 1 | MonteCarlo | 616 | 13.3% | 79.7% | 4.1% | 80.61 | 2.71 |
| 3 | 1 | Planner | 616 | 12.8% | 77.8% | 5.7% | 79.14 | 0.91 |
| 3 | 1 | RandomSafe | 616 | 7.6% | 75.0% | 11.4% | 77.05 | 0.42 |
| 3 | 2 | MonteCarlo | 616 | 11.5% | 82.0% | 3.9% | 82.72 | 2.70 |
| 3 | 2 | Planner | 616 | 11.9% | 80.4% | 5.4% | 81.65 | 0.94 |
| 3 | 2 | RandomSafe | 616 | 6.7% | 77.6% | 10.9% | 80.00 | 0.43 |
| 4 | 1 | MonteCarlo | 616 | 32.1% | 58.3% | 4.5% | 69.08 | 3.34 |
| 4 | 1 | Planner | 616 | 25.5% | 51.8% | 19.5% | 63.45 | 0.95 |
| 4 | 1 | RandomSafe | 616 | 15.4% | 43.8% | 35.4% | 58.10 | 0.57 |
| 4 | 2 | MonteCarlo | 616 | 33.0% | 56.8% | 5.0% | 68.06 | 3.36 |
| 4 | 2 | Planner | 616 | 28.9% | 52.1% | 16.9% | 63.03 | 1.01 |
| 4 | 2 | RandomSafe | 616 | 11.0% | 45.3% | 35.9% | 57.60 | 0.58 |
| 5 | 1 | MonteCarlo | 616 | 21.9% | 67.5% | 6.8% | 74.20 | 3.26 |
| 5 | 1 | Planner | 616 | 21.9% | 64.3% | 12.8% | 72.21 | 1.07 |
| 5 | 1 | RandomSafe | 616 | 8.1% | 64.3% | 20.6% | 69.82 | 0.69 |
| 5 | 2 | MonteCarlo | 616 | 21.4% | 67.7% | 7.0% | 74.56 | 3.26 |
| 5 | 2 | Planner | 616 | 23.5% | 61.5% | 13.5% | 71.45 | 1.15 |
| 5 | 2 | RandomSafe | 616 | 8.8% | 63.3% | 20.5% | 71.15 | 0.72 |

## 7. Wpływ szansy wypadnięcia ulepszeń (0% – 100%)

| szansa power-up | bot | gry | wygrane | remisy | nagrody/grę | BombUp/grę | FireUp/grę | SpeedUp/grę | Kick/grę | Throw/grę | kopnięcia/grę | rzuty/grę | czas przeżycia [s] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0.00 | MonteCarlo | 336 | 23.2% | 72.0% | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.45 | 0.00 | 75.38 |
| 0.00 | Planner | 336 | 18.5% | 65.5% | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 1.07 | 0.00 | 71.27 |
| 0.00 | RandomSafe | 336 | 9.2% | 60.7% | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 1.34 | 0.00 | 67.81 |
| 0.10 | MonteCarlo | 336 | 22.3% | 72.3% | 0.38 | 0.10 | 0.0982 | 0.11 | 0.0268 | 0.0357 | 0.53 | 0.0119 | 77.00 |
| 0.10 | Planner | 336 | 17.0% | 71.4% | 0.55 | 0.17 | 0.11 | 0.18 | 0.0387 | 0.0506 | 1.28 | 0.22 | 75.15 |
| 0.10 | RandomSafe | 336 | 7.1% | 63.4% | 0.44 | 0.11 | 0.13 | 0.11 | 0.0327 | 0.0536 | 1.72 | 0.0179 | 70.36 |
| 0.20 | MonteCarlo | 336 | 17.6% | 75.6% | 0.81 | 0.20 | 0.24 | 0.16 | 0.0685 | 0.13 | 0.45 | 0.0804 | 78.32 |
| 0.20 | Planner | 336 | 17.6% | 71.4% | 1.26 | 0.34 | 0.35 | 0.32 | 0.0952 | 0.15 | 1.21 | 0.79 | 74.71 |
| 0.20 | RandomSafe | 336 | 8.0% | 66.7% | 1.03 | 0.30 | 0.21 | 0.27 | 0.11 | 0.14 | 1.65 | 0.11 | 71.48 |
| 0.30 | MonteCarlo | 336 | 21.1% | 69.6% | 1.23 | 0.36 | 0.30 | 0.36 | 0.11 | 0.10 | 0.58 | 0.0833 | 75.83 |
| 0.30 | Planner | 336 | 18.5% | 69.9% | 1.98 | 0.56 | 0.48 | 0.54 | 0.15 | 0.25 | 1.29 | 1.09 | 74.72 |
| 0.30 | RandomSafe | 336 | 8.9% | 63.4% | 1.39 | 0.40 | 0.26 | 0.36 | 0.21 | 0.17 | 1.55 | 0.19 | 70.55 |
| 0.40 | MonteCarlo | 336 | 21.1% | 71.7% | 1.41 | 0.43 | 0.35 | 0.36 | 0.11 | 0.16 | 0.57 | 0.0863 | 76.16 |
| 0.40 | Planner | 336 | 19.0% | 66.4% | 2.31 | 0.63 | 0.56 | 0.57 | 0.21 | 0.34 | 1.18 | 1.64 | 71.47 |
| 0.40 | RandomSafe | 336 | 8.9% | 63.7% | 1.90 | 0.46 | 0.42 | 0.45 | 0.33 | 0.24 | 1.66 | 0.27 | 69.53 |
| 0.50 | MonteCarlo | 336 | 22.6% | 70.5% | 1.65 | 0.46 | 0.47 | 0.43 | 0.12 | 0.16 | 0.57 | 0.0714 | 74.63 |
| 0.50 | Planner | 336 | 18.8% | 67.3% | 2.88 | 0.78 | 0.73 | 0.75 | 0.18 | 0.44 | 1.09 | 2.11 | 73.91 |
| 0.50 | RandomSafe | 336 | 10.1% | 59.2% | 2.17 | 0.56 | 0.53 | 0.50 | 0.31 | 0.26 | 1.56 | 0.21 | 69.20 |
| 0.60 | MonteCarlo | 336 | 22.9% | 66.1% | 2.07 | 0.47 | 0.54 | 0.62 | 0.20 | 0.24 | 0.53 | 0.15 | 73.00 |
| 0.60 | Planner | 336 | 20.2% | 63.4% | 3.27 | 0.77 | 0.83 | 0.98 | 0.32 | 0.37 | 1.17 | 1.79 | 71.11 |
| 0.60 | RandomSafe | 336 | 11.9% | 60.4% | 2.62 | 0.57 | 0.59 | 0.74 | 0.42 | 0.31 | 1.40 | 0.29 | 67.09 |
| 0.70 | MonteCarlo | 336 | 21.4% | 65.8% | 2.57 | 0.69 | 0.65 | 0.67 | 0.21 | 0.33 | 0.61 | 0.15 | 74.85 |
| 0.70 | Planner | 336 | 22.9% | 61.9% | 4.05 | 1.05 | 0.99 | 1.14 | 0.36 | 0.51 | 1.08 | 2.23 | 71.78 |
| 0.70 | RandomSafe | 336 | 10.4% | 62.8% | 3.35 | 0.79 | 0.83 | 0.84 | 0.51 | 0.38 | 1.68 | 0.32 | 70.57 |
| 0.80 | MonteCarlo | 336 | 25.3% | 64.3% | 3.02 | 0.76 | 0.78 | 0.82 | 0.24 | 0.43 | 0.54 | 0.25 | 73.33 |
| 0.80 | Planner | 336 | 21.7% | 58.3% | 4.36 | 1.14 | 1.16 | 1.13 | 0.39 | 0.54 | 1.23 | 3.02 | 68.96 |
| 0.80 | RandomSafe | 336 | 10.7% | 61.9% | 3.58 | 0.90 | 0.86 | 0.79 | 0.56 | 0.46 | 1.34 | 0.34 | 70.25 |
| 0.90 | MonteCarlo | 336 | 27.7% | 60.4% | 3.15 | 0.87 | 0.77 | 0.82 | 0.26 | 0.44 | 0.51 | 0.23 | 71.50 |
| 0.90 | Planner | 336 | 28.9% | 56.0% | 4.92 | 1.31 | 1.32 | 1.26 | 0.40 | 0.63 | 1.10 | 3.08 | 67.30 |
| 0.90 | RandomSafe | 336 | 7.7% | 55.1% | 3.79 | 1.03 | 0.87 | 0.87 | 0.59 | 0.43 | 1.34 | 0.30 | 65.27 |
| 1.00 | MonteCarlo | 336 | 19.0% | 67.0% | 3.64 | 0.99 | 0.92 | 0.96 | 0.32 | 0.45 | 0.61 | 0.20 | 73.59 |
| 1.00 | Planner | 336 | 25.3% | 59.5% | 5.33 | 1.43 | 1.38 | 1.38 | 0.46 | 0.68 | 1.21 | 3.71 | 69.66 |
| 1.00 | RandomSafe | 336 | 12.5% | 59.8% | 4.27 | 1.05 | 0.99 | 1.00 | 0.68 | 0.55 | 1.48 | 0.39 | 66.35 |

## 7b. Rozbicie zebranych ulepszeń na typy (mecze z powerup_rate > 0)

| bot | gry | nagrody/grę | BombUp/grę | FireUp/grę | SpeedUp/grę | Kick/grę | Throw/grę | kopnięcia/grę | rzuty/grę |
|---|---|---|---|---|---|---|---|---|---|
| RandomSafe | 3360 | 2.45 | 0.62 | 0.57 | 0.59 | 0.38 | 0.30 | 1.54 | 0.24 |
| Planner | 3360 | 3.09 | 0.82 | 0.79 | 0.82 | 0.26 | 0.40 | 1.18 | 1.97 |
| MonteCarlo | 3360 | 1.99 | 0.53 | 0.51 | 0.53 | 0.17 | 0.25 | 0.55 | 0.13 |

## 8. Wpływ zagęszczenia skrzyń (10% – 70%)

| gęstość skrzyń | bot | gry | wygrane | remisy | czas przeżycia [s] | czas meczu [s] | skrzynie/grę | nagrody/grę | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|---|
| 0.10 | MonteCarlo | 528 | 21.2% | 70.3% | 74.96 | 74.96 | 0.40 | 0.66 | 3.05 |
| 0.10 | Planner | 528 | 19.5% | 67.8% | 72.34 | 72.34 | 2.23 | 0.85 | 1.10 |
| 0.10 | RandomSafe | 528 | 8.0% | 64.6% | 69.68 | 69.68 | 1.82 | 0.45 | 0.59 |
| 0.20 | MonteCarlo | 528 | 26.1% | 65.9% | 73.53 | 73.53 | 1.00 | 1.25 | 3.12 |
| 0.20 | Planner | 528 | 16.9% | 65.2% | 71.45 | 71.45 | 3.83 | 1.62 | 1.08 |
| 0.20 | RandomSafe | 528 | 10.6% | 61.7% | 68.69 | 68.69 | 3.58 | 1.00 | 0.59 |
| 0.30 | MonteCarlo | 528 | 22.2% | 71.0% | 75.38 | 75.38 | 1.53 | 1.62 | 3.11 |
| 0.30 | Planner | 528 | 20.1% | 65.7% | 71.89 | 71.89 | 5.60 | 2.30 | 1.06 |
| 0.30 | RandomSafe | 528 | 8.9% | 61.0% | 67.82 | 67.82 | 5.28 | 1.60 | 0.58 |
| 0.40 | MonteCarlo | 528 | 21.4% | 67.0% | 74.26 | 74.26 | 2.12 | 1.93 | 3.11 |
| 0.40 | Planner | 528 | 22.5% | 63.3% | 71.70 | 71.70 | 7.11 | 2.94 | 1.01 |
| 0.40 | RandomSafe | 528 | 11.0% | 59.8% | 68.37 | 68.37 | 6.99 | 2.34 | 0.56 |
| 0.50 | MonteCarlo | 528 | 23.9% | 69.3% | 74.91 | 74.91 | 2.66 | 2.14 | 3.12 |
| 0.50 | Planner | 528 | 19.5% | 63.4% | 71.66 | 71.66 | 8.40 | 3.50 | 0.97 |
| 0.50 | RandomSafe | 528 | 10.0% | 60.4% | 69.01 | 69.01 | 8.46 | 2.81 | 0.56 |
| 0.60 | MonteCarlo | 528 | 21.6% | 68.9% | 75.57 | 75.57 | 3.28 | 2.43 | 3.10 |
| 0.60 | Planner | 528 | 23.5% | 62.9% | 71.83 | 71.83 | 10.21 | 3.98 | 0.92 |
| 0.60 | RandomSafe | 528 | 9.1% | 59.8% | 68.80 | 68.80 | 10.06 | 3.47 | 0.55 |
| 0.70 | MonteCarlo | 528 | 19.1% | 68.2% | 75.50 | 75.50 | 3.52 | 2.64 | 3.11 |
| 0.70 | Planner | 528 | 23.3% | 64.2% | 71.90 | 71.90 | 11.28 | 4.47 | 0.88 |
| 0.70 | RandomSafe | 528 | 9.7% | 63.4% | 70.29 | 70.29 | 11.19 | 3.95 | 0.55 |

## 9. Porównanie: ulepszenia wyłączone (rate=0%) vs włączone (rate>0%) — w tym kick/throw (= fizyka interaktywna)

| bot | WR (bez ulepszeń) | WR (z ulepszeniami) | zmiana WR [p.p.] | self-kill (bez) | self-kill (z) | kopnięcia (bez) | kopnięcia (z) | rzuty (bez) | rzuty (z) | decyzja [ms] (bez) | decyzja [ms] (z) | CPU/grę [ms] (bez) | CPU/grę [ms] (z) | ops/ruch (bez) | ops/ruch (z) | energia/grę [mWh] (bez) | energia/grę [mWh] (z) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| RandomSafe | 9.2% | 9.6% | 0.42 | 24.4% | 22.2% | 1.34 | 1.54 | 0.00 | 0.24 | 0.50 | 0.57 | 193.19 | 236.34 | 3.88 | 4.03 | 0.80 | 0.98 |
| Planner | 18.5% | 21.0% | 2.53 | 13.1% | 12.2% | 1.07 | 1.18 | 0.00 | 1.97 | 0.84 | 1.02 | 286.42 | 389.86 | 5.49 | 5.91 | 1.19 | 1.62 |
| MonteCarlo | 23.2% | 22.1% | -1.10 | 4.8% | 5.3% | 0.45 | 0.55 | 0.00 | 0.13 | 2.94 | 3.12 | 934.37 | 1023.39 | 75.18 | 77.22 | 3.89 | 4.26 |

## 10. Zużycie zasobów obliczeniowych, pamięci i energii (założenie 15 W procesora)

| bot | gry | decyzja śr. [ms] | max decyzja [ms] | CPU/ruch [ms] | CPU/grę [ms] | ops/ruch | ops/grę | RAM śr. [KiB] | RAM max [KiB] | energia/grę [mWh] |
|---|---|---|---|---|---|---|---|---|---|---|
| RandomSafe | 3696 | 0.57 | 71.20 | 0.55 | 232.42 | 4.02 | 1574.75 | 38849.08 | 39100.00 | 0.97 |
| Planner | 3696 | 1.00 | 50.68 | 0.99 | 380.46 | 5.87 | 2272.87 | 38753.63 | 39100.00 | 1.59 |
| MonteCarlo | 3696 | 3.10 | 75.73 | 3.06 | 1015.29 | 77.03 | 24732.66 | 38675.00 | 38960.00 | 4.23 |

## 11. Efektywność botów (skuteczność vs koszt CPU / energii) — analog `bot_efficiency_cost`

| bot | gry | wygrane | decyzja śr. [ms] | CPU/grę [ms] | ops/ruch | energia/grę [mWh] | wygrane / Wh | WR / s CPU | CPU [ms] / WR |
|---|---|---|---|---|---|---|---|---|---|
| RandomSafe | 3696 | 9.6% | 0.57 | 232.42 | 4.02 | 0.97 | 99.18 | 0.41 | 2419.75 |
| Planner | 3696 | 20.8% | 1.00 | 380.46 | 5.87 | 1.59 | 130.91 | 0.55 | 1833.33 |
| MonteCarlo | 3696 | 22.2% | 3.10 | 1015.29 | 77.03 | 4.23 | 52.51 | 0.22 | 4570.67 |

## 11b. Ekonomia względem MonteCarlo (tańszy bot jako przeciwnik w rozrywce)

| bot | bot odniesienia | wygrane | CPU odniesienia/grę [ms] | CPU bota/grę [ms] | oszczędność CPU/grę [ms] | oszczędność energii/grę [mWh] | próg opłacalności vs MC [gier] |
|---|---|---|---|---|---|---|---|
| RandomSafe | MonteCarlo | 9.6% | 1015.29 | 232.42 | 782.88 | 3.26 | 4 |
| Planner | MonteCarlo | 20.8% | 1015.29 | 380.46 | 634.84 | 2.65 | 3 |

_Założenie mocy CPU: **15 W**. `breakeven_vs_mc_games` = ile gier tańszego bota zużywa łącznie tyle energii, co **jedna** gra MonteCarlo._

## 12. Trudność przeciwnika a zużycie zasobów (2p / 3p / 4p): difficulty = ogólny WR przeciwnika; challenge_cost = CPU×difficulty

| gracze | bot | przeciwnik | trudność przeciwnika | gry | wygrane | śr. miejsce | czas przeżycia [s] | decyzja śr. [ms] | CPU/grę [ms] | energia/grę [mWh] | koszt wyzwania [ms CPU] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2 | MonteCarlo | Planner | 20.8% | 1848 | 16.3% | 1.12 | 77.74 | 3.13 | 1178.85 | 4.91 | 244.64 |
| 2 | MonteCarlo | RandomSafe | 9.6% | 1848 | 28.1% | 1.06 | 72.00 | 3.08 | 851.74 | 3.55 | 81.81 |
| 2 | Planner | MonteCarlo | 22.2% | 1848 | 12.0% | 1.16 | 77.74 | 1.03 | 427.07 | 1.78 | 94.87 |
| 2 | Planner | RandomSafe | 9.6% | 1848 | 29.5% | 1.13 | 65.90 | 0.97 | 333.84 | 1.39 | 32.07 |
| 2 | RandomSafe | MonteCarlo | 22.2% | 1848 | 6.3% | 1.28 | 72.00 | 0.51 | 210.96 | 0.88 | 46.86 |
| 2 | RandomSafe | Planner | 20.8% | 1848 | 12.9% | 1.30 | 65.90 | 0.62 | 253.87 | 1.06 | 52.68 |

## Indeks wykresów

- `E_rt_diag_p2_t90s_s0_1_bot_efficiency_cost.png`
- `E_rt_diag_p2_t90s_s0_1_by_board_size.png`
- `E_rt_diag_p2_t90s_s0_1_by_bomb_params.png`
- `E_rt_diag_p2_t90s_s0_1_by_box_density.png`
- `E_rt_diag_p2_t90s_s0_1_by_floor.png`
- `E_rt_diag_p2_t90s_s0_1_by_powerup_rate.png`
- `E_rt_diag_p2_t90s_s0_1_cpu_ms_overall.png`
- `E_rt_diag_p2_t90s_s0_1_decision_by_board_size.png`
- `E_rt_diag_p2_t90s_s0_1_decision_ms_overall.png`
- `E_rt_diag_p2_t90s_s0_1_difficulty_vs_energy.png`
- `E_rt_diag_p2_t90s_s0_1_energy_mwh_overall.png`
- `E_rt_diag_p2_t90s_s0_1_h2h_heatmap.png`
- `E_rt_diag_p2_t90s_s0_1_head_to_head.png`
- `E_rt_diag_p2_t90s_s0_1_ops_by_board_size.png`
- `E_rt_diag_p2_t90s_s0_1_overall_winrate.png`
- `E_rt_diag_p2_t90s_s0_1_pickups_by_powerup_rate.png`
- `E_rt_diag_p2_t90s_s0_1_powerup_types.png`
- `E_rt_diag_p2_t90s_s0_1_powerups_on_off_cost.png`
- `E_rt_diag_p2_t90s_s0_1_powerups_on_off_physics_actions.png`
- `E_rt_diag_p2_t90s_s0_1_powerups_on_off_winrate.png`
- `E_rt_diag_p2_t90s_s0_1_resources_vs_opp_MonteCarlo.png`
- `E_rt_diag_p2_t90s_s0_1_resources_vs_opp_Planner.png`
- `E_rt_diag_p2_t90s_s0_1_resources_vs_opp_RandomSafe.png`
- `E_rt_diag_p2_t90s_s0_1_selfkill_by_bomb.png`
- `E_rt_diag_p2_t90s_s0_1_survival_MonteCarlo_vs_opp_by_size.png`
- `E_rt_diag_p2_t90s_s0_1_survival_Planner_vs_opp_by_size.png`
- `E_rt_diag_p2_t90s_s0_1_survival_RandomSafe_vs_opp_by_size.png`
- `E_rt_diag_p2_t90s_s0_1_survival_by_board_size.png`
- `E_rt_diag_p2_t90s_s0_1_survival_by_box_density.png`
- `E_rt_diag_p2_t90s_s0_1_survival_by_floor.png`

