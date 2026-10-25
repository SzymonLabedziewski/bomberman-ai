"""Boty bazowe do porównań."""

from __future__ import annotations

from bomberman.ai.base import BaseBot
from bomberman.engine.rules import legal_actions, step
from bomberman.engine.state import Action, GameState


class RandomBot(BaseBot):
    """Losowa legalna akcja."""

    name = "random"

    def act(self, state: GameState, me: int) -> Action:
        return self.rng.choice(legal_actions(state, me, self.cfg))


class RandomSafeBot(BaseBot):
    """Losowa akcja, która nie kończy się śmiercią w następnym ticku (przewidywanie na jeden krok)."""

    name = "randomsafe"

    def act(self, state: GameState, me: int) -> Action:
        legal = legal_actions(state, me, self.cfg)
        safe = []
        for a in legal:
            sim = state.clone()
            actions = [Action.STAY, Action.STAY]
            actions[me] = a
            step(sim, actions, self.cfg, record=False)
            if sim.players[me].alive:
                safe.append(a)
        return self.rng.choice(safe or legal)
