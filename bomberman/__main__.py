"""Wiersz poleceń: python -m bomberman {play,serve,train,experiment,analyze,reproduce}."""

from __future__ import annotations

import argparse
import math
import sys
import time
from pathlib import Path

from bomberman.ai.registry import BOT_NAMES
from bomberman.config import PROJECT_ROOT, GameConfig, load_config

DEMO_REPLAYS = [
    ("planner", "montecarlo", 3, True),
    ("planner", "montecarlo", 7, False),
    ("montecarlo", "randomsafe", 8, True),
    ("planner", "randomsafe", 14, True),
    ("planner", "randomsafe", 25, False),
]


def _physics_flags(args: argparse.Namespace) -> dict[str, bool]:
    if getattr(args, "physics", False):
        return {"kick": True, "knockback": True, "moving_obstacles": True}
    return {
        key: True
        for key, arg in (("kick", "kick"), ("knockback", "knockback"), ("moving_obstacles", "obstacles"))
        if getattr(args, arg, False)
    }


def _load_play_config(args: argparse.Namespace) -> GameConfig:
    cfg = load_config(args.config)
    physics = _physics_flags(args)
    return cfg.with_physics(physics) if physics else cfg


def _play_replay_path(args: argparse.Namespace, cfg: GameConfig, names: list[str]) -> Path:
    if args.save_replay:
        return Path(args.save_replay)
    return (
        PROJECT_ROOT / "results" / "replays" / f"{names[0]}_vs_{names[1]}_seed{args.seed}"
        f"{'_fizyka' if cfg.physics.enabled else ''}.json"
    )


def cmd_play(args: argparse.Namespace) -> None:
    from bomberman.ai.telemetry import enrich_wall_ms
    from bomberman.engine.ascii_view import render
    from bomberman.engine.board import new_game
    from bomberman.engine.rules import step
    from bomberman.engine.serialize import save_replay, state_to_dict
    from bomberman.experiments.metrics import play_measured
    from bomberman.match import debug_payload, labels_for, make_bots, record_game

    if not math.isfinite(args.delay) or args.delay < 0.0:
        raise ValueError("--delay musi być skończoną liczbą nieujemną.")
    cfg = _load_play_config(args)
    names = [args.p1, args.p2]
    labels = labels_for(names)

    if args.stats:
        bots = make_bots(names, cfg, args.seed)
        state, stats = play_measured(cfg, bots, args.seed)
        winner = "remis" if state.winner in (-1, None) else f"wygrywa {'AB'[state.winner]} ({labels[state.winner]})"
        print(f"Koniec po {state.tick} tickach: {winner}")
        for pid, st in enumerate(stats):
            tot = st.totals()
            print(f"  {labels[pid]} [{st.family or '?'}]: "
                  f"decyzja śr. {tot['wall_ms_mean']:.3f} ms, "
                  f"ops śr. {tot['ops_mean']:.1f} (suma {tot['ops_sum']}), "
                  f"RSS śr. {tot['rss_kb_mean']:.0f} KiB")
        if args.save_replay is not None:
            replay = record_game(cfg, names, args.seed)
            path = _play_replay_path(args, cfg, names)
            save_replay(path, replay["frames"], replay["meta"])
            print(f"Powtórka zapisana: {path}")
        return

    bots = make_bots(names, cfg, args.seed)
    state = new_game(cfg, args.seed)
    for player, name in zip(state.players, names):
        player.kind = name
    frames, events = [], []
    while True:
        if not args.quiet:
            print("\033[2J\033[H" if args.delay > 0 else "", end="")
            print(render(state, labels))
            print()
        if state.done:
            break
        actions = []
        for pid, bot in enumerate(bots):
            t0 = time.perf_counter()
            actions.append(bot.act(state, pid))
            enrich_wall_ms(bot, (time.perf_counter() - t0) * 1000)
        if args.save_replay is not None:
            frames.append(state_to_dict(state, events, debug_payload(state, cfg, bots, actions), labels))
        events = step(state, actions, cfg)
        if args.delay > 0:
            time.sleep(args.delay)
    winner = "remis" if state.winner in (-1, None) else f"wygrywa {'AB'[state.winner]} ({labels[state.winner]})"
    print(f"Koniec po {state.tick} tickach: {winner}")
    if args.save_replay is not None:
        frames.append(state_to_dict(state, events, debug_payload(state, cfg, []), labels))
        path = _play_replay_path(args, cfg, names)
        meta = {"p1": labels[0], "p2": labels[1], "players": labels, "bots": names,
                "seed": args.seed, "winner": state.winner, "ticks": state.tick, "config": cfg.to_dict()}
        save_replay(path, frames, meta)
        print(f"Powtórka zapisana: {path}")


def cmd_train(args: argparse.Namespace) -> None:
    from bomberman.realtime.train_ppo import config_from_args, train_ppo

    result = train_ppo(config_from_args(args))
    print(f"Koniec: {result['status']}, krok {result['steps']}, rekord {result['best_val_score']}, "
          f"{result['run_dir']}")


def cmd_serve(args: argparse.Namespace) -> None:
    from bomberman.server import main as serve_main

    if not (1 <= args.port <= 65535):
        raise ValueError("--port musi być z przedziału 1–65535.")
    serve_main(args.host, args.port)


def cmd_experiment(args: argparse.Namespace) -> None:
    from bomberman.experiments.runner import EXPERIMENTS_DIR, RESULTS_DIR, run_experiment

    cfg_path = Path(args.config)
    if not cfg_path.exists():
        alt = EXPERIMENTS_DIR / f"{args.config}.json"
        if alt.exists():
            cfg_path = alt

    run_experiment(
        cfg_path,
        workers=args.workers,
        scale=args.scale,
        out_dir=Path(args.out or RESULTS_DIR),
        players_filter=getattr(args, "players", None),
        match_seconds=getattr(args, "match_seconds", None),
        resume=not getattr(args, "no_resume", False),
        fresh=getattr(args, "fresh", False),
    )


def cmd_analyze(args: argparse.Namespace) -> None:
    from bomberman.experiments.analyze import analyze, analyze_realtime
    from bomberman.experiments.runner import RESULTS_DIR

    out_dir = Path(args.out or RESULTS_DIR)
    if getattr(args, "realtime", False):
        analyze_realtime(out_dir, stem=getattr(args, "file", None))
    else:
        analyze(out_dir)
        # Jeśli w katalogu są też pliki E_rt*.csv, przeanalizuj je automatycznie
        if any(out_dir.glob("E_rt*.csv")):
            analyze_realtime(out_dir, stem=getattr(args, "file", None))


def cmd_reproduce(args: argparse.Namespace) -> None:
    from bomberman.experiments.analyze import analyze
    from bomberman.experiments.runner import RESULTS_DIR, experiment_paths, run_experiment

    out = Path(args.out) if args.out else (RESULTS_DIR / "quick" if args.quick else RESULTS_DIR)
    scale = 0.1 if args.quick else 1.0
    t0 = time.perf_counter()
    for path in experiment_paths():
        run_experiment(path, workers=args.workers, scale=scale, out_dir=out)
    analyze(out)
    save_demo_replays(out / "replays")
    print(f"Gotowe w {(time.perf_counter() - t0) / 60:.1f} min. Wyniki: {out}")


def save_demo_replays(directory: Path) -> None:
    from bomberman.engine.serialize import save_replay
    from bomberman.match import record_game

    for p1, p2, seed, physics in DEMO_REPLAYS:
        cfg = load_config().with_physics(physics)
        replay = record_game(cfg, [p1, p2], seed)
        name = f"{p1}_vs_{p2}_seed{seed}{'_fizyka' if physics else ''}.json"
        save_replay(directory / name, replay["frames"], replay["meta"])
    print(f"Powtórki demonstracyjne: {directory}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m bomberman", description="Bomberman AI")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("play", help="gra botów w terminalu (podgląd ASCII)")
    p.add_argument("--p1", default="planner", choices=BOT_NAMES)
    p.add_argument("--p2", default="montecarlo", choices=BOT_NAMES)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--physics", action="store_true", help="włącza całą fizykę")
    p.add_argument("--kick", action="store_true")
    p.add_argument("--knockback", action="store_true")
    p.add_argument("--obstacles", action="store_true", help="ruchome przeszkody")
    p.add_argument("--delay", type=float, default=0.15, help="sekundy między tickami (0 = bez animacji)")
    p.add_argument("--quiet", action="store_true", help="pokazuje tylko wynik")
    p.add_argument("--stats", action="store_true",
                   help="gra bez animacji i wypisuje koszty decyzji (ms, ops, RSS)")
    p.add_argument("--save-replay", nargs="?", const="", default=None, metavar="PLIK",
                   help="zapisuje powtórkę dla Godota (domyślnie results/replays/...)")
    p.add_argument("--config", default=None, help="plik konfiguracji gry (domyślnie configs/default.json)")
    p.set_defaults(func=cmd_play)

    p = sub.add_parser("train", help="trening Pure AI PPO dla silnika realtime")
    p.add_argument("--config-json", default=str(PROJECT_ROOT / "configs" / "train_ppo_rt.json"), help="plik konfiguracji PPO")
    p.add_argument("--total-steps", type=int, default=None)
    p.add_argument("--envs-per-worker", type=int, default=None)
    p.add_argument("--run-id", default=None)
    p.add_argument("--device", default=None, choices=["auto", "cpu", "cuda"])
    p.add_argument("--seed", type=int, default=None)
    p.add_argument("--workers", type=int, default=None)
    p.add_argument("--resume", default=None, help="wznów checkpoint z tego samego katalogu biegu")
    p.set_defaults(func=cmd_train)

    p = sub.add_parser("serve", help="serwer WebSocket dla Godota")
    host_group = p.add_mutually_exclusive_group()
    host_group.add_argument("--host", default="127.0.0.1",
                            help="adres nasłuchu (domyślnie 127.0.0.1)")
    host_group.add_argument("--network", action="store_const", const="0.0.0.0", dest="host",
                            help="nasłuchuj na wszystkich interfejsach (niezabezpieczony dostęp sieciowy)")
    p.add_argument("--port", type=int, default=8765)
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("experiment", help="jeden eksperyment z configs/experiments/")
    p.add_argument("config", help="ścieżka do pliku JSON lub nazwa (np. E_rt_diag)")
    p.add_argument("--workers", type=int, default=None, help="liczba procesów (domyślnie wszystkie wątki CPU)")
    p.add_argument("--scale", type=float, default=1.0, help="mnożnik liczby gier (np. 0.1 do próby, 2.0 do 2x większej próby)")
    p.add_argument("--players", type=str, default=None,
                   help="liczba graczy w eksperymencie realtime, np. '2', '3', '4' lub '2,3,4'")
    p.add_argument("--match-seconds", type=float, default=None,
                   help="maksymalny czas trwania jednej rozgrywki w sekundach (np. 90, 120, 180)")
    p.add_argument("--no-resume", action="store_true",
                   help="nie wznawiaj z istniejącego pliku CSV (utwórz osobny plik lub nadpisz)")
    p.add_argument("--fresh", action="store_true",
                   help="zawsze twórz nowy plik z unikalnym znacznikiem czasu (nie dopisuj do poprzedniego)")
    p.add_argument("--out", default=None, help="katalog wyników (domyślnie results/)")
    p.set_defaults(func=cmd_experiment)

    p = sub.add_parser("analyze", help="wykresy, summary.json i tables.md z plików CSV")
    p.add_argument("--out", default=None)
    p.add_argument("--realtime", action="store_true", help="analizuj wyłącznie eksperymenty realtime (E_rt*.csv)")
    p.add_argument("--file", default=None, help="konkretny plik/prefiks eksperymentu realtime (np. E_rt_diag_p2_t90s)")
    p.set_defaults(func=cmd_analyze)

    p = sub.add_parser("reproduce", help="wszystkie eksperymenty (E1, E1_obs, E2, E2_obs, E4, E5) i analiza jednym poleceniem")
    p.add_argument("--quick", action="store_true", help="10%% gier, wyniki w results/quick/")
    p.add_argument("--workers", type=int, default=None)
    p.add_argument("--out", default=None)
    p.set_defaults(func=cmd_reproduce)
    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    try:
        args.func(args)
    except FileNotFoundError as exc:
        missing = exc.filename or str(exc)
        print(f"Błąd: nie znaleziono pliku: {missing}", file=sys.stderr)
        raise SystemExit(1) from None
    except IsADirectoryError as exc:
        target = exc.filename or str(exc)
        print(f"Błąd: oczekiwano pliku, podano katalog: {target}", file=sys.stderr)
        raise SystemExit(1) from None


if __name__ == "__main__":
    sys.exit(main())
