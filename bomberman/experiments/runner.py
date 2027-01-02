"""Uruchamianie eksperymentów z plików `configs/experiments/*.json`.

- Gra nr i używa ziarna `seed + i`, więc każda para botów gra na tych samych planszach.
- `games_for` (para -> liczba gier) zmniejsza liczbę gier dla najdroższych par.
- W grach o nieparzystym numerze boty zamieniają się narożnikami.
- Gry są rozgrywane równolegle (`multiprocessing.Pool`), wynik nie zależy od liczby procesów.
- Wynik: `results/<nazwa>.csv`, jeden wiersz na (grę, gracza) albo (sytuację, bota) w E5.
"""

from __future__ import annotations

import csv
import hashlib
from dataclasses import replace
import itertools
import json
import math
import multiprocessing
import os
import random
import sys
import time
from pathlib import Path
from typing import Any

from bomberman.ai.registry import FAMILIES, LABELS, make_bot
from bomberman.config import PROJECT_ROOT, GameConfig, load_config
from bomberman.experiments.metrics import play_measured, play_realtime_measured, result_for
from bomberman.experiments.scenarios import is_escapable, make_scenario, run_escape

RESULTS_DIR = PROJECT_ROOT / "results"
EXPERIMENTS_DIR = PROJECT_ROOT / "configs" / "experiments"


def _validate_positive_finite(name: str, value: Any) -> None:
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value) or value <= 0):
        raise ValueError(f"{name} musi być dodatnią liczbą skończoną.")


def _write_json_atomically(path: Path, data: dict[str, Any]) -> None:
    tmp_path = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    os.replace(tmp_path, path)


MATCH_COLUMNS = [
    "experiment", "variant", "matchup", "game_id", "seed", "seat", "bot", "opponent", "result", "ticks",
    "suicides", "self_kill", "died", "death_physics", "escape_episodes", "escape_success",
    "escapable_episodes", "escapable_success", "escape_ticks_sum",
    "decision_ms_mean", "decision_ms_max", "decision_ms_sum",
    "cpu_ms_mean", "cpu_ms_sum",
    "ops_mean", "ops_sum", "rss_kb_mean", "rss_kb_max", "family",
    "kicks", "bombs_placed",
]
ESCAPE_COLUMNS = ["experiment", "variant", "scenario", "seed", "bot", "escapable", "success", "ticks"]
REALTIME_COLUMNS = [
    "experiment", "task_id", "n_players", "lineup", "game_id", "seed",
    "board_size", "box_density", "floor", "powerups_enabled", "powerup_rate",
    "bomb_timer", "bomb_radius", "configured_bomb_radius", "match_limit_s",
    "seat", "bot", "opponents", "result", "placement",
    "match_duration_s", "survival_time_s", "ticks",
    "died", "self_kill", "killed_by",
    "bombs_placed", "boxes_destroyed", "kicks", "throws",
    "powerups_picked", "powerups_bomb_up", "powerups_fire_up", "powerups_speed_up",
    "powerups_kick", "powerups_throw",
    "decisions", "decision_ms_mean", "decision_ms_max", "decision_ms_sum",
    "cpu_ms_mean", "cpu_ms_sum",
    "ops_mean", "ops_sum", "rss_kb_mean", "rss_kb_max", "family",
]


def _spec(bot: str | dict[str, Any]) -> dict[str, Any]:
    spec = {"name": bot} if isinstance(bot, str) else dict(bot)
    spec.setdefault("params", {})
    spec.setdefault("label", LABELS.get(spec["name"], spec["name"]))
    return spec


def _game_config(physics: bool | dict[str, bool], max_ticks: int | None = None) -> GameConfig:
    cfg = load_config().with_physics(physics)
    if max_ticks is not None:
        cfg = replace(cfg, max_ticks=int(max_ticks))
    return cfg


def _bot(spec: dict[str, Any], cfg: GameConfig, seed: int):
    return make_bot(spec["name"], cfg, seed, **spec["params"])


# --- zadania dla procesów ---

def _match_task(task: dict[str, Any]) -> list[dict[str, Any]]:
    cfg = _game_config(task["physics"], task.get("max_ticks"))
    seed = task["seed"]
    specs = task["seats"]
    n_players = len(specs)
    bots = [_bot(s, cfg, seed * max(2, n_players) + seat + 1) for seat, s in enumerate(specs)]
    state, stats = play_measured(cfg, bots, seed, keep_traces=False)
    rows = []
    for seat in range(n_players):
        opp = specs[1 - seat]["label"] if n_players == 2 else " + ".join(
            specs[j]["label"] for j in range(n_players) if j != seat
        )
        row = {
            "experiment": task["experiment"], "variant": task["variant"], "matchup": task["matchup"],
            "game_id": task["game_id"], "seed": seed, "seat": seat,
            "bot": specs[seat]["label"], "opponent": opp,
            "result": result_for(state, seat), "ticks": state.tick,
        }
        row.update(stats[seat].row())
        rows.append(row)
    return rows


def _escape_task(task: dict[str, Any]) -> list[dict[str, Any]]:
    cfg = _game_config(task["physics"])
    state = make_scenario(cfg, task["seed"])
    escapable = is_escapable(state, cfg)
    rows = []
    for i, spec in enumerate(task["bots"]):
        success, ticks = run_escape(state, _bot(spec, cfg, task["seed"] * 10 + i), cfg)
        rows.append({
            "experiment": task["experiment"], "variant": task["variant"], "scenario": task["scenario"],
            "seed": task["seed"], "bot": spec["label"], "escapable": int(escapable),
            "success": int(success), "ticks": ticks,
        })
    return rows


def _realtime_task(task: dict[str, Any]) -> list[dict[str, Any]]:
    from bomberman.realtime.config import POWERUP_KEYS, load_realtime_config, starting_bomb_radius
    from bomberman.realtime.serialize import logical_tick

    bsize = int(task["board_size"])
    box_density = float(task["box_density"])
    bomb_timer = int(task["bomb_timer"])
    bomb_radius = int(task["bomb_radius"])
    floor = str(task["floor"])
    pu_enabled = bool(task["powerups_enabled"])
    pu_rate = float(task["powerup_rate"])
    match_seconds = float(task["match_seconds"])
    seed = int(task["seed"])
    specs = task["seats"]
    n_players = len(specs)

    overrides = {
        "width": bsize,
        "height": bsize,
        "box_density": box_density,
        "bomb_timer": bomb_timer,
        "bomb_radius": bomb_radius,
        "floor": floor,
        "match_seconds": match_seconds,
        "powerups": {
            "enabled": pu_enabled,
            "rate": pu_rate,
            "kinds": list(POWERUP_KEYS),
        },
        "physics": {
            "kick": False,
            "knockback": False,
            "moving_obstacles": False,
        },
    }
    rt_cfg = load_realtime_config().with_match_overrides(overrides)
    effective_bomb_radius = starting_bomb_radius(rt_cfg)
    bots = [_bot(s, rt_cfg.game, seed * 8 + seat + 1) for seat, s in enumerate(specs)]
    game, stats = play_realtime_measured(rt_cfg, bots, seed)

    ticks = logical_tick(game)
    duration_s = round(game.state.time, 3)
    rows: list[dict[str, Any]] = []
    for seat in range(n_players):
        opps = " + ".join(specs[j]["label"] for j in range(n_players) if j != seat)
        row = {
            "experiment": task["experiment"],
            "task_id": task["task_id"],
            "n_players": n_players,
            "lineup": task["lineup"],
            "game_id": task["game_id"],
            "seed": seed,
            "board_size": bsize,
            "box_density": box_density,
            "floor": floor,
            "powerups_enabled": int(pu_enabled),
            "powerup_rate": pu_rate,
            "bomb_timer": bomb_timer,
            "bomb_radius": effective_bomb_radius,
            "configured_bomb_radius": bomb_radius,
            "match_limit_s": match_seconds,
            "seat": seat,
            "bot": specs[seat]["label"],
            "opponents": opps,
            "result": result_for(game.state, seat, placement=stats[seat].placement),
            "match_duration_s": duration_s,
            "ticks": ticks,
        }
        row.update(stats[seat].row())
        if not row.get("family"):
            row["family"] = FAMILIES.get(specs[seat]["name"], "")
        rows.append(row)
    return rows


def _init_worker() -> None:
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[var] = "1"


def _mp_context():
    methods = multiprocessing.get_all_start_methods()
    if "forkserver" in methods:
        return multiprocessing.get_context("forkserver")
    return multiprocessing.get_context()


def _run_task(task: dict[str, Any]) -> list[dict[str, Any]]:
    kind = task["kind"]
    if kind == "escape":
        return _escape_task(task)
    if kind == "realtime":
        return _realtime_task(task)
    return _match_task(task)


# --- budowanie zadań z konfiguracji ---

def _default_realtime_lineups(bots_cfg: list[Any]) -> list[list[dict[str, Any]]]:
    """Generuje 7 zróżnicowanych składów (każdy z każdym) dla 3 botów (2, 3 i 4 graczy)."""
    specs = [_spec(b) for b in bots_cfg]
    lineups: list[list[dict[str, Any]]] = []
    # 2 graczy: wszystkie unikalne pary (3 pary dla 3 botów)
    for a, b in itertools.combinations(specs, 2):
        lineups.append([a, b])
    # 3 graczy: wszystkie trójki bez powtórzeń (1 trójka dla 3 botów)
    if len(specs) >= 3:
        for trio in itertools.combinations(specs, 3):
            lineups.append(list(trio))
    # 4 graczy: wszystkie składy 2+1+1 zawierające każdego z 3 botów (3 składy dla 3 botów)
    if len(specs) == 3:
        for i, dup_spec in enumerate(specs):
            others = [specs[j] for j in range(3) if j != i]
            lineups.append([dup_spec, dup_spec, others[0], others[1]])
    elif len(specs) >= 4:
        for quad in itertools.combinations(specs, 4):
            lineups.append(list(quad))
    return lineups


def _parse_players_filter(players_filter: str | list[int] | set[int] | None) -> set[int] | None:
    if players_filter is None:
        return None
    if isinstance(players_filter, str):
        parts = [p.strip() for p in players_filter.replace(";", ",").split(",") if p.strip()]
        if not parts:
            return None
        out = {int(p) for p in parts}
    else:
        out = {int(p) for p in players_filter}
    invalid = out - {2, 3, 4}
    if invalid:
        raise ValueError(f"Dozwolona liczba graczy to 2, 3 lub 4 (podano: {sorted(invalid)}).")
    return out


def _build_realtime_grid_tasks(
    config: dict[str, Any],
    scale: float = 1.0,
    players_filter: str | list[int] | set[int] | None = None,
    match_seconds_override: float | None = None,
) -> list[dict[str, Any]]:
    name = config["name"]
    base_seed = int(config.get("seed", 50000))
    match_seconds = float(
        match_seconds_override
        if match_seconds_override is not None
        else config.get("match_seconds", 180.0)
    )
    _validate_positive_finite("match_seconds", match_seconds)
    allowed_players = _parse_players_filter(players_filter or config.get("players_filter"))

    if "lineups" in config:
        raw_lineups = [[_spec(b) for b in lup] for lup in config["lineups"]]
    else:
        bots_cfg = config.get(
            "bots",
            [
                "randomsafe",
                "planner",
                {"name": "montecarlo", "params": {"rollouts": 30, "depth": 8}},
            ],
        )
        raw_lineups = _default_realtime_lineups(bots_cfg)

    lineups = [
        lup for lup in raw_lineups
        if allowed_players is None or len(lup) in allowed_players
    ]

    floors: list[str] = [str(f) for f in config.get("floors", ["grass", "ice", "sand", "mixed"])]
    powerup_rates_raw: list[float] = [
        round(float(r), 2)
        for r in config.get(
            "powerup_rates",
            [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0],
        )
    ]
    bomb_timers: list[int] = [int(t) for t in config.get("bomb_timers", [3, 4, 5])]
    bomb_radii: list[int] = [int(r) for r in config.get("bomb_radii", [1, 2])]
    box_densities: list[float] = [
        round(float(d), 2)
        for d in config.get("box_densities", [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7])
    ]
    board_sizes: list[int] = [int(s) for s in config.get("board_sizes", [7, 9, 11, 13, 15])]
    size_weights_cfg: dict[str, int] = {
        str(k): int(v)
        for k, v in config.get(
            "board_size_weights",
            {"7": 1, "9": 2, "11": 4, "13": 2, "15": 1},
        ).items()
    }

    rng = random.Random(base_seed)
    tasks: list[dict[str, Any]] = []
    lineup_occ: dict[str, int] = {}

    lim_tag = f"lim{match_seconds:g}s"
    for bsize in board_sizes:
        base_w = size_weights_cfg.get(str(bsize), 1)
        exact_rep = base_w * scale
        n_rep = max(1, round(exact_rep)) if exact_rep >= 1.0 else 1
        frac_keep = exact_rep if exact_rep < 1.0 else 1.0
        size_tasks: list[dict[str, Any]] = []

        for lup in lineups:
            n_p = len(lup)
            lineup_label = " vs ".join(s["label"] for s in lup)
            lup_tasks: list[dict[str, Any]] = []
            for floor in floors:
                for pu_rate in powerup_rates_raw:
                    pu_enabled = pu_rate > 0.0
                    eff_rate = pu_rate if pu_enabled else 0.0
                    for b_timer in bomb_timers:
                        for b_radius in bomb_radii:
                            if b_radius >= b_timer:
                                continue
                            for density in box_densities:
                                for g_idx in range(n_rep):
                                    occ = lineup_occ.get(lineup_label, 0)
                                    lineup_occ[lineup_label] = occ + 1
                                    shift = occ % n_p
                                    seats = lup[shift:] + lup[:shift]
                                    pu_tag = f"pu{int(round(eff_rate * 100))}" if pu_enabled else "pu0"
                                    d_tag = f"d{int(round(density * 100))}"
                                    task_id = (
                                        f"{n_p}p|{lineup_label}|{bsize}x{bsize}|{floor}|"
                                        f"{pu_tag}|t{b_timer}r{b_radius}|{d_tag}|{lim_tag}|g{g_idx}"
                                    )
                                    combo_hash = (
                                        bsize * 1_000_003
                                        + int(round(density * 100)) * 97_103
                                        + b_timer * 19_997
                                        + b_radius * 7_919
                                        + int(round(eff_rate * 100)) * 1_237
                                        + floors.index(floor) * 313
                                        + g_idx * 37
                                    )
                                    seed = base_seed + (combo_hash % 9_000_000) + g_idx
                                    lup_tasks.append({
                                        "kind": "realtime",
                                        "experiment": name,
                                        "task_id": task_id,
                                        "n_players": n_p,
                                        "lineup": lineup_label,
                                        "game_id": g_idx,
                                        "seed": seed,
                                        "board_size": bsize,
                                        "box_density": density,
                                        "floor": floor,
                                        "powerups_enabled": pu_enabled,
                                        "powerup_rate": eff_rate,
                                        "bomb_timer": b_timer,
                                        "bomb_radius": b_radius,
                                        "match_seconds": match_seconds,
                                        "seats": seats,
                                    })
            if frac_keep < 1.0 and lup_tasks:
                target_n = max(1, round(len(lup_tasks) * frac_keep))
                if target_n < len(lup_tasks):
                    idxs = list(range(len(lup_tasks)))
                    rng.shuffle(idxs)
                    chosen = sorted(idxs[:target_n])
                    lup_tasks = [lup_tasks[k] for k in chosen]
            size_tasks.extend(lup_tasks)
        tasks.extend(size_tasks)
    return tasks


def build_tasks(
    config: dict[str, Any],
    scale: float = 1.0,
    players_filter: str | list[int] | set[int] | None = None,
    match_seconds_override: float | None = None,
) -> list[dict[str, Any]]:
    _validate_positive_finite("scale", scale)
    if match_seconds_override is not None:
        _validate_positive_finite("match_seconds", match_seconds_override)
    name = config["name"]
    base_seed = int(config.get("seed", 0))
    kind = config.get("kind", "matches")
    if kind == "realtime_grid":
        return _build_realtime_grid_tasks(
            config,
            scale=scale,
            players_filter=players_filter,
            match_seconds_override=match_seconds_override,
        )
    if kind == "escape":
        n = max(1, round(config["scenarios"] * scale))
        bots = [_spec(b) for b in config["bots"]]
        tasks = []
        for v, variant in enumerate(config["variants"]):
            for i in range(n):
                tasks.append({"kind": "escape", "experiment": name, "variant": variant["variant"],
                              "physics": variant["physics"], "scenario": i, "seed": base_seed + v * 100000 + i,
                              "bots": bots})
        return tasks

    def n_games(label: str) -> int:
        return max(2, 2 * round(config.get("games_for", {}).get(label, config["games"]) * scale / 2))

    matchups = []
    if "round_robin" in config:
        specs = [_spec(b) for b in config["round_robin"]]
        for a, b in itertools.combinations(specs, 2):
            matchups.append({"variant": config.get("variant", ""), "p1": a, "p2": b})
    for m in config.get("matchups", []):
        matchups.append({"variant": m.get("variant", ""), "p1": _spec(m["p1"]), "p2": _spec(m["p2"]),
                         "physics": m.get("physics"), "max_ticks": m.get("max_ticks")})

    use_random_seeds = bool(config.get("random_seeds", False))
    max_n = max((n_games(f"{m['p1']['label']} vs {m['p2']['label']}") for m in matchups), default=0)
    if use_random_seeds:
        rng = random.Random(base_seed)
        seed_pool: list[int] = []
        seen: set[int] = set()
        while len(seed_pool) < max_n:
            s = rng.randint(1, 10_000_000)
            if s not in seen:
                seen.add(s)
                seed_pool.append(s)
    else:
        seed_pool = [base_seed + i for i in range(max_n)]

    default_max_ticks = config.get("max_ticks")
    tasks = []
    for m in matchups:
        physics = m.get("physics")
        if physics is None:
            physics = config.get("physics", False)
        max_ticks = m.get("max_ticks")
        if max_ticks is None:
            max_ticks = default_max_ticks
        label = f"{m['p1']['label']} vs {m['p2']['label']}"
        paired_seeds = bool(config.get("paired_seeds", False))
        for i in range(n_games(label)):
            seats = [m["p1"], m["p2"]] if i % 2 == 0 else [m["p2"], m["p1"]]
            seed_val = seed_pool[i // 2] if paired_seeds else seed_pool[i]
            task_dict: dict[str, Any] = {
                "kind": "match", "experiment": name, "variant": m["variant"], "matchup": label,
                "game_id": i, "seed": seed_val, "seats": seats, "physics": physics,
            }
            if max_ticks is not None:
                task_dict["max_ticks"] = int(max_ticks)
            tasks.append(task_dict)
    return tasks


def load_experiment(path: str | Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _csv_header_matches(csv_path: Path, expected_columns: list[str]) -> bool:
    """Sprawdza, czy istniejący plik CSV ma dokładnie oczekiwany schemat kolumn."""
    if not csv_path.exists() or csv_path.stat().st_size == 0:
        return True
    try:
        with open(csv_path, encoding="utf-8", newline="") as f:
            header = next(csv.reader(f), None)
        return header == expected_columns
    except Exception:
        return False


def _load_completed_task_ids(csv_path: Path) -> set[str]:
    """Odczytuje z istniejącego pliku CSV zbiór kompletnie zapisanych `task_id`."""
    if not csv_path.exists() or csv_path.stat().st_size == 0:
        return set()
    seats_by_task: dict[str, set[str]] = {}
    expected_by_task: dict[str, int] = {}
    try:
        with open(csv_path, encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            if not reader.fieldnames or "task_id" not in reader.fieldnames:
                return set()
            has_seat_meta = "n_players" in reader.fieldnames and "seat" in reader.fieldnames
            for row in reader:
                tid = row.get("task_id")
                if not tid:
                    continue
                if not has_seat_meta:
                    seats_by_task.setdefault(tid, set()).add("")
                    expected_by_task[tid] = 1
                    continue
                seat = row.get("seat")
                if seat is None or seat == "":
                    continue
                try:
                    n_p = int(row["n_players"])
                except (KeyError, TypeError, ValueError):
                    continue
                if n_p < 1:
                    continue
                seats_by_task.setdefault(tid, set()).add(seat)
                expected_by_task[tid] = n_p
    except Exception:
        return set()
    return {tid for tid, seats in seats_by_task.items() if len(seats) >= expected_by_task.get(tid, 1)}


def _resolve_output_stem(
    base_name: str,
    out_dir: Path,
    sig: dict[str, Any],
    resume: bool,
    fresh: bool,
) -> tuple[str, bool]:
    """Dobiera nazwę plików wyjściowych (`<stem>.csv`, `<stem>.meta.json`) i decyduje, czy dopisywać (append).

    - Jeśli `fresh=True`, a plik bazowy istnieje, tworzy nowy plik z sufiksem parametrowym lub czasowym.
    - Jeśli `resume=True`, a istnieje plik z identyczną sygnaturą parametrów (lub pasujący do kontynuacji),
      wznawia do niego zapis (`append=True`).
    - Jeśli w katalogu istnieje już plik bazowy, ale ma inną sygnaturę (np. inny `match_seconds` lub `scale`),
      automatycznie tworzy osobny plik z czytelnym sufiksem parametrów (np. `E_rt_diag_p2_t90s`),
      aby nie nadpisać ani nie pomieszać wcześniejszych wyników.
    """
    def _param_suffix() -> str:
        parts: list[str] = []
        pf = sig.get("players_filter")
        if pf:
            parts.append("p" + "".join(str(x) for x in sorted(pf)))
        ms = sig.get("match_seconds")
        if ms is not None:
            parts.append(f"t{int(round(float(ms)))}s")
        sc = sig.get("scale", 1.0)
        if sc != 1.0:
            parts.append(f"s{str(sc).replace('.', '_')}")
        return ("_" + "_".join(parts)) if parts else ""

    candidate_stems = [base_name]
    suff = _param_suffix()
    if suff:
        candidate_stems.insert(0, f"{base_name}{suff}")

    if fresh:
        stem = candidate_stems[0]
        csv_p = out_dir / f"{stem}.csv"
        if csv_p.exists():
            stamp = time.strftime("%Y%m%d_%H%M%S")
            stem = f"{stem}_{stamp}"
        return stem, False

    for stem in candidate_stems:
        csv_p = out_dir / f"{stem}.csv"
        meta_p = out_dir / f"{stem}.meta.json"
        if not csv_p.exists():
            return stem, False
        if not resume:
            continue
        if not _csv_header_matches(csv_p, REALTIME_COLUMNS):
            continue
        if meta_p.exists():
            try:
                old_meta = json.loads(meta_p.read_text(encoding="utf-8"))
                old_sig = old_meta.get("signature")
                if old_sig == sig:
                    return stem, True
            except Exception:
                pass
        else:
            continue

    # Jeśli żaden istniejący plik nie pasuje sygnaturą (lub resume=False przy kolizji), utwórz unikalną nazwę
    stem = candidate_stems[0]
    idx = 2
    while (out_dir / f"{stem}_run{idx}.csv").exists():
        idx += 1
    return f"{stem}_run{idx}", False


def run_experiment(
    path: str | Path,
    workers: int | None = None,
    scale: float = 1.0,
    out_dir: Path = RESULTS_DIR,
    players_filter: str | list[int] | set[int] | None = None,
    match_seconds: float | None = None,
    resume: bool = True,
    fresh: bool = False,
) -> Path:
    _validate_positive_finite("scale", scale)
    if match_seconds is not None:
        _validate_positive_finite("match_seconds", match_seconds)
    if workers is not None and (
        isinstance(workers, bool) or not isinstance(workers, int) or workers < 1
    ):
        raise ValueError("workers musi być dodatnią liczbą całkowitą.")
    config = load_experiment(path)
    kind = config.get("kind", "matches")
    workers = workers if workers is not None else max(1, (os.cpu_count() or 2))
    out_dir.mkdir(parents=True, exist_ok=True)

    tasks = build_tasks(
        config,
        scale=scale,
        players_filter=players_filter,
        match_seconds_override=match_seconds,
    )

    if kind == "realtime_grid":
        if not tasks:
            raise ValueError("Wygenerowano 0 zadań realtime_grid (zwiększ --scale albo sprawdź --players).")
        parsed_pf = sorted(_parse_players_filter(players_filter or config.get("players_filter")) or [2, 3, 4])
        eff_match_s = float(match_seconds if match_seconds is not None else config.get("match_seconds", 180.0))
        sig = {
            "kind": kind,
            "scale": scale,
            "players_filter": parsed_pf,
            "match_seconds": eff_match_s,
            "seed": int(config.get("seed", 50000)),
            "total_planned_tasks": len(tasks),
            "config_sha256": hashlib.sha256(
                json.dumps(config, sort_keys=True, ensure_ascii=False).encode("utf-8")
            ).hexdigest()[:16],
        }
        stem, is_append = _resolve_output_stem(config["name"], out_dir, sig, resume=resume, fresh=fresh)
        out = out_dir / f"{stem}.csv"
        meta_path = out_dir / f"{stem}.meta.json"

        completed_ids = _load_completed_task_ids(out) if is_append else set()
        pending_tasks = [t for t in tasks if t["task_id"] not in completed_ids]
        total_tasks = len(tasks)
        already_done = total_tasks - len(pending_tasks)

        print(
            f"[{stem}] {config.get('title', '')}\n"
            f"  Gracze: {parsed_pf} | Limit meczu: {eff_match_s:.0f} s | Procesy CPU: {workers}\n"
            f"  Zaplanowane gry: {total_tasks} | Już ukończone: {already_done} | Do wykonania: {len(pending_tasks)}\n"
            f"  Plik wyjściowy: {out}",
            flush=True,
        )

        t0 = time.perf_counter()
        prev_seconds = 0.0
        if is_append and meta_path.exists():
            try:
                prev_seconds = float(json.loads(meta_path.read_text(encoding="utf-8")).get("seconds", 0.0))
            except Exception:
                prev_seconds = 0.0

        def _save_meta(done_now: int, status: str) -> None:
            elapsed_now = prev_seconds + (time.perf_counter() - t0)
            meta_obj = {
                "config": config,
                "stem": stem,
                "signature": sig,
                "scale": scale,
                "players_filter": parsed_pf,
                "match_seconds": eff_match_s,
                "tasks": total_tasks,
                "completed_tasks": already_done + done_now,
                "status": status,
                "workers": workers,
                "seconds": round(elapsed_now, 1),
                "python": sys.version.split()[0],
                "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            _write_json_atomically(meta_path, meta_obj)

        if not pending_tasks:
            _save_meta(0, "completed")
            print(f"[{stem}] Wszystkie zadania ({total_tasks}) są już ukończone w {out}.", flush=True)
            return out

        order = sorted(range(len(pending_tasks)), key=lambda i: -_cost(pending_tasks[i]))
        ordered_tasks = [pending_tasks[i] for i in order]
        step = max(1, min(500, len(ordered_tasks) // 20))
        flush_every = 250
        flush_interval_s = 15.0
        last_flush_t = time.perf_counter()
        file_mode = "a" if (is_append and out.exists() and out.stat().st_size > 0) else "w"
        done_count = 0

        def _iter_rt_results():
            if workers == 1:
                _init_worker()
                for t in ordered_tasks:
                    yield _run_task(t)
            else:
                cs = 1 if len(ordered_tasks) <= workers * 8 else 2
                with _mp_context().Pool(workers, initializer=_init_worker) as pool:
                    yield from pool.imap_unordered(_run_task, ordered_tasks, chunksize=cs)

        _save_meta(0, "running")
        with open(out, file_mode, newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=REALTIME_COLUMNS)
            if file_mode == "w":
                writer.writeheader()
                f.flush()
            try:
                for done_count, result in enumerate(_iter_rt_results(), 1):
                    writer.writerows(result)
                    now_t = time.perf_counter()
                    if done_count % flush_every == 0 or (now_t - last_flush_t) >= flush_interval_s:
                        f.flush()
                        _save_meta(done_count, "running")
                        last_flush_t = now_t
                    if done_count % step == 0 or done_count == len(ordered_tasks):
                        el = time.perf_counter() - t0
                        rate = done_count / max(0.001, el)
                        rem = (len(ordered_tasks) - done_count) / max(0.001, rate)
                        print(
                            f"  {already_done + done_count}/{total_tasks} "
                            f"({100.0 * (already_done + done_count) / total_tasks:.1f}%) | "
                            f"upłynęło: {el:.0f} s | prędkość: {rate:.1f} gier/s | ETA: {rem / 60:.1f} min",
                            flush=True,
                        )
            except KeyboardInterrupt:
                f.flush()
                _save_meta(done_count, "interrupted")
                print(
                    f"\n[{stem}] Przerwano (Ctrl+C). Zapisano {already_done + done_count}/{total_tasks} gier w {out}.\n"
                    f"Aby wznowić dokładnie od tego miejsca, uruchom ponownie to samo polecenie.",
                    flush=True,
                )
                return out

            f.flush()

        _save_meta(done_count, "completed")
        total_elapsed = prev_seconds + (time.perf_counter() - t0)
        print(f"[{stem}] Zakończono i zapisano {out} ({total_elapsed:.1f} s)", flush=True)
        return out

    print(f"[{config['name']}] {config.get('title', '')}: {len(tasks)} zadań, procesy: {workers}", flush=True)
    t0 = time.perf_counter()
    rows: list[dict[str, Any]] = []
    step = max(1, len(tasks) // 10)
    # Najdroższe zadania (Monte Carlo z dużym K i D) idą jako pierwsze, żeby procesy kończyły równo.
    order = sorted(range(len(tasks)), key=lambda i: -_cost(tasks[i]))
    ordered_classic = [tasks[i] for i in order]
    if workers == 1:
        _init_worker()
        for done, task_item in enumerate(ordered_classic, 1):
            rows.extend(_run_task(task_item))
            if done % step == 0 or done == len(tasks):
                print(f"  {done}/{len(tasks)}  ({time.perf_counter() - t0:.0f} s)", flush=True)
    else:
        with _mp_context().Pool(workers, initializer=_init_worker) as pool:
            for done, result in enumerate(pool.imap_unordered(_run_task, ordered_classic), 1):
                rows.extend(result)
                if done % step == 0 or done == len(tasks):
                    print(f"  {done}/{len(tasks)}  ({time.perf_counter() - t0:.0f} s)", flush=True)

    out = out_dir / f"{config['name']}.csv"
    if kind == "escape":
        rows.sort(key=lambda r: (r["variant"], r["scenario"], r["bot"]))
        columns = ESCAPE_COLUMNS
    else:
        rows.sort(key=lambda r: (r["matchup"], r["variant"], r["game_id"], r["seat"]))
        columns = MATCH_COLUMNS
    with open(out, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    elapsed = time.perf_counter() - t0
    meta = {"config": config, "scale": scale, "tasks": len(tasks), "workers": workers,
            "seconds": round(elapsed, 1), "python": sys.version.split()[0]}
    _write_json_atomically(out_dir / f"{config['name']}.meta.json", meta)
    print(f"[{config['name']}] zapisano {out} ({elapsed:.0f} s)", flush=True)
    return out


def _cost(task: dict[str, Any]) -> float:
    specs = task.get("seats") or task.get("bots") or []
    cost = 1.0
    for s in specs:
        if s["name"] == "montecarlo":
            p = s["params"]
            cost += p.get("rollouts", 64) * p.get("depth", 8)
        elif s["name"] == "pure_ai":
            cost += 25.0
        elif s["name"] == "planner":
            cost += 15.0
    if task.get("physics"):
        cost *= 1.8
    if task.get("kind") == "realtime":
        bsize = int(task.get("board_size", 9))
        n_p = max(2, int(task.get("n_players", len(specs) or 2)))
        m_sec = max(1.0, float(task.get("match_seconds", 180.0)))
        cost *= ((bsize / 9.0) ** 1.3) * (n_p / 2.0) * (m_sec / 180.0)
    return cost


def experiment_paths(include_realtime: bool = False) -> list[Path]:
    paths = sorted(EXPERIMENTS_DIR.glob("*.json"))
    if not include_realtime:
        paths = [p for p in paths if not p.stem.startswith("E_rt")]
    return paths
