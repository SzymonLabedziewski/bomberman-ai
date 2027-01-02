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


def test_ppo_checkpoint_load_uses_weights_only(tmp_path, monkeypatch):
    torch = pytest.importorskip("torch")
    from bomberman.realtime.nn_ppo import ActorCriticResNetGRU

    path = tmp_path / "checkpoint.pt"
    model = ActorCriticResNetGRU(n_blocks=1, gru_dim=16)
    optimizer = torch.optim.Adam(model.parameters(), lr=0.001)
    model.save_checkpoint(path, optimizer=optimizer, meta={"pfsp": {"random": (0.25, 0.75)}})
    real_load = torch.load
    load_options = {}

    def safe_load(*args, **kwargs):
        load_options.update(kwargs)
        return real_load(*args, **kwargs)

    monkeypatch.setattr(torch, "load", safe_load)
    loaded_model, metadata, optimizer_state = ActorCriticResNetGRU.load_checkpoint(path)

    assert load_options["weights_only"] is True
    assert isinstance(loaded_model, ActorCriticResNetGRU)
    assert metadata["pfsp"] == {"random": (0.25, 0.75)}
    assert optimizer_state is not None and optimizer_state["param_groups"]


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


def test_botdriver_rejects_pure_ai(policy):
    """Pure AI nie korzysta z BotDriver — próba opakowania go w BotDriver musi zgłosić błąd."""
    game = RtGame(load_realtime_config(), seed=7)
    with pytest.raises(ValueError, match="RtPureAiDriver"):
        BotDriver(PureAiBot(game.game_cfg, seed=7, model=policy), 0, game, seek_items=False, sync=True)


def test_rt_pure_ai_driver_passes_training_observation(policy, monkeypatch):
    """RtPureAiDriver przekazuje sieci dokładnie tę samą obserwację, na której była uczona."""
    game = RtGame(load_realtime_config(), seed=7)
    expected = extract_observation_v2(game, 0)
    seen = []
    real = NumpyRecurrentPolicy.act
    monkeypatch.setattr(NumpyRecurrentPolicy, "act",
                        lambda self, sp, sc, h, **k: seen.append((sp, sc)) or real(self, sp, sc, h, **k))
    RtPureAiDriver(pid=0, policy=policy).update(game)
    assert len(seen) == 1
    for got, want in zip(seen[0], expected):
        assert np.array_equal(got, want)


def test_pure_ai_bot_gru_resets_only_on_new_game_or_explicit_reset(policy, monkeypatch):
    """Pamięć GRU w PureAiBot nie zeruje się przy powtórzonym tick==0 tej samej gry, ale zeruje dla nowej gry."""
    cfg = load_config()
    bot = PureAiBot(cfg, seed=1, model=policy)
    seen_h = []
    real = NumpyRecurrentPolicy.act

    def spy(self, sp, sc, h, **k):
        seen_h.append(h.copy())
        act, h_next, logits = real(self, sp, sc, h, **k)
        return act, h_next + 1.0, logits

    monkeypatch.setattr(NumpyRecurrentPolicy, "act", spy)

    s1 = new_game(cfg, seed=1)
    assert s1.tick == 0
    bot.act(s1, 0)
    bot.act(s1, 0)  # ta sama instancja gry, nadal tick == 0 -> pamięć NIE może się wyzerować
    assert np.all(seen_h[0] == 0.0)
    assert not np.all(seen_h[1] == 0.0)

    s2 = new_game(cfg, seed=2)
    bot.act(s2, 0)  # nowa instancja gry -> pamięć zeruje się przed inferencją
    assert np.all(seen_h[2] == 0.0)

    bot.reset_state(0)
    bot.act(s2, 0)  # jawny reset na tej samej instancji -> pamięć wyzerowana
    assert np.all(seen_h[3] == 0.0)


def test_scenarios_run_escape_propagates_player_kind(cfg):
    """E5 ustawia player.kind zgodnie z rolą bota i nie oznacza statycznego rywala jako human."""
    from bomberman.ai.base import BaseBot
    from bomberman.experiments.scenarios import make_scenario, run_escape
    from bomberman.realtime.obs_rt import OBS_SCALAR_BASE_DIM, OPPONENT_KINDS, extract_observation_v2_discrete

    observed_kinds = []

    class ProbeBot(BaseBot):
        name = "pure_ai"

        def act(self, state, me):
            observed_kinds.append((state.players[0].kind, state.players[1].kind))
            _, sc = extract_observation_v2_discrete(state, me, self.cfg)
            role_slice = sc[OBS_SCALAR_BASE_DIM + 1 : OBS_SCALAR_BASE_DIM + 1 + len(OPPONENT_KINDS)]
            assert float(role_slice.sum()) == 0.0
            return Action.STAY

    state = make_scenario(cfg, seed=3)
    run_escape(state, ProbeBot(cfg), cfg)
    assert observed_kinds and observed_kinds[0] == ("pure_ai", "stay")


def test_weights_gate_seat_for_game_is_balanced():
    from bomberman.realtime.weights_gate import eval_scenario, seat_for_game

    counts = {2: [0, 0], 3: [0, 0, 0], 4: [0, 0, 0, 0]}
    for i in range(48):
        _, n_p = eval_scenario(i)
        counts[n_p][seat_for_game(i, n_p)] += 1
    assert counts[2] == [12, 12]
    assert counts[3] == [4, 4, 4]
    assert counts[4] == [3, 3, 3, 3]


def test_benchmark_pure_ai_covers_all_modes_and_rotates_seats(tmp_path):
    pytest.importorskip("torch")
    from bomberman.experiments.benchmark_pure_ai import run_benchmark
    from bomberman.realtime.nn_ppo import ActorCriticResNetGRU

    w_path = tmp_path / "compat.npz"
    ActorCriticResNetGRU(n_blocks=1).export_numpy_weights(w_path)
    out_json = tmp_path / "bench.json"

    res = run_benchmark(
        n_matches_per_mode=4,
        match_seconds=0.6,
        base_seed=10,
        weights_path=w_path,
        out_path=out_json,
    )
    assert out_json.exists()
    assert res["legacy_mode"] is False
    assert set(res["summary"]) == {
        "random", "randomsafe", "planner", "montecarlo",
        "pure_ai_selfplay", "arena_3p", "arena_4p",
    }
    assert res["summary"]["planner"]["seat_counts"] == [2, 2]
    assert res["summary"]["arena_4p"]["seat_counts"] == [1, 1, 1, 1]
    powerups_by_seat = {0: set(), 1: set()}
    for m in res["matches"]:
        if m["mode"] == "planner":
            powerups_by_seat[m["seat"]].add(m["powerups_enabled"])
    assert powerups_by_seat[0] | powerups_by_seat[1] == {False, True}
    assert any(not m["powerups_enabled"] for m in res["matches"])
    assert any(m["powerups_enabled"] for m in res["matches"])
    boards = {tuple(m["board"]) for m in res["matches"]}
    assert len(boards) >= 4
    assert any(not m["powerups_enabled"] for m in res["matches"])
    assert any(m["powerups_enabled"] for m in res["matches"])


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
    from bomberman.realtime import ai_driver

    monkeypatch.setattr(ai_driver, "DEFAULT_WEIGHTS_PATH", tmp_path / "brak.npz")
    monkeypatch.setattr(ai_driver, "DEFAULT_CHECKPOINT_PATH", tmp_path / "brak.pt")
    monkeypatch.chdir(tmp_path)
    with pytest.raises(FileNotFoundError, match="Brak wag"):
        PureAiBot(load_config())
    (tmp_path / "zle.npz").write_bytes(b"to nie jest npz")
    with pytest.raises(Exception):
        PureAiBot(load_config(), weights_path=tmp_path / "zle.npz")


def test_legacy_weights_rejected_by_default_and_allowed_explicitly(tmp_path):
    """Historyczne wagi (mniejszy wektor wejść lub trening z maską) wymagają jawnego allow_legacy=True."""
    pytest.importorskip("torch")
    from bomberman.ai.registry import make_bot
    from bomberman.realtime.ai_driver import load_pure_ai_policy
    from bomberman.realtime.nn_ppo import ActorCriticResNetGRU

    # 1. Historyczny plik bez metadanych kontraktu i z wymiarami v10a (24 kanały, 59 skalarów)
    raw = tmp_path / "legacy_v10a.npz"
    ActorCriticResNetGRU(in_channels=24, in_scalars=59, n_blocks=1).export_numpy_weights(raw)
    data = dict(np.load(raw))
    for k in ("meta_obs_contract_version", "meta_in_channels", "meta_in_scalars", "meta_trained_with_mask"):
        data.pop(k, None)
    np.savez_compressed(raw, **data)

    with pytest.raises(ValueError, match="niezgodny historyczny format"):
        NumpyRecurrentPolicy.load(raw)
    with pytest.raises(ValueError, match="niezgodny historyczny format"):
        load_pure_ai_policy(raw)
    with pytest.raises(ValueError, match="niezgodny historyczny format"):
        make_bot("pure_ai", load_config(), weights_path=raw)

    pol_legacy = load_pure_ai_policy(raw, allow_legacy=True)
    assert pol_legacy.is_legacy is True
    assert pol_legacy.contract_info["trained_with_mask"] is True
    legacy_bot = make_bot("pure_ai", load_config(), weights_path=raw, allow_legacy=True)
    assert legacy_bot.policy.is_legacy is True
    # Nawet po wpisaniu do cache, późniejsze wywołanie bez allow_legacy=True musi zostać odrzucone
    with pytest.raises(ValueError, match="niezgodny historyczny format"):
        NumpyRecurrentPolicy.load(raw, allow_legacy=False)

    # 2. Plik o pełnych wymiarach 25/92, ale oznaczony jako trenowany z maską
    masked = tmp_path / "masked_25_92.npz"
    ActorCriticResNetGRU(n_blocks=1).export_numpy_weights(masked, trained_with_mask=True)
    with pytest.raises(ValueError, match="maską"):
        NumpyRecurrentPolicy.load(masked)


def test_default_paths_anchored_to_project_root(tmp_path, monkeypatch):
    """Domyślne ścieżki modeli i logów pozostają zakotwiczone w PROJECT_ROOT po zmianie cwd."""
    from bomberman.config import PROJECT_ROOT
    from bomberman.realtime import ai_driver, train_ppo, weights_gate

    monkeypatch.chdir(tmp_path)
    for p in (
        ai_driver.DEFAULT_WEIGHTS_PATH,
        ai_driver.DEFAULT_CHECKPOINT_PATH,
        train_ppo.RUNS_DIR,
        train_ppo.DEFAULT_CONFIG,
        train_ppo.LEDGER_PATH,
        weights_gate.PROD_NPZ,
    ):
        assert p.is_absolute()
        assert PROJECT_ROOT in p.parents


def test_extract_observation_v2_discrete_obstacles_knockback_and_items(policy):
    from bomberman.engine.state import Obstacle
    from bomberman.realtime.obs_rt import OBS_SCALAR_V6, extract_observation_v2_discrete

    cfg = load_config().with_physics(True)
    state = new_game(cfg, seed=1)
    # Ruchoma przeszkoda w położeniu połówkowym (4.5, 3.0) zajmuje (4,3) i (5,3)
    state.obstacles = [Obstacle(0, 4.5, 3.0, 0.5, 0.0)]
    # Gracz 0 w ślizgu po odrzucie w prawo; gracz 1 w ślizgu w dół
    state.players[0].vx, state.players[0].vy = 0.6, 0.0
    state.players[1].vx, state.players[1].vy = 0.0, 0.6
    # Przedmiot z aktywną ochroną przed ogniem
    state.items = [RtItem(0, "bomb_up", 3, 1, protect=0.5)]

    sp, sc = extract_observation_v2_discrete(state, 0, cfg)
    off_x = (15 - state.width) // 2
    off_y = (15 - state.height) // 2
    assert sp[0, off_y + 3, off_x + 4] == 1.0
    assert sp[0, off_y + 3, off_x + 5] == 1.0
    assert sc[9] > 0.0 and sc[11] == 1.0
    assert sc[18 + 7] > 0.0
    assert sp[16, off_y + 1, off_x + 3] == 1.0
    assert sp[24, off_y + 1, off_x + 3] == 1.0
    assert sc[OBS_SCALAR_V6] == 1.0

    bot = PureAiBot(cfg, seed=1, model=policy)
    bot.act(state, 0)
    assert bot.debug.get("out_of_domain") is True
def test_local_and_enemy_windows_center_of_mass_parity(tmp_path):
    """Środek okien lokalnych używa środka masy kanału 2 (spójnie z int(x+0.5)) i daje parytet PyTorch <-> NumPy."""
    torch = pytest.importorskip("torch")
    from bomberman.realtime.nn_ppo import ActorCriticResNetGRU

    torch.manual_seed(123)
    model = ActorCriticResNetGRU(n_blocks=1, gru_dim=32, local_radius=2, enemy_local_radius=2)
    with torch.no_grad():
        torch.nn.init.normal_(model.local_fc.weight, std=0.05)
        torch.nn.init.normal_(model.enemy_local_fc.weight, std=0.05)
    model.eval()
    wpath = tmp_path / "com_parity.npz"
    model.export_numpy_weights(wpath)
    np_pol = NumpyRecurrentPolicy.load(wpath, use_cache=False)

    # Przypadek 1: granica połówkowa x=1.5, y=2.5 (argmax mylił się o 1 kratkę) oraz dryft ułamkowy rywala (1.4 -> 2.8)
    for me_pos, enemy_pos in (((1.5, 2.5), (4.5, 6.5)), ((1.4, 1.4), (2.8, 2.8))):
        game = RtGame(load_realtime_config(), seed=7)
        game.state.players[0].x, game.state.players[0].y = me_pos
        game.state.players[1].x, game.state.players[1].y = enemy_pos
        sp, sc = extract_observation_v2(game, 0)

        gy, gx, has_me = model._me_center(torch.from_numpy(sp).unsqueeze(0))
        assert bool(has_me.item()) is True
        off_x = (15 - game.state.width) // 2
        off_y = (15 - game.state.height) // 2
        assert int(torch.floor(gx + 0.5).item()) == off_x + game.state.players[0].cell[0]
        assert int(torch.floor(gy + 0.5).item()) == off_y + game.state.players[0].cell[1]
        ex = int(torch.floor(gx + torch.tensor(sc[18 + 8], dtype=torch.float32) * 15.0 + 0.5).item())
        ey = int(torch.floor(gy + torch.tensor(sc[18 + 9], dtype=torch.float32) * 15.0 + 0.5).item())
        assert (ex, ey) == (off_x + game.state.players[1].cell[0], off_y + game.state.players[1].cell[1])

        with torch.no_grad():
            t_logits, _, t_h = model.forward_step(
                torch.from_numpy(sp).unsqueeze(0),
                torch.from_numpy(sc).unsqueeze(0),
                model.initial_state(1),
            )
        n_logits, n_h = np_pol.forward_step(sp, sc, np_pol.zero_hidden())
        assert np.allclose(t_logits.squeeze(0).numpy(), n_logits, atol=1e-4)
        assert np.allclose(t_h.squeeze(0).numpy(), n_h, atol=1e-4)

    # Przypadek 2: martwy gracz (pusty kanał 2) — okna lokalne zerowane, parytet zachowany
    game_dead = RtGame(load_realtime_config(), seed=7)
    game_dead.state.players[0].alive = False
    sp_d, sc_d = extract_observation_v2(game_dead, 0)
    with torch.no_grad():
        t_logits, _, _ = model.forward_step(
            torch.from_numpy(sp_d).unsqueeze(0),
            torch.from_numpy(sc_d).unsqueeze(0),
            model.initial_state(1),
        )
    n_logits, _ = np_pol.forward_step(sp_d, sc_d, np_pol.zero_hidden())
    assert np.allclose(t_logits.squeeze(0).numpy(), n_logits, atol=1e-4)
def test_obs_seat_ids_invariant_and_role_dropout_covers_human_and_random():
    """ID miejsca (własny i rywali) jest niezmiennicze dla 2–4p, a role dropout aktywuje 'human' i 'random'."""
    import random
    from bomberman.realtime.obs_rt import (
        OBS_ENEMY_ID_KIND_FEAT,
        OBS_SCALAR_BASE_DIM,
        OBS_SCALAR_DIM,
        OBS_SCALAR_SELF_SEAT,
    )
    from bomberman.realtime.vec_env_rt import _observed_opponent_kind

    cfg = load_realtime_config()
    for n_players in (2, 3, 4):
        game = RtGame(cfg, seed=11, n_players=n_players)
        for pid in range(n_players):
            _, sc = extract_observation_v2(game, pid)
            assert sc.shape == (OBS_SCALAR_DIM,)
            assert sc[OBS_SCALAR_SELF_SEAT] == pytest.approx(pid / 3.0)
            enemies = sorted(p.id for p in game.state.players if p.id != pid)
            for slot, enemy_id in enumerate(enemies):
                role_base = OBS_SCALAR_BASE_DIM + slot * OBS_ENEMY_ID_KIND_FEAT
                assert sc[role_base] == pytest.approx(enemy_id / 3.0)

    rng = random.Random(42)
    seen = {_observed_opponent_kind(rng, "planner") for _ in range(400)}
    assert seen == {"human", "random", "planner"}
