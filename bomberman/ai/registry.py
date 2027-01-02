"""Tworzenie botów po nazwie (CLI, serwer, eksperymenty)."""

from __future__ import annotations

from typing import Any

from bomberman.ai.base import Bot
from bomberman.config import GameConfig

BOT_NAMES = [
    "random", "randomsafe", "planner", "montecarlo", "pure_ai",
]

LABELS = {
    "random": "Random",
    "randomsafe": "RandomSafe",
    "planner": "Planner",
    "montecarlo": "MonteCarlo",
    "pure_ai": "Pure AI",
    "human": "Człowiek",
}

FAMILIES = {
    "random": "random",
    "randomsafe": "random",
    "planner": "search",
    "montecarlo": "search",
    "pure_ai": "rl",
}


def make_bot(name: str, cfg: GameConfig, seed: int = 0, **params: Any) -> Bot:
    from bomberman.ai.baselines import RandomBot, RandomSafeBot
    from bomberman.ai.planner_bot import PlannerBot

    if name == "random":
        return RandomBot(cfg, seed, **params)
    if name == "randomsafe":
        return RandomSafeBot(cfg, seed, **params)
    if name == "planner":
        return PlannerBot(cfg, seed, **params)
    if name == "montecarlo":
        from bomberman.ai.montecarlo_bot import MonteCarloBot
        return MonteCarloBot(cfg, seed, **params)
    if name == "pure_ai":
        from bomberman.realtime.ai_driver import PureAiBot
        return PureAiBot(cfg, seed, **params)
    raise ValueError(f"Nieznany bot {name!r}. Dostępne: {', '.join(BOT_NAMES)}")
