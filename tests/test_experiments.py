import csv
import json

import pytest

from bomberman.ai.base import BaseBot
from bomberman.ai.danger import default_horizon, in_danger, predict
from bomberman.ai.planner_bot import PlannerBot
from bomberman.config import GameConfig
from bomberman.engine import Action, from_layout
from bomberman.experiments.analyze import analyze, wilson
from bomberman.experiments.metrics import play_measured
from bomberman.experiments.runner import (
    MATCH_COLUMNS, _match_task, _write_json_atomically, build_tasks, run_experiment,
)
from bomberman.experiments.scenarios import make_scenario
from tests.conftest import OPEN_9, put


class ScriptBot(BaseBot):
    def __init__(self, cfg, actions):
        super().__init__(cfg)
        self.actions = list(actions)

    def act(self, state, me):
        return self.actions.pop(0) if self.actions else Action.STAY


def test_wilson_interval():
    p, lo, hi = wilson(5, 10)
    assert p == 0.5 and lo == pytest.approx(0.2366, abs=1e-3) and hi == pytest.approx(0.7634, abs=1e-3)
    assert wilson(0, 10)[1] == 0.0 and wilson(10, 10)[2] == 1.0
    assert wilson(0, 0) == (0.0, 0.0, 0.0)


def test_atomic_json_write_replaces_target_after_temp_file_is_ready(tmp_path, monkeypatch):
    import bomberman.experiments.runner as runner

    target = tmp_path / "meta.json"
    target.write_text('{"status":"old"}', encoding="utf-8")
    original_replace = runner.os.replace

    def checked_replace(source, destination):
        source_path = tmp_path / source
        destination_path = tmp_path / destination
        assert source_path.parent == destination_path.parent
        assert json.loads(source_path.read_text(encoding="utf-8")) == {"status": "new"}
        assert json.loads(destination_path.read_text(encoding="utf-8")) == {"status": "old"}
        original_replace(source, destination)

    monkeypatch.setattr(runner.os, "replace", checked_replace)
    _write_json_atomically(target, {"status": "new"})

    assert json.loads(target.read_text(encoding="utf-8")) == {"status": "new"}
    assert not (tmp_path / "meta.json.tmp").exists()


def test_tasks_share_seeds_and_swap_sides():
    config = {"name": "T", "games": 4, "seed": 100, "round_robin": ["random", "randomsafe", "planner"],
              "games_for": {"Random vs Planner": 2}}
    tasks = build_tasks(config)
    by_pair = {}
    for t in tasks:
        by_pair.setdefault(t["matchup"], []).append(t)
    assert len(by_pair) == 3 and len(by_pair["Random vs Planner"]) == 2
    first = by_pair["Random vs RandomSafe"]
    assert [t["seed"] for t in first] == [100, 101, 102, 103]
    assert first[0]["seats"][0]["name"] == "random" and first[1]["seats"][0]["name"] == "randomsafe"


@pytest.mark.parametrize(
    "overrides",
    [
        {"workers": -1},
        {"scale": 0.0},
        {"match_seconds": 0.0},
    ],
)
def test_run_experiment_rejects_non_positive_parameters(tmp_path, overrides):
    config_path = tmp_path / "mini.json"
    config_path.write_text(json.dumps({
        "name": "mini",
        "games": 2,
        "matchups": [{"p1": "random", "p2": "randomsafe"}],
    }), encoding="utf-8")
    output_dir = tmp_path / "results"

    with pytest.raises(ValueError):
        run_experiment(config_path, out_dir=output_dir, **overrides)

    assert not output_dir.exists()


def test_random_seeds_and_max_ticks_in_tasks():
    config = {
        "name": "E1", "games": 6, "max_ticks": 1000, "random_seeds": True, "seed": 10000,
        "physics": {"kick": True, "knockback": True, "moving_obstacles": False},
        "round_robin": ["random", "randomsafe", "planner"],
    }
    tasks = build_tasks(config)
    by_pair = {}
    for t in tasks:
        by_pair.setdefault(t["matchup"], []).append(t)
    seeds_a = [t["seed"] for t in by_pair["Random vs RandomSafe"]]
    seeds_b = [t["seed"] for t in by_pair["Random vs Planner"]]
    assert len(set(seeds_a)) == 6
    assert seeds_a == seeds_b, "każda para w turnieju musi rozgrywać te same wylosowane ziarna map"
    assert all(t["max_ticks"] == 1000 for t in tasks)
    assert all(t["physics"] == {"kick": True, "knockback": True, "moving_obstacles": False} for t in tasks)


def test_suicide_and_self_kill_are_counted(cfg):
    s = from_layout(put(OPEN_9, A=(1, 1), B=(7, 7), **{"+": [(2, 1), (1, 2)]}))
    state, stats = play_measured(cfg, [ScriptBot(cfg, [Action.BOMB]), ScriptBot(cfg, [])], 0, state=s)
    assert state.winner == 1
    assert stats[0].suicides == 1 and stats[0].self_kill and stats[0].died
    assert stats[0].escape_episodes == 1 and stats[0].escape_success == 0
    assert stats[0].escapable_episodes == 0, "po położeniu bomby w zamknięciu nie było już ucieczki"
    assert stats[1].suicides == 0 and not stats[1].died


def test_staying_on_own_bomb_is_a_failed_escapable_episode(cfg):
    s = from_layout(put(OPEN_9, A=(1, 1), B=(7, 7)))
    state, stats = play_measured(cfg, [ScriptBot(cfg, [Action.BOMB]), ScriptBot(cfg, [])], 0, state=s)
    st = stats[0]
    assert st.died and st.self_kill
    assert st.escape_episodes == 1 and st.escapable_episodes == 1 and st.escape_success == 0
    assert st.suicides == 1, "samobójcze jest ostatnie STAY, po którym nie da się już uciec"


def test_planner_escapes_are_measured():
    cfg = GameConfig(max_ticks=40)
    _, stats = play_measured(cfg, [PlannerBot(cfg), ScriptBot(cfg, [])], 0)
    st = stats[0]
    assert st.bombs_placed >= 1 and st.escape_episodes >= 1
    assert st.escape_success == st.escape_episodes and st.suicides == 0
    assert st.escape_ticks_sum >= st.escape_success


def test_match_task_rows(cfg):
    task = {"kind": "match", "experiment": "T", "variant": "", "matchup": "Random vs RandomSafe", "game_id": 0,
            "seed": 5, "physics": False,
            "seats": [{"name": "random", "params": {}, "label": "Random"},
                      {"name": "randomsafe", "params": {}, "label": "RandomSafe"}]}
    rows = _match_task(task)
    assert len(rows) == 2 and set(rows[0]) == set(MATCH_COLUMNS)
    assert {rows[0]["result"], rows[1]["result"]} in ({"win", "loss"}, {"draw"})
    def without_time(rs):
        return [
            {k: v for k, v in r.items()
             if not k.startswith("decision_ms") and not k.startswith("cpu_ms") and not k.startswith("rss_kb")}
            for r in rs
        ]

    assert without_time(rows) == without_time(_match_task(task)), "gra musi być powtarzalna dla tego samego ziarna"


def test_scenario_puts_player_in_danger(cfg):
    for seed in range(10):
        s = make_scenario(cfg, seed)
        assert in_danger(predict(s, default_horizon(cfg), cfg), s.player_cell(0))
        assert make_scenario(cfg, seed).bombs == s.bombs


def test_analyze_writes_summary(tmp_path, cfg):
    rows = []
    for i in range(6):
        seats = [{"name": "random", "params": {}, "label": "Random"},
                 {"name": "randomsafe", "params": {}, "label": "RandomSafe"}]
        rows += _match_task({"kind": "match", "experiment": "E1", "variant": "", "game_id": i, "seed": i,
                             "matchup": "Random vs RandomSafe", "physics": False,
                             "seats": seats if i % 2 == 0 else seats[::-1]})
    with open(tmp_path / "E1.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=MATCH_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    analyze(tmp_path)
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert {c["id"] for c in summary["charts"]} >= {"E1_matchups", "E1_E2_winrate"}
    assert (tmp_path / "plots" / "E1_matchups.png").exists()
    assert "Random" in (tmp_path / "tables.md").read_text(encoding="utf-8")


def test_run_escape_blocks_compound_bomb_move_actions(cfg):
    from bomberman.engine import Bomb
    from bomberman.experiments.scenarios import run_escape

    s = from_layout(put(OPEN_9, A=(1, 1), B=(7, 7)))
    s.bombs.append(Bomb(0, 1, 1.0, 3.0, 2, 2))
    ok, _ticks = run_escape(s, ScriptBot(cfg, [Action.BOMB_RIGHT] * 5), cfg)
    assert ok is False


def test_analyze_realtime_json_strict_no_nan(tmp_path):
    """summary.json z analyze_realtime nie może zawierać NaN/Infinity, a difficulty_vs_energy ma spójne długości."""
    import re
    from bomberman.experiments.analyze import analyze_realtime
    from bomberman.experiments.runner import run_experiment

    mini_cfg = {
        "name": "E_rt_nan_test",
        "title": "Test JSON RFC 8259",
        "kind": "realtime_grid",
        "seed": 7,
        "match_seconds": 0.2,
        "bots": ["randomsafe", "planner"],
        "floors": ["grass"],
        "powerup_rates": [0.0],
        "bomb_timers": [3],
        "bomb_radii": [1],
        "box_densities": [0.0],
        "board_sizes": [7],
        "board_size_weights": {"7": 1},
    }
    cfg_file = tmp_path / "E_rt_nan_test.json"
    cfg_file.write_text(json.dumps(mini_cfg), encoding="utf-8")
    out_csv = run_experiment(cfg_file, workers=1, out_dir=tmp_path, players_filter="2", match_seconds=0.2)
    analyze_realtime(tmp_path, stem=out_csv.stem)

    raw = (tmp_path / "realtime" / out_csv.stem / "summary.json").read_text(encoding="utf-8")
    assert not re.search(r"\b(NaN|Infinity|-Infinity)\b", raw)
    data = json.loads(raw)
    chart = next(c for c in data["charts"] if c["id"].endswith("_difficulty_vs_energy"))
    for s in chart["series"]:
        assert len(s["values"]) == len(chart["labels"])


def test_play_measured_supports_3p_ffa():
    """play_measured i _is_suicide obsługują 3-4 graczy bez IndexError."""
    cfg = GameConfig(max_ticks=30)
    bots = [ScriptBot(cfg, [Action.BOMB]), ScriptBot(cfg, []), ScriptBot(cfg, [])]
    state, stats = play_measured(cfg, bots, seed=1)
    assert len(state.players) == 3
    assert len(stats) == 3
    assert stats[0].bombs_placed == 1
