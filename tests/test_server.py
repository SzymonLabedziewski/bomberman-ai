import asyncio
import json

from websockets.asyncio.client import connect

from bomberman.server import HumanInput, serve_forever
from bomberman.engine.state import Action


async def _session(results_dir, script):
    ready = asyncio.get_running_loop().create_future()
    server = asyncio.create_task(serve_forever("127.0.0.1", 0, results_dir, ready))
    port = await ready
    try:
        async with connect(f"ws://127.0.0.1:{port}") as ws:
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


def test_tournament_progress(tmp_path):
    async def script(ws):
        await _recv(ws, "hello")
        await ws.send(json.dumps({"type": "tournament", "p1": "randomsafe", "p2": "random", "games": 4}))
        msg = None
        while msg is None or msg["done"] < 4:
            msg = await _recv(ws, "tournament_progress")
        return msg

    msg = asyncio.run(_session(tmp_path, script))
    stats = msg["stats"]
    assert sum(stats["wins"]) + stats["draws"] == 4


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
        await _recv(ws, "hello")
        await ws.send(json.dumps({"type": "preview_board", "seed": 42, "width": 11, "height": 11}))
        return await _recv(ws, "preview_board")

    msg = asyncio.run(_session(tmp_path, script))
    assert msg["width"] == 11
    assert msg["height"] == 11
    assert msg["seed"] == 42
    assert len(msg["grid"]) == 11
    assert "box_count" in msg


def test_server_start_with_custom_size_and_timer(tmp_path):
    async def script(ws):
        await _recv(ws, "hello")
        await ws.send(json.dumps({
            "type": "start",
            "p1": "randomsafe",
            "p2": "random",
            "seed": 5,
            "tps": 60,
            "width": 11,
            "height": 11,
            "bomb_timer": 6,
            "bomb_radius": 3,
        }))
        first = await _recv(ws, "state")
        return first

    first = asyncio.run(_session(tmp_path, script))
    assert first["width"] == 11
    assert first["height"] == 11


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
    stats = msg["stats"]
    assert stats["engine"] == "realtime"
    assert stats["out_of_domain"] is False
    assert sum(stats["wins"]) + stats["draws"] == 2
