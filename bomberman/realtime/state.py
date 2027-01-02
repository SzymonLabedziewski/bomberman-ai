"""Stan silnika czasu rzeczywistego. Pozycje to współrzędne środka ciała w polach:
środek pola (i, j) ma współrzędne (i, j), tak jak w silniku dyskretnym."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class PlayerStats:
    max_bombs: int = 1
    radius: int = 2
    speed: float = 4.0
    can_kick: bool = False
    can_throw: int = 0  # 0: brak, 1: poziom 1 (przerzut o 1 pole), 2: poziom 2+ (przerzut o 2 pola)

    @property
    def throw_range(self) -> int:
        if not self.can_throw:
            return 0
        return 3 if int(self.can_throw) >= 2 else 2

    def copy(self) -> PlayerStats:
        return PlayerStats(self.max_bombs, self.radius, self.speed, self.can_kick, self.can_throw)

    def to_dict(self) -> dict:
        return {"bombs": self.max_bombs, "radius": self.radius, "speed": round(self.speed, 2),
                "kick": self.can_kick, "throw": int(self.can_throw)}


@dataclass(slots=True)
class RtPlayer:
    id: int
    x: float
    y: float
    stats: PlayerStats
    vx: float = 0.0
    vy: float = 0.0
    alive: bool = True
    face: tuple[int, int] = (0, 1)
    bombs_used: int = 0
    throw_cd: float = 0.0
    # Public seat category; opponents' internal decision logic is never exposed.
    kind: str = "human"

    @property
    def cell(self) -> tuple[int, int]:
        return int(self.x + 0.5), int(self.y + 0.5)


@dataclass(slots=True)
class RtBomb:
    id: int
    owner: int
    x: float
    y: float
    fuse: float
    radius: int
    vx: float = 0.0
    vy: float = 0.0
    ghosts: set[int] = field(default_factory=set)   # gracze, którzy jeszcze mogą przejść przez bombę
    flight: tuple[float, float, float, float, float, float] | None = None  # sx, sy, tx, ty, t, czas lotu
    moved: bool = False

    @property
    def cell(self) -> tuple[int, int]:
        return int(self.x + 0.5), int(self.y + 0.5)

    @property
    def moving(self) -> bool:
        return self.vx != 0.0 or self.vy != 0.0


@dataclass(slots=True)
class RtItem:
    id: int
    kind: str
    x: int
    y: int
    protect: float = 0.0  # opcjonalna ochrona czasowa (domyślnie 0; własny wybuch omija spawn_step)
    spawn_step: int = -1  # krok symulacji, w którym nagroda została odsłonięta ze skrzyni

    def copy(self) -> RtItem:
        return RtItem(self.id, self.kind, self.x, self.y, self.protect, self.spawn_step)


@dataclass(slots=True)
class RtState:
    width: int
    height: int
    grid: list[int]
    floor: list[str]
    players: list[RtPlayer]
    bombs: list[RtBomb] = field(default_factory=list)
    items: list[RtItem] = field(default_factory=list)
    flames: dict[int, float] = field(default_factory=dict)   # pole -> pozostały czas (s)
    time: float = 0.0
    steps: int = 0
    next_bomb_id: int = 0
    next_item_id: int = 0
    done: bool = False
    winner: int | None = None
    flame_owners: dict[int, set[int]] = field(default_factory=dict)
