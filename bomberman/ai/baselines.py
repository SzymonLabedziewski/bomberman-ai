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

    def _can_drop_bomb(self, state: GameState, legal: list[Action]) -> bool:
        # Bot nie planuje łańcuchów: nie dokłada bomby, gdy na planszy jest już inna.
        return (
            not state.bombs
            and Action.BOMB in legal
            and any(action in legal for action in MOVES)
        )

    def _away_moves(self, state: GameState, here: int, legal: list[Action]) -> list[Action]:
        """Gdy wszystkie sąsiednie pola są w krzyżu bomby, wybiera ruchy oddalające od źródła zagrożenia."""
        w = state.width
        threats = [
            (int(bomb.x + 0.5), int(bomb.y + 0.5))
            for bomb in state.bombs
            if here in self._blast_cells(state, int(bomb.x + 0.5), int(bomb.y + 0.5), bomb.radius)
        ]
        scored: list[tuple[int, Action]] = []
        for action in MOVES:
            if action not in legal:
                continue
            dx, dy = DIRECTIONS[action]
            target = here + dy * w + dx
            if target in state.flames:
                continue
            tx, ty = target % w, target // w
            dist = min((abs(tx - bx) + abs(ty - by) for bx, by in threats), default=0)
            scored.append((dist, action))
        if not scored:
            return []
        best_dist = max(dist for dist, _ in scored)
        return [action for dist, action in scored if dist == best_dist]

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

        if current_danger:
            escape_moves = safe_moves or self._away_moves(state, here, legal)
            action = self.rng.choice(escape_moves) if escape_moves else Action.STAY
            mode = "escape"
        elif self._can_drop_bomb(state, legal) and self.rng.random() < self.bomb_probability:
            action = Action.BOMB
            mode = "bomb"
        else:
            action = self.rng.choice(safe_moves) if safe_moves else Action.STAY
            mode = "random"

        set_debug(self, family="random", ops=len(legal), detail="direct_bomb_avoidance", mode=mode,
                  rationale=f"prosty losowy wybór → {action.name}")
        return action
