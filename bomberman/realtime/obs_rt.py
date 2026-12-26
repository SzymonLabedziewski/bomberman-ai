"""Zwektoryzowana ekstrakcja obserwacji V2 (23x15x15 + 48 skalarów) dla 100% Pure AI.

Zasady:
- Runtime (`extract_observation_v2`): wyłącznie surowe fakty stanu gry, zero BFS i zero raycastu krzyża.
- Trening (`compute_aux_threat_targets`): deterministyczny raycast stref wybuchu i pilności używany
  WYŁĄCZNIE jako etykieta głowicy pomocniczej (auxiliary task) podczas uczenia sieci.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from bomberman.engine.state import BOX, WALL, GameState
from bomberman.realtime.config import RealtimeConfig
from bomberman.realtime.engine import DIR4, Control, RtGame
from bomberman.realtime.state import PlayerStats, RtBomb, RtItem, RtPlayer, RtState

CANONICAL_H = 15
CANONICAL_W = 15
OBS_SPATIAL_CH = 23
OBS_SCALAR_SELF = 18
OBS_ENEMY_SLOTS = 3
OBS_ENEMY_FEAT = 10
OBS_SCALAR_DIM = OBS_SCALAR_SELF + OBS_ENEMY_SLOTS * OBS_ENEMY_FEAT  # 48
NUM_ACTIONS = 7

_ITEM_CHANNEL: dict[str, int] = {
    "bomb_up": 16,
    "fire_up": 17,
    "speed_up": 18,
    "kick": 19,
    "throw": 20,
}


def apply_action(game: RtGame, pid: int, action: int) -> None:
    """Akcja sieci -> wejście silnika. Wspólne dla treningu i meczu, żeby sterowanie było identyczne.

    BOMB i THROW nie puszczają trzymanego kierunku (widać go w skalarach `held_dir`).
    """
    if 1 <= action <= 4:
        game.set_dirs(pid, [DIR4[action - 1]])
    elif action == 5:
        game.press(pid, "BOMB")
    elif action == 6:
        game.press(pid, "THROW")
    else:
        game.set_dirs(pid, [])


def _splat_bilinear(arr: np.ndarray, ch: int, x: float, y: float, val: float, additive: bool = False) -> None:
    ix0 = int(math.floor(x))
    iy0 = int(math.floor(y))
    fx = x - ix0
    fy = y - iy0
    h, w = arr.shape[1], arr.shape[2]
    for iy, wy in ((iy0, 1.0 - fy), (iy0 + 1, fy)):
        if iy < 0 or iy >= h or wy <= 0.0:
            continue
        for ix, wx in ((ix0, 1.0 - fx), (ix0 + 1, fx)):
            if ix < 0 or ix >= w or wx <= 0.0:
                continue
            v = wy * wx * val
            if additive:
                cur = float(arr[ch, iy, ix]) + v
                arr[ch, iy, ix] = -1.0 if cur < -1.0 else (1.0 if cur > 1.0 else cur)
            else:
                if v > arr[ch, iy, ix]:
                    arr[ch, iy, ix] = v


def extract_observation_v2(
    game: RtGame,
    pid: int,
    target_h: int = CANONICAL_H,
    target_w: int = CANONICAL_W,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Zwraca (spatial [23, 15, 15], scalars [48], action_mask [7] bool) dla gracza `pid`.

    Kanały przestrzenne:
      0: wall (w tym padding poza mapą)
      1: box
      2: me_pos (bilinear)
      3: enemy_pos (bilinear)
      4: enemy_vx (/ max_speed)
      5: enemy_vy (/ max_speed)
      6: bomb_present (0/1)
      7: bomb_urgency (1 - fuse / max_fuse; 1.0 = natychmiastowy wybuch)
      8: bomb_radius (radius / max_radius_cap)
      9: bomb_owner_me (1.0 jeśli własna bomba)
     10: bomb_ghost_me (1.0 jeśli pid może jeszcze zejść z bomby)
     11: bomb_vx (/ kick_speed)
     12: bomb_vy (/ kick_speed)
     13: bomb_flight_eta (1 - rem/dur w punkcie lądowania lecącej bomby)
     14: bomb_flight_pos (1.0 w aktualnej pozycji lecącej bomby)
     15: flame_active (rem / flame_seconds)
     16..20: one-hot power-upy (bomb_up, fire_up, speed_up, kick, throw)
     21: floor_ice (1.0 na lodzie)
     22: floor_sand (1.0 na piasku)
    """
    s = game.state
    cfg = game.cfg
    w, h = s.width, s.height
    off_x = (target_w - w) // 2
    off_y = (target_h - h) // 2

    spatial = np.zeros((OBS_SPATIAL_CH, target_h, target_w), dtype=np.float32)
    spatial[0, :, :] = 1.0

    grid_arr = np.asarray(s.grid, dtype=np.int8).reshape(h, w)
    spatial[0, off_y : off_y + h, off_x : off_x + w] = (grid_arr == WALL).astype(np.float32)
    spatial[1, off_y : off_y + h, off_x : off_x + w] = (grid_arr == BOX).astype(np.float32)

    if s.floor:
        floor_arr = np.fromiter((ord(ch) for ch in s.floor), dtype=np.uint8, count=w * h).reshape(h, w)
        spatial[21, off_y : off_y + h, off_x : off_x + w] = (floor_arr == ord("i")).astype(np.float32)
        spatial[22, off_y : off_y + h, off_x : off_x + w] = (floor_arr == ord("s")).astype(np.float32)

    max_spd = max(1.0, float(cfg.max_speed))
    max_kick = max(1.0, float(cfg.kick_speed))
    max_fuse = max(0.1, float(cfg.fuse_seconds))
    max_rad = max(1.0, float(cfg.max_radius_cap))
    max_bombs = max(1.0, float(cfg.max_bombs_cap))
    max_throw_r = max(1.0, float(cfg.throw_range_lv2))
    throw_cd_max = max(0.05, float(cfg.throw_cooldown))
    flame_max = max(0.05, float(cfg.flame_seconds))

    me_p: RtPlayer | None = None
    for p in s.players:
        if p.id == pid:
            me_p = p
        if not p.alive:
            continue
        gx = off_x + p.x
        gy = off_y + p.y
        if p.id == pid:
            _splat_bilinear(spatial, 2, gx, gy, 1.0, additive=False)
        else:
            _splat_bilinear(spatial, 3, gx, gy, 1.0, additive=False)
            _splat_bilinear(spatial, 4, gx, gy, p.vx / max_spd, additive=True)
            _splat_bilinear(spatial, 5, gx, gy, p.vy / max_spd, additive=True)

    for b in s.bombs:
        urgency = float(np.clip(1.0 - b.fuse / max_fuse, 0.0, 1.0))
        rad_norm = float(np.clip(b.radius / max_rad, 0.0, 1.0))
        if b.flight is not None:
            _, _, tx, ty, t_el, dur = b.flight
            eta = float(np.clip(1.0 - (dur - t_el) / max(0.05, dur), 0.05, 1.0))
            tix, tiy = int(round(off_x + tx)), int(round(off_y + ty))
            if 0 <= tiy < target_h and 0 <= tix < target_w:
                spatial[13, tiy, tix] = max(spatial[13, tiy, tix], eta)
                spatial[7, tiy, tix] = max(spatial[7, tiy, tix], urgency)
                spatial[8, tiy, tix] = max(spatial[8, tiy, tix], rad_norm)
            cix, ciy = int(round(off_x + b.x)), int(round(off_y + b.y))
            if 0 <= ciy < target_h and 0 <= cix < target_w:
                spatial[14, ciy, cix] = 1.0
            continue

        ix, iy = int(round(off_x + b.x)), int(round(off_y + b.y))
        if 0 <= iy < target_h and 0 <= ix < target_w:
            spatial[6, iy, ix] = 1.0
            if urgency > spatial[7, iy, ix]:
                spatial[7, iy, ix] = urgency
            if rad_norm > spatial[8, iy, ix]:
                spatial[8, iy, ix] = rad_norm
            if b.owner == pid:
                spatial[9, iy, ix] = 1.0
            if pid in b.ghosts:
                spatial[10, iy, ix] = 1.0
            if b.vx != 0.0 or b.vy != 0.0:
                spatial[11, iy, ix] = float(np.clip(b.vx / max_kick, -1.0, 1.0))
                spatial[12, iy, ix] = float(np.clip(b.vy / max_kick, -1.0, 1.0))

    for cell_idx, rem in s.flames.items():
        fx = off_x + (cell_idx % w)
        fy = off_y + (cell_idx // w)
        if 0 <= fy < target_h and 0 <= fx < target_w:
            spatial[15, fy, fx] = float(np.clip(rem / flame_max, 0.0, 1.0))

    for it in s.items:
        ch = _ITEM_CHANNEL.get(it.kind)
        if ch is not None:
            ix, iy = off_x + it.x, off_y + it.y
            if 0 <= iy < target_h and 0 <= ix < target_w:
                spatial[ch, iy, ix] = 1.0

    action_mask = np.asarray(game.legal_action_mask(pid), dtype=np.bool_)
    scalars = np.zeros(OBS_SCALAR_DIM, dtype=np.float32)

    if me_p is not None:
        st = me_p.stats
        ctl = game.controls[pid] if pid < len(game.controls) else None
        held = ctl.dirs[-1] if (ctl is not None and ctl.dirs) else (0, 0)
        cx, cy = me_p.cell
        scalars[0] = st.max_bombs / max_bombs
        scalars[1] = st.radius / max_rad
        scalars[2] = st.speed / max_spd
        scalars[3] = 1.0 if st.can_kick else 0.0
        scalars[4] = st.throw_range / max_throw_r
        scalars[5] = me_p.bombs_used / max(1.0, float(st.max_bombs))
        scalars[6] = 1.0 if action_mask[5] else 0.0
        scalars[7] = float(np.clip(me_p.throw_cd / throw_cd_max, 0.0, 1.0))
        scalars[8] = 1.0 if action_mask[6] else 0.0
        scalars[9] = float(np.clip(me_p.vx / max_spd, -1.0, 1.0))
        scalars[10] = float(np.clip(me_p.vy / max_spd, -1.0, 1.0))
        scalars[11] = float(me_p.face[0])
        scalars[12] = float(me_p.face[1])
        scalars[13] = float(np.clip((me_p.x - cx) * 2.0, -1.0, 1.0))
        scalars[14] = float(np.clip((me_p.y - cy) * 2.0, -1.0, 1.0))
        scalars[15] = float(held[0])
        scalars[16] = float(held[1])
        scalars[17] = float(np.clip(1.0 - s.time / max(1.0, float(cfg.match_seconds)), 0.0, 1.0))

    me_x = me_p.x if me_p is not None else 0.0
    me_y = me_p.y if me_p is not None else 0.0
    enemies = [p for p in s.players if p.id != pid]
    enemies.sort(key=lambda o: (0 if o.alive else 1, abs(o.x - me_x) + abs(o.y - me_y), o.id))

    for slot, other in enumerate(enemies[:OBS_ENEMY_SLOTS]):
        base = OBS_SCALAR_SELF + slot * OBS_ENEMY_FEAT
        ost = other.stats
        scalars[base + 0] = 1.0 if other.alive else 0.0
        scalars[base + 1] = ost.max_bombs / max_bombs
        scalars[base + 2] = ost.radius / max_rad
        scalars[base + 3] = ost.speed / max_spd
        scalars[base + 4] = 1.0 if ost.can_kick else 0.0
        scalars[base + 5] = ost.throw_range / max_throw_r
        scalars[base + 6] = float(np.clip(other.vx / max_spd, -1.0, 1.0))
        scalars[base + 7] = float(np.clip(other.vy / max_spd, -1.0, 1.0))
        scalars[base + 8] = float(np.clip((other.x - me_x) / float(target_w), -1.0, 1.0))
        scalars[base + 9] = float(np.clip((other.y - me_y) / float(target_h), -1.0, 1.0))

    return spatial, scalars, action_mask


def extract_observation_v2_discrete(
    state: GameState, me: int, cfg: Any,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Obserwacja V2 dla silnika dyskretnego: stan przepisany na widok RtGame (bez symulacji)."""
    rt_cfg = RealtimeConfig(game=cfg)
    tick_s = rt_cfg.tick_seconds
    players = []
    for p in state.players:
        stats = PlayerStats(
            max_bombs=p.effective_max_bombs(cfg), radius=p.effective_bomb_radius(cfg), speed=rt_cfg.base_speed,
            can_kick=p.has_kick(cfg), can_throw=int(p.can_throw or 0),
        )
        players.append(RtPlayer(p.id, p.x, p.y, stats, alive=p.alive, bombs_used=p.bombs_used))
    bombs = []
    for b in state.bombs:
        cell = (int(b.x + 0.5), int(b.y + 0.5))
        bombs.append(RtBomb(b.id, b.owner, b.x, b.y, b.timer * tick_s, b.radius, b.vx / tick_s, b.vy / tick_s,
                            ghosts={p.id for p in players if p.alive and p.cell == cell}))
    items = [RtItem(it.id, it.kind, it.x, it.y) for it in (getattr(state, "items", None) or [])]
    view = RtGame.__new__(RtGame)
    view.cfg = rt_cfg
    view.game_cfg = cfg
    view.half = rt_cfg.hitbox / 2.0
    view.controls = [Control() for _ in players]
    view.events = []
    view.state = RtState(
        state.width, state.height, list(state.grid), list(state.floor or ["g"] * len(state.grid)), players,
        bombs=bombs, items=items, flames={c: t * tick_s for c, t in state.flames.items()},
        time=rt_cfg.match_seconds * min(1.0, state.tick / max(1, cfg.max_ticks)),
    )
    spatial, scalars, mask = extract_observation_v2(view, me)
    mask[6] = False   # rzut nie istnieje w silniku dyskretnym
    scalars[8] = 0.0
    return spatial, scalars, mask


def compute_aux_threat_targets(
    game: RtGame,
    target_h: int = CANONICAL_H,
    target_w: int = CANONICAL_W,
) -> np.ndarray:
    """WYŁĄCZNIE TRENING: etykiety [2, 15, 15] dla głowicy pomocniczej (strefa zagrożenia + pilność).

    Uwzględnia krzyże wszystkich bomb (w tym lądowiska rzutów), reakcje łańcuchowe i aktywne płomienie.
    Nie jest wywoływane podczas meczu (100% czysta sieć w runtime).
    """
    s = game.state
    w, h = s.width, s.height
    off_x = (target_w - w) // 2
    off_y = (target_h - h) // 2
    max_fuse = max(0.1, float(game.cfg.fuse_seconds))

    out = np.zeros((2, target_h, target_w), dtype=np.float32)

    for cell_idx in s.flames:
        fx = off_x + (cell_idx % w)
        fy = off_y + (cell_idx // w)
        if 0 <= fy < target_h and 0 <= fx < target_w:
            out[0, fy, fx] = 1.0
            out[1, fy, fx] = 1.0

    if not s.bombs:
        return out

    bomb_nodes: list[tuple[int, int, int, float]] = []
    by_cell: dict[tuple[int, int], list[int]] = {}
    for b in s.bombs:
        if b.flight is not None:
            bx, by = int(round(b.flight[2])), int(round(b.flight[3]))
        else:
            bx, by = b.cell
        eff_fuse = max(0.0, b.fuse)
        idx = len(bomb_nodes)
        bomb_nodes.append((bx, by, b.radius, eff_fuse))
        by_cell.setdefault((bx, by), []).append(idx)

    eff_fuses = [bn[3] for bn in bomb_nodes]
    blast_cells_per_bomb: list[list[tuple[int, int]]] = []
    adj: list[list[int]] = [[] for _ in bomb_nodes]
    for i, (bx, by, rad, _) in enumerate(bomb_nodes):
        cells = [(bx, by)]
        for dx, dy in DIR4:
            cx, cy = bx, by
            for _ in range(rad):
                cx += dx
                cy += dy
                if not (0 <= cx < w and 0 <= cy < h):
                    break
                v = s.grid[cy * w + cx]
                if v == WALL:
                    break
                cells.append((cx, cy))
                if v == BOX:
                    break
                if (cx, cy) in by_cell:
                    for other_i in by_cell[(cx, cy)]:
                        if other_i != i:
                            adj[i].append(other_i)
                    break
        blast_cells_per_bomb.append(cells)

    for _ in range(len(bomb_nodes)):
        changed = False
        for i, nbrs in enumerate(adj):
            fi = eff_fuses[i]
            for j in nbrs:
                if fi < eff_fuses[j]:
                    eff_fuses[j] = fi
                    changed = True
        if not changed:
            break

    for i, cells in enumerate(blast_cells_per_bomb):
        urg = float(np.clip(1.0 - eff_fuses[i] / max_fuse, 0.05, 1.0))
        for cx, cy in cells:
            tx, ty = off_x + cx, off_y + cy
            if 0 <= ty < target_h and 0 <= tx < target_w:
                out[0, ty, tx] = 1.0
                if urg > out[1, ty, tx]:
                    out[1, ty, tx] = urg

    return out
