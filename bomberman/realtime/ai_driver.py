"""Adapter Pure AI: obserwacja realtime → wyuczona polityka NumPy → jedna akcja."""

from __future__ import annotations

import os
import time
import weakref
from pathlib import Path
from typing import Any
from uuid import uuid4

import numpy as np

from bomberman.ai.base import BaseBot
from bomberman.ai.telemetry import rss_kb
from bomberman.config import PROJECT_ROOT, GameConfig
from bomberman.engine.state import Action, GameState
from bomberman.realtime.engine import RtGame
from bomberman.realtime.nn_model import NumpyRecurrentPolicy
from bomberman.realtime.obs_rt import apply_action, extract_observation_v2, extract_observation_v2_discrete

DEFAULT_WEIGHTS_PATH = PROJECT_ROOT / "models" / "rt_pure_ai" / "pure_ai_rt.npz"
DEFAULT_CHECKPOINT_PATH = PROJECT_ROOT / "models" / "rt_pure_ai" / "pure_ai_rt.pt"
ACTION_NAMES = ("STAY", "UP", "DOWN", "LEFT", "RIGHT", "BOMB", "THROW",
                "BOMB_UP", "BOMB_DOWN", "BOMB_LEFT", "BOMB_RIGHT")


def _resolve_model_path(weights_path: str | Path) -> Path:
    path = Path(weights_path)
    if not path.exists() and not path.is_absolute():
        candidate = PROJECT_ROOT / path
        if candidate.exists():
            return candidate
    return path


def load_pure_ai_policy(
    weights_path: str | Path | None = None,
    *,
    allow_legacy: bool = False,
) -> NumpyRecurrentPolicy:
    """Wczytuje wagi .npz. Domyślnie odrzuca niezgodne historyczne formaty (allow_legacy=False)."""
    if weights_path is None:
        path = DEFAULT_WEIGHTS_PATH if DEFAULT_WEIGHTS_PATH.exists() else DEFAULT_CHECKPOINT_PATH
        if not path.exists():
            raise FileNotFoundError(
                f"Brak wag Pure AI ({DEFAULT_WEIGHTS_PATH}). Wytrenuj model: docs/pure_ai_training.md")
    else:
        path = _resolve_model_path(weights_path)
        if not path.exists():
            raise FileNotFoundError(path)
    if path.suffix == ".pt":
        npz = path.with_suffix(".npz")
        if not npz.exists() or npz.stat().st_mtime_ns < path.stat().st_mtime_ns:
            from bomberman.realtime.nn_ppo import ActorCriticResNetGRU
            model, meta, _ = ActorCriticResNetGRU.load_checkpoint(path)
            trained_with_mask = bool(model.config.get("trained_with_mask", model.config.get("obs_contract_version") is None))
            tmp_npz = npz.with_name(f".{npz.stem}.{os.getpid()}.{uuid4().hex}.tmp.npz")
            try:
                model.export_numpy_weights(tmp_npz, trained_with_mask=trained_with_mask)
                os.replace(tmp_npz, npz)
            except Exception:
                tmp_npz.unlink(missing_ok=True)
                raise
        path = npz
    return NumpyRecurrentPolicy.load(path, allow_legacy=allow_legacy)


class PureAiBot(BaseBot):
    """Czyste AI: decyzja = sieć (ResNet+GRU). Zero BFS / escape / heurystyk."""

    name = "pure_ai"

    def __init__(
        self,
        cfg: GameConfig,
        seed: int = 0,
        weights_path: str | Path | None = None,
        model: Any | None = None,
        allow_legacy: bool = False,
    ) -> None:
        super().__init__(cfg, seed)
        self.policy = model if model is not None else load_pure_ai_policy(weights_path, allow_legacy=allow_legacy)
        self._hidden: dict[int, np.ndarray] = {}
        self._last_tick: dict[int, int] = {}
        self._last_state_ref: dict[int, weakref.ref[GameState]] = {}
        self._last_meta: dict[int, tuple[int, int, int]] = {}

    def reset_state(self, me: int | None = None) -> None:
        """Jawnie zeruje stan ukryty GRU dla wybranego gracza lub wszystkich slotów."""
        if me is None:
            self._hidden.clear()
            self._last_tick.clear()
            self._last_state_ref.clear()
            self._last_meta.clear()
        else:
            self._hidden.pop(me, None)
            self._last_tick.pop(me, None)
            self._last_state_ref.pop(me, None)
            self._last_meta.pop(me, None)

    def act(self, state: GameState, me: int) -> Action:
        """Wyłącznie argmax sieci. Zachowuje pamięć GRU na kolejnych tickach (także dla kopii `state.clone()`)."""
        spatial, scalars = extract_observation_v2_discrete(state, me, self.cfg)
        meta = (state.width, state.height, len(state.players))
        last_tick = self._last_tick.get(me, -1)
        last_ref = self._last_state_ref.get(me)
        same_instance = last_ref is not None and last_ref() is state
        if (
            me not in self._hidden
            or self._last_meta.get(me) != meta
            or state.tick < last_tick
            or (state.tick == last_tick and not same_instance)
        ):
            self._hidden[me] = self.policy.zero_hidden()
        self._last_state_ref[me] = weakref.ref(state)
        self._last_meta[me] = meta
        self._last_tick[me] = state.tick
        idx, self._hidden[me], logits = self.policy.act(spatial, scalars, self._hidden[me])
        action = Action(idx)
        out_of_domain = getattr(state, "rt", None) is None
        self.debug = {
            "mode": "pure_ai",
            "family": "rl",
            "values": {n: round(float(logits[i]), 3) for i, n in enumerate(ACTION_NAMES[: len(logits)])},
            "action": ACTION_NAMES[idx],
            "out_of_domain": out_of_domain,
            "compute": {"ops": 1, "detail": "resnet_gru_v2"},
            "rationale": (
                "argmax polityki PPO (model realtime poza domeną — silnik klasyczny)"
                if out_of_domain else "argmax polityki PPO (100% sieć, bez search)"
            ),
        }
        return action


class RtPureAiDriver:
    """Sterownik 60 Hz: czysta sieć wybiera bez maski akcji ani ograniczeń strategicznych."""

    def __init__(
        self,
        pid: int,
        policy: Any | None = None,
        frame_skip: int | None = None,   # domyślnie z metadanych polityki (4 = 15 decyzji/s)
        allow_legacy: bool = False,
    ) -> None:
        if frame_skip is not None and (isinstance(frame_skip, bool) or not isinstance(frame_skip, int) or frame_skip < 1):
            raise ValueError("frame_skip musi być dodatnią liczbą całkowitą.")
        self.pid = pid
        self.policy = policy if policy is not None else load_pure_ai_policy(allow_legacy=allow_legacy)
        eff_skip = getattr(self.policy, "frame_skip", 4) if frame_skip is None else frame_skip
        if isinstance(eff_skip, bool) or not isinstance(eff_skip, int) or eff_skip < 1:
            raise ValueError("frame_skip musi być dodatnią liczbą całkowitą.")
        self.frame_skip = eff_skip
        self._phase = int(pid) % self.frame_skip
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
            if 0 <= self.pid < len(game.controls):
                game.controls[self.pid].clear()
            return

        if (self.step_counter - self._phase) % self.frame_skip == 0:
            t0 = time.perf_counter()
            c0 = time.process_time()
            sp, sc = extract_observation_v2(game, self.pid)
            act_idx, self._h, logits = self.policy.act(sp, sc, self._h, deterministic=True)
            vals = {name: round(float(logits[i]), 3) for i, name in enumerate(ACTION_NAMES[: len(logits)])}
            wall_ms = (time.perf_counter() - t0) * 1000.0
            cpu_ms = (time.process_time() - c0) * 1000.0

            apply_action(game, self.pid, act_idx)   # ta sama funkcja co w treningu

            compute = {"ops": 1, "wall_ms": round(wall_ms, 4), "cpu_ms": round(cpu_ms, 4), "rss_kb": round(rss_kb(), 1)}
            self.traces.append(compute)
            self.debug = {
                "mode": "pure_ai",
                "family": "rl",
                "action": int(act_idx),
                "action_name": ACTION_NAMES[act_idx] if 0 <= act_idx < len(ACTION_NAMES) else "STAY",
                "values": vals,
                "rationale": "argmax PPO (ResNet+GRU, 100% AI)",
                "compute": compute,
            }

        self.step_counter += 1
