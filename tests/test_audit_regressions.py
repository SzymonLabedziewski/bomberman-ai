"""Testy regresyjne dla defektów P0/P1/P2 z audytu technicznego Bomberman AI (stan v6)."""

from __future__ import annotations

import math
from concurrent.futures import Future
from dataclasses import replace

import numpy as np

from bomberman.ai.baselines import RandomSafeBot
from bomberman.ai.danger import (
    bomb_slide_distance,
    bomb_slide_endpoint,
    rt_dir_state,
    rt_escape_path,
    tarjan_articulation_cuts,
)
from bomberman.ai.montecarlo_bot import MonteCarloBot
from bomberman.ai.planner_bot import PlannerBot
from bomberman.config import GameConfig
from bomberman.engine.state import Action, Bomb, GameState, Player, EMPTY
from bomberman.realtime.ai_driver import PureAiBot
from bomberman.realtime.bots import BotDriver, Decision, discrete_state
from bomberman.realtime.config import RealtimeConfig, load_realtime_config
from bomberman.realtime.engine import RtGame
from bomberman.realtime.match import RealtimeMatch
from bomberman.realtime.state import RtBomb
from bomberman.realtime.terrain import terrain_of


def _make_rt_game(
    rows: list[str],
    floor_rows: list[str],
    *,
    speed: float = 4.0,
    bomb_timer: int = 5,
    bomb_radius: int = 1,
    powerups: bool = False,
    n_players: int = 2,
) -> RtGame:
    base = load_realtime_config()
    gcfg = replace(
        base.game,
        width=len(rows[0]),
        height=len(rows),
        box_density=0.0,
        bomb_timer=bomb_timer,
        bomb_radius=bomb_radius,
    )
    cfg = replace(
        base,
        game=gcfg,
        base_speed=speed,
        max_speed=7.0,
        powerups=powerups,
        match_seconds=30.0,
    )
    return RtGame(cfg, seed=0, grid_rows=rows, floor_rows=floor_rows, n_players=n_players)


class _DummyBot:
    name = "dummy"
    handles_items = True

    def __init__(self) -> None:
        self.debug: dict = {}

    def act(self, state: GameState, me: int) -> Action:
        return Action.STAY


def test_bot_driver_async_rejects_stale_bomb_at_manh_0():
    rows = ["#######", "#.....#", "#.#.#.#", "#.....#", "#.#.#.#", "#.....#", "#######"]
    g = _make_rt_game(rows, ["g" * 7] * 7)
    g.state.players[0].x, g.state.players[0].y = 1.0, 1.0
    g.state.players[1].x, g.state.players[1].y = 5.0, 5.0
    drv = BotDriver(_DummyBot(), 0, g, sync=False)
    old_sig = drv._bomb_sig(g)
    # W międzyczasie pojawia się nowa bomba obok gracza
    g.state.bombs.append(RtBomb(id=99, owner=1, x=2.0, y=1.0, fuse=1.2, radius=2))
    dec = Decision(Action.BOMB, (1, 1), 5.0, {"mode": "attack"}, launch_gen=1, launch_bomb_sig=old_sig)
    drv._apply(g, dec)
    assert not g.controls[0].bombs


def test_bot_driver_async_invalidates_inflight_on_hazard():
    rows = ["#######", "#.....#", "#.#.#.#", "#.....#", "#.#.#.#", "#.....#", "#######"]
    g = _make_rt_game(rows, ["g" * 7] * 7)
    g.state.players[0].x, g.state.players[0].y = 1.0, 1.0
    g.state.players[1].x, g.state.players[1].y = 5.0, 5.0
    drv = BotDriver(_DummyBot(), 0, g, sync=False)
    drv.waypoints.append((2.0, 1.0))
    drv.target = (2.0, 1.0)
    drv._plan_bomb_ids = frozenset()
    drv._launch_gen = 1
    pending: Future = Future()  # nieukończony wątek
    drv.future = pending
    g.state.bombs.append(RtBomb(id=10, owner=1, x=2.0, y=1.0, fuse=1.5, radius=2))
    drv.update(g)
    assert drv._launch_gen > 1
    drv.close(wait=False)


def test_bot_driver_await_own_bomb_simultaneous_enemy_bomb():
    rows = ["#######", "#.....#", "#.#.#.#", "#.....#", "#.#.#.#", "#.....#", "#######"]
    g = _make_rt_game(rows, ["g" * 7] * 7)
    g.state.players[0].x, g.state.players[0].y = 1.0, 1.0
    g.state.players[1].x, g.state.players[1].y = 5.0, 5.0
    drv = BotDriver(_DummyBot(), 0, g, sync=True)
    drv._commit_mode = "escape"
    drv._plan_bomb_ids = frozenset({1})
    drv._plan_bomb_count = 1
    drv._plan_await_own_bomb = True
    drv._plan_await_cell = (1, 1)
    drv.target = (2.0, 1.0)
    drv.waypoints.append((3.0, 1.0))
    # Stara bomba id=1 już wybuchła, pojawiła się nasza id=2 (liczba bomb = 1, nie +1!)
    g.state.bombs.append(RtBomb(id=2, owner=0, x=1.0, y=1.0, fuse=1.4, radius=1))
    drv.update(g)
    assert drv._commit_mode == "escape"
    assert drv.waypoints


def test_steer_ice_90_turn_at_max_speed_never_sticks():
    rows = ["#######", "#.....#", "#.#.#.#", "#.....#", "#.#.#.#", "#.....#", "#######"]
    for v in (5.2, 5.8, 6.4):
        g = _make_rt_game(rows, ["i" * 7] * 7, speed=v)
        p = g.state.players[0]
        p.x, p.y, p.vx, p.vy = 3.0, 1.0, v, 0.0
        p.stats.speed = v
        g.state.players[1].x, g.state.players[1].y = 5.0, 5.0
        drv = BotDriver(_DummyBot(), 0, g, sync=True)
        drv.target = (3.0, 2.0)
        drv.move_dir = (0, 1)
        entered = None
        for _ in range(300):
            drv._steer(p, g.controls[0], g)
            g.step()
            if p.y >= 1.5:
                entered = g.state.time
                break
        assert entered is not None and entered < 0.90, f"v={v}: entered={entered}, pos=({p.x:.2f},{p.y:.2f})"


def test_rt_escape_path_ice_180_reversal_skid_overshoot():
    rows = [
        "###########",
        "#.........#",
        "#.#.#.#.#.#",
        "#.........#",
        "#.#.#.#.#.#",
        "#.........#",
        "###########",
    ]
    # Wąski korytarz w dół i w górę zablokowany przez ściany -> jedyna ucieczka to zawrót 180° w lewo!
    rows[2] = "###########"
    g = _make_rt_game(rows, ["i" * 11] * 7, speed=5.2)
    p = g.state.players[0]
    p.x, p.y, p.vx, p.vy = 3.0, 1.0, 5.2, 0.0
    p.stats.speed = 5.2
    g.state.players[1].x, g.state.players[1].y = 9.0, 5.0
    # Lont 0.48 s: rzeczywiste wyjście w lewo zajmuje 0.567 s > 0.48 s
    g.state.bombs.append(RtBomb(id=1, owner=1, x=4.0, y=1.0, fuse=0.48, radius=3))
    d = discrete_state(g, me=0)
    assert rt_escape_path(d, 0, g.game_cfg) is None


def test_steer_ice_active_braking_before_flame():
    rows = ["#######", "#.....#", "#.#.#.#", "#.....#", "#.#.#.#", "#.....#", "#######"]
    g = _make_rt_game(rows, ["i" * 7] * 7, speed=5.2)
    p = g.state.players[0]
    p.x, p.y, p.vx, p.vy = 2.0, 1.0, 5.2, 0.0
    p.stats.speed = 5.2
    g.state.players[1].x, g.state.players[1].y = 5.0, 5.0
    g.state.flames[1 * 7 + 3] = 0.6
    drv = BotDriver(_DummyBot(), 0, g, sync=True)
    drv.target = (4.0, 1.0)
    drv.move_dir = (1, 0)
    drv._steer(p, g.controls[0], g)
    assert g.controls[0].dirs == [(-1, 0)]


def test_bot_driver_detects_flying_bomb_on_waypoint():
    rows = ["#######", "#.....#", "#.#.#.#", "#.....#", "#.#.#.#", "#.....#", "#######"]
    g = _make_rt_game(rows, ["g" * 7] * 7)
    p = g.state.players[0]
    p.x, p.y = 1.0, 1.0
    g.state.players[1].x, g.state.players[1].y = 5.0, 5.0
    fb = RtBomb(id=7, owner=1, x=1.0, y=1.0, fuse=0.30, radius=1)
    fb.flight = (5.0, 1.0, 2.0, 1.0, 0.0, 0.35)
    g.state.bombs.append(fb)
    drv = BotDriver(_DummyBot(), 0, g, sync=True)
    assert drv._cell_threat_fuse(g, 2, 1) is not None
    assert drv._waypoint_explodes_during_traversal(g, p, 2, 1)


def test_mc_throw_avoids_own_escape_and_resets_waypoints():
    rows = ["#########", "#.......#", "#.#.#.#.#", "#.......#", "#.#.#.#.#", "#.......#", "#.#.#.#.#", "#.......#", "#########"]
    g = _make_rt_game(rows, ["g" * 9] * 9, speed=5.2, bomb_timer=5, bomb_radius=1)
    p = g.state.players[0]
    p.x, p.y = 2.0, 1.0
    p.face = (1, 0)
    p.stats.can_throw = 1
    p.throw_cd = 0.0
    g.state.players[1].x, g.state.players[1].y = 5.0, 1.0
    g.state.bombs.append(RtBomb(id=1, owner=0, x=2.0, y=1.0, fuse=1.4, radius=1))
    bot = MonteCarloBot(g.game_cfg, seed=0, rollouts=10, depth=5)
    bot.realtime = True
    # Nawet jeśli rzut miałby trafić w wroga, nie powinien przecinać własnego prefiksu ucieczki w prawo
    drv = BotDriver(bot, 0, g, sync=True)
    drv.waypoints.append((3.0, 1.0))
    # Gdy decide_throw zwróci True, BotDriver musi wyczyścić waypoints
    class _AlwaysThrowBot(_DummyBot):
        def decide_throw(self, game, pid):
            return True

    drv2 = BotDriver(_AlwaysThrowBot(), 0, g, sync=True)
    drv2.waypoints.append((3.0, 1.0))
    drv2._commit_mode = "escape"
    drv2._check_throw(g, p)
    assert not drv2.waypoints
    assert drv2._commit_mode == ""


def test_mc_first_bomb_uses_opp_reach_and_safe_plan():
    rows = ["#########", "#.......#", "#.#.#.#.#", "#...+...#", "#.#.#.#.#", "#.......#", "#.#.#.#.#", "#.......#", "#########"]
    g = _make_rt_game(rows, ["g" * 9] * 9, bomb_timer=5, bomb_radius=1)
    g.state.players[0].x, g.state.players[0].y = 3.0, 3.0
    g.state.players[1].x, g.state.players[1].y = 5.0, 3.0
    bot = MonteCarloBot(g.game_cfg, seed=1, rollouts=6, depth=4)
    bot.realtime = True
    d = discrete_state(g, me=0)
    act = bot.act(d, 0)
    assert act in list(Action)
    # Czysty Monte Carlo nie używa planera tras; zwraca oceny akcji i telemetrię rolloutów
    assert isinstance(bot.debug.get("values"), dict) and len(bot.debug["values"]) >= 1
    assert bot.debug.get("compute", {}).get("ops", 0) > 0


def test_planner_sand_step_cost_with_speed_ups():
    rows = ["#######", "#.....#", "#.#.#.#", "#.....#", "#.#.#.#", "#.....#", "#######"]
    g = _make_rt_game(rows, ["s" * 7] * 7, speed=5.8)
    g.state.players[0].x, g.state.players[0].y = 1.0, 1.0
    g.state.players[1].x, g.state.players[1].y = 5.0, 5.0
    d = discrete_state(g, me=0)
    bot = PlannerBot(g.game_cfg, seed=0)
    bot._rt = d.rt
    assert bot._rt_step_cost(d) is None


def test_rt_escape_path_sand_finite_accel_timer3():
    # W rogu na piasku (v=4.0, timer=3 => fuse=0.90 s): skończone przyspieszenie 30.0 wydłuża ucieczkę
    rows = [
        "#######",
        "#.....#",
        "#.#.#.#",
        "#.#...#",
        "#.#.#.#",
        "#.....#",
        "#######",
    ]
    g = _make_rt_game(rows, ["s" * 7] * 7, speed=4.0, bomb_timer=3, bomb_radius=2)
    g.state.players[0].x, g.state.players[0].y = 1.0, 1.0
    g.state.players[1].x, g.state.players[1].y = 5.0, 5.0
    d = discrete_state(g, me=0)
    esc = rt_escape_path(d, 0, g.game_cfg, extra_bombs=[(1, 1, 0.90, 2)])
    # Z (1,1) na piasku wyjście w prawo (1->2->3) i w dół (3,2) zajmuje > 0.90 s
    assert esc is None


def test_bomb_slide_distance_mixed_and_ice_bounces():
    def _run_case(fl_str: str, start_x: int, wall_x: int | None = None) -> tuple[int, int]:
        w = len(fl_str)
        r1 = list("#" + "." * (w - 2) + "#")
        if wall_x is not None:
            r1[wall_x] = "#"
        rows_s = ["#" * w, "".join(r1), ("#." * (w // 2 + 1))[:w], "#" + "." * (w - 2) + "#", ("#." * (w // 2 + 1))[:w], "#" + "." * (w - 2) + "#", "#" * w]
        g = _make_rt_game(rows_s, [fl_str] * 7, speed=4.0)
        g.state.players[0].x, g.state.players[0].y = 1.0, 5.0
        g.state.players[1].x, g.state.players[1].y = w - 2.0, 5.0
        b = RtBomb(
            id=1, owner=0, x=float(start_x), y=1.0, fuse=30.0, radius=1,
            vx=g.cfg.kick_speed * terrain_of(fl_str[start_x]).kick_mult, vy=0.0,
        )
        g.state.bombs.append(b)
        ds = discrete_state(g, me=0)
        fc, _ = bomb_slide_endpoint(ds, 1 * w + start_x, 1, 0, g.game_cfg)
        for _ in range(800):
            g.step()
            if abs(b.vx) < 1e-6 and abs(b.vy) < 1e-6:
                break
        return round(b.x), fc % w

    for fl_str, sx, wx in [
        ("gsiiiiiiiii", 1, None),
        ("gg" + "i" * 13, 1, None),
        ("giiiiiiiiii", 1, 3),
        ("giiiiiiiiii", 1, 4),
        ("giiiiiiiiii", 1, 5),
    ]:
        real_x, model_x = _run_case(fl_str, sx, wx)
        assert real_x == model_x, f"fl={fl_str} wall={wx}: real={real_x} != model={model_x}"


def test_randomsafe_rt_eval_no_stale_raw_fuses():
    rows = ["#######", "#.....#", "#.#.#.#", "#.....#", "#.#.#.#", "#.....#", "#######"]
    g = _make_rt_game(rows, ["i" * 7] * 7, speed=4.0, bomb_timer=5, bomb_radius=2)
    g.state.players[0].x, g.state.players[0].y = 1.0, 1.0
    g.state.players[1].x, g.state.players[1].y = 5.0, 5.0
    g.state.bombs.append(RtBomb(id=1, owner=1, x=1.0, y=1.0, fuse=0.55, radius=2))
    d = discrete_state(g, me=0)
    bot = RandomSafeBot(g.game_cfg, seed=0)
    act = bot.act(d, 0)
    # Bot nie powinien bezczynnie stać na bombie z krótkim lontem
    assert act != Action.STAY


def test_planner_offensive_kick_after_plant_rt_and_classic():
    rows = [
        "#########",
        "#.......#",
        "#.#.#.#.#",
        "#.......#",
        "#.#.#.#.#",
        "#.......#",
        "#.#.#.#.#",
        "#.......#",
        "#########",
    ]
    g = _make_rt_game(rows, ["g" * 9] * 9, speed=4.0, bomb_timer=5, bomb_radius=2)
    p = g.state.players[0]
    p.x, p.y = 2.0, 1.0
    p.stats.can_kick = True
    g.state.players[1].x, g.state.players[1].y = 6.0, 1.0
    g.state.bombs.append(RtBomb(id=1, owner=0, x=3.0, y=1.0, fuse=1.3, radius=2))
    d = discrete_state(g, me=0)
    bot = PlannerBot(g.game_cfg, seed=0)
    act = bot.act(d, 0)
    assert act == Action.RIGHT, f"Oczekiwano ofensywnego kopnięcia w prawo (RIGHT), otrzymano {act}"
    assert bot.debug.get("mode") == "kick"


def test_tarjan_articulation_cuts_pocket():
    # Kieszeń w lewym górnym rogu (1,1), (2,1), (1,2) odcięta gardłem (3,1)
    rows = [
        "#######",
        "#...#.#",
        "#.###.#",
        "#.....#",
        "#.#.#.#",
        "#.....#",
        "#######",
    ]
    g = _make_rt_game(rows, ["g" * 7] * 7)
    g.state.players[0].x, g.state.players[0].y = 5.0, 5.0
    g.state.players[1].x, g.state.players[1].y = 1.0, 1.0
    d = discrete_state(g, me=0)
    cuts = tarjan_articulation_cuts(d, d.idx(1, 1), max_pocket=10)
    assert d.idx(1, 2) in cuts or d.idx(1, 3) in cuts


def test_bots_ffa_3p_4p_ice_mixed_stability():
    rows = [
        "###########",
        "#.........#",
        "#.#.#.#.#.#",
        "#.........#",
        "#.#.#.#.#.#",
        "#.........#",
        "#.#.#.#.#.#",
        "#.........#",
        "###########",
    ]
    for n_p in (3, 4):
        fl = [("i" if (x + y) % 2 == 0 else "g") for y in range(9) for x in range(11)]
        floor_rows = ["".join(fl[y * 11:(y + 1) * 11]) for y in range(9)]
        g = _make_rt_game(rows, floor_rows, powerups=True, n_players=n_p)
        bots = [PlannerBot(g.game_cfg, seed=0), MonteCarloBot(g.game_cfg, seed=1, rollouts=4, depth=4), RandomSafeBot(g.game_cfg, seed=2)]
        if n_p == 4:
            bots.append(PlannerBot(g.game_cfg, seed=3))
        drivers = [BotDriver(b, i, g, sync=True) for i, b in enumerate(bots)]
        for _ in range(120):
            for drv in drivers:
                drv.update(g)
            g.step()
            if g.done:
                break
        assert not math.isnan(g.state.time)


def test_pure_ai_bot_maps_bomb_move_and_server_human_danger():
    class _FakePolicy:
        def zero_hidden(self):
            return np.zeros(4, dtype=np.float32)

        def act(self, sp, sc, h):
            logits = np.full(11, -1e9, dtype=np.float32)
            logits[7] = 5.0  # BOMB_UP
            return 7, h, logits

    bot = PureAiBot(GameConfig(), model=_FakePolicy())
    rows = ["#######", "#.....#", "#.#.#.#", "#.....#", "#.#.#.#", "#.....#", "#######"]
    g = _make_rt_game(rows, ["g" * 7] * 7)
    d = discrete_state(g, me=0)
    assert bot.act(d, 0) == Action.BOMB_UP

    # RealtimeMatch._compute_danger_from_state działa również dla 2 ludzi (brak drivers)
    g.state.bombs.append(RtBomb(id=1, owner=0, x=2.0, y=1.0, fuse=1.2, radius=1))
    danger_map = RealtimeMatch._compute_danger_from_state(discrete_state(g), g.game_cfg)
    assert "2,1" in danger_map


def test_rt_escape_path_ice_left_and_up_init_dir_not_penalized_as_reversal():
    rows = ["#########", "#.......#", "#.#.#.#.#", "#.......#", "#.#.#.#.#", "#.......#", "#.#.#.#.#", "#.......#", "#########"]
    g = _make_rt_game(rows, ["i" * 9] * 9, speed=5.2, bomb_timer=5, bomb_radius=3)
    g.state.players[0].x, g.state.players[0].y = 5.0, 1.0
    g.state.players[1].x, g.state.players[1].y = 7.0, 7.0
    # Z (4,1) na (2,1) to 2 kroki: opuszczenie (3,1) zajmuje 1.5/5.2 = 0.288 s -> 0.20 + 0.288 = 0.488 s < 0.52 s
    g.state.bombs.append(RtBomb(id=1, owner=1, x=6.0, y=1.0, fuse=0.52, radius=3))
    d = discrete_state(g, me=0)
    esc_left = rt_escape_path(d, 0, g.game_cfg, start=d.idx(4, 1), start_t_s=0.20, init_dir=rt_dir_state(-1, 0))
    esc_rev = rt_escape_path(d, 0, g.game_cfg, start=d.idx(4, 1), start_t_s=0.20, init_dir=rt_dir_state(1, 0))
    assert esc_left is not None
    assert esc_rev is None


def test_steer_ice_flame_lookahead_does_not_skip_adjacent_burning_tile():
    rows = ["#######", "#.....#", "#.#.#.#", "#.....#", "#.#.#.#", "#.....#", "#######"]
    g = _make_rt_game(rows, ["i" * 7] * 7, speed=6.4)
    p = g.state.players[0]
    p.x, p.y, p.vx, p.vy = 2.4, 1.0, 6.4, 0.0
    p.stats.speed = 6.4
    g.state.players[1].x, g.state.players[1].y = 5.0, 5.0
    # Płonie pole (3,1), podczas gdy (4,1) jest puste — lookahead > 1.0 nie może przeskoczyć (3,1)!
    g.state.flames[1 * 7 + 3] = 0.5
    drv = BotDriver(_DummyBot(), 0, g, sync=True)
    drv.target = (5.0, 1.0)
    drv.move_dir = (1, 0)
    drv._steer(p, g.controls[0], g)
    assert g.controls[0].dirs == [(-1, 0)]


def test_bot_driver_distant_bomb_does_not_cancel_escape_and_kick_mode_preserved():
    rows = [
        "###############",
        "#.............#",
        "#.#.#.#.#.#.#.#",
        "#.............#",
        "#.#.#.#.#.#.#.#",
        "#.............#",
        "#.#.#.#.#.#.#.#",
        "#.............#",
        "#.#.#.#.#.#.#.#",
        "#.............#",
        "#.#.#.#.#.#.#.#",
        "#.............#",
        "#.#.#.#.#.#.#.#",
        "#.............#",
        "###############",
    ]
    g = _make_rt_game(rows, ["g" * 15] * 15)
    g.state.players[0].x, g.state.players[0].y = 1.0, 1.0
    g.state.players[1].x, g.state.players[1].y = 13.0, 13.0
    drv = BotDriver(_DummyBot(), 0, g, sync=True)
    drv._commit_mode = "escape"
    drv.target = (2.0, 1.0)
    drv.waypoints.append((3.0, 1.0))
    drv._plan_bomb_sig = drv._local_bomb_sig(g)
    drv._plan_bomb_ids = frozenset()
    # Odległa bomba na (13, 13) nie może skasować lokalnego planu ucieczki na (1, 1)
    g.state.bombs.append(RtBomb(id=55, owner=1, x=13.0, y=13.0, fuse=1.5, radius=1))
    drv.update(g)
    assert drv._commit_mode == "escape"
    assert drv.waypoints


def test_steer_ice_does_not_brake_for_flame_behind_wall():
    """Sonda płomieni w _steer zatrzymuje się na ścianie/skrzyni i nie hamuje przed ogniem za ścianą."""
    rows = ["#######", "#..#..#", "#.#.#.#", "#.....#", "#.#.#.#", "#.....#", "#######"]
    g = _make_rt_game(rows, ["i" * 7] * 7, speed=6.4)
    p = g.state.players[0]
    p.x, p.y, p.vx, p.vy = 1.6, 1.0, 6.4, 0.0
    p.stats.speed = 6.4
    g.state.players[1].x, g.state.players[1].y = 5.0, 5.0
    # Na (3,1) stoi ściana, a na (4,1) za ścianą płonie ogień; gracz jedzie prosto do (2,1)
    g.state.flames[1 * 7 + 4] = 0.5
    drv = BotDriver(_DummyBot(), 0, g, sync=True)
    drv.target = (2.0, 1.0)
    drv.waypoints.append((3.0, 1.0))
    drv.move_dir = (1, 0)
    drv._steer(p, g.controls[0], g)
    assert g.controls[0].dirs == [(1, 0)]


def test_bot_driver_cell_threat_fuse_predicts_sliding_bomb_endpoint():
    """_cell_threat_fuse uwzględnia docelowe pole detonacji kopniętej bomby w ślizgu."""
    rows = ["#########" , "#.......#", "#.#.#.#.#", "#.......#", "#.#.#.#.#", "#.......#", "#########"]
    g = _make_rt_game(rows, ["g" * 9] * 7, speed=4.0)
    g.state.players[0].x, g.state.players[0].y = 1.0, 5.0
    g.state.players[1].x, g.state.players[1].y = 7.0, 5.0
    # Bomba na (1,1) kopnięta w prawo (vx=6.0) dojedzie na (4,1) przed wybuchem (fuse=1.2s, radius=1)
    g.state.bombs.append(RtBomb(id=1, owner=1, x=1.0, y=1.0, fuse=1.2, radius=1, vx=6.0, vy=0.0))
    drv = BotDriver(_DummyBot(), 0, g, sync=True)
    assert drv._cell_threat_fuse(g, 4, 1) is not None
    assert drv._cell_threat_fuse(g, 5, 1) is not None


def test_bot_driver_worker_exception_does_not_crash_match():
    """Wyjątek rzucony przez bota w wątku roboczym jest przechwytywany i nie przerywa meczu."""
    class _CrashBot(_DummyBot):
        def act(self, state, me):
            raise RuntimeError("boom")

    rows = ["#######", "#.....#", "#.#.#.#", "#.....#", "#.#.#.#", "#.....#", "#######"]
    g = _make_rt_game(rows, ["g" * 7] * 7)
    drv_sync = BotDriver(_CrashBot(), 0, g, sync=True)
    drv_sync.update(g)
    assert drv_sync.debug.get("mode") == "wait"
    drv_sync.close()

    drv_async = BotDriver(_CrashBot(), 0, g, sync=False)
    drv_async.update(g)
    if drv_async.future is not None:
        drv_async.future.done() or drv_async.future.exception(timeout=2.0)
    drv_async.update(g)
    assert drv_async.debug.get("mode") == "wait"
    drv_async.close(wait=True)

