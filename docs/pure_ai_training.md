# Pure AI: obserwacja, uczenie i wagi

Pure AI jest jednym modelem ResNet + GRU uczonym PPO. Runtime wykonuje wyłącznie inferencję modelu i przekazuje wybraną akcję do silnika. Nie używa Plannera, Monte Carlo, BFS, mapy zagrożeń, maski legalności ani ręcznego ograniczenia wyboru.

## Kontrakt obserwacji i akcji

`bomberman/realtime/obs_rt.py` zwraca 25 kanałów przestrzennych na mapie 15×15 oraz 93 skalary. Sieć ma 11 wyjść: STAY, cztery kierunki, BOMB, THROW i cztery kombinacje BOMB + kierunek. Sterownik i PPO wybierają bez maski. Jeżeli gracz próbuje wejść w ścianę albo użyć niedostępnej akcji, skutek wynika z mechaniki silnika.

Obserwacja zawiera publiczne fakty: liczbę graczy, układ i rozmiar planszy, położenia graczy, bomby, ogień, podłoże, widoczne ulepszenia, statystyki i umiejętności graczy oraz ustawienia puli nagród. Dla każdego z trzech miejsc przeciwników ma stabilny numer miejsca oraz jedną kategorię: `human`, `planner`, `montecarlo`, `random`, `randomsafe` lub `pure_ai`. Sloty przeciwników są uporządkowane według miejsca, nie odległości. Nie są przekazywane wagi, wewnętrzna architektura ani ukryte skrzynie.

Historyczne skalarne pozycje 6 i 8 pozostają zerowe. Nie ujawniają, czy BOMB albo THROW można obecnie wykonać. Statystyki takie jak posiadane bomby, zasięg, umiejętność rzutu i położenie aktywnej bomby pozostają widoczne jako fakty stanu.

## Trening

Konfiguracja `configs/train_ppo_rt.json` wskazuje świeży bieg `scratch_v1_25m`, ma puste `resume` i wyłączone `auto_promote`. Bez `--resume` model powstaje z losowych wag. Trening używa self-play oraz losowanych sparingów z RandomSafe, Plannerem i Monte Carlo. Nie używa Random ani człowieka jako wymaganych przeciwników. Checkpointy Pure AI mogą być sparingpartnerami w lidze; model nie kopiuje ich akcji ani nie dostaje ich architektury. W slotach nielustrzanych trening stosuje ponadto losowe maskowanie etykiety kategorii przeciwnika (*role dropout* do `human` lub `random`), aby zapobiec wejściom spoza rozkładu i wymusić reakcję na widoczne zachowanie.

```bash
python -m bomberman train --config-json configs/train_ppo_rt.json
```

Kontynuację zgodnego biegu można uruchomić przez wskazanie `--resume`. Checkpoint o innych wymiarach wejść lub wyjść zostanie odrzucony. Po zmianie obserwacji z maską na surowe 93 skalary należy rozpocząć nowy bieg bez `--resume`; wznowienie v10a/v10b nie spełnia wymogu uczenia od podstaw w nowym formacie.

## Wagi i wybór modelu

v10b osiągnął 25 mln kroków, ale wznowiono go z v10a, a jego `latest` i `best` nie przeszły bramki `heldout_v3`. Wagi v10a/v10b były trenowane z maską i mają odpowiednio 59 oraz 68 skalarów. Bieżący `models/rt_pure_ai/pure_ai_rt.npz` to v10a: zawiera 24 kanały i 59 skalarów, bez metadanych kontraktu. Domyślnie loader odrzuca wagi historyczne (`allow_legacy=False`), więc standardowe wejścia gry — `play`, `serve` i `RealtimeMatch` — nie uruchomią na nich Pure AI. API loadera i botów pozwala na jawne `allow_legacy=True`, a dedykowane narzędzia benchmarku/bramki mają flagi `--allow-legacy`; używaj tego wyłącznie do ewaluacji archiwalnej. Prefiks może być użyty do inferencji, ale nie dostarcza nowych cech miejsc i kategorii przeciwników, ani nie czyni modelu wytrenowanym bez maski. Nie są zgodnym modelem do oceny nowej implementacji.

Nowe checkpointy mają 93 skalary i są trenowane bez maski. `best` w katalogu biegu może służyć jako checkpoint treningowy, ale nie jest automatycznie modelem produkcyjnym. Automatyczny awans jest wyłączony. Wybór jednej aktywnej polityki zostaje odłożony do pełnego benchmarku, dla którego użytkownik później określi scenariusze, zestawy przeciwników i metryki.

## Wydajność Monte Carlo

Realtime Monte Carlo rozkłada decyzje na zdarzenia i odstępy czasu przez `BotDriver`. Każda decyzja ma adaptacyjny limit symulowanych kroków, zależny od rozmiaru mapy, liczby żywych graczy, bomb i umiejętności; w ramach limitu wybiera głębokość oraz liczbę rolloutów. Limit kodu jest punktem startowym, nie pomiarem zużycia CPU. Zgodność z celem 60 Hz na dwurdzeniowym laptopie trzeba później sprawdzić w pomiarach CPU i temperatury na sprzęcie reprezentatywnym.
