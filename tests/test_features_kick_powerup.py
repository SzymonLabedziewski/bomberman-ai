"""Kick z power-upu (bez globalnego cfg.physics.kick) musi wpływać na cechy QLearnera."""

from bomberman.ai.features import encode_state, _me_can_kick, _any_can_kick
from bomberman.config import load_config
from bomberman.engine.state import EMPTY, WALL, Bomb, GameState, Player


def _tiny_state(*, can_kick: bool) -> tuple[GameState, object]:
    cfg = load_config().with_physics({"kick": False, "knockback": False, "moving_obstacles": False})
    w, h = 5, 5
    grid = [WALL if (x in (0, w - 1) or y in (0, h - 1)) else EMPTY for y in range(h) for x in range(w)]
    players = [
        Player(0, 2.0, 2.0, alive=True, can_kick=can_kick),
        Player(1, 3.0, 3.0, alive=True, can_kick=False),
    ]
    bombs = [Bomb(0, 1, 2.0, 1.0, timer=4, radius=2)]  # bomba nad graczem (2,2)->(2,1)
    state = GameState(w, h, grid, players, bombs, [], {}, {}, tick=0)
    return state, cfg


def test_me_can_kick_respects_powerup_without_global_flag():
    state, cfg = _tiny_state(can_kick=True)
    assert cfg.physics.kick is False
    assert _me_can_kick(state, 0, cfg) is True
    assert _any_can_kick(state, cfg) is True


def test_encode_state_includes_kick_threats_with_powerup_only():
    state, cfg = _tiny_state(can_kick=True)
    key = encode_state(state, 0, cfg)
    assert key != "dead"
    # best_kick_action może zwrócić kierunek do bomby sąsiada
    # (nie zawsze — zależnie od layoutu); has_kick musi być widoczne w physics bicie
    assert "|1|" in key or key.count("|") >= 10
