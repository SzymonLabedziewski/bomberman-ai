# Raport diagnostyczny i statystyczny Realtime (`E_rt_diag_p34_t120s_s0_1`)

Źródło CSV: `E_rt_diag_p34_t120s_s0_1.csv`.
Łącznie gier: **7392**, wierszy graczy: **27720**.
Wyniki zapisane w: `results/eval_bots_v7_ffa/realtime/E_rt_diag_p34_t120s_s0_1` (oddzielnie od klasycznego trybu).

## 1. Ogólny ranking botów (wszystkie rozgrywki łącznie)

| bot | gry | W | R | P | wygrane | CI od | CI do | śr. miejsce | czas przeżycia [s] | śmierć od własnej bomby | bomby/grę | skrzynie/grę | kopnięcia/grę | rzuty/grę | nagrody/grę | BombUp/grę | FireUp/grę | SpeedUp/grę | Kick/grę | Throw/grę | decyzja śr. [ms] | CPU/grę [ms] | ops/ruch | energia/grę [mWh] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| RandomSafe | 9240 | 232 | 7551 | 1457 | 2.5% | 2.2% | 2.9% | 2.20 | 79.96 | 36.0% | 14.44 | 3.62 | 2.78 | 0.21 | 1.06 | 0.26 | 0.24 | 0.26 | 0.18 | 0.12 | 0.74 | 405.48 | 3.96 | 1.69 |
| Planner | 9240 | 510 | 7496 | 1234 | 5.5% | 5.1% | 6.0% | 1.79 | 91.03 | 24.4% | 38.21 | 4.02 | 3.36 | 2.32 | 1.51 | 0.40 | 0.38 | 0.39 | 0.14 | 0.19 | 1.60 | 952.89 | 8.75 | 3.97 |
| MonteCarlo | 9240 | 615 | 7667 | 958 | 6.7% | 6.2% | 7.2% | 1.59 | 98.99 | 12.7% | 12.74 | 0.65 | 1.28 | 0.26 | 1.08 | 0.29 | 0.28 | 0.28 | 0.10 | 0.13 | 3.75 | 1804.48 | 71.19 | 7.52 |

## 2. Wyniki head-to-head w składach (kto z kim)

| gracze | skład | bot | gry | W | R | P | wygrane | remisy | śr. miejsce | czas przeżycia [s] | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 4 | MonteCarlo vs MonteCarlo vs RandomSafe vs Planner | MonteCarlo | 3696 | 139 | 3264 | 293 | 3.8% | 88.3% | 1.66 | 101.57 | 4.01 |
| 4 | MonteCarlo vs MonteCarlo vs RandomSafe vs Planner | RandomSafe | 1848 | 21 | 1632 | 195 | 1.1% | 88.3% | 2.34 | 81.47 | 0.78 |
| 4 | MonteCarlo vs MonteCarlo vs RandomSafe vs Planner | Planner | 1848 | 56 | 1632 | 160 | 3.0% | 88.3% | 1.89 | 93.40 | 1.83 |
| 4 | Planner vs Planner vs RandomSafe vs MonteCarlo | Planner | 3696 | 198 | 2922 | 576 | 5.4% | 79.1% | 1.92 | 87.33 | 1.66 |
| 4 | Planner vs Planner vs RandomSafe vs MonteCarlo | RandomSafe | 1848 | 57 | 1461 | 330 | 3.1% | 79.1% | 2.39 | 74.07 | 0.79 |
| 4 | Planner vs Planner vs RandomSafe vs MonteCarlo | MonteCarlo | 1848 | 132 | 1461 | 255 | 7.1% | 79.1% | 1.71 | 94.50 | 3.94 |
| 3 | RandomSafe vs Planner vs MonteCarlo | RandomSafe | 1848 | 75 | 1426 | 347 | 4.1% | 77.2% | 1.82 | 84.29 | 0.62 |
| 3 | RandomSafe vs Planner vs MonteCarlo | Planner | 1848 | 151 | 1426 | 271 | 8.2% | 77.2% | 1.44 | 95.42 | 1.26 |
| 3 | RandomSafe vs Planner vs MonteCarlo | MonteCarlo | 1848 | 196 | 1426 | 226 | 10.6% | 77.2% | 1.38 | 98.04 | 3.04 |
| 4 | RandomSafe vs RandomSafe vs Planner vs MonteCarlo | RandomSafe | 3696 | 79 | 3032 | 585 | 2.1% | 82.0% | 2.23 | 79.98 | 0.75 |
| 4 | RandomSafe vs RandomSafe vs Planner vs MonteCarlo | Planner | 1848 | 105 | 1516 | 227 | 5.7% | 82.0% | 1.79 | 91.65 | 1.57 |
| 4 | RandomSafe vs RandomSafe vs Planner vs MonteCarlo | MonteCarlo | 1848 | 148 | 1516 | 184 | 8.0% | 82.0% | 1.54 | 99.28 | 3.76 |

## 2b. Skuteczność bota, gdy w meczu uczestniczy dany rywal (2p / 3p / 4p)

| gracze | bot | przeciwnik | gry | W | R | P | wygrane | remisy | śr. miejsce | czas przeżycia [s] | śmierć od własnej bomby | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 3 | MonteCarlo | Planner | 1848 | 196 | 1426 | 226 | 10.6% | 77.2% | 1.38 | 98.04 | 10.2% | 3.04 |
| 3 | MonteCarlo | RandomSafe | 1848 | 196 | 1426 | 226 | 10.6% | 77.2% | 1.38 | 98.04 | 10.2% | 3.04 |
| 3 | Planner | MonteCarlo | 1848 | 151 | 1426 | 271 | 8.2% | 77.2% | 1.44 | 95.42 | 20.5% | 1.26 |
| 3 | Planner | RandomSafe | 1848 | 151 | 1426 | 271 | 8.2% | 77.2% | 1.44 | 95.42 | 20.5% | 1.26 |
| 3 | RandomSafe | MonteCarlo | 1848 | 75 | 1426 | 347 | 4.1% | 77.2% | 1.82 | 84.29 | 34.1% | 0.62 |
| 3 | RandomSafe | Planner | 1848 | 75 | 1426 | 347 | 4.1% | 77.2% | 1.82 | 84.29 | 34.1% | 0.62 |
| 4 | MonteCarlo | MonteCarlo | 3696 | 139 | 3264 | 293 | 3.8% | 88.3% | 1.66 | 101.57 | 13.9% | 4.01 |
| 4 | MonteCarlo | Planner | 7392 | 419 | 6241 | 732 | 5.7% | 84.4% | 1.64 | 99.23 | 13.3% | 3.93 |
| 4 | MonteCarlo | RandomSafe | 7392 | 419 | 6241 | 732 | 5.7% | 84.4% | 1.64 | 99.23 | 13.3% | 3.93 |
| 4 | Planner | MonteCarlo | 7392 | 359 | 6070 | 963 | 4.9% | 82.1% | 1.88 | 89.93 | 25.3% | 1.68 |
| 4 | Planner | Planner | 3696 | 198 | 2922 | 576 | 5.4% | 79.1% | 1.92 | 87.33 | 27.1% | 1.66 |
| 4 | Planner | RandomSafe | 7392 | 359 | 6070 | 963 | 4.9% | 82.1% | 1.88 | 89.93 | 25.3% | 1.68 |
| 4 | RandomSafe | MonteCarlo | 7392 | 157 | 6125 | 1110 | 2.1% | 82.9% | 2.30 | 78.87 | 36.4% | 0.77 |
| 4 | RandomSafe | Planner | 7392 | 157 | 6125 | 1110 | 2.1% | 82.9% | 2.30 | 78.87 | 36.4% | 0.77 |
| 4 | RandomSafe | RandomSafe | 3696 | 79 | 3032 | 585 | 2.1% | 82.0% | 2.23 | 79.98 | 35.1% | 0.75 |

## 3. Skuteczność wg liczby graczy (2 / 3 / 4)

| gracze | bot | gry | W | R | P | wygrane | remisy | śr. miejsce | czas przeżycia [s] | śmierć od własnej bomby | bomby/grę | nagrody/grę |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 4 | MonteCarlo | 7392 | 419 | 6241 | 732 | 5.7% | 84.4% | 1.64 | 99.23 | 13.3% | 12.79 | 1.02 |
| 4 | RandomSafe | 7392 | 157 | 6125 | 1110 | 2.1% | 82.9% | 2.30 | 78.87 | 36.4% | 14.31 | 1.00 |
| 4 | Planner | 7392 | 359 | 6070 | 963 | 4.9% | 82.1% | 1.88 | 89.93 | 25.3% | 37.40 | 1.41 |
| 3 | RandomSafe | 1848 | 75 | 1426 | 347 | 4.1% | 77.2% | 1.82 | 84.29 | 34.1% | 14.96 | 1.30 |
| 3 | Planner | 1848 | 151 | 1426 | 271 | 8.2% | 77.2% | 1.44 | 95.42 | 20.5% | 41.41 | 1.92 |
| 3 | MonteCarlo | 1848 | 196 | 1426 | 226 | 10.6% | 77.2% | 1.38 | 98.04 | 10.2% | 12.52 | 1.32 |

## 3b. Liczba graczy × podłoże (jak zmienia się przewaga na lodzie/piasku przy 2/3/4 graczach)

| gracze | podłoże | bot | gry | wygrane | śr. miejsce | czas przeżycia [s] | śmierć od własnej bomby | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|
| 3 | grass | MonteCarlo | 462 | 4.3% | 1.40 | 102.64 | 10.8% | 3.27 |
| 3 | grass | Planner | 462 | 6.1% | 1.35 | 102.12 | 15.8% | 1.40 |
| 3 | grass | RandomSafe | 462 | 3.2% | 1.70 | 93.57 | 24.9% | 0.74 |
| 3 | ice | MonteCarlo | 462 | 24.7% | 1.49 | 83.14 | 12.6% | 2.94 |
| 3 | ice | Planner | 462 | 13.0% | 1.76 | 75.79 | 35.1% | 1.10 |
| 3 | ice | RandomSafe | 462 | 6.7% | 1.90 | 75.60 | 40.3% | 0.59 |
| 3 | mixed | MonteCarlo | 462 | 9.7% | 1.41 | 97.87 | 13.0% | 3.20 |
| 3 | mixed | Planner | 462 | 8.9% | 1.53 | 93.47 | 24.5% | 1.33 |
| 3 | mixed | RandomSafe | 462 | 5.0% | 1.81 | 86.61 | 31.0% | 0.69 |
| 3 | sand | MonteCarlo | 462 | 3.7% | 1.20 | 108.51 | 4.5% | 2.73 |
| 3 | sand | Planner | 462 | 4.8% | 1.13 | 110.28 | 6.5% | 1.22 |
| 3 | sand | RandomSafe | 462 | 1.3% | 1.86 | 81.36 | 40.3% | 0.47 |
| 4 | grass | MonteCarlo | 1848 | 2.1% | 1.70 | 101.00 | 13.6% | 4.52 |
| 4 | grass | Planner | 1848 | 3.0% | 1.85 | 94.48 | 21.3% | 1.85 |
| 4 | grass | RandomSafe | 1848 | 1.4% | 2.19 | 86.48 | 27.4% | 0.95 |
| 4 | ice | MonteCarlo | 1848 | 13.1% | 1.79 | 89.16 | 16.9% | 3.60 |
| 4 | ice | Planner | 1848 | 8.4% | 2.30 | 71.03 | 40.4% | 1.48 |
| 4 | ice | RandomSafe | 1848 | 4.7% | 2.41 | 70.26 | 43.3% | 0.70 |
| 4 | mixed | MonteCarlo | 1848 | 5.7% | 1.74 | 96.86 | 15.4% | 4.07 |
| 4 | mixed | Planner | 1848 | 4.7% | 1.98 | 87.35 | 27.4% | 1.72 |
| 4 | mixed | RandomSafe | 1848 | 1.9% | 2.31 | 79.99 | 34.6% | 0.83 |
| 4 | sand | MonteCarlo | 1848 | 1.7% | 1.34 | 109.91 | 7.3% | 3.52 |
| 4 | sand | Planner | 1848 | 3.3% | 1.39 | 106.85 | 12.2% | 1.67 |
| 4 | sand | RandomSafe | 1848 | 0.5% | 2.28 | 78.77 | 40.4% | 0.59 |

## 3c. Liczba graczy × rozmiar planszy (ciasnota mapy przy 2/3/4 graczach)

| gracze | plansza | bot | gry | wygrane | śr. miejsce | czas przeżycia [s] | śmierć od własnej bomby | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|
| 3 | 9 | MonteCarlo | 1848 | 10.6% | 1.38 | 98.04 | 10.2% | 3.04 |
| 3 | 9 | Planner | 1848 | 8.2% | 1.44 | 95.42 | 20.5% | 1.26 |
| 3 | 9 | RandomSafe | 1848 | 4.1% | 1.82 | 84.29 | 34.1% | 0.62 |
| 4 | 9 | MonteCarlo | 7392 | 5.7% | 1.64 | 99.23 | 13.3% | 3.93 |
| 4 | 9 | Planner | 7392 | 4.9% | 1.88 | 89.93 | 25.3% | 1.68 |
| 4 | 9 | RandomSafe | 7392 | 2.1% | 2.30 | 78.87 | 36.4% | 0.77 |

## 3d. Liczba graczy × gęstość skrzyń

| gracze | gęstość skrzyń | bot | gry | wygrane | śr. miejsce | czas przeżycia [s] | skrzynie/grę | nagrody/grę |
|---|---|---|---|---|---|---|---|---|
| 3 | 0.10 | MonteCarlo | 264 | 6.4% | 1.35 | 103.94 | 0.18 | 0.38 |
| 3 | 0.10 | Planner | 264 | 6.4% | 1.37 | 101.09 | 1.45 | 0.56 |
| 3 | 0.10 | RandomSafe | 264 | 2.7% | 1.81 | 89.05 | 1.16 | 0.29 |
| 3 | 0.20 | MonteCarlo | 264 | 12.5% | 1.32 | 98.01 | 0.35 | 0.69 |
| 3 | 0.20 | Planner | 264 | 8.0% | 1.36 | 96.79 | 2.63 | 1.12 |
| 3 | 0.20 | RandomSafe | 264 | 3.0% | 1.91 | 79.98 | 2.24 | 0.59 |
| 3 | 0.30 | MonteCarlo | 264 | 8.7% | 1.32 | 98.97 | 0.56 | 1.08 |
| 3 | 0.30 | Planner | 264 | 8.3% | 1.43 | 94.70 | 4.02 | 1.59 |
| 3 | 0.30 | RandomSafe | 264 | 3.8% | 1.87 | 82.85 | 3.23 | 0.88 |
| 3 | 0.40 | MonteCarlo | 264 | 11.0% | 1.38 | 96.94 | 0.72 | 1.33 |
| 3 | 0.40 | Planner | 264 | 8.0% | 1.41 | 97.12 | 5.09 | 2.06 |
| 3 | 0.40 | RandomSafe | 264 | 5.7% | 1.86 | 80.78 | 4.42 | 1.18 |
| 3 | 0.50 | MonteCarlo | 264 | 14.0% | 1.38 | 96.28 | 0.95 | 1.82 |
| 3 | 0.50 | Planner | 264 | 9.1% | 1.55 | 90.16 | 6.02 | 2.22 |
| 3 | 0.50 | RandomSafe | 264 | 4.9% | 1.72 | 86.66 | 5.66 | 1.63 |
| 3 | 0.60 | MonteCarlo | 264 | 10.2% | 1.40 | 98.25 | 1.18 | 1.91 |
| 3 | 0.60 | Planner | 264 | 9.8% | 1.46 | 94.19 | 7.37 | 2.80 |
| 3 | 0.60 | RandomSafe | 264 | 3.4% | 1.86 | 83.73 | 6.62 | 1.96 |
| 3 | 0.70 | MonteCarlo | 264 | 11.4% | 1.48 | 93.91 | 1.45 | 2.05 |
| 3 | 0.70 | Planner | 264 | 7.6% | 1.52 | 93.86 | 8.11 | 3.06 |
| 3 | 0.70 | RandomSafe | 264 | 4.9% | 1.70 | 86.96 | 7.59 | 2.55 |
| 4 | 0.10 | MonteCarlo | 1056 | 5.0% | 1.63 | 101.20 | 0.14 | 0.27 |
| 4 | 0.10 | Planner | 1056 | 3.5% | 1.76 | 93.94 | 1.09 | 0.41 |
| 4 | 0.10 | RandomSafe | 1056 | 1.6% | 2.29 | 81.18 | 0.88 | 0.23 |
| 4 | 0.20 | MonteCarlo | 1056 | 4.8% | 1.63 | 100.32 | 0.32 | 0.57 |
| 4 | 0.20 | Planner | 1056 | 4.2% | 1.85 | 91.68 | 2.06 | 0.73 |
| 4 | 0.20 | RandomSafe | 1056 | 2.7% | 2.29 | 80.09 | 1.64 | 0.49 |
| 4 | 0.30 | MonteCarlo | 1056 | 5.2% | 1.65 | 99.46 | 0.45 | 0.90 |
| 4 | 0.30 | Planner | 1056 | 5.1% | 1.88 | 90.14 | 2.96 | 1.07 |
| 4 | 0.30 | RandomSafe | 1056 | 1.5% | 2.29 | 78.81 | 2.53 | 0.70 |
| 4 | 0.40 | MonteCarlo | 1056 | 5.2% | 1.60 | 101.40 | 0.62 | 1.10 |
| 4 | 0.40 | Planner | 1056 | 4.2% | 1.91 | 89.57 | 3.84 | 1.44 |
| 4 | 0.40 | RandomSafe | 1056 | 2.7% | 2.26 | 81.23 | 3.50 | 1.03 |
| 4 | 0.50 | MonteCarlo | 1056 | 6.2% | 1.58 | 99.17 | 0.82 | 1.31 |
| 4 | 0.50 | Planner | 1056 | 5.5% | 1.94 | 87.82 | 4.70 | 1.70 |
| 4 | 0.50 | RandomSafe | 1056 | 1.6% | 2.34 | 77.54 | 4.22 | 1.22 |
| 4 | 0.60 | MonteCarlo | 1056 | 6.8% | 1.72 | 95.93 | 0.92 | 1.38 |
| 4 | 0.60 | Planner | 1056 | 6.7% | 1.93 | 87.18 | 5.44 | 2.09 |
| 4 | 0.60 | RandomSafe | 1056 | 2.4% | 2.32 | 76.61 | 5.32 | 1.54 |
| 4 | 0.70 | MonteCarlo | 1056 | 6.3% | 1.68 | 97.14 | 1.06 | 1.63 |
| 4 | 0.70 | Planner | 1056 | 4.8% | 1.89 | 89.18 | 6.42 | 2.45 |
| 4 | 0.70 | RandomSafe | 1056 | 2.5% | 2.31 | 76.67 | 5.84 | 1.83 |

## 4. Wpływ podłoża (grass / ice / sand / mixed)

| podłoże | bot | gry | wygrane | remisy | śr. miejsce | czas przeżycia [s] | śmierć od własnej bomby | kopnięcia/grę | rzuty/grę | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|---|---|
| grass | MonteCarlo | 2310 | 2.6% | 90.8% | 1.64 | 101.33 | 13.0% | 2.16 | 0.44 | 4.27 |
| grass | RandomSafe | 2310 | 1.8% | 90.2% | 2.09 | 87.90 | 26.9% | 5.49 | 0.31 | 0.91 |
| grass | Planner | 2310 | 3.6% | 89.9% | 1.75 | 96.01 | 20.2% | 6.64 | 3.09 | 1.76 |
| ice | MonteCarlo | 2310 | 15.5% | 65.2% | 1.73 | 87.96 | 16.0% | 0.81 | 0.16 | 3.47 |
| ice | RandomSafe | 2310 | 5.1% | 62.9% | 2.31 | 71.33 | 42.7% | 1.27 | 0.15 | 0.68 |
| ice | Planner | 2310 | 9.4% | 61.4% | 2.19 | 71.98 | 39.3% | 1.72 | 1.31 | 1.41 |
| sand | MonteCarlo | 2310 | 2.1% | 93.0% | 1.31 | 109.63 | 6.7% | 0.58 | 0.15 | 3.37 |
| sand | RandomSafe | 2310 | 0.7% | 91.7% | 2.20 | 79.29 | 40.4% | 0.78 | 0.15 | 0.56 |
| sand | Planner | 2310 | 3.6% | 91.6% | 1.34 | 107.54 | 11.1% | 0.90 | 2.32 | 1.58 |
| mixed | MonteCarlo | 2310 | 6.5% | 82.9% | 1.68 | 97.07 | 14.9% | 1.56 | 0.27 | 3.90 |
| mixed | RandomSafe | 2310 | 2.5% | 82.1% | 2.21 | 81.31 | 33.9% | 3.59 | 0.24 | 0.81 |
| mixed | Planner | 2310 | 5.5% | 81.7% | 1.89 | 88.58 | 26.8% | 4.17 | 2.54 | 1.64 |

## 5. Wpływ rozmiaru planszy (7×7 – 15×15): wyniki, przeżycie, koszt decyzji

| plansza | bot | gry | wygrane | remisy | czas przeżycia [s] | czas meczu [s] | śmierć od własnej bomby | decyzja śr. [ms] | CPU/grę [ms] | ops/ruch |
|---|---|---|---|---|---|---|---|---|---|---|
| 9 | MonteCarlo | 9240 | 6.7% | 83.0% | 98.99 | 111.30 | 12.7% | 3.75 | 1804.48 | 71.19 |
| 9 | Planner | 9240 | 5.5% | 81.1% | 91.03 | 110.22 | 24.4% | 1.60 | 952.89 | 8.75 |
| 9 | RandomSafe | 9240 | 2.5% | 81.7% | 79.96 | 110.52 | 36.0% | 0.74 | 405.48 | 3.96 |

## 5b. Średni czas przeżycia i wygrane na danym rozmiarze względem obecnego w meczu przeciwnika (2p/3p/4p)

| gracze | plansza | bot | przeciwnik | gry | wygrane | śr. miejsce | czas przeżycia [s] | czas meczu [s] | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|---|
| 3 | 9 | MonteCarlo | Planner | 1848 | 10.6% | 1.38 | 98.04 | 106.22 | 3.04 |
| 3 | 9 | MonteCarlo | RandomSafe | 1848 | 10.6% | 1.38 | 98.04 | 106.22 | 3.04 |
| 3 | 9 | Planner | MonteCarlo | 1848 | 8.2% | 1.44 | 95.42 | 106.22 | 1.26 |
| 3 | 9 | Planner | RandomSafe | 1848 | 8.2% | 1.44 | 95.42 | 106.22 | 1.26 |
| 3 | 9 | RandomSafe | MonteCarlo | 1848 | 4.1% | 1.82 | 84.29 | 106.22 | 0.62 |
| 3 | 9 | RandomSafe | Planner | 1848 | 4.1% | 1.82 | 84.29 | 106.22 | 0.62 |
| 4 | 9 | MonteCarlo | MonteCarlo | 3696 | 3.8% | 1.66 | 101.57 | 114.92 | 4.01 |
| 4 | 9 | MonteCarlo | Planner | 7392 | 5.7% | 1.64 | 99.23 | 112.57 | 3.93 |
| 4 | 9 | MonteCarlo | RandomSafe | 7392 | 5.7% | 1.64 | 99.23 | 112.57 | 3.93 |
| 4 | 9 | Planner | MonteCarlo | 7392 | 4.9% | 1.88 | 89.93 | 111.22 | 1.68 |
| 4 | 9 | Planner | Planner | 3696 | 5.4% | 1.92 | 87.33 | 109.48 | 1.66 |
| 4 | 9 | Planner | RandomSafe | 7392 | 4.9% | 1.88 | 89.93 | 111.22 | 1.68 |
| 4 | 9 | RandomSafe | MonteCarlo | 7392 | 2.1% | 2.30 | 78.87 | 111.59 | 0.77 |
| 4 | 9 | RandomSafe | Planner | 7392 | 2.1% | 2.30 | 78.87 | 111.59 | 0.77 |
| 4 | 9 | RandomSafe | RandomSafe | 3696 | 2.1% | 2.23 | 79.98 | 110.98 | 0.75 |

## 6. Wpływ zapalnika (3/4/5) i promienia startowego (1/2)

| zapalnik | promień | bot | gry | wygrane | remisy | śmierć od własnej bomby | czas przeżycia [s] | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|
| 3 | 1 | MonteCarlo | 1540 | 4.0% | 88.1% | 11.4% | 101.39 | 3.48 |
| 3 | 1 | Planner | 1540 | 4.6% | 86.8% | 17.3% | 98.16 | 1.49 |
| 3 | 1 | RandomSafe | 1540 | 1.6% | 87.3% | 24.6% | 90.89 | 0.54 |
| 3 | 2 | MonteCarlo | 1540 | 4.5% | 88.6% | 11.7% | 102.56 | 3.43 |
| 3 | 2 | Planner | 1540 | 3.3% | 88.1% | 15.7% | 99.93 | 1.55 |
| 3 | 2 | RandomSafe | 1540 | 1.6% | 88.2% | 23.8% | 91.95 | 0.55 |
| 4 | 1 | MonteCarlo | 1540 | 9.8% | 75.9% | 13.7% | 95.69 | 3.90 |
| 4 | 1 | Planner | 1540 | 7.4% | 73.7% | 32.6% | 84.35 | 1.48 |
| 4 | 1 | RandomSafe | 1540 | 3.4% | 74.2% | 50.1% | 65.40 | 0.73 |
| 4 | 2 | MonteCarlo | 1540 | 11.1% | 73.6% | 12.1% | 94.53 | 3.89 |
| 4 | 2 | Planner | 1540 | 7.9% | 70.7% | 32.0% | 81.44 | 1.63 |
| 4 | 2 | RandomSafe | 1540 | 4.0% | 71.4% | 50.5% | 66.16 | 0.75 |
| 5 | 1 | MonteCarlo | 1540 | 5.2% | 85.1% | 14.9% | 98.47 | 3.95 |
| 5 | 1 | Planner | 1540 | 6.0% | 82.8% | 24.4% | 92.68 | 1.63 |
| 5 | 1 | RandomSafe | 1540 | 2.1% | 83.2% | 34.5% | 81.75 | 0.92 |
| 5 | 2 | MonteCarlo | 1540 | 5.3% | 86.6% | 12.2% | 101.33 | 3.85 |
| 5 | 2 | Planner | 1540 | 3.9% | 84.7% | 24.2% | 89.59 | 1.80 |
| 5 | 2 | RandomSafe | 1540 | 2.5% | 86.0% | 32.5% | 83.59 | 0.94 |

## 7. Wpływ szansy wypadnięcia ulepszeń (0% – 100%)

| szansa power-up | bot | gry | wygrane | remisy | nagrody/grę | BombUp/grę | FireUp/grę | SpeedUp/grę | Kick/grę | Throw/grę | kopnięcia/grę | rzuty/grę | czas przeżycia [s] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0.00 | MonteCarlo | 840 | 7.9% | 82.1% | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 1.01 | 0.00 | 100.48 |
| 0.00 | Planner | 840 | 5.1% | 79.5% | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 2.76 | 0.00 | 89.51 |
| 0.00 | RandomSafe | 840 | 2.7% | 80.2% | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 2.36 | 0.00 | 80.74 |
| 0.10 | MonteCarlo | 840 | 6.8% | 83.3% | 0.22 | 0.0631 | 0.0548 | 0.0679 | 0.0131 | 0.0179 | 1.43 | 0.0560 | 99.44 |
| 0.10 | Planner | 840 | 5.1% | 81.4% | 0.31 | 0.0917 | 0.0786 | 0.0893 | 0.0190 | 0.0274 | 3.74 | 0.40 | 91.19 |
| 0.10 | RandomSafe | 840 | 2.5% | 81.5% | 0.20 | 0.0464 | 0.0500 | 0.0631 | 0.0202 | 0.0214 | 3.01 | 0.0333 | 82.52 |
| 0.20 | MonteCarlo | 840 | 6.8% | 85.5% | 0.44 | 0.13 | 0.11 | 0.10 | 0.0440 | 0.0500 | 1.38 | 0.11 | 101.21 |
| 0.20 | Planner | 840 | 3.6% | 84.6% | 0.67 | 0.17 | 0.18 | 0.17 | 0.0500 | 0.0952 | 3.46 | 1.22 | 94.22 |
| 0.20 | RandomSafe | 840 | 1.8% | 85.2% | 0.47 | 0.12 | 0.11 | 0.11 | 0.0595 | 0.0679 | 3.03 | 0.12 | 82.97 |
| 0.30 | MonteCarlo | 840 | 7.1% | 85.2% | 0.71 | 0.21 | 0.17 | 0.19 | 0.0619 | 0.0833 | 1.41 | 0.20 | 100.90 |
| 0.30 | Planner | 840 | 3.7% | 83.3% | 1.00 | 0.27 | 0.24 | 0.28 | 0.0845 | 0.12 | 3.51 | 1.86 | 92.93 |
| 0.30 | RandomSafe | 840 | 1.8% | 85.0% | 0.73 | 0.21 | 0.15 | 0.18 | 0.12 | 0.0655 | 2.85 | 0.13 | 81.90 |
| 0.40 | MonteCarlo | 840 | 6.5% | 84.6% | 0.87 | 0.25 | 0.22 | 0.20 | 0.0893 | 0.11 | 1.35 | 0.25 | 100.24 |
| 0.40 | Planner | 840 | 4.9% | 82.5% | 1.26 | 0.31 | 0.33 | 0.32 | 0.10 | 0.19 | 3.55 | 2.13 | 89.47 |
| 0.40 | RandomSafe | 840 | 1.9% | 83.8% | 0.86 | 0.21 | 0.18 | 0.19 | 0.16 | 0.12 | 2.97 | 0.20 | 82.53 |
| 0.50 | MonteCarlo | 840 | 6.3% | 84.3% | 1.06 | 0.27 | 0.29 | 0.27 | 0.0952 | 0.13 | 1.30 | 0.28 | 99.07 |
| 0.50 | Planner | 840 | 5.6% | 81.9% | 1.59 | 0.43 | 0.40 | 0.42 | 0.13 | 0.20 | 3.47 | 2.66 | 92.18 |
| 0.50 | RandomSafe | 840 | 1.9% | 83.1% | 1.00 | 0.28 | 0.22 | 0.20 | 0.16 | 0.14 | 2.79 | 0.26 | 81.16 |
| 0.60 | MonteCarlo | 840 | 6.1% | 83.1% | 1.23 | 0.30 | 0.31 | 0.34 | 0.13 | 0.15 | 1.30 | 0.30 | 100.11 |
| 0.60 | Planner | 840 | 5.4% | 82.0% | 1.86 | 0.45 | 0.49 | 0.52 | 0.18 | 0.22 | 3.27 | 2.80 | 91.43 |
| 0.60 | RandomSafe | 840 | 2.6% | 82.6% | 1.32 | 0.26 | 0.29 | 0.39 | 0.23 | 0.15 | 2.85 | 0.24 | 79.89 |
| 0.70 | MonteCarlo | 840 | 6.4% | 82.4% | 1.60 | 0.41 | 0.38 | 0.44 | 0.17 | 0.20 | 1.28 | 0.43 | 98.43 |
| 0.70 | Planner | 840 | 5.2% | 80.6% | 2.04 | 0.56 | 0.52 | 0.54 | 0.20 | 0.23 | 3.48 | 2.95 | 90.43 |
| 0.70 | RandomSafe | 840 | 3.6% | 80.7% | 1.48 | 0.34 | 0.31 | 0.40 | 0.27 | 0.16 | 2.73 | 0.28 | 78.65 |
| 0.80 | MonteCarlo | 840 | 6.2% | 82.9% | 1.71 | 0.43 | 0.44 | 0.44 | 0.15 | 0.25 | 1.23 | 0.39 | 96.15 |
| 0.80 | Planner | 840 | 6.1% | 80.8% | 2.38 | 0.61 | 0.63 | 0.61 | 0.22 | 0.30 | 3.31 | 3.52 | 88.94 |
| 0.80 | RandomSafe | 840 | 3.1% | 80.2% | 1.73 | 0.43 | 0.43 | 0.40 | 0.27 | 0.21 | 2.78 | 0.38 | 78.26 |
| 0.90 | MonteCarlo | 840 | 6.7% | 79.9% | 1.91 | 0.51 | 0.48 | 0.51 | 0.17 | 0.23 | 1.17 | 0.41 | 95.98 |
| 0.90 | Planner | 840 | 7.5% | 77.4% | 2.68 | 0.76 | 0.65 | 0.66 | 0.28 | 0.33 | 3.13 | 3.79 | 90.56 |
| 0.90 | RandomSafe | 840 | 3.3% | 78.5% | 1.93 | 0.52 | 0.45 | 0.45 | 0.31 | 0.20 | 2.50 | 0.33 | 73.80 |
| 1.00 | MonteCarlo | 840 | 6.4% | 79.4% | 2.18 | 0.57 | 0.56 | 0.57 | 0.22 | 0.26 | 1.21 | 0.40 | 96.91 |
| 1.00 | Planner | 840 | 8.6% | 78.2% | 2.87 | 0.77 | 0.70 | 0.71 | 0.28 | 0.40 | 3.24 | 4.14 | 90.44 |
| 1.00 | RandomSafe | 840 | 2.4% | 78.0% | 1.98 | 0.48 | 0.48 | 0.46 | 0.34 | 0.22 | 2.71 | 0.37 | 77.10 |

## 7b. Rozbicie zebranych ulepszeń na typy (mecze z powerup_rate > 0)

| bot | gry | nagrody/grę | BombUp/grę | FireUp/grę | SpeedUp/grę | Kick/grę | Throw/grę | kopnięcia/grę | rzuty/grę |
|---|---|---|---|---|---|---|---|---|---|
| RandomSafe | 8400 | 1.17 | 0.29 | 0.27 | 0.29 | 0.19 | 0.13 | 2.82 | 0.23 |
| Planner | 8400 | 1.67 | 0.44 | 0.42 | 0.43 | 0.16 | 0.21 | 3.42 | 2.55 |
| MonteCarlo | 8400 | 1.19 | 0.31 | 0.30 | 0.31 | 0.12 | 0.15 | 1.31 | 0.28 |

## 8. Wpływ zagęszczenia skrzyń (10% – 70%)

| gęstość skrzyń | bot | gry | wygrane | remisy | czas przeżycia [s] | czas meczu [s] | skrzynie/grę | nagrody/grę | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|---|
| 0.10 | MonteCarlo | 1320 | 5.3% | 86.5% | 101.75 | 113.60 | 0.15 | 0.29 | 3.70 |
| 0.10 | Planner | 1320 | 4.1% | 85.5% | 95.37 | 112.83 | 1.16 | 0.44 | 1.67 |
| 0.10 | RandomSafe | 1320 | 1.8% | 86.3% | 82.75 | 113.53 | 0.93 | 0.24 | 0.80 |
| 0.20 | MonteCarlo | 1320 | 6.4% | 84.1% | 99.86 | 111.55 | 0.33 | 0.59 | 3.75 |
| 0.20 | Planner | 1320 | 4.9% | 82.2% | 92.70 | 110.36 | 2.17 | 0.81 | 1.70 |
| 0.20 | RandomSafe | 1320 | 2.7% | 82.3% | 80.07 | 110.57 | 1.76 | 0.51 | 0.79 |
| 0.30 | MonteCarlo | 1320 | 5.9% | 84.5% | 99.36 | 111.68 | 0.47 | 0.93 | 3.72 |
| 0.30 | Planner | 1320 | 5.8% | 82.3% | 91.05 | 110.14 | 3.17 | 1.17 | 1.63 |
| 0.30 | RandomSafe | 1320 | 2.0% | 82.9% | 79.62 | 110.52 | 2.67 | 0.73 | 0.75 |
| 0.40 | MonteCarlo | 1320 | 6.4% | 83.5% | 100.51 | 111.98 | 0.64 | 1.15 | 3.74 |
| 0.40 | Planner | 1320 | 4.9% | 81.2% | 91.08 | 111.01 | 4.09 | 1.57 | 1.62 |
| 0.40 | RandomSafe | 1320 | 3.3% | 82.0% | 81.14 | 111.11 | 3.69 | 1.06 | 0.74 |
| 0.50 | MonteCarlo | 1320 | 7.8% | 81.4% | 98.59 | 110.11 | 0.85 | 1.42 | 3.75 |
| 0.50 | Planner | 1320 | 6.2% | 78.7% | 88.29 | 108.80 | 4.97 | 1.80 | 1.55 |
| 0.50 | RandomSafe | 1320 | 2.3% | 80.4% | 79.37 | 109.26 | 4.51 | 1.30 | 0.71 |
| 0.60 | MonteCarlo | 1320 | 7.5% | 79.8% | 96.40 | 110.06 | 0.97 | 1.49 | 3.79 |
| 0.60 | Planner | 1320 | 7.3% | 77.6% | 88.59 | 108.69 | 5.82 | 2.23 | 1.50 |
| 0.60 | RandomSafe | 1320 | 2.6% | 77.7% | 78.04 | 108.79 | 5.58 | 1.62 | 0.69 |
| 0.70 | MonteCarlo | 1320 | 7.3% | 81.1% | 96.49 | 110.13 | 1.14 | 1.72 | 3.80 |
| 0.70 | Planner | 1320 | 5.4% | 80.5% | 90.12 | 109.68 | 6.76 | 2.57 | 1.51 |
| 0.70 | RandomSafe | 1320 | 3.0% | 80.5% | 78.73 | 109.83 | 6.19 | 1.97 | 0.68 |

## 9. Porównanie: ulepszenia wyłączone (rate=0%) vs włączone (rate>0%) — w tym kick/throw (= fizyka interaktywna)

| bot | WR (bez ulepszeń) | WR (z ulepszeniami) | zmiana WR [p.p.] | self-kill (bez) | self-kill (z) | kopnięcia (bez) | kopnięcia (z) | rzuty (bez) | rzuty (z) | decyzja [ms] (bez) | decyzja [ms] (z) | CPU/grę [ms] (bez) | CPU/grę [ms] (z) | ops/ruch (bez) | ops/ruch (z) | energia/grę [mWh] (bez) | energia/grę [mWh] (z) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| RandomSafe | 2.7% | 2.5% | -0.25 | 36.5% | 35.9% | 2.36 | 2.82 | 0.00 | 0.23 | 0.66 | 0.75 | 352.14 | 410.82 | 3.88 | 3.97 | 1.47 | 1.71 |
| Planner | 5.1% | 5.6% | 0.44 | 28.1% | 24.0% | 2.76 | 3.42 | 0.00 | 2.55 | 1.49 | 1.61 | 806.06 | 967.57 | 8.59 | 8.76 | 3.36 | 4.03 |
| MonteCarlo | 7.9% | 6.5% | -1.32 | 9.4% | 13.0% | 1.01 | 1.31 | 0.00 | 0.28 | 3.68 | 3.76 | 1726.35 | 1812.29 | 70.42 | 71.27 | 7.19 | 7.55 |

## 10. Zużycie zasobów obliczeniowych, pamięci i energii (założenie 15 W procesora)

| bot | gry | decyzja śr. [ms] | max decyzja [ms] | CPU/ruch [ms] | CPU/grę [ms] | ops/ruch | ops/grę | RAM śr. [KiB] | RAM max [KiB] | energia/grę [mWh] |
|---|---|---|---|---|---|---|---|---|---|---|
| RandomSafe | 9240 | 0.74 | 62.01 | 0.73 | 405.48 | 3.96 | 2050.36 | 41596.73 | 41804.00 | 1.69 |
| Planner | 9240 | 1.60 | 150.65 | 1.59 | 952.89 | 8.75 | 5146.16 | 41591.05 | 41804.00 | 3.97 |
| MonteCarlo | 9240 | 3.75 | 163.05 | 3.72 | 1804.48 | 71.19 | 33328.25 | 41548.03 | 41804.00 | 7.52 |

## 11. Efektywność botów (skuteczność vs koszt CPU / energii) — analog `bot_efficiency_cost`

| bot | gry | wygrane | decyzja śr. [ms] | CPU/grę [ms] | ops/ruch | energia/grę [mWh] | wygrane / Wh | WR / s CPU | CPU [ms] / WR |
|---|---|---|---|---|---|---|---|---|---|
| RandomSafe | 9240 | 2.5% | 0.74 | 405.48 | 3.96 | 1.69 | 14.86 | 0.0619 | 16149.38 |
| Planner | 9240 | 5.5% | 1.60 | 952.89 | 8.75 | 3.97 | 13.90 | 0.0579 | 17264.13 |
| MonteCarlo | 9240 | 6.7% | 3.75 | 1804.48 | 71.19 | 7.52 | 8.85 | 0.0369 | 27111.15 |

## 11b. Ekonomia względem MonteCarlo (tańszy bot jako przeciwnik w rozrywce)

| bot | bot odniesienia | wygrane | CPU odniesienia/grę [ms] | CPU bota/grę [ms] | oszczędność CPU/grę [ms] | oszczędność energii/grę [mWh] | próg opłacalności vs MC [gier] |
|---|---|---|---|---|---|---|---|
| RandomSafe | MonteCarlo | 2.5% | 1804.48 | 405.48 | 1398.99 | 5.83 | 4 |
| Planner | MonteCarlo | 5.5% | 1804.48 | 952.89 | 851.59 | 3.55 | 2 |

_Założenie mocy CPU: **15 W**. `breakeven_vs_mc_games` = ile gier tańszego bota zużywa łącznie tyle energii, co **jedna** gra MonteCarlo._

## 12. Trudność przeciwnika a zużycie zasobów (2p / 3p / 4p): difficulty = ogólny WR przeciwnika; challenge_cost = CPU×difficulty

| gracze | bot | przeciwnik | trudność przeciwnika | gry | wygrane | śr. miejsce | czas przeżycia [s] | decyzja śr. [ms] | CPU/grę [ms] | energia/grę [mWh] | koszt wyzwania [ms CPU] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 3 | MonteCarlo | Planner | 5.5% | 1848 | 10.6% | 1.38 | 98.04 | 3.04 | 1390.47 | 5.79 | 76.75 |
| 3 | MonteCarlo | RandomSafe | 2.5% | 1848 | 10.6% | 1.38 | 98.04 | 3.04 | 1390.47 | 5.79 | 34.91 |
| 3 | Planner | MonteCarlo | 6.7% | 1848 | 8.2% | 1.44 | 95.42 | 1.26 | 716.40 | 2.99 | 47.68 |
| 3 | Planner | RandomSafe | 2.5% | 1848 | 8.2% | 1.44 | 95.42 | 1.26 | 716.40 | 2.99 | 17.99 |
| 3 | RandomSafe | MonteCarlo | 6.7% | 1848 | 4.1% | 1.82 | 84.29 | 0.62 | 344.11 | 1.43 | 22.90 |
| 3 | RandomSafe | Planner | 5.5% | 1848 | 4.1% | 1.82 | 84.29 | 0.62 | 344.11 | 1.43 | 18.99 |
| 4 | MonteCarlo | MonteCarlo | 6.7% | 3696 | 3.8% | 1.66 | 101.57 | 4.01 | 2005.26 | 8.36 | 133.47 |
| 4 | MonteCarlo | Planner | 5.5% | 7392 | 5.7% | 1.64 | 99.23 | 3.93 | 1907.98 | 7.95 | 105.31 |
| 4 | MonteCarlo | RandomSafe | 2.5% | 7392 | 5.7% | 1.64 | 99.23 | 3.93 | 1907.98 | 7.95 | 47.91 |
| 4 | Planner | MonteCarlo | 6.7% | 7392 | 4.9% | 1.88 | 89.93 | 1.68 | 1012.01 | 4.22 | 67.36 |
| 4 | Planner | Planner | 5.5% | 3696 | 5.4% | 1.92 | 87.33 | 1.66 | 978.85 | 4.08 | 54.03 |
| 4 | Planner | RandomSafe | 2.5% | 7392 | 4.9% | 1.88 | 89.93 | 1.68 | 1012.01 | 4.22 | 25.41 |
| 4 | RandomSafe | MonteCarlo | 6.7% | 7392 | 2.1% | 2.30 | 78.87 | 0.77 | 420.83 | 1.75 | 28.01 |
| 4 | RandomSafe | Planner | 5.5% | 7392 | 2.1% | 2.30 | 78.87 | 0.77 | 420.83 | 1.75 | 23.23 |
| 4 | RandomSafe | RandomSafe | 2.5% | 3696 | 2.1% | 2.23 | 79.98 | 0.75 | 411.66 | 1.72 | 10.34 |

## 12b. Trudność pełnego składu rywali w grach 3p/4p vs zasoby (difficulty = średni WR rywali w meczu)

| gracze | bot | przeciwnicy w meczu | trudność przeciwnika | gry | wygrane | śr. miejsce | czas przeżycia [s] | decyzja śr. [ms] | CPU/grę [ms] | energia/grę [mWh] | koszt wyzwania [ms CPU] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 3 | MonteCarlo | Planner+RandomSafe | 4.0% | 1848 | 10.6% | 1.38 | 98.04 | 3.04 | 1390.47 | 5.79 | 55.83 |
| 3 | Planner | MonteCarlo+RandomSafe | 4.6% | 1848 | 8.2% | 1.44 | 95.42 | 1.26 | 716.40 | 2.99 | 32.84 |
| 3 | RandomSafe | MonteCarlo+Planner | 6.1% | 1848 | 4.1% | 1.82 | 84.29 | 0.62 | 344.11 | 1.43 | 20.95 |
| 4 | MonteCarlo | MonteCarlo+Planner+RandomSafe | 4.9% | 3696 | 3.8% | 1.66 | 101.57 | 4.01 | 2005.26 | 8.36 | 98.17 |
| 4 | MonteCarlo | Planner+Planner+RandomSafe | 4.5% | 1848 | 7.1% | 1.71 | 94.50 | 3.94 | 1833.59 | 7.64 | 82.82 |
| 4 | MonteCarlo | Planner+RandomSafe+RandomSafe | 3.5% | 1848 | 8.0% | 1.54 | 99.28 | 3.76 | 1787.78 | 7.45 | 62.82 |
| 4 | Planner | MonteCarlo+MonteCarlo+RandomSafe | 5.3% | 1848 | 3.0% | 1.89 | 93.40 | 1.83 | 1149.47 | 4.79 | 60.63 |
| 4 | Planner | MonteCarlo+Planner+RandomSafe | 4.9% | 3696 | 5.4% | 1.92 | 87.33 | 1.66 | 978.85 | 4.08 | 47.92 |
| 4 | Planner | MonteCarlo+RandomSafe+RandomSafe | 3.9% | 1848 | 5.7% | 1.79 | 91.65 | 1.57 | 940.89 | 3.92 | 36.62 |
| 4 | RandomSafe | MonteCarlo+MonteCarlo+Planner | 6.3% | 1848 | 1.1% | 2.34 | 81.47 | 0.78 | 447.21 | 1.86 | 28.07 |
| 4 | RandomSafe | MonteCarlo+Planner+Planner | 5.9% | 1848 | 3.1% | 2.39 | 74.07 | 0.79 | 412.79 | 1.72 | 24.35 |
| 4 | RandomSafe | MonteCarlo+Planner+RandomSafe | 4.9% | 3696 | 2.1% | 2.23 | 79.98 | 0.75 | 411.66 | 1.72 | 20.15 |

## Indeks wykresów

- `E_rt_diag_p34_t120s_s0_1_bot_efficiency_cost.png`
- `E_rt_diag_p34_t120s_s0_1_by_board_size.png`
- `E_rt_diag_p34_t120s_s0_1_by_bomb_params.png`
- `E_rt_diag_p34_t120s_s0_1_by_box_density.png`
- `E_rt_diag_p34_t120s_s0_1_by_floor.png`
- `E_rt_diag_p34_t120s_s0_1_by_players.png`
- `E_rt_diag_p34_t120s_s0_1_by_powerup_rate.png`
- `E_rt_diag_p34_t120s_s0_1_cpu_ms_overall.png`
- `E_rt_diag_p34_t120s_s0_1_decision_by_board_size.png`
- `E_rt_diag_p34_t120s_s0_1_decision_ms_overall.png`
- `E_rt_diag_p34_t120s_s0_1_difficulty_vs_energy.png`
- `E_rt_diag_p34_t120s_s0_1_energy_mwh_overall.png`
- `E_rt_diag_p34_t120s_s0_1_lineups_3p_placement.png`
- `E_rt_diag_p34_t120s_s0_1_lineups_3p_winrate.png`
- `E_rt_diag_p34_t120s_s0_1_lineups_4p_placement.png`
- `E_rt_diag_p34_t120s_s0_1_lineups_4p_winrate.png`
- `E_rt_diag_p34_t120s_s0_1_opp_presence_place_heatmap.png`
- `E_rt_diag_p34_t120s_s0_1_opp_presence_wr_heatmap.png`
- `E_rt_diag_p34_t120s_s0_1_ops_by_board_size.png`
- `E_rt_diag_p34_t120s_s0_1_overall_winrate.png`
- `E_rt_diag_p34_t120s_s0_1_pickups_by_powerup_rate.png`
- `E_rt_diag_p34_t120s_s0_1_placement_by_players.png`
- `E_rt_diag_p34_t120s_s0_1_powerup_types.png`
- `E_rt_diag_p34_t120s_s0_1_powerups_on_off_cost.png`
- `E_rt_diag_p34_t120s_s0_1_powerups_on_off_physics_actions.png`
- `E_rt_diag_p34_t120s_s0_1_powerups_on_off_winrate.png`
- `E_rt_diag_p34_t120s_s0_1_resources_vs_opp_MonteCarlo.png`
- `E_rt_diag_p34_t120s_s0_1_resources_vs_opp_Planner.png`
- `E_rt_diag_p34_t120s_s0_1_resources_vs_opp_RandomSafe.png`
- `E_rt_diag_p34_t120s_s0_1_selfkill_by_bomb.png`
- `E_rt_diag_p34_t120s_s0_1_survival_MonteCarlo_vs_opp_by_size.png`
- `E_rt_diag_p34_t120s_s0_1_survival_Planner_vs_opp_by_size.png`
- `E_rt_diag_p34_t120s_s0_1_survival_RandomSafe_vs_opp_by_size.png`
- `E_rt_diag_p34_t120s_s0_1_survival_by_board_size.png`
- `E_rt_diag_p34_t120s_s0_1_survival_by_box_density.png`
- `E_rt_diag_p34_t120s_s0_1_survival_by_floor.png`
- `E_rt_diag_p34_t120s_s0_1_survival_by_players.png`

