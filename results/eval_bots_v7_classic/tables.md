# Wyniki eksperymentów i analiza zasobów

## E1 (bez fizyki (bez przeszkód)): wyniki par (z perspektywy pierwszego bota w nazwie pary)

| para | gry | W | R | P | wygrane | remisy | porażki |
|---|---|---|---|---|---|---|---|
| MonteCarlo vs Q-Learning (AI) | 60 | 9 | 47 | 4 | 15.0% | 78.3% | 6.7% |
| Planner vs MonteCarlo | 60 | 3 | 57 | 0 | 5.0% | 95.0% | 0.0% |
| Planner vs Q-Learning (AI) | 80 | 2 | 77 | 1 | 2.5% | 96.2% | 1.2% |
| Random vs MonteCarlo | 100 | 0 | 0 | 100 | 0.0% | 0.0% | 100.0% |
| Random vs Planner | 100 | 0 | 0 | 100 | 0.0% | 0.0% | 100.0% |
| Random vs Q-Learning (AI) | 100 | 0 | 0 | 100 | 0.0% | 0.0% | 100.0% |
| Random vs RandomSafe | 100 | 0 | 0 | 100 | 0.0% | 0.0% | 100.0% |
| RandomSafe vs MonteCarlo | 100 | 1 | 77 | 22 | 1.0% | 77.0% | 22.0% |
| RandomSafe vs Planner | 100 | 0 | 95 | 5 | 0.0% | 95.0% | 5.0% |
| RandomSafe vs Q-Learning (AI) | 100 | 0 | 90 | 10 | 0.0% | 90.0% | 10.0% |

## E1 (bez fizyki (bez przeszkód)): skuteczność i bezpieczeństwo botów (wszystkie gry)

| bot | gry | W | R | P | wygrane | CI od | CI do | samobójcze/100 t. | śmierć od własnej bomby | udane ucieczki | ticki do bezp. pola | bomby/grę | kopnięcia/grę | śmierci z fizyką |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MonteCarlo | 320 | 131 | 181 | 8 | 40.9% | 35.7% | 46.4% | 0.00 | 0.6% | 99.9% | 1.84 | 6.91 | 0.00 | 0.0% |
| Q-Learning (AI) | 340 | 115 | 214 | 11 | 33.8% | 29.0% | 39.0% | 0.00 | 3.5% | 99.8% | 2.43 | 17.00 | 0.00 | 0.0% |
| Planner | 340 | 110 | 229 | 1 | 32.4% | 27.6% | 37.5% | 0.00 | 0.0% | 100.0% | 2.08 | 17.70 | 0.00 | 0.0% |
| Random | 400 | 0 | 0 | 400 | 0.0% | 0.0% | 1.0% | 7.41 | 99.0% | 58.7% | 2.83 | 1.52 | 0.00 | 0.0% |
| RandomSafe | 400 | 101 | 262 | 37 | 25.2% | 21.2% | 29.7% | 0.00 | 7.8% | 99.3% | 2.90 | 8.78 | 0.00 | 0.0% |

## E1 (bez fizyki (bez przeszkód)): zużycie zasobów obliczeniowych i pamięci

| bot | rodzina | śr. ticków | decyzja śr. [ms] | max decyzja [ms] | czas decyzji/grę [ms] | CPU/ruch [ms] | CPU/grę [ms] | ops/ruch | ops/grę | RAM śr. [KiB] | RAM max [KiB] | energia/grę [mWh] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MonteCarlo | search | 126.30 | 15.24 | 175.60 | 2126.10 | 14.96 | 2076.07 | 590.73 | 84704.62 | 22439.14 | 22908.00 | 8.65 |
| Q-Learning (AI) | rl | 134.98 | 0.17 | 26.32 | 23.14 | 0.16 | 22.73 | 4.51 | 635.25 | 22870.17 | 22968.00 | 0.0947 |
| Planner | search | 142.07 | 0.27 | 20.44 | 43.23 | 0.26 | 42.69 | 7.75 | 1189.62 | 22511.37 | 22968.00 | 0.18 |
| Random | random | 13.43 | 0.0105 | 7.63 | 0.15 | 0.0077 | 0.10 | 1.00 | 13.43 | 22892.02 | 22968.00 | 0.0004 |
| RandomSafe | random | 140.63 | 0.18 | 24.78 | 27.41 | 0.17 | 26.89 | 3.74 | 555.60 | 22885.38 | 22968.00 | 0.11 |

## E2 (z fizyką (kopanie + odrzut, bez przeszkód)): wyniki par (z perspektywy pierwszego bota w nazwie pary)

| para | gry | W | R | P | wygrane | remisy | porażki |
|---|---|---|---|---|---|---|---|
| MonteCarlo vs Q-Learning (AI) | 50 | 12 | 34 | 4 | 24.0% | 68.0% | 8.0% |
| Planner vs MonteCarlo | 50 | 8 | 30 | 12 | 16.0% | 60.0% | 24.0% |
| Planner vs Q-Learning (AI) | 70 | 19 | 28 | 23 | 27.1% | 40.0% | 32.9% |
| Random vs MonteCarlo | 100 | 0 | 0 | 100 | 0.0% | 0.0% | 100.0% |
| Random vs Planner | 100 | 0 | 0 | 100 | 0.0% | 0.0% | 100.0% |
| Random vs Q-Learning (AI) | 100 | 0 | 0 | 100 | 0.0% | 0.0% | 100.0% |
| Random vs RandomSafe | 100 | 0 | 0 | 100 | 0.0% | 0.0% | 100.0% |
| RandomSafe vs MonteCarlo | 100 | 2 | 75 | 23 | 2.0% | 75.0% | 23.0% |
| RandomSafe vs Planner | 100 | 8 | 54 | 38 | 8.0% | 54.0% | 38.0% |
| RandomSafe vs Q-Learning (AI) | 100 | 4 | 85 | 11 | 4.0% | 85.0% | 11.0% |

## E2 (z fizyką (kopanie + odrzut, bez przeszkód)): skuteczność i bezpieczeństwo botów (wszystkie gry)

| bot | gry | W | R | P | wygrane | CI od | CI do | samobójcze/100 t. | śmierć od własnej bomby | udane ucieczki | ticki do bezp. pola | bomby/grę | kopnięcia/grę | śmierci z fizyką |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MonteCarlo | 300 | 147 | 139 | 14 | 49.0% | 43.4% | 54.6% | 0.0380 | 2.0% | 99.5% | 2.09 | 6.14 | 0.99 | 72.2% |
| Q-Learning (AI) | 320 | 138 | 147 | 35 | 43.1% | 37.8% | 48.6% | 0.73 | 7.2% | 99.4% | 2.41 | 16.56 | 3.80 | 58.5% |
| Planner | 320 | 165 | 112 | 43 | 51.6% | 46.1% | 57.0% | 0.0827 | 14.1% | 99.4% | 2.09 | 14.57 | 5.10 | 80.0% |
| Random | 400 | 0 | 0 | 400 | 0.0% | 0.0% | 1.0% | 9.58 | 99.5% | 43.1% | 3.37 | 1.29 | 1.20 | 65.0% |
| RandomSafe | 400 | 114 | 214 | 72 | 28.5% | 24.3% | 33.1% | 0.0404 | 6.5% | 99.2% | 2.05 | 7.97 | 1.25 | 70.3% |

## E2 (z fizyką (kopanie + odrzut, bez przeszkód)): zużycie zasobów obliczeniowych i pamięci

| bot | rodzina | śr. ticków | decyzja śr. [ms] | max decyzja [ms] | czas decyzji/grę [ms] | CPU/ruch [ms] | CPU/grę [ms] | ops/ruch | ops/grę | RAM śr. [KiB] | RAM max [KiB] | energia/grę [mWh] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MonteCarlo | search | 113.94 | 20.59 | 118.36 | 2694.38 | 20.32 | 2664.72 | 547.98 | 74083.14 | 29620.51 | 31588.00 | 11.10 |
| Q-Learning (AI) | rl | 115.71 | 0.39 | 10.10 | 47.25 | 0.38 | 47.05 | 4.44 | 531.53 | 31452.37 | 31588.00 | 0.20 |
| Planner | search | 102.02 | 0.47 | 24.80 | 58.13 | 0.46 | 57.25 | 9.52 | 1067.91 | 29813.71 | 31588.00 | 0.24 |
| Random | random | 10.78 | 0.0143 | 6.20 | 0.15 | 0.0087 | 0.0921 | 1.00 | 10.78 | 31503.32 | 31588.00 | 0.0004 |
| RandomSafe | random | 130.07 | 0.69 | 12.75 | 104.37 | 0.69 | 103.91 | 3.74 | 511.38 | 31508.55 | 31588.00 | 0.43 |

## E2_obs (z fizyką (kopanie + odrzut) + ruchome przeszkody): wyniki par (z perspektywy pierwszego bota w nazwie pary)

| para | gry | W | R | P | wygrane | remisy | porażki |
|---|---|---|---|---|---|---|---|
| MonteCarlo vs Q-Learning (AI) | 50 | 29 | 20 | 1 | 58.0% | 40.0% | 2.0% |
| Planner vs MonteCarlo | 50 | 5 | 22 | 23 | 10.0% | 44.0% | 46.0% |
| Planner vs Q-Learning (AI) | 70 | 27 | 20 | 23 | 38.6% | 28.6% | 32.9% |
| Random vs MonteCarlo | 100 | 0 | 0 | 100 | 0.0% | 0.0% | 100.0% |
| Random vs Planner | 100 | 1 | 1 | 98 | 1.0% | 1.0% | 98.0% |
| Random vs Q-Learning (AI) | 100 | 0 | 1 | 99 | 0.0% | 1.0% | 99.0% |
| Random vs RandomSafe | 100 | 0 | 2 | 98 | 0.0% | 2.0% | 98.0% |
| RandomSafe vs MonteCarlo | 100 | 0 | 51 | 49 | 0.0% | 51.0% | 49.0% |
| RandomSafe vs Planner | 100 | 17 | 62 | 21 | 17.0% | 62.0% | 21.0% |
| RandomSafe vs Q-Learning (AI) | 100 | 38 | 52 | 10 | 38.0% | 52.0% | 10.0% |

## E2_obs (z fizyką (kopanie + odrzut) + ruchome przeszkody): skuteczność i bezpieczeństwo botów (wszystkie gry)

| bot | gry | W | R | P | wygrane | CI od | CI do | samobójcze/100 t. | śmierć od własnej bomby | udane ucieczki | ticki do bezp. pola | bomby/grę | kopnięcia/grę | śmierci z fizyką |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MonteCarlo | 300 | 201 | 93 | 6 | 67.0% | 61.5% | 72.1% | 0.11 | 1.0% | 99.7% | 1.86 | 3.37 | 0.93 | 66.7% |
| Q-Learning (AI) | 320 | 133 | 93 | 94 | 41.6% | 36.3% | 47.0% | 0.35 | 25.9% | 99.3% | 2.33 | 12.15 | 2.91 | 37.4% |
| Planner | 320 | 151 | 105 | 64 | 47.2% | 41.8% | 52.7% | 0.14 | 18.8% | 98.9% | 2.05 | 12.76 | 3.68 | 72.1% |
| Random | 400 | 1 | 4 | 395 | 0.2% | 0.0% | 1.4% | 8.12 | 98.2% | 47.3% | 3.27 | 1.48 | 1.12 | 60.7% |
| RandomSafe | 400 | 153 | 167 | 80 | 38.2% | 33.6% | 43.1% | 0.0395 | 13.5% | 98.6% | 2.03 | 6.01 | 0.88 | 57.6% |

## E2_obs (z fizyką (kopanie + odrzut) + ruchome przeszkody): zużycie zasobów obliczeniowych i pamięci

| bot | rodzina | śr. ticków | decyzja śr. [ms] | max decyzja [ms] | czas decyzji/grę [ms] | CPU/ruch [ms] | CPU/grę [ms] | ops/ruch | ops/grę | RAM śr. [KiB] | RAM max [KiB] | energia/grę [mWh] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MonteCarlo | search | 93.65 | 33.47 | 220.48 | 3225.42 | 32.62 | 3112.13 | 624.18 | 60528.40 | 29604.20 | 31556.00 | 12.97 |
| Q-Learning (AI) | rl | 91.80 | 0.60 | 22.49 | 55.44 | 0.56 | 52.94 | 4.50 | 420.95 | 31437.39 | 31576.00 | 0.22 |
| Planner | search | 97.31 | 0.78 | 17.41 | 89.23 | 0.74 | 85.16 | 7.65 | 824.08 | 29800.17 | 31568.00 | 0.35 |
| Random | random | 12.56 | 0.0208 | 3.82 | 0.25 | 0.0116 | 0.14 | 1.00 | 12.56 | 31484.64 | 31572.00 | 0.0006 |
| RandomSafe | random | 113.79 | 1.19 | 24.97 | 150.10 | 1.12 | 142.20 | 3.75 | 438.73 | 31495.76 | 31576.00 | 0.59 |

## Porównanie: (z fizyką, bez przeszkód) vs (z fizyką + ruchome przeszkody) [E2 vs E2_obs]

| bot | WR (bez przeszkód) | WR (+ przeszkody) | zmiana WR [p.p.] | ucieczki (bez przeszk.) | ucieczki (+ przeszk.) | samob./100t (bez) | samob./100t (+ przeszk.) | decyzja [ms] (bez) | decyzja [ms] (+ przeszk.) | CPU/grę [ms] (bez) | CPU/grę [ms] (+ przeszk.) | ops/ruch (bez) | ops/ruch (+ przeszk.) | RAM [KiB] (bez) | RAM [KiB] (+ przeszk.) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Random | 0.0% | 0.2% | +0.2 p.p. | 43.1% | 47.3% | 9.58 | 8.12 | 0.0143 | 0.0208 | 0.0921 | 0.14 | 1.00 | 1.00 | 31503.32 | 31484.64 |
| RandomSafe | 28.5% | 38.2% | +9.8 p.p. | 99.2% | 98.6% | 0.0404 | 0.0395 | 0.69 | 1.19 | 103.91 | 142.20 | 3.74 | 3.75 | 31508.55 | 31495.76 |
| Planner | 51.6% | 47.2% | -4.4 p.p. | 99.4% | 98.9% | 0.0827 | 0.14 | 0.47 | 0.78 | 57.25 | 85.16 | 9.52 | 7.65 | 29813.71 | 29800.17 |
| MonteCarlo | 49.0% | 67.0% | +18.0 p.p. | 99.5% | 99.7% | 0.0380 | 0.11 | 20.59 | 33.47 | 2664.72 | 3112.13 | 547.98 | 624.18 | 29620.51 | 29604.20 |
| Q-Learning (AI) | 43.1% | 41.6% | -1.6 p.p. | 99.4% | 99.3% | 0.73 | 0.35 | 0.39 | 0.60 | 47.05 | 52.94 | 4.44 | 4.50 | 31452.37 | 31437.39 |

## Turniej łączny (wszystkie warianty łącznie) — wyniki par

| para | gry | W | R | P | wygrane | remisy | porażki |
|---|---|---|---|---|---|---|---|
| MonteCarlo vs Q-Learning (AI) | 160 | 50 | 101 | 9 | 31.2% | 63.1% | 5.6% |
| Planner vs MonteCarlo | 160 | 16 | 109 | 35 | 10.0% | 68.1% | 21.9% |
| Planner vs Q-Learning (AI) | 220 | 48 | 125 | 47 | 21.8% | 56.8% | 21.4% |
| Random vs MonteCarlo | 300 | 0 | 0 | 300 | 0.0% | 0.0% | 100.0% |
| Random vs Planner | 300 | 1 | 1 | 298 | 0.3% | 0.3% | 99.3% |
| Random vs Q-Learning (AI) | 300 | 0 | 1 | 299 | 0.0% | 0.3% | 99.7% |
| Random vs RandomSafe | 300 | 0 | 2 | 298 | 0.0% | 0.7% | 99.3% |
| RandomSafe vs MonteCarlo | 300 | 3 | 203 | 94 | 1.0% | 67.7% | 31.3% |
| RandomSafe vs Planner | 300 | 25 | 211 | 64 | 8.3% | 70.3% | 21.3% |
| RandomSafe vs Q-Learning (AI) | 300 | 42 | 227 | 31 | 14.0% | 75.7% | 10.3% |

## Turniej łączny (wszystkie warianty łącznie) — ranking i zasoby botów

| bot | rodzina | gry | W | R | P | wygrane | decyzja śr. [ms] | CPU/grę [ms] | ops/ruch | RAM śr. [KiB] | energia/grę [mWh] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| MonteCarlo | search | 920 | 479 | 413 | 28 | 52.1% | 22.93 | 2605.87 | 587.70 | 27117.33 | 10.86 |
| Q-Learning (AI) | rl | 980 | 386 | 454 | 140 | 39.4% | 0.38 | 40.54 | 4.48 | 28469.98 | 0.17 |
| Planner | search | 980 | 426 | 446 | 108 | 43.5% | 0.50 | 61.31 | 8.30 | 27275.83 | 0.26 |
| Random | random | 1200 | 1 | 4 | 1195 | 0.1% | 0.0152 | 0.11 | 1.00 | 28626.66 | 0.0005 |
| RandomSafe | random | 1200 | 368 | 643 | 189 | 30.7% | 0.69 | 91.00 | 3.75 | 28629.90 | 0.38 |

## Analiza środowiskowa i próg opłacalności (Break-Even) przy grze z człowiekiem

| wariant | bot odniesienia | CPU odniesienia/grę [ms] | CPU Q-Learning/grę [ms] | oszczędność CPU/grę [ms] | oszczędność energii/grę [mWh] | koszt treningu modelu [Wh] | próg zwrotu (1 model) [gier] | całkowity koszt R&D [Wh] | próg zwrotu (całe R&D) [gier] |
|---|---|---|---|---|---|---|---|---|---|
| bez fizyki | MonteCarlo | 2076.10 | 22.70 | 2053.30 | 8.56 | 21.69 | 2536 | 292.81 | 34225 |
| bez fizyki | Planner | 42.70 | 22.70 | 20.00 | 0.0831 | 21.69 | 260882 | 292.81 | 3521915 |
| z fizyką | MonteCarlo | 2664.70 | 47.00 | 2617.70 | 10.91 | 40.30 | 3695 | 292.81 | 26846 |
| z fizyką | Planner | 57.20 | 47.00 | 10.20 | 0.0425 | 40.30 | 948424 | 292.81 | 6891819 |
| z fizyką + przeszkody | MonteCarlo | 3112.10 | 52.90 | 3059.20 | 12.75 | 40.30 | 3162 | 292.81 | 22972 |
| z fizyką + przeszkody | Planner | 85.20 | 52.90 | 32.20 | 0.13 | 40.30 | 300180 | 292.81 | 2181285 |

## E5: ucieczka z 500 losowych sytuacji zagrożenia

| wariant | bot | sytuacje | przeżyte | do uniknięcia | przeżyte (do uniknięcia) | bez wyjścia | przeżyte bez wyjścia | ticki do bezp. pola |
|---|---|---|---|---|---|---|---|---|
| bez fizyki | MonteCarlo | 500 | 63.8% | 319 | 100.0% | 181 | 0 | 2.12 |
| bez fizyki | Planner | 500 | 63.8% | 319 | 100.0% | 181 | 0 | 1.74 |
| bez fizyki | Q-Learning (AI) | 500 | 63.8% | 319 | 100.0% | 181 | 0 | 1.77 |
| bez fizyki | Random | 500 | 29.0% | 319 | 45.5% | 181 | 0 | 2.37 |
| bez fizyki | RandomSafe | 500 | 63.8% | 319 | 100.0% | 181 | 0 | 2.32 |
| bez fizyki + przeszkody | MonteCarlo | 500 | 80.0% | 401 | 99.8% | 99 | 0 | 2.12 |
| bez fizyki + przeszkody | Planner | 500 | 78.8% | 401 | 98.3% | 99 | 0 | 1.88 |
| bez fizyki + przeszkody | Q-Learning (AI) | 500 | 79.6% | 401 | 99.3% | 99 | 0 | 1.91 |
| bez fizyki + przeszkody | Random | 500 | 30.6% | 401 | 38.2% | 99 | 0 | 2.27 |
| bez fizyki + przeszkody | RandomSafe | 500 | 80.0% | 401 | 99.8% | 99 | 0 | 1.89 |
| z fizyką | MonteCarlo | 500 | 72.0% | 400 | 83.5% | 100 | 26 | 2.93 |
| z fizyką | Planner | 500 | 68.8% | 400 | 79.8% | 100 | 25 | 2.84 |
| z fizyką | Q-Learning (AI) | 500 | 61.4% | 400 | 72.8% | 100 | 16 | 2.80 |
| z fizyką | Random | 500 | 12.0% | 400 | 14.0% | 100 | 4 | 2.85 |
| z fizyką | RandomSafe | 500 | 74.0% | 400 | 85.0% | 100 | 30 | 2.80 |
| z fizyką + przeszkody | MonteCarlo | 500 | 85.0% | 433 | 91.2% | 67 | 30 | 2.53 |
| z fizyką + przeszkody | Planner | 500 | 80.6% | 433 | 86.6% | 67 | 28 | 2.44 |
| z fizyką + przeszkody | Q-Learning (AI) | 500 | 73.8% | 433 | 81.5% | 67 | 16 | 2.41 |
| z fizyką + przeszkody | Random | 500 | 17.0% | 433 | 18.7% | 67 | 4 | 2.66 |
| z fizyką + przeszkody | RandomSafe | 500 | 84.2% | 433 | 89.8% | 67 | 32 | 2.38 |

## Q-Learning (AI) — bezpośrednie pojedynki i koszty (wszystkie warianty)

| wariant | para | gry | W | R | P | wygrane | remisy | porażki | decyzja śr. [ms] | CPU/grę [ms] | ops/ruch | RAM śr. [KiB] | kopnięcia/grę |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| bez fizyki | Q-Learning (AI) vs Random | 100 | 100 | 0 | 0 | 100.0% | 0.0% | 0.0% | 0.15 | 1.96 | 4.07 | 22903.40 | 0.00 |
| bez fizyki | Q-Learning (AI) vs RandomSafe | 100 | 10 | 90 | 0 | 10.0% | 90.0% | 0.0% | 0.16 | 28.69 | 4.76 | 22886.43 | 0.00 |
| bez fizyki | Q-Learning (AI) vs Planner | 80 | 1 | 77 | 2 | 1.2% | 96.2% | 2.5% | 0.17 | 33.04 | 4.66 | 22877.45 | 0.00 |
| bez fizyki | Q-Learning (AI) vs MonteCarlo | 60 | 4 | 47 | 9 | 6.7% | 78.3% | 15.0% | 0.19 | 33.67 | 4.64 | 22777.98 | 0.00 |
| z fizyką | Q-Learning (AI) vs Random | 100 | 100 | 0 | 0 | 100.0% | 0.0% | 0.0% | 0.34 | 3.51 | 4.16 | 31514.40 | 0.22 |
| z fizyką | Q-Learning (AI) vs RandomSafe | 100 | 11 | 85 | 4 | 11.0% | 85.0% | 4.0% | 0.37 | 69.02 | 4.62 | 31522.60 | 5.38 |
| z fizyką | Q-Learning (AI) vs Planner | 70 | 23 | 28 | 19 | 32.9% | 40.0% | 27.1% | 0.45 | 61.42 | 4.52 | 31514.40 | 5.50 |
| z fizyką | Q-Learning (AI) vs MonteCarlo | 50 | 4 | 34 | 12 | 8.0% | 68.0% | 24.0% | 0.42 | 70.06 | 4.52 | 31101.02 | 5.42 |
| z fizyką + przeszkody | Q-Learning (AI) vs Random | 100 | 99 | 1 | 0 | 99.0% | 1.0% | 0.0% | 0.58 | 6.55 | 4.45 | 31483.76 | 0.42 |
| z fizyką + przeszkody | Q-Learning (AI) vs RandomSafe | 100 | 10 | 52 | 38 | 10.0% | 52.0% | 38.0% | 0.57 | 78.33 | 4.61 | 31498.74 | 4.16 |
| z fizyką + przeszkody | Q-Learning (AI) vs Planner | 70 | 23 | 20 | 27 | 32.9% | 28.6% | 38.6% | 0.69 | 69.53 | 4.45 | 31495.72 | 3.69 |
| z fizyką + przeszkody | Q-Learning (AI) vs MonteCarlo | 50 | 1 | 20 | 29 | 2.0% | 40.0% | 58.0% | 0.57 | 71.72 | 4.44 | 31140.29 | 4.32 |

## Koszty przeciwników w pojedynkach z Q-Learning (AI)

| wariant | bot | rodzina | gry | wygrane | decyzja śr. [ms] | CPU/grę [ms] | ops/ruch | RAM śr. [KiB] |
|---|---|---|---|---|---|---|---|---|
| bez fizyki | MonteCarlo | search | 60 | 15.0% | 17.79 | 3013.79 | 688.19 | 22780.35 |
| bez fizyki | Planner | search | 80 | 2.5% | 0.28 | 53.66 | 7.47 | 22877.45 |
| bez fizyki | Random | random | 100 | 0.0% | 0.0136 | 0.10 | 1.00 | 22903.40 |
| bez fizyki | RandomSafe | random | 100 | 0.0% | 0.19 | 33.15 | 3.95 | 22886.43 |
| z fizyką | MonteCarlo | search | 50 | 24.0% | 24.02 | 3956.97 | 641.01 | 31111.64 |
| z fizyką | Planner | search | 70 | 27.1% | 0.52 | 72.53 | 9.79 | 31514.40 |
| z fizyką | Random | random | 100 | 0.0% | 0.0170 | 0.0982 | 1.00 | 31514.40 |
| z fizyką | RandomSafe | random | 100 | 4.0% | 0.88 | 164.46 | 3.97 | 31522.60 |
| z fizyką + przeszkody | MonteCarlo | search | 50 | 58.0% | 33.73 | 4097.73 | 631.79 | 31161.40 |
| z fizyką + przeszkody | Planner | search | 70 | 38.6% | 0.82 | 84.90 | 7.70 | 31495.72 |
| z fizyką + przeszkody | Random | random | 100 | 0.0% | 0.0385 | 0.15 | 1.00 | 31483.76 |
| z fizyką + przeszkody | RandomSafe | random | 100 | 38.0% | 1.41 | 197.33 | 3.85 | 31498.74 |

