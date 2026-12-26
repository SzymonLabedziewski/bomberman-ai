"""Testy jednostkowe Pure AI V2: silnik, PBRS anty-oscylacja, anti-camping, 2P-4P, trening PPO, parytet PyTorch<->NumPy."""

from __future__ import annotations

import json
from dataclasses import replace

import numpy as np
import pytest

from bomberman.realtime.config import load_realtime_config
from bomberman.realtime.engine import RtGame
from bomberman.realtime.nn_model import NumpyRecurrentPolicy, load_any_numpy_policy
from bomberman.realtime.obs_rt import (
    CANONICAL_H,
    CANONICAL_W,
    OBS_SCALAR_DIM,
    OBS_SPATIAL_CH,
    apply_action,
    compute_aux_threat_targets,
    extract_observation_v2,
    extract_observation_v2_discrete,
)
from bomberman.realtime.rewards_rt import RewardConfig, RewardShaper, placement_reward
from bomberman.realtime.state import RtBomb
from bomberman.realtime.terrain import generate_floor
from bomberman.realtime.vec_env_rt import EnvContext, EnvSlot, collect_demo_game, pfsp_weight
from bomberman.realtime.weights_gate import PROTOCOL, check_and_promote, read_disk_best_score

try:
    import torch
    from bomberman.realtime.nn_ppo import ActorCriticResNetGRU
except ImportError:
    torch = None


def open_cfg(**kw):
    """Konfiguracja bez losowych skrzyń (RtGame dosypuje je także do map z `grid_rows`)."""
    base = load_realtime_config()
    return replace(base, game=replace(base.game, box_density=0.0), **kw)


OPEN_7 = [
    "#######",
    "#A....#",
    "#.#.#.#",
    "#.....#",
    "#.#.#.#",
    "#....B#",
    "#######",
]


def test_engine_fuse_exact_90_steps_and_death_attribution():
    cfg = open_cfg()
    g = RtGame(cfg, seed=1, grid_rows=OPEN_7, floor_rows=["g" * 7] * 7)
    g.press(0, "BOMB")
    g.step()  # krok 1: położenie bomby (fuse po kroku = 1.5 - 1/60)
    death_ev = None
    for step_idx in range(2, 95):
        events = g.step()
        for e in events:
            if e["type"] == "death" and e["player"] == 0:
                death_ev = (step_idx, e)
                break
        if death_ev is not None:
            break
    assert death_ev is not None
    step_idx, ev = death_ev
    assert step_idx == 90, f"Bomba 1.5 s powinna wybuchnąć dokładnie w kroku 90, wybuchła w {step_idx}"
    assert ev["by_self"] is True and ev["by_enemy"] is False and ev["killers"] == [0]


def test_generate_floor_protects_all_four_corners():
    fl = generate_floor("mixed", 11, 11, seed=7, n_players=4)
    w, h = 11, 11
    for sx, sy in ((1, 1), (w - 2, h - 2), (w - 2, 1), (1, h - 2)):
        assert fl[sy * w + sx] == "g", f"Róg ({sx},{sy}) musi być trawą"


def test_legal_action_mask_respects_corner_assist_and_ammo():
    cfg = open_cfg()
    g = RtGame(cfg, seed=1, grid_rows=OPEN_7, floor_rows=["g" * 7] * 7)
    p = g.state.players[0]
    p.x, p.y = 1.3, 1.0  # w granicach corner_tol=0.4 przed filarem (2,2) -> DOWN legalne
    mask = g.legal_action_mask(0)
    assert mask[2] is True, "Maska nie może blokować skrętu wspomaganego przez corner_tol"
    assert mask[5] is True, "BOMB legalne na starcie"
    assert mask[6] is False, "THROW nielegalne bez power-upu"

    g.press(0, "BOMB")
    g.step()
    assert g.legal_action_mask(0)[5] is False


def test_pbrs_oscillation_cycle_never_positive():
    """Cykl safe -> danger -> safe musi mieć niedodatni zdyskontowany zwrot (zero eksploitu)."""
    cfg = open_cfg()
    g = RtGame(cfg, seed=1, grid_rows=OPEN_7, floor_rows=["g" * 7] * 7)
    g.state.bombs.append(RtBomb(0, 1, 3.0, 1.0, fuse=1.0, radius=2))
    g.state.players[0].x, g.state.players[0].y = 1.0, 2.0

    rcfg = RewardConfig(step_time_penalty=0.0, idle_penalty=0.0, osc_penalty=0.0)
    shaper = RewardShaper(rcfg)
    shaper.reset(g, progress=0.0)

    g.state.players[0].x, g.state.players[0].y = 1.0, 1.0
    r1, _ = shaper.compute(g, {0: 1, 1: 0}, [], progress=0.0)

    g.state.players[0].x, g.state.players[0].y = 1.0, 2.0
    r2, _ = shaper.compute(g, {0: 2, 1: 0}, [], progress=0.0)

    disc_sum = r1[0] + rcfg.gamma * r2[0]
    assert r1[0] < 0.0
    assert disc_sum <= 1e-6, f"PBRS cykl nie może dawać dodatniego zysku: {disc_sum}"


def test_passive_win_and_draw_hierarchy():
    """Wygrana bierna (0 bomb) daje <= 0, a remis jest gorszy niż śmierć od wroga."""
    rcfg = RewardConfig()
    assert rcfg.win_passive <= 0.0
    assert rcfg.draw_timeout < rcfg.loss_enemy
    assert rcfg.win_active > 0.0

    cfg = open_cfg()
    g = RtGame(cfg, seed=1, grid_rows=OPEN_7, floor_rows=["g" * 7] * 7)
    shaper = RewardShaper(rcfg)
    shaper.reset(g, progress=0.5)
    g.state.players[1].alive = False
    g.state.done = True
    g.state.winner = 0
    g.state.steps = 10
    ev = [{"type": "death", "player": 1, "x": 5, "y": 5, "by_self": True, "by_enemy": False, "killers": [1]}]
    rews, _ = shaper.compute(g, {0: 0, 1: 0}, ev, progress=0.5)
    assert rews[0] <= 0.0, f"Bierna wygrana nie może być dodatnia: {rews[0]}"


def test_multiplayer_placement_rewards_monotonic():
    rcfg = RewardConfig()
    for n in (2, 3, 4):
        vals = [placement_reward(rank, n, rcfg) for rank in range(1, n + 1)]
        assert vals == sorted(vals, reverse=True)
        assert vals[0] == pytest.approx(rcfg.win_active)
        assert vals[-1] == pytest.approx(rcfg.loss_enemy)


def test_obs_v2_shapes_and_chain_aux_targets():
    cfg = open_cfg()
    g = RtGame(cfg, seed=1, grid_rows=OPEN_7, floor_rows=["g" * 7] * 7)
    g.state.bombs.append(RtBomb(0, 0, 1.0, 1.0, fuse=0.1, radius=2))
    g.state.bombs.append(RtBomb(1, 1, 3.0, 1.0, fuse=1.4, radius=2))

    sp, sc, mk = extract_observation_v2(g, 0)
    assert sp.shape == (OBS_SPATIAL_CH, CANONICAL_H, CANONICAL_W)
    assert sc.shape == (OBS_SCALAR_DIM,)
    assert mk.shape == (7,) and mk.dtype == np.bool_

    aux = compute_aux_threat_targets(g)
    off_x = (CANONICAL_W - 7) // 2
    off_y = (CANONICAL_H - 7) // 2
    assert aux[0, off_y + 1, off_x + 5] == 1.0
    assert aux[1, off_y + 1, off_x + 5] > 0.85


@pytest.mark.skipif(torch is None, reason="Brak PyTorch")
def test_actor_critic_resnet_gru_numpy_parity_sequence(tmp_path):
    """Parytet PyTorch <-> NumPy na 10-krokowej sekwencji z GRU i maskowaniem akcji."""
    torch.manual_seed(123)
    model = ActorCriticResNetGRU(n_blocks=2, gru_dim=128)
    model.eval()
    npz_path = tmp_path / "ppo_v2.npz"
    model.export_numpy_weights(npz_path)

    np_pol = load_any_numpy_policy(npz_path, use_cache=False)
    assert isinstance(np_pol, NumpyRecurrentPolicy)

    rng = np.random.default_rng(7)
    h_pt = model.initial_state(1)
    h_np = np_pol.zero_hidden()

    for _ in range(10):
        sp = rng.standard_normal((OBS_SPATIAL_CH, CANONICAL_H, CANONICAL_W)).astype(np.float32)
        sc = rng.standard_normal((OBS_SCALAR_DIM,)).astype(np.float32)
        mask = np.array([True, True, False, True, False, True, False], dtype=np.bool_)

        with torch.no_grad():
            lg_pt, _, h_pt, _ = model.forward_step(
                torch.from_numpy(sp).unsqueeze(0),
                torch.from_numpy(sc).unsqueeze(0),
                h_pt,
            )
            masked_pt = model.mask_logits(lg_pt, torch.from_numpy(mask).unsqueeze(0)).numpy().ravel()
            act_pt = int(np.argmax(masked_pt))

        act_np, h_np, masked_np = np_pol.act(sp, sc, h_np, mask, deterministic=True)
        valid_diff = float(np.max(np.abs(masked_pt[mask] - masked_np[mask])))
        assert valid_diff < 1e-4, f"Rozjazd PyTorch vs NumPy: {valid_diff}"
        assert act_pt == act_np


def make_game(**kw):
    return RtGame(open_cfg(**kw), seed=1, grid_rows=OPEN_7, floor_rows=["g" * 7] * 7)


def test_mask_lets_thrower_turn_towards_wall():
    """Rzut leci w stronę p.face i przelatuje nad ścianą, więc obrót ku ścianie nie może być zablokowany."""
    g = make_game()
    p = g.state.players[0]
    p.face = (1, 0)
    p.y = 0.9   # hitbox 0,8 styka się ze ścianą (ze środka pola zostaje 0,1 pola luzu)
    assert g.legal_action_mask(0)[1] is False
    p.stats.can_throw = 1
    assert g.legal_action_mask(0)[1] is True
    g.set_dirs(0, [(0, -1)])
    g.step()
    assert p.face == (0, -1) and g.legal_action_mask(0)[1] is False


def test_mask_matches_engine_effect():
    """Każda legalna akcja ma skutek w silniku, a nielegalne BOMB/THROW nie mają żadnego."""
    import copy
    import random
    rng = random.Random(3)
    cfg = replace(load_realtime_config(), powerups=True)
    for seed in range(4):
        g = RtGame(cfg, seed=seed)
        for p in g.state.players:
            p.stats.can_throw, p.stats.max_bombs = 1, 2
        for _ in range(60):
            if g.done:
                break
            for pid, p in enumerate(g.state.players):
                mask = g.legal_action_mask(pid)
                for a in (5, 6):
                    sim = copy.deepcopy(g)
                    sim.controls[pid].bombs, sim.controls[pid].throws = [], []
                    sim.press(pid, "BOMB" if a == 5 else "THROW")
                    kinds = {(e["type"], e.get("player")) for e in sim.step()}
                    assert (("bomb" if a == 5 else "throw", pid) in kinds) == mask[a]
                a = rng.choice([i for i in range(7) if mask[i]])
                apply_action(g, pid, a)
            for _ in range(4):
                g.step()


def test_bomb_in_flight_keeps_ticking_for_bots():
    from bomberman.realtime.bots import discrete_state
    g = make_game()
    g.state.bombs.append(RtBomb(0, 0, 2.0, 1.0, fuse=0.95, radius=2, flight=(1.0, 1.0, 3.0, 1.0, 0.0, 0.35)))
    assert discrete_state(g).bombs[0].timer == 3


def test_obs_discrete_state_matches_realtime_map():
    from bomberman.engine.board import new_game
    cfg = load_realtime_config().game
    s = new_game(cfg, 5)
    sp, sc, mk = extract_observation_v2_discrete(s, 0, cfg)
    assert sp.shape == (OBS_SPATIAL_CH, CANONICAL_H, CANONICAL_W) and np.isfinite(sp).all() and np.isfinite(sc).all()
    assert mk[0] and mk[5] and not mk[6]
    assert sp[1].sum() == sum(v == 2 for v in s.grid)


def test_pfsp_unknown_opponent_not_starved():
    assert pfsp_weight(0, 0) > pfsp_weight(50, 5)
    assert pfsp_weight(50, 45) > pfsp_weight(0, 0)


@pytest.mark.parametrize("mirror", [False, True])
def test_env_slot_runs_episode(tmp_path, mirror):
    slot = EnvSlot(7, 4, tmp_path, RewardConfig(), mirror)
    ctx = EnvContext(progress=0.6)
    slot.reset(ctx)
    rng = np.random.default_rng(0)
    for _ in range(3000):
        acts = [rng.choice(np.flatnonzero(extract_observation_v2(slot.game, s)[2])) for s in slot.seats]
        rews, done, info, threat = slot.step(np.asarray(acts), ctx)
        assert len(rews) == slot.n_agents and np.isfinite(rews).all() and threat.shape == (2, 15, 15)
        if done:
            assert info["kind"] and info["len"] > 0
            if mirror:
                assert slot.game.done
            return
    pytest.fail("epizod się nie skończył")


def test_demo_game_shapes_and_weights():
    eps = collect_demo_game((11, 4, RewardConfig()))
    assert len(eps) >= 2
    for e in eps:
        n = len(e["act"])
        assert all(len(v) == n for v in e.values()) and n > 0
        assert e["mask"][np.arange(n), e["act"]].all()
        assert np.isfinite(e["ret"]).all()


def _metrics(**kw):
    base = {"protocol": PROTOCOL, "bombs_per_game": 4.0, "active_wr_randomsafe": 0.6, "self_kill_rate": 0.1,
            "val_score": 0.3}
    return {**base, **kw}


def test_gate_promotes_only_better_active_models(tmp_path):
    cand_npz, cand_pt = tmp_path / "c.npz", tmp_path / "c.pt"
    cand_npz.write_bytes(b"new")
    cand_pt.write_bytes(b"new")
    prod = {"prod_pt": tmp_path / "p.pt", "prod_npz": tmp_path / "p.npz", "prod_meta": tmp_path / "p.json"}
    prod["prod_npz"].write_bytes(b"old")
    prod["prod_meta"].write_text(json.dumps({"val_score": 0.9}))   # stary protokół: nieporównywalny
    assert read_disk_best_score(prod["prod_meta"]) == -1.0
    assert not check_and_promote(cand_pt, cand_npz, 10, _metrics(), **prod)[0]
    assert not check_and_promote(cand_pt, cand_npz, 10**6, _metrics(bombs_per_game=0.2), **prod)[0]
    assert prod["prod_npz"].read_bytes() == b"old"
    assert check_and_promote(cand_pt, cand_npz, 10**6, _metrics(), **prod)[0]
    assert prod["prod_npz"].read_bytes() == b"new"
    assert [p.read_bytes() for p in tmp_path.glob("backup_promotions/*/p.npz")] == [b"old"]
    assert not check_and_promote(cand_pt, cand_npz, 10**6, _metrics(val_score=0.29), **prod)[0]


@pytest.mark.skipif(torch is None, reason="Brak PyTorch")
def test_gae_stops_at_episode_boundary():
    from bomberman.realtime.train_ppo import compute_gae
    rew = torch.tensor([[1.0], [2.0], [4.0]])
    val = torch.zeros(3, 1)
    starts = torch.tensor([[False], [False], [True]])   # epizod skończył się po kroku 1
    adv, _ = compute_gae(rew, val, starts, torch.tensor([10.0]), torch.tensor([False]), 0.5, 1.0)
    assert adv[:, 0].tolist() == pytest.approx([1 + 0.5 * 2, 2.0, 4 + 0.5 * 10])


@pytest.mark.skipif(torch is None, reason="Brak PyTorch")
def test_chunked_sequence_equals_rollout():
    """Logity z kawałków BPTT muszą być takie same jak podczas zbierania (ten sam stan GRU i resety)."""
    from bomberman.realtime.train_ppo import to_chunks
    torch.manual_seed(0)
    m = ActorCriticResNetGRU().eval()
    t_len, n, seq = 8, 3, 4
    sp = torch.randn(t_len, n, OBS_SPATIAL_CH, CANONICAL_H, CANONICAL_W)
    sc = torch.randn(t_len, n, OBS_SCALAR_DIM)
    start = torch.rand(t_len, n) < 0.3
    h, hs, out = m.initial_state(n), [], []
    with torch.no_grad():
        for t in range(t_len):
            if t % seq == 0:
                hs.append(h)
            lg, _, h, _ = m.forward_step(sp[t], sc[t], h * (~start[t]).float().unsqueeze(-1))
            out.append(lg)
        lg2, _, _, _ = m.forward_sequence(to_chunks(sp, seq), to_chunks(sc, seq), to_chunks(start, seq),
                                          torch.stack(hs).reshape(-1, m.gru_dim))
    assert torch.allclose(lg2, to_chunks(torch.stack(out), seq), atol=1e-5)


@pytest.mark.skipif(torch is None, reason="Brak PyTorch")
def test_pure_ai_bot_and_driver_use_v2_weights(tmp_path):
    from bomberman.engine.board import new_game
    from bomberman.engine.state import Action
    from bomberman.realtime.ai_driver import PureAiBot, RtPureAiDriver
    m = ActorCriticResNetGRU()
    with torch.no_grad():
        m.actor.bias[5] = 5.0   # wymuszona preferencja BOMB
    path = tmp_path / "v2.npz"
    m.export_numpy_weights(path)
    cfg = load_realtime_config()
    bot = PureAiBot(cfg.game, weights_path=path)
    assert bot.act(new_game(cfg.game, 1), 0) == Action.BOMB
    g = RtGame(cfg, seed=1)
    drv = RtPureAiDriver(0, policy=bot.policy)
    assert drv.frame_skip == 4
    drv.update(g)
    assert any(e["type"] == "bomb" and e["player"] == 0 for e in g.step())


@pytest.mark.skipif(torch is None, reason="Brak PyTorch")
def test_ppo_config_file_is_valid():
    from bomberman.realtime.train_ppo import DEFAULT_CONFIG, load_ppo_config
    cfg = load_ppo_config(DEFAULT_CONFIG)
    assert cfg.rollout_steps % cfg.seq_len == 0


def test_sliding_bomb_never_moves_backwards_before_bounce():
    """Bomba tuż przed przeszkodą nie może zostać cofnięta do środka pola (audyt A9)."""
    for x in (2.1, 2.3, 2.45):
        g = make_game()
        g.state.players[1].x = 3.0   # gracz blokuje pole przed bombą
        g.state.players[1].y = 1.0
        b = RtBomb(0, 0, x, 1.0, fuse=1.4, radius=2, vx=5.0)
        g.state.bombs.append(b)
        g._slide(b, g.cfg.dt)
        assert b.x >= x or b.vx == 0.0   # zatrzymana bomba wyrównuje się do środka pola


@pytest.mark.skipif(torch is None, reason="Brak PyTorch")
def test_demo_buffer_and_streams_keep_episode_order():
    from bomberman.realtime.train_ppo import DemoBuffer, pack_streams
    buf = DemoBuffer(9)
    for i, n in enumerate((2, 3, 4)):
        buf.append({"sp": np.full((n, 2), i, np.float16), "act": np.arange(n)})
    buf.append({"sp": np.zeros((1, 2), np.float16), "act": np.arange(1)})   # brak miejsca: pominięty
    assert buf.size == 9 and buf.lengths == [2, 3, 4]
    idx, starts = pack_streams(list(zip(buf.offsets, buf.lengths)), 1, np.random.default_rng(0))
    acts = buf.arrays["act"][idx[:, 0]]
    assert sorted(idx[:, 0].tolist()) == list(range(9))
    assert (starts[:, 0] == (acts == 0)).all()          # każdy start epizodu to jego krok 0
    assert (np.diff(acts)[~starts[1:, 0]] == 1).all()   # wewnątrz epizodu klatki idą po kolei


@pytest.mark.skipif(torch is None, reason="Brak PyTorch")
def test_dagger_game_labels_and_leaves_controls(tmp_path):
    from bomberman.realtime.bots import BotDriver
    from bomberman.realtime.vec_env_rt import collect_dagger_game, make_sparring_bot, teacher_label
    path = tmp_path / "s.npz"
    ActorCriticResNetGRU().export_numpy_weights(path)
    for beta in (0.0, 1.0):
        ep, info = collect_dagger_game((5, 4, RewardConfig(), str(path), beta))
        n = len(ep["act"])
        assert n > 0 and all(len(v) == n for v in ep.values())
        assert ep["mask"][np.arange(n), ep["act"]].all() and np.isfinite(ep["ret"]).all()
        assert info["seconds"] > 0
    g = make_game()
    g.set_dirs(0, [(1, 0)])
    g.press(0, "BOMB")
    before = (list(g.controls[0].dirs), list(g.controls[0].bombs), g.controls[0].stop_at)
    assert 0 <= teacher_label(BotDriver(make_sparring_bot("planner", g.cfg, 1), 0, g, sync=True), g, 0) <= 6
    assert (g.controls[0].dirs, g.controls[0].bombs, g.controls[0].stop_at) == before


@pytest.mark.skipif(torch is None, reason="Brak PyTorch")
def test_imitation_warmstart_smoke(tmp_path):
    """Cała ścieżka BC + DAgger na minimalnych danych: działa i zmienia wagi."""
    from bomberman.realtime.train_ppo import PPOConfig, imitation_warmstart
    torch.manual_seed(0)
    m = ActorCriticResNetGRU(n_blocks=1, c_hid=8, gru_dim=16)
    before = m.actor.weight.detach().clone()
    cfg = PPOConfig(num_workers=2, bc_steps=300, bc_epochs=1, dagger_rounds=1, dagger_steps=100, dagger_epochs=1)
    imitation_warmstart(m, cfg, RewardConfig(), torch.device("cpu"), tmp_path)
    assert not torch.equal(before, m.actor.weight) and torch.isfinite(m.actor.weight).all()


def test_risky_bombs_do_not_pay():
    """Bomba z 7% ryzykiem samobójstwa nie może się opłacać samymi premiami (tak utknął bieg v3)."""
    c = RewardConfig()
    alive = c.step_time_penalty / (1.0 - c.gamma)          # życie bez rozstrzygnięcia
    loss = alive - (c.loss_enemy + c.self_kill_extra)      # strata na samobójstwie
    assert loss > 1.2
    assert 0.07 * loss > c.box_reward
    assert 0.07 * loss > c.bomb_threat_reward


def test_all_board_sizes_and_floors_from_start():
    import random
    from bomberman.realtime.vec_env_rt import sample_match_config
    cfgs = [sample_match_config(random.Random(i), 0.0) for i in range(200)]
    assert {c.game.width for c in cfgs} == {7, 9, 11, 13, 15}
    assert {c.floor for c in cfgs} == {"grass", "ice", "sand", "mixed"}


def test_env_slot_teacher_labels_are_legal(tmp_path):
    ctx = EnvContext(progress=0.0, imitate=True)
    for mirror in (False, True):
        slot = EnvSlot(3, 4, tmp_path, RewardConfig(), mirror)
        slot.reset(ctx)
        for _ in range(60):
            labs = slot.labels(ctx)
            assert len(labs) == slot.n_agents
            for s, a in zip(slot.seats, labs):
                assert a == -1 or slot.game.legal_action_mask(s)[a]
            if slot.step(np.asarray([max(0, a) for a in labs]), ctx)[1]:
                break
        assert slot.labels(EnvContext()) == [-1] * slot.n_agents


@pytest.mark.skipif(torch is None, reason="Brak PyTorch")
def test_imitation_schedule_and_loss():
    from bomberman.realtime.train_ppo import PPOConfig, imitation_loss, imitation_weight
    cfg = PPOConfig(imitation_only_steps=10, imitation_decay_steps=20, imitation_coef=0.5, imitation_coef_end=0.1)
    assert imitation_weight(cfg, 0) == (1.0, False)
    assert imitation_weight(cfg, 10) == (0.5, True)
    assert imitation_weight(cfg, 15)[0] == pytest.approx(0.3)
    assert imitation_weight(cfg, 99)[0] == pytest.approx(0.1)
    logits = torch.tensor([[9.0, 0.0, 0.0], [0.0, 9.0, 0.0]])
    danger = torch.tensor([True, False])
    ce, acc, acc_d = imitation_loss(logits, torch.tensor([0, -1]), danger, 3.0)
    assert float(ce) < 0.01 and float(acc) == 1.0 and float(acc_d) == 1.0
    assert float(imitation_loss(logits, torch.tensor([-1, -1]), danger, 3.0)[0]) == 0.0
    ce, acc, acc_d = imitation_loss(logits, torch.tensor([1, 1]), danger, 3.0)   # błąd w zagrożeniu, trafienie poza nim
    assert float(acc) == 0.5 and float(acc_d) == 0.0 and float(ce) == pytest.approx(9.0 * 3 / 4, abs=0.01)


@pytest.mark.skipif(torch is None, reason="Brak PyTorch")
def test_training_loop_new_run_from_weights_and_resume(tmp_path, monkeypatch):
    """Pętla na kilkuset krokach: start z cudzych wag zeruje liczniki, obie fazy działają, wznowienie kontynuuje."""
    import bomberman.realtime.train_ppo as tp
    metrics = {"protocol": PROTOCOL, "total_games": 1, "val_score": -0.5, "bombs_per_game": 0.0,
               "active_wr_randomsafe": 0.0, "self_kill_rate": 0.0}
    monkeypatch.setattr(tp, "RUNS_DIR", tmp_path / "runs")
    monkeypatch.setattr(tp, "LEDGER_PATH", tmp_path / "ledger.json")
    monkeypatch.setattr(tp, "run_heldout_eval", lambda *a, **k: dict(metrics))
    src = tmp_path / "obcy" / "best.pt"
    ActorCriticResNetGRU(local_radius=0).save_checkpoint(src, meta={"global_steps": 999_999, "best_score": 0.9})
    cfg = tp.PPOConfig(total_steps=192, num_workers=1, envs_per_worker=2, mirror_per_worker=1, rollout_steps=32,
                       ppo_epochs=1, imitation_only_steps=96, imitation_decay_steps=192, device="cpu",
                       run_id="nowy", resume=str(src))
    res = tp.train_ppo(cfg)
    assert res["status"] == "done" and res["steps"] == 192 and res["best_val_score"] == -0.5
    latest = tmp_path / "runs" / "nowy" / "latest.pt"
    res2 = tp.train_ppo(replace(cfg, run_id="", resume=str(latest), total_steps=288))
    assert res2["steps"] == 288 and res2["steps_this_run"] == 96


@pytest.mark.skipif(torch is None, reason="Brak PyTorch")
def test_local_branch_upgrade_parity_and_translation(tmp_path):
    torch.manual_seed(1)
    old = ActorCriticResNetGRU(local_radius=0).eval()
    new = old.with_local_branch().eval()
    g = make_game()
    g.state.bombs.append(RtBomb(0, 1, 3.0, 1.0, fuse=0.7, radius=2))
    sp, sc, mask = extract_observation_v2(g, 0)
    tsp, tsc = torch.from_numpy(sp)[None], torch.from_numpy(sc)[None]
    h = old.initial_state(1)
    with torch.no_grad():
        assert torch.equal(old.forward_step(tsp, tsc, h)[0], new.forward_step(tsp, tsc, h)[0])   # te same decyzje
        torch.nn.init.normal_(new.local_fc.weight, std=0.05)
        # ta sama okolica w innym miejscu planszy daje to samo okno
        moved = torch.zeros_like(tsp)
        moved[:, 0] = 1.0
        moved[:, :, 2:, 1:] = tsp[:, :, :-2, :-1]
        a = new._local_window(tsp, new.encode_frame(tsp, tsc)[1])
        b = new._local_window(moved, new.encode_frame(moved, tsc)[1])
        diff = (a - b).abs().reshape(-1, 7, 7).amax(0)
        # Pole recepcyjne to +-5 pól. Tam, gdzie w obu ujęciach mieści się w mapie, cechy muszą być identyczne;
        # bliżej krawędzi sploty widzą dopełnienie zerami zamiast ścian.
        assert float(diff[3:6, 3:7].max()) < 1e-5 and float(a.abs().max()) > 0.2
        # zgodność PyTorch i NumPy, także przy krawędzi mapy
        for name, model in (("old", old), ("new", new)):
            model.export_numpy_weights(tmp_path / f"{name}.npz")
            pol = load_any_numpy_policy(tmp_path / f"{name}.npz")
            for cell in ((0, 0), (14, 14), (4, 9)):
                x = sp.copy()
                x[2] = 0.0
                x[2][cell] = 1.0
                ref = model.forward_step(torch.from_numpy(x)[None], tsc, h)[0][0].numpy()
                assert np.allclose(pol.forward_step(x, sc, pol.zero_hidden())[0], ref, atol=1e-4)
    old.save_checkpoint(tmp_path / "o.pt")
    assert ActorCriticResNetGRU.load_checkpoint(tmp_path / "o.pt")[0].local_radius == 0


@pytest.mark.skipif(torch is None, reason="Brak PyTorch")
def test_in_threat_matches_player_cell():
    from bomberman.realtime.train_ppo import in_threat
    g = make_game()
    sp = torch.from_numpy(extract_observation_v2(g, 0)[0])
    assert not bool(in_threat(sp, torch.from_numpy(compute_aux_threat_targets(g))))
    g.state.bombs.append(RtBomb(0, 0, 1.0, 1.0, fuse=1.0, radius=2))
    assert bool(in_threat(sp, torch.from_numpy(compute_aux_threat_targets(g))))
