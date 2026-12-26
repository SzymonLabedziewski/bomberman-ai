"""Obserwacja V1 (12 kanałów, stos 2 klatek) dla starszych wag Dueling DQN.

Nowa sieć korzysta z `obs_rt.py`. Ten moduł można usunąć razem z `nn_torch.py` i `NumpyPolicy`, gdy w produkcji
będą wagi V2.
"""

from __future__ import annotations

import math
from collections import deque

import numpy as np

from bomberman.engine.state import BOX, WALL
from bomberman.realtime.engine import RtGame
from bomberman.realtime.state import RtPlayer, RtState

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
