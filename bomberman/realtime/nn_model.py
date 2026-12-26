"""Inferencja Pure AI w czystym NumPy (bez PyTorcha przy starcie meczu / serwera).

`DuelingDQN` jest dostępny leniwie przez `from bomberman.realtime.nn_model import DuelingDQN`
(ładuje `nn_torch` + torch dopiero przy tym imporcie).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

# Cache: (resolved_path, mtime_ns) -> NumpyPolicy
_NPZ_CACHE: dict[tuple[str, int], NumpyPolicy] = {}
_RECURRENT_NPZ_CACHE: dict[tuple[str, int], NumpyRecurrentPolicy] = {}


def _conv3x3_gemm(x: np.ndarray, w_mat: np.ndarray, b: np.ndarray) -> np.ndarray:
    c_in, h, w_in = x.shape
    padded = np.pad(x, ((0, 0), (1, 1), (1, 1)), mode="constant")
    win = np.lib.stride_tricks.sliding_window_view(padded, (3, 3), axis=(1, 2))
    cols = win.transpose(0, 3, 4, 1, 2).reshape(c_in * 9, h * w_in)
    return (w_mat @ cols + b[:, None]).reshape(w_mat.shape[0], h, w_in)


class NumpyRecurrentPolicy:
    """Czysta inferencja NumPy dla ActorCriticResNetGRU (<2 ms/decyzję, bez PyTorcha)."""

    is_recurrent = True

    def __init__(self, weights_path: str | Path | None = None, *, _data: Any = None) -> None:
        if _data is not None:
            data = _data
        else:
            if weights_path is None:
                raise ValueError("weights_path lub _data jest wymagane")
            data = np.load(weights_path)
        self.n_blocks = int(data["meta_n_blocks"][0])
        self.gru_dim = int(data["meta_gru_dim"][0])
        self.num_actions = int(data["meta_num_actions"][0])
        self.local_radius = int(data["meta_local_radius"][0]) if "meta_local_radius" in data else 0
        self.local_w = data["local_fc.weight"].astype(np.float32) if self.local_radius > 0 else None

        stem_w = data["stem.weight"].astype(np.float32)
        self.stem_w = stem_w.reshape(stem_w.shape[0], -1)
        self.stem_b = data["stem.bias"].astype(np.float32)

        self.blocks: list[tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]] = []
        for i in range(self.n_blocks):
            w1 = data[f"blocks.{i}.conv1.weight"].astype(np.float32)
            b1 = data[f"blocks.{i}.conv1.bias"].astype(np.float32)
            w2 = data[f"blocks.{i}.conv2.weight"].astype(np.float32)
            b2 = data[f"blocks.{i}.conv2.bias"].astype(np.float32)
            self.blocks.append((w1.reshape(w1.shape[0], -1), b1, w2.reshape(w2.shape[0], -1), b2))

        comp_w = data["comp.weight"].astype(np.float32)
        self.comp_w = comp_w[:, :, 0, 0]
        self.comp_b = data["comp.bias"].astype(np.float32)

        self.spatial_fc_w = data["spatial_fc.weight"].astype(np.float32)
        self.spatial_fc_b = data["spatial_fc.bias"].astype(np.float32)
        self.scalar_fc_w = data["scalar_fc.weight"].astype(np.float32)
        self.scalar_fc_b = data["scalar_fc.bias"].astype(np.float32)

        self.gru_w_ih = data["gru.weight_ih"].astype(np.float32)
        self.gru_b_ih = data["gru.bias_ih"].astype(np.float32)
        self.gru_w_hh = data["gru.weight_hh"].astype(np.float32)
        self.gru_b_hh = data["gru.bias_hh"].astype(np.float32)

        self.actor_w = data["actor.weight"].astype(np.float32)
        self.actor_b = data["actor.bias"].astype(np.float32)

    @classmethod
    def is_recurrent_archive(cls, data: Any) -> bool:
        return "meta_gru_dim" in data.files if hasattr(data, "files") else ("meta_gru_dim" in data)

    @classmethod
    def load(cls, weights_path: str | Path, *, use_cache: bool = True) -> NumpyRecurrentPolicy:
        path = Path(weights_path)
        key_path = str(path.resolve())
        try:
            mtime = path.stat().st_mtime_ns
        except OSError:
            mtime = -1
        cache_key = (key_path, mtime)
        if use_cache and mtime >= 0 and cache_key in _RECURRENT_NPZ_CACHE:
            return _RECURRENT_NPZ_CACHE[cache_key]
        policy = cls(path)
        if use_cache and mtime >= 0:
            _RECURRENT_NPZ_CACHE[cache_key] = policy
        return policy

    def zero_hidden(self) -> np.ndarray:
        return np.zeros(self.gru_dim, dtype=np.float32)

    def forward_step(
        self,
        spatial: np.ndarray,
        scalars: np.ndarray,
        h: np.ndarray,
    ) -> tuple[np.ndarray, np.ndarray]:
        z = np.maximum(_conv3x3_gemm(spatial, self.stem_w, self.stem_b), 0.0)
        for w1, b1, w2, b2 in self.blocks:
            res = np.maximum(_conv3x3_gemm(z, w1, b1), 0.0)
            res = _conv3x3_gemm(res, w2, b2)
            z = np.maximum(z + res, 0.0)

        c_hid, hh, ww = z.shape
        comp = np.maximum(self.comp_w @ z.reshape(c_hid, hh * ww) + self.comp_b[:, None], 0.0)
        sp_in = self.spatial_fc_w @ comp.ravel() + self.spatial_fc_b
        if self.local_w is not None:
            r = self.local_radius
            cy, cx = divmod(int(np.argmax(spatial[2])), ww)
            win = np.pad(z, ((0, 0), (r, r), (r, r)))[:, cy : cy + 2 * r + 1, cx : cx + 2 * r + 1]
            sp_in = sp_in + self.local_w @ win.ravel()
        sp_f = np.maximum(sp_in, 0.0)
        sc_f = np.maximum(self.scalar_fc_w @ scalars + self.scalar_fc_b, 0.0)
        feat = np.concatenate([sp_f, sc_f])

        g_dim = self.gru_dim
        gi = self.gru_w_ih @ feat + self.gru_b_ih
        gh = self.gru_w_hh @ h + self.gru_b_hh
        i_r, i_z, i_n = gi[:g_dim], gi[g_dim : 2 * g_dim], gi[2 * g_dim :]
        h_r, h_z, h_n = gh[:g_dim], gh[g_dim : 2 * g_dim], gh[2 * g_dim :]
        r = 1.0 / (1.0 + np.exp(-np.clip(i_r + h_r, -30.0, 30.0)))
        zg = 1.0 / (1.0 + np.exp(-np.clip(i_z + h_z, -30.0, 30.0)))
        n = np.tanh(i_n + r * h_n)
        h_next = ((1.0 - zg) * n + zg * h).astype(np.float32)

        logits = (self.actor_w @ h_next + self.actor_b).astype(np.float32)
        return logits, h_next

    def act(
        self,
        spatial: np.ndarray,
        scalars: np.ndarray,
        h: np.ndarray,
        action_mask: np.ndarray | None = None,
        *,
        deterministic: bool = True,
        rng: np.random.Generator | None = None,
    ) -> tuple[int, np.ndarray, np.ndarray]:
        logits, h_next = self.forward_step(spatial, scalars, h)
        masked = np.where(action_mask, logits, -1e9) if action_mask is not None else logits
        if deterministic:
            act_idx = int(np.argmax(masked))
        else:
            shifted = masked - float(np.max(masked))
            probs = np.exp(shifted)
            probs_sum = float(np.sum(probs))
            probs = probs / probs_sum if probs_sum > 0.0 else np.ones_like(probs) / len(probs)
            gen = rng if rng is not None else np.random.default_rng()
            act_idx = int(gen.choice(self.num_actions, p=probs))
        return act_idx, h_next, masked


def load_any_numpy_policy(weights_path: str | Path, *, use_cache: bool = True) -> NumpyPolicy | NumpyRecurrentPolicy:
    """Automatycznie rozpoznaje architekturę pliku .npz (ResNet+GRU v2 vs legacy DuelingDQN)."""
    with np.load(weights_path) as probe:
        is_rec = NumpyRecurrentPolicy.is_recurrent_archive(probe)
    if is_rec:
        return NumpyRecurrentPolicy.load(weights_path, use_cache=use_cache)
    return NumpyPolicy.load(weights_path, use_cache=use_cache)


class NumpyPolicy:
    """Czysty silnik inferencji w NumPy — nie wymaga PyTorcha, inferencja <0.3 ms."""

    def __init__(self, weights_path: str | Path | None = None, *, _data: Any = None) -> None:
        if _data is not None:
            data = _data
        else:
            if weights_path is None:
                raise ValueError("weights_path lub _data jest wymagane")
            data = np.load(weights_path)
        self.conv1_w = data["conv1.weight"]
        self.conv1_b = data["conv1.bias"]
        self.conv2_w = data["conv2.weight"]
        self.conv2_b = data["conv2.bias"]
        self.conv3_w = data["conv3.weight"]
        self.conv3_b = data["conv3.bias"]
        self.spatial_fc_w = data["spatial_fc.weight"]
        self.spatial_fc_b = data["spatial_fc.bias"]
        self.ds_w = data["dense_scalar.weight"]
        self.ds_b = data["dense_scalar.bias"]
        self.val_fc_w = data["val_fc.weight"]
        self.val_fc_b = data["val_fc.bias"]
        self.val_out_w = data["val_out.weight"]
        self.val_out_b = data["val_out.bias"]
        self.adv_fc_w = data["adv_fc.weight"]
        self.adv_fc_b = data["adv_fc.bias"]
        self.adv_out_w = data["adv_out.weight"]
        self.adv_out_b = data["adv_out.bias"]
        self.num_actions = int(self.adv_out_w.shape[0])

    @classmethod
    def load(cls, weights_path: str | Path, *, use_cache: bool = True) -> NumpyPolicy:
        """Wczytuje `.npz` z cache'em po ścieżce i mtime."""
        path = Path(weights_path)
        key_path = str(path.resolve())
        try:
            mtime = path.stat().st_mtime_ns
        except OSError:
            mtime = -1
        cache_key = (key_path, mtime)
        if use_cache and mtime >= 0 and cache_key in _NPZ_CACHE:
            return _NPZ_CACHE[cache_key]
        policy = cls(path)
        if use_cache and mtime >= 0:
            _NPZ_CACHE[cache_key] = policy
        return policy

    def _conv2d_relu(self, x: np.ndarray, w: np.ndarray, b: np.ndarray) -> np.ndarray:
        c_in, h, w_in = x.shape
        c_out = w.shape[0]
        padded = np.pad(x, ((0, 0), (1, 1), (1, 1)), mode="constant")
        out = np.zeros((c_out, h, w_in), dtype=np.float32)
        for ky in range(3):
            for kx in range(3):
                sub = padded[:, ky : ky + h, kx : kx + w_in]
                kernel = w[:, :, ky, kx]
                out += np.tensordot(kernel, sub, axes=([1], [0]))
        out += b[:, None, None]
        return np.maximum(out, 0.0)

    def _conv1x1_relu(self, x: np.ndarray, w: np.ndarray, b: np.ndarray) -> np.ndarray:
        # w: (c_out, c_in, 1, 1)
        out = np.tensordot(w[:, :, 0, 0], x, axes=([1], [0]))
        out += b[:, None, None]
        return np.maximum(out, 0.0)

    def forward(self, spatial: np.ndarray, scalars: np.ndarray) -> np.ndarray:
        c1 = self._conv2d_relu(spatial, self.conv1_w, self.conv1_b)
        c2 = self._conv2d_relu(c1, self.conv2_w, self.conv2_b)
        c3 = self._conv1x1_relu(c2, self.conv3_w, self.conv3_b)
        flat_spatial = np.maximum(self.spatial_fc_w @ c3.ravel() + self.spatial_fc_b, 0.0)

        s_act = np.maximum(self.ds_w @ scalars + self.ds_b, 0.0)
        feat = np.concatenate([flat_spatial, s_act])

        v_hid = np.maximum(self.val_fc_w @ feat + self.val_fc_b, 0.0)
        v = self.val_out_w @ v_hid + self.val_out_b

        adv_hid = np.maximum(self.adv_fc_w @ feat + self.adv_fc_b, 0.0)
        adv = self.adv_out_w @ adv_hid + self.adv_out_b

        return v + (adv - np.mean(adv))

    def act(self, spatial: np.ndarray, scalars: np.ndarray, epsilon: float = 0.0) -> int:
        if epsilon > 0.0 and np.random.random() < epsilon:
            return int(np.random.randint(0, self.num_actions))
        q = self.forward(spatial, scalars)
        return int(np.argmax(q))


def __getattr__(name: str) -> Any:
    """Leniwy re-export `DuelingDQN` — torch ładuje się dopiero przy pierwszym użyciu."""
    if name == "DuelingDQN":
        from bomberman.realtime.nn_torch import DuelingDQN as _DQN
        globals()["DuelingDQN"] = _DQN
        return _DQN
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
