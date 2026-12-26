"""System treningowy Deep RL (Self-Play) w czasie rzeczywistym dla bota Pure AI.

Implementuje:
1. ReplayBuffer - zoptymalizowany bufor powtórek oparty na wektorach NumPy.
2. Dueling Double DQN z Polyak soft-update target sieci i Huber Loss (SmoothL1).
3. 4-fazowy Curriculum (Faza 0: Gymkhana, Faza 1: Self-Play 9x9, Faza 2: Teren i Power-upy, Faza 3: Liga Checkpointów).
4. Rejestrację zużycia energii w `results/ai_cost_ledger.json`.
"""

from __future__ import annotations

import json
import math
import os
import random
import time
from collections import deque
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import numpy as np
import torch
import torch.nn as nn
import torch.optim as optim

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
    extract_observation,
)
from bomberman.realtime.nn_torch import DuelingDQN

DEFAULT_MODEL_DIR = Path("models/rt_pure_ai")
DEFAULT_WEIGHTS_PATH = DEFAULT_MODEL_DIR / "pure_ai_rt.npz"
DEFAULT_CHECKPOINT_PATH = DEFAULT_MODEL_DIR / "pure_ai_rt.pt"
LEDGER_PATH = Path("results/ai_cost_ledger.json")


class ReplayBuffer:
    """Wysokowydajny bufor powtórek w pamięci NumPy."""

    def __init__(
        self,
        capacity: int = 40_000,
        spatial_shape: tuple[int, int, int] | None = None,
        scalars_dim: int | None = None,
    ) -> None:
        self.capacity = capacity
        self.idx = 0
        self.size = 0
        if spatial_shape is None:
            spatial_shape = (STACKED_SPATIAL_CH, CANONICAL_H, CANONICAL_W)
        if scalars_dim is None:
            scalars_dim = STACKED_SCALARS

        self.spatials = np.zeros((capacity, *spatial_shape), dtype=np.float32)
        self.scalars = np.zeros((capacity, scalars_dim), dtype=np.float32)
        self.actions = np.zeros(capacity, dtype=np.int64)
        self.rewards = np.zeros(capacity, dtype=np.float32)
        self.next_spatials = np.zeros((capacity, *spatial_shape), dtype=np.float32)
        self.next_scalars = np.zeros((capacity, scalars_dim), dtype=np.float32)
        self.dones = np.zeros(capacity, dtype=np.bool_)

    def push(
        self,
        spatial: np.ndarray,
        scalars: np.ndarray,
        action: int,
        reward: float,
        next_spatial: np.ndarray,
        next_scalars: np.ndarray,
        done: bool,
    ) -> None:
        i = self.idx
        self.spatials[i] = spatial
        self.scalars[i] = scalars
        self.actions[i] = action
        self.rewards[i] = reward
        self.next_spatials[i] = next_spatial
        self.next_scalars[i] = next_scalars
        self.dones[i] = done

        self.idx = (self.idx + 1) % self.capacity
        self.size = min(self.size + 1, self.capacity)

    def sample(
        self,
        batch_size: int = 64,
    ) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
        indices = np.random.choice(self.size, batch_size, replace=False)
        return (
            torch.from_numpy(self.spatials[indices]),
            torch.from_numpy(self.scalars[indices]),
            torch.from_numpy(self.actions[indices]),
            torch.from_numpy(self.rewards[indices]),
            torch.from_numpy(self.next_spatials[indices]),
            torch.from_numpy(self.next_scalars[indices]),
            torch.from_numpy(self.dones[indices]),
        )

    def __len__(self) -> int:
        return self.size


class CheckpointPool:
    """Zarządca ligi modeli historycznych do zapobiegania zapominaniu strategii."""

    def __init__(self, pool_dir: Path, max_checkpoints: int = 15) -> None:
        self.pool_dir = pool_dir
        self.pool_dir.mkdir(parents=True, exist_ok=True)
        self.max_checkpoints = max_checkpoints
        self.checkpoints: list[Path] = sorted(list(self.pool_dir.glob("ckpt_*.pt")))
        self.models_cache: dict[str, DuelingDQN] = {}

    def add(self, model: DuelingDQN, step: int) -> Path:
        path = self.pool_dir / f"ckpt_{step:07d}.pt"
        model.save_checkpoint(path, meta={"step": step})
        self.checkpoints.append(path)
        # Zapisz model w RAM, by nie czytać dysku w czasie meczu
        cached = DuelingDQN()
        cached.load_state_dict(model.state_dict())
        cached.eval()
        self.models_cache[str(path)] = cached

        if len(self.checkpoints) > self.max_checkpoints:
            oldest = self.checkpoints.pop(0)
            self.models_cache.pop(str(oldest), None)
            if oldest.exists():
                oldest.unlink()
        return path

    def sample_opponent(self) -> DuelingDQN | None:
        """Wybiera przeciwnika według rozkładu ligowego:
        - None (50% szans): aktualny model (gra z samym sobą na żywo)
        - Najświeższy checkpoint (30% szans): gra ze swoją bezpośrednią poprzednią wersją
        - Losowy starszy checkpoint (20% szans): test odporności na dawne strategie
        """
        if not self.checkpoints:
            return None
        r = random.random()
        if r < 0.50:
            return None  # Lustrzany self-play na bieżących wagach
        elif r < 0.80 and len(self.checkpoints) >= 1:
            chosen = self.checkpoints[-1]  # Ostatni zapisany stan (poprzednia wersja)
        else:
            chosen = random.choice(self.checkpoints)  # Dawniejsza wersja

        path_str = str(chosen)
        if path_str in self.models_cache:
            return self.models_cache[path_str]
        opp, _ = DuelingDQN.load_checkpoint(chosen)
        self.models_cache[path_str] = opp
        return opp


class RealtimeTrainer:
    """Główna pętla treningowa agenta Pure AI w trybie ciągłym 60Hz."""

    def __init__(
        self,
        model: DuelingDQN | None = None,
        lr: float = 2e-4,
        gamma: float = 0.98,
        tau: float = 0.005,
        buffer_capacity: int = 40_000,
        batch_size: int = 64,
        train_freq: int = 4,
        threads: int = 3,
        n_step: int = 3,
        device: str = "cpu",
    ) -> None:
        self.device = torch.device(device)
        if threads > 0 and hasattr(torch, "set_num_threads"):
            torch.set_num_threads(threads)
        self.train_freq = train_freq
        self.n_step = n_step
        self.gamma = gamma
        self.gamma_n = gamma ** n_step
        self.tau = tau
        self.batch_size = batch_size

        self.online_net = model or DuelingDQN()
        self.online_net.to(self.device)

        self.target_net = DuelingDQN()
        self.target_net.load_state_dict(self.online_net.state_dict())
        self.target_net.to(self.device)
        self.target_net.eval()

        self.optimizer = optim.AdamW(self.online_net.parameters(), lr=lr, weight_decay=1e-4)
        self.criterion = nn.SmoothL1Loss()

        self.buffer = ReplayBuffer(capacity=buffer_capacity)
        self.pool = CheckpointPool(DEFAULT_MODEL_DIR / "league")
        self.env = RealtimeEnv(frame_skip=6)
        self.total_steps = 0
        self.total_episodes = 0
        self.best_val_score: float = -1.0

    def soft_update_target(self) -> None:
        for tp, op in zip(self.target_net.parameters(), self.online_net.parameters()):
            tp.data.copy_(self.tau * op.data + (1.0 - self.tau) * tp.data)

    def train_step(self) -> float | None:
        if len(self.buffer) < self.batch_size:
            return None

        sp, sc, a, r, n_sp, n_sc, d = self.buffer.sample(self.batch_size)
        sp = sp.to(self.device)
        sc = sc.to(self.device)
        a = a.to(self.device).unsqueeze(1)
        r = r.to(self.device)
        n_sp = n_sp.to(self.device)
        n_sc = n_sc.to(self.device)
        d = d.to(self.device)

        # Q(s, a)
        q_vals = self.online_net(sp, sc).gather(1, a).squeeze(1)

        with torch.no_grad():
            next_online_q = self.online_net(n_sp, n_sc)
            best_actions = next_online_q.argmax(dim=1, keepdim=True)
            # Q_target(s', a*) z dyskontowaniem N-krokowym (gamma^N)
            next_target_q = self.target_net(n_sp, n_sc).gather(1, best_actions).squeeze(1)
            target = r + (1.0 - d.float()) * self.gamma_n * next_target_q

        loss = self.criterion(q_vals, target)

        self.optimizer.zero_grad()
        loss.backward()
        nn.utils.clip_grad_norm_(self.online_net.parameters(), max_norm=5.0)
        self.optimizer.step()

        self.soft_update_target()
        return float(loss.item())

    def _push_n_step(
        self,
        queue: deque[tuple[np.ndarray, np.ndarray, int, float, np.ndarray, np.ndarray, bool]],
        sp: np.ndarray,
        sc: np.ndarray,
        a: int,
        r: float,
        n_sp: np.ndarray,
        n_sc: np.ndarray,
        d: bool,
    ) -> None:
        queue.append((sp, sc, a, r, n_sp, n_sc, d))
        if len(queue) >= self.n_step:
            sp_0, sc_0, a_0 = queue[0][0], queue[0][1], queue[0][2]
            n_sp_last, n_sc_last = queue[-1][4], queue[-1][5]
            done_any = any(item[6] for item in queue)
            R = float(sum((self.gamma ** k) * item[3] for k, item in enumerate(queue)))
            self.buffer.push(sp_0, sc_0, a_0, R, n_sp_last, n_sc_last, done_any)
            queue.popleft()

    def _flush_n_step(
        self,
        queue: deque[tuple[np.ndarray, np.ndarray, int, float, np.ndarray, np.ndarray, bool]],
    ) -> None:
        while queue:
            sp_0, sc_0, a_0 = queue[0][0], queue[0][1], queue[0][2]
            n_sp_last, n_sc_last = queue[-1][4], queue[-1][5]
            done_any = any(item[6] for item in queue)
            R = float(sum((self.gamma ** k) * item[3] for k, item in enumerate(queue)))
            self.buffer.push(sp_0, sc_0, a_0, R, n_sp_last, n_sc_last, done_any)
            queue.popleft()

    def run_episode(
        self,
        epsilon: float = 0.1,
        scenario: str | None = None,
        opponent_net: DuelingDQN | None = None,
        sparring_bots: list[Any] | None = None,
        seed: int = 0,
        cfg: RealtimeConfig | None = None,
        learn: bool = True,
    ) -> dict[str, Any]:
        """Rozgrywa jeden pełny epizod i zbiera doświadczenie do bufora powtórek.
        Obsługuje zarówno trening self-play, jak i sparingi 1v1 oraz 1v1v1 z botami algorytmicznymi.
        """
        if cfg is not None:
            self.env.cfg = cfg

        n_players = 1 + len(sparring_bots) if sparring_bots else 2
        obs = self.env.reset(seed=seed, scenario=scenario, n_players=n_players)
        done = False
        ep_reward = 0.0
        steps = 0
        losses = []
        n_step_q0: deque[tuple[np.ndarray, np.ndarray, int, float, np.ndarray, np.ndarray, bool]] = deque()
        n_step_q1: deque[tuple[np.ndarray, np.ndarray, int, float, np.ndarray, np.ndarray, bool]] = deque()

        drivers = []
        if sparring_bots and self.env.game is not None:
            drivers = [
                BotDriver(bot, pid, self.env.game, seek_items=True, sync=True)
                for pid, bot in enumerate(sparring_bots, start=1)
            ]

        while not done and steps < 600:
            # 1. Jeśli obecni są sparring partnerzy, zaktualizuj ich sterowniki ciągłe 60Hz
            if drivers and self.env.game is not None:
                for drv in drivers:
                    drv.update(self.env.game)

            # 2. Wybierz akcję dla uczącego się agenta P0
            actions = {}
            if 0 in obs:
                actions[0] = self.online_net.act(obs[0][0], obs[0][1], epsilon=epsilon)

            # Jeśli brak zewnętrznych botów, wyznacz akcję P1 (self-play lub sieć ligowa)
            if not drivers and 1 in obs:
                if opponent_net is not None:
                    actions[1] = opponent_net.act(obs[1][0], obs[1][1], epsilon=0.05)
                else:
                    actions[1] = self.online_net.act(obs[1][0], obs[1][1], epsilon=0.15)

            next_obs, rewards, done, trunc, info = self.env.step(actions)
            steps += 1
            self.total_steps += int(learn)

            # Zapisz przejście N-krokowe dla gracza 0
            if 0 in obs:
                ep_reward += rewards.get(0, 0.0)
            if learn and 0 in obs:
                sp, sc = obs[0]
                a = actions.get(0, 0)
                r = rewards.get(0, 0.0)
                if 0 in next_obs:
                    n_sp, n_sc = next_obs[0]
                    d = done
                else:
                    n_sp, n_sc = sp, sc
                    d = True
                self._push_n_step(n_step_q0, sp, sc, a, r, n_sp, n_sc, d)

            # Gdy gramy lustrzany self-play (bez zewnętrznych botów): zbierz przejścia również dla gracza 1
            if learn and not drivers and opponent_net is None and 1 in obs:
                sp1, sc1 = obs[1]
                a1 = actions.get(1, 0)
                r1 = rewards.get(1, 0.0)
                n_sp1, n_sc1 = next_obs[1] if 1 in next_obs else (sp1, sc1)
                d1 = done if 1 in next_obs else True
                self._push_n_step(n_step_q1, sp1, sc1, a1, r1, n_sp1, n_sc1, d1)

            # Krok uczenia co train_freq kroków (optymalizacja szybkości)
            if learn and steps % self.train_freq == 0:
                loss = self.train_step()
                if loss is not None:
                    losses.append(loss)

            obs = next_obs

        # Zrzut pozostałych tranzycji N-krokowych z końca gry
        self._flush_n_step(n_step_q0)
        self._flush_n_step(n_step_q1)

        if learn:
            self.total_episodes += 1
        return {
            "reward": ep_reward,
            "steps": steps,
            "mean_loss": float(np.mean(losses)) if losses else 0.0,
            "winner": info.get("winner"),
        }

    def evaluate_validation(
        self,
        val_seeds: list[int] | None = None,
        n_games: int = 16,
    ) -> dict[str, float]:
        """Ewaluacja agenta na stałym zbiorze walidacyjnym vs Planner i MonteCarlo (Anti-Overfitting)."""
        if val_seeds is None:
            val_seeds = [900_000 + i for i in range(n_games)]

        wins = 0
        draws = 0
        losses = 0

        val_cfg = replace(load_realtime_config(), powerups=True, match_seconds=20.0)

        for i, s in enumerate(val_seeds):
            # Naprzemiennie test vs PlannerBot oraz vs MonteCarloBot
            opp = PlannerBot(val_cfg.game, 1) if (i % 2 == 0) else MonteCarloBot(val_cfg.game, 1)
            res = self.run_episode(
                epsilon=0.0,
                sparring_bots=[opp],
                seed=s,
                cfg=val_cfg,
                learn=False,
            )
            w = res.get("winner")
            if w == 0:
                wins += 1
            elif w == -1:
                draws += 1
            else:
                losses += 1

        win_rate = (wins / n_games) * 100.0
        val_score = (wins + 0.5 * draws) / n_games

        if val_score > self.best_val_score:
            if self.total_episodes < 200:
                print(
                    f"  >>> [WALIDACJA] score={val_score:.3f} > rekord, ale epizodów={self.total_episodes} < 200 — bez zapisu produkcyjnego."
                )
            else:
                self.best_val_score = val_score
                DEFAULT_MODEL_DIR.mkdir(parents=True, exist_ok=True)
                self.online_net.save_checkpoint(DEFAULT_CHECKPOINT_PATH, meta={
                    "val_score": val_score,
                    "win_rate": win_rate,
                    "episodes": self.total_episodes,
                    "steps": self.total_steps,
                })
                self.online_net.export_numpy_weights(DEFAULT_WEIGHTS_PATH)
                print(f"  >>> [BEST MODEL REKORD] Nowy rekord walidacji: WR={win_rate:.1f}% (score={val_score:.3f})! Zapisano wagi.")

        return {"win_rate": win_rate, "val_score": val_score, "wins": wins, "losses": losses, "draws": draws}

    def train_curriculum(
        self,
        episodes_phase0: int = 200,
        episodes_phase1: int = 400,
        episodes_phase2: int = 500,
        episodes_phase3: int = 500,
        base_seed: int = 42,
    ) -> dict[str, Any]:
        """Uruchamia pełną 4-etapową ścieżkę kształcenia z rejestracją energii i ochroną przed przetrenowaniem."""
        start_time = time.perf_counter()
        total_eps = episodes_phase0 + episodes_phase1 + episodes_phase2 + episodes_phase3
        print(f"=== ROZPOCZĘCIE TRENINGU REALTIME PURE AI (Łącznie epizodów: {total_eps}) ===")

        # Faza 0: Gymkhana
        print("\n--- FAZA 0: Elementarz motoryczny i mechanika bomb (Gymkhana) ---")
        scenarios = ["gym_nav", "gym_box", "gym_sniper"]
        p0_rewards = []
        for ep in range(episodes_phase0):
            eps = max(0.1, 1.0 - (ep / max(1, episodes_phase0)) * 0.8)
            scen = scenarios[ep % len(scenarios)]
            res = self.run_episode(epsilon=eps, scenario=scen, seed=base_seed + ep)
            p0_rewards.append(res["reward"])
            if (ep + 1) % 50 == 0 or ep == episodes_phase0 - 1:
                print(f"  Faza 0 | Ep {ep+1}/{episodes_phase0} | Epsilon: {eps:.2f} | Śr. Nagroda: {np.mean(p0_rewards[-50:]):.3f} | Buf: {len(self.buffer)}")

        self.pool.add(self.online_net, self.total_steps)

        # Faza 1: Wstępny Self-Play & Zróżnicowane plansze
        print("\n--- FAZA 1: Wstępny Self-Play & Rozbijanie przeszkód (Power-ups & Tereny) ---")
        cfg_p1_base = replace(load_realtime_config(), powerups=True)
        floors = ["grass", "ice", "sand", "mixed"]
        p1_rewards = []
        p1_wins = 0
        for ep in range(episodes_phase1):
            eps = max(0.08, 0.45 - (ep / max(1, episodes_phase1)) * 0.35)
            # Proceduralna losowość: zmienna gęstość skrzyń i podłoże
            box_d = round(0.25 + 0.25 * ((ep * 7) % 10) / 10.0, 2)
            cfg_p1 = replace(
                cfg_p1_base,
                floor=floors[ep % len(floors)],
                game=replace(cfg_p1_base.game, box_density=box_d),
            )
            opp = self.pool.sample_opponent()
            res = self.run_episode(epsilon=eps, opponent_net=opp, seed=base_seed + 10_000 + ep, cfg=cfg_p1)
            p1_rewards.append(res["reward"])
            if res["winner"] == 0:
                p1_wins += 1
            if (ep + 1) % 100 == 0 or ep == episodes_phase1 - 1:
                wr = p1_wins / (ep + 1) * 100
                print(f"  Faza 1 | Ep {ep+1}/{episodes_phase1} | Epsilon: {eps:.2f} | WR P0: {wr:.1f}% | Loss: {res['mean_loss']:.4f}")
                self.pool.add(self.online_net, self.total_steps)

        # Faza 2: Sparingi algorytmiczne (1v1 Planner/MC oraz arena 3 graczy 1v1v1)
        print("\n--- FAZA 2: Sparingi algorytmiczne (Planner, Monte Carlo & Arena 3 Graczy) ---")
        cfg_p2_base = replace(load_realtime_config(), powerups=True, match_seconds=22.0)
        p2_rewards = []
        p2_wins = 0
        for ep in range(episodes_phase2):
            eps = max(0.04, 0.18 - (ep / max(1, episodes_phase2)) * 0.14)
            cfg_p2 = replace(cfg_p2_base, floor=floors[ep % len(floors)])

            # Podział sparingów:
            # 0..149: 1v1 vs PlannerBot
            # 150..299: 1v1 vs MonteCarloBot
            # 300..499: 1v1v1 Arena 3 Graczy: Pure AI vs PlannerBot vs MonteCarloBot!
            if ep < 150:
                sparring = [PlannerBot(cfg_p2.game, 1)]
                match_type = "AI vs Planner"
            elif ep < 300:
                sparring = [MonteCarloBot(cfg_p2.game, 1)]
                match_type = "AI vs MonteCarlo"
            else:
                sparring = [PlannerBot(cfg_p2.game, 1), MonteCarloBot(cfg_p2.game, 2)]
                match_type = "Arena 3P (AI vs Planner vs MC)"

            res = self.run_episode(
                epsilon=eps,
                sparring_bots=sparring,
                seed=base_seed + 20_000 + ep,
                cfg=cfg_p2,
            )
            p2_rewards.append(res["reward"])
            if res["winner"] == 0:
                p2_wins += 1

            if (ep + 1) % 50 == 0 or ep == episodes_phase2 - 1:
                wr = p2_wins / (ep + 1) * 100
                print(f"  Faza 2 | Ep {ep+1}/{episodes_phase2} [{match_type}] | Epsilon: {eps:.2f} | WR P0: {wr:.1f}% | Śr. Nagroda: {np.mean(p2_rewards[-50:]):.3f}")
                self.pool.add(self.online_net, self.total_steps)

            # Ewaluacja walidacyjna co 100 epizodów
            if (ep + 1) % 100 == 0:
                self.evaluate_validation()

        # Faza 3: Elitarna Liga Self-Play z Pamięcią Sparingową
        print("\n--- FAZA 3: Mistrzowska Liga Self-Play z pamięcią sparingową ---")
        cfg_p3_base = replace(load_realtime_config(), powerups=True, floor="mixed", match_seconds=25.0)
        p3_rewards = []
        p3_wins = 0
        for ep in range(episodes_phase3):
            eps = 0.03
            cfg_p3 = replace(cfg_p3_base, floor=floors[ep % len(floors)])

            # 15% losowych wstrzyknięć gier ze sparing partnerami (zapobieganie catastrophic forgetting)
            r_opp = random.random()
            if r_opp < 0.08:
                sparring = [PlannerBot(cfg_p3.game, 1)]
                res = self.run_episode(epsilon=eps, sparring_bots=sparring, seed=base_seed + 30_000 + ep, cfg=cfg_p3)
            elif r_opp < 0.15:
                sparring = [MonteCarloBot(cfg_p3.game, 1)]
                res = self.run_episode(epsilon=eps, sparring_bots=sparring, seed=base_seed + 30_000 + ep, cfg=cfg_p3)
            else:
                opp = self.pool.sample_opponent()
                res = self.run_episode(epsilon=eps, opponent_net=opp, seed=base_seed + 30_000 + ep, cfg=cfg_p3)

            p3_rewards.append(res["reward"])
            if res["winner"] == 0:
                p3_wins += 1

            if (ep + 1) % 100 == 0 or ep == episodes_phase3 - 1:
                wr = p3_wins / (ep + 1) * 100
                print(f"  Faza 3 | Ep {ep+1}/{episodes_phase3} | Epsilon: {eps:.2f} | WR P0: {wr:.1f}% | Śr. Nagroda: {np.mean(p3_rewards[-100:]):.3f}")
                self.pool.add(self.online_net, self.total_steps)
                self.evaluate_validation()

        elapsed_s = time.perf_counter() - start_time
        energy_wh = (elapsed_s / 3600.0) * 15.0

        exported = False
        if self.total_episodes >= 500 and DEFAULT_CHECKPOINT_PATH.exists():
            try:
                best_model, meta = DuelingDQN.load_checkpoint(DEFAULT_CHECKPOINT_PATH)
                best_model.export_numpy_weights(DEFAULT_WEIGHTS_PATH)
                exported = True
                print(f"\n[FINAL CHECKPOINT] Załadowano i wyeksportowano najlepszy model walidacyjny: {meta}")
            except Exception as e:
                print(f"[UWAGA] Błąd odczytu najlepszego checkpointu: {e}")
        elif self.total_episodes < 500:
            print(f"\n[FINAL] Pominięto nadpisanie {DEFAULT_WEIGHTS_PATH} (epizodów={self.total_episodes} < 500).")

        if exported:
            print(f"\n[SUKCES] Zapisano model mistrzowski do: {DEFAULT_CHECKPOINT_PATH} oraz {DEFAULT_WEIGHTS_PATH}")

        ledger_entry = {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "model": "rt_pure_ai_master",
            "episodes": self.total_episodes,
            "steps": self.total_steps,
            "best_val_score": round(self.best_val_score, 4),
            "wall_seconds": round(elapsed_s, 2),
            "energy_wh": round(energy_wh, 4),
            "framework": "torch_dueling_dqn_master",
            "target_npz": str(DEFAULT_WEIGHTS_PATH) if exported else "unchanged",
            "exported_production_npz": exported,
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
