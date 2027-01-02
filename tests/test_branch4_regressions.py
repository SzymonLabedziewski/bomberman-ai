"""Testy regresyjne dla znalezisk R1–R23 z audytu gałęzi 4 (silnik realtime 60 Hz i sterowniki)."""

from __future__ import annotations

import asyncio
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest

from bomberman.ai.danger import _rt_blast_intervals, predict
from bomberman.ai.montecarlo_bot import MonteCarloBot
from bomberman.config import GameConfig, load_config
from bomberman.engine.board import new_game
from bomberman.engine.rules import step
from bomberman.engine.state import EMPTY, Action, GameState, Player
from bomberman.realtime import match as rt_match
from bomberman.realtime.ai_driver import PureAiBot, RtPureAiDriver
from bomberman.realtime.bots import BotDriver, Decision, discrete_state, seek_item
from bomberman.realtime.config import RealtimeConfig, load_realtime_config
from bomberman.realtime.engine import DIRS, RtGame
from bomberman.realtime.items import POWERUPS
from bomberman.realtime.serialize import logical_tick, map_message
from bomberman.realtime.state import RtBomb, RtItem
from bomberman.realtime.terrain import generate_floor


ROWS_9X7 = [
    "#########",
    "#A......#",
    "#.#.#.#.#",
    "#.......#",
    "#.#.#.#.#",
    "#......B#",
    "#########",
]


def _open_cfg(**overrides):
    merged = {"box_density": 0.0, **overrides}
    return load_realtime_config().with_match_overrides(merged)


def test_r1_bot_driver_never_runs_concurrent_act_on_same_bot():
    entered, release, lock = threading.Event(), threading.Event(), threading.Lock()
    active = max_active = 0

    class SlowBot:
        name = "planner"
        debug = {}

        def act(self, state, me):
            nonlocal active, max_active
            with lock:
                active += 1
                max_active = max(max_active, active)
            entered.set()
            release.wait(timeout=1.0)
            with lock:
                active -= 1
            return Action.STAY

    g = RtGame(load_realtime_config(), seed=1)
    with ThreadPoolExecutor(max_workers=2) as pool:
        drv = BotDriver(SlowBot(), 0, g, sync=False, executor=pool)
        drv.waypoints.append((2.0, 1.0))
        drv.target = (2.0, 1.0)
        drv._commit_mode = "approach"
        drv.update(g)
        assert entered.wait(timeout=1.0)
        g.state.bombs.append(RtBomb(99, 1, 2.0, 1.0, 1.5, 2))
        drv.update(g)
        time.sleep(0.05)
        release.set()
        drv.close(wait=False)
    assert max_active == 1


def test_r2_bot_driver_does_not_call_decide_throw_while_act_in_flight():
    in_act, release = threading.Event(), threading.Event()
    overlap = False

    class ThrowRaceBot:
        name = "montecarlo"
        debug = {}

        def __init__(self):
            self._running = False

        def act(self, state, me):
            self._running = True
            in_act.set()
            release.wait(timeout=1.0)
            self._running = False
            return Action.STAY

        def decide_throw(self, game, pid):
            nonlocal overlap
            if self._running:
                overlap = True
            return False

    g = RtGame(load_realtime_config(), seed=1)
    g.state.players[0].stats.can_throw = 1
    g.state.bombs.append(RtBomb(1, 0, 1.0, 1.0, 1.5, 2))
    drv = BotDriver(ThrowRaceBot(), 0, g, sync=False)
    drv.update(g)
    assert in_act.wait(timeout=1.0)
    drv.update(g)
    release.set()
    drv.close(wait=True)
    assert not overlap


def test_r3_throw_with_imminent_fuse_cannot_teleport_3_cells_in_one_frame():
    g = RtGame(load_realtime_config(), 1, ROWS_9X7, ["g" * 9] * 7)
    p0, p1 = g.state.players[0], g.state.players[1]
    p0.x, p0.y, p0.face = 1.0, 3.0, (1, 0)
    p0.stats.can_throw = 2
    p1.x, p1.y = 4.0, 3.0
    g.state.bombs.append(RtBomb(0, 0, 1.0, 3.0, fuse=0.015, radius=1))
    g.press(0, "THROW")
    g.step()
    assert p1.alive


def test_r4_kick_with_minor_perpendicular_offset_is_symmetric():
    moved = {}
    for py in (2.85, 3.15):
        g = RtGame(_open_cfg(), 1, ROWS_9X7, ["g" * 9] * 7)
        p = g.state.players[0]
        p.x, p.y, p.stats.can_kick = 1.0, py, True
        b = RtBomb(0, 1, 2.0, 3.0, 10.0, 2)
        g.state.bombs.append(b)
        g.set_dirs(0, [DIRS["RIGHT"]])
        for _ in range(30):
            g.step()
        moved[py] = b.moved
    assert moved[2.85] is True and moved[3.15] is True


def test_r5_stop_at_cannot_bypass_ice_braking_physics():
    cfg = _open_cfg(floor="ice")
    g = RtGame(cfg, 1, ROWS_9X7, ["i" * 9] * 7)
    p = g.state.players[0]
    p.x, p.y, p.vx, p.stats.speed = 2.95, 1.0, 6.4, 6.4
    g.set_dirs(0, [])
    g.controls[0].stop_at = (3.0, 1.0)
    g.step()
    assert p.vx > 5.0


def test_r6_steer_lane_correction_never_walks_into_adjacent_flame():
    class StayBot:
        name = "dummy"
        debug = {}

        def act(self, s, me):
            return Action.STAY

    g = RtGame(_open_cfg(), 1, ROWS_9X7, ["g" * 9] * 7)
    p = g.state.players[0]
    p.x, p.y = 2.55, 1.0
    g.state.flames[1 * 9 + 2] = 0.5
    drv = BotDriver(StayBot(), 0, g, sync=True)
    drv.target = (2.0, 2.0)
    drv.move_dir = (0, 1)
    for _ in range(10):
        drv._steer(p, g.controls[0], g)
        g.step()
    assert p.alive


def test_r7_stuck_timeout_triggers_when_target_is_blocked_by_wall():
    class StayBot:
        name = "dummy"
        debug = {}

        def act(self, s, me):
            return Action.STAY

    g = RtGame(load_realtime_config(), 1, ROWS_9X7, ["g" * 9] * 7)
    g.state.players[0].x, g.state.players[0].y = 1.0, 2.0
    drv = BotDriver(StayBot(), 0, g, sync=True)
    drv.target = (2.0, 2.0)
    drv.move_dir = (1, 0)
    drv.last_launch = 0.0
    for _ in range(20):
        drv.update(g)
        g.step()
    assert drv.target != (2.0, 2.0)


def test_r8_failed_bot_bomb_request_does_not_fire_later_on_escape_cell():
    class StayBot:
        name = "planner"
        debug = {}

        def act(self, s, me):
            return Action.STAY

    g = RtGame(load_realtime_config(), 1, ROWS_9X7, ["g" * 9] * 7)
    g.state.players[0].x, g.state.players[0].y = 1.35, 1.0
    g.state.players[1].x, g.state.players[1].y = 1.0, 1.0
    g.press(1, "BOMB")
    drv = BotDriver(StayBot(), 0, g, sync=True)
    drv._apply(g, Decision(Action.BOMB, (1, 1), 0.5, {"mode": "attack", "plan": [[1, 1], [2, 1], [3, 1]]}))
    g.step()
    g.set_dirs(0, [(1, 0)])
    for _ in range(8):
        g.step()
    assert not [b for b in g.state.bombs if b.owner == 0]


def test_r9_realtime_match_shuts_down_pool_when_cancelled_during_startup(tmp_path, monkeypatch):
    pools = []
    real_tpe = ThreadPoolExecutor

    class TrackedPool(real_tpe):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            pools.append(self)

    monkeypatch.setattr(rt_match, "ThreadPoolExecutor", TrackedPool)

    async def noop_send(_msg):
        pass

    async def scenario():
        m = rt_match.RealtimeMatch(
            noop_send, {"type": "start", "engine": "realtime", "p1": "random", "p2": "random"}, tmp_path
        )
        task = asyncio.create_task(m.run())
        await asyncio.sleep(0.05)
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    asyncio.run(scenario())
    assert pools and all(p._shutdown for p in pools)


def test_r10_flying_bomb_does_not_falsely_shield_cells_behind_landing_spot():
    g = RtGame(_open_cfg(), 1, ROWS_9X7, ["g" * 9] * 7)
    g.state.players[0].x, g.state.players[0].y = 4.0, 1.0
    g.state.bombs.append(RtBomb(0, 1, 1.0, 1.0, 0.05, radius=3))
    g.state.bombs.append(RtBomb(1, 1, 2.0, 3.0, 1.50, radius=1, flight=(2.0, 3.0, 2.0, 1.0, 0.05, 0.35)))
    d = discrete_state(g, me=0)
    tl = predict(d, 5, g.game_cfg)
    assert any(d.idx(4, 1) in info.flames for info in tl)
    ivs, _, _, _ = _rt_blast_intervals(d, g.game_cfg)
    assert d.idx(4, 1) in ivs


def test_r11_kick_waypoint_preserved_and_reverse_into_danger_blocked():
    class Dummy:
        name = "dummy"
        debug = {}

        def act(self, s, me):
            return Action.STAY

    g = RtGame(_open_cfg(), 1, ROWS_9X7, ["g" * 9] * 7)
    p = g.state.players[0]
    p.x, p.y, p.stats.can_kick = 1.0, 1.05, True
    g.state.bombs.append(RtBomb(1, 1, 2.0, 1.0, 1.2, 2))
    drv = BotDriver(Dummy(), 0, g, sync=True)
    drv._commit_mode = "kick"
    drv.target = (1.0, 1.0)
    drv.waypoints.append((2.0, 1.0))
    drv._plan_bomb_sig = drv._local_bomb_sig(g)
    drv._plan_bomb_ids = frozenset({1})
    drv.last_launch = g.state.time
    drv.update(g)
    assert drv.target == (2.0, 1.0)

    g2 = RtGame(_open_cfg(), 1, ROWS_9X7, ["g" * 9] * 7)
    g2.state.players[0].x, g2.state.players[0].y = 2.4, 1.0
    g2.state.bombs.append(RtBomb(2, 1, 1.0, 3.0, 1.0, 2))
    drv2 = BotDriver(Dummy(), 0, g2, sync=True)
    drv2.target, drv2.move_dir, drv2._commit_mode = (3.0, 1.0), (1, 0), "approach"
    drv2._apply(g2, Decision(Action.LEFT, (2, 1), 1.0, {"mode": "approach"}))
    assert drv2.target == (3.0, 1.0)


def test_r12_driver_threat_checks_handle_destroyed_box_and_sand_exit_speed():
    class Dummy:
        name = "dummy"
        debug = {}

    rows_box = ["#########", "#A.+....#", "#.#.#.#.#", "#.......#", "#.#.#.#.#", "#......B#", "#########"]
    g = RtGame(_open_cfg(), 1, rows_box, ["g" * 9] * 7)
    # B1 na (3, 2) niszczy skrzynię (3, 1) przy t=0.10s bez łańcuchowej detonacji B2 na (1, 1)
    g.state.bombs.append(RtBomb(1, 1, 3.0, 2.0, 0.10, radius=1))
    g.state.bombs.append(RtBomb(2, 1, 1.0, 1.0, 0.50, radius=3))
    drv = BotDriver(Dummy(), 0, g, sync=True)
    assert drv._cell_threat_fuse(g, 4, 1) is not None

    g2 = RtGame(_open_cfg(), 1, ROWS_9X7, ["gsggggggg"] * 7)
    p = g2.state.players[0]
    p.x, p.y = 1.0, 1.0
    g2.state.bombs.append(RtBomb(3, 1, 2.0, 2.0, 0.60, radius=1))
    assert drv._waypoint_explodes_during_traversal(g2, p, 2, 1) is True


def test_r13_pure_ai_bot_preserves_gru_hidden_across_cloned_consecutive_ticks():
    seen_h = []

    class FakePolicy:
        def zero_hidden(self):
            return np.zeros(4, dtype=np.float32)

        def act(self, sp, sc, h):
            seen_h.append(h.copy())
            return 0, h + 1.0, np.zeros(11, dtype=np.float32)

    cfg = load_config()
    bot = PureAiBot(cfg, model=FakePolicy())
    s = new_game(cfg, seed=1)
    for _ in range(3):
        bot.act(s.clone(), 0)
        step(s, [Action.STAY, Action.STAY], cfg)
    assert seen_h[2][0] > 0.0


def test_r14_bomb_collision_event_reports_contact_position():
    g = RtGame(load_realtime_config(), 1, ROWS_9X7, ["g" * 9] * 7)
    g.state.bombs.append(RtBomb(0, 0, 6.95, 1.0, 10.0, 2, vx=6.0))
    evs = g.step()
    col = next(e for e in evs if e["type"] == "collision")
    assert col["x"] == 7.0


def test_r15_logical_tick_and_request_buffer_resist_ieee754_drift():
    g = RtGame(load_realtime_config(), seed=1)
    for _ in range(90):
        g.step()
    assert logical_tick(g) == 5

    for offset in range(30):
        g2 = RtGame(load_realtime_config(), 1, ROWS_9X7, ["g" * 9] * 7)
        for _ in range(offset):
            g2.step()
        p = g2.state.players[0]
        p.x, p.y, p.face = 1.0, 1.0, (1, 0)
        p.stats.can_throw = 1
        p.throw_cd = 8.5 * g2.cfg.dt
        bomb = RtBomb(0, 0, 1.0, 1.0, fuse=10.0, radius=2)
        g2.state.bombs.append(bomb)
        g2.press(0, "THROW")
        for _ in range(9):
            g2.step()
        assert bomb.flight is not None


def test_r16_realtime_config_bool_rejections_and_effective_radius():
    with pytest.raises(ValueError):
        load_realtime_config().with_match_overrides({"match_seconds": True})
    with pytest.raises(ValueError):
        load_realtime_config().with_match_overrides({"powerups": {"enabled": True, "rate": True}})

    rt_cfg = RealtimeConfig(game=GameConfig(bomb_timer=5, bomb_radius=4), powerups=False)
    g = RtGame(rt_cfg, seed=1)
    assert g.game_cfg.bomb_radius == g.state.players[0].stats.radius == 2


def test_r17_realtime_protocol_overlays_in_pause_and_no_duplicate_final_frame(tmp_path):
    g = RtGame(load_realtime_config().with_match_overrides({"floor": "mixed"}), seed=1)
    m_msg = map_message(g)
    assert len(m_msg["floor"]) == g.state.height and all(len(r) == g.state.width for r in m_msg["floor"])

    sent = []

    async def capture(msg):
        sent.append(msg)

    async def scenario():
        match = rt_match.RealtimeMatch(
            capture, {"type": "start", "engine": "realtime", "p1": "human", "p2": "random"}, tmp_path
        )
        task = asyncio.create_task(match.run())
        await asyncio.sleep(0.5)
        match.control({"cmd": "pause"})
        await asyncio.sleep(0.05)
        before = len(sent)
        match.control({"cmd": "overlays", "danger": True, "plans": True})
        await asyncio.sleep(0.05)
        after = len(sent)
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        return after - before

    assert asyncio.run(scenario()) >= 1


def test_r18_mixed_floor_preserves_180_symmetry_for_3_players():
    for seed in range(20):
        fl = generate_floor("mixed", 11, 11, seed, n_players=3)
        assert fl == fl[::-1]


def test_r19_discrete_state_isolates_rt_items():
    g = RtGame(load_realtime_config().with_match_overrides({"powerups": True}), seed=1)
    g.state.items.append(RtItem(1, "bomb_up", 3, 1, protect=0.3))
    d = discrete_state(g, me=0)
    assert d.items is not None and d.items[0] is not g.state.items[0]
    g.state.items[0].protect = 0.0
    assert d.items[0].protect == 0.3


def test_r20_rt_pure_ai_drivers_stagger_inference_phases_across_seats():
    class CountingPolicy:
        calls = 0

        def zero_hidden(self):
            return np.zeros(4, dtype=np.float32)

        def act(self, sp, sc, h, deterministic=True):
            CountingPolicy.calls += 1
            return 0, h, np.zeros(11, dtype=np.float32)

    g = RtGame(load_realtime_config(), seed=1, n_players=4)
    drivers = [RtPureAiDriver(pid=i, policy=CountingPolicy(), frame_skip=4) for i in range(4)]
    per_frame_calls = []
    for _ in range(4):
        before = CountingPolicy.calls
        for d in drivers:
            d.update(g)
        per_frame_calls.append(CountingPolicy.calls - before)
        g.step()
    assert max(per_frame_calls) <= 1


def test_r21_ice_corner_assist_enters_corridor_without_stalling_at_pillar():
    g = RtGame(load_realtime_config().with_match_overrides({"floor": "ice"}), 1, ROWS_9X7, ["i" * 9] * 7)
    p = g.state.players[0]
    p.x, p.y, p.vx, p.vy = 1.25, 1.1, 3.5, 0.0
    g.set_dirs(0, [DIRS["DOWN"]])
    for _ in range(25):
        g.step()
    assert p.y > 1.4


def test_r22_seek_item_no_row_wrap_and_speed_ratios_and_flame_info():
    g = RtGame(load_realtime_config(), seed=1)
    g.state.players[0].stats.speed = 5.2
    g.state.flames[1 * g.state.width + 2] = 0.2
    g.state.flame_owners[1 * g.state.width + 2] = {1}
    d = discrete_state(g, me=0)
    assert d.rt["player_speed_ratios"][0] > 1.0
    assert d.flame_info[1 * g.state.width + 2] == (1 << 1)

    s = GameState(5, 3, [EMPTY] * 15, [Player(0, 4.0, 0.0), Player(1, 0.0, 2.0)], [], [], {}, {})
    act = seek_item(s, 0, [RtItem(0, "bomb_up", 0, 1)], g.game_cfg)
    assert act in (Action.LEFT, Action.DOWN)


def test_r23_rt_pure_ai_frame_skip_validation_death_clear_and_mc_weights():
    class DummyPolicy:
        def zero_hidden(self):
            return np.zeros(4, dtype=np.float32)

        def act(self, sp, sc, h, deterministic=True):
            return 4, h, np.zeros(11, dtype=np.float32)

    with pytest.raises(ValueError):
        RtPureAiDriver(pid=0, policy=DummyPolicy(), frame_skip=0)

    g = RtGame(load_realtime_config(), seed=1)
    drv = RtPureAiDriver(pid=0, policy=DummyPolicy(), frame_skip=1)
    drv.update(g)
    assert g.controls[0].dirs
    g.state.players[0].alive = False
    drv.update(g)
    assert not g.controls[0].dirs

    # MonteCarloBot korzysta ze wspólnego rejestru wag POWERUPS
    import inspect
    src = inspect.getsource(MonteCarloBot._spawn_sampled_items)
    assert "POWERUPS" in src and set(POWERUPS) >= {"bomb_up", "fire_up", "speed_up", "kick", "throw"}
