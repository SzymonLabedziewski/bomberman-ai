"""Silnik czasu rzeczywistego: ruch ciągły, bomby, ogień, podłoża i nagrody.

`RtGame.step(dt)` przesuwa grę o stały krok (domyślnie 1/60 s). Cały stan jest deterministyczny:
te same wejścia i ten sam seed dają tę samą grę. Opis zasad: docs/zasady.md, rozdział 8.
"""

from __future__ import annotations

from collections import deque
import math
import random
from dataclasses import dataclass, field, replace
from typing import Any

from bomberman.engine.board import from_layout, new_game
from bomberman.engine.physics import time_to, travel
from bomberman.engine.state import BOX, EMPTY, WALL
from bomberman.realtime.config import RealtimeConfig, starting_bomb_radius
from bomberman.realtime.items import POWERUPS, roll_powerup
from bomberman.realtime.state import PlayerStats, RtBomb, RtItem, RtPlayer, RtState
from bomberman.realtime.terrain import INSTANT, Terrain, floor_from_rows, generate_floor, terrain_of

Dir = tuple[int, int]
Event = dict[str, Any]

DIRS: dict[str, Dir] = {"UP": (0, -1), "DOWN": (0, 1), "LEFT": (-1, 0), "RIGHT": (1, 0)}
DIR4 = ((0, -1), (0, 1), (-1, 0), (1, 0))
EPS = 1e-9
TIME_EPS = 1e-6        # tolerancja dryftu IEEE-754 dla odliczania fuse/flames/match_seconds
MIN_BOMB_SPEED = 0.3   # wolniejszą bombę uznajemy za zatrzymaną (pola/s)
MAX_SUBSTEP = 0.2      # największe przesunięcie ciała w jednym podkroku (pola)
PROBE = 0.04


@dataclass
class Control:
    """Wejście jednego gracza: trzymane kierunki (od najstarszego) i kolejki akcji z terminem ważności."""

    dirs: list[Dir] = field(default_factory=list)
    bombs: list[Any] = field(default_factory=list)
    throws: list[Any] = field(default_factory=list)
    stop_at: tuple[float, float] | None = None   # boty: nie przekraczaj tego punktu

    def clear(self) -> None:
        self.dirs = []
        self.bombs = []
        self.throws = []
        self.stop_at = None


def _approach(v: float, target: float, max_delta: float) -> float:
    if abs(target - v) <= max_delta:
        return target
    return v + math.copysign(max_delta, target - v)


def _step_velocity(v: float, target: float, accel: float, brake: float, skid_brake: float, dt: float) -> float:
    """Aktualizuje prędkość w jednej osi.

    Przy zwrocie przeciwnym do wektora prędkości (v * target < 0) stosuje aktywne wyhamowanie (skid_brake)
    do zera, a z pozostałej części kwantu czasu rozpoczyna przyspieszanie w nowym kierunku (accel).
    """
    if target == 0.0:
        return _approach(v, 0.0, brake * dt)
    if v * target < 0.0:
        skid_rate = skid_brake * dt
        if abs(v) <= skid_rate:
            rem_fraction = 1.0 - abs(v) / skid_rate if skid_rate > 0 else 0.0
            accel_rate = accel * dt * rem_fraction
            return _approach(0.0, target, accel_rate)
        return v - math.copysign(skid_rate, v)
    return _approach(v, target, accel * dt)


class RtGame:
    def __init__(self, cfg: RealtimeConfig, seed: int = 1, grid_rows: list[str] | None = None,
                 floor_rows: list[str] | None = None, n_players: int = 2) -> None:
        self.cfg = cfg
        eff_radius = starting_bomb_radius(cfg)
        g = replace(cfg.game, bomb_radius=eff_radius, physics=replace(
            cfg.game.physics, moving_obstacles=False, knockback=False, kick=False,
        ))
        self.game_cfg = g
        if grid_rows:
            base = from_layout(grid_rows, cfg=g, seed=seed, populate_boxes=True, n_players=n_players)
        else:
            base = new_game(g, seed, n_players=n_players)
        w, h = base.width, base.height
        if floor_rows:
            floor = floor_from_rows(floor_rows, w, h)
        else:
            floor = generate_floor("grass" if cfg.floor == "custom" else cfg.floor, w, h, seed, n_players=n_players)
        stats = PlayerStats(max_bombs=g.max_bombs, radius=eff_radius, speed=cfg.base_speed,
                            can_kick=g.physics.kick)
        faces = [(1, 0), (-1, 0), (-1, 0), (1, 0)]
        players = [RtPlayer(p.id, p.x, p.y, stats.copy(), alive=p.alive,
                            face=faces[p.id] if p.id < len(faces) else (1, 0)) for p in base.players]
        self.state = RtState(w, h, list(base.grid), floor, players)
        self.controls = [Control() for _ in players]
        self.rng = random.Random(seed * 7919 + 17)
        self.half = cfg.hitbox / 2.0
        self.events: list[Event] = []

    @property
    def done(self) -> bool:
        return self.state.done

    @property
    def winner(self) -> int | None:
        return self.state.winner

    # --- wejście ---

    def set_dirs(self, pid: int, dirs: list[Dir]) -> None:
        self.controls[pid].dirs = list(dirs)

    def press(self, pid: int, action: str, *, cell: tuple[int, int] | None = None,
              ttl: float | None = None) -> None:
        buf = self.cfg.request_buffer if ttl is None else max(0.0, float(ttl))
        until = self.state.time + buf
        entry: Any = until if cell is None else (until, cell)
        ctl = self.controls[pid]
        if action == "BOMB":
            ctl.bombs = (ctl.bombs + [entry])[-2:]
        elif action == "THROW":
            ctl.throws = (ctl.throws + [entry])[-2:]

    # --- pomocnicze ---

    def terrain_at(self, x: float, y: float) -> Terrain:
        s = self.state
        cx = min(max(int(x + 0.5), 0), s.width - 1)
        cy = min(max(int(y + 0.5), 0), s.height - 1)
        return terrain_of(s.floor[cy * s.width + cx])

    def _free_cell(self, cx: int, cy: int) -> bool:
        s = self.state
        return 0 <= cx < s.width and 0 <= cy < s.height and s.grid[cy * s.width + cx] == EMPTY

    def _overlaps(self, px: float, py: float, cx: int, cy: int) -> bool:
        reach = 0.5 + self.half - EPS
        return abs(px - cx) < reach and abs(py - cy) < reach

    def _bomb_in_cell(self, cx: int, cy: int, ignore: RtBomb | None = None) -> RtBomb | None:
        for b in self.state.bombs:
            if b is not ignore and b.flight is None and b.cell == (cx, cy):
                return b
        return None

    def _blocker(self, p: RtPlayer, cx: int, cy: int) -> tuple[str, RtBomb | None] | None:
        # Gracze celowo nie są blockerami: mogą współdzielić pole i poruszać się przez siebie.
        if not self._free_cell(cx, cy):
            return ("wall", None)
        for b in self.state.bombs:
            if b.flight is None and b.cell == (cx, cy) and p.id not in b.ghosts:
                return ("bomb", b)
        return None

    def _lead_block(self, p: RtPlayer, axis: int, sgn: int, px: float, py: float):
        """Najbliższa środkowi pasa przeszkoda na przedniej krawędzi hitboxu (symetryczna w obu kierunkach)."""
        h = self.half
        pos, q = (px, py) if axis == 0 else (py, px)
        li = math.floor(pos + sgn * h + 0.5 - sgn * EPS)
        j0 = math.floor(q - h + 0.5 + EPS)
        j1 = math.floor(q + h + 0.5 - EPS)
        if j0 == j1:
            cx, cy = (li, j0) if axis == 0 else (j0, li)
            blk = self._blocker(p, cx, cy)
            return (li, j0, blk) if blk is not None else None
        if j1 == j0 + 1:
            first, second = (j0, j1) if abs(j0 - q) <= abs(j1 - q) else (j1, j0)
            for j in (first, second):
                cx, cy = (li, j) if axis == 0 else (j, li)
                blk = self._blocker(p, cx, cy)
                if blk is not None:
                    return li, j, blk
            return None
        for j in sorted(range(j0, j1 + 1), key=lambda jj: (abs(jj - q), jj)):
            cx, cy = (li, j) if axis == 0 else (j, li)
            blk = self._blocker(p, cx, cy)
            if blk is not None:
                return li, j, blk
        return None

    def _lane_open(self, p: RtPlayer, axis: int, li: int, q: float) -> bool:
        """Czy da się wsunąć w korytarz: pole przed graczem w jego pasie (najbliższym środku) jest wolne."""
        lane = int(q + 0.5)
        off = q - lane
        if abs(off) < 1e-6 or abs(off) > self.cfg.corner_tol:
            return False
        cx, cy = (li, lane) if axis == 0 else (lane, li)
        return self._blocker(p, cx, cy) is None

    def _can_advance(self, p: RtPlayer, d: Dir) -> bool:
        axis = 0 if d[0] else 1
        sgn = d[0] + d[1]
        px, py = (p.x + sgn * PROBE, p.y) if axis == 0 else (p.x, p.y + sgn * PROBE)
        blk = self._lead_block(p, axis, sgn, px, py)
        if blk is None:
            return True
        li, _, (kind, bomb) = blk
        if kind == "bomb" and p.stats.can_kick and bomb is not None and not bomb.moving:
            return True
        return self._lane_open(p, axis, li, p.y if axis == 0 else p.x)

    # --- ruch gracza ---

    def _move_player(self, p: RtPlayer, ctl: Control, dt: float) -> None:
        terr = self.terrain_at(p.x, p.y)
        want: Dir | None = None
        for d in reversed(ctl.dirs):
            if self._can_advance(p, d):
                want = d
                break
        if want is None and ctl.dirs:
            want = ctl.dirs[-1]
        if ctl.dirs:
            p.face = ctl.dirs[-1]

        if want:
            front_terr = self.terrain_at(p.x + want[0] * self.half, p.y + want[1] * self.half)
            eff_speed_mult = min(terr.speed_mult, front_terr.speed_mult)
            eff_accel = min(terr.accel, front_terr.accel)
            eff_skid = min(terr.skid_brake, front_terr.skid_brake)
        else:
            eff_speed_mult = terr.speed_mult
            eff_accel = terr.accel
            eff_skid = terr.skid_brake

        speed = p.stats.speed * eff_speed_mult
        tvx = want[0] * speed if want else 0.0
        tvy = want[1] * speed if want else 0.0

        p.vx = _step_velocity(p.vx, tvx, eff_accel, terr.brake, eff_skid, dt)
        p.vy = _step_velocity(p.vy, tvy, eff_accel, terr.brake, eff_skid, dt)

        total_speed = math.hypot(p.vx, p.vy)
        if total_speed > speed and total_speed > 1e-6:
            scale = speed / total_speed
            p.vx *= scale
            p.vy *= scale

        if p.vx == 0.0 and p.vy == 0.0:
            return
        instant_stop = (terr.brake >= INSTANT)
        n = max(1, math.ceil(max(abs(p.vx), abs(p.vy)) * dt / MAX_SUBSTEP))
        sub = dt / n
        for _ in range(n):
            if p.vx:
                self._move_axis(p, 0, p.vx * sub, ctl, want, speed * sub, instant_stop=instant_stop)
            if p.vy:
                self._move_axis(p, 1, p.vy * sub, ctl, want, speed * sub, instant_stop=instant_stop)

    def _move_axis(self, p: RtPlayer, axis: int, delta: float, ctl: Control | None, want: Dir | None,
                   assist_amount: float, allow_assist: bool = True, instant_stop: bool = True) -> None:
        pos = p.x if axis == 0 else p.y
        new = pos + delta
        stopped = False
        if ctl is not None and ctl.stop_at is not None and instant_stop:
            tgt = ctl.stop_at[axis]
            if pos < tgt < new or new < tgt < pos:
                new, stopped = tgt, True
        sgn = 1 if delta > 0 else -1
        px, py = (new, p.y) if axis == 0 else (p.x, new)
        blk = self._lead_block(p, axis, sgn, px, py)
        if blk is None:
            if axis == 0:
                p.x = new
            else:
                p.y = new
            if stopped:
                if axis == 0:
                    p.vx = 0.0
                else:
                    p.vy = 0.0
            return
        li, _, (kind, bomb) = blk
        h = self.half
        clamp = li - 0.5 - h if sgn > 0 else li + 0.5 + h
        if (clamp - pos) * sgn < 0:
            clamp = pos
        if axis == 0:
            p.x, p.vx = clamp, 0.0
        else:
            p.y, p.vy = clamp, 0.0
        along = (sgn, 0) if axis == 0 else (0, sgn)
        if want != along:
            return
        q = p.y if axis == 0 else p.x
        if kind == "bomb" and bomb is not None and self._try_kick(p, bomb, along, q):
            return
        if allow_assist and self._lane_open(p, axis, li, q):
            lane = int(q + 0.5)
            off = q - lane
            # Tłum przeciwny pęd boczny odpychający gracza od wejścia w korytarz na lodzie
            if axis == 0 and p.vy * off > 0.0:
                p.vy = 0.0
            elif axis == 1 and p.vx * off > 0.0:
                p.vx = 0.0
            step = min(abs(off), assist_amount)
            self._move_axis(p, 1 - axis, -math.copysign(step, off), ctl, None, 0.0,
                            allow_assist=False, instant_stop=instant_stop)

    def _try_kick(self, p: RtPlayer, bomb: RtBomb, d: Dir, q: float) -> bool:
        if not p.stats.can_kick or bomb.moving or bomb.flight is not None:
            return False
        bperp = bomb.y if d[0] else bomb.x
        if abs(bperp - q) > self.cfg.corner_tol + 0.05:
            return False
        bx, by = bomb.cell
        if self._bomb_blocked((bx + d[0], by + d[1]), bomb) is not None:
            return False
        speed = self.cfg.kick_speed * self.terrain_at(bomb.x, bomb.y).kick_mult
        bomb.x, bomb.y = float(bx), float(by)
        bomb.vx, bomb.vy = d[0] * speed, d[1] * speed
        bomb.moved = True
        self.events.append({"type": "kick", "x": bx, "y": by, "player": p.id, "bomb": bomb.id})
        return True

    # --- akcje: bomba i rzut ---

    def _handle_requests(self, p: RtPlayer, ctl: Control) -> None:
        t = self.state.time
        cur_cell = p.cell

        def _prune(reqs: list[Any]) -> list[Any]:
            out: list[Any] = []
            for req in reqs:
                if isinstance(req, tuple):
                    u, req_cell = req
                    if u >= t - TIME_EPS and (req_cell is None or req_cell == cur_cell):
                        out.append(req)
                elif req >= t - TIME_EPS:
                    out.append(req)
            return out

        ctl.bombs = _prune(ctl.bombs)
        ctl.throws = _prune(ctl.throws)
        if ctl.bombs and self._place_bomb(p):
            ctl.bombs.pop(0)
        if ctl.throws and self._throw(p):
            ctl.throws.pop(0)

    def _place_bomb(self, p: RtPlayer) -> bool:
        cx, cy = p.cell
        s = self.state
        if p.bombs_used >= p.stats.max_bombs or not self._free_cell(cx, cy):
            return False
        if self._bomb_in_cell(cx, cy) is not None:
            return False
        b = RtBomb(s.next_bomb_id, p.id, float(cx), float(cy), self.cfg.fuse_seconds, p.stats.radius)
        b.ghosts = {q.id for q in s.players if q.alive and self._overlaps(q.x, q.y, cx, cy)}
        s.next_bomb_id += 1
        s.bombs.append(b)
        p.bombs_used += 1
        self.events.append({"type": "bomb", "x": cx, "y": cy, "player": p.id, "bomb": b.id})
        return True

    def _throw_reach(self, p: RtPlayer) -> int:
        if not p.stats.can_throw:
            return 0
        return self.cfg.throw_range_lv2 if int(p.stats.can_throw) >= 2 else self.cfg.throw_range

    def _find_landing(self, cx: int, cy: int, dx: int, dy: int, reach: int, ignore: RtBomb | None) -> tuple[int, int] | None:
        """Szuka punktu lądowania rzuconej bomby:
        Zaczyna od docelowej odległości `reach` (2 pola przy poziomie 1, 3 pola przy poziomie 2).
        W przypadku przeszkody na celu cofa się w stronę gracza (nie bliżej niż odległość 1).
        """
        for dist in range(reach, 0, -1):
            tx, ty = cx + dx * dist, cy + dy * dist
            if self._free_cell(tx, ty) and self._bomb_in_cell(tx, ty, ignore) is None:
                return tx, ty
        return None

    def _throw(self, p: RtPlayer) -> bool:
        if not p.stats.can_throw or p.throw_cd > 0.0:
            return False
        cx, cy = p.cell
        b = self._bomb_in_cell(cx, cy)
        if b is None or b.moving:
            return False
        dx, dy = p.face
        reach = self._throw_reach(p)
        if reach <= 0:
            return False
        target = self._find_landing(cx, cy, dx, dy, reach, b)
        if target is None:
            return False
        b.flight = (b.x, b.y, float(target[0]), float(target[1]), 0.0, self.cfg.throw_seconds)
        b.vx = b.vy = 0.0
        b.ghosts = set()
        b.moved = True
        p.throw_cd = self.cfg.throw_cooldown
        self.events.append({"type": "throw", "x": cx, "y": cy, "tx": target[0], "ty": target[1],
                            "player": p.id, "bomb": b.id, "level": int(p.stats.can_throw)})
        return True

    def _nearest_free_bomb_spot(self, ox: int, oy: int, ignore: RtBomb) -> tuple[int, int] | None:
        """Deterministyczny BFS szukający najbliższego wolnego pola bez bomby (dla awaryjnego lądowania)."""
        s = self.state
        sx = min(max(ox, 0), s.width - 1)
        sy = min(max(oy, 0), s.height - 1)
        visited = {(sx, sy)}
        queue = deque([(sx, sy)])
        while queue:
            x, y = queue.popleft()
            if self._free_cell(x, y) and self._bomb_in_cell(x, y, ignore) is None:
                return x, y
            for dx, dy in DIR4:
                nx, ny = x + dx, y + dy
                if 0 <= nx < s.width and 0 <= ny < s.height and (nx, ny) not in visited:
                    visited.add((nx, ny))
                    queue.append((nx, ny))
        return None

    def _land(self, b: RtBomb) -> None:
        assert b.flight is not None
        sx, sy, tx, ty, _, _ = b.flight
        txi, tyi = int(round(tx)), int(round(ty))
        spot: tuple[int, int] | None = (txi, tyi)
        if not self._free_cell(txi, tyi) or self._bomb_in_cell(txi, tyi, b) is not None:
            dx = int(math.copysign(1, tx - sx)) if tx != sx else 0
            dy = int(math.copysign(1, ty - sy)) if ty != sy else 0
            cx, cy = int(round(sx)), int(round(sy))
            reach = max(abs(txi - cx), abs(tyi - cy))
            spot = self._find_landing(cx, cy, dx, dy, reach, b)
            if spot is None and self._free_cell(cx, cy) and self._bomb_in_cell(cx, cy, b) is None:
                spot = (cx, cy)
            if spot is None:
                spot = self._nearest_free_bomb_spot(txi, tyi, b) or (cx, cy)
        b.x, b.y = float(spot[0]), float(spot[1])
        b.flight = None
        b.ghosts = {q.id for q in self.state.players if q.alive and self._overlaps(q.x, q.y, spot[0], spot[1])}
        self.events.append({"type": "land", "x": spot[0], "y": spot[1], "bomb": b.id})

    def _land_at_current(self, b: RtBomb) -> None:
        """Lądowanie bomby, której lont wygasł w powietrzu: na bieżącej pozycji lotu bez teleportacji."""
        assert b.flight is not None
        sx, sy, _, _, _, _ = b.flight
        cx, cy = int(b.x + 0.5), int(b.y + 0.5)
        if self._free_cell(cx, cy) and self._bomb_in_cell(cx, cy, b) is None:
            spot = (cx, cy)
        else:
            spot = self._nearest_free_bomb_spot(cx, cy, b) or (int(round(sx)), int(round(sy)))
        b.x, b.y = float(spot[0]), float(spot[1])
        b.flight = None
        b.ghosts = {q.id for q in self.state.players if q.alive and self._overlaps(q.x, q.y, spot[0], spot[1])}
        self.events.append({"type": "land", "x": spot[0], "y": spot[1], "bomb": b.id})

    # --- ruch bomb ---

    def _bomb_blocked(self, cell: tuple[int, int], b: RtBomb) -> str | None:
        # Żywi gracze nie blokują kopnięcia ani ślizgu bomby (spójność z physics.py i docs/zasady.md).
        cx, cy = cell
        if not self._free_cell(cx, cy):
            return "static"
        for o in self.state.bombs:
            if o is not b and o.flight is None and o.cell == cell:
                return "body"
        return None

    def _slide(self, b: RtBomb, dt: float) -> None:
        axis = 0 if b.vx else 1
        t_left = dt
        hits = 0
        while t_left > EPS and (b.vx or b.vy):
            v = b.vx if axis == 0 else b.vy
            s = 1 if v > 0 else -1
            speed = abs(v)
            pos = b.x if axis == 0 else b.y
            cx, cy = b.cell
            mu = self.cfg.bomb_friction * self.terrain_at(b.x, b.y).bomb_friction_mult
            dist, end = travel(speed, t_left, mu)
            k = int(pos + 0.5)
            kind: str | None = None
            while True:
                nxt = k + s
                kind = self._bomb_blocked((nxt, cy) if axis == 0 else (cx, nxt), b)
                if kind is not None or s * (k - pos) > dist + 1.0:
                    break
                k = nxt
            reach = s * (k - pos)
            if kind is None or dist <= max(0.0, reach) + EPS:
                pos += s * dist
                v_new = s * end
                if abs(v_new) < MIN_BOMB_SPEED:
                    v_new = 0.0
                if axis == 0:
                    b.x, b.vx, b.vy = pos, v_new, 0.0
                else:
                    b.y, b.vy, b.vx = pos, v_new, 0.0
                break
            if reach >= 0.0:
                pos = float(k)
            else:
                reach = 0.0
            tc = min(t_left, time_to(reach, speed, mu))
            at_contact = max(0.0, speed - mu * tc)
            e = self.cfg.bomb_restitution if kind == "static" else 0.0
            v_new = -s * e * at_contact
            if abs(v_new) < MIN_BOMB_SPEED:
                v_new = 0.0
            if axis == 0:
                b.x, b.vx, b.vy = pos, v_new, 0.0
            else:
                b.y, b.vy, b.vx = pos, v_new, 0.0
            self.events.append({"type": "collision", "x": round(b.x, 3), "y": round(b.y, 3),
                                "with": kind, "bomb": b.id})
            t_left = max(0.0, t_left - tc)
            hits += 1
            if v_new == 0.0 or hits >= 4:
                break
        if b.vx == 0.0 and b.vy == 0.0:
            b.x, b.y = float(int(b.x + 0.5)), float(int(b.y + 0.5))
        bx, by = b.cell
        b.ghosts |= {q.id for q in self.state.players if q.alive and self._overlaps(q.x, q.y, bx, by)}

    def _move_bombs(self, dt: float) -> None:
        bombs = self.state.bombs
        if len(bombs) > 1 and any(bombs[i].id > bombs[i + 1].id for i in range(len(bombs) - 1)):
            iter_bombs = sorted(bombs, key=lambda x: x.id)
        else:
            iter_bombs = bombs
        for b in iter_bombs:
            if b.flight is not None:
                sx, sy, tx, ty, t, dur = b.flight
                t += dt
                if t >= dur:
                    b.flight = (sx, sy, tx, ty, dur, dur)
                    self._land(b)
                else:
                    f = t / dur
                    b.flight = (sx, sy, tx, ty, t, dur)
                    b.x, b.y = sx + (tx - sx) * f, sy + (ty - sy) * f
            elif b.vx or b.vy:
                self._slide(b, dt)

    def _update_ghosts(self) -> None:
        players = self.state.players
        for b in self.state.bombs:
            if b.ghosts:
                b.ghosts = {pid for pid in b.ghosts
                            if players[pid].alive and self._overlaps(players[pid].x, players[pid].y, *b.cell)}

    # --- wybuchy ---

    def _explode_due(self) -> None:
        s = self.state
        w, h = s.width, s.height
        for b in s.bombs:
            if b.flight is not None and b.fuse <= TIME_EPS:
                self._land_at_current(b)
        due = [b for b in s.bombs
               if b.flight is None and (b.fuse <= TIME_EPS or b.cell[1] * w + b.cell[0] in s.flames)]
        if not due:
            return
        by_cell: dict[int, list[RtBomb]] = {}
        for b in s.bombs:
            if b.flight is None:
                by_cell.setdefault(b.cell[1] * w + b.cell[0], []).append(b)
        queue = list(due)
        exploded: set[int] = set()
        new_flames: set[int] = set()
        new_owners: dict[int, set[int]] = {}
        boxes: set[int] = set()
        while queue:
            b = queue.pop()
            if b.id in exploded:
                continue
            exploded.add(b.id)
            cx, cy = b.cell
            center = cy * w + cx
            new_flames.add(center)
            new_owners.setdefault(center, set()).add(b.owner)
            queue.extend(o for o in by_cell.get(center, ()) if o.id not in exploded)
            for dx, dy in DIR4:
                nx, ny = cx, cy
                for _ in range(b.radius):
                    nx += dx
                    ny += dy
                    if not (0 <= nx < w and 0 <= ny < h):
                        break
                    cell = ny * w + nx
                    v = s.grid[cell]
                    if v == WALL:
                        break
                    new_flames.add(cell)
                    new_owners.setdefault(cell, set()).add(b.owner)
                    if v == BOX:
                        boxes.add(cell)
                        break
                    hit = by_cell.get(cell)
                    if hit:
                        queue.extend(o for o in hit if o.id not in exploded)
                        break
            self.events.append({"type": "explosion", "x": cx, "y": cy, "player": b.owner, "bomb": b.id,
                                "radius": b.radius, "moved": b.moved})
        remaining = []
        for b in s.bombs:
            if b.id in exploded:
                owner = s.players[b.owner]
                owner.bombs_used = max(0, owner.bombs_used - 1)
            else:
                remaining.append(b)
        s.bombs = remaining
        for c in new_flames:
            s.flames[c] = self.cfg.flame_seconds
            s.flame_owners[c] = s.flame_owners.get(c, set()) | new_owners.get(c, set())
        for it in list(s.items):
            if it.spawn_step != s.steps and it.protect <= TIME_EPS and it.y * w + it.x in new_flames:
                s.items.remove(it)
                self.events.append({"type": "item_burn", "x": it.x, "y": it.y, "item": it.id, "kind": it.kind})
        for c in sorted(boxes):
            s.grid[c] = EMPTY
            x, y = c % w, c // w
            self.events.append({"type": "box", "x": x, "y": y, "owners": sorted(new_owners.get(c, set()))})
            kind = roll_powerup(self.rng, self.cfg)
            if kind is not None:
                # Ochrona dotyczy wyłącznie fali wybuchu z tego kroku (spawn_step); każda późniejsza eksplozja ją spali.
                item = RtItem(s.next_item_id, kind, x, y, protect=0.0, spawn_step=s.steps)
                s.next_item_id += 1
                s.items.append(item)
                self.events.append({"type": "item_spawn", "x": x, "y": y, "item": item.id, "kind": kind})

    def _check_deaths(self) -> None:
        s = self.state
        if not s.flames:
            return
        for p in s.players:
            if not p.alive:
                continue
            cx, cy = p.cell
            cell_idx = cy * s.width + cx
            if cell_idx in s.flames:
                p.alive = False
                p.vx = p.vy = 0.0
                owners = s.flame_owners.get(cell_idx, set())
                self.events.append({
                    "type": "death", "player": p.id, "x": cx, "y": cy,
                    "by_self": p.id in owners,
                    "by_enemy": any(o != p.id for o in owners),
                    "killers": sorted(owners),
                })

    def _pickups(self) -> None:
        s = self.state
        if not s.items:
            return
        # Rotacja kolejności: przy jednoczesnym wejściu na nagrodę gracz 0 nie ma stałego pierwszeństwa
        n_pl = len(s.players)
        for i in range(n_pl):
            p = s.players[(s.steps + i) % n_pl]
            if not p.alive:
                continue
            cx, cy = p.cell
            picked = [it for it in s.items if it.x == cx and it.y == cy]
            if not picked:
                continue
            for it in picked:
                effective = POWERUPS[it.kind].apply(p.stats, self.cfg)
                s.items.remove(it)
                self.events.append({"type": "pickup", "player": p.id, "kind": it.kind, "x": it.x,
                                    "y": it.y, "item": it.id, "effective": effective})
            if not s.items:
                break

    # --- krok ---

    def step(self, dt: float | None = None) -> list[Event]:
        """Jeden krok symulacji. Zwraca zdarzenia z tego kroku."""
        s = self.state
        dt = self.cfg.dt if dt is None else dt
        self.events = events = []
        if s.done:
            return events
        s.time += dt
        s.steps += 1
        if s.flames:
            for c in list(s.flames):
                left = s.flames[c] - dt
                if left <= TIME_EPS:
                    del s.flames[c]
                    s.flame_owners.pop(c, None)
                else:
                    s.flames[c] = left
        for it in s.items:
            if it.protect > 0.0:
                it.protect -= dt
        n_pl = len(s.players)
        order = [(s.steps + i) % n_pl for i in range(n_pl)]
        for idx in order:
            p = s.players[idx]
            if p.throw_cd > 0.0:
                p.throw_cd = max(0.0, p.throw_cd - dt)
            if p.alive:
                self._handle_requests(p, self.controls[p.id])
        for idx in order:
            p = s.players[idx]
            if p.alive:
                self._move_player(p, self.controls[p.id], dt)
        self._update_ghosts()
        if any(b.flight is not None or b.vx or b.vy for b in s.bombs):
            self._move_bombs(dt)
            self._update_ghosts()
        for b in s.bombs:
            b.fuse -= dt
        self._explode_due()
        self._check_deaths()
        self._pickups()
        alive = [p.id for p in s.players if p.alive]
        if len(alive) <= 1:
            s.done = True
            s.winner = alive[0] if alive else -1
        elif s.time >= self.cfg.match_seconds - TIME_EPS:
            s.done = True
            s.winner = -1
        return events
