"""Przewidywanie zagrożeń.

`predict()` przewija kopię stanu o kilka ticków tą samą funkcją `step()`, której używa gra,
zakładając, że gracze stoją w miejscu i nie kładą nowych bomb ("pasywna przyszłość").
Reakcje łańcuchowe, ślizgające się bomby, odbicia i ruchome przeszkody trafiają więc
do predykcji bez dodatkowego kodu.

`escape_path()` to BFS po stanach (pole, tick) na tej osi czasu.
"""

from __future__ import annotations

import heapq
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, replace

from bomberman.config import GameConfig
from bomberman.engine import physics
from bomberman.engine.rules import bomb_at, obstacle_at, step
from bomberman.engine.state import BOX, DIR4, EMPTY, WALL, Action, Cell, GameState

def _stay_actions(sim: GameState) -> tuple[Action, ...]:
    return (Action.STAY,) * len(sim.players)


@dataclass(slots=True)
class TickInfo:
    grid: list[int]
    flames: set[Cell]
    occupied: set[Cell]                          # bomby i ruchome przeszkody na końcu ticku
    players: tuple[Cell, Cell]                   # pola graczy (-1, gdy gracz nie żyje)
    knocks: dict[Cell, tuple[int, int, float]]   # pole -> (dx, dy, J): odrzut w tym ticku


def _snapshot(sim: GameState, knocks: dict[Cell, tuple[int, int, float]],
              extra_flames: set[Cell] | None = None) -> TickInfo:
    w = sim.width
    occupied = {int(b.y + 0.5) * w + int(b.x + 0.5) for b in sim.bombs}
    for o in sim.obstacles:
        occupied.update(physics.obstacle_cells(o, w))
    players = tuple(
        sim.player_cell(i) if sim.players[i].alive else -1 for i in range(len(sim.players))
    )
    flames = set(sim.flames)
    if extra_flames:
        flames |= extra_flames
    return TickInfo(sim.grid[:], flames, occupied, players, knocks)


def _unshielded_cross(grid: list[int], w: int, x: int, y: int, radius: int) -> set[Cell]:
    """Krzyż ognia bez osłony ruchomych przeszkód (zatrzymują go tylko ściany i skrzynie)."""
    center = y * w + x
    cells = {center}
    for delta in (-w, w, -1, 1):
        c = center
        for _ in range(radius):
            c += delta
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
    w = sim.width
    lingering: list[tuple[int, set[Cell]]] = []
    for t in range(1, horizon + 1):
        if not sim.bombs and not sim.flames:
            break
        grid_before = sim.grid[:] if unshield else sim.grid
        events = step(sim, _stay_actions(sim), cfg, record=knockback or unshield)
        explosions = [e for e in events if e["type"] == "explosion"]
        knocks: dict[Cell, tuple[int, int, float]] = {}
        if knockback and explosions:
            blasts = [(e["x"], e["y"], e["radius"], [tuple(d) for d in e["open"]]) for e in explosions]
            for cell, dx, dy, impulse in physics.knock_targets(sim, cfg, blasts):
                if cell not in knocks or impulse > knocks[cell][2]:
                    knocks[cell] = (dx, dy, impulse)
        extra: set[Cell] = set()
        if unshield:
            for e in explosions:
                cross = _unshielded_cross(grid_before, w, e["x"], e["y"], e["radius"])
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
    fire: list[set[Cell]] = [set() for _ in timeline]
    taken: list[set[Cell]] = [set() for _ in timeline]
    for b in state.bombs:
        if b.vx or b.vy:
            continue
        cell = int(b.y + 0.5) * w + int(b.x + 0.5)
        for dx, dy in DIR4:
            d = reach.get(cell - dy * w - dx)
            if d is None or d >= b.timer or d >= horizon:
                continue
            front = cell + dy * w + dx
            if state.grid[front] != EMPTY or bomb_at(state, front) is not None:
                continue
            base = state.clone()
            for _ in range(d):
                step(base, _stay_actions(base), cfg, record=False)
            for absent in (False, True):
                sim = base.clone()
                target = next((x for x in sim.bombs if x.id == b.id), None)
                if target is None or target.vx or target.vy:
                    break
                t_cell = int(target.y + 0.5) * w + int(target.x + 0.5)
                t_front = t_cell + dy * w + dx
                if sim.grid[t_front] != EMPTY or bomb_at(sim, t_front) is not None:
                    break
                if absent:
                    sim.players[me].alive = False
                physics.kick(target, dx, dy, cfg)
                sub = predict(sim, horizon - d, cfg)
                for i in range(1, len(sub)):
                    fire[d + i] |= sub[i].flames
                    taken[d + i] |= sub[i].occupied
    if not any(fire) and not any(taken):
        return timeline
    return [replace(info, flames=info.flames | fire[t], occupied=info.occupied | taken[t])
            if fire[t] or taken[t] else info for t, info in enumerate(timeline)]


def opponent_reach(state: GameState, me: int, horizon: int,
                   start: Cell | None = None) -> dict[Cell, int]:
    """Najwcześniejszy tick, w którym przeciwnik może stanąć na danym polu.

    `start` pozwala liczyć zasięg na planszy hipotetycznej od wskazanego pola.
    Gdy `start` jest None, funkcja agreguje najkrótszy czas dojścia spośród wszystkich żywych wrogów.
    """
    w = state.width
    mine = state.player_cell(me)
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
            for n in (c - w, c + w, c - 1, c + 1):
                if n in s_dist or n == mine or state.grid[n] != EMPTY or bomb_at(state, n) is not None:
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
    mine = state.player_cell(me)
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
            for n in (c - w, c + w, c - 1, c + 1):
                if n in s_dist or n == mine or state.grid[n] != EMPTY or bomb_at(state, n) is not None:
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
    - `contested`: pole -> najwcześniejszy tick, w którym może tam stanąć przeciwnik. Takich pól
      ścieżka unika, bo jednoczesne wejście na to samo pole zatrzymuje obu graczy.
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

    first_goal = None
    if start_t >= last or start_t >= last_danger.get(src, 0):
        if collect is None or start_t >= last:
            if collect is not None:
                collect.add(src)
            if stats is not None:
                stats["nodes"] = 1
            return [src]
        collect.add(src)
        first_goal = (src, start_t)

    knock_cfg = cfg if cfg is not None and cfg.physics.knockback else None
    parent: dict[tuple[Cell, int], tuple[tuple[Cell, int], list[Cell]] | None] = {(src, start_t): None}
    queue = deque([(src, start_t)])
    deepest = (src, start_t)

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
        blocked_players = {cur.players[i] for i in range(len(cur.players))
                           if i != me and i < len(cur.players) and cur.players[i] >= 0}
        for n in (c - w, c + w, c - 1, c + 1, c):
            if n != c:
                if cur.grid[n] != EMPTY or n in cur.occupied or n in blocked_players:
                    continue
                if contested is not None and contested.get(n, last + 1) <= t + 1:
                    continue
            if n in fire:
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
        blocked_players = {cur.players[i] for i in range(len(cur.players))
                           if i != me and cur.players[i] >= 0}
        for n in (c - w, c + w, c - 1, c + 1, c):
            k = 1 if n == c else max(1, int(step_cost(n)))
            if n != c:
                if cur.grid[n] != EMPTY or n in cur.occupied or n in blocked_players:
                    continue
                if contested is not None and contested.get(n, last + 1) <= t + k:
                    continue
                if k > 1 and burning(c, t + 1, t + k - 1):
                    continue
            nt = min(last, t + k)
            if burning(n, t + k, t + k):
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
