"""Jednolity kontrakt walidacji (N=60 -> N=150) i atomowej promocji wag produkcyjnych."""

from __future__ import annotations

import argparse
import json
import math
import multiprocessing as mp
import os
import shutil
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import replace
from pathlib import Path
from typing import Any

from bomberman.realtime.config import load_realtime_config

PROD_DIR = Path("models/rt_pure_ai")
PROD_NPZ = PROD_DIR / "pure_ai_rt.npz"
PROD_PT = PROD_DIR / "pure_ai_rt.pt"
PROD_META = PROD_DIR / "pure_ai_rt.meta.json"
PROTOCOL = "heldout_v2"   # wyniki z innego protokołu (np. stary DQN) nie są porównywalne

MIN_PROMOTE_STEPS = 200_000
MIN_VAL_FLOOR = 0.05
MIN_BOMBS_PER_GAME = 1.5
MIN_ACTIVE_WR_RS = 0.25
MAX_SELF_KILL_RATE = 0.25

_EVAL_OPPS = ("planner", "montecarlo", "randomsafe")
_EVAL_FLOORS = ("grass", "ice", "sand", "mixed")
_EVAL_SIZES = (9, 9, 11, 11, 13)


def wilson_ci(k: int, n: int, z: float = 1.96) -> tuple[float, float, float]:
    if n <= 0:
        return 0.0, 0.0, 0.0
    p = k / n
    denom = 1.0 + (z * z) / n
    center = (p + (z * z) / (2.0 * n)) / denom
    half = z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * n)) / n) / denom
    return p, max(0.0, center - half), min(1.0, center + half)


def _eval_single_game(payload: tuple[int, int, str, str, int]) -> dict[str, Any]:
    i, base_seed, weights_path, opp_name, ai_seat = payload
    from bomberman.ai.baselines import RandomSafeBot
    from bomberman.ai.montecarlo_bot import MonteCarloBot
    from bomberman.ai.planner_bot import PlannerBot
    from bomberman.experiments.metrics import play_realtime_measured
    from bomberman.realtime.ai_driver import PureAiBot

    seed = base_seed + i * 31 + (0 if opp_name == "planner" else 7 if opp_name == "montecarlo" else 13)
    floor = _EVAL_FLOORS[i % len(_EVAL_FLOORS)]
    board = _EVAL_SIZES[i % len(_EVAL_SIZES)]
    box_d = round(0.20 + 0.30 * ((i * 3) % 10) / 10.0, 2)
    base_cfg = replace(load_realtime_config(), powerups=True, match_seconds=60.0)
    cfg = replace(
        base_cfg,
        floor=floor,
        game=replace(base_cfg.game, box_density=box_d, width=board, height=board),
    )

    ai_bot = PureAiBot(cfg.game, seed=seed, weights_path=weights_path)
    if opp_name == "planner":
        opp = PlannerBot(cfg.game, seed=seed + 1)
    elif opp_name == "montecarlo":
        opp = MonteCarloBot(cfg.game, seed=seed + 1, realtime=True)
    else:
        opp = RandomSafeBot(cfg.game, seed=seed + 1)

    bots = [ai_bot, opp] if ai_seat == 0 else [opp, ai_bot]
    game, stats = play_realtime_measured(cfg, bots, seed=seed)
    ai_st = stats[ai_seat]
    bombs = int(ai_st.bombs_placed)
    winner = game.winner
    won = winner == ai_seat
    draw = winner == -1
    return {
        "opponent": opp_name,
        "ai_seat": ai_seat,
        "won": won,
        "active_win": won and bombs >= 1,
        "draw": draw,
        "self_kill": bool(ai_st.self_kill),
        "bombs": bombs,
        "boxes": int(ai_st.boxes_destroyed),
        "powerups": int(ai_st.powerups_picked),
        "survival_s": float(ai_st.survival_time_s),
        "decision_ms": float(ai_st.decision_ms_mean),
    }


def run_heldout_eval(
    weights_path: str | Path,
    games_per_opp: int = 20,
    base_seed: int = 990_000,
    workers: int = 8,
) -> dict[str, Any]:
    """Ewaluacja z rotacją stron P0/P1, zróżnicowanymi rozmiarami (9x9-13x13) i 95% CI Wilsona."""
    # Miejsce zmienia się co 4 gry, a podłoże co grę: każde podłoże jest grane z obu stron.
    payloads = [
        (i, base_seed, str(weights_path), opp, (i // len(_EVAL_FLOORS)) % 2)
        for opp in _EVAL_OPPS
        for i in range(games_per_opp)
    ]
    # Po jednym wątku BLAS na proces (dziedziczone przez spawn)
    for var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
        os.environ.setdefault(var, "1")
    by_opp: dict[str, dict[str, float]] = {
        opp: {"n": 0, "wins": 0, "active": 0, "draws": 0, "sk": 0, "bombs": 0, "surv": 0.0, "ms": 0.0}
        for opp in _EVAL_OPPS
    }
    ctx = mp.get_context("spawn")
    with ProcessPoolExecutor(max_workers=max(1, min(workers, len(payloads))), mp_context=ctx) as pool:
        futs = [pool.submit(_eval_single_game, p) for p in payloads]
        for f in as_completed(futs):
            r = f.result()
            b = by_opp[str(r["opponent"])]
            b["n"] += 1
            b["wins"] += int(r["won"])
            b["active"] += int(r["active_win"])
            b["draws"] += int(r["draw"])
            b["sk"] += int(r["self_kill"])
            b["bombs"] += int(r["bombs"])
            b["surv"] += float(r["survival_s"])
            b["ms"] += float(r["decision_ms"])

    total_n = sum(int(b["n"]) for b in by_opp.values())
    total_active = sum(int(b["active"]) for b in by_opp.values())
    total_draws = sum(int(b["draws"]) for b in by_opp.values())
    total_sk = sum(int(b["sk"]) for b in by_opp.values())
    total_bombs = sum(int(b["bombs"]) for b in by_opp.values())
    total_wins = sum(int(b["wins"]) for b in by_opp.values())

    act_p = by_opp["planner"]["active"] / max(1, by_opp["planner"]["n"])
    act_mc = by_opp["montecarlo"]["active"] / max(1, by_opp["montecarlo"]["n"])
    act_rs = by_opp["randomsafe"]["active"] / max(1, by_opp["randomsafe"]["n"])
    draw_rate = total_draws / max(1, total_n)
    sk_rate = total_sk / max(1, total_n)
    bombs_pg = total_bombs / max(1, total_n)

    weighted_active = 0.40 * act_p + 0.40 * act_mc + 0.20 * act_rs
    val_score = weighted_active - 0.50 * sk_rate - 0.25 * draw_rate
    wr_p, wr_lo, wr_hi = wilson_ci(total_active, total_n)

    return {
        "protocol": PROTOCOL,
        "total_games": total_n,
        "win_rate": total_wins / max(1, total_n),
        "active_wr_total": round(wr_p, 4),
        "active_wr_ci95": [round(wr_lo, 4), round(wr_hi, 4)],
        "active_wr_planner": round(act_p, 4),
        "active_wr_montecarlo": round(act_mc, 4),
        "active_wr_randomsafe": round(act_rs, 4),
        "draw_rate": round(draw_rate, 4),
        "self_kill_rate": round(sk_rate, 4),
        "bombs_per_game": round(bombs_pg, 2),
        "avg_survival_s": round(sum(b["surv"] for b in by_opp.values()) / max(1, total_n), 2),
        "avg_decision_ms": round(sum(b["ms"] for b in by_opp.values()) / max(1, total_n), 3),
        "val_score": round(val_score, 4),
    }


def read_disk_best_score(meta_path: Path = PROD_META) -> float:
    if not meta_path.exists():
        return -1.0
    try:
        data = json.loads(meta_path.read_text(encoding="utf-8"))
        if data.get("protocol") != PROTOCOL:
            return -1.0
        return float(data.get("val_score", -1.0))
    except Exception:
        return -1.0


def check_and_promote(
    candidate_pt: Path,
    candidate_npz: Path,
    total_env_steps: int,
    eval_metrics: dict[str, Any],
    *,
    prod_pt: Path = PROD_PT,
    prod_npz: Path = PROD_NPZ,
    prod_meta: Path = PROD_META,
) -> tuple[bool, str]:
    """4-warunkowa bramka atomowej promocji do ścieżki produkcyjnej."""
    if total_env_steps < MIN_PROMOTE_STEPS:
        return False, f"staż {total_env_steps} < {MIN_PROMOTE_STEPS} kroków"
    if eval_metrics["bombs_per_game"] < MIN_BOMBS_PER_GAME:
        return False, f"pasywny model: bombs/game={eval_metrics['bombs_per_game']:.2f} < {MIN_BOMBS_PER_GAME}"
    if eval_metrics["active_wr_randomsafe"] < MIN_ACTIVE_WR_RS:
        return False, f"aktywne WR vs RS={eval_metrics['active_wr_randomsafe']:.2f} < {MIN_ACTIVE_WR_RS}"
    if eval_metrics["self_kill_rate"] > MAX_SELF_KILL_RATE:
        return False, f"self_kill={eval_metrics['self_kill_rate']:.2f} > {MAX_SELF_KILL_RATE}"

    disk_best = read_disk_best_score(prod_meta)
    threshold = max(MIN_VAL_FLOOR, disk_best)
    score = float(eval_metrics["val_score"])
    if score <= threshold:
        return False, f"val_score={score:.4f} <= próg {threshold:.4f} (disk_best={disk_best:.4f})"

    prod_npz.parent.mkdir(parents=True, exist_ok=True)
    old = [p for p in (prod_npz, prod_pt, prod_meta) if p.exists()]
    if old:
        backup = prod_npz.parent / "backup_promotions" / time.strftime("%Y%m%d_%H%M%S")
        backup.mkdir(parents=True, exist_ok=True)
        for p in old:
            shutil.copy2(p, backup / p.name)
    tmp_npz = prod_npz.with_name(prod_npz.name + ".tmp")
    shutil.copy2(candidate_npz, tmp_npz)
    os.replace(tmp_npz, prod_npz)

    if candidate_pt.exists():
        tmp_pt = prod_pt.with_name(prod_pt.name + ".tmp")
        shutil.copy2(candidate_pt, tmp_pt)
        os.replace(tmp_pt, prod_pt)

    meta_payload = {"promoted_from": str(candidate_npz), "total_env_steps": total_env_steps, **eval_metrics}
    tmp_meta = prod_meta.with_name(prod_meta.name + ".tmp")
    tmp_meta.write_text(json.dumps(meta_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp_meta, prod_meta)
    return True, f"AWANS PRODUKCYJNY! val_score={score:.4f} > {threshold:.4f}"


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Ewaluacja wag Pure AI na osobnych ziarnach (95% CI Wilsona)")
    p.add_argument("--weights", default=str(PROD_NPZ), help="plik .npz (V2 albo starszy DQN)")
    p.add_argument("--games", type=int, default=50, help="gry na przeciwnika")
    p.add_argument("--workers", type=int, default=12)
    p.add_argument("--base-seed", type=int, default=5_000_000)
    args = p.parse_args(argv)
    if not Path(args.weights).exists():
        p.error(f"brak pliku {args.weights}")
    print(json.dumps(run_heldout_eval(args.weights, args.games, args.base_seed, args.workers), indent=2))


if __name__ == "__main__":
    main()
