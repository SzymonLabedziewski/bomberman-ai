"""Zapis stanu do JSON: wiadomości dla Godota i powtórki (docs/protokol.md)."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

from bomberman.engine import physics
from bomberman.engine.state import BOX, EMPTY, WALL, Bomb, Event, GameState, Obstacle, Player

_CHARS = {EMPTY: ".", WALL: "#", BOX: "+"}
_CODES = {v: k for k, v in _CHARS.items()}


def live_replay_path(directory: str | Path, tag: str, suffix: str = "") -> Path:
    stamp = time.strftime("%Y%m%d_%H%M%S")
    return Path(directory) / f"live_{stamp}_{tag}{suffix}_{uuid4().hex}.json"


def _r(v: float) -> float:
    return round(v, 3)


_PLAYER_OPT_FIELDS = (
    "custom_max_bombs",
    "custom_bomb_timer",
    "custom_bomb_radius",
    "can_kick",
    "knockback_vulnerability",
    "can_throw",
)


def _player_to_dict(p: Player, names: list[str] | None) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": p.id, "x": _r(p.x), "y": _r(p.y), "vx": _r(p.vx), "vy": _r(p.vy),
        "alive": p.alive, "stunned": p.stunned,
        "kind": p.kind,
        "name": names[p.id] if names else f"Gracz {p.id + 1}",
        "knocked_tick": p.knocked_tick,
    }
    for attr in _PLAYER_OPT_FIELDS:
        val = getattr(p, attr)
        if val is not None:
            out[attr] = val
    return out


def state_to_dict(state: GameState, events: list[Event] | None = None,
                  debug: dict[str, Any] | None = None, names: list[str] | None = None) -> dict[str, Any]:
    w, h = state.width, state.height
    grid = state.grid
    return {
        "type": "state",
        "tick": state.tick,
        "width": w,
        "height": h,
        "grid": ["".join(_CHARS[grid[y * w + x]] for x in range(w)) for y in range(h)],
        "players": [_player_to_dict(p, names) for p in state.players],
        "bombs": [
            {"id": b.id, "x": _r(b.x), "y": _r(b.y), "vx": _r(b.vx), "vy": _r(b.vy),
             "timer": b.timer, "owner": b.owner, "radius": b.radius, "moved": b.moved}
            for b in state.bombs
        ],
        "obstacles": [
            {"id": o.id, "x": _r(o.x), "y": _r(o.y), "vx": _r(o.vx), "vy": _r(o.vy),
             "cells": [[c % w, c // w] for c in physics.obstacle_cells(o, w)]}
            for o in state.obstacles
        ],
        "flames": [[c % w, c // w] for c in sorted(state.flames)],
        "flame_timers": {f"{c % w},{c // w}": int(state.flames[c]) for c in sorted(state.flames)},
        "events": events or [],
        "done": state.done,
        "winner": state.winner,
        "debug": debug or {},
    }


def state_from_dict(d: dict[str, Any]) -> GameState:
    """Odtwarza stan z wiadomości `state` (bez historii przyczyn ognia)."""
    w, h = d["width"], d["height"]
    grid = [_CODES[ch] for row in d["grid"] for ch in row]
    players = [
        Player(
            p["id"], p["x"], p["y"], p["vx"], p["vy"], p["alive"],
            knocked_tick=int(p.get("knocked_tick", -1000)),
            custom_max_bombs=p.get("custom_max_bombs"),
            custom_bomb_timer=p.get("custom_bomb_timer"),
            custom_bomb_radius=p.get("custom_bomb_radius"),
            can_kick=p.get("can_kick"),
            knockback_vulnerability=p.get("knockback_vulnerability"),
            can_throw=p.get("can_throw"),
            kind=str(p.get("kind", "human")),
        )
        for p in d["players"]
    ]
    bombs = [
        Bomb(
            b["id"], b["owner"], b["x"], b["y"], b["timer"], b["radius"],
            b["vx"], b["vy"], moved=bool(b.get("moved", False)),
        )
        for b in d["bombs"]
    ]
    for b in bombs:
        if 0 <= b.owner < len(players):
            players[b.owner].bombs_used += 1
    obstacles = [Obstacle(o["id"], o["x"], o["y"], o["vx"], o["vy"]) for o in d["obstacles"]]
    raw_timers = d.get("flame_timers") or {}
    flames = {y * w + x: int(raw_timers.get(f"{x},{y}", 1)) for x, y in d["flames"]}
    next_id = max((b.id for b in bombs), default=-1) + 1
    return GameState(w, h, grid, players, bombs, obstacles, flames, {}, d["tick"], next_id,
                     d["done"], d["winner"])


def save_replay(path: str | Path, frames: list[dict[str, Any]], meta: dict[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"type": "replay", "meta": meta, "frames": frames}, f, ensure_ascii=False,
                  separators=(",", ":"), allow_nan=False)
