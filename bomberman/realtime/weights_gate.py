"""Ocena wag Pure AI na historycznym protokole `heldout_v3`.

Gry testowe obejmują cały zakres ustawień menu: plansze kwadratowe i prostokątne, 2-4 graczy, różne gęstości skrzyń,
pule nagród i zapalniki. Każdy oceniany bot gra dokładnie te same mecze, więc wyniki są porównywalne.
"""

from __future__ import annotations

import argparse
import json
import math
import multiprocessing as mp
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import replace
from pathlib import Path
from typing import Any

from bomberman.config import PROJECT_ROOT
from bomberman.realtime.config import POWERUP_KEYS, RealtimeConfig, load_realtime_config

PROD_DIR = PROJECT_ROOT / "models" / "rt_pure_ai"
PROD_NPZ = PROD_DIR / "pure_ai_rt.npz"
PROD_PT = PROD_DIR / "pure_ai_rt.pt"
PROTOCOL = "heldout_v3"   # wyniki z innego protokołu nie są porównywalne

# Waga przeciwnika w `val_score`; "ref" to zamrożone wagi odniesienia (np. v6)
_OPP_WEIGHTS = {"planner": 0.30, "montecarlo": 0.30, "randomsafe": 0.10, "ref": 0.30}
_OPP_SEED = {"planner": 0, "montecarlo": 7, "randomsafe": 13, "ref": 19}
BOTS = ("planner", "montecarlo", "randomsafe")

# Długości list są względnie pierwsze, więc kolejne gry mieszają wszystkie ustawienia ze sobą
_EVAL_PLAYERS = (2, 2, 3, 4)
_EVAL_BOARDS = ((7, 7), (9, 9), (11, 11), (13, 13), (15, 15), (7, 13), (15, 9))
_EVAL_DENSITY = (0.10, 0.25, 0.40, 0.55, 0.70)
_EVAL_POWERUPS: tuple[tuple[tuple[str, ...], float], ...] = (
    (POWERUP_KEYS, 0.3), (POWERUP_KEYS, 0.5), ((), 0.0), (("bomb_up", "fire_up"), 0.5), (POWERUP_KEYS, 0.7),
    (("speed_up", "kick", "throw"), 0.5), (POWERUP_KEYS, 1.0), (("fire_up", "kick"), 0.8), (POWERUP_KEYS, 0.4),
)
_EVAL_FLOORS = ("grass", "ice", "sand", "mixed")
_EVAL_FUSE = (5, 5, 5, 3, 8)
_EVAL_SECONDS = 75.0


def eval_scenario(i: int) -> tuple[RealtimeConfig, int]:
    """Warunki i-tej gry testowej: konfiguracja i liczba graczy."""
    base = load_realtime_config()
    w, h = _EVAL_BOARDS[i % len(_EVAL_BOARDS)]
    kinds, rate = _EVAL_POWERUPS[i % len(_EVAL_POWERUPS)]
    cfg = replace(
        base,
        floor=_EVAL_FLOORS[(i // 4) % len(_EVAL_FLOORS)],
        powerups=bool(kinds),
        powerup_rate=rate,
        powerup_kinds=kinds or POWERUP_KEYS,
        match_seconds=_EVAL_SECONDS,
        game=replace(base.game, width=w, height=h, box_density=_EVAL_DENSITY[i % len(_EVAL_DENSITY)],
                     bomb_timer=_EVAL_FUSE[(i // 5) % len(_EVAL_FUSE)],
                     bomb_radius=1 if (bool(kinds) and "fire_up" in kinds) else (1 if (i // 7) % 2 == 0 else 2)),
    )
    return cfg, _EVAL_PLAYERS[i % len(_EVAL_PLAYERS)]


def _slices(cfg: RealtimeConfig, n_players: int) -> dict[str, str]:
    g = cfg.game
    area = g.width * g.height
    kinds = "brak" if not cfg.powerups else "pełna pula" if len(cfg.powerup_kinds) == len(POWERUP_KEYS) else "część puli"
    return {
        "gracze": str(n_players),
        "plansza": "mała" if area <= 81 else "średnia" if area <= 135 else "duża",
        "kształt": "kwadrat" if g.width == g.height else "prostokąt",
        "skrzynie": f"{g.box_density:.2f}",
        "nagrody": kinds,
        "zapalnik": f"{g.bomb_timer} ticków",
        "podłoże": cfg.floor,
    }


def wilson_ci(k: int, n: int, z: float = 1.96) -> tuple[float, float, float]:
    if n <= 0:
        return 0.0, 0.0, 0.0
    p = k / n
    denom = 1.0 + (z * z) / n
    center = (p + (z * z) / (2.0 * n)) / denom
    half = z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * n)) / n) / denom
    return p, max(0.0, center - half), min(1.0, center + half)


def _resolve_weight_arg(path_str: str | Path) -> Path:
    p = Path(path_str)
    if not p.exists() and not p.is_absolute():
        cand = PROJECT_ROOT / p
        if cand.exists():
            return cand
    return p


def _make_bot(name: str, cfg: RealtimeConfig, seed: int, *, allow_legacy: bool = False) -> Any:
    """`name`: planner, montecarlo, randomsafe albo ścieżka do wag."""
    from bomberman.ai.baselines import RandomSafeBot
    from bomberman.ai.montecarlo_bot import MonteCarloBot
    from bomberman.ai.planner_bot import PlannerBot
    from bomberman.realtime.ai_driver import PureAiBot

    if name == "planner":
        return PlannerBot(cfg.game, seed=seed)
    if name == "montecarlo":
        return MonteCarloBot(cfg.game, seed=seed, realtime=True)
    if name == "randomsafe":
        return RandomSafeBot(cfg.game, seed=seed)
    return PureAiBot(cfg.game, seed=seed, weights_path=name, allow_legacy=allow_legacy)


def seat_for_game(i: int, n_players: int, *, forced_players: int = 0) -> int:
    """Symetryczna cykliczna rotacja narożników (0..n_players-1) dla każdej liczebności graczy."""
    if forced_players:
        return i % n_players
    cycle = len(_EVAL_PLAYERS)
    pos = i % cycle
    occ = (i // cycle) * _EVAL_PLAYERS.count(n_players) + _EVAL_PLAYERS[:pos].count(n_players)
    return occ % n_players


def _eval_single_game(payload: tuple[int, int, str, str, str, int, bool, bool]) -> dict[str, Any]:
    """Jedna gra ocenianego bota (`subject`) z przeciwnikami jednego rodzaju. `players`=0: liczba ze scenariusza."""
    from bomberman.experiments.metrics import play_realtime_measured

    i, base_seed, subject, opp_name, ref, players, allow_legacy, allow_legacy_ref = payload
    seed = base_seed + i * 31 + _OPP_SEED[opp_name]
    cfg, n_players = eval_scenario(i)
    n_players = players or n_players
    seat = seat_for_game(i, n_players, forced_players=players)
    rival = ref if opp_name == "ref" else opp_name
    bots = [
        _make_bot(subject, cfg, seed + pid, allow_legacy=allow_legacy)
        if pid == seat else _make_bot(rival, cfg, seed + pid, allow_legacy=allow_legacy_ref)
        for pid in range(n_players)
    ]
    game, stats = play_realtime_measured(cfg, bots, seed=seed)
    st = stats[seat]
    won = game.winner == seat
    return {
        "opponent": opp_name,
        "won": won,
        "active_win": won and (st.bombs_placed + st.kicks + st.throws) > 0,
        # Remis dotyczy wyłącznie gracza, który przeżył do limitu czasu (jednoczesny zgon to nie remis)
        "draw": (not st.died) and game.winner == -1,
        "self_kill": bool(st.self_kill),
        "bombs": int(st.bombs_placed),
        "survival_s": float(st.survival_time_s),
        "decision_ms": float(st.decision_ms_mean),
        "slices": _slices(cfg, n_players),
    }


def _rates(rows: list[dict[str, Any]]) -> dict[str, float]:
    n = max(1, len(rows))
    win, draw, sk = (sum(int(r[k]) for r in rows) / n for k in ("won", "draw", "self_kill"))
    return {"n": len(rows), "win": round(win, 4), "loss": round(1.0 - win - draw, 4) if rows else 0.0,
            "draw": round(draw, 4), "self_kill": round(sk, 4)}


def summarize_games(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Wyniki łączne, na przeciwnika i na przekrój. `val_se` to błąd standardowy `val_score`."""
    opps = [o for o in _OPP_WEIGHTS if any(r["opponent"] == o for r in rows)]
    weight_sum = sum(_OPP_WEIGHTS[o] for o in opps)
    score = var = 0.0
    out: dict[str, Any] = {}
    for o in opps:
        sub = [r for r in rows if r["opponent"] == o]
        pts = [
            float(r["active_win"]) - (0.50 if r["self_kill"] else (0.25 if r["draw"] else 0.0))
            for r in sub
        ]
        mean = sum(pts) / len(pts)
        w = _OPP_WEIGHTS[o] / weight_sum
        score += w * mean
        if len(pts) > 1:
            var += w * w * sum((x - mean) ** 2 for x in pts) / (len(pts) * (len(pts) - 1))
        out[f"active_wr_{o}"] = round(sum(int(r["active_win"]) for r in sub) / len(sub), 4)
        out[f"loss_{o}"] = _rates(sub)["loss"]
    total = _rates(rows)
    n = len(rows)
    active, lo, hi = wilson_ci(sum(int(r["active_win"]) for r in rows), n)
    slices: dict[str, dict[str, Any]] = {}
    for r in rows:
        for name, value in r["slices"].items():
            slices.setdefault(name, {}).setdefault(value, []).append(r)
    return {
        "protocol": PROTOCOL,
        "total_games": n,
        "win_rate": total["win"],
        "loss_rate": total["loss"],
        "draw_rate": total["draw"],
        "self_kill_rate": total["self_kill"],
        "active_wr_total": round(active, 4),
        "active_wr_ci95": [round(lo, 4), round(hi, 4)],
        **out,
        "bombs_per_game": round(sum(r["bombs"] for r in rows) / max(1, n), 2),
        "avg_survival_s": round(sum(r["survival_s"] for r in rows) / max(1, n), 2),
        "avg_decision_ms": round(sum(r["decision_ms"] for r in rows) / max(1, n), 3),
        "val_score": round(score, 4),
        "val_se": round(math.sqrt(var), 4),
        "slices": {name: {v: _rates(rs) for v, rs in sorted(vals.items())} for name, vals in slices.items()},
    }


def run_heldout_eval(
    weights_path: str | Path,
    games_per_opp: int = 48,
    base_seed: int = 990_000,
    workers: int = 8,
    ref: str | Path | None = None,
    opponents: tuple[str, ...] | None = None,
    players: int = 0,
    *,
    allow_legacy: bool = False,
    allow_legacy_ref: bool = False,
    executor: ProcessPoolExecutor | None = None,
) -> dict[str, Any]:
    """Ocena bota (wagi albo nazwa z `BOTS`) na mapach spoza treningu.

    Domyślnie odrzuca historyczne wagi niezgodne z aktualnym kontraktem (allow_legacy=False).
    """
    from bomberman.realtime.ai_driver import load_pure_ai_policy

    if opponents is None:
        opponents = BOTS + (("ref",) if ref else ())
    if "ref" in opponents and not ref:
        raise ValueError("przeciwnik 'ref' wymaga podania wag odniesienia")
    if games_per_opp > 0 and opponents:
        max_seed = base_seed + (games_per_opp - 1) * 31 + max(_OPP_SEED[o] for o in opponents)
        if base_seed < 10_000_000 and max_seed >= 10_000_000:
            raise ValueError(f"Ziarna ewaluacji ({base_seed}..{max_seed}) kolidują z treningiem (>= 10_000_000).")
        if base_seed < 1_000_000 and max_seed >= 1_000_000:
            raise ValueError(f"Ziarna ewaluacji ({base_seed}..{max_seed}) kolidują z walidacją (>= 1_000_000).")

    subject_str = str(weights_path)
    subject_contract: dict[str, Any] | None = None
    if subject_str not in BOTS:
        resolved_subject = _resolve_weight_arg(weights_path)
        if not resolved_subject.exists():
            raise FileNotFoundError(weights_path)
        pol = load_pure_ai_policy(resolved_subject, allow_legacy=allow_legacy)
        subject_contract = dict(pol.contract_info)
        subject_str = str(resolved_subject)

    ref_str = ""
    ref_is_legacy = False
    if ref:
        ref_raw = str(ref)
        if ref_raw not in BOTS:
            resolved_ref = _resolve_weight_arg(ref)
            if not resolved_ref.exists():
                raise FileNotFoundError(ref)
            ref_pol = load_pure_ai_policy(resolved_ref, allow_legacy=allow_legacy_ref or allow_legacy)
            ref_is_legacy = bool(ref_pol.is_legacy)
            ref_str = str(resolved_ref)
        else:
            ref_str = ref_raw

    payloads = [
        (i, base_seed, subject_str, opp, ref_str, players, allow_legacy, allow_legacy_ref or allow_legacy)
        for opp in opponents for i in range(games_per_opp)
    ]
    # Po jednym wątku BLAS na proces (dziedziczone przez spawn)
    for var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
        os.environ.setdefault(var, "1")
    max_w = max(1, min(workers, len(payloads))) if payloads else 1
    if executor is not None:
        futs = [executor.submit(_eval_single_game, p) for p in payloads]
        rows = [f.result() for f in as_completed(futs)]
    elif max_w <= 1:
        rows = [_eval_single_game(p) for p in payloads]
    else:
        ctx = mp.get_context("spawn")
        with ProcessPoolExecutor(max_workers=max_w, mp_context=ctx) as pool:
            futs = [pool.submit(_eval_single_game, p) for p in payloads]
            rows = [f.result() for f in as_completed(futs)]
    summary = summarize_games(rows)
    summary["legacy_mode"] = bool(subject_contract["is_legacy"]) if subject_contract is not None else False
    summary["legacy_ref"] = ref_is_legacy
    if subject_contract is not None:
        summary["weights_contract"] = subject_contract
    return summary


def check_and_promote(
    candidate_pt: Path,
    candidate_npz: Path,
    total_env_steps: int,
    eval_metrics: dict[str, Any],
    *,
    prod_pt: Path | None = None,
    prod_npz: Path | None = None,
    prod_meta: Path | None = None,
    to_beat: float | None = None,
) -> tuple[bool, str]:
    """Pozostawione jako zgodny punkt wejścia; awans wymaga przyszłego benchmarku użytkownika."""
    return False, "awans produkcyjny jest wstrzymany do czasu zdefiniowania pełnego benchmarku Pure AI"


def _print_report(results: dict[str, dict[str, Any]]) -> None:
    names = list(results)
    width = max(12, *(len(n) for n in names)) + 2
    print("\n" + "bot".ljust(width) + "".join(h.rjust(12) for h in ("wygrane", "porażki", "remisy", "samobój.", "bomby/grę", "val_score")))
    for n in names:
        r = results[n]
        cells = [f"{100 * r[k]:.1f}%" for k in ("win_rate", "loss_rate", "draw_rate", "self_kill_rate")]
        cells += [f"{r['bombs_per_game']:.1f}", f"{r['val_score']:.3f}"]
        print(n.ljust(width) + "".join(c.rjust(12) for c in cells))
    print("\nPrzekroje (wygrane / porażki / samobójstwa, %):")
    first = results[names[0]]["slices"]
    label = 26
    print(" " * label + "".join(n.rjust(max(20, width)) for n in names))
    for name, values in first.items():
        for v in values:
            cells = []
            for n in names:
                c = results[n]["slices"].get(name, {}).get(v)
                cells.append(f"{100 * c['win']:.0f} / {100 * c['loss']:.0f} / {100 * c['self_kill']:.0f}" if c else "-")
            print(f"{name}: {v}".ljust(label) + "".join(c.rjust(max(20, width)) for c in cells))


def _label(path: str) -> str:
    p = Path(path)
    return path if path in BOTS else f"{p.parent.name}/{p.stem}"


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Ocena wag Pure AI na mapach spoza treningu")
    p.add_argument("--weights", nargs="+", default=[str(PROD_NPZ)],
                   help=f"pliki .npz albo nazwy botów {BOTS}; wszystkie grają te same mecze")
    p.add_argument("--ref", default="", help="wagi odniesienia jako czwarty przeciwnik")
    p.add_argument("--duel", default="", help="zamiast pełnego testu: tylko 1v1 przeciwko tym wagom")
    p.add_argument("--games", type=int, default=96, help="gry na przeciwnika (wielokrotność 48 równoważy 2p/3p/4p)")
    p.add_argument("--workers", type=int, default=16)
    p.add_argument("--base-seed", type=int, default=5_000_000)
    p.add_argument("--out", default="", help="zapis pełnych wyników do pliku JSON")
    p.add_argument("--allow-legacy", action="store_true",
                   help="jawny tryb archiwalny: zezwól na wczytanie historycznych wag niezgodnych z nowym kontraktem")
    p.add_argument("--allow-legacy-ref", action="store_true",
                   help="zezwól na historyczne wagi wyłącznie dla przeciwnika odniesienia (--ref/--duel)")
    p.add_argument("--promote", action="store_true",
                   help="(wstrzymane do czasu pełnego benchmarku Pure AI; zwraca błąd)")
    args = p.parse_args(argv)
    if args.base_seed + args.games * 31 >= 10_000_000:
        p.error("ziarna od 10 mln należą do treningu; zmniejsz --base-seed albo --games")
    if args.promote:
        p.error("awans produkcyjny jest wstrzymany do czasu zdefiniowania pełnego benchmarku Pure AI")
    for path in [*args.weights, args.ref, args.duel]:
        if path and path not in BOTS and not _resolve_weight_arg(path).exists():
            p.error(f"brak pliku {path}")
    todo = list(dict.fromkeys(args.weights))
    results: dict[str, dict[str, Any]] = {}
    for path in todo:
        t0 = time.perf_counter()
        if args.duel:
            res = run_heldout_eval(path, args.games, args.base_seed, args.workers, ref=args.duel,
                                   opponents=("ref",), players=2,
                                   allow_legacy=args.allow_legacy, allow_legacy_ref=args.allow_legacy_ref)
        else:
            res = run_heldout_eval(path, args.games, args.base_seed, args.workers, ref=args.ref or None,
                                   allow_legacy=args.allow_legacy, allow_legacy_ref=args.allow_legacy_ref)
        results[path] = res
        print(f"[{_label(path)}] {res['total_games']} gier, {time.perf_counter() - t0:.0f} s", flush=True)
        print(json.dumps({k: v for k, v in res.items() if k != "slices"}), flush=True)
    _print_report({_label(k): v for k, v in results.items()})
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"\nZapisano {args.out}")


if __name__ == "__main__":
    main()
