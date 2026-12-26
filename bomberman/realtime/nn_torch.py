"""Warstwa PyTorch dla Pure AI — importowana tylko przy treningu / checkpointach .pt."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

import torch
import torch.nn as nn


class DuelingDQN(nn.Module):
    """Dueling DQN na pełnej kratce 15×15. Wejście to stos klatek, bez puli 3×3."""

    def __init__(
        self,
        in_channels: int | None = None,
        in_scalars: int | None = None,
        num_actions: int = 7,
        spatial_hw: int = 15,
    ) -> None:
        from bomberman.realtime.env_rt import STACKED_SCALARS, STACKED_SPATIAL_CH

        super().__init__()
        if in_channels is None:
            in_channels = STACKED_SPATIAL_CH
        if in_scalars is None:
            in_scalars = STACKED_SCALARS
        self.num_actions = num_actions
        self.spatial_hw = spatial_hw

        self.conv1 = nn.Conv2d(in_channels, 32, kernel_size=3, padding=1)
        self.conv2 = nn.Conv2d(32, 64, kernel_size=3, padding=1)
        self.conv3 = nn.Conv2d(64, 16, kernel_size=1)
        self.relu = nn.ReLU()

        flat = 16 * spatial_hw * spatial_hw
        self.spatial_fc = nn.Linear(flat, 256)
        self.dense_scalar = nn.Linear(in_scalars, 64)
        combined_dim = 256 + 64

        self.val_fc = nn.Linear(combined_dim, 64)
        self.val_out = nn.Linear(64, 1)
        self.adv_fc = nn.Linear(combined_dim, 64)
        self.adv_out = nn.Linear(64, num_actions)

    def forward(self, spatial: torch.Tensor, scalars: torch.Tensor) -> torch.Tensor:
        x = self.relu(self.conv1(spatial))
        x = self.relu(self.conv2(x))
        x = self.relu(self.conv3(x))
        x_flat = torch.flatten(x, start_dim=1)
        x_flat = self.relu(self.spatial_fc(x_flat))

        s = self.relu(self.dense_scalar(scalars))
        feat = torch.cat([x_flat, s], dim=1)

        v = self.val_out(self.relu(self.val_fc(feat)))
        adv = self.adv_out(self.relu(self.adv_fc(feat)))
        return v + (adv - adv.mean(dim=1, keepdim=True))

    @torch.no_grad()
    def act(
        self,
        spatial: np.ndarray,
        scalars: np.ndarray,
        epsilon: float = 0.0,
        rng: np.random.Generator | None = None,
    ) -> int:
        if epsilon > 0.0:
            if rng is None:
                rng = np.random.default_rng()
            if rng.random() < epsilon:
                return int(rng.integers(0, self.num_actions))

        sp_t = torch.from_numpy(spatial).unsqueeze(0).float()
        sc_t = torch.from_numpy(scalars).unsqueeze(0).float()
        q_vals = self.forward(sp_t, sc_t)
        return int(torch.argmax(q_vals, dim=1).item())

    def save_checkpoint(self, path: str | Path, meta: dict[str, Any] | None = None) -> None:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "state_dict": self.state_dict(),
            "meta": meta or {},
            "num_actions": self.num_actions,
        }
        torch.save(payload, p)
        meta_path = p.with_suffix(".meta.json")
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(payload["meta"], f, ensure_ascii=False, indent=2)

    @classmethod
    def load_checkpoint(cls, path: str | Path, map_location: str = "cpu") -> tuple[DuelingDQN, dict[str, Any]]:
        payload = torch.load(path, map_location=map_location, weights_only=False)
        num_actions = payload.get("num_actions", 7)
        model = cls(num_actions=num_actions)
        model.load_state_dict(payload["state_dict"])
        model.eval()
        return model, payload.get("meta", {})

    def export_numpy_weights(self, path: str | Path) -> None:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        weights = {k: v.cpu().numpy() for k, v in self.state_dict().items()}
        np.savez_compressed(p, **weights)
