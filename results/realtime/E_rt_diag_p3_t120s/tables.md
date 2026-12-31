# Raport diagnostyczny i statystyczny Realtime (`E_rt_diag_p3_t120s`)

Źródło CSV: `E_rt_diag_p3_t120s.csv`.
Łącznie gier: **18480**, wierszy graczy: **55440**.
Wyniki zapisane w: `/home/krzysztof/Desktop/BombermanAI./results/realtime/E_rt_diag_p3_t120s` (oddzielnie od klasycznego trybu).

## 1. Ogólny ranking botów (wszystkie rozgrywki łącznie)

| bot | gry | W | R | P | wygrane | CI od | CI do | śr. miejsce | czas przeżycia [s] | śmierć od własnej bomby | bomby/grę | skrzynie/grę | kopnięcia/grę | rzuty/grę | nagrody/grę | BombUp/grę | FireUp/grę | SpeedUp/grę | Kick/grę | Throw/grę | decyzja śr. [ms] | CPU/grę [ms] | ops/ruch | energia/grę [mWh] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| RandomSafe | 18480 | 2361 | 1050 | 15069 | 12.8% | 12.3% | 13.3% | 2.34 | 11.99 | 68.7% | 4.47 | 3.55 | 1.28 | 0.35 | 0.96 | 0.23 | 0.24 | 0.24 | 0.12 | 0.12 | 0.98 | 78.58 | 3.46 | 0.33 |
| Planner | 18480 | 10805 | 1050 | 6625 | 58.5% | 57.8% | 59.2% | 1.51 | 16.30 | 19.9% | 5.31 | 2.73 | 1.60 | 0.15 | 1.08 | 0.27 | 0.27 | 0.27 | 0.13 | 0.13 | 1.61 | 165.78 | 5.92 | 0.69 |
| MonteCarlo | 18480 | 4264 | 1050 | 13166 | 23.1% | 22.5% | 23.7% | 2.02 | 13.95 | 62.3% | 6.94 | 4.12 | 0.87 | 0.29 | 1.25 | 0.32 | 0.31 | 0.31 | 0.16 | 0.15 | 18.19 | 1269.93 | 119.12 | 5.29 |

## 2. Wyniki head-to-head w składach (kto z kim)

| gracze | skład | bot | gry | W | R | P | wygrane | remisy | śr. miejsce | czas przeżycia [s] | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 3 | RandomSafe vs Planner vs MonteCarlo | RandomSafe | 18480 | 2361 | 1050 | 15069 | 12.8% | 5.7% | 2.34 | 11.99 | 0.98 |
| 3 | RandomSafe vs Planner vs MonteCarlo | Planner | 18480 | 10805 | 1050 | 6625 | 58.5% | 5.7% | 1.51 | 16.30 | 1.61 |
| 3 | RandomSafe vs Planner vs MonteCarlo | MonteCarlo | 18480 | 4264 | 1050 | 13166 | 23.1% | 5.7% | 2.02 | 13.95 | 18.19 |

## 3. Skuteczność wg liczby graczy (2 / 3 / 4)

| gracze | bot | gry | W | R | P | wygrane | remisy | śr. miejsce | czas przeżycia [s] | śmierć od własnej bomby | bomby/grę | nagrody/grę |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 3 | RandomSafe | 18480 | 2361 | 1050 | 15069 | 12.8% | 5.7% | 2.34 | 11.99 | 68.7% | 4.47 | 0.96 |
| 3 | Planner | 18480 | 10805 | 1050 | 6625 | 58.5% | 5.7% | 1.51 | 16.30 | 19.9% | 5.31 | 1.08 |
| 3 | MonteCarlo | 18480 | 4264 | 1050 | 13166 | 23.1% | 5.7% | 2.02 | 13.95 | 62.3% | 6.94 | 1.25 |

## 4. Wpływ podłoża (grass / ice / sand / mixed)

| podłoże | bot | gry | wygrane | remisy | śr. miejsce | czas przeżycia [s] | śmierć od własnej bomby | kopnięcia/grę | rzuty/grę | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|---|---|
| grass | RandomSafe | 4620 | 16.3% | 6.7% | 2.27 | 14.85 | 53.8% | 2.62 | 0.58 | 1.11 |
| grass | Planner | 4620 | 41.5% | 6.7% | 1.75 | 19.49 | 28.2% | 3.50 | 0.34 | 1.69 |
| grass | MonteCarlo | 4620 | 35.6% | 6.7% | 1.84 | 18.73 | 42.2% | 1.85 | 0.47 | 18.09 |
| ice | RandomSafe | 4620 | 15.8% | 4.6% | 2.30 | 8.94 | 71.6% | 0.56 | 0.17 | 0.92 |
| ice | Planner | 4620 | 56.7% | 4.6% | 1.56 | 11.04 | 26.6% | 0.77 | 0.10 | 1.45 |
| ice | MonteCarlo | 4620 | 22.9% | 4.6% | 2.03 | 10.09 | 64.0% | 0.33 | 0.15 | 17.98 |
| sand | RandomSafe | 4620 | 4.5% | 6.4% | 2.50 | 12.78 | 85.1% | 0.55 | 0.28 | 0.88 |
| sand | Planner | 4620 | 81.1% | 6.4% | 1.16 | 20.16 | 1.3% | 0.22 | 0.0195 | 1.68 |
| sand | MonteCarlo | 4620 | 8.0% | 6.4% | 2.22 | 14.29 | 85.3% | 0.47 | 0.28 | 18.28 |
| mixed | RandomSafe | 4620 | 14.6% | 5.0% | 2.29 | 11.39 | 64.4% | 1.38 | 0.35 | 1.03 |
| mixed | Planner | 4620 | 54.5% | 5.0% | 1.58 | 14.53 | 23.5% | 1.93 | 0.16 | 1.61 |
| mixed | MonteCarlo | 4620 | 25.8% | 5.0% | 2.01 | 12.67 | 57.8% | 0.85 | 0.26 | 18.42 |

## 5. Wpływ rozmiaru planszy (7×7 – 15×15): wyniki, przeżycie, koszt decyzji

| plansza | bot | gry | wygrane | remisy | czas przeżycia [s] | czas meczu [s] | śmierć od własnej bomby | decyzja śr. [ms] | CPU/grę [ms] | ops/ruch |
|---|---|---|---|---|---|---|---|---|---|---|
| 7 | MonteCarlo | 1848 | 25.9% | 3.5% | 10.06 | 12.09 | 53.3% | 36.40 | 1856.49 | 266.38 |
| 7 | Planner | 1848 | 55.6% | 3.5% | 10.98 | 12.09 | 16.9% | 1.59 | 112.39 | 7.41 |
| 7 | RandomSafe | 1848 | 15.0% | 3.5% | 7.07 | 12.09 | 63.0% | 0.87 | 40.24 | 3.29 |
| 9 | MonteCarlo | 3696 | 25.1% | 5.4% | 12.47 | 15.18 | 57.0% | 23.31 | 1551.01 | 160.68 |
| 9 | Planner | 3696 | 58.0% | 5.4% | 13.98 | 15.18 | 19.3% | 1.55 | 141.36 | 6.26 |
| 9 | RandomSafe | 3696 | 11.6% | 5.4% | 9.56 | 15.18 | 67.2% | 0.92 | 59.67 | 3.38 |
| 11 | MonteCarlo | 7392 | 23.5% | 6.2% | 14.10 | 17.76 | 62.6% | 16.72 | 1252.35 | 102.96 |
| 11 | Planner | 7392 | 57.2% | 6.2% | 16.33 | 17.76 | 20.7% | 1.66 | 171.09 | 5.80 |
| 11 | RandomSafe | 7392 | 13.1% | 6.2% | 12.27 | 17.76 | 68.9% | 1.02 | 81.89 | 3.47 |
| 13 | MonteCarlo | 3696 | 21.0% | 6.1% | 15.46 | 19.91 | 67.3% | 11.16 | 924.26 | 67.86 |
| 13 | Planner | 3696 | 61.8% | 6.1% | 18.60 | 19.91 | 19.6% | 1.55 | 179.75 | 5.40 |
| 13 | RandomSafe | 3696 | 11.1% | 6.1% | 13.95 | 19.91 | 71.6% | 0.99 | 91.04 | 3.51 |
| 15 | MonteCarlo | 1848 | 18.6% | 5.6% | 17.13 | 23.15 | 70.9% | 9.66 | 882.90 | 55.89 |
| 15 | Planner | 1848 | 60.9% | 5.6% | 21.56 | 23.15 | 21.4% | 1.65 | 218.80 | 5.23 |
| 15 | RandomSafe | 1848 | 14.9% | 5.6% | 16.74 | 23.15 | 71.0% | 1.07 | 116.54 | 3.59 |

## 6. Wpływ zapalnika (3/4/5) i promienia startowego (1/2)

| zapalnik | promień | bot | gry | wygrane | remisy | śmierć od własnej bomby | czas przeżycia [s] | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|
| 3 | 1 | MonteCarlo | 3080 | 20.5% | 4.7% | 70.5% | 9.16 | 15.90 |
| 3 | 1 | Planner | 3080 | 63.1% | 4.7% | 18.5% | 10.92 | 1.32 |
| 3 | 1 | RandomSafe | 3080 | 11.7% | 4.7% | 79.0% | 7.44 | 0.83 |
| 3 | 2 | MonteCarlo | 3080 | 11.3% | 5.1% | 80.8% | 7.24 | 16.23 |
| 3 | 2 | Planner | 3080 | 80.0% | 5.1% | 4.0% | 8.97 | 1.40 |
| 3 | 2 | RandomSafe | 3080 | 3.6% | 5.1% | 90.2% | 5.00 | 0.81 |
| 4 | 1 | MonteCarlo | 3080 | 28.4% | 5.6% | 54.8% | 14.82 | 18.29 |
| 4 | 1 | Planner | 3080 | 45.6% | 5.6% | 31.6% | 17.65 | 1.58 |
| 4 | 1 | RandomSafe | 3080 | 20.4% | 5.6% | 58.7% | 15.31 | 1.02 |
| 4 | 2 | MonteCarlo | 3080 | 21.2% | 5.5% | 64.7% | 12.02 | 18.87 |
| 4 | 2 | Planner | 3080 | 64.0% | 5.5% | 15.3% | 13.95 | 1.69 |
| 4 | 2 | RandomSafe | 3080 | 9.4% | 5.5% | 74.5% | 9.05 | 0.98 |
| 5 | 1 | MonteCarlo | 3080 | 30.9% | 6.0% | 48.9% | 22.33 | 19.41 |
| 5 | 1 | Planner | 3080 | 44.6% | 6.0% | 29.6% | 25.11 | 1.82 |
| 5 | 1 | RandomSafe | 3080 | 18.5% | 6.0% | 51.9% | 20.60 | 1.15 |
| 5 | 2 | MonteCarlo | 3080 | 26.1% | 7.2% | 54.2% | 18.11 | 20.44 |
| 5 | 2 | Planner | 3080 | 53.5% | 7.2% | 20.5% | 21.22 | 1.82 |
| 5 | 2 | RandomSafe | 3080 | 13.1% | 7.2% | 57.9% | 14.53 | 1.12 |

## 7. Wpływ szansy wypadnięcia ulepszeń (0% – 100%)

| szansa power-up | bot | gry | wygrane | remisy | nagrody/grę | BombUp/grę | FireUp/grę | SpeedUp/grę | Kick/grę | Throw/grę | kopnięcia/grę | rzuty/grę | czas przeżycia [s] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0.00 | MonteCarlo | 1680 | 26.5% | 4.3% | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 1.01 | 0.00 | 16.29 |
| 0.00 | Planner | 1680 | 57.9% | 4.3% | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 2.01 | 0.00 | 18.40 |
| 0.00 | RandomSafe | 1680 | 11.3% | 4.3% | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 1.49 | 0.00 | 12.56 |
| 0.10 | MonteCarlo | 1680 | 24.7% | 4.5% | 0.30 | 0.0750 | 0.0786 | 0.0774 | 0.0321 | 0.0399 | 0.96 | 0.0994 | 15.27 |
| 0.10 | Planner | 1680 | 58.5% | 4.5% | 0.25 | 0.0637 | 0.0571 | 0.0649 | 0.0274 | 0.0369 | 1.91 | 0.0637 | 17.24 |
| 0.10 | RandomSafe | 1680 | 12.3% | 4.5% | 0.20 | 0.0464 | 0.0554 | 0.0494 | 0.0244 | 0.0244 | 1.37 | 0.0869 | 12.15 |
| 0.20 | MonteCarlo | 1680 | 25.0% | 5.0% | 0.59 | 0.15 | 0.15 | 0.15 | 0.0708 | 0.0738 | 0.94 | 0.15 | 14.67 |
| 0.20 | Planner | 1680 | 58.0% | 5.0% | 0.43 | 0.12 | 0.11 | 0.10 | 0.0589 | 0.0482 | 1.71 | 0.0643 | 16.58 |
| 0.20 | RandomSafe | 1680 | 12.0% | 5.0% | 0.43 | 0.12 | 0.10 | 0.10 | 0.0583 | 0.0488 | 1.44 | 0.15 | 12.25 |
| 0.30 | MonteCarlo | 1680 | 22.3% | 5.5% | 0.84 | 0.21 | 0.21 | 0.19 | 0.11 | 0.11 | 0.89 | 0.29 | 14.35 |
| 0.30 | Planner | 1680 | 59.6% | 5.5% | 0.65 | 0.17 | 0.15 | 0.17 | 0.0810 | 0.0798 | 1.76 | 0.12 | 16.59 |
| 0.30 | RandomSafe | 1680 | 12.6% | 5.5% | 0.62 | 0.15 | 0.15 | 0.16 | 0.0732 | 0.0798 | 1.41 | 0.31 | 12.10 |
| 0.40 | MonteCarlo | 1680 | 24.7% | 5.7% | 1.10 | 0.27 | 0.30 | 0.26 | 0.13 | 0.14 | 0.83 | 0.27 | 13.70 |
| 0.40 | Planner | 1680 | 57.5% | 5.7% | 0.85 | 0.21 | 0.21 | 0.22 | 0.11 | 0.10 | 1.64 | 0.15 | 16.01 |
| 0.40 | RandomSafe | 1680 | 12.1% | 5.7% | 0.79 | 0.21 | 0.20 | 0.18 | 0.0982 | 0.0946 | 1.25 | 0.28 | 11.55 |
| 0.50 | MonteCarlo | 1680 | 22.1% | 5.5% | 1.28 | 0.33 | 0.33 | 0.30 | 0.17 | 0.15 | 0.87 | 0.32 | 13.34 |
| 0.50 | Planner | 1680 | 59.4% | 5.5% | 1.02 | 0.26 | 0.24 | 0.26 | 0.13 | 0.13 | 1.53 | 0.16 | 15.71 |
| 0.50 | RandomSafe | 1680 | 13.0% | 5.5% | 0.95 | 0.23 | 0.23 | 0.25 | 0.12 | 0.13 | 1.22 | 0.37 | 11.78 |
| 0.60 | MonteCarlo | 1680 | 22.0% | 6.6% | 1.52 | 0.38 | 0.38 | 0.38 | 0.19 | 0.19 | 0.84 | 0.39 | 13.49 |
| 0.60 | Planner | 1680 | 59.4% | 6.6% | 1.32 | 0.32 | 0.33 | 0.33 | 0.18 | 0.17 | 1.58 | 0.19 | 16.40 |
| 0.60 | RandomSafe | 1680 | 12.0% | 6.6% | 1.13 | 0.26 | 0.28 | 0.30 | 0.15 | 0.13 | 1.28 | 0.42 | 12.40 |
| 0.70 | MonteCarlo | 1680 | 22.5% | 6.0% | 1.72 | 0.44 | 0.43 | 0.42 | 0.23 | 0.20 | 0.90 | 0.36 | 13.45 |
| 0.70 | Planner | 1680 | 58.8% | 6.0% | 1.52 | 0.37 | 0.40 | 0.38 | 0.18 | 0.19 | 1.47 | 0.21 | 16.22 |
| 0.70 | RandomSafe | 1680 | 12.7% | 6.0% | 1.37 | 0.32 | 0.36 | 0.35 | 0.17 | 0.17 | 1.19 | 0.49 | 12.16 |
| 0.80 | MonteCarlo | 1680 | 22.2% | 6.8% | 1.95 | 0.51 | 0.49 | 0.47 | 0.24 | 0.24 | 0.81 | 0.39 | 13.05 |
| 0.80 | Planner | 1680 | 57.6% | 6.8% | 1.71 | 0.42 | 0.42 | 0.44 | 0.20 | 0.22 | 1.35 | 0.25 | 15.26 |
| 0.80 | RandomSafe | 1680 | 13.5% | 6.8% | 1.53 | 0.37 | 0.38 | 0.40 | 0.19 | 0.20 | 1.12 | 0.53 | 11.52 |
| 0.90 | MonteCarlo | 1680 | 20.4% | 6.1% | 2.09 | 0.52 | 0.52 | 0.54 | 0.26 | 0.25 | 0.83 | 0.44 | 12.74 |
| 0.90 | Planner | 1680 | 58.3% | 6.1% | 1.90 | 0.46 | 0.47 | 0.49 | 0.24 | 0.24 | 1.28 | 0.23 | 15.40 |
| 0.90 | RandomSafe | 1680 | 15.1% | 6.1% | 1.67 | 0.41 | 0.41 | 0.41 | 0.20 | 0.24 | 1.15 | 0.62 | 11.83 |
| 1.00 | MonteCarlo | 1680 | 21.3% | 6.5% | 2.41 | 0.64 | 0.56 | 0.59 | 0.31 | 0.31 | 0.75 | 0.47 | 13.04 |
| 1.00 | Planner | 1680 | 58.3% | 6.5% | 2.16 | 0.56 | 0.53 | 0.56 | 0.27 | 0.24 | 1.38 | 0.24 | 15.53 |
| 1.00 | RandomSafe | 1680 | 13.9% | 6.5% | 1.83 | 0.45 | 0.45 | 0.46 | 0.23 | 0.23 | 1.16 | 0.57 | 11.58 |

## 7b. Rozbicie zebranych ulepszeń na typy (mecze z powerup_rate > 0)

| bot | gry | nagrody/grę | BombUp/grę | FireUp/grę | SpeedUp/grę | Kick/grę | Throw/grę | kopnięcia/grę | rzuty/grę |
|---|---|---|---|---|---|---|---|---|---|
| RandomSafe | 16800 | 1.05 | 0.26 | 0.26 | 0.27 | 0.13 | 0.13 | 1.26 | 0.38 |
| Planner | 16800 | 1.18 | 0.30 | 0.29 | 0.30 | 0.15 | 0.15 | 1.56 | 0.17 |
| MonteCarlo | 16800 | 1.38 | 0.35 | 0.34 | 0.34 | 0.17 | 0.17 | 0.86 | 0.32 |

## 8. Wpływ zagęszczenia skrzyń (10% – 70%)

| gęstość skrzyń | bot | gry | wygrane | remisy | czas przeżycia [s] | czas meczu [s] | skrzynie/grę | nagrody/grę | decyzja śr. [ms] |
|---|---|---|---|---|---|---|---|---|---|
| 0.10 | MonteCarlo | 2640 | 25.6% | 4.6% | 13.07 | 16.62 | 0.93 | 0.28 | 17.81 |
| 0.10 | Planner | 2640 | 53.3% | 4.6% | 14.60 | 16.62 | 0.52 | 0.27 | 2.32 |
| 0.10 | RandomSafe | 2640 | 16.6% | 4.6% | 11.88 | 16.62 | 1.18 | 0.26 | 1.29 |
| 0.20 | MonteCarlo | 2640 | 25.5% | 5.6% | 13.47 | 16.56 | 2.09 | 0.68 | 17.71 |
| 0.20 | Planner | 2640 | 53.6% | 5.6% | 14.85 | 16.56 | 1.21 | 0.58 | 2.00 |
| 0.20 | RandomSafe | 2640 | 15.2% | 5.6% | 11.22 | 16.56 | 2.00 | 0.48 | 1.14 |
| 0.30 | MonteCarlo | 2640 | 24.8% | 5.9% | 13.03 | 16.85 | 3.22 | 1.04 | 17.99 |
| 0.30 | Planner | 2640 | 57.8% | 5.9% | 15.54 | 16.85 | 2.03 | 0.85 | 1.71 |
| 0.30 | RandomSafe | 2640 | 11.6% | 5.9% | 11.68 | 16.85 | 2.87 | 0.73 | 1.01 |
| 0.40 | MonteCarlo | 2640 | 23.9% | 6.4% | 14.07 | 17.74 | 4.36 | 1.32 | 18.08 |
| 0.40 | Planner | 2640 | 58.3% | 6.4% | 16.45 | 17.74 | 2.78 | 1.11 | 1.51 |
| 0.40 | RandomSafe | 2640 | 11.4% | 6.4% | 11.89 | 17.74 | 3.57 | 0.96 | 0.94 |
| 0.50 | MonteCarlo | 2640 | 22.7% | 5.5% | 14.15 | 17.83 | 5.38 | 1.62 | 18.36 |
| 0.50 | Planner | 2640 | 60.1% | 5.5% | 16.68 | 17.83 | 3.45 | 1.29 | 1.33 |
| 0.50 | RandomSafe | 2640 | 11.8% | 5.5% | 12.07 | 17.83 | 4.34 | 1.19 | 0.88 |
| 0.60 | MonteCarlo | 2640 | 21.2% | 6.1% | 14.87 | 19.11 | 6.19 | 1.86 | 18.54 |
| 0.60 | Planner | 2640 | 61.9% | 6.1% | 18.11 | 19.11 | 4.24 | 1.61 | 1.23 |
| 0.60 | RandomSafe | 2640 | 10.8% | 6.1% | 12.70 | 19.11 | 5.17 | 1.46 | 0.83 |
| 0.70 | MonteCarlo | 2640 | 17.9% | 5.8% | 14.95 | 18.80 | 6.67 | 2.00 | 18.85 |
| 0.70 | Planner | 2640 | 64.3% | 5.8% | 17.90 | 18.80 | 4.87 | 1.81 | 1.14 |
| 0.70 | RandomSafe | 2640 | 12.0% | 5.8% | 12.49 | 18.80 | 5.74 | 1.62 | 0.80 |

## 9. Porównanie: ulepszenia wyłączone (rate=0%) vs włączone (rate>0%) — w tym kick/throw (= fizyka interaktywna)

| bot | WR (bez ulepszeń) | WR (z ulepszeniami) | zmiana WR [p.p.] | self-kill (bez) | self-kill (z) | kopnięcia (bez) | kopnięcia (z) | rzuty (bez) | rzuty (z) | decyzja [ms] (bez) | decyzja [ms] (z) | CPU/grę [ms] (bez) | CPU/grę [ms] (z) | ops/ruch (bez) | ops/ruch (z) | energia/grę [mWh] (bez) | energia/grę [mWh] (z) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| RandomSafe | 11.3% | 12.9% | 1.61 | 71.7% | 68.4% | 1.49 | 1.26 | 0.00 | 0.38 | 0.93 | 0.99 | 77.70 | 78.66 | 3.43 | 3.46 | 0.32 | 0.33 |
| Planner | 57.9% | 58.5% | 0.67 | 21.2% | 19.8% | 2.01 | 1.56 | 0.00 | 0.17 | 1.50 | 1.62 | 173.36 | 165.02 | 5.83 | 5.93 | 0.72 | 0.69 |
| MonteCarlo | 26.5% | 22.7% | -3.82 | 58.8% | 62.7% | 1.01 | 0.86 | 0.00 | 0.32 | 17.26 | 18.28 | 1331.27 | 1263.80 | 119.25 | 119.11 | 5.55 | 5.27 |

## 10. Zużycie zasobów obliczeniowych, pamięci i energii (założenie 15 W procesora)

| bot | gry | decyzja śr. [ms] | max decyzja [ms] | CPU/ruch [ms] | CPU/grę [ms] | ops/ruch | ops/grę | RAM śr. [KiB] | RAM max [KiB] | energia/grę [mWh] |
|---|---|---|---|---|---|---|---|---|---|---|
| RandomSafe | 18480 | 0.98 | 104.43 | 0.96 | 78.58 | 3.46 | 266.34 | 35389.71 | 35664.00 | 0.33 |
| Planner | 18480 | 1.61 | 122.01 | 1.57 | 165.78 | 5.92 | 602.68 | 35389.72 | 35664.00 | 0.69 |
| MonteCarlo | 18480 | 18.19 | 261.02 | 17.84 | 1269.93 | 119.12 | 8793.97 | 35389.70 | 35664.00 | 5.29 |

## 11. Efektywność botów (skuteczność vs koszt CPU / energii) — analog `bot_efficiency_cost`

| bot | gry | wygrane | decyzja śr. [ms] | CPU/grę [ms] | ops/ruch | energia/grę [mWh] | wygrane / Wh | WR / s CPU | CPU [ms] / WR |
|---|---|---|---|---|---|---|---|---|---|
| RandomSafe | 18480 | 12.8% | 0.98 | 78.58 | 3.46 | 0.33 | 390.23 | 1.63 | 615.03 |
| Planner | 18480 | 58.5% | 1.61 | 165.78 | 5.92 | 0.69 | 846.46 | 3.53 | 283.53 |
| MonteCarlo | 18480 | 23.1% | 18.19 | 1269.93 | 119.12 | 5.29 | 43.61 | 0.18 | 5503.84 |

## 11b. Ekonomia względem MonteCarlo (tańszy bot jako przeciwnik w rozrywce)

| bot | bot odniesienia | wygrane | CPU odniesienia/grę [ms] | CPU bota/grę [ms] | oszczędność CPU/grę [ms] | oszczędność energii/grę [mWh] | próg opłacalności vs MC [gier] |
|---|---|---|---|---|---|---|---|
| RandomSafe | MonteCarlo | 12.8% | 1269.93 | 78.58 | 1191.36 | 4.96 | 16 |
| Planner | MonteCarlo | 58.5% | 1269.93 | 165.78 | 1104.16 | 4.60 | 8 |

_Założenie mocy CPU: **15 W**. `breakeven_vs_mc_games` = ile gier tańszego bota zużywa łącznie tyle energii, co **jedna** gra MonteCarlo._

## Indeks wykresów

- `E_rt_diag_p3_t120s_bot_efficiency_cost.png`
- `E_rt_diag_p3_t120s_by_board_size.png`
- `E_rt_diag_p3_t120s_by_bomb_params.png`
- `E_rt_diag_p3_t120s_by_box_density.png`
- `E_rt_diag_p3_t120s_by_floor.png`
- `E_rt_diag_p3_t120s_by_powerup_rate.png`
- `E_rt_diag_p3_t120s_cpu_ms_overall.png`
- `E_rt_diag_p3_t120s_decision_by_board_size.png`
- `E_rt_diag_p3_t120s_decision_ms_overall.png`
- `E_rt_diag_p3_t120s_energy_mwh_overall.png`
- `E_rt_diag_p3_t120s_ops_by_board_size.png`
- `E_rt_diag_p3_t120s_overall_winrate.png`
- `E_rt_diag_p3_t120s_pickups_by_powerup_rate.png`
- `E_rt_diag_p3_t120s_powerup_types.png`
- `E_rt_diag_p3_t120s_powerups_on_off_cost.png`
- `E_rt_diag_p3_t120s_powerups_on_off_physics_actions.png`
- `E_rt_diag_p3_t120s_powerups_on_off_winrate.png`
- `E_rt_diag_p3_t120s_selfkill_by_bomb.png`
- `E_rt_diag_p3_t120s_survival_by_board_size.png`
- `E_rt_diag_p3_t120s_survival_by_box_density.png`
- `E_rt_diag_p3_t120s_survival_by_floor.png`

