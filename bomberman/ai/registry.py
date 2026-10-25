"""Tworzenie botów po nazwie (CLI, serwer, eksperymenty)."""

from __future__ import annotations

from typing import Any

from bomberman.ai.base import Bot
from bomberman.config import GameConfig

BOT_NAMES = ["random", "randomsafe", "planner", "planner_static", "planner_nophysics", "montecarlo"]

LABELS = {
    "random": "Random",
    "randomsafe": "RandomSafe",
    "planner": "Planner",
    "planner_static": "Planner (bez czasu)",
    "planner_nophysics": "Planner (bez fizyki)",
    "montecarlo": "MonteCarlo",
    "human": "Człowiek",
}


def make_bot(name: str, cfg: GameConfig, seed: int = 0, **params: Any) -> Bot:
    from bomberman.ai.baselines import RandomBot, RandomSafeBot
    from bomberman.ai.planner_bot import PlannerBot

    if name == "random":
        return RandomBot(cfg, seed)
    if name == "randomsafe":
        return RandomSafeBot(cfg, seed)
    if name == "planner":
        return PlannerBot(cfg, seed, **params)
    if name == "planner_static":
        return PlannerBot(cfg, seed, prediction="static", **params)
    if name == "planner_nophysics":
        return PlannerBot(cfg, seed, prediction="nophysics", **params)
    if name == "montecarlo":
        from bomberman.ai.montecarlo_bot import MonteCarloBot
        return MonteCarloBot(cfg, seed, **params)
    raise ValueError(f"Nieznany bot {name!r}. Dostępne: {', '.join(BOT_NAMES)}")
