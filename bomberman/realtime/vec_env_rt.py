"""Równoległe środowiska do samodzielnego treningu PPO.

Sieć dostaje wyłącznie obserwację gry i nagrodę za wynik. Nie zbieramy demonstracji,
nie pytamy Plannera o etykiety i nie przekazujemy do sieci map zagrożeń.
"""

from __future__ import annotations

import multiprocessing as mp
import random
import traceback
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import numpy as np

from bomberman.ai.baselines import RandomSafeBot
from bomberman.ai.montecarlo_bot import MonteCarloBot
from bomberman.ai.planner_bot import PlannerBot
from bomberman.realtime.bots import BotDriver
from bomberman.realtime.config import POWERUP_KEYS, RealtimeConfig, load_realtime_config
from bomberman.realtime.engine import RtGame
from bomberman.realtime.nn_model import NumpyRecurrentPolicy
from bomberman.realtime.obs_rt import (
    CANONICAL_H,
    CANONICAL_W,
    OBS_SCALAR_DIM,
    OBS_SPATIAL_CH,
    apply_action,
    extract_observation_v2,
)
from bomberman.realtime.rewards_rt import OutcomeReward, RewardConfig

FLOORS = ("grass", "ice", "sand", "mixed")
TRAIN_SEED_MIN = 10_000_000
TRAIN_SEED_MAX = 2_000_000_000
BOARD_SIDES = (7, 9, 11, 13, 15)
PLAYER_WEIGHTS = (0.40, 0.30, 0.30)
SPARRING_WEIGHTS = (0.45, 0.35, 0.20)
ARGMAX_OPPONENT_PROB = 0.5
ROLE_DROPOUT_PROB = 0.15
ROLE_DROPOUT_RANDOM_PROB = 0.05


def _observed_opponent_kind(rng: random.Random, true_kind: str) -> str:
    """Losowe maskowanie etykiety rywala do kategorii spoza sparingów (chroni przed wejściami OOD)."""
    r = rng.random()
    if r < ROLE_DROPOUT_PROB:
        return "human"
    if r < ROLE_DROPOUT_PROB + ROLE_DROPOUT_RANDOM_PROB:
        return "random"
    return true_kind

_FIELDS: dict[str, tuple[tuple[int, ...], Any]] = {
    "sp": ((OBS_SPATIAL_CH, CANONICAL_H, CANONICAL_W), np.float32),
    "sc": ((OBS_SCALAR_DIM,), np.float32),
    "act": ((), np.int64),
    "rew": ((), np.float32),
    "done": ((), np.bool_),
}


@dataclass
class EnvContext:
    """Parametry przeciwników i próbkowania warunków odświeżane raz na rollout."""

    progress: float = 0.0
    pfsp: dict[str, tuple[float, float]] = field(default_factory=dict)
    league_prob: float = 0.60
    combat_drill_prob: float = 0.0


def pfsp_weight(games: float, losses: float) -> float:
    """Częściej losuj checkpointy, z którymi aktualny bot częściej przegrywa."""
    loss_rate = (losses + 1.0) / (games + 2.0)
    return loss_rate**2 + 0.05


def sample_match_config(rng: random.Random) -> RealtimeConfig:
    """Losuje rozmiar, kształt, podłoże i ustawienia z zakresu dostępnego w menu."""
    base = load_realtime_config()
    width, height = rng.choices(BOARD_SIDES, weights=(0.12, 0.20, 0.26, 0.22, 0.20), k=2)
    kinds = POWERUP_KEYS
    if rng.random() < 0.40:
        chosen = rng.sample(POWERUP_KEYS, rng.randint(1, len(POWERUP_KEYS) - 1))
        kinds = tuple(k for k in POWERUP_KEYS if k in chosen)
    fuse = rng.choices((3, 4, 5, 6, 7, 8), weights=(0.22, 0.10, 0.40, 0.08, 0.08, 0.12), k=1)[0]
    match_s = rng.uniform(45.0, 90.0) if rng.random() < 0.75 else rng.uniform(90.0, 180.0)
    powerups = rng.random() < 0.72
    radius = rng.choice((1, 2)) if powerups else (2 if rng.random() < 0.75 else 1)
    return replace(
        base,
        floor=rng.choice(FLOORS),
        powerups=powerups,
        powerup_rate=round(rng.uniform(0.10, 1.00), 2),
        powerup_kinds=kinds,
        match_seconds=match_s,
        game=replace(base.game, box_density=round(rng.uniform(0.10, 0.70), 2), width=width,
                     height=height, bomb_timer=fuse, bomb_radius=radius),
    )


def sample_combat_drill_config(rng: random.Random) -> RealtimeConfig:
    """Krótsze, otwarte mecze zwiększają liczbę późnych faz gry w próbce treningowej."""
    cfg = sample_match_config(rng)
    return replace(cfg, powerups=rng.random() < 0.92, match_seconds=rng.uniform(25.0, 45.0),
                   game=replace(cfg.game, box_density=round(rng.uniform(0.05, 0.28), 2)))


def random_loadout(rng: random.Random, game: RtGame) -> None:
    """Losowe legalne ulepszenia startowe, żeby sieć widziała też późne konfiguracje."""
    cfg = game.cfg
    pool = set(cfg.powerup_kinds)
    for player in game.state.players:
        stats = player.stats
        if "bomb_up" in pool and rng.random() < 0.6:
            stats.max_bombs = min(cfg.max_bombs_cap, stats.max_bombs + rng.randint(1, 3))
        if "fire_up" in pool and rng.random() < 0.6:
            stats.radius = min(cfg.max_radius_cap, stats.radius + rng.randint(1, 3))
        if "speed_up" in pool and rng.random() < 0.5:
            stats.speed = min(cfg.max_speed, stats.speed + cfg.speed_step * rng.randint(1, 3))
        if "kick" in pool and rng.random() < 0.5:
            stats.can_kick = True
        if "throw" in pool and rng.random() < 0.5:
            stats.can_throw = max(int(stats.can_throw), rng.randint(1, 2))


def make_sparring_bot(kind: str, cfg: RealtimeConfig, seed: int) -> Any:
    if kind == "planner":
        return PlannerBot(cfg.game, seed=seed)
    if kind == "montecarlo":
        return MonteCarloBot(cfg.game, seed=seed, realtime=True)
    if kind == "randomsafe":
        return RandomSafeBot(cfg.game, seed=seed)
    raise ValueError(f"nieznany przeciwnik sparingowy: {kind}")


class EnvSlot:
    """Jedna gra. Sieć steruje jednym miejscem lub obiema stronami w lustrzanym self-play."""

    def __init__(self, seed: int, frame_skip: int, league_dir: Path, reward_cfg: RewardConfig, mirror: bool) -> None:
        self.rng = random.Random(seed)
        self.np_rng = np.random.default_rng(seed)
        self.frame_skip = frame_skip
        self.league_dir = league_dir
        self.mirror = mirror
        self.n_agents = 2 if mirror else 1
        self.outcome_reward = OutcomeReward(reward_cfg)
        self.game: RtGame | None = None
        self.seats: list[int] = []
        self.drivers: list[BotDriver] = []
        self.policies: dict[int, tuple[NumpyRecurrentPolicy, np.ndarray, bool]] = {}
        self.policy_names: dict[int, str] = {}
        self.opp_kind = ""
        self.opp_ckpt = ""
        self.opp_ckpts: list[str] = []
        self.ep_len = 0
        self.ep_return = 0.0

    def _load_league_policy(self, ctx: EnvContext) -> tuple[NumpyRecurrentPolicy, str] | None:
        checkpoints = sorted(self.league_dir.glob("ckpt_*.npz"))
        if not checkpoints:
            return None
        weights = [pfsp_weight(*ctx.pfsp.get(path.name, (0.0, 0.0))) for path in checkpoints]
        chosen = self.rng.choices(checkpoints, weights=weights, k=1)[0]
        return NumpyRecurrentPolicy.load(chosen), chosen.name

    def reset(self, ctx: EnvContext) -> None:
        rng = self.rng
        seed = rng.randint(TRAIN_SEED_MIN, TRAIN_SEED_MAX)
        drill = ctx.combat_drill_prob > 0.0 and rng.random() < ctx.combat_drill_prob
        cfg = sample_combat_drill_config(rng) if drill else sample_match_config(rng)
        n_players = 2 if self.mirror else rng.choices((2, 3, 4), weights=PLAYER_WEIGHTS, k=1)[0]
        self.game = game = RtGame(cfg, seed=seed, n_players=n_players)
        if cfg.powerups and (drill or ctx.progress >= 0.10) and rng.random() < (0.75 if drill else 0.25):
            random_loadout(rng, game)

        for drv in self.drivers:
            if hasattr(drv, "close"):
                drv.close(wait=False)
        self.drivers = []
        self.policies = {}
        self.policy_names = {}
        self.opp_ckpt = ""
        self.opp_ckpts = []
        if self.mirror:
            self.seats = [0, 1]
            self.opp_kind = "self"
            for player in game.state.players:
                player.kind = "pure_ai"
        else:
            seat = rng.randrange(n_players)
            self.seats = [seat]
            for player in game.state.players:
                player.kind = "pure_ai" if player.id == seat else "human"
            self.opp_kind = ""
            for pid in range(n_players):
                if pid == seat:
                    continue
                league = self._load_league_policy(ctx) if rng.random() < ctx.league_prob else None
                if league is not None:
                    policy, name = league
                    self.policies[pid] = (policy, policy.zero_hidden(), rng.random() < ARGMAX_OPPONENT_PROB)
                    self.policy_names[pid] = name
                    game.state.players[pid].kind = _observed_opponent_kind(rng, "pure_ai")
                    self.opp_kind = "league"
                    if name not in self.opp_ckpts:
                        self.opp_ckpts.append(name)
                    if n_players == 2:
                        self.opp_ckpt = name
                    continue
                kind = rng.choices(("planner", "montecarlo", "randomsafe"),
                                   weights=SPARRING_WEIGHTS, k=1)[0]
                game.state.players[pid].kind = _observed_opponent_kind(rng, kind)
                self.drivers.append(BotDriver(make_sparring_bot(kind, cfg, seed + pid + 1), pid, game,
                                              seek_items=cfg.powerups, sync=True))
                self.opp_kind = kind
            if n_players > 2:
                self.opp_kind = "ffa"

        self.outcome_reward.reset(game)
        self.ep_len = 0
        self.ep_return = 0.0

    def step(self, actions: np.ndarray) -> tuple[list[float], bool, dict[str, Any] | None]:
        game = self.game
        assert game is not None
        taken = {seat: int(act) for seat, act in zip(self.seats, actions)}
        for pid, (policy, hidden, argmax) in list(self.policies.items()):
            if not game.state.players[pid].alive:
                continue
            sp, sc = extract_observation_v2(game, pid)
            action, hidden, _ = policy.act(sp, sc, hidden, deterministic=argmax, rng=self.np_rng)
            self.policies[pid] = (policy, hidden, argmax)
            taken[pid] = action
        for pid, action in taken.items():
            apply_action(game, pid, action)

        events: list[dict[str, Any]] = []
        for _ in range(self.frame_skip):
            if game.done:
                break
            for driver in self.drivers:
                driver.update(game)
            events.extend(game.step())

        rewards = self.outcome_reward.compute(game, events)
        out = [float(rewards[seat]) for seat in self.seats]
        self.ep_len += 1
        self.ep_return += out[0]
        done = bool(game.done or not game.state.players[self.seats[0]].alive)
        info = None
        if done:
            me = self.seats[0]
            tracker = self.outcome_reward.trackers[me]
            won = game.winner == me
            is_draw = game.winner == -1 and game.state.players[me].alive
            pfsp_updates: list[tuple[str, float]] = []
            if len(game.state.players) == 2:
                if self.opp_ckpt:
                    pfsp_updates.append((self.opp_ckpt, 0.0 if won else (0.5 if is_draw else 1.0)))
            elif self.policy_names:
                me_death = tracker.death_step
                per_ckpt: dict[str, float] = {}
                for opp_pid, ckpt_name in self.policy_names.items():
                    opp_p = game.state.players[opp_pid]
                    opp_death = self.outcome_reward.trackers[opp_pid].death_step
                    if won:
                        credit: float | None = 0.0
                    elif is_draw:
                        credit = 0.5 if opp_p.alive else 0.0
                    else:
                        outlived = opp_p.alive or (me_death is not None and (opp_death is None or opp_death > me_death))
                        credit = 1.0 if (game.winner == opp_pid or outlived) else None
                    if credit is not None:
                        prev = per_ckpt.get(ckpt_name)
                        per_ckpt[ckpt_name] = credit if prev is None else max(prev, credit)
                pfsp_updates = list(per_ckpt.items())
            info = {
                "kind": self.opp_kind,
                "ckpt": self.opp_ckpt,
                "ckpts": list(self.opp_ckpts),
                "pfsp_updates": pfsp_updates,
                "ret": self.ep_return,
                "len": self.ep_len,
                "won": int(won),
                "active_win": int(won and (tracker.real_bombs + tracker.real_kicks + tracker.real_throws) > 0),
                "draw": int(is_draw),
                "self_kill": int(tracker.self_killed),
                "bombs": tracker.real_bombs,
                "kicks_throws": tracker.real_kicks + tracker.real_throws,
                "uniq_cells": len(tracker.unique_cells),
            }
        return out, done, info


def _view(raw: Any, name: str, n_agents: int) -> np.ndarray:
    shape, dtype = _FIELDS[name]
    return np.frombuffer(raw, dtype=dtype).reshape((n_agents, *shape))


def _worker_main(conn: Any, raws: dict[str, Any], n_total: int, first_row: int, slot_args: list[tuple]) -> None:
    try:
        views = {name: _view(raw, name, n_total) for name, raw in raws.items()}
        slots = [EnvSlot(*args) for args in slot_args]
        ctx = EnvContext()

        def write_obs(slot: EnvSlot, row: int) -> None:
            assert slot.game is not None
            for offset, seat in enumerate(slot.seats):
                extract_observation_v2(
                    slot.game, seat,
                    out_sp=views["sp"][row + offset], out_sc=views["sc"][row + offset],
                )

        while True:
            cmd, payload = conn.recv()
            if cmd == "close":
                return
            if cmd == "ctx":
                ctx = payload
                continue
            infos: list[dict[str, Any]] = []
            row = first_row
            for slot in slots:
                if cmd == "reset":
                    slot.reset(ctx)
                    done = False
                else:
                    rewards, done, info = slot.step(views["act"][row : row + slot.n_agents])
                    views["rew"][row : row + slot.n_agents] = rewards
                    if done:
                        assert info is not None
                        infos.append(info)
                        slot.reset(ctx)
                views["done"][row : row + slot.n_agents] = done
                write_obs(slot, row)
                row += slot.n_agents
            conn.send(("ok", infos))
    except (KeyboardInterrupt, EOFError, BrokenPipeError):
        return
    except Exception:
        conn.send(("error", traceback.format_exc()))


class VecRealtimeEnv:
    """Wieloprocesowe środowisko realtime PPO z pamięcią współdzieloną."""

    def __init__(self, workers: int, envs_per_worker: int, mirror_per_worker: int, frame_skip: int, seed: int,
                 league_dir: Path, reward_cfg: RewardConfig) -> None:
        if not 0 <= mirror_per_worker <= envs_per_worker:
            raise ValueError("mirror_per_worker musi być z przedziału [0, envs_per_worker]")
        per_worker = envs_per_worker + mirror_per_worker
        self.n_agents = workers * per_worker
        ctx = mp.get_context("spawn")
        raws = {}
        for name, (shape, dtype) in _FIELDS.items():
            size = int(np.prod(shape, dtype=np.int64)) * np.dtype(dtype).itemsize * self.n_agents
            raws[name] = ctx.RawArray("b", size)
        self.views = {name: _view(raw, name, self.n_agents) for name, raw in raws.items()}
        self.conns: list[Any] = []
        self.procs: list[Any] = []
        for worker in range(workers):
            slot_args = [
                (seed * 1_000_003 + worker * 1009 + env_idx * 37, frame_skip, league_dir, reward_cfg,
                 env_idx < mirror_per_worker)
                for env_idx in range(envs_per_worker)
            ]
            parent, child = ctx.Pipe()
            proc = ctx.Process(target=_worker_main,
                               args=(child, raws, self.n_agents, worker * per_worker, slot_args), daemon=True)
            proc.start()
            child.close()
            self.conns.append(parent)
            self.procs.append(proc)

    def _broadcast(self, cmd: str, payload: Any = None) -> None:
        for conn in self.conns:
            conn.send((cmd, payload))

    def _gather(self) -> list[dict[str, Any]]:
        infos: list[dict[str, Any]] = []
        for worker, conn in enumerate(self.conns):
            try:
                status, payload = conn.recv()
            except EOFError as exc:
                raise RuntimeError(f"worker {worker} zakończył się nieoczekiwanie (brak RAM?)") from exc
            if status != "ok":
                raise RuntimeError(f"błąd w workerze {worker}:\n{payload}")
            infos.extend(payload)
        return infos

    def set_context(self, ctx: EnvContext) -> None:
        self._broadcast("ctx", ctx)

    def reset(self) -> None:
        self._broadcast("reset")
        self._gather()

    def step(self, actions: np.ndarray) -> list[dict[str, Any]]:
        self.views["act"][:] = actions
        self._broadcast("step")
        return self._gather()

    def close(self) -> None:
        for conn in self.conns:
            try:
                conn.send(("close", None))
                conn.close()
            except (OSError, BrokenPipeError):
                pass
        for proc in self.procs:
            proc.join(timeout=2.0)
            if proc.is_alive():
                proc.terminate()
