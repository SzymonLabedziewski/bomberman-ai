"""Generowanie planszy i stanu początkowego z seeda."""

from __future__ import annotations

import random
from collections import deque

from bomberman.config import GameConfig
from bomberman.engine.state import BOX, EMPTY, WALL, GameState, Obstacle, Player

PLAYER_MARKS = "ABCD"
MIN_PLAYERS = 2
MAX_PLAYERS = 4


def clamp_player_count(n: int) -> int:
    return max(MIN_PLAYERS, min(MAX_PLAYERS, int(n)))


def start_positions(cfg: GameConfig, n_players: int = 2) -> list[tuple[int, int]]:
    """Rogi startowe (kolejność A–D): NW, SE, NE, SW. Bierze się pierwsze `n_players`."""
    n = clamp_player_count(n_players)
    w, h = cfg.width, cfg.height
    corners = [
        (1, 1),
        (w - 2, h - 2),
        (w - 2, 1),
        (1, h - 2),
    ]
    return corners[:n]


def start_zone(positions: list[tuple[int, int]]) -> set[tuple[int, int]]:
    """Pola startowe + ortogonalni sąsiedzi (bez skrzyń)."""
    keep: set[tuple[int, int]] = set()
    for sx, sy in positions:
        keep.add((sx, sy))
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            keep.add((sx + dx, sy + dy))
    return keep


def obstacle_rows(cfg: GameConfig) -> tuple[int, ...]:
    """Wiersze torów ruchomych przeszkód: nieparzyste (bez filarów i bez wierszy startowych)."""
    if cfg.height <= 7:
        return (cfg.height // 2,)
    y1 = cfg.height // 2 - 1
    if y1 % 2 == 0:
        y1 -= 1
    return (y1, cfg.height - 1 - y1)


def generate_grid(cfg: GameConfig, rng: random.Random, n_players: int = 2) -> list[int]:
    w, h = cfg.width, cfg.height
    grid = [EMPTY] * (w * h)
    for y in range(h):
        for x in range(w):
            border = x in (0, w - 1) or y in (0, h - 1)
            if border or (x % 2 == 0 and y % 2 == 0):
                grid[y * w + x] = WALL

    keep_free = start_zone(start_positions(cfg, n_players))
    if cfg.physics.moving_obstacles:
        for row in obstacle_rows(cfg):
            keep_free.update((x, row) for x in range(w))

    for y in range(1, h - 1):
        for x in range(1, w - 1):
            i = y * w + x
            mx, my = w - 1 - x, h - 1 - y
            j = my * w + mx
            if i > j or grid[i] != EMPTY:
                continue
            if (x, y) in keep_free or (mx, my) in keep_free:
                continue
            if rng.random() < cfg.box_density:
                grid[i] = BOX
                grid[j] = BOX
    return grid


def from_layout(rows: list[str], cfg: GameConfig | None = None, seed: int | None = None,
                populate_boxes: bool = False, n_players: int | None = None) -> GameState:
    """Stan z rysunku: `#` ściana, `+` skrzynia, `.` wolne, `A`–`D` gracze.

    Gdy `populate_boxes=True` i na mapie nie ma jeszcze skrzyń (`+`), wolne pola (poza strefą
    startową graczy i torami przeszkód) zostają wypełnione skrzyniami zgodnie z `cfg.box_density` i `seed`.
    """
    h, w = len(rows), len(rows[0])
    grid = [EMPTY] * (w * h)
    found: dict[str, tuple[int, int]] = {}
    has_boxes = False
    for y, row in enumerate(rows):
        if len(row) != w:
            raise ValueError("Wszystkie wiersze muszą mieć tę samą długość.")
        for x, ch in enumerate(row):
            if ch == "#":
                grid[y * w + x] = WALL
            elif ch == "+":
                grid[y * w + x] = BOX
                has_boxes = True
            elif ch in PLAYER_MARKS:
                if ch in found:
                    raise ValueError(f"Zduplikowany gracz {ch!r} na pozycji ({x}, {y}).")
                found[ch] = (x, y)
            elif ch != ".":
                raise ValueError(f"Nieznany znak {ch!r}")

    if n_players is None:
        n_players = max(len(found), MIN_PLAYERS) if found else MIN_PLAYERS
    n_players = clamp_player_count(n_players)
    marks = PLAYER_MARKS[:n_players]

    if populate_boxes and not has_boxes and cfg is not None:
        rng = random.Random(seed if seed is not None else 1)
        positions = [found[ch] for ch in marks if ch in found] or start_positions(cfg, n_players)
        keep_free = start_zone(positions)
        if cfg.physics.moving_obstacles:
            for obs_row in obstacle_rows(cfg):
                keep_free.update((x, obs_row) for x in range(w))
        walls_sym = all(
            grid[y * w + x] == grid[(h - 1 - y) * w + (w - 1 - x)]
            for y in range(1, h - 1)
            for x in range(1, w - 1)
        )
        for y in range(1, h - 1):
            for x in range(1, w - 1):
                i = y * w + x
                mx, my = w - 1 - x, h - 1 - y
                j = my * w + mx
                if i > j:
                    continue
                ok_i = grid[i] == EMPTY and (x, y) not in keep_free
                ok_j = grid[j] == EMPTY and (mx, my) not in keep_free
                if walls_sym:
                    if ok_i and ok_j and rng.random() < cfg.box_density:
                        grid[i] = BOX
                        grid[j] = BOX
                else:
                    if ok_i and ok_j:
                        if rng.random() < cfg.box_density:
                            grid[i] = BOX
                            grid[j] = BOX
                    else:
                        if ok_i and rng.random() < cfg.box_density:
                            grid[i] = BOX
                        if j != i and ok_j and rng.random() < cfg.box_density:
                            grid[j] = BOX

    players = []
    for pid, ch in enumerate(marks):
        if ch in found:
            x, y = found[ch]
            alive = True
        elif cfg is not None:
            x, y = start_positions(cfg, n_players)[pid]
            alive = True
        else:
            x, y, alive = 0, 0, False
        players.append(Player(pid, float(x), float(y), alive=alive))

    obstacles: list[Obstacle] = []
    if cfg is not None and cfg.physics.moving_obstacles:
        u = cfg.physics.obstacle_speed
        for idx, row_y in enumerate(obstacle_rows(cfg)):
            ox = w // 2 if idx % 2 == 0 else w - 1 - (w // 2)
            vx = u if idx % 2 == 0 else -u
            if 0 < row_y < h - 1 and grid[row_y * w + ox] != WALL:
                grid[row_y * w + ox] = EMPTY
                obstacles.append(Obstacle(len(obstacles), float(ox), float(row_y), vx, 0.0))

    return GameState(w, h, grid, players, [], obstacles, {}, {})


def new_game(cfg: GameConfig, seed: int, n_players: int = 2) -> GameState:
    n = clamp_player_count(n_players)
    rng = random.Random(seed)
    grid = generate_grid(cfg, rng, n)
    players = [Player(pid, float(x), float(y)) for pid, (x, y) in enumerate(start_positions(cfg, n))]
    obstacles: list[Obstacle] = []
    if cfg.physics.moving_obstacles:
        u = cfg.physics.obstacle_speed
        for idx, row_y in enumerate(obstacle_rows(cfg)):
            ox = cfg.width // 2 if idx % 2 == 0 else cfg.width - 1 - (cfg.width // 2)
            vx = u if idx % 2 == 0 else -u
            obstacles.append(Obstacle(idx, float(ox), float(row_y), vx, 0.0))
    return GameState(cfg.width, cfg.height, grid, players, [], obstacles, {}, {})


def preview_grid(cfg: GameConfig, seed: int, n_players: int = 2) -> list[str]:
    """Zwraca siatkę jako listę stringów do podglądu (bez uruchamiania gry)."""
    n = clamp_player_count(n_players)
    rng = random.Random(seed)
    grid = generate_grid(cfg, rng, n)
    w, h = cfg.width, cfg.height
    rows: list[str] = []
    chars = {EMPTY: '.', WALL: '#', BOX: '+'}
    for y in range(h):
        row_chars = [chars.get(grid[y * w + x], '.') for x in range(w)]
        rows.append(''.join(row_chars))
    for pid, (px, py) in enumerate(start_positions(cfg, n)):
        row_list = list(rows[py])
        row_list[px] = PLAYER_MARKS[pid]
        rows[py] = ''.join(row_list)
    return rows


def _reachable(rows: list[str], start: tuple[int, int], width: int, height: int) -> set[tuple[int, int]]:
    visited: set[tuple[int, int]] = set()
    queue: deque[tuple[int, int]] = deque([start])
    visited.add(start)
    while queue:
        cx, cy = queue.popleft()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = cx + dx, cy + dy
            if 0 <= nx < width and 0 <= ny < height and (nx, ny) not in visited:
                if rows[ny][nx] != '#':
                    visited.add((nx, ny))
                    queue.append((nx, ny))
    return visited


def validate_custom_grid(rows: list[str], width: int, height: int, n_players: int = 2) -> str | None:
    """Sprawdza poprawność custom grida. Zwraca None jeśli OK, opis błędu wpp."""
    n = clamp_player_count(n_players)
    marks = PLAYER_MARKS[:n]
    if len(rows) != height:
        return f"Oczekiwano {height} wierszy, jest {len(rows)}."
    for i, row in enumerate(rows):
        if len(row) != width:
            return f"Wiersz {i} ma {len(row)} znaków, oczekiwano {width}."
    players: dict[str, tuple[int, int]] = {}
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch in PLAYER_MARKS:
                if ch in players:
                    return f"Zduplikowany gracz {ch} na pozycji ({x}, {y})."
                players[ch] = (x, y)
            elif ch not in ".#+":
                return f"Nieznany znak {ch!r} na pozycji ({x}, {y})."
    missing = [ch for ch in marks if ch not in players]
    if missing:
        return f"Brak graczy na mapie: {', '.join(missing)} (oczekiwano {n})."
    extra = [ch for ch in players if ch not in marks]
    if extra:
        return f"Zbyt wielu graczy na mapie ({', '.join(extra)}); ustawiono {n} slotów."
    for x in range(width):
        if rows[0][x] != '#' or rows[height - 1][x] != '#':
            return "Obramowanie musi być ścianami (#)."
    for y in range(height):
        if rows[y][0] != '#' or rows[y][width - 1] != '#':
            return "Obramowanie musi być ścianami (#)."
    for ch, (px, py) in players.items():
        if rows[py][px] not in PLAYER_MARKS and rows[py][px] != '.':
            return f"Gracz {ch} stoi na przeszkodzie."
    starts = [players[ch] for ch in marks]
    reach = _reachable(rows, starts[0], width, height)
    unreachable = [marks[i] for i, pos in enumerate(starts) if pos not in reach]
    if unreachable:
        return f"Brak ścieżki między startami (niedostępni: {', '.join(unreachable)})."
    return None
