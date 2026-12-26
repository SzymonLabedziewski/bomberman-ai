"""Równoległe środowiska realtime dla treningu PPO oraz zbieranie demonstracji do Behavior Cloning.

Moduł celowo nie importuje PyTorcha: procesy potomne startują szybko i zajmują mało RAM.
Obserwacje wracają do procesu głównego przez pamięć współdzieloną. Dostęp jest naprzemienny
(polecenie przez Pipe -> zapis workera -> potwierdzenie), więc nie ma wyścigów.
"""

from __future__ import annotations

import multiprocessing as mp
import random
import traceback
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import numpy as np

from bomberman.ai.baselines import RandomSafeBot
from bomberman.ai.montecarlo_bot import MonteCarloBot
from bomberman.ai.planner_bot import PlannerBot
from bomberman.realtime.bots import BotDriver
from bomberman.realtime.config import RealtimeConfig, load_realtime_config
from bomberman.realtime.engine import DIR4, RtGame
from bomberman.realtime.nn_model import NumpyRecurrentPolicy
from bomberman.realtime.obs_rt import (
    CANONICAL_H,
    CANONICAL_W,
    NUM_ACTIONS,
    OBS_SCALAR_DIM,
    OBS_SPATIAL_CH,
    apply_action,
    compute_aux_threat_targets,
    extract_observation_v2,
)
from bomberman.realtime.rewards_rt import RewardConfig, RewardShaper

FLOORS = ("grass", "ice", "sand", "mixed")
TRAIN_SEED_MIN = 10_000_000      # ewaluacja używa ziaren < 10 mln, więc mapy testowe nie trafiają do treningu
TRAIN_SEED_MAX = 2_000_000_000
SELF_KILL_CUT_S = 2.5            # tyle sekund przed samobójstwem nauczyciela nie naśladujemy

# nazwa -> (kształt jednego agenta, typ)
_FIELDS: dict[str, tuple[tuple[int, ...], Any]] = {
    "sp": ((OBS_SPATIAL_CH, CANONICAL_H, CANONICAL_W), np.float32),
    "sc": ((OBS_SCALAR_DIM,), np.float32),
    "mask": ((NUM_ACTIONS,), np.bool_),
    "aux": ((2, CANONICAL_H, CANONICAL_W), np.float32),
    "act": ((), np.int64),
    "rew": ((), np.float32),
    "done": ((), np.bool_),
    "lab": ((), np.int64),       # akcja nauczyciela dla tej obserwacji; -1 = brak
}


@dataclass
class EnvContext:
    """Stan treningu widoczny dla środowisk; odświeżany raz na rollout."""

    progress: float = 0.0
    pfsp: dict[str, tuple[float, float]] = field(default_factory=dict)   # checkpoint -> (gry, nasze niewygrane)
    imitate: bool = False   # czy liczyć podpowiedzi Plannera


def pfsp_weight(games: float, losses: float) -> float:
    """PFSP: częściej gramy z tymi, z którymi przegrywamy. Prior 1/2 dla jeszcze niesprawdzonych."""
    loss_rate = (losses + 1.0) / (games + 2.0)
    return loss_rate ** 2 + 0.05


def sample_match_config(rng: random.Random, progress: float) -> RealtimeConfig:
    """Losowanie warunków gry. Z postępem rosną tylko czas meczu i udział dużych plansz.

    Wszystkie rozmiary i podłoża są od początku: w biegu v3, który zaczynał od 7x7 i 9x9, bot ginął na 13x13
    pięć razy częściej (na bombę) niż na małych planszach.
    """
    base = load_realtime_config()
    floor = rng.choice(FLOORS)
    if progress < 0.50:
        board = rng.choices((7, 9, 11, 13, 15), weights=(0.15, 0.30, 0.27, 0.18, 0.10), k=1)[0]
        match_s = rng.uniform(45.0, 75.0)
    else:
        board = rng.choices((7, 9, 11, 13, 15), weights=(0.12, 0.26, 0.26, 0.20, 0.16), k=1)[0]
        match_s = rng.uniform(60.0, 120.0)
    return replace(
        base,
        floor=floor,
        powerups=rng.random() < 0.85,
        powerup_rate=round(rng.uniform(0.25, 0.70), 2),
        match_seconds=match_s,
        game=replace(base.game, box_density=round(rng.uniform(0.15, 0.52), 2), width=board, height=board),
    )


def random_loadout(rng: random.Random, game: RtGame) -> None:
    """Losowe ulepszenia startowe: sieć widzi późną fazę gry bez czekania na nagrody."""
    cfg = game.cfg
    for p in game.state.players:
        st = p.stats
        if rng.random() < 0.6:
            st.max_bombs = min(cfg.max_bombs_cap, st.max_bombs + rng.randint(1, 3))
        if rng.random() < 0.6:
            st.radius = min(cfg.max_radius_cap, st.radius + rng.randint(1, 3))
        if rng.random() < 0.5:
            st.speed = min(cfg.max_speed, st.speed + cfg.speed_step * rng.randint(1, 3))
        if rng.random() < 0.5:
            st.can_kick = True
        if rng.random() < 0.5:
            st.can_throw = max(int(st.can_throw), rng.randint(1, 2))


def make_sparring_bot(kind: str, cfg: RealtimeConfig, seed: int) -> Any:
    if kind == "planner":
        return PlannerBot(cfg.game, seed=seed)
    if kind == "montecarlo":
        return MonteCarloBot(cfg.game, seed=seed, realtime=True)
    return RandomSafeBot(cfg.game, seed=seed)


class EnvSlot:
    """Jedna gra z automatycznym resetem.

    `mirror=True`: bieżąca sieć steruje obiema stronami i z obu zbieramy dane (świeży self-play, dwa razy
    więcej próbek z tej samej symulacji). W 1v1 obie strony kończą epizod w tym samym kroku.
    """

    def __init__(self, seed: int, frame_skip: int, league_dir: Path, reward_cfg: RewardConfig, mirror: bool) -> None:
        self.rng = random.Random(seed)
        self.np_rng = np.random.default_rng(seed)
        self.frame_skip = frame_skip
        self.league_dir = league_dir
        self.mirror = mirror
        self.n_agents = 2 if mirror else 1
        self.shaper = RewardShaper(reward_cfg)
        self.game: RtGame | None = None
        self.seats: list[int] = []
        self.drivers: list[BotDriver] = []
        self.policies: dict[int, tuple[NumpyRecurrentPolicy, np.ndarray]] = {}
        self.teachers: dict[int, BotDriver] = {}
        self.opp_kind = ""
        self.opp_ckpt = ""
        self.ep_len = 0
        self.ep_return = 0.0

    def _load_league_policy(self, ctx: EnvContext) -> tuple[NumpyRecurrentPolicy, str] | None:
        ckpts = sorted(self.league_dir.glob("ckpt_*.npz"))
        if not ckpts:
            return None
        weights = [pfsp_weight(*ctx.pfsp.get(c.name, (0.0, 0.0))) for c in ckpts]
        chosen = self.rng.choices(ckpts, weights=weights, k=1)[0]
        return NumpyRecurrentPolicy.load(chosen), chosen.name

    def reset(self, ctx: EnvContext) -> None:
        rng = self.rng
        seed = rng.randint(TRAIN_SEED_MIN, TRAIN_SEED_MAX)
        cfg = sample_match_config(rng, ctx.progress)
        n_pl = 2
        if not self.mirror and ctx.progress >= 0.50:
            n_pl = rng.choices((2, 3, 4), weights=(0.65, 0.20, 0.15), k=1)[0]
        self.game = game = RtGame(cfg, seed=seed, n_players=n_pl)
        if cfg.powerups and ctx.progress >= 0.10 and rng.random() < 0.25:
            random_loadout(rng, game)

        self.drivers = []
        self.policies = {}
        self.opp_ckpt = ""
        if self.mirror:
            self.seats = [0, 1]
            self.opp_kind = "self"
        else:
            seat = rng.randrange(n_pl)
            self.seats = [seat]
            early = ctx.progress < 0.15
            league_prob = 0.35 if early else 0.60
            bot_weights = (0.35, 0.30, 0.35) if early else (0.45, 0.45, 0.10)
            for pid in range(n_pl):
                if pid == seat:
                    continue
                league = self._load_league_policy(ctx) if rng.random() < league_prob else None
                if league is not None:
                    policy, name = league
                    self.policies[pid] = (policy, policy.zero_hidden())
                    self.opp_kind = "league"
                    self.opp_ckpt = name if n_pl == 2 else ""
                else:
                    kind = rng.choices(("planner", "montecarlo", "randomsafe"), weights=bot_weights, k=1)[0]
                    self.drivers.append(BotDriver(make_sparring_bot(kind, cfg, seed + pid + 1), pid, game,
                                                  seek_items=cfg.powerups, sync=True))
                    self.opp_kind = kind
            if n_pl > 2:
                self.opp_kind = "ffa"

        self.teachers = {}
        if ctx.imitate:
            for s in self.seats:
                self.teachers[s] = BotDriver(make_sparring_bot("planner", cfg, seed + 100 + s), s, game,
                                             seek_items=cfg.powerups, sync=True)
        self.shaper.reset(game, progress=ctx.progress)
        self.ep_len = 0
        self.ep_return = 0.0

    def labels(self, ctx: EnvContext) -> list[int]:
        """Co w bieżącym stanie zrobiłby Planner na każdym z naszych miejsc (-1 = brak podpowiedzi)."""
        assert self.game is not None
        if not ctx.imitate:
            return [-1] * len(self.seats)
        out = []
        for s in self.seats:
            drv = self.teachers.get(s)
            a = teacher_label(drv, self.game, s) if drv is not None else -1
            out.append(a if a >= 0 and self.game.legal_action_mask(s)[a] else -1)
        return out

    def step(self, actions: np.ndarray, ctx: EnvContext) -> tuple[list[float], bool, dict[str, Any] | None, np.ndarray]:
        """Jedna decyzja (frame_skip kroków 60 Hz). Zwraca nagrody agentów, koniec, statystyki i mapę zagrożeń."""
        game = self.game
        assert game is not None
        taken: dict[int, int] = {}
        for seat, act in zip(self.seats, actions):
            taken[seat] = int(act)
        for pid, (policy, hidden) in list(self.policies.items()):
            if not game.state.players[pid].alive:
                continue
            sp, sc, mask = extract_observation_v2(game, pid)
            act, hidden, _ = policy.act(sp, sc, hidden, mask, deterministic=False, rng=self.np_rng)
            self.policies[pid] = (policy, hidden)
            taken[pid] = act
        for pid, act in taken.items():
            apply_action(game, pid, act)

        events: list[dict[str, Any]] = []
        for _ in range(self.frame_skip):
            if game.done:
                break
            for drv in self.drivers:
                drv.update(game)
            events.extend(game.step())

        rewards, diag = self.shaper.compute(game, taken, events, progress=ctx.progress)
        out = [float(rewards[s]) for s in self.seats]
        self.ep_len += 1
        self.ep_return += out[0]

        # Koniec czasu też jest prawdziwą terminacją: ma własną nagrodę, a sieć widzi pozostały czas.
        done = bool(game.done or not game.state.players[self.seats[0]].alive)
        info = None
        if done:
            me = self.seats[0]
            tr = self.shaper.trackers[me]
            won = game.winner == me
            info = {
                "kind": self.opp_kind,
                "ckpt": self.opp_ckpt,
                "ret": self.ep_return,
                "len": self.ep_len,
                "won": int(won),
                "active_win": int(won and (tr.real_bombs + tr.real_kicks + tr.real_throws) > 0),
                "draw": int(game.winner == -1),
                "self_kill": int(tr.self_killed),
                "bombs": tr.real_bombs,
                "kicks_throws": tr.real_kicks + tr.real_throws,
                "uniq_cells": len(tr.unique_cells),
                "shaping_share": float(diag["shaping_share"][me]),
            }
        return out, done, info, diag["threat_map"]


# --- procesy środowisk ---


def _view(raw: Any, name: str, n_agents: int) -> np.ndarray:
    shape, dtype = _FIELDS[name]
    return np.frombuffer(raw, dtype=dtype).reshape((n_agents, *shape))


def _worker_main(conn: Any, raws: dict[str, Any], n_total: int, first_row: int, slot_args: list[tuple]) -> None:
    try:
        views = {name: _view(raw, name, n_total) for name, raw in raws.items()}
        slots = [EnvSlot(*a) for a in slot_args]
        ctx = EnvContext()

        def write_obs(slot: EnvSlot, row: int, threat: np.ndarray | None) -> None:
            assert slot.game is not None
            aux = threat if threat is not None else compute_aux_threat_targets(slot.game)
            for k, seat in enumerate(slot.seats):
                sp, sc, mask = extract_observation_v2(slot.game, seat)
                views["sp"][row + k] = sp
                views["sc"][row + k] = sc
                views["mask"][row + k] = mask
                views["aux"][row + k] = aux
            views["lab"][row : row + slot.n_agents] = slot.labels(ctx)

        while True:
            cmd, payload = conn.recv()
            if cmd == "close":
                return
            if cmd == "ctx":
                ctx = payload
                continue
            infos: list[dict[str, Any]] = []
            row = first_row
            for slot in slots:
                threat = None
                if cmd == "reset":
                    slot.reset(ctx)
                    done = False
                else:
                    rews, done, info, threat = slot.step(views["act"][row : row + slot.n_agents], ctx)
                    views["rew"][row : row + slot.n_agents] = rews
                    if done:
                        assert info is not None
                        infos.append(info)
                        slot.reset(ctx)
                        threat = None
                views["done"][row : row + slot.n_agents] = done
                write_obs(slot, row, threat)
                row += slot.n_agents
            conn.send(("ok", infos))
    except (KeyboardInterrupt, EOFError, BrokenPipeError):
        return
    except Exception:
        conn.send(("error", traceback.format_exc()))


class VecRealtimeEnv:
    """W procesów x E gier. `mirror_per_worker` gier w każdym procesie to self-play zbierający obie strony."""

    def __init__(self, workers: int, envs_per_worker: int, mirror_per_worker: int, frame_skip: int, seed: int,
                 league_dir: Path, reward_cfg: RewardConfig) -> None:
        if not 0 <= mirror_per_worker <= envs_per_worker:
            raise ValueError("mirror_per_worker musi być z przedziału [0, envs_per_worker]")
        per_worker = envs_per_worker + mirror_per_worker
        self.n_agents = workers * per_worker
        ctx = mp.get_context("spawn")
        raws = {}
        for name, (shape, dtype) in _FIELDS.items():
            size = int(np.prod(shape, dtype=np.int64)) * np.dtype(dtype).itemsize * self.n_agents
            raws[name] = ctx.RawArray("b", size)
        self.views = {name: _view(raw, name, self.n_agents) for name, raw in raws.items()}
        self.conns: list[Any] = []
        self.procs: list[Any] = []
        for w in range(workers):
            slot_args = [
                (seed * 1_000_003 + w * 1009 + e * 37, frame_skip, league_dir, reward_cfg, e < mirror_per_worker)
                for e in range(envs_per_worker)
            ]
            parent, child = ctx.Pipe()
            proc = ctx.Process(target=_worker_main, args=(child, raws, self.n_agents, w * per_worker, slot_args),
                               daemon=True)
            proc.start()
            child.close()
            self.conns.append(parent)
            self.procs.append(proc)

    def _broadcast(self, cmd: str, payload: Any = None) -> None:
        for c in self.conns:
            c.send((cmd, payload))

    def _gather(self) -> list[dict[str, Any]]:
        infos: list[dict[str, Any]] = []
        for w, c in enumerate(self.conns):
            try:
                status, payload = c.recv()
            except EOFError as e:
                raise RuntimeError(f"worker {w} zakończył się nieoczekiwanie (brak RAM?)") from e
            if status != "ok":
                raise RuntimeError(f"błąd w workerze {w}:\n{payload}")
            infos.extend(payload)
        return infos

    def set_context(self, ctx: EnvContext) -> None:
        self._broadcast("ctx", ctx)

    def reset(self) -> None:
        self._broadcast("reset")
        self._gather()

    def step(self, actions: np.ndarray) -> list[dict[str, Any]]:
        """Po powrocie `views` zawierają nowe obserwacje, nagrody i flagi końca (ważne do następnego kroku)."""
        self.views["act"][:] = actions
        self._broadcast("step")
        return self._gather()

    def close(self) -> None:
        for c in self.conns:
            try:
                c.send(("close", None))
                c.close()
            except (OSError, BrokenPipeError):
                pass
        for p in self.procs:
            p.join(timeout=2.0)
            if p.is_alive():
                p.terminate()


# --- demonstracje (Behavior Cloning) ---


def _window_label(dir_votes: dict[int, int], bomb: bool, throw: bool) -> int:
    """Etykieta decyzji 15 Hz z kilku kroków sterownika 60 Hz (ruch = najczęstszy kierunek w oknie)."""
    if throw:
        return 6
    if bomb:
        return 5
    return max(dir_votes, key=lambda k: dir_votes[k]) if dir_votes else 0


def _pack_episode(r: dict[str, list], gamma: float) -> dict[str, np.ndarray]:
    ret = np.zeros(len(r["act"]), dtype=np.float32)
    acc = 0.0
    for t in range(len(ret) - 1, -1, -1):
        acc = float(r["rew"][t]) + gamma * acc
        ret[t] = acc
    # Akcję spoza maski zastępuje STAY; jej waga wynosi 0, więc nie wpływa na politykę
    act = np.asarray([a if m[a] else 0 for a, m in zip(r["act"], r["mask"])], dtype=np.int64)
    return {"sp": np.stack(r["sp"]), "sc": np.stack(r["sc"]), "mask": np.stack(r["mask"]), "aux": np.stack(r["aux"]),
            "act": act, "w": np.asarray(r["w"], dtype=np.float32), "ret": ret}


def _append_row(r: dict[str, list], obs: tuple[np.ndarray, np.ndarray, np.ndarray], threat: np.ndarray, label: int,
                reward: float) -> None:
    sp, sc, mask = obs
    r["sp"].append(sp.astype(np.float16))
    r["sc"].append(sc)
    r["mask"].append(mask)
    r["aux"].append(threat.astype(np.float16))
    r["act"].append(label)
    r["w"].append(1.0 if mask[label] else 0.0)
    r["rew"].append(reward)


def teacher_label(drv: BotDriver, game: RtGame, pid: int) -> int:
    """Co zrobiłby nauczyciel w tym stanie. Sterowanie gracza zostaje nietknięte (steruje nim ktoś inny).

    Ten sam sterownik jest pytany przez całą grę: zachowany plan daje etykiety równie bezpieczne jak decyzje
    od zera, a zawraca trzy razy rzadziej (pomiar na 240 grach).
    """
    ctl = game.controls[pid]
    saved = (list(ctl.dirs), list(ctl.bombs), list(ctl.throws), ctl.stop_at)
    ctl.bombs, ctl.throws = [], []
    drv.update(game)
    label = _window_label({(DIR4.index(ctl.dirs[-1]) + 1 if ctl.dirs else 0): 1}, bool(ctl.bombs), bool(ctl.throws))
    ctl.dirs, ctl.bombs, ctl.throws, ctl.stop_at = saved
    return label


def collect_dagger_game(payload: tuple[int, int, RewardConfig, str, float]) -> tuple[dict[str, np.ndarray], dict[str, Any]]:
    """DAgger: gra uczeń, a nauczyciel podpisuje odwiedzone stany (także te po błędach ucznia).

    `beta` to udział sekundowych odcinków, w których steruje nauczyciel; beta=0 mierzy samego ucznia.
    """
    seed, frame_skip, reward_cfg, student_path, beta = payload
    rng = random.Random(seed)
    np_rng = np.random.default_rng(seed)
    cfg = sample_match_config(rng, rng.choice((0.0, 0.3, 0.8)))
    game = RtGame(cfg, seed=TRAIN_SEED_MIN + seed, n_players=2)
    if cfg.powerups and rng.random() < 0.35:
        random_loadout(rng, game)
    me = rng.randrange(2)
    kind = "planner" if rng.random() < 0.6 else "montecarlo"
    rival = BotDriver(make_sparring_bot(kind, cfg, seed), 1 - me, game, seek_items=cfg.powerups, sync=True)
    teacher = BotDriver(make_sparring_bot("planner", cfg, seed + 1), me, game, seek_items=cfg.powerups, sync=True)
    student = NumpyRecurrentPolicy.load(student_path)
    hidden = student.zero_hidden()
    shaper = RewardShaper(reward_cfg)
    shaper.reset(game, progress=0.0)
    threat = compute_aux_threat_targets(game)
    row: dict[str, list] = {k: [] for k in ("sp", "sc", "mask", "aux", "act", "w", "rew")}
    segment = max(1, round(cfg.hz / frame_skip))
    step = 0
    teacher_drives = False
    while not game.done:
        if step % segment == 0:
            teacher_drives = rng.random() < beta
        obs = extract_observation_v2(game, me)
        act, hidden, _ = student.act(*obs[:2], hidden, obs[2], deterministic=False, rng=np_rng)
        label = teacher_label(teacher, game, me)
        if teacher_drives:
            act = label
        apply_action(game, me, act)
        events: list[dict[str, Any]] = []
        for _ in range(frame_skip):
            if game.done:
                break
            rival.update(game)
            events.extend(game.step())
        rewards, diag = shaper.compute(game, {me: act}, events, progress=0.0)
        _append_row(row, obs, threat, label, rewards[me])
        threat = diag["threat_map"]
        step += 1
    tr = shaper.trackers[me]
    info = {"beta": beta, "self_kill": int(tr.self_killed), "bombs": tr.real_bombs, "seconds": game.state.time}
    return _pack_episode(row, reward_cfg.gamma), info


def collect_demo_game(payload: tuple[int, int, RewardConfig]) -> list[dict[str, np.ndarray]]:
    """Jedna gra botów. Zwraca epizod dla każdego miejsca: obserwacje, akcje, zwroty i wagi naśladowania.

    Krytyk uczy się na wszystkich krokach. Polityka pomija kroki tuż przed samobójstwem nauczyciela
    (Planner i MonteCarlo w realtime też wysadzają same siebie) i akcje spoza maski.
    """
    seed, frame_skip, reward_cfg = payload
    rng = random.Random(seed)
    cfg = sample_match_config(rng, rng.choice((0.0, 0.3, 0.8)))
    n_pl = rng.choices((2, 3, 4), weights=(0.80, 0.12, 0.08), k=1)[0]
    game = RtGame(cfg, seed=TRAIN_SEED_MIN + seed, n_players=n_pl)
    if cfg.powerups and rng.random() < 0.35:
        random_loadout(rng, game)
    drivers = []
    for pid in range(n_pl):
        kind = "planner" if rng.random() < 0.6 else "montecarlo"
        drivers.append(BotDriver(make_sparring_bot(kind, cfg, seed + pid), pid, game,
                                 seek_items=cfg.powerups, sync=True))
    shaper = RewardShaper(reward_cfg)
    shaper.reset(game, progress=0.0)
    threat = compute_aux_threat_targets(game)
    rows: list[dict[str, list]] = [{k: [] for k in ("sp", "sc", "mask", "aux", "act", "w", "rew")} for _ in range(n_pl)]

    while not game.done:
        alive = [p.id for p in game.state.players if p.alive]
        obs = {pid: extract_observation_v2(game, pid) for pid in alive}
        votes: dict[int, dict[int, int]] = {pid: {} for pid in alive}
        bombs = dict.fromkeys(alive, False)
        throws = dict.fromkeys(alive, False)
        events: list[dict[str, Any]] = []
        for _ in range(frame_skip):
            if game.done:
                break
            for drv in drivers:
                drv.update(game)
            for pid in alive:
                ctl = game.controls[pid]
                bombs[pid] |= bool(ctl.bombs)
                throws[pid] |= bool(ctl.throws)
                a = DIR4.index(ctl.dirs[-1]) + 1 if ctl.dirs else 0
                votes[pid][a] = votes[pid].get(a, 0) + 1
            events.extend(game.step())
        labels = {pid: _window_label(votes[pid], bombs[pid], throws[pid]) for pid in alive}
        rewards, diag = shaper.compute(game, labels, events, progress=0.0)
        for pid in alive:
            _append_row(rows[pid], obs[pid], threat, labels[pid], rewards[pid])
        threat = diag["threat_map"]

    cut = int(round(SELF_KILL_CUT_S * cfg.hz / frame_skip))
    episodes = []
    for pid, r in enumerate(rows):
        ep = _pack_episode(r, reward_cfg.gamma)
        if shaper.trackers[pid].self_killed:
            ep["w"][-cut:] = 0.0
        episodes.append(ep)
    return episodes
