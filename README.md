# Bomberman AI

Dwa boty grają w Bombermana na małej siatce i przewidują, które pola i kiedy staną się niebezpieczne.

- **Planner** (Bot A) planuje bezpieczne ścieżki przeszukiwaniem wszerz po stanach (pole, tick).
- **MonteCarlo** (Bot B) wybiera akcję na podstawie krótkich losowych symulacji dalszej gry.
- **Random** i **RandomSafe** to boty bazowe do porównań.

Rozszerzenia:

- **fizyka**: kopanie i ślizg bomb z tarciem, zderzenia z restytucją i zachowaniem pędu, odrzut po wybuchu, ruchome przeszkody;
- **silnik gry Godot 4**: gra na żywo (także człowiek kontra bot), nakładki pokazujące przewidywania AI, powtórki, ekran wyników i turniej na żywo.

Cała logika gry, fizyka, boty i eksperymenty są w Pythonie. Godot tylko rysuje stan i wysyła wejście gracza przez WebSocket.

Dokumenty: [zasady gry i fizyki](docs/zasady.md), [protokół Python ↔ Godot](docs/protokol.md), [sprawozdanie](report/sprawozdanie.md), [prezentacja](report/prezentacja.md).

## Wymagania

| Narzędzie | Wersja | Do czego |
|---|---|---|
| Python | 3.12 | silnik, boty, eksperymenty, serwer |
| Godot | 4.7.2 Standard (nie .NET) | wizualizacja i gra na żywo (opcjonalnie) |
| pandoc + xelatex | dowolna aktualna | tylko do zbudowania PDF ze sprawozdania |

Biblioteki Pythona (`requirements.txt`, wersje przypięte): `websockets`, `pandas`, `matplotlib`, `pytest`.
Rdzeń gry i boty korzystają tylko z biblioteki standardowej.
Nie trzeba pobierać żadnych danych: wszystkie gry i sytuacje testowe generuje symulator z seedów zapisanych w `configs/experiments/`.

## Instalacja od zera

### Windows (PowerShell)

1. Zainstaluj Pythona 3.12 z [python.org](https://www.python.org/downloads/) (zaznacz „Add python.exe to PATH”).
2. Pobierz Godot 4.7.2 Standard z [godotengine.org](https://godotengine.org/download/archive/4.7.2-stable/) i rozpakuj (to jeden plik exe, bez instalacji).
3. W PowerShellu:

```powershell
git clone https://github.com/SzymonLabedziewski/bomberman-ai.git
cd bomberman-ai
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m pytest
```

Jeśli PowerShell nie pozwala aktywować środowiska, wykonaj raz
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` i spróbuj ponownie.

### Linux, macOS albo WSL

```bash
git clone https://github.com/SzymonLabedziewski/bomberman-ai.git
cd bomberman-ai
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m pytest
```

Testy (ponad 90) trwają kilka sekund. Sprawdzają zasady gry, fizykę (wzory na drogę hamowania, zachowanie pędu
i energii, odbicia, odrzut), przewidywanie zagrożeń, boty, metryki i serwer.

## Uruchomienie

### Gra w terminalu (bez Godota)

```powershell
python -m bomberman play --p1 planner --p2 montecarlo --delay 0.2
python -m bomberman play --p1 planner --p2 montecarlo --physics --seed 3 --save-replay
```

- Boty: `random`, `randomsafe`, `planner`, `planner_static` (bez uwzględniania czasu), `planner_nophysics` (predykcja bez fizyki), `montecarlo`.
- Fizyka: `--physics` włącza wszystko, a `--kick`, `--knockback` i `--obstacles` pojedyncze elementy.
- `--save-replay [PLIK]` zapisuje powtórkę do odtworzenia w Godocie (domyślnie w `results/replays/`).

### Gra w Godocie

1. Uruchom serwer i zostaw otwarte okno terminala:

   ```powershell
   python -m bomberman serve
   ```

2. Otwórz Godota, wybierz **Import**, wskaż `godot/project.godot` i uruchom projekt klawiszem **F5**.
   Za pierwszym razem Godot importuje pliki (kilka sekund).
3. W menu wybierz graczy (człowiek albo bot), ziarno planszy, prędkość i elementy fizyki, a potem kliknij **Start**.

Bez serwera działa odtwarzanie powtórek (przykładowa powtórka jest w `godot/mock/replay.json`) i ekran wyników
czytający `results/summary.json`.

Sterowanie:

| Klawisz | Działanie |
|---|---|
| strzałki albo WSAD, spacja | ruch i bomba (jeden człowiek) |
| A: WSAD + spacja, B: strzałki + Enter | dwóch ludzi przy jednej klawiaturze |
| P (albo spacja, gdy nie gra człowiek) | pauza |
| N albo `.` | jeden tick do przodu; w powtórce także strzałki w lewo i w prawo |
| `+` / `-` | prędkość |
| 1 / 2 | nakładki: mapa zagrożeń (za ile ticków pole będzie w ogniu) i plany Plannera |
| Esc | powrót do menu |

Panel z prawej strony pokazuje akcję i tryb każdego bota (np. ucieczka, atak, podchodzenie) oraz oceny akcji Monte Carlo.

Ekran **Wyniki eksperymentów i turniej** pokazuje wykresy z `results/summary.json` (z przedziałami ufności)
i pozwala uruchomić na serwerze turniej dwóch botów z podglądem wyników na żywo.

Godot można też uruchomić z argumentami (po `--`), np. do demo albo testów bez okna:

```powershell
godot --path godot -- --live=human,planner --physics --tps=6
godot --path godot -- --replay=../results/replays/planner_vs_montecarlo_seed3_fizyka.json
godot --path godot -- --results --chart=E1_E2_winrate
godot --headless --path godot -- --live=planner,montecarlo --tps=30 --autoquit
```

## Odtworzenie wyników

Jedno polecenie uruchamia wszystkie eksperymenty E1–E5, liczy statystyki, rysuje wykresy i zapisuje powtórki demonstracyjne:

```powershell
python -m bomberman reproduce
```

- Czas: około 25 minut na 4 wątkach (laptop z Intel Core i7-6600U). Liczbę procesów zmienia `--workers N`.
- `python -m bomberman reproduce --quick` robi to samo na 10% gier (około 2,5 minuty) i zapisuje wyniki w `results/quick/`.
- Wyniki trafiają do `results/`:
  - `E1.csv` … `E5.csv` (jeden wiersz na gracza w grze albo na sytuację testową) i `E*.meta.json` (konfiguracja i czas);
  - `plots/*.png` (wykresy do sprawozdania);
  - `tables.md` (tabele do sprawozdania);
  - `summary.json` (dane dla ekranu wyników w Godocie);
  - `replays/` (powtórki demonstracyjne).
- Pojedynczy eksperyment i sama analiza:

  ```powershell
  python -m bomberman experiment configs/experiments/E3.json --workers 4 --scale 0.5 --out results/tmp
  python -m bomberman analyze --out results/tmp
  ```

Seedy są zapisane w konfiguracjach, a symulacja jest deterministyczna, więc wyniki (poza czasem decyzji) są
powtarzalne co do gry. Czas decyzji zależy od komputera i od liczby równolegle działających procesów.

| Eksperyment | Co sprawdza |
|---|---|
| E1 | turniej każdy z każdym bez fizyki (200 gier na parę, 100 dla Planner vs MonteCarlo) |
| E2 | ten sam turniej z pełną fizyką |
| E3 | wersje predykcji Plannera (pełna, bez czasu, bez fizyki) przeciw Monte Carlo, z fizyką |
| E4 | Monte Carlo z K ∈ {10, 30, 100} symulacjami i głębokością D ∈ {4, 8, 12} przeciw Plannerowi |
| E5 | ucieczka z 500 losowych sytuacji zagrożenia, bez fizyki i z fizyką |

## Konfiguracja

- `configs/default.json`: rozmiar planszy, zapalnik, promień wybuchu, limit ticków i wszystkie parametry fizyki
  (prędkość kopnięcia, tarcie, restytucja, masy, impuls odrzutu, prędkość przeszkód).
- `configs/experiments/E*.json`: boty, liczba gier, seedy i warianty każdego eksperymentu.
- Inny plik konfiguracji gry: `python -m bomberman play --config moja.json`.

## Struktura repozytorium

```text
bomberman/
  __main__.py      CLI: play | serve | experiment | analyze | reproduce
  engine/          stan gry, plansza z seeda, zasady (step), fizyka, zapis do JSON, podgląd ASCII
  ai/              predykcja zagrożeń i BFS ucieczki (danger.py), Planner, Monte Carlo, boty bazowe
  experiments/     zadania i równoległe uruchamianie, metryki, scenariusze ucieczki, analiza
  server.py        serwer WebSocket dla Godota
  match.py         wspólne nagrywanie gier i dane dla nakładek
configs/           default.json i konfiguracje eksperymentów
tests/             testy pytest
godot/             projekt Godota: scenes/ (Menu, Game, Results), scripts/, mock/replay.json
results/           wyniki eksperymentów, wykresy, summary.json, powtórki
docs/              zasady gry i fizyki, protokół
report/            sprawozdanie i prezentacja
```

## Sprawozdanie i prezentacja w PDF

Gotowe pliki to `report/sprawozdanie.pdf` i `report/prezentacja.pdf`. Po zmianie tekstu albo wyników
(wymaga pandoc, xelatex i fontów DejaVu; na Windows najprościej w WSL):

```bash
cd report
pandoc sprawozdanie.md -o sprawozdanie.pdf --pdf-engine=xelatex --resource-path=.:..
pandoc prezentacja.md -t beamer -o prezentacja.pdf --pdf-engine=xelatex --resource-path=.:..
python rysunki/architektura.py   # tylko po zmianie rysunku architektury
```

## Praca zespołowa

- Dostęp do repozytorium dla współpracownika (właściciel repozytorium, GitHub CLI):
  `gh api -X PUT repos/SzymonLabedziewski/bomberman-ai/collaborators/LOGIN -f permission=push`.
- Każda zmiana na osobnej gałęzi `feature/...` i przez Pull Request; scalamy po przejściu `python -m pytest`.
- Pliki `*.gd.uid` w `godot/scripts/` należą do repozytorium (Godot zapisuje w nich identyfikatory skryptów).
  Folder `godot/.godot/` to cache importu i jest ignorowany.
- Zmiana zasad gry wymaga zmiany `docs/zasady.md` i testów.

## Rozwiązywanie problemów

- **Menu Godota pokazuje „brak połączenia”**: serwer nie działa albo port 8765 jest zajęty
  (`python -m bomberman serve --port 8766` wymaga tej samej zmiany w `godot/scripts/net.gd`).
- **`py -3.12` nie działa**: Python 3.12 nie jest zainstalowany albo nie ma go w PATH; sprawdź `py -0`.
- **Eksperymenty trwają za długo**: użyj `--quick` albo `--scale 0.25`, ewentualnie mniejszej liczby gier w `configs/experiments/`.
