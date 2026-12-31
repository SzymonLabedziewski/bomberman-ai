"""Nagrody oparte wyłącznie na wyniku gry dla samodzielnego treningu PPO."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from bomberman.realtime.engine import RtGame


@dataclass(frozen=True)
class RewardConfig:
    """Wartości końcowe rozgrywki; brak PBRS, etykiet zagrożeń i premii taktycznych."""

    win_active: float = 1.0
    loss_enemy: float = -1.0
    draw_timeout: float = 0.0
    self_kill_extra: float = -0.25


@dataclass
class _PlayerTracker:
    real_bombs: int = 0
    real_kicks: int = 0
    real_throws: int = 0
    unique_cells: set[tuple[int, int]] | None = None
    death_step: int | None = None
    self_killed: bool = False

    def __post_init__(self) -> None:
        if self.unique_cells is None:
            self.unique_cells = set()


class OutcomeReward:
    """Przyznaje nagrodę wyłącznie za wynik i śmierć gracza.

    Zlicza działania wyłącznie do statystyk treningu. Żadne z tych liczników
    nie zmienia nagrody za wybór akcji.
    """

    def __init__(self, cfg: RewardConfig | None = None) -> None:
        self.cfg = cfg or RewardConfig()
        self.trackers: dict[int, _PlayerTracker] = {}
        self.n_players = 2

    def reset(self, game: RtGame) -> None:
        self.n_players = len(game.state.players)
        self.trackers = {}
        for player in game.state.players:
            tracker = _PlayerTracker()
            tracker.unique_cells.add(player.cell)
            self.trackers[player.id] = tracker

    def compute(self, game: RtGame, events: list[dict[str, Any]]) -> dict[int, float]:
        rewards = {pid: 0.0 for pid in range(self.n_players)}
        for event in events:
            kind = event.get("type")
            pid = int(event.get("player", -1))
            tracker = self.trackers.get(pid)
            if tracker is None:
                continue
            if kind == "bomb":
                tracker.real_bombs += 1
            elif kind == "kick":
                tracker.real_kicks += 1
            elif kind == "throw":
                tracker.real_throws += 1
            elif kind == "death":
                if tracker.death_step is None:
                    tracker.death_step = game.state.steps
                tracker.self_killed = tracker.self_killed or bool(event.get("by_self", False))

        for player in game.state.players:
            tracker = self.trackers[player.id]
            tracker.unique_cells.add(player.cell)
            died_now = tracker.death_step == game.state.steps
            if died_now:
                rewards[player.id] += self.cfg.loss_enemy
                if tracker.self_killed:
                    rewards[player.id] += self.cfg.self_kill_extra

        if game.done:
            for player in game.state.players:
                tracker = self.trackers[player.id]
                if game.winner == player.id:
                    # Jedna nagroda końcowa, bez premii za sposób jej osiągnięcia.
                    if tracker.death_step != game.state.steps:
                        rewards[player.id] += self.cfg.win_active
                elif game.winner == -1 and player.alive:
                    rewards[player.id] += self.cfg.draw_timeout
                elif player.alive and game.winner is not None:
                    rewards[player.id] += self.cfg.loss_enemy

        return rewards
