"""Testy regresyjne dla znalezisk audytu gałęzi 5 (Pure AI: PPO, sieć, obserwacje, bramka)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest

from bomberman.realtime.ai_driver import RtPureAiDriver, load_pure_ai_policy
from bomberman.realtime.config import load_realtime_config
from bomberman.realtime.engine import RtGame
from bomberman.realtime.nn_model import NumpyRecurrentPolicy
from bomberman.realtime.obs_rt import extract_observation_v2
from bomberman.realtime.state import RtBomb
from bomberman.realtime.weights_gate import eval_scenario, run_heldout_eval, seat_for_game, summarize_games


def test_f01_pt_checkpoint_preserves_mask_and_contract_and_blocks_resume(tmp_path):
    pytest.importorskip("torch")
    from bomberman.realtime.nn_ppo import ActorCriticResNetGRU
    from bomberman.realtime.train_ppo import PPOConfig, train_ppo

    model = ActorCriticResNetGRU(n_blocks=1, gru_dim=16)
    model.config["trained_with_mask"] = True
    model.config["obs_contract_version"] = 2
    pt_path = tmp_path / "masked_v2.pt"
    model.save_checkpoint(pt_path)

    loaded, _, _ = ActorCriticResNetGRU.load_checkpoint(pt_path)
    assert loaded.config["trained_with_mask"] is True
    assert loaded.config["obs_contract_version"] == 2
    with pytest.raises(ValueError, match="niezgodny historyczny format"):
        load_pure_ai_policy(pt_path, allow_legacy=False)
    pol_legacy = load_pure_ai_policy(pt_path, allow_legacy=True)
    assert pol_legacy.is_legacy and pol_legacy.contract_info["trained_with_mask"] is True

    cfg = PPOConfig(
        total_steps=4, num_workers=1, envs_per_worker=1, mirror_per_worker=0,
        rollout_steps=4, seq_len=4, ppo_epochs=1, minibatch_chunks=1,
        n_blocks=1, gru_dim=16, device="cpu", resume=str(pt_path),
    )
    with pytest.raises(ValueError, match="kontraktu|maską"):
        train_ppo(cfg)


def test_f02_f04_obs_bomb_half_boundary_and_channel24_spawn():
    cfg = load_realtime_config().with_match_overrides(
        {"powerups": {"enabled": True, "rate": 1.0, "kinds": ["bomb_up"]}}
    )
    game = RtGame(cfg, seed=1)
    bomb = RtBomb(id=99, owner=1, x=1.5, y=1.0, fuse=1.0, radius=2, vx=6.0)
    game.state.bombs.append(bomb)
    sp, _ = extract_observation_v2(game, 0)
    ox, oy = (15 - game.state.width) // 2, (15 - game.state.height) // 2
    assert bomb.cell == (2, 1) and sp[6, oy + 1, ox + 2] == 1.0

    rows = ["#####", "#A+.#", "#...#", "#..B#", "#####"]
    g2 = RtGame(cfg, seed=1, grid_rows=rows, floor_rows=["ggggg"] * 5)
    g2.state.bombs.append(RtBomb(0, 1, 3.0, 1.0, fuse=0.01, radius=1))
    g2.step()
    assert g2.state.items and g2.state.items[0].spawn_step == g2.state.steps
    assert float(extract_observation_v2(g2, 0)[0][24].sum()) > 0.0


def test_f03_f16_forward_sequence_fused_and_dones_parity():
    torch = pytest.importorskip("torch")
    from torch.distributions import Categorical
    from bomberman.realtime.nn_ppo import ActorCriticResNetGRU

    torch.manual_seed(0)
    m = ActorCriticResNetGRU(n_blocks=2, gru_dim=32, local_radius=3, enemy_local_radius=2).eval()
    sp = torch.zeros(6, 4, 25, 15, 15); sp[:, :, 2, 7, 7] = 1.0
    sc = torch.zeros(6, 4, 93); sc[:, :, 18] = 1.0; sc[:, :, 26] = 0.2
    h0 = m.initial_state(4)
    dones_none = torch.zeros(6, 4, dtype=torch.bool)
    lg_f, vl_f, h_f = m.forward_sequence(sp, sc, dones_none, h0, amp=False, has_dones=False)
    h = h0.clone()
    for t in range(6):
        lg, vl, h = m.forward_step(sp[t], sc[t], h, amp=False)
        assert torch.allclose(lg_f[t], lg, atol=1e-5) and torch.allclose(vl_f[t], vl, atol=1e-5)
    assert torch.allclose(h_f, h, atol=1e-5)

    dones_mix = torch.zeros(6, 4, dtype=torch.bool); dones_mix[3, 1] = True
    lg_m, vl_m, h_m = m.forward_sequence(sp, sc, dones_mix, h0, amp=False, has_dones=True)
    h = h0.clone()
    for t in range(6):
        h = h * (~dones_mix[t]).float().unsqueeze(-1)
        lg, vl, h = m.forward_step(sp[t], sc[t], h, amp=False)
        assert torch.allclose(lg_m[t], lg, atol=1e-5) and torch.allclose(vl_m[t], vl, atol=1e-5)
    assert torch.allclose(h_m, h, atol=1e-5)

    act, logp_step, _, _ = m.act_batch(sp[0], sc[0], h0, amp=False)
    assert (Categorical(logits=lg_f[:1]).log_prob(act.unsqueeze(0)).squeeze(0) - logp_step).abs().max().detach().item() < 1e-5


def test_f05_f06_concurrent_export_frame_skip_and_handle_close(tmp_path):
    pytest.importorskip("torch")
    from bomberman.realtime.nn_ppo import ActorCriticResNetGRU

    model = ActorCriticResNetGRU(n_blocks=1, gru_dim=16)
    out = tmp_path / "shared.npz"
    with ThreadPoolExecutor(max_workers=8) as pool:
        for f in [pool.submit(model.export_numpy_weights, out, frame_skip=5) for _ in range(10)]:
            f.result()
    pol = NumpyRecurrentPolicy.load(out, use_cache=False)
    assert pol.frame_skip == 5 and RtPureAiDriver(pid=0, policy=pol).frame_skip == 5

    bad = tmp_path / "bad.npz"
    np.savez(bad, **{"conv1.weight": np.zeros(3)})
    with pytest.raises(ValueError):
        NumpyRecurrentPolicy.load(bad)
    bad.unlink()
    assert not bad.exists()


def test_f07_f11_rollback_resets_gru_and_no_double_eval(tmp_path, monkeypatch):
    pytest.importorskip("torch")
    from bomberman.realtime import train_ppo

    resets, h_norms, eval_calls = [], [], []
    class _FakeEnv:
        n_agents = 1
        views = {"sp": np.zeros((1, 25, 15, 15), np.float32), "sc": np.zeros((1, 93), np.float32),
                 "rew": np.zeros(1, np.float32), "done": np.zeros(1, np.bool_)}
        def __init__(self, *a, **k): pass
        def set_context(self, ctx): pass
        def reset(self): resets.append(1)
        def step(self, act): return []
        def close(self): pass

    scores = iter([0.50, 0.50, 0.10, 0.10, 0.10, 0.50])
    monkeypatch.setattr(train_ppo, "VecRealtimeEnv", _FakeEnv)
    monkeypatch.setattr(train_ppo, "RUNS_DIR", tmp_path)
    monkeypatch.setattr(train_ppo, "LEDGER_PATH", tmp_path / "ledger.json")
    monkeypatch.setattr(train_ppo, "run_heldout_eval",
                        lambda *a, **k: eval_calls.append(1) or {"total_games": 1, "val_score": next(scores, 0.50)})
    orig_act = train_ppo.ActorCriticResNetGRU.act_batch
    def spy_act(self, sp, sc, h, **k):
        h_norms.append(float(h.abs().max()))
        a, lp, v, hn = orig_act(self, sp, sc, h, **k)
        return a, lp, v, hn + 1.0
    monkeypatch.setattr(train_ppo.ActorCriticResNetGRU, "act_batch", spy_act)

    cfg = train_ppo.PPOConfig(
        total_steps=20, num_workers=1, envs_per_worker=1, mirror_per_worker=0,
        rollout_steps=4, seq_len=4, ppo_epochs=1, minibatch_chunks=1,
        n_blocks=1, gru_dim=16, eval_every_steps=4, ckpt_every_steps=100,
        eval_screen_games=1, eval_confirm_games=1, device="cpu", run_id="rb_test",
    )
    train_ppo.train_ppo(cfg)
    assert len(resets) == 2 and h_norms[16] == 0.0 and len(eval_calls) == 7


def test_f08_f09_f10_f12_pfsp_val_score_and_balanced_eval(tmp_path):
    pytest.importorskip("torch")
    from bomberman.realtime.nn_ppo import ActorCriticResNetGRU
    from bomberman.realtime.rewards_rt import RewardConfig
    from bomberman.realtime.train_ppo import load_ppo_config
    from bomberman.realtime.vec_env_rt import EnvContext, EnvSlot

    ActorCriticResNetGRU(n_blocks=1, gru_dim=16).export_numpy_weights(tmp_path / "ckpt_0000000000.npz")
    slot = EnvSlot(seed=1, frame_skip=4, league_dir=tmp_path, reward_cfg=RewardConfig(), mirror=False)
    for _ in range(30):
        slot.reset(EnvContext(league_prob=1.0))
        if len(slot.game.state.players) >= 3:
            assert len(slot.opp_ckpts) == len(set(slot.opp_ckpts))
            break

    slot.reset(EnvContext(league_prob=0.0))
    for pl in slot.game.state.players:
        pl.alive = False
    slot.game.state.done, slot.game.state.winner = True, -1
    _, done, info = slot.step(np.array([0], dtype=np.int64))
    assert done and info is not None and info["draw"] == 0

    solo = [{"opponent": "planner", "won": False, "active_win": False, "draw": False,
             "self_kill": True, "bombs": 1, "survival_s": 5.0, "decision_ms": 1.0, "slices": {}}]
    mut = [{**solo[0], "draw": True}]
    assert summarize_games(mut)["val_score"] == summarize_games(solo)["val_score"] == -0.5

    cfg = load_ppo_config("configs/train_ppo_rt.json")
    for n_g in (cfg.eval_screen_games, cfg.eval_confirm_games):
        counts = {2: [0, 0], 3: [0, 0, 0], 4: [0, 0, 0, 0]}
        for i in range(n_g):
            _, n_p = eval_scenario(i)
            counts[n_p][seat_for_game(i, n_p)] += 1
        assert all(max(c) - min(c) == 0 for c in counts.values())

    with pytest.raises(ValueError, match="kolidują"):
        run_heldout_eval("randomsafe", games_per_opp=325, base_seed=990_000, workers=1)


def test_f15_f17_chunk_view_and_numpy_thread_safety(tmp_path):
    torch = pytest.importorskip("torch")
    from bomberman.realtime.nn_ppo import ActorCriticResNetGRU
    from bomberman.realtime.train_ppo import to_chunks

    x = torch.randn(16, 5, 3, 2)
    ix = torch.tensor([0, 3, 7, 14, 19])
    assert torch.equal(x.view(4, 4, 5, 3, 2)[ix // 5, :, ix % 5].transpose(0, 1), to_chunks(x, 4)[:, ix])

    torch.manual_seed(1)
    model = ActorCriticResNetGRU(n_blocks=2, gru_dim=64, local_radius=3, enemy_local_radius=2).eval()
    with torch.no_grad():
        torch.nn.init.normal_(model.local_fc.weight, std=0.05)
        torch.nn.init.normal_(model.enemy_local_fc.weight, std=0.05)
    p = tmp_path / "m2.npz"
    model.export_numpy_weights(p)
    pol = NumpyRecurrentPolicy.load(p, use_cache=False)
    sp = np.zeros((25, 15, 15), np.float32); sp[2, 5, 5] = 1.0
    sc = np.zeros(93, np.float32); sc[18] = 1.0; sc[26] = 0.2
    with torch.no_grad():
        rl, _, rh = model.forward_step(torch.from_numpy(sp)[None], torch.from_numpy(sc)[None], model.initial_state(1))
    with ThreadPoolExecutor(max_workers=4) as pool:
        for nl, nh in pool.map(lambda _: pol.forward_step(sp, sc, pol.zero_hidden()), range(8)):
            assert nl.dtype == np.float32 and nh.dtype == np.float32
            assert np.allclose(nl, rl.squeeze(0).numpy(), atol=1e-4)
            assert np.allclose(nh, rh.squeeze(0).numpy(), atol=1e-4)
