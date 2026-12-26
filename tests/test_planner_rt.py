"""Planner w trybie czasu rzeczywistego: czasowy model ucieczki i spójność zapalnika z mostem realtime."""

from bomberman.ai.danger import escape_path, predict
from bomberman.ai.planner_bot import RT_ESCAPE_STEPS, PlannerBot
from bomberman.ai.registry import make_bot
from bomberman.engine import Action, Bomb, from_layout, step
from bomberman.realtime.bots import BotDriver, discrete_state
from bomberman.realtime.config import load_realtime_config
from bomberman.realtime.engine import RtGame
from tests.conftest import OPEN_9, put

RT_GRID = [
    "#########",
    "#A......#",
    "#.#.#.#.#",
    "#.......#",
    "#.#.#.#.#",
    "#......B#",
    "#########",
]


def _corner_bomb(cfg):
    s = from_layout(put(OPEN_9, A=(1, 1), B=(7, 7)))
    step(s, [Action.BOMB, Action.STAY], cfg)
    return s, predict(s, 10, cfg)


def test_timed_escape_with_unit_cost_matches_classic_bfs(cfg):
    s, tl = _corner_bomb(cfg)
    classic = escape_path(s, 0, tl, cfg)
    timed = escape_path(s, 0, tl, cfg, step_cost=lambda _c: 1)
    assert classic is not None and timed is not None
    assert len(timed) == len(classic) == 4


def test_slow_terrain_cost_makes_tight_escape_impossible(cfg):
    s, tl = _corner_bomb(cfg)
    assert escape_path(s, 0, tl, cfg, step_cost=lambda _c: 2) is None, \
        "trzy kroki po 2 ticki nie mieszczą się w zapalniku 5"


def test_fire_margin_requires_spare_ticks(cfg):
    s, tl = _corner_bomb(cfg)
    assert escape_path(s, 0, tl, cfg, fire_margin=2) is not None
    assert escape_path(s, 0, tl, cfg, fire_margin=3) is None


def _rt_game(floor_ch="g", **over):
    rt_cfg = load_realtime_config().with_match_overrides(over)
    floor = [floor_ch * len(RT_GRID[0])] * len(RT_GRID)
    return RtGame(rt_cfg, 1, RT_GRID, floor)


def test_discrete_state_reports_post_placement_fuse():
    g = _rt_game(bomb_timer=4)
    d = discrete_state(g, me=0)
    assert d.rt is not None and d.rt["new_bomb_fuse"] == 3, "pierwszy snapshot po postawieniu zaokrągla w dół"
    sand = discrete_state(_rt_game("s", bomb_timer=4), me=0)
    assert sand.rt["new_bomb_fuse"] < 3, "na piasku zapalnik jest dodatkowo skalowany prędkością"


def test_classic_state_has_no_rt_metadata(cfg):
    s = from_layout(put(OPEN_9, A=(1, 1), B=(7, 7)))
    assert s.rt is None and s.clone().rt is None


def test_planner_hypothetical_bomb_uses_snapshot_fuse():
    g = _rt_game(bomb_timer=4)
    d = discrete_state(g, me=0)
    bot = PlannerBot(g.game_cfg, 1)
    bot._rt = d.rt
    sim = bot._hypothetical(d, 0, Action.BOMB, Action.STAY)
    new = [b for b in sim.bombs if b.owner == 0]
    assert new and new[0].timer == d.rt["new_bomb_fuse"]


def test_planner_rt_keeps_one_own_bomb_at_a_time():
    g = _rt_game(bomb_timer=5)
    d = discrete_state(g, me=0)
    d.bombs.append(Bomb(99, 0, 5.0, 3.0, 4, 2))
    d.players[0].bombs_used = 1
    d.players[0].custom_max_bombs = 3
    bot = PlannerBot(g.game_cfg, 1)
    assert bot.act(d, 0) != Action.BOMB


def test_driver_commits_longer_escape_only_for_planner():
    g = _rt_game()
    planner = BotDriver(make_bot("planner", g.game_cfg, 1), 0, g, sync=True)
    rs = BotDriver(make_bot("randomsafe", g.game_cfg, 2), 1, g, sync=True)
    assert planner.escape_steps == RT_ESCAPE_STEPS > 3
    assert rs.escape_steps == 3


def test_planner_rt_escapes_after_own_bomb_instead_of_survive_mode():
    """Po postawieniu bomby snapshot nadal pokazuje ucieczkę: Planner nie przechodzi w tryb `survive`."""
    g = _rt_game(bomb_timer=3, bomb_radius=2)
    bots = [make_bot("planner", g.game_cfg, 1), make_bot("randomsafe", g.game_cfg, 2)]
    drivers = [BotDriver(b, i, g, seek_items=False, sync=True) for i, b in enumerate(bots)]
    modes_after_bomb: list[str] = []
    placed = False
    for _ in range(60 * 20):
        if g.done:
            break
        for d in drivers:
            d.update(g)
        events = g.step()
        if any(e["type"] == "bomb" and e["player"] == 0 for e in events):
            placed = True
        if placed and drivers[0].debug.get("mode"):
            modes_after_bomb.append(str(drivers[0].debug["mode"]))
            if len(modes_after_bomb) >= 3:
                break
    assert placed
    assert "survive" not in modes_after_bomb
