"""Model fizyczny (docs/zasady.md, rozdział 6): kopanie, ślizg z tarciem, zderzenia, odrzut,
ruchome przeszkody.

Ciała poruszają się zawsze wzdłuż jednej osi. Pozycja i prędkość są ciągłe; ruch w ticku jest
liczony dokładnymi wzorami dla stałego opóźnienia, a zderzenia w dokładnym czasie kontaktu.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from bomberman.engine.state import EMPTY, Bomb, Player

if TYPE_CHECKING:
    from bomberman.ai.danger import TickInfo
    from bomberman.config import GameConfig
    from bomberman.engine.state import Cell, Event, GameState, Obstacle

EPS = 1e-9
MIN_SPEED = 1e-3      # wolniejsze ciało uznajemy za zatrzymane
MAX_HITS = 4          # najwięcej zderzeń jednego ciała w ticku
MAX_SLIDE_TICKS = 40  # bezpiecznik dla przewidywania ślizgu

Body = Bomb | Player


def obstacle_cells(o: Obstacle, width: int) -> tuple[int, ...]:
    """Pola zajmowane przez ruchomą przeszkodę (dwa, gdy stoi w położeniu połówkowym)."""
    if o.vx != 0.0:
        y = int(o.y + 0.5)
        fx = int(o.x + EPS)
        if o.x - fx > 1e-6:
            return (y * width + fx, y * width + fx + 1)
        return (y * width + fx,)
    x = int(o.x + 0.5)
    fy = int(o.y + EPS)
    if o.y - fy > 1e-6:
        return (fy * width + x, (fy + 1) * width + x)
    return (fy * width + x,)


def travel(speed: float, dt: float, mu: float) -> tuple[float, float]:
    """Droga i prędkość końcowa po czasie `dt` przy stałym opóźnieniu `mu` (wzory z rozdz. 6.3)."""
    if mu > 0.0 and speed <= mu * dt:
        return speed * speed / (2.0 * mu), 0.0
    return speed * dt - mu * dt * dt / 2.0, speed - mu * dt


def time_to(distance: float, speed: float, mu: float) -> float:
    """Czas przebycia drogi `distance` przy prędkości początkowej `speed` i opóźnieniu `mu`."""
    if distance <= 0.0:
        return 0.0
    if mu <= 0.0:
        return distance / speed
    disc = max(0.0, speed * speed - 2.0 * mu * distance)
    return (speed - math.sqrt(disc)) / mu


# --- prędkości i pomocnicze ---

def _set_velocity(body: Body | Obstacle, vx: float, vy: float) -> None:
    """Ustawia prędkość; przy dwóch składowych zostaje większa, a ciało staje na osi ruchu."""
    if abs(vx) < MIN_SPEED:
        vx = 0.0
    if abs(vy) < MIN_SPEED:
        vy = 0.0
    if vx and vy:
        if abs(vx) >= abs(vy):
            vy = 0.0
        else:
            vx = 0.0
    if vx:
        body.y = float(int(body.y + 0.5))
    elif vy:
        body.x = float(int(body.x + 0.5))
    else:
        body.x, body.y = float(int(body.x + 0.5)), float(int(body.y + 0.5))
    body.vx, body.vy = vx, vy


def _set_axis(body: Body, axis: int, v: float) -> None:
    if axis == 0:
        _set_velocity(body, v, body.vy)
    else:
        _set_velocity(body, body.vx, v)


def _along(body: Body | Obstacle, axis: int) -> float:
    return body.vx if axis == 0 else body.vy


def _mass(body: Body, cfg: GameConfig) -> float:
    return cfg.physics.mass_player if isinstance(body, Player) else cfg.physics.mass_bomb


def _wall_restitution(body: Body, cfg: GameConfig) -> float:
    return 0.0 if isinstance(body, Player) else cfg.physics.restitution_wall


def _mark(body: Body, state: GameState) -> None:
    if isinstance(body, Player):
        body.knocked_tick = state.tick
    else:
        body.moved = True


def _cell(body: Body | Obstacle, w: int) -> Cell:
    return int(body.y + 0.5) * w + int(body.x + 0.5)


def _grid_or_obstacle_blocker(state: GameState, cell: Cell) -> tuple[str, object] | None:
    """Statyczne przeszkody (ściany, skrzynie) i ruchome przeszkody na polu `cell`."""
    if state.grid[cell] != EMPTY:
        return ("static", None)
    if state.obstacles:
        w = state.width
        for o in state.obstacles:
            if cell in obstacle_cells(o, w):
                return ("obstacle", o)
    return None


def _blocker(state: GameState, cell: Cell, me: Body) -> tuple[str, object] | None:
    """Co stoi na polu `cell` z punktu widzenia ciała `me`."""
    hit = _grid_or_obstacle_blocker(state, cell)
    if hit is not None:
        return hit
    if isinstance(me, Bomb):
        w = state.width
        for b in state.bombs:
            if b is not me and _cell(b, w) == cell:
                return ("body", b)
    return None


def _scan(state: GameState, body: Body, axis: int, s: int, reach: float) -> tuple[float, tuple | None]:
    """Odległość do punktu kontaktu z pierwszą przeszkodą w kierunku ruchu (najdalej `reach`).

    Dla ścian, skrzyń i przeszkód używa kratek siatki (z kontrolą granic), a dla kolizji
    bomba–bomba ciągłej odległości 1D kwadratów jednostkowych.
    """
    w, h = state.width, state.height
    pos = body.x if axis == 0 else body.y
    perp = body.y if axis == 0 else body.x
    hx, hy = int(body.x + 0.5), int(body.y + 0.5)
    here = hx if axis == 0 else hy
    offset = s * (pos - here)
    dx = s if axis == 0 else 0
    dy = s if axis == 1 else 0

    best_contact = math.inf
    best_hit: tuple | None = None

    k = 1
    while True:
        contact = (k - 1) - offset
        if contact > reach + EPS:
            break
        nx, ny = hx + k * dx, hy + k * dy
        if not (0 <= nx < w and 0 <= ny < h):
            best_contact = contact
            best_hit = ("static", None)
            break
        hit = _grid_or_obstacle_blocker(state, ny * w + nx)
        if hit is not None:
            best_contact = contact
            best_hit = hit
            break
        k += 1

    if isinstance(body, Bomb) and len(state.bombs) > 1:
        for other in state.bombs:
            if other is body:
                continue
            other_perp = other.y if axis == 0 else other.x
            if abs(other_perp - perp) >= 1.0 - EPS:
                continue
            other_pos = other.x if axis == 0 else other.y
            delta = s * (other_pos - pos)
            if delta <= EPS:
                continue
            contact = delta - 1.0
            if contact <= reach + EPS and contact < best_contact - EPS:
                best_contact = contact
                best_hit = ("body", other)

    return best_contact, best_hit


# --- zderzenia ---

def _collide(state: GameState, body: Body, axis: int, v1: float, hit: tuple, cfg: GameConfig,
             events: list[Event] | None) -> bool:
    """Rozwiązuje zderzenie w punkcie kontaktu. Zwraca False, gdy ciała się nie zbliżają."""
    kind, other = hit
    s = 1.0 if v1 > 0 else -1.0
    ph = cfg.physics
    if kind == "static":
        _set_axis(body, axis, -_wall_restitution(body, cfg) * v1)
    elif kind == "obstacle":
        u = _along(other, axis)
        if (v1 - u) * s <= EPS:
            return False
        e = _wall_restitution(body, cfg)
        _set_axis(body, axis, (1.0 + e) * u - e * v1)
    else:
        if state.rt is not None:
            _set_axis(body, axis, 0.0)
        # Zderzenie prostopadłe (T-bone) z bombą w ruchu w drugiej osi: odbicie w osi ruchu
        # zachowuje ruch jednoosiowy `other` oraz energię kinetyczną przy `restitution_body == 1`.
        elif _along(other, 1 - axis) != 0.0:
            _set_axis(body, axis, -ph.restitution_body * v1)
        else:
            v2 = _along(other, axis)
            if (v1 - v2) * s <= EPS:
                return False
            m1, m2, e = _mass(body, cfg), _mass(other, cfg), ph.restitution_body
            p = m1 * v1 + m2 * v2
            _set_axis(body, axis, (p - m2 * e * (v1 - v2)) / (m1 + m2))
            _set_axis(other, axis, (p + m1 * e * (v1 - v2)) / (m1 + m2))
            _mark(other, state)
    if events is not None:
        events.append({"type": "collision", "x": round(body.x, 3), "y": round(body.y, 3), "with": kind,
                       **({"player": body.id} if isinstance(body, Player) else {"bomb": body.id})})
    return True


def _advance(state: GameState, body: Body, cfg: GameConfig, events: list[Event] | None) -> None:
    """Jeden tick ruchu ciała dynamicznego: tarcie, kontakty i zderzenia w dokładnym czasie."""
    mu = cfg.physics.friction
    t_left = 1.0
    hits = 0
    while t_left > EPS and (body.vx or body.vy):
        axis = 0 if body.vx else 1
        v = _along(body, axis)
        s = 1 if v > 0 else -1
        speed = abs(v)
        dist, end_speed = travel(speed, t_left, mu)
        contact, hit = _scan(state, body, axis, s, dist)
        if hit is None or contact > dist + EPS:
            _shift(body, axis, s * dist)
            _set_axis(body, axis, s * end_speed)
            return
        contact = max(0.0, min(contact, dist))
        tc = time_to(contact, speed, mu)
        _shift(body, axis, s * contact)
        speed_at = max(0.0, speed - mu * tc)
        t_left = max(0.0, t_left - tc)
        if speed_at < MIN_SPEED:
            _set_axis(body, axis, 0.0)
            return
        if not _collide(state, body, axis, s * speed_at, hit, cfg, events):
            _set_axis(body, axis, s * max(0.0, speed_at - mu * t_left))
            return
        hits += 1
        if hits >= MAX_HITS:
            if t_left > EPS and mu > 0.0 and (body.vx or body.vy):
                axis2 = 0 if body.vx else 1
                v2 = _along(body, axis2)
                s2 = 1 if v2 > 0 else -1
                _set_axis(body, axis2, s2 * max(0.0, abs(v2) - mu * t_left))
            return


def _shift(body: Body, axis: int, d: float) -> None:
    if axis == 0:
        body.x += d
    else:
        body.y += d


# --- ruchome przeszkody ---

def _move_obstacle(state: GameState, o: Obstacle, cfg: GameConfig, events: list[Event] | None) -> None:
    """Przeszkoda jedzie ze stałą prędkością; zawraca przed ścianą, skrzynią, graczem lub przeszkodą,
    a bombę popycha (`v' = (1 + e)·u − e·v`), o ile bomba ma wolne miejsce i zdąży opuścić tor przeszkody."""
    w, h = state.width, state.height
    axis = 0 if o.vx else 1
    u = _along(o, axis)
    if not u:
        return
    s = 1 if u > 0 else -1
    dx = s if axis == 0 else 0
    dy = s if axis == 1 else 0
    old = obstacle_cells(o, w)
    ox, oy = o.x, o.y
    _shift(o, axis, u)
    new_cells = obstacle_cells(o, w)
    o.x, o.y = ox, oy

    entered = [c for c in new_cells if c not in old]
    for cell in entered:
        cx, cy = cell % w, cell // w
        if not (0 <= cx < w and 0 <= cy < h) or state.grid[cell] != EMPTY or _occupied_by_player(state, cell) or _other_obstacle(state, o, cell):
            _reverse(o)
            return

    new_cells_set = set(new_cells)
    e = cfg.physics.restitution_wall
    mu = cfg.physics.friction
    wait_for_bomb = False

    for cell in new_cells:
        bomb = next((b for b in state.bombs if _cell(b, w) == cell), None)
        if bomb is None:
            continue
        vb = _along(bomb, axis)
        bx, by = cell % w + dx, cell // w + dy
        if not (0 <= bx < w and 0 <= by < h):
            _reverse(o)
            return
        beyond = by * w + bx
        if (state.grid[beyond] != EMPTY
                or _other_obstacle(state, o, beyond)
                or any(b is not bomb and _cell(b, w) == beyond for b in state.bombs)):
            _reverse(o)
            return

        if (u - vb) * s <= EPS:
            # Bomba jedzie szybciej w tym samym kierunku: sprawdź czy opuści tor, inaczej czekaj lub zawróć.
            dist_b, end_b = travel(abs(vb), 1.0, mu)
            b_pos = (bomb.x if axis == 0 else bomb.y) + s * dist_b
            b_end_c = (int(bomb.y + 0.5) * w + int(b_pos + 0.5)) if axis == 0 else (int(b_pos + 0.5) * w + int(bomb.x + 0.5))
            if b_end_c in new_cells_set and end_b < MIN_SPEED:
                _reverse(o)
                return
            return

        v_new = (1.0 + e) * u - e * vb
        if v_new * s < MIN_SPEED:
            _reverse(o)
            return
        dist_b, end_b = travel(abs(v_new), 1.0, mu)
        b_pos = (bomb.x if axis == 0 else bomb.y) + s * dist_b
        b_end_c = (int(bomb.y + 0.5) * w + int(b_pos + 0.5)) if axis == 0 else (int(b_pos + 0.5) * w + int(bomb.x + 0.5))
        if b_end_c in new_cells_set and end_b < MIN_SPEED:
            _reverse(o)
            return
        _set_axis(bomb, axis, v_new)
        bomb.moved = True
        if events is not None:
            events.append({"type": "push", "x": cell % w, "y": cell // w, "bomb": bomb.id, "obstacle": o.id})
        if b_end_c in new_cells_set:
            wait_for_bomb = True

    if not wait_for_bomb:
        _shift(o, axis, u)


def _occupied_by_player(state: GameState, cell: Cell) -> bool:
    return any(p.alive and _cell(p, state.width) == cell for p in state.players)


def _other_obstacle(state: GameState, me: Obstacle | None, cell: Cell) -> bool:
    return any(o is not me and cell in obstacle_cells(o, state.width) for o in state.obstacles)


def _reverse(o: Obstacle) -> None:
    o.vx, o.vy = -o.vx, -o.vy


# --- interfejs dla rules.step() ---

def kick(bomb: Bomb, dx: int, dy: int, cfg: GameConfig) -> None:
    """Kopnięcie: bomba dostaje prędkość `kick_speed` w kierunku ruchu gracza."""
    speed = cfg.physics.kick_speed
    _set_velocity(bomb, dx * speed, dy * speed)
    bomb.moved = True


def update(state: GameState, cfg: GameConfig, events: list[Event] | None) -> None:
    """Krok fizyki w ticku: przeszkody, bomby w ruchu (według id), ślizgający się gracze."""
    if cfg.physics.moving_obstacles and state.obstacles:
        for o in state.obstacles:
            _move_obstacle(state, o, cfg, events)
    bombs = state.bombs
    if len(bombs) > 1 and any(bombs[i].id > bombs[i + 1].id for i in range(len(bombs) - 1)):
        iter_bombs = sorted(bombs, key=lambda b: b.id)
    else:
        iter_bombs = bombs
    for b in iter_bombs:
        if b.vx or b.vy:
            _advance(state, b, cfg, events)
    for p in state.players:
        if p.alive and (p.vx or p.vy):
            _advance(state, p, cfg, events)


def knock_targets(state: GameState, cfg: GameConfig, blasts: list,
                  grid: list[int] | None = None) -> list[tuple[Cell, int, int, float]]:
    """Pola objęte falą uderzeniową: (pole, dx, dy, impuls J). `blasts` to (x, y, promień, otwarte kierunki)."""
    w, h = state.width, state.height
    g = state.grid if grid is None else grid
    rng = cfg.physics.knock_range
    j0 = cfg.physics.knock_impulse
    blocking: set[Cell] = set()
    for o in state.obstacles:
        blocking.update(obstacle_cells(o, w))
    out: list[tuple[Cell, int, int, float]] = []
    for cx, cy, radius, open_dirs in blasts:
        eff_rng = rng if radius < rng else radius + 2
        for dx, dy in open_dirs:
            for d in range(radius + 1, eff_rng + 1):
                x, y = cx + dx * d, cy + dy * d
                if not (0 <= x < w and 0 <= y < h):
                    break
                cell = y * w + x
                if g[cell] != EMPTY or cell in blocking:
                    break
                out.append((cell, dx, dy, j0 * (1.0 - d / (eff_rng + 1))))
    return out


def apply_knockback(state: GameState, cfg: GameConfig, blasts: list, events: list[Event] | None) -> None:
    """Odrzut: ciało w zasięgu fali dostaje sumę wektorową `Δv = J / m` ze wszystkich wybuchów ticku."""
    if not blasts:
        return
    w = state.width
    global_knock = cfg.physics.knockback
    accum: dict[tuple[str, int], list] = {}
    for cell, dx, dy, impulse in knock_targets(state, cfg, blasts):
        bodies: list[Body] = []
        if global_knock:
            bodies.extend(b for b in state.bombs if _cell(b, w) == cell)
        for p in state.players:
            if not p.alive or _cell(p, w) != cell:
                continue
            vulnerable = p.knockback_vulnerability if p.knockback_vulnerability is not None else global_knock
            if vulnerable:
                bodies.append(p)
        for body in bodies:
            kind = "player" if isinstance(body, Player) else "bomb"
            key = (kind, body.id)
            dv = impulse / _mass(body, cfg)
            entry = accum.get(key)
            if entry is None:
                accum[key] = [body, dx * dv, dy * dv, cell]
            else:
                entry[1] += dx * dv
                entry[2] += dy * dv
    for (kind, _bid), (body, dvx, dvy, cell) in sorted(accum.items()):
        _set_velocity(body, body.vx + dvx, body.vy + dvy)
        if body.vx or body.vy:
            _mark(body, state)
            if events is not None:
                events.append({"type": "knock", "x": cell % w, "y": cell // w, kind: body.id,
                               "vx": round(body.vx, 3), "vy": round(body.vy, 3)})


# --- przewidywanie dla botów ---

def slide_cells(start: Cell, knock: tuple[int, int, float], cfg: GameConfig, info: TickInfo,
                w: int) -> list[Cell]:
    """Pola, na których będzie gracz w kolejnych tickach po odrzucie z pola `start` (po jednym na tick).

    Przybliżenie silnika na nieruchomym otoczeniu z `info`: gracz zatrzymuje się na pierwszej
    przeszkodzie (ściana, skrzynia lub ruchoma przeszkoda; nie zderza się z bombami).
    """
    dx, dy, impulse = knock
    mu = cfg.physics.friction
    speed = impulse / cfg.physics.mass_player
    if speed < MIN_SPEED:
        return []
    h = len(info.grid) // w
    step = dy * w + dx
    sx, sy = start % w, start // w
    obs = getattr(info, "obstacles", info.occupied)

    def blocked(k: int) -> bool:
        nx, ny = sx + k * dx, sy + k * dy
        if not (0 <= nx < w and 0 <= ny < h):
            return True
        cell = start + k * step
        return info.grid[cell] != EMPTY or cell in obs

    limit = 1
    while not blocked(limit):
        limit += 1
    contact = float(limit - 1)
    pos = 0.0
    cells: list[Cell] = []
    for _ in range(MAX_SLIDE_TICKS):
        if speed < MIN_SPEED:
            break
        dist, speed = travel(speed, 1.0, mu)
        pos += dist
        if pos >= contact - EPS:
            pos, speed = contact, 0.0
        if speed < MIN_SPEED:
            speed = 0.0
        cells.append(int(sy + dy * pos + 0.5) * w + int(sx + dx * pos + 0.5))
    return cells
