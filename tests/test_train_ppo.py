import json

import pytest

from bomberman.__main__ import build_parser
from bomberman.realtime.train_ppo import PPOConfig, config_from_args


@pytest.mark.parametrize(
    "overrides",
    [
        {"seq_len": 0},
        {"minibatch_chunks": 0},
        {"num_workers": 0},
        {"envs_per_worker": 0},
        {"frame_skip": 0},
        {"eval_every_steps": 0},
        {"ckpt_every_steps": 0},
    ],
)
def test_ppo_config_rejects_non_positive_training_dimensions(overrides):
    with pytest.raises(ValueError):
        PPOConfig(**overrides)


def test_ppo_config_requires_rollout_divisible_by_sequence_length():
    with pytest.raises(ValueError, match="wielokrotnością"):
        PPOConfig(rollout_steps=10, seq_len=3)


def test_ppo_config_accepts_training_defaults():
    assert PPOConfig().seq_len > 0


def test_train_cli_preserves_device_from_config_json(tmp_path):
    config_path = tmp_path / "train.json"
    config_path.write_text(json.dumps({"device": "cpu"}), encoding="utf-8")
    args = build_parser().parse_args(["train", "--config-json", str(config_path)])

    assert config_from_args(args).device == "cpu"
