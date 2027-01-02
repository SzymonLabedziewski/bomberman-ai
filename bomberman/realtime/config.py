"""Konfiguracja trybu czasu rzeczywistego (configs/realtime.json + nadpisania z menu)."""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field, fields, replace
from pathlib import Path
from typing import Any

from bomberman.config import PROJECT_ROOT, GameConfig, load_config
from bomberman.realtime.terrain import PRESETS

DEFAULT_REALTIME_PATH = PROJECT_ROOT / "configs" / "realtime.json"
POWERUP_KEYS = ("bomb_up", "fire_up", "speed_up", "kick", "throw")


@dataclass(frozen=True)
class RealtimeConfig:
    """Parametry czasu rzeczywistego. Zasady planszy (rozmiar, skrzynie, zapalnik w tickach, promień)
    pochodzą z `game`; `bomb_timer` to liczba "ticków logicznych" po `tick_seconds` sekund każdy.
    """

    game: GameConfig = field(default_factory=GameConfig)
    hz: int = 60                      # krok symulacji
    snapshot_hz: int = 60             # jak często serwer wysyła stan do Godota
    tick_seconds: float = 0.3         # tick logiczny (zapalnik, boty); base_speed * tick_seconds >= 1
    base_speed: float = 4.0           # pola/s
    speed_step: float = 0.6
    max_speed: float = 6.4
    flame_seconds: float = 0.3   # jeden tick logiczny (= tick_seconds): ogień znika z odliczaniem
    match_seconds: float = 180.0
    hitbox: float = 0.8
    corner_tol: float = 0.4           # do jakiej odległości od środka korytarza gracz jest "wsuwany" w róg
    kick_speed: float = 6.0           # pola/s
    bomb_friction: float = 6.0        # pola/s²
    bomb_restitution: float = 0.5
    throw_range: int = 2              # zasięg rzutu na poziomie 1 (przerzut o 1 pole, lądowanie w odległości 2)
    throw_range_lv2: int = 3          # zasięg rzutu na poziomie 2+ (przerzut o 2 pola, lądowanie w odległości 3)
    throw_seconds: float = 0.35
    throw_cooldown: float = 0.4
    request_buffer: float = 0.15      # jak długo czeka bomba/rzut wciśnięte, gdy akcja jest chwilowo niemożliwa
    max_bombs_cap: int = 6
    max_radius_cap: int = 6
    floor: str = "grass"
    powerups: bool = False
    powerup_rate: float = 0.3
    powerup_kinds: tuple[str, ...] = POWERUP_KEYS

    def __post_init__(self) -> None:
        if isinstance(self.hz, bool) or not isinstance(self.hz, int) or not 20 <= self.hz <= 240:
            raise ValueError("hz musi być z przedziału [20, 240].")
        if (isinstance(self.snapshot_hz, bool) or not isinstance(self.snapshot_hz, int)
                or not 1 <= self.snapshot_hz <= self.hz):
            raise ValueError("snapshot_hz musi być z przedziału [1, hz].")
        for name in ("tick_seconds", "base_speed", "speed_step", "max_speed", "flame_seconds",
                     "match_seconds", "hitbox", "corner_tol", "kick_speed", "bomb_friction",
                     "bomb_restitution", "throw_seconds", "throw_cooldown", "request_buffer",
                     "powerup_rate"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"{name} musi być skończoną liczbą.")
        if self.tick_seconds <= 0 or self.base_speed <= 0 or self.max_speed < self.base_speed:
            raise ValueError("tick_seconds i base_speed muszą być dodatnie, a max_speed >= base_speed.")
        if self.base_speed * self.tick_seconds < 1.0:
            raise ValueError("base_speed * tick_seconds musi być >= 1 (boty zakładają co najwyżej 1 pole na tick).")
        if self.speed_step < 0 or self.flame_seconds <= 0 or self.match_seconds <= 0:
            raise ValueError("speed_step nie może być ujemne, a flame_seconds i match_seconds muszą być dodatnie.")
        if not 0.3 <= self.hitbox <= 0.95:
            raise ValueError("hitbox musi być z przedziału [0.3, 0.95].")
        if not 0 <= self.corner_tol <= 0.5:
            raise ValueError("corner_tol musi być z przedziału [0, 0.5].")
        if self.kick_speed <= 0 or self.bomb_friction < 0:
            raise ValueError("kick_speed musi być dodatnie, a bomb_friction nieujemne.")
        if not 0 <= self.bomb_restitution <= 1:
            raise ValueError("bomb_restitution musi być z przedziału [0, 1].")
        if self.throw_seconds <= 0 or self.throw_cooldown < 0 or self.request_buffer < 0:
            raise ValueError("throw_seconds musi być dodatnie, a cooldown i request_buffer nieujemne.")
        for name in ("throw_range", "throw_range_lv2", "max_bombs_cap", "max_radius_cap"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{name} musi być dodatnią liczbą całkowitą.")
        if self.throw_range_lv2 < self.throw_range:
            raise ValueError("throw_range_lv2 nie może być mniejszy niż throw_range.")
        if not isinstance(self.powerups, bool):
            raise ValueError("powerups musi być wartością logiczną.")
        if self.floor not in PRESETS and self.floor != "custom":
            raise ValueError(f"nieznany preset podłoża {self.floor!r}")
        if not 0.0 <= self.powerup_rate <= 1.0:
            raise ValueError("powerup_rate musi być z przedziału [0, 1].")
        if not isinstance(self.powerup_kinds, (tuple, list)) or any(
            not isinstance(kind, str) for kind in self.powerup_kinds
        ):
            raise ValueError("powerup_kinds musi być listą nazw nagród.")
        unknown = set(self.powerup_kinds) - set(POWERUP_KEYS)
        if unknown:
            raise ValueError(f"nieznane nagrody: {sorted(unknown)}")

    @property
    def dt(self) -> float:
        return 1.0 / self.hz

    @property
    def fuse_seconds(self) -> float:
        return self.game.bomb_timer * self.tick_seconds

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["powerup_kinds"] = list(self.powerup_kinds)
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RealtimeConfig:
        data = dict(data)
        game_data = data.pop("game", None)
        known = {f.name for f in fields(cls)}
        unknown = set(data) - known
        if unknown:
            raise ValueError(f"Nieznane pola konfiguracji RealtimeConfig: {sorted(unknown)}")
        if "powerup_kinds" in data:
            if not isinstance(data["powerup_kinds"], (list, tuple)):
                raise ValueError("powerup_kinds musi być listą nazw nagród.")
            data["powerup_kinds"] = tuple(data["powerup_kinds"])
        game = GameConfig.from_dict(game_data) if game_data else _base_game()
        return cls(game=game, **data)

    def with_match_overrides(self, msg: dict[str, Any]) -> RealtimeConfig:
        """Nadpisania z wiadomości `start`: plansza i bomby jak w trybie klasycznym oraz pola realtime."""
        if not isinstance(msg, dict):
            raise ValueError("Nadpisania meczu muszą być obiektem.")
        game = self.game.with_match_overrides(msg)
        # ruchome przeszkody i odrzut nie są częścią trybu czasu rzeczywistego;
        # kopanie jest wyłącznie umiejętnością z power-upu kick na graczu, nigdy globalną flagą fizyki
        game = replace(game, physics=replace(game.physics, moving_obstacles=False, knockback=False, kick=False))
        updates: dict[str, Any] = {"game": game}
        if "floor" in msg:
            if not isinstance(msg["floor"], str):
                raise ValueError("floor musi być tekstem.")
            updates["floor"] = msg["floor"]
        if "match_seconds" in msg:
            ms_val = msg["match_seconds"]
            if isinstance(ms_val, bool):
                raise ValueError("match_seconds musi być skończoną liczbą.")
            updates["match_seconds"] = float(ms_val)
        if "powerups" in msg:
            pu = msg["powerups"]
            if isinstance(pu, bool):
                updates["powerups"] = pu
            elif isinstance(pu, dict):
                if "enabled" in pu:
                    if not isinstance(pu["enabled"], bool):
                        raise ValueError("powerups.enabled musi być wartością logiczną.")
                    updates["powerups"] = pu["enabled"]
                if "rate" in pu:
                    rate_val = pu["rate"]
                    if isinstance(rate_val, bool):
                        raise ValueError("powerups.rate musi być skończoną liczbą.")
                    updates["powerup_rate"] = float(rate_val)
                if "kinds" in pu:
                    kinds = pu["kinds"]
                    if not isinstance(kinds, (list, tuple)) or any(not isinstance(kind, str) for kind in kinds):
                        raise ValueError("powerups.kinds musi być listą nazw nagród.")
                    updates["powerup_kinds"] = tuple(kinds)
            else:
                raise ValueError("powerups musi być wartością logiczną albo obiektem.")
        return replace(self, **updates)


_DEFAULT_RT_CFG_CACHE: RealtimeConfig | None = None


def fire_up_enabled(cfg: RealtimeConfig) -> bool:
    """Nagroda zwiększająca zasięg jest w puli tej rozgrywki."""
    return bool(cfg.powerups) and "fire_up" in set(cfg.powerup_kinds)


def starting_bomb_radius(cfg: RealtimeConfig) -> int:
    """Promień startowy w czasie rzeczywistym.

    Przy włączonym fire_up każdy zaczyna z 1. Bez tej nagrody wolno wybrać tylko 1 albo 2.
    """
    if fire_up_enabled(cfg):
        return 1
    chosen = int(cfg.game.bomb_radius)
    return 1 if chosen <= 1 else 2


def _base_game() -> GameConfig:
    return replace(load_config(), bomb_timer=5, bomb_radius=2)


def load_realtime_config(path: str | Path | None = None) -> RealtimeConfig:
    global _DEFAULT_RT_CFG_CACHE
    if path is None and _DEFAULT_RT_CFG_CACHE is not None:
        return _DEFAULT_RT_CFG_CACHE
    resolved = Path(path) if path else DEFAULT_REALTIME_PATH
    if resolved.exists():
        with open(resolved, encoding="utf-8") as f:
            cfg = RealtimeConfig.from_dict(json.load(f))
    else:
        cfg = RealtimeConfig(game=_base_game())
    if path is None:
        _DEFAULT_RT_CFG_CACHE = cfg
    return cfg
