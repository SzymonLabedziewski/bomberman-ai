"""Testy zmodernizowanego modułu AI: FFA 4 graczy, indywidualne umiejętności, kopanie, realtime i podłoża."""

import pytest

from bomberman.ai.baselines import RandomBot, RandomSafeBot
from bomberman.ai.danger import compute_contested_cells, default_horizon, has_escape, predict
from bomberman.ai.montecarlo_bot import MonteCarloBot
from bomberman.ai.planner_bot import PlannerBot
from bomberman.config import GameConfig
from bomberman.engine.board import from_layout
from bomberman.engine.rules import legal_actions, step
from bomberman.engine.state import Action, Bomb, Player
from bomberman.realtime.bots import BotDriver, discrete_state
from bomberman.realtime.config import RealtimeConfig
from bomberman.realtime.engine import RtGame
from bomberman.realtime.state import RtBomb
from tests.conftest import OPEN_9, put


LAYOUT_4P = [
    "#########",
    "#A.....C#",
    "#.#.#.#.#",
    "#.......#",
    "#.#.#.#.#",
    "#.......#",
    "#.#.#.#.#",
    "#D.....B#",
    "#########",
]


def test_player_effective_methods():
    cfg = GameConfig(bomb_timer=5, bomb_radius=2, max_bombs=1)
    p = Player(0, 1.0, 1.0)
    assert p.effective_max_bombs(cfg) == 1
    assert p.effective_bomb_timer(cfg) == 5
    assert p.effective_bomb_radius(cfg) == 2
    assert p.has_kick(cfg) is False

    p.custom_max_bombs = 3
    p.custom_bomb_timer = 7
    p.custom_bomb_radius = 4
    p.can_kick = True
    assert p.effective_max_bombs(cfg) == 3
    assert p.effective_bomb_timer(cfg) == 7
    assert p.effective_bomb_radius(cfg) == 4
    assert p.has_kick(cfg) is True


def test_dynamic_default_horizon_and_contested():
    cfg = GameConfig(bomb_timer=5, flame_duration=2)
    s = from_layout(LAYOUT_4P, n_players=4)
    # Bez bomb: 5 + 2 + 4 = 11
    assert default_horizon(cfg, s) == 11

    s.bombs.append(Bomb(0, 0, 1.0, 1.0, 8, 2))
    # Z bombą z timer=8: 8 + 2 + 4 = 14
    assert default_horizon(cfg, s) == 14

    # compute_contested_cells dla 4 graczy
    contested = compute_contested_cells(s, 0, None, cfg)
    assert len(contested) > 0
    # Pola sąsiednie innych graczy powinny być osiągalne dla nich w 1 ticku
    assert contested.get(s.player_cell(1) - 1) == 1 or contested.get(s.player_cell(2) - 1) == 1


def test_bots_ffa_4_players():
    cfg = GameConfig()
    s = from_layout(LAYOUT_4P, n_players=4)
    bots = [
        PlannerBot(cfg, seed=0),
        MonteCarloBot(cfg, seed=1, rollouts=5, depth=4),
        RandomSafeBot(cfg, seed=2),
        RandomBot(cfg, seed=3),
    ]
    for _ in range(25):
        acts = [bot.act(s, i) for i, bot in enumerate(bots)]
        for i, a in enumerate(acts):
            assert a in legal_actions(s, i, cfg)
        step(s, acts, cfg)
        if s.done:
            break


def test_bots_custom_bomb_timer_and_multi_bomb():
    cfg = GameConfig()
    corner_layout = [
        "#####",
        "#A+.#",
        "#+..#",
        "#..B#",
        "#####",
    ]
    s_corner = from_layout(corner_layout)
    s_corner.players[0].custom_bomb_timer = 7
    mc = MonteCarloBot(cfg, seed=42, rollouts=8, depth=5)
    action = mc.act(s_corner, 0)
    assert action != Action.BOMB

    s_open = from_layout(LAYOUT_4P, n_players=2)
    s_open.players[0].custom_max_bombs = 2
    planner = PlannerBot(cfg, seed=1)
    for _ in range(15):
        a0 = planner.act(s_open, 0)
        assert a0 in legal_actions(s_open, 0, cfg)
        step(s_open, [a0, Action.STAY], cfg)


def test_planner_uses_individual_kick():
    cfg = GameConfig()
    assert cfg.physics.kick is False
    # Gracz A na (1,1), zablokowany od dołu skrzynią na (1,2).
    # Bomba przeciwnika stoi na (2,1) z timer=3 i radius=2.
    # Jedynym ratunkiem przed wybuchem jest defensywne kopnięcie bomby w prawo (Action.RIGHT).
    s = from_layout([
        "#######",
        "#A....#",
        "#+#####",
        "#....B#",
        "#######",
    ])
    s.players[0].can_kick = True
    s.bombs.append(Bomb(0, 1, 2.0, 1.0, timer=3, radius=2))
    planner = PlannerBot(cfg, seed=0)
    legal = legal_actions(s, 0, cfg)
    assert Action.RIGHT in legal
    act = planner.act(s, 0)
    assert act == Action.RIGHT
    assert planner.debug.get("mode") == "escape"

    # Upewnij się, że kopnięta bomba ślizga się w kolejnych krokach nawet bez globalnego kick=True
    step(s, [act, Action.STAY], cfg)
    assert s.bombs[0].vx > 0 and s.bombs[0].x > 2.0
    step(s, [Action.STAY, Action.STAY], cfg)
    assert s.bombs[0].x > 4.0


def test_realtime_bots_use_powerups_and_survive_ice_sand():
    rt_cfg = RealtimeConfig()
    game = RtGame(rt_cfg, seed=1)

    # 1. Przekazywanie statystyk do discrete_state
    game.state.players[0].stats.radius = 4
    game.state.players[0].stats.can_kick = True
    game.state.players[0].stats.max_bombs = 3
    d_state = discrete_state(game, me=0)
    assert d_state.players[0].custom_bomb_radius == 4
    assert d_state.players[0].can_kick is True
    assert d_state.players[0].custom_max_bombs == 3

    # 2. Bomby w locie (flight) trafiają na pole docelowe; lont tyka także w locie
    flying = RtBomb(10, 0, 2.0, 1.0, fuse=2.0, radius=2, flight=(1.0, 1.0, 4.0, 1.0, 0.2, 0.6))
    game.state.bombs.append(flying)
    d_state2 = discrete_state(game, me=0)
    b_disc = next(b for b in d_state2.bombs if b.id == 10)
    assert b_disc.cell == (4, 1)
    assert b_disc.timer == int(2.0 / rt_cfg.tick_seconds)

    # 3. Piasek skaluje tylko new_bomb_fuse / custom_bomb_timer — nie timery istniejących bomb
    w = game.state.width
    game.state.floor[game.state.players[0].cell[1] * w + game.state.players[0].cell[0]] = "s"
    d_sand = discrete_state(game, me=0)
    b_sand = next(b for b in d_sand.bombs if b.id == 10)
    assert b_sand.timer == b_disc.timer
    assert d_sand.rt["new_bomb_fuse"] < d_state2.rt["new_bomb_fuse"] or d_sand.rt["speed_ratio"] < 1.0
    assert d_sand.players[0].custom_bomb_timer >= d_sand.players[0].effective_bomb_radius(game.game_cfg) + 2

    # 4. BotDriver i umiejętność THROW (bezpieczny rzut vs rzut w ścianę obramowania)
    game.state.players[0].stats.can_throw = True
    cx, cy = game.state.players[0].cell

    # 4a. Rzut w ścianę obramowania z (7, 1) w prawo jest blokowany dla bezpieczeństwa
    game.state.players[0].x, game.state.players[0].y = 7.0, 1.0
    game.state.players[0].face = (1, 0)
    edge_bomb = RtBomb(21, 0, 7.0, 1.0, fuse=3.0, radius=2)
    game.state.bombs.append(edge_bomb)
    bot = PlannerBot(game.game_cfg, seed=0)
    driver = BotDriver(bot, 0, game, sync=True)
    driver.update(game)
    assert len(game.controls[0].throws) == 0

    # 4b. Rzut z (1, 1) w otwartą przestrzeń w stronę wroga na (4, 1)
    game.state.bombs.remove(edge_bomb)
    game.state.players[0].x, game.state.players[0].y = 1.0, 1.0
    game.state.players[0].face = (1, 0)
    game.state.bombs.append(RtBomb(20, 0, 1.0, 1.0, fuse=3.0, radius=2))
    game.state.players[1].x, game.state.players[1].y = 4.0, 1.0

    driver.update(game)
    assert len(game.controls[0].throws) > 0
