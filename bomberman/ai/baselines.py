"""Losowy baseline i jego prosta odmiana, która odchodzi od bomb."""

from __future__ import annotations

from bomberman.ai.base import BaseBot
from bomberman.ai.telemetry import set_debug
from bomberman.config import GameConfig
from bomberman.engine.rules import legal_actions
from bomberman.engine.state import Action, BOX, DIRECTIONS, MOVES, WALL, GameState


class RandomBot(BaseBot):
    """Wybiera równomiernie spośród wszystkich legalnych akcji."""

    name = "random"
    # BotDriver nie może zastępować losowej akcji kierowaniem do nagród.
    handles_items = True

    def act(self, state: GameState, me: int) -> Action:
        action = self.rng.choice(legal_actions(state, me, self.cfg))
        set_debug(self, family="random", ops=1, detail="uniform", mode="random",
                  rationale=f"losowo → {action.name}")
        return action


class RandomSafeBot(BaseBot):
    """Prosty losowy bot: rozpoznaje krzyż bomb i próbuje wyjść poza niego."""

    name = "randomsafe"
    handles_items = True

    def __init__(self, cfg: GameConfig, seed: int = 0) -> None:
        super().__init__(cfg, seed)
        self.bomb_probability = 0.12

    @staticmethod
    def _blast_cells(state: GameState, x: int, y: int, radius: int) -> set[int]:
        """Zwraca proste pole rażenia według ścian i skrzyń."""
        w, h = state.width, state.height
        cells = {y * w + x}
        for dx, dy in DIRECTIONS.values():
            for distance in range(1, radius + 1):
                nx, ny = x + dx * distance, y + dy * distance
                if not (0 <= nx < w and 0 <= ny < h):
                    break
                cell = ny * w + nx
                if state.grid[cell] == WALL:
                    break
                cells.add(cell)
                if state.grid[cell] == BOX:
                    break
        return cells

    def _danger_cells(self, state: GameState) -> set[int]:
        danger = set(state.flames)
        for bomb in state.bombs:
            x, y = int(bomb.x + 0.5), int(bomb.y + 0.5)
            danger.update(self._blast_cells(state, x, y, bomb.radius))
        return danger

    def _can_drop_bomb(self, legal: list[Action]) -> bool:
        # Wystarczy widzieć jedno wolne sąsiednie pole; bot nie wylicza pełnej trasy ucieczki.
        return Action.BOMB in legal and any(action in legal for action in MOVES)

    def decide_throw(self, game: object, pid: int) -> bool:
        """Losowo wykorzystuje dostępny rzut; nie ocenia celu ani trajektorii bomby."""
        return self.rng.random() < 0.35

    def act(self, state: GameState, me: int) -> Action:
        player = state.players[me]
        if not player.alive or player.stunned:
            set_debug(self, family="random", ops=0, detail="unavailable", mode="stunned",
                      rationale="brak dostępnego ruchu")
            return Action.STAY

        legal = legal_actions(state, me, self.cfg)
        here = state.player_cell(me)
        danger = self._danger_cells(state)
        current_danger = here in danger
        safe_moves: list[Action] = []
        for action in MOVES:
            if action not in legal:
                continue
            dx, dy = DIRECTIONS[action]
            target = here + dy * state.width + dx
            if target not in danger:
                safe_moves.append(action)

        if current_danger and safe_moves:
            action = self.rng.choice(safe_moves)
            mode = "escape"
        elif not current_danger and self._can_drop_bomb(legal) and self.rng.random() < self.bomb_probability:
            action = Action.BOMB
            mode = "bomb"
        else:
            options = safe_moves or [action for action in legal if action != Action.BOMB] or legal
            action = self.rng.choice(options)
            mode = "random"

        set_debug(self, family="random", ops=len(legal), detail="direct_bomb_avoidance", mode=mode,
                  rationale=f"prosty losowy wybór → {action.name}")
        return action
