"""Stan gry i podstawowe typy. To jest kontrakt między silnikiem, botami i serwerem."""

from __future__ import annotations

import copy
from dataclasses import dataclass
from enum import IntEnum
from typing import Any

EMPTY, WALL, BOX = 0, 1, 2

# flame_info: bity 0–3 to właściciele bomb (gracze 0–3); bit 4 oznacza,
# że przynajmniej jedna z tych bomb była wcześniej poruszona przez fizykę.
PHYSICS_BIT = 16

Cell = int  # indeks pola w spłaszczonej siatce: y * width + x
Event = dict[str, Any]


class Action(IntEnum):
    STAY = 0
    UP = 1
    DOWN = 2
    LEFT = 3
    RIGHT = 4
    BOMB = 5
    THROW = 6
    BOMB_UP = 7
    BOMB_DOWN = 8
    BOMB_LEFT = 9
    BOMB_RIGHT = 10


DIRECTIONS: dict[Action, tuple[int, int]] = {
    Action.UP: (0, -1),
    Action.DOWN: (0, 1),
    Action.LEFT: (-1, 0),
    Action.RIGHT: (1, 0),
}
BOMB_MOVE_DIRECTIONS: dict[Action, tuple[int, int]] = {
    Action.BOMB_UP: (0, -1),
    Action.BOMB_DOWN: (0, 1),
    Action.BOMB_LEFT: (-1, 0),
    Action.BOMB_RIGHT: (1, 0),
}
MOVES = (Action.UP, Action.DOWN, Action.LEFT, Action.RIGHT)
DIR4 = ((0, -1), (0, 1), (-1, 0), (1, 0))


@dataclass(slots=True)
class Player:
    id: int
    x: float
    y: float
    vx: float = 0.0
    vy: float = 0.0
    alive: bool = True
    bombs_used: int = 0
    knocked_tick: int = -1000
    # Opcjonalne indywidualne umiejętności (pod przyszłe power-upy ze skrzyń):
    custom_max_bombs: int | None = None
    custom_bomb_timer: int | None = None
    custom_bomb_radius: int | None = None
    can_kick: bool | None = None
    knockback_vulnerability: bool | None = None
    can_throw: bool | None = None
    # Public role label for observations; it describes the seat occupant, not its policy internals.
    kind: str = "human"

    def effective_max_bombs(self, cfg: Any) -> int:
        return self.custom_max_bombs or cfg.max_bombs

    def effective_bomb_timer(self, cfg: Any) -> int:
        return self.custom_bomb_timer or cfg.bomb_timer

    def effective_bomb_radius(self, cfg: Any) -> int:
        return self.custom_bomb_radius or cfg.bomb_radius

    def has_kick(self, cfg: Any) -> bool:
        return bool(self.can_kick or cfg.physics.kick)

    def has_throw(self, cfg: Any = None) -> bool:
        return bool(self.can_throw)

    @property
    def cell(self) -> tuple[int, int]:
        return int(self.x + 0.5), int(self.y + 0.5)

    @property
    def stunned(self) -> bool:
        return self.vx != 0.0 or self.vy != 0.0

    def copy(self) -> Player:
        return Player(
            self.id, self.x, self.y, self.vx, self.vy, self.alive,
            self.bombs_used, self.knocked_tick,
            self.custom_max_bombs, self.custom_bomb_timer, self.custom_bomb_radius,
            self.can_kick, self.knockback_vulnerability, self.can_throw, self.kind,
        )


@dataclass(slots=True)
class Bomb:
    id: int
    owner: int
    x: float
    y: float
    timer: int
    radius: int
    vx: float = 0.0
    vy: float = 0.0
    moved: bool = False

    @property
    def cell(self) -> tuple[int, int]:
        return int(self.x + 0.5), int(self.y + 0.5)

    @property
    def moving(self) -> bool:
        return self.vx != 0.0 or self.vy != 0.0

    def copy(self) -> Bomb:
        return Bomb(self.id, self.owner, self.x, self.y, self.timer, self.radius,
                    self.vx, self.vy, self.moved)


@dataclass(slots=True)
class Obstacle:
    id: int
    x: float
    y: float
    vx: float
    vy: float

    def copy(self) -> Obstacle:
        return Obstacle(self.id, self.x, self.y, self.vx, self.vy)


@dataclass(slots=True)
class GameState:
    width: int
    height: int
    grid: list[int]
    players: list[Player]
    bombs: list[Bomb]
    obstacles: list[Obstacle]
    flames: dict[Cell, int]
    flame_info: dict[Cell, int]
    tick: int = 0
    next_bomb_id: int = 0
    done: bool = False
    winner: int | None = None  # 0 lub 1, -1 oznacza remis, None trwającą grę
    floor: list[str] | None = None
    items: list[Any] | None = None
    # Metadane mostu realtime (None w trybie klasycznym), np. {"new_bomb_fuse": int}
    rt: dict[str, Any] | None = None

    def idx(self, x: int, y: int) -> Cell:
        return y * self.width + x

    def xy(self, cell: Cell) -> tuple[int, int]:
        return cell % self.width, cell // self.width

    def player_cell(self, pid: int) -> Cell:
        p = self.players[pid]
        return int(p.y + 0.5) * self.width + int(p.x + 0.5)

    def clone(self) -> GameState:
        return GameState(
            self.width, self.height, self.grid[:],
            [p.copy() for p in self.players],
            [b.copy() for b in self.bombs],
            [o.copy() for o in self.obstacles],
            dict(self.flames), dict(self.flame_info),
            self.tick, self.next_bomb_id, self.done, self.winner,
            self.floor[:] if self.floor is not None else None,
            copy.deepcopy(self.items) if self.items is not None else None,
            copy.deepcopy(self.rt) if self.rt is not None else None,
        )
