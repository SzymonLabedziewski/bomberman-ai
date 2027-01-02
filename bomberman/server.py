"""Serwer WebSocket dla Godota (docs/protokol.md).

Python prowadzi całą grę: pętlę ticków, decyzje botów i fizykę. Godot wysyła polecenia
i wejście gracza, a dostaje stan po każdym ticku. Każde połączenie to osobna sesja.
"""

from __future__ import annotations

import asyncio
import json
import math
import os
import re
import socket
import time
import traceback
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from websockets.asyncio.server import ServerConnection, serve
from websockets.exceptions import ConnectionClosed

from bomberman import __version__
from bomberman.ai.registry import BOT_NAMES, FAMILIES, LABELS
from bomberman.ai.telemetry import compute_totals, enrich_wall_ms
from bomberman.config import PROJECT_ROOT, load_config
from bomberman.engine.board import from_layout, new_game, preview_grid, validate_custom_grid
from bomberman.engine.rules import step
from bomberman.engine.serialize import live_replay_path, save_replay, state_to_dict
from bomberman.engine.state import Action
from bomberman.experiments.metrics import play_measured
from bomberman.match import debug_payload, labels_for, make_bots, parse_player_names
from bomberman.realtime.match import RealtimeMatch
from bomberman.realtime.terrain import floor_rows, generate_floor

RESULTS_DIR = PROJECT_ROOT / "results"
MOVES = {"UP", "DOWN", "LEFT", "RIGHT"}
MAX_TPS = 60.0
MAX_REPLAY_SIZE_BYTES = 16 * 1024 * 1024
MAX_CONNECTIONS = 8
LOCAL_ORIGIN = re.compile(r"^https?://(?:localhost|127\.0\.0\.1)(?::\d+)?$")


class HumanInput:
    """Wejście człowieka: ruch trwa, dopóki klient nie wyśle STAY; krótkie wciśnięcie między
    tickami też się liczy; BOMB działa raz."""

    def __init__(self) -> None:
        self.held: Action | None = None
        self.tap: Action | None = None
        self.bomb = False

    def press(self, name: str) -> None:
        if name == "BOMB":
            self.bomb = True
        elif name == "STAY":
            self.held = None
        elif name in MOVES:
            self.held = self.tap = Action[name]

    def take(self) -> Action:
        if self.bomb:
            self.bomb = False
            return Action.BOMB
        if self.tap is not None:
            action, self.tap = self.tap, None
            return action
        return self.held or Action.STAY


class Session:
    def __init__(self, ws: ServerConnection, results_dir: Path) -> None:
        self.ws = ws
        self.results_dir = results_dir
        self.game: asyncio.Task | None = None
        self.tournament: asyncio.Task | None = None
        self.rt: RealtimeMatch | None = None
        self.inputs = [HumanInput(), HumanInput()]
        self.humans: list[int] = []
        self.overlays = {"danger": False, "plans": False}
        self.paused = False
        self.step_once = False
        self.tps = 6.0
        self.wake = asyncio.Event()

    async def send(self, msg: dict[str, Any]) -> None:
        await self.ws.send(json.dumps(msg, ensure_ascii=False, separators=(",", ":"), allow_nan=False))

    async def run(self) -> None:
        await self.send({
            "type": "hello", "version": __version__, "bots": BOT_NAMES,
            "labels": {n: LABELS[n] for n in BOT_NAMES + ["human"]},
            "families": {n: FAMILIES[n] for n in BOT_NAMES},
        })
        try:
            async for raw in self.ws:
                try:
                    msg = json.loads(raw)
                    await self.handle(msg)
                except (ValueError, KeyError, TypeError) as e:
                    await self.send({"type": "error", "message": f"{type(e).__name__}: {e}"})
        finally:
            await self._cancel_and_wait(self.game)
            await self._cancel_and_wait(self.tournament)

    async def handle(self, msg: dict[str, Any]) -> None:
        kind = msg["type"]
        if kind == "start":
            parse_player_names(msg, allow_human=True)
            is_realtime = str(msg.get("engine", "classic")) == "realtime"
            if not is_realtime:
                load_config().with_match_overrides(msg)
                tps = self._validated_tps(msg.get("tps", 6.0))
        if kind == "start":
            await self._cancel_and_wait(self.game)
            self.rt = None
            if is_realtime:
                self.rt = RealtimeMatch(self.send, msg, self.results_dir)
                self.game = asyncio.create_task(self.play_realtime(self.rt))
            else:
                self.tps = tps
                self.game = asyncio.create_task(self._run_background(lambda: self.play(msg)))
        elif kind in ("input", "input_state"):
            if self.rt is not None and self.game is not None and not self.game.done():
                self.rt.handle_input(msg)
            elif kind == "input":
                pid = msg.get("player")
                if pid is None:
                    pid = self.humans[0] if self.humans else 0
                pid = int(pid)
                if not 0 <= pid < len(self.inputs):
                    raise ValueError(f"nieprawidłowy indeks gracza {pid}")
                if pid in self.humans:
                    self.inputs[pid].press(str(msg["action"]).upper())
        elif kind == "control":
            await self.control(msg)
        elif kind == "get_results":
            path = self.results_dir / "summary.json"
            def read_summary() -> Any:
                return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

            summary = await asyncio.to_thread(read_summary)
            await self.send({"type": "results", "summary": summary})
        elif kind == "list_replays":
            items = await asyncio.to_thread(self.replay_names)
            await self.send({"type": "replays", "items": items})
        elif kind == "get_replay":
            name = str(msg["name"])
            if Path(name).name != name or not name.endswith(".json"):
                raise ValueError("nazwa powtórki musi być nazwą pliku .json")
            replay_dir = self.results_dir / "replays"
            path = replay_dir / name
            if not path.is_file():
                raise ValueError(f"nie ma powtórki {name}")

            def read_replay() -> str:
                with path.open("rb") as replay_file:
                    content = replay_file.read(MAX_REPLAY_SIZE_BYTES + 1)
                if len(content) > MAX_REPLAY_SIZE_BYTES:
                    raise ValueError(f"powtórka {name} przekracza limit rozmiaru")
                replay_json = content.decode("utf-8")

                def reject_nonstandard_constant(value: str) -> None:
                    raise ValueError(f"niepoprawna wartość JSON: {value}")

                json.loads(replay_json, parse_constant=reject_nonstandard_constant)
                return replay_json

            try:
                replay_json = await asyncio.to_thread(read_replay)
            except OSError as e:
                raise ValueError(f"nie można odczytać powtórki {name}: {e}") from e
            replay_message = (
                '{"type":"replay","name":'
                + json.dumps(name, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
                + ',"data":'
                + replay_json
                + '}'
            )
            await self.ws.send(replay_message)
        elif kind == "tournament":
            await self._cancel_and_wait(self.tournament)
            self.tournament = asyncio.create_task(self._run_background(lambda: self.run_tournament(msg)))
        elif kind == "preview_board":
            await self.handle_preview(msg)
        else:
            raise ValueError(f"nieznany typ wiadomości {kind!r}")

    async def control(self, msg: dict[str, Any]) -> None:
        cmd = msg["cmd"]
        if self.rt is not None:
            if cmd in ("pause", "resume", "overlays"):
                self.rt.control(msg)
                return
            if cmd == "stop":
                await self._cancel_and_wait(self.game)
                await self._cancel_and_wait(self.tournament)
                self.rt = None
                self.wake.set()
                return
            raise ValueError(f"polecenie {cmd!r} nie jest obsługiwane w trybie realtime")
        if cmd == "overlays":
            self.overlays = {"danger": bool(msg.get("danger", False)), "plans": bool(msg.get("plans", False))}
            return
        if cmd == "pause":
            self.paused = True
        elif cmd == "resume":
            self.paused = False
        elif cmd == "step":
            self.paused = True
            self.step_once = True
        elif cmd == "speed":
            self.tps = self._validated_tps(msg["value"])
        elif cmd == "stop":
            await self._cancel_and_wait(self.game)
            await self._cancel_and_wait(self.tournament)
            self.rt = None
        else:
            raise ValueError(f"nieznane polecenie {cmd!r}")
        self.wake.set()

    @staticmethod
    def _validated_tps(value: Any) -> float:
        try:
            tps = float(value)
        except (TypeError, ValueError, OverflowError) as e:
            raise ValueError("tps musi być dodatnią, skończoną liczbą") from e
        if not math.isfinite(tps):
            raise ValueError("tps musi być skończoną liczbą")
        return min(MAX_TPS, max(0.5, tps))

    def replay_names(self) -> list[str]:
        directory = self.results_dir / "replays"
        if not directory.exists():
            return []
        entries: list[tuple[float, str]] = []
        try:
            with os.scandir(directory) as it:
                for entry in it:
                    if entry.is_file() and entry.name.endswith(".json"):
                        try:
                            mtime = entry.stat().st_mtime
                        except OSError:
                            mtime = 0.0
                        entries.append((mtime, entry.name))
        except OSError:
            return []
        entries.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return [name for _, name in entries]

    @staticmethod
    async def _cancel_and_wait(task: asyncio.Task | None) -> None:
        if task is None:
            return
        if not task.done():
            task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    # --- gra na żywo ---

    async def play_realtime(self, match: RealtimeMatch) -> None:
        try:
            await match.run()
        except (asyncio.CancelledError, ConnectionClosed):
            pass
        except Exception as e:
            await self.report(e)

    async def play(self, msg: dict[str, Any]) -> None:
        names = parse_player_names(msg, allow_human=True)
        seed = int(msg.get("seed", 1))
        cfg = load_config().with_match_overrides(msg)
        self.paused = False
        self.inputs = [HumanInput() for _ in names]
        self.humans = [pid for pid, n in enumerate(names) if n == "human"]
        labels = labels_for(names)
        n = len(names)
        custom_grid = msg.get("custom_grid")
        if custom_grid:
            error = validate_custom_grid(custom_grid, cfg.width, cfg.height, n_players=n)
            if error:
                await self.send({"type": "error", "message": error})
                return
            state = from_layout(custom_grid, cfg=cfg, seed=seed, populate_boxes=True, n_players=n)
        else:
            state = new_game(cfg, seed, n_players=n)
        for player, name in zip(state.players, names):
            player.kind = name

        # Natychmiast wyślij klatkę 0 z planszą, aby UI w Godocie pokazało grę w 0 ms bez czekania na AI
        initial_debug = {
            "danger": {}, "plans": {}, "values": {}, "modes": {},
            "families": {}, "compute": {}, "rationales": {},
        }
        await self.send(state_to_dict(state, [], initial_debug, labels))

        bots = await asyncio.to_thread(make_bots, names, cfg, seed)
        frames: list[dict[str, Any]] = []
        events: list[dict[str, Any]] = []
        compute_traces: list[list[dict[str, Any]]] = [[] for _ in names]
        families = [FAMILIES.get(n, "") if n != "human" else "human" for n in names]

        def decide(include_danger: bool) -> tuple[list[Action | None], dict[str, Any]]:
            actions: list[Action | None] = []
            for pid, b in enumerate(bots):
                if b is None:
                    actions.append(None)
                    continue
                t_act = time.perf_counter()
                actions.append(b.act(state, pid))
                enrich_wall_ms(b, (time.perf_counter() - t_act) * 1000)
                info = b.debug or {}
                compute = dict(info.get("compute") or {})
                if state.players[pid].alive:
                    compute_traces[pid].append(compute)
            known = [a if a is not None else Action.STAY for a in actions]
            debug = debug_payload(state, cfg, bots, known, include_danger=include_danger)
            for pid in self.humans:
                debug["actions"].pop(str(pid), None)
            return actions, debug

        try:
            while not state.done:
                t0 = time.perf_counter()
                actions, debug = await asyncio.to_thread(decide, self.overlays["danger"])
                frame = state_to_dict(state, events, debug, labels)
                frames.append(frame)
                await self.send(frame)
                await self.wait_tick(t0)
                final = [a if a is not None else self.inputs[pid].take() for pid, a in enumerate(actions)]
                events = step(state, final, cfg)
            frame = state_to_dict(
                state, events, debug_payload(state, cfg, [], include_danger=self.overlays["danger"]), labels
            )
            frames.append(frame)
            await self.send(frame)
            totals = []
            for pid in range(len(names)):
                tot = compute_totals(compute_traces[pid])
                tot["name"] = labels[pid]
                tot["family"] = families[pid]
                totals.append(tot)
            meta = {"p1": labels[0], "p2": labels[1], "players": labels, "bots": names, "seed": seed,
                    "winner": state.winner, "ticks": state.tick, "config": cfg.to_dict(), "live": True,
                    "compute_totals": totals}
            tag = "_vs_".join(names)
            replay_path = live_replay_path(self.results_dir / "replays", tag)
            await asyncio.to_thread(save_replay, replay_path, frames, meta)
            await self.send({"type": "game_over", "winner": state.winner, "ticks": state.tick,
                             "stats": {"names": labels, "seed": seed, "compute_totals": totals}})
        except (asyncio.CancelledError, ConnectionClosed):
            pass
        except Exception as e:
            await self.report(e)

    async def report(self, error: Exception) -> None:
        traceback.print_exc()
        try:
            await self.send({"type": "error", "message": f"{type(error).__name__}: {error}"})
        except ConnectionClosed:
            pass

    async def _run_background(self, operation: Callable[[], Awaitable[None]]) -> None:
        try:
            await operation()
        except (asyncio.CancelledError, ConnectionClosed):
            pass
        except Exception as e:
            await self.report(e)

    async def wait_tick(self, t0: float) -> None:
        """Czeka do następnego ticku; w pauzie czeka na `resume` albo `step`."""
        while True:
            if self.step_once:
                self.step_once = False
                return
            if not self.paused:
                left = 1.0 / self.tps - (time.perf_counter() - t0)
                if left <= 0:
                    return
                self.wake.clear()
                try:
                    await asyncio.wait_for(self.wake.wait(), left)
                except TimeoutError:
                    return
                continue
            self.wake.clear()
            await self.wake.wait()

    # --- turniej na żywo ---

    async def handle_preview(self, msg: dict[str, Any]) -> None:
        """Generuje podgląd planszy dla danego seeda i rozmiaru."""
        cfg = load_config().with_match_overrides(msg)
        seed = int(msg.get("seed", 1))
        n_players = int(msg.get("n_players", 2))
        grid = preview_grid(cfg, seed, n_players=n_players)
        box_count = sum(row.count("+") for row in grid)
        floor = generate_floor(str(msg.get("floor", "grass")), cfg.width, cfg.height, seed, n_players=n_players)
        await self.send({
            "type": "preview_board",
            "grid": grid,
            "floor": floor_rows(floor, cfg.width),
            "box_count": box_count,
            "seed": seed,
            "width": cfg.width,
            "height": cfg.height,
        })

    async def run_tournament(self, msg: dict[str, Any]) -> None:
        names = parse_player_names(msg, allow_human=False)
        if len(names) != 2:
            raise ValueError("turniej wymaga dokładnie 2 graczy")
        games = max(1, min(1000, int(msg.get("games", 20))))
        seed = int(msg.get("seed", 1))
        engine = str(msg.get("engine", "classic"))
        if engine not in ("classic", "realtime"):
            raise ValueError(f"nieznany silnik turnieju {engine!r}")
        labels = labels_for(names)
        wins, draws, ticks = [0, 0], 0, 0
        out_of_domain = engine == "classic" and "pure_ai" in names
        try:
            if engine == "realtime":
                from bomberman.experiments.metrics import play_realtime_measured
                from bomberman.realtime.config import load_realtime_config
                from bomberman.realtime.serialize import logical_tick

                rt_keys = ("width", "height", "box_density", "bomb_timer", "bomb_radius",
                           "floor", "match_seconds", "powerups")
                overrides = {k: msg[k] for k in rt_keys if k in msg}
                overrides.setdefault("match_seconds", 60.0)
                rt_cfg = load_realtime_config().with_match_overrides(overrides)
                for i in range(games):
                    seats = [0, 1] if i % 2 == 0 else [1, 0]
                    seat_names = [names[s] for s in seats]
                    bots = await asyncio.to_thread(make_bots, seat_names, rt_cfg.game, seed + i)
                    game, _ = await asyncio.to_thread(play_realtime_measured, rt_cfg, bots, seed + i)
                    ticks += logical_tick(game)
                    if game.winner == -1 or game.winner is None:
                        draws += 1
                    else:
                        wins[seats[game.winner]] += 1
                    await self.send({"type": "tournament_progress", "done": i + 1, "total": games,
                                     "stats": {"names": labels, "wins": wins, "draws": draws,
                                               "avg_ticks": round(ticks / (i + 1), 1),
                                               "engine": engine, "out_of_domain": False}})
            else:
                cfg = load_config().with_match_overrides(msg)
                for i in range(games):
                    seats = [0, 1] if i % 2 == 0 else [1, 0]
                    seat_names = [names[s] for s in seats]
                    bots = await asyncio.to_thread(make_bots, seat_names, cfg, seed + i)
                    state, _ = await asyncio.to_thread(play_measured, cfg, bots, seed + i)
                    ticks += state.tick
                    if state.winner == -1:
                        draws += 1
                    else:
                        wins[seats[state.winner]] += 1
                    await self.send({"type": "tournament_progress", "done": i + 1, "total": games,
                                     "stats": {"names": labels, "wins": wins, "draws": draws,
                                               "avg_ticks": round(ticks / (i + 1), 1),
                                               "engine": engine, "out_of_domain": out_of_domain}})
        except (asyncio.CancelledError, ConnectionClosed):
            pass
        except Exception as e:
            await self.report(e)


async def serve_forever(host: str, port: int, results_dir: Path = RESULTS_DIR,
                        ready: asyncio.Future | None = None) -> None:
    active_connections = 0

    async def handler(ws: ServerConnection) -> None:
        nonlocal active_connections
        if active_connections >= MAX_CONNECTIONS:
            await ws.close(code=1013, reason="osiągnięto limit połączeń")
            return
        active_connections += 1
        try:
            sock = ws.transport.get_extra_info("socket") if ws.transport is not None else None
            if sock is not None:
                try:
                    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                except OSError:
                    pass
            try:
                await Session(ws, results_dir).run()
            except ConnectionClosed:
                pass
        finally:
            active_connections -= 1

    # compression=None: kompresja każdej wiadomości to zbędne opóźnienie przy 60 snapshotach na sekundę
    async with serve(handler, host, port, origins=[None, LOCAL_ORIGIN],
                     max_size=2 ** 22, compression=None) as server:
        if ready is not None:
            ready.set_result(server.sockets[0].getsockname()[1])
        await server.serve_forever()


def _detect_local_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def main(host: str = "127.0.0.1", port: int = 8765) -> None:
    if host in ("0.0.0.0", ""):
        print(f"Serwer Bomberman AI: ws://127.0.0.1:{port} oraz "
              f"ws://{_detect_local_ip()}:{port} (Ctrl+C kończy)")
    else:
        print(f"Serwer Bomberman AI: ws://{host}:{port} (Ctrl+C kończy)")
    print("Teraz uruchom projekt godot/ w Godocie (F5).")
    try:
        asyncio.run(serve_forever(host, port))
    except KeyboardInterrupt:
        print("Serwer zatrzymany.")
