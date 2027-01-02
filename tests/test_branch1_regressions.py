"""Testy regresyjne dla kontraktów konfiguracji, CLI, serializacji i wznawiania eksperymentów."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from bomberman.__main__ import main as cli_main
from bomberman.config import GameConfig, load_config
from bomberman.engine.serialize import save_replay
from bomberman.experiments.runner import (
    REALTIME_COLUMNS,
    _load_completed_task_ids,
    _resolve_output_stem,
    run_experiment,
)


def test_config_strict_types_and_overrides():
    base = load_config()
    # Godot SpinBox może wysłać liczbę całkowitą jako float (np. 11.0).
    assert base.with_match_overrides({"width": 11.0, "height": 11.0}).width == 11
    assert GameConfig(max_ticks=1).max_ticks == 1

    for factory in (
        lambda: GameConfig(width=9.5),
        lambda: GameConfig(bomb_radius=True),
        lambda: GameConfig(max_ticks=0),
        lambda: GameConfig(max_ticks=True),
        lambda: base.with_match_overrides({"bomb_radius": True}),
        lambda: base.with_match_overrides({"width": 9.9}),
        lambda: base.with_match_overrides({"box_density": True}),
        lambda: GameConfig.from_dict({"physics": "bad"}),
        lambda: GameConfig.from_dict([]),
    ):
        with pytest.raises(ValueError):
            factory()


def test_cli_edge_validation_and_directory_error(tmp_path: Path):
    for argv in (
        ["play", "--delay", "inf"],
        ["play", "--delay", "-1"],
        ["serve", "--port", "70000"],
        ["serve", "--port", "0"],
    ):
        with pytest.raises(ValueError):
            cli_main(argv)

    with pytest.raises(SystemExit) as exc:
        cli_main(["play", "--config", str(tmp_path)])
    assert exc.value.code == 1


def test_save_replay_rejects_non_finite_json(tmp_path: Path):
    with pytest.raises(ValueError):
        save_replay(tmp_path / "bad.json", [{"x": float("nan")}], {})


def test_runner_resume_schema_mismatch_and_partial_rows(tmp_path: Path):
    old_cols = [c for c in REALTIME_COLUMNS if c != "configured_bomb_radius"]
    old_csv = tmp_path / "E_rt_diag.csv"
    old_csv.write_text(",".join(old_cols) + "\n", encoding="utf-8")

    stem, is_append = _resolve_output_stem(
        "E_rt_diag", tmp_path, {"scale": 1.0}, resume=True, fresh=False
    )
    assert not is_append and stem != "E_rt_diag"

    partial = tmp_path / "partial.csv"
    partial.write_text("task_id,n_players,seat\nt1,4,0\nt1,4,1\nt2,2,0\nt2,2,1\n", encoding="utf-8")
    assert _load_completed_task_ids(partial) == {"t2"}


def test_runner_rejects_zero_realtime_tasks(tmp_path: Path):
    cfg_path = tmp_path / "empty_rt.json"
    cfg_path.write_text(
        json.dumps({
            "name": "E_rt_empty",
            "kind": "realtime_grid",
            "seed": 1,
            "match_seconds": 10.0,
            "lineups": [["random", "random", "random"]],
            "floors": ["grass"],
            "powerup_rates": [0.0],
            "bomb_timers": [3],
            "bomb_radii": [1],
            "box_densities": [0.1],
            "board_sizes": [7],
            "board_size_weights": {"7": 1},
        }),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="0 zadań"):
        run_experiment(cfg_path, workers=1, scale=1.0, out_dir=tmp_path, players_filter="2")
