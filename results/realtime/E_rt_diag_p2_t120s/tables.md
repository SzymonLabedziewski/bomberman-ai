# Raport diagnostyczny i statystyczny Realtime (`E_rt_diag_p2_t120s`)

Źródło CSV: `E_rt_diag_p2_t120s.csv`.
Łącznie gier: **55440**, wierszy graczy: **110880**.
Wyniki zapisane w: `/home/szymon/Dokumenty/03_Studia_AGH/IS/Przedmioty/Sem08_AI_w_Grach/Bomberman_AI/results/realtime/E_rt_diag_p2_t120s` (oddzielnie od klasycznego trybu).

## 1. Ogólny ranking botów (wszystkie rozgrywki łącznie)

| bot | gry | W | R | P | wygrane | CI od | CI do | śr. miejsce | czas przeżycia [s] | śmierć od własnej bomby | bomby/grę | skrzynie/grę | kopnięcia/grę | rzuty/grę | nagrody/grę | BombUp/grę | FireUp/grę | SpeedUp/grę | Kick/grę | Throw/grę | decyzja śr. [ms] | CPU/grę [ms] | ops/ruch | energia/grę [mWh] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| RandomSafe | 36960 | 17847 | 1469 | 17644 | 48.3% | 47.8% | 48.8% | 1.48 | 9.40 | 41.6% | 3.81 | 3.42 | 0.95 | 0.21 | 0.87 | 0.22 | 0.21 | 0.22 | 0.11 | 0.11 | 0.97 | 62.91 | 3.46 | 0.26 |
| Planner | 36960 | 10764 | 1312 | 24884 | 29.1% | 28.7% | 29.6% | 1.67 | 8.41 | 65.2% | 5.82 | 3.28 | 1.61 | 0.17 | 0.63 | 0.16 | 0.16 | 0.16 | 0.0768 | 0.0779 | 0.94 | 64.21 | 5.27 | 0.27 |
| MonteCarlo | 36960 | 24643 | 1591 | 10726 | 66.7% | 66.2% | 67.2% | 1.29 | 9.49 | 26.3% | 4.79 | 3.73 | 0.41 | 0.17 | 1.02 | 0.25 | 0.25 | 0.26 | 0.13 | 0.13 | 12.65 | 693.46 | 119.16 | 2.89 |

## 2. Wyniki head-to-head w składach (kto z kim)

| gracze | skład | bot | gry | W | R | P | wygrane | remisy | śr. miejsce | czas przeżycia [s] | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2 | Planner vs MonteCarlo | Planner | 18480 | 4425 | 717 | 13338 | 23.9% | 3.9% | 1.72 | 8.51 | 0.87 |
| 2 | Planner vs MonteCarlo | MonteCarlo | 18480 | 13338 | 717 | 4425 | 72.2% | 3.9% | 1.24 | 8.51 | 12.52 |
| 2 | RandomSafe vs MonteCarlo | RandomSafe | 18480 | 6301 | 874 | 11305 | 34.1% | 4.7% | 1.61 | 10.48 | 0.84 |
| 2 | RandomSafe vs MonteCarlo | MonteCarlo | 18480 | 11305 | 874 | 6301 | 61.2% | 4.7% | 1.34 | 10.48 | 12.77 |
| 2 | RandomSafe vs Planner | RandomSafe | 18480 | 11546 | 595 | 6339 | 62.5% | 3.2% | 1.34 | 8.32 | 1.10 |
| 2 | RandomSafe vs Planner | Planner | 18480 | 6339 | 595 | 11546 | 34.3% | 3.2% | 1.62 | 8.32 | 1.00 |

### Macierz zwycięstw 2p (odsetek wygranych wiersza przeciw kolumnie)

| bot \ przeciwnik | RandomSafe | Planner | MonteCarlo |
|---|---|---|---|
| RandomSafe | — | 62.5% | 34.1% |
| Planner | 34.3% | — | 23.9% |
| MonteCarlo | 61.2% | 72.2% | — |

## 2b. Skuteczność bota, gdy w meczu uczestniczy dany rywal (2p / 3p / 4p)

| gracze | bot | przeciwnik | gry | W | R | P | wygrane | remisy | śr. miejsce | czas przeżycia [s] | śmierć od własnej bomby | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2 | MonteCarlo | Planner | 18480 | 13338 | 717 | 4425 | 72.2% | 3.9% | 1.24 | 8.51 | 20.9% | 12.52 |
| 2 | MonteCarlo | RandomSafe | 18480 | 11305 | 874 | 6301 | 61.2% | 4.7% | 1.34 | 10.48 | 31.6% | 12.77 |
| 2 | Planner | MonteCarlo | 18480 | 4425 | 717 | 13338 | 23.9% | 3.9% | 1.72 | 8.51 | 68.8% | 0.87 |
| 2 | Planner | RandomSafe | 18480 | 6339 | 595 | 11546 | 34.3% | 3.2% | 1.62 | 8.32 | 61.6% | 1.00 |
| 2 | RandomSafe | MonteCarlo | 18480 | 6301 | 874 | 11305 | 34.1% | 4.7% | 1.61 | 10.48 | 52.8% | 0.84 |
| 2 | RandomSafe | Planner | 18480 | 11546 | 595 | 6339 | 62.5% | 3.2% | 1.34 | 8.32 | 30.4% | 1.10 |

## 3. Skuteczność wg liczby graczy (2 / 3 / 4)

| gracze | bot | gry | W | R | P | wygrane | remisy | śr. miejsce | czas przeżycia [s] | śmierć od własnej bomby | bomby/grę | nagrody/grę |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2 | Planner | 36960 | 10764 | 1312 | 24884 | 29.1% | 3.5% | 1.67 | 8.41 | 65.2% | 5.82 | 0.63 |
| 2 | MonteCarlo | 36960 | 24643 | 1591 | 10726 | 66.7% | 4.3% | 1.29 | 9.49 | 26.3% | 4.79 | 1.02 |
| 2 | RandomSafe | 36960 | 17847 | 1469 | 17644 | 48.3% | 4.0% | 1.48 | 9.40 | 41.6% | 3.81 | 0.87 |

## 4. Wpływ podłoża (grass / ice / sand / mixed)

| podłoże | bot | gry | wygrane | remisy | śr. miejsce | czas przeżycia [s] | śmierć od własnej bomby | kopnięcia/grę | rzuty/grę | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|---|---|
| grass | Planner | 9240 | 30.9% | 4.2% | 1.65 | 12.57 | 58.4% | 2.96 | 0.28 | 1.09 |
| grass | MonteCarlo | 9240 | 66.7% | 5.6% | 1.28 | 13.58 | 23.7% | 1.00 | 0.32 | 13.17 |
| ice | Planner | 9240 | 34.2% | 3.2% | 1.63 | 7.18 | 62.0% | 1.14 | 0.0972 | 0.94 |
| ice | MonteCarlo | 9240 | 62.4% | 4.0% | 1.34 | 7.96 | 30.6% | 0.14 | 0.0877 | 13.21 |
| sand | Planner | 9240 | 21.2% | 2.8% | 1.76 | 4.89 | 76.8% | 0.58 | 0.10 | 0.78 |
| sand | MonteCarlo | 9240 | 72.9% | 3.2% | 1.24 | 6.55 | 23.2% | 0.10 | 0.0726 | 11.06 |
| mixed | Planner | 9240 | 30.2% | 4.0% | 1.66 | 9.00 | 63.5% | 1.74 | 0.19 | 0.94 |
| mixed | MonteCarlo | 9240 | 64.8% | 4.5% | 1.31 | 9.89 | 27.4% | 0.41 | 0.20 | 13.14 |
| grass | RandomSafe | 9240 | 45.4% | 4.3% | 1.50 | 13.65 | 36.6% | 2.13 | 0.43 | 1.05 |
| ice | RandomSafe | 9240 | 47.9% | 3.9% | 1.48 | 7.84 | 45.5% | 0.39 | 0.11 | 0.93 |
| sand | RandomSafe | 9240 | 51.0% | 3.8% | 1.45 | 6.40 | 44.6% | 0.28 | 0.0810 | 0.91 |
| mixed | RandomSafe | 9240 | 48.9% | 3.9% | 1.47 | 9.71 | 39.7% | 0.98 | 0.23 | 0.99 |

## 5. Wpływ rozmiaru planszy (7×7 – 15×15): wyniki, przeżycie, koszt decyzji

| plansza | bot | gry | wygrane | remisy | czas przeżycia [s] | czas meczu [s] | śmierć od własnej bomby | decyzja śr. [ms] | CPU/grę [ms] | ops/ruch |
|---|---|---|---|---|---|---|---|---|---|---|
| 7 | MonteCarlo | 3696 | 62.8% | 6.9% | 8.25 | 8.25 | 23.3% | 27.61 | 1385.89 | 266.81 |
| 7 | Planner | 3696 | 36.3% | 7.0% | 7.86 | 7.86 | 48.9% | 1.02 | 64.27 | 6.59 |
| 7 | RandomSafe | 3696 | 40.4% | 7.1% | 7.45 | 7.45 | 42.8% | 0.83 | 42.74 | 3.30 |
| 9 | MonteCarlo | 7392 | 66.9% | 5.7% | 9.03 | 9.03 | 24.5% | 16.56 | 906.17 | 160.42 |
| 9 | Planner | 7392 | 30.1% | 4.6% | 8.10 | 8.10 | 62.9% | 0.90 | 60.42 | 5.58 |
| 9 | RandomSafe | 7392 | 45.4% | 4.8% | 8.70 | 8.70 | 41.6% | 1.00 | 59.32 | 3.44 |
| 11 | MonteCarlo | 14784 | 67.4% | 3.9% | 9.53 | 9.53 | 26.2% | 11.31 | 607.87 | 103.02 |
| 11 | Planner | 14784 | 28.4% | 3.0% | 8.36 | 8.36 | 67.0% | 0.98 | 64.72 | 5.09 |
| 11 | RandomSafe | 14784 | 48.9% | 3.7% | 9.55 | 9.55 | 41.5% | 0.99 | 63.44 | 3.48 |
| 13 | MonteCarlo | 7392 | 67.7% | 3.3% | 10.01 | 10.01 | 27.6% | 6.97 | 437.65 | 67.96 |
| 13 | Planner | 7392 | 27.4% | 2.5% | 8.81 | 8.81 | 69.0% | 0.81 | 61.89 | 4.88 |
| 13 | RandomSafe | 7392 | 50.5% | 2.9% | 10.16 | 10.16 | 42.4% | 0.90 | 66.56 | 3.49 |
| 15 | MonteCarlo | 3696 | 65.3% | 2.7% | 10.50 | 10.50 | 30.5% | 6.53 | 429.61 | 55.97 |
| 15 | Planner | 3696 | 26.2% | 2.3% | 9.01 | 9.01 | 71.0% | 1.03 | 74.33 | 4.82 |
| 15 | RandomSafe | 3696 | 54.9% | 2.2% | 10.60 | 10.60 | 39.3% | 1.13 | 80.86 | 3.54 |

## 5b. Średni czas przeżycia i wygrane na danym rozmiarze względem obecnego w meczu przeciwnika (2p/3p/4p)

| gracze | plansza | bot | przeciwnik | gry | wygrane | śr. miejsce | czas przeżycia [s] | czas meczu [s] | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|---|
| 2 | 7 | MonteCarlo | Planner | 1848 | 64.4% | 1.29 | 8.66 | 8.66 | 26.54 |
| 2 | 7 | MonteCarlo | RandomSafe | 1848 | 61.2% | 1.32 | 7.84 | 7.84 | 28.68 |
| 2 | 7 | Planner | MonteCarlo | 1848 | 28.8% | 1.64 | 8.66 | 8.66 | 1.12 |
| 2 | 7 | Planner | RandomSafe | 1848 | 43.9% | 1.49 | 7.06 | 7.06 | 0.92 |
| 2 | 7 | RandomSafe | MonteCarlo | 1848 | 31.8% | 1.61 | 7.84 | 7.84 | 0.88 |
| 2 | 7 | RandomSafe | Planner | 1848 | 48.9% | 1.44 | 7.06 | 7.06 | 0.77 |
| 2 | 9 | MonteCarlo | Planner | 3696 | 71.2% | 1.23 | 8.42 | 8.42 | 14.01 |
| 2 | 9 | MonteCarlo | RandomSafe | 3696 | 62.6% | 1.31 | 9.63 | 9.63 | 19.11 |
| 2 | 9 | Planner | MonteCarlo | 3696 | 23.3% | 1.71 | 8.42 | 8.42 | 0.80 |
| 2 | 9 | Planner | RandomSafe | 3696 | 36.9% | 1.59 | 7.77 | 7.77 | 0.99 |
| 2 | 9 | RandomSafe | MonteCarlo | 3696 | 31.5% | 1.63 | 9.63 | 9.63 | 0.99 |
| 2 | 9 | RandomSafe | Planner | 3696 | 59.3% | 1.37 | 7.77 | 7.77 | 1.01 |
| 2 | 11 | MonteCarlo | Planner | 7392 | 73.0% | 1.24 | 8.33 | 8.33 | 12.61 |
| 2 | 11 | MonteCarlo | RandomSafe | 7392 | 61.7% | 1.34 | 10.72 | 10.72 | 10.02 |
| 2 | 11 | Planner | MonteCarlo | 7392 | 23.8% | 1.73 | 8.33 | 8.33 | 0.91 |
| 2 | 11 | Planner | RandomSafe | 7392 | 33.0% | 1.64 | 8.38 | 8.38 | 1.05 |
| 2 | 11 | RandomSafe | MonteCarlo | 7392 | 33.7% | 1.62 | 10.72 | 10.72 | 0.78 |
| 2 | 11 | RandomSafe | Planner | 7392 | 64.2% | 1.33 | 8.38 | 8.38 | 1.19 |
| 2 | 13 | MonteCarlo | Planner | 3696 | 74.6% | 1.23 | 8.66 | 8.66 | 6.77 |
| 2 | 13 | MonteCarlo | RandomSafe | 3696 | 60.7% | 1.36 | 11.36 | 11.36 | 7.16 |
| 2 | 13 | Planner | MonteCarlo | 3696 | 22.5% | 1.75 | 8.66 | 8.66 | 0.74 |
| 2 | 13 | Planner | RandomSafe | 3696 | 32.4% | 1.65 | 8.96 | 8.96 | 0.88 |
| 2 | 13 | RandomSafe | MonteCarlo | 3696 | 35.5% | 1.61 | 11.36 | 11.36 | 0.79 |
| 2 | 13 | RandomSafe | Planner | 3696 | 65.5% | 1.32 | 8.96 | 8.96 | 1.02 |
| 2 | 15 | MonteCarlo | Planner | 1848 | 73.5% | 1.24 | 8.91 | 8.91 | 6.68 |
| 2 | 15 | MonteCarlo | RandomSafe | 1848 | 57.0% | 1.40 | 12.09 | 12.09 | 6.38 |
| 2 | 15 | Planner | MonteCarlo | 1848 | 23.8% | 1.74 | 8.91 | 8.91 | 0.89 |
| 2 | 15 | Planner | RandomSafe | 1848 | 28.7% | 1.69 | 9.11 | 9.11 | 1.18 |
| 2 | 15 | RandomSafe | MonteCarlo | 1848 | 40.4% | 1.57 | 12.09 | 12.09 | 0.85 |
| 2 | 15 | RandomSafe | Planner | 1848 | 69.4% | 1.29 | 9.11 | 9.11 | 1.41 |

## 6. Wpływ zapalnika (3/4/5) i promienia startowego (1/2)

| zapalnik | promień | bot | gry | wygrane | remisy | śmierć od własnej bomby | czas przeżycia [s] | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|
| 3 | 1 | MonteCarlo | 6160 | 74.3% | 4.0% | 21.5% | 5.28 | 10.07 |
| 3 | 1 | Planner | 6160 | 19.8% | 3.0% | 78.1% | 3.73 | 0.73 |
| 3 | 1 | RandomSafe | 6160 | 51.2% | 2.5% | 44.4% | 5.07 | 0.84 |
| 3 | 2 | MonteCarlo | 6160 | 73.3% | 5.5% | 23.8% | 2.97 | 9.85 |
| 3 | 2 | Planner | 6160 | 21.1% | 6.2% | 77.0% | 2.34 | 0.72 |
| 3 | 2 | RandomSafe | 6160 | 47.2% | 5.2% | 50.2% | 2.86 | 0.83 |
| 4 | 1 | MonteCarlo | 6160 | 65.1% | 3.5% | 26.6% | 11.82 | 12.67 |
| 4 | 1 | Planner | 6160 | 26.4% | 2.2% | 67.1% | 10.22 | 0.96 |
| 4 | 1 | RandomSafe | 6160 | 54.1% | 3.2% | 34.4% | 12.16 | 1.01 |
| 4 | 2 | MonteCarlo | 6160 | 65.0% | 4.1% | 28.9% | 7.08 | 12.71 |
| 4 | 2 | Planner | 6160 | 35.2% | 3.3% | 59.9% | 6.32 | 0.91 |
| 4 | 2 | RandomSafe | 6160 | 43.8% | 4.5% | 48.2% | 6.57 | 0.93 |
| 5 | 1 | MonteCarlo | 6160 | 62.1% | 3.7% | 27.2% | 17.33 | 14.48 |
| 5 | 1 | Planner | 6160 | 32.9% | 2.3% | 58.3% | 16.12 | 1.17 |
| 5 | 1 | RandomSafe | 6160 | 50.2% | 3.6% | 32.1% | 17.65 | 1.13 |
| 5 | 2 | MonteCarlo | 6160 | 60.3% | 5.0% | 29.6% | 12.50 | 16.09 |
| 5 | 2 | Planner | 6160 | 39.5% | 4.3% | 50.6% | 11.72 | 1.15 |
| 5 | 2 | RandomSafe | 6160 | 43.1% | 4.8% | 40.2% | 12.08 | 1.07 |

## 7. Wpływ szansy wypadnięcia ulepszeń (0% – 100%)

| szansa power-up | bot | gry | wygrane | remisy | nagrody/grę | BombUp/grę | FireUp/grę | SpeedUp/grę | Kick/grę | Throw/grę | kopnięcia/grę | rzuty/grę | czas przeżycia [s] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0.00 | MonteCarlo | 3360 | 70.8% | 4.0% | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.50 | 0.00 | 10.90 |
| 0.00 | Planner | 3360 | 28.8% | 3.6% | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 1.96 | 0.00 | 9.88 |
| 0.00 | RandomSafe | 3360 | 44.7% | 3.8% | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 1.16 | 0.00 | 10.56 |
| 0.10 | MonteCarlo | 3360 | 69.5% | 4.6% | 0.27 | 0.0610 | 0.0720 | 0.0720 | 0.0256 | 0.0387 | 0.49 | 0.0560 | 10.53 |
| 0.10 | Planner | 3360 | 28.5% | 3.4% | 0.16 | 0.0342 | 0.0437 | 0.0420 | 0.0229 | 0.0208 | 1.82 | 0.0702 | 9.43 |
| 0.10 | RandomSafe | 3360 | 46.1% | 3.8% | 0.22 | 0.0530 | 0.0548 | 0.0524 | 0.0226 | 0.0336 | 1.06 | 0.0973 | 10.23 |
| 0.20 | MonteCarlo | 3360 | 68.6% | 4.3% | 0.52 | 0.13 | 0.12 | 0.13 | 0.0708 | 0.0610 | 0.48 | 0.0896 | 10.32 |
| 0.20 | Planner | 3360 | 28.6% | 4.0% | 0.31 | 0.0845 | 0.0723 | 0.0765 | 0.0342 | 0.0405 | 1.76 | 0.12 | 8.92 |
| 0.20 | RandomSafe | 3360 | 46.8% | 3.8% | 0.41 | 0.11 | 0.10 | 0.10 | 0.0521 | 0.0509 | 1.04 | 0.12 | 10.08 |
| 0.30 | MonteCarlo | 3360 | 67.2% | 4.5% | 0.70 | 0.17 | 0.17 | 0.18 | 0.0851 | 0.0932 | 0.42 | 0.13 | 9.64 |
| 0.30 | Planner | 3360 | 28.6% | 3.6% | 0.41 | 0.11 | 0.0955 | 0.11 | 0.0551 | 0.0512 | 1.65 | 0.12 | 8.52 |
| 0.30 | RandomSafe | 3360 | 48.1% | 4.1% | 0.59 | 0.15 | 0.15 | 0.15 | 0.0780 | 0.0726 | 1.01 | 0.17 | 9.68 |
| 0.40 | MonteCarlo | 3360 | 66.3% | 4.5% | 0.90 | 0.24 | 0.23 | 0.21 | 0.12 | 0.11 | 0.42 | 0.15 | 9.47 |
| 0.40 | Planner | 3360 | 30.2% | 3.5% | 0.54 | 0.14 | 0.14 | 0.13 | 0.0652 | 0.0625 | 1.63 | 0.15 | 8.51 |
| 0.40 | RandomSafe | 3360 | 47.4% | 4.1% | 0.76 | 0.20 | 0.19 | 0.18 | 0.0949 | 0.0908 | 0.99 | 0.22 | 9.47 |
| 0.50 | MonteCarlo | 3360 | 66.4% | 4.1% | 1.02 | 0.26 | 0.26 | 0.24 | 0.13 | 0.13 | 0.41 | 0.21 | 9.37 |
| 0.50 | Planner | 3360 | 31.0% | 3.5% | 0.62 | 0.16 | 0.16 | 0.15 | 0.0711 | 0.0768 | 1.62 | 0.17 | 8.32 |
| 0.50 | RandomSafe | 3360 | 47.1% | 3.6% | 0.90 | 0.23 | 0.21 | 0.23 | 0.11 | 0.12 | 0.96 | 0.27 | 9.41 |
| 0.60 | MonteCarlo | 3360 | 66.2% | 4.0% | 1.26 | 0.30 | 0.31 | 0.34 | 0.16 | 0.15 | 0.38 | 0.19 | 9.01 |
| 0.60 | Planner | 3360 | 29.5% | 3.5% | 0.78 | 0.19 | 0.19 | 0.21 | 0.0920 | 0.0985 | 1.50 | 0.19 | 8.07 |
| 0.60 | RandomSafe | 3360 | 48.4% | 4.2% | 1.09 | 0.25 | 0.27 | 0.29 | 0.14 | 0.13 | 0.88 | 0.26 | 9.03 |
| 0.70 | MonteCarlo | 3360 | 64.9% | 4.6% | 1.49 | 0.36 | 0.38 | 0.37 | 0.19 | 0.19 | 0.42 | 0.28 | 9.38 |
| 0.70 | Planner | 3360 | 28.8% | 3.4% | 0.91 | 0.22 | 0.23 | 0.23 | 0.12 | 0.12 | 1.56 | 0.26 | 8.07 |
| 0.70 | RandomSafe | 3360 | 50.3% | 4.1% | 1.26 | 0.30 | 0.32 | 0.32 | 0.15 | 0.17 | 0.89 | 0.32 | 8.96 |
| 0.80 | MonteCarlo | 3360 | 65.1% | 3.8% | 1.54 | 0.38 | 0.37 | 0.39 | 0.19 | 0.21 | 0.36 | 0.23 | 8.69 |
| 0.80 | Planner | 3360 | 30.1% | 3.1% | 0.98 | 0.25 | 0.24 | 0.26 | 0.11 | 0.12 | 1.40 | 0.23 | 7.70 |
| 0.80 | RandomSafe | 3360 | 49.5% | 3.8% | 1.34 | 0.33 | 0.32 | 0.35 | 0.17 | 0.17 | 0.81 | 0.28 | 8.62 |
| 0.90 | MonteCarlo | 3360 | 64.6% | 4.6% | 1.71 | 0.42 | 0.42 | 0.42 | 0.23 | 0.22 | 0.33 | 0.27 | 8.58 |
| 0.90 | Planner | 3360 | 28.2% | 4.0% | 1.05 | 0.27 | 0.26 | 0.26 | 0.13 | 0.13 | 1.39 | 0.27 | 7.60 |
| 0.90 | RandomSafe | 3360 | 50.7% | 4.2% | 1.51 | 0.39 | 0.38 | 0.38 | 0.19 | 0.18 | 0.82 | 0.33 | 8.79 |
| 1.00 | MonteCarlo | 3360 | 63.8% | 4.4% | 1.84 | 0.49 | 0.45 | 0.45 | 0.22 | 0.23 | 0.33 | 0.26 | 8.56 |
| 1.00 | Planner | 3360 | 28.1% | 3.5% | 1.15 | 0.30 | 0.29 | 0.28 | 0.14 | 0.14 | 1.40 | 0.25 | 7.49 |
| 1.00 | RandomSafe | 3360 | 52.0% | 4.3% | 1.53 | 0.38 | 0.37 | 0.40 | 0.20 | 0.19 | 0.79 | 0.27 | 8.57 |

## 7b. Rozbicie zebranych ulepszeń na typy (mecze z powerup_rate > 0)

| bot | gry | nagrody/grę | BombUp/grę | FireUp/grę | SpeedUp/grę | Kick/grę | Throw/grę | kopnięcia/grę | rzuty/grę |
|---|---|---|---|---|---|---|---|---|---|
| RandomSafe | 33600 | 0.96 | 0.24 | 0.24 | 0.24 | 0.12 | 0.12 | 0.92 | 0.23 |
| Planner | 33600 | 0.69 | 0.18 | 0.17 | 0.17 | 0.0845 | 0.0857 | 1.57 | 0.18 |
| MonteCarlo | 33600 | 1.12 | 0.28 | 0.28 | 0.28 | 0.14 | 0.14 | 0.40 | 0.19 |

## 8. Wpływ zagęszczenia skrzyń (10% – 70%)

| gęstość skrzyń | bot | gry | wygrane | remisy | czas przeżycia [s] | czas meczu [s] | skrzynie/grę | nagrody/grę | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|---|
| 0.10 | MonteCarlo | 5280 | 64.4% | 5.9% | 9.09 | 9.09 | 0.95 | 0.27 | 11.61 |
| 0.10 | Planner | 5280 | 28.3% | 4.0% | 7.92 | 7.92 | 0.78 | 0.13 | 1.44 |
| 0.10 | RandomSafe | 5280 | 49.7% | 5.4% | 9.02 | 9.02 | 1.12 | 0.24 | 1.24 |
| 0.20 | MonteCarlo | 5280 | 68.0% | 5.0% | 9.29 | 9.29 | 2.01 | 0.59 | 12.72 |
| 0.20 | Planner | 5280 | 28.0% | 4.0% | 8.10 | 8.10 | 1.63 | 0.30 | 1.18 |
| 0.20 | RandomSafe | 5280 | 47.0% | 5.1% | 9.20 | 9.20 | 1.94 | 0.48 | 1.11 |
| 0.30 | MonteCarlo | 5280 | 68.7% | 4.3% | 9.34 | 9.34 | 3.12 | 0.86 | 12.76 |
| 0.30 | Planner | 5280 | 29.5% | 3.2% | 8.07 | 8.07 | 2.61 | 0.49 | 0.98 |
| 0.30 | RandomSafe | 5280 | 45.9% | 4.2% | 9.11 | 9.11 | 2.74 | 0.69 | 1.00 |
| 0.40 | MonteCarlo | 5280 | 69.2% | 3.5% | 9.42 | 9.42 | 3.99 | 1.11 | 12.86 |
| 0.40 | Planner | 5280 | 28.7% | 3.2% | 8.34 | 8.34 | 3.53 | 0.65 | 0.85 |
| 0.40 | RandomSafe | 5280 | 46.9% | 3.7% | 9.37 | 9.37 | 3.54 | 0.94 | 0.93 |
| 0.50 | MonteCarlo | 5280 | 66.3% | 3.9% | 9.51 | 9.51 | 4.74 | 1.30 | 12.61 |
| 0.50 | Planner | 5280 | 30.3% | 3.6% | 8.53 | 8.53 | 4.18 | 0.77 | 0.77 |
| 0.50 | RandomSafe | 5280 | 47.9% | 3.6% | 9.43 | 9.43 | 4.18 | 1.05 | 0.87 |
| 0.60 | MonteCarlo | 5280 | 66.4% | 3.8% | 9.74 | 9.74 | 5.38 | 1.44 | 12.80 |
| 0.60 | Planner | 5280 | 29.7% | 3.5% | 8.79 | 8.79 | 4.83 | 0.96 | 0.70 |
| 0.60 | RandomSafe | 5280 | 48.8% | 3.1% | 9.63 | 9.63 | 4.85 | 1.25 | 0.83 |
| 0.70 | MonteCarlo | 5280 | 63.8% | 3.7% | 10.07 | 10.07 | 5.93 | 1.57 | 13.16 |
| 0.70 | Planner | 5280 | 29.3% | 3.4% | 9.12 | 9.12 | 5.38 | 1.11 | 0.66 |
| 0.70 | RandomSafe | 5280 | 51.9% | 2.8% | 10.03 | 10.03 | 5.59 | 1.46 | 0.81 |

## 9. Porównanie: ulepszenia wyłączone (rate=0%) vs włączone (rate>0%) — w tym kick/throw (= fizyka interaktywna)

| bot | WR (bez ulepszeń) | WR (z ulepszeniami) | zmiana WR [p.p.] | self-kill (bez) | self-kill (z) | kopnięcia (bez) | kopnięcia (z) | rzuty (bez) | rzuty (z) | decyzja [ms] (bez) | decyzja [ms] (z) | CPU/grę [ms] (bez) | CPU/grę [ms] (z) | ops/ruch (bez) | ops/ruch (z) | energia/grę [mWh] (bez) | energia/grę [mWh] (z) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| RandomSafe | 44.7% | 48.6% | 3.91 | 43.8% | 41.4% | 1.16 | 0.92 | 0.00 | 0.23 | 0.93 | 0.97 | 66.19 | 62.59 | 3.43 | 3.46 | 0.28 | 0.26 |
| Planner | 28.8% | 29.2% | 0.38 | 65.4% | 65.1% | 1.96 | 1.57 | 0.00 | 0.18 | 0.95 | 0.94 | 71.27 | 63.50 | 5.15 | 5.28 | 0.30 | 0.26 |
| MonteCarlo | 70.8% | 66.3% | -4.51 | 22.0% | 26.7% | 0.50 | 0.40 | 0.00 | 0.19 | 12.51 | 12.66 | 782.40 | 684.57 | 119.23 | 119.16 | 3.26 | 2.85 |

## 10. Zużycie zasobów obliczeniowych, pamięci i energii (założenie 15 W procesora)

| bot | gry | decyzja śr. [ms] | max decyzja [ms] | CPU/ruch [ms] | CPU/grę [ms] | ops/ruch | ops/grę | RAM śr. [KiB] | RAM max [KiB] | energia/grę [mWh] |
|---|---|---|---|---|---|---|---|---|---|---|
| RandomSafe | 36960 | 0.97 | 110.22 | 0.93 | 62.91 | 3.46 | 216.15 | 59557.85 | 60196.00 | 0.26 |
| Planner | 36960 | 0.94 | 119.13 | 0.90 | 64.21 | 5.27 | 311.04 | 59572.90 | 60196.00 | 0.27 |
| MonteCarlo | 36960 | 12.65 | 137914.05 | 11.91 | 693.46 | 119.16 | 6280.49 | 59642.14 | 60196.00 | 2.89 |

## 11. Efektywność botów (skuteczność vs koszt CPU / energii) — analog `bot_efficiency_cost`

| bot | gry | wygrane | decyzja śr. [ms] | CPU/grę [ms] | ops/ruch | energia/grę [mWh] | wygrane / Wh | WR / s CPU | CPU [ms] / WR |
|---|---|---|---|---|---|---|---|---|---|
| RandomSafe | 36960 | 48.3% | 0.97 | 62.91 | 3.46 | 0.26 | 1842.05 | 7.68 | 130.29 |
| Planner | 36960 | 29.1% | 0.94 | 64.21 | 5.27 | 0.27 | 1088.60 | 4.54 | 220.47 |
| MonteCarlo | 36960 | 66.7% | 12.65 | 693.46 | 119.16 | 2.89 | 230.75 | 0.96 | 1040.07 |

## 11b. Ekonomia względem MonteCarlo (tańszy bot jako przeciwnik w rozrywce)

| bot | bot odniesienia | wygrane | CPU odniesienia/grę [ms] | CPU bota/grę [ms] | oszczędność CPU/grę [ms] | oszczędność energii/grę [mWh] | próg opłacalności vs MC [gier] |
|---|---|---|---|---|---|---|---|
| RandomSafe | MonteCarlo | 48.3% | 693.46 | 62.91 | 630.55 | 2.63 | 11 |
| Planner | MonteCarlo | 29.1% | 693.46 | 64.21 | 629.25 | 2.62 | 11 |

_Założenie mocy CPU: **15 W**. `breakeven_vs_mc_games` = ile gier tańszego bota zużywa łącznie tyle energii, co **jedna** gra MonteCarlo._

## 12. Trudność przeciwnika a zużycie zasobów (2p / 3p / 4p): difficulty = ogólny WR przeciwnika; challenge_cost = CPU×difficulty

| gracze | bot | przeciwnik | trudność przeciwnika | gry | wygrane | śr. miejsce | czas przeżycia [s] | decyzja śr. [ms] | CPU/grę [ms] | energia/grę [mWh] | koszt wyzwania [ms CPU] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2 | MonteCarlo | RandomSafe | 48.3% | 18480 | 61.2% | 1.34 | 10.48 | 12.77 | 747.38 | 3.11 | 360.89 |
| 2 | MonteCarlo | Planner | 29.1% | 18480 | 72.2% | 1.24 | 8.51 | 12.52 | 639.54 | 2.66 | 186.26 |
| 2 | Planner | MonteCarlo | 66.7% | 18480 | 23.9% | 1.72 | 8.51 | 0.87 | 59.60 | 0.25 | 39.74 |
| 2 | Planner | RandomSafe | 48.3% | 18480 | 34.3% | 1.62 | 8.32 | 1.00 | 68.82 | 0.29 | 33.23 |
| 2 | RandomSafe | MonteCarlo | 66.7% | 18480 | 34.1% | 1.61 | 10.48 | 0.84 | 60.00 | 0.25 | 40.01 |
| 2 | RandomSafe | Planner | 29.1% | 18480 | 62.5% | 1.34 | 8.32 | 1.10 | 65.82 | 0.27 | 19.17 |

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
- `E_rt_diag_p2_t120s_bot_efficiency_cost.png`
- `E_rt_diag_p2_t120s_by_board_size.png`
- `E_rt_diag_p2_t120s_by_bomb_params.png`
- `E_rt_diag_p2_t120s_by_box_density.png`
- `E_rt_diag_p2_t120s_by_floor.png`
- `E_rt_diag_p2_t120s_by_powerup_rate.png`
- `E_rt_diag_p2_t120s_cpu_ms_overall.png`
- `E_rt_diag_p2_t120s_decision_by_board_size.png`
- `E_rt_diag_p2_t120s_decision_ms_overall.png`
- `E_rt_diag_p2_t120s_difficulty_vs_energy.png`
- `E_rt_diag_p2_t120s_energy_mwh_overall.png`
- `E_rt_diag_p2_t120s_h2h_heatmap.png`
- `E_rt_diag_p2_t120s_head_to_head.png`
- `E_rt_diag_p2_t120s_ops_by_board_size.png`
- `E_rt_diag_p2_t120s_overall_winrate.png`
- `E_rt_diag_p2_t120s_pickups_by_powerup_rate.png`
- `E_rt_diag_p2_t120s_powerup_types.png`
- `E_rt_diag_p2_t120s_powerups_on_off_cost.png`
- `E_rt_diag_p2_t120s_powerups_on_off_physics_actions.png`
- `E_rt_diag_p2_t120s_powerups_on_off_winrate.png`
- `E_rt_diag_p2_t120s_resources_vs_opp_MonteCarlo.png`
- `E_rt_diag_p2_t120s_resources_vs_opp_Planner.png`
- `E_rt_diag_p2_t120s_resources_vs_opp_RandomSafe.png`
- `E_rt_diag_p2_t120s_selfkill_by_bomb.png`
- `E_rt_diag_p2_t120s_survival_MonteCarlo_vs_opp_by_size.png`
- `E_rt_diag_p2_t120s_survival_Planner_vs_opp_by_size.png`
- `E_rt_diag_p2_t120s_survival_RandomSafe_vs_opp_by_size.png`
- `E_rt_diag_p2_t120s_survival_by_board_size.png`
- `E_rt_diag_p2_t120s_survival_by_box_density.png`
- `E_rt_diag_p2_t120s_survival_by_floor.png`

