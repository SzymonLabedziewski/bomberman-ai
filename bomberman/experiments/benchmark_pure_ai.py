"""Benchmark bota Pure AI (ResNet+GRU) w silniku realtime 60 Hz.

Obejmuje symetryczną rotację narożników, plansze kwadratowe i prostokątne 7×7–15×15,
wszystkie podłoża (grass/ice/sand/mixed), warianty z ulepszeniami i bez nich, różne gęstości
skrzyń i zapalniki, pojedynki 1v1 (random, randomsafe, planner, montecarlo, self-play pure_ai)
oraz areny FFA 3- i 4-osobowe.
"""

from __future__ import annotations

import argparse
import json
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


def _scenario_cfg(match_idx: int, match_seconds: float) -> RealtimeConfig:
    base = load_realtime_config()
    w, h = BENCH_BOARDS[match_idx % len(BENCH_BOARDS)]
    floor = BENCH_FLOORS[(match_idx // 2) % len(BENCH_FLOORS)]
    density = BENCH_DENSITIES[match_idx % len(BENCH_DENSITIES)]
    fuse = BENCH_FUSES[(match_idx // 3) % len(BENCH_FUSES)]
    kinds, rate = BENCH_POWERUPS[match_idx % len(BENCH_POWERUPS)]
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


def run_benchmark(
    n_matches_per_mode: int = 32,
    match_seconds: float = 75.0,
    base_seed: int = 42,
    *,
    weights_path: str | Path | None = None,
    allow_legacy: bool = False,
    out_path: str | Path | None = None,
    n_matches_per_opp: int | None = None,
) -> dict[str, Any]:
    if n_matches_per_opp is not None:
        n_matches_per_mode = int(n_matches_per_opp)
    policy = load_pure_ai_policy(weights_path, allow_legacy=allow_legacy)

    all_results: list[dict[str, Any]] = []
    summary_by_mode: dict[str, dict[str, Any]] = {}

    print("=" * 80)
    print(f"BENCHMARK PURE AI: {len(BENCH_MODES)} trybów x {n_matches_per_mode} gier (limit {match_seconds:.0f}s)")
    print(f"Kontrakt wag: {policy.contract_info}")
    print("=" * 80)

    for mode_idx, (mode_name, rivals) in enumerate(BENCH_MODES):
        n_players = 1 + len(rivals)
        print(f"\n>>> TRYB {mode_name.upper()} ({n_players}p: pure_ai vs {' + '.join(rivals)})")
        wins = active_wins = losses = draws = self_kills = 0
        seat_counts = [0] * n_players
        sums = {
            "survival_s": 0.0, "bombs": 0, "boxes": 0, "powerups": 0,
            "kicks": 0, "throws": 0, "decision_ms": 0.0, "cpu_ms_sum": 0.0,
        }

        for match_idx in range(n_matches_per_mode):
            seed = base_seed + mode_idx * 100_000 + match_idx * 31
            seat = match_idx % n_players
            scenario_idx = match_idx * n_players + seat
            rt_cfg = _scenario_cfg(scenario_idx, match_seconds)
            seat_counts[seat] += 1

            seat_names: list[str] = []
            r_iter = iter(rivals)
            for pid in range(n_players):
                seat_names.append("pure_ai" if pid == seat else next(r_iter))

            bots = [_build_bot(name, rt_cfg.game, seed * 8 + pid + 1, policy) for pid, name in enumerate(seat_names)]

            t0 = time.perf_counter()
            game, stats = play_realtime_measured(rt_cfg, bots, seed=seed)
            real_duration = time.perf_counter() - t0

            me_st = stats[seat]
            won = game.winner == seat
            is_draw = (game.winner == -1 or game.winner is None) and me_st.placement == 1
            active_win = won and (me_st.bombs_placed + me_st.kicks + me_st.throws) > 0
            if won:
                wins += 1
                result_str = "win"
            elif is_draw:
                draws += 1
                result_str = "draw"
            else:
                losses += 1
                result_str = "loss"
            if active_win:
                active_wins += 1
            if me_st.self_kill:
                self_kills += 1

            sums["survival_s"] += me_st.survival_time_s
            sums["bombs"] += me_st.bombs_placed
            sums["boxes"] += me_st.boxes_destroyed
            sums["powerups"] += me_st.powerups_picked
            sums["kicks"] += me_st.kicks
            sums["throws"] += me_st.throws
            sums["decision_ms"] += me_st.decision_ms_mean
            sums["cpu_ms_sum"] += me_st.cpu_ms_sum

            all_results.append({
                "mode": mode_name,
                "match_id": match_idx + 1,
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
            })

        m = max(1, n_matches_per_mode)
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
            "avg_survival_s": round(sums["survival_s"] / m, 2),
            "avg_bombs": round(sums["bombs"] / m, 2),
            "avg_boxes": round(sums["boxes"] / m, 2),
            "avg_powerups": round(sums["powerups"] / m, 2),
            "avg_kicks": round(sums["kicks"] / m, 2),
            "avg_throws": round(sums["throws"] / m, 2),
            "avg_decision_ms": round(sums["decision_ms"] / m, 3),
            "avg_cpu_ms_game": round(sums["cpu_ms_sum"] / m, 2),
        }
        print(
            f"  Wynik {mode_name}: WR={100*wr:.1f}% [{100*wr_lo:.1f}%, {100*wr_hi:.1f}%] | "
            f"aWR={100*awr:.1f}% | SK={100*self_kills/m:.1f}% | "
            f"bomby={sums['bombs']/m:.1f} | seats={seat_counts}"
        )

    payload = {
        "protocol": "benchmark_pure_ai_v2",
        "base_seed": base_seed,
        "match_seconds": match_seconds,
        "matches_per_mode": n_matches_per_mode,
        "legacy_mode": bool(policy.is_legacy),
        "weights_contract": dict(policy.contract_info),
        "summary": summary_by_mode,
        "matches": all_results,
    }
    target = Path(out_path) if out_path is not None else RESULTS_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nZapisano wyniki benchmarku do: {target}")
    return payload


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Symetryczny benchmark Pure AI w silniku realtime 60 Hz")
    parser.add_argument("--weights", default=None, help="ścieżka do wag .npz lub .pt")
    parser.add_argument("--matches", type=int, default=32, help="liczba gier na tryb (zalecana wielokrotność 4)")
    parser.add_argument("--match-seconds", type=float, default=75.0)
    parser.add_argument("--seed", type=int, default=42)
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
    )


if __name__ == "__main__":
    main()
