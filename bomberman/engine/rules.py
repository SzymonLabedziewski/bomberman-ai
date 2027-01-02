"""Zasady gry: legalne akcje i funkcja step(), czyli jeden tick symulacji (docs/zasady.md)."""

from __future__ import annotations

from collections import deque
from collections.abc import Sequence

from bomberman.config import GameConfig
from bomberman.engine import physics
from bomberman.engine.state import (
    BOX,
    DIR4,
    DIRECTIONS,
    EMPTY,
    MOVES,
    PHYSICS_BIT,
    WALL,
    Action,
    Bomb,
    Cell,
    Event,
    GameState,
)

# Śmierć liczy się jako "z udziałem fizyki", jeśli gracz dostał odrzut w ciągu tylu ostatnich ticków.
KNOCK_MEMORY = 6


def bomb_at(state: GameState, cell: Cell) -> Bomb | None:
    w = state.width
    for b in state.bombs:
        if int(b.y + 0.5) * w + int(b.x + 0.5) == cell:
            return b
    return None


def obstacle_at(state: GameState, cell: Cell) -> bool:
    w = state.width
    for o in state.obstacles:
        if cell in physics.obstacle_cells(o, w):
            return True
    return False


def legal_actions(state: GameState, pid: int, cfg: GameConfig) -> list[Action]:
    """Legalne akcje mechaniczne. Żywi przeciwnicy nie blokują pola ani ruchu."""
    p = state.players[pid]
    if not p.alive or p.vx or p.vy:
        return [Action.STAY]
    w, h = state.width, state.height
    grid = state.grid
    x, y = int(p.x + 0.5), int(p.y + 0.5)
    here = y * w + x
    kick = p.has_kick(cfg)
    max_bombs = p.effective_max_bombs(cfg)

    obs_cells: set[Cell] | None = None
    if state.obstacles:
        obs_cells = set()
        for o in state.obstacles:
            obs_cells.update(physics.obstacle_cells(o, w))

    flying_ticks = state.rt.get("flying_bomb_ticks") if state.rt else None
    bombs_by_cell: dict[Cell, Bomb] | None = None
    if state.bombs:
        bombs_by_cell = {
            int(b.y + 0.5) * w + int(b.x + 0.5): b
            for b in state.bombs
            if not (flying_ticks and flying_ticks.get(b.id, 0) > 0)
        }

    result = [Action.STAY]
    for a in MOVES:
        dx, dy = DIRECTIONS[a]
        tx, ty = x + dx, y + dy
        if not (0 <= tx < w and 0 <= ty < h):
            continue
        t = ty * w + tx
        if grid[t] != EMPTY:
            continue
        if obs_cells is not None and t in obs_cells:
            continue
        if bombs_by_cell is not None:
            b = bombs_by_cell.get(t)
            if b is not None and not (kick and not b.moving):
                continue
        result.append(a)
    if p.bombs_used < max_bombs and (bombs_by_cell is None or here not in bombs_by_cell):
        result.append(Action.BOMB)
    return result


def _tick_flames(state: GameState) -> None:
    flames = state.flames
    if not flames:
        return
    info = state.flame_info
    sources = state._flame_sources
    for cell in list(flames):
        left = flames[cell] - 1
        if left <= 0:
            del flames[cell]
            info.pop(cell, None)
            if sources is not None:
                sources.pop(cell, None)
        else:
            flames[cell] = left
            if sources is not None and cell in sources:
                kept = [(t - 1, bits) for t, bits in sources[cell] if t > 1]
                if kept:
                    sources[cell] = kept
                    mask = 0
                    for _, bits in kept:
                        mask |= bits
                    info[cell] = mask
                else:
                    del sources[cell]
                    info.pop(cell, None)


def _ignite_swept_bombs(state: GameState, prev_pos: dict[int, tuple[float, float]]) -> None:
    """Przechwytuje szybkie bomby, które przeleciały nad aktywnym ogniem w trakcie ticku fizyki."""
    flames = state.flames
    if not flames or not prev_pos:
        return
    w = state.width
    for b in state.bombs:
        start = prev_pos.get(b.id)
        if start is None:
            continue
        x0, y0 = start
        cx0, cy0 = int(x0 + 0.5), int(y0 + 0.5)
        cx1, cy1 = int(b.x + 0.5), int(b.y + 0.5)
        if cx0 == cx1 and cy0 == cy1:
            continue
        if cy0 == cy1:
            step_x = 1 if cx1 > cx0 else -1
            for cx in range(cx0, cx1 + step_x, step_x):
                if cy0 * w + cx in flames:
                    b.x, b.y = float(cx), float(cy0)
                    b.vx = b.vy = 0.0
                    b.timer = 0
                    break
        elif cx0 == cx1:
            step_y = 1 if cy1 > cy0 else -1
            for cy in range(cy0, cy1 + step_y, step_y):
                if cy * w + cx0 in flames:
                    b.x, b.y = float(cx0), float(cy)
                    b.vx = b.vy = 0.0
                    b.timer = 0
                    break


def step(
    state: GameState,
    actions: Sequence[Action],
    cfg: GameConfig,
    record: bool = True,
    *,
    blasts_out: list[tuple[int, int, int, list[tuple[int, int]]]] | None = None,
) -> list[Event]:
    """Przesuwa stan o jeden tick (modyfikuje `state`). Zwraca zdarzenia, gdy `record=True`."""
    events: list[Event] | None = [] if record else None
    w, h = state.width, state.height
    grid = state.grid
    players = state.players
    n_players = len(players)
    phys = cfg.physics

    _tick_flames(state)
    flames = state.flames

    intents = [Action.STAY] * n_players
    for p in players:
        if p.alive and not (p.vx or p.vy):
            intents[p.id] = actions[p.id] if p.id < len(actions) else Action.STAY

    turn_offset = state.tick % max(1, n_players)

    flying_ticks = state.rt.get("flying_bomb_ticks") if state.rt else None
    bombs_by_cell: dict[Cell, Bomb] = {}
    if state.bombs:
        for b in state.bombs:
            if not (flying_ticks and flying_ticks.get(b.id, 0) > 0):
                bombs_by_cell[int(b.y + 0.5) * w + int(b.x + 0.5)] = b

    placed: set[int] | None = None
    for i in range(n_players):
        p = players[(turn_offset + i) % n_players]
        if intents[p.id] != Action.BOMB:
            continue
        cx, cy = int(p.x + 0.5), int(p.y + 0.5)
        cell = cy * w + cx
        max_bombs = p.effective_max_bombs(cfg)
        if p.bombs_used < max_bombs and cell not in bombs_by_cell:
            b_timer = p.effective_bomb_timer(cfg)
            b_radius = p.effective_bomb_radius(cfg)
            b = Bomb(state.next_bomb_id, p.id, float(cx), float(cy), b_timer, b_radius)
            state.next_bomb_id += 1
            state.bombs.append(b)
            bombs_by_cell[cell] = b
            p.bombs_used += 1
            if placed is None:
                placed = {b.id}
            else:
                placed.add(b.id)
            if events is not None:
                events.append({"type": "bomb", "x": cx, "y": cy, "player": p.id, "bomb": b.id})

    obs_cells: set[Cell] | None = None
    if state.obstacles:
        obs_cells = set()
        for o in state.obstacles:
            obs_cells.update(physics.obstacle_cells(o, w))

    targets: list[tuple[int, int] | None] = [None] * n_players
    for i in range(n_players):
        p = players[(turn_offset + i) % n_players]
        a = intents[p.id]
        direction = DIRECTIONS.get(a)
        if direction is None:
            continue
        dx, dy = direction
        tx, ty = int(p.x + 0.5) + dx, int(p.y + 0.5) + dy
        if not (0 <= tx < w and 0 <= ty < h):
            continue
        t = ty * w + tx
        if grid[t] != EMPTY:
            continue
        if obs_cells is not None and t in obs_cells:
            continue
        b = bombs_by_cell.get(t)
        if b is not None:
            if p.has_kick(cfg) and not b.moving:
                physics.kick(b, dx, dy, cfg)
                if events is not None:
                    events.append({"type": "kick", "x": tx, "y": ty, "player": p.id, "bomb": b.id})
            continue
        targets[p.id] = (tx, ty)
    for p in players:
        t2 = targets[p.id]
        if t2 is not None:
            p.x, p.y = float(t2[0]), float(t2[1])

    has_moving_bombs = any(b.vx or b.vy for b in state.bombs)
    has_moving_players = any(p.alive and (p.vx or p.vy) for p in players)
    if (phys.moving_obstacles and state.obstacles) or has_moving_bombs or has_moving_players:
        prev_pos = {b.id: (b.x, b.y) for b in state.bombs if b.vx or b.vy} if (flames and has_moving_bombs) else None
        physics.update(state, cfg, events)
        if prev_pos:
            _ignite_swept_bombs(state, prev_pos)

    boxes: set[Cell] = set()
    blasts: list[tuple[int, int, int, list[tuple[int, int]]]] = []
    if state.bombs:
        if placed is None:
            for b in state.bombs:
                b.timer -= 1
        else:
            for b in state.bombs:
                if b.id not in placed:
                    b.timer -= 1
        boxes, blasts = _explode(state, cfg, events)
        if blasts_out is not None and blasts:
            blasts_out.extend(blasts)
    if flying_ticks:
        for bid in list(flying_ticks):
            left = flying_ticks[bid] - 1
            if left <= 0:
                del flying_ticks[bid]
            else:
                flying_ticks[bid] = left

    # Śmierć w ogniu PRZED odrzutem, aby ginący gracz nie dostawał fałszywego impulsu ani death["physics"]=True.
    if flames:
        for p in players:
            if not p.alive:
                continue
            c = state.player_cell(p.id)
            if c in flames:
                p.alive = False
                p.vx = 0.0
                p.vy = 0.0
                if events is not None:
                    bits = state.flame_info.get(c, 0)
                    owner_mask = sum(1 << q.id for q in players) & bits
                    events.append({
                        "type": "death", "player": p.id, "x": c % w, "y": c // w,
                        "by_self": bool(bits & (1 << p.id)),
                        "by_enemy": bool(owner_mask & ~(1 << p.id)),
                        "physics": bool(bits & PHYSICS_BIT) or state.tick - p.knocked_tick <= KNOCK_MEMORY,
                    })

    # Odrzut jeszcze przed usunięciem zniszczonych skrzyń (skrzynia trafiona w tym ticku nadal osłania przed falą).
    if blasts and (phys.knockback or any(p.alive and p.knockback_vulnerability for p in players)):
        physics.apply_knockback(state, cfg, blasts, events)

    if boxes:
        for c in sorted(boxes):
            grid[c] = EMPTY
            if events is not None:
                events.append({"type": "box", "x": c % w, "y": c // w})

    state.tick += 1
    if not state.done:
        alive = [p.id for p in players if p.alive]
        if len(alive) <= 1:
            state.done = True
            state.winner = alive[0] if alive else -1
        elif state.tick >= cfg.max_ticks:
            state.done = True
            state.winner = -1
    return events if events is not None else []


def _explode(
    state: GameState,
    cfg: GameConfig,
    events: list[Event] | None,
) -> tuple[set[Cell], list[tuple[int, int, int, list[tuple[int, int]]]]]:
    """Wybuchy bomb z zerowym zapalnikiem (lub stojących w ogniu) razem z reakcjami łańcuchowymi.

    Zwraca `(trafione_skrzynie, blasts)`; skrzynie znikają po sprawdzeniu śmierci i fali odrzutu.
    """
    w, h = state.width, state.height
    flames = state.flames
    flying_ticks = state.rt.get("flying_bomb_ticks") if state.rt else None
    due = [
        b for b in state.bombs
        if b.timer <= 0 or (
            flames
            and not (flying_ticks and flying_ticks.get(b.id, 0) > 0)
            and int(b.y + 0.5) * w + int(b.x + 0.5) in flames
        )
    ]
    if not due:
        return set(), []

    due.sort(key=lambda b: b.id)
    queue: deque[Bomb] = deque(due)
    grid = state.grid
    by_cell: dict[Cell, list[Bomb]] = {}
    for b in state.bombs:
        if flying_ticks and flying_ticks.get(b.id, 0) > 0:
            continue
        by_cell.setdefault(int(b.y + 0.5) * w + int(b.x + 0.5), []).append(b)
    for group in by_cell.values():
        if len(group) > 1:
            group.sort(key=lambda b: b.id)

    blocking: set[Cell] = set()
    for o in state.obstacles:
        blocking.update(physics.obstacle_cells(o, w))

    info = state.flame_info
    chain_physics: set[int] = {
        b.id for b in state.bombs
        if b.moved or (flames and (info.get(int(b.y + 0.5) * w + int(b.x + 0.5), 0) & PHYSICS_BIT))
    }

    exploded: set[int] = set()
    new_flames: dict[Cell, int] = {}
    boxes: set[Cell] = set()
    blasts: list[tuple[int, int, int, list[tuple[int, int]]]] = []
    while queue:
        b = queue.popleft()
        if b.id in exploded:
            continue
        exploded.add(b.id)
        cx, cy = int(b.x + 0.5), int(b.y + 0.5)
        center = cy * w + cx
        is_phys = b.moved or (b.id in chain_physics)
        bits = (1 << b.owner) | (PHYSICS_BIT if is_phys else 0)
        new_flames[center] = new_flames.get(center, 0) | bits
        for other in by_cell.get(center, ()):
            if other.id not in exploded:
                if is_phys:
                    chain_physics.add(other.id)
                queue.append(other)
        open_dirs: list[tuple[int, int]] = []
        for dx, dy in DIR4:
            delta = dy * w + dx
            nx, ny = cx, cy
            cell = center
            full = True
            for _ in range(b.radius):
                nx += dx
                ny += dy
                if not (0 <= nx < w and 0 <= ny < h):
                    full = False
                    break
                cell += delta
                v = grid[cell]
                if v == WALL or cell in blocking:
                    full = False
                    break
                new_flames[cell] = new_flames.get(cell, 0) | bits
                if v == BOX:
                    boxes.add(cell)
                    full = False
                    break
                hit = by_cell.get(cell)
                if hit:
                    unexploded = [other for other in hit if other.id not in exploded]
                    if unexploded:
                        for other in unexploded:
                            if is_phys:
                                chain_physics.add(other.id)
                            queue.append(other)
                        full = False
                        break
            if full:
                open_dirs.append((dx, dy))
        blasts.append((cx, cy, b.radius, open_dirs))
        if events is not None:
            events.append({"type": "explosion", "x": cx, "y": cy, "player": b.owner, "bomb": b.id,
                           "radius": b.radius, "open": [list(d) for d in open_dirs], "moved": is_phys})

    players = state.players
    remaining = []
    for b in state.bombs:
        if b.id in exploded:
            if 0 <= b.owner < len(players):
                players[b.owner].bombs_used = max(0, players[b.owner].bombs_used - 1)
        else:
            remaining.append(b)
    state.bombs = remaining

    duration = cfg.flame_duration
    track_sources = duration > 1 or state._flame_sources is not None
    if track_sources and state._flame_sources is None:
        state._flame_sources = {c: [(t, info.get(c, 0))] for c, t in flames.items()}
    sources = state._flame_sources
    for cell, bits in new_flames.items():
        if flames.get(cell, 0) < duration:
            flames[cell] = duration
        info[cell] = info.get(cell, 0) | bits
        if sources is not None:
            sources.setdefault(cell, []).append((duration, bits))

    return boxes, blasts
