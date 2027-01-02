import pytest

from bomberman.config import load_config
from bomberman.engine.board import new_game
from bomberman.engine.state import Bomb
from bomberman.match import debug_payload, record_game


def test_record_game_requires_at_least_two_players():
    with pytest.raises(ValueError, match="liczba graczy"):
        record_game(load_config(), ["random"], seed=1)


def test_debug_payload_skips_danger_prediction_when_disabled(monkeypatch):
    cfg = load_config()
    state = new_game(cfg, seed=1)
    state.bombs.append(Bomb(0, 1, 1.0, 1.0, 2, 2))

    def fail_if_called(*args, **kwargs):
        raise AssertionError("danger prediction should be disabled")

    monkeypatch.setattr("bomberman.match.predict", fail_if_called)
    payload = debug_payload(state, cfg, [], include_danger=False)

    assert payload["danger"] == {}
