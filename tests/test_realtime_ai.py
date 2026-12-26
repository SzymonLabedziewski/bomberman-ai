"""Testy jednostkowe dla modułu Pure AI (Deep RL) w trybie czasu rzeczywistego."""

import numpy as np
import pytest

from bomberman.config import load_config
from bomberman.engine.board import new_game
from bomberman.engine.state import Action
from bomberman.realtime.ai_driver import PureAiBot, RtPureAiDriver
from bomberman.realtime.bots import BotDriver, seek_item
from bomberman.realtime.config import load_realtime_config
from bomberman.realtime.engine import RtGame
from bomberman.realtime.nn_model import NumpyRecurrentPolicy
from bomberman.realtime.obs_rt import extract_observation_v2
from bomberman.realtime.state import RtItem


@pytest.fixture
def policy(tmp_path):
    """Mała losowa sieć zapisana tak samo jak produkcyjna."""
    pytest.importorskip("torch")
    from bomberman.realtime.nn_ppo import ActorCriticResNetGRU
    path = tmp_path / "w.npz"
    ActorCriticResNetGRU(n_blocks=1).export_numpy_weights(path)
    return NumpyRecurrentPolicy.load(path)


def test_starting_radius_follows_fire_up():
    from dataclasses import replace

    from bomberman.realtime.config import starting_bomb_radius

    base = load_realtime_config()
    with_fire = replace(base, powerups=True)
    assert starting_bomb_radius(with_fire) == 1
    game = RtGame(with_fire, seed=1)
    assert game.state.players[0].stats.radius == 1

    no_fire = replace(base, powerups=True, powerup_kinds=tuple(k for k in base.powerup_kinds if k != "fire_up"))
    wide = replace(no_fire, game=replace(no_fire.game, bomb_radius=2))
    narrow = replace(no_fire, game=replace(no_fire.game, bomb_radius=1))
    assert starting_bomb_radius(wide) == 2
    assert starting_bomb_radius(narrow) == 1
    assert RtGame(wide, seed=1).state.players[0].stats.radius == 2


def test_pure_ai_bot_and_driver(policy):
    """PureAiBot działa przez interfejs Bot, a RtPureAiDriver bezpośrednio w grze 60 Hz."""
    cfg = load_config()
    bot = PureAiBot(cfg, seed=42, model=policy)
    assert bot.name == "pure_ai"
    assert isinstance(bot.act(new_game(cfg, seed=42), me=0), Action)

    game = RtGame(load_realtime_config(), seed=42)
    driver = RtPureAiDriver(pid=0, policy=policy)
    for _ in range(12):
        driver.update(game)
        game.step()
    assert driver.step_counter == 12 and len(driver.traces) == 3


def test_botdriver_passes_training_observation(policy, monkeypatch):
    """Przez BotDriver sieć dostaje dokładnie tę obserwację, na której była uczona."""
    game = RtGame(load_realtime_config(), seed=7)
    seen = []
    real = NumpyRecurrentPolicy.act
    monkeypatch.setattr(NumpyRecurrentPolicy, "act",
                        lambda self, sp, sc, h, m=None, **k: seen.append((sp, sc, m)) or real(self, sp, sc, h, m, **k))
    BotDriver(PureAiBot(game.game_cfg, seed=7, model=policy), 0, game, seek_items=False, sync=True)._launch(game)
    for got, want in zip(seen[0], extract_observation_v2(game, 0)):
        assert np.array_equal(got, want)


def test_policy_cache_and_wrong_file(tmp_path, policy):
    assert NumpyRecurrentPolicy.load(tmp_path / "w.npz") is policy
    np.savez(tmp_path / "stare.npz", **{"conv1.weight": np.zeros(3)})
    with pytest.raises(ValueError, match="ResNet"):
        NumpyRecurrentPolicy.load(tmp_path / "stare.npz")


def test_seek_item_skips_dangerous_target():
    """seek_item nie wybiera power-upu leżącego w krzyżu bliskiej bomby."""
    from bomberman.engine.state import EMPTY, WALL, Bomb, GameState, Player

    cfg = load_config()
    w, h = 5, 5
    grid = [WALL if (x in (0, w - 1) or y in (0, h - 1)) else EMPTY for y in range(h) for x in range(w)]
    players = [Player(0, 1.0, 1.0, alive=True), Player(1, 3.0, 3.0, alive=True)]
    # Bomba na (2,1) zaraz wybuchnie; item na (3,1) w linii ognia
    bombs = [Bomb(0, 0, 2.0, 1.0, timer=1, radius=2)]
    state = GameState(w, h, grid, players, bombs, [], {}, {}, tick=0)
    items = [RtItem(0, "bomb", 3, 1)]
    assert seek_item(state, 0, items, cfg) is None


def test_bot_driver_allows_reverse_under_threat():
    """Zawrócenie 180° jest dozwolone, gdy cel jest zagrożony (nie tylko mode=escape)."""
    from bomberman.ai.planner_bot import PlannerBot
    from bomberman.realtime.state import RtBomb

    rt_cfg = load_realtime_config()
    game = RtGame(rt_cfg, seed=1)
    bot = PlannerBot(game.game_cfg, seed=0)
    driver = BotDriver(bot, 0, game, sync=True, seek_items=False)
    p = game.state.players[0]
    # Symuluj commitment w prawo
    driver.target = (float(p.cell[0] + 1), float(p.cell[1]))
    driver.move_dir = (1, 0)
    driver._commit_mode = "approach"
    # Bomba na polu docelowym
    tx, ty = p.cell[0] + 1, p.cell[1]
    game.state.bombs.append(RtBomb(99, 1, float(tx), float(ty), fuse=0.5, radius=2))
    assert driver._cell_threatened(game, tx, ty)


def test_missing_weights_raise_instead_of_random_play(tmp_path, monkeypatch):
    """Bez wag bot ma zgłosić błąd, a nie po cichu grać losową siecią."""
    monkeypatch.chdir(tmp_path)
    with pytest.raises(FileNotFoundError, match="Brak wag"):
        PureAiBot(load_config())
    (tmp_path / "zle.npz").write_bytes(b"to nie jest npz")
    with pytest.raises(Exception):
        PureAiBot(load_config(), weights_path=tmp_path / "zle.npz")
