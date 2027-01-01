"""Konfiguracja trybu czasu rzeczywistego (configs/realtime.json + nadpisania z menu)."""

from __future__ import annotations

import json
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
        if not 20 <= self.hz <= 240:
            raise ValueError("hz musi być z przedziału [20, 240].")
        if not 1 <= self.snapshot_hz <= self.hz:
            raise ValueError("snapshot_hz musi być z przedziału [1, hz].")
        if self.base_speed * self.tick_seconds < 1.0:
            raise ValueError("base_speed * tick_seconds musi być >= 1 (boty zakładają co najwyżej 1 pole na tick).")
        if not 0.3 <= self.hitbox <= 0.95:
            raise ValueError("hitbox musi być z przedziału [0.3, 0.95].")
        if self.floor not in PRESETS and self.floor != "custom":
            raise ValueError(f"nieznany preset podłoża {self.floor!r}")
        if not 0.0 <= self.powerup_rate <= 1.0:
            raise ValueError("powerup_rate musi być z przedziału [0, 1].")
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
            data["powerup_kinds"] = tuple(data["powerup_kinds"])
        game = GameConfig.from_dict(game_data) if game_data else _base_game()
        return cls(game=game, **data)

    def with_match_overrides(self, msg: dict[str, Any]) -> RealtimeConfig:
        """Nadpisania z wiadomości `start`: plansza i bomby jak w trybie klasycznym oraz pola realtime."""
        game = self.game.with_match_overrides(msg)
        # ruchome przeszkody i odrzut nie są częścią trybu czasu rzeczywistego;
        # kopanie jest wyłącznie umiejętnością z power-upu kick na graczu, nigdy globalną flagą fizyki
        game = replace(game, physics=replace(game.physics, moving_obstacles=False, knockback=False, kick=False))
        updates: dict[str, Any] = {"game": game}
        if "floor" in msg:
            updates["floor"] = str(msg["floor"])
        if "match_seconds" in msg:
            updates["match_seconds"] = float(msg["match_seconds"])
        pu = msg.get("powerups")
        if isinstance(pu, bool):
            updates["powerups"] = pu
        elif isinstance(pu, dict):
            if "enabled" in pu:
                updates["powerups"] = bool(pu["enabled"])
            if "rate" in pu:
                updates["powerup_rate"] = float(pu["rate"])
            if "kinds" in pu:
                updates["powerup_kinds"] = tuple(str(k) for k in pu["kinds"])
        return replace(self, **updates)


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
    resolved = Path(path) if path else DEFAULT_REALTIME_PATH
    if resolved.exists():
        with open(resolved, encoding="utf-8") as f:
            return RealtimeConfig.from_dict(json.load(f))
    return RealtimeConfig(game=_base_game())
