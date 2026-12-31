"""Pomocnicy do FFA: przeciwnicy żywych graczy (zamiast sztywnego `1 - me`)."""

from __future__ import annotations

from bomberman.engine.state import GameState, Player


def alive_opponents(state: GameState, me: int) -> list[Player]:
    return [p for p in state.players if p.id != me and p.alive]


def primary_opponent(state: GameState, me: int) -> Player | None:
    """Najbliższy żywy przeciwnik (Manhattan po polach); None, gdy nie ma przeciwników."""
    me_p = state.players[me]
    mx, my = me_p.cell
    best: Player | None = None
    best_d = 10**9
    for p in alive_opponents(state, me):
        px, py = p.cell
        d = abs(px - mx) + abs(py - my)
        if d < best_d or (d == best_d and (best is None or p.id < best.id)):
            best, best_d = p, d
    return best


def primary_opponent_id(state: GameState, me: int) -> int | None:
    opp = primary_opponent(state, me)
    return None if opp is None else opp.id
