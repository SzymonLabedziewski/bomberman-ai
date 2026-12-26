"""Równoległy system treningowy Pure Deep RL (AlphaStar Self-Play League + PER) w czasie rzeczywistym.

Architektura:
1. Wektorowy zbieracz danych (Parallel Worker Processes):
   - N niezależnych procesów symulacji (60Hz RtGame w czystym NumPy i CPython).
   - Pełna losowość proceduralna (Domain Randomization): zmienne plansze, gęstości skrzynek,
     rodzaje podłoży (lód, piasek, trawa, podłoże mieszane) i losowe power-upy.
   - Liga pokoleniowa AlphaStar: bieżące wagi (45%), ostatnie checkpointy (35%), starsze checkpointy (20%).
   - Buforowanie N-Step (N=3) w każdym workerze i bezblokowe przesyłanie paczek przez Queue.
2. Centralny proces uczący (Learner):
   - Priorytetyzowany Bufor Powtórek (Prioritized Experience Replay - PER) oparty na SumTree.
   - Dueling Double DQN z wektoryzowanym maskowaniem kolizji ze ścianami w stanie s'.
   - Optymalizator AdamW z weight decay = 1e-4, gradient clipping 5.0.
   - Atomowe publikowanie zaktualizowanych wag live_weights.npz dla workerów.
3. System weryfikacji i ochrony przed przetrenowaniem (Anti-Overfitting & Early Stopping):
   - Stała walidacja co K epizodów na 50 ukrytych, stałych mapach testowych.
   - Automatyczna selekcja i zapis najlepszego modelu walidacyjnego (Best Val Score).
   - Rejestracja energii i parametrów w results/ai_cost_ledger.json.
"""

from __future__ import annotations

import argparse
import io
import json
import multiprocessing as mp
import os
import random
import sys
import time
from collections import deque
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import replace
from multiprocessing import shared_memory
from pathlib import Path
from typing import Any

import numpy as np
import torch
import torch.nn as nn
import torch.optim as optim

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bomberman.ai.montecarlo_bot import MonteCarloBot
from bomberman.ai.planner_bot import PlannerBot
from bomberman.realtime.bots import BotDriver
from bomberman.realtime.config import RealtimeConfig, load_realtime_config
from bomberman.realtime.env_rt import (
    ACTION_NAMES,
    CANONICAL_H,
    CANONICAL_W,
    STACKED_SCALARS,
    STACKED_SPATIAL_CH,
    RealtimeEnv,
)
from bomberman.realtime.nn_model import NumpyPolicy
from bomberman.realtime.nn_torch import DuelingDQN

DEFAULT_MODEL_DIR = Path("models/rt_pure_ai")
DEFAULT_WEIGHTS_PATH = DEFAULT_MODEL_DIR / "pure_ai_rt.npz"
DEFAULT_CHECKPOINT_PATH = DEFAULT_MODEL_DIR / "pure_ai_rt.pt"
LEAGUE_DIR = DEFAULT_MODEL_DIR / "league"
LIVE_WEIGHTS_PATH = DEFAULT_MODEL_DIR / "live_weights.npz"
LEDGER_PATH = Path("results/ai_cost_ledger.json")


def archive_fresh_start(model_dir: Path = DEFAULT_MODEL_DIR) -> Path:
    """Przenosi stare wagi/ligę do backupu — start od zera bez pasywnego lokalnego minimum."""
    stamp = time.strftime("%Y%m%d_%H%M%S")
    backup = model_dir / f"backup_before_fresh_{stamp}"
    backup.mkdir(parents=True, exist_ok=True)
    moved: list[str] = []
    for name in ("pure_ai_rt.pt", "pure_ai_rt.npz", "live_weights.npz"):
        src = model_dir / name
        if src.exists():
            dest = backup / name
            src.replace(dest)
            moved.append(name)
    league = model_dir / "league"
    if league.is_dir() and any(league.iterdir()):
        league.rename(backup / "league")
        moved.append("league/")
    (model_dir / "league").mkdir(parents=True, exist_ok=True)
    print(f"[FRESH] Zarchiwizowano do {backup}: {', '.join(moved) or '(nic do przeniesienia)'}")
    return backup


# ==============================================================================
# 1. SUM TREE & PRIORITIZED EXPERIENCE REPLAY (PER)
# ==============================================================================

class SumTree:
    """Binarne drzewo sumaryczne dla próbkowania z priorytetem O(log N)."""

    def __init__(self, capacity: int) -> None:
        self.capacity = int(capacity)
        self.tree_cap = 1 << (max(1, self.capacity - 1)).bit_length()
        self.tree = np.zeros(2 * self.tree_cap, dtype=np.float64)
        self.data_pointer = 0
        self.size = 0

    def add(self, priority: float) -> None:
        tree_idx = self.data_pointer + self.tree_cap
        self.data_pointer = (self.data_pointer + 1) % self.capacity
        self.size = min(self.size + 1, self.capacity)
        self.update(tree_idx, priority)

    def update(self, tree_idx: int, priority: float) -> None:
        if not np.isfinite(priority) or priority <= 0.0:
            priority = 1e-4
        priority = float(np.clip(priority, 1e-4, 100.0))
        self.tree[tree_idx] = priority
        idx = tree_idx // 2
        while idx >= 1:
            self.tree[idx] = self.tree[2 * idx] + self.tree[2 * idx + 1]
            idx //= 2

    def get_leaf(self, v: float) -> tuple[int, float, int]:
        idx_a, lp_a, didx_a = self.sample_leaves(np.array([v], dtype=np.float64))
        return int(idx_a[0]), float(lp_a[0]), int(didx_a[0])

    def sample_leaves(self, values: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Zejście SumTree (potęga 2) z twardą ochroną przed pustym prawym poddrzewem (brak OOB)."""
        tot = self.total_priority
        v = np.clip(np.asarray(values, dtype=np.float64), 0.0, max(0.0, tot - 1e-9))
        idx = np.ones(v.shape[0], dtype=np.int64)
        tree = self.tree
        depth = int(round(np.log2(self.tree_cap)))
        for _ in range(depth):
            left = idx * 2
            right = left + 1
            val_left = tree[left]
            val_right = tree[right]
            go_right = (v > val_left) & (val_right > 0.0)
            v = np.where(go_right, v - val_left, v)
            idx = np.where(go_right, right, left)
        data_idx = idx - self.tree_cap
        leaf_p = np.maximum(1e-4, tree[idx])
        return idx, leaf_p, data_idx

    def update_many(self, leaf_indices: np.ndarray, priorities: np.ndarray) -> None:
        """Dokładne sumowanie w górę drzewa bez dryftu float64. Ostatni zapis wygrywa przy duplikacie."""
        nodes = np.asarray(leaf_indices, dtype=np.int64)
        pri = np.clip(np.asarray(priorities, dtype=np.float64), 1e-4, 100.0)
        pri = np.where(np.isfinite(pri), pri, 1e-4)
        if nodes.size == 0:
            return
        rev = nodes[::-1]
        _, first_rev = np.unique(rev, return_index=True)
        keep = nodes.size - 1 - first_rev
        nodes = nodes[keep]
        pri = pri[keep]
        self.tree[nodes] = pri
        parents = np.unique(nodes // 2)
        while parents.size > 0 and parents[0] >= 1:
            self.tree[parents] = self.tree[2 * parents] + self.tree[2 * parents + 1]
            parents = np.unique(parents // 2)
            parents = parents[parents >= 1]

    @property
    def total_priority(self) -> float:
        if self.size == 0:
            return 0.0
        tot = float(self.tree[1])
        if not np.isfinite(tot) or tot <= 0.0:
            tot = float(np.sum(self.tree[self.tree_cap : self.tree_cap + self.size]))
            self.tree[1] = max(1e-4, tot)
        return max(1e-4, tot)


class PrioritizedReplayBuffer:
    """Wysokowydajny bufor powtórek z priorytetem błędu TD i wagami Importance Sampling."""

    def __init__(
        self,
        capacity: int = 60_000,
        alpha: float = 0.6,
        eps: float = 1e-5,
    ) -> None:
        self.capacity = capacity
        self.alpha = alpha
        self.eps = eps
        self.tree = SumTree(capacity)
        self.max_priority = 1.0

        self.spatials = np.zeros((capacity, STACKED_SPATIAL_CH, CANONICAL_H, CANONICAL_W), dtype=np.float32)
        self.scalars = np.zeros((capacity, STACKED_SCALARS), dtype=np.float32)
        self.actions = np.zeros(capacity, dtype=np.int64)
        self.rewards = np.zeros(capacity, dtype=np.float32)
        self.next_spatials = np.zeros((capacity, STACKED_SPATIAL_CH, CANONICAL_H, CANONICAL_W), dtype=np.float32)
        self.next_scalars = np.zeros((capacity, STACKED_SCALARS), dtype=np.float32)
        self.dones = np.zeros(capacity, dtype=bool)

    def push(
        self,
        sp: np.ndarray,
        sc: np.ndarray,
        a: int,
        r: float,
        n_sp: np.ndarray,
        n_sc: np.ndarray,
        d: bool,
    ) -> None:
        idx = self.tree.data_pointer
        self.spatials[idx] = sp
        self.scalars[idx] = sc
        self.actions[idx] = a
        self.rewards[idx] = r
        self.next_spatials[idx] = n_sp
        self.next_scalars[idx] = n_sc
        self.dones[idx] = d
        self.tree.add(float(np.clip(self.max_priority, 1e-4, 100.0)))

    def sample(
        self,
        batch_size: int = 64,
        beta: float = 0.4,
        *,
        pin_memory: bool = False,
    ) -> tuple[
        torch.Tensor,
        torch.Tensor,
        torch.Tensor,
        torch.Tensor,
        torch.Tensor,
        torch.Tensor,
        torch.Tensor,
        torch.Tensor,
        np.ndarray,
    ]:
        total = self.tree.total_priority
        edges = np.linspace(0.0, total, batch_size + 1, dtype=np.float64)
        span = edges[1:] - edges[:-1]
        u = np.random.random(batch_size)
        v = edges[:-1] + u * span
        bad = ~np.isfinite(v) | (span <= 0)
        v = np.where(bad, np.where(np.isfinite(edges[:-1]), edges[:-1], 0.0), v)

        leaf_indices, priorities, data_indices = self.tree.sample_leaves(v)
        data_indices = np.asarray(data_indices, dtype=np.int64)

        n = max(1, len(self))
        probs = np.clip(priorities / max(1e-6, total), 1e-8, 1.0)
        weights = (n * probs) ** (-beta)
        weights = np.nan_to_num(weights, nan=1.0, posinf=1.0, neginf=1.0)
        max_w = float(np.max(weights)) if weights.size else 1.0
        if max_w > 1e-9:
            weights /= max_w
        else:
            weights = np.ones_like(weights)

        def _tensor(arr: np.ndarray) -> torch.Tensor:
            t = torch.from_numpy(np.ascontiguousarray(arr))
            if pin_memory:
                t = t.pin_memory()
            return t

        return (
            _tensor(self.spatials[data_indices]),
            _tensor(self.scalars[data_indices]),
            _tensor(self.actions[data_indices]),
            _tensor(self.rewards[data_indices]),
            _tensor(self.next_spatials[data_indices]),
            _tensor(self.next_scalars[data_indices]),
            _tensor(self.dones[data_indices]),
            _tensor(weights.astype(np.float32)),
            leaf_indices,
        )

    def update_priorities(self, leaf_indices: np.ndarray, td_errors: np.ndarray) -> None:
        err = np.nan_to_num(np.asarray(td_errors, dtype=np.float64), nan=1.0, posinf=10.0, neginf=1.0)
        err = np.clip(np.abs(err), 0.0, 100.0)
        p = np.clip((err + self.eps) ** self.alpha, 1e-4, 100.0)
        if p.size:
            self.max_priority = max(self.max_priority, float(np.max(p)))
        self.tree.update_many(leaf_indices, p)

    def __len__(self) -> int:
        return self.tree.size


# ==============================================================================
# 2. WORKER PROCESS (PARALLEL SIMULATION IN PURE NUMPY)
# ==============================================================================

_EVAL_OPPS = ("planner", "montecarlo", "randomsafe")
_SELF_KILL_GATE = 0.25


def _eval_one_heldout_game(payload: tuple[int, int, str, str]) -> dict[str, float | int | bool | str]:
    """Jedna gra walidacyjna: 60 s, podłoże z treningu, bez premii za liczbę bomb."""
    i, base_seed, weights_path, opp_name = payload
    from bomberman.ai.baselines import RandomSafeBot
    from bomberman.ai.montecarlo_bot import MonteCarloBot
    from bomberman.ai.planner_bot import PlannerBot
    from bomberman.experiments.metrics import play_realtime_measured
    from bomberman.realtime.ai_driver import PureAiBot

    if hasattr(torch, "set_num_threads"):
        torch.set_num_threads(1)

    seed = base_seed + i * 17 + (0 if opp_name == "planner" else 1 if opp_name == "montecarlo" else 2)
    floors = ["grass", "ice", "sand", "mixed"]
    floor = floors[i % len(floors)]
    box_d = round(0.20 + 0.30 * ((i * 3) % 10) / 10.0, 2)
    val_cfg_base = replace(load_realtime_config(), powerups=True, match_seconds=60.0)
    cfg = replace(
        val_cfg_base,
        floor=floor,
        game=replace(val_cfg_base.game, box_density=box_d),
    )

    p0 = PureAiBot(cfg.game, seed=seed, weights_path=weights_path)
    if opp_name == "planner":
        opp = PlannerBot(cfg.game, seed=seed + 1)
    elif opp_name == "montecarlo":
        opp = MonteCarloBot(cfg.game, seed=seed + 1, realtime=True)
    else:
        opp = RandomSafeBot(cfg.game, seed=seed + 1)

    game, stats = play_realtime_measured(cfg, [p0, opp], seed=seed)
    p0_st = stats[0]
    bombs = float(getattr(p0_st, "bombs_placed", 0) or 0)
    w = game.winner
    return {
        "opponent": opp_name,
        "winner": int(w) if w is not None else -1,
        "survival": float(p0_st.survival_time_s),
        "bombs": bombs,
        "self_kill": bool(getattr(p0_st, "self_kill", False)),
    }


def _curriculum_phase(progress: float, *, skip_bootcamp: bool = False) -> str:
    """move → bomb → selfplay → diversity → consolidate.

    Przy resume (skip_bootcamp) start od selfplay.
    """
    p = progress
    if skip_bootcamp:
        p = 0.18 + 0.82 * progress
    if p < 0.08:
        return "move"
    if p < 0.18:
        return "bomb"
    if p < 0.55:
        return "selfplay"
    if p < 0.75:
        return "diversity"
    return "consolidate"


LIVE_SHM_BYTES = 32 * 1024 * 1024


def _unwrap_net(net: torch.nn.Module) -> torch.nn.Module:
    return getattr(net, "_orig_mod", net)


def pack_live_weights(net: torch.nn.Module) -> bytes:
    raw = _unwrap_net(net)
    weights = {k: v.detach().float().cpu().numpy() for k, v in raw.state_dict().items()}
    bio = io.BytesIO()
    np.savez(bio, **weights)
    return bio.getvalue()


def policy_from_shm(shm: shared_memory.SharedMemory, nbytes: int) -> NumpyPolicy:
    blob = bytes(shm.buf[:nbytes])
    return NumpyPolicy(_data=np.load(io.BytesIO(blob)))


def worker_simulation_loop(
    worker_id: int,
    trans_queue: mp.Queue,
    stop_event: mp.Event,
    live_weights_path: str,
    league_dir: str,
    base_seed: int,
    sparring_ratio: float = 0.15,
    global_ep: Any = None,
    total_episodes: int = 10_000,
    n_step: int = 8,
    gamma: float = 0.99,
    skip_bootcamp: bool = False,
    loadout_prob: float = 0.25,
    loadouts_from_progress: float = 0.40,
    shaping_scale: float = 1.0,
    use_pfsp: bool = False,
    live_shm_name: str = "",
    live_gen: Any = None,
    live_nbytes: Any = None,
    pfsp_stats: Any = None,
) -> None:
    """Niezależna pętla symulacji: curriculum self-play + ograniczony sparing vs algorytmy."""
    # Workery = NumPy/symulacja; nie dziedziczą --threads Learnera. Przy spawn i tak
    # importują torch — trzymaj 1 wątek BLAS/Torch na proces, żeby 12 workerów ≠ 36 wątków.
    if hasattr(torch, "set_num_threads"):
        torch.set_num_threads(1)
    np.random.seed(base_seed + worker_id * 10_000)
    random.seed(base_seed + worker_id * 10_000)

    env = RealtimeEnv(frame_skip=6, shaping_scale=shaping_scale)
    last_mtime = 0.0
    last_gen = -1
    shm: shared_memory.SharedMemory | None = None
    if live_shm_name:
        try:
            shm = shared_memory.SharedMemory(name=live_shm_name)
        except Exception:
            shm = None

    policy_p0: NumpyPolicy | None = None
    if shm is None and os.path.exists(live_weights_path):
        try:
            policy_p0 = NumpyPolicy(live_weights_path)
            last_mtime = os.path.getmtime(live_weights_path)
        except Exception:
            policy_p0 = None

    floors = ["grass", "ice", "sand", "mixed"]
    ep_count = 0
    move_scenarios = ["gym_nav", "gym_box"]
    bomb_scenarios = ["gym_box", "gym_sniper"]

    while not stop_event.is_set():
        if shm is not None and live_gen is not None and live_nbytes is not None:
            try:
                gen = int(live_gen.value)
                if gen != last_gen and gen > 0:
                    n = int(live_nbytes.value)
                    if 0 < n <= shm.size:
                        policy_p0 = policy_from_shm(shm, n)
                        last_gen = gen
            except Exception:
                pass
        elif os.path.exists(live_weights_path):
            try:
                mt = os.path.getmtime(live_weights_path)
                if mt > last_mtime:
                    policy_p0 = NumpyPolicy(live_weights_path)
                    last_mtime = mt
            except Exception:
                pass

        if policy_p0 is None:
            time.sleep(0.05)
            continue

        g_ep = int(global_ep.value) if global_ep is not None else ep_count
        progress = min(1.0, g_ep / max(1, total_episodes))
        phase = _curriculum_phase(progress, skip_bootcamp=skip_bootcamp)

        # Sparing tylko w diversity (~20%). Wcześniej i później sieć gra sama ze sobą.
        if phase == "diversity":
            eff_sparring = max(0.20, sparring_ratio)
        else:
            eff_sparring = 0.0

        seed = (base_seed + worker_id * 1_000_000 + ep_count) % 100_000_000
        box_d = round(random.uniform(0.18, 0.52), 2)
        powerup_r = round(random.uniform(0.30, 0.70), 2)
        floor = random.choice(floors)
        if phase == "consolidate":
            board = random.choice((11, 13, 15))
            match_s = random.uniform(60.0, 120.0)
        elif phase in ("move", "bomb"):
            board = 9
            match_s = 16.0
        else:
            board = 9
            match_s = random.uniform(30.0, 45.0)

        cfg = replace(
            load_realtime_config(),
            floor=floor,
            powerups=True,
            powerup_rate=powerup_r,
            match_seconds=match_s,
            game=replace(env.cfg.game, box_density=box_d, width=board, height=board),
        )
        env.cfg = cfg
        env.motion_bonus = phase in ("move", "bomb")

        is_sparring = random.random() < eff_sparring
        drivers: list[BotDriver] = []
        mirror_play = False
        policy_p1: NumpyPolicy | None = None
        opp_ckpt_name = ""

        if phase in ("move", "bomb"):
            # Mikro-scenariusze: ruch, skrzynie, snajper — same reguły gry
            scen = random.choice(move_scenarios if phase == "move" else bomb_scenarios)
            obs = env.reset(seed=seed, n_players=2, scenario=scen)
            policy_p1 = None
            mirror_play = False
        elif is_sparring:
            # Diversity: algorytmy jako przeciwnicy (dane treningowe), NIE cel overfittingu
            r_sp = random.random()
            if r_sp < 0.40:
                obs = env.reset(seed=seed, n_players=2)
                if env.game is not None:
                    opp = PlannerBot(cfg.game, seed=seed + 1)
                    drivers = [BotDriver(opp, 1, env.game, seek_items=True, sync=True)]
            elif r_sp < 0.80:
                obs = env.reset(seed=seed, n_players=2)
                if env.game is not None:
                    opp = MonteCarloBot(cfg.game, seed=seed + 1, realtime=True)
                    drivers = [BotDriver(opp, 1, env.game, seek_items=True, sync=True)]
            else:
                obs = env.reset(seed=seed, n_players=3)
                if env.game is not None:
                    opp1 = PlannerBot(cfg.game, seed=seed + 1)
                    opp2 = MonteCarloBot(cfg.game, seed=seed + 2, realtime=True)
                    drivers = [
                        BotDriver(opp1, 1, env.game, seek_items=True, sync=True),
                        BotDriver(opp2, 2, env.game, seek_items=True, sync=True),
                    ]
        else:
            # Liga: ~50% live/mirror, ~25% świeży ckpt, ~25% historyczne (PFSP → starsze)
            obs = env.reset(seed=seed, n_players=2)
            r_opp = random.random()
            ckpt_files = sorted(Path(league_dir).glob("ckpt_*.npz"))

            champ = Path(league_dir) / "champion.npz"
            if r_opp < 0.50 or not ckpt_files:
                policy_p1 = policy_p0
                mirror_play = True
            elif champ.exists() and random.random() < 0.35:
                chosen = champ
                opp_ckpt_name = chosen.name
                try:
                    policy_p1 = NumpyPolicy(chosen)
                except Exception:
                    policy_p1 = policy_p0
                    opp_ckpt_name = ""
            elif r_opp < 0.75 and len(ckpt_files) >= 1:
                chosen = ckpt_files[-1]
                opp_ckpt_name = chosen.name
                try:
                    policy_p1 = NumpyPolicy(chosen)
                except Exception:
                    policy_p1 = policy_p0
                    opp_ckpt_name = ""
            else:
                if use_pfsp and pfsp_stats is not None and len(ckpt_files) >= 1:
                    weights = []
                    for ck in ckpt_files:
                        games, losses = pfsp_stats.get(ck.name, (0, 0))
                        weights.append((float(losses) + 1.0) / (float(games) + 1.0))
                    chosen = random.choices(ckpt_files, weights=weights, k=1)[0]
                else:
                    chosen = random.choice(ckpt_files)
                opp_ckpt_name = chosen.name
                try:
                    policy_p1 = NumpyPolicy(chosen)
                except Exception:
                    policy_p1 = policy_p0
                    opp_ckpt_name = ""

        # Losowe loadouty late-game (Bieg A od progress≥threshold; Bieg B: threshold=0)
        if (
            loadout_prob > 0
            and progress >= loadouts_from_progress
            and random.random() < loadout_prob
            and env.game is not None
            and phase not in ("move", "bomb")
        ):
            env.apply_random_loadout(seed + 99)
            obs = env.get_observations(advance_stack=False)

        done = False
        steps = 0

        n_step_q0: deque[tuple[np.ndarray, np.ndarray, int, float, np.ndarray, np.ndarray, bool]] = deque()
        n_step_q1: deque[tuple[np.ndarray, np.ndarray, int, float, np.ndarray, np.ndarray, bool]] = deque()
        ep_transitions: list[tuple[np.ndarray, np.ndarray, int, float, np.ndarray, np.ndarray, bool]] = []

        # Większa eksploracja w bootcamp; potem schodzenie
        if phase in ("move", "bomb"):
            eps0 = max(0.12, 0.40 - progress * 0.5)
        else:
            eps0 = max(0.02, 0.22 - progress * 0.20)

        max_steps = int(cfg.match_seconds / max(1e-6, env.frame_skip * cfg.dt)) + 5
        while not done and steps < max_steps:
            if drivers and env.game is not None:
                for drv in drivers:
                    drv.update(env.game)

            actions = {}
            if 0 in obs:
                sp0, sc0 = obs[0]
                actions[0] = policy_p0.act(sp0, sc0, epsilon=eps0)
            if not drivers and 1 in obs and policy_p1 is not None:
                sp1, sc1 = obs[1]
                actions[1] = policy_p1.act(sp1, sc1, epsilon=0.04)

            next_obs, rewards, done, trunc, info = env.step(actions)
            steps += 1

            # N-step dla gracza P0
            if 0 in obs:
                sp, sc = obs[0]
                a = actions.get(0, 0)
                r = rewards.get(0, 0.0)
                n_sp, n_sc = next_obs[0] if 0 in next_obs else (sp, sc)
                d = done if 0 in next_obs else True
                n_step_q0.append((sp, sc, a, r, n_sp, n_sc, d))
                if len(n_step_q0) >= n_step:
                    sp_0, sc_0, a_0 = n_step_q0[0][0], n_step_q0[0][1], n_step_q0[0][2]
                    n_sp_last, n_sc_last = n_step_q0[-1][4], n_step_q0[-1][5]
                    done_any = any(item[6] for item in n_step_q0)
                    R = float(sum((gamma ** k) * item[3] for k, item in enumerate(n_step_q0)))
                    ep_transitions.append((sp_0, sc_0, a_0, R, n_sp_last, n_sc_last, done_any))
                    n_step_q0.popleft()

            # N-step dla gracza P1 (jeśli lustrzany self-play na bieżących wagach)
            if mirror_play and 1 in obs:
                sp, sc = obs[1]
                a = actions.get(1, 0)
                r = rewards.get(1, 0.0)
                n_sp, n_sc = next_obs[1] if 1 in next_obs else (sp, sc)
                d = done if 1 in next_obs else True
                n_step_q1.append((sp, sc, a, r, n_sp, n_sc, d))
                if len(n_step_q1) >= n_step:
                    sp_0, sc_0, a_0 = n_step_q1[0][0], n_step_q1[0][1], n_step_q1[0][2]
                    n_sp_last, n_sc_last = n_step_q1[-1][4], n_step_q1[-1][5]
                    done_any = any(item[6] for item in n_step_q1)
                    R = float(sum((gamma ** k) * item[3] for k, item in enumerate(n_step_q1)))
                    ep_transitions.append((sp_0, sc_0, a_0, R, n_sp_last, n_sc_last, done_any))
                    n_step_q1.popleft()

            obs = next_obs

        # Zrzut pozostałych tranzycji
        while n_step_q0:
            sp_0, sc_0, a_0 = n_step_q0[0][0], n_step_q0[0][1], n_step_q0[0][2]
            n_sp_last, n_sc_last = n_step_q0[-1][4], n_step_q0[-1][5]
            done_any = any(item[6] for item in n_step_q0)
            R = float(sum((gamma ** k) * item[3] for k, item in enumerate(n_step_q0)))
            ep_transitions.append((sp_0, sc_0, a_0, R, n_sp_last, n_sc_last, done_any))
            n_step_q0.popleft()

        while n_step_q1:
            sp_0, sc_0, a_0 = n_step_q1[0][0], n_step_q1[0][1], n_step_q1[0][2]
            n_sp_last, n_sc_last = n_step_q1[-1][4], n_step_q1[-1][5]
            done_any = any(item[6] for item in n_step_q1)
            R = float(sum((gamma ** k) * item[3] for k, item in enumerate(n_step_q1)))
            ep_transitions.append((sp_0, sc_0, a_0, R, n_sp_last, n_sc_last, done_any))
            n_step_q1.popleft()

        if opp_ckpt_name and pfsp_stats is not None and env.game is not None:
            try:
                games, losses = pfsp_stats.get(opp_ckpt_name, (0, 0))
                lost = 1 if env.game.winner == 1 else 0
                pfsp_stats[opp_ckpt_name] = (int(games) + 1, int(losses) + lost)
            except Exception:
                pass

        # Wyślij paczkę do uczącego procesu głównego
        if ep_transitions:
            try:
                trans_queue.put(ep_transitions, timeout=2.0)
            except Exception:
                pass

        ep_count += 1

    if shm is not None:
        try:
            shm.close()
        except Exception:
            pass


# ==============================================================================
# 3. MASTER TRAINER & LEARNER
# ==============================================================================

class MasterRealtimeTrainer:
    """Główny proces koordynujący trening wieloprocesowy z ligą AlphaStar i PER."""

    def __init__(
        self,
        num_workers: int = 4,
        learner_threads: int = 3,
        lr: float = 3e-4,
        lr_end: float | None = None,
        gamma: float = 0.99,
        n_step: int = 8,
        tau: float = 0.0015,
        batch_size: int = 256,
        buffer_capacity: int = 250_000,
        train_steps_per_episode: int = 12,
        publish_every: int = 120,
        learner_burst: int = 8,
        sparring_ratio: float = 0.20,
        device: str = "auto",
        fresh: bool = False,
        skip_bootcamp: bool | None = None,
        loadout_prob: float = 0.25,
        loadouts_from_progress: float = 0.40,
        shaping_scale: float = 1.0,
        use_pfsp: bool = False,
    ) -> None:
        self.num_workers = max(1, num_workers)
        self.sparring_ratio = max(0.0, min(1.0, sparring_ratio))
        self.train_steps_per_episode = max(1, train_steps_per_episode)
        self.publish_every = max(1, publish_every)
        # Ile epizodów zebrać zanim odpalimy paczkę SGD (stosunek SGD/ep bez zmian)
        self.learner_burst = max(1, learner_burst)
        self.lr_start = float(lr)
        self.lr_end = float(lr_end) if lr_end is not None else float(lr)
        self.loadout_prob = max(0.0, min(1.0, loadout_prob))
        self.loadouts_from_progress = max(0.0, min(1.0, loadouts_from_progress))
        self.shaping_scale = max(0.0, shaping_scale)
        self.use_pfsp = bool(use_pfsp)
        self._compiled = False
        self._use_amp = False
        self._live_shm: shared_memory.SharedMemory | None = None
        self._live_gen: Any = None
        self._live_nbytes: Any = None

        if fresh:
            archive_fresh_start(DEFAULT_MODEL_DIR)

        checkpoint_existed = DEFAULT_CHECKPOINT_PATH.exists()
        if skip_bootcamp is None:
            # Resume z .pt → pomiń bootcamp; --fresh → pełne curriculum
            self.skip_bootcamp = (not fresh) and checkpoint_existed
        else:
            self.skip_bootcamp = bool(skip_bootcamp)

        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else "cpu"
        self.device = torch.device(device)
        if self.device.type == "cuda":
            if learner_threads > 0 and hasattr(torch, "set_num_threads"):
                torch.set_num_threads(max(1, min(learner_threads, 2)))
            # Lepsze wykorzystanie GPU bez duszących CPU workerów (BLAS=1)
            torch.backends.cudnn.benchmark = True
            if hasattr(torch.backends, "cuda") and hasattr(torch.backends.cuda, "matmul"):
                torch.backends.cuda.matmul.allow_tf32 = True
            if hasattr(torch.backends, "cudnn"):
                torch.backends.cudnn.allow_tf32 = True
            try:
                torch.set_float32_matmul_precision("high")
            except Exception:
                pass
            self._use_amp = True
        else:
            if learner_threads > 0 and hasattr(torch, "set_num_threads"):
                torch.set_num_threads(learner_threads)

        self.gamma = gamma
        self.n_step = n_step
        self.gamma_n = gamma ** n_step
        self.tau = tau
        self.batch_size = batch_size

        self.total_steps = 0
        self.total_episodes = 0
        self.best_val_score: float = -1.0
        self._val_worse_streak = 0

        self.online_net = DuelingDQN()
        self.online_net.to(self.device)

        if DEFAULT_CHECKPOINT_PATH.exists():
            try:
                m, meta = DuelingDQN.load_checkpoint(DEFAULT_CHECKPOINT_PATH)
                self.online_net.load_state_dict(m.state_dict())
                if meta and "val_score" in meta:
                    self.best_val_score = float(meta["val_score"])
                print(
                    f"[INIT] Załadowano punkt startowy z: {DEFAULT_CHECKPOINT_PATH} "
                    f"(best_val_score={self.best_val_score:.4f})"
                )
            except Exception as exc:
                print(
                    f"[INIT] Stare wagi nie pasują do nowej sieci ({exc}). "
                    "Start od zera, bez wznawiania czempiona 3×3."
                )
                self.best_val_score = -1.0
                self.skip_bootcamp = False
        else:
            print("[INIT] Start od losowych wag (brak pure_ai_rt.pt) — best_val_score=-1.0")

        if self.skip_bootcamp:
            print("[INIT] skip_bootcamp=True (resume) — curriculum startuje od selfplay+")

        self.target_net = DuelingDQN()
        self.target_net.load_state_dict(self.online_net.state_dict())
        self.target_net.to(self.device)
        self.target_net.eval()

        self.optimizer = optim.AdamW(self.online_net.parameters(), lr=self.lr_start, weight_decay=1e-4)
        self.criterion = nn.SmoothL1Loss(reduction="none")
        if self._use_amp:
            try:
                import torch._dynamo as dynamo
                dynamo.config.suppress_errors = True
                self.online_net = torch.compile(self.online_net)
                self._compiled = True
            except Exception as exc:
                print(f"[INIT] torch.compile pominięty ({exc})")
                self._compiled = False
        print(
            f"[INIT] Learner device: {self.device.type}"
            + (f" ({torch.cuda.get_device_name(0)})" if self.device.type == "cuda" else "")
            + f" | burst={self.learner_burst} | AMP={'bf16' if self._use_amp else 'off'}"
            + f" | compile={'on' if self._compiled else 'off'}"
        )

        self.buffer = PrioritizedReplayBuffer(capacity=buffer_capacity)

        DEFAULT_MODEL_DIR.mkdir(parents=True, exist_ok=True)
        LEAGUE_DIR.mkdir(parents=True, exist_ok=True)
        self._export_net(LIVE_WEIGHTS_PATH)

    def _export_net(self, path: Path) -> None:
        _unwrap_net(self.online_net).export_numpy_weights(path)

    def _publish_live(self, *, to_disk: bool = False) -> None:
        """Wagi dla workerów: shared memory (bez dysku). Plik .npz przy walidacji i gdy shm nie działa."""
        published = False
        shm = self._live_shm
        if shm is not None and self._live_gen is not None and self._live_nbytes is not None:
            try:
                blob = pack_live_weights(self.online_net)
                if len(blob) < shm.size:
                    shm.buf[: len(blob)] = blob
                    self._live_nbytes.value = len(blob)
                    self._live_gen.value = int(self._live_gen.value) + 1
                    published = True
            except Exception:
                published = False
        if to_disk or not published:
            self._export_net(LIVE_WEIGHTS_PATH)

    def soft_update_target(self) -> None:
        for tp, op in zip(self.target_net.parameters(), self.online_net.parameters()):
            tp.data.copy_(self.tau * op.data + (1.0 - self.tau) * tp.data)

    def train_step(self, beta: float = 0.4) -> float | None:
        if len(self.buffer) < self.batch_size:
            return None

        non_block = self.device.type == "cuda"
        (
            sp,
            sc,
            a,
            r,
            n_sp,
            n_sc,
            d,
            is_weights,
            leaf_indices,
        ) = self.buffer.sample(self.batch_size, beta=beta, pin_memory=non_block)

        sp = sp.to(self.device, non_blocking=non_block)
        sc = sc.to(self.device, non_blocking=non_block)
        a = a.to(self.device, non_blocking=non_block).unsqueeze(1)
        r = r.to(self.device, non_blocking=non_block)
        n_sp = n_sp.to(self.device, non_blocking=non_block)
        n_sc = n_sc.to(self.device, non_blocking=non_block)
        d = d.to(self.device, non_blocking=non_block)
        is_weights = is_weights.to(self.device, non_blocking=non_block)

        with torch.autocast(device_type=self.device.type, dtype=torch.bfloat16, enabled=self._use_amp):
            q_vals = self.online_net(sp, sc).gather(1, a).squeeze(1)

            # Double DQN: a* = argmax Q. Ściana jest brakiem ruchu w silniku, nie maską.
            with torch.no_grad():
                next_online_q = self.online_net(n_sp, n_sc)
                best_actions = next_online_q.argmax(dim=1, keepdim=True)
                next_target_q = self.target_net(n_sp, n_sc).gather(1, best_actions).squeeze(1)
                target = r + (1.0 - d.float()) * self.gamma_n * next_target_q

            raw_losses = self.criterion(q_vals, target)
            loss = (raw_losses * is_weights).mean()

        td_errors = (target.float() - q_vals.float()).detach().abs().cpu().numpy()
        self.buffer.update_priorities(leaf_indices, td_errors)

        if torch.isnan(loss) or torch.isinf(loss):
            return None

        self.optimizer.zero_grad()
        loss.backward()
        nn.utils.clip_grad_norm_(self.online_net.parameters(), max_norm=5.0)
        self.optimizer.step()

        self.soft_update_target()
        self.total_steps += 1
        return float(loss.item())

    def _reload_best(self) -> None:
        if not DEFAULT_CHECKPOINT_PATH.exists():
            return
        best, _meta = DuelingDQN.load_checkpoint(DEFAULT_CHECKPOINT_PATH, map_location=str(self.device))
        raw = _unwrap_net(self.online_net)
        raw.load_state_dict(best.state_dict())
        self.target_net.load_state_dict(raw.state_dict())
        self._publish_live(to_disk=False)
        print("  >>> [ROLLBACK] Wagi online wróciły do rekordu walidacji.", flush=True)

    def evaluate_heldout(
        self,
        games_per_opp: int = 12,
        base_seed: int = 999_000,
    ) -> dict[str, float]:
        """12 gier × 60 s na przeciwnika. Score = aktywne WR vs Planner i MC, minus self-kill i remis."""
        self._publish_live(to_disk=True)
        weights_path = str(LIVE_WEIGHTS_PATH)
        payloads = [
            (i, base_seed, weights_path, opp)
            for opp in _EVAL_OPPS
            for i in range(games_per_opp)
        ]
        n_games = len(payloads)
        cpu_n = os.cpu_count() or 4
        free = max(2, cpu_n - self.num_workers - 1)
        eval_workers = max(2, min(n_games, free))

        print(
            f"\n  [WALIDACJA] {games_per_opp}×60s na przeciwnika × {eval_workers} procesów "
            f"(Planner, MonteCarlo, RandomSafe)...",
            end="",
            flush=True,
        )

        by_opp: dict[str, dict[str, int]] = {
            name: {"wins": 0, "active": 0, "draws": 0, "kills": 0, "n": 0} for name in _EVAL_OPPS
        }
        total_survival = 0.0
        ctx = mp.get_context("spawn")
        with ProcessPoolExecutor(max_workers=eval_workers, mp_context=ctx) as pool:
            futures = [pool.submit(_eval_one_heldout_game, p) for p in payloads]
            for fut in as_completed(futures):
                res = fut.result()
                name = str(res["opponent"])
                bucket = by_opp[name]
                bucket["n"] += 1
                total_survival += float(res["survival"])
                bombs = float(res["bombs"])
                if res["self_kill"]:
                    bucket["kills"] += 1
                w = int(res["winner"])
                if w == 0:
                    bucket["wins"] += 1
                    if bombs >= 1:
                        bucket["active"] += 1
                elif w == -1:
                    bucket["draws"] += 1

        def _rate(name: str, key: str) -> float:
            n = max(1, by_opp[name]["n"])
            return by_opp[name][key] / n

        active_planner = _rate("planner", "active")
        active_mc = _rate("montecarlo", "active")
        self_kill_rate = sum(by_opp[n]["kills"] for n in _EVAL_OPPS) / n_games
        draw_rate = sum(by_opp[n]["draws"] for n in _EVAL_OPPS) / n_games
        wins = sum(by_opp[n]["wins"] for n in _EVAL_OPPS)
        active_wins = sum(by_opp[n]["active"] for n in _EVAL_OPPS)
        wr = wins / n_games * 100.0
        avg_survival = total_survival / n_games
        val_score = (active_planner + active_mc) / 2.0 - 0.50 * self_kill_rate - 0.25 * draw_rate
        gate_fail = self_kill_rate > _SELF_KILL_GATE

        detail = (
            f"WR={wr:.1f}% aktywne P/MC/RS="
            f"{active_planner:.2f}/{active_mc:.2f}/{_rate('randomsafe', 'active'):.2f} "
            f"remis={draw_rate:.2f} self_kill={self_kill_rate:.2f} score={val_score:.3f}"
        )
        can_save = (not gate_fail) and val_score > self.best_val_score and self.total_episodes >= 200
        if can_save:
            self.best_val_score = val_score
            self._val_worse_streak = 0
            _unwrap_net(self.online_net).save_checkpoint(DEFAULT_CHECKPOINT_PATH, meta={
                "val_score": val_score,
                "win_rate": wr,
                "draw_rate": draw_rate * 100.0,
                "avg_survival": avg_survival,
                "self_kill_rate": self_kill_rate,
                "episodes": self.total_episodes,
                "steps": self.total_steps,
            })
            self._export_net(DEFAULT_WEIGHTS_PATH)
            LEAGUE_DIR.mkdir(parents=True, exist_ok=True)
            self._export_net(LEAGUE_DIR / "champion.npz")
            print(f"\n  >>> [REKORD WALIDACJI] {detail}\n", flush=True)
        else:
            reason = "bramka self-kill" if gate_fail else f"<= rekord {self.best_val_score:.3f}"
            if self.total_episodes < 200 and val_score > self.best_val_score and not gate_fail:
                reason = "za mało epizodów na zapis produkcyjny"
            print(f"\n  --- [WYNIK WALIDACJI] {detail} ({reason})\n", flush=True)
            if (
                not gate_fail
                and self.best_val_score > -0.5
                and val_score < self.best_val_score - 0.05
            ):
                self._val_worse_streak += 1
                if self._val_worse_streak >= 2:
                    self._reload_best()
                    self._val_worse_streak = 0
            else:
                self._val_worse_streak = 0

        return {
            "win_rate": wr,
            "draw_rate": draw_rate * 100.0,
            "avg_survival": avg_survival,
            "val_score": val_score,
            "active_wins": active_wins,
            "self_kills": sum(by_opp[n]["kills"] for n in _EVAL_OPPS),
            "self_kill_rate": self_kill_rate,
        }

    def train_master(
        self,
        total_episodes: int = 10_000,
        eval_interval: int = 500,
        ckpt_interval: int = 1_000,
        base_seed: int = 42,
    ) -> dict[str, Any]:
        """Uruchamia pełną pętlę treningową z N równoległymi workerami."""
        start_time = time.perf_counter()
        print("=" * 80)
        print(f"ROZPOCZĘCIE TRENINGU MASTER REALTIME PURE AI — 100% RL (Łącznie: {total_episodes} epizodów)")
        print(
            f"Konfiguracja: workers={self.num_workers} | PER={self.buffer.capacity} | "
            f"Batch={self.batch_size} | SGD/ep={self.train_steps_per_episode} | "
            f"lr={self.lr_start}"
            + (f"→{self.lr_end}" if self.lr_end != self.lr_start else "")
            + f" | n_step={self.n_step} | gamma={self.gamma} | tau={self.tau} | "
            f"publish={self.publish_every} | burst={self.learner_burst} | sparring={self.sparring_ratio} | "
            f"shaping={self.shaping_scale} | pfsp={self.use_pfsp} | "
            f"loadouts={self.loadout_prob}@{self.loadouts_from_progress:.0%}"
        )
        print(
            "Curriculum: move → bomb → selfplay → diversity → consolidate"
            + (" [skip_bootcamp]" if self.skip_bootcamp else "")
        )
        print(f"Anti-overfit: walidacja co {eval_interval} ep; produkcyjny .npz tylko przy rekordzie (≥200 ep)")
        print("Inferencja: czysta sieć (bez escape/BFS/heurystyk) — shaping nagród tylko w treningu")
        print("=" * 80)

        ctx = mp.get_context("spawn")
        trans_queue = ctx.Queue(maxsize=max(512, self.num_workers * 48))
        stop_event = ctx.Event()
        global_ep = ctx.Value("i", 0)
        pfsp_stats = ctx.Manager().dict()
        shm_name = ""
        try:
            self._live_shm = shared_memory.SharedMemory(create=True, size=LIVE_SHM_BYTES)
            self._live_gen = ctx.Value("i", 0)
            self._live_nbytes = ctx.Value("i", 0)
            self._publish_live(to_disk=False)
            shm_name = self._live_shm.name
            print(f"[INIT] Wagi live: shared memory ({shm_name}), bez zapisu .npz co publikację")
        except Exception as exc:
            self._live_shm = None
            self._live_gen = None
            self._live_nbytes = None
            print(f"[INIT] Shared memory niedostępne ({exc}) — workery czytają {LIVE_WEIGHTS_PATH}")

        workers: list[mp.Process] = []
        for wid in range(self.num_workers):
            p = ctx.Process(
                target=worker_simulation_loop,
                args=(
                    wid,
                    trans_queue,
                    stop_event,
                    str(LIVE_WEIGHTS_PATH),
                    str(LEAGUE_DIR),
                    base_seed,
                    self.sparring_ratio,
                    global_ep,
                    total_episodes,
                    self.n_step,
                    self.gamma,
                    self.skip_bootcamp,
                    self.loadout_prob,
                    self.loadouts_from_progress,
                    self.shaping_scale,
                    self.use_pfsp,
                    shm_name,
                    self._live_gen,
                    self._live_nbytes,
                    pfsp_stats,
                ),
                daemon=True,
            )
            p.start()
            workers.append(p)

        episodes_collected = 0
        train_steps_done = 0
        last_eval_ep = 0
        last_ckpt_ep = 0
        last_pub_step = 0
        recent_losses: deque[float] = deque(maxlen=200)
        last_phase_log = ""
        prev_logged_50 = 0

        try:
            while episodes_collected < total_episodes:
                # 1) Czekaj na pełny burst (workery = wiele rdzeni), potem 2) długa paczka SGD na GPU.
                # Stosunek nauki bez zmian: train_steps_per_episode SGD na każdy epizod.
                got: list[Any] = []
                target_burst = min(self.learner_burst, total_episodes - episodes_collected)
                while len(got) < target_burst:
                    try:
                        # timeout: nie zawieszaj się, gdy workery padną; ucz z tego co jest
                        got.append(trans_queue.get(timeout=2.0 if got else 5.0))
                    except Exception:
                        if got:
                            break
                        continue

                for transitions in got:
                    for item in transitions:
                        self.buffer.push(*item)
                    episodes_collected += 1
                self.total_episodes = episodes_collected
                with global_ep.get_lock():
                    global_ep.value = episodes_collected

                n_eps = len(got)
                progress = episodes_collected / max(1, total_episodes)
                if self.lr_end != self.lr_start:
                    lr_now = self.lr_start + (self.lr_end - self.lr_start) * progress
                    for pg in self.optimizer.param_groups:
                        pg["lr"] = lr_now

                beta = min(1.0, 0.4 + 0.6 * progress)
                if len(self.buffer) >= self.batch_size:
                    for _ in range(self.train_steps_per_episode * n_eps):
                        l = self.train_step(beta=beta)
                        if l is not None:
                            recent_losses.append(l)
                            train_steps_done += 1

                if train_steps_done - last_pub_step >= self.publish_every:
                    self._publish_live(to_disk=False)
                    last_pub_step = train_steps_done

                # Log co ~50 ep (także gdy burst przeskoczy wielokrotność)
                bucket = episodes_collected // 50
                if bucket > prev_logged_50:
                    prev_logged_50 = bucket
                    mean_loss = float(np.mean(recent_losses)) if recent_losses else 0.0
                    phase = _curriculum_phase(progress, skip_bootcamp=self.skip_bootcamp)
                    if phase != last_phase_log:
                        print(f"\n  >>> [CURRICULUM] Faza: {phase} (progress={progress:.0%})\n", flush=True)
                        last_phase_log = phase
                    if phase in ("move", "bomb"):
                        eps_cur = max(0.12, 0.40 - progress * 0.5)
                    else:
                        eps_cur = max(0.02, 0.22 - progress * 0.20)
                    speed = episodes_collected / max(0.1, time.perf_counter() - start_time)
                    vram = ""
                    if self.device.type == "cuda":
                        vram = f" | VRAM: {torch.cuda.memory_allocated() / (1024 ** 2):.0f}MB"
                    print(
                        f"  Ep {episodes_collected:6d}/{total_episodes} | "
                        f"Faza: {phase:12s} | "
                        f"Kroki gradientu: {train_steps_done:6d} | "
                        f"Buf: {len(self.buffer):5d} | "
                        f"Loss: {mean_loss:.4f} | "
                        f"Eps: {eps_cur:.2f} | "
                        f"Szybkość: {speed:.1f} ep/s"
                        f"{vram}"
                    )

                if episodes_collected - last_ckpt_ep >= ckpt_interval:
                    ckpt_p = LEAGUE_DIR / f"ckpt_{episodes_collected:07d}.npz"
                    self._export_net(ckpt_p)
                    last_ckpt_ep = episodes_collected

                if episodes_collected - last_eval_ep >= eval_interval:
                    self.evaluate_heldout(games_per_opp=12, base_seed=999_000)
                    last_eval_ep = episodes_collected

        finally:
            stop_event.set()
            for p in workers:
                p.terminate()
                p.join(timeout=1.0)
            if self._live_shm is not None:
                try:
                    self._live_shm.close()
                    self._live_shm.unlink()
                except Exception:
                    pass
                self._live_shm = None

        elapsed_s = time.perf_counter() - start_time
        # Rejestracja energii (przyjęte 15W TDP procesora)
        energy_wh = (elapsed_s / 3600.0) * 15.0

        # Eksport produkcyjnego .npz tylko po sensownej liczbie epizodów (ochrona przed nadpisaniem
        # modelu krótkim uruchomieniem diagnostycznym --episodes 20).
        min_export_eps = 500
        exported_production = False
        if self.total_episodes >= min_export_eps and DEFAULT_CHECKPOINT_PATH.exists():
            try:
                best_model, meta = DuelingDQN.load_checkpoint(DEFAULT_CHECKPOINT_PATH)
                best_model.export_numpy_weights(DEFAULT_WEIGHTS_PATH)
                exported_production = True
                print(f"\n[FINAL] Załadowano i wyeksportowano najlepszy model walidacyjny: {meta}")
            except Exception as e:
                print(f"[UWAGA] Błąd odczytu najlepszego checkpointu: {e}")
        elif self.total_episodes < min_export_eps:
            print(
                f"\n[FINAL] Pominięto nadpisanie {DEFAULT_WEIGHTS_PATH} "
                f"(epizodów={self.total_episodes} < {min_export_eps}). "
                f"Wagi robocze: {LIVE_WEIGHTS_PATH}"
            )

        ledger_entry = {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "model": "rt_pure_ai_master_parallel",
            "episodes": self.total_episodes,
            "steps": self.total_steps,
            "workers": self.num_workers,
            "train_steps_per_episode": self.train_steps_per_episode,
            "batch_size": self.batch_size,
            "buffer": self.buffer.capacity,
            "lr": self.lr_start,
            "lr_end": self.lr_end,
            "n_step": self.n_step,
            "gamma": self.gamma,
            "tau": self.tau,
            "best_val_score": round(self.best_val_score, 4),
            "wall_seconds": round(elapsed_s, 2),
            "energy_wh": round(energy_wh, 4),
            "framework": "torch_dueling_dqn_per_parallel",
            "target_npz": str(DEFAULT_WEIGHTS_PATH) if exported_production else str(LIVE_WEIGHTS_PATH),
            "exported_production_npz": exported_production,
        }
        _append_to_ledger(ledger_entry)

        return ledger_entry


def _append_to_ledger(entry: dict[str, Any]) -> None:
    LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
    data = {"assumed_cpu_watts": 15.0, "note": "Ledger kosztów treningu modeli AI", "runs": []}
    if LEDGER_PATH.exists():
        try:
            with open(LEDGER_PATH, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if isinstance(loaded, dict) and "runs" in loaded:
                    data = loaded
                elif isinstance(loaded, list):
                    data["runs"] = loaded
        except Exception:
            pass
    data["runs"].append(entry)
    with open(LEDGER_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def _add_master_train_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--episodes", type=int, default=10_000, help="Łączna liczba epizodów treningu")
    parser.add_argument(
        "--workers",
        type=int,
        default=max(1, min(12, (os.cpu_count() or 4) - 6)),
        help="Równoległe workery symulacji (Legion: 12 z 18, reszta dla OS i chłodzenia)",
    )
    parser.add_argument("--threads", type=int, default=2, help="Wątki PyTorch Learnera (przy CUDA trzymaj 1–2)")
    parser.add_argument("--eval-interval", type=int, default=500)
    parser.add_argument("--sparring-ratio", type=float, default=0.20)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--fresh", action="store_true")
    parser.add_argument("--device", default="auto", choices=["auto", "cpu", "cuda"])
    parser.add_argument("--train-steps", type=int, default=12, help="SGD na epizod")
    parser.add_argument("--batch-size", type=int, default=512)
    parser.add_argument(
        "--burst",
        type=int,
        default=16,
        help="Ile epizodów zebrać zanim Learner odpali paczkę SGD (stosunek SGD/ep bez zmian)",
    )
    parser.add_argument("--buffer", type=int, default=80_000)
    parser.add_argument("--lr", type=float, default=3e-4)
    parser.add_argument("--lr-end", type=float, default=None, help="Końcowe LR (decay); domyślnie = --lr")
    parser.add_argument("--n-step", type=int, default=3)
    parser.add_argument("--gamma", type=float, default=0.996, help="Półokres nagrody ~17 s przy decyzji co 0,1 s")
    parser.add_argument("--tau", type=float, default=0.0015)
    parser.add_argument("--publish-every", type=int, default=120, help="Co ile SGD publikować live_weights")
    parser.add_argument("--skip-bootcamp", action="store_true", help="Wymuś pominięcie bootcampu")
    parser.add_argument("--no-skip-bootcamp", action="store_true", help="Wymuś bootcamp nawet przy resume")
    parser.add_argument("--loadout-prob", type=float, default=0.25)
    parser.add_argument(
        "--loadouts-from",
        type=float,
        default=0.40,
        help="Od jakiego progress włączać loadouty (0=od razu, Bieg B)",
    )
    parser.add_argument("--shaping-scale", type=float, default=1.0, help="Mnożnik shapingu (Bieg C: 0.35–0.5)")
    parser.add_argument(
        "--pfsp",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="PFSP wg częstości porażek z checkpointem (domyślnie włączone)",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Master Multi-Process Deep RL Trainer dla Pure AI")
    _add_master_train_args(parser)
    args = parser.parse_args()

    skip: bool | None = None
    if args.skip_bootcamp:
        skip = True
    elif args.no_skip_bootcamp:
        skip = False

    trainer = MasterRealtimeTrainer(
        num_workers=args.workers,
        learner_threads=args.threads,
        sparring_ratio=args.sparring_ratio,
        device=args.device,
        fresh=args.fresh,
        lr=args.lr,
        lr_end=args.lr_end,
        gamma=args.gamma,
        n_step=args.n_step,
        tau=args.tau,
        batch_size=args.batch_size,
        buffer_capacity=args.buffer,
        train_steps_per_episode=args.train_steps,
        publish_every=args.publish_every,
        learner_burst=args.burst,
        skip_bootcamp=skip,
        loadout_prob=args.loadout_prob,
        loadouts_from_progress=args.loadouts_from,
        shaping_scale=args.shaping_scale,
        use_pfsp=args.pfsp,
    )
    trainer.train_master(
        total_episodes=args.episodes,
        eval_interval=args.eval_interval,
        base_seed=args.seed,
    )


if __name__ == "__main__":
    main()
