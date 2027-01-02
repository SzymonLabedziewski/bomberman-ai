# Bomberman AI

Projekt zawiera dwa silniki Bombermana, pięć botów o rozdzielonych rolach oraz klienta Godot. Python odpowiada za stan gry, fizykę, boty i ewaluację. Godot obsługuje interfejs i wizualizację, a z serwerem Pythona komunikuje się przez WebSocket.

## Koncepcja botów

| Bot | Sposób podejmowania decyzji | Rola i granice implementacji |
|---|---|---|
| `random` | Jednostajnie losuje legalną akcję. | Zwykły losowy baseline; nie ocenia zagrożeń ani celów. |
| `randomsafe` | Losuje ruchy i bomby, a przy zagrożeniu losuje bezpieczny ruch. | Losowo zbiera ulepszenia i używa dostępnego rzutu; bez planowania tras ani ataku. |
| `planner` | Deterministyczna ocena zagrożeń, celów, tras i ataku. | Jeden algorytm dla map, podłoży, wymiarów i konfiguracji graczy. Bez losowania w decyzji. |
| `montecarlo` | Losowe symulacje na kopiach stanu z UCB1 w korzeniu. | Adaptuje budżet rolloutów i głębokości do stanu meczu; w realtime rozrzedza decyzje przez `BotDriver`. |
| `pure_ai` | Jeden wybrany model ResNet + GRU uczony PPO, w meczu decyzja przez argmax sieci. | Wybiera spośród 11 wyjść bez maski legalności; widzi 25 kanałów i 93 skalary (w tym miejsca i typy rywali). |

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

Python 3.11 lub nowszy jest wymagany. Zależności runtime są wystarczające do gry, CLI i serwera;
analiza i testy są osobnymi dodatkami:

```bash
python -m pip install -r requirements.txt
# analiza danych i wykresy
python -m pip install -r requirements-analysis.txt
# pełne środowisko testowe (w tym analiza)
python -m pip install -r requirements-dev.txt
```

```bash
python -m bomberman play --p1 planner --p2 montecarlo --delay 0.1
python -m bomberman play --p1 random --p2 randomsafe --stats
python -m bomberman serve
```

Trening Pure AI wymaga zależności z `requirements-train.txt` (oprócz runtime):

```bash
python -m bomberman train --config-json configs/train_ppo_rt.json
```

## Pure AI i stan wag

Aktualny kod treningu używa 25 kanałów mapy 15×15, 93 skalarów i pełnych 11 wyjść bez maski legalności. Skalary obejmują liczbę graczy, stałe miejsce oraz kategorię każdego przeciwnika. Plik `models/rt_pure_ai/pure_ai_rt.npz` jest historycznym v10a: ma 24 kanały, 59 skalarów i nie zawiera metadanych aktualnego kontraktu. v10b miał 68 skalarów; oba formaty trenowano z maską legalności. Domyślne punkty wejścia gry (CLI i WebSocket) nie udostępniają opt-in dla starych wag, więc nie uruchomią tego pliku. Jawne `allow_legacy=True` jest trybem archiwalnym dostępnym przez API loadera/bota i narzędzia ewaluacyjne; nie czyni modelu zgodnym z aktualnym treningiem. Zgodny Pure AI wymaga nowego treningu od losowych wag.

Trening v10b (25 mln kroków) wznowiono z v10a i nie przeszedł bramki `heldout_v3`. Wyniki v10b są w `results/eval_v3_v10b_vs_v7.json`. Automatyczny awans jest wyłączony; wybór modelu produkcyjnego pozostaje do późniejszego pełnego benchmarku.

Nowego kandydata można ocenić przez `bomberman.realtime.weights_gate`, ale automatyczny i ręczny awans są wstrzymane do czasu zdefiniowania pełnego benchmarku. Dokładny opis treningu jest w [docs/pure_ai_training.md](docs/pure_ai_training.md).

## Silniki i dokumentacja

Silnik klasyczny (`bomberman/engine`) wykonuje jedną akcję na tick. Silnik realtime (`bomberman/realtime`) działa przy 60 Hz, z ruchem ciągłym, podłożami i ulepszeniami. W obu silnikach gracze mogą zajmować to samo pole; blokują ich ściany, skrzynie, przeszkody właściwe dla trybu oraz bomby zgodnie z regułami silnika.

- [Zasady i fizyka](docs/zasady.md)
- [Protokół Python–Godot](docs/protokol.md)
- [Pure AI i trening PPO](docs/pure_ai_training.md)
- [Decyzje wymagające uzgodnienia](docs/decyzje_projektowe.md)

Wyniki w `results/` pochodzą z różnych wersji implementacji i protokołów. Porównania są miarodajne tylko wtedy, gdy zgadzają się warunki, przeciwnicy, konfiguracja i wersja kodu.
