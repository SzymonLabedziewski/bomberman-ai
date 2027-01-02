"""Rozgrywanie i nagrywanie pojedynczych gier (CLI `play`, powtórki dla Godota, serwer)."""

from __future__ import annotations

import time
from typing import Any, Sequence

from bomberman.ai.base import Bot
from bomberman.ai.danger import danger_ticks, default_horizon, predict
from bomberman.ai.registry import LABELS, make_bot
from bomberman.ai.telemetry import enrich_wall_ms
from bomberman.config import GameConfig
from bomberman.engine.board import new_game
from bomberman.engine.rules import step
from bomberman.engine.serialize import state_to_dict
from bomberman.engine.state import Action, GameState


def labels_for(names: Sequence[str]) -> list[str]:
    return [LABELS.get(n, n) for n in names]


def parse_player_names(msg: dict[str, Any], *, allow_human: bool = True) -> list[str]:
    """Lista 2–4 nazw z `players` albo legacy `p1`/`p2`. Max 2× `human`."""
    from bomberman.ai.registry import BOT_NAMES
    from bomberman.engine.board import MAX_PLAYERS, MIN_PLAYERS

    if "players" in msg:
        raw = msg["players"]
        if not isinstance(raw, list) or not raw:
            raise ValueError("players musi być niepustą listą")
        names = [str(n) for n in raw]
    else:
        names = [str(msg.get("p1", "human")), str(msg.get("p2", "planner"))]
    if not MIN_PLAYERS <= len(names) <= MAX_PLAYERS:
        raise ValueError(f"liczba graczy musi być {MIN_PLAYERS}–{MAX_PLAYERS}, jest {len(names)}")
    humans = 0
    for name in names:
        if name == "human":
            if not allow_human:
                raise ValueError("human niedozwolony w tym kontekście")
            humans += 1
        elif name not in BOT_NAMES:
            raise ValueError(f"nieznany bot {name!r}")
    if humans > 2:
        raise ValueError("maksymalnie 2 ludzi w jednej rozgrywce")
    return names


def make_bots(names: Sequence[str], cfg: GameConfig, seed: int) -> list[Bot | None]:
    """Boty dla miejsc przy stole; `human` daje None. Ziarna botów wynikają z ziarna gry."""
    return [None if n == "human" else make_bot(n, cfg, seed * 2 + pid + 1) for pid, n in enumerate(names)]


def debug_payload(state: GameState, cfg: GameConfig, bots: Sequence[Bot | None],
                  actions: Sequence[Action] | None = None, *,
                  include_danger: bool = True) -> dict[str, Any]:
    """Dane dla nakładek AI: mapa zagrożeń z `predict()` oraz plany, oceny i tryby botów."""
    w = state.width
    danger_map: dict[str, int] = {}
    if include_danger and (state.bombs or state.flames):
        timeline = predict(state, default_horizon(cfg), cfg)
        danger_map = {f"{c % w},{c // w}": t for c, t in sorted(danger_ticks(timeline).items())}
    payload: dict[str, Any] = {
        "danger": danger_map,
        "plans": {}, "values": {}, "modes": {},
        "families": {}, "compute": {}, "rationales": {},
    }
    for pid, bot in enumerate(bots):
        info = bot.debug if bot is not None else None
        if not info:
            continue
        key = str(pid)
        for src, target in (("plan", "plans"), ("values", "values"), ("mode", "modes"),
                            ("family", "families"), ("compute", "compute"), ("rationale", "rationales")):
            if src in info:
                payload[target][key] = info[src]
    if actions is not None:
        payload["actions"] = {str(pid): Action(a).name for pid, a in enumerate(actions)}
    return payload


def record_game(cfg: GameConfig, names: Sequence[str], seed: int) -> dict[str, Any]:
    """Rozgrywa grę botów i zwraca powtórkę `{"type": "replay", "meta": ..., "frames": [...]}`.

    Klatka k zawiera stan po k tickach, zdarzenia, które do niego doprowadziły,
    oraz decyzje botów podjęte w tym stanie (`debug`).
    """
    names = parse_player_names({"players": list(names)}, allow_human=False)
    bots = make_bots(names, cfg, seed)
    if any(b is None for b in bots):
        raise ValueError("powtórkę można nagrać tylko dla botów")
    labels = labels_for(names)
    state = new_game(cfg, seed, n_players=len(names))
    for player, name in zip(state.players, names):
        player.kind = name
    frames = []
    events: list[dict[str, Any]] = []
    while not state.done:
        actions = []
        for pid, bot in enumerate(bots):
            t0 = time.perf_counter()
            actions.append(bot.act(state, pid))
            enrich_wall_ms(bot, (time.perf_counter() - t0) * 1000)
        frames.append(state_to_dict(state, events, debug_payload(state, cfg, bots, actions), labels))
        events = step(state, actions, cfg)
    frames.append(state_to_dict(state, events, debug_payload(state, cfg, []), labels))
    meta = {"p1": labels[0], "p2": labels[1], "players": list(labels), "bots": list(names), "seed": seed,
            "winner": state.winner, "ticks": state.tick, "config": cfg.to_dict()}
    return {"type": "replay", "meta": meta, "frames": frames}
