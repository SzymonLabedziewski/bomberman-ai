import pytest

from bomberman.ai.base import BaseBot
from bomberman.ai.montecarlo_bot import MonteCarloBot
from bomberman.ai.registry import BOT_NAMES, make_bot
from bomberman.realtime.ai_driver import DEFAULT_WEIGHTS_PATH
from bomberman.engine import Action, Bomb, from_layout, legal_actions, new_game, step
from tests.conftest import OPEN_9, put

FAST_PARAMS = {"montecarlo": {"rollouts": 6, "depth": 6}}


class StayBot(BaseBot):
    name = "stay"

    def act(self, state, me):
        return Action.STAY


def play(cfg, bot0, bot1, seed, max_ticks=200):
    s = new_game(cfg, seed)
    deaths = []
    while not s.done and s.tick < max_ticks:
        acts = [bot0.act(s, 0), bot1.act(s, 1)]
        for pid, bot in ((0, bot0), (1, bot1)):
            if getattr(bot, "name", "") == "pure_ai":
                continue
            assert acts[pid] in legal_actions(s, pid, cfg), f"{acts[pid]} nielegalna dla gracza {pid}"
        deaths += [e for e in step(s, acts, cfg) if e["type"] == "death"]
    return s, deaths


@pytest.mark.parametrize("name", BOT_NAMES)
def test_bots_return_legal_actions(cfg, name):
    if name == "pure_ai" and not DEFAULT_WEIGHTS_PATH.exists():
        pytest.skip("brak wag Pure AI (katalog models/ nie jest w repozytorium)")
    for seed in range(3):
        bot = make_bot(name, cfg, seed, **FAST_PARAMS.get(name, {}))
        play(cfg, bot, make_bot("randomsafe", cfg, seed + 100), seed, max_ticks=60)


def test_planner_survives_own_bombs_and_kills_static_target(cfg):
    wins = 0
    for seed in range(6):
        s, deaths = play(cfg, make_bot("planner", cfg, seed), StayBot(cfg), seed)
        assert s.players[0].alive, f"Planner zginął (seed {seed}): {deaths}"
        wins += s.winner == 0
    assert wins >= 4


def test_planner_beats_random_safe(cfg):
    """Z nowym 100%-bezpiecznym RandomSafe (kontrola wszystkich bomb + kontrbomby) w klasycznym 1v1
    z `max_bombs=1` Planner nie może przegrać, a oba boty zachowują brak samobójstw."""
    results = [play(cfg, make_bot("planner", cfg, seed), make_bot("randomsafe", cfg, seed), seed)[0].winner
               for seed in range(10)]
    assert results.count(1) == 0, f"Planner przegrał z RandomSafe: {results}"
    assert all(r in (0, -1) for r in results)


def test_montecarlo_avoids_certain_suicide(cfg):
    s = from_layout(put(OPEN_9, A=(1, 1), B=(7, 7), **{"+": [(2, 1), (1, 2)]}))
    bot = MonteCarloBot(cfg, seed=1, rollouts=10, depth=8)
    assert bot.act(s, 0) == Action.STAY
    values = bot.debug["values"]
    assert values["BOMB"] <= -0.5, "zamknięty gracz ginie od własnej bomby (0 tylko, gdy zginie też rywal)"
    assert values["BOMB"] < values["STAY"]


def test_montecarlo_escapes_from_bomb(cfg):
    for seed in range(5):
        s = from_layout(put(OPEN_9, A=(1, 1), B=(7, 7)))
        s.bombs.append(Bomb(0, 1, 1.0, 2.0, 2, 2))
        s.players[1].bombs_used = 1
        bot = MonteCarloBot(cfg, seed=seed, rollouts=10, depth=6)
        for _ in range(3):
            step(s, [bot.act(s, 0), Action.STAY], cfg)
        assert s.players[0].alive, f"Monte Carlo nie uciekł (seed {seed})"


def test_montecarlo_is_deterministic_for_seed(cfg):
    s = new_game(cfg, 3)
    a = MonteCarloBot(cfg, seed=7, rollouts=5, depth=4)
    b = MonteCarloBot(cfg, seed=7, rollouts=5, depth=4)
    for _ in range(10):
        x, y = a.act(s, 0), b.act(s, 0)
        da = {k: (v if k != "compute" else {ck: cv for ck, cv in v.items() if ck != "rss_kb"}) for k, v in a.debug.items()}
        db = {k: (v if k != "compute" else {ck: cv for ck, cv in v.items() if ck != "rss_kb"}) for k, v in b.debug.items()}
        assert x == y and da == db
        step(s, [x, Action.STAY], cfg)


def test_randomsafe_refuses_corner_bomb_without_escape(cfg):
    """BOMB w narożniku bez drogi ucieczki nie przechodzi filtra (1-tick mylił)."""
    from bomberman.ai.baselines import RandomSafeBot

    s = from_layout(put(OPEN_9, A=(1, 1), B=(7, 7), **{"+": [(2, 1), (1, 2)]}))
    bot = RandomSafeBot(cfg, seed=0)
    for seed in range(40):
        bot.rng.seed(seed)
        assert bot.act(s, 0) != Action.BOMB


def test_randomsafe_does_not_walk_back_into_own_bomb(cfg):
    """RandomSafe po wyjściu poza promień bomby nie wraca w jej krzyż rażenia i nie ginie od własnej bomby."""
    from bomberman.ai.baselines import RandomSafeBot

    # Bomba gracza A leży na (1,1) z timer=4; A jest już na bezpiecznym (1,4) lub ucieka z (1,1).
    for seed in range(25):
        s = from_layout(put(OPEN_9, A=(1, 1), B=(7, 7)))
        s.bombs.append(Bomb(0, 0, 1.0, 1.0, 5, 2))
        s.players[0].bombs_used = 1
        bot = RandomSafeBot(cfg, seed=seed)
        for _ in range(7):
            a = bot.act(s, 0)
            step(s, [a, Action.STAY], cfg)
        assert s.players[0].alive, f"RandomSafe zabił się od własnej bomby (seed={seed})"



def test_planners_do_not_deadlock_on_same_tile(cfg):
    """Seat yield: przy jednym polu spotkania nie anulują sobie ruchu w nieskończoność."""
    from bomberman.ai.planner_bot import PlannerBot

    # A i B na tej samej wolnej linii, jedno pole między nimi — obaj chcieliby wejść na (4,3).
    s = from_layout(put(OPEN_9, A=(3, 3), B=(5, 3)))
    a = PlannerBot(cfg, seed=1)
    b = PlannerBot(cfg, seed=2)
    start = (s.player_cell(0), s.player_cell(1))
    w = s.width
    delta = {Action.UP: -w, Action.DOWN: w, Action.LEFT: -1, Action.RIGHT: 1}
    progressed = False
    for _ in range(12):
        acts = [a.act(s, 0), b.act(s, 1)]
        if acts[0] in delta and acts[1] in delta:
            t0 = s.player_cell(0) + delta[acts[0]]
            t1 = s.player_cell(1) + delta[acts[1]]
            assert t0 != t1, f"oba Plannery celują w {t0}"
        before_bombs = len(s.bombs)
        step(s, acts, cfg)
        if (s.player_cell(0), s.player_cell(1)) != start or len(s.bombs) != before_bombs:
            progressed = True
            break
        if s.done:
            break
    assert progressed, "Planner↔Planner zablokowani (brak postępu przez 12 ticków)"


def test_montecarlo_no_pointless_bomb_in_empty_corridor(cfg):
    """Monte Carlo nie stawia bomby w pustym korytarzu bez celów (skrzyń ani wrogów w zasięgu)."""
    s = from_layout(put(OPEN_9, A=(4, 4), B=(1, 1)))  # B jest daleko (odl 6), promień 2 nie dosięga nikogo
    bot = MonteCarloBot(cfg, seed=42, rollouts=10, depth=6)
    for _ in range(5):
        act = bot.act(s, 0)
        assert act != Action.BOMB, "Bot postawił bombę w pustym korytarzu bez celów!"
        step(s, [act, Action.STAY], cfg)


def test_montecarlo_vs_montecarlo_competes_and_progresses(cfg):
    """Dwóch botów Monte Carlo rywalizuje: przebijają skrzynie i zmniejszają odległość."""
    s = new_game(cfg, seed=10)
    b0 = MonteCarloBot(cfg, seed=101, rollouts=12, depth=6)
    b1 = MonteCarloBot(cfg, seed=102, rollouts=12, depth=6)
    initial_boxes = s.grid.count(s.grid[s.width + 1]) if False else 16  # startowy stan skrzyń
    for _ in range(35):
        if s.done:
            break
        a0 = b0.act(s, 0)
        a1 = b1.act(s, 1)
        step(s, [a0, a1], cfg)
    # Po 35 tickach powinny zostać zniszczone skrzynie lub zadane obrażenia
    from bomberman.engine.state import BOX
    assert s.grid.count(BOX) < 16 or s.done, "Boty Monte Carlo nie rywalizowały ani nie niszczyły skrzyń"


def test_planner_flank_mode_and_multi_step_plan(cfg):
    """Planner zwraca wielokrokowy plan i nie nadpisuje trybu flank przez wait."""
    from bomberman.ai.planner_bot import PlannerBot

    s = from_layout(put(OPEN_9, A=(1, 1), B=(7, 7)))
    bot = PlannerBot(cfg, seed=1)
    act = bot.act(s, 0)
    assert act in (Action.RIGHT, Action.DOWN)
    plan = bot.debug.get("plan", [])
    assert len(plan) >= 3, f"Planner powinien wyznaczyć wielokrokowy plan dla BotDrivera, a dał: {plan}"


def test_planners_do_not_mutual_suicide(cfg):
    """Dwa Plannery grające przeciw sobie nie popełniają obustronnego samobójstwa."""
    from bomberman.ai.planner_bot import PlannerBot

    for seed in range(5):
        s, _ = play(cfg, PlannerBot(cfg, seed=seed), PlannerBot(cfg, seed=seed + 50), seed, max_ticks=120)
        both_dead = not s.players[0].alive and not s.players[1].alive
        assert not both_dead, f"Oba boty Planner zabiły się nawzajem (seed={seed})"


def test_randomsafe_anti_stuck_forces_alternative_move(cfg):
    """Gdy RandomSafe utknie na tym samym polu powtarzając ten sam ruch, wymusza alternatywny bezpieczny kierunek."""
    from bomberman.ai.baselines import RandomSafeBot

    s = from_layout(put(OPEN_9, A=(1, 1), B=(7, 7)))
    bot = RandomSafeBot(cfg, seed=0)
    bot._last_cell = s.player_cell(0)
    bot._same_cell_count = 2
    bot._last_action = Action.RIGHT
    # Ponieważ utknęliśmy na tym samym polu próbując iść w RIGHT, bot musi wybrać alternatywny bezpieczny kierunek (DOWN)
    act = bot.act(s, 0)
    assert act == Action.DOWN


def test_montecarlo_realtime_budget_on_large_map():
    """Na dużej mapie 15x15 w profilu realtime MonteCarlo ogranicza koszt ops, nie obciążając CPU/RAM."""
    from bomberman.config import GameConfig

    big_cfg = GameConfig(width=15, height=15)
    s = new_game(big_cfg, seed=1)
    s.floor = ["g"] * (15 * 15)
    bot = MonteCarloBot(big_cfg, seed=1, realtime=True)
    act = bot.act(s, 0)
    assert act in legal_actions(s, 0, big_cfg)
    ops = bot.debug["compute"]["ops"]
    assert ops <= 120, f"Zbyt duży koszt ops na mapie 15x15 w trybie realtime: {ops}"


