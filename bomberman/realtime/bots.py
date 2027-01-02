"""Boty w czasie rzeczywistym: adapter silnika ciągłego do dyskretnych botów.

`discrete_state()` zamienia stan ciągły na `GameState` (pola = zaokrąglone pozycje, zapalniki
i ogień w tickach logicznych). `BotDriver` co chwilę prosi bota o akcję (w wątku, pętla 60 Hz
nigdy nie czeka) i zamienia ją na sterowanie: cel to środek sąsiedniego pola, ruch trwa
do jego osiągnięcia, a bomba jest kładziona na polu, dla którego bot ją wybrał.
`seek_item()` dodaje prostą logikę zbierania nagród, gdy bezpiecznie.
"""

from __future__ import annotations

import logging
import math
import threading
import time
from collections import deque
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

from bomberman.ai.base import Bot
from bomberman.ai.danger import danger_ticks, default_horizon, predict
from bomberman.engine.rules import bomb_at, legal_actions
from bomberman.engine.state import BOX, DIR4, DIRECTIONS, EMPTY, WALL, Action, Bomb, GameState, Player
from bomberman.realtime.engine import TIME_EPS, Control, RtGame
from bomberman.realtime.state import RtBomb, RtItem, RtPlayer, RtState
from bomberman.realtime.terrain import terrain_of

_LOG = logging.getLogger(__name__)
SEEK_DEPTH = 8


REACTION_MARGIN = 0.2   # s: opóźnienie decyzji plus czas wejścia na pole; ogień "trwa" o tyle dłużej


def _fuse_ticks(seconds: float, tick_s: float) -> int:
    """Zapalnik w tickach, zaokrąglony w dół: bot zakłada wybuch nie później niż w rzeczywistości."""
    return max(1, int(seconds / tick_s + 1e-9))


def _flame_ticks(seconds: float, tick_s: float) -> int:
    """Czas ognia w tickach, zaokrąglony w górę i powiększony o margines reakcji."""
    return max(1, math.ceil((seconds + REACTION_MARGIN) / tick_s - 1e-9))


def discrete_state(game: RtGame, me: int | None = None) -> GameState:
    """Dyskretna kopia stanu dla botów (patrz docs/zasady.md, rozdział 8.5).

    Most classic ↔ realtime:
    - Pozycje graczy są rzutowane na środki komórek bez kopiowania chwilowych prędkości
      (vx=vy=0 w GameState), dzięki czemu `legal_actions` nie blokuje planowania podczas
      poślizgu na lodzie; faktycznym wyhamowaniem i centrowaniem steruje `BotDriver`.
    - Zapalniki bomb i `custom_bomb_timer` odzwierciedlają fizyczny czas zapalnika gry
      (bez sztucznego zawyżania ani skracania podłożem; wpływ piasku/lodu wyraża koszt ruchu).
    """
    s = game.state
    cfg = game.cfg
    tick_s = cfg.tick_seconds
    w = s.width
    players = [
        Player(p.id, float(int(p.x + 0.5)), float(int(p.y + 0.5)), alive=p.alive, bombs_used=p.bombs_used,
               custom_max_bombs=p.stats.max_bombs, custom_bomb_timer=cfg.game.bomb_timer,
               custom_bomb_radius=p.stats.radius, can_kick=p.stats.can_kick, can_throw=p.stats.can_throw,
               kind=p.kind)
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

    # Fizyczny czas zapalnika nie zależy od podłoża; spowolnienie na piasku i poślizg na lodzie
    # są przekazywane przez `floor`, `speed_ratio` i `on_ice` do modelu ruchu (`rt_escape_path` / `step_cost`).

    bombs = []
    raw_bomb_fuses: dict[int, float] = {}
    flying_bombs: dict[int, float] = {}
    flying_bomb_ticks: dict[int, int] = {}
    for b in s.bombs:
        if b.flight is not None:
            # Lont tyka także w locie (RtGame.step), więc czasu lotu nie dodajemy do zapalnika
            x, y = b.flight[2], b.flight[3]
            vx = vy = 0.0
            fuse = _fuse_ticks(b.fuse, tick_s)
            eta_s = max(0.0, float(b.flight[5]) - float(b.flight[4]))
            if eta_s > TIME_EPS:
                flying_bombs[b.id] = eta_s
                flying_bomb_ticks[b.id] = max(1, math.ceil(eta_s / tick_s - 1e-9))
        else:
            x, y = b.x, b.y
            vx, vy = b.vx * tick_s, b.vy * tick_s
            fuse = _fuse_ticks(b.fuse, tick_s)
        raw_bomb_fuses[b.id] = float(b.fuse)
        bombs.append(Bomb(b.id, b.owner, x, y, fuse, b.radius, vx, vy, b.moved))
    flames = {c: _flame_ticks(t, tick_s) for c, t in s.flames.items()}
    flame_info: dict[int, int] = {}
    for c in flames:
        mask = 0
        for oid in s.flame_owners.get(c, ()):
            if 0 <= oid < 4:
                mask |= (1 << oid)
        flame_info[c] = mask
    floor_copy = list(s.floor) if s.floor else None
    items_copy = [it.copy() for it in s.items] if (cfg.powerups and s.items) else None
    # Zapalnik, jaki bot zobaczy w kolejnym snapshocie tuż po postawieniu bomby (fizyczny, bez skracania terenem)
    new_bomb_fuse = max(1, _fuse_ticks(cfg.fuse_seconds - cfg.dt, tick_s))

    # Jawne, publicznie widoczne metadane trybu Realtime (zero ukrytych nagród pod skrzyniami!)
    player_speeds = [float(p.stats.speed) for p in s.players]
    player_speed_ratios = [
        float(p.stats.speed) / max(1e-6, cfg.base_speed) for p in s.players
    ]
    player_faces = [tuple(p.face) for p in s.players]
    player_throw_levels = [int(p.stats.can_throw) for p in s.players]
    player_throw_cds = [float(p.throw_cd) for p in s.players]
    me_pos: tuple[float, float, float, float] | None = None
    if me is not None and 0 <= me < len(s.players) and s.players[me].alive:
        mp = s.players[me]
        me_pos = (float(mp.x), float(mp.y), float(mp.vx), float(mp.vy))

    rt_meta: dict[str, Any] = {
        "new_bomb_fuse": new_bomb_fuse,
        "new_bomb_fuse_s": float(max(0.0, cfg.fuse_seconds - cfg.dt)),
        "speed_ratio": speed_ratio,
        "on_ice": on_ice,
        "player_speeds": player_speeds,
        "player_speed_ratios": player_speed_ratios,
        "player_faces": player_faces,
        "player_throw_levels": player_throw_levels,
        "player_throw_cds": player_throw_cds,
        "me_pos": me_pos,
        "me_id": me,
        "raw_bomb_fuses": raw_bomb_fuses,
        "flying_bombs": flying_bombs,
        "flying_bomb_ticks": flying_bomb_ticks,
        "raw_flames": dict(s.flames),
        "tick_seconds": float(tick_s),
        "base_speed": float(cfg.base_speed),
        "fuse_seconds": float(cfg.fuse_seconds),
        "flame_seconds": float(cfg.flame_seconds),
        "kick_speed_rt": float(cfg.kick_speed),
        "bomb_friction_rt": float(cfg.bomb_friction),
        "bomb_restitution_rt": float(cfg.bomb_restitution),
        "throw_range": int(cfg.throw_range),
        "throw_range_lv2": int(cfg.throw_range_lv2),
        "powerups_enabled": bool(cfg.powerups),
        "powerup_kinds": tuple(cfg.powerup_kinds),
        "powerup_rate": float(cfg.powerup_rate),
        "max_bombs_cap": int(cfg.max_bombs_cap),
        "max_radius_cap": int(cfg.max_radius_cap),
        "max_speed": float(cfg.max_speed),
        "speed_step": float(cfg.speed_step),
        "throw_seconds": float(cfg.throw_seconds),
        "throw_cooldown": float(cfg.throw_cooldown),
        "box_density": float(cfg.game.box_density),
        "n_players": int(len(s.players)),
        "next_item_id": int(s.next_item_id),
        "player_kinds": [str(p.kind) for p in s.players],
        "match_seconds": float(cfg.match_seconds),
        "time_remaining_s": float(max(0.0, cfg.match_seconds - s.time)),
    }
    return GameState(w, s.height, list(s.grid), players, bombs, [], flames, flame_info,
                     tick=int((s.time + TIME_EPS) / tick_s), next_bomb_id=s.next_bomb_id, done=s.done, winner=s.winner,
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
        cx, cy = c % w, c // w
        h_grid = state.height
        for dx, dy in DIR4:
            nx, ny = cx + dx, cy + dy
            if not (0 <= nx < w and 0 <= ny < h_grid):
                continue
            n = ny * w + nx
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
    launch_gen: int = 0
    launch_bomb_sig: frozenset[tuple[int, tuple[int, int], bool, bool]] = frozenset()


COMMIT_DIST = 0.16       # promień uznania środka komórki za osiągnięty
CENTER_TOL = 0.16        # maksymalne odchylenie od osi korytarza przed skrętem
STUCK_TIMEOUT = 0.20     # s braku ruchu wyzwalające przerwanie commitmentu i replan
BOMB_COOLDOWN_S = 0.30   # s: minimalny odstęp między kolejnymi press("BOMB") (chroni przed podwójną bombą)


class BotDriver:
    """Prowadzi jednego bota w silniku realtime z commitmentem do środka pola i centrowaniem przed skrętem."""

    def __init__(self, bot: Bot, pid: int, game: RtGame, seek_items: bool = True, sync: bool = False,
                 min_interval: float = 0.06, executor: ThreadPoolExecutor | None = None) -> None:
        if getattr(bot, "name", "") == "pure_ai":
            raise ValueError("BotDriver nie obsługuje pure_ai; użyj RtPureAiDriver.")
        self.bot = bot
        self.pid = pid
        self.seek_items = seek_items
        self.sync = sync
        if hasattr(bot, "realtime"):
            bot.realtime = True  # type: ignore[attr-defined]
        # Ile pól planu ucieczki i podejścia wykonać bez czekania na kolejną decyzję
        self.escape_steps: int = int(getattr(bot, "rt_escape_steps", 3))
        self.approach_steps: int = int(getattr(bot, "rt_approach_steps", 3))
        bot_name = getattr(bot, "name", "")
        self.min_interval = min_interval
        self._executor: ThreadPoolExecutor | None = executor
        self._owns_executor: bool = False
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
        self._plan_bomb_ids: frozenset[int] = frozenset()
        self._plan_had_moving: bool = False
        self._plan_bomb_sig: frozenset[tuple[int, tuple[int, int], bool, bool]] = frozenset()
        self._plan_await_own_bomb: bool = False
        self._plan_await_cell: tuple[int, int] | None = None
        self._last_bomb_press_t: float = -10.0
        self._last_event_sig: tuple[Any, ...] | None = None
        self._launch_gen: int = 0
        self._bot_lock = threading.Lock()
        self._throw_future: Future | None = None
        self._throw_pending: tuple[int, tuple[int, int]] | None = None
        self._waiting_for_flame: bool = False

    def close(self, wait: bool = False) -> None:
        """Zamyka lokalną pulę wątków (jeśli należy do tego sterownika) i anuluje bieżące zadania."""
        if self.future is not None:
            self._launch_gen += 1
            self.future.cancel()
            self.future = None
        if self._throw_future is not None:
            self._throw_future.cancel()
            self._throw_future = None
            self._throw_pending = None
        if self._owns_executor and self._executor is not None:
            self._executor.shutdown(wait=wait, cancel_futures=True)
            self._executor = None
            self._owns_executor = False

    def __del__(self) -> None:
        try:
            self.close(wait=False)
        except Exception:
            pass

    # --- decyzje ---

    @staticmethod
    def _bomb_sig(game: RtGame) -> frozenset[tuple[int, tuple[int, int], bool, bool]]:
        return frozenset(
            (b.id, b.cell, abs(b.vx) > 1e-6 or abs(b.vy) > 1e-6, b.flight is not None)
            for b in game.state.bombs
        )

    def _local_bomb_sig(self, game: RtGame) -> frozenset[tuple[int, tuple[int, int], bool, bool]]:
        """Zlokalizowana sygnatura bomb istotnych dla gracza (w zasięgu `radius + 6`, w ruchu lub w locie)."""
        s = game.state
        cx, cy = s.players[self.pid].cell
        return frozenset(
            (b.id, b.cell, abs(b.vx) > 1e-6 or abs(b.vy) > 1e-6, b.flight is not None)
            for b in s.bombs
            if (
                b.flight is not None
                or abs(b.vx) > 1e-6
                or abs(b.vy) > 1e-6
                or abs(b.cell[0] - cx) + abs(b.cell[1] - cy) <= b.radius + 6
            )
        )

    def _event_sig(
        self,
        game: RtGame,
        bomb_sig: frozenset[tuple[int, tuple[int, int], bool, bool]] | None = None,
    ) -> tuple[Any, ...]:
        """Lekki skrót zdarzeniowy O(1) do sterowania event-driven w 60 FPS (tylko zmiany istotne lokalnie)."""
        s = game.state
        p = s.players[self.pid]
        w = s.width
        cx, cy = p.cell
        if bomb_sig is None:
            bomb_sig = self._local_bomb_sig(game)
        # Tylko płomienie w pobliżu gracza (odległe wybuchy nie zmieniają lokalnej trasy)
        flames_sig = (
            frozenset(c for c in s.flames if abs(c % w - cx) + abs(c // w - cy) <= 4)
            if s.flames
            else frozenset()
        )
        # Rywale w bezpośredniej strefie pojedynku (manh <= 3); dalsi nie przerywają spokojnego marszu po trasie
        close_enemies = tuple(
            (q.id, q.cell, q.stats.can_kick, int(q.stats.can_throw), q.stats.radius, q.stats.max_bombs)
            for q in s.players
            if q.id != self.pid and q.alive and abs(q.cell[0] - cx) + abs(q.cell[1] - cy) <= 3
        )
        items_sig = (
            tuple((it.x, it.y, it.kind) for it in s.items if abs(it.x - cx) + abs(it.y - cy) <= 5)
            if game.cfg.powerups and s.items
            else ()
        )
        return (bomb_sig, flames_sig, close_enemies, items_sig)

    @staticmethod
    def _predict_sliding_bomb_cell(game: RtGame, b: Any) -> tuple[int, int]:
        """Przewiduje kratkę, na której ślizgająca się bomba zatrzyma się lub wybuchnie (do czasu `b.fuse`)."""
        from bomberman.engine.physics import travel
        from bomberman.realtime.engine import MIN_BOMB_SPEED

        axis = 0 if abs(b.vx) >= abs(b.vy) else 1
        v = float(b.vx if axis == 0 else b.vy)
        if abs(v) < MIN_BOMB_SPEED:
            return b.cell
        pos = float(b.x if axis == 0 else b.y)
        fixed = int(round(b.y if axis == 0 else b.x))
        t_rem = max(0.0, float(b.fuse))
        dt_step = 0.05
        s = game.state
        w, h = s.width, s.height
        base_mu = float(game.cfg.bomb_friction)
        rest = float(game.cfg.bomb_restitution)
        steps = 0
        while t_rem > 1e-6 and abs(v) >= MIN_BOMB_SPEED and steps < 120:
            steps += 1
            dt = min(dt_step, t_rem)
            t_rem -= dt
            sgn = 1 if v > 0 else -1
            speed = abs(v)
            cur_x, cur_y = (pos, float(fixed)) if axis == 0 else (float(fixed), pos)
            mu = base_mu * game.terrain_at(cur_x, cur_y).bomb_friction_mult
            dist, end = travel(speed, dt, mu)
            k = int(pos + 0.5)
            hit_kind: str | None = None
            while True:
                nxt = k + sgn
                cell = (nxt, fixed) if axis == 0 else (fixed, nxt)
                if not (0 <= cell[0] < w and 0 <= cell[1] < h) or s.grid[cell[1] * w + cell[0]] != EMPTY:
                    hit_kind = "static"
                elif any(o is not b and o.flight is None and o.cell == cell for o in s.bombs):
                    hit_kind = "body"
                if hit_kind is not None or sgn * (k - pos) > dist + 1.0:
                    break
                k = nxt
            reach = sgn * (k - pos)
            if hit_kind is None or dist <= max(0.0, reach) + 1e-9:
                pos += sgn * dist
                v = sgn * end
            else:
                if reach >= 0.0:
                    pos = float(k)
                else:
                    reach = 0.0
                at_contact = math.sqrt(max(0.0, speed * speed - 2.0 * mu * reach))
                e = rest if hit_kind == "static" else 0.0
                v = -sgn * e * at_contact
            cx_now = int(pos + 0.5) if axis == 0 else fixed
            cy_now = fixed if axis == 0 else int(pos + 0.5)
            if 0 <= cx_now < w and 0 <= cy_now < h and (cy_now * w + cx_now) in s.flames:
                return cx_now, cy_now
        final_x = min(max(int(pos + 0.5) if axis == 0 else fixed, 0), w - 1)
        final_y = min(max(fixed if axis == 0 else int(pos + 0.5), 0), h - 1)
        return final_x, final_y

    def _cell_threat_fuse(self, game: RtGame, cx: int, cy: int) -> float | None:
        """Minimalny czas (w s) do ognia na kratce `(cx, cy)` z propagacją reakcji łańcuchowych; None jeśli bezpieczna."""
        s = game.state
        w = s.width
        if not (0 <= cx < w and 0 <= cy < s.height):
            return 0.0
        idx = cy * w + cx
        if idx in s.flames:
            return 0.0
        if not s.bombs:
            return None
        bombs = list(s.bombs)
        if not bombs:
            return None
        n_b = len(bombs)
        cells = []
        for b in bombs:
            if b.flight is not None:
                cells.append((int(round(b.flight[2])), int(round(b.flight[3]))))
            elif abs(b.vx) > 1e-6 or abs(b.vy) > 1e-6:
                cells.append(self._predict_sliding_bomb_cell(game, b))
            else:
                cells.append(b.cell)
        etas = [
            max(0.0, float(b.flight[5]) - float(b.flight[4])) if b.flight is not None else 0.0
            for b in bombs
        ]
        det = [float(b.fuse) for b in bombs]
        # Propagacja łańcuchów: bomba stojąca w płomieniu wybucha natychmiast; lecąca wybucha po lądowaniu w aktywnym ogniu
        for i in range(n_b):
            bx, by = cells[i]
            fl_rem = s.flames.get(by * w + bx)
            if fl_rem is not None:
                if etas[i] <= 1e-6:
                    det[i] = 0.0
                elif fl_rem > etas[i] - 1e-6:
                    det[i] = min(det[i], etas[i])

        h_grid = s.height
        box_clear: dict[int, float] = {}

        def _blocked_at(cell_i: int, t_exp: float) -> bool:
            v = s.grid[cell_i]
            if v == WALL:
                return True
            if v == BOX:
                clr = box_clear.get(cell_i)
                return clr is None or clr >= t_exp - 1e-6
            return False

        def _hits(i: int, tx: int, ty: int, t_exp: float) -> bool:
            bx, by = cells[i]
            rad = bombs[i].radius
            if bx == tx and abs(by - ty) <= rad:
                if by == ty:
                    return True
                st = 1 if by < ty else -1
                return not any(_blocked_at(y * w + bx, t_exp) for y in range(by + st, ty, st))
            if by == ty and abs(bx - tx) <= rad:
                st = 1 if bx < tx else -1
                return not any(_blocked_at(ty * w + x, t_exp) for x in range(bx + st, tx, st))
            return False

        def _record_boxes(i: int, t_exp: float) -> bool:
            bx, by = cells[i]
            rad = bombs[i].radius
            updated = False
            for dx, dy in DIR4:
                nx, ny = bx, by
                for _ in range(rad):
                    nx += dx
                    ny += dy
                    if not (0 <= nx < w and 0 <= ny < h_grid):
                        break
                    c_idx = ny * w + nx
                    v = s.grid[c_idx]
                    if v == WALL:
                        break
                    if v == BOX:
                        prev = box_clear.get(c_idx)
                        if prev is None or t_exp < prev - 1e-6:
                            box_clear[c_idx] = t_exp
                            updated = True
                        if prev is None or prev >= t_exp - 1e-6:
                            break
            return updated

        # Relaksacja reakcji łańcuchowych i niszczenia skrzyń w czasie ciągłym
        for _ in range(n_b + 1):
            changed = False
            for i in sorted(range(n_b), key=lambda k: det[k]):
                if _record_boxes(i, det[i]):
                    changed = True
                for j in range(n_b):
                    if i == j or det[i] >= det[j] - 1e-6:
                        continue
                    if etas[j] > 1e-6 and det[i] < etas[j] - 1e-6:
                        continue
                    if _hits(i, cells[j][0], cells[j][1], det[i]):
                        det[j] = det[i]
                        changed = True
            if not changed:
                break

        min_fuse: float | None = None
        for i in range(n_b):
            if _hits(i, cx, cy, det[i]):
                if min_fuse is None or det[i] < min_fuse:
                    min_fuse = det[i]
        return min_fuse

    def _waypoint_explodes_during_traversal(self, game: RtGame, p: Any, cx: int, cy: int) -> bool:
        """Czy kratka `(cx, cy)` wybuchnie w trakcie dojścia do niej i przejścia przez nią."""
        fuse = self._cell_threat_fuse(game, cx, cy)
        if fuse is None:
            return False
        if fuse <= 0.0:
            return True
        cur_terr = game.terrain_at(p.x, p.y)
        dst_terr = game.terrain_at(float(cx), float(cy))
        eff_speed = max(0.5, p.stats.speed * min(cur_terr.speed_mult, dst_terr.speed_mult))
        dist = math.hypot(cx - p.x, cy - p.y)
        on_ice = (cur_terr.key == "i" or dst_terr.key == "i")
        # Czas dojścia do środka kratki I jej opuszczenia (+0.50 pola) z marginesem na bezwładność
        exit_t = (dist + 0.50) / eff_speed + (0.14 if on_ice else 0.06)
        return fuse <= exit_t + 0.10

    def _cell_threatened(self, game: RtGame, cx: int, cy: int) -> bool:
        """True, gdy kratka jest w płomieniach lub w krzyżu rażenia tykającej bomby."""
        return self._cell_threat_fuse(game, cx, cy) is not None

    def _decide(
        self,
        state: GameState,
        items: list[RtItem],
        cell: tuple[int, int],
        cfg: Any,
        launch_gen: int = 0,
        launch_bomb_sig: frozenset[tuple[int, tuple[int, int], bool, bool]] = frozenset(),
    ) -> Decision:
        from bomberman.ai.telemetry import enrich_wall_ms
        with self._bot_lock:
            if not self.sync and launch_gen != self._launch_gen:
                return Decision(Action.STAY, cell, 0.0, {}, launch_gen, launch_bomb_sig)
            t0 = time.perf_counter()
            c0 = time.process_time()
            action = self.bot.act(state, self.pid)
            mode = (self.bot.debug or {}).get("mode")
            # seek_item: nigdy dla botów obsługujących nagrody samodzielnie (handles_items=True).
            if (self.seek_items and items and action != Action.BOMB
                    and mode not in ("escape", "survive", "attack", "kick")
                    and not getattr(self.bot, "handles_items", False)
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
            return Decision(action, cell, wall, dict(self.bot.debug or {}), launch_gen, launch_bomb_sig)

    def _launch(
        self,
        game: RtGame,
        launch_sig: frozenset[tuple[int, tuple[int, int], bool, bool]] | None = None,
        event_sig: tuple[Any, ...] | None = None,
    ) -> None:
        state = discrete_state(game, me=self.pid)
        p = game.state.players[self.pid]
        items = list(state.items) if (game.cfg.powerups and state.items) else []
        if launch_sig is None:
            launch_sig = self._local_bomb_sig(game)
        self._launch_gen += 1
        gen = self._launch_gen
        args = (state, items, p.cell, game.game_cfg, gen, launch_sig)
        self.last_launch = game.state.time
        self._plan_bomb_count = len(launch_sig)
        self._plan_bomb_ids = frozenset(item[0] for item in launch_sig)
        self._plan_had_moving = any(item[2] or item[3] for item in launch_sig)
        self._plan_bomb_sig = launch_sig
        self._last_event_sig = event_sig if event_sig is not None else self._event_sig(game, bomb_sig=launch_sig)
        if self.sync:
            fut: Future = Future()
            try:
                fut.set_result(self._decide(*args))
            except Exception as exc:
                fut.set_exception(exc)
            self.future = fut
        else:
            if self._executor is None:
                self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix=f"rt-bot-{self.pid}")
                self._owns_executor = True
            self.future = self._executor.submit(self._decide, *args)

    def _cell_walkable_rt(self, game: RtGame, p: Any, cx: int, cy: int) -> bool:
        # Inny żywy gracz nie zajmuje blokującego pola; blokują tylko teren i bomby.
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
        prev_commit_mode = self._commit_mode
        prev_target = self.target
        prev_move_dir = self.move_dir

        if manh == 1:
            # Gracz przesunął się o 1 pole w trakcie obliczeń w wątku
            if action == Action.BOMB:
                return
            steps_n = self.escape_steps if mode in ("escape", "survive") else self.approach_steps
            plan_steps = self._extract_plan_steps(game, p, cur_cell, plan, max_steps=steps_n)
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
                    # i odblokuj natychmiastowy replan (bez dodatkowego min_interval w sync=False)
                    self.debug = dec.debug
                    self.last_action = action
                    self._commit_mode = mode
                    if self.target is None:
                        self.target = (float(cur_cell[0]), float(cur_cell[1]))
                    if not self.waypoints:
                        self.last_launch = -1.0
                    return
            # W przeciwnym razie decyzja dotyczyła skrętu z poprzedniej komórki — jest przestarzała
            return

        # 2. Akcja BOMB (z natychmiastowym startem ucieczki według planu, walidacją sygnatury async i cooldownem)
        if action == Action.BOMB:
            now_t = game.state.time
            if not self.sync and dec.launch_bomb_sig != self._local_bomb_sig(game):
                # W trybie asynchronicznym (sync=False) w trakcie obliczeń zmienił się lokalny stan bomb
                return
            if (
                prev_commit_mode in ("escape", "survive")
                and prev_target is not None
                and math.hypot(prev_target[0] - p.x, prev_target[1] - p.y) > COMMIT_DIST
            ):
                # W trakcie zatwierdzonej ucieczki nie pozwalaj opóźnionej decyzji async postawić 2. bomby
                return
            if now_t - self._last_bomb_press_t < BOMB_COOLDOWN_S:
                return
            self.debug = dec.debug
            self.last_action = action
            self._commit_mode = mode
            if cur_cell == (dec_cx, dec_cy):
                game.press(self.pid, "BOMB", cell=cur_cell, ttl=game.cfg.dt)
                self._last_bomb_press_t = now_t
                esc_steps = self._extract_plan_steps(game, p, cur_cell, plan, max_steps=self.escape_steps)
                if esc_steps:
                    self._commit_mode = "escape"
                    # Uwaga: bomba zostanie postawiona na bieżącym kroku — pozwól pobrać
                    # jej świeżą sygnaturę dopiero po postawieniu, zamiast natychmiast kasować plan ucieczki.
                    local_sig = self._local_bomb_sig(game)
                    self._plan_bomb_sig = local_sig
                    self._plan_bomb_count = len(local_sig)
                    self._plan_bomb_ids = frozenset(item[0] for item in local_sig)
                    self._plan_await_own_bomb = True
                    self._plan_await_cell = cur_cell
                    self.last_launch = now_t
                    self._set_route(game, p, esc_steps)
                    return
            self.last_launch = -1.0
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

            # Histereza commitmentu: blokuj zawracanie 180° WYŁĄCZNIE w trakcie niezakończonego ruchu
            # do INNEJ komórki `(tcx, tcy) != cur_cell` i przy porównaniu z `prev_commit_mode`
            # (nigdy z nadpisanym `mode`, co wcześniej potrafiło zamrażać ucieczkę na zagrożonym polu!).
            if prev_target is not None and prev_move_dir is not None and self._stuck_time < 0.12:
                dist_cur = math.hypot(prev_target[0] - p.x, prev_target[1] - p.y)
                tcx, tcy = int(round(prev_target[0])), int(round(prev_target[1]))
                is_reverse = (d == (-prev_move_dir[0], -prev_move_dir[1]))
                if dist_cur > COMMIT_DIST and (tcx, tcy) != cur_cell and self._cell_walkable_rt(game, p, tcx, tcy):
                    if prev_commit_mode == "escape":
                        if is_reverse and not self._waypoint_explodes_during_traversal(game, p, tcx, tcy):
                            return
                        # Nie porzucaj już bezpiecznego celu ucieczki (skręt 90° w połowie drogi na piasku/lodzie!)
                        if d != prev_move_dir and not self._cell_threatened(game, tcx, tcy):
                            return
                    elif is_reverse and mode not in ("escape", "survive"):
                        target_threat = self._cell_threatened(game, tcx, tcy)
                        dest_threat = self._cell_threatened(game, dest[0], dest[1])
                        if not target_threat or dest_threat:
                            return

            self.debug = dec.debug
            self.last_action = action
            self._commit_mode = mode
            steps = self.escape_steps if mode in ("escape", "survive") else self.approach_steps
            plan_steps = self._extract_plan_steps(game, p, cur_cell, plan, max_steps=steps)
            if not plan_steps or plan_steps[0] != dest:
                plan_steps = [dest]
            self._set_route(game, p, plan_steps)
            return

        # 4. Action.STAY
        if (prev_target is not None and prev_commit_mode in ("escape", "survive", "kick")
                and math.hypot(prev_target[0] - p.x, prev_target[1] - p.y) > COMMIT_DIST):
            return
        self.debug = dec.debug
        self.last_action = action
        self._commit_mode = mode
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

        # Detekcja zablokowania na ścianie / przeszkodzie (nie wymaga ctl.dirs, bo _steer zeruje je przy ścianie)
        if (
            self.target is not None
            and math.hypot(self.target[0] - p.x, self.target[1] - p.y) > 0.10
            and not self._waiting_for_flame
        ):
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
            self._commit_mode = ""
            self.last_launch = -1.0
            if self.future is not None:
                self._launch_gen += 1
                self.future.cancel()
                self.future = None

        cached_bomb_sig: frozenset[tuple[int, tuple[int, int], bool, bool]] | None = None
        # Rewalidacja zatwierdzonego planu ucieczki / drogi przy nowych lokalnych zagrożeniach.
        # W trybie `escape`/`survive`/`kick` pośrednie pola drogi ZAWSZE leżą w krzyżu rażenia
        # bomby, od której uciekamy lub którą kopiemy — nie wolno wtedy kasować planu!
        if self._commit_mode in ("escape", "survive", "kick") or self.waypoints:
            sig_now = self._local_bomb_sig(game)
            cached_bomb_sig = sig_now
            cur_ids = frozenset(item[0] for item in sig_now)
            bombs_now = len(sig_now)
            moving_now = any(item[2] or item[3] for item in sig_now)
            # Po postawieniu własnej bomby wchłoń ją po zbiorze ID (odporne na jednoczesny wybuch starej
            # lub postawienie bomby przez innego gracza w tym samym kroku!).
            if self._plan_await_own_bomb:
                own_new_ids = frozenset(
                    b.id for b in game.state.bombs
                    if b.owner == self.pid and b.cell == self._plan_await_cell and b.id not in self._plan_bomb_ids
                )
                other_new_ids = (cur_ids - self._plan_bomb_ids) - own_new_ids
                if own_new_ids:
                    self._plan_await_own_bomb = False
                    self._plan_await_cell = None
                    if not other_new_ids and moving_now == self._plan_had_moving:
                        self._plan_bomb_sig = sig_now
                        self._plan_bomb_ids = cur_ids
                        self._plan_bomb_count = bombs_now
                        self._plan_had_moving = moving_now
                        self._last_event_sig = self._event_sig(game, bomb_sig=sig_now)
                else:
                    self._plan_await_own_bomb = False
                    self._plan_await_cell = None

            in_escape = self._commit_mode in ("escape", "survive", "kick")
            new_ids_appeared = bool(cur_ids - self._plan_bomb_ids)
            # Wygasanie starej bomby (zmniejszenie zbioru lokalnych bomb) nie jest nowym zagrożeniem!
            old_map = {item[0]: item[1:] for item in self._plan_bomb_sig}
            bomb_state_escalated = any(
                item[0] in old_map and item[1:] != old_map[item[0]] for item in sig_now
            )
            new_hazard = new_ids_appeared or (moving_now and not self._plan_had_moving) or (in_escape and bomb_state_escalated)

            next_invalid = False
            check_pt = self.target if self.target is not None else (self.waypoints[0] if self.waypoints else None)
            if check_pt is not None:
                ncx, ncy = int(round(check_pt[0])), int(round(check_pt[1]))
                if self._commit_mode == "kick":
                    next_invalid = not self._cell_walkable_rt(game, p, ncx, ncy)
                elif in_escape:
                    # W ucieczce przerywamy tylko gdy pole stało się fizycznie nieprzechodnie
                    # albo wybuchnie w trakcie naszego dojścia przez nie.
                    next_invalid = (
                        not self._cell_walkable_rt(game, p, ncx, ncy)
                        or self._waypoint_explodes_during_traversal(game, p, ncx, ncy)
                    )
                else:
                    next_invalid = self._cell_threatened(game, ncx, ncy)

            if new_hazard or next_invalid:
                cur_cx, cur_cy = p.cell
                self.waypoints.clear()
                # Nie cofaj celu na p.cell, jeśli bieżąca komórka sama jest zagrożona (pozwól natychmiast replanować)
                if self._cell_threatened(game, cur_cx, cur_cy):
                    self.target = None
                else:
                    self.target = (float(cur_cx), float(cur_cy))
                self.move_dir = None
                self._commit_mode = ""
                self.last_launch = -1.0
                self._plan_bomb_count = bombs_now
                self._plan_bomb_ids = cur_ids
                self._plan_had_moving = moving_now
                self._plan_bomb_sig = sig_now
                # Anuluj/odłącz stary wątek z nieaktualnego stanu, żeby pilny replan ruszył natychmiast
                if self.future is not None:
                    self._launch_gen += 1
                    self.future.cancel()
                    self.future = None

        # Przejście do kolejnego waypointu po osiągnięciu bieżącego celu (i zerowanie move_dir na końcu trasy)
        if self.target is not None:
            dist = math.hypot(self.target[0] - p.x, self.target[1] - p.y)
            if dist <= COMMIT_DIST:
                if self.waypoints:
                    nxt = self.waypoints[0]
                    ncx, ncy = int(round(nxt[0])), int(round(nxt[1]))
                    if self._commit_mode == "kick":
                        safe_to_step = True
                    elif self._commit_mode in ("escape", "survive"):
                        safe_to_step = not self._waypoint_explodes_during_traversal(game, p, ncx, ncy)
                    else:
                        safe_to_step = not self._cell_threatened(game, ncx, ncy)
                    if self._cell_walkable_rt(game, p, ncx, ncy) and safe_to_step:
                        self._advance_waypoint(p)
                    else:
                        self.waypoints.clear()
                        self.move_dir = None
                        if not self._cell_threatened(game, p.cell[0], p.cell[1]):
                            self._commit_mode = ""
                        self.last_launch = -1.0
                else:
                    self.move_dir = None
                    if self._commit_mode in ("escape", "survive") and not self._cell_threatened(game, p.cell[0], p.cell[1]):
                        self._commit_mode = ""

        if self.future is not None and self.future.done():
            fut = self.future
            self.future = None
            try:
                dec = fut.result()
            except Exception as exc:
                _LOG.exception("Błąd w wątku bota %s (pid=%d)", getattr(self.bot, "name", "?"), self.pid)
                self.waypoints.clear()
                self.move_dir = None
                self._commit_mode = ""
                self.target = (float(p.cell[0]), float(p.cell[1]))
                self.debug = {"mode": "wait", "rationale": f"błąd decyzji bota: {type(exc).__name__}"}
            else:
                if dec.launch_gen == self._launch_gen:
                    self._apply(game, dec)

        # Sterowanie zdarzeniowe (Event-Driven) w 60 FPS:
        # - pilne zdarzenia (nowa bomba, zablokowany waypoint, utknięcie) -> replan w 1 klatkę (bez min_interval)
        # - spokojny marsz po ważnych waypointach bez zmian w świecie -> brak zbędnego wywoływania act()
        now = game.state.time
        if self.future is None:
            bot_name = getattr(self.bot, "name", "")
            dist_to_target = 0.0 if self.target is None else math.hypot(self.target[0] - p.x, self.target[1] - p.y)
            has_hazards = bool(game.state.bombs or game.state.flames)
            replan_radius = 0.26 if has_hazards else COMMIT_DIST
            arrived = (self.target is None or (dist_to_target <= replan_radius and not self.waypoints))
            if cached_bomb_sig is None:
                cached_bomb_sig = self._local_bomb_sig(game)
            event_sig = self._event_sig(game, bomb_sig=cached_bomb_sig)
            event_changed = (event_sig != self._last_event_sig)
            urgent = (self.last_launch < 0.0) or (self.target is None)
            is_search = bot_name in ("planner", "montecarlo")
            calm_timeout = 0.60 if is_search else 0.50
            hazard_timeout = 0.40 if is_search else 0.30
            ev_cooldown = 0.18 if is_search else max(0.15, self.min_interval)
            timeout = (now - self.last_launch) >= (hazard_timeout if has_hazards else calm_timeout)
            should_launch = False
            if urgent:
                should_launch = True
            elif now - self.last_launch >= self.min_interval:
                in_valid_escape = (self._commit_mode in ("escape", "survive") and bool(self.waypoints))
                if arrived:
                    if self.last_action != Action.STAY or has_hazards or event_changed or timeout:
                        should_launch = True
                elif (event_changed and not in_valid_escape and (now - self.last_launch) >= ev_cooldown) or timeout:
                    should_launch = True
            if should_launch:
                self._launch(game, launch_sig=cached_bomb_sig, event_sig=event_sig)
                if self.sync and self.future is not None and self.future.done():
                    fut = self.future
                    self.future = None
                    try:
                        dec = fut.result()
                    except Exception as exc:
                        _LOG.exception("Błąd bota %s (pid=%d)", getattr(self.bot, "name", "?"), self.pid)
                        self.waypoints.clear()
                        self.move_dir = None
                        self._commit_mode = ""
                        self.target = (float(p.cell[0]), float(p.cell[1]))
                        self.debug = {"mode": "wait", "rationale": f"błąd decyzji bota: {type(exc).__name__}"}
                    else:
                        self._apply(game, dec)

        self._steer(p, ctl, game)
        self._check_throw(game, p)

    @staticmethod
    def _flame_in_direction(game: RtGame, p: Any, d: tuple[int, int], is_ice: bool, skid_dist: float) -> bool:
        """Sprawdza wszystkie kratki w kierunku `d` na odcinku hamowania (zatrzymuje się na ścianie/skrzyni)."""
        if not game.state.flames:
            return False
        w, h = game.state.width, game.state.height
        cur_cx, cur_cy = p.cell
        max_reach = game.half + ((skid_dist + 0.10) if is_ice else 0.14)
        probe = game.half + 0.10
        while True:
            dist_p = min(probe, max_reach)
            nxt_cx = int(p.x + d[0] * dist_p + 0.5)
            nxt_cy = int(p.y + d[1] * dist_p + 0.5)
            if not (0 <= nxt_cx < w and 0 <= nxt_cy < h):
                return False
            if (nxt_cx, nxt_cy) != (cur_cx, cur_cy):
                nxt_idx = nxt_cy * w + nxt_cx
                if game.state.grid[nxt_idx] != EMPTY:
                    return False
                if nxt_idx in game.state.flames:
                    return True
            if dist_p >= max_reach - 1e-6:
                return False
            probe += 0.5

    def _brake_before_flame(self, p: Any, ctl: Any, d: tuple[int, int], is_ice: bool) -> None:
        cur_cx, cur_cy = p.cell
        v_along = p.vx * d[0] + p.vy * d[1]
        self._waiting_for_flame = True
        if is_ice and v_along > 0.5:
            ctl.dirs = [(-d[0], -d[1])]
            ctl.stop_at = (float(cur_cx), float(cur_cy))
        else:
            ctl.dirs = []
            ctl.stop_at = (float(cur_cx), float(cur_cy))

    def _steer(self, p: Any, ctl: Any, game: RtGame) -> None:
        self._waiting_for_flame = False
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
        skid_dist = (p.vx**2 + p.vy**2) / (2.0 * max(1.0, terr.skid_brake)) if is_ice else 0.0

        # Na lodzie hamuj z wyprzedzeniem, chyba że kolejny waypoint prowadzi dalej w tym samym kierunku
        same_dir_next = False
        if self.waypoints and self.move_dir is not None:
            nx, ny = self.waypoints[0]
            if (nx - tx) * self.move_dir[0] + (ny - ty) * self.move_dir[1] > 0.5:
                same_dir_next = True

        if is_ice and not same_dir_next:
            dot_to_target = p.vx * ex + p.vy * ey
            speed = math.hypot(p.vx, p.vy)
            if dot_to_target > 0.0 and speed > 1.8 and dist <= max(0.10, skid_dist + 0.06):
                opp = (-1 if p.vx > 0 else 1, 0) if abs(p.vx) >= abs(p.vy) else (0, -1 if p.vy > 0 else 1)
                ctl.dirs = [opp]
                ctl.stop_at = (tx, ty)
                return
            if dist <= max(0.10, min(0.28, brake_dist)):
                if game.state.flames and speed > 0.5:
                    vel_dir = (1 if p.vx > 0 else -1, 0) if abs(p.vx) >= abs(p.vy) else (0, 1 if p.vy > 0 else -1)
                    if self._flame_in_direction(game, p, vel_dir, is_ice, skid_dist):
                        self._brake_before_flame(p, ctl, vel_dir, is_ice)
                        return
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

        # Ochrona przed wcześniejszym skrętem w ścianę i poślizgiem poza pas docelowy:
        # na lodzie uwzględnia pasywny wybieg (`brake`) po zmianie osi oraz aktywne hamowanie (`skid_brake`),
        # dzięki czemu skręt 90° odbywa się w jednym łuku bez oscylacji; każdy ruch korekcyjny sprawdza ogień.
        brake_a = max(1.0, terr.brake)
        skid_a = max(1.0, terr.skid_brake)

        def _perp_correction(q: float, vq: float, lane_q: float) -> tuple[bool, int]:
            perp_err = lane_q - q
            blocked = not game._can_advance(p, d)
            if not is_ice:
                if (abs(perp_err) > 0.04 and blocked) or abs(perp_err) > 0.18:
                    return True, (1 if perp_err > 0.0 else -1)
                return False, 0
            pred_coast = q + (vq * abs(vq)) / (2.0 * brake_a)
            pred_skid = q + (vq * abs(vq)) / (2.0 * skid_a)
            coast_err = lane_q - pred_coast
            skid_err = lane_q - pred_skid
            if not (blocked and abs(perp_err) > 0.04) and abs(coast_err) <= 0.22 and abs(perp_err) <= 0.22:
                return False, 0
            if abs(vq) > 0.3 and perp_err * vq > 0.0 and (skid_err * vq <= 0.0 or abs(skid_err) <= 0.06):
                return True, (-1 if vq > 0.0 else 1)
            ref = skid_err if abs(skid_err) > 0.02 else perp_err
            return True, (1 if ref > 0.0 else -1)

        if d[0] != 0:
            lane_y = float(ty)
            need_corr, sgn = _perp_correction(p.y, p.vy, lane_y)
            if need_corr:
                corr = (0, sgn)
                if game._can_advance(p, corr):
                    if self._flame_in_direction(game, p, corr, is_ice, skid_dist):
                        self._brake_before_flame(p, ctl, corr, is_ice)
                        return
                    ctl.dirs = [corr]
                    ctl.stop_at = (p.x, lane_y)
                    return
        else:
            lane_x = float(tx)
            need_corr, sgn = _perp_correction(p.x, p.vx, lane_x)
            if need_corr:
                corr = (sgn, 0)
                if game._can_advance(p, corr):
                    if self._flame_in_direction(game, p, corr, is_ice, skid_dist):
                        self._brake_before_flame(p, ctl, corr, is_ice)
                        return
                    ctl.dirs = [corr]
                    ctl.stop_at = (lane_x, p.y)
                    return

        # Nie pchaj ślepo w ścianę, jeśli ruch na wprost jest całkowicie zablokowany
        if not game._can_advance(p, d):
            ctl.dirs = []
            ctl.stop_at = (tx, ty)
            return

        # Ochrona przed wejściem na sąsiednie pole, na którym w tej chwili jeszcze płonie ogień.
        if self._flame_in_direction(game, p, d, is_ice, skid_dist):
            self._brake_before_flame(p, ctl, d, is_ice)
            return

        ctl.dirs = [d]
        ctl.stop_at = (tx, ty)

    @staticmethod
    def _snapshot_game_for_throw(game: RtGame) -> RtGame:
        """Lekka, izolowana kopia RtGame dla wątku roboczego `decide_throw` (bez data race na game.state)."""
        s = game.state
        snap = RtGame.__new__(RtGame)
        snap.cfg = game.cfg
        snap.game_cfg = game.game_cfg
        snap.half = game.half
        snap.controls = [Control() for _ in s.players]
        snap.events = []
        snap.state = RtState(
            s.width, s.height, list(s.grid), list(s.floor),
            [
                RtPlayer(q.id, q.x, q.y, q.stats.copy(), q.vx, q.vy, q.alive,
                         q.face, q.bombs_used, q.throw_cd, q.kind)
                for q in s.players
            ],
            [
                RtBomb(b.id, b.owner, b.x, b.y, b.fuse, b.radius, b.vx, b.vy,
                       set(b.ghosts), b.flight, b.moved)
                for b in s.bombs
            ],
            [it.copy() for it in s.items],
            dict(s.flames),
            s.time, s.steps, s.next_bomb_id, s.next_item_id, s.done, s.winner,
            {c: set(owners) for c, owners in s.flame_owners.items()},
        )
        return snap

    def _decide_throw_worker(self, snap_game: RtGame, decide_fn: Any) -> bool:
        with self._bot_lock:
            return bool(decide_fn(snap_game, self.pid))

    def _check_throw(self, game: RtGame, p: Any) -> None:
        if self._throw_future is not None and self._throw_future.done():
            fut = self._throw_future
            pending = self._throw_pending
            self._throw_future = None
            self._throw_pending = None
            try:
                do_throw = bool(fut.result())
            except Exception:
                _LOG.exception("Błąd decide_throw bota %s (pid=%d)", getattr(self.bot, "name", "?"), self.pid)
                do_throw = False
            if do_throw and pending is not None and p.stats.can_throw and p.throw_cd <= 0.0:
                want_bid, want_cell = pending
                if p.cell == want_cell:
                    b_now = game._bomb_in_cell(want_cell[0], want_cell[1])
                    if b_now is not None and b_now.id == want_bid and not b_now.moving and b_now.flight is None:
                        game.press(self.pid, "THROW", cell=want_cell, ttl=game.cfg.dt)
                        self.waypoints.clear()
                        self._commit_mode = ""
                        self.last_launch = -1.0
                        return

        if not p.stats.can_throw or p.throw_cd > 0.0:
            return
        cx, cy = p.cell
        bomb = game._bomb_in_cell(cx, cy)
        if bomb is None or bomb.moving or bomb.flight is not None:
            return

        # Deleguj decyzję o rzucie do bota, jeśli implementuje własną politykę rzutu
        decide_fn = getattr(self.bot, "decide_throw", None)
        if not callable(decide_fn):
            return
        if self.sync:
            with self._bot_lock:
                should_throw = bool(decide_fn(game, self.pid))
            if should_throw:
                game.press(self.pid, "THROW", cell=(cx, cy), ttl=game.cfg.dt)
                self.waypoints.clear()
                self._commit_mode = ""
                self.last_launch = -1.0
            return

        # Tryb async: nigdy nie uruchamiaj decide_throw równolegle z act() ani nie blokuj pętli 60 Hz
        if self.future is not None or self._throw_future is not None or self._bot_lock.locked():
            return
        if self._executor is None:
            self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix=f"rt-bot-{self.pid}")
            self._owns_executor = True
        self._throw_pending = (bomb.id, (cx, cy))
        self._throw_future = self._executor.submit(
            self._decide_throw_worker, self._snapshot_game_for_throw(game), decide_fn,
        )
