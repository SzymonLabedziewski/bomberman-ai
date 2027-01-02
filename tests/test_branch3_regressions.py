"""Testy regresyjne dla znalezisk F1–F20 z audytu gałęzi 3 (boty algorytmiczne i predykcja)."""

from __future__ import annotations

import pathlib
import pytest

from bomberman.ai.baselines import RandomBot, RandomSafeBot
from bomberman.ai.danger import (
    TickInfo,
    _rt_blast_intervals,
    bomb_slide_endpoint,
    default_horizon,
    escape_path,
    opponent_escape_analysis,
    predict,
    rt_effective_cfg,
    rt_escape_path,
    speed_weighted_reach,
    tarjan_articulation_cuts,
    with_throw_threats,
)
from bomberman.ai.features import _blast_cells, attack_cells, box_neighbours
from bomberman.ai.montecarlo_bot import MonteCarloBot
from bomberman.ai.planner_bot import PlannerBot
from bomberman.ai.registry import make_bot
from bomberman.config import GameConfig
from bomberman.engine.board import from_layout, new_game
from bomberman.engine.rules import legal_actions, step
from bomberman.engine.state import BOX, EMPTY, Action, Bomb, GameState, Player
from bomberman.realtime.bots import discrete_state
from bomberman.realtime.config import RealtimeConfig
from bomberman.realtime.engine import RtGame
from bomberman.realtime.state import RtBomb
from tests.conftest import OPEN_9, put


def test_f1_opponent_escape_analysis_does_not_leak_bot_me_pos():
    rt_cfg = RealtimeConfig(game=GameConfig(box_density=0.0, bomb_timer=4, bomb_radius=1), floor="grass")
    g = RtGame(rt_cfg, seed=1)
    g.state.players[0].x, g.state.players[0].y = 1.0, 1.0
    g.state.players[1].x, g.state.players[1].y = 7.0, 7.0
    g.state.bombs.append(RtBomb(0, 0, 7.0, 7.0, fuse=1.2, radius=1))
    d = discrete_state(g, me=0)
    tl = predict(d, default_horizon(g.game_cfg, d), g.game_cfg, absent=0)
    info = opponent_escape_analysis(d, 1, tl, g.game_cfg)
    assert len(info.walk_area) >= 10
    assert info.hard_trapped is False


def test_f2_rt_blast_intervals_propagates_through_destroyed_box_and_detonated_bomb():
    rows = ["#######", "#..+A.#", "#.#.#.#", "#.....#", "#.#.#.#", "#....B#", "#######"]
    cfg = RealtimeConfig(game=GameConfig(width=7, height=7, box_density=0.0))
    g = RtGame(cfg, seed=1, grid_rows=rows, floor_rows=["g" * 7] * 7)
    g.state.bombs += [RtBomb(1, 1, 3.0, 2.0, fuse=0.2, radius=1), RtBomb(2, 1, 1.0, 1.0, fuse=1.0, radius=3)]
    d = discrete_state(g, me=0)
    _, last_end, _, _ = _rt_blast_intervals(d, g.game_cfg)
    assert d.idx(4, 1) in last_end and last_end[d.idx(4, 1)] >= 1.0

    rows2 = ["#######", "#...A.#", "#.#.#.#", "#.....#", "#.#.#.#", "#....B#", "#######"]
    g2 = RtGame(cfg, seed=1, grid_rows=rows2, floor_rows=["g" * 7] * 7)
    g2.state.bombs += [RtBomb(1, 1, 3.0, 1.0, fuse=0.2, radius=1), RtBomb(2, 1, 1.0, 1.0, fuse=1.0, radius=3)]
    d2 = discrete_state(g2, me=0)
    ivs2, _, _, _ = _rt_blast_intervals(d2, g2.game_cfg)
    assert any(a <= 1.0 <= b for a, b in ivs2.get(d2.idx(4, 1), ()))


def test_f3_rt_bomb_bomb_collision_matches_rt_engine():
    rows = ["###########", "#.........#", "#.#.#.#.#.#", "#.........#", "#.#.#.#.#.#", "#.........#", "###########"]
    cfg = RealtimeConfig(game=GameConfig(width=11, height=7, box_density=0.0))
    g = RtGame(cfg, seed=1, grid_rows=rows, floor_rows=["i" * 11] * 7)
    b0 = RtBomb(0, 0, 1.0, 1.0, fuse=10.0, radius=1, vx=6.0, vy=0.0)
    b1 = RtBomb(1, 1, 5.0, 1.0, fuse=10.0, radius=1)
    g.state.bombs += [b0, b1]
    d = discrete_state(g, me=0)

    end_cell, _ = bomb_slide_endpoint(d, d.idx(1, 1), 1, 0, g.game_cfg)
    for _ in range(300):
        g.step()
        if not b0.moving and not b1.moving:
            break
    assert (end_cell % d.width, end_cell // d.width) == b0.cell == (4, 1)
    tl = predict(d, 5, rt_effective_cfg(g.game_cfg, d, "i"))
    assert d.idx(5, 1) in tl[-1].occupied


def test_f4_timed_escape_path_rejects_burning_start_and_clamped_horizon():
    cfg = GameConfig()
    s = from_layout(["#####", "#A..#", "#..B#", "#####"])
    c11, c21 = s.idx(1, 1), s.idx(2, 1)
    tl_start_fire = [
        TickInfo(s.grid[:], set(), set(), (c11, s.idx(3, 2)), {}),
        TickInfo(s.grid[:], {c11}, set(), (c11, s.idx(3, 2)), {}),
        TickInfo(s.grid[:], set(), set(), (c11, s.idx(3, 2)), {}),
    ]
    assert escape_path(s, 0, tl_start_fire, cfg, start=c11, start_t=1, step_cost=lambda _: 1) is None

    tl_end_fire = [
        TickInfo(s.grid[:], set(), set(), (c11, s.idx(3, 2)), {}),
        TickInfo(s.grid[:], set(), set(), (c11, s.idx(3, 2)), {}),
        TickInfo(s.grid[:], set(), set(), (c11, s.idx(3, 2)), {}),
        TickInfo(s.grid[:], {c21}, set(), (c11, s.idx(3, 2)), {}),
    ]
    col: set[int] = set()
    escape_path(s, 0, tl_end_fire, cfg, start=c11, start_t=2, collect=col, step_cost=lambda _: 2)
    assert c21 not in col


def test_f5_rt_escape_path_rejects_active_flame_at_cell_edge():
    cfg = RealtimeConfig(game=GameConfig(box_density=0.0), floor="grass")
    g = RtGame(cfg, seed=1)
    g.state.players[0].x, g.state.players[0].y = 1.4999, 1.0
    g.state.flames[g.state.width * 1 + 1] = 0.5
    d = discrete_state(g, me=0)
    assert rt_escape_path(d, 0, g.game_cfg) is None


def test_f6_rt_evacuate_respects_opponent_kick_threat():
    rows = [
        "#########",
        "#A......#",
        "#.#.#.#.#",
        "#.......#",
        "#.#.#.#.#",
        "#.......#",
        "#########",
    ]
    cfg = RealtimeConfig(game=GameConfig(width=9, height=7, box_density=0.0, bomb_timer=5, bomb_radius=2))
    g = RtGame(cfg, seed=1, grid_rows=rows, floor_rows=["g" * 9] * 7)
    g.state.players[0].x, g.state.players[0].y = 1.0, 1.0
    g.state.players[1].x, g.state.players[1].y = 5.0, 1.0
    g.state.players[1].stats.can_kick = True
    g.state.bombs += [RtBomb(1, 0, 1.0, 1.0, fuse=1.2, radius=1), RtBomb(2, 1, 4.0, 1.0, fuse=1.2, radius=2)]
    d = discrete_state(g, me=0)
    bot = PlannerBot(g.game_cfg, seed=0)
    assert bot.act(d, 0) == Action.DOWN


def test_f7_ai_1d_geometry_never_wraps_rows_without_wall_border():
    w, h = 5, 3
    grid = [EMPTY] * (w * h)
    grid[4] = BOX
    s = GameState(
        w, h, grid, [Player(0, 4.0, 0.0), Player(1, 0.0, 2.0)],
        [Bomb(0, 1, 4.0, 0.0, 2, 2)], [], {}, {},
        floor=["g"] * (w * h),
        rt={"tick_seconds": 0.3, "flame_seconds": 0.3, "base_speed": 4.0, "player_speeds": [4.0, 4.0],
            "raw_bomb_fuses": {0: 0.6}, "raw_flames": {}, "me_pos": (4.0, 0.0, 0.0, 0.0)},
    )
    cfg = GameConfig()
    ivs, _, _, _ = _rt_blast_intervals(s, cfg)
    assert s.idx(0, 1) not in ivs
    assert s.idx(0, 1) not in _blast_cells(s, s.idx(4, 0), 2)
    assert s.idx(0, 1) not in attack_cells(s, s.idx(4, 0), 2)
    assert s.idx(0, 1) not in box_neighbours(s)
    tl = predict(s, 4, cfg)
    p = escape_path(s, 0, tl, cfg)
    assert p is None or s.idx(0, 1) not in p
    rp = rt_escape_path(s, 0, cfg)
    assert rp is None or s.idx(0, 1) not in rp


def test_f8_planner_kick_launches_ignores_enemy_outside_corridor_and_avoids_oscillation():
    cfg = GameConfig().with_physics({"kick": True, "knockback": False, "moving_obstacles": False})
    s = from_layout(put(OPEN_9, A=(1, 1), B=(7, 7)))
    s.bombs.append(Bomb(0, 1, 2.0, 1.0, timer=99, radius=1))
    bot = PlannerBot(cfg, seed=0)
    visited = []
    for _ in range(12):
        act = bot.act(s, 0)
        visited.append(s.player_cell(0))
        step(s, [act, Action.STAY], cfg)
    assert len(set(visited)) >= 4


def test_f9_montecarlo_budget_respects_classic_cap_and_does_not_starve_ucb1_in_danger():
    cfg = GameConfig(width=9, height=9, bomb_timer=5)
    s = new_game(cfg, seed=1)
    mc = MonteCarloBot(cfg, seed=0, rollouts=10, depth=4, realtime=False)
    r, d = mc._budget(s)
    assert r <= 10 and d <= 4 and r * d <= 40

    cfg_big = GameConfig(width=11, height=11, bomb_timer=5)
    s_ffa = new_game(cfg_big, seed=1, n_players=4)
    for i in range(4):
        s_ffa.bombs.append(Bomb(i, i, 3.0 + i, 3.0, 4, 2))
    mc_rt = MonteCarloBot(cfg_big, seed=0, realtime=True)
    r_hot, _ = mc_rt._budget(s_ffa)
    assert r_hot >= 12


def test_f11_tarjan_articulation_cuts_never_marks_degree_1_root_leaf():
    s = from_layout(["#####", "#A.B#", "#####"])
    cuts = tarjan_articulation_cuts(s, s.idx(1, 1), max_pocket=12)
    assert s.idx(3, 1) not in cuts
    assert cuts == {s.idx(2, 1): 1}


def test_f12_rt_escape_path_prefers_faster_grass_over_earlier_dir4_sand():
    rows = ["#######", "#.....#", "#.....#", "#.....#", "#.....#", "#.....#", "#######"]
    floor = ["ggggggg", "gggsggg", "ggggggg", "ggggggg", "ggggggg", "ggggggg", "ggggggg"]
    cfg = RealtimeConfig(game=GameConfig(width=7, height=7, box_density=0.0, bomb_radius=1))
    g = RtGame(cfg, seed=1, grid_rows=rows, floor_rows=floor)
    g.state.players[0].x, g.state.players[0].y = 3.0, 2.0
    g.state.bombs.append(RtBomb(0, 1, 2.0, 2.0, fuse=0.6, radius=1))
    d = discrete_state(g, me=0)
    path = rt_escape_path(d, 0, g.game_cfg)
    assert path is not None and path[1] == d.idx(3, 3)


def test_f13_planner_decide_throw_lv2_allows_shortened_landing_near_border():
    cfg = RealtimeConfig(game=GameConfig(width=9, height=9, box_density=0.0, bomb_radius=2), floor="grass")
    g = RtGame(cfg, seed=1)
    p = g.state.players[0]
    p.x, p.y = 5.0, 1.0
    p.face = (1, 0)
    p.stats.can_throw = 2
    g.state.players[1].x, g.state.players[1].y = 7.0, 1.0
    g.state.bombs.append(RtBomb(1, 0, 5.0, 1.0, fuse=1.5, radius=2))
    bot = PlannerBot(g.game_cfg, seed=0)
    assert bot.decide_throw(g, 0) is True


def test_f14_montecarlo_decide_throw_cache_invalidates_on_time_reset_and_new_bomb():
    cfg = RealtimeConfig(game=GameConfig(box_density=0.0), floor="grass")
    g = RtGame(cfg, seed=1)
    p = g.state.players[0]
    p.x, p.y = 1.0, 1.0
    p.face = (1, 0)
    p.stats.can_throw = 1
    g.state.bombs.append(RtBomb(0, 0, 1.0, 1.0, fuse=1.2, radius=2))

    mc = MonteCarloBot(g.game_cfg, seed=5, realtime=True)
    g.state.time = 10.0
    _ = mc.decide_throw(g, 0)

    calls = 0
    orig_rollout = mc._rollout

    def spy(*args, **kwargs):
        nonlocal calls
        calls += 1
        return orig_rollout(*args, **kwargs)

    mc._rollout = spy
    g.state.time = 0.0
    _ = mc.decide_throw(g, 0)
    assert calls > 0

    calls = 0
    g.state.time = 0.05
    g.state.bombs.append(RtBomb(99, 1, 3.0, 1.0, fuse=0.5, radius=2))
    _ = mc.decide_throw(g, 0)
    assert calls > 0


def test_f15_randomsafe_no_deadend_suicide_and_flees_sliding_bomb():
    cfg = GameConfig(bomb_radius=2)
    s_dead = from_layout(["#####", "#A..#", "#####", "#..B#", "#####"])
    s_dead.grid[1 * 5 + 3] = 1
    bot = RandomSafeBot(cfg, seed=0)
    assert bot._can_drop_bomb(s_dead, 0, legal_actions(s_dead, 0, cfg)) is False

    s_slide = from_layout(["#######", "#.A...#", "#######", "#....B#", "#######"])
    s_slide.bombs.append(Bomb(0, 1, 4.0, 1.0, timer=3, radius=1, vx=-1.5, moved=True))
    moves = bot._away_moves(s_slide, s_slide.player_cell(0), legal_actions(s_slide, 0, cfg))
    assert moves == [Action.LEFT]


def test_f16_montecarlo_role_independence_and_item_protect_parity():
    src = pathlib.Path("bomberman/ai/montecarlo_bot.py").read_text(encoding="utf-8")
    assert "bomberman.ai.danger" not in src

    cfg = RealtimeConfig(game=GameConfig(box_density=0.0), powerups=True, powerup_rate=1.0)
    g = RtGame(cfg, seed=1)
    d = discrete_state(g, me=0)
    mc = MonteCarloBot(g.game_cfg, seed=1, realtime=True)
    cell = d.idx(2, 1)
    d.grid[cell] = 0
    mc._spawn_sampled_items(d, {cell})
    assert d.items and d.items[0].protect == 0.0


def test_f17_predict_absent_parity_without_obstacles_and_mc_chain_box_credit():
    cfg = GameConfig().with_physics({"kick": True, "knockback": True, "moving_obstacles": False})
    s = from_layout(put(OPEN_9, A=(4, 1), B=(7, 7)))
    s.bombs.append(Bomb(0, 1, 1.0, 1.0, 5, 2, vx=1.5, moved=True))
    t_pres = predict(s, 6, cfg, absent=None)
    t_abs = predict(s, 6, cfg, absent=0)
    assert [(x.flames, x.occupied) for x in t_pres] == [(x.flames, x.occupied) for x in t_abs]

    s2 = from_layout(put(OPEN_9, A=(1, 1), B=(7, 7), **{"+": (4, 3)}))
    s2.flames[s2.idx(3, 3)] = 2
    s2.bombs.append(Bomb(0, 0, 3.0, 3.0, timer=5, radius=2))
    mc = MonteCarloBot(GameConfig(), seed=0)
    assert mc._step(s2, 0, [Action.STAY, Action.STAY]) == 1


def test_f18_planner_rt_escape_reports_nonzero_ops():
    cfg = RealtimeConfig(game=GameConfig(box_density=0.0, bomb_timer=5, bomb_radius=2), floor="grass")
    g = RtGame(cfg, seed=1)
    g.state.bombs.append(RtBomb(0, 1, 1.0, 1.0, fuse=1.2, radius=2))
    d = discrete_state(g, me=0)
    bot = PlannerBot(g.game_cfg, seed=0)
    bot.act(d, 0)
    assert bot.debug["mode"] == "escape"
    assert bot.debug["compute"]["ops"] > 0


def test_f19_throw_level_2_preserved_in_fallback_and_speed_weighted_reach_uses_max():
    cfg = GameConfig()
    s = from_layout(put(OPEN_9, A=(1, 1), B=(7, 7)))
    s.players.append(s.players[1].copy())
    s.players[2].id = 2
    s.players[2].x, s.players[2].y = 1.0, 7.0
    s.rt = {"tick_seconds": 0.3, "base_speed": 4.0, "player_speeds": [4.0, 4.0, 6.4]}
    reach = speed_weighted_reach(s, 0, 3, cfg, start=s.idx(3, 4))
    assert s.idx(3, 1) in reach and reach[s.idx(3, 1)] <= 2

    s.players[1].can_throw = 2
    s.rt["player_throw_levels"] = [0]
    s.bombs.append(Bomb(0, 1, 7.0, 7.0, timer=2, radius=1))
    tl = predict(s, 4, cfg)
    caut = with_throw_threats(s, 0, tl, cfg)
    assert any(s.idx(4, 7) in info.occupied for info in caut[1:])


def test_f20_random_bot_dead_state_telemetry_and_registry_rejects_unknown_params():
    cfg = GameConfig()
    s = new_game(cfg, seed=1)
    s.players[0].alive = False
    bot = RandomBot(cfg, seed=0)
    assert bot.act(s, 0) == Action.STAY
    assert bot.debug["mode"] == "stunned" and bot.debug["compute"]["ops"] == 0

    with pytest.raises(TypeError):
        make_bot("random", cfg, 0, nonexistent_param=123)


def test_escape_path_rejects_stay_through_oncoming_obstacle_in_absent_prediction():
    from bomberman.engine.state import Obstacle

    phys_cfg = GameConfig().with_physics(True)
    rows = [
        "#########",
        "#....+.A#",
        "#.#.#+#.#",
        "#.......#",
        "#+#.#+#+#",
        "#.......#",
        "#.#+#+#.#",
        "#..+.+.B#",
        "#########",
    ]
    s = from_layout(rows)
    s.obstacles.append(Obstacle(0, 4.5, 3.0, 0.5, 0.0))
    step(s, [Action.BOMB, Action.STAY], phys_cfg)
    tl = predict(s, default_horizon(phys_cfg, s), phys_cfg, absent=0)
    assert escape_path(s, 0, tl, phys_cfg) is None
