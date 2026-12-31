# Wyniki eksperymentów i analiza zasobów

## E1 (bez fizyki (bez przeszkód)): wyniki par (z perspektywy pierwszego bota w nazwie pary)

| para | gry | W | R | P | wygrane | remisy | porażki |
|---|---|---|---|---|---|---|---|
| MonteCarlo vs Q-Learning (AI) | 30 | 8 | 22 | 0 | 26.7% | 73.3% | 0.0% |
| Planner vs MonteCarlo | 30 | 1 | 28 | 1 | 3.3% | 93.3% | 3.3% |
| Planner vs Q-Learning (AI) | 40 | 1 | 39 | 0 | 2.5% | 97.5% | 0.0% |
| Random vs MonteCarlo | 50 | 0 | 0 | 50 | 0.0% | 0.0% | 100.0% |
| Random vs Planner | 50 | 0 | 0 | 50 | 0.0% | 0.0% | 100.0% |
| Random vs Q-Learning (AI) | 50 | 0 | 0 | 50 | 0.0% | 0.0% | 100.0% |
| Random vs RandomSafe | 50 | 0 | 0 | 50 | 0.0% | 0.0% | 100.0% |
| RandomSafe vs MonteCarlo | 50 | 2 | 38 | 10 | 4.0% | 76.0% | 20.0% |
| RandomSafe vs Planner | 50 | 0 | 48 | 2 | 0.0% | 96.0% | 4.0% |
| RandomSafe vs Q-Learning (AI) | 50 | 0 | 47 | 3 | 0.0% | 94.0% | 6.0% |

## E1 (bez fizyki (bez przeszkód)): skuteczność i bezpieczeństwo botów (wszystkie gry)

| bot | gry | W | R | P | wygrane | CI od | CI do | samobójcze/100 t. | śmierć od własnej bomby | udane ucieczki | ticki do bezp. pola | bomby/grę | kopnięcia/grę | śmierci z fizyką |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MonteCarlo | 160 | 69 | 88 | 3 | 43.1% | 35.7% | 50.9% | 0.00 | 1.9% | 99.9% | 1.98 | 9.28 | 0.00 | 0.0% |
| Q-Learning (AI) | 170 | 53 | 108 | 9 | 31.2% | 24.7% | 38.5% | 0.00 | 4.7% | 99.7% | 2.42 | 17.51 | 0.00 | 0.0% |
| Planner | 170 | 54 | 115 | 1 | 31.8% | 25.2% | 39.1% | 0.00 | 0.6% | 100.0% | 2.10 | 18.22 | 0.00 | 0.0% |
| Random | 200 | 0 | 0 | 200 | 0.0% | 0.0% | 1.9% | 7.66 | 99.5% | 53.4% | 2.76 | 1.46 | 0.00 | 0.0% |
| RandomSafe | 200 | 52 | 133 | 15 | 26.0% | 20.4% | 32.5% | 0.00 | 4.0% | 99.6% | 2.08 | 9.64 | 0.00 | 0.0% |

## E1 (bez fizyki (bez przeszkód)): zużycie zasobów obliczeniowych i pamięci

| bot | rodzina | śr. ticków | decyzja śr. [ms] | max decyzja [ms] | czas decyzji/grę [ms] | CPU/ruch [ms] | CPU/grę [ms] | ops/ruch | ops/grę | RAM śr. [KiB] | RAM max [KiB] | energia/grę [mWh] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MonteCarlo | search | 126.01 | 9.45 | 25.33 | 1270.78 | 9.44 | 1270.18 | 640.52 | 89104.59 | 22132.36 | 22660.00 | 5.29 |
| Q-Learning (AI) | rl | 137.30 | 0.0897 | 0.33 | 13.09 | 0.0897 | 13.09 | 4.49 | 642.58 | 22638.38 | 22772.00 | 0.0545 |
| Planner | search | 140.61 | 0.15 | 5.68 | 24.17 | 0.15 | 24.16 | 9.02 | 1411.32 | 22264.22 | 22740.00 | 0.10 |
| Random | random | 13.12 | 0.0042 | 0.0121 | 0.0543 | 0.0042 | 0.0546 | 1.00 | 13.12 | 22653.76 | 22772.00 | 0.0002 |
| RandomSafe | random | 144.25 | 0.15 | 0.43 | 23.86 | 0.15 | 23.86 | 3.75 | 567.54 | 22682.63 | 22772.00 | 0.0994 |

## E2 (z fizyką (kopanie + odrzut, bez przeszkód)): wyniki par (z perspektywy pierwszego bota w nazwie pary)

| para | gry | W | R | P | wygrane | remisy | porażki |
|---|---|---|---|---|---|---|---|
| MonteCarlo vs Q-Learning (AI) | 24 | 5 | 19 | 0 | 20.8% | 79.2% | 0.0% |
| Planner vs MonteCarlo | 24 | 1 | 9 | 14 | 4.2% | 37.5% | 58.3% |
| Planner vs Q-Learning (AI) | 36 | 1 | 18 | 17 | 2.8% | 50.0% | 47.2% |
| Random vs MonteCarlo | 50 | 0 | 0 | 50 | 0.0% | 0.0% | 100.0% |
| Random vs Planner | 50 | 0 | 0 | 50 | 0.0% | 0.0% | 100.0% |
| Random vs Q-Learning (AI) | 50 | 0 | 0 | 50 | 0.0% | 0.0% | 100.0% |
| Random vs RandomSafe | 50 | 0 | 0 | 50 | 0.0% | 0.0% | 100.0% |
| RandomSafe vs MonteCarlo | 50 | 3 | 34 | 13 | 6.0% | 68.0% | 26.0% |
| RandomSafe vs Planner | 50 | 1 | 44 | 5 | 2.0% | 88.0% | 10.0% |
| RandomSafe vs Q-Learning (AI) | 50 | 3 | 41 | 6 | 6.0% | 82.0% | 12.0% |

## E2 (z fizyką (kopanie + odrzut, bez przeszkód)): skuteczność i bezpieczeństwo botów (wszystkie gry)

| bot | gry | W | R | P | wygrane | CI od | CI do | samobójcze/100 t. | śmierć od własnej bomby | udane ucieczki | ticki do bezp. pola | bomby/grę | kopnięcia/grę | śmierci z fizyką |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MonteCarlo | 148 | 82 | 62 | 4 | 55.4% | 47.4% | 63.2% | 0.0064 | 8.8% | 99.7% | 2.29 | 7.14 | 1.93 | 92.3% |
| Q-Learning (AI) | 160 | 73 | 78 | 9 | 45.6% | 38.1% | 53.4% | 0.74 | 4.4% | 99.9% | 2.42 | 17.31 | 3.94 | 66.7% |
| Planner | 160 | 57 | 71 | 32 | 35.6% | 28.6% | 43.3% | 0.12 | 16.9% | 99.5% | 2.01 | 17.10 | 0.28 | 84.8% |
| Random | 200 | 0 | 0 | 200 | 0.0% | 0.0% | 1.9% | 9.84 | 99.5% | 34.9% | 3.57 | 1.24 | 1.25 | 68.5% |
| RandomSafe | 200 | 57 | 119 | 24 | 28.5% | 22.7% | 35.1% | 0.0342 | 7.5% | 99.1% | 2.05 | 8.03 | 1.13 | 59.4% |

## E2 (z fizyką (kopanie + odrzut, bez przeszkód)): zużycie zasobów obliczeniowych i pamięci

| bot | rodzina | śr. ticków | decyzja śr. [ms] | max decyzja [ms] | czas decyzji/grę [ms] | CPU/ruch [ms] | CPU/grę [ms] | ops/ruch | ops/grę | RAM śr. [KiB] | RAM max [KiB] | energia/grę [mWh] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MonteCarlo | search | 105.90 | 11.32 | 29.80 | 1316.78 | 11.32 | 1316.21 | 594.52 | 71119.91 | 29428.05 | 31308.00 | 5.48 |
| Q-Learning (AI) | rl | 121.47 | 0.21 | 1.40 | 28.68 | 0.21 | 28.68 | 4.43 | 558.02 | 31236.16 | 31308.00 | 0.12 |
| Planner | search | 116.82 | 0.26 | 5.72 | 38.08 | 0.26 | 38.08 | 10.30 | 1364.07 | 29632.50 | 31308.00 | 0.16 |
| Random | random | 10.37 | 0.0047 | 0.0150 | 0.0486 | 0.0047 | 0.0489 | 1.00 | 10.37 | 31265.04 | 31308.00 | 0.0002 |
| RandomSafe | random | 131.47 | 0.40 | 3.43 | 61.59 | 0.40 | 61.58 | 3.74 | 519.41 | 31273.63 | 31308.00 | 0.26 |

## E2_obs (z fizyką (kopanie + odrzut) + ruchome przeszkody): wyniki par (z perspektywy pierwszego bota w nazwie pary)

| para | gry | W | R | P | wygrane | remisy | porażki |
|---|---|---|---|---|---|---|---|
| MonteCarlo vs Q-Learning (AI) | 24 | 14 | 9 | 1 | 58.3% | 37.5% | 4.2% |
| Planner vs MonteCarlo | 24 | 1 | 8 | 15 | 4.2% | 33.3% | 62.5% |
| Planner vs Q-Learning (AI) | 36 | 13 | 16 | 7 | 36.1% | 44.4% | 19.4% |
| Random vs MonteCarlo | 50 | 0 | 0 | 50 | 0.0% | 0.0% | 100.0% |
| Random vs Planner | 50 | 0 | 1 | 49 | 0.0% | 2.0% | 98.0% |
| Random vs Q-Learning (AI) | 50 | 0 | 1 | 49 | 0.0% | 2.0% | 98.0% |
| Random vs RandomSafe | 50 | 0 | 1 | 49 | 0.0% | 2.0% | 98.0% |
| RandomSafe vs MonteCarlo | 50 | 1 | 28 | 21 | 2.0% | 56.0% | 42.0% |
| RandomSafe vs Planner | 50 | 7 | 32 | 11 | 14.0% | 64.0% | 22.0% |
| RandomSafe vs Q-Learning (AI) | 50 | 15 | 27 | 8 | 30.0% | 54.0% | 16.0% |

## E2_obs (z fizyką (kopanie + odrzut) + ruchome przeszkody): skuteczność i bezpieczeństwo botów (wszystkie gry)

| bot | gry | W | R | P | wygrane | CI od | CI do | samobójcze/100 t. | śmierć od własnej bomby | udane ucieczki | ticki do bezp. pola | bomby/grę | kopnięcia/grę | śmierci z fizyką |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MonteCarlo | 148 | 100 | 45 | 3 | 67.6% | 59.7% | 74.6% | 0.18 | 4.1% | 99.6% | 2.17 | 4.72 | 1.63 | 71.4% |
| Q-Learning (AI) | 160 | 65 | 53 | 42 | 40.6% | 33.3% | 48.4% | 0.33 | 25.0% | 99.3% | 2.34 | 13.62 | 3.61 | 37.0% |
| Planner | 160 | 74 | 57 | 29 | 46.2% | 38.7% | 54.0% | 0.15 | 14.4% | 99.2% | 1.98 | 13.78 | 1.21 | 60.0% |
| Random | 200 | 0 | 3 | 197 | 0.0% | 0.0% | 1.9% | 7.17 | 97.0% | 48.1% | 3.49 | 1.64 | 1.34 | 65.5% |
| RandomSafe | 200 | 72 | 88 | 40 | 36.0% | 29.7% | 42.9% | 0.0786 | 15.0% | 98.3% | 2.06 | 6.21 | 0.87 | 52.2% |

## E2_obs (z fizyką (kopanie + odrzut) + ruchome przeszkody): zużycie zasobów obliczeniowych i pamięci

| bot | rodzina | śr. ticków | decyzja śr. [ms] | max decyzja [ms] | czas decyzji/grę [ms] | CPU/ruch [ms] | CPU/grę [ms] | ops/ruch | ops/grę | RAM śr. [KiB] | RAM max [KiB] | energia/grę [mWh] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MonteCarlo | search | 91.52 | 15.54 | 41.52 | 1468.45 | 15.54 | 1468.41 | 607.91 | 58890.11 | 28592.93 | 31020.00 | 6.12 |
| Q-Learning (AI) | rl | 102.98 | 0.30 | 1.71 | 32.94 | 0.30 | 32.95 | 4.48 | 468.36 | 30184.02 | 31020.00 | 0.14 |
| Planner | search | 104.36 | 0.40 | 5.97 | 50.23 | 0.40 | 50.24 | 8.04 | 920.85 | 28728.18 | 31020.00 | 0.21 |
| Random | random | 13.88 | 0.0061 | 0.0430 | 0.0841 | 0.0062 | 0.0844 | 1.00 | 13.88 | 30282.80 | 31020.00 | 0.0004 |
| RandomSafe | random | 114.50 | 0.61 | 4.91 | 77.77 | 0.61 | 77.78 | 3.72 | 438.58 | 30261.72 | 31020.00 | 0.32 |

## Porównanie: (z fizyką, bez przeszkód) vs (z fizyką + ruchome przeszkody) [E2 vs E2_obs]

| bot | WR (bez przeszkód) | WR (+ przeszkody) | zmiana WR [p.p.] | ucieczki (bez przeszk.) | ucieczki (+ przeszk.) | samob./100t (bez) | samob./100t (+ przeszk.) | decyzja [ms] (bez) | decyzja [ms] (+ przeszk.) | CPU/grę [ms] (bez) | CPU/grę [ms] (+ przeszk.) | ops/ruch (bez) | ops/ruch (+ przeszk.) | RAM [KiB] (bez) | RAM [KiB] (+ przeszk.) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Random | 0.0% | 0.0% | +0.0 p.p. | 34.9% | 48.1% | 9.84 | 7.17 | 0.0047 | 0.0061 | 0.0489 | 0.0844 | 1.00 | 1.00 | 31265.04 | 30282.80 |
| RandomSafe | 28.5% | 36.0% | +7.5 p.p. | 99.1% | 98.3% | 0.0342 | 0.0786 | 0.40 | 0.61 | 61.58 | 77.78 | 3.74 | 3.72 | 31273.63 | 30261.72 |
| Planner | 35.6% | 46.2% | +10.6 p.p. | 99.5% | 99.2% | 0.12 | 0.15 | 0.26 | 0.40 | 38.08 | 50.24 | 10.30 | 8.04 | 29632.50 | 28728.18 |
| MonteCarlo | 55.4% | 67.6% | +12.2 p.p. | 99.7% | 99.6% | 0.0064 | 0.18 | 11.32 | 15.54 | 1316.21 | 1468.41 | 594.52 | 607.91 | 29428.05 | 28592.93 |
| Q-Learning (AI) | 45.6% | 40.6% | -5.0 p.p. | 99.9% | 99.3% | 0.74 | 0.33 | 0.21 | 0.30 | 28.68 | 32.95 | 4.43 | 4.48 | 31236.16 | 30184.02 |

## Turniej łączny (wszystkie warianty łącznie) — wyniki par

| para | gry | W | R | P | wygrane | remisy | porażki |
|---|---|---|---|---|---|---|---|
| MonteCarlo vs Q-Learning (AI) | 78 | 27 | 50 | 1 | 34.6% | 64.1% | 1.3% |
| Planner vs MonteCarlo | 78 | 3 | 45 | 30 | 3.8% | 57.7% | 38.5% |
| Planner vs Q-Learning (AI) | 112 | 15 | 73 | 24 | 13.4% | 65.2% | 21.4% |
| Random vs MonteCarlo | 150 | 0 | 0 | 150 | 0.0% | 0.0% | 100.0% |
| Random vs Planner | 150 | 0 | 1 | 149 | 0.0% | 0.7% | 99.3% |
| Random vs Q-Learning (AI) | 150 | 0 | 1 | 149 | 0.0% | 0.7% | 99.3% |
| Random vs RandomSafe | 150 | 0 | 1 | 149 | 0.0% | 0.7% | 99.3% |
| RandomSafe vs MonteCarlo | 150 | 6 | 100 | 44 | 4.0% | 66.7% | 29.3% |
| RandomSafe vs Planner | 150 | 8 | 124 | 18 | 5.3% | 82.7% | 12.0% |
| RandomSafe vs Q-Learning (AI) | 150 | 18 | 115 | 17 | 12.0% | 76.7% | 11.3% |

## Turniej łączny (wszystkie warianty łącznie) — ranking i zasoby botów

| bot | rodzina | gry | W | R | P | wygrane | decyzja śr. [ms] | CPU/grę [ms] | ops/ruch | RAM śr. [KiB] | energia/grę [mWh] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| MonteCarlo | search | 456 | 251 | 195 | 10 | 55.0% | 12.03 | 1349.46 | 615.00 | 26597.11 | 5.62 |
| Q-Learning (AI) | rl | 490 | 191 | 239 | 60 | 39.0% | 0.20 | 24.67 | 4.46 | 27909.70 | 0.10 |
| Planner | search | 490 | 185 | 243 | 62 | 37.8% | 0.27 | 37.22 | 9.12 | 26780.87 | 0.16 |
| Random | random | 600 | 0 | 3 | 597 | 0.0% | 0.0050 | 0.0626 | 1.00 | 28067.20 | 0.0003 |
| RandomSafe | random | 600 | 181 | 340 | 79 | 30.2% | 0.39 | 54.41 | 3.74 | 28072.66 | 0.23 |

## Analiza środowiskowa i próg opłacalności (Break-Even) przy grze z człowiekiem

| wariant | bot odniesienia | CPU odniesienia/grę [ms] | CPU Q-Learning/grę [ms] | oszczędność CPU/grę [ms] | oszczędność energii/grę [mWh] | koszt treningu modelu [Wh] | próg zwrotu (1 model) [gier] | całkowity koszt R&D [Wh] | próg zwrotu (całe R&D) [gier] |
|---|---|---|---|---|---|---|---|---|---|
| bez fizyki | MonteCarlo | 1270.20 | 13.10 | 1257.10 | 5.24 | 21.69 | 4141 | 292.81 | 55902 |
| bez fizyki | Planner | 24.20 | 13.10 | 11.10 | 0.0461 | 21.69 | 470084 | 292.81 | 6346155 |
| z fizyką | MonteCarlo | 1316.20 | 28.70 | 1287.50 | 5.36 | 40.30 | 7512 | 292.81 | 54581 |
| z fizyką | Planner | 38.10 | 28.70 | 9.40 | 0.0392 | 40.30 | 1029139 | 292.81 | 7478342 |
| z fizyką + przeszkody | MonteCarlo | 1468.40 | 33.00 | 1435.50 | 5.98 | 40.30 | 6738 | 292.81 | 48956 |
| z fizyką + przeszkody | Planner | 50.20 | 33.00 | 17.30 | 0.0720 | 40.30 | 559516 | 292.81 | 4065779 |

## E4: Monte Carlo (K, D) przeciw Plannerowi, bez fizyki

| wariant | gry | wygrane | remisy | porażki | samobójcze/100 t. | udane ucieczki | decyzja śr. [ms] | max decyzja [ms] |
|---|---|---|---|---|---|---|---|---|
| K=10 D=4 | 16 | 18.8% | 68.8% | 12.5% | 0.00 | 99.6% | 2.11 | 4.68 |
| K=10 D=8 | 16 | 12.5% | 75.0% | 12.5% | 0.00 | 99.6% | 3.41 | 7.94 |
| K=10 D=12 | 16 | 0.0% | 87.5% | 12.5% | 0.00 | 99.7% | 4.36 | 9.97 |
| K=30 D=4 | 16 | 12.5% | 81.2% | 6.2% | 0.00 | 99.8% | 6.13 | 14.21 |
| K=30 D=8 | 16 | 0.0% | 100.0% | 0.0% | 0.00 | 100.0% | 10.06 | 23.15 |
| K=30 D=12 | 16 | 0.0% | 100.0% | 0.0% | 0.00 | 100.0% | 12.63 | 30.17 |
| K=100 D=4 | 16 | 18.8% | 81.2% | 0.0% | 0.00 | 100.0% | 20.02 | 45.12 |
| K=100 D=8 | 16 | 0.0% | 100.0% | 0.0% | 0.00 | 100.0% | 33.55 | 73.58 |
| K=100 D=12 | 16 | 0.0% | 93.8% | 6.2% | 0.00 | 99.8% | 42.75 | 96.57 |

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
| z fizyką | Planner | 500 | 70.0% | 400 | 81.0% | 100 | 26 | 2.81 |
| z fizyką | Q-Learning (AI) | 500 | 61.4% | 400 | 72.8% | 100 | 16 | 2.80 |
| z fizyką | Random | 500 | 12.0% | 400 | 14.0% | 100 | 4 | 2.85 |
| z fizyką | RandomSafe | 500 | 74.0% | 400 | 85.0% | 100 | 30 | 2.80 |
| z fizyką + przeszkody | MonteCarlo | 500 | 85.2% | 433 | 90.8% | 67 | 33 | 2.61 |
| z fizyką + przeszkody | Planner | 500 | 81.2% | 433 | 87.3% | 67 | 28 | 2.37 |
| z fizyką + przeszkody | Q-Learning (AI) | 500 | 73.8% | 433 | 81.5% | 67 | 16 | 2.41 |
| z fizyką + przeszkody | Random | 500 | 17.0% | 433 | 18.7% | 67 | 4 | 2.66 |
| z fizyką + przeszkody | RandomSafe | 500 | 84.2% | 433 | 89.8% | 67 | 32 | 2.38 |

## Q-Learning (AI) — bezpośrednie pojedynki i koszty (wszystkie warianty)

| wariant | para | gry | W | R | P | wygrane | remisy | porażki | decyzja śr. [ms] | CPU/grę [ms] | ops/ruch | RAM śr. [KiB] | kopnięcia/grę |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| bez fizyki | Q-Learning (AI) vs Random | 50 | 50 | 0 | 0 | 100.0% | 0.0% | 0.0% | 0.0754 | 1.00 | 4.05 | 22688.64 | 0.00 |
| bez fizyki | Q-Learning (AI) vs RandomSafe | 50 | 3 | 47 | 0 | 6.0% | 94.0% | 0.0% | 0.0933 | 18.28 | 4.78 | 22703.03 | 0.00 |
| bez fizyki | Q-Learning (AI) vs Planner | 40 | 0 | 39 | 1 | 0.0% | 97.5% | 2.5% | 0.0932 | 18.30 | 4.65 | 22669.88 | 0.00 |
| bez fizyki | Q-Learning (AI) vs MonteCarlo | 30 | 0 | 22 | 8 | 0.0% | 73.3% | 26.7% | 0.10 | 17.65 | 4.52 | 22404.86 | 0.00 |
| z fizyką | Q-Learning (AI) vs Random | 50 | 50 | 0 | 0 | 100.0% | 0.0% | 0.0% | 0.16 | 1.69 | 4.11 | 31271.20 | 0.22 |
| z fizyką | Q-Learning (AI) vs RandomSafe | 50 | 6 | 41 | 3 | 12.0% | 82.0% | 6.0% | 0.21 | 38.59 | 4.62 | 31274.96 | 5.28 |
| z fizyką | Q-Learning (AI) vs Planner | 36 | 17 | 18 | 1 | 47.2% | 50.0% | 2.8% | 0.27 | 43.32 | 4.56 | 31272.67 | 6.69 |
| z fizyką | Q-Learning (AI) vs MonteCarlo | 24 | 0 | 19 | 5 | 0.0% | 79.2% | 20.8% | 0.24 | 42.34 | 4.48 | 31027.54 | 4.75 |
| z fizyką + przeszkody | Q-Learning (AI) vs Random | 50 | 49 | 1 | 0 | 98.0% | 2.0% | 0.0% | 0.27 | 3.71 | 4.39 | 30297.76 | 0.48 |
| z fizyką + przeszkody | Q-Learning (AI) vs RandomSafe | 50 | 8 | 27 | 15 | 16.0% | 54.0% | 30.0% | 0.29 | 43.92 | 4.61 | 30286.24 | 4.54 |
| z fizyką + przeszkody | Q-Learning (AI) vs Planner | 36 | 7 | 16 | 13 | 19.4% | 44.4% | 36.1% | 0.36 | 54.93 | 4.47 | 30015.56 | 5.97 |
| z fizyką + przeszkody | Q-Learning (AI) vs MonteCarlo | 24 | 1 | 9 | 14 | 4.2% | 37.5% | 58.3% | 0.32 | 38.07 | 4.39 | 29986.77 | 4.62 |

## Koszty przeciwników w pojedynkach z Q-Learning (AI)

| wariant | bot | rodzina | gry | wygrane | decyzja śr. [ms] | CPU/grę [ms] | ops/ruch | RAM śr. [KiB] |
|---|---|---|---|---|---|---|---|---|
| bez fizyki | MonteCarlo | search | 30 | 26.7% | 9.98 | 1702.52 | 684.74 | 22405.22 |
| bez fizyki | Planner | search | 40 | 2.5% | 0.16 | 31.13 | 9.41 | 22669.88 |
| bez fizyki | Random | random | 50 | 0.0% | 0.0041 | 0.0531 | 1.00 | 22688.64 |
| bez fizyki | RandomSafe | random | 50 | 0.0% | 0.16 | 32.26 | 4.03 | 22703.03 |
| z fizyką | MonteCarlo | search | 24 | 20.8% | 12.37 | 2150.26 | 650.32 | 31029.86 |
| z fizyką | Planner | search | 36 | 2.8% | 0.29 | 46.91 | 10.98 | 31272.67 |
| z fizyką | Random | random | 50 | 0.0% | 0.0049 | 0.0484 | 1.00 | 31271.20 |
| z fizyką | RandomSafe | random | 50 | 6.0% | 0.49 | 90.66 | 3.98 | 31274.96 |
| z fizyką + przeszkody | MonteCarlo | search | 24 | 58.3% | 15.83 | 1833.81 | 610.74 | 29993.57 |
| z fizyką + przeszkody | Planner | search | 36 | 36.1% | 0.42 | 64.82 | 7.56 | 30015.56 |
| z fizyką + przeszkody | Random | random | 50 | 0.0% | 0.0062 | 0.0798 | 1.00 | 30297.76 |
| z fizyką + przeszkody | RandomSafe | random | 50 | 30.0% | 0.71 | 108.95 | 3.84 | 30286.24 |

