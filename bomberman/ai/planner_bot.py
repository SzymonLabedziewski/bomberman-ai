"""Bot A: 100% deterministyczne planowanie grafowo-taktyczne (zero losowości).

Każdy tick:
1. Predykcja zagrożeń (`predict` z kalibracją fizyki RT), zasięgów rywali ważonych prędkością
   (`speed_weighted_reach`), zagrożeń kopnięciem wyłącznie od rywali z `has_kick` (`kickers_reach`)
   oraz rzutem (`with_throw_threats` w RT).
2. Jeśli pole bota jest zagrożone: najpierw sprawdza defensywne kopnięcie (także otwierające ucieczkę
   z sąsiednich bomb), następnie ucieczkę na osi czasu (w RT ciągłoczasowy Dijkstra `rt_escape_path`
   z prędkością, lodem, piaskiem i odchyleniem podkomórkowym), potem wariant kotwiczenia ślizgającej
   się bomby (`absent=None`), wybierając deterministycznie ścieżkę o najwyższej mobilności końcowej.
3. W przeciwnym razie ocenia ataki:
   - stawianie bomby (w tym bezpieczna wielobombowość przy `max_bombs >= 2`, pułapki kleszczowe
     i reakcje łańcuchowe, sekwencje Plant-and-Kick),
   - ofensywne kopnięcia już leżących bomb,
   - odrzut (`knockback`) w trybie klasycznym,
   - analizę ucieczki rywali (`opponent_escape_analysis`: uwzględnia ich `kick`/`throw`!),
   - spadek terytorium Voronoi rywala, skrzynie przełamania z Dijkstry i ochronę widocznych nagród.
4. Jeśli brak korzystnego ataku: idzie deterministycznie po najlepiej wycenioną bezpieczną nagrodę
   (w wyścigu z rywalami), na pole startowe kopnięcia, do strefy ataku rywala albo do skrzyni
   przełamania otwierającej najkrótszą ścieżkę (Crate-Weighted Dijkstra).
"""

from __future__ import annotations

import heapq
from collections import deque
from typing import Any

from bomberman.ai.base import BaseBot
from bomberman.ai.danger import (
    TickInfo,
    _rt_find_landing,
    bomb_slide_distance,
    bomb_slide_endpoint,
    danger_ticks,
    default_horizon,
    escape_bottlenecks,
    escape_path,
    in_danger,
    kickers_reach,
    opponent_escape_analysis,
    predict,
    rt_effective_cfg,
    rt_escape_path,
    speed_weighted_reach,
    tarjan_articulation_cuts,
    with_kick_threats,
    with_throw_threats,
)
from bomberman.ai.features import _blast_cells, attack_cells, box_neighbours
from bomberman.ai.telemetry import set_debug
from bomberman.config import GameConfig
from bomberman.engine.rules import bomb_at, legal_actions, obstacle_at, step
from bomberman.engine.state import BOX, DIR4, DIRECTIONS, EMPTY, MOVES, WALL, Action, Cell, GameState, Player
from bomberman.realtime.terrain import terrain_of

TRAP_SCORE = 150.0
KILL_SCORE = 1000.0
FORCE_ESCAPE_ABILITY_SCORE = 45.0
THREAT_SCORE = 14.0
AREA_SCORE = 26.0
AREA_NORM = 20
VORONOI_ATK_WEIGHT = 1.1
MIN_ATTACK_SCORE = 0.8

RT_ATTACK_MARGIN_S = {"g": 0.12, "i": 0.28, "s": 0.16}
RT_ATTACK_MARGIN = {"g": 0, "i": 2, "s": 0}
RT_SAND_STEP_COST = 2
RT_ESCAPE_STEPS = 8
RT_APPROACH_STEPS = 2

_CANONICAL_ACTION_ORDER = {
    Action.BOMB: 0,
    Action.UP: 1,
    Action.RIGHT: 2,
    Action.DOWN: 3,
    Action.LEFT: 4,
    Action.STAY: 5,
}
_OPPOSITE_MOVE = {
    Action.UP: Action.DOWN,
    Action.DOWN: Action.UP,
    Action.LEFT: Action.RIGHT,
    Action.RIGHT: Action.LEFT,
}


def _planner_terrain(state: GameState, cell: Cell) -> str:
    floor = getattr(state, "floor", None)
    if floor is not None and 0 <= cell < len(floor):
        return floor[cell]
    return "g"


def _item_cell(it: Any, w: int) -> Cell:
    return int(it.y) * w + int(it.x) if hasattr(it, "x") else int(it)


def _item_kind(it: Any) -> str:
    return str(getattr(it, "kind", ""))


def _has_rt_continuous(state: GameState) -> bool:
    rt = getattr(state, "rt", None)
    return bool(rt and "raw_bomb_fuses" in rt and "player_speeds" in rt)


def _player_speed_in_state(state: GameState, pid: int) -> float:
    rt = getattr(state, "rt", None)
    if rt and "player_speeds" in rt:
        speeds = rt["player_speeds"]
        if pid < len(speeds):
            return max(0.5, float(speeds[pid]))
        return max(0.5, float(rt.get("base_speed", 4.0)))
    return 1.0


def _direction(a: Cell, b: Cell, w: int) -> Action:
    d = b - a
    if d == -w:
        return Action.UP
    if d == w:
        return Action.DOWN
    if d == -1 and a // w == b // w:
        return Action.LEFT
    if d == 1 and a // w == b // w:
        return Action.RIGHT
    return Action.STAY


def _boxes_in_blast(state: GameState, center: Cell, radius: int) -> set[Cell]:
    w, h = state.width, state.height
    grid = state.grid
    if not (0 <= center < len(grid)):
        return set()
    cx, cy = center % w, center // w
    found: set[Cell] = set()
    for dx, dy in DIR4:
        nx, ny = cx, cy
        for _ in range(radius):
            nx += dx
            ny += dy
            if not (0 <= nx < w and 0 <= ny < h):
                break
            c = ny * w + nx
            if grid[c] == WALL:
                break
            if grid[c] == BOX:
                found.add(c)
                break
    return found


def _player_power_score(state: GameState, p: Player, cfg: GameConfig) -> float:
    """Jawna ocena przewagi statystyk gracza (bez wiedzy o ukrytych nagrodach pod skrzyniami)."""
    rt = getattr(state, "rt", None) or {}
    score = (
        (p.effective_max_bombs(cfg) - 1) * 1.4
        + (p.effective_bomb_radius(cfg) - 1) * 1.3
        + (1.2 if p.has_kick(cfg) else 0.0)
        + (1.0 if p.has_throw(cfg) else 0.0)
    )
    if rt and "player_speeds" in rt:
        speeds = rt["player_speeds"]
        base_spd = float(rt.get("base_speed", 4.0))
        cur_spd = float(speeds[p.id]) if p.id < len(speeds) else base_spd
        score += max(0.0, (cur_spd - base_spd) / 0.6) * 1.1
        levels = rt.get("player_throw_levels") or []
        if p.id < len(levels) and int(levels[p.id]) >= 2:
            score += 0.6
    return score


def _upgrade_headroom(state: GameState, p: Player, cfg: GameConfig) -> int:
    """Ile sensownych ulepszeń z jawnej puli `powerup_kinds` jeszcze nam brakuje."""
    rt = getattr(state, "rt", None) or {}
    if not rt.get("powerups_enabled", False):
        return 0
    kinds = set(rt.get("powerup_kinds") or ())
    if not kinds:
        return 0
    headroom = 0
    if "bomb_up" in kinds:
        cap = int(rt.get("max_bombs_cap", 6))
        mb = p.effective_max_bombs(cfg)
        if mb < min(2, cap):
            headroom += 2
        elif mb < min(3, cap):
            headroom += 1
    if "fire_up" in kinds:
        cap = int(rt.get("max_radius_cap", 6))
        rad = p.effective_bomb_radius(cfg)
        if rad < min(2, cap):
            headroom += 2
        elif rad < min(3, cap):
            headroom += 1
    if "kick" in kinds and not p.has_kick(cfg):
        headroom += 1
    if "speed_up" in kinds:
        speeds = rt.get("player_speeds") or []
        base_spd = float(rt.get("base_speed", 4.0))
        max_spd = float(rt.get("max_speed", 6.4))
        cur_spd = float(speeds[p.id]) if p.id < len(speeds) else base_spd
        if cur_spd < min(max_spd - 1e-6, base_spd + 1.2):
            headroom += 1
    if "throw" in kinds:
        levels = rt.get("player_throw_levels") or []
        lv = int(levels[p.id]) if p.id < len(levels) else int(p.can_throw or 0)
        if lv == 0:
            headroom += 1
    return headroom


def _best_box_cluster_cells(
    state: GameState,
    reachable: dict[Cell, int],
    radius: int,
    here: Cell,
    *,
    p_speed: float = 1.0,
    bt_boxes: set[Cell] | None = None,
    fuse_s: float = 1.5,
) -> set[Cell]:
    """Zwraca osiągalne bezpieczne pola maksymalizujące wydajność `E(c) = (boxes + 0.7·bt) / (t_walk + 0.35·t_fuse)`."""
    w, h = state.width, state.height
    grid = state.grid
    floor = state.floor
    is_rt = bool(getattr(state, "rt", None))
    best_val = -1e9
    scored: list[tuple[float, Cell]] = []
    for c, d in reachable.items():
        if d > 8 or grid[c] != EMPTY:
            continue
        cnt = 0
        bt_cnt = 0
        cx, cy = c % w, c // w
        for dx, dy in DIR4:
            nx, ny = cx, cy
            for _ in range(radius):
                nx += dx
                ny += dy
                if not (0 <= nx < w and 0 <= ny < h):
                    break
                cur = ny * w + nx
                if grid[cur] == WALL:
                    break
                if grid[cur] == BOX:
                    cnt += 1
                    if bt_boxes and cur in bt_boxes:
                        bt_cnt += 1
                    break
        if cnt <= 0:
            continue
        if is_rt:
            t_mult = terrain_of(floor[c]).speed_mult if (floor is not None and 0 <= c < len(floor)) else 1.0
            t_walk = d / max(0.5, p_speed * t_mult)
            denom = t_walk + 0.35 * max(0.3, fuse_s)
        else:
            denom = float(d) + 1.5
        val = (cnt + 0.7 * bt_cnt) / max(0.25, denom) + (0.25 if c == here else 0.0)
        scored.append((val, c))
        if val > best_val:
            best_val = val
    if not scored:
        return set()
    thresh = best_val - max(0.12, 0.15 * abs(best_val))
    return {c for val, c in scored if val >= thresh}


def _clear_los(state: GameState, a: Cell, b: Cell) -> bool:
    """Czy między polami `a` i `b` w tej samej linii nie stoi ściana ani skrzynia."""
    w = state.width
    ax, ay = a % w, a // w
    bx, by = b % w, b // w
    if ax != bx and ay != by:
        return False
    dx = 0 if ax == bx else (1 if bx > ax else -1)
    dy = 0 if ay == by else (1 if by > ay else -1)
    steps = abs(bx - ax) + abs(by - ay)
    cur = a
    for _ in range(steps - 1):
        cur += dy * w + dx
        if not (0 <= cur < len(state.grid)) or state.grid[cur] != EMPTY:
            return False
    return True


def _cell_mobility(state: GameState, cell: Cell) -> int:
    w, h = state.width, state.height
    grid = state.grid
    if not (0 <= cell < len(grid)):
        return 0
    cx, cy = cell % w, cell // w
    cnt = 0
    for dx, dy in DIR4:
        nx, ny = cx + dx, cy + dy
        if not (0 <= nx < w and 0 <= ny < h):
            continue
        n = ny * w + nx
        if grid[n] == EMPTY and bomb_at(state, n) is None:
            if not (state.obstacles and obstacle_at(state, n)):
                cnt += 1
    return cnt


def _item_utility(state: GameState, p: Player, kind: str, cfg: GameConfig, my_terrain: str) -> float:
    """Dynamiczna użyteczność widocznej nagrody (bez wiedzy o ukrytych nagrodach pod skrzyniami)."""
    rt = getattr(state, "rt", None) or {}
    if not kind:
        return 3.0
    if kind == "speed_up":
        speeds = rt.get("player_speeds") or []
        cur_spd = float(speeds[p.id]) if p.id < len(speeds) else float(rt.get("base_speed", 4.0))
        max_spd = float(rt.get("max_speed", 6.4))
        if cur_spd >= max_spd - 1e-6:
            return 0.0
        bonus = 6.5 if my_terrain == "s" else 4.5
        return bonus
    if kind == "fire_up":
        cur_r = p.effective_bomb_radius(cfg)
        max_r = int(rt.get("max_radius_cap", 6))
        if cur_r >= max_r:
            return 0.0
        return 6.0 if cur_r == 1 else (4.2 if cur_r == 2 else 2.5)
    if kind == "bomb_up":
        cur_b = p.effective_max_bombs(cfg)
        max_b = int(rt.get("max_bombs_cap", 6))
        if cur_b >= max_b:
            return 0.0
        return 5.8 if cur_b == 1 else (4.0 if cur_b == 2 else 2.4)
    if kind == "kick":
        return 0.0 if p.has_kick(cfg) else 5.2
    if kind == "throw":
        levels = rt.get("player_throw_levels") or []
        lv = int(levels[p.id]) if p.id < len(levels) else int(p.can_throw or 0)
        if lv >= 2:
            return 0.0
        return 4.6 if lv == 0 else 2.6
    return 3.0


class PlannerBot(BaseBot):
    name = "planner"
    handles_items = True
    rt_escape_steps = RT_ESCAPE_STEPS
    rt_approach_steps = RT_APPROACH_STEPS

    def __init__(self, cfg: GameConfig, seed: int = 0, horizon: int | None = None) -> None:
        super().__init__(cfg, seed)
        self.horizon = horizon or default_horizon(cfg)
        self._history: deque[Cell] = deque(maxlen=8)
        self._state_visits: deque[tuple[Cell, int, int]] = deque(maxlen=12)
        self._wait_count: int = 0
        self._last_action: Action = Action.STAY
        self._plan: list[Cell] = []
        self._rt: dict | None = None
        self._step_cost = None
        self._ops: int = 0
        self._dist_cache: dict[frozenset[Cell], dict[Cell, int]] = {}
        self._crate_cache: dict[tuple[Cell, ...], tuple[dict[Cell, float], set[Cell]]] = {}
        self._opp_legal_cache: dict[int, list[Action]] = {}
        self._base_vor_cache: tuple[int, int] | None = None

    def act(self, state: GameState, me: int) -> Action:
        self._ops = 0
        self._dist_cache = {}
        self._crate_cache = {}
        self._opp_legal_cache = {}
        self._base_vor_cache = None
        self._rt = getattr(state, "rt", None)
        self._step_cost = self._rt_step_cost(state) if self._rt is not None else None
        p = state.players[me]
        if not p.alive or p.stunned:
            set_debug(self, family="search", ops=0, detail="stunned", mode="stunned",
                      rationale="ogłuszony / martwy")
            self._last_action = Action.STAY
            return Action.STAY

        legal = legal_actions(state, me, self.cfg)
        here = state.player_cell(me)
        my_terr = _planner_terrain(state, here)
        step_cfg = rt_effective_cfg(self.cfg, state, my_terr) if self._rt else self.cfg
        h = max(self.horizon, default_horizon(step_cfg, state))
        timeline = predict(state, h, step_cfg, absent=me)
        w = state.width
        enemies = [e for e in state.players if e.id != me and e.alive]

        if not enemies:
            danger_solo = (
                in_danger(timeline, here)
                or (here in state.flames)
                or (bomb_at(state, here) is not None)
                or (step_cfg.physics.knockback and any(here in info.knocks for info in timeline[1:]))
            )
            if danger_solo:
                if self._rt is not None and _has_rt_continuous(state) and not any(b.moving for b in state.bombs):
                    rt_stats: dict = {}
                    rt_path = rt_escape_path(state, me, step_cfg, best_effort=True, stats=rt_stats)
                    self._ops += int(rt_stats.get("nodes", 0))
                    if rt_path is not None:
                        chosen = self._follow(state, rt_path, "escape", legal)
                        self._last_action = chosen
                        return chosen
                path = self._escape(state, me, timeline, best_effort=True)
                chosen = self._follow(state, path or [here], "survive", legal)
                self._last_action = chosen
                return chosen
            self._last_action = Action.STAY
            set_debug(self, family="search", ops=self._ops, detail="no_enemies",
                      mode="wait", plan=[[here % w, here // w]], rationale="brak żywych rywali")
            return Action.STAY

        reach = self._opponent_reach(state, me, h, step_cfg)
        k_reach = kickers_reach(state, me, h, step_cfg)
        cautious = with_kick_threats(state, me, timeline, step_cfg, k_reach)
        if self._rt is not None:
            cautious = with_throw_threats(state, me, cautious, step_cfg)
        must_evacuate = (
            in_danger(timeline, here)
            or (here in state.flames)
            or (bomb_at(state, here) is not None)
            or (step_cfg.physics.knockback and any(here in info.knocks for info in timeline[1:]))
        )
        chosen: Action | None = None
        if self._rt is not None and must_evacuate:
            chosen = self._offensive_kick_if_safe(state, me, legal, h, step_cfg)
            if chosen is None:
                chosen = self._rt_evacuate(state, me, timeline, cautious, legal, h, step_cfg)
        elif must_evacuate:
            chosen = self._offensive_kick_if_safe(state, me, legal, h, step_cfg)
            has_phys_anchor = bool(any(b.moving for b in state.bombs) or state.obstacles)
            if chosen is None:
                attempts = [cautious] if cautious is timeline else [cautious, timeline]
                for tl in attempts:
                    path = self._best_escape_path(state, me, tl)
                    if path is not None:
                        # Przy poruszających się bombach lub przeszkodach zweryfikuj także `absent=None`
                        # (zarówno dla ruchu, jak i dla `STAY` / `len(path) == 1`).
                        if has_phys_anchor:
                            first_act = _direction(path[0], path[1], w) if len(path) >= 2 else Action.STAY
                            sim_chk = self._hypothetical(state, me, first_act, Action.STAY)
                            if not sim_chk.players[me].alive:
                                continue
                            if self._escape(sim_chk, me, predict(sim_chk, h, step_cfg, absent=None)) is None:
                                continue
                        chosen = self._follow(state, path, "escape", legal)
                        break
            if chosen is None:
                # Brak pieszej ucieczki: spróbuj defensywnego kopnięcia bomby
                chosen = self._defensive_kick(state, me, legal, h, step_cfg)
            if chosen is None and (any(b.moving for b in state.bombs) or state.obstacles):
                # Wariant kotwiczenia: zatrzymaj ślizgającą się bombę lub uwzględnij przeszkody w absent=None
                tl_anch = predict(state, h, step_cfg, absent=None)
                path_anch = self._escape(state, me, tl_anch)
                if path_anch is not None:
                    chosen = self._follow(state, path_anch, "escape", legal)
            if chosen is None:
                tl_be = predict(state, h, step_cfg, absent=None) if has_phys_anchor else timeline
                path = self._escape(state, me, tl_be, best_effort=True)
                chosen = self._follow(state, path or [here], "survive", legal)
        else:
            attack = self._best_attack(state, me, legal, step_cfg, base_tl=timeline)
            if attack is not None:
                chosen = attack
            else:
                if cautious is not timeline:
                    action = self._approach(state, me, cautious, legal, step_cfg, reach)
                    if self.debug.get("mode") != "wait" or self._escape(state, me, cautious) is not None:
                        chosen = action
                if chosen is None:
                    chosen = self._approach(state, me, timeline, legal, step_cfg, reach)

        if chosen == Action.STAY:
            self._wait_count += 1
        else:
            self._wait_count = 0
        self._history.append(here)
        self._state_visits.append((here, state.grid.count(BOX), len(state.bombs)))
        self._last_action = chosen
        return chosen

    # --- defensywne i ofensywne kopnięcie obok bomby ---

    def _offensive_kick_if_safe(self, state: GameState, me: int, legal: list[Action], h: int,
                                step_cfg: GameConfig) -> Action | None:
        """Szybki pre-check ofensywnego kopnięcia sąsiedniej nieruchomej bomby (wywoływany przed ewakuacją pieszą).

        Wymaga potwierdzonej ucieczki w `absent=me`, `absent=None` (ochrona przed odbiciem) oraz realnego
        zagrożenia dla przeciwnika (`>= THREAT_SCORE`).
        """
        p = state.players[me]
        if not p.has_kick(step_cfg) or not state.bombs:
            return None
        w = state.width
        here = state.player_cell(me)
        enemies = [e for e in state.players if e.id != me and e.alive]
        if not enemies:
            return None

        best_score = 0.0
        best_tie = (-1, -1, -9)
        best_act: Action | None = None
        best_plan: list[Cell] | None = None

        hx, hy = here % w, here // w
        h_grid = state.height
        for a in MOVES:
            if a not in legal:
                continue
            dx, dy = DIRECTIONS[a]
            ax, ay = hx + dx, hy + dy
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

            kick_cfg = rt_effective_cfg(self.cfg, state, _planner_terrain(state, adj)) if self._rt else step_cfg
            # Szybki filtr trajektorii: trafienie w punkt końcowy LUB wróg przed bombą w kierunku kopnięcia
            if self._rt is not None:
                final_c, _ = bomb_slide_endpoint(state, adj, dx, dy, kick_cfg)
                blast_end = _blast_cells(state, final_c, b_adj.radius)
                ax, ay = adj % w, adj // w
                hits_end = any(state.player_cell(e.id) in blast_end for e in enemies)
                in_corridor = any(
                    ((state.player_cell(e.id) % w - ax) * dx + (state.player_cell(e.id) // w - ay) * dy) > 0
                    and (
                        (dx != 0 and abs(state.player_cell(e.id) // w - ay) <= b_adj.radius)
                        or (dy != 0 and abs(state.player_cell(e.id) % w - ax) <= b_adj.radius)
                    )
                    for e in enemies
                )
                if not (hits_end or in_corridor):
                    continue
            else:
                # W klasyku sprawdź, czy któryś wróg leży mniej więcej w linii korytarza kopnięcia
                ax, ay = adj % w, adj // w
                in_lane = any(
                    ((state.player_cell(e.id) % w - ax) * dx + (state.player_cell(e.id) // w - ay) * dy) >= 0
                    for e in enemies
                )
                if not in_lane:
                    continue

            sim_k = state.clone()
            actions = [Action.STAY] * len(sim_k.players)
            actions[me] = a
            step(sim_k, actions, kick_cfg, record=False)
            self._sync_rt_snapshot(state, sim_k, me)
            if not sim_k.players[me].alive:
                continue
            h_k = max(h, default_horizon(kick_cfg, sim_k))
            sub_tl = predict(sim_k, h_k, kick_cfg, absent=me)
            esc_k = self._escape(sim_k, me, sub_tl)
            if esc_k is None:
                continue
            if sim_k.obstacles:
                sub_tl_pres = predict(sim_k, h_k, kick_cfg, absent=None)
                if self._escape(sim_k, me, sub_tl_pres) is None:
                    continue

            threat = 0.0
            for opp in enemies:
                occ = sim_k.player_cell(opp.id)
                if in_danger(sub_tl, occ):
                    esc_info = opponent_escape_analysis(sim_k, opp.id, sub_tl, kick_cfg)
                    if esc_info.hard_trapped:
                        threat += TRAP_SCORE
                    elif not esc_info.walk_area:
                        threat += FORCE_ESCAPE_ABILITY_SCORE
                    else:
                        threat += THREAT_SCORE
            if threat < THREAT_SCORE:
                continue

            end_mob = _cell_mobility(sim_k, esc_k[-1]) if esc_k else 0
            tie = (end_mob, -len(esc_k), -_CANONICAL_ACTION_ORDER[a])
            if threat > best_score + 1e-6 or (abs(threat - best_score) <= 1e-6 and tie > best_tie):
                best_score, best_tie, best_act = threat, tie, a
                if self._rt is not None:
                    best_plan = [here, adj]
                else:
                    best_plan = [here] + (esc_k if esc_k[0] != here else esc_k[1:])

        if best_act is not None and best_plan is not None:
            self._plan = best_plan
            plan = [[c % w, c // w] for c in self._plan]
            set_debug(self, family="search", ops=self._ops,
                      detail=f"bfs_nodes={self._ops}", mode="kick",
                      plan=plan, rationale=f"ofensywne kopnięcie bomby → {best_act.name} (score={best_score:.1f})")
            self.debug["score"] = round(best_score, 1)
            return best_act
        return None

    def _defensive_kick(self, state: GameState, me: int, legal: list[Action], h: int,
                        step_cfg: GameConfig) -> Action | None:
        """Kopnięcie sąsiedniej bomby, które daje pewną ucieczkę (także gdy `new_here` wymaga kolejnego kroku)."""
        p = state.players[me]
        if not p.has_kick(step_cfg):
            return None
        w = state.width
        here = state.player_cell(me)
        enemies = [e for e in state.players if e.id != me and e.alive]
        best_tuple: tuple[int, int, int, int, int] | None = None
        best_act: Action | None = None
        best_plan: list[Cell] | None = None

        hx, hy = here % w, here // w
        h_grid = state.height
        for a in MOVES:
            if a not in legal:
                continue
            dx, dy = DIRECTIONS[a]
            ax, ay = hx + dx, hy + dy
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
            kick_cfg = rt_effective_cfg(self.cfg, state, _planner_terrain(state, adj)) if self._rt else step_cfg
            sim_k = state.clone()
            actions = [Action.STAY] * len(sim_k.players)
            actions[me] = a
            step(sim_k, actions, kick_cfg, record=False)
            if not sim_k.players[me].alive:
                continue
            sub_tl = predict(sim_k, h, kick_cfg, absent=me)
            esc_k = self._escape(sim_k, me, sub_tl)
            if esc_k is None:
                continue
            if sim_k.obstacles:
                sub_tl_pres = predict(sim_k, h, kick_cfg, absent=None)
                if self._escape(sim_k, me, sub_tl_pres) is None:
                    continue
            new_here = sim_k.player_cell(me)
            safe_now = 1 if not in_danger(sub_tl, new_here) else 0
            # Bonus za kopnięcie, które jednocześnie zagraża przeciwnikowi
            threat_bonus = 0
            for opp in enemies:
                if in_danger(sub_tl, sim_k.player_cell(opp.id)):
                    threat_bonus = 1
                    break
            end_mob = _cell_mobility(sim_k, esc_k[-1]) if esc_k else 0
            key = (safe_now, threat_bonus, end_mob, -len(esc_k), -_CANONICAL_ACTION_ORDER[a])
            if best_tuple is None or key > best_tuple:
                best_tuple = key
                best_act = a
                # Zapisz [here, adj] jako początek planu, żeby BotDriver faktycznie wszedł w kontakt z bombą
                # i ją kopnął (zamiast zostawiać plan=[[here]] i drgać na granicy komórki 3.47 <-> 3.53!).
                if self._rt is not None:
                    best_plan = [here, adj]
                else:
                    best_plan = [here] + (esc_k if esc_k[0] != here else esc_k[1:])

        if best_act is not None and best_plan is not None:
            self._plan = best_plan
            plan = [[c % w, c // w] for c in self._plan]
            set_debug(self, family="search", ops=self._ops,
                      detail=f"bfs_nodes={self._ops}", mode="escape",
                      plan=plan, rationale=f"defensywne kopnięcie bomby → {best_act.name}")
            return best_act
        return None

    def _best_escape_path(self, state: GameState, me: int, timeline: list[TickInfo]) -> list[Cell] | None:
        """Deterministyczna ścieżka ucieczki: w przypadku wielu równie krótkich pierwszych kroków
        wybiera tę o największej bezpiecznej mobilności końcowej (lub ustawiającą Plant-and-Kick).
        """
        here = state.player_cell(me)
        base_path = self._escape(state, me, timeline)
        if base_path is None or len(base_path) < 2:
            return base_path

        # Gdy gracz stoi na własnej bombie i ma `has_kick`, sprawdź czy krok w tył umożliwia natychmiastowe kopnięcie
        p_me = state.players[me]
        w = state.width
        if p_me.has_kick(self.cfg) and bomb_at(state, here) is not None and not state.obstacles:
            legal = legal_actions(state, me, self.cfg)
            best_setup: tuple[float, list[Cell]] | None = None
            for a in MOVES:
                if a not in legal:
                    continue
                dx, dy = DIRECTIONS[a]
                nxt = here + dy * w + dx
                sim = state.clone()
                acts = [Action.STAY] * len(sim.players)
                acts[me] = a
                step_cfg = rt_effective_cfg(self.cfg, sim, _planner_terrain(sim, here)) if self._rt else self.cfg
                step(sim, acts, step_cfg, record=False)
                if not sim.players[me].alive:
                    continue
                # Sprawdź czy możemy bezpiecznie wykonać kopnięcie w przeciwną stronę
                kick_dir = _OPPOSITE_MOVE[a]
                if kick_dir not in legal_actions(sim, me, step_cfg):
                    continue
                ks = self._evaluate_kick_setup_value(sim, me, kick_dir, step_cfg)
                if ks > 0.0:
                    esc_after = self._escape(sim, me, predict(sim, default_horizon(step_cfg, sim), step_cfg, absent=me))
                    if esc_after is not None:
                        cand_path = [here] + (esc_after if esc_after[0] != here else esc_after[1:])
                        # Upewnij się, że 1. krok to `nxt`
                        if len(cand_path) >= 2 and cand_path[1] == nxt:
                            if best_setup is None or ks > best_setup[0]:
                                best_setup = (ks, cand_path)
            if best_setup is not None:
                return best_setup[1]

        # Dla równokrótkich kierunków startowych wybierz deterministycznie ten o lepszej mobilności końcowej
        # (bez schodzenia na inny tor w obecności ruchomych przeszkód, gdzie absent=me może przekłamać odbicie)
        if state.obstacles:
            return base_path
        base_len = len(base_path)
        fire_t1 = timeline[1].flames if len(timeline) > 1 else set()
        best_key = (
            _cell_mobility(state, base_path[-1]),
            -base_len,
            -_CANONICAL_ACTION_ORDER.get(_direction(here, base_path[1], w), 9),
        )
        best_p = base_path
        for a in MOVES:
            dx, dy = DIRECTIONS[a]
            nxt = here + dy * w + dx
            if nxt == base_path[1] or not self._walkable(state, nxt, me) or nxt in fire_t1:
                continue
            sub = self._escape(state, me, timeline, start=nxt, start_t=1)
            if sub is None:
                continue
            cand = [here] + sub
            if len(cand) <= base_len:
                key = (_cell_mobility(state, cand[-1]), -len(cand), -_CANONICAL_ACTION_ORDER[a])
                if key > best_key:
                    best_key = key
                    best_p = cand
        return best_p

    def _evaluate_kick_setup_value(self, sim: GameState, me: int, kick_dir: Action, step_cfg: GameConfig) -> float:
        """Zwraca > 0, jeśli kopnięcie `kick_dir` po zejściu z własnej bomby daje realny zysk i ma ucieczkę."""
        w, h_grid = sim.width, sim.height
        here = sim.player_cell(me)
        hx, hy = here % w, here // w
        dx, dy = DIRECTIONS[kick_dir]
        bx, by = hx + dx, hy + dy
        fx, fy = bx + dx, by + dy
        if not (0 <= bx < w and 0 <= by < h_grid and 0 <= fx < w and 0 <= fy < h_grid):
            return 0.0
        b_cell = by * w + bx
        b = bomb_at(sim, b_cell)
        if b is None or b.moving:
            return 0.0
        front = fy * w + fx
        if sim.grid[front] != EMPTY or bomb_at(sim, front) is not None:
            return 0.0
        if sim.obstacles and obstacle_at(sim, front):
            return 0.0
        sim_k = sim.clone()
        acts = [Action.STAY] * len(sim_k.players)
        acts[me] = kick_dir
        kick_cfg = rt_effective_cfg(self.cfg, sim_k, _planner_terrain(sim_k, b_cell)) if self._rt else step_cfg
        step(sim_k, acts, kick_cfg, record=False)
        self._sync_rt_snapshot(sim, sim_k, me)
        if not sim_k.players[me].alive:
            return 0.0
        h = default_horizon(kick_cfg, sim_k)
        tl_k = predict(sim_k, h, kick_cfg, absent=me)
        if self._escape(sim_k, me, tl_k) is None:
            return 0.0
        if sim_k.obstacles:
            if self._escape(sim_k, me, predict(sim_k, h, kick_cfg, absent=None)) is None:
                return 0.0
        enemies = [p for p in sim_k.players if p.id != me and p.alive]
        for opp in enemies:
            occ = sim_k.player_cell(opp.id)
            if in_danger(tl_k, occ):
                info = opponent_escape_analysis(sim_k, opp.id, tl_k, kick_cfg)
                return TRAP_SCORE if info.hard_trapped else (THREAT_SCORE * 1.5)
        return 0.0

    # --- tryb czasu rzeczywistego ---

    def _rt_evacuate(self, state: GameState, me: int, timeline: list[TickInfo],
                     cautious: list[TickInfo], legal: list[Action],
                     h: int, step_cfg: GameConfig) -> Action:
        """Ucieczka w realtime: najpierw pewna ucieczka piesza (ciągłoczasowy Dijkstra i osi czasu),
        a defensywne kopnięcie dopiero wtedy, gdy pieszej ucieczki nie ma (chroni przed zawracaniem
        do bomby i drganiem na granicy komórki przy `x=3.50`).
        """
        # 1. Ciągłoczasowa ucieczka RT (gdy brak poruszających się bomb)
        if _has_rt_continuous(state) and not any(b.moving for b in state.bombs):
            rt_stats: dict = {}
            rt_path = rt_escape_path(state, me, step_cfg, stats=rt_stats)
            self._ops += int(rt_stats.get("nodes", 0))
            if rt_path is not None and len(rt_path) >= 2:
                cautious_ok = True
                if cautious is not timeline:
                    if in_danger(cautious, rt_path[-1]):
                        cautious_ok = False
                    else:
                        for t_i, cell_i in enumerate(rt_path[1:], 1):
                            if t_i < len(cautious) and cell_i in cautious[t_i].flames:
                                cautious_ok = False
                                break
                if cautious_ok:
                    return self._follow(state, rt_path, "escape", legal)

        # 2. Dyskretne osie czasu (od najostrożniejszej do bazowej)
        attempts = [cautious] if cautious is timeline else [cautious, timeline]
        for tl in attempts:
            path = self._best_escape_path(state, me, tl)
            if path is not None and (len(path) >= 2 or not in_danger(tl, state.player_cell(me))):
                return self._follow(state, path, "escape", legal)

        # 3. Brak pieszej ucieczki: sprawdź defensywne kopnięcie sąsiedniej bomby
        kick = self._defensive_kick(state, me, legal, h, step_cfg)
        if kick is not None:
            return kick

        optimistic = self._optimistic_timeline(state, me, h, step_cfg)
        path = self._escape(state, me, optimistic)
        if path is not None:
            return self._follow(state, path, "escape", legal)

        # W RT snapshot zaokrągla `fuse` w dół (np. 0.35 s -> 1 tick): jeśli nadal brak ucieczki,
        # sprawdź defensywne kopnięcie z rzeczywistym marginesem +1 ticka.
        sim_opt = state.clone()
        for b in sim_opt.bombs:
            b.timer += 1
        kick_opt = self._defensive_kick(sim_opt, me, legal, h + 1, step_cfg)
        if kick_opt is not None:
            return kick_opt

        committed = self._committed_step(state, me, timeline)
        if committed is not None:
            return self._follow(state, committed, "escape", legal)

        path = self._escape(state, me, optimistic, best_effort=True)
        return self._follow(state, path or [state.player_cell(me)], "survive", legal)

    def _optimistic_timeline(self, state: GameState, me: int, h: int, step_cfg: GameConfig) -> list[TickInfo]:
        sim = state.clone()
        for b in sim.bombs:
            b.timer += 1
        return predict(sim, h + 1, step_cfg, absent=me)

    def _committed_step(self, state: GameState, me: int, timeline: list[TickInfo]) -> list[Cell] | None:
        here = state.player_cell(me)
        if here not in self._plan:
            return None
        rest = self._plan[self._plan.index(here):]
        if len(rest) < 2 or rest[1] == here:
            return None
        fire_next = timeline[1].flames if len(timeline) > 1 else set()
        if not self._walkable(state, rest[1], me) or rest[1] in fire_next:
            return None
        return rest

    def _rt_new_bomb_timers(self, before: GameState, sim: GameState) -> None:
        fuse = int(self._rt.get("new_bomb_fuse", 0)) if self._rt else 0
        if fuse <= 0:
            return
        old = {b.id for b in before.bombs}
        for b in sim.bombs:
            if b.id not in old:
                b.timer = min(b.timer, fuse)

    def _rt_step_cost(self, state: GameState):
        floor = state.floor
        if self._rt is None or floor is None or "s" not in floor:
            return None
        # Gdy działa ciągłoczasowy `rt_escape_path`, czas na piasku jest liczony dokładnie w sekundach;
        # nie nakładaj podwójnej kary dyskretnej po zebraniu speed_up!
        if _has_rt_continuous(state):
            return None
        # Wyłącz dyskretną karę kroku na piasku, gdy efektywna prędkość gracza jest już wysoka (>= 3.6 pola/s)
        base_spd = float(self._rt.get("base_speed", 4.0))
        eff_spd = base_spd * float(self._rt.get("speed_ratio", 1.0))
        if eff_spd >= 3.6:
            return None
        return lambda c: RT_SAND_STEP_COST if (0 <= c < len(floor) and floor[c] == "s") else 1

    # --- predykcja i ucieczka ---

    def _escape(self, state: GameState, me: int, timeline: list[TickInfo], start: Cell | None = None,
                start_t: int = 0,
                best_effort: bool = False, margin: int = 0) -> list[Cell] | None:
        bfs_stats: dict = {}
        path = escape_path(state, me, timeline, self.cfg, start=start, start_t=start_t,
                           best_effort=best_effort, stats=bfs_stats,
                           step_cost=self._step_cost, fire_margin=margin)
        self._ops += int(bfs_stats.get("nodes", 0))
        return path

    def _opponent_reach(self, state: GameState, me: int, h: int | None = None,
                        step_cfg: GameConfig | None = None, start: Cell | None = None) -> dict[Cell, int]:
        eff_h = h if h is not None else self.horizon
        eff_cfg = step_cfg if step_cfg is not None else self.cfg
        return speed_weighted_reach(state, me, eff_h, eff_cfg, start=start)

    def _follow(self, state: GameState, path: list[Cell], mode: str, legal: list[Action]) -> Action:
        w = state.width
        self._plan = list(path)
        plan = [[c % w, c // w] for c in path]
        set_debug(self, family="search", ops=self._ops, detail=f"bfs_nodes={self._ops}",
                  mode=mode, plan=plan, rationale=f"Planner: {mode}, ścieżka {len(path)} pól")
        if len(path) < 2 or path[1] == path[0]:
            return Action.STAY
        action = _direction(path[0], path[1], w)
        return action if action in legal else Action.STAY

    def _hypothetical(self, state: GameState, me: int, mine: Action,
                      theirs: Action, opp_id: int | None = None) -> GameState:
        sim = state.clone()
        actions = [Action.STAY] * len(sim.players)
        actions[me] = mine
        if opp_id is None:
            opp = self._find_primary_opponent(state, me)
            opp_id = opp.id if opp is not None else None
        if opp_id is not None and opp_id < len(sim.players) and sim.players[opp_id].alive:
            actions[opp_id] = theirs
        terr_key = _planner_terrain(state, state.player_cell(me))
        if mine in MOVES:
            w, h_grid = state.width, state.height
            here_c = state.player_cell(me)
            dx, dy = DIRECTIONS[mine]
            ax, ay = here_c % w + dx, here_c // w + dy
            if 0 <= ax < w and 0 <= ay < h_grid:
                adj = ay * w + ax
                if bomb_at(state, adj) is not None:
                    terr_key = _planner_terrain(state, adj)
        step_cfg = rt_effective_cfg(self.cfg, sim, terr_key) if self._rt else self.cfg
        step(sim, actions, step_cfg, record=False)
        self._sync_rt_snapshot(state, sim, me)
        return sim

    def _sync_rt_snapshot(self, before: GameState, sim: GameState, me: int) -> None:
        if self._rt is None:
            return
        self._rt_new_bomb_timers(before, sim)
        if sim.rt is not None:
            tick_s = float(sim.rt.get("tick_seconds", 0.3))
            sim.rt["raw_bomb_fuses"] = {b.id: float(b.timer) * tick_s for b in sim.bombs}
            sim.rt["raw_flames"] = {c: float(v) * tick_s for c, v in sim.flames.items()}
            p_me = sim.players[me]
            sim.rt["me_pos"] = (p_me.x, p_me.y, p_me.vx, p_me.vy)
            sim.rt["me_id"] = me

    # --- grafy: Voronoi & Crate-Weighted Dijkstra ---

    def _voronoi_counts(self, state: GameState, me: int, opponents: list[Player] | None = None) -> tuple[int, int]:
        """Zwraca `(my_cells, opp_cells)` — liczbę pól bliższych nam niż przeciwnikom (w RT ważone prędkością i terenem)."""
        w = state.width
        grid = state.grid
        n_cells = len(grid)
        floor = state.floor
        opps = opponents if opponents is not None else [p for p in state.players if p.id != me and p.alive]
        if not opps:
            return sum(1 for v in grid if v == EMPTY), 0

        my_cell = state.player_cell(me)
        my_spd = _player_speed_in_state(state, me)
        bomb_cells = {int(b.y + 0.5) * w + int(b.x + 0.5) for b in state.bombs}
        opp_start_cells = {state.player_cell(o.id) for o in opps}
        # (czas, owner_is_me, speed, cell)
        h_grid = state.height
        best: dict[Cell, tuple[float, int]] = {}
        heap: list[tuple[float, int, float, Cell]] = [(0.0, 1, my_spd, my_cell)]
        best[my_cell] = (0.0, 1)
        for o in opps:
            oc = state.player_cell(o.id)
            o_spd = _player_speed_in_state(state, o.id)
            if oc not in best:
                best[oc] = (0.0, 0)
                heap.append((0.0, 0, o_spd, oc))
        heapq.heapify(heap)

        my_cnt = opp_cnt = 0
        while heap:
            t, owner, spd, c = heapq.heappop(heap)
            cur = best.get(c)
            if cur is not None and (t > cur[0] + 1e-6 or (abs(t - cur[0]) <= 1e-6 and owner != cur[1])):
                continue
            if owner == 1:
                my_cnt += 1
            else:
                opp_cnt += 1
            cx, cy = c % w, c // w
            for dx, dy in DIR4:
                nx, ny = cx + dx, cy + dy
                if not (0 <= nx < w and 0 <= ny < h_grid):
                    continue
                n = ny * w + nx
                if grid[n] != EMPTY:
                    continue
                if n in bomb_cells and n != my_cell and n not in opp_start_cells:
                    continue
                if state.obstacles and obstacle_at(state, n):
                    continue
                t_mult = terrain_of(floor[n]).speed_mult if (floor is not None and 0 <= n < len(floor)) else 1.0
                nt = t + 1.0 / max(0.5, spd * t_mult)
                prev = best.get(n)
                if prev is None or nt < prev[0] - 1e-6 or (abs(nt - prev[0]) <= 1e-6 and owner > prev[1]):
                    best[n] = (nt, owner)
                    heapq.heappush(heap, (nt, owner, spd, n))
        return my_cnt, opp_cnt

    def _crate_dijkstra_to_opponents(self, state: GameState, me: int, opp_cells: list[Cell]) -> tuple[dict[Cell, float], set[Cell]]:
        """Dijkstra ważony skrzyniami: `EMPTY` = koszt 1, `BOX` = koszt `bomb_timer + 2.5`.

        Zwraca `(dist_to_me, breakthrough_boxes)` — zbiór pierwszych skrzyń na najkrótszej ścieżce do rywali.
        """
        cache_key = tuple(sorted(opp_cells))
        cached = self._crate_cache.get(cache_key)
        if cached is not None:
            return cached
        w = state.width
        grid = state.grid
        n_cells = len(grid)
        here = state.player_cell(me)
        box_cost = float(state.players[me].effective_bomb_timer(self.cfg)) + 2.5
        floor = state.floor
        my_spd = _player_speed_in_state(state, me) if self._rt else 1.0

        dist: dict[Cell, float] = {}
        parent: dict[Cell, Cell | None] = {}
        heap: list[tuple[float, Cell]] = []
        for oc in opp_cells:
            dist[oc] = 0.0
            parent[oc] = None
            heapq.heappush(heap, (0.0, oc))

        h_grid = state.height
        while heap:
            d, c = heapq.heappop(heap)
            if d > dist.get(c, 1e9) + 1e-6:
                continue
            if c == here:
                break
            cx, cy = c % w, c // w
            for dx, dy in DIR4:
                nx, ny = cx + dx, cy + dy
                if not (0 <= nx < w and 0 <= ny < h_grid):
                    continue
                n = ny * w + nx
                if grid[n] == WALL:
                    continue
                if grid[n] == BOX:
                    step_c = box_cost
                else:
                    if self._rt and floor is not None and 0 <= n < len(floor):
                        t_mult = terrain_of(floor[n]).speed_mult
                        step_c = 1.0 / max(0.5, t_mult * (my_spd / max(0.5, float(self._rt.get("base_speed", 4.0)))))
                    else:
                        step_c = 1.0
                nd = d + step_c
                if nd < dist.get(n, 1e9) - 1e-6:
                    dist[n] = nd
                    parent[n] = c
                    heapq.heappush(heap, (nd, n))

        breakthrough_boxes: set[Cell] = set()
        if here in parent:
            cur = here
            seen: set[Cell] = set()
            while cur is not None and cur not in seen:
                seen.add(cur)
                if grid[cur] == BOX:
                    breakthrough_boxes.add(cur)
                    break
                cur = parent.get(cur)
        res = (dist, breakthrough_boxes)
        self._crate_cache[cache_key] = res
        return res

    # --- atak ---

    def _find_primary_opponent(self, state: GameState, me: int) -> Player | None:
        """Wybiera cel: najbliższy osiągalny korytarzowo przeciwnik (z lekką preferencją mniej mobilnych)."""
        enemies = [p for p in state.players if p.id != me and p.alive]
        if not enemies:
            return None
        here = state.player_cell(me)
        reach = self._distances_to(state, me, {here})
        w = state.width
        hx, hy = here % w, here // w

        best_opp: Player | None = None
        best_key: tuple[int, int, int] = (10**9, 10**9, 10**9)

        for opp in enemies:
            opp_cell = state.player_cell(opp.id)
            ox, oy = opp_cell % w, opp_cell // w
            manh = abs(ox - hx) + abs(oy - hy)
            d = reach.get(opp_cell)
            cost = d if d is not None else (100 + manh)
            mob = _cell_mobility(state, opp_cell)
            key = (cost, mob, opp.id)
            if key < best_key:
                best_key = key
                best_opp = opp
        return best_opp

    def _can_setup_plant_kick(self, state: GameState, me: int, step_cfg: GameConfig) -> tuple[bool, Cell | None]:
        """Czy postawienie bomby na `here` pozwala cofnąć się na pole `back` i kopnąć ją w realny cel."""
        p_me = state.players[me]
        if not p_me.has_kick(step_cfg):
            return False, None
        w = state.width
        here = state.player_cell(me)
        rad = p_me.effective_bomb_radius(step_cfg)
        enemies = [p for p in state.players if p.id != me and p.alive]
        enemy_cells = {state.player_cell(e.id) for e in enemies}

        hx, hy = here % w, here // w
        h_grid = state.height
        for a in MOVES:
            dx, dy = DIRECTIONS[a]
            bx, by = hx - dx, hy - dy
            fx, fy = hx + dx, hy + dy
            if not (0 <= bx < w and 0 <= by < h_grid and 0 <= fx < w and 0 <= fy < h_grid):
                continue
            back = by * w + bx
            front = fy * w + fx
            if not self._walkable(state, back, me):
                continue
            if state.obstacles and any(
                (o.vx != 0.0 and int(o.y + 0.5) == back // w)
                or (o.vy != 0.0 and int(o.x + 0.5) == back % w)
                for o in state.obstacles
            ):
                continue
            if state.grid[front] != EMPTY or bomb_at(state, front) is not None:
                continue
            if state.obstacles and obstacle_at(state, front):
                continue
            # Skanujemy korytarz w kierunku kopnięcia (na lodzie bomba ślizga się dalej!)
            max_slide = 10 if (self._rt and _planner_terrain(state, here) == "i") else (
                1 if (self._rt and _planner_terrain(state, here) == "s") else 6
            )
            sx, sy = hx, hy
            for step_d in range(1, max_slide + 1):
                sx += dx
                sy += dy
                if not (0 <= sx < w and 0 <= sy < h_grid):
                    break
                nxt_c = sy * w + sx
                if state.grid[nxt_c] == WALL:
                    break
                if state.obstacles and obstacle_at(state, nxt_c):
                    break
                if state.grid[nxt_c] == BOX:
                    if step_d >= rad:
                        return True, back
                    break
                c = nxt_c
                if step_d >= 2 and enemies:
                    blast = _blast_cells(state, c, rad)
                    if enemy_cells & blast:
                        return True, back
        return False, None

    def _best_attack(self, state: GameState, me: int, legal: list[Action],
                     step_cfg: GameConfig, base_tl: list[TickInfo] | None = None) -> Action | None:
        cfg = step_cfg
        w = state.width
        enemies = [p for p in state.players if p.id != me and p.alive]
        if not enemies:
            return None
        here = state.player_cell(me)
        my_terr = _planner_terrain(state, here)
        p_me = state.players[me]
        rt = self._rt is not None
        use_rt_cont = _has_rt_continuous(state)

        candidates: list[Action] = []
        if Action.BOMB in legal:
            # Wielobombowość w pełni odblokowana zarówno w trybie klasycznym, jak i RT!
            # Bezpieczeństwo łącznej ucieczki wszystkich bomb weryfikowane jest poniżej.
            candidates.append(Action.BOMB)

        # Ofensywne kopanie sąsiedniej nieruchomej bomby
        if p_me.has_kick(cfg):
            for a in MOVES:
                if a in legal:
                    dx, dy = DIRECTIONS[a]
                    adj = here + dy * w + dx
                    b_adj = bomb_at(state, adj) if (0 <= adj < len(state.grid)) else None
                    if b_adj is not None and not b_adj.moving:
                        candidates.append(a)

        if not candidates:
            return None

        # Bazowe terytorium Voronoi, oś czasu, skrzynie przełamania i punkty artykulacji Tarjana (raz na tick)
        if self._base_vor_cache is not None:
            base_my_vor, base_opp_vor = self._base_vor_cache
        else:
            base_my_vor, base_opp_vor = self._voronoi_counts(state, me, enemies)
            self._base_vor_cache = (base_my_vor, base_opp_vor)
        base_bal = base_my_vor - base_opp_vor
        opp_cells_now = [state.player_cell(e.id) for e in enemies]
        _, breakthrough_boxes = self._crate_dijkstra_to_opponents(state, me, opp_cells_now)
        raw_items = getattr(state, "items", None) or ()
        visible_items = {_item_cell(it, w): _item_kind(it) for it in raw_items}
        item_distances = self._distances_to(state, me, {here}) if visible_items else {}
        protected_items = {
            cell for cell, kind in visible_items.items()
            if cell in item_distances and _item_utility(state, p_me, kind, cfg, my_terr) > 0.0
        }
        own_bombs_before = sum(1 for b in state.bombs if b.owner == me)
        if base_tl is None and state.bombs:
            base_h = max(self.horizon, default_horizon(cfg, state))
            base_tl = predict(state, base_h, cfg, absent=me)
        base_opp_walk: dict[int, int] = {}
        if base_tl is not None:
            for opp in enemies:
                occ0 = state.player_cell(opp.id)
                if in_danger(base_tl, occ0):
                    base_opp_walk[opp.id] = len(opponent_escape_analysis(state, opp.id, base_tl, cfg).walk_area)
        # Punkty artykulacji Tarjana dla bliskich przeciwników (deterministyczne kleszcze O(V+E))
        opp_art_cuts: dict[int, dict[Cell, int]] = {}
        hx0, hy0 = state.xy(here)
        for opp in enemies:
            occ0 = state.player_cell(opp.id)
            ox0, oy0 = state.xy(occ0)
            if abs(ox0 - hx0) + abs(oy0 - hy0) <= 8:
                cuts = tarjan_articulation_cuts(state, occ0, max_pocket=12)
                if cuts:
                    opp_art_cuts[opp.id] = cuts
        endgame = (
            float(self._rt.get("time_remaining_s", 999.0)) < min(30.0, 0.30 * float(self._rt.get("match_seconds", 180.0)))
            if self._rt
            else (state.tick > 0.65 * cfg.max_ticks)
        )

        best_score = -1.0
        best_tie = (-1, -1, -9)
        best_action: Action | None = None
        best_path: list[Cell] | None = None
        opp_can_bomb: dict[int, bool] = {}
        for e in enemies:
            if e.id not in self._opp_legal_cache:
                self._opp_legal_cache[e.id] = legal_actions(state, e.id, cfg)
            opp_can_bomb[e.id] = (Action.BOMB in self._opp_legal_cache[e.id])
        for a in candidates:
            # Szybki pre-filtr przed drogim clone()/predict() dla oczywistych pustych bomb
            if a == Action.BOMB:
                rad_pre = p_me.effective_bomb_radius(cfg)
                hit_boxes_pre = _boxes_in_blast(state, here, rad_pre)
                if not hit_boxes_pre and not state.bombs:
                    blast_pre = _blast_cells(state, here, rad_pre)
                    hits_opp = any(state.player_cell(e.id) in blast_pre for e in enemies)
                    hits_cut = any(bool(cuts.keys() & blast_pre) for cuts in opp_art_cuts.values())
                    near_opp_zoning = any(
                        abs(state.xy(state.player_cell(e.id))[0] - hx0) + abs(state.xy(state.player_cell(e.id))[1] - hy0) <= rad_pre + 2
                        for e in enemies
                    )
                    can_pk_pre = p_me.has_kick(cfg) and self._can_setup_plant_kick(state, me, cfg)[0]
                    can_pt_pre = bool(rt and p_me.has_throw(cfg))
                    if not (hits_opp or hits_cut or near_opp_zoning or can_pk_pre or can_pt_pre):
                        continue

            sim = self._hypothetical(state, me, a, Action.STAY)
            if not sim.players[me].alive:
                continue

            h = max(self.horizon, default_horizon(cfg, sim))
            timeline = predict(sim, h, cfg, absent=me)
            k_reach = kickers_reach(sim, me, h, cfg)
            kick_window = {c: max(0, t - 1) for c, t in k_reach.items()}
            cautious = with_kick_threats(sim, me, timeline, cfg, kick_window)
            if rt:
                cautious = with_throw_threats(sim, me, cautious, cfg)

            use_rt_exact_bomb = bool(rt and use_rt_cont and a == Action.BOMB and not any(b.moving for b in sim.bombs))
            mine: list[Cell] | None = None

            if use_rt_exact_bomb:
                old_ids = {b.id for b in state.bombs}
                new_b = next((b for b in sim.bombs if b.id not in old_ids), None)
                if new_b is None:
                    continue
                fuse_s = float(self._rt.get("new_bomb_fuse_s", self._rt.get("fuse_seconds", 1.5)))
                extra_b = [(int(new_b.x + 0.5), int(new_b.y + 0.5), fuse_s, int(new_b.radius))]
                rad_extra = 0.06 if (my_terr == "i" and int(new_b.radius) >= 2) else 0.0
                margin_s = RT_ATTACK_MARGIN_S.get(my_terr, 0.12) + rad_extra + (0.08 if own_bombs_before > 0 else 0.0)
                # Dokładny ciągłoczasowy Dijkstra (propaguje też reakcje łańcuchowe, więc nie trzeba
                # ślepo zakazywać 2. bomby w linii bomby wroga gdy istnieje potwierdzona ucieczka!)
                rt_stats: dict = {}
                rt_esc = rt_escape_path(
                    state, me, cfg, extra_bombs=extra_b, fire_margin_s=margin_s, stats=rt_stats,
                )
                self._ops += int(rt_stats.get("nodes", 0))
                if rt_esc is None:
                    continue
                # Jeśli rywal może kopać/rzucać, dodatkowo sprawdź ucieczkę przeciwko `cautious` (margin=0)
                if cautious is not timeline:
                    if self._escape(sim, me, cautious, margin=0) is None:
                        continue
                mine = rt_esc
            else:
                margin = RT_ATTACK_MARGIN.get(my_terr, 1) if (rt and not use_rt_cont) else 0
                mine = self._escape(sim, me, cautious, margin=margin)
                if mine is None:
                    continue

            if a in MOVES and p_me.has_kick(cfg) and sim.obstacles:
                tl_pres = predict(sim, h, cfg, absent=None)
                if self._escape(sim, me, tl_pres) is None:
                    continue

            # Obrona przed natychmiastową kontrbombą bliskich przeciwników
            counter_safe = True
            for opp in enemies:
                if opp_can_bomb[opp.id]:
                    opp_cell = state.player_cell(opp.id)
                    ox, oy = state.xy(opp_cell)
                    hx, hy = state.xy(here)
                    max_r = max(cfg.bomb_radius, p_me.effective_bomb_radius(cfg), opp.effective_bomb_radius(cfg))
                    if abs(ox - hx) + abs(oy - hy) <= max_r + 2:
                        if not self._survives_counter_bomb(state, me, a, opp.id, cfg):
                            counter_safe = False
                            break
            if not counter_safe:
                continue

            # Ocena ataku przeciwko wszystkim żywym przeciwnikom (kleszcze 2-bombowe + kick/throw rywali!)
            score = 0.0
            threat_score = 0.0
            for opp in enemies:
                opp_sim = sim.players[opp.id]
                if not opp_sim.alive:
                    threat_score += KILL_SCORE
                    continue
                occ = sim.player_cell(opp.id)
                if in_danger(timeline, occ):
                    esc_info = opponent_escape_analysis(sim, opp.id, timeline, cfg)
                    if esc_info.hard_trapped:
                        threat_score += TRAP_SCORE
                    elif not esc_info.walk_area:
                        threat_score += FORCE_ESCAPE_ABILITY_SCORE
                    else:
                        area_len = len(esc_info.walk_area)
                        threat_score += THREAT_SCORE + AREA_SCORE * max(0.0, 1.0 - area_len / AREA_NORM)
                        w0 = base_opp_walk.get(opp.id, 0)
                        if w0 > area_len and area_len <= 3:
                            # Premia kleszczowa za realne zacieśnienie ucieczki rywala 2. bombą
                            threat_score += 28.0 * (w0 - area_len) / max(1, w0) + 18.0 / (area_len + 1)
                elif cfg.physics.knockback and any(occ in info.knocks for info in timeline[1:]):
                    threat_score += THREAT_SCORE * 0.9

            score += threat_score

            # Bilans terytorialny Voronoi + kara za samouwięzienie w małej kieszeni
            if threat_score > 0.0 or a in MOVES:
                after_my_vor, after_opp_vor = self._voronoi_counts(
                    sim, me, [e for e in sim.players if e.id != me and e.alive]
                )
                delta_bal = (after_my_vor - after_opp_vor) - base_bal
                if delta_bal > 0:
                    score += min(14.0, delta_bal * VORONOI_ATK_WEIGHT)
                if after_my_vor <= 4 and after_my_vor < base_my_vor - 3:
                    score -= 18.0

            # Taktyczna ocena kopnięcia bomby na podstawie realnej trajektorii względem rywala
            if a in MOVES and p_me.has_kick(cfg):
                dx, dy = DIRECTIONS[a]
                adj = here + dy * w + dx
                b_before = bomb_at(state, adj) if (0 <= adj < len(state.grid)) else None
                for opp in enemies:
                    opp_c = state.player_cell(opp.id)
                    ox, oy = state.xy(opp_c)
                    d_before = abs((adj % w) - ox) + abs((adj // w) - oy) if b_before is not None else 999
                    for b in sim.bombs:
                        if b.moving or b.moved:
                            bx, by = int(b.x + 0.5), int(b.y + 0.5)
                            dist_to_opp = abs(bx - ox) + abs(by - oy)
                            if dist_to_opp <= b.radius:
                                score += THREAT_SCORE * 0.85
                            elif dist_to_opp < d_before and dist_to_opp <= b.radius + 2:
                                score += 3.0

            if a == Action.BOMB:
                rad = p_me.effective_bomb_radius(cfg)
                hit_boxes = _boxes_in_blast(sim, here, rad)
                boxes = len(hit_boxes)
                bt_hits = len(hit_boxes & breakthrough_boxes)
                opp_reachable = any(self._reachable(state, me, state.player_cell(e.id)) for e in enemies)

                # W trybie wielobombowym 2.+ bomba musi dawać realny zysk (pułapka/zagrożenie/łańcuch/skrzynia przełamania)
                chain_bonus = 0.0
                if own_bombs_before > 0:
                    blast_now = _blast_cells(state, here, rad)
                    triggers_chain = any(
                        (int(b.y + 0.5) * w + int(b.x + 0.5)) in blast_now for b in state.bombs
                    )
                    if triggers_chain and (threat_score > 0.0 or boxes >= 2):
                        chain_bonus = 3.5
                    elif threat_score <= 0.0 and bt_hits == 0 and boxes < 2:
                        continue

                # Pełny Plant-and-Kick (sprawdzany PRZED filtrem rt boxes==0/threat<=0!)
                has_plant_setup = False
                if p_me.has_kick(cfg):
                    can_pk, back_cell = self._can_setup_plant_kick(state, me, cfg)
                    if can_pk and back_cell is not None:
                        has_plant_setup = True
                        score += 4.5
                        on_obs_lane = bool(state.obstacles) and any(
                            (o.vx != 0.0 and int(o.y + 0.5) == back_cell // w)
                            or (o.vy != 0.0 and int(o.x + 0.5) == back_cell % w)
                            for o in state.obstacles
                        )
                        if len(mine) >= 2 and back_cell != mine[1] and not on_obs_lane:
                            pk_esc = self._escape(sim, me, cautious, start=back_cell, start_t=1)
                            if pk_esc is not None and len(pk_esc) <= len(mine):
                                mine = [here] + pk_esc

                # Plant-and-Throw (RT): premia za bombę, którą można bezpiecznie przerzucić w zasięg rywala
                if rt and self._rt and p_me.has_throw(cfg):
                    t_levels = self._rt.get("player_throw_levels") or []
                    t_cds = self._rt.get("player_throw_cds") or []
                    t_lv = int(t_levels[me]) if me < len(t_levels) else int(p_me.can_throw or 0)
                    t_cd = float(t_cds[me]) if me < len(t_cds) else 0.0
                    if t_lv > 0 and t_cd <= 0.15:
                        reach_len = int(self._rt.get("throw_range_lv2", 3)) if t_lv >= 2 else int(self._rt.get("throw_range", 2))
                        hx, hy = state.xy(here)
                        enemy_cells = {state.player_cell(e.id) for e in enemies}
                        for dx_t, dy_t in DIR4:
                            spot = _rt_find_landing(state, hx, hy, dx_t, dy_t, reach_len)
                            if spot is None or (spot[1] * w + spot[0] == here):
                                continue
                            if _blast_cells(state, spot[1] * w + spot[0], rad) & enemy_cells:
                                has_plant_setup = True
                                score += 3.0
                                break

                if rt and boxes == 0 and threat_score <= 0.0 and not has_plant_setup:
                    continue

                if boxes > 0:
                    box_val = boxes * (0.95 if opp_reachable else 1.65)
                    if boxes >= 2:
                        box_val += 0.95 * (boxes - 1)
                    if bt_hits > 0:
                        box_val += 3.7 * bt_hits
                    score += box_val

                # Ochrona widocznych cennych nagród (nie wysadzaj własnej nagrody, chyba że daje pułapkę)
                if visible_items and threat_score < TRAP_SCORE:
                    blast_cells = _blast_cells(state, here, rad)
                    if blast_cells & protected_items:
                        # Nie niszcz ulepszenia, do którego Planner ma bezpieczną trasę.
                        continue
                    for ic, ikind in visible_items.items():
                        if ic in blast_cells:
                            util = _item_utility(state, p_me, ikind, cfg, my_terr)
                            if util > 0.0:
                                score -= max(3.0, util)

                # Odcięcie korytarza (zoning) i presja końcówki
                if opp_reachable:
                    for opp in enemies:
                        opp_c = state.player_cell(opp.id)
                        ox, oy = state.xy(opp_c)
                        hx, hy = state.xy(here)
                        manh = abs(ox - hx) + abs(oy - hy)
                        if (ox == hx or oy == hy) and manh <= rad + 1 and _clear_los(state, here, opp_c):
                            score += 2.2
                if endgame and threat_score > 0.0:
                    score += 2.0
                # Premia za odcięcie punktu artykulacji Tarjana (deterministyczne kleszcze)
                if opp_art_cuts:
                    blast_cut = _blast_cells(state, here, rad)
                    best_cut_bonus = 0.0
                    for opp_id_c, cuts in opp_art_cuts.items():
                        for u_cut, sub_v in cuts.items():
                            if u_cut in blast_cut:
                                bonus_c = 24.0 / (sub_v + 1.0)
                                if bonus_c > best_cut_bonus:
                                    best_cut_bonus = bonus_c
                    score += best_cut_bonus
                score += chain_bonus
                # Kontekstowy koszt alternatywny bomby: spójny z fazą farmienia w _approach.
                if threat_score > 0.0 or has_plant_setup:
                    bomb_cost = 4.0
                elif boxes > 0:
                    farming_now = self._should_farm(state, me, enemies, self._distances_to(state, me, {here}), cfg)
                    if farming_now or not opp_reachable or bt_hits > 0:
                        bomb_cost = 0.10 if own_bombs_before == 0 else 0.50
                    else:
                        bomb_cost = 1.20
                else:
                    bomb_cost = 4.5
                score -= bomb_cost

            end_mob = _cell_mobility(sim, mine[-1]) if mine else 0
            tie = (end_mob, -len(mine), -_CANONICAL_ACTION_ORDER[a])
            if score > best_score + 1e-6 or (abs(score - best_score) <= 1e-6 and tie > best_tie):
                best_score, best_tie, best_action, best_path = score, tie, a, mine

        min_score = 0.25 if (endgame or state.tick > 120 or self._wait_count >= 2) else MIN_ATTACK_SCORE
        if best_action is None or best_score < min_score:
            return None

        if self._rt is not None and best_action in MOVES:
            dx, dy = DIRECTIONS[best_action]
            adj = here + dy * w + dx
            self._plan = [here, adj] if (0 <= adj < len(state.grid) and bomb_at(state, adj) is not None) else (list(best_path) if best_path else [here])
        else:
            self._plan = list(best_path) if best_path else [here]
        plan = [[c % w, c // w] for c in self._plan]
        set_debug(self, family="search", ops=self._ops, detail=f"bfs_nodes={self._ops}",
                  mode="kick" if best_action in MOVES else "attack", plan=plan,
                  rationale=f"atak score={best_score:.1f}")
        self.debug["score"] = round(best_score, 1)
        return best_action

    def _survives_counter_bomb(self, state: GameState, me: int, mine: Action, opp_id: int,
                               step_cfg: GameConfig) -> bool:
        sim = self._hypothetical(state, me, mine, Action.BOMB, opp_id=opp_id)
        if not sim.players[me].alive:
            return False
        h = max(self.horizon, default_horizon(step_cfg, sim))
        timeline = predict(sim, h, step_cfg, absent=me)
        k_reach = kickers_reach(sim, me, h, step_cfg)
        cautious = with_kick_threats(sim, me, timeline, step_cfg, k_reach)
        if self._rt is not None:
            cautious = with_throw_threats(sim, me, cautious, step_cfg)
        return self._escape(sim, me, cautious) is not None

    def decide_throw(self, game: Any, pid: int) -> bool:
        """Deterministyczna polityka rzutu w trybie RT: bezpieczny rzut ratunkowy lub ofensywny."""
        from bomberman.realtime.bots import discrete_state

        p = game.state.players[pid]
        if not p.stats.can_throw or p.throw_cd > 0.0:
            return False
        cx, cy = p.cell
        bomb = game._bomb_in_cell(cx, cy)
        if bomb is None or bomb.moving or bomb.flight is not None:
            return False
        w, h = game.state.width, game.state.height
        dx, dy = p.face
        reach = game._throw_reach(p)
        if reach <= 0:
            return False
        target = game._find_landing(cx, cy, dx, dy, reach, bomb)
        if target is None or target == (cx, cy):
            return False
        if not (1 <= target[0] < w - 1 and 1 <= target[1] < h - 1):
            return False

        d_state = discrete_state(game, me=pid)
        tb = next((b for b in d_state.bombs if b.id == bomb.id), None)
        if tb is None:
            return False
        horiz = default_horizon(game.game_cfg, d_state)
        use_cont = _has_rt_continuous(d_state)

        tb_sim = d_state.clone()
        tb_moved = next((b for b in tb_sim.bombs if b.id == bomb.id), None)
        if tb_moved is None:
            return False
        rt_meta = tb_sim.rt or {}
        tick_s = max(1e-6, float(rt_meta.get("tick_seconds", 0.3)))
        flight_s = float(rt_meta.get("throw_seconds", 0.35))
        flight_ticks = max(1, int(round(flight_s / tick_s)))
        tb_sim.bombs = [b for b in tb_sim.bombs if b.id != bomb.id]
        for _ in range(flight_ticks):
            step(tb_sim, [Action.STAY] * len(tb_sim.players), game.game_cfg, record=False)
            if not tb_sim.players[pid].alive:
                return False
        tb_moved.x, tb_moved.y = float(target[0]), float(target[1])
        tb_moved.vx = tb_moved.vy = 0.0
        tb_moved.moved = True
        tb_moved.timer = max(1, tb_moved.timer - flight_ticks)
        tb_sim.bombs.append(tb_moved)
        if tb_sim.rt is not None:
            old_fuses = (d_state.rt or {}).get("raw_bomb_fuses") or {}
            tb_sim.rt["raw_bomb_fuses"] = {
                b.id: max(0.05, float(old_fuses[b.id]) - flight_s) if b.id in old_fuses else float(b.timer) * tick_s
                for b in tb_sim.bombs
            }
            tb_sim.rt["raw_flames"] = {c: float(v) * tick_s for c, v in tb_sim.flames.items()}
            p_me = tb_sim.players[pid]
            tb_sim.rt["me_pos"] = (p_me.x, p_me.y, p_me.vx, p_me.vy)
            tb_sim.rt["me_id"] = pid
        tl = predict(tb_sim, horiz, game.game_cfg, absent=pid)
        if use_cont:
            if rt_escape_path(tb_sim, pid, game.game_cfg, fire_margin_s=0.10) is None:
                return False
        elif escape_path(tb_sim, pid, tl, game.game_cfg) is None:
            return False

        # 1. Ratunek z zablokowania na bombie
        if use_cont:
            if rt_escape_path(d_state, pid, game.game_cfg, fire_margin_s=0.06) is None:
                return True
        else:
            tl_now = predict(d_state, horiz, game.game_cfg, absent=pid)
            if escape_path(d_state, pid, tl_now, game.game_cfg) is None:
                return True

        # 2. Ofensywa: więzi lub zagraża rywalowi albo niszczy skrzynie
        enemies = [e for e in tb_sim.players if e.id != pid and e.alive]
        for opp in enemies:
            occ = tb_sim.player_cell(opp.id)
            if in_danger(tl, occ):
                return True
        if _boxes_in_blast(d_state, target[1] * w + target[0], tb.radius):
            return True
        return False

    # --- podchodzenie (100% deterministyczne) ---

    def _trace_approach_steps(self, state: GameState, me: int, start: Cell,
                              dist: dict[Cell, int], max_steps: int = 3) -> list[Cell]:
        w = state.width
        res = [start]
        cur = start
        cur_d = dist.get(cur)
        if cur_d is None or cur_d <= 0:
            return res
        h_grid = state.height
        for _ in range(max_steps):
            best_n = None
            best_d = cur_d
            cx, cy = cur % w, cur // w
            for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0)):
                nx, ny = cx + dx, cy + dy
                if not (0 <= nx < w and 0 <= ny < h_grid):
                    continue
                n = ny * w + nx
                nd = dist.get(n)
                if nd is not None and nd < best_d and self._walkable(state, n, me):
                    best_d = nd
                    best_n = n
            if best_n is None:
                break
            res.append(best_n)
            cur = best_n
            cur_d = best_d
            if cur_d <= 0:
                break
        return res

    def _should_farm(
        self,
        state: GameState,
        me: int,
        enemies: list[Player],
        dist_me: dict[Cell, int],
        cfg: GameConfig,
    ) -> bool:
        """Wspólna decyzja gospodarcza dla _approach i _best_attack: czy priorytetem jest niszczenie skrzyń."""
        boxes = box_neighbours(state)
        if not boxes:
            return False
        p_me = state.players[me]
        radius = p_me.effective_bomb_radius(cfg)
        pu_on = bool(self._rt and self._rt.get("powerups_enabled", False))
        endgame = (
            float(self._rt.get("time_remaining_s", 999.0)) < min(30.0, 0.30 * float(self._rt.get("match_seconds", 180.0)))
            if self._rt
            else (state.tick > 0.65 * cfg.max_ticks)
        )
        if endgame:
            return False
        primary_opp = self._find_primary_opponent(state, me)
        opp_dist_now = 999
        opp_mob_now = 4
        if primary_opp is not None:
            opp_c_now = state.player_cell(primary_opp.id)
            opp_mob_now = _cell_mobility(state, opp_c_now)
            d_direct = dist_me.get(opp_c_now)
            if d_direct is not None:
                opp_dist_now = d_direct
            else:
                atk_now = attack_cells(state, opp_c_now, radius)
                opp_dist_now = min((dist_me.get(c, 999) for c in atk_now), default=999)
        my_power = _player_power_score(state, p_me, cfg)
        max_opp_power = max((_player_power_score(state, e, cfg) for e in enemies), default=0.0)
        power_diff = my_power - max_opp_power
        headroom = _upgrade_headroom(state, p_me, cfg) if pu_on else 0
        underpowered = (power_diff < -0.1) or (
            pu_on and p_me.effective_max_bombs(cfg) == 1 and radius == 1
        )
        return bool(
            power_diff < 1.5 and (
                (pu_on and (
                    underpowered
                    or (power_diff < 1.2 and headroom >= 2 and opp_dist_now > 4 and opp_mob_now >= 2)
                    or (opp_dist_now > 6 and opp_mob_now >= 2)
                ))
                or (not pu_on and len(dist_me) < 10)
            )
        )

    def _approach(self, state: GameState, me: int, timeline: list[TickInfo], legal: list[Action],
                  step_cfg: GameConfig, opp_reach: dict[Cell, int]) -> Action:
        cfg = step_cfg
        w = state.width
        here = state.player_cell(me)
        my_terr = _planner_terrain(state, here)
        enemies = [p for p in state.players if p.id != me and p.alive]
        if not enemies:
            return Action.STAY

        p_me = state.players[me]
        primary_opp = self._find_primary_opponent(state, me)
        opp_cells = [state.player_cell(e.id) for e in enemies]
        dist_me = self._distances_to(state, me, {here})

        # 1. Wyścig po wartościowe, bezpieczne nagrody (power-upy)
        dist: dict[Cell, int] = {}
        items = getattr(state, "items", None)
        if items:
            best_item_score = 0.0
            best_item_cell: Cell | None = None
            for it in items:
                ic = _item_cell(it, w)
                if ic not in dist_me or not self._walkable(state, ic, me):
                    continue
                d_to_it = dist_me[ic]
                if d_to_it > 7:
                    continue
                util = _item_utility(state, p_me, _item_kind(it), cfg, my_terr)
                if util <= 0.0:
                    continue
                # Wyścig deterministyczny: idź jeśli mamy szansę zdążyć przed rywalem (+1 marginesu)
                opp_d = opp_reach.get(ic, 99)
                if d_to_it <= opp_d + 1:
                    val = util / max(1.0, float(d_to_it))
                    if val > best_item_score:
                        best_item_score = val
                        best_item_cell = ic
            if best_item_cell is not None:
                dist = self._distances_to(state, me, {best_item_cell})

        # 2. Pola startowe kopnięcia już leżącej bomby w stronę przeciwnika
        if here not in dist and p_me.has_kick(cfg) and state.bombs:
            kick_launches: set[Cell] = set()
            for b in state.bombs:
                if b.moving:
                    continue
                bx, by = int(b.x + 0.5), int(b.y + 0.5)
                h_grid = state.height
                for dx, dy in DIR4:
                    lx, ly = bx - dx, by - dy
                    fx, fy = bx + dx, by + dy
                    if not (0 <= lx < w and 0 <= ly < h_grid and 0 <= fx < w and 0 <= fy < h_grid):
                        continue
                    lc = ly * w + lx
                    fc = fy * w + fx
                    if not self._walkable(state, lc, me) or state.grid[fc] != EMPTY:
                        continue
                    d_lc = dist_me.get(lc)
                    if d_lc is None or d_lc >= b.timer:
                        continue
                    if any(
                        ((state.player_cell(e.id) % w - bx) * dx + (state.player_cell(e.id) // w - by) * dy > 0)
                        and (
                            (dx != 0 and abs(state.player_cell(e.id) // w - by) <= b.radius)
                            or (dy != 0 and abs(state.player_cell(e.id) % w - bx) <= b.radius)
                        )
                        for e in enemies
                    ):
                        kick_launches.add(lc)
            if kick_launches:
                dist = self._distances_to(state, me, kick_launches)

        # 2b. Aktywne zamykanie kleszczy (Pincer Intercept): gdy rywal już jest w strefie bomby,
        #     a my mamy wolną bombę, podejdź na punkt artykulacji Tarjana odcinający jego ucieczkę!
        if (here not in dist and state.bombs and p_me.bombs_used < p_me.effective_max_bombs(cfg)):
            first_fire_map = danger_ticks(timeline)
            pincer_cells: set[Cell] = set()
            for e in enemies:
                e_cell = state.player_cell(e.id)
                if in_danger(timeline, e_cell):
                    e_info = opponent_escape_analysis(state, e.id, timeline, cfg)
                    if 1 <= len(e_info.walk_area) <= 12:
                        bn = escape_bottlenecks(state, e_info.walk_area, e_cell)
                        t_hit = first_fire_map.get(e_cell, 4)
                        for c in bn:
                            d_c = dist_me.get(c)
                            if d_c is not None and d_c <= max(1, min(4, t_hit)):
                                pincer_cells.add(c)
            if pincer_cells:
                dist = self._distances_to(state, me, pincer_cells)

        # 3. Strategiczne farmienie (Crate Efficiency Ratio) vs pościg (wspólne z _best_attack):
        radius = p_me.effective_bomb_radius(cfg)
        boxes = box_neighbours(state)
        should_farm = self._should_farm(state, me, enemies, dist_me, cfg)

        if here not in dist and should_farm:
            _, bt_boxes_farm = self._crate_dijkstra_to_opponents(state, me, opp_cells)
            fuse_s = float(self._rt.get("fuse_seconds", 1.5)) if self._rt else float(cfg.bomb_timer)
            cluster_cells = _best_box_cluster_cells(
                state, dist_me, radius, here,
                p_speed=_player_speed_in_state(state, me),
                bt_boxes=bt_boxes_farm,
                fuse_s=fuse_s,
            )
            if cluster_cells:
                dist = self._distances_to(state, me, cluster_cells)

        # 4. Pola ataku najbliższego żywego przeciwnika (gdy nie farmimy lub nie ma bliskich skrzyń)
        if here not in dist and primary_opp is not None:
            targets = attack_cells(state, state.player_cell(primary_opp.id), radius)
            if targets:
                dist = self._distances_to(state, me, targets)

        # 5. Crate-Weighted Dijkstra: skrzynie przełamania otwierające najkrótszą drogę do rywali
        if here not in dist and boxes:
            _, bt_boxes = self._crate_dijkstra_to_opponents(state, me, opp_cells)
            h_grid = state.height
            bt_adj = {
                (b // w + dy) * w + (b % w + dx)
                for b in bt_boxes
                for dx, dy in DIR4
                if 0 <= b % w + dx < w
                and 0 <= b // w + dy < h_grid
                and ((b // w + dy) * w + (b % w + dx)) in dist_me
            }
            if bt_adj:
                dist = self._distances_to(state, me, bt_adj)
            if here not in dist and primary_opp is not None:
                ox, oy = state.xy(state.player_cell(primary_opp.id))
                reachable_boxes = [b for b in boxes if b in dist_me]
                if reachable_boxes:
                    best_boxes = sorted(reachable_boxes, key=lambda b: (abs(b % w - ox) + abs(b // w - oy), b))[:4]
                    dist = self._distances_to(state, me, set(best_boxes))
            if here not in dist:
                dist = self._distances_to(state, me, boxes)

        # 5. Otwarta mapa: podejście w stronę najbliższego wroga (zoning)
        if here not in dist and primary_opp is not None and dist_me:
            ox, oy = state.xy(state.player_cell(primary_opp.id))
            closest = min(dist_me, key=lambda c: (abs(c % w - ox) + abs(c // w - oy), c))
            dist = self._distances_to(state, me, {closest})

        inf = float("inf")
        here_dist = dist.get(here, inf)
        last_dir = DIRECTIONS.get(self._last_action)
        cur_sig = (here, state.grid.count(BOX), len(state.bombs))
        loop_count = self._state_visits.count(cur_sig)

        # 100% deterministyczna kolejność kandydatów (zero losowości!)
        raw_options: list[tuple[float, int, int, Action, Cell, float]] = []
        for a in legal:
            if a == Action.BOMB:
                continue
            n = here
            hysteresis = 0.0
            if a != Action.STAY:
                dx, dy = DIRECTIONS[a]
                n = here + dy * w + dx
                if bomb_at(state, n) is not None:
                    continue
                if last_dir is not None:
                    if (dx, dy) == (-last_dir[0], -last_dir[1]):
                        hysteresis = 1.2
                    elif (dx, dy) == last_dir:
                        hysteresis = -0.15
            raw_d = dist.get(n, inf)
            hist_penalty = self._history.count(n) * (2.2 if loop_count >= 2 else 1.4)

            # Unikanie crossfire w FFA (3–4 graczy): kara za wchodzenie między dwóch bliskich rywali
            crossfire_penalty = 0.0
            if len(enemies) >= 2 and a != Action.STAY:
                close_opps = sum(
                    1 for e in enemies
                    if abs(n % w - state.player_cell(e.id) % w) + abs(n // w - state.player_cell(e.id) // w) <= 3
                )
                if close_opps >= 2:
                    crossfire_penalty = 1.8

            mob = _cell_mobility(state, n)
            raw_options.append((
                raw_d + hist_penalty + hysteresis + crossfire_penalty,
                -mob,
                _CANONICAL_ACTION_ORDER[a],
                a,
                n,
                raw_d,
            ))
        raw_options.sort()

        fire_next = timeline[1].flames if len(timeline) > 1 else set()
        knock_next = timeline[1].knocks if (cfg.physics.knockback and len(timeline) > 1) else {}
        free_direct: list[tuple[float, Action, Cell, list[Cell]]] = []
        free_flank: list[tuple[float, Action, Cell, list[Cell]]] = []
        free_stay: list[tuple[float, Action, Cell, list[Cell]]] = []

        for sort_k, _, _, a, n, raw_d in raw_options:
            if n in fire_next or n in knock_next:
                continue
            path = self._escape(state, me, timeline, start=n, start_t=1)
            if path is None:
                continue

            counter_safe = True
            for opp in enemies:
                if opp.id not in self._opp_legal_cache:
                    self._opp_legal_cache[opp.id] = legal_actions(state, opp.id, cfg)
                if Action.BOMB in self._opp_legal_cache[opp.id]:
                    ox, oy = state.xy(state.player_cell(opp.id))
                    max_r = max(cfg.bomb_radius, p_me.effective_bomb_radius(cfg), opp.effective_bomb_radius(cfg))
                    if abs(n % w - ox) + abs(n // w - oy) <= max_r + 2:
                        if not self._survives_counter_bomb(state, me, a, opp.id, cfg):
                            counter_safe = False
                            break
            if not counter_safe:
                continue

            entry = (sort_k, a, n, path)
            if a == Action.STAY:
                free_stay.append(entry)
            elif raw_d < here_dist:
                free_direct.append(entry)
                # Leniwe przerwanie: pierwszy bezpieczny bezpośredni krok wystarczy (jeśli nie łamiemy pętli)
                if loop_count < 2:
                    break
            elif raw_d <= here_dist + 1 and raw_d != inf:
                free_flank.append(entry)

        chosen: tuple[float, Action, Cell, list[Cell]] | None = None
        mode = "approach"
        rationale = "podejście z bezpieczną ucieczką"

        # Deterministyczne przełamanie pętli: przy powtórzeniu stanu preferuj flankę
        if loop_count >= 2 and free_flank:
            chosen = free_flank[0]
            mode = "flank"
            rationale = "deterministyczne przełamanie pętli (flanka)"
        elif free_direct:
            chosen = free_direct[0]
        elif free_flank and (self._wait_count >= 1 or not free_stay):
            chosen = free_flank[0]
            mode = "flank"
            rationale = "ruch flankujący (przełamanie impasu)"
        elif free_stay:
            chosen = free_stay[0]
            mode = "wait"
            rationale = "brak lepszego ruchu — czekam"
        elif free_flank:
            chosen = free_flank[0]
            mode = "flank"
            rationale = "wymuszony ruch boczny"

        if chosen is not None:
            _, a, n, path = chosen
            if len(path) == 1 and n != here and n in dist:
                path = self._trace_approach_steps(state, me, n, dist, max_steps=self.rt_approach_steps)
            self._plan = [here] + path if (not path or path[0] != here) else list(path)
            plan = [[c % w, c // w] for c in self._plan]
            set_debug(self, family="search", ops=self._ops, detail=f"bfs_nodes={self._ops}",
                      mode=mode, plan=plan, rationale=rationale)
            return a

        self._plan = [here]
        set_debug(self, family="search", ops=self._ops, detail=f"bfs_nodes={self._ops}",
                  mode="wait", rationale="brak bezpiecznego ruchu — czekam")
        return Action.STAY

    def _walkable(self, state: GameState, cell: Cell, me: int) -> bool:
        if not (0 <= cell < len(state.grid)):
            return False
        if state.grid[cell] != EMPTY or bomb_at(state, cell) is not None:
            return False
        if state.obstacles and obstacle_at(state, cell):
            return False
        return True

    def _distances_to(self, state: GameState, me: int, sources: set[Cell]) -> dict[Cell, int]:
        key = frozenset(sources)
        cached = self._dist_cache.get(key)
        if cached is not None:
            return cached
        w = state.width
        here = state.player_cell(me)
        dist: dict[Cell, int] = {}
        queue: deque[Cell] = deque()
        for s in sorted(sources):
            if s == here or self._walkable(state, s, me):
                dist[s] = 0
                queue.append(s)
        h_grid = state.height
        while queue:
            c = queue.popleft()
            d = dist[c]
            cx, cy = c % w, c // w
            for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0)):
                nx, ny = cx + dx, cy + dy
                if not (0 <= nx < w and 0 <= ny < h_grid):
                    continue
                n = ny * w + nx
                if n not in dist and (n == here or self._walkable(state, n, me)):
                    dist[n] = d + 1
                    queue.append(n)
        self._dist_cache[key] = dist
        return dist

    def _reachable(self, state: GameState, me: int, target: Cell) -> bool:
        w, h_grid = state.width, state.height
        tx, ty = target % w, target // w
        neighbours = {
            (ty + dy) * w + (tx + dx)
            for dx, dy in DIR4
            if 0 <= tx + dx < w and 0 <= ty + dy < h_grid
        }
        return state.player_cell(me) in self._distances_to(state, me, neighbours)
