"""Losowy baseline i jego prosta odmiana, która odchodzi od bomb."""

from __future__ import annotations

from collections import deque

from bomberman.ai.base import BaseBot
from bomberman.ai.telemetry import set_debug
from bomberman.config import GameConfig
from bomberman.engine.rules import bomb_at, legal_actions, obstacle_at
from bomberman.engine.state import Action, BOX, DIRECTIONS, EMPTY, MOVES, WALL, GameState


class RandomBot(BaseBot):
    """Wybiera równomiernie spośród wszystkich legalnych akcji."""

    name = "random"
    # BotDriver nie może zastępować losowej akcji kierowaniem do nagród.
    handles_items = True

    def act(self, state: GameState, me: int) -> Action:
        player = state.players[me]
        if not player.alive or player.stunned:
            set_debug(self, family="random", ops=0, detail="unavailable", mode="stunned",
                      rationale="brak dostępnego ruchu")
            return Action.STAY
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
        self._decided_throw_key: tuple[int, int] | None = None
        self._decided_throw_result: bool = False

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

    def _bomb_danger_cells(self, state: GameState, bomb: object) -> set[int]:
        w, h = state.width, state.height
        x, y = int(bomb.x + 0.5), int(bomb.y + 0.5)
        cells = self._blast_cells(state, x, y, bomb.radius)
        if bomb.vx or bomb.vy:
            dx = (1 if bomb.vx > 0 else -1) if abs(bomb.vx) >= abs(bomb.vy) else 0
            dy = (1 if bomb.vy > 0 else -1) if abs(bomb.vy) > abs(bomb.vx) else 0
            nx, ny = x, y
            for _ in range(3):
                nx += dx
                ny += dy
                if not (0 <= nx < w and 0 <= ny < h) or state.grid[ny * w + nx] in (WALL, BOX):
                    break
                cells.update(self._blast_cells(state, nx, ny, bomb.radius))
        return cells

    def _danger_cells(self, state: GameState) -> set[int]:
        danger = set(state.flames)
        for bomb in state.bombs:
            danger.update(self._bomb_danger_cells(state, bomb))
        return danger

    def _can_drop_bomb(self, state: GameState, me: int, legal: list[Action]) -> bool:
        # Bot sprawdza brak innych bomb w krzyżu nowej bomby oraz istnienie prostego wyjścia poza ten krzyż.
        if Action.BOMB not in legal or not any(action in legal for action in MOVES):
            return False
        w, h = state.width, state.height
        here = state.player_cell(me)
        hx, hy = here % w, here // w
        rad = state.players[me].effective_bomb_radius(self.cfg)
        timer = state.players[me].effective_bomb_timer(self.cfg)
        my_blast = self._blast_cells(state, hx, hy, rad)
        for bomb in state.bombs:
            bc = int(bomb.y + 0.5) * w + int(bomb.x + 0.5)
            if bc in my_blast:
                return False
        # Prosty lokalny BFS: upewnij się, że gracz może wyjść poza krzyż własnej bomby (ochrona przed ślepym zaułkiem).
        max_steps = max(1, timer - 1)
        existing_danger = self._danger_cells(state)
        visited = {here}
        queue: deque[tuple[int, int]] = deque([(here, 0)])
        while queue:
            cell, dist = queue.popleft()
            if dist >= max_steps:
                continue
            cx, cy = cell % w, cell // w
            for dx, dy in DIRECTIONS.values():
                nx, ny = cx + dx, cy + dy
                if not (0 <= nx < w and 0 <= ny < h):
                    continue
                nxt = ny * w + nx
                if nxt in visited or state.grid[nxt] != EMPTY or nxt in state.flames:
                    continue
                if bomb_at(state, nxt) is not None or (state.obstacles and obstacle_at(state, nxt)):
                    continue
                if nxt not in my_blast and nxt not in existing_danger:
                    return True
                visited.add(nxt)
                queue.append((nxt, dist + 1))
        return False

    def _away_moves(self, state: GameState, here: int, legal: list[Action]) -> list[Action]:
        """Gdy wszystkie sąsiednie pola są zagrożone, wybiera ruchy oddalające od źródła (w tym ślizgającego się)."""
        w = state.width
        threats = [
            (int(bomb.x + 0.5), int(bomb.y + 0.5))
            for bomb in state.bombs
            if here in self._bomb_danger_cells(state, bomb)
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
        """Losowo wykorzystuje dostępny rzut raz na parę (gra, identyfikator bomby)."""
        state = getattr(game, "state", None)
        bomb_id: int | None = None
        if state is not None and hasattr(game, "_bomb_in_cell"):
            cx, cy = state.players[pid].cell
            bomb = game._bomb_in_cell(cx, cy)
            if bomb is not None:
                bomb_id = int(bomb.id)
        if bomb_id is None:
            return False
        key = (getattr(game, "_cache_game_id", id(game)), bomb_id)
        if key == self._decided_throw_key:
            return self._decided_throw_result
        result = self.rng.random() < 0.35
        self._decided_throw_key = key
        self._decided_throw_result = result
        return result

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
        elif self._can_drop_bomb(state, me, legal) and self.rng.random() < self.bomb_probability:
            action = Action.BOMB
            mode = "bomb"
        else:
            action = self.rng.choice(safe_moves) if safe_moves else Action.STAY
            mode = "random"

        set_debug(self, family="random", ops=len(legal), detail="direct_bomb_avoidance", mode=mode,
                  rationale=f"prosty losowy wybór → {action.name}")
        return action
