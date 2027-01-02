import asyncio
import json
import time

import pytest
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus

import bomberman.server as server_module
from bomberman.__main__ import build_parser
from bomberman.engine.serialize import live_replay_path
from bomberman.server import HumanInput, Session, serve_forever
from bomberman.engine.state import Action
from bomberman.match import parse_player_names


async def _session(results_dir, script, *, origin=None):
    ready = asyncio.get_running_loop().create_future()
    server = asyncio.create_task(serve_forever("127.0.0.1", 0, results_dir, ready))
    port = await ready
    try:
        async with connect(f"ws://127.0.0.1:{port}", origin=origin) as ws:
            return await script(ws)
    finally:
        server.cancel()
        try:
            await server
        except asyncio.CancelledError:
            pass


async def _recv(ws, kind, limit=2000):
    for _ in range(limit):
        msg = json.loads(await asyncio.wait_for(ws.recv(), 10))
        if msg["type"] == kind:
            return msg
    raise AssertionError(f"brak wiadomości {kind}")


def test_serve_cli_defaults_to_loopback_and_has_explicit_network_option():
    parser = build_parser()
    assert parser.parse_args(["serve"]).host == "127.0.0.1"
    assert parser.parse_args(["serve", "--network"]).host == "0.0.0.0"
    assert parser.parse_args(["serve", "--host", "192.168.1.10"]).host == "192.168.1.10"


def test_live_replay_paths_are_unique_within_same_second(tmp_path, monkeypatch):
    monkeypatch.setattr("bomberman.engine.serialize.time.strftime", lambda _: "20270102_120000")
    first = live_replay_path(tmp_path, "human_vs_random")
    second = live_replay_path(tmp_path, "human_vs_random")
    assert first != second


def test_detect_local_ip_closes_socket_on_failure(monkeypatch):
    class FakeSocket:
        closed = False

        def __enter__(self):
            return self

        def __exit__(self, *_):
            self.closed = True

        def connect(self, address):
            raise OSError("no network")

    fake_socket = FakeSocket()
    monkeypatch.setattr(server_module.socket, "socket", lambda *args: fake_socket)
    assert server_module._detect_local_ip() == "127.0.0.1"
    assert fake_socket.closed


def test_server_main_does_not_write_godot_source_file(monkeypatch, tmp_path):
    (tmp_path / "godot").mkdir()
    monkeypatch.setattr(server_module, "PROJECT_ROOT", tmp_path)

    async def fake_serve_forever(host, port):
        assert (host, port) == ("127.0.0.1", 8765)

    monkeypatch.setattr(server_module, "serve_forever", fake_serve_forever)
    server_module.main()
    assert not (tmp_path / "godot" / "server_url.txt").exists()


def test_server_rejects_non_local_websocket_origin(tmp_path):
    async def script(ws):
        await _recv(ws, "hello")

    with pytest.raises(InvalidStatus):
        asyncio.run(_session(tmp_path, script, origin="https://example.com"))


def test_server_limits_active_connections(tmp_path, monkeypatch):
    monkeypatch.setattr(server_module, "MAX_CONNECTIONS", 1)

    async def connect_twice():
        ready = asyncio.get_running_loop().create_future()
        server = asyncio.create_task(serve_forever("127.0.0.1", 0, tmp_path, ready))
        port = await ready
        try:
            async with connect(f"ws://127.0.0.1:{port}") as first:
                await _recv(first, "hello")
                async with connect(f"ws://127.0.0.1:{port}") as second:
                    await asyncio.wait_for(second.wait_closed(), timeout=1)
                    assert second.close_code == 1013
        finally:
            server.cancel()
            with pytest.raises(asyncio.CancelledError):
                await server

    asyncio.run(connect_twice())


def test_server_sends_hello_quickly_and_shuts_down_without_worker(tmp_path, monkeypatch):
    worker_calls = []

    async def record_worker_call(func, *args, **kwargs):
        worker_calls.append(func)

    monkeypatch.setattr(server_module.asyncio, "to_thread", record_worker_call)

    async def connect_and_close():
        ready = asyncio.get_running_loop().create_future()
        server = asyncio.create_task(serve_forever("127.0.0.1", 0, tmp_path, ready))
        port = await ready
        started = time.perf_counter()
        try:
            async with connect(f"ws://127.0.0.1:{port}") as ws:
                hello = json.loads(await asyncio.wait_for(ws.recv(), timeout=1))
                elapsed = time.perf_counter() - started
                assert hello["type"] == "hello"
                assert elapsed < 0.1
        finally:
            server.cancel()
            with pytest.raises(asyncio.CancelledError):
                await server

    asyncio.run(connect_and_close())
    assert worker_calls == []


def test_session_send_rejects_non_finite_json_values(tmp_path):
    class FakeWebSocket:
        async def send(self, message):
            pass

    async def send_non_finite():
        session = Session(FakeWebSocket(), tmp_path)
        with pytest.raises(ValueError):
            await session.send({"time_left": float("inf")})

    asyncio.run(send_non_finite())


def test_classic_speed_control_rejects_nan_over_websocket(tmp_path):
    async def script(ws):
        await _recv(ws, "hello")
        await ws.send(json.dumps({"type": "control", "cmd": "speed", "value": "nan"}))
        return await _recv(ws, "error")

    error = asyncio.run(_session(tmp_path, script))
    assert "skończoną" in error["message"]


def test_start_waits_for_previous_game_to_finish(tmp_path, monkeypatch):
    class FakeWebSocket:
        async def send(self, message):
            pass

    async def fake_play(self, msg):
        await asyncio.Future()

    async def start_twice():
        session = Session(FakeWebSocket(), tmp_path)
        monkeypatch.setattr(Session, "play", fake_play)
        msg = {"type": "start", "p1": "human", "p2": "random"}
        await session.handle(msg)
        previous = session.game
        await asyncio.sleep(0)
        await session.handle(msg)
        current = session.game
        assert previous is not None and previous.done()
        assert current is not None and current is not previous
        await session._cancel_and_wait(current)

    asyncio.run(start_twice())


def test_realtime_control_rejects_classic_only_commands_and_stop_clears_rt(tmp_path):
    class FakeWebSocket:
        async def send(self, message):
            pass

    async def exercise_controls():
        session = Session(FakeWebSocket(), tmp_path)
        session.rt = object()
        with pytest.raises(ValueError, match="realtime"):
            await session.handle({"type": "control", "cmd": "speed", "value": 20})
        with pytest.raises(ValueError, match="realtime"):
            await session.handle({"type": "control", "cmd": "step"})
        assert session.tps == 6.0 and session.step_once is False

        task = asyncio.create_task(asyncio.sleep(60))
        session.game = task
        await session.handle({"type": "control", "cmd": "stop"})
        assert task.done() and session.rt is None

    asyncio.run(exercise_controls())


def test_start_rejects_non_finite_tps_before_replacing_current_game(tmp_path):
    class FakeWebSocket:
        async def send(self, message):
            pass

    async def exercise_start():
        session = Session(FakeWebSocket(), tmp_path)
        previous = asyncio.create_task(asyncio.sleep(60))
        session.game = previous
        with pytest.raises(ValueError, match="skończoną"):
            await session.handle({
                "type": "start", "p1": "human", "p2": "random", "tps": float("nan"),
            })
        assert not previous.done()
        await session._cancel_and_wait(previous)

    asyncio.run(exercise_start())


def test_bot_game_runs_to_game_over_and_saves_replay(tmp_path):
    async def script(ws):
        hello = await _recv(ws, "hello")
        assert "planner" in hello["bots"]
        await ws.send(json.dumps({"type": "start", "p1": "planner", "p2": "random", "seed": 3, "tps": 60}))
        first = await _recv(ws, "state")
        assert first["tick"] == 0 and "danger" in first["debug"]
        over = await _recv(ws, "game_over")
        await ws.send(json.dumps({"type": "list_replays"}))
        return over, await _recv(ws, "replays")

    over, replays = asyncio.run(_session(tmp_path, script))
    assert over["winner"] in (-1, 0, 1)
    assert len(replays["items"]) == 1 and replays["items"][0].startswith("live_")


def test_human_input_moves_player(tmp_path):
    async def script(ws):
        await _recv(ws, "hello")
        await ws.send(json.dumps({"type": "start", "p1": "human", "p2": "random", "seed": 1, "tps": 20}))
        await _recv(ws, "state")
        await ws.send(json.dumps({"type": "input", "action": "RIGHT"}))
        for _ in range(50):
            s = await _recv(ws, "state")
            if s["players"][0]["x"] > 1.0 or s["done"]:
                return s
        return s

    s = asyncio.run(_session(tmp_path, script))
    assert s["players"][0]["x"] > 1.0, "gracz po naciśnięciu RIGHT przesuwa się w prawo"


@pytest.mark.parametrize("player", [99, -1])
def test_classic_input_rejects_out_of_range_player_without_mutating_inputs(tmp_path, player):
    class FakeWebSocket:
        async def send(self, message):
            pass

    async def send_input():
        session = Session(FakeWebSocket(), tmp_path)
        session.humans = [0, 1]
        with pytest.raises(ValueError, match="indeks gracza"):
            await session.handle({"type": "input", "player": player, "action": "BOMB"})
        assert all(not input_buffer.bomb for input_buffer in session.inputs)

    asyncio.run(send_input())


@pytest.mark.parametrize("player", [99, -1])
def test_classic_input_error_keeps_websocket_open(tmp_path, player):
    async def script(ws):
        await _recv(ws, "hello")
        await ws.send(json.dumps({"type": "start", "p1": "human", "p2": "human"}))
        await _recv(ws, "state")
        await ws.send(json.dumps({"type": "input", "player": player, "action": "BOMB"}))
        error = await _recv(ws, "error")
        await ws.send(json.dumps({"type": "get_results"}))
        return error, await _recv(ws, "results")

    error, results = asyncio.run(_session(tmp_path, script))
    assert error["type"] == "error"
    assert results["type"] == "results"


def test_errors_and_results(tmp_path):
    (tmp_path / "summary.json").write_text('{"charts": []}', encoding="utf-8")

    async def script(ws):
        await _recv(ws, "hello")
        await ws.send(json.dumps({"type": "start", "p1": "nobody"}))
        err = await _recv(ws, "error")
        await ws.send(json.dumps({"type": "get_results"}))
        return err, await _recv(ws, "results")

    err, results = asyncio.run(_session(tmp_path, script))
    assert "nobody" in err["message"]
    assert results["summary"] == {"charts": []}


@pytest.mark.parametrize("name", ["", ".", "/", "..", "a/b/..", "not_json.txt", "directory.json"])
def test_get_replay_rejects_invalid_names_and_keeps_connection_open(tmp_path, name):
    replay_dir = tmp_path / "replays"
    replay_dir.mkdir()
    (replay_dir / "directory.json").mkdir()

    async def script(ws):
        await _recv(ws, "hello")
        await ws.send(json.dumps({"type": "get_replay", "name": name}))
        error = await asyncio.wait_for(_recv(ws, "error"), timeout=1)
        await ws.send(json.dumps({"type": "get_results"}))
        return error, await _recv(ws, "results")

    error, results = asyncio.run(_session(tmp_path, script))
    assert error["type"] == "error"
    assert results["type"] == "results"


def test_get_replay_rejects_files_over_size_limit(tmp_path):
    replay_dir = tmp_path / "replays"
    replay_dir.mkdir()
    oversized = replay_dir / "oversized.json"
    with oversized.open("wb") as replay_file:
        replay_file.truncate(16 * 1024 * 1024 + 1)

    async def script(ws):
        await _recv(ws, "hello")
        await ws.send(json.dumps({"type": "get_replay", "name": oversized.name}))
        return await _recv(ws, "error")

    error = asyncio.run(_session(tmp_path, script))
    assert error["type"] == "error"
    assert "limit" in error["message"]


def test_get_replay_reads_json_file(tmp_path):
    replay_dir = tmp_path / "replays"
    replay_dir.mkdir()
    (replay_dir / "saved.json").write_text('{ "frames" : [ ] }', encoding="utf-8")

    async def script(ws):
        await _recv(ws, "hello")
        await ws.send(json.dumps({"type": "get_replay", "name": "saved.json"}))
        raw_replay = await asyncio.wait_for(ws.recv(), timeout=10)
        return json.loads(raw_replay), raw_replay

    replay, raw_replay = asyncio.run(_session(tmp_path, script))
    assert replay["name"] == "saved.json"
    assert replay["data"] == {"frames": []}
    assert '"data":{ "frames" : [ ] }' in raw_replay


def test_get_replay_reports_invalid_json_and_keeps_connection_open(tmp_path):
    replay_dir = tmp_path / "replays"
    replay_dir.mkdir()
    (replay_dir / "broken.json").write_text('{"frames":', encoding="utf-8")

    async def script(ws):
        await _recv(ws, "hello")
        await ws.send(json.dumps({"type": "get_replay", "name": "broken.json"}))
        error = await _recv(ws, "error")
        await ws.send(json.dumps({"type": "get_results"}))
        return error, await _recv(ws, "results")

    error, results = asyncio.run(_session(tmp_path, script))
    assert error["type"] == "error"
    assert "JSON" in error["message"] or "Expecting" in error["message"]
    assert results["type"] == "results"


@pytest.mark.parametrize("players", [[], "planner"])
def test_parse_player_names_rejects_invalid_players_field(players):
    with pytest.raises(ValueError):
        parse_player_names({"players": players})


@pytest.mark.parametrize("payload", [
    {"type": "start", "players": ["random", "random"], "width": 8},
    {"type": "start", "players": ["random", "random"], "seed": "invalid"},
    {"type": "tournament", "p1": "random", "p2": "random", "engine": "bogus"},
])
def test_background_operation_errors_are_reported(tmp_path, payload):
    async def script(ws):
        await _recv(ws, "hello")
        await ws.send(json.dumps(payload))
        return await asyncio.wait_for(_recv(ws, "error"), timeout=1)

    error = asyncio.run(_session(tmp_path, script))
    assert error["type"] == "error"


def test_tournament_progress(tmp_path):
    async def script(ws):
        await _recv(ws, "hello")
        await ws.send(json.dumps({"type": "tournament", "p1": "randomsafe", "p2": "random", "games": 4}))
        msg = None
        while msg is None or msg["done"] < 4:
            msg = await _recv(ws, "tournament_progress")
        return msg

    msg = asyncio.run(_session(tmp_path, script))
    assert set(msg) == {"type", "done", "total", "stats"}
    assert msg["type"] == "tournament_progress"
    stats = msg["stats"]
    assert set(stats) == {"names", "wins", "draws", "avg_ticks", "engine", "out_of_domain"}
    assert isinstance(stats["names"], list)
    assert isinstance(stats["wins"], list) and len(stats["wins"]) == 2
    assert isinstance(stats["draws"], int)
    assert isinstance(stats["avg_ticks"], (int, float))
    assert stats["engine"] == "classic"
    assert isinstance(stats["out_of_domain"], bool)
    assert sum(stats["wins"]) + stats["draws"] == 4


def test_tournament_uses_players_list(tmp_path):
    async def script(ws):
        await _recv(ws, "hello")
        await ws.send(json.dumps({
            "type": "tournament",
            "players": ["random", "randomsafe"],
            "p1": "human",
            "games": 2,
        }))
        msg = None
        while msg is None or msg["done"] < 2:
            msg = await _recv(ws, "tournament_progress")
        return msg

    msg = asyncio.run(_session(tmp_path, script))
    assert msg["stats"]["names"] == ["Random", "RandomSafe"]


@pytest.mark.parametrize("payload", [
    {"type": "tournament", "p1": "human", "p2": "random"},
    {"type": "tournament", "players": ["random", "randomsafe", "random"]},
])
def test_tournament_rejects_humans_and_more_than_two_players(tmp_path, payload):
    async def script(ws):
        await _recv(ws, "hello")
        await ws.send(json.dumps(payload))
        return await asyncio.wait_for(_recv(ws, "error"), timeout=1)

    error = asyncio.run(_session(tmp_path, script))
    assert error["type"] == "error"


def test_human_input_semantics():
    h = HumanInput()
    h.press("LEFT")
    h.press("STAY")
    assert h.take() == Action.LEFT, "krótkie wciśnięcie między tickami też się liczy"
    assert h.take() == Action.STAY
    h.press("UP")
    assert h.take() == Action.UP and h.take() == Action.UP, "trzymany ruch trwa"
    h.press("BOMB")
    assert h.take() == Action.BOMB and h.take() == Action.UP


def test_server_preview_board(tmp_path):
    async def script(ws):
        hello = await _recv(ws, "hello")
        await ws.send(json.dumps({
            "type": "preview_board", "seed": 42, "width": 11, "height": 11, "floor": "mixed",
        }))
        return hello, await _recv(ws, "preview_board")

    hello, msg = asyncio.run(_session(tmp_path, script))
    assert set(hello) == {"type", "version", "bots", "labels", "families"}
    assert hello["type"] == "hello"
    assert isinstance(hello["version"], str)
    assert isinstance(hello["bots"], list)
    assert isinstance(hello["labels"], dict)
    assert isinstance(hello["families"], dict)
    assert set(msg) == {"type", "grid", "floor", "box_count", "seed", "width", "height"}
    assert msg["type"] == "preview_board"
    assert msg["width"] == 11
    assert msg["height"] == 11
    assert msg["seed"] == 42
    assert isinstance(msg["box_count"], int)
    for key in ("grid", "floor"):
        assert isinstance(msg[key], list) and len(msg[key]) == msg["height"]
        assert all(isinstance(row, str) and len(row) == msg["width"] for row in msg[key])
    assert all(ch in "#+.ABCD" for row in msg["grid"] for ch in row)
    assert all(ch in "gis" for row in msg["floor"] for ch in row)


def test_server_start_with_custom_size_and_timer(tmp_path):
    async def script(ws):
        await _recv(ws, "hello")
        await ws.send(json.dumps({
            "type": "start",
            "p1": "human",
            "p2": "random",
            "seed": 5,
            "tps": 60,
            "width": 11,
            "height": 11,
            "box_density": 0.2,
            "bomb_timer": 6,
            "bomb_radius": 3,
            "physics": {"moving_obstacles": True},
        }))
        first = await _recv(ws, "state")
        await ws.send(json.dumps({"type": "input", "action": "BOMB", "player": 0}))
        second = None
        while second is None or not second["bombs"]:
            second = await _recv(ws, "state")
        return first, second

    first, after_bomb = asyncio.run(_session(tmp_path, script))
    assert set(first) == {
        "type", "tick", "width", "height", "grid", "players", "bombs", "obstacles",
        "flames", "flame_timers", "events", "done", "winner", "debug",
    }
    assert first["type"] == "state"
    assert isinstance(first["tick"], int)
    assert first["width"] == 11
    assert first["height"] == 11
    assert len(first["grid"]) == first["height"]
    assert all(isinstance(row, str) and len(row) == first["width"] for row in first["grid"])
    assert isinstance(first["players"], list) and len(first["players"]) == 2
    player = first["players"][0]
    assert {
        "id", "x", "y", "vx", "vy", "alive", "stunned", "kind", "name", "knocked_tick",
    } <= set(player)
    assert isinstance(player["id"], int)
    assert all(isinstance(player[key], (int, float)) for key in ("x", "y", "vx", "vy"))
    assert isinstance(player["alive"], bool) and isinstance(player["stunned"], bool)
    assert isinstance(player["kind"], str) and isinstance(player["knocked_tick"], int)
    assert isinstance(first["bombs"], list)
    assert isinstance(first["obstacles"], list)
    assert isinstance(first["flames"], list)
    assert isinstance(first["flame_timers"], dict)
    assert isinstance(first["events"], list)
    assert isinstance(first["done"], bool)
    assert first["winner"] is None or isinstance(first["winner"], int)
    assert set(first["debug"]) == {
        "danger", "plans", "values", "modes", "families", "compute", "rationales",
    }
    assert first["obstacles"]
    obstacle = first["obstacles"][0]
    assert {"id", "x", "y", "vx", "vy", "cells"} <= set(obstacle)
    assert isinstance(obstacle["cells"], list) and all(
        isinstance(cell, list) and len(cell) == 2 for cell in obstacle["cells"]
    )
    assert after_bomb["bombs"]
    bomb = after_bomb["bombs"][0]
    assert {"id", "x", "y", "vx", "vy", "timer", "owner", "radius", "moved"} <= set(bomb)
    assert all(isinstance(bomb[key], (int, float)) for key in ("x", "y", "vx", "vy", "timer", "radius"))
    assert isinstance(bomb["moved"], bool)
    assert set(after_bomb["debug"]) == set(first["debug"]) | {"actions"}


def test_server_rejects_physics_config_overrides_from_client(tmp_path):
    async def script(ws):
        await _recv(ws, "hello")
        await ws.send(json.dumps({
            "type": "start",
            "p1": "randomsafe",
            "p2": "random",
            "physics": {"enforce_safe_bomb_limit": False},
        }))
        return await _recv(ws, "error")

    error = asyncio.run(_session(tmp_path, script))
    assert "enforce_safe_bomb_limit" in error["message"]


def test_server_rejects_three_humans(tmp_path):
    async def script(ws):
        await _recv(ws, "hello")
        await ws.send(json.dumps({
            "type": "start",
            "players": ["human", "human", "human"],
            "seed": 1,
            "tps": 30,
        }))
        return await _recv(ws, "error")

    err = asyncio.run(_session(tmp_path, script))
    assert "2" in err["message"] or "ludzi" in err["message"]


def test_server_three_bots_classic_ffa(tmp_path):
    async def script(ws):
        await _recv(ws, "hello")
        await ws.send(json.dumps({
            "type": "start",
            "players": ["randomsafe", "random", "random"],
            "seed": 2,
            "tps": 60,
        }))
        first = await _recv(ws, "state")
        over = await _recv(ws, "game_over")
        return first, over

    first, over = asyncio.run(_session(tmp_path, script))
    assert len(first["players"]) == 3
    assert over["winner"] in (-1, 0, 1, 2)


def test_server_four_bots_realtime_ffa(tmp_path):
    async def script(ws):
        await _recv(ws, "hello")
        await ws.send(json.dumps({
            "type": "start",
            "engine": "realtime",
            "players": ["random", "random", "random", "random"],
            "seed": 4,
            "match_seconds": 8,
            "floor": "grass",
        }))
        await _recv(ws, "map")
        snap = await _recv(ws, "snapshot")
        # czekamy dłużej: match ma 0.4 s start delay + do 8 s gry
        over = None
        for _ in range(8000):
            msg = json.loads(await asyncio.wait_for(ws.recv(), 15))
            if msg["type"] == "game_over":
                over = msg
                break
        return snap, over

    snap, over = asyncio.run(_session(tmp_path, script))
    assert len(snap["players"]) == 4
    assert over is not None
    assert over["winner"] in (-1, 0, 1, 2, 3)


def test_server_preview_n_players(tmp_path):
    async def script(ws):
        await _recv(ws, "hello")
        await ws.send(json.dumps({
            "type": "preview_board", "seed": 1, "width": 9, "height": 9, "n_players": 4,
        }))
        return await _recv(ws, "preview_board")

    msg = asyncio.run(_session(tmp_path, script))
    flat = "".join(msg["grid"])
    assert all(ch in flat for ch in "ABCD")


def test_tournament_realtime_engine(tmp_path):
    async def script(ws):
        await _recv(ws, "hello")
        await ws.send(json.dumps({
            "type": "tournament", "p1": "randomsafe", "p2": "random",
            "games": 2, "engine": "realtime", "match_seconds": 5.0,
        }))
        msg = None
        while msg is None or msg["done"] < 2:
            msg = await _recv(ws, "tournament_progress")
        return msg

    msg = asyncio.run(_session(tmp_path, script))
    assert set(msg) == {"type", "done", "total", "stats"}
    assert msg["type"] == "tournament_progress"
    stats = msg["stats"]
    assert set(stats) == {"names", "wins", "draws", "avg_ticks", "engine", "out_of_domain"}
    assert stats["engine"] == "realtime"
    assert stats["out_of_domain"] is False
    assert sum(stats["wins"]) + stats["draws"] == 2
