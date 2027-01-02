"""Inferencja Pure AI w czystym NumPy (bez PyTorcha przy starcie meczu / serwera)."""

from __future__ import annotations

import math
import threading
from collections import OrderedDict
from contextlib import nullcontext
from pathlib import Path
from typing import Any

import numpy as np

from bomberman.realtime.obs_rt import NUM_ACTIONS, OBS_CONTRACT_VERSION, OBS_SCALAR_DIM, OBS_SPATIAL_CH

# Cache: (resolved_path, mtime_ns) -> polityka. Limit, bo przy długim treningu liga ma dziesiątki wag, a procesów jest 16
_RECURRENT_NPZ_CACHE: OrderedDict[tuple[str, int], NumpyRecurrentPolicy] = OrderedDict()
_CACHE_LIMIT = 24


_TLS = threading.local()
_F32_ZERO = np.float32(0.0)
_F32_ONE = np.float32(1.0)
_F32_M30 = np.float32(-30.0)
_F32_30 = np.float32(30.0)


def _conv3x3_gemm(x: np.ndarray, w_mat: np.ndarray, b: np.ndarray) -> np.ndarray:
    c_in, h, w_in = x.shape
    hw = h * w_in
    bufs: dict[tuple[int, int, int], tuple[np.ndarray, np.ndarray]] | None = getattr(_TLS, "conv_bufs", None)
    if bufs is None:
        bufs = {}
        _TLS.conv_bufs = bufs
    key = (c_in, h, w_in)
    pair = bufs.get(key)
    if pair is None:
        padded = np.zeros((c_in, h + 2, w_in + 2), dtype=np.float32)
        cols = np.empty((c_in * 9, hw), dtype=np.float32)
        bufs[key] = (padded, cols)
    else:
        padded, cols = pair
    padded[:, 1 : h + 1, 1 : w_in + 1] = x
    cols_3d = cols.reshape(c_in, 9, hw)
    idx = 0
    for dy in range(3):
        for dx in range(3):
            cols_3d[:, idx, :] = padded[:, dy : dy + h, dx : dx + w_in].reshape(c_in, hw)
            idx += 1
    out = w_mat @ cols
    out += b[:, None]
    return out.reshape(w_mat.shape[0], h, w_in)


class NumpyRecurrentPolicy:
    """Czysta inferencja NumPy dla ActorCriticResNetGRU (<2 ms/decyzję, bez PyTorcha)."""

    def __init__(self, weights_path: str | Path | None = None, *, _data: Any = None, allow_legacy: bool = False) -> None:
        if _data is None and weights_path is None:
            raise ValueError("weights_path lub _data jest wymagane")
        cm = nullcontext(_data) if _data is not None else np.load(weights_path)
        with cm as data:
            if "meta_gru_dim" not in data:
                raise ValueError(f"{weights_path}: to nie są wagi sieci ResNet+GRU")
            self.n_blocks = int(data["meta_n_blocks"][0])
            self.gru_dim = int(data["meta_gru_dim"][0])
            self.num_actions = int(data["meta_num_actions"][0])
            self.frame_skip = int(data["meta_frame_skip"][0]) if "meta_frame_skip" in data else 4
            self.local_radius = int(data["meta_local_radius"][0]) if "meta_local_radius" in data else 0
            self.local_w = data["local_fc.weight"].astype(np.float32) if self.local_radius > 0 else None
            self.enemy_local_radius = int(data["meta_enemy_local_radius"][0]) if "meta_enemy_local_radius" in data else 0
            self.enemy_local_w = data["enemy_local_fc.weight"].astype(np.float32) if self.enemy_local_radius > 0 else None

            stem_w = data["stem.weight"].astype(np.float32)
            self.stem_w = stem_w.reshape(stem_w.shape[0], -1)
            self.in_channels = int(stem_w.shape[1])   # starsze wagi znają tylko początek obserwacji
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
            self.in_scalars = int(self.scalar_fc_w.shape[1])

            self.gru_w_ih = data["gru.weight_ih"].astype(np.float32)
            self.gru_b_ih = data["gru.bias_ih"].astype(np.float32)
            self.gru_w_hh = data["gru.weight_hh"].astype(np.float32)
            self.gru_b_hh = data["gru.bias_hh"].astype(np.float32)

            self.actor_w = data["actor.weight"].astype(np.float32)
            self.actor_b = data["actor.bias"].astype(np.float32)

            self.obs_contract_version: int | None = (
                int(data["meta_obs_contract_version"][0]) if "meta_obs_contract_version" in data else None
            )
            self.trained_with_mask: bool = (
                bool(int(data["meta_trained_with_mask"][0])) if "meta_trained_with_mask" in data else True
            )
        mismatch: list[str] = []
        if self.obs_contract_version != OBS_CONTRACT_VERSION:
            mismatch.append(f"wersja kontraktu={self.obs_contract_version!r} (oczekiwano {OBS_CONTRACT_VERSION})")
        if self.trained_with_mask:
            mismatch.append("model trenowany z maską legalności (wymagany brak maski)")
        if self.in_channels != OBS_SPATIAL_CH:
            mismatch.append(f"kanały={self.in_channels} (oczekiwano {OBS_SPATIAL_CH})")
        if self.in_scalars != OBS_SCALAR_DIM:
            mismatch.append(f"skalary={self.in_scalars} (oczekiwano {OBS_SCALAR_DIM})")
        if self.num_actions != NUM_ACTIONS:
            mismatch.append(f"akcje={self.num_actions} (oczekiwano {NUM_ACTIONS})")
        self.is_legacy = bool(mismatch)
        self.legacy_reasons = tuple(mismatch)
        self.contract_info: dict[str, Any] = {
            "obs_contract_version": self.obs_contract_version,
            "in_channels": self.in_channels,
            "in_scalars": self.in_scalars,
            "num_actions": self.num_actions,
            "trained_with_mask": self.trained_with_mask,
            "frame_skip": self.frame_skip,
            "is_legacy": self.is_legacy,
        }
        if self.is_legacy and not allow_legacy:
            raise ValueError(
                f"{weights_path}: niezgodny historyczny format wag Pure AI ({'; '.join(mismatch)}). "
                "Wytrenuj zgodny model bez maski albo jawnie włącz tryb archiwalny (allow_legacy=True)."
            )

        # Zabezpiecz tablice wag przed przypadkową mutacją we współdzielonym cache
        for arr in (
            self.local_w, self.enemy_local_w, self.stem_w, self.stem_b,
            self.comp_w, self.comp_b, self.spatial_fc_w, self.spatial_fc_b,
            self.scalar_fc_w, self.scalar_fc_b, self.gru_w_ih, self.gru_b_ih,
            self.gru_w_hh, self.gru_b_hh, self.actor_w, self.actor_b,
        ):
            if arr is not None:
                arr.flags.writeable = False
        for b_tuple in self.blocks:
            for arr in b_tuple:
                arr.flags.writeable = False
        self._ys_15 = np.arange(15, dtype=np.float32)[:, None]
        self._xs_15 = np.arange(15, dtype=np.float32)[None, :]
        self._ys_15.flags.writeable = False
        self._xs_15.flags.writeable = False

    @classmethod
    def load(
        cls,
        weights_path: str | Path,
        *,
        use_cache: bool = True,
        allow_legacy: bool = False,
    ) -> NumpyRecurrentPolicy:
        path = Path(weights_path)
        key_path = str(path.resolve())
        try:
            mtime = path.stat().st_mtime_ns
        except OSError:
            mtime = -1
        cache_key = (key_path, mtime)
        if use_cache and mtime >= 0 and cache_key in _RECURRENT_NPZ_CACHE:
            _RECURRENT_NPZ_CACHE.move_to_end(cache_key)
            cached = _RECURRENT_NPZ_CACHE[cache_key]
            if cached.is_legacy and not allow_legacy:
                raise ValueError(
                    f"{weights_path}: niezgodny historyczny format wag Pure AI ({'; '.join(cached.legacy_reasons)}). "
                    "Wytrenuj zgodny model bez maski albo jawnie włącz tryb archiwalny (allow_legacy=True)."
                )
            return cached
        policy = cls(path, allow_legacy=allow_legacy)
        if use_cache and mtime >= 0:
            _RECURRENT_NPZ_CACHE[cache_key] = policy
            while len(_RECURRENT_NPZ_CACHE) > _CACHE_LIMIT:
                _RECURRENT_NPZ_CACHE.popitem(last=False)
        return policy

    def zero_hidden(self) -> np.ndarray:
        return np.zeros(self.gru_dim, dtype=np.float32)

    def forward_step(
        self,
        spatial: np.ndarray,
        scalars: np.ndarray,
        h: np.ndarray,
    ) -> tuple[np.ndarray, np.ndarray]:
        spatial, scalars = spatial[: self.in_channels], scalars[: self.in_scalars]
        z = np.maximum(_conv3x3_gemm(spatial, self.stem_w, self.stem_b), _F32_ZERO)
        for w1, b1, w2, b2 in self.blocks:
            res = np.maximum(_conv3x3_gemm(z, w1, b1), _F32_ZERO)
            res = _conv3x3_gemm(res, w2, b2)
            z = np.maximum(z + res, _F32_ZERO)

        c_hid, hh, ww = z.shape
        comp = np.maximum(self.comp_w @ z.reshape(c_hid, hh * ww) + self.comp_b[:, None], _F32_ZERO)
        sp_in = self.spatial_fc_w @ comp.ravel() + self.spatial_fc_b
        if self.local_w is not None or self.enemy_local_w is not None:
            me_plane = spatial[2].astype(np.float32, copy=False)
            mass = np.float32(np.sum(me_plane))
            has_me = float(mass) > 1e-6
            if has_me:
                ys = self._ys_15 if hh == 15 else np.arange(hh, dtype=np.float32)[:, None]
                xs = self._xs_15 if ww == 15 else np.arange(ww, dtype=np.float32)[None, :]
                gy = np.float32(np.sum(me_plane * ys) / mass)
                gx = np.float32(np.sum(me_plane * xs) / mass)
                r_pad = max(
                    self.local_radius if self.local_w is not None else 0,
                    self.enemy_local_radius if self.enemy_local_w is not None else 0,
                )
                z_pad: np.ndarray | None = None
                if self.local_w is not None:
                    r = self.local_radius
                    z_pad = np.pad(z, ((0, 0), (r_pad, r_pad), (r_pad, r_pad)))
                    pad_off = r_pad - r
                    cy = max(0, min(hh - 1, int(math.floor(float(gy) + 0.5))))
                    cx = max(0, min(ww - 1, int(math.floor(float(gx) + 0.5))))
                    win = z_pad[:, cy + pad_off : cy + pad_off + 2 * r + 1, cx + pad_off : cx + pad_off + 2 * r + 1]
                    sp_in = sp_in + self.local_w @ win.ravel()
                if self.enemy_local_w is not None:
                    er = self.enemy_local_radius
                    pad_off = r_pad - er
                    pooled_ewin = None
                    for slot in range(3):
                        base = 18 + slot * 10
                        if base + 9 >= scalars.shape[0] or scalars[base] <= 0.5:
                            continue
                        if z_pad is None:
                            z_pad = np.pad(z, ((0, 0), (r_pad, r_pad), (r_pad, r_pad)))
                        ey_f = np.float32(gy + np.float32(scalars[base + 9]) * np.float32(hh))
                        ex_f = np.float32(gx + np.float32(scalars[base + 8]) * np.float32(ww))
                        ey = max(0, min(hh - 1, int(math.floor(float(ey_f) + 0.5))))
                        ex = max(0, min(ww - 1, int(math.floor(float(ex_f) + 0.5))))
                        ewin = z_pad[:, ey + pad_off : ey + pad_off + 2 * er + 1, ex + pad_off : ex + pad_off + 2 * er + 1]
                        pooled_ewin = ewin if pooled_ewin is None else np.maximum(pooled_ewin, ewin)
                    if pooled_ewin is not None:
                        sp_in = sp_in + self.enemy_local_w @ pooled_ewin.ravel()
        sp_f = np.maximum(sp_in, _F32_ZERO)
        sc_f = np.maximum(self.scalar_fc_w @ scalars + self.scalar_fc_b, _F32_ZERO)
        feat = np.concatenate([sp_f, sc_f])

        g_dim = self.gru_dim
        gi = self.gru_w_ih @ feat + self.gru_b_ih
        gh = self.gru_w_hh @ h + self.gru_b_hh
        i_r, i_z, i_n = gi[:g_dim], gi[g_dim : 2 * g_dim], gi[2 * g_dim :]
        h_r, h_z, h_n = gh[:g_dim], gh[g_dim : 2 * g_dim], gh[2 * g_dim :]
        r = _F32_ONE / (_F32_ONE + np.exp(-np.clip(i_r + h_r, _F32_M30, _F32_30)))
        zg = _F32_ONE / (_F32_ONE + np.exp(-np.clip(i_z + h_z, _F32_M30, _F32_30)))
        n = np.tanh(i_n + r * h_n)
        h_next = ((_F32_ONE - zg) * n + zg * h).astype(np.float32, copy=False)

        logits = (self.actor_w @ h_next + self.actor_b).astype(np.float32)
        return logits, h_next

    def act(
        self,
        spatial: np.ndarray,
        scalars: np.ndarray,
        h: np.ndarray,
        *,
        deterministic: bool = True,
        rng: np.random.Generator | None = None,
    ) -> tuple[int, np.ndarray, np.ndarray]:
        logits, h_next = self.forward_step(spatial, scalars, h)
        if deterministic:
            act_idx = int(np.argmax(logits))
        else:
            shifted = logits - float(np.max(logits))
            probs = np.exp(shifted)
            probs_sum = float(np.sum(probs))
            probs = probs / probs_sum if probs_sum > 0.0 else np.ones_like(probs) / len(probs)
            gen = rng if rng is not None else np.random.default_rng()
            act_idx = int(gen.choice(self.num_actions, p=probs))
        return act_idx, h_next, logits
