# Raport diagnostyczny i statystyczny Realtime (`E_rt_diag_p4_t120s`)

Źródło CSV: `E_rt_diag_p4_t120s.csv`.
Łącznie gier: **55440**, wierszy graczy: **221760**.
Wyniki zapisane w: `/home/krzysztof/Desktop/BombermanAI./results/realtime/E_rt_diag_p4_t120s` (oddzielnie od klasycznego trybu).

## 1. Ogólny ranking botów (wszystkie rozgrywki łącznie)

| bot | gry | W | R | P | wygrane | CI od | CI do | śr. miejsce | czas przeżycia [s] | śmierć od własnej bomby | bomby/grę | skrzynie/grę | kopnięcia/grę | rzuty/grę | nagrody/grę | BombUp/grę | FireUp/grę | SpeedUp/grę | Kick/grę | Throw/grę | decyzja śr. [ms] | CPU/grę [ms] | ops/ruch | energia/grę [mWh] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| RandomSafe | 73920 | 6968 | 10500 | 56452 | 9.4% | 9.2% | 9.6% | 2.93 | 11.51 | 70.2% | 4.39 | 3.31 | 1.28 | 0.34 | 0.94 | 0.24 | 0.23 | 0.23 | 0.11 | 0.12 | 0.68 | 48.99 | 3.45 | 0.20 |
| Planner | 73920 | 25838 | 16113 | 31969 | 35.0% | 34.6% | 35.3% | 1.83 | 34.34 | 23.5% | 5.55 | 2.43 | 1.79 | 0.15 | 1.07 | 0.27 | 0.26 | 0.27 | 0.13 | 0.13 | 1.23 | 281.39 | 6.98 | 1.17 |
| MonteCarlo | 73920 | 13335 | 10583 | 50002 | 18.0% | 17.8% | 18.3% | 2.48 | 14.20 | 63.5% | 7.00 | 3.83 | 0.94 | 0.30 | 1.21 | 0.30 | 0.30 | 0.30 | 0.15 | 0.15 | 14.18 | 937.46 | 119.06 | 3.91 |

## 2. Wyniki head-to-head w składach (kto z kim)

| gracze | skład | bot | gry | W | R | P | wygrane | remisy | śr. miejsce | czas przeżycia [s] | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 4 | MonteCarlo vs MonteCarlo vs RandomSafe vs Planner | MonteCarlo | 36960 | 6561 | 2568 | 27831 | 17.8% | 6.9% | 2.46 | 13.86 | 15.44 |
| 4 | MonteCarlo vs MonteCarlo vs RandomSafe vs Planner | RandomSafe | 18480 | 1707 | 1284 | 15489 | 9.2% | 6.9% | 2.96 | 11.04 | 0.84 |
| 4 | MonteCarlo vs MonteCarlo vs RandomSafe vs Planner | Planner | 18480 | 8928 | 1284 | 8268 | 48.3% | 6.9% | 1.86 | 16.96 | 1.41 |
| 4 | Planner vs Planner vs RandomSafe vs MonteCarlo | Planner | 36960 | 7301 | 13628 | 16031 | 19.8% | 36.9% | 1.85 | 51.72 | 1.23 |
| 4 | Planner vs Planner vs RandomSafe vs MonteCarlo | RandomSafe | 18480 | 1383 | 6814 | 10283 | 7.5% | 36.9% | 3.14 | 11.61 | 0.65 |
| 4 | Planner vs Planner vs RandomSafe vs MonteCarlo | MonteCarlo | 18480 | 2982 | 6814 | 8684 | 16.1% | 36.9% | 2.64 | 14.90 | 13.63 |
| 4 | RandomSafe vs RandomSafe vs Planner vs MonteCarlo | RandomSafe | 36960 | 3878 | 2402 | 30680 | 10.5% | 6.5% | 2.82 | 11.69 | 0.62 |
| 4 | RandomSafe vs RandomSafe vs Planner vs MonteCarlo | Planner | 18480 | 9609 | 1201 | 7670 | 52.0% | 6.5% | 1.78 | 16.97 | 1.04 |
| 4 | RandomSafe vs RandomSafe vs Planner vs MonteCarlo | MonteCarlo | 18480 | 3792 | 1201 | 13487 | 20.5% | 6.5% | 2.36 | 14.17 | 12.20 |

## 2b. Skuteczność bota, gdy w meczu uczestniczy dany rywal (2p / 3p / 4p)

| gracze | bot | przeciwnik | gry | W | R | P | wygrane | remisy | śr. miejsce | czas przeżycia [s] | śmierć od własnej bomby | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 4 | MonteCarlo | MonteCarlo | 36960 | 6561 | 2568 | 27831 | 17.8% | 6.9% | 2.46 | 13.86 | 62.3% | 15.44 |
| 4 | MonteCarlo | Planner | 73920 | 13335 | 10583 | 50002 | 18.0% | 14.3% | 2.48 | 14.20 | 63.5% | 14.18 |
| 4 | MonteCarlo | RandomSafe | 73920 | 13335 | 10583 | 50002 | 18.0% | 14.3% | 2.48 | 14.20 | 63.5% | 14.18 |
| 4 | Planner | MonteCarlo | 73920 | 25838 | 16113 | 31969 | 35.0% | 21.8% | 1.83 | 34.34 | 23.5% | 1.23 |
| 4 | Planner | Planner | 36960 | 7301 | 13628 | 16031 | 19.8% | 36.9% | 1.85 | 51.72 | 23.9% | 1.23 |
| 4 | Planner | RandomSafe | 73920 | 25838 | 16113 | 31969 | 35.0% | 21.8% | 1.83 | 34.34 | 23.5% | 1.23 |
| 4 | RandomSafe | MonteCarlo | 73920 | 6968 | 10500 | 56452 | 9.4% | 14.2% | 2.93 | 11.51 | 70.2% | 0.68 |
| 4 | RandomSafe | Planner | 73920 | 6968 | 10500 | 56452 | 9.4% | 14.2% | 2.93 | 11.51 | 70.2% | 0.68 |
| 4 | RandomSafe | RandomSafe | 36960 | 3878 | 2402 | 30680 | 10.5% | 6.5% | 2.82 | 11.69 | 69.4% | 0.62 |

## 3. Skuteczność wg liczby graczy (2 / 3 / 4)

| gracze | bot | gry | W | R | P | wygrane | remisy | śr. miejsce | czas przeżycia [s] | śmierć od własnej bomby | bomby/grę | nagrody/grę |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 4 | MonteCarlo | 73920 | 13335 | 10583 | 50002 | 18.0% | 14.3% | 2.48 | 14.20 | 63.5% | 7.00 | 1.21 |
| 4 | RandomSafe | 73920 | 6968 | 10500 | 56452 | 9.4% | 14.2% | 2.93 | 11.51 | 70.2% | 4.39 | 0.94 |
| 4 | Planner | 73920 | 25838 | 16113 | 31969 | 35.0% | 21.8% | 1.83 | 34.34 | 23.5% | 5.55 | 1.07 |

## 4. Wpływ podłoża (grass / ice / sand / mixed)

| podłoże | bot | gry | wygrane | remisy | śr. miejsce | czas przeżycia [s] | śmierć od własnej bomby | kopnięcia/grę | rzuty/grę | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|---|---|
| grass | MonteCarlo | 18480 | 27.0% | 10.0% | 2.25 | 19.17 | 44.9% | 1.97 | 0.44 | 15.02 |
| grass | RandomSafe | 18480 | 11.1% | 9.5% | 2.86 | 14.48 | 55.5% | 2.63 | 0.56 | 0.83 |
| grass | Planner | 18480 | 29.2% | 11.4% | 2.17 | 24.83 | 33.0% | 3.90 | 0.33 | 1.38 |
| ice | MonteCarlo | 18480 | 17.8% | 12.4% | 2.49 | 10.44 | 66.5% | 0.35 | 0.15 | 14.17 |
| ice | RandomSafe | 18480 | 12.3% | 12.4% | 2.84 | 9.10 | 72.8% | 0.61 | 0.18 | 0.65 |
| ice | Planner | 18480 | 34.0% | 18.7% | 1.94 | 26.78 | 30.7% | 0.85 | 0.0985 | 1.14 |
| sand | MonteCarlo | 18480 | 6.2% | 24.4% | 2.75 | 13.68 | 84.2% | 0.47 | 0.31 | 13.43 |
| sand | RandomSafe | 18480 | 3.4% | 24.6% | 3.15 | 11.26 | 85.8% | 0.55 | 0.29 | 0.55 |
| sand | Planner | 18480 | 42.5% | 42.5% | 1.26 | 59.59 | 1.6% | 0.23 | 0.0281 | 1.11 |
| mixed | MonteCarlo | 18480 | 21.2% | 10.5% | 2.44 | 13.49 | 58.6% | 0.96 | 0.28 | 14.09 |
| mixed | RandomSafe | 18480 | 10.9% | 10.3% | 2.88 | 11.19 | 66.8% | 1.34 | 0.34 | 0.69 |
| mixed | Planner | 18480 | 34.1% | 14.6% | 1.98 | 26.17 | 28.6% | 2.18 | 0.16 | 1.26 |

## 5. Wpływ rozmiaru planszy (7×7 – 15×15): wyniki, przeżycie, koszt decyzji

| plansza | bot | gry | wygrane | remisy | czas przeżycia [s] | czas meczu [s] | śmierć od własnej bomby | decyzja śr. [ms] | CPU/grę [ms] | ops/ruch |
|---|---|---|---|---|---|---|---|---|---|---|
| 7 | MonteCarlo | 7392 | 24.6% | 12.2% | 10.17 | 20.10 | 51.8% | 25.16 | 1129.27 | 266.18 |
| 7 | Planner | 7392 | 31.6% | 17.6% | 23.91 | 27.14 | 17.9% | 1.13 | 207.11 | 9.20 |
| 7 | RandomSafe | 7392 | 8.3% | 12.0% | 5.71 | 19.54 | 65.5% | 0.51 | 17.04 | 3.18 |
| 9 | MonteCarlo | 14784 | 19.7% | 13.9% | 12.50 | 25.87 | 58.7% | 16.82 | 980.46 | 160.69 |
| 9 | Planner | 14784 | 34.1% | 21.2% | 31.54 | 34.83 | 22.0% | 1.09 | 261.64 | 7.59 |
| 9 | RandomSafe | 14784 | 9.0% | 13.6% | 9.26 | 25.77 | 67.2% | 0.57 | 31.60 | 3.39 |
| 11 | MonteCarlo | 29568 | 17.3% | 14.4% | 14.25 | 29.26 | 64.1% | 12.25 | 855.96 | 102.90 |
| 11 | Planner | 29568 | 35.3% | 22.2% | 35.10 | 38.34 | 24.0% | 1.19 | 284.06 | 6.76 |
| 11 | RandomSafe | 29568 | 9.7% | 14.3% | 11.86 | 29.23 | 70.4% | 0.66 | 46.41 | 3.48 |
| 13 | MonteCarlo | 14784 | 16.0% | 15.2% | 16.21 | 32.45 | 69.0% | 11.76 | 962.51 | 67.78 |
| 13 | Planner | 14784 | 36.0% | 22.9% | 37.94 | 41.41 | 25.3% | 1.37 | 302.92 | 6.22 |
| 13 | RandomSafe | 14784 | 9.7% | 15.1% | 14.06 | 32.62 | 72.8% | 0.82 | 71.08 | 3.54 |
| 15 | MonteCarlo | 7392 | 15.4% | 14.9% | 17.36 | 34.47 | 71.7% | 10.44 | 935.50 | 55.90 |
| 15 | Planner | 7392 | 36.7% | 23.1% | 40.18 | 43.70 | 26.4% | 1.44 | 341.41 | 5.97 |
| 15 | RandomSafe | 7392 | 9.6% | 15.2% | 15.25 | 34.51 | 75.1% | 0.87 | 81.83 | 3.56 |

## 5b. Średni czas przeżycia i wygrane na danym rozmiarze względem obecnego w meczu przeciwnika (2p/3p/4p)

| gracze | plansza | bot | przeciwnik | gry | wygrane | śr. miejsce | czas przeżycia [s] | czas meczu [s] | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|---|
| 4 | 7 | MonteCarlo | MonteCarlo | 3696 | 23.1% | 2.28 | 9.62 | 13.63 | 27.15 |
| 4 | 7 | MonteCarlo | Planner | 7392 | 24.6% | 2.25 | 10.17 | 20.10 | 25.16 |
| 4 | 7 | MonteCarlo | RandomSafe | 7392 | 24.6% | 2.25 | 10.17 | 20.10 | 25.16 |
| 4 | 7 | Planner | MonteCarlo | 7392 | 31.6% | 1.98 | 23.91 | 27.14 | 1.13 |
| 4 | 7 | Planner | Planner | 3696 | 20.5% | 2.02 | 37.79 | 41.76 | 1.14 |
| 4 | 7 | Planner | RandomSafe | 7392 | 31.6% | 1.98 | 23.91 | 27.14 | 1.13 |
| 4 | 7 | RandomSafe | MonteCarlo | 7392 | 8.3% | 2.92 | 5.71 | 19.54 | 0.51 |
| 4 | 7 | RandomSafe | Planner | 7392 | 8.3% | 2.92 | 5.71 | 19.54 | 0.51 |
| 4 | 7 | RandomSafe | RandomSafe | 3696 | 10.5% | 2.75 | 5.70 | 11.39 | 0.49 |
| 4 | 9 | MonteCarlo | MonteCarlo | 7392 | 19.3% | 2.42 | 11.89 | 17.02 | 17.58 |
| 4 | 9 | MonteCarlo | Planner | 14784 | 19.7% | 2.43 | 12.50 | 25.87 | 16.82 |
| 4 | 9 | MonteCarlo | RandomSafe | 14784 | 19.7% | 2.43 | 12.50 | 25.87 | 16.82 |
| 4 | 9 | Planner | MonteCarlo | 14784 | 34.1% | 1.86 | 31.54 | 34.83 | 1.09 |
| 4 | 9 | Planner | Planner | 7392 | 19.8% | 1.86 | 49.04 | 52.84 | 1.13 |
| 4 | 9 | Planner | RandomSafe | 14784 | 34.1% | 1.86 | 31.54 | 34.83 | 1.09 |
| 4 | 9 | RandomSafe | MonteCarlo | 14784 | 9.0% | 2.95 | 9.26 | 25.77 | 0.57 |
| 4 | 9 | RandomSafe | Planner | 14784 | 9.0% | 2.95 | 9.26 | 25.77 | 0.57 |
| 4 | 9 | RandomSafe | RandomSafe | 7392 | 10.2% | 2.83 | 9.38 | 16.61 | 0.55 |
| 4 | 11 | MonteCarlo | MonteCarlo | 14784 | 17.0% | 2.49 | 13.90 | 20.22 | 12.18 |
| 4 | 11 | MonteCarlo | Planner | 29568 | 17.3% | 2.51 | 14.25 | 29.26 | 12.25 |
| 4 | 11 | MonteCarlo | RandomSafe | 29568 | 17.3% | 2.51 | 14.25 | 29.26 | 12.25 |
| 4 | 11 | Planner | MonteCarlo | 29568 | 35.3% | 1.82 | 35.10 | 38.34 | 1.19 |
| 4 | 11 | Planner | Planner | 14784 | 19.6% | 1.83 | 53.02 | 56.52 | 1.31 |
| 4 | 11 | Planner | RandomSafe | 29568 | 35.3% | 1.82 | 35.10 | 38.34 | 1.19 |
| 4 | 11 | RandomSafe | MonteCarlo | 29568 | 9.7% | 2.93 | 11.86 | 29.23 | 0.66 |
| 4 | 11 | RandomSafe | Planner | 29568 | 9.7% | 2.93 | 11.86 | 29.23 | 0.66 |
| 4 | 11 | RandomSafe | RandomSafe | 14784 | 10.7% | 2.82 | 12.00 | 20.10 | 0.62 |
| 4 | 13 | MonteCarlo | MonteCarlo | 7392 | 16.1% | 2.51 | 16.13 | 23.31 | 14.82 |
| 4 | 13 | MonteCarlo | Planner | 14784 | 16.0% | 2.55 | 16.21 | 32.45 | 11.76 |
| 4 | 13 | MonteCarlo | RandomSafe | 14784 | 16.0% | 2.55 | 16.21 | 32.45 | 11.76 |
| 4 | 13 | Planner | MonteCarlo | 14784 | 36.0% | 1.80 | 37.94 | 41.41 | 1.37 |
| 4 | 13 | Planner | Planner | 7392 | 19.6% | 1.81 | 55.52 | 59.16 | 1.19 |
| 4 | 13 | Planner | RandomSafe | 14784 | 36.0% | 1.80 | 37.94 | 41.41 | 1.37 |
| 4 | 13 | RandomSafe | MonteCarlo | 14784 | 9.7% | 2.93 | 14.06 | 32.62 | 0.82 |
| 4 | 13 | RandomSafe | Planner | 14784 | 9.7% | 2.93 | 14.06 | 32.62 | 0.82 |
| 4 | 13 | RandomSafe | RandomSafe | 7392 | 10.6% | 2.82 | 14.49 | 24.02 | 0.70 |
| 4 | 15 | MonteCarlo | MonteCarlo | 3696 | 15.7% | 2.53 | 17.32 | 25.20 | 13.75 |
| 4 | 15 | MonteCarlo | Planner | 7392 | 15.4% | 2.57 | 17.36 | 34.47 | 10.44 |
| 4 | 15 | MonteCarlo | RandomSafe | 7392 | 15.4% | 2.57 | 17.36 | 34.47 | 10.44 |
| 4 | 15 | Planner | MonteCarlo | 7392 | 36.7% | 1.77 | 40.18 | 43.70 | 1.44 |
| 4 | 15 | Planner | Planner | 3696 | 19.6% | 1.79 | 58.24 | 62.13 | 1.21 |
| 4 | 15 | Planner | RandomSafe | 7392 | 36.7% | 1.77 | 40.18 | 43.70 | 1.44 |
| 4 | 15 | RandomSafe | MonteCarlo | 7392 | 9.6% | 2.94 | 15.25 | 34.51 | 0.87 |
| 4 | 15 | RandomSafe | Planner | 7392 | 9.6% | 2.94 | 15.25 | 34.51 | 0.87 |
| 4 | 15 | RandomSafe | RandomSafe | 3696 | 10.0% | 2.82 | 15.43 | 25.36 | 0.69 |

## 6. Wpływ zapalnika (3/4/5) i promienia startowego (1/2)

| zapalnik | promień | bot | gry | wygrane | remisy | śmierć od własnej bomby | czas przeżycia [s] | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|
| 3 | 1 | MonteCarlo | 12320 | 15.7% | 15.6% | 72.5% | 9.37 | 12.53 |
| 3 | 1 | Planner | 12320 | 36.3% | 26.0% | 21.7% | 35.32 | 0.98 |
| 3 | 1 | RandomSafe | 12320 | 8.7% | 15.6% | 81.9% | 7.28 | 0.57 |
| 3 | 2 | MonteCarlo | 12320 | 8.7% | 22.6% | 80.8% | 7.64 | 13.41 |
| 3 | 2 | Planner | 12320 | 42.9% | 38.5% | 5.1% | 47.92 | 1.13 |
| 3 | 2 | RandomSafe | 12320 | 2.4% | 22.5% | 90.5% | 4.62 | 0.56 |
| 4 | 1 | MonteCarlo | 12320 | 22.3% | 11.1% | 57.1% | 15.52 | 13.94 |
| 4 | 1 | Planner | 12320 | 28.2% | 15.8% | 35.6% | 28.29 | 1.18 |
| 4 | 1 | RandomSafe | 12320 | 15.0% | 11.1% | 62.4% | 14.91 | 0.71 |
| 4 | 2 | MonteCarlo | 12320 | 16.9% | 13.0% | 64.6% | 12.18 | 14.69 |
| 4 | 2 | Planner | 12320 | 39.7% | 19.2% | 19.9% | 30.49 | 1.30 |
| 4 | 2 | RandomSafe | 12320 | 7.2% | 12.9% | 74.4% | 8.68 | 0.67 |
| 5 | 1 | MonteCarlo | 12320 | 24.1% | 10.8% | 51.4% | 22.46 | 14.82 |
| 5 | 1 | Planner | 12320 | 28.4% | 14.4% | 33.3% | 32.76 | 1.37 |
| 5 | 1 | RandomSafe | 12320 | 13.5% | 10.8% | 54.0% | 20.27 | 0.81 |
| 5 | 2 | MonteCarlo | 12320 | 20.6% | 12.8% | 54.9% | 18.01 | 15.67 |
| 5 | 2 | Planner | 12320 | 34.2% | 16.9% | 25.2% | 31.29 | 1.40 |
| 5 | 2 | RandomSafe | 12320 | 9.7% | 12.4% | 58.3% | 13.28 | 0.77 |

## 7. Wpływ szansy wypadnięcia ulepszeń (0% – 100%)

| szansa power-up | bot | gry | wygrane | remisy | nagrody/grę | BombUp/grę | FireUp/grę | SpeedUp/grę | Kick/grę | Throw/grę | kopnięcia/grę | rzuty/grę | czas przeżycia [s] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0.00 | MonteCarlo | 6720 | 20.6% | 13.5% | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 1.10 | 0.00 | 15.88 |
| 0.00 | Planner | 6720 | 34.3% | 21.5% | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 2.02 | 0.00 | 35.46 |
| 0.00 | RandomSafe | 6720 | 8.1% | 13.1% | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 1.37 | 0.00 | 11.40 |
| 0.10 | MonteCarlo | 6720 | 18.7% | 13.9% | 0.28 | 0.0656 | 0.0688 | 0.0720 | 0.0335 | 0.0384 | 1.04 | 0.11 | 15.44 |
| 0.10 | Planner | 6720 | 35.4% | 21.7% | 0.22 | 0.0591 | 0.0563 | 0.0519 | 0.0228 | 0.0292 | 2.02 | 0.0519 | 35.25 |
| 0.10 | RandomSafe | 6720 | 8.5% | 13.9% | 0.20 | 0.0503 | 0.0479 | 0.0524 | 0.0232 | 0.0289 | 1.35 | 0.12 | 11.81 |
| 0.20 | MonteCarlo | 6720 | 19.0% | 14.2% | 0.56 | 0.14 | 0.14 | 0.14 | 0.0698 | 0.0624 | 1.00 | 0.16 | 14.77 |
| 0.20 | Planner | 6720 | 35.0% | 22.2% | 0.44 | 0.11 | 0.10 | 0.11 | 0.0577 | 0.0542 | 1.96 | 0.0737 | 35.75 |
| 0.20 | RandomSafe | 6720 | 8.5% | 13.8% | 0.40 | 0.11 | 0.0935 | 0.10 | 0.0457 | 0.0512 | 1.34 | 0.20 | 11.64 |
| 0.30 | MonteCarlo | 6720 | 17.9% | 14.4% | 0.81 | 0.21 | 0.21 | 0.20 | 0.10 | 0.0945 | 0.95 | 0.21 | 14.34 |
| 0.30 | Planner | 6720 | 35.0% | 22.5% | 0.65 | 0.16 | 0.17 | 0.17 | 0.0792 | 0.0753 | 1.88 | 0.0999 | 35.23 |
| 0.30 | RandomSafe | 6720 | 9.4% | 14.1% | 0.58 | 0.15 | 0.15 | 0.15 | 0.0737 | 0.0713 | 1.32 | 0.24 | 11.35 |
| 0.40 | MonteCarlo | 6720 | 18.2% | 14.1% | 1.04 | 0.26 | 0.26 | 0.25 | 0.13 | 0.13 | 0.97 | 0.27 | 14.32 |
| 0.40 | Planner | 6720 | 34.8% | 21.7% | 0.85 | 0.22 | 0.22 | 0.21 | 0.0990 | 0.11 | 1.86 | 0.14 | 34.71 |
| 0.40 | RandomSafe | 6720 | 9.5% | 14.0% | 0.78 | 0.21 | 0.19 | 0.19 | 0.0967 | 0.0969 | 1.32 | 0.32 | 11.49 |
| 0.50 | MonteCarlo | 6720 | 18.3% | 15.0% | 1.24 | 0.31 | 0.30 | 0.32 | 0.15 | 0.16 | 0.96 | 0.33 | 14.57 |
| 0.50 | Planner | 6720 | 34.0% | 22.4% | 1.05 | 0.27 | 0.26 | 0.26 | 0.13 | 0.13 | 1.83 | 0.17 | 34.51 |
| 0.50 | RandomSafe | 6720 | 9.7% | 14.8% | 0.93 | 0.24 | 0.23 | 0.22 | 0.11 | 0.11 | 1.26 | 0.37 | 11.43 |
| 0.60 | MonteCarlo | 6720 | 17.6% | 14.8% | 1.48 | 0.35 | 0.37 | 0.38 | 0.19 | 0.18 | 0.92 | 0.38 | 13.91 |
| 0.60 | Planner | 6720 | 34.8% | 22.2% | 1.28 | 0.31 | 0.32 | 0.33 | 0.17 | 0.16 | 1.70 | 0.19 | 34.18 |
| 0.60 | RandomSafe | 6720 | 9.6% | 15.1% | 1.13 | 0.28 | 0.28 | 0.29 | 0.14 | 0.14 | 1.23 | 0.42 | 11.63 |
| 0.70 | MonteCarlo | 6720 | 16.9% | 14.2% | 1.71 | 0.42 | 0.43 | 0.43 | 0.21 | 0.21 | 0.86 | 0.39 | 13.30 |
| 0.70 | Planner | 6720 | 35.6% | 21.4% | 1.51 | 0.37 | 0.38 | 0.38 | 0.19 | 0.19 | 1.67 | 0.22 | 33.81 |
| 0.70 | RandomSafe | 6720 | 10.0% | 14.0% | 1.34 | 0.33 | 0.35 | 0.33 | 0.17 | 0.16 | 1.29 | 0.46 | 11.65 |
| 0.80 | MonteCarlo | 6720 | 17.1% | 14.0% | 1.91 | 0.46 | 0.48 | 0.49 | 0.23 | 0.24 | 0.86 | 0.47 | 13.41 |
| 0.80 | Planner | 6720 | 35.2% | 20.9% | 1.74 | 0.43 | 0.42 | 0.45 | 0.22 | 0.21 | 1.63 | 0.24 | 33.18 |
| 0.80 | RandomSafe | 6720 | 10.5% | 14.0% | 1.51 | 0.38 | 0.38 | 0.38 | 0.18 | 0.19 | 1.23 | 0.51 | 11.52 |
| 0.90 | MonteCarlo | 6720 | 17.0% | 14.9% | 2.09 | 0.52 | 0.51 | 0.52 | 0.27 | 0.27 | 0.84 | 0.49 | 13.31 |
| 0.90 | Planner | 6720 | 35.2% | 21.9% | 1.89 | 0.48 | 0.46 | 0.48 | 0.23 | 0.24 | 1.54 | 0.25 | 33.26 |
| 0.90 | RandomSafe | 6720 | 9.9% | 14.7% | 1.62 | 0.43 | 0.39 | 0.40 | 0.20 | 0.21 | 1.18 | 0.55 | 11.13 |
| 1.00 | MonteCarlo | 6720 | 17.4% | 14.3% | 2.25 | 0.57 | 0.56 | 0.55 | 0.28 | 0.28 | 0.83 | 0.45 | 12.89 |
| 1.00 | Planner | 6720 | 35.1% | 21.4% | 2.12 | 0.54 | 0.52 | 0.52 | 0.27 | 0.27 | 1.58 | 0.26 | 32.46 |
| 1.00 | RandomSafe | 6720 | 10.0% | 14.7% | 1.81 | 0.46 | 0.44 | 0.46 | 0.23 | 0.22 | 1.21 | 0.55 | 11.52 |

## 7b. Rozbicie zebranych ulepszeń na typy (mecze z powerup_rate > 0)

| bot | gry | nagrody/grę | BombUp/grę | FireUp/grę | SpeedUp/grę | Kick/grę | Throw/grę | kopnięcia/grę | rzuty/grę |
|---|---|---|---|---|---|---|---|---|---|
| RandomSafe | 67200 | 1.03 | 0.26 | 0.26 | 0.26 | 0.13 | 0.13 | 1.27 | 0.38 |
| Planner | 67200 | 1.17 | 0.29 | 0.29 | 0.30 | 0.15 | 0.15 | 1.77 | 0.17 |
| MonteCarlo | 67200 | 1.34 | 0.33 | 0.33 | 0.34 | 0.17 | 0.17 | 0.92 | 0.33 |

## 8. Wpływ zagęszczenia skrzyń (10% – 70%)

| gęstość skrzyń | bot | gry | wygrane | remisy | czas przeżycia [s] | czas meczu [s] | skrzynie/grę | nagrody/grę | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|---|
| 0.10 | MonteCarlo | 10560 | 18.6% | 13.7% | 13.25 | 27.23 | 0.84 | 0.29 | 13.83 |
| 0.10 | Planner | 10560 | 32.9% | 20.6% | 31.27 | 35.46 | 0.49 | 0.28 | 1.72 |
| 0.10 | RandomSafe | 10560 | 11.5% | 13.7% | 11.62 | 27.31 | 1.10 | 0.28 | 0.88 |
| 0.20 | MonteCarlo | 10560 | 19.3% | 13.7% | 13.06 | 26.97 | 1.88 | 0.63 | 13.79 |
| 0.20 | Planner | 10560 | 33.2% | 20.6% | 31.93 | 35.57 | 1.11 | 0.58 | 1.51 |
| 0.20 | RandomSafe | 10560 | 10.5% | 13.3% | 10.97 | 27.09 | 1.83 | 0.48 | 0.79 |
| 0.30 | MonteCarlo | 10560 | 19.2% | 13.8% | 13.97 | 27.71 | 3.05 | 0.99 | 13.83 |
| 0.30 | Planner | 10560 | 34.0% | 20.8% | 32.37 | 35.96 | 1.78 | 0.85 | 1.30 |
| 0.30 | RandomSafe | 10560 | 9.7% | 13.8% | 10.95 | 27.67 | 2.60 | 0.71 | 0.70 |
| 0.40 | MonteCarlo | 10560 | 18.9% | 14.1% | 14.37 | 28.60 | 4.05 | 1.31 | 14.11 |
| 0.40 | Planner | 10560 | 34.5% | 21.3% | 33.75 | 37.17 | 2.45 | 1.11 | 1.17 |
| 0.40 | RandomSafe | 10560 | 9.3% | 13.8% | 11.41 | 28.49 | 3.34 | 0.94 | 0.65 |
| 0.50 | MonteCarlo | 10560 | 17.8% | 14.4% | 14.65 | 29.56 | 5.01 | 1.59 | 14.31 |
| 0.50 | Planner | 10560 | 35.9% | 22.1% | 35.59 | 38.54 | 3.12 | 1.33 | 1.04 |
| 0.50 | RandomSafe | 10560 | 8.5% | 14.5% | 11.55 | 29.44 | 4.07 | 1.16 | 0.61 |
| 0.60 | MonteCarlo | 10560 | 16.7% | 14.7% | 14.83 | 30.18 | 5.69 | 1.78 | 14.59 |
| 0.60 | Planner | 10560 | 37.0% | 22.7% | 36.76 | 39.57 | 3.74 | 1.55 | 0.96 |
| 0.60 | RandomSafe | 10560 | 8.3% | 14.7% | 11.90 | 30.12 | 4.77 | 1.39 | 0.58 |
| 0.70 | MonteCarlo | 10560 | 15.7% | 15.8% | 15.23 | 31.54 | 6.27 | 1.92 | 14.78 |
| 0.70 | Planner | 10560 | 37.1% | 24.5% | 38.73 | 41.41 | 4.32 | 1.77 | 0.88 |
| 0.70 | RandomSafe | 10560 | 8.2% | 15.7% | 12.15 | 31.34 | 5.42 | 1.60 | 0.55 |

## 9. Porównanie: ulepszenia wyłączone (rate=0%) vs włączone (rate>0%) — w tym kick/throw (= fizyka interaktywna)

| bot | WR (bez ulepszeń) | WR (z ulepszeniami) | zmiana WR [p.p.] | self-kill (bez) | self-kill (z) | kopnięcia (bez) | kopnięcia (z) | rzuty (bez) | rzuty (z) | decyzja [ms] (bez) | decyzja [ms] (z) | CPU/grę [ms] (bez) | CPU/grę [ms] (z) | ops/ruch (bez) | ops/ruch (z) | energia/grę [mWh] (bez) | energia/grę [mWh] (z) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| RandomSafe | 8.1% | 9.6% | 1.46 | 72.0% | 70.1% | 1.37 | 1.27 | 0.00 | 0.38 | 0.66 | 0.68 | 46.81 | 49.20 | 3.41 | 3.46 | 0.20 | 0.21 |
| Planner | 34.3% | 35.0% | 0.67 | 25.3% | 23.3% | 2.02 | 1.77 | 0.00 | 0.17 | 1.16 | 1.23 | 264.66 | 283.06 | 6.76 | 7.00 | 1.10 | 1.18 |
| MonteCarlo | 20.6% | 17.8% | -2.76 | 61.1% | 63.8% | 1.10 | 0.92 | 0.00 | 0.33 | 14.00 | 14.20 | 1030.27 | 928.17 | 119.20 | 119.05 | 4.29 | 3.87 |

## 10. Zużycie zasobów obliczeniowych, pamięci i energii (założenie 15 W procesora)

| bot | gry | decyzja śr. [ms] | max decyzja [ms] | CPU/ruch [ms] | CPU/grę [ms] | ops/ruch | ops/grę | RAM śr. [KiB] | RAM max [KiB] | energia/grę [mWh] |
|---|---|---|---|---|---|---|---|---|---|---|
| RandomSafe | 73920 | 0.68 | 100.25 | 0.59 | 48.99 | 3.45 | 260.98 | 27941.43 | 63436.00 | 0.20 |
| Planner | 73920 | 1.23 | 152.71 | 1.08 | 281.39 | 6.98 | 2062.74 | 27934.45 | 63436.00 | 1.17 |
| MonteCarlo | 73920 | 14.18 | 283.56 | 12.93 | 937.46 | 119.06 | 8988.91 | 31261.09 | 63436.00 | 3.91 |

## 11. Efektywność botów (skuteczność vs koszt CPU / energii) — analog `bot_efficiency_cost`

| bot | gry | wygrane | decyzja śr. [ms] | CPU/grę [ms] | ops/ruch | energia/grę [mWh] | wygrane / Wh | WR / s CPU | CPU [ms] / WR |
|---|---|---|---|---|---|---|---|---|---|
| RandomSafe | 73920 | 9.4% | 0.68 | 48.99 | 3.45 | 0.20 | 461.84 | 1.92 | 519.67 |
| Planner | 73920 | 35.0% | 1.23 | 281.39 | 6.98 | 1.17 | 298.13 | 1.24 | 805.02 |
| MonteCarlo | 73920 | 18.0% | 14.18 | 937.46 | 119.06 | 3.91 | 46.18 | 0.19 | 5196.60 |

## 11b. Ekonomia względem MonteCarlo (tańszy bot jako przeciwnik w rozrywce)

| bot | bot odniesienia | wygrane | CPU odniesienia/grę [ms] | CPU bota/grę [ms] | oszczędność CPU/grę [ms] | oszczędność energii/grę [mWh] | próg opłacalności vs MC [gier] |
|---|---|---|---|---|---|---|---|
| RandomSafe | MonteCarlo | 9.4% | 937.46 | 48.99 | 888.47 | 3.70 | 19 |
| Planner | MonteCarlo | 35.0% | 937.46 | 281.39 | 656.07 | 2.73 | 3 |

_Założenie mocy CPU: **15 W**. `breakeven_vs_mc_games` = ile gier tańszego bota zużywa łącznie tyle energii, co **jedna** gra MonteCarlo._

## 12. Trudność przeciwnika a zużycie zasobów (2p / 3p / 4p): difficulty = ogólny WR przeciwnika; challenge_cost = CPU×difficulty

| gracze | bot | przeciwnik | trudność przeciwnika | gry | wygrane | śr. miejsce | czas przeżycia [s] | decyzja śr. [ms] | CPU/grę [ms] | energia/grę [mWh] | koszt wyzwania [ms CPU] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 4 | MonteCarlo | Planner | 35.0% | 73920 | 18.0% | 2.48 | 14.20 | 14.18 | 937.46 | 3.91 | 327.68 |
| 4 | MonteCarlo | MonteCarlo | 18.0% | 36960 | 17.8% | 2.46 | 13.86 | 15.44 | 1040.62 | 4.34 | 187.73 |
| 4 | MonteCarlo | RandomSafe | 9.4% | 73920 | 18.0% | 2.48 | 14.20 | 14.18 | 937.46 | 3.91 | 88.37 |
| 4 | Planner | Planner | 35.0% | 36960 | 19.8% | 1.85 | 51.72 | 1.23 | 438.45 | 1.83 | 153.26 |
| 4 | Planner | MonteCarlo | 18.0% | 73920 | 35.0% | 1.83 | 34.34 | 1.23 | 281.39 | 1.17 | 50.76 |
| 4 | Planner | RandomSafe | 9.4% | 73920 | 35.0% | 1.83 | 34.34 | 1.23 | 281.39 | 1.17 | 26.52 |
| 4 | RandomSafe | Planner | 35.0% | 73920 | 9.4% | 2.93 | 11.51 | 0.68 | 48.99 | 0.20 | 17.12 |
| 4 | RandomSafe | MonteCarlo | 18.0% | 73920 | 9.4% | 2.93 | 11.51 | 0.68 | 48.99 | 0.20 | 8.84 |
| 4 | RandomSafe | RandomSafe | 9.4% | 36960 | 10.5% | 2.82 | 11.69 | 0.62 | 43.09 | 0.18 | 4.06 |

## 12b. Trudność pełnego składu rywali w grach 3p/4p vs zasoby (difficulty = średni WR rywali w meczu)

| gracze | bot | przeciwnicy w meczu | trudność przeciwnika | gry | wygrane | śr. miejsce | czas przeżycia [s] | decyzja śr. [ms] | CPU/grę [ms] | energia/grę [mWh] | koszt wyzwania [ms CPU] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 4 | MonteCarlo | Planner+Planner+RandomSafe | 26.4% | 18480 | 16.1% | 2.64 | 14.90 | 13.63 | 903.43 | 3.76 | 238.91 |
| 4 | MonteCarlo | MonteCarlo+Planner+RandomSafe | 20.8% | 36960 | 17.8% | 2.46 | 13.86 | 15.44 | 1040.62 | 4.34 | 216.52 |
| 4 | MonteCarlo | Planner+RandomSafe+RandomSafe | 17.9% | 18480 | 20.5% | 2.36 | 14.17 | 12.20 | 765.15 | 3.19 | 137.23 |
| 4 | Planner | MonteCarlo+Planner+RandomSafe | 20.8% | 36960 | 19.8% | 1.85 | 51.72 | 1.23 | 438.45 | 1.83 | 91.23 |
| 4 | Planner | MonteCarlo+MonteCarlo+RandomSafe | 15.2% | 18480 | 48.3% | 1.86 | 16.96 | 1.41 | 150.56 | 0.63 | 22.84 |
| 4 | Planner | MonteCarlo+RandomSafe+RandomSafe | 12.3% | 18480 | 52.0% | 1.78 | 16.97 | 1.04 | 98.09 | 0.41 | 12.06 |
| 4 | RandomSafe | MonteCarlo+Planner+Planner | 29.3% | 18480 | 7.5% | 3.14 | 11.61 | 0.65 | 44.02 | 0.18 | 12.90 |
| 4 | RandomSafe | MonteCarlo+MonteCarlo+Planner | 23.7% | 18480 | 9.2% | 2.96 | 11.04 | 0.84 | 65.74 | 0.27 | 15.57 |
| 4 | RandomSafe | MonteCarlo+Planner+RandomSafe | 20.8% | 36960 | 10.5% | 2.82 | 11.69 | 0.62 | 43.09 | 0.18 | 8.97 |

## Indeks wykresów

- `E_rt_diag_p4_t120s_bot_efficiency_cost.png`
- `E_rt_diag_p4_t120s_by_board_size.png`
- `E_rt_diag_p4_t120s_by_bomb_params.png`
- `E_rt_diag_p4_t120s_by_box_density.png`
- `E_rt_diag_p4_t120s_by_floor.png`
- `E_rt_diag_p4_t120s_by_powerup_rate.png`
- `E_rt_diag_p4_t120s_cpu_ms_overall.png`
- `E_rt_diag_p4_t120s_decision_by_board_size.png`
- `E_rt_diag_p4_t120s_decision_ms_overall.png`
- `E_rt_diag_p4_t120s_difficulty_vs_energy.png`
- `E_rt_diag_p4_t120s_energy_mwh_overall.png`
- `E_rt_diag_p4_t120s_lineups_4p_placement.png`
- `E_rt_diag_p4_t120s_lineups_4p_winrate.png`
- `E_rt_diag_p4_t120s_opp_presence_place_heatmap.png`
- `E_rt_diag_p4_t120s_opp_presence_wr_heatmap.png`
- `E_rt_diag_p4_t120s_ops_by_board_size.png`
- `E_rt_diag_p4_t120s_overall_winrate.png`
- `E_rt_diag_p4_t120s_pickups_by_powerup_rate.png`
- `E_rt_diag_p4_t120s_powerup_types.png`
- `E_rt_diag_p4_t120s_powerups_on_off_cost.png`
- `E_rt_diag_p4_t120s_powerups_on_off_physics_actions.png`
- `E_rt_diag_p4_t120s_powerups_on_off_winrate.png`
- `E_rt_diag_p4_t120s_resources_vs_opp_MonteCarlo.png`
- `E_rt_diag_p4_t120s_resources_vs_opp_Planner.png`
- `E_rt_diag_p4_t120s_resources_vs_opp_RandomSafe.png`
- `E_rt_diag_p4_t120s_selfkill_by_bomb.png`
- `E_rt_diag_p4_t120s_survival_MonteCarlo_vs_opp_by_size.png`
- `E_rt_diag_p4_t120s_survival_Planner_vs_opp_by_size.png`
- `E_rt_diag_p4_t120s_survival_RandomSafe_vs_opp_by_size.png`
- `E_rt_diag_p4_t120s_survival_by_board_size.png`
- `E_rt_diag_p4_t120s_survival_by_box_density.png`
- `E_rt_diag_p4_t120s_survival_by_floor.png`

