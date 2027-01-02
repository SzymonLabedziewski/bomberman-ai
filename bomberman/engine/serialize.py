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


_PLAYER_OPT_FIELDS = (
    "custom_max_bombs",
    "custom_bomb_timer",
    "custom_bomb_radius",
    "can_kick",
    "knockback_vulnerability",
    "can_throw",
)


def _player_to_dict(p: Player, names: list[str] | None) -> dict[str, Any]:
    name = names[p.id] if (names is not None and 0 <= p.id < len(names)) else f"Gracz {p.id + 1}"
    out: dict[str, Any] = {
        "id": p.id, "x": float(p.x), "y": float(p.y), "vx": float(p.vx), "vy": float(p.vy),
        "alive": p.alive, "stunned": p.stunned,
        "kind": p.kind,
        "name": name,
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
    sorted_flames = sorted(state.flames)
    out: dict[str, Any] = {
        "type": "state",
        "tick": state.tick,
        "width": w,
        "height": h,
        "grid": ["".join(_CHARS[grid[y * w + x]] for x in range(w)) for y in range(h)],
        "players": [_player_to_dict(p, names) for p in state.players],
        "bombs": [
            {"id": b.id, "x": float(b.x), "y": float(b.y), "vx": float(b.vx), "vy": float(b.vy),
             "timer": b.timer, "owner": b.owner, "radius": b.radius, "moved": b.moved}
            for b in state.bombs
        ],
        "obstacles": [
            {"id": o.id, "x": float(o.x), "y": float(o.y), "vx": float(o.vx), "vy": float(o.vy),
             "cells": [[c % w, c // w] for c in physics.obstacle_cells(o, w)]}
            for o in state.obstacles
        ],
        "flames": [[c % w, c // w] for c in sorted_flames],
        "flame_timers": {f"{c % w},{c // w}": int(state.flames[c]) for c in sorted_flames},
        "events": events or [],
        "done": state.done,
        "winner": state.winner,
        "debug": debug or {},
    }
    if state.flame_info:
        out["flame_info"] = {
            f"{c % w},{c // w}": int(state.flame_info[c])
            for c in sorted_flames
            if c in state.flame_info
        }
    min_next_id = max((b.id for b in state.bombs), default=-1) + 1
    if state.next_bomb_id > min_next_id:
        out["next_bomb_id"] = int(state.next_bomb_id)
    if state.floor is not None:
        out["floor"] = ["".join(state.floor[y * w:(y + 1) * w]) for y in range(h)]
    return out


def state_from_dict(d: dict[str, Any]) -> GameState:
    """Odtwarza stan z wiadomości `state` z zachowaniem precyzji fizyki, `flame_info` i `next_bomb_id`."""
    w, h = d["width"], d["height"]
    grid = [_CODES[ch] for row in d["grid"] for ch in row]
    players = [
        Player(
            p["id"], float(p["x"]), float(p["y"]), float(p["vx"]), float(p["vy"]), p["alive"],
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
            b["id"], b["owner"], float(b["x"]), float(b["y"]), b["timer"], b["radius"],
            float(b["vx"]), float(b["vy"]), moved=bool(b.get("moved", False)),
        )
        for b in d["bombs"]
    ]
    for b in bombs:
        if 0 <= b.owner < len(players):
            players[b.owner].bombs_used += 1
    obstacles = [
        Obstacle(o["id"], float(o["x"]), float(o["y"]), float(o["vx"]), float(o["vy"]))
        for o in d["obstacles"]
    ]
    raw_timers = d.get("flame_timers") or {}
    flames = {y * w + x: int(raw_timers.get(f"{x},{y}", 1)) for x, y in d["flames"]}
    raw_info = d.get("flame_info") or {}
    flame_info: dict[int, int] = {}
    for key, bits in raw_info.items():
        x_str, y_str = key.split(",")
        flame_info[int(y_str) * w + int(x_str)] = int(bits)
    min_next_id = max((b.id for b in bombs), default=-1) + 1
    next_id = max(min_next_id, int(d.get("next_bomb_id", min_next_id)))
    raw_floor = d.get("floor")
    floor = [ch for row in raw_floor for ch in row] if raw_floor is not None else None
    return GameState(w, h, grid, players, bombs, obstacles, flames, flame_info, d["tick"], next_id,
                     d["done"], d["winner"], floor=floor)


def save_replay(path: str | Path, frames: list[dict[str, Any]], meta: dict[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"type": "replay", "meta": meta, "frames": frames}, f, ensure_ascii=False,
                  separators=(",", ":"), allow_nan=False)
