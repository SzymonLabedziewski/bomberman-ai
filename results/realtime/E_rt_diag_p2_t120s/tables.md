# Raport diagnostyczny i statystyczny Realtime (`E_rt_diag_p2_t120s_20261105_113106`)

Źródło CSV: `E_rt_diag_p2_t120s_20261105_113106.csv`.
Łącznie gier: **55440**, wierszy graczy: **110880**.
Wyniki zapisane w: `/mnt/c/Users/DELL/Documents/Bomberman/results/realtime/E_rt_diag_p2_t120s_20261105_113106` (oddzielnie od klasycznego trybu).

## 1. Ogólny ranking botów (wszystkie rozgrywki łącznie)

| bot | gry | W | R | P | wygrane | CI od | CI do | śr. miejsce | czas przeżycia [s] | śmierć od własnej bomby | bomby/grę | skrzynie/grę | kopnięcia/grę | rzuty/grę | nagrody/grę | BombUp/grę | FireUp/grę | SpeedUp/grę | Kick/grę | Throw/grę | decyzja śr. [ms] | CPU/grę [ms] | ops/ruch | energia/grę [mWh] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| RandomSafe | 36960 | 9706 | 1812 | 25442 | 26.3% | 25.8% | 26.7% | 1.69 | 12.68 | 61.4% | 4.75 | 4.23 | 1.26 | 0.36 | 1.12 | 0.28 | 0.28 | 0.28 | 0.14 | 0.14 | 0.88 | 74.87 | 3.47 | 0.31 |
| Planner | 36960 | 26564 | 1758 | 8638 | 71.9% | 71.4% | 72.3% | 1.23 | 15.04 | 14.6% | 4.95 | 3.23 | 1.32 | 0.15 | 1.08 | 0.27 | 0.27 | 0.27 | 0.13 | 0.14 | 1.32 | 127.37 | 5.50 | 0.53 |
| MonteCarlo | 36960 | 16538 | 1694 | 18728 | 44.7% | 44.2% | 45.3% | 1.51 | 12.84 | 47.4% | 6.32 | 4.92 | 0.60 | 0.29 | 1.34 | 0.34 | 0.33 | 0.34 | 0.17 | 0.17 | 12.58 | 888.80 | 119.11 | 3.70 |

## 2. Wyniki head-to-head w składach (kto z kim)

| gracze | skład | bot | gry | W | R | P | wygrane | remisy | śr. miejsce | czas przeżycia [s] | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2 | Planner vs MonteCarlo | Planner | 18480 | 12427 | 820 | 5233 | 67.2% | 4.4% | 1.28 | 15.20 | 1.21 |
| 2 | Planner vs MonteCarlo | MonteCarlo | 18480 | 5233 | 820 | 12427 | 28.3% | 4.4% | 1.67 | 15.20 | 13.18 |
| 2 | RandomSafe vs MonteCarlo | RandomSafe | 18480 | 6301 | 874 | 11305 | 34.1% | 4.7% | 1.61 | 10.48 | 0.79 |
| 2 | RandomSafe vs MonteCarlo | MonteCarlo | 18480 | 11305 | 874 | 6301 | 61.2% | 4.7% | 1.34 | 10.48 | 11.98 |
| 2 | RandomSafe vs Planner | RandomSafe | 18480 | 3405 | 938 | 14137 | 18.4% | 5.1% | 1.76 | 14.88 | 0.97 |
| 2 | RandomSafe vs Planner | Planner | 18480 | 14137 | 938 | 3405 | 76.5% | 5.1% | 1.18 | 14.88 | 1.43 |

### Macierz zwycięstw 2p (odsetek wygranych wiersza przeciw kolumnie)

| bot \ przeciwnik | RandomSafe | Planner | MonteCarlo |
|---|---|---|---|
| RandomSafe | — | 18.4% | 34.1% |
| Planner | 76.5% | — | 67.2% |
| MonteCarlo | 61.2% | 28.3% | — |

## 3. Skuteczność wg liczby graczy (2 / 3 / 4)

| gracze | bot | gry | W | R | P | wygrane | remisy | śr. miejsce | czas przeżycia [s] | śmierć od własnej bomby | bomby/grę | nagrody/grę |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2 | Planner | 36960 | 26564 | 1758 | 8638 | 71.9% | 4.8% | 1.23 | 15.04 | 14.6% | 4.95 | 1.08 |
| 2 | MonteCarlo | 36960 | 16538 | 1694 | 18728 | 44.7% | 4.6% | 1.51 | 12.84 | 47.4% | 6.32 | 1.34 |
| 2 | RandomSafe | 36960 | 9706 | 1812 | 25442 | 26.3% | 4.9% | 1.69 | 12.68 | 61.4% | 4.75 | 1.12 |

## 4. Wpływ podłoża (grass / ice / sand / mixed)

| podłoże | bot | gry | wygrane | remisy | śr. miejsce | czas przeżycia [s] | śmierć od własnej bomby | kopnięcia/grę | rzuty/grę | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|---|---|
| grass | Planner | 9240 | 62.2% | 4.8% | 1.33 | 18.62 | 19.9% | 2.95 | 0.35 | 1.49 |
| grass | MonteCarlo | 9240 | 52.9% | 5.7% | 1.41 | 17.03 | 34.4% | 1.35 | 0.45 | 13.31 |
| ice | Planner | 9240 | 69.8% | 3.8% | 1.26 | 10.31 | 20.0% | 0.61 | 0.0982 | 1.23 |
| ice | MonteCarlo | 9240 | 43.8% | 4.4% | 1.52 | 9.66 | 49.7% | 0.20 | 0.15 | 13.29 |
| sand | Planner | 9240 | 87.2% | 6.3% | 1.06 | 17.58 | 0.5% | 0.12 | 0.0088 | 1.21 |
| sand | MonteCarlo | 9240 | 35.8% | 4.0% | 1.60 | 12.39 | 60.5% | 0.26 | 0.26 | 10.93 |
| mixed | Planner | 9240 | 68.3% | 4.1% | 1.28 | 13.66 | 18.0% | 1.59 | 0.15 | 1.35 |
| mixed | MonteCarlo | 9240 | 46.5% | 4.3% | 1.49 | 12.27 | 44.9% | 0.58 | 0.29 | 12.77 |
| grass | RandomSafe | 9240 | 27.2% | 4.9% | 1.68 | 16.23 | 51.4% | 2.72 | 0.64 | 1.03 |
| ice | RandomSafe | 9240 | 30.2% | 4.1% | 1.66 | 9.27 | 62.3% | 0.52 | 0.18 | 0.82 |
| sand | RandomSafe | 9240 | 18.7% | 6.4% | 1.75 | 13.25 | 73.8% | 0.49 | 0.26 | 0.73 |
| mixed | RandomSafe | 9240 | 29.0% | 4.2% | 1.67 | 11.98 | 58.1% | 1.29 | 0.36 | 0.93 |

## 5. Wpływ rozmiaru planszy (7×7 – 15×15): wyniki, przeżycie, koszt decyzji

| plansza | bot | gry | wygrane | remisy | czas przeżycia [s] | czas meczu [s] | śmierć od własnej bomby | decyzja śr. [ms] | CPU/grę [ms] | ops/ruch |
|---|---|---|---|---|---|---|---|---|---|---|
| 7 | MonteCarlo | 3696 | 47.9% | 6.2% | 10.56 | 10.56 | 39.6% | 33.43 | 2010.95 | 266.81 |
| 7 | Planner | 3696 | 68.0% | 5.1% | 11.93 | 11.93 | 11.3% | 1.44 | 114.32 | 6.44 |
| 7 | RandomSafe | 3696 | 25.5% | 5.9% | 9.21 | 9.21 | 58.6% | 0.84 | 50.32 | 3.29 |
| 9 | MonteCarlo | 7392 | 46.0% | 5.7% | 12.15 | 12.15 | 44.7% | 15.06 | 1057.86 | 160.36 |
| 9 | Planner | 7392 | 70.8% | 5.3% | 14.36 | 14.36 | 13.6% | 1.21 | 114.02 | 5.75 |
| 9 | RandomSafe | 7392 | 25.0% | 5.5% | 11.84 | 11.84 | 60.1% | 0.78 | 62.44 | 3.44 |
| 11 | MonteCarlo | 14784 | 44.8% | 4.3% | 13.06 | 13.06 | 47.8% | 10.16 | 767.16 | 102.90 |
| 11 | Planner | 14784 | 72.2% | 4.6% | 15.10 | 15.10 | 14.9% | 1.31 | 125.85 | 5.41 |
| 11 | RandomSafe | 14784 | 26.1% | 4.8% | 12.77 | 12.77 | 61.8% | 0.88 | 75.15 | 3.49 |
| 13 | MonteCarlo | 7392 | 43.8% | 3.8% | 13.79 | 13.79 | 50.2% | 7.49 | 587.43 | 67.89 |
| 13 | Planner | 7392 | 73.1% | 4.4% | 16.23 | 16.23 | 15.9% | 1.32 | 135.29 | 5.14 |
| 13 | RandomSafe | 7392 | 26.9% | 4.3% | 13.80 | 13.80 | 63.0% | 0.91 | 84.39 | 3.51 |
| 15 | MonteCarlo | 3696 | 40.7% | 3.2% | 13.70 | 13.70 | 53.3% | 6.59 | 517.83 | 56.16 |
| 15 | Planner | 3696 | 74.1% | 4.7% | 16.89 | 16.89 | 15.8% | 1.47 | 157.35 | 5.10 |
| 15 | RandomSafe | 3696 | 29.2% | 4.1% | 15.28 | 15.28 | 61.8% | 1.00 | 104.13 | 3.57 |

## 5b. Średni czas przeżycia na danym rozmiarze względem konkretnego przeciwnika (2p)

| plansza | bot | przeciwnik | gry | wygrane | czas przeżycia [s] | czas meczu [s] | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|
| 7 | MonteCarlo | Planner | 1848 | 34.5% | 13.27 | 13.27 | 36.26 |
| 7 | MonteCarlo | RandomSafe | 1848 | 61.2% | 7.84 | 7.84 | 30.61 |
| 7 | Planner | MonteCarlo | 1848 | 60.1% | 13.27 | 13.27 | 1.68 |
| 7 | Planner | RandomSafe | 1848 | 76.0% | 10.58 | 10.58 | 1.20 |
| 7 | RandomSafe | MonteCarlo | 1848 | 31.8% | 7.84 | 7.84 | 0.94 |
| 7 | RandomSafe | Planner | 1848 | 19.2% | 10.58 | 10.58 | 0.74 |
| 9 | MonteCarlo | Planner | 3696 | 29.4% | 14.67 | 14.67 | 15.60 |
| 9 | MonteCarlo | RandomSafe | 3696 | 62.6% | 9.63 | 9.63 | 14.51 |
| 9 | Planner | MonteCarlo | 3696 | 65.2% | 14.67 | 14.67 | 1.13 |
| 9 | Planner | RandomSafe | 3696 | 76.4% | 14.04 | 14.04 | 1.29 |
| 9 | RandomSafe | MonteCarlo | 3696 | 31.5% | 9.63 | 9.63 | 0.72 |
| 9 | RandomSafe | Planner | 3696 | 18.5% | 14.04 | 14.04 | 0.84 |
| 11 | MonteCarlo | Planner | 7392 | 28.0% | 15.40 | 15.40 | 10.50 |
| 11 | MonteCarlo | RandomSafe | 7392 | 61.7% | 10.72 | 10.72 | 9.83 |
| 11 | Planner | MonteCarlo | 7392 | 67.9% | 15.40 | 15.40 | 1.14 |
| 11 | Planner | RandomSafe | 7392 | 76.5% | 14.81 | 14.81 | 1.48 |
| 11 | RandomSafe | MonteCarlo | 7392 | 33.7% | 10.72 | 10.72 | 0.76 |
| 11 | RandomSafe | Planner | 7392 | 18.4% | 14.81 | 14.81 | 1.01 |
| 13 | MonteCarlo | Planner | 3696 | 26.8% | 16.22 | 16.22 | 7.75 |
| 13 | MonteCarlo | RandomSafe | 3696 | 60.7% | 11.36 | 11.36 | 7.22 |
| 13 | Planner | MonteCarlo | 3696 | 69.2% | 16.22 | 16.22 | 1.18 |
| 13 | Planner | RandomSafe | 3696 | 76.9% | 16.23 | 16.23 | 1.46 |
| 13 | RandomSafe | MonteCarlo | 3696 | 35.5% | 11.36 | 11.36 | 0.79 |
| 13 | RandomSafe | Planner | 3696 | 18.2% | 16.23 | 16.23 | 1.02 |
| 15 | MonteCarlo | Planner | 1848 | 24.4% | 15.31 | 15.31 | 6.82 |
| 15 | MonteCarlo | RandomSafe | 1848 | 57.0% | 12.09 | 12.09 | 6.37 |
| 15 | Planner | MonteCarlo | 1848 | 71.8% | 15.31 | 15.31 | 1.25 |
| 15 | Planner | RandomSafe | 1848 | 76.4% | 18.46 | 18.46 | 1.69 |
| 15 | RandomSafe | MonteCarlo | 1848 | 40.4% | 12.09 | 12.09 | 0.85 |
| 15 | RandomSafe | Planner | 1848 | 18.0% | 18.46 | 18.46 | 1.16 |

## 6. Wpływ zapalnika (3/4/5) i promienia startowego (1/2)

| zapalnik | promień | bot | gry | wygrane | remisy | śmierć od własnej bomby | czas przeżycia [s] | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|
| 3 | 1 | MonteCarlo | 6160 | 45.2% | 3.7% | 49.9% | 8.50 | 10.39 |
| 3 | 1 | Planner | 6160 | 75.5% | 3.1% | 13.3% | 9.32 | 1.14 |
| 3 | 1 | RandomSafe | 6160 | 24.4% | 3.0% | 70.1% | 7.44 | 0.75 |
| 3 | 2 | MonteCarlo | 6160 | 38.5% | 4.4% | 57.9% | 6.03 | 10.79 |
| 3 | 2 | Planner | 6160 | 89.7% | 3.4% | 2.2% | 6.65 | 1.15 |
| 3 | 2 | RandomSafe | 6160 | 16.2% | 3.6% | 81.1% | 4.10 | 0.74 |
| 4 | 1 | MonteCarlo | 6160 | 47.4% | 4.4% | 43.4% | 14.84 | 12.57 |
| 4 | 1 | Planner | 6160 | 60.9% | 5.3% | 23.8% | 17.16 | 1.33 |
| 4 | 1 | RandomSafe | 6160 | 34.2% | 5.3% | 51.0% | 16.08 | 0.90 |
| 4 | 2 | MonteCarlo | 6160 | 42.8% | 4.8% | 50.0% | 10.08 | 13.09 |
| 4 | 2 | Planner | 6160 | 78.5% | 4.1% | 9.9% | 11.46 | 1.31 |
| 4 | 2 | RandomSafe | 6160 | 21.9% | 4.6% | 69.1% | 8.70 | 0.85 |
| 5 | 1 | MonteCarlo | 6160 | 48.2% | 5.0% | 40.0% | 21.33 | 13.92 |
| 5 | 1 | Planner | 6160 | 59.3% | 6.7% | 21.9% | 25.87 | 1.53 |
| 5 | 1 | RandomSafe | 6160 | 33.3% | 6.7% | 44.5% | 23.39 | 1.03 |
| 5 | 2 | MonteCarlo | 6160 | 46.4% | 5.2% | 42.9% | 16.25 | 14.71 |
| 5 | 2 | Planner | 6160 | 67.4% | 5.9% | 16.4% | 19.78 | 1.46 |
| 5 | 2 | RandomSafe | 6160 | 27.5% | 6.2% | 52.5% | 16.39 | 0.98 |

## 7. Wpływ szansy wypadnięcia ulepszeń (0% – 100%)

| szansa power-up | bot | gry | wygrane | remisy | nagrody/grę | BombUp/grę | FireUp/grę | SpeedUp/grę | Kick/grę | Throw/grę | kopnięcia/grę | rzuty/grę | czas przeżycia [s] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0.00 | MonteCarlo | 3360 | 49.5% | 3.9% | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.69 | 0.00 | 14.82 |
| 0.00 | Planner | 3360 | 70.8% | 4.3% | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 1.77 | 0.00 | 17.20 |
| 0.00 | RandomSafe | 3360 | 23.4% | 4.5% | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 1.50 | 0.00 | 13.97 |
| 0.10 | MonteCarlo | 3360 | 48.6% | 4.7% | 0.35 | 0.0807 | 0.0938 | 0.0902 | 0.0351 | 0.0521 | 0.68 | 0.0967 | 14.06 |
| 0.10 | Planner | 3360 | 70.8% | 4.3% | 0.24 | 0.0631 | 0.0628 | 0.0613 | 0.0244 | 0.0268 | 1.57 | 0.0408 | 16.00 |
| 0.10 | RandomSafe | 3360 | 23.8% | 4.7% | 0.26 | 0.0622 | 0.0679 | 0.0631 | 0.0277 | 0.0408 | 1.29 | 0.15 | 13.26 |
| 0.20 | MonteCarlo | 3360 | 47.1% | 4.1% | 0.67 | 0.18 | 0.16 | 0.17 | 0.0887 | 0.0756 | 0.71 | 0.17 | 14.00 |
| 0.20 | Planner | 3360 | 71.0% | 4.7% | 0.50 | 0.13 | 0.12 | 0.13 | 0.0595 | 0.0679 | 1.56 | 0.11 | 15.78 |
| 0.20 | RandomSafe | 3360 | 25.2% | 4.7% | 0.51 | 0.13 | 0.13 | 0.12 | 0.0673 | 0.0571 | 1.35 | 0.19 | 13.26 |
| 0.30 | MonteCarlo | 3360 | 46.6% | 4.3% | 0.95 | 0.23 | 0.23 | 0.24 | 0.12 | 0.13 | 0.65 | 0.24 | 13.25 |
| 0.30 | Planner | 3360 | 70.8% | 4.4% | 0.70 | 0.17 | 0.17 | 0.18 | 0.0911 | 0.0807 | 1.41 | 0.11 | 15.30 |
| 0.30 | RandomSafe | 3360 | 25.6% | 5.1% | 0.75 | 0.19 | 0.19 | 0.19 | 0.0929 | 0.0899 | 1.29 | 0.28 | 12.85 |
| 0.40 | MonteCarlo | 3360 | 44.4% | 4.4% | 1.18 | 0.30 | 0.30 | 0.28 | 0.15 | 0.15 | 0.62 | 0.29 | 12.72 |
| 0.40 | Planner | 3360 | 72.4% | 4.4% | 0.94 | 0.24 | 0.24 | 0.22 | 0.12 | 0.11 | 1.35 | 0.15 | 15.03 |
| 0.40 | RandomSafe | 3360 | 26.2% | 5.1% | 0.94 | 0.25 | 0.23 | 0.23 | 0.12 | 0.11 | 1.29 | 0.36 | 12.75 |
| 0.50 | MonteCarlo | 3360 | 45.1% | 4.3% | 1.37 | 0.35 | 0.33 | 0.34 | 0.18 | 0.17 | 0.61 | 0.33 | 12.74 |
| 0.50 | Planner | 3360 | 72.5% | 4.8% | 1.06 | 0.26 | 0.27 | 0.25 | 0.13 | 0.14 | 1.38 | 0.17 | 15.16 |
| 0.50 | RandomSafe | 3360 | 25.4% | 4.7% | 1.12 | 0.28 | 0.28 | 0.28 | 0.14 | 0.14 | 1.32 | 0.40 | 12.88 |
| 0.60 | MonteCarlo | 3360 | 42.9% | 4.7% | 1.65 | 0.40 | 0.41 | 0.43 | 0.21 | 0.19 | 0.53 | 0.34 | 12.11 |
| 0.60 | Planner | 3360 | 72.6% | 4.8% | 1.30 | 0.32 | 0.32 | 0.33 | 0.17 | 0.16 | 1.16 | 0.19 | 14.47 |
| 0.60 | RandomSafe | 3360 | 27.3% | 4.8% | 1.36 | 0.32 | 0.34 | 0.36 | 0.17 | 0.17 | 1.17 | 0.48 | 12.31 |
| 0.70 | MonteCarlo | 3360 | 42.7% | 5.4% | 1.92 | 0.46 | 0.49 | 0.48 | 0.25 | 0.24 | 0.56 | 0.40 | 12.19 |
| 0.70 | Planner | 3360 | 71.6% | 5.3% | 1.53 | 0.37 | 0.38 | 0.38 | 0.18 | 0.20 | 1.09 | 0.21 | 13.98 |
| 0.70 | RandomSafe | 3360 | 27.8% | 5.2% | 1.58 | 0.39 | 0.40 | 0.39 | 0.19 | 0.20 | 1.19 | 0.56 | 12.04 |
| 0.80 | MonteCarlo | 3360 | 42.8% | 4.5% | 2.04 | 0.51 | 0.50 | 0.53 | 0.25 | 0.26 | 0.53 | 0.39 | 11.91 |
| 0.80 | Planner | 3360 | 72.5% | 4.9% | 1.70 | 0.40 | 0.43 | 0.44 | 0.20 | 0.22 | 1.12 | 0.25 | 14.31 |
| 0.80 | RandomSafe | 3360 | 27.6% | 5.0% | 1.79 | 0.45 | 0.43 | 0.47 | 0.23 | 0.21 | 1.14 | 0.48 | 11.99 |
| 0.90 | MonteCarlo | 3360 | 42.1% | 5.2% | 2.24 | 0.55 | 0.55 | 0.56 | 0.29 | 0.29 | 0.50 | 0.45 | 11.78 |
| 0.90 | Planner | 3360 | 72.7% | 5.4% | 1.83 | 0.45 | 0.46 | 0.44 | 0.24 | 0.23 | 1.04 | 0.21 | 14.24 |
| 0.90 | RandomSafe | 3360 | 27.3% | 5.0% | 1.96 | 0.50 | 0.49 | 0.49 | 0.24 | 0.24 | 1.16 | 0.55 | 12.23 |
| 1.00 | MonteCarlo | 3360 | 40.4% | 5.0% | 2.41 | 0.64 | 0.58 | 0.59 | 0.30 | 0.30 | 0.50 | 0.45 | 11.65 |
| 1.00 | Planner | 3360 | 72.9% | 4.9% | 2.07 | 0.53 | 0.53 | 0.51 | 0.26 | 0.24 | 1.03 | 0.24 | 13.98 |
| 1.00 | RandomSafe | 3360 | 29.2% | 5.1% | 2.04 | 0.52 | 0.50 | 0.52 | 0.27 | 0.24 | 1.10 | 0.50 | 11.97 |

## 7b. Rozbicie zebranych ulepszeń na typy (mecze z powerup_rate > 0)

| bot | gry | nagrody/grę | BombUp/grę | FireUp/grę | SpeedUp/grę | Kick/grę | Throw/grę | kopnięcia/grę | rzuty/grę |
|---|---|---|---|---|---|---|---|---|---|
| RandomSafe | 33600 | 1.23 | 0.31 | 0.31 | 0.31 | 0.15 | 0.15 | 1.23 | 0.40 |
| Planner | 33600 | 1.19 | 0.29 | 0.30 | 0.29 | 0.15 | 0.15 | 1.27 | 0.17 |
| MonteCarlo | 33600 | 1.48 | 0.37 | 0.36 | 0.37 | 0.19 | 0.19 | 0.59 | 0.31 |

## 8. Wpływ zagęszczenia skrzyń (10% – 70%)

| gęstość skrzyń | bot | gry | wygrane | remisy | czas przeżycia [s] | czas meczu [s] | skrzynie/grę | nagrody/grę | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|---|
| 0.10 | MonteCarlo | 5280 | 46.9% | 6.3% | 11.45 | 11.45 | 1.19 | 0.32 | 11.78 |
| 0.10 | Planner | 5280 | 65.4% | 5.2% | 12.50 | 12.50 | 0.62 | 0.26 | 1.98 |
| 0.10 | RandomSafe | 5280 | 28.9% | 6.1% | 11.23 | 11.23 | 1.37 | 0.29 | 1.09 |
| 0.20 | MonteCarlo | 5280 | 47.7% | 5.7% | 11.86 | 11.86 | 2.55 | 0.70 | 12.09 |
| 0.20 | Planner | 5280 | 67.3% | 4.9% | 12.99 | 12.99 | 1.37 | 0.54 | 1.70 |
| 0.20 | RandomSafe | 5280 | 27.0% | 5.3% | 11.52 | 11.52 | 2.33 | 0.56 | 0.99 |
| 0.30 | MonteCarlo | 5280 | 46.3% | 5.0% | 12.51 | 12.51 | 4.11 | 1.14 | 12.45 |
| 0.30 | Planner | 5280 | 70.8% | 4.6% | 14.18 | 14.18 | 2.39 | 0.84 | 1.40 |
| 0.30 | RandomSafe | 5280 | 25.7% | 4.9% | 12.06 | 12.06 | 3.36 | 0.85 | 0.90 |
| 0.40 | MonteCarlo | 5280 | 46.2% | 4.2% | 13.00 | 13.00 | 5.34 | 1.49 | 12.72 |
| 0.40 | Planner | 5280 | 71.7% | 5.0% | 15.54 | 15.54 | 3.38 | 1.12 | 1.21 |
| 0.40 | RandomSafe | 5280 | 25.1% | 4.8% | 12.99 | 12.99 | 4.33 | 1.17 | 0.84 |
| 0.50 | MonteCarlo | 5280 | 44.6% | 3.7% | 13.26 | 13.26 | 6.28 | 1.71 | 12.81 |
| 0.50 | Planner | 5280 | 74.1% | 4.3% | 16.03 | 16.03 | 4.09 | 1.31 | 1.06 |
| 0.50 | RandomSafe | 5280 | 25.0% | 4.5% | 13.19 | 13.19 | 5.15 | 1.34 | 0.79 |
| 0.60 | MonteCarlo | 5280 | 41.9% | 3.8% | 13.68 | 13.68 | 7.13 | 1.93 | 13.05 |
| 0.60 | Planner | 5280 | 75.8% | 4.9% | 16.63 | 16.63 | 4.96 | 1.60 | 0.98 |
| 0.60 | RandomSafe | 5280 | 25.7% | 4.4% | 13.53 | 13.53 | 6.05 | 1.66 | 0.77 |
| 0.70 | MonteCarlo | 5280 | 39.7% | 3.4% | 14.12 | 14.12 | 7.85 | 2.13 | 13.15 |
| 0.70 | Planner | 5280 | 78.0% | 4.4% | 17.40 | 17.40 | 5.84 | 1.88 | 0.92 |
| 0.70 | RandomSafe | 5280 | 26.3% | 4.2% | 14.26 | 14.26 | 7.03 | 1.98 | 0.75 |

## 9. Porównanie: ulepszenia wyłączone (rate=0%) vs włączone (rate>0%) — w tym kick/throw (= fizyka interaktywna)

| bot | WR (bez ulepszeń) | WR (z ulepszeniami) | zmiana WR [p.p.] | self-kill (bez) | self-kill (z) | kopnięcia (bez) | kopnięcia (z) | rzuty (bez) | rzuty (z) | decyzja [ms] (bez) | decyzja [ms] (z) | CPU/grę [ms] (bez) | CPU/grę [ms] (z) | ops/ruch (bez) | ops/ruch (z) | energia/grę [mWh] (bez) | energia/grę [mWh] (z) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| RandomSafe | 23.4% | 26.6% | 3.19 | 63.6% | 61.2% | 1.50 | 1.23 | 0.00 | 0.40 | 0.84 | 0.88 | 77.71 | 74.59 | 3.43 | 3.47 | 0.32 | 0.31 |
| Planner | 70.8% | 72.0% | 1.21 | 16.3% | 14.4% | 1.77 | 1.27 | 0.00 | 0.17 | 1.27 | 1.33 | 138.64 | 126.24 | 5.39 | 5.51 | 0.58 | 0.53 |
| MonteCarlo | 49.5% | 44.3% | -5.22 | 42.2% | 47.9% | 0.69 | 0.59 | 0.00 | 0.31 | 12.58 | 12.58 | 973.88 | 880.30 | 119.23 | 119.09 | 4.06 | 3.67 |

## 10. Zużycie zasobów obliczeniowych, pamięci i energii (założenie 15 W procesora)

| bot | gry | decyzja śr. [ms] | max decyzja [ms] | CPU/ruch [ms] | CPU/grę [ms] | ops/ruch | ops/grę | RAM śr. [KiB] | RAM max [KiB] | energia/grę [mWh] |
|---|---|---|---|---|---|---|---|---|---|---|
| RandomSafe | 36960 | 0.88 | 96.66 | 0.85 | 74.87 | 3.47 | 275.17 | 60575.15 | 60888.00 | 0.31 |
| Planner | 36960 | 1.32 | 129.11 | 1.28 | 127.37 | 5.50 | 511.70 | 60556.26 | 60888.00 | 0.53 |
| MonteCarlo | 36960 | 12.58 | 763.92 | 12.20 | 888.80 | 119.11 | 8199.51 | 60465.03 | 60852.00 | 3.70 |

## 11. Efektywność botów (skuteczność vs koszt CPU / energii) — analog `bot_efficiency_cost`

| bot | gry | wygrane | decyzja śr. [ms] | CPU/grę [ms] | ops/ruch | energia/grę [mWh] | wygrane / Wh | WR / s CPU | CPU [ms] / WR |
|---|---|---|---|---|---|---|---|---|---|
| RandomSafe | 36960 | 26.3% | 0.88 | 74.87 | 3.47 | 0.31 | 841.78 | 3.51 | 285.11 |
| Planner | 36960 | 71.9% | 1.32 | 127.37 | 5.50 | 0.53 | 1354.29 | 5.64 | 177.22 |
| MonteCarlo | 36960 | 44.7% | 12.58 | 888.80 | 119.11 | 3.70 | 120.83 | 0.50 | 1986.34 |

## 11b. Ekonomia względem MonteCarlo (tańszy bot jako przeciwnik w rozrywce)

| bot | bot odniesienia | wygrane | CPU odniesienia/grę [ms] | CPU bota/grę [ms] | oszczędność CPU/grę [ms] | oszczędność energii/grę [mWh] | próg opłacalności vs MC [gier] |
|---|---|---|---|---|---|---|---|
| RandomSafe | MonteCarlo | 26.3% | 888.80 | 74.87 | 813.93 | 3.39 | 12 |
| Planner | MonteCarlo | 71.9% | 888.80 | 127.37 | 761.43 | 3.17 | 7 |

_Założenie mocy CPU: **15 W**. `breakeven_vs_mc_games` = ile gier tańszego bota zużywa łącznie tyle energii, co **jedna** gra MonteCarlo._

## 12. Trudność przeciwnika a zużycie zasobów (2p): difficulty = ogólny WR przeciwnika; challenge_cost = CPU×difficulty

| bot | przeciwnik | trudność przeciwnika | gry | wygrane | czas przeżycia [s] | decyzja śr. [ms] | CPU/grę [ms] | energia/grę [mWh] | koszt wyzwania [ms CPU] |
|---|---|---|---|---|---|---|---|---|---|
| MonteCarlo | Planner | 71.9% | 18480 | 28.3% | 15.20 | 13.18 | 1069.86 | 4.46 | 768.93 |
| MonteCarlo | RandomSafe | 26.3% | 18480 | 61.2% | 10.48 | 11.98 | 707.74 | 2.95 | 185.86 |
| Planner | MonteCarlo | 44.7% | 18480 | 67.2% | 15.20 | 1.21 | 115.84 | 0.48 | 51.83 |
| Planner | RandomSafe | 26.3% | 18480 | 76.5% | 14.88 | 1.43 | 138.90 | 0.58 | 36.48 |
| RandomSafe | Planner | 71.9% | 18480 | 18.4% | 14.88 | 0.97 | 92.76 | 0.39 | 66.67 |
| RandomSafe | MonteCarlo | 44.7% | 18480 | 34.1% | 10.48 | 0.79 | 56.99 | 0.24 | 25.50 |

## Indeks wykresów

- `E_rt_diag_p2_t120s_20261105_113106_bot_efficiency_cost.png`
- `E_rt_diag_p2_t120s_20261105_113106_by_board_size.png`
- `E_rt_diag_p2_t120s_20261105_113106_by_bomb_params.png`
- `E_rt_diag_p2_t120s_20261105_113106_by_box_density.png`
- `E_rt_diag_p2_t120s_20261105_113106_by_floor.png`
- `E_rt_diag_p2_t120s_20261105_113106_by_powerup_rate.png`
- `E_rt_diag_p2_t120s_20261105_113106_cpu_ms_overall.png`
- `E_rt_diag_p2_t120s_20261105_113106_decision_by_board_size.png`
- `E_rt_diag_p2_t120s_20261105_113106_decision_ms_overall.png`
- `E_rt_diag_p2_t120s_20261105_113106_difficulty_vs_energy.png`
- `E_rt_diag_p2_t120s_20261105_113106_energy_mwh_overall.png`
- `E_rt_diag_p2_t120s_20261105_113106_h2h_heatmap.png`
- `E_rt_diag_p2_t120s_20261105_113106_head_to_head.png`
- `E_rt_diag_p2_t120s_20261105_113106_ops_by_board_size.png`
- `E_rt_diag_p2_t120s_20261105_113106_overall_winrate.png`
- `E_rt_diag_p2_t120s_20261105_113106_pickups_by_powerup_rate.png`
- `E_rt_diag_p2_t120s_20261105_113106_powerup_types.png`
- `E_rt_diag_p2_t120s_20261105_113106_powerups_on_off_cost.png`
- `E_rt_diag_p2_t120s_20261105_113106_powerups_on_off_physics_actions.png`
- `E_rt_diag_p2_t120s_20261105_113106_powerups_on_off_winrate.png`
- `E_rt_diag_p2_t120s_20261105_113106_resources_vs_opp_MonteCarlo.png`
- `E_rt_diag_p2_t120s_20261105_113106_resources_vs_opp_Planner.png`
- `E_rt_diag_p2_t120s_20261105_113106_resources_vs_opp_RandomSafe.png`
- `E_rt_diag_p2_t120s_20261105_113106_selfkill_by_bomb.png`
- `E_rt_diag_p2_t120s_20261105_113106_survival_MonteCarlo_vs_opp_by_size.png`
- `E_rt_diag_p2_t120s_20261105_113106_survival_Planner_vs_opp_by_size.png`
- `E_rt_diag_p2_t120s_20261105_113106_survival_RandomSafe_vs_opp_by_size.png`
- `E_rt_diag_p2_t120s_20261105_113106_survival_by_board_size.png`
- `E_rt_diag_p2_t120s_20261105_113106_survival_by_box_density.png`
- `E_rt_diag_p2_t120s_20261105_113106_survival_by_floor.png`

