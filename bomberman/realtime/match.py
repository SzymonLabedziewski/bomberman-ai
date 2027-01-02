"""Mecz na żywo w czasie rzeczywistym: pętla 60 Hz, wejście człowieka, boty i wysyłka stanu."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from bomberman.ai.danger import danger_ticks, default_horizon, predict
from bomberman.ai.registry import FAMILIES
from bomberman.ai.telemetry import compute_totals
from bomberman.engine.board import validate_custom_grid
from bomberman.engine.serialize import live_replay_path, save_replay
from bomberman.match import labels_for, make_bots, parse_player_names
from bomberman.realtime.ai_driver import RtPureAiDriver
from bomberman.realtime.bots import BotDriver, discrete_state
from bomberman.realtime.config import RealtimeConfig, load_realtime_config
from bomberman.realtime.engine import DIRS, RtGame
from bomberman.realtime.serialize import (
    logical_tick, map_message, snapshot, state_dict, update_replay_grid,
)
from bomberman.realtime.timing import disable_high_resolution_timer, enable_high_resolution_timer

REPLAY_FPS = 20
MAX_CATCHUP = 8

Send = Callable[[dict[str, Any]], Awaitable[None]]


class RealtimeMatch:
    def __init__(self, send: Send, msg: dict[str, Any], results_dir: Path) -> None:
        self.send = send
        self.msg = msg
        self.results_dir = results_dir
        self.names = parse_player_names(msg, allow_human=True)
        self.humans = [pid for pid, n in enumerate(self.names) if n == "human"]
        self.game: RtGame | None = None
        self.paused = False
        self.wake = asyncio.Event()
        self.overlays = {"danger": False, "plans": False}
        self.debug: dict[str, Any] = {}
        self.debug_dirty = False
        self._overlays_dirty = False
        self._danger_task: asyncio.Task | None = None
        self._last_danger: dict[str, int] = {}

    # --- wejście z sieci ---

    def handle_input(self, msg: dict[str, Any]) -> None:
        game = self.game
        if game is None:
            return
        pid = msg.get("player")
        pid = self.humans[0] if pid is None and self.humans else (0 if pid is None else int(pid))
        if pid not in self.humans:
            return
        kind = msg.get("type")
        if kind == "input_state":
            dirs = [DIRS[str(n).upper()] for n in msg.get("dirs", []) if str(n).upper() in DIRS]
            game.set_dirs(pid, dirs)
            for action in msg.get("actions", []):
                game.press(pid, str(action).upper())
            return
        action = str(msg.get("action", "")).upper()   # zgodność ze starym komunikatem `input`
        if action in DIRS:
            game.set_dirs(pid, [DIRS[action]])
        elif action == "STAY":
            game.set_dirs(pid, [])
        elif action in ("BOMB", "THROW"):
            game.press(pid, action)

    def control(self, msg: dict[str, Any]) -> None:
        cmd = msg["cmd"]
        if cmd == "pause":
            self.paused = True
        elif cmd == "resume":
            self.paused = False
        elif cmd == "overlays":
            self.overlays = {"danger": bool(msg.get("danger", False)), "plans": bool(msg.get("plans", False))}
            self.debug_dirty = True
            self._overlays_dirty = True
        self.wake.set()

    # --- debug (nakładki i panel) ---

    def _light_debug(self, drivers: list[Any]) -> dict[str, Any]:
        show_plans = bool(self.overlays["plans"])
        payload: dict[str, Any] = {
            "danger": dict(self._last_danger) if self.overlays["danger"] else {},
            "plans": {}, "values": {}, "modes": {}, "families": {},
            "actions": {}, "compute": {}, "rationales": {},
        }
        for pid, drv in enumerate(drivers):
            if drv is None:
                continue
            info = drv.debug
            key = str(pid)
            for src, target in (("values", "values"), ("mode", "modes"),
                                ("family", "families"), ("compute", "compute"), ("rationale", "rationales")):
                if src in info:
                    payload[target][key] = info[src]
            if show_plans and "plan" in info:
                payload["plans"][key] = info["plan"]
            if "action_name" in info:
                payload["actions"][key] = str(info["action_name"])
            elif "action" in info:
                payload["actions"][key] = str(info["action"])
            elif hasattr(drv, "last_action"):
                payload["actions"][key] = drv.last_action.name
        return payload

    @staticmethod
    def _compute_danger_from_state(state: Any, game_cfg: Any) -> dict[str, int]:
        if not (state.bombs or state.flames):
            return {}
        w = state.width
        timeline = predict(state, default_horizon(game_cfg), game_cfg)
        return {f"{c % w},{c // w}": t for c, t in sorted(danger_ticks(timeline).items())}

    async def _danger_job(self, snap_state: Any, game_cfg: Any) -> None:
        try:
            self._last_danger = await asyncio.to_thread(self._compute_danger_from_state, snap_state, game_cfg)
        except Exception:
            pass

    # --- pętla ---

    async def run(self) -> None:
        msg = self.msg
        try:
            cfg = load_realtime_config().with_match_overrides(msg)
            seed = int(msg.get("seed", 1))
            n = len(self.names)
            custom_grid = msg.get("custom_grid") or None
            if custom_grid:
                error = validate_custom_grid(custom_grid, cfg.game.width, cfg.game.height, n_players=n)
                if error:
                    raise ValueError(error)
            game = RtGame(cfg, seed, custom_grid, msg.get("custom_floor") or None, n_players=n)
            for player, kind in zip(game.state.players, self.names):
                player.kind = kind
        except ValueError as e:
            await self.send({"type": "error", "message": str(e)})
            return
        self.game = game
        labels = labels_for(self.names)
        map_data = map_message(game)
        await self.send(map_data)
        await self.send(snapshot(game, [], labels))

        bots = await asyncio.to_thread(make_bots, self.names, cfg.game, seed)
        n_bot_drivers = sum(1 for b in bots if b is not None and getattr(b, "name", "") != "pure_ai")
        match_pool: ThreadPoolExecutor | None = None
        drivers: list[BotDriver | RtPureAiDriver | None] = []
        hr_timer = False
        families = [FAMILIES.get(n, "") if n != "human" else "human" for n in self.names]
        dt = cfg.dt
        send_every = max(1, round(cfg.hz / cfg.snapshot_hz))
        rec_every = max(1, round(cfg.hz / REPLAY_FPS))
        replay_grid = map_data["grid"]
        replay_floor = map_data["floor"]
        frames: list[dict[str, Any]] = []
        events_acc: list[dict[str, Any]] = []
        rec_events: list[dict[str, Any]] = []
        last_rec_step = 0
        try:
            match_pool = (
                ThreadPoolExecutor(max_workers=n_bot_drivers, thread_name_prefix="rt-match-bot")
                if n_bot_drivers > 0 else None
            )
            for pid, b in enumerate(bots):
                if b is None:
                    drivers.append(None)
                elif getattr(b, "name", "") == "pure_ai":
                    drivers.append(RtPureAiDriver(pid, policy=getattr(b, "policy", None)))
                else:
                    drivers.append(BotDriver(b, pid, game, seek_items=cfg.powerups, executor=match_pool))
            hr_timer = enable_high_resolution_timer()
            await asyncio.sleep(0.4)

            frames.append(
                state_dict(game, [], labels, self._light_debug(drivers),
                           grid=replay_grid, floor=replay_floor)
            )
            since_send = 0
            since_debug = 0
            t_next = time.perf_counter()
            while not game.done:
                if self.paused:
                    if self._overlays_dirty:
                        self._overlays_dirty = False
                        if self.overlays["danger"]:
                            self._last_danger = await asyncio.to_thread(
                                self._compute_danger_from_state, discrete_state(game), game.game_cfg
                            )
                        self.debug = self._light_debug(drivers)
                        self.debug_dirty = False
                        await self.send(snapshot(game, [], labels, self.debug))
                    self.wake.clear()
                    await self.wake.wait()
                    t_next = time.perf_counter()
                    continue
                now = time.perf_counter()
                stepped = 0
                while t_next <= now and stepped < MAX_CATCHUP and not game.done:
                    for drv in drivers:
                        if drv is not None:
                            drv.update(game)
                    ev = game.step()
                    replay_grid = update_replay_grid(game, ev, replay_grid)
                    events_acc += ev
                    rec_events += ev
                    if game.state.steps % rec_every == 0:
                        frames.append(state_dict(game, rec_events, labels, self._light_debug(drivers),
                                                 grid=replay_grid, floor=replay_floor))
                        last_rec_step = game.state.steps
                        rec_events = []
                    t_next += dt
                    stepped += 1
                    since_send += 1
                if stepped >= MAX_CATCHUP:
                    t_next = time.perf_counter()
                since_debug += stepped
                if since_debug >= 6 or self._overlays_dirty:
                    if since_debug >= 6:
                        since_debug = 0
                    overlays_changed = self._overlays_dirty
                    self._overlays_dirty = False
                    if self.overlays["danger"] and (self._danger_task is None or self._danger_task.done()):
                        # Migawka w głównym wątku (usuwa data race z mutacją game.state w pętli 60 Hz)
                        snap_state = discrete_state(game)
                        self._danger_task = asyncio.create_task(self._danger_job(snap_state, game.game_cfg))
                    new_debug = self._light_debug(drivers)
                    if overlays_changed or new_debug != self.debug:
                        self.debug = new_debug
                        self.debug_dirty = True
                if (stepped and (since_send >= send_every or game.done)) or (self.debug_dirty and since_send >= send_every):
                    boxes = [[e["x"], e["y"], "."] for e in events_acc if e["type"] == "box"]
                    if boxes:
                        await self.send({"type": "map_delta", "cells": boxes})
                    out = snapshot(game, events_acc, labels)
                    if self.debug_dirty:
                        out["debug"] = self.debug
                        self.debug_dirty = False
                    await self.send(out)
                    events_acc = []
                    since_send = 0
                await asyncio.sleep(max(0.0005, t_next - time.perf_counter()))
        finally:
            if self._danger_task is not None:
                self._danger_task.cancel()
            for drv in drivers:
                if isinstance(drv, BotDriver):
                    drv.close(wait=False)
            if match_pool is not None:
                match_pool.shutdown(wait=False, cancel_futures=True)
            if hr_timer:
                disable_high_resolution_timer()

        if game.state.steps != last_rec_step or rec_events:
            frames.append(state_dict(game, rec_events, labels, self._light_debug(drivers),
                                     grid=replay_grid, floor=replay_floor))
        totals = []
        for pid in range(len(self.names)):
            drv = drivers[pid]
            tot = compute_totals(drv.traces if drv is not None else [])
            tot["name"] = labels[pid]
            tot["family"] = families[pid]
            totals.append(tot)
        ticks = logical_tick(game)
        meta = {"p1": labels[0], "p2": labels[1], "players": labels, "bots": self.names, "seed": seed,
                "winner": game.state.winner, "ticks": ticks, "config": cfg.game.to_dict(), "live": True,
                "engine": "realtime", "fps": cfg.hz / rec_every, "realtime": cfg.to_dict(),
                "compute_totals": totals}
        tag = "_vs_".join(self.names)
        path = live_replay_path(self.results_dir / "replays", tag, "_rt")
        await asyncio.to_thread(save_replay, path, frames, meta)
        await self.send({"type": "game_over", "winner": game.state.winner, "ticks": ticks,
                         "time": round(game.state.time, 2),
                         "stats": {"names": labels, "seed": seed, "compute_totals": totals}})
