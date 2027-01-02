"""Testy silnika czasu rzeczywistego: ruch ciągły, podłoża, bomby, nagrody, boty i serwer."""

import asyncio
import json
import random

import pytest
from websockets.asyncio.client import connect

from bomberman.match import make_bots
from bomberman.realtime.bots import BotDriver, discrete_state
from bomberman.realtime.config import RealtimeConfig, load_realtime_config
from bomberman.realtime.engine import DIRS, RtGame
from bomberman.realtime.items import POWERUPS, roll_powerup
from bomberman.realtime.serialize import grid_rows, snapshot, state_dict, update_replay_grid
from bomberman.realtime.state import PlayerStats, RtBomb, RtItem
from bomberman.realtime.terrain import floor_from_rows, floor_rows, generate_floor
from bomberman.server import serve_forever

GRID = [
    "#########",
    "#A......#",
    "#.#.#.#.#",
    "#.......#",
    "#.#.#.#.#",
    "#..+...B#",
    "#########",
]
W, H = 9, 7
DT = 1 / 60


def cfg(**over) -> RealtimeConfig:
    return load_realtime_config().with_match_overrides(over)


def floor(ch: str) -> list[str]:
    return [ch * W] * H


def make(floor_ch: str = "g", **over) -> RtGame:
    return RtGame(cfg(**over), 1, GRID, floor(floor_ch))


def run(game: RtGame, seconds: float) -> None:
    for _ in range(round(seconds * 60)):
        game.step()


def test_continuous_movement_has_constant_speed():
    g = make()
    g.set_dirs(0, [DIRS["RIGHT"]])
    run(g, 0.5)
    p = g.state.players[0]
    assert p.x == pytest.approx(1 + 4.0 * 0.5, abs=0.05)
    assert p.y == pytest.approx(1.0, abs=1e-6)


def test_walls_stop_the_hitbox_and_keep_player_inside():
    g = make()
    g.set_dirs(0, [DIRS["LEFT"]])
    run(g, 1.0)
    p = g.state.players[0]
    assert p.x == pytest.approx(0.5 + 0.4)   # krawędź hitboxu przy ścianie
    g.set_dirs(0, [DIRS["UP"]])
    run(g, 1.0)
    assert g.state.players[0].y >= 0.9 - 1e-6


def test_corner_assist_slides_player_into_corridor():
    g = make()
    p = g.state.players[0]
    p.x = 1.3   # za bardzo na prawo, żeby wejść w dół korytarzem x=1
    g.set_dirs(0, [DIRS["DOWN"]])
    run(g, 0.6)
    assert p.y > 2.0
    assert p.x <= 1.1 + 1e-6, "przesunięcie tylko tyle, ile trzeba, by zmieścić się w korytarzu"


def test_newest_direction_wins_and_old_one_resumes():
    g = make()
    g.set_dirs(0, [DIRS["RIGHT"], DIRS["DOWN"]])   # DOWN jest najnowszy
    run(g, 0.5)
    p = g.state.players[0]
    assert p.y > 2.5 and p.x == pytest.approx(1.0, abs=0.05)
    g.set_dirs(0, [DIRS["RIGHT"]])
    run(g, 0.3)
    assert p.x > 1.5


def test_determinism_same_inputs_same_state():
    def play() -> list:
        g = make()
        g.set_dirs(0, [DIRS["RIGHT"]])
        for i in range(300):
            if i == 60:
                g.press(0, "BOMB")
            if i == 90:
                g.set_dirs(0, [DIRS["DOWN"]])
            g.step()
        return [(p.x, p.y, p.alive) for p in g.state.players]

    assert play() == play()


def test_ice_slides_after_release_and_grass_does_not():
    results = {}
    for ch in "gi":
        g = make(ch)
        g.set_dirs(0, [DIRS["RIGHT"]])
        run(g, 0.4)
        g.set_dirs(0, [])
        x0 = g.state.players[0].x
        run(g, 0.2)
        results[ch] = g.state.players[0].x - x0
    assert results["g"] == pytest.approx(0.0, abs=1e-6)
    assert results["i"] > 0.3


def test_ice_active_skid_brakes_quickly_on_reversal():
    g = make("i")
    p = g.state.players[0]
    g.set_dirs(0, [DIRS["RIGHT"]])
    run(g, 0.4)
    assert p.vx > 3.5
    x_turn = p.x
    g.set_dirs(0, [DIRS["LEFT"]])

    # Pierwszy tick: nie może od razu przeskoczyć na pełne -4.0
    g.step()
    assert p.vx > 0.0, "na lodzie nie ma natychmiastowego skoku prędkości w tył"
    assert p.vx < 3.8, "aktywne hamowanie (skid) natychmiast zmniejsza prędkość"

    # W ciągu ok. 0.18 s gracz powinien wyhamować do zera i zawrócić
    overshoot = 0.0
    reversed_dir = False
    for _ in range(15):
        g.step()
        overshoot = max(overshoot, p.x - x_turn)
        if p.vx < 0.0:
            reversed_dir = True
            break
    assert reversed_dir, "gracz powinien wyhamować do 0 i zacząć cofać w < 0.2s"
    assert overshoot < 0.35, f"poślizg przy hamowaniu powinien być mały (<0.35 pola), było {overshoot}"


def test_ice_to_grass_boundary_reversal_does_not_jump():
    # Korytarz z lodem na kolumnach 1..3 i trawą na 4..7
    fl = ["ggggggggg", "giiiggggg", "giiiggggg", "ggggggggg", "ggggggggg", "ggggggggg", "ggggggggg"]
    g = RtGame(cfg(), 1, GRID, fl)
    p = g.state.players[0]
    p.x, p.y = 2.0, 1.0
    g.set_dirs(0, [DIRS["RIGHT"]])
    for _ in range(60):
        g.step()
        if p.x > 3.5:
            break
    assert p.x > 3.5, "gracz powinien przekroczyć granicę na x=3.5"
    assert g.terrain_at(p.x, p.y).key == "g"

    # Wciśnięcie LEFT z powrotem w stronę lodu:
    g.set_dirs(0, [DIRS["LEFT"]])
    g.step()
    # Prędkość NIE może skoczyć od razu do -4.0
    assert p.vx > -3.0, f"zwrot w stronę lodu nie może natychmiast dać pełnej prędkości trawy: vx={p.vx}"


def test_ice_orthogonal_turn_clamps_speed():
    import math
    g = make("i")
    p = g.state.players[0]
    g.set_dirs(0, [DIRS["RIGHT"]])
    run(g, 0.4)
    g.set_dirs(0, [DIRS["DOWN"]])
    max_spd = p.stats.speed
    for _ in range(30):
        g.step()
        spd = math.hypot(p.vx, p.vy)
        assert spd <= max_spd + 1e-5, f"prędkość przy skręcie nie może przekraczać {max_spd}, było {spd}"


def test_sand_is_slower_than_grass():
    xs = {}
    for ch in "gs":
        g = make(ch)
        g.set_dirs(0, [DIRS["RIGHT"]])
        run(g, 0.5)
        xs[ch] = g.state.players[0].x
    assert xs["s"] < xs["g"] - 0.4


def test_bomb_requests_are_buffered_and_limited():
    g = make()
    g.press(0, "BOMB")
    g.step()
    g.press(0, "BOMB")   # limit jednej bomby: ta prośba wygaśnie
    run(g, 0.3)
    assert len(g.state.bombs) == 1
    assert g.state.players[0].bombs_used == 1


def test_bomb_explodes_after_fuse_and_kills_standing_player():
    g = make()
    g.press(0, "BOMB")
    run(g, 1.4)
    assert g.state.bombs and not g.done
    run(g, 0.2)
    assert not g.state.bombs
    assert g.done and g.winner == 1


def test_walking_away_survives_bomb():
    g = make()
    g.press(0, "BOMB")
    g.set_dirs(0, [DIRS["DOWN"]])
    run(g, 0.5)
    g.set_dirs(0, [DIRS["RIGHT"]])
    run(g, 2.0)
    assert g.state.players[0].alive


def test_owner_can_walk_off_fresh_bomb_but_not_return():
    g = make()
    g.press(0, "BOMB")
    g.set_dirs(0, [DIRS["DOWN"]])
    run(g, 0.5)
    g.set_dirs(0, [DIRS["UP"]])
    run(g, 0.5)
    p = g.state.players[0]
    assert p.y > 1.8, "wrócić na bombę nie można, gdy nie stoi się już na jej polu"


def test_kick_needs_power_and_moves_bomb():
    outcomes = {}
    for kick in (False, True):
        g = make()
        p = g.state.players[0]
        p.x, p.y = 3.0, 3.0
        p.stats.can_kick = kick
        g.state.bombs.append(RtBomb(0, 1, 4.0, 3.0, 20.0, 2))
        g.set_dirs(0, [DIRS["RIGHT"]])
        run(g, 0.4)
        outcomes[kick] = g.state.bombs[0].x
    assert outcomes[False] == 4.0
    assert outcomes[True] > 4.5


def test_kicked_bomb_passes_through_player_and_does_not_trap_on_stop():
    """Kopnięta bomba przejeżdża przez stojącego gracza, a po zatrzymaniu na nim nie zakleszcza go."""
    # 1. Przelot przez gracza stojącego po drodze na (3, 3)
    g = make()
    p0, p1 = g.state.players[0], g.state.players[1]
    p0.x, p0.y = 1.0, 3.0
    p0.stats.can_kick = True
    p1.x, p1.y = 3.0, 3.0
    g.state.bombs.append(RtBomb(0, 0, 2.0, 3.0, 20.0, 2))
    g.set_dirs(0, [DIRS["RIGHT"]])
    run(g, 0.15)
    g.set_dirs(0, [])
    run(g, 1.1)
    b = g.state.bombs[0]
    assert not b.moving and b.cell == (5, 3)

    # 2. Zatrzymanie dokładnie na polu (5, 3), gdzie stoi gracz 1 — gracz może swobodnie zejść
    g2 = make()
    q0, q1 = g2.state.players[0], g2.state.players[1]
    q0.x, q0.y = 1.0, 3.0
    q0.stats.can_kick = True
    q1.x, q1.y = 5.0, 3.0
    g2.state.bombs.append(RtBomb(0, 0, 2.0, 3.0, 20.0, 2))
    g2.set_dirs(0, [DIRS["RIGHT"]])
    run(g2, 0.15)
    g2.set_dirs(0, [])
    run(g2, 1.1)
    b2 = g2.state.bombs[0]
    assert not b2.moving and b2.cell == (5, 3)
    assert 1 in b2.ghosts
    g2.set_dirs(1, [DIRS["RIGHT"]])
    run(g2, 0.4)
    assert q1.x > 5.5 and 1 not in b2.ghosts


def test_throw_flies_over_obstacles_and_lands():
    # Poziom 1: przerzut o 1 pole, lądowanie w odległości 2 (z 1.0 na 3.0)
    g = make(powerups=False)
    p = g.state.players[0]
    p.stats.can_throw = 1
    p.x, p.y = 1.0, 3.0
    p.face = (1, 0)
    g.press(0, "BOMB")
    g.step()
    g.press(0, "THROW")
    g.step()
    bomb = g.state.bombs[0]
    assert bomb.flight is not None
    run(g, 0.5)
    assert bomb.flight is None
    assert bomb.cell == (3, 3), "poziom 1 rzutu ląduje w odległości 2 od gracza"

    # Poziom 2: przerzut o 2 pola, lądowanie na 3. polu od gracza (z 1.0 na 4.0)
    g2 = make(powerups=False)
    p2 = g2.state.players[0]
    p2.stats.can_throw = 2
    p2.x, p2.y = 1.0, 3.0
    p2.face = (1, 0)
    g2.press(0, "BOMB")
    g2.step()
    g2.press(0, "THROW")
    g2.step()
    bomb2 = g2.state.bombs[0]
    assert bomb2.flight is not None
    run(g2, 0.5)
    assert bomb2.flight is None
    assert bomb2.cell == (4, 3), "poziom 2 rzutu ląduje w odległości 3 od gracza"


def test_throw_powerup_progression_level1_and_level2():
    st = PlayerStats()
    assert st.can_throw == 0
    assert st.throw_range == 0

    # 1. zebranie nagrody: poziom 1, zasięg 2
    assert POWERUPS["throw"].apply(st, cfg()) is True
    assert st.can_throw == 1
    assert st.throw_range == 2

    # 2. zebranie nagrody: poziom 2, zasięg 3
    assert POWERUPS["throw"].apply(st, cfg()) is True
    assert st.can_throw == 2
    assert st.throw_range == 3

    # 3. zebranie nagrody: limit 2 osiągnięty
    assert POWERUPS["throw"].apply(st, cfg()) is False
    assert st.can_throw == 2
    assert st.throw_range == 3


def test_throw_over_single_obstacle_vs_double_obstacle():
    # Korytarz z przeszkodą na (2, 3)
    g = make(powerups=False)
    p = g.state.players[0]
    p.stats.can_throw = 1
    p.x, p.y = 1.0, 3.0
    p.face = (1, 0)
    g.state.grid[3 * W + 2] = "#"  # ściana na (2, 3)

    # Poziom 1 przerzuca ścianę na (2, 3) i ląduje na (3, 3)
    g.press(0, "BOMB")
    g.step()
    assert g._throw(p) is True
    b = g.state.bombs[0]
    assert b.flight is not None
    assert (int(b.flight[2]), int(b.flight[3])) == (3, 3)

    # Teraz postawmy drugą ścianę na (3, 3) - dwie ściany pod rząd
    g.state.grid[3 * W + 3] = "#"
    b.flight = None
    b.x, b.y = 1.0, 3.0
    p.throw_cd = 0.0

    # Poziom 1 NIE może przerzucić dwóch ścian pod rząd
    assert g._throw(p) is False

    # Po podniesieniu poziomu 2 rzut może przerzucić obie ściany i wylądować na (4, 3)
    p.stats.can_throw = 2
    assert g._throw(p) is True
    assert b.flight is not None
    assert (int(b.flight[2]), int(b.flight[3])) == (4, 3)


def test_box_drops_item_and_player_collects_it():
    g = make(powerups={"enabled": True, "rate": 1.0, "kinds": ["bomb_up"]})
    g.state.players[0].x, g.state.players[0].y = 1.0, 5.0
    g.state.bombs.append(RtBomb(0, 1, 4.0, 5.0, 0.05, 2))   # niszczy skrzynię na (3, 5)
    run(g, 0.2)
    assert [(i.x, i.y, i.kind) for i in g.state.items] == [(3, 5, "bomb_up")]
    run(g, 0.5)   # ogień gaśnie, nagroda przeżyła
    assert g.state.items
    g.set_dirs(0, [DIRS["RIGHT"]])
    run(g, 0.7)
    assert not g.state.items
    assert g.state.players[0].stats.max_bombs == 2


def test_replay_frames_share_board_rows_until_a_box_is_destroyed():
    g = make()
    grid = grid_rows(g)
    floor_rows_cache = floor_rows(g.state.floor, g.state.width)
    frames = [state_dict(g, [], grid=grid, floor=floor_rows_cache)]

    for _ in range(round(3 / DT)):
        events = g.step()
        grid = update_replay_grid(g, events, grid)
        frames.append(state_dict(g, events, grid=grid, floor=floor_rows_cache))

    assert frames[0]["floor"] is frames[-1]["floor"]
    assert frames[0]["grid"] is frames[-1]["grid"]

    g.state.bombs.append(RtBomb(0, 1, 4.0, 5.0, 0.05, 2))
    for _ in range(10):
        events = g.step()
        grid = update_replay_grid(g, events, grid)
        if any(event["type"] == "box" for event in events):
            frames.append(state_dict(g, events, grid=grid, floor=floor_rows_cache))
            break
    else:
        pytest.fail("the test bomb did not destroy the box")

    assert frames[-1]["grid"] is not frames[-2]["grid"]
    assert frames[-2]["grid"][5][3] == "+"
    assert frames[-1]["grid"][5][3] == "."
    assert frames[-1]["floor"] is frames[0]["floor"]


def test_flames_burn_old_items_but_not_fresh_ones():
    g = make()
    g.state.items.append(RtItem(0, "fire_up", 5, 5))
    g.state.bombs.append(RtBomb(0, 1, 4.0, 5.0, 0.05, 2))
    run(g, 0.2)
    assert not g.state.items


def test_second_independent_explosion_burns_newly_revealed_item():
    """Świeża nagroda przetrwa ogień z wybuchu, który ją odsłonił, ale ginie od późniejszej niezależnej eksplozji."""
    g = make(powerups={"enabled": True, "rate": 1.0, "kinds": ["bomb_up"]})
    # Skrzynia na (3, 5); bomba 1 (t=0.05s) ją odsłania, a niezależna bomba 2 na (3, 3) (t=0.15s) niszczy nagrodę
    g.state.bombs.append(RtBomb(0, 1, 4.0, 5.0, 0.05, 2))
    g.state.bombs.append(RtBomb(1, 0, 3.0, 3.0, 0.15, 2))
    run(g, 0.10)
    assert [(i.x, i.y) for i in g.state.items] == [(3, 5)]
    run(g, 0.12)
    assert not g.state.items


def test_land_never_stacks_two_bombs_on_same_cell():
    """Awaryjne lądowanie rzuconej bomby przy zajętym torze i polu startowym szuka najbliższej wolnej kratki."""
    g = make()
    # Rzut z (1, 3) w prawo na (3, 3); wszystkie pola na linii (1,3), (2,3), (3,3) zajmują inne bomby
    g.state.bombs.append(RtBomb(1, 0, 1.0, 3.0, 10.0, 2))
    g.state.bombs.append(RtBomb(2, 0, 2.0, 3.0, 10.0, 2))
    g.state.bombs.append(RtBomb(3, 0, 3.0, 3.0, 10.0, 2))
    flying = RtBomb(4, 1, 2.0, 3.0, 10.0, 2, flight=(1.0, 3.0, 3.0, 3.0, 0.34, 0.35))
    g.state.bombs.append(flying)
    run(g, 0.05)
    assert flying.flight is None
    cells = [b.cell for b in g.state.bombs]
    assert len(cells) == len(set(cells)), f"Dwie bomby na tej samej kratce: {cells}"


def test_explode_due_respects_board_bounds_without_wall_border():
    """_explode_due nie wychodzi poza tablicę nawet przy braku zewnętrznego obramowania ścian."""
    g = make()
    g.state.grid[0 * W + 1] = 0  # wyłom w górnym obramowaniu
    g.state.bombs.append(RtBomb(0, 0, 1.0, 0.0, 0.01, 3))
    run(g, 0.05)
    assert (0 * W + 1) in g.state.flames


def test_powerup_caps_and_registry():
    c = cfg()
    s = PlayerStats()
    for _ in range(20):
        POWERUPS["bomb_up"].apply(s, c)
        POWERUPS["fire_up"].apply(s, c)
        POWERUPS["speed_up"].apply(s, c)
    assert s.max_bombs == c.max_bombs_cap and s.radius == c.max_radius_cap
    assert s.speed == pytest.approx(c.max_speed)
    assert POWERUPS["kick"].apply(s, c) and not POWERUPS["kick"].apply(s, c)


def test_roll_powerup_respects_switch_and_rate():
    rng = random.Random(1)
    assert roll_powerup(rng, cfg(powerups=False)) is None
    on = cfg(powerups={"enabled": True, "rate": 1.0, "kinds": ["kick", "throw"]})
    assert {roll_powerup(rng, on) for _ in range(40)} == {"kick", "throw"}


def test_floor_presets_and_validation():
    assert generate_floor("ice", 5, 5, 1) == ["i"] * 25
    a, b = generate_floor("mixed", 13, 11, 3), generate_floor("mixed", 13, 11, 3)
    assert a == b and set(a) <= set("gis") and a != ["g"] * 143
    assert a == a[::-1], "podłoże mixed jest symetryczne względem środka"
    with pytest.raises(ValueError):
        generate_floor("lava", 5, 5, 1)
    with pytest.raises(ValueError):
        floor_from_rows(["ggg"], 5, 1)
    with pytest.raises(ValueError):
        floor_from_rows(["gxg"], 3, 1)


def test_config_overrides():
    c = cfg(floor="sand", match_seconds=30, powerups=True)
    assert c.floor == "sand" and c.match_seconds == 30 and c.powerups
    c2 = cfg(powerups={"enabled": True, "rate": 0.5, "kinds": ["kick"]})
    assert c2.powerups and c2.powerup_rate == 0.5 and c2.powerup_kinds == ("kick",)
    assert RealtimeConfig.from_dict(c2.to_dict()) == c2
    assert not c.game.physics.moving_obstacles and not c.game.physics.knockback


def test_realtime_forces_kick_false_globally(monkeypatch):
    """Kopanie w realtime jest wyłącznie power-upem na graczu, nigdy globalną flagą fizyki."""
    from bomberman.experiments import runner

    c = cfg().with_match_overrides({"physics": True})
    assert c.game.physics.kick is False

    seen: list[tuple] = []
    real_play = runner.play_realtime_measured

    def spy_play(rt_cfg, bots, seed):
        seen.append((rt_cfg, bots))
        return real_play(rt_cfg, bots, seed)

    monkeypatch.setattr(runner, "play_realtime_measured", spy_play)
    seat = {"name": "randomsafe", "params": {}, "label": "RandomSafe"}
    rows = runner._realtime_task({
        "kind": "realtime", "experiment": "T", "task_id": "T1", "lineup": "RandomSafe vs RandomSafe",
        "game_id": 0, "seed": 1, "seats": [seat, seat],
        "board_size": 7, "box_density": 0.0, "bomb_timer": 3, "bomb_radius": 1,
        "floor": "grass", "powerups_enabled": False, "powerup_rate": 0.0, "match_seconds": 0.1,
    })
    assert len(rows) == 2
    assert seen and seen[0][0].game.physics.kick is False
    assert all(b.cfg.physics.kick is False for b in seen[0][1])


def test_rt_game_disables_global_kick_from_direct_config():
    from bomberman.config import load_config

    rt_cfg = RealtimeConfig(game=load_config().with_physics(True))
    game = RtGame(rt_cfg, seed=1)

    assert game.cfg.game.physics.kick is True
    assert game.game_cfg.physics.kick is False
    assert all(not player.stats.can_kick for player in game.state.players)


def test_realtime_light_debug_copies_rationale_to_rationales(tmp_path):
    from types import SimpleNamespace

    from bomberman.realtime.match import RealtimeMatch

    async def send(_message):
        pass

    match = RealtimeMatch(send, {"players": ["planner", "random"]}, tmp_path)
    debug = match._light_debug([
        SimpleNamespace(debug={"rationale": "test rationale"}),
        None,
    ])

    assert debug["rationales"]["0"] == "test rationale"


def test_realtime_match_sends_debug_only_when_it_changes(tmp_path):
    from bomberman.realtime.match import RealtimeMatch

    async def collect():
        messages = []

        async def send(message):
            messages.append(message)

        match = RealtimeMatch(
            send, {"players": ["human", "human"], "match_seconds": 0.35}, tmp_path
        )
        await match.run()
        snapshots = [message for message in messages if message["type"] == "snapshot"]
        debug_snapshots = [message for message in snapshots if "debug" in message]
        assert len(debug_snapshots) == 1

    asyncio.run(collect())


@pytest.mark.parametrize(
    "overrides",
    [
        {"match_seconds": float("inf")},
        {"match_seconds": float("nan")},
        {"match_seconds": 0},
        {"base_speed": -4.0, "tick_seconds": -0.3},
        {"base_speed": float("nan")},
    ],
)
def test_realtime_config_rejects_invalid_time_and_speed(overrides):
    with pytest.raises(ValueError):
        RealtimeConfig(**overrides)


@pytest.mark.parametrize("match_seconds", ["inf", "nan"])
def test_realtime_match_overrides_reject_non_finite_match_seconds(match_seconds):
    with pytest.raises(ValueError):
        load_realtime_config().with_match_overrides({"match_seconds": match_seconds})


def test_realtime_overrides_leave_powerups_unchanged_when_omitted():
    base = load_realtime_config()
    updated = base.with_match_overrides({})

    assert updated.powerups is base.powerups
    assert updated.powerup_kinds == base.powerup_kinds


def test_load_realtime_config_caches_default_file(monkeypatch):
    import bomberman.realtime.config as realtime_config

    monkeypatch.setattr(realtime_config, "_DEFAULT_RT_CFG_CACHE", None)
    real_open = open
    reads = 0

    def counted_open(path, *args, **kwargs):
        nonlocal reads
        if path == realtime_config.DEFAULT_REALTIME_PATH:
            reads += 1
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(realtime_config, "open", counted_open, raising=False)

    for _ in range(10):
        load_realtime_config()

    assert reads == 1


@pytest.mark.parametrize(
    "powerups",
    [
        {"kinds": "kick"},
        "true",
    ],
)
def test_realtime_overrides_reject_invalid_powerups_types(powerups):
    with pytest.raises(ValueError):
        load_realtime_config().with_match_overrides({"powerups": powerups})


def test_realtime_experiment_reports_effective_starting_bomb_radius():
    from bomberman.experiments.runner import _realtime_task

    seat = {"name": "randomsafe", "params": {}, "label": "RandomSafe"}
    rows = _realtime_task({
        "kind": "realtime", "experiment": "T", "task_id": "T1", "lineup": "RandomSafe vs RandomSafe",
        "game_id": 0, "seed": 1, "seats": [seat, seat],
        "board_size": 7, "box_density": 0.0, "bomb_timer": 4, "bomb_radius": 2,
        "floor": "grass", "powerups_enabled": True, "powerup_rate": 0.1, "match_seconds": 0.1,
    })

    assert len(rows) == 2
    assert all(row["bomb_radius"] == 1 for row in rows)
    assert all(row["configured_bomb_radius"] == 2 for row in rows)


def test_match_time_limit_ends_game_as_draw():
    g = make(match_seconds=1)
    run(g, 1.1)
    assert g.done and g.winner == -1


def test_realtime_ffa_three_players_last_alive_wins():
    grid = [
        "#########",
        "#A......#",
        "#.#.#.#.#",
        "#.......#",
        "#.#.#.#.#",
        "#.......#",
        "#.#.#.#.#",
        "#C.....B#",
        "#########",
    ]
    fl = ["g" * 9] * 9
    g = RtGame(cfg(match_seconds=120), 1, grid, fl, n_players=3)
    assert len(g.state.players) == 3
    assert len(g.controls) == 3
    g.state.players[0].alive = False
    g.state.players[1].alive = False
    g.step()
    assert g.done and g.winner == 2


def test_realtime_four_player_spawns():
    g = RtGame(cfg(), 4, n_players=4)
    assert len(g.state.players) == 4
    cells = [p.cell for p in g.state.players]
    assert cells[0] == (1, 1)
    assert cells[1] == (g.state.width - 2, g.state.height - 2)
    assert cells[2] == (g.state.width - 2, 1)
    assert cells[3] == (1, g.state.height - 2)


def test_snapshot_contains_interpolation_data():
    g = make()
    g.set_dirs(0, [DIRS["RIGHT"]])
    run(g, 0.1)
    s = snapshot(g, [], ["A", "B"])
    p0 = s["players"][0]
    assert p0["x"] > 1.0 and p0["vx"] > 0 and "stats" in p0
    assert s["time_left"] > 0 and "flames" in s and "items" in s


def test_discrete_state_is_conservative_about_bombs():
    g = make()
    g.state.bombs.append(RtBomb(0, 1, 4.0, 3.0, 0.5, 2))   # 0.5 s to 1,67 tyku, zaokrąglone w dół
    d = discrete_state(g)
    assert d.bombs and 1 <= d.bombs[0].timer <= 2


def test_bots_play_full_game_in_sync_mode():
    c = cfg(powerups={"enabled": True, "rate": 0.5}, floor="mixed", match_seconds=60)
    g = RtGame(c, 2)
    bots = make_bots(["planner", "randomsafe"], c.game, 2)
    drivers = [BotDriver(b, i, g, seek_items=True, sync=True) for i, b in enumerate(bots)]
    steps = 0
    while not g.done and steps < 60 * 62:
        for d in drivers:
            d.update(g)
        g.step()
        steps += 1
    assert g.done and g.winner in (-1, 0, 1)


def test_bot_driver_centers_before_perpendicular_turn_and_never_sticks_on_wall():
    """Gracz na (1.0, 2.52) (p.cell == (1, 3), obok filaru (2, 2)) dostaje rozkaz RIGHT:
    BotDriver najpierw centruje go w korytarzu y=3, a potem płynnie wprowadza na (2, 3) bez blokady na ścianie.
    """
    from bomberman.ai.base import BaseBot
    from bomberman.engine.state import Action

    class RightBot(BaseBot):
        name = "right"

        def act(self, state, me):
            return Action.RIGHT

    g = make()
    p = g.state.players[0]
    p.x, p.y = 1.0, 2.52  # p.cell == (1, 3), ale odchylenie 0.48 > corner_tol (0.40) względem filaru (2, 2)
    drv = BotDriver(RightBot(g.game_cfg), 0, g, seek_items=False, sync=True)
    for _ in range(45):
        drv.update(g)
        g.step()
    assert p.y == pytest.approx(3.0, abs=0.1)
    assert p.x > 1.85, f"Bot utknął na rogu ściany zamiast wycentrować i skręcić: pos=({p.x:.2f}, {p.y:.2f})"


def test_bot_driver_commitment_prevents_mid_step_reversal_jitter():
    """W trakcie dojazdu do środka docelowego pola BotDriver ignoruje nagłe zawrócenie o 180 stopni (brak drgań)."""
    from bomberman.ai.base import BaseBot
    from bomberman.engine.state import Action
    from bomberman.realtime.bots import Decision

    class DummyBot(BaseBot):
        name = "dummy"

        def act(self, state, me):
            return Action.RIGHT

    g = make()
    p = g.state.players[0]
    p.x, p.y = 1.45, 1.0  # w połowie drogi do (2.0, 1.0), dist = 0.55 > COMMIT_DIST
    drv = BotDriver(DummyBot(g.game_cfg), 0, g, seek_items=False, sync=True)
    drv.target = (2.0, 1.0)
    drv.move_dir = (1, 0)

    # Przychodzi decyzja zawracająca w lewo bez stanu zagrożenia
    drv._apply(g, Decision(Action.LEFT, p.cell, 1.0, {"mode": "approach"}))
    assert drv.target == (2.0, 1.0)
    assert drv.move_dir == (1, 0)


def test_bot_driver_rejects_stale_async_decision():
    """Decyzja policzona dla starej komórki (manh > 1) jest odrzucana i nie cofa celu bota."""
    from bomberman.ai.base import BaseBot
    from bomberman.engine.state import Action
    from bomberman.realtime.bots import Decision

    class DummyBot(BaseBot):
        name = "dummy"

        def act(self, state, me):
            return Action.RIGHT

    g = make()
    p = g.state.players[0]
    p.x, p.y = 3.0, 1.0  # aktualna komórka (3, 1)
    drv = BotDriver(DummyBot(g.game_cfg), 0, g, seek_items=False, sync=True)
    drv.target = (4.0, 1.0)
    drv.move_dir = (1, 0)

    # Przestarzała decyzja z komórki (1, 1)
    drv._apply(g, Decision(Action.DOWN, (1, 1), 15.0, {"mode": "montecarlo"}))
    assert drv.target == (4.0, 1.0)
    assert drv.move_dir == (1, 0)


# --- serwer ---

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


async def _recv(ws, kind, limit=3000):
    for _ in range(limit):
        msg = json.loads(await asyncio.wait_for(ws.recv(), 10))
        if msg["type"] == kind:
            return msg
    raise AssertionError(f"brak wiadomości {kind}")


def test_server_realtime_human_input_state_moves_player(tmp_path):
    async def script(ws):
        await _recv(ws, "hello")
        await ws.send(json.dumps({"type": "start", "engine": "realtime", "p1": "human", "p2": "randomsafe",
                                  "seed": 1, "floor": "mixed"}))
        m = await _recv(ws, "map")
        assert m["floor"] and len(m["grid"]) == len(m["floor"])
        await _recv(ws, "snapshot")
        await ws.send(json.dumps({"type": "input_state", "dirs": ["RIGHT"], "actions": ["BOMB"]}))
        last = None
        for _ in range(300):
            last = await _recv(ws, "snapshot")
            if last["players"][0]["x"] > 1.6:
                break
        await ws.send(json.dumps({"type": "input_state", "dirs": [], "actions": []}))
        return last

    snap = asyncio.run(_session(tmp_path, script))
    assert snap["players"][0]["x"] > 1.6, "ruch jest ciągły: pozycja nie jest całkowita"
    assert snap["bombs"], "akcja BOMB z input_state stawia bombę"


def test_server_preview_returns_floor(tmp_path):
    async def script(ws):
        await _recv(ws, "hello")
        await ws.send(json.dumps({"type": "preview_board", "seed": 5, "width": 13, "height": 11, "floor": "mixed"}))
        return await _recv(ws, "preview_board")

    msg = asyncio.run(_session(tmp_path, script))
    assert msg["floor"] == floor_rows(generate_floor("mixed", 13, 11, 5), 13)


def test_realtime_grid_experiment_combinations_and_filters():
    from bomberman.experiments.runner import EXPERIMENTS_DIR, build_tasks, load_experiment

    cfg_dict = load_experiment(EXPERIMENTS_DIR / "E_rt_diag.json")
    all_tasks = build_tasks(cfg_dict, scale=1.0)
    # 7 składów * 4 podłoża * 11 poziomów power-up * 6 wariantów bomb * 7 gęstości skrzyń * 10 gier (wagi 1+2+4+2+1)
    assert len(all_tasks) == 129_360

    # Filtr liczby graczy: tylko 3-osobowe (1 skład * 1848 * 10 = 18 480)
    tasks_3p = build_tasks(cfg_dict, scale=1.0, players_filter="3")
    assert len(tasks_3p) == 18_480
    assert all(t["n_players"] == 3 for t in tasks_3p)

    # Filtr liczby graczy: 2 i 4 graczy (3 + 3 = 6 składów * 1848 * 10 = 110 880)
    tasks_2_4 = build_tasks(cfg_dict, scale=1.0, players_filter="2,4", match_seconds_override=90.0)
    assert len(tasks_2_4) == 110_880
    assert all(t["n_players"] in (2, 4) and t["match_seconds"] == 90.0 for t in tasks_2_4)


def test_realtime_experiment_resume_and_separate_files_on_param_change(tmp_path):
    import pandas as pd
    from bomberman.experiments.analyze import analyze_realtime
    from bomberman.experiments.runner import run_experiment

    mini_cfg = {
        "name": "E_rt_mini",
        "title": "Mini test realtime",
        "kind": "realtime_grid",
        "seed": 100,
        "match_seconds": 2.0,
        "bots": ["randomsafe", "planner", {"name": "montecarlo", "params": {"rollouts": 4, "depth": 3}}],
        "floors": ["grass"],
        "powerup_rates": [0.0],
        "bomb_timers": [3],
        "bomb_radii": [1],
        "box_densities": [0.2],
        "board_sizes": [7],
        "board_size_weights": {"7": 1},
    }
    cfg_file = tmp_path / "E_rt_mini.json"
    cfg_file.write_text(json.dumps(mini_cfg), encoding="utf-8")

    # 1. Uruchomienie dla 3 graczy z limitem 1.5 s (1 zadanie = 3 wiersze)
    out1 = run_experiment(cfg_file, workers=1, out_dir=tmp_path, players_filter="3", match_seconds=1.5)
    assert out1.name == "E_rt_mini_p3_t2s.csv"
    df1 = pd.read_csv(out1)
    assert len(df1) == 3

    # 2. Ponowne uruchomienie z tymi samymi parametrami wznawia i widzi, że wszystko jest już policzone
    out1_again = run_experiment(cfg_file, workers=1, out_dir=tmp_path, players_filter="3", match_seconds=1.5)
    assert out1_again == out1
    assert len(pd.read_csv(out1_again)) == 3

    # 3. Uruchomienie z innymi parametrami (2 graczy, limit 3 s) tworzy osobny plik bez nadpisywania poprzedniego
    out2 = run_experiment(cfg_file, workers=1, out_dir=tmp_path, players_filter="2", match_seconds=3.0)
    assert out2 != out1
    assert out2.name == "E_rt_mini_p2_t3s.csv"
    df2 = pd.read_csv(out2)
    assert len(df2) == 6  # 3 pary * 2 graczy = 6 wierszy

    # 4. Analiza generuje podsumowanie i tabele w osobnym katalogu realtime/ (łącznie dla 2p i 3p)
    summary = analyze_realtime(tmp_path)
    assert summary["unique_games"] == 4
    out = tmp_path / "realtime" / "E_rt_combined"
    assert (out / "tables.md").exists()
    assert (out / "summary.json").exists()
    assert (out / "plots").is_dir()
    tables = summary["tables"]
    assert "by_opponent_presence" in tables
    assert "survival_by_size_vs_opponent" in tables
    assert "difficulty_vs_resources" in tables
    assert "difficulty_by_opponents_group" in tables
    assert "by_n_players_floor" in tables
    assert "by_n_players_board_size" in tables
    assert "by_n_players_box_density" in tables
    # Analiza tylko dla pliku 3-osobowego również zawiera tabele przeciwników i rozmiaru
    summary_3p = analyze_realtime(tmp_path, stem=out1.stem)
    assert summary_3p["unique_games"] == 1
    assert "by_opponent_presence" in summary_3p["tables"]
    assert "survival_by_size_vs_opponent" in summary_3p["tables"]
    assert "difficulty_vs_resources" in summary_3p["tables"]


