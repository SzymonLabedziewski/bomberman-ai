"""Zapis stanu silnika realtime do JSON (docs/protokol.md, sekcja "Tryb czasu rzeczywistego").

`state_dict()` ma te same pola co wiadomość `state` silnika dyskretnego (gracze, bomby, ognie,
zdarzenia), więc odtwarzacz powtórek i rysowanie w Godocie mogą ich używać bez zmian. Wiadomość
`snapshot` nie niesie planszy (`grid`, `floor`): ta idzie raz w `map` i zmienia się przez `map_delta`.
"""

from __future__ import annotations

import math
from typing import Any

from bomberman.engine.state import BOX, EMPTY, WALL
from bomberman.realtime.engine import TIME_EPS, Event, RtGame
from bomberman.realtime.terrain import floor_rows

_CHARS = {EMPTY: ".", WALL: "#", BOX: "+"}


def _r(v: float) -> float:
    return round(v, 3)


def grid_rows(game: RtGame) -> list[str]:
    s = game.state
    w = s.width
    return ["".join(_CHARS[s.grid[y * w + x]] for x in range(w)) for y in range(s.height)]


def map_message(game: RtGame) -> dict[str, Any]:
    s = game.state
    return {"type": "map", "width": s.width, "height": s.height, "grid": grid_rows(game),
            "floor": floor_rows(s.floor, s.width)}


def logical_tick(game: RtGame) -> int:
    return int((game.state.time + TIME_EPS) / game.cfg.tick_seconds)


def snapshot(game: RtGame, events: list[Event], names: list[str] | None = None,
             debug: dict[str, Any] | None = None) -> dict[str, Any]:
    s = game.state
    w = s.width
    tick_s = game.cfg.tick_seconds
    out: dict[str, Any] = {
        "type": "snapshot",
        "t": _r(s.time),
        "tick": logical_tick(game),
        "players": [
            {"id": p.id, "x": _r(p.x), "y": _r(p.y), "vx": _r(p.vx), "vy": _r(p.vy), "alive": p.alive,
             "stunned": False, "face": list(p.face), "stats": p.stats.to_dict(),
             "name": names[p.id] if names else f"Gracz {p.id + 1}"}
            for p in s.players
        ],
        "bombs": [
            {"id": b.id, "x": _r(b.x), "y": _r(b.y), "vx": _r(b.vx), "vy": _r(b.vy),
             "timer": max(1, math.ceil(b.fuse / tick_s - 1e-9)), "fuse": _r(max(0.0, b.fuse)),
             "owner": b.owner, "radius": b.radius,
             "fly": _r(b.flight[4] / b.flight[5]) if b.flight else 0.0}
            for b in s.bombs
        ],
        "obstacles": [],
        "flames": [[c % w, c // w] for c in sorted(s.flames)],
        "items": [{"id": it.id, "kind": it.kind, "x": it.x, "y": it.y} for it in s.items],
        "events": events,
        "done": s.done,
        "winner": s.winner,
        "time_left": _r(max(0.0, game.cfg.match_seconds - s.time)),
    }
    if debug is not None:
        out["debug"] = debug
    return out


def state_dict(game: RtGame, events: list[Event], names: list[str] | None = None,
               debug: dict[str, Any] | None = None, *, grid: list[str] | None = None,
               floor: list[str] | None = None) -> dict[str, Any]:
    """Pełny stan (z planszą i podłożem), np. do powtórek."""
    out = snapshot(game, events, names, debug)
    out["type"] = "state"
    s = game.state
    out.update({"width": s.width, "height": s.height,
                "grid": grid if grid is not None else grid_rows(game),
                "floor": floor if floor is not None else floor_rows(s.floor, s.width),
                "debug": debug or {}})
    return out


def update_replay_grid(game: RtGame, events: list[Event], grid: list[str]) -> list[str]:
    """Rebuild the replay grid only when a box was destroyed."""
    if any(event["type"] == "box" for event in events):
        return grid_rows(game)
    return grid
