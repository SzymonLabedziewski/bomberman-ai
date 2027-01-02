import json

import pytest

from bomberman.__main__ import build_parser, cmd_play, main
from bomberman.config import load_config


def test_play_cli_preserves_physics_from_config_without_physics_flags(tmp_path, monkeypatch):
    config = load_config().to_dict()
    config["physics"]["kick"] = True
    config_path = tmp_path / "play.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    args = build_parser().parse_args(["play", "--stats", "--config", str(config_path)])
    seen_configs = []

    class Result:
        tick = 0
        winner = -1

    def fake_play_measured(cfg, bots, seed):
        seen_configs.append(cfg)
        return Result(), []

    monkeypatch.setattr("bomberman.experiments.metrics.play_measured", fake_play_measured)
    cmd_play(args)
    assert seen_configs[0].physics.kick is True


def test_play_stats_saves_replay_and_player_metadata(tmp_path):
    config = load_config().to_dict()
    config.update(width=7, height=7, box_density=0.0, max_ticks=14)
    config_path = tmp_path / "play.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    replay_path = tmp_path / "stats_replay.json"
    args = build_parser().parse_args([
        "play", "--p1", "random", "--p2", "randomsafe", "--seed", "1",
        "--stats", "--save-replay", str(replay_path), "--config", str(config_path),
    ])

    cmd_play(args)

    replay = json.loads(replay_path.read_text(encoding="utf-8"))
    assert replay["meta"]["players"] == ["Random", "RandomSafe"]


@pytest.mark.parametrize("argv", [
    ["experiment", "NIEISTNIEJE"],
    ["play", "--config", "NIEISTNIEJE.json"],
])
def test_main_reports_missing_config_without_traceback(argv, capsys):
    with pytest.raises(SystemExit) as exc:
        main(argv)

    captured = capsys.readouterr()
    assert exc.value.code == 1
    assert "NIEISTNIEJE" in captured.err
    assert "Traceback" not in captured.err
