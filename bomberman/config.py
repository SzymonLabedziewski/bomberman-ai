"""Konfiguracja gry i fizyki (wczytywana z plików JSON w configs/)."""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field, fields, replace
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "configs" / "default.json"
_DEFAULT_CFG_CACHE: GameConfig | None = None
PHYSICS_FLAGS = frozenset({"kick", "knockback", "moving_obstacles"})


def _strict_int(name: str, value: Any) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{name} musi być liczbą całkowitą, nie wartością logiczną.")
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value) or not value.is_integer():
            raise ValueError(f"{name} musi być skończoną liczbą całkowitą.")
        return int(value)
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError as exc:
            raise ValueError(f"{name} musi być liczbą całkowitą.") from exc
    raise ValueError(f"{name} musi być liczbą całkowitą.")


def _strict_float(name: str, value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValueError(f"{name} musi być skończoną liczbą.")
    try:
        out = float(value)
    except ValueError as exc:
        raise ValueError(f"{name} musi być skończoną liczbą.") from exc
    if not math.isfinite(out):
        raise ValueError(f"{name} musi być skończoną liczbą.")
    return out


@dataclass(frozen=True)
class PhysicsConfig:
    kick: bool = False
    knockback: bool = False
    moving_obstacles: bool = False
    kick_speed: float = 1.5
    friction: float = 0.15
    restitution_wall: float = 0.5
    restitution_body: float = 1.0
    mass_bomb: float = 1.0
    mass_player: float = 2.0
    knock_impulse: float = 4.0
    knock_range: int = 4
    obstacle_speed: float = 0.5

    def __post_init__(self) -> None:
        for name in PHYSICS_FLAGS:
            if not isinstance(getattr(self, name), bool):
                raise ValueError(f"physics.{name} musi być wartością logiczną.")
        for name in ("kick_speed", "friction", "restitution_wall", "restitution_body",
                     "mass_bomb", "mass_player", "knock_impulse", "obstacle_speed"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"physics.{name} musi być skończoną liczbą.")
        if self.kick_speed <= 0 or self.friction < 0 or self.knock_impulse < 0:
            raise ValueError("kick_speed musi być dodatnie, a friction i knock_impulse nieujemne.")
        if not 0 <= self.restitution_wall <= 1 or not 0 <= self.restitution_body <= 1:
            raise ValueError("Współczynniki restytucji muszą być z przedziału [0, 1].")
        if self.mass_bomb <= 0 or self.mass_player <= 0:
            raise ValueError("Masy bomb i graczy muszą być dodatnie.")
        if not 0 <= self.obstacle_speed <= 1:
            raise ValueError("obstacle_speed musi być z przedziału [0, 1] pola/tick.")
        if isinstance(self.knock_range, bool) or not isinstance(self.knock_range, int) or self.knock_range < 1:
            raise ValueError("knock_range musi być dodatnią liczbą całkowitą.")

    @property
    def enabled(self) -> bool:
        return self.kick or self.knockback or self.moving_obstacles


@dataclass(frozen=True)
class GameConfig:
    width: int = 9
    height: int = 9
    box_density: float = 0.4
    bomb_timer: int = 5
    bomb_radius: int = 2
    flame_duration: int = 1
    max_bombs: int = 1
    max_ticks: int = 200
    enforce_safe_bomb_limit: bool = True
    physics: PhysicsConfig = field(default_factory=PhysicsConfig)

    def __post_init__(self) -> None:
        for name in ("width", "height", "bomb_timer", "bomb_radius", "flame_duration"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"{name} musi być liczbą całkowitą.")
        if self.width < 7 or self.height < 7 or self.width % 2 == 0 or self.height % 2 == 0:
            raise ValueError("Plansza musi mieć nieparzyste wymiary, co najmniej 7x7.")
        if self.bomb_timer < 1 or self.bomb_radius < 1 or self.flame_duration < 1:
            raise ValueError("Zapalnik, promień i czas ognia muszą być dodatnie.")
        if isinstance(self.max_bombs, bool) or not isinstance(self.max_bombs, int) or self.max_bombs < 1:
            raise ValueError("max_bombs musi być dodatnią liczbą całkowitą.")
        if isinstance(self.max_ticks, bool) or not isinstance(self.max_ticks, int) or self.max_ticks < 1:
            raise ValueError("max_ticks musi być dodatnią liczbą całkowitą.")
        if not isinstance(self.enforce_safe_bomb_limit, bool):
            raise ValueError("enforce_safe_bomb_limit musi być wartością logiczną.")
        if self.physics.knock_range <= self.bomb_radius and self.physics.knockback:
            raise ValueError("Zasięg odrzutu musi być większy niż promień wybuchu.")
        if self.enforce_safe_bomb_limit and self.bomb_radius >= self.bomb_timer:
            raise ValueError(
                f"bomb_radius ({self.bomb_radius}) musi być < bomb_timer ({self.bomb_timer}), "
                f"inaczej gracz nie zdąży uciec"
            )
        if self.width > 15 or self.height > 15:
            raise ValueError("Maksymalny rozmiar planszy to 15×15.")
        if (isinstance(self.box_density, bool) or not isinstance(self.box_density, (int, float))
                or not math.isfinite(self.box_density) or not (0.0 <= self.box_density <= 1.0)):
            raise ValueError("box_density musi być z przedziału [0.0, 1.0].")

    def with_physics(self, flags: bool | dict[str, bool]) -> GameConfig:
        """Kopia konfiguracji z włączonymi/wyłączonymi elementami fizyki."""
        if isinstance(flags, bool):
            flags = {"kick": flags, "knockback": flags, "moving_obstacles": flags}
        elif not isinstance(flags, dict):
            raise ValueError("physics musi być wartością logiczną albo obiektem flag.")
        unknown = set(flags) - PHYSICS_FLAGS
        if unknown:
            raise ValueError(f"Nieznane flagi fizyki: {sorted(unknown)}")
        if any(not isinstance(value, bool) for value in flags.values()):
            raise ValueError("Flagi fizyki muszą być wartościami logicznymi.")
        phys = replace(self.physics, **flags)
        if phys.knockback and phys.knock_range <= self.bomb_radius:
            phys = replace(phys, knock_range=self.bomb_radius + 2)
        return replace(self, physics=phys)

    def with_match_overrides(self, msg: dict[str, Any]) -> GameConfig:
        """Atomowa aktualizacja parametrów meczu (rozmiar, bomby, gęstość, fizyka) z wiadomości serwera."""
        if not isinstance(msg, dict):
            raise ValueError("Nadpisania meczu muszą być obiektem.")
        if "enforce_safe_bomb_limit" in msg:
            raise ValueError("enforce_safe_bomb_limit nie może być zmieniane przez klienta.")
        updates: dict[str, Any] = {}
        if "width" in msg:
            updates["width"] = _strict_int("width", msg["width"])
        if "height" in msg:
            updates["height"] = _strict_int("height", msg["height"])
        if "box_density" in msg:
            updates["box_density"] = _strict_float("box_density", msg["box_density"])
        if "bomb_timer" in msg:
            updates["bomb_timer"] = _strict_int("bomb_timer", msg["bomb_timer"])
        if "bomb_radius" in msg:
            updates["bomb_radius"] = _strict_int("bomb_radius", msg["bomb_radius"])
        new_radius = updates.get("bomb_radius", self.bomb_radius)
        phys = self.physics
        if phys.knockback and phys.knock_range <= new_radius:
            phys = replace(phys, knock_range=new_radius + 2)
            updates["physics"] = phys
        cfg = replace(self, **updates) if updates else self
        if "physics" in msg:
            cfg = cfg.with_physics(msg["physics"])
        return cfg

    def without_physics(self) -> GameConfig:
        return self.with_physics(False)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> GameConfig:
        if not isinstance(data, dict):
            raise ValueError("Konfiguracja gry musi być obiektem JSON.")
        data = dict(data)
        raw_physics = data.pop("physics", None)
        if raw_physics is None:
            physics_data: dict[str, Any] = {}
        elif isinstance(raw_physics, dict):
            physics_data = raw_physics
        else:
            raise ValueError("Pole physics w konfiguracji musi być obiektem JSON.")
        _reject_unknown(cls, data)
        _reject_unknown(PhysicsConfig, physics_data)
        return cls(physics=PhysicsConfig(**physics_data), **data)


def _reject_unknown(cls: type, data: dict[str, Any]) -> None:
    known = {f.name for f in fields(cls)}
    unknown = set(data) - known
    if unknown:
        raise ValueError(f"Nieznane pola konfiguracji {cls.__name__}: {sorted(unknown)}")


def load_config(path: str | Path | None = None) -> GameConfig:
    global _DEFAULT_CFG_CACHE
    if path is None and _DEFAULT_CFG_CACHE is not None:
        return _DEFAULT_CFG_CACHE
    resolved = Path(path) if path else DEFAULT_CONFIG_PATH
    with open(resolved, encoding="utf-8") as f:
        cfg = GameConfig.from_dict(json.load(f))
    if path is None:
        _DEFAULT_CFG_CACHE = cfg
    return cfg
