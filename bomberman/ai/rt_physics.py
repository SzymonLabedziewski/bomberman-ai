"""Wspólne przeliczanie parametrów fizyki ślizgu bomb z trybu RT na tick logiczny."""

from __future__ import annotations

from dataclasses import replace

from bomberman.config import GameConfig
from bomberman.engine.state import Cell, GameState
from bomberman.realtime.terrain import terrain_of


def cell_floor_char(state: GameState, cell: Cell) -> str:
    floor = state.floor
    if floor is not None and 0 <= cell < len(floor):
        return floor[cell]
    return "g"


def rt_effective_cfg(cfg: GameConfig, state: GameState, terrain_key: str = "g") -> GameConfig:
    """Przelicza parametry fizyki kopnięć z trybu RT (pola/s, pola/s²) na jednostki ticka logicznego.

    W trybie klasycznym (`state.rt is None`) zwraca niezmienione `cfg`.
    """
    rt = getattr(state, "rt", None)
    if not rt:
        return cfg
    tick_s = float(rt.get("tick_seconds", 0.3))
    terr = terrain_of(terrain_key)
    kick_speed_rt = float(rt.get("kick_speed_rt", 6.0))
    friction_rt = float(rt.get("bomb_friction_rt", 6.0))
    restitution_rt = float(rt.get("bomb_restitution_rt", cfg.physics.restitution_wall))
    eff_phys = replace(
        cfg.physics,
        kick_speed=kick_speed_rt * tick_s * terr.kick_mult,
        friction=friction_rt * (tick_s * tick_s) * terr.bomb_friction_mult,
        restitution_wall=restitution_rt,
        restitution_body=0.0,
    )
    return replace(cfg, physics=eff_phys)


def rt_step_cfg_for_bombs(cfg: GameConfig, sim: GameState) -> GameConfig:
    """Dobiera `rt_effective_cfg` dla poruszających się bomb (zachowawczo najmniejsze tarcie)."""
    rt = getattr(sim, "rt", None)
    if not rt or not sim.bombs:
        return cfg
    w = sim.width
    moving = [b for b in sim.bombs if b.vx or b.vy]
    if not moving:
        return cfg
    terr_keys = [cell_floor_char(sim, int(b.y + 0.5) * w + int(b.x + 0.5)) for b in moving]
    best_key = min(terr_keys, key=lambda k: terrain_of(k).bomb_friction_mult)
    return rt_effective_cfg(cfg, sim, best_key)
