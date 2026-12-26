"""Adapter i klasa bota Pure AI (Deep RL) — decyzja w 100% z sieci, bez search/heurystyk.

Zasada (jak `qlearner` z `safe_play=False` w docs/qlearning.md):
- Runtime: wyłącznie argmax sieci wśród akcji legalnych (reguły silnika, nie strategia).
- BEZ: escape_path, predict, bomb_is_useful, anty-oscylacji, seek_item.
- Shaping nagród i curriculum działają TYLKO w treningu (`rewards_rt` / `train_ppo`).
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import numpy as np

from bomberman.ai.base import BaseBot
from bomberman.config import GameConfig
from bomberman.engine.state import Action, GameState
from bomberman.realtime.engine import RtGame
from bomberman.realtime.nn_model import NumpyRecurrentPolicy
from bomberman.realtime.obs_rt import apply_action, extract_observation_v2, extract_observation_v2_discrete

DEFAULT_WEIGHTS_PATH = Path("models/rt_pure_ai/pure_ai_rt.npz")
DEFAULT_CHECKPOINT_PATH = Path("models/rt_pure_ai/pure_ai_rt.pt")
ACTION_NAMES = ("STAY", "UP", "DOWN", "LEFT", "RIGHT", "BOMB", "THROW")


def load_pure_ai_policy(weights_path: str | Path | None = None) -> NumpyRecurrentPolicy:
    """Wczytuje wagi .npz. Checkpoint .pt jest najpierw eksportowany do .npz obok niego."""
    if weights_path is None:
        path = DEFAULT_WEIGHTS_PATH if DEFAULT_WEIGHTS_PATH.exists() else DEFAULT_CHECKPOINT_PATH
        if not path.exists():
            raise FileNotFoundError(
                f"Brak wag Pure AI ({DEFAULT_WEIGHTS_PATH}). Wytrenuj model: docs/pure_ai_training.md")
    else:
        path = Path(weights_path)
        if not path.exists():
            raise FileNotFoundError(path)
    if path.suffix == ".pt":
        npz = path.with_suffix(".npz")
        if not npz.exists() or npz.stat().st_mtime_ns < path.stat().st_mtime_ns:
            from bomberman.realtime.nn_ppo import ActorCriticResNetGRU
            ActorCriticResNetGRU.load_checkpoint(path)[0].export_numpy_weights(npz)
        path = npz
    return NumpyRecurrentPolicy.load(path)


class PureAiBot(BaseBot):
    """Czyste AI: decyzja = sieć (ResNet+GRU). Zero BFS / escape / heurystyk."""

    name = "pure_ai"

    def __init__(
        self,
        cfg: GameConfig,
        seed: int = 0,
        weights_path: str | Path | None = None,
        model: Any | None = None,
    ) -> None:
        super().__init__(cfg, seed)
        self.policy = model if model is not None else load_pure_ai_policy(weights_path)
        self._hidden: dict[int, np.ndarray] = {}
        self._last_tick: dict[int, int] = {}

    def act(self, state: GameState, me: int) -> Action:
        """Wyłącznie argmax sieci. Pamięć GRU jest trzymana per gracz i zerowana w nowej grze."""
        rt = getattr(state, "rt", None) or {}
        obs = rt.get("raw_obs_v2")
        spatial, scalars, mask = obs if obs is not None else extract_observation_v2_discrete(state, me, self.cfg)
        if me not in self._hidden or state.tick < self._last_tick.get(me, 0) or state.tick == 0:
            self._hidden[me] = self.policy.zero_hidden()
        self._last_tick[me] = state.tick
        idx, self._hidden[me], logits = self.policy.act(spatial, scalars, self._hidden[me], mask)
        # Silnik dyskretny nie zna akcji THROW
        action = Action(idx) if idx <= int(Action.BOMB) else Action.STAY
        self.debug = {
            "mode": "pure_ai",
            "family": "rl",
            "values": {n: round(float(logits[i]), 3) for i, n in enumerate(ACTION_NAMES) if mask[i]},
            "action": ACTION_NAMES[idx],
            "compute": {"ops": 1, "detail": "resnet_gru_v2"},
            "rationale": "argmax polityki PPO (100% sieć, bez search)",
        }
        return action


class RtPureAiDriver:
    """Sterownik 60 Hz: 100% czysta sieć (argmax + wyłącznie maska reguł silnika, bez BotDrivera)."""

    def __init__(
        self,
        pid: int,
        policy: Any | None = None,
        frame_skip: int = 4,             # jak w treningu: 15 decyzji na sekundę
    ) -> None:
        self.pid = pid
        self.policy = policy if policy is not None else load_pure_ai_policy()
        self.frame_skip = frame_skip
        self.step_counter = 0
        self._h: np.ndarray = self.policy.zero_hidden()
        self.traces: list[dict[str, Any]] = []
        self.debug: dict[str, Any] = {"mode": "pure_ai", "family": "rl", "rationale": "argmax sieci"}

    def reset_state(self) -> None:
        self.step_counter = 0
        self._h = self.policy.zero_hidden()

    def update(self, game: RtGame) -> None:
        p = game.state.players[self.pid] if self.pid < len(game.state.players) else None
        if not p or not p.alive:
            return

        if self.step_counter % self.frame_skip == 0:
            t0 = time.perf_counter()
            sp, sc, mask = extract_observation_v2(game, self.pid)
            act_idx, self._h, masked_logits = self.policy.act(sp, sc, self._h, mask, deterministic=True)
            vals = {name: round(float(masked_logits[i]), 3) for i, name in enumerate(ACTION_NAMES) if mask[i]}
            wall_ms = (time.perf_counter() - t0) * 1000.0

            apply_action(game, self.pid, act_idx)   # ta sama funkcja co w treningu

            compute = {"ops": 1, "wall_ms": round(wall_ms, 4), "cpu_ms": round(wall_ms, 4), "rss_kb": 0.0}
            self.traces.append(compute)
            self.debug = {
                "mode": "pure_ai",
                "family": "rl",
                "action": int(act_idx),
                "values": vals,
                "rationale": "argmax PPO (ResNet+GRU, 100% AI)",
                "compute": compute,
            }

        self.step_counter += 1
