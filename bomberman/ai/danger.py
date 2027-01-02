"""Przewidywanie zagrożeń.

`predict()` przewija kopię stanu o kilka ticków tą samą funkcją `step()`, której używa gra,
zakładając, że gracze stoją w miejscu i nie kładą nowych bomb ("pasywna przyszłość").
Reakcje łańcuchowe, ślizgające się bomby, odbicia i ruchome przeszkody trafiają więc
do predykcji bez dodatkowego kodu.

`escape_path()` to BFS po stanach (pole, tick) na tej osi czasu.
"""

from __future__ import annotations

import heapq
import math
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

from bomberman.ai.rt_physics import (
    cell_floor_char as _cell_floor_char,
    rt_effective_cfg,
    rt_step_cfg_for_bombs as _rt_step_cfg_for_bombs,
)
from bomberman.config import GameConfig
from bomberman.engine import physics
from bomberman.engine.rules import bomb_at, obstacle_at, step
from bomberman.engine.state import BOX, DIR4, EMPTY, WALL, Action, Bomb, Cell, GameState
from bomberman.realtime.terrain import terrain_of

RT_REACTION_MARGIN_S = 0.20


def _stay_actions(sim: GameState) -> tuple[Action, ...]:
    return (Action.STAY,) * len(sim.players)


@dataclass(slots=True)
class TickInfo:
    grid: list[int]
    flames: set[Cell]
    occupied: set[Cell]                          # bomby i ruchome przeszkody na końcu ticku
    players: tuple[Cell, ...]                    # pola graczy (-1, gdy gracz nie żyje)
    knocks: dict[Cell, tuple[int, int, float]]   # pole -> (dx, dy, J): odrzut w tym ticku
    obstacles: set[Cell] = field(default_factory=set)  # ruchome przeszkody (bez bomb)


@dataclass(slots=True)
class OpponentEscapeInfo:
    """Deterministyczna analiza ucieczki przeciwnika z uwzględnieniem jego umiejętności."""
    walk_area: set[Cell]
    can_kick_escape: bool
    can_throw_escape: bool
    hard_trapped: bool
    kick_escape_actions: tuple[Action, ...] = ()


def rt_dir_state(dx: int, dy: int) -> int:
    """Koduje wektor kroku `(dx, dy)` na 5-stanowy kierunek `rt_escape_path`: 0=STOP, 1=+X, 2=-X, 3=+Y, 4=-Y."""
    if dx > 0:
        return 1
    if dx < 0:
        return 2
    if dy > 0:
        return 3
    if dy < 0:
        return 4
    return 0


def rt_ice_penalties(speed: float) -> tuple[float, float]:
    """Analityczny narzut czasowy `(start_s, turn_s)` dla ruchu na lodzie jako funkcja prędkości."""
    ice = terrain_of("i")
    v = max(0.5, float(speed))
    start_s = max(0.08, v / (2.0 * max(1.0, ice.accel)))
    turn_s = max(0.14, v / (2.0 * max(1.0, ice.accel)) + v / (2.0 * max(1.0, ice.skid_brake)))
    return start_s, turn_s


def _rt_accel_travel_time(dist: float, v_max: float, accel: float) -> float:
    """Czas pokonania odległości `dist` od spoczynku do `v_max` z przyspieszeniem `accel`."""
    if dist <= 0.0:
        return 0.0
    v = max(0.5, v_max)
    if accel >= 1e5:
        return dist / v
    s_acc = (v * v) / (2.0 * accel)
    if dist <= s_acc:
        return math.sqrt(2.0 * dist / accel)
    return (v / accel) + (dist - s_acc) / v


def _rt_step_times(
    dist: float,
    v_max: float,
    c_terr: Any,
    n_terr: Any,
    v0_along: float = 0.0,
    v0_perp: float = 0.0,
    *,
    is_turn90: bool = False,
) -> tuple[float, float]:
    """Dokładny czas `(dt_full, dt_exit)` dla jednego kroku w silniku 60 Hz (`RtGame`).

    `dt_exit` to czas do opuszczenia bieżącej komórki (`dist - 0.5` w kierunku ruchu).
    Dla lodu (`accel=14, skid_brake=26`) i piasku (`accel=30, skid_brake=50`) błąd < 0.016 s.
    """
    v = max(0.5, float(v_max))
    a_eff = min(float(c_terr.accel), float(n_terr.accel))
    skid_eff = max(1.0, float(c_terr.skid_brake))
    d_exit = max(0.0, dist - 0.5)

    if c_terr.key == "i" and v0_along < -0.3:
        # Zawrót 180° na lodzie: wyhamowanie z pędu + droga przelotu s_over + powrót
        v_rev = min(v, abs(v0_along))
        t_stop = v_rev / skid_eff
        s_over = (v_rev * v_rev) / (2.0 * skid_eff)
        return (
            t_stop + _rt_accel_travel_time(dist + s_over, v, a_eff),
            t_stop + _rt_accel_travel_time(d_exit + s_over, v, a_eff),
        )

    if c_terr.key == "i" and is_turn90 and abs(v0_perp) > 0.3:
        # Skręt 90° na lodzie (po naprawie lookahead braking w BotDriver._steer):
        # wytracenie pędu prostopadłego przed wejściem w pas docelowy + start z zera w nowej osi
        vp = min(v, abs(v0_perp))
        t_settle = 1.15 * (vp / skid_eff) + 0.05
        return (
            t_settle + _rt_accel_travel_time(dist, v, a_eff),
            t_settle + _rt_accel_travel_time(d_exit, v, a_eff),
        )

    if v0_along >= v * 0.90:
        return dist / v, d_exit / v

    if v0_along > 0.3 and a_eff < 1e5:
        # Ruch w tej samej osi z częściowym rozpędem początkowym
        v0 = min(v, v0_along)
        s_acc = max(0.0, (v * v - v0 * v0) / (2.0 * a_eff))
        t_acc = (v - v0) / a_eff

        def _t_from_v0(d: float) -> float:
            if d <= 0.0:
                return 0.0
            if d <= s_acc:
                return (math.sqrt(v0 * v0 + 2.0 * a_eff * d) - v0) / a_eff
            return t_acc + (d - s_acc) / v

        return _t_from_v0(dist), _t_from_v0(d_exit)

    # Start ze spoczynku (obejmuje spójnie lód i piasek ze skończonym przyspieszeniem)
    return _rt_accel_travel_time(dist, v, a_eff), _rt_accel_travel_time(d_exit, v, a_eff)


def rt_step_travel_time(
    state: GameState,
    pid: int,
    src: Cell,
    dst: Cell,
    *,
    me: int | None = None,
) -> float:
    """Dokładny czas (w sekundach) przejścia gracza `pid` z bieżącej pozycji do środka sąsiedniej komórki `dst`."""
    rt = getattr(state, "rt", None) or {}
    w = state.width
    floor = state.floor
    base_speed = float(rt.get("base_speed", 4.0))
    speeds = rt.get("player_speeds") or []
    p_speed = max(0.5, float(speeds[pid]) if pid < len(speeds) else base_speed)
    c_terr = terrain_of(floor[src]) if (floor is not None and 0 <= src < len(floor)) else terrain_of("g")
    n_terr = terrain_of(floor[dst]) if (floor is not None and 0 <= dst < len(floor)) else terrain_of("g")
    step_speed = max(0.5, p_speed * min(c_terr.speed_mult, n_terr.speed_mult))

    me_pos = rt.get("me_pos")
    # Użyj ciągłego `me_pos` wyłącznie gdy `pid` faktycznie odpowiada `me` (jeśli podano)
    # oraz współrzędne `me_pos` zaokrąglają się do komórki `src`.
    me_id = rt.get("me_id")
    use_me_pos = False
    if (
        me_pos is not None
        and src == state.player_cell(pid)
        and (me is None or pid == me)
        and (me_id is None or int(me_id) == pid)
    ):
        mx, my = float(me_pos[0]), float(me_pos[1])
        if int(my + 0.5) * w + int(mx + 0.5) == src:
            use_me_pos = True

    if use_me_pos and me_pos is not None:
        init_x, init_y, init_vx, init_vy = (float(v) for v in me_pos)
        nx, ny = dst % w, dst // w
        dist_cells = max(0.15, abs(nx - init_x) + abs(ny - init_y))
    else:
        init_vx = init_vy = 0.0
        dist_cells = 1.0

    dx = (dst % w) - (src % w)
    dy = (dst // w) - (src // w)
    v0_along = init_vx * dx + init_vy * dy
    v0_perp = abs(init_vx * dy + init_vy * dx)
    is_turn90 = abs(v0_along) <= 0.3 and v0_perp > 0.3
    dt_s, _ = _rt_step_times(
        dist_cells, step_speed, c_terr, n_terr, v0_along, v0_perp, is_turn90=is_turn90,
    )
    return dt_s


def bomb_slide_endpoint(
    state: GameState,
    cell: Cell,
    dx: int,
    dy: int,
    cfg: GameConfig,
    *,
    ignore_bomb_cell: bool = True,
    max_bounces: int = 4,
) -> tuple[Cell, bool]:
    """Dokładny punkt końcowy ślizgu kopniętej bomby `(final_cell, hit_wall)`.

    W RT stosuje całkowanie półkrokowe (`v² -= μ_cur`, krok, `v² -= μ_nxt`) oraz obsługuje
    odbicia od ścian/przeszkód (`restitution_wall`, do `max_bounces` odbić) zgodnie z `RtGame._slide()`.
    """
    w = state.width
    grid = state.grid
    n_cells = len(grid)
    rt = getattr(state, "rt", None)

    def _is_blocked(nxt: Cell) -> bool:
        if not (0 <= nxt < n_cells) or grid[nxt] != EMPTY:
            return True
        if (not ignore_bomb_cell or nxt != cell) and bomb_at(state, nxt) is not None:
            return True
        if state.obstacles and obstacle_at(state, nxt):
            return True
        return False

    if rt:
        start_terr = terrain_of(_cell_floor_char(state, cell))
        v0 = float(rt.get("kick_speed_rt", 6.0)) * start_terr.kick_mult
        base_mu = float(rt.get("bomb_friction_rt", 6.0))
        rest = float(rt.get("bomb_restitution_rt", cfg.physics.restitution_wall))
        v_sq = v0 * v0
        min_v_sq = 0.09  # MIN_BOMB_SPEED = 0.3 pola/s
        cur = cell
        cur_dx, cur_dy = dx, dy
        hit_wall = False
        bounces = 0
        max_iters = max(state.width, state.height) * 4
        for _ in range(max_iters):
            mu_cur = base_mu * terrain_of(_cell_floor_char(state, cur)).bomb_friction_mult
            if v_sq <= mu_cur:
                return cur, hit_wall
            v_sq -= mu_cur
            nxt = cur + cur_dy * w + cur_dx
            # Ochrona przed zawinięciem wiersza w tablicy 1D
            if cur_dx != 0 and (nxt // w != cur // w):
                blocked = True
                hit_bomb = False
            else:
                hit_bomb = (
                    0 <= nxt < n_cells
                    and grid[nxt] == EMPTY
                    and (not ignore_bomb_cell or nxt != cell)
                    and bomb_at(state, nxt) is not None
                )
                blocked = hit_bomb or _is_blocked(nxt)
            if hit_bomb:
                return cur, True
            if blocked:
                hit_wall = True
                if bounces >= max_bounces:
                    return cur, True
                bounces += 1
                v_sq *= rest * rest
                cur_dx, cur_dy = -cur_dx, -cur_dy
                if v_sq <= min_v_sq:
                    return cur, True
                continue
            cur = nxt
            mu_nxt = base_mu * terrain_of(_cell_floor_char(state, cur)).bomb_friction_mult
            v_sq -= mu_nxt
            if v_sq <= min_v_sq:
                return cur, hit_wall
        return cur, hit_wall

    v0 = float(cfg.physics.kick_speed)
    mu = float(cfg.physics.friction)
    max_slide = max(1, int(v0 * v0 / (2.0 * max(1e-6, mu)))) if mu > 0.0 else max(state.width, state.height)
    cur = cell
    step_d = dy * w + dx
    for _ in range(max_slide):
        nxt = cur + step_d
        if dx != 0 and (nxt // w != cur // w):
            return cur, True
        if _is_blocked(nxt):
            return cur, True
        cur = nxt
    return cur, False


def bomb_slide_distance(
    state: GameState,
    cell: Cell,
    dx: int,
    dy: int,
    cfg: GameConfig,
    *,
    ignore_bomb_cell: bool = True,
) -> tuple[int, bool]:
    """Zasięg ślizgu kopniętej bomby w korytarzu `(net_dist, czy_uderzy_w_przeszkodę)`."""
    w = state.width
    final_cell, hit_wall = bomb_slide_endpoint(
        state, cell, dx, dy, cfg, ignore_bomb_cell=ignore_bomb_cell,
    )
    sx, sy = cell % w, cell // w
    fx, fy = final_cell % w, final_cell // w
    net_dist = (fx - sx) * dx + (fy - sy) * dy
    return max(0, net_dist), hit_wall


def tarjan_articulation_cuts(
    state: GameState,
    opp_cell: Cell,
    *,
    max_pocket: int = 12,
    blocked: set[Cell] | None = None,
) -> dict[Cell, int]:
    """Deterministyczne punkty artykulacji Tarjana O(V + E) odcinające rywala w kieszeni `<= max_pocket`.

    Zwraca mapę `u -> rozmiar_kieszeni` (najmniejsze `sub[v]` dla dzieci `v` spełniających
    `low[v] >= disc[u]` i `has_opp[v]`).
    """
    w = state.width
    grid = state.grid
    n_cells = len(grid)
    if not (0 <= opp_cell < n_cells):
        return {}
    bomb_cells = {int(b.y + 0.5) * w + int(b.x + 0.5) for b in state.bombs} if state.bombs else set()

    # 1. BFS od pozycji wroga -> składowa spójna i najdalszy wierzchołek `u_far`
    dist: dict[Cell, int] = {opp_cell: 0}
    q: deque[Cell] = deque([opp_cell])
    u_far = opp_cell
    max_d = 0
    adj: dict[Cell, list[Cell]] = {}
    while q:
        u = q.popleft()
        du = dist[u]
        if du > max_d or (du == max_d and u < u_far):
            max_d = du
            u_far = u
        ux = u % w
        nbrs: list[Cell] = []
        for dx, dy in DIR4:
            nx = ux + dx
            if not (0 <= nx < w):
                continue
            v = u + dy * w + dx
            if not (0 <= v < n_cells) or grid[v] != EMPTY:
                continue
            if v != opp_cell:
                if v in bomb_cells:
                    continue
                if blocked and v in blocked:
                    continue
                if state.obstacles and obstacle_at(state, v):
                    continue
            nbrs.append(v)
            if v not in dist:
                dist[v] = du + 1
                q.append(v)
        adj[u] = nbrs

    if len(dist) <= 1 or u_far == opp_cell:
        return {}

    # 2. Iteracyjny DFS Tarjana zakorzeniony w `u_far`
    disc: dict[Cell, int] = {}
    low: dict[Cell, int] = {}
    parent: dict[Cell, Cell | None] = {u_far: None}
    sub: dict[Cell, int] = {}
    has_opp: dict[Cell, bool] = {}
    timer = 0
    art_cuts: dict[Cell, int] = {}

    disc[u_far] = low[u_far] = timer
    timer += 1
    sub[u_far] = 1
    has_opp[u_far] = (u_far == opp_cell)
    root_children = 0
    root_opp_subs: list[int] = []
    # Stos: (wierzchołek, indeks następnego sąsiada)
    stack: list[tuple[Cell, int]] = [(u_far, 0)]
    while stack:
        u, idx = stack[-1]
        nbrs = adj.get(u, ())
        if idx < len(nbrs):
            stack[-1] = (u, idx + 1)
            v = nbrs[idx]
            if v not in disc:
                if u == u_far:
                    root_children += 1
                parent[v] = u
                disc[v] = low[v] = timer
                timer += 1
                sub[v] = 1
                has_opp[v] = (v == opp_cell)
                stack.append((v, 0))
            elif v != parent[u]:
                if disc[v] < low[u]:
                    low[u] = disc[v]
        else:
            stack.pop()
            pu = parent[u]
            if pu is not None:
                if low[u] < low[pu]:
                    low[pu] = low[u]
                sub[pu] += sub[u]
                if has_opp[u]:
                    has_opp[pu] = True
                if pu == u_far:
                    if pu != opp_cell and has_opp[u] and sub[u] <= max_pocket:
                        root_opp_subs.append(sub[u])
                elif pu != opp_cell and low[u] >= disc[pu] and has_opp[u] and sub[u] <= max_pocket:
                    prev = art_cuts.get(pu)
                    if prev is None or sub[u] < prev:
                        art_cuts[pu] = sub[u]
    if root_children >= 2 and root_opp_subs:
        art_cuts[u_far] = min(root_opp_subs)
    return art_cuts


def escape_bottlenecks(state: GameState, target_area: set[Cell], opp_cell: Cell) -> set[Cell]:
    """Wyznacza wąskie gardła wokół `target_area` (algorytm Tarjana + granica kieszeni dla małych obszarów)."""
    if not target_area:
        return set()
    cuts = tarjan_articulation_cuts(state, opp_cell, max_pocket=12)
    candidates = set(cuts.keys())
    if len(target_area) <= 6:
        w, h = state.width, state.height
        grid = state.grid
        n_cells = len(grid)
        for c in target_area:
            if not (0 <= c < n_cells):
                continue
            if c != opp_cell and grid[c] == EMPTY and bomb_at(state, c) is None:
                candidates.add(c)
            cx, cy = c % w, c // w
            for dx, dy in DIR4:
                nx, ny = cx + dx, cy + dy
                if not (0 <= nx < w and 0 <= ny < h):
                    continue
                n = ny * w + nx
                if grid[n] == EMPTY and bomb_at(state, n) is None:
                    if not (state.obstacles and obstacle_at(state, n)):
                        candidates.add(n)
    return candidates


def _snapshot(sim: GameState, knocks: dict[Cell, tuple[int, int, float]],
              extra_flames: set[Cell] | None = None) -> TickInfo:
    w = sim.width
    obs_cells: set[Cell] = set()
    for o in sim.obstacles:
        obs_cells.update(physics.obstacle_cells(o, w))
    occupied = {int(b.y + 0.5) * w + int(b.x + 0.5) for b in sim.bombs} | obs_cells
    players = tuple(
        sim.player_cell(i) if sim.players[i].alive else -1 for i in range(len(sim.players))
    )
    flames = set(sim.flames)
    if extra_flames:
        flames |= extra_flames
    return TickInfo(sim.grid[:], flames, occupied, players, knocks, obs_cells)


def _unshielded_cross(grid: list[int], w: int, x: int, y: int, radius: int) -> set[Cell]:
    """Krzyż ognia bez osłony ruchomych przeszkód (zatrzymują go tylko ściany i skrzynie)."""
    h = len(grid) // w
    center = y * w + x
    cells = {center}
    for dx, dy in DIR4:
        nx, ny = x, y
        for _ in range(radius):
            nx += dx
            ny += dy
            if not (0 <= nx < w and 0 <= ny < h):
                break
            c = ny * w + nx
            if grid[c] == WALL:
                break
            cells.add(c)
            if grid[c] == BOX:
                break
    return cells


def predict(state: GameState, horizon: int, cfg: GameConfig, absent: int | None = None) -> list[TickInfo]:
    """Oś czasu: element 0 to stan bieżący, element t to stan po t tickach bez nowych akcji.

    Symulacja kończy się wcześniej, gdy na planszy nie ma już bomb ani ognia.
    Przy ruchomych przeszkodach ogień jest liczony tak, jakby przeszkody nie osłaniały:
    przeszkoda zawraca przed graczem, więc osłona z "pasywnej przyszłości" jest niepewna.
    `absent`: gracz usuwany z symulacji. Bot, który planuje własny ruch, nie powinien zakładać,
    że stojąc w miejscu zatrzyma ślizgające się bomby albo zawróci ruchomą przeszkodę.
    """
    sim = state.clone()
    if absent is not None:
        sim.players[absent].alive = False
    timeline = [_snapshot(sim, {})]
    knockback = cfg.physics.knockback
    unshield = bool(sim.obstacles)
    is_rt = bool(getattr(sim, "rt", None))
    w = sim.width
    lingering: list[tuple[int, set[Cell]]] = []
    need_blasts = knockback or unshield
    for t in range(1, horizon + 1):
        if not sim.bombs and not sim.flames:
            break
        grid_before = sim.grid[:] if need_blasts else sim.grid
        step_cfg = _rt_step_cfg_for_bombs(cfg, sim) if is_rt else cfg
        blasts: list[tuple[int, int, int, list[tuple[int, int]]]] = []
        step(sim, _stay_actions(sim), step_cfg, record=False, blasts_out=blasts if need_blasts else None)
        knocks: dict[Cell, tuple[int, int, float]] = {}
        if knockback and blasts:
            for cell, dx, dy, impulse in physics.knock_targets(sim, cfg, blasts, grid=grid_before):
                if cell not in knocks or impulse > knocks[cell][2]:
                    knocks[cell] = (dx, dy, impulse)
        extra: set[Cell] = set()
        if unshield:
            for bx, by, rad, _open_dirs in blasts:
                cross = _unshielded_cross(grid_before, w, bx, by, rad)
                lingering.append((t + cfg.flame_duration - 1, cross))
            lingering = [(until, cells) for until, cells in lingering if until >= t]
            for _, cells in lingering:
                extra |= cells
        timeline.append(_snapshot(sim, knocks, extra))
    return timeline


def with_kick_threats(state: GameState, me: int, timeline: list[TickInfo], cfg: GameConfig,
                      reach: dict[Cell, int]) -> list[TickInfo]:
    """Oś czasu uzupełniona o ogień bomb, które przeciwnik zdąży kopnąć.

    `reach`: pole -> najwcześniejszy tick, w którym przeciwnik może tam stanąć. Dla każdej nieruchomej
    bomby i każdego pola, z którego da się ją kopnąć, symulujemy kopnięcie w najwcześniejszym możliwym
    ticku, raz z graczem `me` stojącym w miejscu, a raz bez niego (bo gracz ucieka i nie zatrzyma bomby).
    Wynik to suma ognia i pól zajętych przez bomby ze wszystkich scenariuszy (predykcja pesymistyczna).
    """
    can_any_opp_kick = any(p.alive and p.id != me and p.has_kick(cfg) for p in state.players)
    if not can_any_opp_kick or not state.bombs or not reach:
        return timeline
    w = state.width
    horizon = len(timeline) - 1
    is_rt = bool(getattr(state, "rt", None))
    fire: list[set[Cell]] = [set() for _ in timeline]
    taken: list[set[Cell]] = [set() for _ in timeline]
    h_grid = state.height
    absent_modes = (False, True) if state.obstacles else (True,)
    for b in state.bombs:
        if b.vx or b.vy:
            continue
        bx, by = int(b.x + 0.5), int(b.y + 0.5)
        cell = by * w + bx
        b_cfg = rt_effective_cfg(cfg, state, _cell_floor_char(state, cell)) if is_rt else cfg
        for dx, dy in DIR4:
            kx, ky = bx - dx, by - dy
            fx, fy = bx + dx, by + dy
            if not (0 <= kx < w and 0 <= ky < h_grid and 0 <= fx < w and 0 <= fy < h_grid):
                continue
            d = reach.get(ky * w + kx)
            if d is None or d >= b.timer or d >= horizon:
                continue
            front = fy * w + fx
            if state.grid[front] != EMPTY or bomb_at(state, front) is not None:
                continue
            if state.obstacles and obstacle_at(state, front):
                continue
            base = state.clone()
            for _ in range(d):
                step(base, _stay_actions(base), _rt_step_cfg_for_bombs(cfg, base) if is_rt else cfg, record=False)
            for absent in absent_modes:
                sim = base.clone()
                target = next((x for x in sim.bombs if x.id == b.id), None)
                if target is None or target.vx or target.vy:
                    break
                tx, ty = int(target.x + 0.5), int(target.y + 0.5)
                t_cell = ty * w + tx
                tfx, tfy = tx + dx, ty + dy
                if not (0 <= tfx < w and 0 <= tfy < h_grid):
                    break
                t_front = tfy * w + tfx
                if sim.grid[t_front] != EMPTY or bomb_at(sim, t_front) is not None:
                    break
                if sim.obstacles and obstacle_at(sim, t_front):
                    break
                if absent:
                    sim.players[me].alive = False
                kick_cfg = rt_effective_cfg(cfg, sim, _cell_floor_char(sim, t_cell)) if is_rt else b_cfg
                physics.kick(target, dx, dy, kick_cfg)
                sub = predict(sim, horizon - d, kick_cfg)
                for i in range(1, len(sub)):
                    fire[d + i] |= sub[i].flames
                    taken[d + i] |= sub[i].occupied
    if not any(fire) and not any(taken):
        return timeline
    return [replace(info, flames=info.flames | fire[t], occupied=info.occupied | taken[t])
            if fire[t] or taken[t] else info for t, info in enumerate(timeline)]


def _rt_find_landing(state: GameState, cx: int, cy: int, dx: int, dy: int, reach: int,
                     ignore_bomb_id: int | None = None) -> tuple[int, int] | None:
    """Odpowiednik `RtGame._find_landing` na dyskretnej siatce."""
    w, h = state.width, state.height
    for dist in range(reach, 0, -1):
        tx, ty = cx + dx * dist, cy + dy * dist
        if not (0 <= tx < w and 0 <= ty < h):
            continue
        cell = ty * w + tx
        if state.grid[cell] != EMPTY:
            continue
        if any(b.id != ignore_bomb_id and int(b.x + 0.5) == tx and int(b.y + 0.5) == ty for b in state.bombs):
            continue
        return tx, ty
    return None


def with_throw_threats(state: GameState, me: int, timeline: list[TickInfo], cfg: GameConfig) -> list[TickInfo]:
    """Oś czasu uzupełniona o ogień bomb, które żywy przeciwnik z `can_throw` może rzucić (tryb RT).

    Aktywne wyłącznie gdy `state.rt` zawiera `player_throw_levels` oraz przeciwnik ma `can_throw > 0`
    i stoi na nieruchomej bombie z gotowym czasem odnowienia (`throw_cd <= 0.35`).
    """
    rt = getattr(state, "rt", None)
    if not rt or not state.bombs:
        return timeline
    throw_levels = rt.get("player_throw_levels")
    throw_cds = rt.get("player_throw_cds")
    if not throw_levels:
        return timeline
    w = state.width
    horizon = len(timeline) - 1
    tick_s = float(rt.get("tick_seconds", 0.3))
    throw_range_1 = int(rt.get("throw_range", 2))
    throw_range_2 = int(rt.get("throw_range_lv2", 3))
    fire: list[set[Cell]] = [set() for _ in timeline]
    taken: list[set[Cell]] = [set() for _ in timeline]
    any_added = False

    for p in state.players:
        if p.id == me or not p.alive:
            continue
        lv = int(throw_levels[p.id]) if p.id < len(throw_levels) else int(p.can_throw or 0)
        if lv <= 0:
            continue
        cd = float(throw_cds[p.id]) if (throw_cds and p.id < len(throw_cds)) else 0.0
        if cd > 0.35:
            continue
        px, py = int(p.x + 0.5), int(p.y + 0.5)
        b_under = next(
            (b for b in state.bombs if not b.moving and int(b.x + 0.5) == px and int(b.y + 0.5) == py),
            None,
        )
        if b_under is None:
            continue
        reach_len = throw_range_2 if lv >= 2 else throw_range_1
        min_land_t = max(1, int(round(0.35 / max(1e-6, tick_s))))
        if b_under.timer <= 0:
            continue
        for dx, dy in DIR4:
            spot = _rt_find_landing(state, px, py, dx, dy, reach_len, ignore_bomb_id=b_under.id)
            if spot is None:
                continue
            sim = state.clone()
            target = next((x for x in sim.bombs if x.id == b_under.id), None)
            if target is None:
                continue
            sim.bombs = [x for x in sim.bombs if x.id != b_under.id]
            land_t = min(min_land_t, horizon)
            for _ in range(land_t):
                step(sim, _stay_actions(sim), _rt_step_cfg_for_bombs(cfg, sim), record=False)
            target.x, target.y = float(spot[0]), float(spot[1])
            target.vx = target.vy = 0.0
            target.moved = True
            target.timer = max(1, target.timer - land_t)
            sim.bombs.append(target)
            land_cell = spot[1] * w + spot[0]
            if land_t < len(taken):
                taken[land_t].add(land_cell)
                any_added = True
            sub = predict(sim, max(0, horizon - land_t), cfg, absent=me)
            for i in range(1, len(sub)):
                tt = land_t + i
                if tt < len(taken):
                    taken[tt] |= sub[i].occupied
                    if sub[i].flames:
                        fire[tt] |= sub[i].flames
                        any_added = True

    if not any_added:
        return timeline
    return [replace(info, flames=info.flames | fire[t], occupied=info.occupied | taken[t])
            if fire[t] or taken[t] else info for t, info in enumerate(timeline)]


def speed_weighted_reach(state: GameState, me: int, horizon: int, cfg: GameConfig,
                         start: Cell | None = None) -> dict[Cell, int]:
    """Najwcześniejszy tick logiczny, w którym przeciwnik może stanąć na polu z uwzględnieniem prędkości i terenu.

    W trybie klasycznym (`state.rt is None`) deleguje do `opponent_reach()`.
    """
    rt = getattr(state, "rt", None)
    if not rt or "player_speeds" not in rt:
        return opponent_reach(state, me, horizon, start=start)
    speeds = rt["player_speeds"]
    base_speed = float(rt.get("base_speed", 4.0))
    tick_s = float(rt.get("tick_seconds", 0.3))
    w = state.width
    max_t_s = horizon * tick_s
    floor = state.floor

    if start is not None:
        opp_speeds = [float(speeds[p.id]) for p in state.players if p.id != me and p.alive and p.id < len(speeds)]
        opp_sources = [(start, max(opp_speeds) if opp_speeds else base_speed)]
    else:
        opp_sources = [
            (state.player_cell(p.id), float(speeds[p.id]) if p.id < len(speeds) else base_speed)
            for p in state.players if p.id != me and p.alive
        ]
    if not opp_sources:
        return {}

    best_s: dict[Cell, float] = {}
    for s_cell, p_speed in opp_sources:
        eff_base = max(0.5, p_speed)
        s_dist: dict[Cell, float] = {s_cell: 0.0}
        heap: list[tuple[float, Cell]] = [(0.0, s_cell)]
        while heap:
            t_s, c = heapq.heappop(heap)
            if t_s > s_dist.get(c, 1e9) + 1e-9:
                continue
            cx, cy = c % w, c // w
            for dx, dy in DIR4:
                nx, ny = cx + dx, cy + dy
                if not (0 <= nx < w and 0 <= ny < state.height):
                    continue
                n = ny * w + nx
                if not (0 <= n < len(state.grid)) or state.grid[n] != EMPTY or bomb_at(state, n) is not None:
                    continue
                if state.obstacles and obstacle_at(state, n):
                    continue
                terr = terrain_of(floor[n]) if (floor is not None and 0 <= n < len(floor)) else terrain_of("g")
                dt_s = 1.0 / max(0.5, eff_base * terr.speed_mult)
                nt_s = t_s + dt_s
                if nt_s > max_t_s + 1e-9:
                    continue
                if nt_s < s_dist.get(n, 1e9) - 1e-9:
                    s_dist[n] = nt_s
                    heapq.heappush(heap, (nt_s, n))
        for c, t_s in s_dist.items():
            if c not in best_s or t_s < best_s[c]:
                best_s[c] = t_s

    return {c: math.ceil(t_s / max(1e-6, tick_s) - 1e-9) if t_s > 1e-9 else 0 for c, t_s in best_s.items()}


def speed_weighted_reach_s(state: GameState, me: int, max_t_s: float) -> dict[Cell, float]:
    """Najwcześniejszy ciągły czas (w sekundach), w którym żywy przeciwnik może stanąć na polu."""
    rt = getattr(state, "rt", None)
    if not rt or "player_speeds" not in rt:
        return {}
    speeds = rt["player_speeds"]
    base_speed = float(rt.get("base_speed", 4.0))
    w = state.width
    floor = state.floor
    opp_sources = [
        (state.player_cell(p.id), float(speeds[p.id]) if p.id < len(speeds) else base_speed)
        for p in state.players if p.id != me and p.alive
    ]
    if not opp_sources:
        return {}
    best_s: dict[Cell, float] = {}
    for s_cell, p_speed in opp_sources:
        eff_base = max(0.5, p_speed)
        s_dist: dict[Cell, float] = {s_cell: 0.0}
        heap: list[tuple[float, Cell]] = [(0.0, s_cell)]
        while heap:
            t_s, c = heapq.heappop(heap)
            if t_s > s_dist.get(c, 1e9) + 1e-9:
                continue
            cx, cy = c % w, c // w
            for dx, dy in DIR4:
                nx, ny = cx + dx, cy + dy
                if not (0 <= nx < w and 0 <= ny < state.height):
                    continue
                n = ny * w + nx
                if not (0 <= n < len(state.grid)) or state.grid[n] != EMPTY or bomb_at(state, n) is not None:
                    continue
                if state.obstacles and obstacle_at(state, n):
                    continue
                terr = terrain_of(floor[n]) if (floor is not None and 0 <= n < len(floor)) else terrain_of("g")
                nt_s = t_s + 1.0 / max(0.5, eff_base * terr.speed_mult)
                if nt_s > max_t_s + 1e-9:
                    continue
                if nt_s < s_dist.get(n, 1e9) - 1e-9:
                    s_dist[n] = nt_s
                    heapq.heappush(heap, (nt_s, n))
        for c, t_s in s_dist.items():
            if c not in best_s or t_s < best_s[c]:
                best_s[c] = t_s
    return best_s


def opponent_reach(state: GameState, me: int, horizon: int,
                   start: Cell | None = None) -> dict[Cell, int]:
    """Najwcześniejszy tick, w którym przeciwnik może stanąć na danym polu.

    `start` pozwala liczyć zasięg na planszy hipotetycznej od wskazanego pola.
    Gdy `start` jest None, funkcja agreguje najkrótszy czas dojścia spośród wszystkich żywych wrogów.
    """
    w = state.width
    if start is not None:
        starts = [start]
    else:
        starts = [state.player_cell(p.id) for p in state.players if p.id != me and p.alive]
        if not starts:
            return {}

    dist: dict[Cell, int] = {}
    for s in starts:
        s_dist = {s: 0}
        queue = deque([s])
        while queue:
            c = queue.popleft()
            d = s_dist[c] + 1
            if d > horizon:
                continue
            cx, cy = c % w, c // w
            for dx, dy in DIR4:
                nx, ny = cx + dx, cy + dy
                if not (0 <= nx < w and 0 <= ny < state.height):
                    continue
                n = ny * w + nx
                if n in s_dist or state.grid[n] != EMPTY or bomb_at(state, n) is not None:
                    continue
                if state.obstacles and obstacle_at(state, n):
                    continue
                s_dist[n] = d
                queue.append(n)
        for c, d in s_dist.items():
            if c not in dist or d < dist[c]:
                dist[c] = d
    return dist


def kickers_reach(state: GameState, me: int, horizon: int, cfg: GameConfig) -> dict[Cell, int]:
    """Najwcześniejszy tick, w którym którykolwiek żywy przeciwnik zdolny do kopania może wejść na pole."""
    w = state.width
    starts = [state.player_cell(p.id) for p in state.players if p.id != me and p.alive and p.has_kick(cfg)]
    if not starts:
        return {}
    dist: dict[Cell, int] = {}
    for s in starts:
        s_dist = {s: 0}
        queue = deque([s])
        while queue:
            c = queue.popleft()
            d = s_dist[c] + 1
            if d > horizon:
                continue
            cx, cy = c % w, c // w
            for dx, dy in DIR4:
                nx, ny = cx + dx, cy + dy
                if not (0 <= nx < w and 0 <= ny < state.height):
                    continue
                n = ny * w + nx
                if n in s_dist or state.grid[n] != EMPTY or bomb_at(state, n) is not None:
                    continue
                if state.obstacles and obstacle_at(state, n):
                    continue
                s_dist[n] = d
                queue.append(n)
        for c, d in s_dist.items():
            if c not in dist or d < dist[c]:
                dist[c] = d
    return dist


def compute_contested_cells(state: GameState, me: int, timeline: list[TickInfo] | None, cfg: GameConfig) -> dict[Cell, int]:
    """Oblicza najkrótszy czas dojścia BFS dla każdego żywego gracza p != me i zapisuje minimum."""
    horizon = (len(timeline) - 1) if timeline is not None else default_horizon(cfg, state)
    return opponent_reach(state, me, horizon, start=None)


def danger_ticks(timeline: list[TickInfo]) -> dict[Cell, int]:
    """Pole -> pierwszy tick (od teraz), w którym pojawi się w nim ogień."""
    first: dict[Cell, int] = {}
    for t in range(1, len(timeline)):
        for c in timeline[t].flames:
            if c not in first:
                first[c] = t
    return first


def in_danger(timeline: list[TickInfo], cell: Cell) -> bool:
    return any(cell in info.flames for info in timeline[1:])


def escape_path(state: GameState, me: int, timeline: list[TickInfo], cfg: GameConfig | None = None,
                start: Cell | None = None, start_t: int = 0,
                best_effort: bool = False, contested: dict[Cell, int] | None = None,
                collect: set[Cell] | None = None,
                stats: dict | None = None,
                step_cost: Callable[[Cell], int] | None = None,
                fire_margin: int = 0) -> list[Cell] | None:
    """Najkrótsza (w tickach) droga do pola, w którym nie grozi już ogień ani odrzut.

    Zwraca listę pól, po jednym na tick (pierwsze to pole startowe), albo None, gdy ucieczki nie ma.
    - `start`, `start_t`: szukanie od innego pola/ticku (np. "czy po tym ruchu da się uciec?").
    - `best_effort`: gdy ucieczki nie ma, zwraca drogę, na której gracz przeżyje najdłużej.
    - `contested`: parametr zgodności ze starszymi wywołaniami. Gracze przechodzą przez siebie,
      więc zajętość pola przez rywala nie ogranicza ścieżki.
    - `collect`: zbiór, do którego trafiają wszystkie bezpieczne pola osiągalne na czas
      ("bezpieczny obszar"); przeszukiwanie nie kończy się wtedy na pierwszym z nich.
    - `step_cost`: liczba ticków potrzebna na wejście na pole (domyślnie 1). Przy koszcie k > 1
      gracz przez k-1 ticków jest jeszcze na polu wyjściowym, a ścieżka ma wtedy mniej pól niż ticków.
    - `fire_margin`: pole jest traktowane jako płonące już `fire_margin` ticków przed ogniem
      (zapas na opóźnienie wykonania ruchu w czasie rzeczywistym).
    """
    if step_cost is not None or fire_margin:
        return _timed_escape_path(state, me, timeline, start, start_t, best_effort, contested,
                                  collect, stats, step_cost or (lambda _c: 1), fire_margin)
    if not state.players[me].alive:
        if stats is not None:
            stats["nodes"] = 0
        return None
    w = state.width
    last = len(timeline) - 1
    src = state.player_cell(me) if start is None else start
    flames_at = [info.flames for info in timeline]

    last_danger: dict[Cell, int] = {}
    for t in range(1, last + 1):
        for c in flames_at[t]:
            last_danger[c] = t
        for c in timeline[t].knocks:
            if last_danger.get(c, 0) < t:
                last_danger[c] = t

    knock_cfg = cfg if cfg is not None and cfg.physics.knockback else None
    init_cell, init_t = src, start_t
    init_prefix: list[Cell] = []
    if 0 < start_t <= last:
        if src in flames_at[start_t] or src in timeline[start_t].obstacles:
            if stats is not None:
                stats["nodes"] = 0
            return None
        if knock_cfg is not None and src in timeline[start_t].knocks:
            slide = physics.slide_cells(src, timeline[start_t].knocks[src], knock_cfg, timeline[start_t], w)
            tt = start_t
            for cell in slide:
                tt += 1
                if tt <= last and cell in flames_at[tt]:
                    if stats is not None:
                        stats["nodes"] = 0
                    return None
            if slide:
                init_prefix = list(slide)
                init_cell, init_t = slide[-1], min(tt, last)

    first_goal = None
    if init_t >= last or init_t >= last_danger.get(init_cell, 0):
        if collect is None or init_t >= last:
            if collect is not None:
                collect.add(init_cell)
            if stats is not None:
                stats["nodes"] = 1
            return [src] + init_prefix
        collect.add(init_cell)
        first_goal = (init_cell, init_t)

    parent: dict[tuple[Cell, int], tuple[tuple[Cell, int], list[Cell]] | None] = {(src, start_t): None}
    if init_prefix:
        parent[(init_cell, init_t)] = ((src, start_t), init_prefix)
    queue = deque([(init_cell, init_t)])
    deepest = (init_cell, init_t)

    def _finish(path: list[Cell] | None) -> list[Cell] | None:
        if stats is not None:
            stats["nodes"] = len(parent)
        return path

    while queue:
        c, t = queue.popleft()
        if t >= last:
            continue
        cur = timeline[t]
        nxt = timeline[t + 1]
        fire = flames_at[t + 1]
        cx, cy = c % w, c // w
        h_grid = state.height
        for dx, dy in (*DIR4, (0, 0)):
            nx, ny = cx + dx, cy + dy
            if not (0 <= nx < w and 0 <= ny < h_grid):
                continue
            n = ny * w + nx
            if n != c:
                if cur.grid[n] != EMPTY or n in cur.occupied:
                    continue
            if n in fire or n in nxt.obstacles:
                continue
            segment = [n]
            node = (n, t + 1)
            if knock_cfg is not None and n in nxt.knocks:
                slide = physics.slide_cells(n, nxt.knocks[n], knock_cfg, nxt, w)
                tt = t + 1
                burned = False
                for cell in slide:
                    tt += 1
                    if tt <= last and cell in flames_at[tt]:
                        burned = True
                        break
                if burned:
                    continue
                if slide:
                    segment += slide
                    node = (slide[-1], min(tt, last))
            if node in parent:
                continue
            parent[node] = ((c, t), segment)
            if node[1] >= last or node[1] >= last_danger.get(node[0], 0):
                if collect is None:
                    return _finish(_reconstruct(parent, node, src))
                collect.add(node[0])
                if first_goal is None:
                    first_goal = node
            if node[1] > deepest[1]:
                deepest = node
            queue.append(node)
    if first_goal is not None:
        return _finish(_reconstruct(parent, first_goal, src))
    if best_effort:
        return _finish(_reconstruct(parent, deepest, src))
    return _finish(None)


def _timed_escape_path(state: GameState, me: int, timeline: list[TickInfo], start: Cell | None,
                       start_t: int, best_effort: bool, contested: dict[Cell, int] | None,
                       collect: set[Cell] | None, stats: dict | None,
                       step_cost: Callable[[Cell], int], fire_margin: int) -> list[Cell] | None:
    """Wariant `escape_path` z kosztem kroku zależnym od pola (Dijkstra po czasie) i marginesem ognia.

    Bez odrzutu: tryb czasu rzeczywistego go nie używa.
    """
    if not state.players[me].alive:
        if stats is not None:
            stats["nodes"] = 0
        return None
    w = state.width
    last = len(timeline) - 1
    src = state.player_cell(me) if start is None else start
    flames_at = [info.flames for info in timeline]

    last_danger: dict[Cell, int] = {}
    for t in range(1, last + 1):
        for c in flames_at[t]:
            last_danger[c] = t

    def burning(cell: Cell, t0: int, t1: int) -> bool:
        """Czy pole płonie w którymkolwiek ticku z [t0, t1] (z marginesem)."""
        for t in range(max(1, t0), min(last, t1 + fire_margin) + 1):
            if cell in flames_at[t]:
                return True
        return False

    def safe_goal(cell: Cell, t: int) -> bool:
        return t >= last or t >= last_danger.get(cell, 0)

    if 0 < start_t <= last and (burning(src, start_t, start_t) or src in timeline[start_t].obstacles):
        if stats is not None:
            stats["nodes"] = 0
        return None

    first_goal = None
    if safe_goal(src, start_t):
        if collect is None or start_t >= last:
            if collect is not None:
                collect.add(src)
            if stats is not None:
                stats["nodes"] = 1
            return [src]
        collect.add(src)
        first_goal = (src, start_t)

    parent: dict[tuple[Cell, int], tuple[tuple[Cell, int], list[Cell]] | None] = {(src, start_t): None}
    heap: list[tuple[int, int, Cell]] = [(start_t, 0, src)]
    order = 0
    deepest = (src, start_t)

    def _finish(path: list[Cell] | None) -> list[Cell] | None:
        if stats is not None:
            stats["nodes"] = len(parent)
        return path

    while heap:
        t, _, c = heapq.heappop(heap)
        if t >= last:
            continue
        cur = timeline[t]
        cx, cy = c % w, c // w
        h_grid = state.height
        for dx, dy in (*DIR4, (0, 0)):
            nx, ny = cx + dx, cy + dy
            if not (0 <= nx < w and 0 <= ny < h_grid):
                continue
            n = ny * w + nx
            k = 1 if n == c else max(1, int(step_cost(n)))
            if n != c:
                if cur.grid[n] != EMPTY or n in cur.occupied:
                    continue
                if k > 1 and (
                    burning(c, t + 1, t + k - 1)
                    or any(c in timeline[tt].obstacles for tt in range(t + 1, min(last, t + k - 1) + 1))
                ):
                    continue
            nt = min(last, t + k)
            if burning(n, nt, nt) or n in timeline[nt].obstacles:
                continue
            node = (n, nt)
            if node in parent:
                continue
            parent[node] = ((c, t), [n])
            if safe_goal(n, nt):
                if collect is None:
                    return _finish(_reconstruct(parent, node, src))
                collect.add(n)
                if first_goal is None:
                    first_goal = node
            if nt > deepest[1]:
                deepest = node
            order += 1
            heapq.heappush(heap, (nt, order, n))
    if first_goal is not None:
        return _finish(_reconstruct(parent, first_goal, src))
    if best_effort:
        return _finish(_reconstruct(parent, deepest, src))
    return _finish(None)


def _reconstruct(parent: dict, node: tuple[Cell, int], src: Cell) -> list[Cell]:
    segments = []
    while parent[node] is not None:
        prev, segment = parent[node]
        segments.append(segment)
        node = prev
    path = [src]
    for segment in reversed(segments):
        path.extend(segment)
    return path


def has_escape(state: GameState, me: int, cfg: GameConfig, horizon: int | None = None,
               timeline: list[TickInfo] | None = None) -> bool:
    """Czy gracz `me` może przeżyć wszystkie przewidywane wybuchy (używane przez metryki)."""
    if not state.players[me].alive:
        return False
    if timeline is None:
        if not state.bombs and not state.flames:
            return True
        timeline = predict(state, horizon or default_horizon(cfg, state), cfg)
    return escape_path(state, me, timeline, cfg) is not None


def default_horizon(cfg: GameConfig, state: GameState | None = None) -> int:
    margin = 4
    if state is None:
        return cfg.bomb_timer + cfg.flame_duration + margin
    timers = [cfg.bomb_timer]
    if state.bombs:
        timers.extend(b.timer for b in state.bombs)
    if state.players:
        timers.extend(p.effective_bomb_timer(cfg) for p in state.players if p.alive)
    return max(timers) + cfg.flame_duration + margin


def _rt_blast_intervals(
    state: GameState,
    cfg: GameConfig,
    extra_bombs: list[tuple[int, int, float, int]] | None = None,
    fire_margin_s: float = 0.0,
) -> tuple[dict[Cell, list[tuple[float, float]]], dict[Cell, float], dict[Cell, float], dict[Cell, float]]:
    """Wyznacza dokładne przedziały czasowe ognia `[t_start, t_end]` w sekundach dla każdej komórki.

    Zwraca:
    - `intervals`: komórka -> posortowana lista przedziałów `(t0, t1)`
    - `last_end`: komórka -> maksymalny czas wygaśnięcia ognia (w s)
    - `bomb_clear`: komórka z bombą -> czas jej detonacji (po nim bomba nie blokuje ruchu)
    - `box_clear`: zniszczona skrzynia -> czas jej zniszczenia (po nim pole jest przechodnie)
    """
    rt = getattr(state, "rt", None) or {}
    w = state.width
    grid = state.grid
    tick_s = float(rt.get("tick_seconds", 0.3))
    flame_s = float(rt.get("flame_seconds", cfg.flame_duration * tick_s))
    raw_fuses: dict[int, float] = rt.get("raw_bomb_fuses") or {}
    raw_flames: dict[int, float] = rt.get("raw_flames") or {}
    flying_eta: dict[int, float] = rt.get("flying_bombs") or {}

    intervals: dict[Cell, list[tuple[float, float]]] = {}
    for c, left in (raw_flames.items() if raw_flames else state.flames.items()):
        t_end = float(left) if raw_flames else float(left) * tick_s
        if t_end > 0.0:
            intervals.setdefault(c, []).append((0.0, t_end + RT_REACTION_MARGIN_S))

    # Zbierz bomby: (id, x, y, fuse_s, radius)
    bomb_list: list[tuple[int, int, int, float, int]] = []
    bomb_clear: dict[Cell, float] = {}
    box_clear: dict[Cell, float] = {}
    for b in state.bombs:
        bx, by = int(b.x + 0.5), int(b.y + 0.5)
        fuse = float(raw_fuses[b.id]) if b.id in raw_fuses else float(b.timer) * tick_s
        bomb_list.append((b.id, bx, by, max(0.0, fuse), int(b.radius)))
        c = by * w + bx
        bomb_clear[c] = max(bomb_clear.get(c, 0.0), max(0.0, fuse))
    if extra_bombs:
        next_id = -1
        for ex, ey, efuse, erad in extra_bombs:
            bomb_list.append((next_id, ex, ey, max(0.0, float(efuse)), int(erad)))
            c = ey * w + ex
            bomb_clear[c] = max(bomb_clear.get(c, 0.0), max(0.0, float(efuse)))
            next_id -= 1

    if bomb_list:
        # Propagacja reakcji łańcuchowych w czasie ciągłym (Dijkstra po czasie wybuchu bomby)
        n_b = len(bomb_list)
        by_cell: dict[Cell, list[int]] = {}
        for i, (_, bx, by, _, _) in enumerate(bomb_list):
            by_cell.setdefault(by * w + bx, []).append(i)

        det_time: list[float] = [b[3] for b in bomb_list]
        # Bomba stojąca w płomieniu wybucha przy t=0; bomba w locie wybucha w chwili lądowania, jeśli płomień jeszcze trwa
        for i, (bid, bx, by, _, _) in enumerate(bomb_list):
            c = by * w + bx
            if c in intervals:
                eta = float(flying_eta.get(bid, 0.0))
                if eta <= 1e-6:
                    if any(t0 <= 1e-6 for t0, _ in intervals[c]):
                        det_time[i] = 0.0
                else:
                    if any(t0 <= eta + 1e-6 <= t1 for t0, t1 in intervals[c]):
                        det_time[i] = min(det_time[i], eta)

        heap: list[tuple[float, int]] = [(det_time[i], i) for i in range(n_b)]
        heapq.heapify(heap)
        processed = [False] * n_b
        while heap:
            t_exp, i = heapq.heappop(heap)
            if processed[i] or t_exp > det_time[i] + 1e-9:
                continue
            processed[i] = True
            _, bx, by, _, rad = bomb_list[i]
            center = by * w + bx
            t0 = max(0.0, t_exp - fire_margin_s)
            t1 = t_exp + flame_s + max(0.05, fire_margin_s * 0.5)
            intervals.setdefault(center, []).append((t0, t1))
            bomb_clear[center] = min(bomb_clear.get(center, t_exp), t_exp)
            for other_i in by_cell.get(center, ()):
                if not processed[other_i] and t_exp < det_time[other_i] - 1e-9:
                    det_time[other_i] = t_exp
                    heapq.heappush(heap, (t_exp, other_i))
            h_grid = state.height
            for dx, dy in DIR4:
                nx, ny = bx, by
                for _ in range(rad):
                    nx += dx
                    ny += dy
                    if not (0 <= nx < w and 0 <= ny < h_grid):
                        break
                    c = ny * w + nx
                    if grid[c] == WALL:
                        break
                    intervals.setdefault(c, []).append((t0, t1))
                    if grid[c] == BOX:
                        prev_clear = box_clear.get(c)
                        if prev_clear is None or prev_clear >= t_exp - 1e-9:
                            if prev_clear is None or t_exp < prev_clear:
                                box_clear[c] = t_exp
                            break
                    hit = by_cell.get(c)
                    if hit:
                        active_others = [
                            other_i for other_i in hit
                            if not processed[other_i]
                            and t_exp >= float(flying_eta.get(bomb_list[other_i][0], 0.0)) - 1e-6
                        ]
                        if active_others:
                            for other_i in active_others:
                                if t_exp < det_time[other_i] - 1e-9:
                                    det_time[other_i] = t_exp
                                    heapq.heappush(heap, (t_exp, other_i))
                            break

    last_end: dict[Cell, float] = {}
    for c, ivs in intervals.items():
        ivs.sort()
        last_end[c] = max(t1 for _, t1 in ivs)
    return intervals, last_end, bomb_clear, box_clear


def _rt_is_burning(intervals: dict[Cell, list[tuple[float, float]]], cell: Cell, t0: float, t1: float) -> bool:
    ivs = intervals.get(cell)
    if not ivs:
        return False
    for a, b in ivs:
        if a <= t1 + 1e-9 and t0 <= b + 1e-9:
            return True
    return False


def rt_escape_path(
    state: GameState,
    me: int,
    cfg: GameConfig,
    *,
    start: Cell | None = None,
    start_t_s: float = 0.0,
    best_effort: bool = False,
    extra_bombs: list[tuple[int, int, float, int]] | None = None,
    contested_s: dict[Cell, float] | None = None,
    collect: set[Cell] | None = None,
    stats: dict | None = None,
    fire_margin_s: float = 0.0,
    player_id: int | None = None,
    init_axis: int | None = None,
    init_dir: int | None = None,
    use_me_pos: bool = True,
) -> list[Cell] | None:
    """Dokładny ciągłoczasowy Dijkstra ucieczki dla trybu Realtime na stanie `(cell, axis)`.

    Uwzględnia:
    - indywidualną prędkość gracza (`player_speeds[pid]`),
    - podłoże docelowej komórki (`terrain_of(floor[n]).speed_mult`),
    - analityczną bezwładność lodu `rt_ice_penalties(speed)` (skaluje się z `speed_up`!),
    - początkowe odchylenie podkomórkowe (`me_pos` gdy `pid == me` i `start is None`),
    - dokładne czasy wybuchów bomb z reakcjami łańcuchowymi (`raw_bomb_fuses`).

    `contested_s` pozostaje dla zgodności ze starszymi wywołaniami. Zajętość pola przez gracza
    nie blokuje ruchu i nie jest uwzględniana.
    """
    pid = me if player_id is None else player_id
    if not state.players[pid].alive:
        if stats is not None:
            stats["nodes"] = 0
        return None
    rt = getattr(state, "rt", None) or {}
    w = state.width
    grid = state.grid
    floor = state.floor
    tick_s = float(rt.get("tick_seconds", 0.3))
    base_speed = float(rt.get("base_speed", 4.0))
    speeds = rt.get("player_speeds") or []
    p_speed = max(0.5, float(speeds[pid]) if pid < len(speeds) else base_speed)
    src = state.player_cell(pid) if start is None else start

    intervals, last_end, bomb_clear, box_clear = _rt_blast_intervals(
        state, cfg, extra_bombs=extra_bombs, fire_margin_s=fire_margin_s,
    )
    if _rt_is_burning(intervals, src, start_t_s, start_t_s):
        if stats is not None:
            stats["nodes"] = 0
        return None
    # Bezpieczne pola to takie, na których po czasie t nie wybuchnie już żaden płomień
    if src not in last_end or start_t_s > last_end[src] + 1e-9:
        if collect is None:
            if stats is not None:
                stats["nodes"] = 1
            return [src]
        collect.add(src)

    # Sprawdź początkowe odchylenie podkomórkowe (wyłącznie gdy me_pos należy do pid i zgadza się z src)
    me_pos = None
    me_id = rt.get("me_id")
    if use_me_pos and pid == me and start is None and (me_id is None or int(me_id) == pid):
        raw_me_pos = rt.get("me_pos")
        if raw_me_pos is not None:
            mx, my = float(raw_me_pos[0]), float(raw_me_pos[1])
            if int(my + 0.5) * w + int(mx + 0.5) == src:
                me_pos = raw_me_pos
    init_x, init_y = (float(me_pos[0]), float(me_pos[1])) if me_pos else (float(src % w), float(src // w))
    init_vx, init_vy = (float(me_pos[2]), float(me_pos[3])) if me_pos else (0.0, 0.0)
    # 5-stanowy kierunek ruchu: 0=STOP, 1=+X, 2=-X, 3=+Y, 4=-Y (ujemne = oczekiwanie STAY)
    if init_dir is not None:
        resolved_dir = init_dir
    elif init_axis is None:
        resolved_dir = 0
        if abs(init_vx) > 0.3 and abs(init_vx) >= abs(init_vy):
            resolved_dir = 1 if init_vx > 0 else 2
        elif abs(init_vy) > 0.3:
            resolved_dir = 3 if init_vy > 0 else 4
    else:
        # Zgodność wsteczna dla starego 3-stanowego `init_axis ∈ {0, 1, 2}`:
        # bez znanej prędkości `init_vx/init_vy` (np. start=dest) nie zgaduj znaku (neutralne 0),
        # żeby nigdy nie karać ruchu w lewo/górę jak zawrotu 180°!
        if init_axis == 1 and abs(init_vx) > 0.3:
            resolved_dir = 1 if init_vx > 0 else 2
        elif init_axis == 2 and abs(init_vy) > 0.3:
            resolved_dir = 3 if init_vy > 0 else 4
        else:
            resolved_dir = 0

    _VEC_TO_DIR = {(1, 0): 1, (-1, 0): 2, (0, 1): 3, (0, -1): 4}
    _OPPOSITE_DIR = {1: 2, 2: 1, 3: 4, 4: 3}

    # Zbierz kluczowe czasy końca ognia do akcji czekania STAY
    max_horizon_s = max(last_end.values(), default=0.0) + tick_s + 0.5
    if not last_end and collect is None:
        return [src]

    # Stan: (cell, dir_state) gdzie dir_state ∈ {0=stop, 1=+X, 2=-X, 3=+Y, 4=-Y}
    best_t: dict[tuple[Cell, int], float] = {(src, resolved_dir): start_t_s}
    parent: dict[tuple[Cell, int], tuple[Cell, int] | None] = {(src, resolved_dir): None}
    heap: list[tuple[float, int, Cell, int]] = [(start_t_s, 0, src, resolved_dir)]
    order = 0
    first_goal: tuple[Cell, int] | None = (src, resolved_dir) if (src not in last_end or start_t_s > last_end[src] + 1e-9) else None
    deepest_node: tuple[Cell, int] = (src, resolved_dir)
    deepest_t = start_t_s
    nodes_expanded = 0
    max_nodes = max(800, len(grid) * 6)
    h_grid = state.height

    def _finish(path: list[Cell] | None) -> list[Cell] | None:
        if stats is not None:
            stats["nodes"] = nodes_expanded
        return path

    def _reconstruct_rt(goal: tuple[Cell, int]) -> list[Cell]:
        out: list[Cell] = []
        cur: tuple[Cell, int] | None = goal
        while cur is not None:
            out.append(cur[0])
            cur = parent.get(cur)
        out.reverse()
        return out

    while heap and nodes_expanded < max_nodes:
        t, _, c, d_state = heapq.heappop(heap)
        if t > best_t.get((c, d_state), 1e9) + 1e-9:
            continue
        nodes_expanded += 1
        if c not in last_end or t > last_end[c] + 1e-9:
            if collect is None:
                return _finish(_reconstruct_rt((c, d_state)))
            collect.add(c)
            if first_goal is None:
                first_goal = (c, d_state)
        c_terr = terrain_of(floor[c]) if (floor is not None and 0 <= c < len(floor)) else terrain_of("g")
        is_first_step = (c == src and me_pos is not None and abs(t - start_t_s) < 1e-9)
        cx, cy = c % w, c // w

        for dx, dy in DIR4:
            nx, ny = cx + dx, cy + dy
            if not (0 <= nx < w and 0 <= ny < h_grid):
                continue
            n = ny * w + nx
            if grid[n] == WALL:
                continue
            if grid[n] == BOX:
                clear_t = box_clear.get(n)
                if clear_t is None or t < clear_t - 1e-6:
                    continue
            elif grid[n] != EMPTY:
                continue
            if n in bomb_clear and t < bomb_clear[n] - 1e-6:
                continue
            n_dir = _VEC_TO_DIR[(dx, dy)]
            n_terr = terrain_of(floor[n]) if (floor is not None and 0 <= n < len(floor)) else terrain_of("g")
            eff_mult = min(c_terr.speed_mult, n_terr.speed_mult)
            step_speed = max(0.5, p_speed * eff_mult)

            # Dokładna odległość i prędkość początkowa dla kroku
            if is_first_step:
                nx, ny = n % w, n // w
                dist_cells = max(0.15, abs(nx - init_x) + abs(ny - init_y))
                v0_along = init_vx * dx + init_vy * dy
                v0_perp = abs(init_vx * dy + init_vy * dx)
                is_turn90 = abs(v0_along) <= 0.3 and v0_perp > 0.3
            else:
                dist_cells = 1.0
                if d_state <= 0:
                    v0_along = 0.0
                    v0_perp = 0.0
                    is_turn90 = False
                elif d_state == n_dir:
                    v0_along = step_speed
                    v0_perp = 0.0
                    is_turn90 = False
                elif _OPPOSITE_DIR.get(d_state) == n_dir:
                    v0_along = -step_speed
                    v0_perp = 0.0
                    is_turn90 = False
                else:
                    v0_along = 0.0
                    v0_perp = step_speed
                    is_turn90 = True

            dt_s, dt_exit = _rt_step_times(
                dist_cells, step_speed, c_terr, n_terr, v0_along, v0_perp, is_turn90=is_turn90,
            )
            nt = t + dt_s
            if nt > max_horizon_s:
                continue
            t_mid = t + dt_exit
            if dt_exit > 1e-6:
                c_t0 = t + 1e-4 if dt_exit > 2e-4 else t
                c_t1 = max(c_t0, t_mid - 1e-4 if dt_exit > 2e-4 else t_mid)
                if _rt_is_burning(intervals, c, c_t0, c_t1):
                    continue
            elif _rt_is_burning(intervals, c, t, t):
                continue
            if _rt_is_burning(intervals, n, t_mid, nt):
                continue
            node = (n, n_dir)
            if nt < best_t.get(node, 1e9) - 1e-6:
                best_t[node] = nt
                parent[node] = (c, d_state)
                if nt > deepest_t:
                    deepest_t = nt
                    deepest_node = node
                order += 1
                heapq.heappush(heap, (nt, order, n, n_dir))

        # Czekanie w miejscu (STAY) do końca najbliższego sąsiedniego ognia (gdy bieżące pole nie płonie)
        if c in last_end and not _rt_is_burning(intervals, c, t, t + 1e-4):
            wait_targets: list[float] = []
            for dx, dy in DIR4:
                wnx, wny = cx + dx, cy + dy
                if not (0 <= wnx < w and 0 <= wny < h_grid):
                    continue
                n = wny * w + wnx
                ivs = intervals.get(n)
                if ivs:
                    for _, t_end in ivs:
                        if t_end > t + 1e-4:
                            wait_targets.append(t_end + 0.02)
            if wait_targets:
                wt = min(wait_targets)
                if wt <= max_horizon_s and not _rt_is_burning(intervals, c, t, wt):
                    wait_axis = -1 - int(round(wt * 1000.0))
                    node = (c, wait_axis)
                    if wt < best_t.get(node, 1e9) - 1e-6:
                        best_t[node] = wt
                        parent[node] = (c, d_state)
                        if wt > deepest_t:
                            deepest_t = wt
                            deepest_node = node
                        order += 1
                        heapq.heappush(heap, (wt, order, c, wait_axis))

    if first_goal is not None:
        return _finish(_reconstruct_rt(first_goal))
    if best_effort:
        return _finish(_reconstruct_rt(deepest_node))
    return _finish(None)


def opponent_escape_analysis(
    state: GameState,
    opp_id: int,
    timeline: list[TickInfo],
    cfg: GameConfig,
) -> OpponentEscapeInfo:
    """Deterministyczna analiza ucieczki przeciwnika z uwzględnieniem jego umiejętności.

    - Liczy `walk_area` (wszystkie bezpieczne pola osiągalne pieszo, w RT z uwzględnieniem prędkości i terenu).
    - **Wyłącznie gdy `opp.has_kick(cfg)`**: sprawdza, czy `opp` może kopnąć którąś sąsiednią nieruchomą bombę
      i dzięki temu bezpiecznie uciec (`can_kick_escape`).
    - **Wyłącznie gdy `opp.has_throw(cfg)`**: w RT sprawdza, czy `opp` stoi na nieruchomej bombie
      i może ją bezpiecznie rzucić (`can_throw_escape`).
    - `hard_trapped` jest True wyłącznie wtedy, gdy przeciwnik nie ma żadnej z tych ucieczek.
    """
    opp = state.players[opp_id]
    if not opp.alive:
        return OpponentEscapeInfo(set(), False, False, True, ())
    w = state.width
    rt = getattr(state, "rt", None)
    is_rt = bool(rt)
    h = max(len(timeline) - 1, default_horizon(cfg, state))

    walk_area: set[Cell] = set()
    if (
        is_rt
        and "raw_bomb_fuses" in rt
        and "player_speeds" in rt
        and not any(b.moving for b in state.bombs)
    ):
        rt_escape_path(state, opp_id, cfg, collect=walk_area, player_id=opp_id, use_me_pos=False)
    else:
        escape_path(state, opp_id, timeline, cfg, collect=walk_area)

    # Ucieczka kopnięciem — wyłącznie jeśli ten konkretny przeciwnik potrafi kopać
    kick_actions: list[Action] = []
    if opp.has_kick(cfg) and state.bombs:
        opp_cell = state.player_cell(opp_id)
        ocx, ocy = opp_cell % w, opp_cell // w
        h_grid = state.height
        for a, (dx, dy) in ((Action.UP, (0, -1)), (Action.DOWN, (0, 1)),
                            (Action.LEFT, (-1, 0)), (Action.RIGHT, (1, 0))):
            ax, ay = ocx + dx, ocy + dy
            fx, fy = ax + dx, ay + dy
            if not (0 <= ax < w and 0 <= ay < h_grid and 0 <= fx < w and 0 <= fy < h_grid):
                continue
            adj = ay * w + ax
            b_adj = bomb_at(state, adj)
            if b_adj is None or b_adj.moving:
                continue
            front = fy * w + fx
            if state.grid[front] != EMPTY or bomb_at(state, front) is not None:
                continue
            if state.obstacles and obstacle_at(state, front):
                continue
            sim_k = state.clone()
            acts = [Action.STAY] * len(sim_k.players)
            acts[opp_id] = a
            step_cfg = rt_effective_cfg(cfg, sim_k, _cell_floor_char(sim_k, adj)) if is_rt else cfg
            step(sim_k, acts, step_cfg, record=False)
            if not sim_k.players[opp_id].alive:
                continue
            sub_tl = predict(sim_k, h, step_cfg, absent=opp_id)
            if escape_path(sim_k, opp_id, sub_tl, step_cfg) is not None:
                kick_actions.append(a)

    # Ucieczka rzutem — wyłącznie jeśli ten przeciwnik ma can_throw w RT i stoi na nieruchomej bombie
    can_throw_escape = False
    if is_rt and opp.has_throw(cfg) and state.bombs:
        throw_levels = rt.get("player_throw_levels") or []
        throw_cds = rt.get("player_throw_cds") or []
        lv = int(throw_levels[opp_id]) if opp_id < len(throw_levels) else int(opp.can_throw or 0)
        cd = float(throw_cds[opp_id]) if opp_id < len(throw_cds) else 0.0
        if lv > 0 and cd <= 0.35:
            ox, oy = int(opp.x + 0.5), int(opp.y + 0.5)
            b_under = next(
                (b for b in state.bombs if not b.moving and int(b.x + 0.5) == ox and int(b.y + 0.5) == oy),
                None,
            )
            if b_under is not None:
                reach_len = int(rt.get("throw_range_lv2", 3)) if lv >= 2 else int(rt.get("throw_range", 2))
                for dx, dy in DIR4:
                    spot = _rt_find_landing(state, ox, oy, dx, dy, reach_len, ignore_bomb_id=b_under.id)
                    if spot is None:
                        continue
                    sim_t = state.clone()
                    tb = next((x for x in sim_t.bombs if x.id == b_under.id), None)
                    if tb is None:
                        continue
                    tb.x, tb.y = float(spot[0]), float(spot[1])
                    tb.vx = tb.vy = 0.0
                    sub_tl = predict(sim_t, h, cfg, absent=opp_id)
                    if escape_path(sim_t, opp_id, sub_tl, cfg) is not None:
                        can_throw_escape = True
                        break

    can_kick_escape = bool(kick_actions)
    hard_trapped = (not walk_area) and (not can_kick_escape) and (not can_throw_escape)
    return OpponentEscapeInfo(
        walk_area=walk_area,
        can_kick_escape=can_kick_escape,
        can_throw_escape=can_throw_escape,
        hard_trapped=hard_trapped,
        kick_escape_actions=tuple(kick_actions),
    )
