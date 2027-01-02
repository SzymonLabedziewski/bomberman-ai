"""Surowa obserwacja realtime dla wyuczonej polityki Pure AI.

Zawiera stan przestrzenny, zasady meczu i jawny rozmiar planszy. Ekstrakcja nie
przewiduje zagrożeń ani nie wyznacza tras. Starsze wagi czytają niezmieniony prefiks.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from bomberman.engine.state import BOX, WALL, GameState
from bomberman.realtime.config import POWERUP_KEYS, RealtimeConfig
from bomberman.realtime.engine import DIR4, Control, RtGame
from bomberman.realtime.state import PlayerStats, RtBomb, RtItem, RtPlayer, RtState

OBS_CONTRACT_VERSION = 3
CANONICAL_H = 15
CANONICAL_W = 15
OBS_SPATIAL_CH = 25
OBS_SCALAR_SELF = 18
OBS_ENEMY_SLOTS = 3
OBS_ENEMY_FEAT = 10
OBS_SCALAR_V6 = OBS_SCALAR_SELF + OBS_ENEMY_SLOTS * OBS_ENEMY_FEAT  # 48: tyle znały sieci do v6 włącznie
OBS_SCALAR_RULES = len(POWERUP_KEYS) + 3    # rodzaje nagród w puli, szansa na nagrodę, zapalnik, pozostały czas
OBS_SCALAR_V9 = OBS_SCALAR_V6 + OBS_SCALAR_RULES + OBS_ENEMY_SLOTS  # 59: tyle znały sieci do v10a włącznie
OBS_ENEMY_EXT_FEAT = 3                      # face_x, face_y, throw_cd na każdego z 3 rywali (Etap B / v10b)
OBS_SCALAR_BOARD = OBS_SCALAR_V9 + OBS_ENEMY_SLOTS * OBS_ENEMY_EXT_FEAT  # 68
OBS_SCALAR_BOARD_W = OBS_SCALAR_BOARD
OBS_SCALAR_BOARD_H = OBS_SCALAR_BOARD + 1
OBS_SCALAR_BASE_DIM = OBS_SCALAR_BOARD + 2  # 70: jawne szerokość i wysokość planszy
OPPONENT_KINDS = ("human", "planner", "montecarlo", "random", "randomsafe", "pure_ai")
OBS_ENEMY_ID_KIND_FEAT = 1 + len(OPPONENT_KINDS)  # stabilne miejsce przy stole + kategoria bota
OBS_SCALAR_PLAYER_COUNT = OBS_SCALAR_BASE_DIM + OBS_ENEMY_SLOTS * OBS_ENEMY_ID_KIND_FEAT
OBS_SCALAR_SELF_SEAT = OBS_SCALAR_PLAYER_COUNT + 1
OBS_SCALAR_DIM = OBS_SCALAR_SELF_SEAT + 1  # 93
NUM_ACTIONS = 11         # 0 STAY, 1-4 ruch, 5 BOMB, 6 THROW, 7-10 bomba i od razu ruch (kolejność kierunków jak w 1-4)
BOMB_MOVE = 7            # pierwsza akcja "bomba + ruch"; sieci do v6 włącznie znają tylko akcje 0-6
FUSE_REF_S = 1.5         # pilność bomby liczymy w sekundach, więc znaczy to samo przy każdym zapalniku z menu
FUSE_MAX_S = 3.0         # najdłuższy zapalnik z menu (10 ticków po 0,3 s)
MATCH_REF_S = 180.0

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
    elif BOMB_MOVE <= action < NUM_ACTIONS:
        game.press(pid, "BOMB")
        game.set_dirs(pid, [DIR4[action - BOMB_MOVE]])
    else:
        game.set_dirs(pid, [])


def _clip(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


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
    *,
    out_sp: np.ndarray | None = None,
    out_sc: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Zwraca surowy stan (spatial [25, 15, 15], scalars [93]) bez legalności akcji.

    Kanały przestrzenne:
      0: wall (w tym padding poza mapą)
      1: box
      2: me_pos (bilinear)
      3: enemy_pos (bilinear)
      4: enemy_vx (/ max_speed)
      5: enemy_vy (/ max_speed)
      6: bomb_present (0/1)
      7: bomb_urgency (1 - fuse / 1,5 s, nie mniej niż 0; 1.0 = natychmiastowy wybuch)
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
     23: bomb_fuse_long (ile zapalnika zostało ponad 1,5 s; zawsze 0 przy domyślnym zapalniku)
     24: item_protect (1.0 gdy nagroda jest chwilowo chroniona przed ogniem)

    Skalary 48+ to zasady meczu, wolne bomby rywali, ich kierunek rzutu i rozmiar planszy.
    Zawartości skrzyń nie ma w obserwacji: silnik losuje ją dopiero przy zniszczeniu skrzyni.
    """
    s = game.state
    cfg = game.cfg
    w, h = s.width, s.height
    off_x = (target_w - w) // 2
    off_y = (target_h - h) // 2

    if out_sp is None:
        spatial = np.zeros((OBS_SPATIAL_CH, target_h, target_w), dtype=np.float32)
    else:
        spatial = out_sp
        spatial.fill(0.0)
    spatial[0, :, :] = 1.0

    grid_arr = np.asarray(s.grid, dtype=np.int8).reshape(h, w)
    spatial[0, off_y : off_y + h, off_x : off_x + w] = (grid_arr == WALL).astype(np.float32)
    spatial[1, off_y : off_y + h, off_x : off_x + w] = (grid_arr == BOX).astype(np.float32)

    if s.floor:
        floor_key = (w, h, "".join(s.floor))
        cached = getattr(game, "_obs_floor_cache", None)
        if cached is not None and cached[0] == floor_key:
            ice_mask, sand_mask = cached[1], cached[2]
        else:
            floor_arr = np.frombuffer(floor_key[2].encode("ascii"), dtype=np.uint8).reshape(h, w)
            ice_mask = (floor_arr == ord("i")).astype(np.float32)
            sand_mask = (floor_arr == ord("s")).astype(np.float32)
            game._obs_floor_cache = (floor_key, ice_mask, sand_mask)  # type: ignore[attr-defined]
        spatial[21, off_y : off_y + h, off_x : off_x + w] = ice_mask
        spatial[22, off_y : off_y + h, off_x : off_x + w] = sand_mask

    max_spd = max(1.0, float(cfg.max_speed))
    max_kick = max(1.0, float(cfg.kick_speed))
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
        urgency = _clip(1.0 - b.fuse / FUSE_REF_S, 0.0, 1.0)
        fuse_long = _clip((b.fuse - FUSE_REF_S) / (FUSE_MAX_S - FUSE_REF_S), 0.0, 1.0)
        rad_norm = _clip(b.radius / max_rad, 0.0, 1.0)
        if b.flight is not None:
            _, _, tx, ty, t_el, dur = b.flight
            eta = _clip(1.0 - (dur - t_el) / max(0.05, dur), 0.05, 1.0)
            tix, tiy = int(math.floor(off_x + tx + 0.5)), int(math.floor(off_y + ty + 0.5))
            if 0 <= tiy < target_h and 0 <= tix < target_w:
                spatial[13, tiy, tix] = max(spatial[13, tiy, tix], eta)
                spatial[7, tiy, tix] = max(spatial[7, tiy, tix], urgency)
                spatial[8, tiy, tix] = max(spatial[8, tiy, tix], rad_norm)
                spatial[23, tiy, tix] = max(spatial[23, tiy, tix], fuse_long)
            cix, ciy = int(math.floor(off_x + b.x + 0.5)), int(math.floor(off_y + b.y + 0.5))
            if 0 <= ciy < target_h and 0 <= cix < target_w:
                spatial[14, ciy, cix] = 1.0
            continue

        ix, iy = int(math.floor(off_x + b.x + 0.5)), int(math.floor(off_y + b.y + 0.5))
        if 0 <= iy < target_h and 0 <= ix < target_w:
            spatial[6, iy, ix] = 1.0
            if urgency > spatial[7, iy, ix]:
                spatial[7, iy, ix] = urgency
            if rad_norm > spatial[8, iy, ix]:
                spatial[8, iy, ix] = rad_norm
            if fuse_long > spatial[23, iy, ix]:
                spatial[23, iy, ix] = fuse_long
            if b.owner == pid:
                spatial[9, iy, ix] = 1.0
            if pid in b.ghosts:
                spatial[10, iy, ix] = 1.0
            if b.vx != 0.0 or b.vy != 0.0:
                spatial[11, iy, ix] = _clip(b.vx / max_kick, -1.0, 1.0)
                spatial[12, iy, ix] = _clip(b.vy / max_kick, -1.0, 1.0)

    for cell_idx, rem in s.flames.items():
        fx = off_x + (cell_idx % w)
        fy = off_y + (cell_idx // w)
        if 0 <= fy < target_h and 0 <= fx < target_w:
            spatial[15, fy, fx] = _clip(rem / flame_max, 0.0, 1.0)

    for it in s.items:
        ch = _ITEM_CHANNEL.get(it.kind)
        if ch is not None:
            ix, iy = off_x + it.x, off_y + it.y
            if 0 <= iy < target_h and 0 <= ix < target_w:
                spatial[ch, iy, ix] = 1.0
                if getattr(it, "protect", 0.0) > 0.0 or getattr(it, "spawn_step", -1) == s.steps:
                    spatial[24, iy, ix] = 1.0

    if out_sc is None:
        scalars = np.zeros(OBS_SCALAR_DIM, dtype=np.float32)
    else:
        scalars = out_sc
        scalars.fill(0.0)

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
        # Historyczne sloty pozostają zerowe: legalność akcji nie jest podpowiadana sieci.
        scalars[6] = 0.0
        scalars[7] = _clip(me_p.throw_cd / throw_cd_max, 0.0, 1.0)
        scalars[8] = 0.0
        scalars[9] = _clip(me_p.vx / max_spd, -1.0, 1.0)
        scalars[10] = _clip(me_p.vy / max_spd, -1.0, 1.0)
        scalars[11] = float(me_p.face[0])
        scalars[12] = float(me_p.face[1])
        scalars[13] = _clip((me_p.x - cx) * 2.0, -1.0, 1.0)
        scalars[14] = _clip((me_p.y - cy) * 2.0, -1.0, 1.0)
        scalars[15] = float(held[0])
        scalars[16] = float(held[1])
        scalars[17] = _clip(1.0 - s.time / max(1.0, float(cfg.match_seconds)), 0.0, 1.0)

    me_x = me_p.x if me_p is not None else 0.0
    me_y = me_p.y if me_p is not None else 0.0
    # Sloty są stałe względem numeru miejsca, nie zmieniają się wraz z odległością/życiem.
    enemies = sorted((p for p in s.players if p.id != pid), key=lambda other: other.id)

    for slot, other in enumerate(enemies[:OBS_ENEMY_SLOTS]):
        base = OBS_SCALAR_SELF + slot * OBS_ENEMY_FEAT
        ost = other.stats
        scalars[base + 0] = 1.0 if other.alive else 0.0
        scalars[base + 1] = ost.max_bombs / max_bombs
        scalars[base + 2] = ost.radius / max_rad
        scalars[base + 3] = ost.speed / max_spd
        scalars[base + 4] = 1.0 if ost.can_kick else 0.0
        scalars[base + 5] = ost.throw_range / max_throw_r
        # Martwy gracz nie zajmuje pola ani nie jest przeszkodą. Nie przekazuj modelowi jego
        # ostatniej pozycji lub prędkości jako sygnału przestrzennego.
        if other.alive:
            scalars[base + 6] = _clip(other.vx / max_spd, -1.0, 1.0)
            scalars[base + 7] = _clip(other.vy / max_spd, -1.0, 1.0)
            scalars[base + 8] = _clip((other.x - me_x) / float(target_w), -1.0, 1.0)
            scalars[base + 9] = _clip((other.y - me_y) / float(target_h), -1.0, 1.0)
            free = max(0, ost.max_bombs - other.bombs_used)
            scalars[OBS_SCALAR_V6 + OBS_SCALAR_RULES + slot] = free / max_bombs
            ext = OBS_SCALAR_V9 + slot * OBS_ENEMY_EXT_FEAT
            scalars[ext + 0] = float(other.face[0])
            scalars[ext + 1] = float(other.face[1])
            scalars[ext + 2] = _clip(other.throw_cd / throw_cd_max, 0.0, 1.0)

        role_base = OBS_SCALAR_BASE_DIM + slot * OBS_ENEMY_ID_KIND_FEAT
        scalars[role_base] = float(other.id) / 3.0
        kind = str(getattr(other, "kind", "human"))
        if kind in OPPONENT_KINDS:
            scalars[role_base + 1 + OPPONENT_KINDS.index(kind)] = 1.0

    if cfg.powerups:
        for i, kind in enumerate(POWERUP_KEYS):
            scalars[OBS_SCALAR_V6 + i] = 1.0 if kind in cfg.powerup_kinds else 0.0
    rules = OBS_SCALAR_V6 + len(POWERUP_KEYS)
    scalars[rules] = float(cfg.powerup_rate) if cfg.powerups and cfg.powerup_kinds else 0.0
    scalars[rules + 1] = _clip(cfg.fuse_seconds / FUSE_MAX_S, 0.0, 1.0)
    scalars[rules + 2] = _clip((float(cfg.match_seconds) - s.time) / MATCH_REF_S, 0.0, 1.0)
    scalars[OBS_SCALAR_BOARD_W] = float(w) / CANONICAL_W
    scalars[OBS_SCALAR_BOARD_H] = float(h) / CANONICAL_H
    scalars[OBS_SCALAR_PLAYER_COUNT] = float(len(s.players)) / 4.0
    scalars[OBS_SCALAR_SELF_SEAT] = float(pid) / 3.0

    return spatial, scalars


def extract_observation_v2_discrete(
    state: GameState, me: int, cfg: Any,
) -> tuple[np.ndarray, np.ndarray]:
    """Obserwacja dla silnika dyskretnego: stan przepisany na widok RtGame (bez symulacji).

    Uwaga: model realtime trenowany bez odrzutu i ruchomych przeszkód pracuje tu poza swoją domeną.
    Ruchome przeszkody są rzutowane na warstwę ścian (blokują ruch i ogień), a prędkości po odrzucie
    przeliczane są na pola/s spójnie z bombami.
    """
    from bomberman.engine import physics

    raw_items = getattr(state, "items", None) or []
    items = [
        RtItem(it.id, it.kind, it.x, it.y, protect=float(getattr(it, "protect", 0.0)))
        for it in raw_items
    ]
    rt_meta = getattr(state, "rt", None) or {}
    has_powerups = bool(rt_meta.get("powerups_enabled", bool(items)))
    rt_cfg = RealtimeConfig(
        game=cfg,
        powerups=has_powerups,
        powerup_rate=float(rt_meta.get("powerup_rate", 0.3 if has_powerups else 0.0)),
        powerup_kinds=tuple(rt_meta.get("powerup_kinds", POWERUP_KEYS)),
    )
    tick_s = rt_cfg.tick_seconds
    grid = list(state.grid)
    for obs in state.obstacles:
        for cell in physics.obstacle_cells(obs, state.width):
            if 0 <= cell < len(grid):
                grid[cell] = WALL
    players = []
    for p in state.players:
        stats = PlayerStats(
            max_bombs=p.effective_max_bombs(cfg), radius=p.effective_bomb_radius(cfg), speed=rt_cfg.base_speed,
            can_kick=p.has_kick(cfg), can_throw=int(p.can_throw or 0),
        )
        rp = RtPlayer(p.id, p.x, p.y, stats, alive=p.alive, bombs_used=p.bombs_used,
                      kind=getattr(p, "kind", "human"))
        rp.vx = p.vx / tick_s
        rp.vy = p.vy / tick_s
        if p.vx or p.vy:
            if abs(p.vx) >= abs(p.vy):
                rp.face = (1 if p.vx > 0 else -1, 0)
            else:
                rp.face = (0, 1 if p.vy > 0 else -1)
        players.append(rp)
    bombs = []
    for b in state.bombs:
        cell = (int(b.x + 0.5), int(b.y + 0.5))
        bombs.append(RtBomb(b.id, b.owner, b.x, b.y, b.timer * tick_s, b.radius, b.vx / tick_s, b.vy / tick_s,
                            ghosts={p.id for p in players if p.alive and p.cell == cell}))
    view = RtGame.__new__(RtGame)
    view.cfg = rt_cfg
    view.game_cfg = cfg
    view.half = rt_cfg.hitbox / 2.0
    view.controls = [Control() for _ in players]
    view.events = []
    view.state = RtState(
        state.width, state.height, grid, list(state.floor or ["g"] * len(grid)), players,
        bombs=bombs, items=items, flames={c: t * tick_s for c, t in state.flames.items()},
        time=rt_cfg.match_seconds * min(1.0, state.tick / max(1, cfg.max_ticks)),
    )
    return extract_observation_v2(view, me)
