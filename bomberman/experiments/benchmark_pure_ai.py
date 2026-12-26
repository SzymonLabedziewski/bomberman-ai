"""Benchmark bota Pure AI (Realtime Dueling DQN) przeciwko RandomSafe, Planner i MonteCarlo.

Test 1v1 w trybie ciągłym 60Hz (RtGame) z losowymi mapami, zmienną gęstością skrzyń,
zmiennym prawdopodobieństwem i rodzajami power-upów oraz różnymi typami podłoża.
"""

from __future__ import annotations

import json
import random
import sys
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bomberman.ai.registry import make_bot
from bomberman.config import PROJECT_ROOT, GameConfig
from bomberman.experiments.metrics import play_realtime_measured
from bomberman.realtime.config import RealtimeConfig

RESULTS_FILE = PROJECT_ROOT / "results" / "benchmark_pure_ai.json"


def run_benchmark(
    n_matches_per_opp: int = 12,
    match_seconds: float = 60.0,
    base_seed: int = 42,
) -> dict[str, Any]:
    opponents = ["randomsafe", "planner", "montecarlo"]
    floors = ["grass", "ice", "sand", "mixed"]

    all_results: list[dict[str, Any]] = []
    summary_by_opp: dict[str, dict[str, Any]] = {}

    rng = random.Random(base_seed)

    print("=" * 80)
    print(f"ROZPOCZĘCIE BENCHMARKU PURE AI: {len(opponents)} przeciwników x {n_matches_per_opp} gier")
    print(f"Warunki: 2 graczy (1v1), losowe mapy, power-upy (w tym kick, throw, bomb_up, fire_up, speed_up)")
    print("=" * 80)

    for opp_name in opponents:
        print(f"\n>>> SERIA MECZÓW: Pure AI (P0) vs {opp_name.upper()} (P1)")
        opp_stats = {
            "matches": 0,
            "wins": 0,
            "losses": 0,
            "draws": 0,
            "p0_survival_time": 0.0,
            "p0_bombs": 0,
            "p0_boxes": 0,
            "p0_powerups": 0,
            "p0_kicks": 0,
            "p0_throws": 0,
            "p0_decision_ms": 0.0,
            "opp_survival_time": 0.0,
            "opp_bombs": 0,
            "opp_boxes": 0,
            "opp_powerups": 0,
            "opp_decision_ms": 0.0,
        }

        for match_idx in range(n_matches_per_opp):
            seed = rng.randint(1000, 999999)
            box_density = round(rng.uniform(0.25, 0.50), 2)
            powerup_rate = round(rng.uniform(0.35, 0.70), 2)
            floor_preset = floors[match_idx % len(floors)]

            # Konfiguracja gry
            g_cfg = GameConfig(
                box_density=box_density,
            )
            rt_cfg = RealtimeConfig(
                game=g_cfg,
                floor=floor_preset,
                powerups=True,
                powerup_rate=powerup_rate,
                match_seconds=match_seconds,
            )

            # Inicjalizacja botów
            p0 = make_bot("pure_ai", g_cfg, seed=seed)
            p1 = make_bot(opp_name, g_cfg, seed=seed + 1)
            bots = [p0, p1]

            t_start = time.perf_counter()
            game, stats = play_realtime_measured(rt_cfg, bots, seed=seed)
            real_duration = time.perf_counter() - t_start

            p0_st = stats[0]
            p1_st = stats[1]

            winner = game.winner
            if winner == 0:
                result_str = "WYGRANA (Pure AI)"
                opp_stats["wins"] += 1
            elif winner == 1:
                result_str = f"PRZEGRANA ({opp_name})"
                opp_stats["losses"] += 1
            else:
                result_str = "REMIS / TIMEOUT"
                opp_stats["draws"] += 1

            opp_stats["matches"] += 1
            opp_stats["p0_survival_time"] += p0_st.survival_time_s
            opp_stats["p0_bombs"] += p0_st.bombs_placed
            opp_stats["p0_boxes"] += p0_st.boxes_destroyed
            opp_stats["p0_powerups"] += p0_st.powerups_picked
            opp_stats["p0_kicks"] += p0_st.kicks
            opp_stats["p0_throws"] += p0_st.throws
            opp_stats["p0_decision_ms"] += p0_st.decision_ms_mean

            opp_stats["opp_survival_time"] += p1_st.survival_time_s
            opp_stats["opp_bombs"] += p1_st.bombs_placed
            opp_stats["opp_boxes"] += p1_st.boxes_destroyed
            opp_stats["opp_powerups"] += p1_st.powerups_picked
            opp_stats["opp_decision_ms"] += p1_st.decision_ms_mean

            match_info = {
                "match_id": match_idx + 1,
                "opponent": opp_name,
                "seed": seed,
                "floor": floor_preset,
                "box_density": box_density,
                "powerup_rate": powerup_rate,
                "winner": winner,
                "result": result_str,
                "game_time_s": round(game.state.time, 2),
                "real_time_s": round(real_duration, 2),
                "p0": {
                    "alive": not p0_st.died,
                    "survival_s": round(p0_st.survival_time_s, 2),
                    "bombs": p0_st.bombs_placed,
                    "boxes": p0_st.boxes_destroyed,
                    "powerups": p0_st.powerups_picked,
                    "kicks": p0_st.kicks,
                    "throws": p0_st.throws,
                    "self_kill": p0_st.self_kill,
                    "decision_ms": round(p0_st.decision_ms_mean, 3),
                },
                "p1": {
                    "alive": not p1_st.died,
                    "survival_s": round(p1_st.survival_time_s, 2),
                    "bombs": p1_st.bombs_placed,
                    "boxes": p1_st.boxes_destroyed,
                    "powerups": p1_st.powerups_picked,
                    "kicks": p1_st.kicks,
                    "throws": p1_st.throws,
                    "self_kill": p1_st.self_kill,
                    "decision_ms": round(p1_st.decision_ms_mean, 3),
                },
            }
            all_results.append(match_info)

            print(
                f"  Gra {match_idx + 1}/{n_matches_per_opp} [ziarno={seed:6d}, floor={floor_preset:6s}, skrzynie={box_density:.2f}, itemy={powerup_rate:.2f}]: "
                f"{result_str} w {game.state.time:.1f}s (P0 bomby={p0_st.bombs_placed}, skrzynie={p0_st.boxes_destroyed}, itemy={p0_st.powerups_picked}, dec_ms={p0_st.decision_ms_mean:.2f})"
            )

        # Uśrednienie statystyk dla przeciwnika
        m = opp_stats["matches"]
        summary_by_opp[opp_name] = {
            "matches": m,
            "wins": opp_stats["wins"],
            "losses": opp_stats["losses"],
            "draws": opp_stats["draws"],
            "win_rate": round(opp_stats["wins"] / m * 100, 1),
            "p0_avg_survival_s": round(opp_stats["p0_survival_time"] / m, 2),
            "p0_avg_bombs": round(opp_stats["p0_bombs"] / m, 2),
            "p0_avg_boxes": round(opp_stats["p0_boxes"] / m, 2),
            "p0_avg_powerups": round(opp_stats["p0_powerups"] / m, 2),
            "p0_avg_decision_ms": round(opp_stats["p0_decision_ms"] / m, 3),
            "opp_avg_survival_s": round(opp_stats["opp_survival_time"] / m, 2),
            "opp_avg_bombs": round(opp_stats["opp_bombs"] / m, 2),
            "opp_avg_boxes": round(opp_stats["opp_boxes"] / m, 2),
            "opp_avg_powerups": round(opp_stats["opp_powerups"] / m, 2),
            "opp_avg_decision_ms": round(opp_stats["opp_decision_ms"] / m, 3),
        }

    # Seria meczów wieloosobowych: Arena 3 Graczy (Pure AI vs Planner vs MonteCarlo)
    print("\n>>> SERIA MECZÓW: ARENA 3 GRACZY: Pure AI (P0) vs Planner (P1) vs MonteCarlo (P2)")
    arena_stats = {
        "matches": 0,
        "wins": 0,
        "losses": 0,
        "draws": 0,
        "p0_survival_time": 0.0,
        "p0_bombs": 0,
        "p0_boxes": 0,
        "p0_powerups": 0,
        "p0_decision_ms": 0.0,
    }
    for match_idx in range(n_matches_per_opp):
        seed = rng.randint(1000, 999999)
        box_density = round(rng.uniform(0.25, 0.50), 2)
        powerup_rate = round(rng.uniform(0.35, 0.70), 2)
        floor_preset = floors[match_idx % len(floors)]

        g_cfg = GameConfig(box_density=box_density)
        rt_cfg = RealtimeConfig(
            game=g_cfg,
            floor=floor_preset,
            powerups=True,
            powerup_rate=powerup_rate,
            match_seconds=match_seconds,
        )

        p0 = make_bot("pure_ai", g_cfg, seed=seed)
        p1 = make_bot("planner", g_cfg, seed=seed + 1)
        p2 = make_bot("montecarlo", g_cfg, seed=seed + 2)
        bots = [p0, p1, p2]

        t_start = time.perf_counter()
        game, stats = play_realtime_measured(rt_cfg, bots, seed=seed)
        real_duration = time.perf_counter() - t_start

        p0_st, p1_st, p2_st = stats[0], stats[1], stats[2]
        winner = game.winner
        if winner == 0:
            result_str = "WYGRANA (Pure AI)"
            arena_stats["wins"] += 1
        elif winner in (1, 2):
            result_str = f"PRZEGRANA (P{winner}: {'Planner' if winner==1 else 'MonteCarlo'})"
            arena_stats["losses"] += 1
        else:
            result_str = "REMIS / TIMEOUT"
            arena_stats["draws"] += 1

        arena_stats["matches"] += 1
        arena_stats["p0_survival_time"] += p0_st.survival_time_s
        arena_stats["p0_bombs"] += p0_st.bombs_placed
        arena_stats["p0_boxes"] += p0_st.boxes_destroyed
        arena_stats["p0_powerups"] += p0_st.powerups_picked
        arena_stats["p0_decision_ms"] += p0_st.decision_ms_mean

        match_info = {
            "match_id": match_idx + 1,
            "opponent": "planner_and_montecarlo_3p",
            "seed": seed,
            "floor": floor_preset,
            "box_density": box_density,
            "powerup_rate": powerup_rate,
            "winner": winner,
            "result": result_str,
            "game_time_s": round(game.state.time, 2),
            "real_time_s": round(real_duration, 2),
            "p0": {
                "alive": not p0_st.died,
                "survival_s": round(p0_st.survival_time_s, 2),
                "bombs": p0_st.bombs_placed,
                "boxes": p0_st.boxes_destroyed,
                "powerups": p0_st.powerups_picked,
                "self_kill": p0_st.self_kill,
                "decision_ms": round(p0_st.decision_ms_mean, 3),
            },
            "p1_planner": {"alive": not p1_st.died, "bombs": p1_st.bombs_placed, "boxes": p1_st.boxes_destroyed},
            "p2_montecarlo": {"alive": not p2_st.died, "bombs": p2_st.bombs_placed, "boxes": p2_st.boxes_destroyed},
        }
        all_results.append(match_info)

        print(
            f"  Arena 3P {match_idx + 1}/{n_matches_per_opp} [ziarno={seed:6d}, floor={floor_preset:6s}]: "
            f"{result_str} w {game.state.time:.1f}s (P0 bomby={p0_st.bombs_placed}, skrzynie={p0_st.boxes_destroyed}, itemy={p0_st.powerups_picked}, dec_ms={p0_st.decision_ms_mean:.2f})"
        )

    m3 = arena_stats["matches"]
    summary_by_opp["arena_3p"] = {
        "matches": m3,
        "wins": arena_stats["wins"],
        "losses": arena_stats["losses"],
        "draws": arena_stats["draws"],
        "win_rate": round(arena_stats["wins"] / m3 * 100, 1),
        "p0_avg_survival_s": round(arena_stats["p0_survival_time"] / m3, 2),
        "p0_avg_bombs": round(arena_stats["p0_bombs"] / m3, 2),
        "p0_avg_boxes": round(arena_stats["p0_boxes"] / m3, 2),
        "p0_avg_powerups": round(arena_stats["p0_powerups"] / m3, 2),
        "p0_avg_decision_ms": round(arena_stats["p0_decision_ms"] / m3, 3),
    }

    RESULTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(RESULTS_FILE, "w", encoding="utf-8") as f:
        json.dump({"summary": summary_by_opp, "matches": all_results}, f, indent=2, ensure_ascii=False)
    print(f"\nZapisano szczegółowe wyniki do: {RESULTS_FILE}")

    return {"summary": summary_by_opp, "matches": all_results}


if __name__ == "__main__":
    run_benchmark(n_matches_per_opp=12, match_seconds=60.0, base_seed=42)
