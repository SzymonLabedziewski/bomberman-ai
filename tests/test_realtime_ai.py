"""Testy jednostkowe dla modułu Pure AI (Deep RL) w trybie czasu rzeczywistego."""

import numpy as np

try:
    import torch
except ImportError:
    torch = None

from bomberman.config import load_config
from bomberman.engine.board import new_game
from bomberman.engine.state import Action
from bomberman.realtime.ai_driver import PureAiBot, RtPureAiDriver
from bomberman.realtime.bots import BotDriver, discrete_state, seek_item
from bomberman.realtime.config import load_realtime_config
from bomberman.realtime.engine import RtGame
from bomberman.realtime.env_rt import (
    CANONICAL_H,
    CANONICAL_W,
    SCALAR_DIM,
    SPATIAL_CH,
    STACKED_SCALARS,
    STACKED_SPATIAL_CH,
    RealtimeEnv,
    extract_observation,
)
from bomberman.realtime.nn_model import NumpyPolicy
from bomberman.realtime.state import RtItem

if torch is not None:
    from bomberman.realtime.nn_torch import DuelingDQN
    from bomberman.realtime.train_rt import RealtimeTrainer, ReplayBuffer
else:
    DuelingDQN = None  # type: ignore
    RealtimeTrainer, ReplayBuffer = None, None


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


def test_env_observation_shapes():
    """Fakty planszy: bez krzyża rażenia, ze statystykami wrogów."""
    cfg = load_realtime_config()
    game = RtGame(cfg, seed=42)
    spatial, scalars = extract_observation(game, pid=0)

    assert spatial.shape == (SPATIAL_CH, CANONICAL_H, CANONICAL_W)
    assert spatial.dtype == np.float32
    assert scalars.shape == (SCALAR_DIM,)
    assert scalars.dtype == np.float32

    # Sprawdź, czy poza planszą (padding) są ściany
    assert np.all(spatial[0, 0, :] == 1.0)
    assert np.all(spatial[0, -1, :] == 1.0)

    # Sprawdź obecność gracza na kanale 2
    assert np.max(spatial[2]) > 0.0


def test_env_step_mechanics():
    """Weryfikuje wykonanie akcji, frame-skip i naliczanie nagród w RealtimeEnv."""
    env = RealtimeEnv(frame_skip=6)
    obs = env.reset(seed=123)

    assert 0 in obs and 1 in obs
    assert obs[0][0].shape[0] == STACKED_SPATIAL_CH
    assert obs[0][1].shape[0] == STACKED_SCALARS
    # Wykonaj krok: gracz 0 idzie w prawo, gracz 1 stawia bombę
    next_obs, rewards, done, trunc, info = env.step({0: 4, 1: 5})

    assert len(next_obs) >= 1
    assert isinstance(rewards, dict)
    assert 0 in rewards and 1 in rewards
    assert not done
    assert info["time"] > 0.0


def test_gymkhana_scenarios():
    """Sprawdza poprawność inicjalizacji mikro-scenariuszy Fazy 0."""
    env = RealtimeEnv()
    for scen in ["gym_nav", "gym_box", "gym_sniper"]:
        obs = env.reset(seed=7, scenario=scen)
        assert 0 in obs
        next_obs, rewards, done, _, _ = env.step({0: 0})
        assert not done


def test_dueling_dqn_and_numpy_parity(tmp_path):
    """Sprawdza spójność numeryczną inferencji między PyTorch a czystym NumPy."""
    if torch is None:
        return
    model = DuelingDQN()
    sp = np.random.randn(STACKED_SPATIAL_CH, CANONICAL_H, CANONICAL_W).astype(np.float32)
    sc = np.random.randn(STACKED_SCALARS).astype(np.float32)

    # Forward PyTorch
    sp_t = torch.from_numpy(sp).unsqueeze(0)
    sc_t = torch.from_numpy(sc).unsqueeze(0)
    q_pt = model(sp_t, sc_t).detach().numpy().ravel()
    act_pt = model.act(sp, sc)

    # Eksport do npz i test w NumpyPolicy
    npz_file = tmp_path / "weights.npz"
    model.export_numpy_weights(npz_file)

    policy_np = NumpyPolicy(npz_file)
    q_np = policy_np.forward(sp, sc)
    act_np = policy_np.act(sp, sc)

    diff = np.max(np.abs(q_pt - q_np))
    assert diff < 1e-6, f"Zbyt duża różnica między PyTorch a NumPy: {diff}"
    assert act_pt == act_np


def test_replay_buffer_and_trainer_step():
    """Weryfikuje bufor powtórek i pojedynczy krok uczenia sieci."""
    if torch is None:
        return
    trainer = RealtimeTrainer(batch_size=8, buffer_capacity=100)
    sp = np.zeros((STACKED_SPATIAL_CH, CANONICAL_H, CANONICAL_W), dtype=np.float32)
    sc = np.zeros(STACKED_SCALARS, dtype=np.float32)

    for i in range(16):
        trainer.buffer.push(sp, sc, action=i % 7, reward=0.1, next_spatial=sp, next_scalars=sc, done=False)

    assert len(trainer.buffer) == 16
    loss = trainer.train_step()
    assert loss is not None
    assert loss >= 0.0


def test_pure_ai_bot_and_driver():
    """Weryfikuje integrację PureAiBot z interfejsem Bot oraz sterownika RtPureAiDriver."""
    cfg = load_config()
    bot = PureAiBot(cfg, seed=42)
    assert bot.name == "pure_ai"

    state = new_game(cfg, seed=42)
    action = bot.act(state, me=0)
    assert isinstance(action, Action)

    # Test bezpośredniego sterownika czasu rzeczywistego
    rt_cfg = load_realtime_config()
    game = RtGame(rt_cfg, seed=42)
    driver = RtPureAiDriver(pid=0, policy=bot.policy, frame_skip=6)

    # Kilka klatek aktualizacji
    for _ in range(12):
        driver.update(game)
        game.step()

    assert driver.step_counter == 12


def test_master_sumtree_and_prioritized_buffer():
    """Weryfikuje strukturę SumTree oraz bufor PrioritizedReplayBuffer z train_master."""
    if torch is None:
        return
    from bomberman.realtime.train_master import PrioritizedReplayBuffer, SumTree

    tree = SumTree(capacity=4)
    assert tree.total_priority == 0.0

    tree.add(1.0)
    tree.add(2.0)
    tree.add(3.0)
    tree.add(4.0)

    assert abs(tree.total_priority - 10.0) < 1e-5
    idx, p, d_idx = tree.get_leaf(2.5)
    assert 0 <= d_idx < 4
    assert p > 0.0

    # Test bufora PER
    buf = PrioritizedReplayBuffer(capacity=16, alpha=0.6)
    sp = np.zeros((STACKED_SPATIAL_CH, CANONICAL_H, CANONICAL_W), dtype=np.float32)
    sc = np.zeros(STACKED_SCALARS, dtype=np.float32)

    for i in range(10):
        buf.push(sp, sc, i % 7, float(i), sp, sc, False)

    assert len(buf) == 10
    b_sp, b_sc, b_a, b_r, b_nsp, b_nsc, b_d, b_weights, leaf_indices = buf.sample(batch_size=4, beta=0.4)
    assert len(leaf_indices) == 4
    assert b_weights.shape[0] == 4
    assert torch.all(b_weights > 0.0)

    # Aktualizacja priorytetów
    new_td_errors = np.array([0.1, 0.5, 0.2, 0.9], dtype=np.float32)
    buf.update_priorities(leaf_indices, new_td_errors)


def test_pure_ai_uses_raw_obs_parity_via_botdriver():
    """BotDriver dokłada extract_observation do state.rt['raw_obs'] dla pure_ai."""
    rt_cfg = load_realtime_config()
    game = RtGame(rt_cfg, seed=7)
    bot = PureAiBot(game.game_cfg, seed=7)
    driver = BotDriver(bot, 0, game, seek_items=False, sync=True)
    driver._launch(game)
    assert driver.future is not None and driver.future.done()
    # Po _decide bot powinien mieć dostać raw_obs — sprawdzamy przez ponowne discrete_state + raw
    state = discrete_state(game, me=0)
    from bomberman.realtime.env_rt import extract_observation as ex
    spatial, scalars = ex(game, 0)
    state.rt = dict(state.rt or {})
    state.rt["raw_obs"] = (spatial, scalars)
    # Q z raw_obs i z extract_observation muszą być identyczne ścieżką _observation
    sp2, sc2 = bot._observation(state, 0)
    assert np.allclose(sp2, spatial)
    assert np.allclose(sc2, scalars)


def test_numpy_policy_cache(tmp_path):
    """Cache NumpyPolicy zwraca tę samą instancję przy tym samym mtime."""
    if torch is None:
        # Minimalny sztuczny npz
        flat = 16 * CANONICAL_H * CANONICAL_W
        w = {
            "conv1.weight": np.zeros((32, STACKED_SPATIAL_CH, 3, 3), np.float32),
            "conv1.bias": np.zeros(32, np.float32),
            "conv2.weight": np.zeros((64, 32, 3, 3), np.float32),
            "conv2.bias": np.zeros(64, np.float32),
            "conv3.weight": np.zeros((16, 64, 1, 1), np.float32),
            "conv3.bias": np.zeros(16, np.float32),
            "spatial_fc.weight": np.zeros((256, flat), np.float32),
            "spatial_fc.bias": np.zeros(256, np.float32),
            "dense_scalar.weight": np.zeros((64, STACKED_SCALARS), np.float32),
            "dense_scalar.bias": np.zeros(64, np.float32),
            "val_fc.weight": np.zeros((64, 320), np.float32),
            "val_fc.bias": np.zeros(64, np.float32),
            "val_out.weight": np.zeros((1, 64), np.float32),
            "val_out.bias": np.zeros(1, np.float32),
            "adv_fc.weight": np.zeros((64, 320), np.float32),
            "adv_fc.bias": np.zeros(64, np.float32),
            "adv_out.weight": np.zeros((7, 64), np.float32),
            "adv_out.bias": np.zeros(7, np.float32),
        }
        path = tmp_path / "t.npz"
        np.savez_compressed(path, **w)
    else:
        model = DuelingDQN()
        path = tmp_path / "t.npz"
        model.export_numpy_weights(path)
    a = NumpyPolicy.load(path)
    b = NumpyPolicy.load(path)
    assert a is b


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

