"""Rozgrywka z pomiarem metryk wymaganych w temacie.

Dla każdego gracza zbieramy:
- wynik (wygrana / remis / porażka) i długość gry,
- ruchy samobójcze: akcja, po której `escape_path` nie znajduje już ucieczki, choć przed nią
  ucieczka istniała (sprawdzane kontrfaktycznie: ta sama akcja, przeciwnik stoi w miejscu),
- śmierć od własnej bomby i śmierć z udziałem fizyki,
- epizody ucieczki: od chwili, gdy pole gracza znajdzie się w przewidywanej strefie wybuchu,
  do chwili, gdy przestanie (sukces) albo gracz zginie (porażka); osobno epizody, z których
  dało się uciec, i bez wyjścia; czas dojścia do bezpiecznego pola,
- czas decyzji w ms, ops, RSS, rodzina bota, liczbę kopnięć i położonych bomb.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Any, Sequence

from bomberman.ai.base import Bot
from bomberman.ai.danger import default_horizon, escape_path, has_escape, in_danger, predict
from bomberman.ai.telemetry import compute_totals, enrich_wall_ms
from bomberman.config import GameConfig
from bomberman.engine.board import new_game
from bomberman.engine.rules import step
from bomberman.engine.state import Action, GameState


@dataclass
class PlayerStats:
    suicides: int = 0
    died: bool = False
    self_kill: bool = False
    death_physics: bool = False
    escape_episodes: int = 0
    escape_success: int = 0
    escapable_episodes: int = 0
    escapable_success: int = 0
    escape_ticks_sum: int = 0
    kicks: int = 0
    bombs_placed: int = 0
    decision_ms: list[float] = field(default_factory=list)
    cpu_ms: list[float] = field(default_factory=list)
    ops: list[int] = field(default_factory=list)
    rss_kb: list[float] = field(default_factory=list)
    family: str = ""
    compute_traces: list[dict[str, Any]] = field(default_factory=list)
    _episode_start: int | None = None
    _episode_escapable: bool = False

    def open_episode(self, tick: int, escapable: bool) -> None:
        self._episode_start = tick
        self._episode_escapable = escapable

    def close_episode(self, tick: int, success: bool) -> None:
        if self._episode_start is None:
            return
        self.escape_episodes += 1
        self.escapable_episodes += self._episode_escapable
        if success:
            self.escape_success += 1
            self.escapable_success += self._episode_escapable
            self.escape_ticks_sum += tick - self._episode_start
        self._episode_start = None

    @property
    def in_episode(self) -> bool:
        return self._episode_start is not None

    def row(self) -> dict[str, Any]:
        times = self.decision_ms or [0.0]
        cpus = self.cpu_ms or times
        ops = self.ops or [0]
        rss = self.rss_kb or [0.0]
        return {
            "suicides": self.suicides, "self_kill": int(self.self_kill), "died": int(self.died),
            "death_physics": int(self.death_physics),
            "escape_episodes": self.escape_episodes, "escape_success": self.escape_success,
            "escapable_episodes": self.escapable_episodes, "escapable_success": self.escapable_success,
            "escape_ticks_sum": self.escape_ticks_sum,
            "decision_ms_mean": round(sum(times) / len(times), 4),
            "decision_ms_max": round(max(times), 4),
            "decision_ms_sum": round(sum(times), 4),
            "cpu_ms_mean": round(sum(cpus) / len(cpus), 4),
            "cpu_ms_sum": round(sum(cpus), 4),
            "ops_mean": round(sum(ops) / len(ops), 2), "ops_sum": sum(ops),
            "rss_kb_mean": round(sum(rss) / len(rss), 1),
            "rss_kb_max": round(max(rss), 1),
            "family": self.family,
            "kicks": self.kicks, "bombs_placed": self.bombs_placed,
        }

    def totals(self) -> dict[str, Any]:
        out = compute_totals(self.compute_traces)
        out["family"] = self.family
        return out


def _is_suicide(state: GameState, pid: int, action: Action, cfg: GameConfig) -> bool:
    sim = state.clone()
    actions = [Action.STAY] * len(state.players)
    actions[pid] = action
    step(sim, actions, cfg, record=False)
    return not has_escape(sim, pid, cfg)


def play_measured(cfg: GameConfig, bots: Sequence[Bot], seed: int,
                  state: GameState | None = None) -> tuple[GameState, list[PlayerStats]]:
    """Rozgrywa jedną grę do końca i zwraca stan końcowy oraz metryki obu graczy."""
    state = state if state is not None else new_game(cfg, seed, n_players=len(bots))
    for player, bot in zip(state.players, bots):
        player.kind = str(getattr(bot, "name", "human"))
    horizon = default_horizon(cfg)
    stats = [PlayerStats() for _ in range(len(state.players))]
    while not state.done:
        actions = []
        for pid, bot in enumerate(bots):
            t0 = time.perf_counter()
            c0 = time.process_time()
            actions.append(bot.act(state, pid))
            wall_ms = (time.perf_counter() - t0) * 1000
            cpu_ms = (time.process_time() - c0) * 1000
            enrich_wall_ms(bot, wall_ms, cpu_ms=cpu_ms)
            info = bot.debug or {}
            compute = info.get("compute") or {}
            if state.players[pid].alive:
                stats[pid].decision_ms.append(wall_ms)
                stats[pid].cpu_ms.append(cpu_ms)
                stats[pid].ops.append(int(compute.get("ops", 0)))
                stats[pid].rss_kb.append(float(compute.get("rss_kb", 0.0)))
                stats[pid].compute_traces.append(dict(compute))
                if not stats[pid].family:
                    stats[pid].family = str(info.get("family", ""))

        timeline = predict(state, horizon, cfg) if (state.bombs or state.flames) else None
        for pid in range(len(state.players)):
            if not state.players[pid].alive:
                continue
            st = stats[pid]
            danger = timeline is not None and in_danger(timeline, state.player_cell(pid))
            escapable = not danger or escape_path(state, pid, timeline, cfg) is not None
            if danger and not st.in_episode:
                st.open_episode(state.tick, escapable)
            elif not danger and st.in_episode:
                st.close_episode(state.tick, True)
            if escapable and _is_suicide(state, pid, actions[pid], cfg):
                st.suicides += 1

        for e in step(state, actions, cfg):
            kind = e["type"]
            if kind == "bomb":
                stats[e["player"]].bombs_placed += 1
            elif kind == "kick":
                stats[e["player"]].kicks += 1
            elif kind == "death":
                st = stats[e["player"]]
                st.died = True
                st.self_kill = st.self_kill or e["by_self"]
                st.death_physics = st.death_physics or e["physics"]
                st.close_episode(state.tick, False)
    return state, stats


@dataclass
class RtPlayerStats:
    """Metryki gracza z rozgrywki w czasie rzeczywistym (RtGame) dla 2, 3 lub 4 graczy."""

    died: bool = False
    self_kill: bool = False
    killed_by: int = -1
    survival_time_s: float = 0.0
    placement: int = 1
    kicks: int = 0
    throws: int = 0
    bombs_placed: int = 0
    boxes_destroyed: int = 0
    powerups_picked: int = 0
    powerups_bomb_up: int = 0
    powerups_fire_up: int = 0
    powerups_speed_up: int = 0
    powerups_kick: int = 0
    powerups_throw: int = 0
    decisions: int = 0
    decision_ms_mean: float = 0.0
    decision_ms_max: float = 0.0
    decision_ms_sum: float = 0.0
    cpu_ms_mean: float = 0.0
    cpu_ms_sum: float = 0.0
    ops_mean: float = 0.0
    ops_sum: int = 0
    rss_kb_mean: float = 0.0
    rss_kb_max: float = 0.0
    family: str = ""

    def row(self) -> dict[str, Any]:
        return {
            "died": int(self.died),
            "self_kill": int(self.self_kill),
            "killed_by": self.killed_by,
            "survival_time_s": round(self.survival_time_s, 3),
            "placement": self.placement,
            "bombs_placed": self.bombs_placed,
            "boxes_destroyed": self.boxes_destroyed,
            "kicks": self.kicks,
            "throws": self.throws,
            "powerups_picked": self.powerups_picked,
            "powerups_bomb_up": self.powerups_bomb_up,
            "powerups_fire_up": self.powerups_fire_up,
            "powerups_speed_up": self.powerups_speed_up,
            "powerups_kick": self.powerups_kick,
            "powerups_throw": self.powerups_throw,
            "decisions": self.decisions,
            "decision_ms_mean": round(self.decision_ms_mean, 4),
            "decision_ms_max": round(self.decision_ms_max, 4),
            "decision_ms_sum": round(self.decision_ms_sum, 4),
            "cpu_ms_mean": round(self.cpu_ms_mean, 4),
            "cpu_ms_sum": round(self.cpu_ms_sum, 4),
            "ops_mean": round(self.ops_mean, 2),
            "ops_sum": int(self.ops_sum),
            "rss_kb_mean": round(self.rss_kb_mean, 1),
            "rss_kb_max": round(self.rss_kb_max, 1),
            "family": self.family,
        }


def play_realtime_measured(
    rt_cfg: Any,
    bots: Sequence[Bot],
    seed: int,
) -> tuple[Any, list[RtPlayerStats]]:
    """Rozgrywa jedną grę w silniku czasu rzeczywistego (`RtGame`) w trybie synchronicznym (`sync=True`)
    i zwraca obiekt `RtGame` oraz listę `RtPlayerStats` dla każdego z 2–4 graczy.
    """
    from bomberman.engine.state import BOX, WALL
    from bomberman.realtime.ai_driver import RtPureAiDriver
    from bomberman.realtime.bots import BotDriver
    from bomberman.realtime.engine import DIR4, RtGame

    n_players = len(bots)
    game = RtGame(rt_cfg, seed, n_players=n_players)
    for player, bot in zip(game.state.players, bots):
        player.kind = str(getattr(bot, "name", "human"))
    drivers = []
    for pid, b in enumerate(bots):
        if getattr(b, "name", "") == "pure_ai":
            drivers.append(RtPureAiDriver(pid, policy=getattr(b, "policy", None)))
        else:
            drivers.append(BotDriver(b, pid, game, seek_items=rt_cfg.powerups, sync=True))
    stats = [RtPlayerStats() for _ in range(n_players)]
    death_step: dict[int, int] = {}

    w = game.state.width
    # Mapa: indeks komórki -> właściciel ostatniego płomienia na tym polu
    flame_owner: dict[int, int] = {}

    max_steps = int(math.ceil(rt_cfg.match_seconds * rt_cfg.hz)) + 10
    steps = 0
    while not game.done and steps < max_steps:
        for drv in drivers:
            drv.update(game)
        # Przed krokiem zapamiętujemy stan siatki, by przypisać zniszczone skrzynie do wybuchów
        events = game.step()
        steps += 1

        # Najpierw obsłuż eksplozje, aby uaktualnić właścicieli płomieni w tym kroku
        step_explosions = [e for e in events if e["type"] == "explosion"]
        for e in step_explosions:
            owner = int(e["player"])
            cx, cy = int(e["x"]), int(e["y"])
            radius = int(e["radius"])
            center = cy * w + cx
            flame_owner[center] = owner
            for dx, dy in DIR4:
                cell = center
                for _ in range(radius):
                    cell += dy * w + dx
                    if not (0 <= cell < len(game.state.grid)):
                        break
                    if game.state.grid[cell] == WALL:
                        break
                    flame_owner[cell] = owner
                    # Jeśli na tym polu w tym kroku pękła skrzynia lub leży inna przeszkoda, promień mógł się tu zatrzymać
                    if any(be["type"] == "box" and be["y"] * w + be["x"] == cell for be in events):
                        break

        # Czyścimy wygasłe płomienie
        if len(flame_owner) > len(game.state.flames):
            for c in list(flame_owner):
                if c not in game.state.flames:
                    del flame_owner[c]

        for e in events:
            kind = e["type"]
            if kind == "bomb":
                stats[int(e["player"])].bombs_placed += 1
            elif kind == "kick":
                stats[int(e["player"])].kicks += 1
            elif kind == "throw":
                stats[int(e["player"])].throws += 1
            elif kind == "box":
                owners = e.get("owners")
                if owners:
                    for oid in owners:
                        if 0 <= int(oid) < n_players:
                            stats[int(oid)].boxes_destroyed += 1
                else:
                    c = int(e["y"]) * w + int(e["x"])
                    owner = flame_owner.get(c, -1)
                    if 0 <= owner < n_players:
                        stats[owner].boxes_destroyed += 1
            elif kind == "pickup":
                pid = int(e["player"])
                pkind = str(e["kind"])
                st = stats[pid]
                st.powerups_picked += 1
                if pkind == "bomb_up":
                    st.powerups_bomb_up += 1
                elif pkind == "fire_up":
                    st.powerups_fire_up += 1
                elif pkind == "speed_up":
                    st.powerups_speed_up += 1
                elif pkind == "kick":
                    st.powerups_kick += 1
                elif pkind == "throw":
                    st.powerups_throw += 1
            elif kind == "death":
                pid = int(e["player"])
                st = stats[pid]
                st.died = True
                st.survival_time_s = game.state.time
                death_step[pid] = game.state.steps
                if "by_self" in e:
                    killers = [int(k) for k in (e.get("killers") or [])]
                    enemy_killers = [k for k in killers if k != pid]
                    st.killed_by = enemy_killers[0] if enemy_killers else (pid if e["by_self"] else -1)
                    st.self_kill = bool(e["by_self"])
                else:
                    c = int(e["y"]) * w + int(e["x"])
                    killer = flame_owner.get(c, -1)
                    st.killed_by = killer
                    if killer == pid:
                        st.self_kill = True

    final_time = game.state.time
    # Uzupełnienie czasu przeżycia dla żywych graczy oraz wyliczenie miejsc (placement 1..n_players)
    for pid in range(n_players):
        if not stats[pid].died:
            stats[pid].survival_time_s = final_time

    # Ranking: żywi mają krok śmierci = inf; wyższy krok śmierci = lepsze (niższe liczbowo) miejsce
    survival_key = {
        pid: (1 if not stats[pid].died else 0, death_step.get(pid, game.state.steps + 1))
        for pid in range(n_players)
    }
    distinct_keys = sorted(set(survival_key.values()), reverse=True)
    rank_for_key: dict[tuple[int, int], int] = {}
    current_rank = 1
    for k in distinct_keys:
        rank_for_key[k] = current_rank
        count_with_k = sum(1 for v in survival_key.values() if v == k)
        current_rank += count_with_k

    for pid in range(n_players):
        st = stats[pid]
        st.placement = rank_for_key[survival_key[pid]]
        drv = drivers[pid]
        tot = compute_totals(drv.traces)
        st.decisions = int(tot["ticks"])
        st.decision_ms_mean = float(tot["wall_ms_mean"])
        st.decision_ms_max = float(tot["wall_ms_max"])
        st.decision_ms_sum = float(tot["wall_ms_sum"])
        st.cpu_ms_mean = float(tot["cpu_ms_mean"])
        st.cpu_ms_sum = float(tot["cpu_ms_sum"])
        st.ops_mean = float(tot["ops_mean"])
        st.ops_sum = int(tot["ops_sum"])
        st.rss_kb_mean = float(tot["rss_kb_mean"])
        st.rss_kb_max = float(tot["rss_kb_max"])
        info = drv.debug or getattr(bots[pid], "debug", None) or {}
        st.family = str(info.get("family", getattr(bots[pid], "family", "")))

    return game, stats


def result_for(state: GameState, pid: int) -> str:
    if state.winner == -1 or state.winner is None:
        return "draw"
    return "win" if state.winner == pid else "loss"
