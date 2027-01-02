"""Architektura ActorCriticResNetGRU dla 100% Pure AI (PyTorch — trening i eksport do NumPy).

Parametry (domyślnie n_blocks=2, c_hid=32, gru_dim=128):
- Parametry: ok. 492 tys. (domyślne) / ok. 854 tys. (configs/train_ppo_rt.json).
- Pole recepcyjne: 11x11 przy 2 blokach, 19x19 przy 4 (cała plansza).
- Okno cech 7x7 wokół gracza (`local_radius`) uniezależnia decyzje od położenia na planszy.
- Trening optymalizuje wyłącznie politykę i krytyka na podstawie wyniku rozgrywki.
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
from typing import Any
from uuid import uuid4

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.distributions import Categorical

from bomberman.realtime.obs_rt import CANONICAL_H, NUM_ACTIONS, OBS_CONTRACT_VERSION, OBS_SCALAR_DIM, OBS_SPATIAL_CH

def _ortho_init(layer: nn.Module, gain: float = math.sqrt(2.0)) -> nn.Module:
    if isinstance(layer, (nn.Conv2d, nn.Linear)):
        nn.init.orthogonal_(layer.weight, gain=gain)
        if layer.bias is not None:
            nn.init.zeros_(layer.bias)
    return layer


class ResBlock(nn.Module):
    """Lekki blok rezydualny 3x3 bez BatchNorm (pełny parytet PyTorch <-> NumPy)."""

    def __init__(self, channels: int) -> None:
        super().__init__()
        self.conv1 = _ortho_init(nn.Conv2d(channels, channels, kernel_size=3, padding=1), gain=math.sqrt(2.0))
        self.conv2 = _ortho_init(nn.Conv2d(channels, channels, kernel_size=3, padding=1), gain=0.5)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        out = F.relu(self.conv1(x))
        out = self.conv2(out)
        return F.relu(x + out)


class ActorCriticResNetGRU(nn.Module):
    def __init__(
        self,
        in_channels: int = OBS_SPATIAL_CH,
        in_scalars: int = OBS_SCALAR_DIM,
        num_actions: int = NUM_ACTIONS,
        c_hid: int = 32,
        n_blocks: int = 2,
        c_comp: int = 4,
        gru_dim: int = 128,
        spatial_hw: int = CANONICAL_H,
        local_radius: int = 3,
        enemy_local_radius: int = 0,
    ) -> None:
        super().__init__()
        self.config: dict[str, Any] = {
            "arch": "resnet_gru_v2",
            "obs_contract_version": OBS_CONTRACT_VERSION,
            "trained_with_mask": False,
            "in_channels": in_channels,
            "in_scalars": in_scalars,
            "num_actions": num_actions,
            "c_hid": c_hid,
            "n_blocks": n_blocks,
            "c_comp": c_comp,
            "gru_dim": gru_dim,
            "spatial_hw": spatial_hw,
            "local_radius": local_radius,
            "enemy_local_radius": enemy_local_radius,
        }
        self.num_actions = num_actions
        self.gru_dim = gru_dim
        self.n_blocks = n_blocks

        self.stem = _ortho_init(nn.Conv2d(in_channels, c_hid, kernel_size=3, padding=1))
        self.blocks = nn.ModuleList([ResBlock(c_hid) for _ in range(n_blocks)])
        self.comp = _ortho_init(nn.Conv2d(c_hid, c_comp, kernel_size=1))

        flat_dim = c_comp * spatial_hw * spatial_hw
        self.spatial_fc = _ortho_init(nn.Linear(flat_dim, 128))
        self.scalar_fc = _ortho_init(nn.Linear(in_scalars, 64))
        # Okno cech wokół gracza: ta sama sytuacja daje te same cechy w każdym miejscu planszy.
        # Zerowe wagi startowe: po dołożeniu do wytrenowanej sieci jej decyzje się nie zmieniają.
        self.local_radius = local_radius
        if local_radius > 0:
            self.local_fc = nn.Linear(c_hid * (2 * local_radius + 1) ** 2, 128, bias=False)
            nn.init.zeros_(self.local_fc.weight)
        # Okno cech wokół najbliższego żywego rywala: rozpoznawanie pułapek i korytarzy ucieczki wroga
        # niezależnie od miejsca na planszy. Zerowe wagi startowe zachowują 100% decyzji sprzed upgrade'u.
        self.enemy_local_radius = enemy_local_radius
        if enemy_local_radius > 0:
            self.enemy_local_fc = nn.Linear(c_hid * (2 * enemy_local_radius + 1) ** 2, 128, bias=False)
            nn.init.zeros_(self.enemy_local_fc.weight)

        self.gru = nn.GRUCell(128 + 64, gru_dim)
        for name, param in self.gru.named_parameters():
            if "weight" in name:
                nn.init.orthogonal_(param)
            elif "bias" in name:
                nn.init.zeros_(param)

        self.actor = _ortho_init(nn.Linear(gru_dim, num_actions), gain=0.01)
        self.critic = _ortho_init(nn.Linear(gru_dim, 1), gain=1.0)

    def initial_state(self, batch_size: int, device: torch.device | str = "cpu") -> torch.Tensor:
        return torch.zeros(batch_size, self.gru_dim, dtype=torch.float32, device=device)

    @staticmethod
    def _gather_window(
        padded_flat: torch.Tensor,
        c: int,
        ww: int,
        rows: torch.Tensor,
        cols: torch.Tensor,
        r: int,
    ) -> torch.Tensor:
        n = rows.shape[0]
        k = 2 * r + 1
        off = torch.arange(k, device=padded_flat.device)
        r_idx = rows.unsqueeze(1) + off
        c_idx = cols.unsqueeze(1) + off
        flat = (r_idx.unsqueeze(2) * (ww + 2 * r) + c_idx.unsqueeze(1)).reshape(n, 1, k * k)
        return padded_flat.gather(2, flat.expand(n, c, k * k)).flatten(1)

    @staticmethod
    def _window_at(trunk: torch.Tensor, rows: torch.Tensor, cols: torch.Tensor, r: int) -> torch.Tensor:
        """Wycinek (2r+1)x(2r+1) mapy cech `trunk` ze środkiem w podanych komórkach (rows, cols)."""
        _, c, _, ww = trunk.shape
        padded = F.pad(trunk, (r, r, r, r)).flatten(2)
        return ActorCriticResNetGRU._gather_window(padded, c, ww, rows, cols, r)

    @staticmethod
    def _me_center(spatial: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        """Dokładny ciągły środek gracza (gy, gx) z kanału 2 (środek masy bilinearnego splatu)."""
        me_plane = spatial[:, 2].float()
        hh, ww = me_plane.shape[1], me_plane.shape[2]
        mass = me_plane.sum(dim=(1, 2))
        has_me = mass > 1e-6
        safe_mass = mass.clamp_min(1e-6)
        ys = torch.arange(hh, device=me_plane.device, dtype=torch.float32).view(1, hh, 1)
        xs = torch.arange(ww, device=me_plane.device, dtype=torch.float32).view(1, 1, ww)
        gy = (me_plane * ys).sum(dim=(1, 2)) / safe_mass
        gx = (me_plane * xs).sum(dim=(1, 2)) / safe_mass
        return gy, gx, has_me

    def _local_window(
        self,
        spatial: torch.Tensor,
        trunk: torch.Tensor,
        *,
        center: tuple[torch.Tensor, torch.Tensor, torch.Tensor] | None = None,
    ) -> torch.Tensor:
        """Wycinek (2r+1)x(2r+1) mapy cech ze środkiem w polu gracza (zgodny z int(x + 0.5))."""
        hh, ww = trunk.shape[2], trunk.shape[3]
        gy, gx, has_me = self._me_center(spatial) if center is None else center
        me_r = torch.floor(gy + 0.5).long().clamp(0, hh - 1)
        me_c = torch.floor(gx + 0.5).long().clamp(0, ww - 1)
        return self._window_at(trunk, me_r, me_c, self.local_radius) * has_me.to(trunk.dtype).unsqueeze(1)

    def _enemy_local_window(
        self,
        spatial: torch.Tensor,
        scalars: torch.Tensor,
        trunk: torch.Tensor,
        *,
        center: tuple[torch.Tensor, torch.Tensor, torch.Tensor] | None = None,
    ) -> torch.Tensor:
        """Wycinek (2r+1)x(2r+1) mapy cech ze środkiem w polach wszystkich żywych rywali (max-pooling po 3 slotach).

        W grach 1v1 (sloty 1..2 martwe) daje wynik identyczny co do bitu z oknem pojedynczego rywala (bo trunk >= 0),
        a w FFA 3–4p pozwala widzieć jednocześnie lokalne otoczenie wszystkich żywych przeciwników.
        """
        _, c, hh, ww = trunk.shape
        gy, gx, has_me = self._me_center(spatial) if center is None else center
        has_me_t = has_me.to(trunk.dtype).unsqueeze(1)
        er_r = self.enemy_local_radius
        padded_flat = F.pad(trunk, (er_r, er_r, er_r, er_r)).flatten(2)
        pooled: torch.Tensor | None = None
        for slot in range(3):
            base = 18 + slot * 10
            er = torch.floor(gy + scalars[:, base + 9].float() * hh + 0.5).long().clamp(0, hh - 1)
            ec = torch.floor(gx + scalars[:, base + 8].float() * ww + 0.5).long().clamp(0, ww - 1)
            alive = (scalars[:, base] > 0.5).to(trunk.dtype).unsqueeze(1) * has_me_t
            win = self._gather_window(padded_flat, c, ww, er, ec, er_r) * alive
            pooled = win if pooled is None else torch.maximum(pooled, win)
        assert pooled is not None
        return pooled

    def encode_frame(self, spatial: torch.Tensor, scalars: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        x = F.relu(self.stem(spatial))
        for blk in self.blocks:
            x = blk(x)
        trunk_feat = x
        c = F.relu(self.comp(x))
        sp_in = self.spatial_fc(torch.flatten(c, start_dim=1))
        center = self._me_center(spatial) if (self.local_radius > 0 or self.enemy_local_radius > 0) else None
        if self.local_radius > 0:
            sp_in = sp_in + self.local_fc(self._local_window(spatial, trunk_feat, center=center))
        if self.enemy_local_radius > 0:
            sp_in = sp_in + self.enemy_local_fc(self._enemy_local_window(spatial, scalars, trunk_feat, center=center))
        sp_f = F.relu(sp_in)
        sc_f = F.relu(self.scalar_fc(scalars))
        return torch.cat([sp_f, sc_f], dim=1), trunk_feat

    def forward_step(
        self,
        spatial: torch.Tensor,
        scalars: torch.Tensor,
        h: torch.Tensor,
        *,
        amp: bool = False,
    ) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        with torch.autocast(spatial.device.type, dtype=torch.bfloat16, enabled=amp):
            feat, _ = self.encode_frame(spatial, scalars)
        feat = feat.float()
        h_next = self.gru(feat, h)
        logits = self.actor(h_next)
        value = self.critic(h_next).squeeze(-1)
        return logits, value, h_next

    def forward_sequence(
        self,
        spatial_seq: torch.Tensor,
        scalars_seq: torch.Tensor,
        dones_seq: torch.Tensor,
        h_init: torch.Tensor,
        *,
        amp: bool = False,
        has_dones: bool | None = None,
    ) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        """Przetwarza sekwencję [T, B, ...] z resetowaniem stanu ukrytego GRU po `dones_seq`.

        `amp`: `encode_frame` w bfloat16 (identycznie jak `act_batch(..., amp=...)` przy zbieraniu danych).
        GRU i głowy aktora/krytyka pozostają w float32.
        """
        t_len, batch_sz = spatial_seq.shape[0], spatial_seq.shape[1]
        sp_flat = spatial_seq.reshape(t_len * batch_sz, *spatial_seq.shape[2:])
        sc_flat = scalars_seq.reshape(t_len * batch_sz, scalars_seq.shape[2])
        with torch.autocast(spatial_seq.device.type, dtype=torch.bfloat16, enabled=amp):
            feat_flat, _ = self.encode_frame(sp_flat, sc_flat)
        feat_flat = feat_flat.float()
        feat_seq = feat_flat.reshape(t_len, batch_sz, -1)

        use_fused = (has_dones is False) or (has_dones is None and not bool(dones_seq.any().item()))
        if use_fused:
            h_stack, h_last = torch._VF.gru(
                feat_seq.contiguous(),
                h_init.unsqueeze(0).contiguous(),
                (self.gru.weight_ih, self.gru.weight_hh, self.gru.bias_ih, self.gru.bias_hh),
                True,
                1,
                0.0,
                self.training,
                False,
                False,
            )
            h = h_last.squeeze(0)
        else:
            h = h_init
            hs: list[torch.Tensor] = []
            for t in range(t_len):
                keep = (1.0 - dones_seq[t].float()).unsqueeze(-1)
                h = self.gru(feat_seq[t], h * keep)
                hs.append(h)
            h_stack = torch.stack(hs, dim=0)

        logits = self.actor(h_stack)
        values = self.critic(h_stack).squeeze(-1)
        return logits, values, h

    @torch.no_grad()
    def act_batch(
        self,
        spatial: torch.Tensor,
        scalars: torch.Tensor,
        h: torch.Tensor,
        *,
        deterministic: bool = False,
        amp: bool = False,
    ) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
        logits, value, h_next = self.forward_step(spatial, scalars, h, amp=amp)
        dist = Categorical(logits=logits)
        action = logits.argmax(dim=-1) if deterministic else dist.sample()
        log_prob = dist.log_prob(action)
        return action, log_prob, value, h_next

    def save_checkpoint(
        self,
        path: str | Path,
        *,
        optimizer: torch.optim.Optimizer | None = None,
        meta: dict[str, Any] | None = None,
    ) -> None:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        payload: dict[str, Any] = {
            "config": self.config,
            "state_dict": self.state_dict(),
            "meta": meta or {},
        }
        if optimizer is not None:
            payload["optimizer_state_dict"] = optimizer.state_dict()
        tag = f"{os.getpid()}.{uuid4().hex}"
        tmp = p.with_name(f"{p.name}.tmp.{tag}")
        try:
            torch.save(payload, tmp)
            tmp.replace(p)
        except Exception:
            tmp.unlink(missing_ok=True)
            raise
        meta_path = p.with_suffix(".meta.json")
        meta_tmp = meta_path.with_name(f"{meta_path.name}.tmp.{tag}")
        try:
            with open(meta_tmp, "w", encoding="utf-8") as f:
                json.dump({"config": self.config, **(meta or {})}, f, ensure_ascii=False, indent=2)
            meta_tmp.replace(meta_path)
        except Exception:
            meta_tmp.unlink(missing_ok=True)
            raise

    @classmethod
    def load_checkpoint(
        cls,
        path: str | Path,
        map_location: str = "cpu",
    ) -> tuple[ActorCriticResNetGRU, dict[str, Any], dict[str, Any] | None]:
        payload = torch.load(path, map_location=map_location, weights_only=True)
        cfg = dict(payload["config"])
        cfg.pop("arch", None)
        has_contract = "obs_contract_version" in cfg
        raw_contract = cfg.pop("obs_contract_version", None)
        has_mask = "trained_with_mask" in cfg
        raw_mask = cfg.pop("trained_with_mask", None)
        cfg.setdefault("local_radius", 0)   # wagi sprzed dodania okna wokół gracza
        cfg.setdefault("enemy_local_radius", 0)
        model = cls(**cfg)
        model.config["obs_contract_version"] = (
            int(raw_contract) if (has_contract and raw_contract is not None) else None
        )
        if has_mask and raw_mask is not None:
            model.config["trained_with_mask"] = bool(raw_mask)
        else:
            model.config["trained_with_mask"] = (not has_contract) or (raw_contract is None)
        missing, unexpected = model.load_state_dict(payload["state_dict"], strict=False)
        if unexpected or missing:
            raise ValueError(f"niezgodne wagi checkpointu: brak {missing}, nadmiar {unexpected}")
        model.eval()
        return model, payload.get("meta", {}), payload.get("optimizer_state_dict")

    def export_numpy_weights(
        self,
        path: str | Path,
        *,
        trained_with_mask: bool | None = None,
        frame_skip: int = 4,
    ) -> None:
        """Eksportuje politykę do NumPy wraz z faktycznymi metadanymi kontraktu obserwacji i maskowania."""
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        eff_mask = (
            bool(self.config.get("trained_with_mask", False))
            if trained_with_mask is None
            else bool(trained_with_mask)
        )
        contract_ver = self.config.get("obs_contract_version")
        weights: dict[str, np.ndarray] = {
            "meta_in_channels": np.array([int(self.config["in_channels"])], dtype=np.int32),
            "meta_in_scalars": np.array([int(self.config["in_scalars"])], dtype=np.int32),
            "meta_trained_with_mask": np.array([1 if eff_mask else 0], dtype=np.int32),
            "meta_n_blocks": np.array([self.n_blocks], dtype=np.int32),
            "meta_gru_dim": np.array([self.gru_dim], dtype=np.int32),
            "meta_num_actions": np.array([self.num_actions], dtype=np.int32),
            "meta_local_radius": np.array([self.local_radius], dtype=np.int32),
            "meta_enemy_local_radius": np.array([self.enemy_local_radius], dtype=np.int32),
            "meta_frame_skip": np.array([int(frame_skip)], dtype=np.int32),
        }
        if contract_ver is not None:
            weights["meta_obs_contract_version"] = np.array([int(contract_ver)], dtype=np.int32)
        for k, v in self.state_dict().items():
            if k.startswith("critic."):
                continue
            weights[k] = v.detach().float().cpu().numpy()
        tmp = p.with_name(f"{p.name}.tmp.{os.getpid()}.{uuid4().hex}.npz")
        try:
            np.savez_compressed(tmp, **weights)
            tmp.replace(p)
        except Exception:
            tmp.unlink(missing_ok=True)
            raise
