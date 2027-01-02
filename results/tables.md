# Wyniki eksperymentów i analiza zasobów

## E1 (bez fizyki (bez przeszkód)): wyniki par (z perspektywy pierwszego bota w nazwie pary)

| para | gry | W | R | P | wygrane | remisy | porażki |
|---|---|---|---|---|---|---|---|
| Planner vs MonteCarlo | 120 | 20 | 87 | 13 | 16.7% | 72.5% | 10.8% |
| Random vs MonteCarlo | 200 | 2 | 0 | 198 | 1.0% | 0.0% | 99.0% |
| Random vs Planner | 200 | 0 | 1 | 199 | 0.0% | 0.5% | 99.5% |
| Random vs RandomSafe | 200 | 24 | 6 | 170 | 12.0% | 3.0% | 85.0% |
| RandomSafe vs MonteCarlo | 200 | 3 | 39 | 158 | 1.5% | 19.5% | 79.0% |
| RandomSafe vs Planner | 200 | 3 | 21 | 176 | 1.5% | 10.5% | 88.0% |

## E1 (bez fizyki (bez przeszkód)): skuteczność i bezpieczeństwo botów (wszystkie gry)

| bot | gry | W | R | P | wygrane | wygrane (makro) | CI od | CI do | samobójcze/100 t. | śmierć od własnej bomby | udane ucieczki | ticki do bezp. pola | bomby/grę | kopnięcia/grę | śmierci z fizyką |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Planner | 520 | 395 | 109 | 16 | 76.0% | 68.1% | 72.1% | 79.4% | 0.00 | 3.5% | 99.7% | 2.13 | 9.65 | 0.00 | 0.0% |
| MonteCarlo | 520 | 369 | 126 | 25 | 71.0% | 62.9% | 66.9% | 74.7% | 0.13 | 4.8% | 99.1% | 2.45 | 4.10 | 0.00 | 0.0% |
| Random | 600 | 26 | 7 | 567 | 4.3% | 4.3% | 3.0% | 6.3% | 7.15 | 94.5% | 59.3% | 2.92 | 1.52 | 0.00 | 0.0% |
| RandomSafe | 600 | 176 | 66 | 358 | 29.3% | 29.3% | 25.8% | 33.1% | 0.97 | 54.2% | 87.6% | 2.33 | 4.12 | 0.00 | 0.0% |

## E1 (bez fizyki (bez przeszkód)): zużycie zasobów obliczeniowych i pamięci

| bot | rodzina | śr. ticków | decyzja śr. [ms] | max decyzja [ms] | czas decyzji/grę [ms] | CPU/ruch [ms] | CPU/grę [ms] | ops/ruch | ops/grę | RAM śr. [KiB] | RAM max [KiB] | energia/grę [mWh] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Planner | search | 73.78 | 0.20 | 7.30 | 14.70 | 0.20 | 14.41 | 8.89 | 656.19 | 22032.89 | 22064.00 | 0.0600 |
| MonteCarlo | search | 79.31 | 3.59 | 14.24 | 284.82 | 3.53 | 279.93 | 510.90 | 40518.89 | 22029.31 | 22056.00 | 1.17 |
| Random | random | 13.43 | 0.0134 | 3.44 | 0.18 | 0.0047 | 0.0633 | 1.00 | 13.43 | 22045.66 | 22064.00 | 0.0003 |
| RandomSafe | random | 59.13 | 0.0148 | 4.08 | 0.88 | 0.0132 | 0.78 | 3.69 | 218.16 | 22045.67 | 22064.00 | 0.0033 |

## E1_obs (bez fizyki + ruchome przeszkody): wyniki par (z perspektywy pierwszego bota w nazwie pary)

| para | gry | W | R | P | wygrane | remisy | porażki |
|---|---|---|---|---|---|---|---|
| Planner vs MonteCarlo | 120 | 18 | 56 | 46 | 15.0% | 46.7% | 38.3% |
| Random vs MonteCarlo | 200 | 1 | 0 | 199 | 0.5% | 0.0% | 99.5% |
| Random vs Planner | 200 | 0 | 1 | 199 | 0.0% | 0.5% | 99.5% |
| Random vs RandomSafe | 200 | 16 | 5 | 179 | 8.0% | 2.5% | 89.5% |
| RandomSafe vs MonteCarlo | 200 | 3 | 43 | 154 | 1.5% | 21.5% | 77.0% |
| RandomSafe vs Planner | 200 | 11 | 22 | 167 | 5.5% | 11.0% | 83.5% |

## E1_obs (bez fizyki + ruchome przeszkody): skuteczność i bezpieczeństwo botów (wszystkie gry)

| bot | gry | W | R | P | wygrane | wygrane (makro) | CI od | CI do | samobójcze/100 t. | śmierć od własnej bomby | udane ucieczki | ticki do bezp. pola | bomby/grę | kopnięcia/grę | śmierci z fizyką |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Planner | 520 | 384 | 79 | 57 | 73.8% | 66.0% | 69.9% | 77.4% | 0.0117 | 10.0% | 99.0% | 2.14 | 7.95 | 0.00 | 14.5% |
| MonteCarlo | 520 | 399 | 99 | 22 | 76.7% | 71.6% | 72.9% | 80.2% | 0.17 | 4.8% | 99.1% | 2.43 | 3.80 | 0.00 | 8.0% |
| Random | 600 | 17 | 6 | 577 | 2.8% | 2.8% | 1.8% | 4.5% | 6.43 | 95.8% | 58.2% | 3.08 | 1.75 | 0.00 | 4.6% |
| RandomSafe | 600 | 193 | 70 | 337 | 32.2% | 32.2% | 28.6% | 36.0% | 0.99 | 45.0% | 90.3% | 2.38 | 4.26 | 0.00 | 17.7% |

## E1_obs (bez fizyki + ruchome przeszkody): zużycie zasobów obliczeniowych i pamięci

| bot | rodzina | śr. ticków | decyzja śr. [ms] | max decyzja [ms] | czas decyzji/grę [ms] | CPU/ruch [ms] | CPU/grę [ms] | ops/ruch | ops/grę | RAM śr. [KiB] | RAM max [KiB] | energia/grę [mWh] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Planner | search | 66.01 | 0.34 | 15.87 | 22.51 | 0.33 | 22.07 | 7.31 | 482.75 | 22039.71 | 22064.00 | 0.0920 |
| MonteCarlo | search | 76.12 | 7.15 | 58.91 | 544.31 | 7.00 | 533.20 | 509.35 | 38772.18 | 22039.21 | 22060.00 | 2.22 |
| Random | random | 15.39 | 0.0125 | 4.37 | 0.19 | 0.0056 | 0.0857 | 1.00 | 15.39 | 22051.57 | 22064.00 | 0.0004 |
| RandomSafe | random | 60.95 | 0.0173 | 4.08 | 1.05 | 0.0153 | 0.93 | 3.70 | 225.50 | 22051.23 | 22064.00 | 0.0039 |

## E2 (z fizyką (kopanie + odrzut, bez przeszkód)): wyniki par (z perspektywy pierwszego bota w nazwie pary)

| para | gry | W | R | P | wygrane | remisy | porażki |
|---|---|---|---|---|---|---|---|
| Planner vs MonteCarlo | 100 | 76 | 16 | 8 | 76.0% | 16.0% | 8.0% |
| Random vs MonteCarlo | 200 | 1 | 0 | 199 | 0.5% | 0.0% | 99.5% |
| Random vs Planner | 200 | 0 | 1 | 199 | 0.0% | 0.5% | 99.5% |
| Random vs RandomSafe | 200 | 13 | 3 | 184 | 6.5% | 1.5% | 92.0% |
| RandomSafe vs MonteCarlo | 200 | 8 | 61 | 131 | 4.0% | 30.5% | 65.5% |
| RandomSafe vs Planner | 200 | 0 | 9 | 191 | 0.0% | 4.5% | 95.5% |

## E2 (z fizyką (kopanie + odrzut, bez przeszkód)): skuteczność i bezpieczeństwo botów (wszystkie gry)

| bot | gry | W | R | P | wygrane | wygrane (makro) | CI od | CI do | samobójcze/100 t. | śmierć od własnej bomby | udane ucieczki | ticki do bezp. pola | bomby/grę | kopnięcia/grę | śmierci z fizyką |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Planner | 500 | 466 | 26 | 8 | 93.2% | 90.3% | 90.6% | 95.1% | 0.0072 | 0.8% | 99.9% | 2.22 | 7.98 | 2.22 | 90.0% |
| MonteCarlo | 500 | 338 | 77 | 85 | 67.6% | 57.7% | 63.4% | 71.6% | 0.41 | 11.6% | 95.8% | 2.47 | 2.82 | 1.63 | 95.3% |
| Random | 600 | 14 | 4 | 582 | 2.3% | 2.3% | 1.4% | 3.9% | 9.88 | 96.8% | 38.7% | 3.35 | 1.31 | 0.75 | 66.6% |
| RandomSafe | 600 | 192 | 73 | 335 | 32.0% | 32.0% | 28.4% | 35.8% | 1.07 | 32.2% | 91.3% | 2.42 | 4.52 | 0.59 | 71.7% |

## E2 (z fizyką (kopanie + odrzut, bez przeszkód)): zużycie zasobów obliczeniowych i pamięci

| bot | rodzina | śr. ticków | decyzja śr. [ms] | max decyzja [ms] | czas decyzji/grę [ms] | CPU/ruch [ms] | CPU/grę [ms] | ops/ruch | ops/grę | RAM śr. [KiB] | RAM max [KiB] | energia/grę [mWh] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Planner | search | 55.56 | 0.31 | 6.99 | 17.49 | 0.31 | 17.01 | 10.48 | 582.23 | 22030.82 | 22100.00 | 0.0709 |
| MonteCarlo | search | 72.81 | 4.33 | 31.31 | 315.12 | 4.29 | 312.31 | 492.28 | 35843.07 | 22023.67 | 22084.00 | 1.30 |
| Random | random | 11.46 | 0.0108 | 5.44 | 0.12 | 0.0046 | 0.0529 | 0.99 | 11.36 | 22053.61 | 22092.00 | 0.0002 |
| RandomSafe | random | 65.80 | 0.0145 | 3.23 | 0.95 | 0.0132 | 0.87 | 3.69 | 242.86 | 22047.96 | 22100.00 | 0.0036 |

## E2_obs (z fizyką (kopanie + odrzut) + ruchome przeszkody): wyniki par (z perspektywy pierwszego bota w nazwie pary)

| para | gry | W | R | P | wygrane | remisy | porażki |
|---|---|---|---|---|---|---|---|
| Planner vs MonteCarlo | 100 | 33 | 26 | 41 | 33.0% | 26.0% | 41.0% |
| Random vs MonteCarlo | 200 | 0 | 0 | 200 | 0.0% | 0.0% | 100.0% |
| Random vs Planner | 200 | 0 | 1 | 199 | 0.0% | 0.5% | 99.5% |
| Random vs RandomSafe | 200 | 11 | 3 | 186 | 5.5% | 1.5% | 93.0% |
| RandomSafe vs MonteCarlo | 200 | 3 | 33 | 164 | 1.5% | 16.5% | 82.0% |
| RandomSafe vs Planner | 200 | 6 | 8 | 186 | 3.0% | 4.0% | 93.0% |

## E2_obs (z fizyką (kopanie + odrzut) + ruchome przeszkody): skuteczność i bezpieczeństwo botów (wszystkie gry)

| bot | gry | W | R | P | wygrane | wygrane (makro) | CI od | CI do | samobójcze/100 t. | śmierć od własnej bomby | udane ucieczki | ticki do bezp. pola | bomby/grę | kopnięcia/grę | śmierci z fizyką |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Planner | 500 | 418 | 35 | 47 | 83.6% | 75.2% | 80.1% | 86.6% | 0.0694 | 7.4% | 99.0% | 2.16 | 7.07 | 1.86 | 73.7% |
| MonteCarlo | 500 | 405 | 59 | 36 | 81.0% | 74.3% | 77.3% | 84.2% | 0.34 | 6.8% | 97.8% | 2.44 | 2.84 | 1.43 | 95.5% |
| Random | 600 | 11 | 4 | 585 | 1.8% | 1.8% | 1.0% | 3.3% | 8.28 | 96.8% | 45.2% | 3.30 | 1.46 | 0.79 | 67.1% |
| RandomSafe | 600 | 195 | 44 | 361 | 32.5% | 32.5% | 28.9% | 36.3% | 1.24 | 38.0% | 91.0% | 2.43 | 4.17 | 0.65 | 77.7% |

## E2_obs (z fizyką (kopanie + odrzut) + ruchome przeszkody): zużycie zasobów obliczeniowych i pamięci

| bot | rodzina | śr. ticków | decyzja śr. [ms] | max decyzja [ms] | czas decyzji/grę [ms] | CPU/ruch [ms] | CPU/grę [ms] | ops/ruch | ops/grę | RAM śr. [KiB] | RAM max [KiB] | energia/grę [mWh] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Planner | search | 54.77 | 0.61 | 11.24 | 33.14 | 0.59 | 32.19 | 8.07 | 441.99 | 22052.43 | 22104.00 | 0.13 |
| MonteCarlo | search | 65.95 | 7.43 | 64.52 | 489.70 | 7.33 | 483.65 | 493.24 | 32527.36 | 22049.87 | 22080.00 | 2.02 |
| Random | random | 12.77 | 0.0131 | 3.29 | 0.17 | 0.0060 | 0.0767 | 0.99 | 12.68 | 22070.64 | 22104.00 | 0.0003 |
| RandomSafe | random | 60.58 | 0.0179 | 3.58 | 1.08 | 0.0163 | 0.99 | 3.66 | 222.00 | 22074.93 | 22104.00 | 0.0041 |

## Porównanie: (bez fizyki, bez przeszkód) vs (bez fizyki + ruchome przeszkody) [E1 vs E1_obs]

| bot | WR (bez przeszkód) | WR (+ przeszkody) | zmiana WR [p.p.] | ucieczki (bez przeszk.) | ucieczki (+ przeszk.) | samob./100t (bez) | samob./100t (+ przeszk.) | decyzja [ms] (bez) | decyzja [ms] (+ przeszk.) | CPU/grę [ms] (bez) | CPU/grę [ms] (+ przeszk.) | ops/ruch (bez) | ops/ruch (+ przeszk.) | RAM [KiB] (bez) | RAM [KiB] (+ przeszk.) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Random | 4.3% | 2.8% | -1.5 p.p. | 59.3% | 58.2% | 7.15 | 6.43 | 0.0134 | 0.0125 | 0.0633 | 0.0857 | 1.00 | 1.00 | 22045.66 | 22051.57 |
| RandomSafe | 29.3% | 32.2% | +2.8 p.p. | 87.6% | 90.3% | 0.97 | 0.99 | 0.0148 | 0.0173 | 0.78 | 0.93 | 3.69 | 3.70 | 22045.67 | 22051.23 |
| Planner | 76.0% | 73.8% | -2.1 p.p. | 99.7% | 99.0% | 0.00 | 0.0117 | 0.20 | 0.34 | 14.41 | 22.07 | 8.89 | 7.31 | 22032.89 | 22039.71 |
| MonteCarlo | 71.0% | 76.7% | +5.8 p.p. | 99.1% | 99.1% | 0.13 | 0.17 | 3.59 | 7.15 | 279.93 | 533.20 | 510.90 | 509.35 | 22029.31 | 22039.21 |

## Porównanie: (z fizyką, bez przeszkód) vs (z fizyką + ruchome przeszkody) [E2 vs E2_obs]

| bot | WR (bez przeszkód) | WR (+ przeszkody) | zmiana WR [p.p.] | ucieczki (bez przeszk.) | ucieczki (+ przeszk.) | samob./100t (bez) | samob./100t (+ przeszk.) | decyzja [ms] (bez) | decyzja [ms] (+ przeszk.) | CPU/grę [ms] (bez) | CPU/grę [ms] (+ przeszk.) | ops/ruch (bez) | ops/ruch (+ przeszk.) | RAM [KiB] (bez) | RAM [KiB] (+ przeszk.) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Random | 2.3% | 1.8% | -0.5 p.p. | 38.7% | 45.2% | 9.88 | 8.28 | 0.0108 | 0.0131 | 0.0529 | 0.0767 | 0.99 | 0.99 | 22053.61 | 22070.64 |
| RandomSafe | 32.0% | 32.5% | +0.5 p.p. | 91.3% | 91.0% | 1.07 | 1.24 | 0.0145 | 0.0179 | 0.87 | 0.99 | 3.69 | 3.66 | 22047.96 | 22074.93 |
| Planner | 93.2% | 83.6% | -9.6 p.p. | 99.9% | 99.0% | 0.0072 | 0.0694 | 0.31 | 0.61 | 17.01 | 32.19 | 10.48 | 8.07 | 22030.82 | 22052.43 |
| MonteCarlo | 67.6% | 81.0% | +13.4 p.p. | 95.8% | 97.8% | 0.41 | 0.34 | 4.33 | 7.43 | 312.31 | 483.65 | 492.28 | 493.24 | 22023.67 | 22049.87 |

## Turniej łączny (wszystkie warianty łącznie) — wyniki par

| para | gry | W | R | P | wygrane | remisy | porażki |
|---|---|---|---|---|---|---|---|
| Planner vs MonteCarlo | 440 | 147 | 185 | 108 | 33.4% | 42.0% | 24.5% |
| Random vs MonteCarlo | 800 | 4 | 0 | 796 | 0.5% | 0.0% | 99.5% |
| Random vs Planner | 800 | 0 | 4 | 796 | 0.0% | 0.5% | 99.5% |
| Random vs RandomSafe | 800 | 64 | 17 | 719 | 8.0% | 2.1% | 89.9% |
| RandomSafe vs MonteCarlo | 800 | 17 | 176 | 607 | 2.1% | 22.0% | 75.9% |
| RandomSafe vs Planner | 800 | 20 | 60 | 720 | 2.5% | 7.5% | 90.0% |

## Turniej łączny (wszystkie warianty łącznie) — ranking i zasoby botów

| bot | rodzina | gry | W | R | P | wygrane | decyzja śr. [ms] | CPU/grę [ms] | ops/ruch | RAM śr. [KiB] | energia/grę [mWh] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Planner | search | 2040 | 1663 | 249 | 128 | 81.5% | 0.35 | 21.36 | 8.64 | 22038.91 | 0.0890 |
| MonteCarlo | search | 2040 | 1511 | 361 | 168 | 74.1% | 5.55 | 402.36 | 502.10 | 22035.49 | 1.68 |
| Random | random | 2400 | 68 | 21 | 2311 | 2.8% | 0.0125 | 0.0696 | 1.00 | 22055.37 | 0.0003 |
| RandomSafe | random | 2400 | 756 | 253 | 1391 | 31.5% | 0.0161 | 0.89 | 3.69 | 22054.95 | 0.0037 |

## E4: Monte Carlo (K, D) przeciw Plannerowi, bez fizyki

| wariant | gry | wygrane | remisy | porażki | samobójcze/100 t. | udane ucieczki | decyzja śr. [ms] | max decyzja [ms] |
|---|---|---|---|---|---|---|---|---|
| K=10 D=4 | 16 | 6.2% | 12.5% | 81.2% | 1.06 | 91.3% | 0.40 | 0.67 |
| K=10 D=8 | 16 | 18.8% | 31.2% | 50.0% | 0.37 | 96.5% | 0.65 | 1.51 |
| K=10 D=12 | 16 | 0.0% | 37.5% | 62.5% | 0.45 | 96.0% | 0.71 | 1.60 |
| K=30 D=4 | 16 | 6.2% | 0.0% | 93.8% | 1.01 | 92.4% | 1.29 | 3.29 |
| K=30 D=8 | 16 | 6.2% | 62.5% | 31.2% | 0.0785 | 98.1% | 1.89 | 6.25 |
| K=30 D=12 | 16 | 12.5% | 43.8% | 43.8% | 0.43 | 97.3% | 2.18 | 4.10 |
| K=100 D=4 | 16 | 12.5% | 37.5% | 50.0% | 0.34 | 97.2% | 4.16 | 14.87 |
| K=100 D=8 | 16 | 25.0% | 75.0% | 0.0% | 0.00 | 100.0% | 6.20 | 26.39 |
| K=100 D=12 | 16 | 12.5% | 81.2% | 6.2% | 0.0712 | 99.6% | 7.32 | 71.02 |

## E5: ucieczka z 500 losowych sytuacji zagrożenia

| wariant | bot | sytuacje | przeżyte | do uniknięcia | przeżyte (do uniknięcia) | bez wyjścia | przeżyte bez wyjścia | ticki do bezp. pola |
|---|---|---|---|---|---|---|---|---|
| bez fizyki | MonteCarlo | 500 | 70.0% | 351 | 99.7% | 149 | 0 | 2.16 |
| bez fizyki | Planner | 500 | 70.2% | 351 | 100.0% | 149 | 0 | 1.79 |
| bez fizyki | Random | 500 | 30.8% | 351 | 43.9% | 149 | 0 | 2.42 |
| bez fizyki | RandomSafe | 500 | 68.4% | 351 | 97.4% | 149 | 0 | 1.78 |
| bez fizyki + przeszkody | MonteCarlo | 500 | 78.8% | 401 | 96.5% | 99 | 7 | 2.12 |
| bez fizyki + przeszkody | Planner | 500 | 77.2% | 401 | 96.3% | 99 | 0 | 1.84 |
| bez fizyki + przeszkody | Random | 500 | 30.6% | 401 | 37.7% | 99 | 2 | 2.28 |
| bez fizyki + przeszkody | RandomSafe | 500 | 74.8% | 401 | 91.5% | 99 | 7 | 1.77 |
| z fizyką | MonteCarlo | 500 | 75.8% | 411 | 88.6% | 89 | 15 | 2.69 |
| z fizyką | Planner | 500 | 82.6% | 411 | 100.0% | 89 | 2 | 2.64 |
| z fizyką | Random | 500 | 15.6% | 411 | 18.5% | 89 | 2 | 2.76 |
| z fizyką | RandomSafe | 500 | 44.0% | 411 | 53.0% | 89 | 2 | 2.48 |
| z fizyką + przeszkody | MonteCarlo | 500 | 75.8% | 426 | 85.2% | 74 | 16 | 2.29 |
| z fizyką + przeszkody | Planner | 500 | 85.8% | 426 | 99.1% | 74 | 7 | 2.26 |
| z fizyką + przeszkody | Random | 500 | 18.8% | 426 | 21.4% | 74 | 3 | 2.54 |
| z fizyką + przeszkody | RandomSafe | 500 | 58.0% | 426 | 66.0% | 74 | 9 | 2.23 |

