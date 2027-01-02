"""Benchmark bota Pure AI (ResNet+GRU) w silniku realtime 60 Hz.

Obejmuje symetryczną rotację narożników, plansze kwadratowe i prostokątne 7×7–15×15,
wszystkie podłoża (grass/ice/sand/mixed), warianty z ulepszeniami i bez nich, różne gęstości
skrzyń i zapalniki, pojedynki 1v1 (random, randomsafe, planner, montecarlo, self-play pure_ai)
oraz areny FFA 3- i 4-osobowe.
"""

from __future__ import annotations

import argparse
import json
import math
import multiprocessing
import os
import sys
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bomberman.ai.registry import make_bot
from bomberman.config import PROJECT_ROOT, GameConfig
from bomberman.experiments.metrics import play_realtime_measured
from bomberman.realtime.ai_driver import load_pure_ai_policy
from bomberman.realtime.config import POWERUP_KEYS, RealtimeConfig, load_realtime_config
from bomberman.realtime.weights_gate import wilson_ci

RESULTS_FILE = PROJECT_ROOT / "results" / "benchmark_pure_ai.json"

BENCH_BOARDS: tuple[tuple[int, int], ...] = (
    (7, 7), (9, 9), (11, 11), (13, 13), (15, 15), (7, 13), (15, 9),
)
BENCH_FLOORS: tuple[str, ...] = ("grass", "ice", "sand", "mixed")
BENCH_DENSITIES: tuple[float, ...] = (0.10, 0.25, 0.40, 0.55, 0.70)
BENCH_FUSES: tuple[int, ...] = (5, 3, 5, 8)
BENCH_POWERUPS: tuple[tuple[tuple[str, ...], float], ...] = (
    (POWERUP_KEYS, 0.5),
    ((), 0.0),
    (POWERUP_KEYS, 0.3),
    (("bomb_up", "fire_up"), 0.5),
    (POWERUP_KEYS, 0.7),
    (("speed_up", "kick", "throw"), 0.5),
)

BENCH_MODES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("random", ("random",)),
    ("randomsafe", ("randomsafe",)),
    ("planner", ("planner",)),
    ("montecarlo", ("montecarlo",)),
    ("pure_ai_selfplay", ("pure_ai",)),
    ("arena_3p", ("planner", "montecarlo")),
    ("arena_4p", ("planner", "montecarlo", "randomsafe")),
)


_WORKER_POLICY: Any = None


def _init_bench_worker(weights_path: str | None, allow_legacy: bool) -> None:
    global _WORKER_POLICY
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[var] = "1"
    _WORKER_POLICY = load_pure_ai_policy(weights_path, allow_legacy=allow_legacy)


def _sanitize_json(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize_json(v) for v in obj]
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    return obj


def _scenario_cfg(pair_idx: int, match_seconds: float, mode_idx: int = 0) -> RealtimeConfig:
    """Konfiguracja scenariusza parowanego po `pair_idx` (ortogonalna wobec `seat`)."""
    base = load_realtime_config()
    w, h = BENCH_BOARDS[(pair_idx + mode_idx) % len(BENCH_BOARDS)]
    floor = BENCH_FLOORS[pair_idx % len(BENCH_FLOORS)]
    density = BENCH_DENSITIES[pair_idx % len(BENCH_DENSITIES)]
    fuse = BENCH_FUSES[(pair_idx // 2) % len(BENCH_FUSES)]
    kinds, rate = BENCH_POWERUPS[pair_idx % len(BENCH_POWERUPS)]
    g_cfg = GameConfig(
        width=w,
        height=h,
        box_density=density,
        bomb_timer=fuse,
        bomb_radius=min(2, fuse - 1),
    )
    return replace(
        base,
        game=g_cfg,
        floor=floor,
        powerups=bool(kinds),
        powerup_rate=rate,
        powerup_kinds=kinds or POWERUP_KEYS,
        match_seconds=match_seconds,
    )


def _build_bot(name: str, g_cfg: GameConfig, seed: int, policy: Any) -> Any:
    if name == "pure_ai":
        return make_bot("pure_ai", g_cfg, seed=seed, model=policy)
    if name == "montecarlo":
        return make_bot("montecarlo", g_cfg, seed=seed, realtime=True)
    return make_bot(name, g_cfg, seed=seed)


def _run_single_match(task: dict[str, Any], policy: Any | None = None) -> dict[str, Any]:
    pol = _WORKER_POLICY if policy is None else policy
    mode_idx = int(task["mode_idx"])
    mode_name = str(task["mode_name"])
    rivals = tuple(task["rivals"])
    match_idx = int(task["match_idx"])
    n_players = 1 + len(rivals)
    pair_idx = match_idx // n_players
    seat = match_idx % n_players
    seed = int(task["base_seed"]) + mode_idx * 100_000 + pair_idx * 31
    rt_cfg = _scenario_cfg(pair_idx, float(task["match_seconds"]), mode_idx=mode_idx)

    if len(rivals) > 1:
        r_shift = (pair_idx + seat) % len(rivals)
        rotated_rivals = rivals[r_shift:] + rivals[:r_shift]
    else:
        rotated_rivals = rivals

    seat_names: list[str] = []
    r_iter = iter(rotated_rivals)
    for pid in range(n_players):
        seat_names.append("pure_ai" if pid == seat else next(r_iter))

    bots = [
        _build_bot(name, rt_cfg.game, seed * 16 + seat * 4 + pid + 1, pol)
        for pid, name in enumerate(seat_names)
    ]

    t0 = time.perf_counter()
    game, stats = play_realtime_measured(rt_cfg, bots, seed=seed)
    real_duration = time.perf_counter() - t0

    me_st = stats[seat]
    won = game.winner == seat
    is_draw = (game.winner == -1 or game.winner is None) and me_st.placement == 1
    active_win = won and (me_st.bombs_placed + me_st.kicks + me_st.throws) > 0
    result_str = "win" if won else ("draw" if is_draw else "loss")

    return {
        "mode": mode_name,
        "match_id": match_idx + 1,
        "pair_id": pair_idx + 1,
        "seed": seed,
        "n_players": n_players,
        "seat": seat,
        "seat_names": seat_names,
        "board": [rt_cfg.game.width, rt_cfg.game.height],
        "floor": rt_cfg.floor,
        "box_density": rt_cfg.game.box_density,
        "bomb_timer": rt_cfg.game.bomb_timer,
        "powerups_enabled": rt_cfg.powerups,
        "powerup_rate": rt_cfg.powerup_rate,
        "powerup_kinds": list(rt_cfg.powerup_kinds) if rt_cfg.powerups else [],
        "winner": game.winner,
        "result": result_str,
        "active_win": active_win,
        "game_time_s": round(game.state.time, 2),
        "real_time_s": round(real_duration, 3),
        "subject": {
            "alive": not me_st.died,
            "placement": me_st.placement,
            "survival_s": round(me_st.survival_time_s, 2),
            "bombs": me_st.bombs_placed,
            "boxes": me_st.boxes_destroyed,
            "powerups": me_st.powerups_picked,
            "kicks": me_st.kicks,
            "throws": me_st.throws,
            "self_kill": me_st.self_kill,
            "decision_ms": round(me_st.decision_ms_mean, 3),
            "cpu_ms_sum": round(me_st.cpu_ms_sum, 2),
        },
    }


def run_benchmark(
    n_matches_per_mode: int = 48,
    match_seconds: float = 75.0,
    base_seed: int = 42,
    *,
    weights_path: str | Path | None = None,
    allow_legacy: bool = False,
    out_path: str | Path | None = None,
    n_matches_per_opp: int | None = None,
    workers: int = 1,
) -> dict[str, Any]:
    if n_matches_per_opp is not None:
        n_matches_per_mode = int(n_matches_per_opp)
    if n_matches_per_mode <= 0:
        raise ValueError("n_matches_per_mode musi być dodatnie.")
    if workers <= 0:
        raise ValueError("workers musi być dodatnie.")
    policy = load_pure_ai_policy(weights_path, allow_legacy=allow_legacy)

    all_tasks = [
        {
            "mode_idx": mode_idx,
            "mode_name": mode_name,
            "rivals": list(rivals),
            "match_idx": match_idx,
            "base_seed": base_seed,
            "match_seconds": match_seconds,
        }
        for mode_idx, (mode_name, rivals) in enumerate(BENCH_MODES)
        for match_idx in range(n_matches_per_mode)
    ]

    print("=" * 80)
    print(
        f"BENCHMARK PURE AI: {len(BENCH_MODES)} trybów x {n_matches_per_mode} gier "
        f"(limit {match_seconds:.0f}s, procesy: {workers})"
    )
    print(f"Kontrakt wag: {policy.contract_info}")
    print("=" * 80)

    if workers > 1:
        methods = multiprocessing.get_all_start_methods()
        ctx = multiprocessing.get_context("forkserver" if "forkserver" in methods else None)
        w_arg = str(weights_path) if weights_path is not None else None
        with ctx.Pool(workers, initializer=_init_bench_worker, initargs=(w_arg, allow_legacy)) as pool:
            all_results = list(pool.map(_run_single_match, all_tasks, chunksize=1))
    else:
        all_results = [_run_single_match(task, policy=policy) for task in all_tasks]

    by_mode: dict[str, list[dict[str, Any]]] = {m: [] for m, _ in BENCH_MODES}
    for rec in all_results:
        by_mode[rec["mode"]].append(rec)

    summary_by_mode: dict[str, dict[str, Any]] = {}
    for mode_name, rivals in BENCH_MODES:
        n_players = 1 + len(rivals)
        recs = by_mode[mode_name]
        wins = sum(r["result"] == "win" for r in recs)
        active_wins = sum(bool(r["active_win"]) for r in recs)
        losses = sum(r["result"] == "loss" for r in recs)
        draws = sum(r["result"] == "draw" for r in recs)
        self_kills = sum(bool(r["subject"]["self_kill"]) for r in recs)
        seat_counts = [0] * n_players
        for r in recs:
            seat_counts[r["seat"]] += 1

        m = max(1, len(recs))
        wr, wr_lo, wr_hi = wilson_ci(wins, m)
        awr, awr_lo, awr_hi = wilson_ci(active_wins, m)
        summary_by_mode[mode_name] = {
            "matches": m,
            "n_players": n_players,
            "rivals": list(rivals),
            "seat_counts": seat_counts,
            "wins": wins,
            "active_wins": active_wins,
            "losses": losses,
            "draws": draws,
            "win_rate": round(wr, 4),
            "win_ci95": [round(wr_lo, 4), round(wr_hi, 4)],
            "active_win_rate": round(awr, 4),
            "active_win_ci95": [round(awr_lo, 4), round(awr_hi, 4)],
            "draw_rate": round(draws / m, 4),
            "loss_rate": round(losses / m, 4),
            "self_kill_rate": round(self_kills / m, 4),
            "avg_survival_s": round(sum(r["subject"]["survival_s"] for r in recs) / m, 2),
            "avg_bombs": round(sum(r["subject"]["bombs"] for r in recs) / m, 2),
            "avg_boxes": round(sum(r["subject"]["boxes"] for r in recs) / m, 2),
            "avg_powerups": round(sum(r["subject"]["powerups"] for r in recs) / m, 2),
            "avg_kicks": round(sum(r["subject"]["kicks"] for r in recs) / m, 2),
            "avg_throws": round(sum(r["subject"]["throws"] for r in recs) / m, 2),
            "avg_decision_ms": round(sum(r["subject"]["decision_ms"] for r in recs) / m, 3),
            "avg_cpu_ms_game": round(sum(r["subject"]["cpu_ms_sum"] for r in recs) / m, 2),
        }
        print(
            f"  Wynik {mode_name}: WR={100*wr:.1f}% [{100*wr_lo:.1f}%, {100*wr_hi:.1f}%] | "
            f"aWR={100*awr:.1f}% | SK={100*self_kills/m:.1f}% | "
            f"bomby={summary_by_mode[mode_name]['avg_bombs']:.1f} | seats={seat_counts}"
        )

    payload = {
        "protocol": "benchmark_pure_ai_v3",
        "base_seed": base_seed,
        "match_seconds": match_seconds,
        "matches_per_mode": n_matches_per_mode,
        "workers": workers,
        "legacy_mode": bool(policy.is_legacy),
        "weights_contract": dict(policy.contract_info),
        "summary": summary_by_mode,
        "matches": all_results,
    }
    target = Path(out_path) if out_path is not None else RESULTS_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(target.suffix + ".tmp")
    tmp.write_text(
        json.dumps(_sanitize_json(payload), indent=2, ensure_ascii=False, allow_nan=False),
        encoding="utf-8",
    )
    os.replace(tmp, target)
    print(f"\nZapisano wyniki benchmarku do: {target}")
    return payload


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Symetryczny benchmark Pure AI w silniku realtime 60 Hz")
    parser.add_argument("--weights", default=None, help="ścieżka do wag .npz lub .pt")
    parser.add_argument("--matches", type=int, default=48, help="liczba gier na tryb (zalecana wielokrotność 12/48)")
    parser.add_argument("--match-seconds", type=float, default=75.0)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--workers", type=int, default=1, help="liczba procesów CPU")
    parser.add_argument("--allow-legacy", action="store_true", help="jawny tryb archiwalny dla starszych wag")
    parser.add_argument("--out", default=None, help="ścieżka wyjściowa JSON")
    args = parser.parse_args(argv)
    run_benchmark(
        n_matches_per_mode=args.matches,
        match_seconds=args.match_seconds,
        base_seed=args.seed,
        weights_path=args.weights,
        allow_legacy=args.allow_legacy,
        out_path=args.out,
        workers=args.workers,
    )


if __name__ == "__main__":
    main()
