"""Środowisko wektoryzowane czasu rzeczywistego (RtGame 60Hz) dla bota Pure AI (Deep RL).

Zapewnia:
1. Ekstrakcję faktów planszy (ściany, pozycje, prędkości, lonty, płomienie, itemy, podłoże)
   oraz wektora własnych i cudzych statystyk. Bez raycastu krzyża i bez BFS.
   - Kanoniczny padding do (15, 15) dla plansz od 7x7 do 15x15.
   - Stos ostatnich klatek składa `get_observations`.
2. Obsługę frame-skip K=6 (decyzja co 0.1 s przy 60Hz silnika).
3. Obliczanie nagród za interakcje środowiskowe i zdarzenia kinetyczne (fragi, łańcuchy, skrzynie, łupy).
4. Scenariusze treningowe Gymkhana dla Fazy 0 (elementarz motoryki i fizyki).
"""

from __future__ import annotations

import math
import random
from collections import deque
from typing import Any, Sequence

import numpy as np

from bomberman.engine.board import from_layout, new_game
from bomberman.engine.state import BOX, EMPTY, WALL
from bomberman.realtime.config import RealtimeConfig, load_realtime_config
from bomberman.realtime.engine import DIR4, RtGame
from bomberman.realtime.items import POWERUPS
from bomberman.realtime.state import RtBomb, RtPlayer, RtState
from bomberman.realtime.terrain import generate_floor

# Przestrzeń 7 dyskretnych akcji agenta
ACTION_NAMES: list[str] = ["STAY", "UP", "DOWN", "LEFT", "RIGHT", "BOMB", "THROW"]
ACTION_STAY = 0
ACTION_UP = 1
ACTION_DOWN = 2
ACTION_LEFT = 3
ACTION_RIGHT = 4
ACTION_BOMB = 5
ACTION_THROW = 6

ACTION_DIRS: list[tuple[int, int]] = [
    (0, 0),   # STAY
    (0, -1),  # UP
    (0, 1),   # DOWN
    (-1, 0),  # LEFT
    (1, 0),   # RIGHT
    (0, 0),   # BOMB (kierunek neutralny)
    (0, 0),   # THROW (kierunek neutralny)
]

ITEM_CODE: dict[str, float] = {
    "bomb_up": 0.2,
    "fire_up": 0.4,
    "speed_up": 0.6,
    "kick": 0.8,
    "throw": 1.0,
}

FLOOR_CODE: dict[str, float] = {
    "g": 0.0,   # grass (trawa)
    "i": 1.0,   # ice (lód)
    "s": -1.0,  # sand (piasek)
}

CANONICAL_H = 15
CANONICAL_W = 15

# Fakty planszy, bez gotowego krzyża rażenia.
# 0 ściany, 1 skrzynie, 2 ja, 3 wrogowie, 4/5 ich prędkość, 6 lont, 7/8 prędkość bomby,
# 9 płomień który już jest, 10 item na ziemi, 11 podłoże.
SPATIAL_CH = 12
SCALAR_SELF = 10
ENEMY_SLOTS = 3
ENEMY_SCALAR = 8
SCALAR_DIM = SCALAR_SELF + ENEMY_SLOTS * ENEMY_SCALAR
FRAME_STACK = 2
STACKED_SPATIAL_CH = SPATIAL_CH * FRAME_STACK
STACKED_SCALARS = SCALAR_DIM * FRAME_STACK


def _paint_bilinear(spatial: np.ndarray, ch: int, x: float, y: float, value: float = 1.0) -> None:
    ix0, iy0 = int(math.floor(x)), int(math.floor(y))
    fx, fy = x - ix0, y - iy0
    h, w = spatial.shape[1], spatial.shape[2]
    for iy, wy in ((iy0, 1.0 - fy), (iy0 + 1, fy)):
        for ix, wx in ((ix0, 1.0 - fx), (ix0 + 1, fx)):
            if 0 <= iy < h and 0 <= ix < w:
                weight = wy * wx * value
                if ch in (4, 5, 7, 8):
                    spatial[ch, iy, ix] = float(np.clip(spatial[ch, iy, ix] + weight, -1.0, 1.0))
                else:
                    spatial[ch, iy, ix] = max(spatial[ch, iy, ix], weight)


class FrameStack:
    """Ostatnie klatki obserwacji. Sieć widzi zmianę położenia bez osobnego modułu strategii."""

    def __init__(self, n: int = FRAME_STACK) -> None:
        self.n = n
        self._hist: dict[int, deque[tuple[np.ndarray, np.ndarray]]] = {}

    def reset(self) -> None:
        self._hist.clear()

    def push(self, pid: int, spatial: np.ndarray, scalars: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        q = self._hist.setdefault(pid, deque(maxlen=self.n))
        q.append((spatial, scalars))
        while len(q) < self.n:
            q.appendleft((spatial, scalars))
        return self._pack(q)

    def replace_last(self, pid: int, spatial: np.ndarray, scalars: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        q = self._hist.get(pid)
        if not q:
            return self.push(pid, spatial, scalars)
        q[-1] = (spatial, scalars)
        return self._pack(q)

    def _pack(self, q: deque[tuple[np.ndarray, np.ndarray]]) -> tuple[np.ndarray, np.ndarray]:
        spatial = np.concatenate([frame[0] for frame in q], axis=0)
        scalars = np.concatenate([frame[1] for frame in q], axis=0)
        return spatial, scalars


def extract_observation(
    game: RtGame,
    pid: int,
    target_h: int = CANONICAL_H,
    target_w: int = CANONICAL_W,
) -> tuple[np.ndarray, np.ndarray]:
    """Ekstrahuje bezalgorytmiczny tensor stanu i wektor skalarny dla gracza `pid`.

    Zwraca:
        spatial: np.ndarray o kształcie (SPATIAL_CH, target_h, target_w), dtype float32
        scalars: np.ndarray o kształcie (SCALAR_DIM,), dtype float32
    """
    s: RtState = game.state
    w, h = s.width, s.height
    cfg = game.cfg

    spatial = np.zeros((SPATIAL_CH, target_h, target_w), dtype=np.float32)

    # Obliczenie przesunięcia centrującego planszę w kanonicznym oknie target_h x target_w
    off_x = (target_w - w) // 2
    off_y = (target_h - h) // 2

    # Cały obszar poza faktyczną planszą jest oznaczony jako niezniszczalna ściana (WALL)
    spatial[0, :, :] = 1.0  # domyślnie ściana wszędzie
    spatial[0, off_y : off_y + h, off_x : off_x + w] = 0.0  # wyczyść obszar wewnątrz planszy

    # Kanał 0: Ściany stałe, Kanał 1: Skrzynie
    for y in range(h):
        row_base = y * w
        ty = off_y + y
        for x in range(w):
            tx = off_x + x
            v = s.grid[row_base + x]
            if v == WALL:
                spatial[0, ty, tx] = 1.0
            elif v == BOX:
                spatial[1, ty, tx] = 1.0

    # Gracze: Kanał 2 (własny), Kanał 3 (przeciwnicy), 4–5 ich prędkość
    me_player: RtPlayer | None = None
    for p in s.players:
        if p.id == pid:
            me_player = p

        if not p.alive:
            continue

        px_grid = off_x + p.x
        py_grid = off_y + p.y
        ch = 2 if p.id == pid else 3
        _paint_bilinear(spatial, ch, px_grid, py_grid, 1.0)
        if p.id != pid:
            _paint_bilinear(spatial, 4, px_grid, py_grid, p.vx / 6.4)
            _paint_bilinear(spatial, 5, px_grid, py_grid, p.vy / 6.4)

    # Kanał 6: lont. Kanały 7–8: prędkość bomby. Bez raycastu krzyża rażenia.
    max_fuse = cfg.fuse_seconds if cfg.fuse_seconds > 0 else 1.5

    for b in s.bombs:
        if b.flight is not None:
            # Bomba w locie (rzut): oznacz pozycję docelową
            tx_grid = int(round(off_x + b.flight[2]))
            ty_grid = int(round(off_y + b.flight[3]))
            if 0 <= ty_grid < target_h and 0 <= tx_grid < target_w:
                spatial[6, ty_grid, tx_grid] = max(spatial[6, ty_grid, tx_grid], b.fuse / max_fuse)
                spatial[7, ty_grid, tx_grid] = 0.5
            continue

        bx = off_x + b.x
        by = off_y + b.y
        ix, iy = int(round(bx)), int(round(by))
        norm_fuse = max(0.01, min(1.0, b.fuse / max_fuse))

        if 0 <= iy < target_h and 0 <= ix < target_w:
            spatial[6, iy, ix] = norm_fuse
            if abs(b.vx) > 0.01 or abs(b.vy) > 0.01:
                spatial[7, iy, ix] = float(np.clip(b.vx / 6.0, -1.0, 1.0))
                spatial[8, iy, ix] = float(np.clip(b.vy / 6.0, -1.0, 1.0))

    # Kanał 9: płomienie, które już płoną
    flame_max = cfg.flame_seconds if cfg.flame_seconds > 0 else 0.3
    for cell_idx, rem_time in s.flames.items():
        cx = cell_idx % w
        cy = cell_idx // w
        tx, ty = off_x + cx, off_y + cy
        if 0 <= ty < target_h and 0 <= tx < target_w:
            spatial[9, ty, tx] = min(1.0, rem_time / flame_max)

    # Kanał 10: itemy na ziemi
    for it in s.items:
        tx, ty = off_x + it.x, off_y + it.y
        if 0 <= ty < target_h and 0 <= tx < target_w:
            spatial[10, ty, tx] = ITEM_CODE.get(it.kind, 0.1)

    # Kanał 11: podłoże
    if s.floor:
        for y in range(h):
            row_base = y * w
            ty = off_y + y
            for x in range(w):
                tx = off_x + x
                fl = s.floor[row_base + x]
                spatial[11, ty, tx] = FLOOR_CODE.get(fl, 0.0)

    scalars = np.zeros(SCALAR_DIM, dtype=np.float32)
    if me_player is not None:
        st = me_player.stats
        scalars[0] = st.max_bombs / 6.0
        scalars[1] = st.radius / 6.0
        scalars[2] = st.speed / 6.4
        scalars[3] = 1.0 if st.can_kick else 0.0
        scalars[4] = st.throw_range / 3.0
        scalars[5] = me_player.bombs_used / max(1, st.max_bombs)
        scalars[6] = min(1.0, me_player.throw_cd / 0.4)
        scalars[7] = max(-1.0, min(1.0, me_player.vx / 6.4))
        scalars[8] = max(-1.0, min(1.0, me_player.vy / 6.4))
        scalars[9] = max(0.0, 1.0 - s.time / max(1.0, cfg.match_seconds))

    enemies = [p for p in s.players if p.id != pid]
    enemies.sort(key=lambda p: p.id)
    for slot, other in enumerate(enemies[:ENEMY_SLOTS]):
        base = SCALAR_SELF + slot * ENEMY_SCALAR
        ost = other.stats
        scalars[base] = 1.0 if other.alive else 0.0
        scalars[base + 1] = ost.max_bombs / 6.0
        scalars[base + 2] = ost.radius / 6.0
        scalars[base + 3] = ost.speed / 6.4
        scalars[base + 4] = 1.0 if ost.can_kick else 0.0
        scalars[base + 5] = ost.throw_range / 3.0
        scalars[base + 6] = max(-1.0, min(1.0, other.vx / 6.4))
        scalars[base + 7] = max(-1.0, min(1.0, other.vy / 6.4))

    return spatial, scalars


class RealtimeEnv:
    """Środowisko RL opakowujące silnik RtGame z frame-skipem i nagrodami za zdarzenia."""

    def __init__(
        self,
        rt_cfg: RealtimeConfig | None = None,
        frame_skip: int = 6,
        target_h: int = CANONICAL_H,
        target_w: int = CANONICAL_W,
        shaping_scale: float = 1.0,
        active_win_reward: float = 3.5,
    ) -> None:
        self.cfg = rt_cfg or load_realtime_config()
        self.frame_skip = frame_skip
        self.target_h = target_h
        self.target_w = target_w
        self.shaping_scale = float(max(0.0, shaping_scale))
        self.active_win_reward = float(active_win_reward)
        self.game: RtGame | None = None
        self.flame_owner: dict[int, int] = {}
        self.n_players = 2
        self.last_actions: dict[int, int] = {}
        self.bombs_placed_total: dict[int, int] = {}
        self.stack = FrameStack()
        self.motion_bonus = False
        self._prev_cell: dict[int, tuple[int, int]] = {}

    def reset(
        self,
        seed: int = 42,
        n_players: int = 2,
        custom_grid: list[str] | None = None,
        custom_floor: list[str] | None = None,
        scenario: str | None = None,
    ) -> dict[int, tuple[np.ndarray, np.ndarray]]:
        """Resetuje stan środowiska i zwraca początkowe obserwacje dla każdego gracza."""
        self.n_players = n_players
        self.flame_owner.clear()
        self.stack.reset()
        self._prev_cell.clear()
        self.last_actions = {pid: ACTION_STAY for pid in range(n_players)}
        self.bombs_placed_total = {pid: 0 for pid in range(n_players)}

        if scenario is not None:
            self._setup_scenario(scenario, seed)
            assert self.game is not None
            self.n_players = len(self.game.state.players)
            self.last_actions = {pid: ACTION_STAY for pid in range(self.n_players)}
            self.bombs_placed_total = {pid: 0 for pid in range(self.n_players)}
        else:
            self.game = RtGame(
                self.cfg,
                seed=seed,
                grid_rows=custom_grid,
                floor_rows=custom_floor,
                n_players=n_players,
            )

        return self.get_observations()

    def apply_random_loadout(self, seed: int, player_ids: Sequence[int] | None = None) -> None:
        """Losowy late-game loadout (tylko trening) — kick/throw/speed/bombs/radius."""
        assert self.game is not None
        rng = random.Random(seed * 7919 + 17)
        ids = list(player_ids) if player_ids is not None else [p.id for p in self.game.state.players]
        for pid in ids:
            if pid < 0 or pid >= len(self.game.state.players):
                continue
            st = self.game.state.players[pid].stats
            if rng.random() < 0.7:
                st.max_bombs = min(self.cfg.max_bombs_cap, st.max_bombs + rng.randint(1, 2))
            if rng.random() < 0.7:
                st.radius = min(self.cfg.max_radius_cap, st.radius + rng.randint(1, 2))
            if rng.random() < 0.6:
                st.speed = min(self.cfg.max_speed, st.speed + self.cfg.speed_step * rng.randint(1, 2))
            if rng.random() < 0.55:
                st.can_kick = True
            if rng.random() < 0.55:
                st.can_throw = max(int(st.can_throw), rng.randint(1, 2))

    def get_observations(self, *, advance_stack: bool = True) -> dict[int, tuple[np.ndarray, np.ndarray]]:
        """Zwraca stos ostatnich klatek {pid: (spatial, scalars)} dla żywych graczy."""
        assert self.game is not None
        obs = {}
        for p in self.game.state.players:
            if not p.alive:
                continue
            spatial, scalars = extract_observation(
                self.game, p.id, self.target_h, self.target_w
            )
            if advance_stack:
                obs[p.id] = self.stack.push(p.id, spatial, scalars)
            else:
                obs[p.id] = self.stack.replace_last(p.id, spatial, scalars)
        return obs

    def step(
        self,
        actions: dict[int, int],
    ) -> tuple[
        dict[int, tuple[np.ndarray, np.ndarray]],
        dict[int, float],
        bool,
        bool,
        dict[str, Any],
    ]:
        """Wykonuje akcje dla graczy przez frame_skip kroków fizyki (60Hz).

        Zwraca:
            (observations, rewards, done, truncated, info)
        """
        assert self.game is not None
        game = self.game
        rewards = {pid: 0.0 for pid in range(self.n_players)}
        w = game.state.width

        # Zastosuj akcje wejściowe graczy
        for pid, act in actions.items():
            self.last_actions[pid] = act
            p = game.state.players[pid] if pid < len(game.state.players) else None
            if not p or not p.alive:
                continue

            if act == ACTION_STAY:
                game.set_dirs(pid, [])
            elif act in (ACTION_UP, ACTION_DOWN, ACTION_LEFT, ACTION_RIGHT):
                game.set_dirs(pid, [ACTION_DIRS[act]])
            elif act == ACTION_BOMB:
                game.press(pid, "BOMB")
            elif act == ACTION_THROW:
                game.press(pid, "THROW")

        # Pętla frame-skip (np. 6 kroków = 0.1 s)
        accum_events: list[dict[str, Any]] = []
        for _ in range(self.frame_skip):
            if game.done:
                break
            step_events = game.step()
            accum_events.extend(step_events)

            # Aktualizacja właścicieli płomieni do precyzyjnej atrybucji trafień
            step_explosions = [e for e in step_events if e["type"] == "explosion"]
            for e in step_explosions:
                owner = int(e["player"])
                cx, cy = int(e["x"]), int(e["y"])
                radius = int(e["radius"])
                center = cy * w + cx
                self.flame_owner[center] = owner
                for dx, dy in DIR4:
                    cell = center
                    for _ in range(radius):
                        cell += dy * w + dx
                        if not (0 <= cell < len(game.state.grid)):
                            break
                        if game.state.grid[cell] == WALL:
                            break
                        self.flame_owner[cell] = owner
                        if any(
                            be["type"] == "box" and be["y"] * w + be["x"] == cell
                            for be in step_events
                        ):
                            break

            # Sprzątanie wygasłych płomieni
            if len(self.flame_owner) > len(game.state.flames):
                for c in list(self.flame_owner):
                    if c not in game.state.flames:
                        del self.flame_owner[c]

        for pid in range(self.n_players):
            p = game.state.players[pid] if pid < len(game.state.players) else None
            if p and p.alive and self.motion_bonus:
                cell = p.cell
                prev = self._prev_cell.get(pid)
                if prev is not None and prev != cell:
                    rewards[pid] += 0.02
                self._prev_cell[pid] = cell

        dead_this_step: set[int] = set()
        for e in accum_events:
            kind = e["type"]
            pid = int(e.get("player", -1))
            if kind == "bomb":
                # Tylko bomby faktycznie położone przez silnik (nie same próby bez amunicji)
                self.bombs_placed_total[pid] = self.bombs_placed_total.get(pid, 0) + 1
            elif kind == "box":
                c = int(e["y"]) * w + int(e["x"])
                owner = self.flame_owner.get(c, -1)
                if 0 <= owner < self.n_players:
                    rewards[owner] += 0.10
            elif kind == "pickup":
                if 0 <= pid < self.n_players:
                    rewards[pid] += 0.15
            elif kind == "death":
                c = int(e["y"]) * w + int(e["x"])
                killer = self.flame_owner.get(c, -1)
                dead_this_step.add(pid)
                if 0 <= pid < self.n_players:
                    if pid == killer:
                        rewards[pid] -= 2.2
                    elif 0 <= killer < self.n_players and killer != pid:
                        rewards[killer] += 2.0
                        rewards[pid] -= 1.5
                    else:
                        rewards[pid] -= 1.5

        done = game.done
        truncated = False
        if done:
            winner = game.winner
            if winner is not None and 0 <= winner < self.n_players:
                bombs_w = self.bombs_placed_total.get(winner, 0)
                rewards[winner] += self.active_win_reward if bombs_w > 0 else 0.05
                for other_pid in range(self.n_players):
                    if other_pid != winner and other_pid not in dead_this_step:
                        rewards[other_pid] -= 1.5
            elif winner == -1:
                for pid in range(self.n_players):
                    if pid not in dead_this_step:
                        rewards[pid] -= 1.5

        next_obs = self.get_observations()
        info = {
            "time": game.state.time,
            "steps": game.state.steps,
            "winner": game.winner,
            "events_count": len(accum_events),
        }
        return next_obs, rewards, done, truncated, info

    def _setup_scenario(self, scenario: str, seed: int) -> None:
        """Inicjalizuje mikro-scenariusz Fazy 0 (Gymkhana)."""
        rng = random.Random(seed * 31337 + 101)

        if scenario == "gym_nav":
            # Arena nawigacji: 9x9, paski lodu i piasku, rozrzucone power-upy, brak bomb
            cfg = self.cfg
            grid = [
                "#########",
                "#A.....B#",
                "#.#.#.#.#",
                "#.......#",
                "#.#.#.#.#",
                "#.......#",
                "#.#.#.#.#",
                "#.......#",
                "#########",
            ]
            floor = [
                "ggggggggg",
                "giiigsssg",
                "giiigsssg",
                "giiigsssg",
                "ggggggggg",
                "gsssgiiig",
                "gsssgiiig",
                "gsssgiiig",
                "ggggggggg",
            ]
            self.game = RtGame(
                cfg,
                seed=seed,
                grid_rows=grid,
                floor_rows=floor,
                n_players=2,
            )
            # Rozrzuć losowo 3 power-upy na pustych polach
            free_cells = [
                (x, y)
                for y in range(1, 8)
                for x in range(1, 8)
                if (x, y) != (1, 1) and grid[y][x] == "."
            ]
            rng.shuffle(free_cells)
            kinds = ["speed_up", "bomb_up", "fire_up", "kick", "throw"]
            for i in range(min(4, len(free_cells))):
                cx, cy = free_cells[i]
                from bomberman.realtime.state import RtItem

                it = RtItem(
                    id=self.game.state.next_item_id,
                    kind=kinds[i % len(kinds)],
                    x=cx,
                    y=cy,
                    protect=0.0,
                )
                self.game.state.next_item_id += 1
                self.game.state.items.append(it)

        elif scenario == "gym_box":
            # Arena ucieczki przed bombą: skrzynie w zaułku, gracz A musi postawić bombę i uciec za róg
            grid7 = [
                "#######",
                "#A...B#",
                "#.#####",
                "#+++++#",
                "#.#####",
                "#.....#",
                "#######",
            ]
            self.game = RtGame(self.cfg, seed=seed, grid_rows=grid7, n_players=2)

        elif scenario == "gym_sniper":
            # Arena kopnięcia na lodzie: gracz A, bomba na linii prostej na lodzie, manekin B na końcu
            grid = [
                "#########",
                "#A.....B#",
                "#########",
                "#########",
                "#########",
                "#########",
                "#########",
                "#########",
                "#########",
            ]
            floor = ["giiiiiiig"] + ["ggggggggg"] * 8
            self.game = RtGame(
                self.cfg, seed=seed, grid_rows=grid, floor_rows=floor, n_players=2
            )
            self.game.state.players[0].stats.can_kick = True

        else:
            self.game = RtGame(self.cfg, seed=seed, n_players=self.n_players)
