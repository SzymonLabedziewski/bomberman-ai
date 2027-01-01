"""Testy granic algorytmicznych, 100% bezpieczeństwa RandomSafe, determinizmu Plannera
oraz SM-MCTS / szybkości MonteCarlo.
"""

from __future__ import annotations

import pathlib

from bomberman.ai.baselines import RandomSafeBot
from bomberman.ai.danger import (
    default_horizon,
    escape_path,
    kickers_reach,
    opponent_escape_analysis,
    predict,
    rt_escape_path,
)
from bomberman.ai.montecarlo_bot import MonteCarloBot
from bomberman.ai.planner_bot import PlannerBot
from bomberman.config import GameConfig
from bomberman.engine import Action, Bomb, from_layout, new_game, step
from bomberman.engine.state import EMPTY, WALL
from bomberman.realtime.bots import BotDriver, discrete_state
from bomberman.realtime.config import RealtimeConfig
from bomberman.realtime.engine import RtGame
from bomberman.realtime.state import RtBomb, RtItem
from tests.conftest import OPEN_9, put

AI_DIR = pathlib.Path(__file__).resolve().parents[1] / "bomberman" / "ai"


def test_randomsafe_avoids_enemy_bombs_and_chain_reactions(cfg):
    """RandomSafe musi uciekać także przed bombami przeciwnika i reakcjami łańcuchowymi."""
    s = from_layout(put(OPEN_9, A=(1, 1), B=(7, 7)))
    s.bombs.append(Bomb(0, 1, 1.0, 2.0, 2, 2))
    s.players[1].bombs_used = 1
    for seed in range(20):
        sim = s.clone()
        bot = RandomSafeBot(cfg, seed=seed)
        for _ in range(2):
            a = bot.act(sim, 0)
            step(sim, [a, Action.STAY], cfg)
        assert sim.players[0].alive, f"RandomSafe nie uciekł przed bombą wroga (seed={seed})"


def test_randomsafe_is_independent_and_uses_randomness(cfg):
    """RandomSafe nie importuje features.py i na symetrycznej bezpiecznej planszy losuje różne kierunki."""
    src = (AI_DIR / "baselines.py").read_text(encoding="utf-8")
    assert "bomberman.ai.features" not in src
    assert RandomSafeBot.handles_items is True

    s = from_layout(put(OPEN_9, A=(4, 4), B=(7, 7)))
    seen: set[Action] = set()
    for seed in range(30):
        bot = RandomSafeBot(cfg, seed=seed)
        seen.add(bot.act(s, 0))
    assert len(seen) >= 2, f"RandomSafe powinien losować różne bezpieczne ruchy, dał tylko: {seen}"


def test_randomsafe_does_not_receive_foreign_seek_item():
    """BotDriver nie wstrzykuje cudzego seek_item do RandomSafe (handles_items=True)."""
    rt_cfg = RealtimeConfig(game=GameConfig(box_density=0.0), powerups=True, floor="grass")
    g = RtGame(rt_cfg, seed=1)
    g.state.items.append(RtItem(0, "bomb_up", 6, 1))
    bot = RandomSafeBot(g.game_cfg, seed=0)
    drv = BotDriver(bot, 0, g, seek_items=True, sync=True)
    drv.update(g)
    assert drv.debug.get("mode") != "loot"


def test_planner_is_100_percent_deterministic(cfg):
    """Planner musi zwracać identyczne akcje niezależnie od seeda."""
    for map_seed in range(3):
        s1 = new_game(cfg, map_seed)
        s2 = new_game(cfg, map_seed)
        p1 = PlannerBot(cfg, seed=1)
        p2 = PlannerBot(cfg, seed=99999)
        for _ in range(35):
            a1 = p1.act(s1, 0)
            a2 = p2.act(s2, 0)
            assert a1 == a2, f"Planner był niedeterministyczny na seed={map_seed}"
            step(s1, [a1, Action.STAY], cfg)
            step(s2, [a2, Action.STAY], cfg)


def test_opponent_escape_analysis_respects_kick_ability(cfg):
    """W tym samym położeniu przeciwnik z `can_kick=True` nie jest hard_trapped, a bez `kick` jest."""
    rows = [
        "#######",
        "#A....#",
        "#+#####",
        "#....B#",
        "#######",
    ]
    s_no_kick = from_layout(rows)
    s_no_kick.bombs.append(Bomb(0, 1, 2.0, 1.0, timer=2, radius=2))
    tl = predict(s_no_kick, default_horizon(cfg, s_no_kick), cfg)
    info_no = opponent_escape_analysis(s_no_kick, 0, tl, cfg)
    assert info_no.hard_trapped is True
    assert info_no.can_kick_escape is False

    s_kick = from_layout(rows)
    s_kick.players[0].can_kick = True
    s_kick.bombs.append(Bomb(0, 1, 2.0, 1.0, timer=2, radius=2))
    tl_k = predict(s_kick, default_horizon(cfg, s_kick), cfg)
    info_k = opponent_escape_analysis(s_kick, 0, tl_k, cfg)
    assert info_k.hard_trapped is False
    assert info_k.can_kick_escape is True


def test_kickers_reach_ignores_opponents_without_kick(cfg):
    """kickers_reach uwzględnia wyłącznie żywych przeciwników faktycznie potrafiących kopać."""
    s = from_layout(put(OPEN_9, A=(1, 1), B=(7, 7)))
    assert kickers_reach(s, 0, 10, cfg) == {}
    s.players[1].can_kick = True
    kr = kickers_reach(s, 0, 10, cfg)
    assert kr.get(s.player_cell(1)) == 0


def test_rt_escape_path_preserves_wait_before_flame():
    """rt_escape_path musi zachować duplikat komórki dla STAY (czekanie na wygaśnięcie ognia)."""
    rt_cfg = RealtimeConfig(game=GameConfig(box_density=0.0), floor="grass")
    grid_rows = [
        "#######",
        "#..#..#",
        "#A.#.B#",
        "###.###",
        "#.....#",
        "#.....#",
        "#######",
    ]
    floor_rows = ["g" * 7] * 7
    g = RtGame(rt_cfg, seed=1, grid_rows=grid_rows, floor_rows=floor_rows)
    # Na (1, 2) stoi A; na (2, 2) aktywny ogień wygasa po 0.15s (+0.20s marginesu = 0.35s),
    # a bomba na (1, 1) ma fuse=0.95s, więc gracz musi poczekać STAY na (1, 2), a potem wyjść na (2, 2).
    g.state.flames[2 * 7 + 2] = 0.15
    g.state.bombs.append(RtBomb(0, 0, 1.0, 1.0, fuse=0.95, radius=2))
    d = discrete_state(g, me=0)
    path = rt_escape_path(d, 0, g.game_cfg)
    assert path is not None
    # Przed wejściem na (2, 2) powinno pojawić się czekanie STAY na (1, 2)
    idx_1_2 = d.idx(1, 2)
    assert len(path) >= 2 and path[0] == idx_1_2 and path[1] == idx_1_2


def test_montecarlo_current_rollout_policy_returns_a_legal_root_action(cfg):
    """Aktualny Monte Carlo ocenia legalne akcje przez rollouty, bez dawnego fast-pruningu."""
    from bomberman.engine.rules import legal_actions

    state = from_layout(put(OPEN_9, A=(1, 1), B=(7, 7)))
    bot = MonteCarloBot(cfg, seed=7, rollouts=4, depth=4)
    action = bot.act(state, 0)

    assert action in legal_actions(state, 0, cfg)


def test_montecarlo_rt_item_pickup_updates_stats(cfg):
    """Aktualny rollout przejmuje jawny item realtime i aktualizuje statystyki gracza."""
    from bomberman.realtime.bots import discrete_state

    rt_cfg = RealtimeConfig(game=cfg, powerups=True, floor="grass")
    game = RtGame(rt_cfg, seed=5)
    state = discrete_state(game, me=0)
    cell = state.player_cell(0)
    state.items = [RtItem(77, "bomb_up", cell % state.width, cell // state.width)]
    bot = MonteCarloBot(cfg, seed=1, rollouts=4, depth=4, realtime=True)

    value_before = bot._power_value(state, 0)
    bot._advance_items(state)

    assert state.players[0].custom_max_bombs == 2
    assert bot._power_value(state, 0) > value_before
    assert not state.items


def test_bots_never_peek_hidden_crate_powerups():
    """Żaden z trzech botów nie korzysta z ukrytych mechanizmów losowania nagród ze skrzyń."""
    forbidden = ("roll_powerup", "RtGame.rng")
    for fname in ("baselines.py", "planner_bot.py", "montecarlo_bot.py"):
        text = (AI_DIR / fname).read_text(encoding="utf-8")
        for token in forbidden:
            assert token not in text, f"Plik {fname} zawiera niedozwolony token {token!r}"


def test_bot_driver_blocks_double_bomb_during_escape():
    """BotDriver nie wysyła drugiej bomby w trakcie aktywnej ucieczki ani przed upływem BOMB_COOLDOWN_S."""
    from bomberman.realtime.bots import Decision

    rt_cfg = RealtimeConfig(game=GameConfig(box_density=0.0, max_bombs=2), floor="grass")
    g = RtGame(rt_cfg, seed=1)
    p = g.state.players[0]
    p.x, p.y = 3.0, 1.0
    bot = PlannerBot(g.game_cfg, seed=0)
    drv = BotDriver(bot, 0, g, seek_items=False, sync=True)

    # Pierwsza bomba z planem ucieczki w dół
    drv._apply(g, Decision(Action.BOMB, (3, 1), 1.0, {"mode": "attack", "plan": [[3, 1], [3, 2], [3, 3]]}))
    assert len(g.controls[0].bombs) == 1
    assert drv._commit_mode == "escape"

    # Próba natychmiastowej drugiej bomby (16 ms później) w trakcie ucieczki musi być zablokowana
    g.state.time += 0.016
    drv._apply(g, Decision(Action.BOMB, (3, 1), 1.0, {"mode": "attack", "plan": [[3, 1], [4, 1]]}))
    assert len(g.controls[0].bombs) == 1


def test_planner_farms_crates_when_underpowered_and_enemy_far():
    """W RT z power-upami, gdy Planner jest słabszy od rywala i daleko, kieruje się na skupisko skrzyń."""
    rt_cfg = RealtimeConfig(game=GameConfig(box_density=0.0), powerups=True, floor="grass")
    grid_rows = [
        "###########",
        "#A....#...#",
        "#.#.#.#.#.#",
        "#.++......#",
        "#.#.#.#.#.#",
        "#.........#",
        "#.#.#.#.#.#",
        "#.........#",
        "#.#.#.#.#.#",
        "#........B#",
        "###########",
    ]
    floor_rows = ["g" * 11] * 11
    g = RtGame(rt_cfg, seed=1, grid_rows=grid_rows, floor_rows=floor_rows)
    # Rywal B ma już ulepszenia, a A jest bazowy
    g.state.players[1].stats.max_bombs = 3
    g.state.players[1].stats.radius = 3
    g.state.players[1].stats.speed = 5.2
    d = discrete_state(g, me=0)
    bot = PlannerBot(g.game_cfg, seed=0)
    act = bot.act(d, 0)
    # W dół leży skupisko skrzyń (2,3)+(3,3), a w prawo pusta droga na odległego B
    assert act == Action.DOWN, f"Planner powinien najpierw farmić skupisko skrzyń, a wybrał: {act}"


def test_planner_does_not_place_second_bomb_in_enemy_bomb_line_rt():
    """Z `max_bombs=2` w RT Planner nie dokłada 2. bomby w tej samej linii co bliska bomba przeciwnika."""
    rt_cfg = RealtimeConfig(game=GameConfig(box_density=0.0, bomb_radius=2, bomb_timer=5), floor="grass", powerups=True)
    g = RtGame(rt_cfg, seed=1)
    p0 = g.state.players[0]
    p0.x, p0.y = 3.0, 5.0
    p0.stats.max_bombs = 2
    p0.stats.radius = 2
    p0.bombs_used = 1
    g.state.players[1].x, g.state.players[1].y = 3.0, 1.0
    # Bomba wroga na (3, 2) oraz własna na (3, 5) — na (3, 4) nie wolno dokładać 2. bomby!
    g.state.bombs.append(RtBomb(1, 1, 3.0, 2.0, fuse=0.9, radius=2))
    g.state.bombs.append(RtBomb(2, 0, 3.0, 5.0, fuse=1.4, radius=2))
    p0.x, p0.y = 3.0, 4.0
    d = discrete_state(g, me=0)
    bot = PlannerBot(g.game_cfg, seed=0)
    assert bot.act(d, 0) != Action.BOMB


def test_bot_driver_does_not_freeze_on_reverse_escape():
    """Po dotarciu do celu (`approach`) natychmiastowa decyzja `escape` wstecz NIE może zamrażać bota."""
    from bomberman.realtime.bots import Decision

    rt_cfg = RealtimeConfig(game=GameConfig(box_density=0.0, bomb_timer=4, bomb_radius=1), floor="grass")
    g = RtGame(rt_cfg, seed=1)
    p = g.state.players[0]
    p.x, p.y = 2.0, 5.0
    g.state.bombs.append(RtBomb(10, 1, 3.0, 5.0, fuse=0.55, radius=1))
    drv = BotDriver(PlannerBot(g.game_cfg, seed=0), 0, g, seek_items=False, sync=True)
    # Symulacja przestarzałego move_dir=(1,0) na już osiągniętym polu (2,5) w trybie approach
    drv.target = (2.0, 5.0)
    drv.move_dir = (1, 0)
    drv._commit_mode = "approach"
    drv._apply(g, Decision(Action.LEFT, (2, 5), 0.5, {"mode": "escape", "plan": [[2, 5], [1, 5]]}))
    assert drv.target == (1.0, 5.0), f"BotDriver zamroził ucieczkę na {drv.target}!"
    assert drv._commit_mode == "escape"


def test_bot_driver_event_driven_calm_reduces_calls_and_wakes_on_bomb():
    """Na spokojnej trasie event-driven ogranicza wywołania `act()`, a nowa bomba budzi bota w 1 klatkę."""
    rt_cfg = RealtimeConfig(game=GameConfig(width=11, height=11, box_density=0.0), floor="grass")
    grid_rows = [
        "###########",
        "#A........#",
        "#.#.#.#.#.#",
        "#.........#",
        "#.#.#.#.#.#",
        "#.........#",
        "#.#.#.#.#.#",
        "#.........#",
        "#.#.#.#.#.#",
        "#........B#",
        "###########",
    ]
    g = RtGame(rt_cfg, seed=1, grid_rows=grid_rows, floor_rows=["g" * 11] * 11)
    calls = 0

    class CountingPlanner(PlannerBot):
        def act(self, state, me):
            nonlocal calls
            calls += 1
            return super().act(state, me)

    drv = BotDriver(CountingPlanner(g.game_cfg, seed=0), 0, g, seek_items=False, sync=True)
    for _ in range(35):
        drv.update(g)
        g.step(rt_cfg.dt)
    assert calls <= 3, f"Event-driven powinien ograniczyć liczbę decyzji na spokojnej trasie, było {calls}"

    # Nagła bomba obok gracza musi obudzić bota natychmiast (w 1 klatkę, bez czekania na min_interval)
    calls_before = calls
    p = g.state.players[0]
    g.state.bombs.append(RtBomb(77, 1, float(p.cell[0]), float(p.cell[1]), fuse=1.2, radius=2))
    drv.update(g)
    assert calls == calls_before + 1, "Nowa bomba powinna natychmiast wymusić ponowne wywołanie act()"


def test_danger_kinematics_and_bomb_slide_distance():
    """Analityczne wzory `rt_ice_penalties` i `bomb_slide_distance` odpowiadają fizyce trawy/lodu/piasku."""
    from bomberman.ai.danger import bomb_slide_distance, rt_ice_penalties

    s0, t0 = rt_ice_penalties(4.0)
    s1, t1 = rt_ice_penalties(6.4)
    assert s1 > s0 and t1 > t0

    grid_rows = ["#############", "#A..........#", "#############"]
    for preset, expected_min, expected_max in (("grass", 2, 4), ("ice", 8, 12), ("sand", 1, 2)):
        rt_cfg = RealtimeConfig(game=GameConfig(width=13, height=7, box_density=0.0), floor=preset)
        g = RtGame(rt_cfg, seed=1)
        g.state.players[0].x, g.state.players[0].y = 1.0, 1.0
        g.state.players[1].x, g.state.players[1].y = 11.0, 5.0
        d = discrete_state(g, me=0)
        sd, _ = bomb_slide_distance(d, d.idx(1, 1), 1, 0, g.game_cfg)
        assert expected_min <= sd <= expected_max, f"{preset}: slide_d={sd}"


def test_planner_places_safe_bomb_on_sand_rt():
    """Po usunięciu podwójnego karania piasku Planner bezpiecznie stawia bombę na `sand` i przeżywa."""
    rt_cfg = RealtimeConfig(game=GameConfig(box_density=0.0, bomb_timer=4, bomb_radius=1), floor="sand", powerups=True)
    grid_rows = [
        "#########",
        "#A.+....#",
        "#.#.#.#.#",
        "#+......#",
        "#.#.#.#.#",
        "#.......#",
        "#.#.#.#.#",
        "#......B#",
        "#########",
    ]
    g = RtGame(rt_cfg, seed=1, grid_rows=grid_rows, floor_rows=["s" * 9] * 9)
    bot = PlannerBot(g.game_cfg, seed=0)
    # Z pozycji (2, 1) obok skrzyni (3, 1) Planner od razu kładzie bombę na piasku!
    g.state.players[0].x, g.state.players[0].y = 2.0, 1.0
    d = discrete_state(g, me=0)
    act = bot.act(d, 0)
    assert act == Action.BOMB, f"Planner powinien bezpiecznie wysadzić skrzynię na piasku (timer=4, rad=1), dał {act}"
    assert len(bot.debug.get("plan", [])) >= 2
    drv = BotDriver(bot, 0, g, seek_items=False, sync=True)
    placed = False
    for _ in range(180):
        drv.update(g)
        evs = g.step(rt_cfg.dt)
        if any(e["type"] == "bomb" and e["player"] == 0 for e in evs):
            placed = True
    assert placed, "Planner powinien faktycznie postawić bombę na piasku"
    assert g.state.players[0].alive, "Planner powinien bezpiecznie przeżyć swoją bombę na piasku"


def test_planner_pincer_second_bomb_traps_opponent(cfg):
    """Z `max_bombs=2` Planner dokłada drugą bombę zamykającą rywala w ślepym zaułku."""
    rows = [
        "#########",
        "#..#....#",
        "#.+#.B..#",
        "#..#.#..#",
        "#...A...#",
        "#.#.#.#.#",
        "#.......#",
        "#.......#",
        "#########",
    ]
    s = from_layout(rows)
    s.players[0].custom_max_bombs = 2
    s.players[0].bombs_used = 1
    s.bombs.append(Bomb(0, 0, 5.0, 2.0, timer=4, radius=2))
    # Rywal B stoi na (5,2) zagrożony bombą (5,2); może uciec tylko w górę lub w prawo
    s.players[1].x, s.players[1].y = 5.0, 1.0
    s.players[0].x, s.players[0].y = 6.0, 1.0
    bot = PlannerBot(cfg, seed=0)
    act = bot.act(s, 0)
    assert act == Action.BOMB, f"Planner powinien domknąć kleszcze 2. bombą, dał {act}"


def test_montecarlo_rt_rejects_imminent_blast_and_adaptive_budget():
    """MC odrzuca wejście w wybuchającą zaraz bombę (poprawka `start_t_s`) i skaluje budżet w trybie calm."""
    rt_cfg = RealtimeConfig(game=GameConfig(box_density=0.0, bomb_timer=4, bomb_radius=1), floor="grass")
    g = RtGame(rt_cfg, seed=1)
    g.state.players[0].x, g.state.players[0].y = 1.0, 5.0
    g.state.players[1].x, g.state.players[1].y = 7.0, 5.0
    g.state.bombs.append(RtBomb(10, 1, 3.0, 5.0, fuse=0.30, radius=1))
    d = discrete_state(g, me=0)

    mc1 = MonteCarloBot(g.game_cfg, seed=7, realtime=True)
    mc2 = MonteCarloBot(g.game_cfg, seed=7, realtime=True)
    a1 = mc1.act(d, 0)
    a2 = mc2.act(d, 0)
    assert a1 == a2, "MC musi być deterministyczny dla tego samego seeda"
    assert a1 != Action.RIGHT, f"MC nie może wejść na (2,5) w wybuchającą za 0.30s bombę! values={mc1.debug.get('values')}"
    assert mc1.debug.get("values", {}).get("RIGHT", 0.0) <= -0.85

    # Aktualny interfejs budżetu przyjmuje stan, a nie dawne flagi calm/hot.
    from dataclasses import replace

    budget_cfg = replace(g.game_cfg, width=15, height=15)
    budget_rt_cfg = RealtimeConfig(game=budget_cfg, floor="grass")
    calm_game = RtGame(budget_rt_cfg, seed=2)
    calm_state = discrete_state(calm_game, me=0)
    budget_bot = MonteCarloBot(budget_cfg, seed=7, rollouts=32, depth=4, realtime=True)
    calm_rollouts, calm_depth = budget_bot._budget(calm_state)
    hot_state = calm_state.clone()
    hot_state.bombs.append(Bomb(99, 1, 7.0, 7.0, timer=4, radius=1))
    hot_rollouts, hot_depth = budget_bot._budget(hot_state)
    assert hot_rollouts * hot_depth < calm_rollouts * calm_depth


def test_review_fixes_voronoi_bombs_and_rt_contested_blocking():
    """Weryfikacja poprawek z audytu: Voronoi uwzględnia bomby, a `contested_s` blokuje ryzykowną bombę w RT."""
    from bomberman.ai.danger import speed_weighted_reach_s

    rt_cfg = RealtimeConfig(game=GameConfig(box_density=0.0, bomb_timer=4, bomb_radius=2), floor="grass")
    grid_rows = [
        "#########",
        "#A.B....#",
        "###.###.#",
        "#.......#",
        "#.#.#.#.#",
        "#.......#",
        "#.#.#.#.#",
        "#.......#",
        "#########",
    ]
    g = RtGame(rt_cfg, seed=1, grid_rows=grid_rows, floor_rows=["g" * 9] * 9)
    d = discrete_state(g, me=0)
    rs = speed_weighted_reach_s(d, 0, 2.0)
    assert rs.get(d.idx(2, 1), 99.0) < 0.35

    # Na (1,1) jedyną drogą ucieczki jest (2,1), tuż przy B na (3,1) -> Planner nie może postawić bomby
    p_bot = PlannerBot(g.game_cfg, seed=0)
    assert p_bot.act(d, 0) != Action.BOMB

    # Voronoi uwzględnia bombę jako przeszkodę w korytarzu
    v_open = p_bot._voronoi_counts(d, 0)
    d_b = d.clone()
    d_b.bombs.append(Bomb(1, 0, 2.0, 1.0, timer=4, radius=2))
    v_blocked = p_bot._voronoi_counts(d_b, 0)
    assert v_blocked[0] < v_open[0], f"Bomba w korytarzu powinna zmniejszyć terytorium Voronoi: {v_open} -> {v_blocked}"


def test_planner_bombs_single_crate_when_farming_without_4_5_paralysis():
    """Planner po dojściu do skrzyni w fazie farmienia nie jest paraliżowany sztywną karą -4.5."""
    rt_cfg = RealtimeConfig(game=GameConfig(box_density=0.0, bomb_timer=5, bomb_radius=1), powerups=True, floor="grass")
    rows = [
        "#########",
        "#A+.....#",
        "#.#.#.#.#",
        "#.......#",
        "#.#.#.#.#",
        "#.......#",
        "#.#.#.#.#",
        "#......B#",
        "#########",
    ]
    g = RtGame(rt_cfg, seed=1, grid_rows=rows, floor_rows=["g" * 9] * 9)
    d = discrete_state(g, me=0)
    bot = PlannerBot(g.game_cfg, seed=0)
    assert bot.act(d, 0) == Action.BOMB


def test_rt_escape_path_uses_freed_box_after_explosion():
    """_rt_blast_intervals wyznacza box_clear dla skrzyni zniszczonej przez wybuch."""
    from bomberman.ai.danger import _rt_blast_intervals
    rt_cfg = RealtimeConfig(game=GameConfig(box_density=0.0, bomb_timer=5, bomb_radius=1), floor="grass")
    rows = [
        "#######",
        "#A.+..#",
        "###.###",
        "#....B#",
        "#######",
    ]
    g = RtGame(rt_cfg, seed=1, grid_rows=rows, floor_rows=["g" * 7] * 5)
    g.state.bombs.append(RtBomb(1, 1, 2.0, 1.0, fuse=0.10, radius=1))
    d = discrete_state(g, me=0)
    _, _, _, box_clear = _rt_blast_intervals(d, g.game_cfg)
    assert d.idx(3, 1) in box_clear


def test_randomsafe_bombs_in_ffa_when_distant_bomb_exists_and_decides_throw_once():
    """RandomSafe może kłaść bomby, gdy daleka bomba wroga nie leży w jego krzyżu; decide_throw losuje raz na bomb.id."""
    cfg = GameConfig()
    s = from_layout(put(OPEN_9, A=(1, 1), B=(7, 7)))
    s.bombs.append(Bomb(0, 1, 7.0, 7.0, 5, 2))
    bot = RandomSafeBot(cfg, seed=0)
    assert bot._can_drop_bomb(s, 0, [Action.STAY, Action.RIGHT, Action.DOWN, Action.BOMB]) is True

    rt_cfg = RealtimeConfig(game=GameConfig(box_density=0.0), floor="grass")
    g = RtGame(rt_cfg, seed=1)
    g.state.players[0].x, g.state.players[0].y = 1.0, 1.0
    g.state.bombs.append(RtBomb(42, 0, 1.0, 1.0, fuse=1.5, radius=2))
    first = bot.decide_throw(g, 0)
    assert all(bot.decide_throw(g, 0) == first for _ in range(20))
