# Wyniki eksperymentów i analiza zasobów

## E2 (z fizyką (kopanie + odrzut, bez przeszkód)): wyniki par (z perspektywy pierwszego bota w nazwie pary)

| para | gry | W | R | P | wygrane | remisy | porażki |
|---|---|---|---|---|---|---|---|
| MonteCarlo vs Q-Learning (AI) | 24 | 5 | 19 | 0 | 20.8% | 79.2% | 0.0% |
| Planner vs MonteCarlo | 24 | 1 | 11 | 12 | 4.2% | 45.8% | 50.0% |
| Planner vs Q-Learning (AI) | 36 | 1 | 25 | 10 | 2.8% | 69.4% | 27.8% |
| Random vs MonteCarlo | 50 | 0 | 0 | 50 | 0.0% | 0.0% | 100.0% |
| Random vs Planner | 50 | 0 | 0 | 50 | 0.0% | 0.0% | 100.0% |
| Random vs Q-Learning (AI) | 50 | 0 | 0 | 50 | 0.0% | 0.0% | 100.0% |
| Random vs RandomSafe | 50 | 0 | 0 | 50 | 0.0% | 0.0% | 100.0% |
| RandomSafe vs MonteCarlo | 50 | 3 | 34 | 13 | 6.0% | 68.0% | 26.0% |
| RandomSafe vs Planner | 50 | 4 | 43 | 3 | 8.0% | 86.0% | 6.0% |
| RandomSafe vs Q-Learning (AI) | 50 | 3 | 41 | 6 | 6.0% | 82.0% | 12.0% |

## E2 (z fizyką (kopanie + odrzut, bez przeszkód)): skuteczność i bezpieczeństwo botów (wszystkie gry)

| bot | gry | W | R | P | wygrane | CI od | CI do | samobójcze/100 t. | śmierć od własnej bomby | udane ucieczki | ticki do bezp. pola | bomby/grę | kopnięcia/grę | śmierci z fizyką |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MonteCarlo | 148 | 80 | 64 | 4 | 54.1% | 46.0% | 61.9% | 0.0064 | 8.1% | 99.8% | 2.28 | 7.09 | 1.93 | 91.7% |
| Q-Learning (AI) | 160 | 66 | 85 | 9 | 41.2% | 33.9% | 49.0% | 0.67 | 4.4% | 99.8% | 2.40 | 17.92 | 3.99 | 77.8% |
| Planner | 160 | 55 | 79 | 26 | 34.4% | 27.5% | 42.0% | 0.0878 | 12.5% | 99.5% | 1.99 | 17.74 | 0.18 | 84.6% |
| Random | 200 | 0 | 0 | 200 | 0.0% | 0.0% | 1.9% | 10.01 | 99.5% | 34.7% | 3.58 | 1.23 | 1.25 | 68.5% |
| RandomSafe | 200 | 60 | 118 | 22 | 30.0% | 24.1% | 36.7% | 0.0304 | 7.0% | 99.2% | 2.05 | 8.00 | 1.19 | 60.0% |

## E2 (z fizyką (kopanie + odrzut, bez przeszkód)): zużycie zasobów obliczeniowych i pamięci

| bot | rodzina | śr. ticków | decyzja śr. [ms] | max decyzja [ms] | czas decyzji/grę [ms] | CPU/ruch [ms] | CPU/grę [ms] | ops/ruch | ops/grę | RAM śr. [KiB] | RAM max [KiB] | energia/grę [mWh] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MonteCarlo | search | 105.79 | 11.08 | 29.62 | 1282.74 | 11.08 | 1282.54 | 592.56 | 70540.72 | 29431.50 | 31308.00 | 5.34 |
| Q-Learning (AI) | rl | 126.06 | 0.21 | 1.32 | 29.25 | 0.21 | 29.26 | 4.43 | 580.02 | 31235.36 | 31308.00 | 0.12 |
| Planner | search | 121.05 | 0.26 | 5.75 | 38.66 | 0.26 | 38.66 | 10.46 | 1407.88 | 29641.17 | 31308.00 | 0.16 |
| Random | random | 10.24 | 0.0046 | 0.0102 | 0.0470 | 0.0047 | 0.0472 | 1.00 | 10.24 | 31258.24 | 31308.00 | 0.0002 |
| RandomSafe | random | 131.38 | 0.39 | 3.19 | 60.24 | 0.39 | 60.24 | 3.75 | 518.53 | 31280.06 | 31308.00 | 0.25 |

## Analiza środowiskowa i próg opłacalności (Break-Even) przy grze z człowiekiem

| wariant | bot odniesienia | CPU odniesienia/grę [ms] | CPU Q-Learning/grę [ms] | oszczędność CPU/grę [ms] | oszczędność energii/grę [mWh] | koszt treningu modelu [Wh] | próg zwrotu (1 model) [gier] | całkowity koszt R&D [Wh] | próg zwrotu (całe R&D) [gier] |
|---|---|---|---|---|---|---|---|---|---|
| z fizyką | MonteCarlo | 1282.50 | 29.30 | 1253.30 | 5.22 | 40.30 | 7717 | 292.81 | 56072 |
| z fizyką | Planner | 38.70 | 29.30 | 9.40 | 0.0392 | 40.30 | 1027778 | 292.81 | 7468453 |

## E5: ucieczka z 500 losowych sytuacji zagrożenia

| wariant | bot | sytuacje | przeżyte | do uniknięcia | przeżyte (do uniknięcia) | bez wyjścia | przeżyte bez wyjścia | ticki do bezp. pola |
|---|---|---|---|---|---|---|---|---|
| bez fizyki | MonteCarlo | 500 | 63.8% | 319 | 100.0% | 181 | 0 | 2.18 |
| bez fizyki | Planner | 500 | 63.8% | 319 | 100.0% | 181 | 0 | 1.74 |
| bez fizyki | Q-Learning (AI) | 500 | 63.8% | 319 | 100.0% | 181 | 0 | 1.77 |
| bez fizyki | Random | 500 | 29.0% | 319 | 45.5% | 181 | 0 | 2.37 |
| bez fizyki | RandomSafe | 500 | 63.8% | 319 | 100.0% | 181 | 0 | 1.74 |
| bez fizyki + przeszkody | MonteCarlo | 500 | 80.0% | 401 | 99.8% | 99 | 0 | 2.16 |
| bez fizyki + przeszkody | Planner | 500 | 78.2% | 401 | 97.5% | 99 | 0 | 1.87 |
| bez fizyki + przeszkody | Q-Learning (AI) | 500 | 79.6% | 401 | 99.3% | 99 | 0 | 1.91 |
| bez fizyki + przeszkody | Random | 500 | 30.6% | 401 | 38.2% | 99 | 0 | 2.27 |
| bez fizyki + przeszkody | RandomSafe | 500 | 80.0% | 401 | 99.8% | 99 | 0 | 1.89 |
| z fizyką | MonteCarlo | 500 | 75.8% | 400 | 86.5% | 100 | 33 | 2.97 |
| z fizyką | Planner | 500 | 69.8% | 400 | 81.0% | 100 | 25 | 2.81 |
| z fizyką | Q-Learning (AI) | 500 | 61.4% | 400 | 72.8% | 100 | 16 | 2.80 |
| z fizyką | Random | 500 | 12.0% | 400 | 14.0% | 100 | 4 | 2.85 |
| z fizyką | RandomSafe | 500 | 74.0% | 400 | 85.0% | 100 | 30 | 2.80 |
| z fizyką + przeszkody | MonteCarlo | 500 | 85.2% | 433 | 90.8% | 67 | 33 | 2.61 |
| z fizyką + przeszkody | Planner | 500 | 81.2% | 433 | 87.3% | 67 | 28 | 2.37 |
| z fizyką + przeszkody | Q-Learning (AI) | 500 | 73.6% | 433 | 81.3% | 67 | 16 | 2.41 |
| z fizyką + przeszkody | Random | 500 | 17.0% | 433 | 18.7% | 67 | 4 | 2.66 |
| z fizyką + przeszkody | RandomSafe | 500 | 84.2% | 433 | 89.8% | 67 | 32 | 2.38 |

## Q-Learning (AI) — bezpośrednie pojedynki i koszty (wszystkie warianty)

| wariant | para | gry | W | R | P | wygrane | remisy | porażki | decyzja śr. [ms] | CPU/grę [ms] | ops/ruch | RAM śr. [KiB] | kopnięcia/grę |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| z fizyką | Q-Learning (AI) vs Random | 50 | 50 | 0 | 0 | 100.0% | 0.0% | 0.0% | 0.16 | 1.65 | 4.11 | 31277.76 | 0.22 |
| z fizyką | Q-Learning (AI) vs RandomSafe | 50 | 6 | 41 | 3 | 12.0% | 82.0% | 6.0% | 0.21 | 37.54 | 4.62 | 31283.12 | 5.28 |
| z fizyką | Q-Learning (AI) vs Planner | 36 | 10 | 25 | 1 | 27.8% | 69.4% | 2.8% | 0.27 | 47.60 | 4.60 | 31279.67 | 6.94 |
| z fizyką | Q-Learning (AI) vs MonteCarlo | 24 | 0 | 19 | 5 | 0.0% | 79.2% | 20.8% | 0.24 | 41.98 | 4.48 | 30981.10 | 4.75 |

## Koszty przeciwników w pojedynkach z Q-Learning (AI)

| wariant | bot | rodzina | gry | wygrane | decyzja śr. [ms] | CPU/grę [ms] | ops/ruch | RAM śr. [KiB] |
|---|---|---|---|---|---|---|---|---|
| z fizyką | MonteCarlo | search | 24 | 20.8% | 12.14 | 2115.27 | 650.32 | 30985.60 |
| z fizyką | Planner | search | 36 | 2.8% | 0.29 | 51.60 | 10.87 | 31279.67 |
| z fizyką | Random | random | 50 | 0.0% | 0.0048 | 0.0470 | 1.00 | 31277.76 |
| z fizyką | RandomSafe | random | 50 | 6.0% | 0.48 | 88.47 | 3.98 | 31283.12 |

