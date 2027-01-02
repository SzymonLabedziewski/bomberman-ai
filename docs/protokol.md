# Protokół Python ↔ Godot

Serwer (`python -m bomberman serve`) domyślnie nasłuchuje tylko lokalnie na `ws://127.0.0.1:8765`.
`python -m bomberman serve --network` włącza nasłuch na wszystkich interfejsach (`0.0.0.0`).
Serwer akceptuje Origin bez nagłówka albo z `localhost`/`127.0.0.1` i obsługuje maksymalnie 8 równoczesnych
połączeń. Tryb sieciowy nie ma uwierzytelniania — używaj go wyłącznie w zaufanej sieci; klient Godot może
wskazać adres serwera przez zmienną środowiskową `BOMBERMAN_SERVER=ws://<adres>:8765`.
Uruchomienie serwera nie modyfikuje plików źródłowych projektu Godot.
Każda wiadomość to jeden obiekt JSON wysłany jako ramka tekstowa WebSocket.
Godot nie liczy logiki gry: wysyła polecenia i wejście gracza, a rysuje stany przysłane przez Pythona.
W obu silnikach pozycja innego gracza nie jest przeszkodą dla ruchu; dwóch graczy może zajmować to samo pole.
Przeszkodami pozostają elementy danego silnika, w tym bomby i geometria planszy.

## Godot → Python

| `type` | Pola | Znaczenie |
|---|---|---|
| `start` | `players` (lista 2–4 nazw botów/`human`; max 2× `human`) albo legacy `p1`/`p2`, `engine` (`classic` lub `realtime`), `physics` (bool albo obiekt z flagami `kick`, `knockback`, `moving_obstacles`), `seed`, `tps`; opcjonalnie `width`, `height` (7–15, nieparzyste), `box_density` (0–1), `bomb_timer`, `bomb_radius` (promień < czas), `custom_grid` (lista wierszy ze startami `A`–`D`); dla realtime także: `floor`, `custom_floor`, `match_seconds`, `powerups` | nowa gra na żywo (FFA) |
| `preview_board` | `seed`, opcjonalnie `width`, `height`, `n_players` (2–4), `floor` (`grass`, `ice`, `sand`, `mixed`) | żądanie podglądu wygenerowanej planszy |
| `input` | `action` (`UP`, `DOWN`, `LEFT`, `RIGHT`, `STAY`, `BOMB`), opcjonalnie `player` | wejście gracza; ruch trwa, dopóki klient nie wyśle `STAY`, `BOMB` działa raz |
| `control` | `cmd`: `pause`, `resume`, `step`, `speed` (z `value` = ticki na sekundę), `stop` | sterowanie grą; `step` i `speed` dotyczą tylko trybu klasycznego |
| `get_results` | – | prośba o `results/summary.json` |
| `list_replays` | – | lista zapisanych powtórek z `results/replays/` |
| `get_replay` | `name` (nazwa pliku `.json`, maks. 16 MiB) | pełna powtórka |
| `tournament` | `p1`, `p2`, `games`, `seed`, `engine` (`classic` lub `realtime`); opcjonalne ustawienia klasyczne `physics`, `width`, `height`, `box_density`, `bomb_timer`, `bomb_radius`; dla realtime `width`, `height`, `box_density`, `bomb_timer`, `bomb_radius`, `floor`, `match_seconds`, `powerups` | turniej bez rysowania gier |

Klient może zmieniać tylko boolowskie flagi `kick`, `knockback` i `moving_obstacles` w `physics`.
Parametry liczbowe fizyki oraz `enforce_safe_bomb_limit` są konfigurowane lokalnie i nie mogą być nadpisane
wiadomością WebSocket; wysłanie `enforce_safe_bomb_limit` przez klienta zwraca `error`.

## Python → Godot

| `type` | Pola | Znaczenie |
|---|---|---|
| `hello` | `bots`, `version`, `labels`, `families` | po połączeniu: nazwy botów, ich czytelne etykiety i rodziny |
| `state` | patrz niżej | stan po każdym ticku |
| `game_over` | `winner`, `ticks`, `stats` | koniec gry na żywo |
| `results` | `summary` (obiekt albo `null`) | zawartość `summary.json` |
| `preview_board` | `grid`, `floor` (każde lista H wierszy po W znaków), `box_count`, `seed`, `width`, `height` | podgląd wygenerowanej planszy i podłoża |
| `replays` | `items` (lista nazw) | lista powtórek |
| `replay` | `name`, `data` | powtórka: `{"meta": {...}, "frames": [state, ...]}` |
| `tournament_progress` | `done`, `total`, `stats` (`names`, `wins`, `draws`, `avg_ticks`, `engine`, `out_of_domain`) | postęp turnieju |
| `error` | `message` | błąd polecenia |

## Wiadomość `state`

```json
{
  "type": "state", "tick": 17, "width": 9, "height": 9,
  "grid": ["#########", "#..+.+..#", "..."],
  "players": [{"id": 0, "x": 1.0, "y": 3.0, "vx": 0.0, "vy": 0.0, "alive": true, "stunned": false, "kind": "planner", "name": "Planner", "knocked_tick": -1000}],
  "bombs": [{"id": 4, "x": 4.6, "y": 1.0, "vx": 0.9, "vy": 0.0, "timer": 2, "owner": 1, "radius": 2, "moved": true}],
  "obstacles": [{"id": 0, "x": 4.5, "y": 3.0, "vx": 0.5, "vy": 0.0, "cells": [[4, 3], [5, 3]]}],
  "flames": [[3, 1], [4, 1]],
  "flame_timers": {"3,1": 1, "4,1": 1},
  "events": [{"type": "kick", "x": 4, "y": 1, "player": 1}],
  "done": false, "winner": null,
  "debug": {
    "danger": {"4,1": 2, "5,1": 2},
    "plans": {"0": [[1, 3], [1, 4]]},
    "values": {"1": {"STAY": 0.1, "BOMB": -0.4}},
    "modes": {"0": "escape"}, "families": {}, "compute": {},
    "rationales": {}, "actions": {"0": "RIGHT"}
  }
}
```

- Pełny `state` ma klucze `type`, `tick`, `width`, `height`, `grid`, `players`, `bombs`, `obstacles`,
  `flames`, `flame_timers`, `events`, `done`, `winner`, `debug` (oraz opcjonalnie `flame_info`, `next_bomb_id` i `floor`, gdy są potrzebne do bezstratnego odtworzenia stanu).
- `grid` jest listą H wierszy po W znaków: `#` ściana, `+` skrzynia, `.` wolne pole.
- Gracz zawiera `id`, pozycję i prędkość (`x`, `y`, `vx`, `vy`), `alive`, `stunned`, `kind`, `name`,
  `knocked_tick`; pola indywidualnych ulepszeń mogą być pominięte, gdy nie są ustawione.
- Bomba zawiera `id`, pozycję i prędkość, `timer`, `owner`, `radius`, `moved`; przeszkoda zawiera `id`,
  pozycję i prędkość oraz `cells` jako listę współrzędnych `[x, y]`.
- `flames` to lista `[x, y]`, a `flame_timers` mapuje klucz `"x,y"` na liczbę ticków ognia.
- `debug` zawiera `danger`, `plans`, `values`, `modes`, `families`, `compute`, `rationales`;
  `actions` jest dołączane, gdy w stanie są akcje botów.
- Gracze mogą mieć takie same `x`, `y` lub pole w `players`; współdzielenie pola nie jest błędem protokołu.
- `danger`: pole `"x,y"` → za ile ticków będzie w nim ogień (predykcja `predict()`).
- `plans`: zaplanowana ścieżka Bota A (kolejne pola, jedno na tick).
- `values`: średnie oceny akcji Bota B z symulacji Monte Carlo.
- Typy zdarzeń w `events`: `bomb`, `kick`, `explosion`, `box`, `knock`, `push`, `collision`, `death`.
  `collision` ma pozycję ciała w chwili kontaktu (`x`, `y` mogą być ułamkowe), `with`
  (`static`, `body`, `obstacle`) oraz `bomb` albo `player`.

## Tryb czasu rzeczywistego (`engine: "realtime"`)

`start` z `"engine": "realtime"` (domyślnie w Godocie) uruchamia silnik 60 Hz. Dodatkowe pola `start`:
`floor` (`grass`, `ice`, `sand`, `mixed`), `custom_floor` (lista wierszy znaków `g`/`i`/`s`, ten sam rozmiar co plansza),
`match_seconds` (dodatnia, skończona liczba), `powerups` (bool albo obiekt, np.
`{"enabled": true, "rate": 0.3, "kinds": ["kick", ...]}`; `kinds` musi być listą nazw nagród).
`tps` jest ignorowane, a globalne flagi `kick`, `knockback` i `moving_obstacles` są wyłączone w realtime.
`preview_board` przyjmuje `floor` i odsyła `floor` także jako listę H wierszy po W znaków, zgodnie z `grid`.
Wartości niefinitywne są odrzucane zarówno w konfiguracji, jak i przy serializacji odpowiedzi JSON.
`speed.value` oraz `tps` w `start` trybu klasycznego muszą być liczbami skończonymi; `speed` i `step`
nie są obsługiwane w trybie realtime. `stop` kończy bieżącą grę i czyści stan trybu realtime.
Jeśli aktywna pula nagród zawiera `fire_up`, gracze zaczynają z promieniem 1; bez niego wybrany promień jest
ograniczony do 1 albo 2. W CSV eksperymentów `bomb_radius` to promień efektywny, a `configured_bomb_radius`
zachowuje wartość zadaną w konfiguracji.

Wiadomości Godot → Python:

| `type` | Pola | Znaczenie |
|---|---|---|
| `input_state` | `dirs` (lista `UP/DOWN/LEFT/RIGHT`, od najstarszego do najnowszego), `actions` (zdarzenia `BOMB`, `THROW`) | pełny stan klawiszy; wysyłany przy każdej zmianie, akcje są buforowane 0,15 s. Stary `input` nadal działa |
| `control` | `cmd`: `pause`, `resume`, `overlays` (z `danger`, `plans`) | nakładki debugu liczone tylko na żądanie |

Wiadomości Python → Godot (do 60 na sekundę):

| `type` | Pola | Znaczenie |
|---|---|---|
| `map` | `grid`, `floor`, `width`, `height` | statyczna warstwa planszy, raz na początku |
| `map_delta` | `cells` (`[x, y, znak]`) | zmiana pól (zniszczona skrzynia), przed snapshotem z tym zdarzeniem |
| `snapshot` | `t`, `tick`, `time_left`, `players`, `bombs`, `obstacles`, `flames`, `items`, `events`, `done`, `winner`, opcjonalnie `debug` | stan do interpolacji |
| `game_over` | `winner`, `ticks`, `stats` (`names`, `seed`, `compute_totals`); realtime dodaje `time` | koniec gry (powtórka zapisuje się jako `live_..._rt.json`, 20 klatek/s) |

W `snapshot` gracz ma `x`, `y` (ułamkowe), `vx`, `vy`, `face`, `stats` (`bombs`, `radius`, `speed`, `kick`, `throw`),
bomba ma `fuse` (sekundy) i `fly` (lot), a `items` to `{id, kind, x, y}`. Dodatkowe zdarzenia: `pickup`, `item_spawn`,
`item_burn`, `throw`, `land`. Klient interpoluje pozycje między dwoma ostatnimi snapshotami, a wejście wysyła
z zdarzeń klawiatury, nie z pętli ticków.

Pozycje graczy w realtime mogą się pokrywać. Pole zajęte przez gracza nie blokuje ruchu drugiego gracza ani
postawienia przez niego bomby; bomba nadal blokuje ruch zgodnie z jej stanem ghost i regułami silnika.
