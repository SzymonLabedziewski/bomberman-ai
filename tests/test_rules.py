import json
import random

from bomberman.config import GameConfig
from bomberman.engine import Action, Bomb, from_layout, legal_actions, new_game, step
from bomberman.engine.ascii_view import render
from bomberman.engine.serialize import state_from_dict, state_to_dict
from bomberman.engine.state import BOX, EMPTY, WALL
from tests.conftest import OPEN_9, put

S, U, D, L, R, B = Action.STAY, Action.UP, Action.DOWN, Action.LEFT, Action.RIGHT, Action.BOMB


def flame_cells(state):
    return {(c % state.width, c // state.width) for c in state.flames}


def test_board_layout_and_symmetry(cfg):
    s = new_game(cfg, seed=3)
    w, h = s.width, s.height
    for x in range(w):
        assert s.grid[x] == WALL and s.grid[(h - 1) * w + x] == WALL
    for y in range(0, h, 2):
        for x in range(0, w, 2):
            assert s.grid[y * w + x] == WALL
    for y in range(h):
        for x in range(w):
            assert s.grid[y * w + x] == s.grid[(h - 1 - y) * w + (w - 1 - x)]
    for x, y in [(1, 1), (2, 1), (1, 2), (7, 7), (6, 7), (7, 6)]:
        assert s.grid[y * w + x] == EMPTY
    assert any(v == BOX for v in s.grid)


def test_board_is_deterministic(cfg):
    assert new_game(cfg, 5).grid == new_game(cfg, 5).grid
    assert new_game(cfg, 5).grid != new_game(cfg, 6).grid


def test_bomb_explodes_after_timer_in_cross_shape(cfg):
    s = from_layout(put(OPEN_9, A=(1, 1), B=(7, 7)))
    plan = [B, R, R, D, S, S]
    for a in plan[:5]:
        step(s, [a, S], cfg)
        assert s.bombs, "bomba nie może wybuchnąć przed czasem"
    events = step(s, [plan[5], S], cfg)
    assert not s.bombs
    assert any(e["type"] == "explosion" for e in events)
    assert flame_cells(s) == {(1, 1), (2, 1), (3, 1), (1, 2), (1, 3)}
    assert s.players[0].alive and s.players[0].cell == (3, 2)
    step(s, [S, S], cfg)
    assert not s.flames, "ogień trwa jeden tick"


def test_box_stops_flame_and_is_destroyed(cfg):
    s = from_layout(put(OPEN_9, A=(1, 1), B=(7, 7), **{"+": (2, 1)}))
    s.bombs.append(Bomb(0, 1, 1.0, 3.0, 1, 2))
    s.players[1].bombs_used = 1
    s.grid[3 * 9 + 2] = BOX
    s.grid[3 * 9 + 3] = EMPTY
    step(s, [S, S], cfg)
    cells = flame_cells(s)
    assert (2, 3) in cells and (3, 3) not in cells
    assert s.grid[3 * 9 + 2] == EMPTY
    assert (1, 1) in cells and not s.players[0].alive


def test_chain_reaction_in_same_tick(cfg):
    s = from_layout(put(OPEN_9, A=(7, 1), B=(7, 7)))
    s.bombs += [Bomb(0, 0, 1.0, 3.0, 1, 2), Bomb(1, 1, 3.0, 3.0, 9, 2)]
    s.players[0].bombs_used = s.players[1].bombs_used = 1
    events = step(s, [S, S], cfg)
    assert not s.bombs
    assert sum(e["type"] == "explosion" for e in events) == 2
    assert (5, 3) in flame_cells(s)
    assert s.players[0].bombs_used == 0 and s.players[1].bombs_used == 0


def test_death_gives_win_and_double_death_is_draw(cfg):
    s = from_layout(put(OPEN_9, A=(1, 1), B=(7, 7)))
    s.bombs.append(Bomb(0, 0, 3.0, 1.0, 1, 2))
    s.players[0].bombs_used = 1
    events = step(s, [S, S], cfg)
    assert s.done and s.winner == 1
    death = next(e for e in events if e["type"] == "death")
    assert death["player"] == 0 and death["by_self"] and not death["by_enemy"]

    s = from_layout(put(OPEN_9, A=(1, 3), B=(5, 3)))
    s.bombs.append(Bomb(0, 0, 3.0, 3.0, 1, 2))
    s.players[0].bombs_used = 1
    step(s, [S, S], cfg)
    assert s.done and s.winner == -1


def test_max_ticks_is_draw():
    cfg = GameConfig(max_ticks=3)
    s = from_layout(put(OPEN_9, A=(1, 1), B=(7, 7)))
    for _ in range(3):
        step(s, [S, S], cfg)
    assert s.done and s.winner == -1


def test_bomb_limit_and_bomb_blocks_return(cfg):
    s = from_layout(put(OPEN_9, A=(1, 1), B=(7, 7)))
    step(s, [B, S], cfg)
    step(s, [R, S], cfg)
    assert Action.BOMB not in legal_actions(s, 0, cfg)
    step(s, [B, S], cfg)
    assert len(s.bombs) == 1
    assert Action.LEFT not in legal_actions(s, 0, cfg)
    step(s, [L, S], cfg)
    assert s.players[0].cell == (2, 1)


def test_simultaneous_moves_conflicts(cfg):
    """Gracze mogą wejść na to samo pole oraz zamienić się miejscami w jednym ticku."""
    s = from_layout(put(OPEN_9, A=(1, 1), B=(3, 1)))
    step(s, [R, L], cfg)
    assert s.players[0].cell == (2, 1) and s.players[1].cell == (2, 1)
    s = from_layout(put(OPEN_9, A=(1, 1), B=(2, 1)))
    step(s, [R, L], cfg)
    assert s.players[0].cell == (2, 1) and s.players[1].cell == (1, 1)


def test_walls_block_moves(cfg):
    s = from_layout(put(OPEN_9, A=(1, 1), B=(7, 7)))
    assert set(legal_actions(s, 0, cfg)) == {S, R, D, B}
    step(s, [U, S], cfg)
    assert s.players[0].cell == (1, 1)


def test_flame_duration_two_kills_late_walker():
    cfg = GameConfig(flame_duration=2)
    s = from_layout(put(OPEN_9, A=(4, 1), B=(7, 7)))
    s.bombs.append(Bomb(0, 1, 1.0, 1.0, 1, 2))
    s.players[1].bombs_used = 1
    step(s, [S, S], cfg)
    assert (3, 1) in flame_cells(s) and s.players[0].alive
    step(s, [L, S], cfg)
    assert not s.players[0].alive


def play_random(cfg, seed, ticks=80):
    s = new_game(cfg, seed)
    rng = random.Random(seed)
    for _ in range(ticks):
        if s.done:
            break
        step(s, [rng.choice(legal_actions(s, 0, cfg)), rng.choice(legal_actions(s, 1, cfg))], cfg)
    return s


def test_step_is_deterministic(cfg):
    a, b = play_random(cfg, 11), play_random(cfg, 11)
    assert state_to_dict(a) == state_to_dict(b)


def test_serialize_round_trip(cfg):
    s = play_random(cfg, 4, ticks=12)
    d = json.loads(json.dumps(state_to_dict(s)))
    assert state_to_dict(state_from_dict(d))["grid"] == d["grid"]
    assert state_from_dict(d).players[1].cell == s.players[1].cell


def test_ascii_render_shows_players(cfg):
    text = render(new_game(cfg, 1))
    assert "A" in text and "B" in text and "tick 0" in text


def test_ffa_last_alive_wins_with_three_players(cfg):
    rows = [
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
    s = from_layout(rows, n_players=3)
    assert len(s.players) == 3
    s.players[0].alive = False
    s.players[1].alive = False
    step(s, [S, S, S], cfg)
    assert s.done and s.winner == 2


def test_ffa_all_dead_is_draw(cfg):
    s = from_layout(put(OPEN_9, A=(1, 1), B=(7, 7)))
    s.players[0].alive = False
    s.players[1].alive = False
    step(s, [S, S], cfg)
    assert s.done and s.winner == -1


def test_death_by_enemy_not_hardcoded_to_1v1(cfg):
    rows = [
        "#########",
        "#A.C....#",
        "#.#.#.#.#",
        "#.......#",
        "#.#.#.#.#",
        "#.......#",
        "#.#.#.#.#",
        "#......B#",
        "#########",
    ]
    s = from_layout(rows, n_players=3)
    # C stawia bombę przy A; po wybuchu śmierć A ma by_enemy od właściciela ≠ 1-pid
    step(s, [S, S, B], cfg)
    for _ in range(cfg.bomb_timer):
        events = step(s, [S, S, S], cfg)
    assert not s.players[0].alive
    death = next(e for e in events if e["type"] == "death" and e["player"] == 0)
    assert death["by_enemy"] is True
    assert death["by_self"] is False


def test_classic_step_ignores_realtime_only_and_compound_actions(cfg):
    for act in (Action.THROW, Action.BOMB_UP, Action.BOMB_DOWN, Action.BOMB_LEFT, Action.BOMB_RIGHT):
        s = from_layout(put(OPEN_9, A=(3, 3), B=(7, 7)))
        events = step(s, [act, Action.STAY], cfg)
        assert s.players[0].cell == (3, 3)
        assert s.bombs == []
        assert s.players[0].bombs_used == 0
        assert events == []

    phys_cfg = cfg.with_physics({"kick": True, "knockback": False, "moving_obstacles": False})
    s = from_layout(put(OPEN_9, A=(3, 3), B=(7, 7)))
    s.bombs.append(Bomb(0, 1, 4.0, 3.0, 5, 2))
    events = step(s, [Action.BOMB_RIGHT, Action.STAY], phys_cfg)
    assert not any(e["type"] in ("bomb", "kick") for e in events)
    assert s.players[0].cell == (3, 3)
    assert (s.bombs[0].x, s.bombs[0].y, s.bombs[0].vx) == (4.0, 3.0, 0.0)


def test_step_rotates_player_priority_and_clamps_bombs_used(cfg):
    s0 = from_layout(put(OPEN_9, A=(3, 3), B=(7, 7)))
    s0.players[1].x, s0.players[1].y = 3.0, 3.0
    s0.tick = 0
    step(s0, [B, B], cfg)
    assert len(s0.bombs) == 1 and s0.bombs[0].owner == 0

    s1 = from_layout(put(OPEN_9, A=(3, 3), B=(7, 7)))
    s1.players[1].x, s1.players[1].y = 3.0, 3.0
    s1.tick = 1
    step(s1, [B, B], cfg)
    assert len(s1.bombs) == 1 and s1.bombs[0].owner == 1

    # Zabezpieczenie przed ujemnym bombs_used po ręcznym wstrzyknięciu bomby
    s2 = from_layout(put(OPEN_9, A=(1, 1), B=(7, 7)))
    s2.bombs.append(Bomb(0, 0, 3.0, 3.0, 1, 2))
    assert s2.players[0].bombs_used == 0
    step(s2, [S, S], cfg)
    assert s2.players[0].bombs_used == 0


def test_ascii_render_supports_four_players(cfg):
    text = render(new_game(cfg, 1, n_players=4))
    assert all(ch in text for ch in "ABCD")


def test_serialize_round_trip_preserves_metadata(cfg):
    s = from_layout(put(OPEN_9, A=(1, 1), B=(7, 7)))
    s.players[0].knocked_tick = 12
    s.players[0].custom_max_bombs = 3
    s.players[0].custom_bomb_radius = 4
    s.players[0].can_kick = True
    s.players[0].can_throw = True
    s.bombs.append(Bomb(0, 0, 3.0, 3.0, 4, 2, moved=True))
    s.flames[s.idx(5, 5)] = 3
    restored = state_from_dict(json.loads(json.dumps(state_to_dict(s))))
    assert restored.bombs[0].moved is True
    assert restored.players[0].knocked_tick == 12
    assert restored.players[0].custom_max_bombs == 3
    assert restored.players[0].custom_bomb_radius == 4
    assert restored.players[0].can_kick is True
    assert restored.players[0].can_throw is True
    assert restored.flames[s.idx(5, 5)] == 3


# --- testy regresyjne z audytu gałęzi 2 ---

def test_chain_reaction_already_exploded_bomb_does_not_shield_larger_radius(cfg):
    s = from_layout(put(OPEN_9, A=(1, 1), B=(7, 7)))
    s.bombs += [Bomb(0, 1, 3.0, 1.0, 1, 1), Bomb(1, 1, 4.0, 1.0, 5, 3)]
    step(s, (S, S), cfg)
    assert not s.players[0].alive


def test_step_preserves_winner_when_done_and_chain_propagates_physics_bit(phys_cfg):
    s = from_layout(put(OPEN_9, A=(1, 1), B=(7, 7)))
    s.players[1].alive = False
    step(s, (S, S), phys_cfg)
    assert s.done and s.winner == 0
    s.players[0].alive = False
    step(s, (S, S), phys_cfg)
    assert s.done and s.winner == 0

    s2 = from_layout(put(OPEN_9, A=(5, 3), B=(7, 7)))
    s2.bombs += [Bomb(0, 1, 1.0, 3.0, 1, 2, moved=True), Bomb(1, 1, 3.0, 3.0, 9, 2, moved=False)]
    ev = step(s2, (S, S), phys_cfg)
    assert next(e for e in ev if e["type"] == "death")["physics"] is True


def test_fast_bomb_sweeping_active_flame_detonates():
    cfg2 = GameConfig(flame_duration=2).with_physics(True)
    s = from_layout(put(OPEN_9, A=(7, 7), B=(1, 7)))
    s.flames[s.idx(3, 1)] = 2
    s.bombs.append(Bomb(0, 0, 1.0, 1.0, 9, 2, vx=4.0, moved=True))
    ev = step(s, (S, S), cfg2)
    assert any(e["type"] == "explosion" and e["x"] == 3 and e["y"] == 1 for e in ev)


def test_flame_info_expires_old_owner_bits_for_duration_two():
    cfg2 = GameConfig(flame_duration=2)
    s = from_layout(put(OPEN_9, A=(4, 1), B=(7, 7)))
    s.bombs += [Bomb(0, 0, 1.0, 1.0, 1, 2), Bomb(1, 1, 3.0, 3.0, 2, 2)]
    step(s, (S, S), cfg2)  # tick 1: bomba A zapala (3,1) z timer=2
    step(s, (S, S), cfg2)  # tick 2: bomba A ma timer=1, bomba B odświeża (3,1) z timer=2
    ev = step(s, (L, S), cfg2)  # tick 3: ogień A wygasł, aktywny wyłącznie ogień B
    death = next(e for e in ev if e["type"] == "death" and e["player"] == 0)
    assert death["by_self"] is False and death["by_enemy"] is True


def test_serialize_round_trip_preserves_physics_determinism_attribution_and_short_names(phys_cfg):
    s = from_layout(OPEN_9)
    s.bombs.append(Bomb(0, 0, 6.0, 1.0, 99, 2, vx=1.82, moved=True))
    step(s, (S, S), phys_cfg)
    restored = state_from_dict(json.loads(json.dumps(state_to_dict(s))))
    for _ in range(10):
        step(s, (S, S), phys_cfg)
        step(restored, (S, S), phys_cfg)
        assert s.bombs[0].cell == restored.bombs[0].cell

    s3 = new_game(phys_cfg, 1, n_players=3)
    d3 = state_to_dict(s3, names=["A", "B"])
    assert len(d3["players"]) == 3
    assert {"type", "tick", "width", "height", "grid", "players", "bombs",
            "obstacles", "flames", "flame_timers", "events", "done", "winner", "debug"} <= set(d3)

    cfg2 = GameConfig(flame_duration=2)
    sf = from_layout(put(OPEN_9, A=(4, 1), B=(7, 7)))
    sf.bombs.append(Bomb(0, 1, 1.0, 1.0, 1, 2))
    sf.next_bomb_id = 7
    step(sf, (S, S), cfg2)
    restored_f = state_from_dict(json.loads(json.dumps(state_to_dict(sf))))
    assert restored_f.next_bomb_id == 7
    ev = step(restored_f, (L, S), cfg2)
    assert next(e for e in ev if e["type"] == "death")["by_enemy"] is True


def test_ascii_render_alive_player_not_hidden_by_dead_player():
    s = from_layout(put(OPEN_9, A=(3, 3)))
    s.players[1].x, s.players[1].y = 3.0, 3.0
    s.players[1].alive = False
    assert "A" in render(s).splitlines()[3]


def test_clone_isolates_mutable_rt_and_items_without_aliasing(cfg):
    s = new_game(cfg, 1)
    s.floor = ["g"] * (s.width * s.height)
    s.items = [{"id": 1, "kind": "bomb_up", "x": 2, "y": 1}]
    s.rt = {"new_bomb_fuse": 4, "raw_bomb_fuses": {0: 1.2}, "player_speeds": [4.0, 4.0]}
    c = s.clone()
    c.items[0]["x"] = 9
    c.items.pop()
    c.rt["raw_bomb_fuses"][0] = 0.1
    c.rt["player_speeds"][0] = 6.0
    assert len(s.items) == 1 and s.items[0]["x"] == 2
    assert s.rt["raw_bomb_fuses"][0] == 1.2
    assert s.rt["player_speeds"][0] == 4.0


def test_step_record_false_and_explode_fast_path_equivalence(phys_cfg):
    s_rec = new_game(phys_cfg, 7, n_players=4)
    s_fast = s_rec.clone()
    rng = random.Random(7)
    for _ in range(50):
        if s_rec.done:
            break
        la_rec = [legal_actions(s_rec, pid, phys_cfg) for pid in range(4)]
        la_fast = [legal_actions(s_fast, pid, phys_cfg) for pid in range(4)]
        assert la_rec == la_fast
        acts = [rng.choice(la) for la in la_rec]
        step(s_rec, acts, phys_cfg, record=True)
        step(s_fast, acts, phys_cfg, record=False)
    assert state_to_dict(s_rec) == state_to_dict(s_fast)

    cfg2 = GameConfig(flame_duration=2)
    s2 = from_layout(put(OPEN_9, A=(1, 1), B=(7, 7)))
    s2.flames[s2.idx(3, 3)] = 2
    s2.bombs.append(Bomb(0, 1, 3.0, 3.0, timer=5, radius=2))
    events = step(s2, (S, S), cfg2)
    assert any(e["type"] == "explosion" for e in events)
