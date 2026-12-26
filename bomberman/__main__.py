"""Wiersz poleceń: python -m bomberman {play,serve,train,experiment,analyze,reproduce}."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from bomberman.ai.registry import BOT_NAMES
from bomberman.config import load_config

DEMO_REPLAYS = [
    ("planner", "montecarlo", 3, True),
    ("planner", "montecarlo", 7, False),
    ("montecarlo", "randomsafe", 8, True),
    ("planner", "randomsafe", 14, True),
    ("planner", "randomsafe", 25, False),
    ("qlearner", "randomsafe", 11, False),
]


def _physics_flags(args: argparse.Namespace) -> dict[str, bool]:
    no_obs = getattr(args, "no_obstacles", False)
    return {
        "kick": bool(args.physics or getattr(args, "kick", False)),
        "knockback": bool(args.physics or getattr(args, "knockback", False)),
        "moving_obstacles": bool((args.physics or getattr(args, "obstacles", False)) and not no_obs),
    }


def cmd_play(args: argparse.Namespace) -> None:
    from bomberman.ai.telemetry import enrich_wall_ms
    from bomberman.engine.ascii_view import render
    from bomberman.engine.board import new_game
    from bomberman.engine.rules import step
    from bomberman.engine.serialize import save_replay, state_to_dict
    from bomberman.experiments.metrics import play_measured
    from bomberman.match import debug_payload, labels_for, make_bots

    cfg = load_config(args.config).with_physics(_physics_flags(args))
    names = [args.p1, args.p2]
    labels = labels_for(names)

    if args.stats:
        bots = make_bots(names, cfg, args.seed)
        state, stats = play_measured(cfg, bots, args.seed)
        winner = "remis" if state.winner == -1 else f"wygrywa {'AB'[state.winner]} ({labels[state.winner]})"
        print(f"Koniec po {state.tick} tickach: {winner}")
        for pid, st in enumerate(stats):
            tot = st.totals()
            print(f"  {labels[pid]} [{st.family or '?'}]: "
                  f"decyzja śr. {tot['wall_ms_mean']:.3f} ms, "
                  f"ops śr. {tot['ops_mean']:.1f} (suma {tot['ops_sum']}), "
                  f"RSS śr. {tot['rss_kb_mean']:.0f} KiB")
        return

    bots = make_bots(names, cfg, args.seed)
    state = new_game(cfg, args.seed)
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
    winner = "remis" if state.winner == -1 else f"wygrywa {'AB'[state.winner]} ({labels[state.winner]})"
    print(f"Koniec po {state.tick} tickach: {winner}")
    if args.save_replay is not None:
        frames.append(state_to_dict(state, events, debug_payload(state, cfg, []), labels))
        path = Path(args.save_replay) if args.save_replay else (
            Path("results/replays") / f"{args.p1}_vs_{args.p2}_seed{args.seed}"
            f"{'_fizyka' if cfg.physics.enabled else ''}.json")
        meta = {"p1": labels[0], "p2": labels[1], "bots": names, "seed": args.seed, "winner": state.winner,
                "ticks": state.tick, "config": cfg.to_dict()}
        save_replay(path, frames, meta)
        print(f"Powtórka zapisana: {path}")


def cmd_train(args: argparse.Namespace) -> None:
    if getattr(args, "realtime", False):
        if getattr(args, "ppo", False):
            from bomberman.realtime.train_ppo import config_from_args, train_ppo
            if args.workers <= 1:      # 1 = wartość domyślna dla Q-learningu; PPO bierze ją z pliku JSON
                args.workers = None
            res = train_ppo(config_from_args(args))
            print(f"Koniec: {res['status']}, krok {res['steps']}, rekord {res['best_val_score']}, {res['run_dir']}")
            return
        if getattr(args, "master", False):
            import os
            from bomberman.realtime.train_master import MasterRealtimeTrainer
            workers = args.workers if args.workers > 1 else max(1, min(12, (os.cpu_count() or 4) - 6))
            skip: bool | None = None
            if getattr(args, "skip_bootcamp", False):
                skip = True
            elif getattr(args, "no_skip_bootcamp", False):
                skip = False
            trainer = MasterRealtimeTrainer(
                num_workers=workers,
                learner_threads=getattr(args, "threads", 3),
                sparring_ratio=getattr(args, "sparring_ratio", 0.20),
                device=getattr(args, "device", "auto"),
                fresh=bool(getattr(args, "fresh", False)),
                lr=getattr(args, "lr", 3e-4),
                lr_end=getattr(args, "lr_end", None),
                gamma=getattr(args, "gamma", 0.996),
                n_step=getattr(args, "n_step", 3),
                tau=getattr(args, "tau", 0.0015),
                batch_size=getattr(args, "batch_size", 512),
                buffer_capacity=getattr(args, "buffer", 80_000),
                train_steps_per_episode=getattr(args, "train_steps", 12),
                publish_every=getattr(args, "publish_every", 120),
                learner_burst=getattr(args, "burst", 16),
                skip_bootcamp=skip,
                loadout_prob=getattr(args, "loadout_prob", 0.25),
                loadouts_from_progress=getattr(args, "loadouts_from", 0.40),
                shaping_scale=getattr(args, "shaping_scale", 1.0),
                use_pfsp=bool(getattr(args, "pfsp", True)),
            )
            trainer.train_master(
                total_episodes=args.episodes,
                eval_interval=getattr(args, "eval_interval", 500),
                base_seed=args.seed,
            )
            return

        from bomberman.realtime.train_rt import RealtimeTrainer
        threads = getattr(args, "threads", 3)
        trainer = RealtimeTrainer(batch_size=64, threads=threads, train_freq=4, n_step=3)
        total_ep = args.episodes
        p0 = max(10, int(total_ep * 0.125))
        p1 = max(20, int(total_ep * 0.25))
        p2 = max(20, int(total_ep * 0.3125))
        p3 = max(10, total_ep - p0 - p1 - p2)
        print(f"Trening Realtime Pure AI (Deep RL): {total_ep} epizodów (P0={p0}, P1={p1}, P2={p2}, P3={p3})")
        res = trainer.train_curriculum(
            episodes_phase0=p0, episodes_phase1=p1,
            episodes_phase2=p2, episodes_phase3=p3,
            base_seed=args.seed,
        )
        print("Trening Realtime Pure AI zakończony pomyślnie!")
        print(f"  Czas: {res['wall_seconds']}s, Energia: {res['energy_wh']} Wh")
        print(f"  Zapisano wagi do: {res['target_npz']}")
        return

    from bomberman.ai.q_table import DEFAULT_PHYSICS_TABLE_PATH, DEFAULT_TABLE_PATH
    from bomberman.ai.train import train_q

    phys_flags = _physics_flags(args)
    phys_enabled = any(phys_flags.values())
    default_out = DEFAULT_PHYSICS_TABLE_PATH if phys_enabled else DEFAULT_TABLE_PATH
    out = Path(args.out) if args.out else default_out
    print(f"Trening Q-learning: {args.episodes} epizodów, workers={args.workers}, "
          f"opponent={args.opponent}, physics={phys_flags if phys_enabled else False}, out={out}")
    meta = train_q(
        episodes=args.episodes, seed=args.seed,
        physics=phys_flags if phys_enabled else False,
        out_path=out, eval_games=args.eval_games, workers=args.workers,
        opponent=args.opponent, resume=args.resume,
        max_ticks=args.max_ticks,
    )
    ev = meta.get("final_eval") or {}
    print(f"Gotowe: stany={meta['n_states']}, czas={meta['wall_seconds']} s, "
          f"peak RSS={meta['peak_rss_mb']} MB, bomby={meta.get('train_bombs', '?')}, "
          f"kopnięcia={meta.get('train_kicks', 0)}")
    print(f"  koszt: cpu≈{meta.get('cpu_seconds_est')} s-rdzeni, "
          f"energia≈{meta.get('energy_wh_est')} Wh (P={meta.get('assumed_cpu_watts')} W), "
          f"pure_policy={meta.get('pure_policy')}")
    rs = ev.get("vs_randomsafe", {})
    pl = ev.get("vs_planner", {})
    mc = ev.get("vs_montecarlo", {})
    if rs:
        print(f"  eval vs RandomSafe: WR={rs.get('win_rate')} draw={rs.get('draw_rate')} "
              f"bomb_rate={rs.get('bomb_rate')} kicks/g={rs.get('kicks_per_game', 0)} self-kill={rs.get('self_kill_rate')}")
    if pl:
        print(f"  eval vs Planner:    WR={pl.get('win_rate')} draw={pl.get('draw_rate')} "
              f"loss={pl.get('loss_rate')} bomb_rate={pl.get('bomb_rate')} kicks/g={pl.get('kicks_per_game', 0)} self-kill={pl.get('self_kill_rate')}")
    if mc:
        print(f"  eval vs MonteCarlo: WR={mc.get('win_rate')} draw={mc.get('draw_rate')} "
              f"loss={mc.get('loss_rate')} bomb_rate={mc.get('bomb_rate')} kicks/g={mc.get('kicks_per_game', 0)} self-kill={mc.get('self_kill_rate')}")
    print("  (eval = czysta Q, bez BFS; WR vs RandomSafe myli przy bomb_rate≈0 — docs/qlearning.md)")
    print(f"Tablica: {meta['table_path']}")
    print(f"Meta treningu: {meta['meta_path']}")
    print("Ledger kosztów: results/ai_cost_ledger.json")


def cmd_serve(args: argparse.Namespace) -> None:
    from bomberman.server import main as serve_main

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

    p = sub.add_parser("train", help="trening bota Q-learning (zapis tablicy + kosztów)")
    p.add_argument("--realtime", action="store_true", help="trening bota Pure AI w trybie czasu rzeczywistego (60Hz Dueling DQN)")
    p.add_argument("--ppo", action="store_true", help="trening Pure AI V2: Recurrent Maskable PPO (ResNet-lite + GRU)")
    p.add_argument("--config-json", default="configs/train_ppo_rt.json", help="PPO: plik konfiguracji JSON")
    p.add_argument("--total-steps", type=int, default=None, help="PPO: łączna liczba kroków (decyzji)")
    p.add_argument("--envs-per-worker", type=int, default=None, help="PPO: gry na proces")
    p.add_argument("--bc-steps", type=int, default=None, help="PPO: kroki demonstracji BC (0 = bez warm-startu)")
    p.add_argument("--run-id", default=None, help="PPO: nazwa katalogu w models/rt_pure_ai/runs/")
    p.add_argument("--master", action="store_true", help="zaawansowany wieloprocesowy trening Master Realtime z PER i ligą AlphaStar")
    p.add_argument("--fresh", action="store_true",
                   help="Pure AI master: archiwizuj stare wagi/ligę i trenuj od zera (nie wznawiaj pasywnego .pt)")
    p.add_argument("--device", default="auto", choices=["auto", "cpu", "cuda"],
                   help="Pure AI master: urządzenie learnerа (auto=CUDA jeśli jest; workery zawsze CPU)")
    p.add_argument("--train-steps", type=int, default=12, help="SGD na epizod (master)")
    p.add_argument("--batch-size", type=int, default=512, help="batch Learnera (master; 512 = bezpieczny punkt na RTX 5060 8GB)")
    p.add_argument("--burst", type=int, default=16,
                   help="epizody zebrane przed paczką SGD (SGD/ep bez zmian)")
    p.add_argument("--buffer", type=int, default=80_000, help="pojemność PER (master)")
    p.add_argument("--lr", type=float, default=3e-4, help="learning rate (master)")
    p.add_argument("--lr-end", type=float, default=None, help="końcowe LR z linear decay (master)")
    p.add_argument("--n-step", type=int, default=3, help="n-step returns (master)")
    p.add_argument("--gamma", type=float, default=0.996, help="discount; półokres ~17 s przy decyzji co 0,1 s")
    p.add_argument("--tau", type=float, default=0.0015, help="soft target update (master)")
    p.add_argument("--publish-every", type=int, default=120, help="co ile SGD publikować wagi do workerów")
    p.add_argument("--skip-bootcamp", action="store_true", help="pomiń bootcamp (resume B/C)")
    p.add_argument("--no-skip-bootcamp", action="store_true", help="wymuś bootcamp nawet przy resume")
    p.add_argument("--loadout-prob", type=float, default=0.25, help="P losowego loadoutu startowego")
    p.add_argument("--loadouts-from", type=float, default=0.40, help="progress od którego loadouty (0=od razu)")
    p.add_argument("--shaping-scale", type=float, default=1.0, help="(master) bez efektu, zostaje dla zgodności starych komend")
    p.add_argument("--pfsp", action=argparse.BooleanOptionalAction, default=True,
                   help="PFSP wg częstości porażek (domyślnie włączone; --no-pfsp wyłącza)")
    p.add_argument("--eval-interval", type=int, default=500, help="co ile epizodów ewaluacja na heldout set")
    p.add_argument("--sparring-ratio", type=float, default=0.20, help="udział gier sparingowych vs boty klasyczne w trakcie self-play (0.0 = 100%% self-play)")
    p.add_argument("--threads", type=int, default=2, help="wątki PyTorch Learnera (przy CUDA: 1–2; workery mają własne procesy)")
    p.add_argument("--episodes", type=int, default=3000)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--physics", action="store_true", help="włącza fizykę (domyślnie wszystko lub z --no-obstacles)")
    p.add_argument("--kick", action="store_true", help="włącza kopanie bomb")
    p.add_argument("--knockback", action="store_true", help="włącza odrzut po wybuchu")
    p.add_argument("--obstacles", action="store_true", help="włącza ruchome przeszkody")
    p.add_argument("--no-obstacles", action="store_true", help="wyłącza ruchome przeszkody przy --physics")
    p.add_argument("--max-ticks", type=int, default=None, help="limit ticków w epizodzie treningowym")
    p.add_argument("--eval-games", type=int, default=80)
    p.add_argument("--workers", type=int, default=1,
                   help="liczba procesów treningu (scalanie tablic Q)")
    p.add_argument("--opponent", default="montecarlo",
                   choices=["montecarlo", "aggressive", "curriculum", "randomsafe", "random", "planner", "self"],
                   help="montecarlo = trening vs MonteCarlo + self-play (bez random/planner; domyślne)")
    p.add_argument("--resume", default=None,
                   help="kontynuuj od istniejącej tablicy JSON (Q-learning) albo latest.pt (PPO)")
    p.add_argument("--out", default=None, help="ścieżka tablicy JSON (domyślnie ai/models/q_pure*.json)")
    p.set_defaults(func=cmd_train)

    p = sub.add_parser("serve", help="serwer WebSocket dla Godota")
    p.add_argument("--host", default="0.0.0.0")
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

    p = sub.add_parser("reproduce", help="wszystkie eksperymenty (E1, E2, E4-E6) i analiza jednym poleceniem")
    p.add_argument("--quick", action="store_true", help="10%% gier, wyniki w results/quick/")
    p.add_argument("--workers", type=int, default=None)
    p.add_argument("--out", default=None)
    p.set_defaults(func=cmd_reproduce)
    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    sys.exit(main())
