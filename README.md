# Bomberman AI

Projekt zawiera dwa silniki Bombermana, pięć botów o rozdzielonych rolach oraz klienta Godot. Python odpowiada za stan gry, fizykę, boty i ewaluację. Godot obsługuje interfejs i wizualizację, a z serwerem Pythona komunikuje się przez WebSocket.

## Koncepcja botów

| Bot | Sposób podejmowania decyzji | Rola i granice implementacji |
|---|---|---|
| `random` | Jednostajnie losuje legalną akcję. | Zwykły losowy baseline; nie ocenia zagrożeń ani celów. |
| `randomsafe` | Losuje ruchy i bomby, a przy zagrożeniu losuje bezpieczny ruch. | Ma też losowo zbierać i wykorzystywać ulepszenia. Obecna wersja nie używa losowo wszystkich zdobytych umiejętności. |
| `planner` | Deterministyczna ocena zagrożeń, celów, tras i ataku. | Jeden algorytm dla map, podłoży, wymiarów i konfiguracji graczy. Bez losowania w decyzji. |
| `montecarlo` | Losowe symulacje na kopiach stanu. | Docelowo adaptuje liczbę przypadków i głębokość do meczu oraz rozrzedza decyzje realtime. Obecnie używa stałych parametrów 64 rolloutów i głębokości 8. |
| `pure_ai` | Jeden wybrany model ResNet + GRU uczony PPO, w meczu decyzja przez argmax sieci. | Docelowo sam wybiera każde działanie, zna typy przeciwników i uczy się od losowych wag. Obecny runtime maskuje działania nielegalne, a obserwacja nie zawiera typu przeciwnika. |

Boty algorytmiczne widzą stan udostępniony przez silnik, w tym wymiary planszy, położenie graczy, bomby, przedmioty i podłoże. Pure AI dostaje publiczne informacje o mapie, liczbie i typie graczy, umiejętnościach oraz ulepszeniach, ale nie ich wewnętrzną logikę. Zawartość skrzyń pozostaje nieznana przed zniszczeniem. Wymagania i status implementacji są w [koncepcji projektu](docs/koncepcja.md) oraz [decyzjach projektowych](docs/decyzje_projektowe.md).

## Architektura

```text
bomberman/
├── engine/                 # klasyczny silnik turowy: stan, plansza, reguły i fizyka
├── ai/
│   ├── baselines.py        # Random i RandomSafe
│   ├── planner_bot.py      # Planner
│   ├── montecarlo_bot.py   # Monte Carlo
│   ├── danger.py           # wspólne przewidywanie zagrożeń dla kodu algorytmicznego
│   └── registry.py         # nazwy i tworzenie botów
├── realtime/
│   ├── engine.py           # silnik czasu rzeczywistego 60 Hz
│   ├── bots.py             # adapter botów kratkowych do ruchu ciągłego
│   ├── obs_rt.py           # surowa obserwacja Pure AI bez maski akcji
│   ├── nn_ppo.py           # model i komponenty treningu PPO
│   ├── nn_model.py         # inferencja NumPy
│   ├── train_ppo.py        # trening od losowych wag
│   ├── vec_env_rt.py       # środowiska równoległe i sparingi
│   └── weights_gate.py     # ewaluacja i bramka awansu wag
├── experiments/            # benchmarki, metryki i analiza
├── server.py               # WebSocket dla Godota
└── match.py                # składanie meczu i telemetria
configs/                    # konfiguracje gry, treningu i eksperymentów
models/rt_pure_ai/          # aktywne wagi, referencje i biegi treningowe
results/                    # wyniki bieżące i archiwalne
godot/                      # menu, gra i prezentacja wyników
docs/                       # zasady, protokół, koncepcja treningu i decyzje
tests/                      # testy silnika, botów i integracji
```

`engine.rules.step()` jest źródłem prawdy dla klasycznej gry. Silnik realtime przechowuje ciągłe pozycje i aktualizuje fizykę 60 razy na sekundę. Planner i Monte Carlo korzystają z `BotDriver`, który przekłada decyzje kratkowe na sterowanie ciągłe. Pure AI ma osobny adapter i nie korzysta z `BotDriver`.

## Uruchomienie

```bash
python -m bomberman play --p1 planner --p2 montecarlo --delay 0.1
python -m bomberman play --p1 random --p2 randomsafe --stats
python -m bomberman serve
```

Trening Pure AI wymaga zależności z `requirements-train.txt`:

```bash
python -m bomberman train --realtime --config-json configs/train_ppo_rt.json
```

## Pure AI i stan wag

Aktualny kod treningu używa 25 kanałów mapy 15×15, 92 skalarów i pełnych 11 wyjść bez maski legalności. Skalary obejmują liczbę graczy, stałe miejsce oraz kategorię każdego przeciwnika. Plik aktywny pochodzi ze starszego formatu: v10a używa 59 skalarów, a v10b 68 i oba treningi używały maski. Stare wagi mogą być wczytane dla ciągłości, lecz nie wykorzystują nowych cech przeciwnika i nie były uczone z nielegalnymi akcjami jako doświadczeniem; zgodny Pure AI wymaga nowego treningu od losowych wag.

Trening v10b (25 mln kroków) wznowiono z v10a i nie przeszedł bramki `heldout_v3`. Wyniki v10b są w `results/eval_v3_v10b_vs_v7.json`. Automatyczny awans jest wyłączony; wybór modelu produkcyjnego pozostaje do późniejszego pełnego benchmarku.

Nowego kandydata można ocenić przez `bomberman.realtime.weights_gate`, ale automatyczny i ręczny awans są wstrzymane do czasu zdefiniowania pełnego benchmarku. Dokładny opis treningu jest w [docs/pure_ai_training.md](docs/pure_ai_training.md).

## Silniki i dokumentacja

Silnik klasyczny (`bomberman/engine`) wykonuje jedną akcję na tick. Silnik realtime (`bomberman/realtime`) działa przy 60 Hz, z ruchem ciągłym, podłożami i ulepszeniami. W obu silnikach gracze mogą zajmować to samo pole; blokują ich ściany, skrzynie, przeszkody właściwe dla trybu oraz bomby zgodnie z regułami silnika.

- [Zasady i fizyka](docs/zasady.md)
- [Protokół Python–Godot](docs/protokol.md)
- [Pure AI i trening PPO](docs/pure_ai_training.md)
- [Decyzje wymagające uzgodnienia](docs/decyzje_projektowe.md)

Wyniki w `results/` pochodzą z różnych wersji implementacji i protokołów. Porównania są miarodajne tylko wtedy, gdy zgadzają się warunki, przeciwnicy, konfiguracja i wersja kodu. [Audyt techniczny](Audyt%20Techniczny%20Bomberman%20AI.md) opisuje historyczny stan v6, a nie aktualny stan kodu.
