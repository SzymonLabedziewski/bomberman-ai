"""Boty w czasie rzeczywistym: adapter silnika ciągłego do dyskretnych botów.

`discrete_state()` zamienia stan ciągły na `GameState` (pola = zaokrąglone pozycje, zapalniki
i ogień w tickach logicznych). `BotDriver` co chwilę prosi bota o akcję (w wątku, pętla 60 Hz
nigdy nie czeka) i zamienia ją na sterowanie: cel to środek sąsiedniego pola, ruch trwa
do jego osiągnięcia, a bomba jest kładziona na polu, dla którego bot ją wybrał.
`seek_item()` dodaje prostą logikę zbierania nagród, gdy bezpiecznie.
"""

from __future__ import annotations

import math
import time
from collections import deque
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

from bomberman.ai.base import Bot
from bomberman.ai.danger import danger_ticks, default_horizon, predict
from bomberman.engine.rules import bomb_at, legal_actions
from bomberman.engine.state import BOX, DIRECTIONS, EMPTY, Action, Bomb, GameState, Player
from bomberman.realtime.engine import RtGame
from bomberman.realtime.state import RtItem
from bomberman.realtime.terrain import terrain_of

_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="rt-bot")
SEEK_DEPTH = 8


REACTION_MARGIN = 0.2   # s: opóźnienie decyzji plus czas wejścia na pole; ogień "trwa" o tyle dłużej


def _fuse_ticks(seconds: float, tick_s: float) -> int:
    """Zapalnik w tickach, zaokrąglony w dół: bot zakłada wybuch nie później niż w rzeczywistości."""
    return max(1, int(seconds / tick_s + 1e-9))


def _flame_ticks(seconds: float, tick_s: float) -> int:
    """Czas ognia w tickach, zaokrąglony w górę i powiększony o margines reakcji."""
    return max(1, math.ceil((seconds + REACTION_MARGIN) / tick_s - 1e-9))


def discrete_state(game: RtGame, me: int | None = None) -> GameState:
    """Dyskretna kopia stanu dla botów (patrz docs/zasady.md, rozdział 8.6).

    Most classic ↔ realtime:
    - Pozycje graczy są rzutowane na środki komórek bez kopiowania chwilowych prędkości
      (vx=vy=0 w GameState), dzięki czemu `legal_actions` nie blokuje planowania podczas
      poślizgu na lodzie; faktycznym wyhamowaniem i centrowaniem steruje `BotDriver`.
    - Zapalniki istniejących bomb odzwierciedlają czas fizyczny (bez skalowania piaskiem gracza).
      Spowolnienie na piasku: custom_bomb_timer / new_bomb_fuse oraz step_cost w Plannerze.
    """
    s = game.state
    cfg = game.cfg
    tick_s = cfg.tick_seconds
    w = s.width
    players = [
        Player(p.id, float(int(p.x + 0.5)), float(int(p.y + 0.5)), alive=p.alive, bombs_used=p.bombs_used,
               custom_max_bombs=p.stats.max_bombs, custom_bomb_timer=cfg.game.bomb_timer,
               custom_bomb_radius=p.stats.radius, can_kick=p.stats.can_kick, can_throw=p.stats.can_throw)
        for p in s.players
    ]

    # Współczynnik prędkości na podłożu (dla gracza me)
    speed_ratio = 1.0
    on_ice = False
    if me is not None and 0 <= me < len(s.players):
        me_p = s.players[me]
        if me_p.alive:
            cx, cy = me_p.cell
            tile = s.floor[cy * w + cx] if s.floor and 0 <= cy * w + cx < len(s.floor) else "g"
            terr = terrain_of(tile)
            on_ice = (tile == "i")
            v_eff = me_p.stats.speed * terr.speed_mult
            v_base = cfg.base_speed
            if v_base > 0 and v_eff < v_base:
                speed_ratio = v_eff / v_base

    if speed_ratio < 1.0 and me is not None and 0 <= me < len(players):
        # Skalujemy tylko planowany zapalnik NOWEJ bomby na piasku (nie istniejących bomb na mapie)
        min_safe_timer = players[me].effective_bomb_radius(cfg.game) + 2
        scaled_timer = math.floor(cfg.game.bomb_timer * speed_ratio)
        players[me].custom_bomb_timer = max(min_safe_timer, scaled_timer)
    elif on_ice and me is not None and 0 <= me < len(players):
        # Na lodzie uwzględnij zapas na bezwładność przy starcie i hamowaniu
        min_safe_timer = players[me].effective_bomb_radius(cfg.game) + 2
        players[me].custom_bomb_timer = max(min_safe_timer, cfg.game.bomb_timer - 1)

    bombs = []
    for b in s.bombs:
        if b.flight is not None:
            # Lont tyka także w locie (RtGame.step), więc czasu lotu nie dodajemy do zapalnika
            x, y = b.flight[2], b.flight[3]
            vx = vy = 0.0
            fuse = _fuse_ticks(b.fuse, tick_s)
        else:
            x, y = b.x, b.y
            vx, vy = b.vx * tick_s, b.vy * tick_s
            fuse = _fuse_ticks(b.fuse, tick_s)

        bombs.append(Bomb(b.id, b.owner, x, y, fuse, b.radius, vx, vy, b.moved))
    flames = {c: _flame_ticks(t, tick_s) for c, t in s.flames.items()}
    floor_copy = list(s.floor) if s.floor else None
    items_copy = list(s.items) if (cfg.powerups and s.items) else None
    # Zapalnik, jaki bot zobaczy w kolejnym snapshocie tuż po postawieniu bomby
    new_bomb_fuse = max(1, _fuse_ticks(cfg.fuse_seconds - cfg.dt, tick_s))
    if speed_ratio < 1.0:
        new_bomb_fuse = max(1, math.floor(new_bomb_fuse * speed_ratio))
    rt_meta: dict[str, Any] = {"new_bomb_fuse": new_bomb_fuse, "speed_ratio": speed_ratio, "on_ice": on_ice}
    return GameState(w, s.height, list(s.grid), players, bombs, [], flames, {c: 0 for c in flames},
                     tick=int(s.time / tick_s), next_bomb_id=s.next_bomb_id, done=s.done, winner=s.winner,
                     floor=floor_copy, items=items_copy, rt=rt_meta)


def seek_item(state: GameState, me: int, items: list[RtItem], cfg: Any) -> Action | None:
    """Pierwszy krok do najbliższej nagrody osiągalnej bezpieczną ścieżką (albo None)."""
    if not items:
        return None
    w = state.width
    targets = {it.y * w + it.x for it in items}
    if not targets:
        return None
    here = state.player_cell(me)
    danger: dict[int, int] = {}
    timeline = None
    if state.bombs or state.flames:
        timeline = predict(state, default_horizon(cfg, state), cfg, absent=me)
        danger = danger_ticks(timeline)
    floor = getattr(state, "floor", None)
    prev: dict[int, int | None] = {here: None}
    depth = {here: 0}
    queue = deque([here])
    found: int | None = None
    while queue:
        c = queue.popleft()
        if c in targets and c != here:
            found = c
            break
        d = depth[c]
        if d >= SEEK_DEPTH:
            continue
        for n in (c - w, c + w, c - 1, c + 1):
            if not (0 <= n < len(state.grid)):
                continue
            if n in prev or state.grid[n] != EMPTY or bomb_at(state, n) is not None:
                continue
            t = danger.get(n)
            margin = 3 if (floor and 0 <= n < len(floor) and floor[n] == "i") else 2
            # Target też musi być bezpieczny — nie wchodź pod ogień po power-up
            if t is not None and t <= d + margin:
                continue
            prev[n] = c
            depth[n] = d + 1
            queue.append(n)
    if found is None:
        return None
    # Odrzuć niebezpieczny cel (gdy BFS zaczął od here i found jest targetem)
    if found in danger:
        t_found = danger[found]
        if t_found is not None and t_found <= depth.get(found, 0) + 2:
            return None
    step_cell = found
    while prev[step_cell] != here:
        step_cell = prev[step_cell]  # type: ignore[assignment]
    delta = step_cell - here
    action = {-w: Action.UP, w: Action.DOWN, -1: Action.LEFT, 1: Action.RIGHT}.get(delta)
    if action is None or action not in legal_actions(state, me, cfg):
        return None
    if timeline is not None:
        from bomberman.ai.danger import escape_path
        if escape_path(state, me, timeline, cfg, start=step_cell, start_t=1) is None:
            return None
    return action


@dataclass
class Decision:
    action: Action
    cell: tuple[int, int]
    wall_ms: float
    debug: dict[str, Any]


COMMIT_DIST = 0.16       # promień uznania środka komórki za osiągnięty
CENTER_TOL = 0.16        # maksymalne odchylenie od osi korytarza przed skrętem
STUCK_TIMEOUT = 0.20     # s braku ruchu wyzwalające przerwanie commitmentu i replan


class BotDriver:
    """Prowadzi jednego bota w silniku realtime z commitmentem do środka pola i centrowaniem przed skrętem."""

    def __init__(self, bot: Bot, pid: int, game: RtGame, seek_items: bool = True, sync: bool = False,
                 min_interval: float = 0.06) -> None:
        self.bot = bot
        self.pid = pid
        self.seek_items = seek_items
        self.sync = sync
        if hasattr(bot, "realtime"):
            bot.realtime = True  # type: ignore[attr-defined]
        # Ile pól planu ucieczki wykonać bez czekania na kolejną decyzję (bot może to zwiększyć)
        self.escape_steps: int = int(getattr(bot, "rt_escape_steps", 3))
        bot_name = getattr(bot, "name", "")
        if min_interval == 0.06 and bot_name == "montecarlo":
            self.min_interval = 0.12
        else:
            self.min_interval = min_interval
        self.future: Future | None = None
        self.target: tuple[float, float] | None = None
        self.waypoints: deque[tuple[float, float]] = deque()
        self.move_dir: tuple[int, int] | None = None
        self.last_launch = -1.0
        self.debug: dict[str, Any] = {}
        self.traces: list[dict[str, Any]] = []
        self.last_action = Action.STAY
        self._last_pos: tuple[float, float] | None = None
        self._stuck_time: float = 0.0
        self._commit_mode: str = ""
        self._plan_bomb_count: int = 0
        self._plan_had_moving: bool = False

    # --- decyzje ---

    def _cell_threatened(self, game: RtGame, cx: int, cy: int) -> bool:
        """True, gdy kratka jest w płomieniach lub w krzyżu rażenia tykającej bomby."""
        s = game.state
        w = s.width
        if not (0 <= cx < w and 0 <= cy < s.height):
            return True
        idx = cy * w + cx
        if idx in s.flames:
            return True
        for b in s.bombs:
            if b.flight is not None:
                continue
            bx, by = b.cell
            if bx == cx and abs(by - cy) <= b.radius:
                # prosty ray: ściana przerywa
                step = 1 if by < cy else -1
                blocked = False
                for y in range(by + step, cy + step, step):
                    if s.grid[y * w + bx] != EMPTY:
                        blocked = True
                        break
                if not blocked:
                    return True
            if by == cy and abs(bx - cx) <= b.radius:
                step = 1 if bx < cx else -1
                blocked = False
                for x in range(bx + step, cx + step, step):
                    if s.grid[cy * w + x] != EMPTY:
                        blocked = True
                        break
                if not blocked:
                    return True
        return False

    def _decide(self, state: GameState, items: list[RtItem], cell: tuple[int, int], cfg: Any) -> Decision:
        from bomberman.ai.telemetry import enrich_wall_ms
        t0 = time.perf_counter()
        c0 = time.process_time()
        action = self.bot.act(state, self.pid)
        mode = (self.bot.debug or {}).get("mode")
        # seek_item: NIGDY dla pure_ai (100% sieć — zbieranie power-upów uczy się z nagrody).
        # Dla baseline'ów: tylko przy STAY/wait/random.
        if (self.seek_items and items and action != Action.BOMB
                and mode not in ("escape", "survive", "attack", "kick", "pure_ai")
                and getattr(self.bot, "name", "") != "pure_ai"
                and (action == Action.STAY or mode in ("wait", "random", None))
                and state.players[self.pid].alive):
            alt = seek_item(state, self.pid, items, cfg)
            if alt is not None:
                action = alt
                self.bot.debug = {**(self.bot.debug or {}), "mode": "loot",
                                  "rationale": "zbieranie nagrody"}
        wall = (time.perf_counter() - t0) * 1000.0
        cpu = (time.process_time() - c0) * 1000.0
        enrich_wall_ms(self.bot, wall, cpu_ms=cpu)
        return Decision(action, cell, wall, dict(self.bot.debug or {}))

    def _launch(self, game: RtGame) -> None:
        state = discrete_state(game, me=self.pid)
        # Pure AI: dokładna obserwacja treningowa (parity z extract_observation)
        if getattr(self.bot, "name", "") == "pure_ai":
            try:
                if state.rt is None:
                    state.rt = {}
                if getattr(getattr(self.bot, "policy", None), "is_recurrent", False):
                    from bomberman.realtime.obs_rt import extract_observation_v2
                    state.rt["raw_obs_v2"] = extract_observation_v2(game, self.pid)
                else:
                    from bomberman.realtime.env_rt import extract_observation
                    state.rt["raw_obs"] = extract_observation(game, self.pid)
            except Exception:
                pass
        p = game.state.players[self.pid]
        items = list(game.state.items) if game.cfg.powerups else []
        args = (state, items, p.cell, game.game_cfg)
        self.last_launch = game.state.time
        self._plan_bomb_count = len(game.state.bombs)
        self._plan_had_moving = any(
            b.flight is not None or abs(b.vx) > 1e-6 or abs(b.vy) > 1e-6 for b in game.state.bombs
        )
        if self.sync:
            fut: Future = Future()
            fut.set_result(self._decide(*args))
            self.future = fut
        else:
            self.future = _POOL.submit(self._decide, *args)

    def _cell_walkable_rt(self, game: RtGame, p: Any, cx: int, cy: int) -> bool:
        s = game.state
        if not (0 <= cx < s.width and 0 <= cy < s.height):
            return False
        idx = cy * s.width + cx
        if s.grid[idx] != EMPTY:
            return False
        if idx in s.flames:
            return False
        b = game._bomb_in_cell(cx, cy)
        if b is not None and (cx, cy) != p.cell:
            if not (p.stats.can_kick and not b.moving and b.flight is None):
                return False
        return True

    def _set_route(self, game: RtGame, p: Any, cells: list[tuple[int, int]]) -> None:
        """Buduje kolejkę waypointów z centrowaniem przed skrętem prostopadłym."""
        self.waypoints.clear()
        if not cells:
            self.target = (float(p.cell[0]), float(p.cell[1]))
            self.move_dir = None
            return

        cur_cx, cur_cy = p.cell
        first_cx, first_cy = cells[0]
        dx, dy = first_cx - cur_cx, first_cy - cur_cy

        # Jeśli pierwszy krok wymaga skrętu, a gracz jest odchylony od osi korytarza
        # lub narożnik blokuje wejście, najpierw wycentruj do środka bieżącej komórki.
        if (dx != 0 or dy != 0) and abs(dx) + abs(dy) == 1:
            perp_err = abs(p.y - cur_cy) if dx != 0 else abs(p.x - cur_cx)
            d = (dx, dy)
            if perp_err > CENTER_TOL and (not game._can_advance(p, d) or perp_err > 0.22):
                self.waypoints.append((float(cur_cx), float(cur_cy)))

        for cx, cy in cells:
            wp = (float(cx), float(cy))
            if not self.waypoints or self.waypoints[-1] != wp:
                self.waypoints.append(wp)

        self._advance_waypoint(p)

    def _advance_waypoint(self, p: Any) -> None:
        if not self.waypoints:
            return
        nxt = self.waypoints.popleft()
        self.target = nxt
        ex, ey = nxt[0] - p.x, nxt[1] - p.y
        if abs(ex) >= abs(ey) and abs(ex) > 0.02:
            self.move_dir = (1 if ex > 0 else -1, 0)
        elif abs(ey) > 0.02:
            self.move_dir = (0, 1 if ey > 0 else -1)
        else:
            self.move_dir = None

    def _extract_plan_steps(self, game: RtGame, p: Any, start_cell: tuple[int, int],
                            plan: Any, max_steps: int = 3) -> list[tuple[int, int]]:
        if not isinstance(plan, list) or len(plan) < 2:
            return []
        pts: list[tuple[int, int]] = []
        for item in plan:
            if isinstance(item, (list, tuple)) and len(item) == 2:
                pts.append((int(item[0]), int(item[1])))
        if not pts:
            return []
        try:
            idx = pts.index(start_cell)
        except ValueError:
            return []
        steps: list[tuple[int, int]] = []
        prev = start_cell
        for nxt in pts[idx + 1:]:
            if nxt == prev:
                break
            if abs(nxt[0] - prev[0]) + abs(nxt[1] - prev[1]) != 1:
                break
            if not self._cell_walkable_rt(game, p, nxt[0], nxt[1]):
                break
            steps.append(nxt)
            prev = nxt
            if len(steps) >= max_steps:
                break
        return steps

    def _apply(self, game: RtGame, dec: Decision) -> None:
        compute = dict(dec.debug.get("compute") or {})
        if compute:
            self.traces.append(compute)

        p = game.state.players[self.pid]
        cur_cell = p.cell
        dec_cx, dec_cy = dec.cell
        manh = abs(cur_cell[0] - dec_cx) + abs(cur_cell[1] - dec_cy)

        # 1. Odrzucenie przestarzałej decyzji (stale async decision)
        if manh > 1:
            return

        mode = str(dec.debug.get("mode") or "")
        plan = dec.debug.get("plan")
        action = dec.action

        if manh == 1:
            # Gracz przesunął się o 1 pole w trakcie obliczeń w wątku
            if action == Action.BOMB:
                return
            plan_steps = self._extract_plan_steps(game, p, cur_cell, plan, max_steps=3)
            if plan_steps:
                self.debug = dec.debug
                self.last_action = action
                self._commit_mode = mode
                self._set_route(game, p, plan_steps)
                return
            if action in DIRECTIONS:
                d = DIRECTIONS[action]
                if (dec_cx + d[0], dec_cy + d[1]) == cur_cell:
                    # Właśnie weszliśmy na komórkę docelową tej decyzji — dokończ dojazd do jej środka
                    self.debug = dec.debug
                    self.last_action = action
                    self._commit_mode = mode
                    if self.target is None:
                        self.target = (float(cur_cell[0]), float(cur_cell[1]))
                    return
            # W przeciwnym razie decyzja dotyczyła skrętu z poprzedniej komórki — jest przestarzała
            return

        self.debug = dec.debug
        self.last_action = action
        self._commit_mode = mode

        # 2. Akcja BOMB (z natychmiastowym startem ucieczki według planu)
        if action == Action.BOMB:
            if cur_cell == (dec_cx, dec_cy):
                game.press(self.pid, "BOMB")
                self.last_launch = -1.0
                esc_steps = self._extract_plan_steps(game, p, cur_cell, plan, max_steps=self.escape_steps)
                if esc_steps:
                    self._commit_mode = "escape"
                    self._set_route(game, p, esc_steps)
                    return
            self.waypoints.clear()
            self.move_dir = None
            self.target = (float(cur_cell[0]), float(cur_cell[1]))
            return

        # 3. Ruch kierunkowy
        if action in DIRECTIONS:
            d = DIRECTIONS[action]
            dest = (cur_cell[0] + d[0], cur_cell[1] + d[1])
            if not self._cell_walkable_rt(game, p, dest[0], dest[1]):
                return

            # Histereza commitmentu: nie zawracaj o 180° w połowie ruchu — chyba że alarm / zagrożenie
            if (self.target is not None and self.move_dir is not None
                    and self._stuck_time < 0.12
                    and mode not in ("escape", "survive")):
                dist_cur = math.hypot(self.target[0] - p.x, self.target[1] - p.y)
                tcx, tcy = int(round(self.target[0])), int(round(self.target[1]))
                threat_ahead = self._cell_threatened(game, tcx, tcy) or self._cell_threatened(
                    game, dest[0], dest[1]
                )
                if (not threat_ahead
                        and dist_cur > COMMIT_DIST
                        and d == (-self.move_dir[0], -self.move_dir[1])
                        and self._cell_walkable_rt(game, p, tcx, tcy)):
                    return

            steps = self.escape_steps if mode in ("escape", "survive") else 3
            plan_steps = self._extract_plan_steps(game, p, cur_cell, plan, max_steps=steps)
            if not plan_steps or plan_steps[0] != dest:
                plan_steps = [dest]
            self._set_route(game, p, plan_steps)
            return

        # 4. Action.STAY
        if (self.target is not None and self._commit_mode in ("escape", "survive")
                and math.hypot(self.target[0] - p.x, self.target[1] - p.y) > COMMIT_DIST):
            return
        self.waypoints.clear()
        self.move_dir = None
        self.target = (float(cur_cell[0]), float(cur_cell[1]))

    # --- sterowanie ---

    def update(self, game: RtGame) -> None:
        p = game.state.players[self.pid]
        ctl = game.controls[self.pid]
        if not p.alive:
            ctl.clear()
            return

        # Detekcja zablokowania na ścianie / przeszkodzie
        if self.target is not None and math.hypot(self.target[0] - p.x, self.target[1] - p.y) > 0.10 and ctl.dirs:
            if self._last_pos is not None and math.hypot(p.x - self._last_pos[0], p.y - self._last_pos[1]) < 0.002:
                self._stuck_time += game.cfg.dt
            else:
                self._stuck_time = 0.0
        else:
            self._stuck_time = 0.0
        self._last_pos = (p.x, p.y)

        if self._stuck_time >= STUCK_TIMEOUT:
            self._stuck_time = 0.0
            self.waypoints.clear()
            self.target = (float(p.cell[0]), float(p.cell[1]))
            self.move_dir = None
            self.last_launch = -1.0

        # Rewalidacja zatwierdzonego planu ucieczki / drogi przy nowych zagrożeniach
        if self._commit_mode in ("escape", "survive") or self.waypoints:
            bombs_now = len(game.state.bombs)
            moving_now = any(
                b.flight is not None or abs(b.vx) > 1e-6 or abs(b.vy) > 1e-6 for b in game.state.bombs
            )
            next_threat = False
            if self.waypoints:
                nxt = self.waypoints[0]
                next_threat = self._cell_threatened(game, int(round(nxt[0])), int(round(nxt[1])))
            elif self.target is not None:
                next_threat = self._cell_threatened(
                    game, int(round(self.target[0])), int(round(self.target[1]))
                )
            if (
                bombs_now > self._plan_bomb_count
                or (moving_now and not self._plan_had_moving)
                or next_threat
            ):
                self.waypoints.clear()
                self.target = (float(p.cell[0]), float(p.cell[1]))
                self.move_dir = None
                self._commit_mode = ""
                self.last_launch = -1.0
                self._plan_bomb_count = bombs_now
                self._plan_had_moving = moving_now

        # Przejście do kolejnego waypointu po osiągnięciu bieżącego celu
        if self.target is not None:
            dist = math.hypot(self.target[0] - p.x, self.target[1] - p.y)
            if dist <= COMMIT_DIST and self.waypoints:
                nxt = self.waypoints[0]
                ncx, ncy = int(round(nxt[0])), int(round(nxt[1]))
                if self._cell_walkable_rt(game, p, ncx, ncy) and not self._cell_threatened(game, ncx, ncy):
                    self._advance_waypoint(p)
                else:
                    self.waypoints.clear()
                    self.last_launch = -1.0

        if self.future is not None and self.future.done():
            dec = self.future.result()
            self.future = None
            self._apply(game, dec)

        now = game.state.time
        if self.future is None and now - self.last_launch >= self.min_interval:
            dist_to_target = 0.0 if self.target is None else math.hypot(self.target[0] - p.x, self.target[1] - p.y)
            has_hazards = bool(game.state.bombs or game.state.flames)
            replan_radius = 0.26 if has_hazards else COMMIT_DIST
            near = (self.target is None or (dist_to_target <= replan_radius and not self.waypoints))
            timeout = (now - self.last_launch > (0.20 if has_hazards else 0.32))
            if near or timeout:
                self._launch(game)
                if self.sync and self.future is not None and self.future.done():
                    dec = self.future.result()
                    self.future = None
                    self._apply(game, dec)

        self._steer(p, ctl, game)
        self._check_throw(game, p)

    def _steer(self, p: Any, ctl: Any, game: RtGame) -> None:
        if self.target is None:
            ctl.dirs = []
            ctl.stop_at = None
            return
        tx, ty = self.target
        ex, ey = tx - p.x, ty - p.y
        dist = math.hypot(ex, ey)
        if dist <= 0.025:
            ctl.dirs = []
            ctl.stop_at = (tx, ty)
            return

        terr = game.terrain_at(p.x, p.y)
        is_ice = (terr.key == "i")
        brake_dist = (p.vx**2 + p.vy**2) / (2.0 * max(1.0, terr.brake)) if is_ice else 0.0

        # Na lodzie hamuj z wyprzedzeniem, chyba że kolejny waypoint prowadzi dalej w tym samym kierunku
        same_dir_next = False
        if self.waypoints and self.move_dir is not None:
            nx, ny = self.waypoints[0]
            if (nx - tx) * self.move_dir[0] + (ny - ty) * self.move_dir[1] > 0.5:
                same_dir_next = True

        if is_ice and not same_dir_next and dist <= max(0.12, min(0.35, brake_dist)):
            ctl.dirs = []
            ctl.stop_at = (tx, ty)
            return

        # Wyznacz pożądany kierunek kardynalny do celu
        d = self.move_dir
        if d is None or (ex * d[0] + ey * d[1] <= 0.01):
            if abs(ex) >= abs(ey) and abs(ex) > 0.025:
                d = (1 if ex > 0 else -1, 0)
            elif abs(ey) > 0.025:
                d = (0, 1 if ey > 0 else -1)
            else:
                d = None

        if d is None:
            ctl.dirs = []
            ctl.stop_at = (tx, ty)
            return

        # Ochrona przed wcześniejszym skrętem w ścianę:
        # jeśli ruch wzdłuż d jest zablokowany przez narożnik lub gracz jest wyraźnie poza osią korytarza,
        # najpierw centruj w osi prostopadłej zamiast pchać w ścianę.
        if d[0] != 0:
            lane_y = float(round(ty if abs(ty - p.y) <= 0.6 else p.y))
            perp_err = lane_y - p.y
            if abs(perp_err) > 0.04 and (not game._can_advance(p, d) or abs(perp_err) > 0.22):
                corr = (0, 1 if perp_err > 0 else -1)
                if game._can_advance(p, corr):
                    ctl.dirs = [corr]
                    ctl.stop_at = (p.x, lane_y)
                    return
        else:
            lane_x = float(round(tx if abs(tx - p.x) <= 0.6 else p.x))
            perp_err = lane_x - p.x
            if abs(perp_err) > 0.04 and (not game._can_advance(p, d) or abs(perp_err) > 0.22):
                corr = (1 if perp_err > 0 else -1, 0)
                if game._can_advance(p, corr):
                    ctl.dirs = [corr]
                    ctl.stop_at = (lane_x, p.y)
                    return

        # Nie pchaj ślepo w ścianę, jeśli ruch na wprost jest całkowicie zablokowany
        if not game._can_advance(p, d):
            ctl.dirs = []
            ctl.stop_at = (tx, ty)
            return

        # Ochrona przed wejściem na sąsiednie pole, na którym w tej chwili jeszcze płonie ogień
        if game.state.flames:
            w = game.state.width
            cur_cx, cur_cy = p.cell
            nxt_cx = int(p.x + d[0] * (game.half + 0.14) + 0.5)
            nxt_cy = int(p.y + d[1] * (game.half + 0.14) + 0.5)
            if (nxt_cx, nxt_cy) != (cur_cx, cur_cy) and (nxt_cy * w + nxt_cx) in game.state.flames:
                ctl.dirs = []
                ctl.stop_at = (float(cur_cx), float(cur_cy))
                return

        ctl.dirs = [d]
        ctl.stop_at = (tx, ty)

    def _check_throw(self, game: RtGame, p: Any) -> None:
        if not p.stats.can_throw or p.throw_cd > 0.0:
            return
        cx, cy = p.cell
        bomb = game._bomb_in_cell(cx, cy)
        if bomb is None or bomb.moving or bomb.flight is not None:
            return

        w, h = game.state.width, game.state.height
        dx, dy = p.face
        reach = game._throw_reach(p)
        if reach <= 0:
            return

        # Sprawdzenie bezpieczeństwa rzutu przy krawędzi planszy:
        # Pole docelowe rzutu musi mieścić się wewnątrz planszy (nie na ścianie obramowania)
        tx = cx + dx * reach
        ty = cy + dy * reach
        if not (1 <= tx < w - 1 and 1 <= ty < h - 1):
            return

        # Sprawdź, czy istnieje bezpieczne miejsce lądowania z dala od gracza
        target = game._find_landing(cx, cy, dx, dy, reach, bomb)
        if target is None or target == (cx, cy):
            return

        # 1. Ratunkowo: gdy gracz został zablokowany na polu z bombą
        mode = (self.debug or {}).get("mode")
        if mode in ("survive", "wait") or self.last_action == Action.STAY:
            game.press(self.pid, "THROW")
            return

        # 2. Ofensywnie: wróg lub skrzynie w kierunku patrzenia w zasięgu rzutu
        enemies = [e for e in game.state.players if e.id != self.pid and e.alive]
        target_cells = [(cx + dx * step, cy + dy * step) for step in range(1, reach + 2)]

        for tx, ty in target_cells:
            for e in enemies:
                if e.cell == (tx, ty):
                    game.press(self.pid, "THROW")
                    return

        boxes_in_line = sum(
            1 for tx, ty in target_cells
            if 0 <= tx < w and 0 <= ty < h and game.state.grid[ty * w + tx] == BOX
        )
        if boxes_in_line >= 1:
            game.press(self.pid, "THROW")
            return
