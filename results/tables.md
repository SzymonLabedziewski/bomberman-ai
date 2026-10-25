# Wyniki eksperymentów

## E1: bez fizyki: wyniki par (z perspektywy pierwszego bota w nazwie pary)

| para | gry | wygrane | remisy | porażki |
|---|---|---|---|---|
| Planner vs MonteCarlo | 100 | 23.0% | 77.0% | 0.0% |
| Random vs MonteCarlo | 200 | 0.0% | 0.0% | 100.0% |
| Random vs Planner | 200 | 0.0% | 0.0% | 100.0% |
| Random vs RandomSafe | 200 | 35.0% | 6.5% | 58.5% |
| RandomSafe vs MonteCarlo | 200 | 0.0% | 0.0% | 100.0% |
| RandomSafe vs Planner | 200 | 0.0% | 0.0% | 100.0% |

## E1: bez fizyki: metryki botów (wszystkie gry)

| bot | gry | wygrane | CI od | CI do | samobójcze/100 t. | śmierć od własnej bomby | udane ucieczki | ticki do bezp. pola | decyzja [ms] | kopnięcia/grę | śmierci z fizyką |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Planner | 500 | 84.6% | 81.2% | 87.5% | 0.00 | 0.0% | 100.0% | 2.02 | 0.43 | 0.00 | 0.0% |
| MonteCarlo | 500 | 80.0% | 76.3% | 83.3% | 0.04 | 4.6% | 99.9% | 2.52 | 32.24 | 0.00 | 0.0% |
| Random | 600 | 11.7% | 9.3% | 14.5% | 7.26 | 87.3% | 52.2% | 3.12 | 0.01 | 0.00 | 0.0% |
| RandomSafe | 600 | 19.5% | 16.5% | 22.9% | 4.06 | 78.7% | 70.9% | 3.24 | 0.09 | 0.00 | 0.0% |

## E2: z fizyką: wyniki par (z perspektywy pierwszego bota w nazwie pary)

| para | gry | wygrane | remisy | porażki |
|---|---|---|---|---|
| Planner vs MonteCarlo | 100 | 9.0% | 50.0% | 41.0% |
| Random vs MonteCarlo | 200 | 0.0% | 0.0% | 100.0% |
| Random vs Planner | 200 | 0.5% | 1.0% | 98.5% |
| Random vs RandomSafe | 200 | 33.0% | 6.0% | 61.0% |
| RandomSafe vs MonteCarlo | 200 | 0.0% | 0.5% | 99.5% |
| RandomSafe vs Planner | 200 | 2.0% | 1.0% | 97.0% |

## E2: z fizyką: metryki botów (wszystkie gry)

| bot | gry | wygrane | CI od | CI do | samobójcze/100 t. | śmierć od własnej bomby | udane ucieczki | ticki do bezp. pola | decyzja [ms] | kopnięcia/grę | śmierci z fizyką |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Planner | 500 | 80.0% | 76.3% | 83.3% | 0.11 | 9.0% | 98.8% | 2.13 | 1.90 | 0.19 | 68.2% |
| MonteCarlo | 500 | 88.0% | 84.9% | 90.6% | 0.23 | 3.4% | 99.2% | 2.66 | 76.01 | 1.82 | 73.1% |
| Random | 600 | 11.2% | 8.9% | 13.9% | 6.97 | 86.7% | 49.9% | 3.29 | 0.02 | 0.91 | 54.8% |
| RandomSafe | 600 | 21.0% | 17.9% | 24.4% | 4.25 | 74.7% | 68.3% | 3.34 | 0.24 | 1.34 | 66.5% |

## E3: Planner (różne predykcje) przeciw Monte Carlo, fizyka włączona

| wariant | gry | wygrane | remisy | porażki | samobójcze/100 t. | śmierć od własnej bomby | udane ucieczki | śmierci z fizyką | decyzja [ms] |
|---|---|---|---|---|---|---|---|---|---|
| pełna | 40 | 12.5% | 47.5% | 40.0% | 0.13 | 30.0% | 98.8% | 63.2% | 2.06 |
| bez czasu | 40 | 5.0% | 27.5% | 67.5% | 0.58 | 2.5% | 90.8% | 73.5% | 2.56 |
| bez fizyki | 40 | 2.5% | 15.0% | 82.5% | 0.87 | 57.5% | 94.0% | 73.0% | 0.85 |

## E4: Monte Carlo (K, D) przeciw Plannerowi, bez fizyki

| wariant | gry | wygrane | remisy | porażki | samobójcze/100 t. | udane ucieczki | decyzja [ms] | max decyzja [ms] |
|---|---|---|---|---|---|---|---|---|
| K=10 D=4 | 20 | 0.0% | 90.0% | 10.0% | 0.03 | 99.8% | 8.46 | 48.88 |
| K=10 D=8 | 20 | 0.0% | 85.0% | 15.0% | 0.00 | 99.8% | 12.94 | 66.24 |
| K=10 D=12 | 20 | 5.0% | 75.0% | 20.0% | 0.00 | 99.8% | 17.93 | 111.57 |
| K=30 D=4 | 20 | 0.0% | 55.0% | 45.0% | 0.07 | 100.0% | 23.80 | 114.04 |
| K=30 D=8 | 20 | 0.0% | 90.0% | 10.0% | 0.00 | 100.0% | 39.83 | 180.06 |
| K=30 D=12 | 20 | 0.0% | 90.0% | 10.0% | 0.00 | 100.0% | 52.36 | 332.65 |
| K=100 D=4 | 20 | 5.0% | 60.0% | 35.0% | 0.00 | 100.0% | 77.46 | 452.61 |
| K=100 D=8 | 20 | 0.0% | 80.0% | 20.0% | 0.00 | 100.0% | 131.52 | 630.28 |
| K=100 D=12 | 20 | 0.0% | 85.0% | 15.0% | 0.00 | 100.0% | 182.19 | 682.44 |

## E5: ucieczka z 500 losowych sytuacji zagrożenia

| wariant | bot | sytuacje | przeżyte | do uniknięcia | przeżyte (do uniknięcia) | bez wyjścia | przeżyte bez wyjścia | ticki do bezp. pola |
|---|---|---|---|---|---|---|---|---|
| bez fizyki | MonteCarlo | 500 | 63.6% | 319 | 99.7% | 181 | 0 | 1.95 |
| bez fizyki | Planner | 500 | 63.8% | 319 | 100.0% | 181 | 0 | 1.74 |
| bez fizyki | Planner (bez czasu) | 500 | 22.2% | 319 | 34.8% | 181 | 0 | 1.00 |
| bez fizyki | Planner (bez fizyki) | 500 | 63.8% | 319 | 100.0% | 181 | 0 | 1.74 |
| bez fizyki | Random | 500 | 29.0% | 319 | 45.5% | 181 | 0 | 2.37 |
| bez fizyki | RandomSafe | 500 | 43.4% | 319 | 68.0% | 181 | 0 | 2.57 |
| z fizyką | MonteCarlo | 500 | 79.4% | 429 | 86.0% | 71 | 28 | 2.56 |
| z fizyką | Planner | 500 | 67.8% | 429 | 76.2% | 71 | 12 | 2.41 |
| z fizyką | Planner (bez czasu) | 500 | 17.6% | 429 | 20.0% | 71 | 2 | 1.48 |
| z fizyką | Planner (bez fizyki) | 500 | 66.0% | 429 | 72.3% | 71 | 20 | 2.33 |
| z fizyką | Random | 500 | 16.6% | 429 | 18.9% | 71 | 2 | 2.52 |
| z fizyką | RandomSafe | 500 | 35.6% | 429 | 39.4% | 71 | 9 | 3.12 |

