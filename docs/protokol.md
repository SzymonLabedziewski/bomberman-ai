# Protokół Python ↔ Godot

Serwer (`python -m bomberman serve`) nasłuchuje na `ws://127.0.0.1:8765`.
Każda wiadomość to jeden obiekt JSON wysłany jako ramka tekstowa WebSocket.
Godot nie liczy logiki gry: wysyła polecenia i wejście gracza, a rysuje stany przysłane przez Pythona.
W obu silnikach pozycja innego gracza nie jest przeszkodą dla ruchu; dwóch graczy może zajmować to samo pole.
Przeszkodami pozostają elementy danego silnika, w tym bomby i geometria planszy.

## Godot → Python

| `type` | Pola | Znaczenie |
|---|---|---|
| `start` | `players` (lista 2–4 nazw botów/`human`; max 2× `human`) albo legacy `p1`/`p2`, `physics` (bool albo obiekt z flagami `kick`, `knockback`, `moving_obstacles`), `seed`, `tps`, opcjonalnie: `width`, `height` (7–15, nieparzyste), `bomb_timer`, `bomb_radius` (promień < czas), `custom_grid` (lista wierszy ze startami `A`–`D`) | nowa gra na żywo (FFA) |
| `preview_board` | `seed`, opcjonalnie `width`, `height`, `n_players` (2–4) | żądanie podglądu wygenerowanej planszy |
| `input` | `action` (`UP`, `DOWN`, `LEFT`, `RIGHT`, `STAY`, `BOMB`), opcjonalnie `player` | wejście gracza; ruch trwa, dopóki klient nie wyśle `STAY`, `BOMB` działa raz |
| `control` | `cmd`: `pause`, `resume`, `step`, `speed` (z `value` = ticki na sekundę), `stop` | sterowanie grą |
| `get_results` | – | prośba o `results/summary.json` |
| `list_replays` | – | lista zapisanych powtórek z `results/replays/` |
| `get_replay` | `name` | pełna powtórka |
| `tournament` | `p1`, `p2`, `games`, `physics`, `seed` | turniej na żywo bez rysowania gier |

## Python → Godot

| `type` | Pola | Znaczenie |
|---|---|---|
| `hello` | `bots`, `version` | po połączeniu: lista dostępnych botów |
| `state` | patrz niżej | stan po każdym ticku |
| `game_over` | `winner`, `ticks`, `stats` | koniec gry na żywo |
| `results` | `summary` (obiekt albo `null`) | zawartość `summary.json` |
| `preview_board` | `grid` (lista wierszy), `box_count`, `seed`, `width`, `height` | podgląd wygenerowanej planszy |
| `replays` | `items` (lista nazw) | lista powtórek |
| `replay` | `name`, `data` | powtórka: `{"meta": {...}, "frames": [state, ...]}` |
| `tournament_progress` | `done`, `total`, `stats` | postęp turnieju |
| `error` | `message` | błąd polecenia |

## Wiadomość `state`

```json
{
  "type": "state", "tick": 17, "width": 9, "height": 9,
  "grid": ["#########", "#..+.+..#", "..."],
  "players": [{"id": 0, "x": 1.0, "y": 3.0, "vx": 0.0, "vy": 0.0, "alive": true, "stunned": false, "name": "Planner"}],
  "bombs": [{"id": 4, "x": 4.6, "y": 1.0, "vx": 0.9, "vy": 0.0, "timer": 2, "owner": 1, "radius": 2}],
  "obstacles": [{"id": 0, "x": 4.5, "y": 3.0, "vx": 0.5, "vy": 0.0}],
  "flames": [[3, 1], [4, 1]],
  "events": [{"type": "kick", "x": 4, "y": 1, "player": 1}],
  "done": false, "winner": null,
  "debug": {
    "danger": {"4,1": 2, "5,1": 2},
    "plans": {"0": [[1, 3], [1, 4]]},
    "values": {"1": {"STAY": 0.1, "BOMB": -0.4}},
    "modes": {"0": "escape"}
  }
}
```

- `grid`: `#` ściana, `+` skrzynia, `.` wolne pole.
- Gracze mogą mieć takie same `x`, `y` lub pole w `players`; współdzielenie pola nie jest błędem protokołu.
- `danger`: pole `"x,y"` → za ile ticków będzie w nim ogień (predykcja `predict()`).
- `plans`: zaplanowana ścieżka Bota A (kolejne pola, jedno na tick).
- `values`: średnie oceny akcji Bota B z symulacji Monte Carlo.
- Typy zdarzeń w `events`: `bomb`, `kick`, `explosion`, `box`, `knock`, `push`, `collision`, `death`.
  `collision` ma pozycję ciała w chwili kontaktu (`x`, `y` mogą być ułamkowe), `with`
  (`static`, `anchor`, `body`, `obstacle`) oraz `bomb` albo `player`.

## Tryb czasu rzeczywistego (`engine: "realtime"`)

`start` z `"engine": "realtime"` (domyślnie w Godocie) uruchamia silnik 60 Hz. Dodatkowe pola `start`:
`floor` (`grass`, `ice`, `sand`, `mixed`), `custom_floor` (lista wierszy znaków `g`/`i`/`s`, ten sam rozmiar co plansza),
`match_seconds`, `powerups` (`true` albo `{"enabled": true, "rate": 0.3, "kinds": ["kick", ...]}`).
`tps`, `knockback` i `moving_obstacles` są ignorowane. `preview_board` przyjmuje `floor` i odsyła rząd `floor`.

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
| `snapshot` | `t`, `tick`, `time_left`, `players`, `bombs`, `flames`, `items`, `events`, `done`, `winner`, `debug` (tylko przy zmianie) | stan do interpolacji |
| `game_over` | `winner`, `time`, `ticks`, `stats` | koniec gry (powtórka zapisuje się jako `live_..._rt.json`, 20 klatek/s) |

W `snapshot` gracz ma `x`, `y` (ułamkowe), `vx`, `vy`, `face`, `stats` (`bombs`, `radius`, `speed`, `kick`, `throw`),
bomba ma `fuse` (sekundy) i `fly` (lot), a `items` to `{id, kind, x, y}`. Dodatkowe zdarzenia: `pickup`, `item_spawn`,
`item_burn`, `throw`, `land`. Klient interpoluje pozycje między dwoma ostatnimi snapshotami, a wejście wysyła
z zdarzeń klawiatury, nie z pętli ticków.

Pozycje graczy w realtime mogą się pokrywać. Pole zajęte przez gracza nie blokuje ruchu drugiego gracza ani
postawienia przez niego bomby; bomba nadal blokuje ruch zgodnie z jej stanem ghost i regułami silnika.
