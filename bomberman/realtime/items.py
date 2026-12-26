"""Nagrody (power-upy): rejestr typów i losowanie ze skrzyń.

Nowy typ dodaje się jednym wpisem w `POWERUPS` (i nazwą w `POWERUP_KEYS` w config.py).
"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass

from bomberman.realtime.config import RealtimeConfig
from bomberman.realtime.state import PlayerStats


@dataclass(frozen=True)
class PowerUp:
    key: str
    name: str
    weight: float
    apply: Callable[[PlayerStats, RealtimeConfig], bool]  # True, gdy nagroda coś zmieniła


def _bomb_up(s: PlayerStats, cfg: RealtimeConfig) -> bool:
    if s.max_bombs >= cfg.max_bombs_cap:
        return False
    s.max_bombs += 1
    return True


def _fire_up(s: PlayerStats, cfg: RealtimeConfig) -> bool:
    if s.radius >= cfg.max_radius_cap:
        return False
    s.radius += 1
    return True


def _speed_up(s: PlayerStats, cfg: RealtimeConfig) -> bool:
    if s.speed >= cfg.max_speed - 1e-9:
        return False
    s.speed = min(cfg.max_speed, s.speed + cfg.speed_step)
    return True


def _kick(s: PlayerStats, cfg: RealtimeConfig) -> bool:
    changed = not s.can_kick
    s.can_kick = True
    return changed


def _throw(s: PlayerStats, cfg: RealtimeConfig) -> bool:
    current = int(s.can_throw)
    if current >= 2:
        return False
    s.can_throw = current + 1
    return True


POWERUPS: dict[str, PowerUp] = {p.key: p for p in (
    PowerUp("bomb_up", "Dodatkowa bomba", 3.0, _bomb_up),
    PowerUp("fire_up", "Większy zasięg", 3.0, _fire_up),
    PowerUp("speed_up", "Szybszy chód", 3.0, _speed_up),
    PowerUp("kick", "Kopanie bomb", 1.5, _kick),
    PowerUp("throw", "Rzut bombą", 1.5, _throw),
)}


def roll_powerup(rng: random.Random, cfg: RealtimeConfig) -> str | None:
    """Losuje typ nagrody dla zniszczonej skrzyni albo None (brak nagrody)."""
    if not cfg.powerups or not cfg.powerup_kinds or rng.random() >= cfg.powerup_rate:
        return None
    kinds = [POWERUPS[k] for k in cfg.powerup_kinds]
    return rng.choices([k.key for k in kinds], weights=[k.weight for k in kinds])[0]
