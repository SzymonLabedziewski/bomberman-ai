"""Testy regresyjne dla znalezisk F-01–F-16 z audytu gałęzi 6 (eksperymenty, metryki i analiza)."""

from __future__ import annotations

import json
from collections import defaultdict
from types import SimpleNamespace

import matplotlib.axes
import numpy as np
import pandas as pd
import pytest

from bomberman.ai.base import BaseBot
from bomberman.ai.planner_bot import PlannerBot
from bomberman.config import GameConfig
from bomberman.engine import Action, Bomb, from_layout
from bomberman.experiments import benchmark_pure_ai as bpa
from bomberman.experiments import runner
from bomberman.experiments.analyze import (
    _plot_e4,
    _records,
    _sanitize,
    aggregate_matches,
    aggregate_realtime,
    analyze_realtime,
    wilson,
)
from bomberman.experiments.metrics import RtPlayerStats, play_measured, play_realtime_measured, result_for
from bomberman.experiments.runner import EXPERIMENTS_DIR, build_tasks, load_experiment, run_experiment
from bomberman.experiments.scenarios import is_escapable, run_escape
from bomberman.realtime.config import load_realtime_config
from bomberman.realtime.engine import RtGame


def test_f01_result_for_ffa_3p_dead_player_gets_loss_on_timeout():
    class OneBombBot(BaseBot):
        name = "one_bomb"

        def __init__(self, cfg):
            super().__init__(cfg)
            self.placed = False

        def act(self, state, me):
            if not self.placed:
                self.placed = True
                return Action.BOMB
            return Action.STAY

    class StayBot(BaseBot):
        name = "stay"

        def act(self, state, me):
            return Action.STAY

    rt_cfg = load_realtime_config().with_match_overrides({
        "width": 9, "height": 9, "box_density": 0.0,
        "bomb_timer": 3, "bomb_radius": 1, "match_seconds": 3.0, "floor": "grass",
    })
    bots = [OneBombBot(rt_cfg.game), StayBot(rt_cfg.game), StayBot(rt_cfg.game)]
    game, stats = play_realtime_measured(rt_cfg, bots, seed=1)
    assert game.winner == -1
    assert stats[0].died and stats[0].placement == 3
    assert stats[1].placement == 1 and stats[2].placement == 1
    assert result_for(game.state, 0, placement=stats[0].placement) == "loss"
    assert result_for(game.state, 1, placement=stats[1].placement) == "draw"


def test_f02_benchmark_pure_ai_seat_and_scenario_orthogonality(tmp_path, monkeypatch):
    class FakePolicy:
        is_legacy = False
        contract_info = {"obs_contract_version": 3}

    def fake_play(rt_cfg, bots, seed):
        game = SimpleNamespace(winner=-1, state=SimpleNamespace(time=1.0))
        return game, [RtPlayerStats() for _ in bots]

    monkeypatch.setattr(bpa, "load_pure_ai_policy", lambda *a, **k: FakePolicy())
    monkeypatch.setattr(bpa, "play_realtime_measured", fake_play)
    res = bpa.run_benchmark(n_matches_per_mode=48, match_seconds=1.0, out_path=tmp_path / "b.json")

    for mode, n_p in (("planner", 2), ("arena_3p", 3), ("arena_4p", 4)):
        floors_by_seat = defaultdict(set)
        pu_by_seat = defaultdict(set)
        for m in res["matches"]:
            if m["mode"] == mode:
                floors_by_seat[m["seat"]].add(m["floor"])
                pu_by_seat[m["seat"]].add(m["powerups_enabled"])
        for s in range(n_p):
            assert floors_by_seat[s] == {"grass", "ice", "sand", "mixed"}
            assert pu_by_seat[s] == {True, False}


def test_f03_aggregate_matches_macro_winrate_unaffected_by_games_for():
    def _rows(matchup, opponent, n, wins):
        return [{
            "matchup": matchup, "bot": "Planner", "opponent": opponent,
            "result": "win" if i < wins else "loss", "ticks": 50,
            "suicides": 0, "self_kill": 0, "died": int(i >= wins), "death_physics": 0,
            "escape_episodes": 1, "escape_success": 1, "escapable_episodes": 1,
            "escapable_success": 1, "escape_ticks_sum": 2,
            "decision_ms_mean": 1.0, "decision_ms_max": 2.0, "decision_ms_sum": 50.0,
            "kicks": 0, "bombs_placed": 3,
        } for i in range(n)]

    df = pd.DataFrame(
        _rows("Planner vs Random", "Random", 200, 200)
        + _rows("Planner vs MonteCarlo", "MonteCarlo", 100, 0)
    )
    agg = aggregate_matches(df, ["bot"])
    assert agg.loc[0, "macro_win_rate"] == pytest.approx(0.50, abs=1e-4)
    assert agg.loc[0, "win_rate"] == pytest.approx(200 / 300, abs=1e-4)


def test_f04_wilson_validates_domain_and_nan():
    assert wilson(0, 0) == (0.0, 0.0, 0.0)
    for bad_k, bad_n in ((-1, 10), (11, 10), (1, -5), (1, 0), (float("nan"), 10), (5, float("nan"))):
        with pytest.raises(ValueError):
            wilson(bad_k, bad_n)


def test_f05_is_escapable_recognizes_defensive_kick_in_physics(phys_cfg):
    s = from_layout([
        "#######",
        "#A....#",
        "#+#####",
        "#....B#",
        "#######",
    ])
    s.bombs.append(Bomb(0, 1, 2.0, 1.0, timer=3, radius=2))
    survived, _ = run_escape(s, PlannerBot(phys_cfg, seed=0), phys_cfg)
    assert survived is True
    assert is_escapable(s, phys_cfg) is True


def test_f06_realtime_grid_scale_preserves_all_board_sizes():
    cfg = load_experiment(EXPERIMENTS_DIR / "E_rt_diag.json")
    for seed in (50000, 1, 2, 3, 42):
        tasks = build_tasks({**cfg, "seed": seed}, scale=0.1, players_filter="2")
        assert len(tasks) > 0
        assert {t["board_size"] for t in tasks} == {7, 9, 11, 13, 15}


def test_f07_paired_seeds_opt_in_swaps_sides_on_same_map():
    cfg = {
        "name": "T", "games": 4, "seed": 100, "paired_seeds": True,
        "round_robin": ["planner", "randomsafe"],
    }
    tasks = build_tasks(cfg)
    assert len(tasks) == 4
    assert tasks[0]["seed"] == tasks[1]["seed"] == 100
    assert tasks[2]["seed"] == tasks[3]["seed"] == 101
    assert tasks[0]["seats"] == tasks[1]["seats"][::-1]


def test_f08_play_measured_skips_dead_bot_act_in_3p():
    class GuardBot(BaseBot):
        name = "guard"

        def act(self, state, me):
            assert state.players[me].alive, f"Wywołano act() dla martwego gracza {me}"
            return Action.STAY

    cfg = GameConfig(max_ticks=10)
    s = from_layout([
        "#########",
        "#A.....C#",
        "#.#.#.#.#",
        "#.......#",
        "#.#.#.#.#",
        "#.......#",
        "#.#.#.#.#",
        "#......B#",
        "#########",
    ], n_players=3)
    s.bombs.append(Bomb(0, 0, 1.0, 1.0, timer=1, radius=1))
    play_measured(cfg, [GuardBot(cfg), GuardBot(cfg), GuardBot(cfg)], seed=1, state=s)


def test_f09_resume_detects_bot_param_change_in_signature(tmp_path):
    base = {
        "name": "E_rt_sig", "kind": "realtime_grid", "seed": 1, "match_seconds": 0.1,
        "bots": ["randomsafe", {"name": "montecarlo", "params": {"rollouts": 4, "depth": 3}}],
        "floors": ["grass"], "powerup_rates": [0.0], "bomb_timers": [3], "bomb_radii": [1],
        "box_densities": [0.0], "board_sizes": [7], "board_size_weights": {"7": 1},
    }
    p1 = tmp_path / "c1.json"
    p1.write_text(json.dumps(base), encoding="utf-8")
    out1 = run_experiment(p1, workers=1, out_dir=tmp_path, players_filter="2", match_seconds=0.1)

    mod = {**base, "bots": ["randomsafe", {"name": "montecarlo", "params": {"rollouts": 8, "depth": 3}}]}
    p2 = tmp_path / "c2.json"
    p2.write_text(json.dumps(mod), encoding="utf-8")
    out2 = run_experiment(p2, workers=1, out_dir=tmp_path, players_filter="2", match_seconds=0.1, resume=True)
    assert out2 != out1


def test_f10_analyze_realtime_keeps_distinct_match_limits(tmp_path):
    cfg = {
        "name": "E_rt_mix", "kind": "realtime_grid", "seed": 7, "match_seconds": 0.2,
        "bots": ["randomsafe", "planner"], "floors": ["grass"], "powerup_rates": [0.0],
        "bomb_timers": [3], "bomb_radii": [1], "box_densities": [0.0],
        "board_sizes": [7], "board_size_weights": {"7": 1},
    }
    p = tmp_path / "E_rt_mix.json"
    p.write_text(json.dumps(cfg), encoding="utf-8")
    run_experiment(p, workers=1, out_dir=tmp_path, players_filter="2", match_seconds=1.0)
    run_experiment(p, workers=1, out_dir=tmp_path, players_filter="2", match_seconds=2.0)
    summary = analyze_realtime(tmp_path)
    assert summary["unique_games"] == 2


def test_f11_sanitize_and_records_handle_numpy_float32_and_tuples():
    df = pd.DataFrame({"val": pd.Series([np.float32(1.75), np.float32("nan"), np.float32("inf")], dtype=object)})
    recs = _records(df)
    assert recs[0]["val"] == 1.75
    assert recs[1]["val"] is None and recs[2]["val"] is None

    payload = _sanitize({"t": (float("nan"), np.float32("inf"), np.float32(2.5), np.int64(7))})
    raw = json.dumps(payload, allow_nan=False)
    assert "null" in raw and "NaN" not in raw and "Infinity" not in raw


def test_f12_rt_pure_ai_driver_measures_cpu_independently_of_wall(tmp_path, monkeypatch):
    pytest.importorskip("torch")
    from bomberman.realtime import ai_driver
    from bomberman.realtime.nn_model import NumpyRecurrentPolicy
    from bomberman.realtime.nn_ppo import ActorCriticResNetGRU

    w = tmp_path / "w.npz"
    ActorCriticResNetGRU(n_blocks=1).export_numpy_weights(w)
    pol = NumpyRecurrentPolicy.load(w)

    perf_vals = iter([10.000, 10.012])
    cpu_vals = iter([5.000, 5.003])
    monkeypatch.setattr(ai_driver.time, "perf_counter", lambda: next(perf_vals))
    monkeypatch.setattr(ai_driver.time, "process_time", lambda: next(cpu_vals))

    game = RtGame(load_realtime_config(), seed=1)
    drv = ai_driver.RtPureAiDriver(pid=0, policy=pol)
    drv.update(game)
    assert drv.traces[0]["wall_ms"] == 12.0
    assert drv.traces[0]["cpu_ms"] == 3.0


def test_f13_plot_e4_uses_dynamic_k_ticks(tmp_path, monkeypatch):
    seen_ticks = []
    orig_xticks = matplotlib.axes.Axes.set_xticks

    def spy_xticks(self, ticks, *a, **kw):
        seen_ticks.append(list(ticks))
        return orig_xticks(self, ticks, *a, **kw)

    monkeypatch.setattr(matplotlib.axes.Axes, "set_xticks", spy_xticks)
    df_e4 = pd.DataFrame([
        {"variant": "K=8 D=4", "K": 8, "D": 4, "win_rate": 0.2, "win_lo": 0.1, "win_hi": 0.4,
         "loss_rate": 0.5, "loss_lo": 0.3, "loss_hi": 0.7, "suicides_per_100": 0.1, "decision_ms": 1.2},
        {"variant": "K=64 D=4", "K": 64, "D": 4, "win_rate": 0.4, "win_lo": 0.2, "win_hi": 0.6,
         "loss_rate": 0.3, "loss_lo": 0.1, "loss_hi": 0.5, "suicides_per_100": 0.0, "decision_ms": 8.5},
    ])
    _plot_e4(df_e4, tmp_path / "e4.png")
    assert all(t == [8, 64] for t in seen_ticks)


def test_f15_vectorized_aggregate_realtime_matches_reference_weighted():
    df = pd.DataFrame([
        {"n_players": 2, "bot": "Planner", "result": "win", "placement": 1, "decisions": 100,
         "survival_time_s": 40.0, "match_duration_s": 40.0, "self_kill": 0,
         "bombs_placed": 5, "boxes_destroyed": 3, "kicks": 1, "throws": 0,
         "powerups_picked": 1, "powerups_bomb_up": 1, "powerups_fire_up": 0,
         "powerups_speed_up": 0, "powerups_kick": 0, "powerups_throw": 0,
         "decision_ms_mean": 1.2, "decision_ms_max": 3.5, "decision_ms_sum": 120.0,
         "cpu_ms_mean": 1.1, "cpu_ms_sum": 110.0, "ops_mean": 10.0, "ops_sum": 1000,
         "rss_kb_mean": 25000.0, "rss_kb_max": 26000.0},
        {"n_players": 2, "bot": "Planner", "result": "loss", "placement": 2, "decisions": 50,
         "survival_time_s": 20.0, "match_duration_s": 20.0, "self_kill": 1,
         "bombs_placed": 2, "boxes_destroyed": 1, "kicks": 0, "throws": 0,
         "powerups_picked": 0, "powerups_bomb_up": 0, "powerups_fire_up": 0,
         "powerups_speed_up": 0, "powerups_kick": 0, "powerups_throw": 0,
         "decision_ms_mean": 0.8, "decision_ms_max": 2.0, "decision_ms_sum": 40.0,
         "cpu_ms_mean": 0.7, "cpu_ms_sum": 35.0, "ops_mean": 6.0, "ops_sum": 300,
         "rss_kb_mean": 24000.0, "rss_kb_max": 25000.0},
    ])
    agg = aggregate_realtime(df, ["n_players", "bot"])
    assert agg.loc[0, "games"] == 2 and agg.loc[0, "wins"] == 1
    assert np.isclose(agg.loc[0, "win_rate"], 0.5, atol=1e-12)
    assert np.isclose(agg.loc[0, "decision_ms"], 160.0 / 150.0, atol=1e-12)
    assert np.isclose(agg.loc[0, "cpu_ms_sum"], 72.5, atol=1e-12)
    assert np.isclose(agg.loc[0, "energy_mwh_game"], 72.5 * 15.0 / 3600.0, atol=1e-12)


def test_f16_realtime_runner_flushes_by_time_interval_before_250_tasks(tmp_path, monkeypatch):
    t = [0.0]

    def fake_perf():
        t[0] += 10.0
        return t[0]

    monkeypatch.setattr(runner.time, "perf_counter", fake_perf)
    saved_running = []
    orig_write = runner._write_json_atomically

    def spy_write(target, obj):
        if isinstance(obj, dict) and obj.get("status") == "running":
            saved_running.append(obj.get("completed_tasks"))
        return orig_write(target, obj)

    monkeypatch.setattr(runner, "_write_json_atomically", spy_write)

    cfg = {
        "name": "E_rt_flush", "kind": "realtime_grid", "seed": 1, "match_seconds": 0.1,
        "bots": ["randomsafe", "planner"], "floors": ["grass"], "powerup_rates": [0.0],
        "bomb_timers": [3], "bomb_radii": [1], "box_densities": [0.0, 0.1],
        "board_sizes": [7], "board_size_weights": {"7": 1},
    }
    p = tmp_path / "c.json"
    p.write_text(json.dumps(cfg), encoding="utf-8")
    run_experiment(p, workers=1, out_dir=tmp_path, players_filter="2", match_seconds=0.1)
    assert any(c >= 1 for c in saved_running)


def test_f11_write_json_atomically_rejects_nan(tmp_path):
    with pytest.raises(ValueError):
        runner._write_json_atomically(tmp_path / "bad.json", {"bad": float("nan")})
