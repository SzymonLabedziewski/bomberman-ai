"""Trening Pure AI od losowych wag przez outcome-only Recurrent PPO (bez maski akcji).

Polityka uczy się wyłącznie z przebiegu gier i wyniku meczu. Nie korzysta z demonstracji,
etykiet nauczyciela, map zagrożeń ani plannerowych nagród. Walidacja działa na osobnych
ziarnach, a publikacja modelu wymaga przejścia bramki wag.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import time

for _env_var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ.setdefault(_env_var, "1")
from collections import deque
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path
from typing import Any

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.distributions import Categorical

from bomberman.config import PROJECT_ROOT
from bomberman.realtime.nn_ppo import ActorCriticResNetGRU
from bomberman.realtime.obs_rt import CANONICAL_H, CANONICAL_W, NUM_ACTIONS, OBS_SCALAR_DIM, OBS_SPATIAL_CH
from bomberman.realtime.rewards_rt import RewardConfig
from bomberman.realtime.vec_env_rt import EnvContext, VecRealtimeEnv
from bomberman.realtime.weights_gate import run_heldout_eval

RUNS_DIR = PROJECT_ROOT / "models" / "rt_pure_ai" / "runs"
DEFAULT_CONFIG = PROJECT_ROOT / "configs" / "train_ppo_rt.json"
LEDGER_PATH = PROJECT_ROOT / "results" / "ai_cost_ledger.json"
PFSP_MEMORY = 200.0
PASSIVE_GRACE_STEPS = 750_000
PASSIVE_LOGS = 20
VAL_SCREEN_BASE_SEED = 1_000_000
VAL_SCREEN_SEED_STRIDE = 50_000
VAL_SCREEN_SEED_SLOTS = 20
VAL_CONFIRM_BASE_SEED = 2_500_000


@dataclass
class PPOConfig:
    total_steps: int = 25_000_000
    schedule_steps: int = 0
    num_workers: int = 8
    envs_per_worker: int = 2
    mirror_per_worker: int = 1
    rollout_steps: int = 128
    seq_len: int = 16
    ppo_epochs: int = 4
    minibatch_chunks: int = 32
    frame_skip: int = 4
    gamma: float = 0.995
    gae_lambda: float = 0.95
    clip_eps: float = 0.20
    target_kl: float = 0.03
    vf_coef: float = 0.50
    ent_coef_start: float = 0.01
    ent_coef_end: float = 0.002
    lr_start: float = 3e-4
    lr_end: float = 5e-5
    max_grad_norm: float = 0.5
    n_blocks: int = 2
    gru_dim: int = 128
    local_radius: int = 3
    enemy_local_radius: int = 0
    eval_every_steps: int = 500_000
    ckpt_every_steps: int = 250_000
    eval_screen_games: int = 20
    eval_confirm_games: int = 50
    rollback_margin: float = 0.15
    seed: int = 42
    device: str = "auto"
    run_id: str = ""
    resume: str = ""
    league_prob: float = 0.60
    combat_drill_prob: float = 0.0
    eval_ref: str = ""
    auto_promote: bool = False
    min_bombs: float = 0.0

    def __post_init__(self) -> None:
        positive_ints = (
            "total_steps", "num_workers", "envs_per_worker", "rollout_steps", "seq_len", "ppo_epochs",
            "minibatch_chunks", "frame_skip", "n_blocks", "gru_dim", "eval_every_steps",
            "ckpt_every_steps", "eval_screen_games", "eval_confirm_games",
        )
        for name in positive_ints:
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{name} musi być dodatnią liczbą całkowitą.")
        for name in ("schedule_steps", "mirror_per_worker", "local_radius", "enemy_local_radius"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} musi być nieujemną liczbą całkowitą.")
        if self.rollout_steps % self.seq_len:
            raise ValueError("rollout_steps musi być wielokrotnością seq_len.")

        bounded = ("gamma", "gae_lambda", "league_prob", "combat_drill_prob")
        for name in bounded:
            value = getattr(self, name)
            if (isinstance(value, bool) or not isinstance(value, (int, float))
                    or not math.isfinite(value) or not 0 <= value <= 1):
                raise ValueError(f"{name} musi być skończoną liczbą z przedziału [0, 1].")
        nonnegative = ("vf_coef", "ent_coef_start", "ent_coef_end", "rollback_margin", "min_bombs")
        for name in nonnegative:
            value = getattr(self, name)
            if (isinstance(value, bool) or not isinstance(value, (int, float))
                    or not math.isfinite(value) or value < 0):
                raise ValueError(f"{name} musi być skończoną liczbą nieujemną.")
        positive = ("clip_eps", "target_kl", "lr_start", "lr_end", "max_grad_norm")
        for name in positive:
            value = getattr(self, name)
            if (isinstance(value, bool) or not isinstance(value, (int, float))
                    or not math.isfinite(value) or value <= 0):
                raise ValueError(f"{name} musi być skończoną liczbą dodatnią.")
        if self.device not in ("auto", "cpu", "cuda"):
            raise ValueError("device musi być jednym z: auto, cpu, cuda.")
        for name in ("run_id", "resume", "eval_ref"):
            if not isinstance(getattr(self, name), str):
                raise ValueError(f"{name} musi być tekstem.")
        if not isinstance(self.auto_promote, bool):
            raise ValueError("auto_promote musi być wartością logiczną.")


class PassivePlay(Exception):
    """Przerwij bieg, gdy polityka przestaje używać bomb przez dłuższy czas."""


def _resolve_repo_path(path_str: str | Path) -> Path:
    p = Path(path_str)
    if not p.exists() and not p.is_absolute():
        cand = PROJECT_ROOT / p
        if cand.exists():
            return cand
    return p


def load_ppo_config(json_path: str | Path | None) -> PPOConfig:
    if not json_path:
        return PPOConfig()
    data = json.loads(_resolve_repo_path(json_path).read_text(encoding="utf-8"))
    unknown = set(data) - {f.name for f in fields(PPOConfig)}
    if unknown:
        raise ValueError(f"nieznane pola w {json_path}: {sorted(unknown)}")
    return PPOConfig(**data)


def compute_gae(rewards: torch.Tensor, values: torch.Tensor, starts: torch.Tensor, last_value: torch.Tensor,
                last_done: torch.Tensor, gamma: float, lam: float) -> tuple[torch.Tensor, torch.Tensor]:
    """GAE dla tensorów [T, N]. `starts[t]` oznacza nowy epizod."""
    adv = torch.zeros_like(rewards)
    last = torch.zeros_like(last_value)
    for t in range(rewards.shape[0] - 1, -1, -1):
        ended = last_done if t == rewards.shape[0] - 1 else starts[t + 1]
        next_v = last_value if t == rewards.shape[0] - 1 else values[t + 1]
        keep = 1.0 - ended.float()
        delta = rewards[t] + gamma * next_v * keep - values[t]
        last = delta + gamma * lam * keep * last
        adv[t] = last
    return adv, adv + values


def to_chunks(x: torch.Tensor, seq_len: int) -> torch.Tensor:
    """[T, N, ...] -> sekwencje [seq_len, liczba_sekwencji, ...]."""
    t_len, n = x.shape[:2]
    k = t_len // seq_len
    rest = x.shape[2:]
    return x.reshape(k, seq_len, n, *rest).transpose(0, 1).reshape(seq_len, k * n, *rest)


def _summarize(infos: deque[dict[str, Any]]) -> dict[str, Any]:
    episodes = [item for item in infos if item["kind"] != "self"]
    if not episodes:
        episodes = list(infos)
    if not episodes:
        return {}

    def mean(key: str, rows: list[dict[str, Any]] = episodes) -> float:
        return round(float(np.mean([row[key] for row in rows])), 3)

    out = {key: mean(key) for key in ("ret", "active_win", "self_kill", "draw", "bombs", "kicks_throws",
                                       "uniq_cells", "len")}
    for kind in ("planner", "montecarlo", "randomsafe", "league", "ffa"):
        rows = [item for item in episodes if item["kind"] == kind]
        if rows:
            out[f"awr_{kind}"] = mean("active_win", rows)
    return out


def _append_ledger(entry: dict[str, Any]) -> None:
    data: dict[str, Any] = {"assumed_cpu_watts": 15.0, "note": "Pure AI training cost ledger", "runs": []}
    if LEDGER_PATH.exists():
        loaded = json.loads(LEDGER_PATH.read_text(encoding="utf-8"))
        data = loaded if isinstance(loaded, dict) else {**data, "runs": loaded}
    data.setdefault("runs", []).append(entry)
    LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = LEDGER_PATH.with_name(LEDGER_PATH.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, LEDGER_PATH)


def train_ppo(cfg: PPOConfig) -> dict[str, Any]:
    resume_path = _resolve_repo_path(cfg.resume) if cfg.resume else None
    if resume_path is not None and not resume_path.exists():
        raise FileNotFoundError(cfg.resume)
    if cfg.auto_promote:
        print("[PURE PPO] auto_promote jest ignorowane do czasu zdefiniowania pełnego benchmarku", flush=True)

    if resume_path is not None:
        run_dir = resume_path.resolve().parent
        if cfg.run_id and (RUNS_DIR / cfg.run_id).resolve() != run_dir:
            raise ValueError("Pure AI wznawiać można tylko w katalogu bieżącego biegu")
    else:
        run_dir = RUNS_DIR / (cfg.run_id or time.strftime("pure_%Y%m%d_%H%M%S"))
    if not cfg.resume and (run_dir / "latest.pt").exists():
        raise FileExistsError(f"{run_dir} zawiera już bieg; wybierz inny run_id")

    league_dir = run_dir / "league"
    league_dir.mkdir(parents=True, exist_ok=True)
    log_path = run_dir / "metrics.jsonl"
    eval_ref_path = _resolve_repo_path(cfg.eval_ref) if cfg.eval_ref else None
    if eval_ref_path is not None and not eval_ref_path.exists():
        print(f"[UWAGA] Brak pliku eval_ref ({cfg.eval_ref}) — wyłączam przeciwnika referencyjnego.", flush=True)
        eval_ref_path = None

    device = torch.device(("cuda" if torch.cuda.is_available() else "cpu") if cfg.device == "auto" else cfg.device)
    torch.set_num_threads(1)
    if device.type == "cuda":
        torch.backends.cudnn.benchmark = True
        torch.backends.cuda.matmul.allow_tf32 = True
        torch.backends.cudnn.allow_tf32 = True
    torch.manual_seed(cfg.seed)
    np.random.seed(cfg.seed)

    global_steps, best_score, lr_scale, eval_idx = 0, -1.0, 1.0, 0
    pfsp: dict[str, tuple[float, float]] = {}
    opt_state: dict[str, Any] | None = None
    schedule_steps = cfg.schedule_steps or cfg.total_steps
    if resume_path is not None:
        model, meta, opt_state = ActorCriticResNetGRU.load_checkpoint(resume_path, map_location=str(device))
        model = model.to(device)
        wanted = (OBS_SCALAR_DIM, OBS_SPATIAL_CH, NUM_ACTIONS)
        got = (model.config["in_scalars"], model.config["in_channels"], model.num_actions)
        if got != wanted:
            raise ValueError(f"wymiary checkpointu {got} nie pasują do aktualnej obserwacji {wanted}")
        global_steps = int(meta.get("global_steps", 0))
        best_score = float(meta.get("best_score", -1.0))
        lr_scale = float(meta.get("lr_scale", 1.0))
        eval_idx = int(meta.get("eval_idx", 0))
        pfsp = {str(k): (float(v[0]), float(v[1])) for k, v in (meta.get("pfsp") or {}).items()}
        schedule_steps = cfg.schedule_steps or int(meta.get("schedule_steps", schedule_steps))
        print(f"[RESUME] {cfg.resume}: krok {global_steps}, rekord {best_score:.4f}", flush=True)
    else:
        model = ActorCriticResNetGRU(n_blocks=cfg.n_blocks, gru_dim=cfg.gru_dim,
                                     local_radius=cfg.local_radius,
                                     enemy_local_radius=cfg.enemy_local_radius).to(device)
        model.export_numpy_weights(league_dir / "ckpt_0000000000.npz")
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "config.json").write_text(json.dumps({**asdict(cfg), "schedule_steps": schedule_steps}, indent=2),
                                         encoding="utf-8")

    on_gpu = device.type == "cuda"

    def new_optimizer() -> torch.optim.AdamW:
        return torch.optim.AdamW(model.parameters(), lr=cfg.lr_start, eps=1e-5,
                                 weight_decay=1e-4, fused=on_gpu)

    optimizer = new_optimizer()
    if opt_state is not None:
        for group in opt_state["param_groups"]:
            group["fused"], group["foreach"] = on_gpu, None
        optimizer.load_state_dict(opt_state)

    def save(path: Path, **extra: Any) -> None:
        model.save_checkpoint(path, optimizer=optimizer, meta={
            "global_steps": global_steps, "schedule_steps": schedule_steps, "best_score": best_score,
            "lr_scale": lr_scale, "eval_idx": eval_idx, "pfsp": pfsp, "train_config": asdict(cfg), **extra})

    def save_latest(**extra: Any) -> None:
        save(run_dir / "latest.pt", **extra)
        model.export_numpy_weights(run_dir / "latest.npz")

    reward_cfg = RewardConfig()
    env = VecRealtimeEnv(cfg.num_workers, cfg.envs_per_worker, cfg.mirror_per_worker, cfg.frame_skip,
                         cfg.seed + global_steps, league_dir, reward_cfg)
    n, t_len = env.n_agents, cfg.rollout_steps
    n_chunks = t_len // cfg.seq_len
    print(f"[PURE PPO] {run_dir} | {device} | {n} agentów | cel {cfg.total_steps} | "
          f"{sum(p.numel() for p in model.parameters())} parametrów", flush=True)
    buf = {
        "sp": torch.zeros((t_len, n, OBS_SPATIAL_CH, CANONICAL_H, CANONICAL_W), device=device),
        "sc": torch.zeros((t_len, n, OBS_SCALAR_DIM), device=device),
        "act": torch.zeros((t_len, n), dtype=torch.long, device=device),
        "logp": torch.zeros((t_len, n), device=device),
        "val": torch.zeros((t_len, n), device=device),
        "rew": torch.zeros((t_len, n), device=device),
        "start": torch.zeros((t_len, n), dtype=torch.bool, device=device),
    }
    buf_h = torch.zeros((n_chunks, n, model.gru_dim), device=device)
    recent: deque[dict[str, Any]] = deque(maxlen=400)
    h = model.initial_state(n, device=device)
    done = torch.zeros(n, dtype=torch.bool, device=device)
    next_ckpt = global_steps + cfg.ckpt_every_steps
    next_eval = global_steps + cfg.eval_every_steps
    bad_evals = high_kl = passive_logs = update = 0
    start_steps = global_steps
    t_start = time.perf_counter()
    eval_seconds = 0.0
    last_log_steps, last_log_t, last_log_eval_s = global_steps, t_start, 0.0
    status = "done"

    def env_context() -> EnvContext:
        return EnvContext(progress=min(1.0, global_steps / max(1, schedule_steps)), pfsp=dict(pfsp),
                          league_prob=cfg.league_prob, combat_drill_prob=cfg.combat_drill_prob)

    def obs_to_device() -> tuple[torch.Tensor, torch.Tensor]:
        out = tuple(torch.from_numpy(env.views[key]) for key in ("sp", "sc"))
        return tuple(item.to(device) if device.type != "cpu" else item.clone() for item in out)  # type: ignore[return-value]

    def run_eval(cand: Path, games: int, **kwargs: Any) -> dict[str, Any]:
        result = run_heldout_eval(cand, games_per_opp=games, workers=min(16, cfg.num_workers),
                                  ref=eval_ref_path, allow_legacy_ref=eval_ref_path is not None, **kwargs)
        return {key: value for key, value in result.items() if key != "slices"}

    def evaluate() -> None:
        nonlocal best_score, bad_evals, lr_scale, eval_idx, optimizer, eval_seconds
        t0 = time.perf_counter()
        candidate = run_dir / "candidate.npz"
        model.export_numpy_weights(candidate)
        screen_seed = VAL_SCREEN_BASE_SEED + (eval_idx % VAL_SCREEN_SEED_SLOTS) * VAL_SCREEN_SEED_STRIDE
        eval_idx += 1
        screen = run_eval(candidate, cfg.eval_screen_games, base_seed=screen_seed)
        print(f"  [WALIDACJA N={screen['total_games']} seed={screen_seed}] {json.dumps(screen)}", flush=True)
        row: dict[str, Any] = {"step": global_steps, "eval_seed": screen_seed, "eval": screen}
        if screen["val_score"] > best_score - 0.02:
            confirm = run_eval(candidate, cfg.eval_confirm_games, base_seed=VAL_CONFIRM_BASE_SEED)
            print(f"  [POTWIERDZENIE N={confirm['total_games']} seed={VAL_CONFIRM_BASE_SEED}] {json.dumps(confirm)}", flush=True)
            row["confirm"] = confirm
            if confirm["val_score"] > best_score:
                best_score = float(confirm["val_score"])
                save(run_dir / "best.pt", eval=confirm)
                model.export_numpy_weights(run_dir / "best.npz")
                print(f"  [REKORD] val_score={best_score:.4f}", flush=True)
        bad_evals = bad_evals + 1 if screen["val_score"] < best_score - cfg.rollback_margin else 0
        if bad_evals >= 3 and best_score > 0.10 and (run_dir / "best.pt").exists():
            best, _, best_opt = ActorCriticResNetGRU.load_checkpoint(run_dir / "best.pt", map_location=str(device))
            model.load_state_dict(best.state_dict())
            lr_scale *= 0.7
            if best_opt is not None:
                for group in best_opt["param_groups"]:
                    group["fused"], group["foreach"] = on_gpu, None
                optimizer.load_state_dict(best_opt)
            else:
                optimizer = new_optimizer()
            bad_evals = 0
            print("  [ROLLBACK] powrót do best.pt (zachowano stan AdamW), learning rate x0.7", flush=True)
        with log_path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(row) + "\n")
        eval_seconds += time.perf_counter() - t0

    try:
        env.set_context(env_context())
        env.reset()
        sp, sc = obs_to_device()
        while global_steps < cfg.total_steps:
            progress = min(1.0, global_steps / max(1, schedule_steps))
            lr = (cfg.lr_start + (cfg.lr_end - cfg.lr_start) * progress) * lr_scale
            ent_coef = cfg.ent_coef_start + (cfg.ent_coef_end - cfg.ent_coef_start) * progress
            for group in optimizer.param_groups:
                group["lr"] = lr
            env.set_context(env_context())

            model.eval()
            for t in range(t_len):
                if t % cfg.seq_len == 0:
                    buf_h[t // cfg.seq_len] = h
                h = h * (~done).float().unsqueeze(-1)
                buf["sp"][t], buf["sc"][t] = sp, sc
                buf["start"][t] = done
                act, logp, val, h = model.act_batch(sp, sc, h)
                buf["act"][t], buf["logp"][t], buf["val"][t] = act, logp, val
                for info in env.step(act.cpu().numpy()):
                    recent.append(info)
                    ckpts = info.get("ckpts") or ([info["ckpt"]] if info.get("ckpt") else [])
                    for ckpt_name in ckpts:
                        games, losses = pfsp.get(ckpt_name, (0.0, 0.0))
                        if games >= PFSP_MEMORY:
                            games, losses = games / 2.0, losses / 2.0
                        pfsp[ckpt_name] = (games + 1.0, losses + 1.0 - info["won"])
                buf["rew"][t] = torch.from_numpy(env.views["rew"]).to(device)
                done = torch.from_numpy(env.views["done"].copy()).to(device)
                sp, sc = obs_to_device()
            global_steps += t_len * n
            update += 1

            with torch.no_grad():
                _, last_val, _ = model.forward_step(sp, sc, h * (~done).float().unsqueeze(-1))
            adv, ret = compute_gae(buf["rew"], buf["val"], buf["start"], last_val, done, cfg.gamma, cfg.gae_lambda)
            data = {key: to_chunks(value, cfg.seq_len) for key, value in {**buf, "adv": adv, "ret": ret}.items()
                    if key != "rew"}
            h0 = buf_h.reshape(n_chunks * n, model.gru_dim)
            explained = 1.0 - float((ret - buf["val"]).var()) / max(1e-8, float(ret.var()))

            model.train()
            logs: dict[str, list[float]] = {key: [] for key in ("pg", "vf", "ent", "kl", "clip")}
            for _ in range(cfg.ppo_epochs):
                perm = torch.randperm(n_chunks * n, device=device)
                epoch_kl: list[float] = []
                for i in range(0, perm.numel(), cfg.minibatch_chunks):
                    ix = perm[i : i + cfg.minibatch_chunks]
                    batch = {key: value[:, ix] for key, value in data.items()}
                    logits, vals, _ = model.forward_sequence(batch["sp"], batch["sc"], batch["start"], h0[ix],
                                                              amp=on_gpu)
                    dist = Categorical(logits=logits)
                    log_ratio = dist.log_prob(batch["act"]) - batch["logp"]
                    ratio = log_ratio.exp()
                    advantage = (batch["adv"] - batch["adv"].mean()) / (batch["adv"].std() + 1e-8)
                    pg = -torch.min(advantage * ratio,
                                    advantage * ratio.clamp(1 - cfg.clip_eps, 1 + cfg.clip_eps)).mean()
                    vf = F.smooth_l1_loss(vals, batch["ret"])
                    ent = dist.entropy().mean()
                    loss = pg + cfg.vf_coef * vf - ent_coef * ent
                    if not torch.isfinite(loss):
                        raise FloatingPointError(f"NaN/Inf w funkcji straty (krok {global_steps})")
                    optimizer.zero_grad()
                    loss.backward()
                    nn.utils.clip_grad_norm_(model.parameters(), cfg.max_grad_norm)
                    optimizer.step()
                    with torch.no_grad():
                        kl = ((ratio - 1.0) - log_ratio).mean()
                        clip = ((ratio - 1.0).abs() > cfg.clip_eps).float().mean()
                        values = torch.stack((pg, vf, ent, kl, clip)).detach().tolist()
                    for key, value in zip(logs, values):
                        logs[key].append(float(value))
                    epoch_kl.append(float(values[3]))
                if epoch_kl and float(np.mean(epoch_kl)) > cfg.target_kl:
                    break
            mean_kl = float(np.mean(logs["kl"]))
            high_kl = high_kl + 1 if mean_kl > 0.08 else 0
            if high_kl >= 3:
                lr_scale *= 0.5
                high_kl = 0

            if update % 5 == 0:
                now = time.perf_counter()
                elapsed = max(1e-6, (now - last_log_t) - (eval_seconds - last_log_eval_s))
                sps = (global_steps - last_log_steps) / elapsed
                last_log_steps, last_log_t, last_log_eval_s = global_steps, now, eval_seconds
                summary = _summarize(recent)
                row = {"step": global_steps, "sps": round(sps, 1), "lr": lr, "progress": round(progress, 4),
                       **{key: round(float(np.mean(values)), 4) for key, values in logs.items()},
                       "explained_var": round(explained, 3), **summary}
                with log_path.open("a", encoding="utf-8") as file:
                    file.write(json.dumps(row) + "\n")
                eta_h = max(0.0, cfg.total_steps - global_steps) / max(1.0, sps) / 3600.0
                print(f"{global_steps / 1e6:7.2f}M/{cfg.total_steps / 1e6:.2f}M {sps:5.0f} krok/s ETA {eta_h:4.1f}h | "
                      f"ret={summary.get('ret', 0):+.2f} aWR={summary.get('active_win', 0):.2f} "
                      f"P={summary.get('awr_planner', 0):.2f} MC={summary.get('awr_montecarlo', 0):.2f} "
                      f"RS={summary.get('awr_randomsafe', 0):.2f} league={summary.get('awr_league', 0):.2f} "
                      f"sk={summary.get('self_kill', 0):.2f} draw={summary.get('draw', 0):.2f} "
                      f"bombs={summary.get('bombs', 0):.1f} kl={row['kl']:.3f}", flush=True)
                low = cfg.min_bombs > 0 and global_steps > PASSIVE_GRACE_STEPS and summary.get("bombs", 99.0) < cfg.min_bombs
                passive_logs = passive_logs + 1 if low else 0
                if passive_logs >= PASSIVE_LOGS:
                    raise PassivePlay(f"średnio {summary['bombs']:.1f} bomb na grę, próg {cfg.min_bombs}")

            if global_steps >= next_ckpt:
                model.export_numpy_weights(league_dir / f"ckpt_{global_steps:010d}.npz")
                save_latest()
                next_ckpt += cfg.ckpt_every_steps
            if global_steps >= next_eval:
                model.eval()
                evaluate()
                next_eval += cfg.eval_every_steps
        model.eval()
        save_latest()
        evaluate()
        save_latest()
    except KeyboardInterrupt:
        status = "interrupted"
        save_latest()
        print(f"\n[STOP] zapisano {run_dir}/latest.pt (krok {global_steps})", flush=True)
    except PassivePlay as exc:
        status = "passive_stop"
        save_latest()
        print(f"[ALARM] Polityka przestała używać bomb: {exc}", flush=True)
    except FloatingPointError as exc:
        status = "nan_abort"
        print(f"[ALARM] {exc}. Wznów z {run_dir}/latest.pt z mniejszym lr_start.", flush=True)
    finally:
        env.close()

    wall = time.perf_counter() - t_start
    cpu_seconds_est = round(wall * max(1, cfg.num_workers), 2)
    energy_wh_est = round(cpu_seconds_est / 3600.0 * 15.0, 4)
    result = {"timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"), "model": "pure_ai_outcome_ppo_v3",
              "run_dir": str(run_dir), "status": status, "steps": global_steps,
              "steps_this_run": global_steps - start_steps, "workers": cfg.num_workers, "device": str(device),
              "best_val_score": round(best_score, 4), "wall_seconds": round(wall, 1),
              "cpu_seconds_est": cpu_seconds_est, "energy_wh_est": energy_wh_est,
              "framework": "torch_recurrent_ppo"}
    _append_ledger(result)
    return result


def add_ppo_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--config-json", default=str(DEFAULT_CONFIG), help="plik konfiguracji PPO")
    parser.add_argument("--total-steps", type=int, default=None)
    parser.add_argument("--envs-per-worker", type=int, default=None)
    parser.add_argument("--run-id", default=None)


def config_from_args(args: argparse.Namespace) -> PPOConfig:
    cfg = load_ppo_config(args.config_json)
    overrides = {"total_steps": args.total_steps, "envs_per_worker": args.envs_per_worker,
                 "run_id": args.run_id, "resume": args.resume, "seed": args.seed,
                 "device": args.device, "num_workers": args.workers}
    return replace(cfg, **{key: value for key, value in overrides.items() if value is not None})


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Trening Pure AI od losowych wag (Recurrent PPO bez maski)")
    add_ppo_args(parser)
    parser.add_argument("--workers", type=int, default=None)
    parser.add_argument("--resume", default=None)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--device", default=None, choices=("auto", "cpu", "cuda"))
    print(json.dumps(train_ppo(config_from_args(parser.parse_args(argv))), indent=2))


if __name__ == "__main__":
    main()
