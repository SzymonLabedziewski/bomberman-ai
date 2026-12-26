"""Adapter i klasa bota Pure AI (Deep RL) — decyzja w 100% z sieci, bez search/heurystyk.

Zasada (jak `qlearner` z `safe_play=False` w docs/qlearning.md):
- Runtime: wyłącznie `argmax Q(s,a)` (ew. wśród akcji legalnych = reguły silnika, nie strategia).
- BEZ: escape_path, predict, bomb_is_useful, anty-oscylacji, seek_item.
- Shaping nagród i curriculum działają TYLKO w treningu (`env_rt` / `train_*`).
"""

from __future__ import annotations

import math
import time
from pathlib import Path
from typing import Any

import numpy as np

from bomberman.ai.base import BaseBot
from bomberman.config import GameConfig
from bomberman.engine.state import Action, GameState
from bomberman.realtime.engine import RtGame
from bomberman.realtime.env_rt import (
    ACTION_STAY,
    CANONICAL_H,
    CANONICAL_W,
    FRAME_STACK,
    SCALAR_DIM,
    SPATIAL_CH,
    FrameStack,
    extract_observation,
)
from bomberman.realtime.nn_model import NumpyPolicy, NumpyRecurrentPolicy, load_any_numpy_policy
from bomberman.realtime.obs_rt import apply_action, extract_observation_v2, extract_observation_v2_discrete

DEFAULT_WEIGHTS_PATH = Path("models/rt_pure_ai/pure_ai_rt.npz")
DEFAULT_CHECKPOINT_PATH = Path("models/rt_pure_ai/pure_ai_rt.pt")
ACTION_NAMES = ("STAY", "UP", "DOWN", "LEFT", "RIGHT", "BOMB", "THROW")


def _load_numpy_policy(path: Path) -> NumpyPolicy | NumpyRecurrentPolicy:
    return load_any_numpy_policy(path)


def _load_checkpoint_as_policy(path: Path) -> Any:
    import torch
    payload = torch.load(path, map_location="cpu", weights_only=False)
    if isinstance(payload, dict) and payload.get("config", {}).get("arch") == "resnet_gru_v2":
        from bomberman.realtime.nn_ppo import ActorCriticResNetGRU
        model, _meta, _opt = ActorCriticResNetGRU.load_checkpoint(path)
    else:
        from bomberman.realtime.nn_torch import DuelingDQN
        model, _meta = DuelingDQN.load_checkpoint(path)
    npz = path.with_suffix(".npz")
    try:
        model.export_numpy_weights(npz)
        return _load_numpy_policy(npz)
    except Exception:
        return model


def load_pure_ai_policy(weights_path: str | Path | None = None) -> Any:
    """Wczytuje politykę: preferuje .npz, potem .pt (z eksportem)."""
    if weights_path is not None:
        p = Path(weights_path)
        if p.suffix == ".pt":
            npz = p.with_suffix(".npz")
            if npz.exists():
                try:
                    pt_mtime = p.stat().st_mtime_ns if p.exists() else -1
                    npz_mtime = npz.stat().st_mtime_ns
                    if pt_mtime < 0 or npz_mtime >= pt_mtime:
                        return _load_numpy_policy(npz)
                except OSError:
                    pass
            if p.exists():
                return _load_checkpoint_as_policy(p)
            raise FileNotFoundError(p)
        if p.suffix == ".npz" or p.suffix == "":
            if p.exists():
                try:
                    return _load_numpy_policy(p)
                except Exception:
                    pt = p.with_suffix(".pt")
                    if pt.exists():
                        return _load_checkpoint_as_policy(pt)
                    raise
            pt = p.with_suffix(".pt") if p.suffix == ".npz" else Path(str(p) + ".pt")
            if pt.exists():
                return _load_checkpoint_as_policy(pt)
            raise FileNotFoundError(p)

    if DEFAULT_WEIGHTS_PATH.exists():
        try:
            return _load_numpy_policy(DEFAULT_WEIGHTS_PATH)
        except Exception:
            pass
    if DEFAULT_CHECKPOINT_PATH.exists():
        return _load_checkpoint_as_policy(DEFAULT_CHECKPOINT_PATH)

    from bomberman.realtime.nn_torch import DuelingDQN
    return DuelingDQN()


class PureAiBot(BaseBot):
    """Czyste AI: decyzja = sieć (ResNet+GRU V2 albo starszy Dueling DQN). Zero BFS / escape / heurystyk."""

    name = "pure_ai"

    def __init__(
        self,
        cfg: GameConfig,
        seed: int = 0,
        weights_path: str | Path | None = None,
        model: Any | None = None,
    ) -> None:
        super().__init__(cfg, seed)
        if model is not None:
            self.policy = model
        else:
            try:
                self.policy = load_pure_ai_policy(weights_path)
            except Exception:
                from bomberman.realtime.nn_torch import DuelingDQN
                self.policy = DuelingDQN()
        self._is_recurrent = bool(getattr(self.policy, "is_recurrent", False))
        self._hidden: dict[int, np.ndarray] = {}
        self._last_tick: dict[int, int] = {}

    def _act_recurrent(self, state: GameState, me: int) -> Action:
        """Sieć V2 na stanie dyskretnym. Pamięć GRU jest trzymana per gracz i zerowana w nowej grze."""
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

    def act(self, state: GameState, me: int) -> Action:
        """Wyłącznie argmax sieci. Nielegalny ruch zostaje brakiem skutku w silniku."""
        if self._is_recurrent:
            return self._act_recurrent(state, me)
        spatial, scalars = self._fit_policy(self._observation(state, me))
        q_vals = np.asarray(self._q_values(spatial, scalars), dtype=np.float64).ravel()
        idx = int(np.argmax(q_vals)) if q_vals.size else 0
        action = Action.STAY if idx >= int(Action.BOMB) + 1 else Action(idx)
        self.debug = {
            "mode": "pure_ai",
            "family": "rl",
            "q_vals": [round(float(v), 3) for v in q_vals[:7]],
            "action": action.name if idx < 6 else "THROW",
            "compute": {"ops": 1, "detail": "dueling_dqn_pure"},
            "rationale": "argmax Q (100% sieć, bez search)",
        }
        return action

    def _fit_policy(self, obs: tuple[np.ndarray, np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
        spatial, scalars = obs
        if spatial.shape[0] == SPATIAL_CH:
            spatial = np.concatenate([spatial] * FRAME_STACK, axis=0)
        if scalars.shape[0] == SCALAR_DIM:
            scalars = np.concatenate([scalars] * FRAME_STACK, axis=0)
        return spatial, scalars

    def _observation(self, state: GameState, me: int) -> tuple[np.ndarray, np.ndarray]:
        rt = getattr(state, "rt", None) or {}
        raw = rt.get("raw_obs")
        if raw is not None:
            return raw
        return self._state_to_observation(state, me)

    def _q_values(self, spatial: np.ndarray, scalars: np.ndarray) -> np.ndarray:
        if isinstance(self.policy, NumpyPolicy):
            return self.policy.forward(spatial, scalars)
        try:
            import torch
            sp_t = torch.from_numpy(spatial).unsqueeze(0).float()
            sc_t = torch.from_numpy(scalars).unsqueeze(0).float()
            return self.policy(sp_t, sc_t).detach().cpu().numpy().ravel()
        except Exception:
            return np.zeros(7, dtype=np.float32)

    def _state_to_observation(self, state: GameState, me: int) -> tuple[np.ndarray, np.ndarray]:
        """Fallback classic / brak raw_obs — skale zbliżone do extract_observation."""
        w, h = state.width, state.height
        off_x = (CANONICAL_W - w) // 2
        off_y = (CANONICAL_H - h) // 2

        spatial = np.zeros((SPATIAL_CH, CANONICAL_H, CANONICAL_W), dtype=np.float32)
        spatial[0, :, :] = 1.0
        spatial[0, off_y : off_y + h, off_x : off_x + w] = 0.0

        from bomberman.engine.state import BOX, WALL
        from bomberman.realtime.env_rt import FLOOR_CODE, ITEM_CODE

        for y in range(h):
            row_base = y * w
            ty = off_y + y
            for x in range(w):
                tx = off_x + x
                v = state.grid[row_base + x]
                if v == WALL:
                    spatial[0, ty, tx] = 1.0
                elif v == BOX:
                    spatial[1, ty, tx] = 1.0

        me_p = None
        for p in state.players:
            if p.id == me:
                me_p = p
            if not p.alive:
                continue
            ch = 2 if p.id == me else 3
            px_grid = off_x + p.x
            py_grid = off_y + p.y
            ix0, iy0 = int(math.floor(px_grid)), int(math.floor(py_grid))
            fx, fy = px_grid - ix0, py_grid - iy0
            if abs(fx) < 1e-6 and abs(fy) < 1e-6:
                tx, ty = int(round(px_grid)), int(round(py_grid))
                if 0 <= ty < CANONICAL_H and 0 <= tx < CANONICAL_W:
                    spatial[ch, ty, tx] = 1.0
            else:
                for (ix, iy, wt) in (
                    (ix0, iy0, (1.0 - fx) * (1.0 - fy)),
                    (ix0 + 1, iy0, fx * (1.0 - fy)),
                    (ix0, iy0 + 1, (1.0 - fx) * fy),
                    (ix0 + 1, iy0 + 1, fx * fy),
                ):
                    if 0 <= iy < CANONICAL_H and 0 <= ix < CANONICAL_W and wt > 0:
                        spatial[ch, iy, ix] = max(spatial[ch, iy, ix], float(wt))

        bomb_timer_scale = float(max(1, self.cfg.bomb_timer))
        for b in state.bombs:
            tx = int(round(off_x + b.x))
            ty = int(round(off_y + b.y))
            norm_fuse = max(0.01, min(1.0, float(b.timer) / bomb_timer_scale))
            if 0 <= ty < CANONICAL_H and 0 <= tx < CANONICAL_W:
                spatial[6, ty, tx] = norm_fuse
                if abs(b.vx) > 0.01 or abs(b.vy) > 0.01:
                    spatial[7, ty, tx] = max(-1.0, min(1.0, b.vx / 6.0))
                    spatial[8, ty, tx] = max(-1.0, min(1.0, b.vy / 6.0))

        flame_scale = float(max(1, getattr(self.cfg, "flame_duration", 2)))
        for cell_key, rem in state.flames.items():
            if isinstance(cell_key, int):
                cx = cell_key % w
                cy = cell_key // w
            else:
                cx = getattr(cell_key, "x", 0)
                cy = getattr(cell_key, "y", 0)
            tx, ty = off_x + cx, off_y + cy
            if 0 <= ty < CANONICAL_H and 0 <= tx < CANONICAL_W:
                spatial[9, ty, tx] = min(1.0, float(rem) / flame_scale)

        if getattr(state, "items", None):
            for it in state.items:
                tx, ty = off_x + it.x, off_y + it.y
                if 0 <= ty < CANONICAL_H and 0 <= tx < CANONICAL_W:
                    spatial[10, ty, tx] = ITEM_CODE.get(it.kind, 0.1)

        if getattr(state, "floor", None):
            for y in range(h):
                row_base = y * w
                ty = off_y + y
                for x in range(w):
                    tx = off_x + x
                    fl = state.floor[row_base + x]
                    spatial[11, ty, tx] = FLOOR_CODE.get(fl, 0.0)

        scalars = np.zeros(SCALAR_DIM, dtype=np.float32)
        if me_p is not None:
            max_b = getattr(me_p, "custom_max_bombs", None) or self.cfg.max_bombs
            rad = getattr(me_p, "custom_bomb_radius", None) or self.cfg.bomb_radius
            kick = 1.0 if getattr(me_p, "can_kick", self.cfg.physics.kick) else 0.0
            throw = 1.0 if getattr(me_p, "can_throw", False) else 0.0
            spd = 4.0
            if hasattr(me_p, "stats"):
                max_b = me_p.stats.max_bombs
                rad = me_p.stats.radius
                spd = me_p.stats.speed
                kick = 1.0 if me_p.stats.can_kick else 0.0
                throw = me_p.stats.throw_range / 3.0
            scalars[0] = max_b / 6.0
            scalars[1] = rad / 6.0
            scalars[2] = spd / 6.4
            scalars[3] = kick
            scalars[4] = throw
            scalars[5] = me_p.bombs_used / max(1, max_b)
            scalars[6] = getattr(me_p, "throw_cd", 0.0) / 0.4
            scalars[7] = max(-1.0, min(1.0, getattr(me_p, "vx", 0.0) / 6.4))
            scalars[8] = max(-1.0, min(1.0, getattr(me_p, "vy", 0.0) / 6.4))
            scalars[9] = max(0.0, 1.0 - state.tick / max(1, self.cfg.max_ticks))

        return spatial, scalars


class RtPureAiDriver:
    """Sterownik 60 Hz: 100% czysta sieć (argmax + wyłącznie maska reguł silnika, bez BotDrivera)."""

    def __init__(
        self,
        pid: int,
        policy: Any | None = None,
        frame_skip: int | None = None,
    ) -> None:
        self.pid = pid
        self.policy = policy if policy is not None else load_pure_ai_policy()
        self._is_recurrent = bool(getattr(self.policy, "is_recurrent", False))
        self.frame_skip = frame_skip if frame_skip is not None else (4 if self._is_recurrent else 6)
        self.step_counter = 0
        self.stack = FrameStack()
        self._h: np.ndarray | None = self.policy.zero_hidden() if self._is_recurrent else None
        self.traces: list[dict[str, Any]] = []
        self.debug: dict[str, Any] = {"mode": "pure_ai", "family": "rl", "rationale": "argmax sieci"}

    def reset_state(self) -> None:
        self.step_counter = 0
        self.stack.reset()
        if self._is_recurrent:
            self._h = self.policy.zero_hidden()

    def update(self, game: RtGame) -> None:
        p = game.state.players[self.pid] if self.pid < len(game.state.players) else None
        if not p or not p.alive:
            return

        if self.step_counter % self.frame_skip == 0:
            t0 = time.perf_counter()
            if self._is_recurrent:
                sp, sc, mask = extract_observation_v2(game, self.pid)
                assert self._h is not None
                act_idx, self._h, masked_logits = self.policy.act(sp, sc, self._h, mask, deterministic=True)
                vals = {name: round(float(masked_logits[i]), 3) for i, name in enumerate(ACTION_NAMES) if mask[i]}
            else:
                raw_sp, raw_sc = extract_observation(game, self.pid)
                spatial, scalars = self.stack.push(self.pid, raw_sp, raw_sc)
                try:
                    act_idx = int(self.policy.act(spatial, scalars, epsilon=0.0))
                except Exception:
                    act_idx = ACTION_STAY
                vals = {}
            wall_ms = (time.perf_counter() - t0) * 1000.0

            apply_action(game, self.pid, act_idx)   # ta sama funkcja co w treningu

            compute = {"ops": 1, "wall_ms": round(wall_ms, 4), "cpu_ms": round(wall_ms, 4), "rss_kb": 0.0}
            self.traces.append(compute)
            self.debug = {
                "mode": "pure_ai",
                "family": "rl",
                "action": int(act_idx),
                "values": vals,
                "rationale": "argmax PPO (ResNet+GRU, 100% AI)" if self._is_recurrent else "argmax Q",
                "compute": compute,
            }

        self.step_counter += 1
