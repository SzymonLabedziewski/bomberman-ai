"""Trening Pure AI V2: Recurrent Maskable PPO (ResNet-lite + GRU) z warm-startem Behavior Cloning.

Przebieg:
1. BC: Planner i MonteCarlo grają, sieć (razem z GRU i krytykiem) uczy się na ich epizodach. Potem DAgger: gra sieć,
   a Planner podpowiada, co zrobić w stanach, do których sama doprowadziła.
2. PPO: self-play, liga PFSP i boty. Planner w każdym kroku podpowiada, co zrobiłby w stanie bota (tylko trening).
   Pierwsze `imitation_only_steps` to sama nauka z podpowiedzi i krytyk; potem dochodzi nagroda, a waga podpowiedzi maleje.
3. Co `eval_every_steps` walidacja na osobnych ziarnach i bramka promocji do wag produkcyjnych.

Wszystko trafia do `models/rt_pure_ai/runs/<run_id>/`. Ctrl+C zapisuje `latest.pt`, z którego można wznowić.
Różnice względem audytu i ich uzasadnienie: docs/pure_ai_training.md.
"""

from __future__ import annotations

import argparse
import json
import math
import multiprocessing as mp
import os
import random
import time
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path
from typing import Any

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.distributions import Categorical

from bomberman.realtime.nn_ppo import ActorCriticResNetGRU
from bomberman.realtime.obs_rt import CANONICAL_H, CANONICAL_W, NUM_ACTIONS, OBS_SCALAR_DIM, OBS_SPATIAL_CH
from bomberman.realtime.rewards_rt import RewardConfig
from bomberman.realtime.vec_env_rt import EnvContext, VecRealtimeEnv, collect_dagger_game, collect_demo_game
from bomberman.realtime.weights_gate import check_and_promote, run_heldout_eval

RUNS_DIR = Path("models/rt_pure_ai/runs")
DEFAULT_CONFIG = Path("configs/train_ppo_rt.json")
LEDGER_PATH = Path("results/ai_cost_ledger.json")
PFSP_MEMORY = 200.0     # po tylu grach z checkpointem starsze wyniki tracą połowę wagi


@dataclass
class PPOConfig:
    total_steps: int = 25_000_000
    schedule_steps: int = 0          # horyzont curriculum/wygaszania; 0 = total_steps (przy wznowieniu: z checkpointu)
    num_workers: int = 16            # 18 rdzeni: 2 zostają dla procesu głównego i systemu
    envs_per_worker: int = 4
    mirror_per_worker: int = 1       # gry self-play zbierające dane z obu stron
    rollout_steps: int = 128
    seq_len: int = 16
    ppo_epochs: int = 4
    minibatch_chunks: int = 32
    frame_skip: int = 4
    gamma: float = 0.995
    gae_lambda: float = 0.95
    clip_eps: float = 0.20
    target_kl: float = 0.03          # przerwanie epok PPO, gdy polityka odjechała za daleko
    vf_coef: float = 0.50
    ent_coef_start: float = 0.01     # przy 0.025 (bieg v2) entropia urosła z 0.5 do 1.0, gdy wygasł kickstart
    ent_coef_end: float = 0.002
    aux_coef: float = 0.25
    lr_start: float = 3e-4
    lr_end: float = 5e-5
    max_grad_norm: float = 0.5
    n_blocks: int = 2
    gru_dim: int = 128
    local_radius: int = 3            # okno cech wokół gracza (0 = wyłączone)
    eval_every_steps: int = 500_000
    ckpt_every_steps: int = 250_000
    eval_screen_games: int = 20
    eval_confirm_games: int = 50
    rollback_margin: float = 0.15    # tyle poniżej rekordu przez 3 walidacje z rzędu = cofnięcie wag
    bc_steps: int = 400_000
    bc_epochs: int = 8
    bc_lr: float = 5e-4
    dagger_rounds: int = 4
    dagger_steps: int = 100_000      # nowe kroki na rundę
    dagger_epochs: int = 3
    imitation_only_steps: int = 2_000_000    # sama nauka z podpowiedzi Plannera (bez gradientu nagrody)
    imitation_coef: float = 0.50             # waga podpowiedzi zaraz po tej fazie (w jej trakcie 1.0)
    imitation_coef_end: float = 0.05
    imitation_decay_steps: int = 10_000_000  # do tego kroku waga maleje liniowo
    danger_label_weight: float = 3.0         # tyle razy ważniejsze są podpowiedzi, gdy gracz stoi w zasięgu bomby
    seed: int = 42
    device: str = "auto"
    run_id: str = ""
    resume: str = ""


def load_ppo_config(json_path: str | Path | None) -> PPOConfig:
    if not json_path:
        return PPOConfig()
    data = json.loads(Path(json_path).read_text(encoding="utf-8"))
    unknown = set(data) - {f.name for f in fields(PPOConfig)}
    if unknown:
        raise ValueError(f"nieznane pola w {json_path}: {sorted(unknown)}")
    return PPOConfig(**data)


# --- obliczenia PPO ---


def compute_gae(rewards: torch.Tensor, values: torch.Tensor, starts: torch.Tensor, last_value: torch.Tensor,
                last_done: torch.Tensor, gamma: float, lam: float) -> tuple[torch.Tensor, torch.Tensor]:
    """GAE dla tensorów [T, N]. `starts[t]` = obserwacja t otwiera nowy epizod (poprzedni krok był końcem)."""
    t_len = rewards.shape[0]
    adv = torch.zeros_like(rewards)
    last = torch.zeros_like(last_value)
    for t in range(t_len - 1, -1, -1):
        ended = last_done if t == t_len - 1 else starts[t + 1]
        next_v = last_value if t == t_len - 1 else values[t + 1]
        keep = 1.0 - ended.float()
        delta = rewards[t] + gamma * next_v * keep - values[t]
        last = delta + gamma * lam * keep * last
        adv[t] = last
    return adv, adv + values


def to_chunks(x: torch.Tensor, seq_len: int) -> torch.Tensor:
    """[T, N, ...] -> [seq_len, (T/seq_len)*N, ...]; kolejność zgodna z `h_init.reshape(-1, gru_dim)`."""
    t_len, n = x.shape[:2]
    k = t_len // seq_len
    rest = x.shape[2:]
    return x.reshape(k, seq_len, n, *rest).transpose(0, 1).reshape(seq_len, k * n, *rest)


def imitation_weight(cfg: PPOConfig, step: int) -> tuple[float, bool]:
    """(waga podpowiedzi nauczyciela, czy uczymy się też z nagrody)."""
    if step < cfg.imitation_only_steps:
        return 1.0, False
    span = max(1, cfg.imitation_decay_steps - cfg.imitation_only_steps)
    p = min(1.0, (step - cfg.imitation_only_steps) / span)
    return cfg.imitation_coef + (cfg.imitation_coef_end - cfg.imitation_coef) * p, True


def in_threat(spatial: torch.Tensor, aux: torch.Tensor) -> torch.Tensor:
    """Czy gracz stoi (choćby częściowo) w zasięgu bomby lub ognia: [..., C, H, W] -> [...]."""
    return (spatial[..., 2, :, :] * aux[..., 0, :, :]).sum(dim=(-2, -1)) > 0.25


def imitation_loss(masked_logits: torch.Tensor, labels: torch.Tensor, danger: torch.Tensor,
                   danger_weight: float) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    """Entropia krzyżowa do podpowiedzi oraz trafność: ogółem i w zagrożeniu. Etykiety -1 są pomijane."""
    ok = labels >= 0
    w = ok * torch.where(danger, danger_weight, 1.0)
    logp = F.log_softmax(masked_logits, dim=-1)
    ce = -(logp.gather(-1, labels.clamp_min(0).unsqueeze(-1)).squeeze(-1) * w).sum() / w.sum().clamp_min(1.0)
    hit = (masked_logits.argmax(-1) == labels) & ok
    return ce, hit.sum() / ok.sum().clamp_min(1), (hit & danger).sum() / (ok & danger).sum().clamp_min(1)


def aux_loss_fn(pred: torch.Tensor, target: torch.Tensor) -> torch.Tensor:
    """Strata głowicy pomocniczej; `pred`/`target`: [..., 2, H, W]."""
    zone = F.binary_cross_entropy_with_logits(pred[..., 0, :, :], target[..., 0, :, :])
    urgency = F.smooth_l1_loss(torch.sigmoid(pred[..., 1, :, :]), target[..., 1, :, :])
    return zone + urgency


# --- Behavior Cloning ---


class DemoBuffer:
    """Demonstracje w ciągłych tablicach. `np.empty` rezerwuje RAM dopiero przy zapisie stron."""

    def __init__(self, capacity: int) -> None:
        self.capacity = capacity
        self.size = 0
        self.arrays: dict[str, np.ndarray] = {}
        self.offsets: list[int] = []
        self.lengths: list[int] = []

    def append(self, ep: dict[str, np.ndarray]) -> None:
        n = len(ep["act"])
        if n == 0 or self.size + n > self.capacity:
            return
        for k, v in ep.items():
            if k not in self.arrays:
                self.arrays[k] = np.empty((self.capacity, *v.shape[1:]), dtype=v.dtype)
            self.arrays[k][self.size : self.size + n] = v
        self.offsets.append(self.size)
        self.lengths.append(n)
        self.size += n


def pack_streams(episodes: list[tuple[int, int]], n_streams: int,
                 rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Układa epizody (offset, długość) w równoległe strumienie: indeksy klatek [L, B] i flagi startu epizodu."""
    streams: list[list[np.ndarray]] = [[] for _ in range(n_streams)]
    starts: list[list[np.ndarray]] = [[] for _ in range(n_streams)]
    fill = np.zeros(n_streams, dtype=np.int64)
    for i in rng.permutation(len(episodes)):
        off, n = episodes[i]
        s = int(np.argmin(fill))
        streams[s].append(np.arange(off, off + n))
        starts[s].append(np.arange(n) == 0)
        fill[s] += n
    length = int(fill.min())
    return (np.stack([np.concatenate(s)[:length] for s in streams], axis=1),
            np.stack([np.concatenate(s)[:length] for s in starts], axis=1))


def solo_stats(infos: list[dict[str, Any]]) -> str:
    """Jak gra sam uczeń (gry z beta=0, akcje losowane z polityki)."""
    solo = [i for i in infos if i["beta"] == 0.0]
    n = max(1, len(solo))
    bombs = sum(i["bombs"] for i in solo)
    sk = sum(i["self_kill"] for i in solo)
    return (f"{len(solo)} gier, samobójstwa={sk / n:.2f} na bombę={sk / max(1, bombs):.3f} bomby={bombs / n:.1f} "
            f"czas={sum(i['seconds'] for i in solo) / n:.0f}s")


def imitation_warmstart(model: ActorCriticResNetGRU, cfg: PPOConfig, reward_cfg: RewardConfig, device: torch.device,
                        run_dir: Path) -> None:
    """Klonowanie nauczycieli, a potem rundy DAgger: uczeń gra, nauczyciel podpisuje stany, uczeń się douczy.

    Stan GRU płynie przez całe epizody (truncated BPTT), a krytyk uczy się zwrotów z tych samych gier.
    """
    longest = 2_000   # najdłuższy epizod: 120 s * 15 decyzji/s, z zapasem
    batch = cfg.num_workers * 4
    buf = DemoBuffer(cfg.bc_steps + cfg.dagger_rounds * cfg.dagger_steps + 2 * batch * longest)
    rng = np.random.default_rng(cfg.seed)
    seeds = random.Random(cfg.seed + 777)
    opt = torch.optim.AdamW(model.parameters(), lr=cfg.bc_lr, eps=1e-5, weight_decay=1e-4)

    def run_epoch(train: bool) -> dict[str, float]:
        # Co dwudziesty epizod służy wyłącznie do walidacji
        eps = [(o, n) for i, (o, n) in enumerate(zip(buf.offsets, buf.lengths)) if (i % 20 == 19) != train]
        n_streams = min(64, len(eps))
        if n_streams == 0:
            return {}
        idx, starts = pack_streams(eps, n_streams, rng)
        h = model.initial_state(n_streams, device=device)
        sums = {"ce": 0.0, "acc": 0.0, "vf": 0.0, "aux": 0.0}
        n_batches = 0
        for t0 in range(0, idx.shape[0] - cfg.seq_len + 1, cfg.seq_len):
            sel = idx[t0 : t0 + cfg.seq_len]
            b = {k: torch.from_numpy(v[sel]).to(device) for k, v in buf.arrays.items()}
            st = torch.from_numpy(starts[t0 : t0 + cfg.seq_len]).to(device)
            with torch.set_grad_enabled(train):
                logits, vals, h, aux = model.forward_sequence(b["sp"].float(), b["sc"], st, h, return_aux=True)
                h = h.detach()
                logp = F.log_softmax(model.mask_logits(logits, b["mask"]), dim=-1)
                w_sum = b["w"].sum().clamp_min(1.0)
                ce = -(logp.gather(-1, b["act"].unsqueeze(-1)).squeeze(-1) * b["w"]).sum() / w_sum
                vf = F.smooth_l1_loss(vals, b["ret"])
                aux_l = aux_loss_fn(aux, b["aux"].float())
                loss = ce + cfg.vf_coef * vf + cfg.aux_coef * aux_l
            if train:
                opt.zero_grad()
                loss.backward()
                nn.utils.clip_grad_norm_(model.parameters(), cfg.max_grad_norm)
                opt.step()
            acc = ((logp.argmax(-1) == b["act"]).float() * b["w"]).sum() / w_sum
            for k, v in (("ce", ce), ("acc", acc), ("vf", vf), ("aux", aux_l)):
                sums[k] += float(v.detach())
            n_batches += 1
        return {k: v / max(1, n_batches) for k, v in sums.items()}

    def fit(name: str, epochs: int, lr: float) -> None:
        for ep in range(epochs):
            for g in opt.param_groups:
                g["lr"] = lr * 0.5 * (1.0 + math.cos(math.pi * ep / max(1, epochs)))
            model.train()
            tr = run_epoch(True)
            model.eval()
            va = run_epoch(False)
            print(f"[{name}] epoka {ep + 1}/{epochs} | trening ce={tr.get('ce', 0):.3f} acc={tr.get('acc', 0):.3f} | "
                  f"walidacja ce={va.get('ce', 0):.3f} acc={va.get('acc', 0):.3f} vf={va.get('vf', 0):.3f} "
                  f"aux={va.get('aux', 0):.3f}", flush=True)

    ctx = mp.get_context("spawn")
    with ProcessPoolExecutor(max_workers=cfg.num_workers, mp_context=ctx) as pool:
        t0 = time.perf_counter()
        while buf.size < cfg.bc_steps:
            jobs = [(seeds.randint(1, 900_000_000), cfg.frame_skip, reward_cfg) for _ in range(batch)]
            for eps in pool.map(collect_demo_game, jobs):
                for ep in eps:
                    buf.append(ep)
        print(f"[BC] {buf.size} kroków, {len(buf.lengths)} epizodów, {time.perf_counter() - t0:.0f} s", flush=True)
        fit("BC", cfg.bc_epochs, cfg.bc_lr)

        for rnd in range(1, cfg.dagger_rounds + 1):
            student = run_dir / f"dagger_{rnd}.npz"
            model.export_numpy_weights(student)
            goal = min(buf.size + cfg.dagger_steps, buf.capacity - longest)   # bez miejsca nie ma na co czekać
            infos: list[dict[str, Any]] = []
            t0 = time.perf_counter()
            while buf.size < goal:
                # Połowa gier bez pomocy nauczyciela: mierzy ucznia i pokazuje skutki jego własnych błędów
                jobs2 = [(seeds.randint(1, 900_000_000), cfg.frame_skip, reward_cfg, str(student), 0.5 * (i % 2))
                         for i in range(batch)]
                for ep, info in pool.map(collect_dagger_game, jobs2):
                    buf.append(ep)
                    infos.append(info)
            print(f"[DAgger {rnd}/{cfg.dagger_rounds}] przed rundą: {solo_stats(infos)} | bufor {buf.size} | "
                  f"{time.perf_counter() - t0:.0f} s", flush=True)
            fit(f"DAgger {rnd}", cfg.dagger_epochs, cfg.bc_lr * 0.6)
            student.unlink(missing_ok=True)

        if cfg.dagger_rounds > 0:
            final = run_dir / "dagger_final.npz"
            model.export_numpy_weights(final)
            jobs2 = [(seeds.randint(1, 900_000_000), cfg.frame_skip, reward_cfg, str(final), 0.0)
                     for _ in range(2 * batch)]
            print(f"[DAgger koniec] {solo_stats([i for _, i in pool.map(collect_dagger_game, jobs2)])}", flush=True)
            final.unlink(missing_ok=True)


# --- pętla główna ---


def _summarize(infos: deque[dict[str, Any]]) -> dict[str, Any]:
    """Średnie z ostatnich epizodów (bez gier lustrzanych, w których WR z definicji dąży do 50%)."""
    eps = [e for e in infos if e["kind"] != "self"]
    if not eps:
        return {}

    def mean(key: str, rows: list[dict[str, Any]] = eps) -> float:
        return round(float(np.mean([e[key] for e in rows])), 3)

    out: dict[str, Any] = {k: mean(k) for k in ("ret", "active_win", "self_kill", "draw", "bombs", "kicks_throws",
                                                 "uniq_cells", "shaping_share", "len")}
    for kind in ("planner", "montecarlo", "randomsafe", "league", "ffa"):
        rows = [e for e in eps if e["kind"] == kind]
        if rows:
            out[f"awr_{kind}"] = mean("active_win", rows)
    return out


def _append_ledger(entry: dict[str, Any]) -> None:
    data: dict[str, Any] = {"assumed_cpu_watts": 15.0, "note": "Ledger kosztów treningu modeli AI", "runs": []}
    if LEDGER_PATH.exists():
        loaded = json.loads(LEDGER_PATH.read_text(encoding="utf-8"))
        data = loaded if isinstance(loaded, dict) else {**data, "runs": loaded}
    data.setdefault("runs", []).append(entry)
    LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = LEDGER_PATH.with_name(LEDGER_PATH.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, LEDGER_PATH)


def train_ppo(cfg: PPOConfig) -> dict[str, Any]:
    if cfg.rollout_steps % cfg.seq_len != 0:
        raise ValueError(f"rollout_steps ({cfg.rollout_steps}) musi być wielokrotnością seq_len ({cfg.seq_len})")
    if cfg.resume and not Path(cfg.resume).exists():
        raise FileNotFoundError(cfg.resume)
    # Procesy potomne (spawn) dziedziczą środowisko: po jednym wątku BLAS na proces
    for var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
        os.environ.setdefault(var, "1")

    if cfg.run_id:
        run_dir = RUNS_DIR / cfg.run_id
    elif cfg.resume:
        run_dir = Path(cfg.resume).resolve().parent
    else:
        run_dir = RUNS_DIR / time.strftime("ppo_%Y%m%d_%H%M%S")
    same_run = bool(cfg.resume) and Path(cfg.resume).resolve().parent == run_dir.resolve()
    if not same_run and (run_dir / "latest.pt").exists():
        raise FileExistsError(f"{run_dir} zawiera już bieg; użyj --resume {run_dir}/latest.pt albo innego --run-id")
    league_dir = run_dir / "league"
    league_dir.mkdir(parents=True, exist_ok=True)
    log_path = run_dir / "metrics.jsonl"

    dev = ("cuda" if torch.cuda.is_available() else "cpu") if cfg.device == "auto" else cfg.device
    device = torch.device(dev)
    torch.set_num_threads(4)
    if device.type == "cuda":
        torch.backends.cudnn.benchmark = True
        torch.backends.cuda.matmul.allow_tf32 = True
        torch.backends.cudnn.allow_tf32 = True
    torch.manual_seed(cfg.seed)
    np.random.seed(cfg.seed)

    reward_cfg = RewardConfig(gamma=cfg.gamma)
    global_steps = 0
    best_score = -1.0
    lr_scale = 1.0
    pfsp: dict[str, tuple[float, float]] = {}
    opt_state = None
    bc_path = run_dir / "bc.pt"
    schedule_steps = cfg.schedule_steps or cfg.total_steps
    if cfg.resume:
        model, meta, opt_state = ActorCriticResNetGRU.load_checkpoint(cfg.resume, map_location=str(device))
        model = model.to(device)
        global_steps = int(meta.get("global_steps", 0))
        best_score = float(meta.get("best_score", -1.0))
        lr_scale = float(meta.get("lr_scale", 1.0))
        pfsp = {str(k): (float(v[0]), float(v[1])) for k, v in (meta.get("pfsp") or {}).items()}
        # Bez tego wznowienie z większym --total-steps cofnęłoby curriculum i włączyło wygaszony shaping
        schedule_steps = cfg.schedule_steps or int(meta.get("schedule_steps", schedule_steps))
        if run_dir.resolve() != Path(cfg.resume).resolve().parent:
            # Nowy bieg z cudzych wag: liczniki, harmonogramy, optymalizator, rekord i liga od zera
            global_steps, best_score, lr_scale, pfsp, opt_state = 0, -1.0, 1.0, {}, None
            schedule_steps = cfg.schedule_steps or cfg.total_steps
            if model.local_radius == 0 and cfg.local_radius > 0:
                model = model.with_local_branch(cfg.local_radius).to(device)
            model.export_numpy_weights(league_dir / f"ckpt_{global_steps:010d}.npz")
        print(f"[RESUME] {cfg.resume}: krok {global_steps}, rekord {best_score:.4f}", flush=True)
    else:
        model = ActorCriticResNetGRU(n_blocks=cfg.n_blocks, gru_dim=cfg.gru_dim,
                                     local_radius=cfg.local_radius).to(device)
        if cfg.bc_steps > 0:
            imitation_warmstart(model, cfg, reward_cfg, device, run_dir)
            model.save_checkpoint(bc_path, meta={"bc_steps": cfg.bc_steps})
            model.export_numpy_weights(run_dir / "bc.npz")
        model.export_numpy_weights(league_dir / f"ckpt_{0:010d}.npz")
    (run_dir / "config.json").write_text(
        json.dumps({**asdict(cfg), "schedule_steps": schedule_steps}, indent=2), encoding="utf-8")

    on_gpu = device.type == "cuda"

    def new_optimizer() -> torch.optim.AdamW:
        return torch.optim.AdamW(model.parameters(), lr=cfg.lr_start, eps=1e-5, weight_decay=1e-4, fused=on_gpu)

    optimizer = new_optimizer()
    if opt_state is not None:
        for g in opt_state["param_groups"]:
            g["fused"], g["foreach"] = on_gpu, None     # checkpointy sprzed zmiany mają tu fused=None
        optimizer.load_state_dict(opt_state)

    def save(path: Path, **extra: Any) -> None:
        model.save_checkpoint(path, optimizer=optimizer, meta={
            "global_steps": global_steps, "schedule_steps": schedule_steps, "best_score": best_score,
            "lr_scale": lr_scale, "pfsp": pfsp, "train_config": asdict(cfg), **extra})

    env = VecRealtimeEnv(cfg.num_workers, cfg.envs_per_worker, cfg.mirror_per_worker, cfg.frame_skip,
                         cfg.seed + global_steps, league_dir, reward_cfg)
    n = env.n_agents
    t_len = cfg.rollout_steps
    n_chunks = t_len // cfg.seq_len
    print(f"[PPO] {run_dir} | {device} | {cfg.num_workers * cfg.envs_per_worker} gier, {n} agentów, "
          f"{t_len * n} kroków na aktualizację | cel {cfg.total_steps}", flush=True)

    buf = {
        "sp": torch.zeros((t_len, n, OBS_SPATIAL_CH, CANONICAL_H, CANONICAL_W), device=device),
        "sc": torch.zeros((t_len, n, OBS_SCALAR_DIM), device=device),
        "mask": torch.zeros((t_len, n, NUM_ACTIONS), dtype=torch.bool, device=device),
        "aux": torch.zeros((t_len, n, 2, CANONICAL_H, CANONICAL_W), device=device),
        "act": torch.zeros((t_len, n), dtype=torch.long, device=device),
        "logp": torch.zeros((t_len, n), device=device),
        "val": torch.zeros((t_len, n), device=device),
        "rew": torch.zeros((t_len, n), device=device),
        "start": torch.zeros((t_len, n), dtype=torch.bool, device=device),
        "lab": torch.zeros((t_len, n), dtype=torch.long, device=device),
    }
    buf_h = torch.zeros((n_chunks, n, cfg.gru_dim), device=device)
    recent: deque[dict[str, Any]] = deque(maxlen=400)
    h = model.initial_state(n, device=device)
    done = torch.zeros(n, dtype=torch.bool, device=device)
    next_ckpt = global_steps + cfg.ckpt_every_steps
    next_eval = global_steps + cfg.eval_every_steps
    bad_evals = 0
    high_kl = 0
    update = 0
    start_steps = global_steps
    t_start = time.perf_counter()
    eval_seconds = 0.0
    status = "done"

    def obs_to_device() -> tuple[torch.Tensor, ...]:
        # .clone() przy CPU: bufor współdzielony zostanie nadpisany w następnym kroku
        out = (torch.from_numpy(env.views[k]) for k in ("sp", "sc", "mask", "aux", "lab"))
        return tuple(x.to(device) if device.type != "cpu" else x.clone() for x in out)

    def evaluate() -> None:
        nonlocal best_score, bad_evals, lr_scale, optimizer, eval_seconds
        t0 = time.perf_counter()
        cand = run_dir / "candidate.npz"
        model.export_numpy_weights(cand)
        ev_workers = min(16, cfg.num_workers)
        screen = run_heldout_eval(cand, games_per_opp=cfg.eval_screen_games, workers=ev_workers)
        print(f"  [WALIDACJA N={screen['total_games']}] {json.dumps(screen)}", flush=True)
        row = {"step": global_steps, "eval": screen}
        if screen["val_score"] > best_score - 0.02:
            confirm = run_heldout_eval(cand, games_per_opp=cfg.eval_confirm_games, base_seed=995_000, workers=ev_workers)
            print(f"  [POTWIERDZENIE N={confirm['total_games']}] {json.dumps(confirm)}", flush=True)
            row["confirm"] = confirm
            if confirm["val_score"] > best_score:
                best_score = float(confirm["val_score"])
                save(run_dir / "best.pt", eval=confirm)
                model.export_numpy_weights(run_dir / "best.npz")
                ok, msg = check_and_promote(run_dir / "best.pt", run_dir / "best.npz", global_steps, confirm)
                print(f"  [BRAMKA] {'AWANS' if ok else 'bez awansu'}: {msg}", flush=True)
        # Rekord to maksimum z wielu zaszumionych pomiarów, więc zwykły wynik "poniżej rekordu" nie jest regresją.
        bad_evals = bad_evals + 1 if screen["val_score"] < best_score - cfg.rollback_margin else 0
        if bad_evals >= 3 and best_score > 0.10 and (run_dir / "best.pt").exists():
            best, _, _ = ActorCriticResNetGRU.load_checkpoint(run_dir / "best.pt", map_location=str(device))
            model.load_state_dict(best.state_dict())
            lr_scale *= 0.7
            optimizer = new_optimizer()
            bad_evals = 0
            print("  [ROLLBACK] powrót do best.pt, nowy AdamW, LR x0.7", flush=True)
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
        eval_seconds += time.perf_counter() - t0

    try:
        imi_coef, use_reward = imitation_weight(cfg, global_steps)
        env.set_context(EnvContext(min(1.0, global_steps / schedule_steps), dict(pfsp), imi_coef > 0))
        env.reset()
        sp, sc, mask, aux, lab = obs_to_device()
        while global_steps < cfg.total_steps:
            progress = min(1.0, global_steps / schedule_steps)
            lr = (cfg.lr_start + (cfg.lr_end - cfg.lr_start) * progress) * lr_scale
            ent_coef = cfg.ent_coef_start + (cfg.ent_coef_end - cfg.ent_coef_start) * progress
            imi_coef, use_reward = imitation_weight(cfg, global_steps)
            for g in optimizer.param_groups:
                g["lr"] = lr
            env.set_context(EnvContext(progress, dict(pfsp), imi_coef > 0))

            # --- rollout ---
            model.eval()
            for t in range(t_len):
                if t % cfg.seq_len == 0:
                    buf_h[t // cfg.seq_len] = h
                keep = (~done).float().unsqueeze(-1)
                buf["sp"][t], buf["sc"][t], buf["mask"][t], buf["aux"][t] = sp, sc, mask, aux
                buf["start"][t], buf["lab"][t] = done, lab
                act, logp, val, h = model.act_batch(sp, sc, mask, h * keep)
                buf["act"][t], buf["logp"][t], buf["val"][t] = act, logp, val
                for info in env.step(act.cpu().numpy()):
                    recent.append(info)
                    if info["ckpt"]:
                        games, losses = pfsp.get(info["ckpt"], (0.0, 0.0))
                        if games >= PFSP_MEMORY:
                            games, losses = games / 2, losses / 2
                        pfsp[info["ckpt"]] = (games + 1, losses + 1 - info["won"])
                buf["rew"][t] = torch.from_numpy(env.views["rew"]).to(device)
                done = torch.from_numpy(env.views["done"].copy()).to(device)
                sp, sc, mask, aux, lab = obs_to_device()
            global_steps += t_len * n
            update += 1

            with torch.no_grad():
                _, last_val, _, _ = model.forward_step(sp, sc, h * (~done).float().unsqueeze(-1))
            adv, ret = compute_gae(buf["rew"], buf["val"], buf["start"], last_val, done, cfg.gamma, cfg.gae_lambda)
            data = {k: to_chunks(v, cfg.seq_len) for k, v in {**buf, "adv": adv, "ret": ret}.items() if k != "rew"}
            h0 = buf_h.reshape(n_chunks * n, cfg.gru_dim)
            var_ret = float(ret.var())
            explained = 1.0 - float((ret - buf["val"]).var()) / max(1e-8, var_ret)

            # --- aktualizacja ---
            model.train()
            logs: dict[str, list[float]] = {k: [] for k in ("pg", "vf", "aux", "ent", "kl", "clip", "imi", "imi_acc", "danger_acc")}
            for _ in range(cfg.ppo_epochs):
                perm = torch.randperm(n_chunks * n, device=device)
                epoch_kl: list[float] = []
                for i in range(0, perm.numel(), cfg.minibatch_chunks):
                    ix = perm[i : i + cfg.minibatch_chunks]
                    b = {k: v[:, ix] for k, v in data.items()}
                    logits, vals, _, aux_pred = model.forward_sequence(b["sp"], b["sc"], b["start"], h0[ix], amp=on_gpu)
                    masked = model.mask_logits(logits, b["mask"])
                    dist = Categorical(logits=masked)
                    log_ratio = dist.log_prob(b["act"]) - b["logp"]
                    ratio = log_ratio.exp()
                    a = (b["adv"] - b["adv"].mean()) / (b["adv"].std() + 1e-8)
                    pg = -torch.min(a * ratio, a * ratio.clamp(1 - cfg.clip_eps, 1 + cfg.clip_eps)).mean()
                    vf = F.smooth_l1_loss(vals, b["ret"])
                    ent = dist.entropy().mean()
                    aux_l = aux_loss_fn(aux_pred, b["aux"])
                    imi, imi_acc, danger_acc = imitation_loss(masked, b["lab"], in_threat(b["sp"], b["aux"]),
                                                              cfg.danger_label_weight)
                    loss = cfg.vf_coef * vf + cfg.aux_coef * aux_l + imi_coef * imi
                    if use_reward:
                        loss = loss + pg - ent_coef * ent
                    if not torch.isfinite(loss):
                        raise FloatingPointError(f"NaN/Inf w funkcji straty (krok {global_steps})")
                    optimizer.zero_grad()
                    loss.backward()
                    nn.utils.clip_grad_norm_(model.parameters(), cfg.max_grad_norm)
                    optimizer.step()
                    with torch.no_grad():
                        kl = ((ratio - 1.0) - log_ratio).mean()
                        clip = ((ratio - 1.0).abs() > cfg.clip_eps).float().mean()
                        # Jedno pobranie z GPU na paczkę zamiast dziewięciu
                        vals_log = torch.stack([torch.as_tensor(v, dtype=torch.float32, device=device).detach() for v in (
                            pg, vf, aux_l, ent, kl, clip, imi, imi_acc, danger_acc)]).tolist()
                    for k, v in zip(logs, vals_log):
                        logs[k].append(v)
                    epoch_kl.append(logs["kl"][-1])
                # W fazie samych podpowiedzi duża zmiana polityki jest celem, nie błędem
                if use_reward and float(np.mean(epoch_kl)) > cfg.target_kl:
                    break
            mean_kl = float(np.mean(logs["kl"]))
            high_kl = high_kl + 1 if use_reward and mean_kl > 0.08 else 0
            if high_kl >= 3:
                lr_scale *= 0.5
                high_kl = 0
                print(f"  [ALARM KL] {mean_kl:.3f} > 0.08 trzy razy z rzędu, lr_scale={lr_scale:.3f}", flush=True)

            if update % 5 == 0:
                sps = (global_steps - start_steps) / max(1e-6, time.perf_counter() - t_start - eval_seconds)
                s = _summarize(recent)
                row = {"step": global_steps, "sps": round(sps, 1), "lr": lr, "progress": round(progress, 4),
                       **{k: round(float(np.mean(v)), 4) for k, v in logs.items()},
                       "explained_var": round(explained, 3), **s}
                with open(log_path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(row) + "\n")
                eta_h = (cfg.total_steps - global_steps) / max(1.0, sps) / 3600
                print(f"{global_steps / 1e6:7.2f}M/{cfg.total_steps / 1e6:.2f}M {sps:5.0f} kr/s ETA {eta_h:4.1f}h | "
                      f"ret={s.get('ret', 0):+.2f} aWR={s.get('active_win', 0):.2f} "
                      f"(P {s.get('awr_planner', 0):.2f} MC {s.get('awr_montecarlo', 0):.2f} "
                      f"RS {s.get('awr_randomsafe', 0):.2f} L {s.get('awr_league', 0):.2f}) "
                      f"sk={s.get('self_kill', 0):.2f} sk/b={s.get('self_kill', 0) / max(0.01, s.get('bombs', 0)):.3f} "
                      f"draw={s.get('draw', 0):.2f} b={s.get('bombs', 0):.1f} | "
                      f"{'PPO' if use_reward else 'NAUKA'} imi={row['imi']:.2f} acc={row['imi_acc']:.2f} accZ={row['danger_acc']:.2f} "
                      f"ent={row['ent']:.2f} kl={row['kl']:.3f} ev={explained:.2f} aux={row['aux']:.3f}", flush=True)

            if global_steps >= next_ckpt:
                model.export_numpy_weights(league_dir / f"ckpt_{global_steps:010d}.npz")
                save(run_dir / "latest.pt")
                next_ckpt += cfg.ckpt_every_steps
            if global_steps >= next_eval:
                model.eval()
                evaluate()
                next_eval += cfg.eval_every_steps
        model.eval()
        save(run_dir / "latest.pt")
        evaluate()
    except KeyboardInterrupt:
        status = "interrupted"
        save(run_dir / "latest.pt")
        print(f"\n[STOP] zapisano {run_dir}/latest.pt (krok {global_steps})", flush=True)
    except FloatingPointError as e:
        status = "nan_abort"   # latest.pt zostaje nietknięty: to ostatni zdrowy checkpoint
        print(f"[ALARM] {e}. Wznów z {run_dir}/latest.pt z mniejszym lr_start.", flush=True)
    finally:
        env.close()

    wall = time.perf_counter() - t_start
    result = {"timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"), "model": "rt_pure_ai_ppo_v2", "run_dir": str(run_dir),
              "status": status, "steps": global_steps, "steps_this_run": global_steps - start_steps,
              "workers": cfg.num_workers, "device": str(device), "best_val_score": round(best_score, 4),
              "wall_seconds": round(wall, 1), "framework": "torch_recurrent_ppo"}
    _append_ledger(result)
    return result


def add_ppo_args(p: argparse.ArgumentParser) -> None:
    """Argumenty wspólne dla `python -m bomberman train --realtime --ppo` i uruchomienia modułu wprost."""
    p.add_argument("--config-json", default=str(DEFAULT_CONFIG), help="PPO: plik konfiguracji JSON")
    p.add_argument("--total-steps", type=int, default=None, help="PPO: łączna liczba kroków (decyzji)")
    p.add_argument("--envs-per-worker", type=int, default=None, help="PPO: gry na proces")
    p.add_argument("--bc-steps", type=int, default=None, help="PPO: kroki demonstracji BC (0 = bez warm-startu)")
    p.add_argument("--run-id", default=None, help="PPO: nazwa katalogu w models/rt_pure_ai/runs/")


def config_from_args(args: argparse.Namespace) -> PPOConfig:
    cfg = load_ppo_config(args.config_json)
    names = {"total_steps": "total_steps", "envs_per_worker": "envs_per_worker", "bc_steps": "bc_steps",
             "run_id": "run_id", "resume": "resume", "seed": "seed", "device": "device", "workers": "num_workers"}
    over = {dst: getattr(args, src) for src, dst in names.items() if getattr(args, src, None) is not None}
    return replace(cfg, **over)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Trening Pure AI V2 (Recurrent Maskable PPO)")
    add_ppo_args(p)
    p.add_argument("--workers", type=int, default=None)
    p.add_argument("--resume", default=None)
    p.add_argument("--seed", type=int, default=None)
    p.add_argument("--device", default=None, choices=["auto", "cpu", "cuda"])
    print(json.dumps(train_ppo(config_from_args(p.parse_args(argv))), indent=2))


if __name__ == "__main__":
    main()
