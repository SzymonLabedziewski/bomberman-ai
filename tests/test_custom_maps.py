"""Testy nowych funkcji: walidacja bomb_radius < bomb_timer, preview_grid, validate_custom_grid, własne mapy i umiejętności graczy."""

import pytest

from bomberman.config import GameConfig, PhysicsConfig, load_config
from bomberman.engine.board import from_layout, new_game, preview_grid, start_positions, validate_custom_grid
from bomberman.engine.rules import legal_actions, step
from bomberman.engine import physics
from bomberman.engine.state import BOX, EMPTY, Action, Player


class TestBombRadiusValidation:
    @pytest.mark.parametrize(
        "kwargs",
        [
            {"max_bombs": 0},
            {"max_ticks": 0},
        ],
    )
    def test_invalid_game_limits_raise(self, kwargs):
        with pytest.raises(ValueError):
            GameConfig(**kwargs)

    def test_radius_ge_timer_raises(self):
        with pytest.raises(ValueError, match="bomb_radius"):
            GameConfig(bomb_radius=5, bomb_timer=5)

    def test_radius_gt_timer_raises(self):
        with pytest.raises(ValueError, match="bomb_radius"):
            GameConfig(bomb_radius=6, bomb_timer=5)

    def test_radius_ge_timer_allowed_when_limit_disabled(self):
        cfg = GameConfig(bomb_radius=5, bomb_timer=3, enforce_safe_bomb_limit=False)
        assert cfg.bomb_radius == 5
        assert cfg.bomb_timer == 3

    def test_radius_lt_timer_ok(self):
        cfg = GameConfig(bomb_radius=2, bomb_timer=5)
        assert cfg.bomb_radius == 2
        assert cfg.bomb_timer == 5

    def test_radius_one_less_ok(self):
        cfg = GameConfig(bomb_radius=4, bomb_timer=5)
        assert cfg.bomb_radius == 4

    def test_max_size_raises(self):
        with pytest.raises(ValueError, match="15"):
            GameConfig(width=17, height=17)

    def test_atomic_match_overrides_timer_and_radius(self):
        cfg = GameConfig()  # bomb_timer=5, bomb_radius=2
        # Zmiana jednocześnie na timer=2, radius=1 nie może rzucać błędu pośredniego
        updated = cfg.with_match_overrides({
            "bomb_timer": 2,
            "bomb_radius": 1,
            "width": 11,
            "height": 11,
            "box_density": 0.55,
            "physics": {"kick": True, "knockback": True, "moving_obstacles": False},
        })
        assert updated.bomb_timer == 2
        assert updated.bomb_radius == 1
        assert updated.width == 11
        assert updated.box_density == 0.55
        assert updated.physics.kick is True

    def test_large_radius_with_knockback_auto_scales_knock_range(self):
        cfg = GameConfig().with_match_overrides({
            "bomb_timer": 8,
            "bomb_radius": 5,
            "physics": {"kick": False, "knockback": True, "moving_obstacles": False},
        })
        assert cfg.bomb_radius == 5
        assert cfg.physics.knockback is True
        assert cfg.physics.knock_range > cfg.bomb_radius


class TestPhysicsConfigValidation:
    @pytest.mark.parametrize(
        "kwargs",
        [
            {"mass_bomb": 0.0},
            {"mass_player": -1.0},
            {"friction": -0.1},
            {"obstacle_speed": 5.0},
        ],
    )
    def test_invalid_physics_parameters_raise(self, kwargs):
        with pytest.raises(ValueError):
            PhysicsConfig(**kwargs)

    def test_match_overrides_reject_physics_parameters(self):
        with pytest.raises(ValueError, match="Nieznane flagi fizyki"):
            load_config().with_match_overrides({"physics": {"mass_bomb": 0.0}})

    @pytest.mark.parametrize(
        "overrides",
        [
            {"enforce_safe_bomb_limit": False},
            {"physics": {"enforce_safe_bomb_limit": False}},
        ],
    )
    def test_match_overrides_cannot_disable_safe_bomb_limit(self, overrides):
        with pytest.raises(ValueError):
            load_config().with_match_overrides(overrides)


class TestPreviewGrid:
    def test_returns_correct_size(self):
        cfg = GameConfig()
        grid = preview_grid(cfg, 42)
        assert len(grid) == cfg.height
        assert all(len(row) == cfg.width for row in grid)

    def test_has_players(self):
        cfg = GameConfig()
        grid = preview_grid(cfg, 42)
        flat = ''.join(grid)
        assert 'A' in flat
        assert 'B' in flat

    def test_borders_are_walls(self):
        cfg = GameConfig()
        grid = preview_grid(cfg, 42)
        for x in range(cfg.width):
            assert grid[0][x] == '#'
            assert grid[cfg.height - 1][x] == '#'
        for y in range(cfg.height):
            assert grid[y][0] == '#'
            assert grid[y][cfg.width - 1] == '#'

    def test_different_sizes(self):
        for size in (7, 9, 11, 13, 15):
            cfg = GameConfig(width=size, height=size)
            grid = preview_grid(cfg, 1)
            assert len(grid) == size
            assert all(len(row) == size for row in grid)

    def test_different_seeds_different_grids(self):
        cfg = GameConfig()
        g1 = preview_grid(cfg, 1)
        g2 = preview_grid(cfg, 42)
        assert g1 != g2


class TestValidateCustomGrid:
    def _valid_7x7(self) -> list[str]:
        return [
            "#######",
            "#A....#",
            "#.#.#.#",
            "#.....#",
            "#.#.#.#",
            "#....B#",
            "#######",
        ]

    def test_valid_grid(self):
        assert validate_custom_grid(self._valid_7x7(), 7, 7) is None

    def test_from_layout_populates_boxes_and_obstacles(self):
        cfg = GameConfig(width=7, height=7, box_density=0.5).with_physics(
            {"kick": False, "knockback": False, "moving_obstacles": True}
        )
        state = from_layout(self._valid_7x7(), cfg=cfg, seed=7, populate_boxes=True)
        assert sum(1 for v in state.grid if v == BOX) > 0
        # Na 7x7 pojedynczy tor przeszkody leży w środkowym wierszu 3 (nie na wierszach startowych 1 i 5)
        assert len(state.obstacles) == 1
        assert state.obstacles[0].y == 3.0
        # Symetria 180° skrzyń dla symetrycznych ścian
        w, h = state.width, state.height
        for y in range(h):
            for x in range(w):
                assert state.grid[y * w + x] == state.grid[(h - 1 - y) * w + (w - 1 - x)]

    def test_duplicate_player_mark_rejected(self):
        grid = self._valid_7x7()
        grid[3] = "#.A...#"
        err = validate_custom_grid(grid, 7, 7)
        assert err is not None and "Zduplikowany" in err
        with pytest.raises(ValueError, match="Zduplikowany"):
            from_layout(grid)

    def test_wrong_height(self):
        err = validate_custom_grid(self._valid_7x7()[:5], 7, 7)
        assert err is not None
        assert "wierszy" in err

    def test_wrong_width(self):
        grid = self._valid_7x7()
        grid[1] = "#A...#"  # 6 chars instead of 7
        err = validate_custom_grid(grid, 7, 7)
        assert err is not None
        assert "znaków" in err

    def test_no_players(self):
        grid = self._valid_7x7()
        grid[1] = "#.....#"
        grid[5] = "#.....#"
        err = validate_custom_grid(grid, 7, 7)
        assert err is not None
        assert "graczy" in err.lower() or "Brak" in err

    def test_no_path(self):
        grid_blocked = [
            "#######",
            "#A#..B#",
            "#.#.#.#",
            "#.#.#.#",
            "#.#.#.#",
            "#.#...#",
            "#######",
        ]
        err = validate_custom_grid(grid_blocked, 7, 7)
        assert err is not None
        assert "ścieżki" in err.lower() or "path" in err.lower()

    def test_bad_border(self):
        grid = self._valid_7x7()
        grid[0] = ".######"
        err = validate_custom_grid(grid, 7, 7)
        assert err is not None
        assert "Obramowanie" in err or "ścian" in err

    def test_unknown_char(self):
        grid = self._valid_7x7()
        grid[1] = "#AX...#"
        err = validate_custom_grid(grid, 7, 7)
        assert err is not None
        assert "Nieznany" in err


class TestMultiPlayerMaps:
    def _open_9_abcd(self) -> list[str]:
        return [
            "#########",
            "#A......#",
            "#.#.#.#.#",
            "#.......#",
            "#.#.#.#.#",
            "#.......#",
            "#.#.#.#.#",
            "#......B#",
            "#########",
        ]

    def _open_9_4p(self) -> list[str]:
        rows = self._open_9_abcd()
        r1 = list(rows[1])
        r1[7] = "C"
        rows[1] = "".join(r1)
        r7 = list(rows[7])
        r7[1] = "D"
        rows[7] = "".join(r7)
        return rows

    def test_start_positions_order(self):
        cfg = GameConfig(width=9, height=9)
        assert start_positions(cfg, 2) == [(1, 1), (7, 7)]
        assert start_positions(cfg, 3) == [(1, 1), (7, 7), (7, 1)]
        assert start_positions(cfg, 4) == [(1, 1), (7, 7), (7, 1), (1, 7)]

    def test_preview_marks_n_players(self):
        cfg = GameConfig(width=9, height=9)
        flat2 = "".join(preview_grid(cfg, 1, n_players=2))
        flat4 = "".join(preview_grid(cfg, 1, n_players=4))
        assert "A" in flat2 and "B" in flat2 and "C" not in flat2
        assert all(ch in flat4 for ch in "ABCD")

    def test_new_game_n_players(self):
        cfg = GameConfig(width=9, height=9)
        s = new_game(cfg, 3, n_players=4)
        assert len(s.players) == 4
        assert [p.cell for p in s.players] == start_positions(cfg, 4)

    def test_validate_3_and_4_players(self):
        rows = self._open_9_4p()
        assert validate_custom_grid(rows, 9, 9, n_players=4) is None
        # bez D — OK dla 3 graczy, błąd dla 4
        rows3 = [r.replace("D", ".") for r in rows]
        assert validate_custom_grid(rows3, 9, 9, n_players=3) is None
        err = validate_custom_grid(rows3, 9, 9, n_players=4)
        assert err is not None and "D" in err

    def test_validate_unreachable_third_spawn(self):
        # C w klatce odciętej od A/B
        rows = [
            "#########",
            "#A......#",
            "#.#.#.#.#",
            "#.......#",
            "#########",
            "#C#.....#",
            "#.#.#.#.#",
            "#......B#",
            "#########",
        ]
        err = validate_custom_grid(rows, 9, 9, n_players=3)
        assert err is not None
        assert "C" in err or "ścieżki" in err.lower() or "niedostępni" in err.lower()

    def test_from_layout_n_players(self):
        state = from_layout(self._open_9_4p(), n_players=4)
        assert len(state.players) == 4
        assert state.players[2].cell == (7, 1)
        assert state.players[3].cell == (1, 7)


class TestPlayerCustomAbilities:
    def test_player_custom_max_bombs_and_timer(self):
        cfg = GameConfig()
        state = from_layout([
            "#######",
            "#A....#",
            "#.#.#.#",
            "#.....#",
            "#.#.#.#",
            "#....B#",
            "#######",
        ])
        p0 = state.players[0]
        p0.custom_max_bombs = 2
        p0.custom_bomb_timer = 3
        p0.custom_bomb_radius = 4
        step(state, [Action.BOMB, Action.STAY], cfg)
        assert len(state.bombs) == 1
        assert state.bombs[0].timer == 3
        assert state.bombs[0].radius == 4
        step(state, [Action.RIGHT, Action.STAY], cfg)
        assert Action.BOMB in legal_actions(state, 0, cfg)
        step(state, [Action.BOMB, Action.STAY], cfg)
        assert len(state.bombs) == 2
        assert state.bombs[1].radius == 4

    def test_player_individual_kick_without_global_physics(self):
        cfg = GameConfig()  # global kick=False
        state = from_layout([
            "#######",
            "#A....#",
            "#.#.#.#",
            "#.....#",
            "#.#.#.#",
            "#....B#",
            "#######",
        ])
        state.players[0].can_kick = True
        step(state, [Action.RIGHT, Action.STAY], cfg)
        step(state, [Action.BOMB, Action.STAY], cfg)
        step(state, [Action.LEFT, Action.STAY], cfg)
        # Teraz bomba stoi na (2,1), gracz na (1,1). Ruch RIGHT powinien kopnąć bombę mimo cfg.physics.kick == False
        assert Action.RIGHT in legal_actions(state, 0, cfg)
        events = step(state, [Action.RIGHT, Action.STAY], cfg)
        assert any(e["type"] == "kick" for e in events)


# --- testy regresyjne z audytu gałęzi 2 ---

def test_default_json_matches_dataclass_defaults():
    assert load_config() == GameConfig()


def test_from_layout_custom_grid_safety_and_non_contiguous_marks(phys_cfg):
    rows_7 = ["#######", "#A....#", "#.#.#.#", "#.....#", "#.#.#.#", "#.....#", "#######"]
    s = from_layout(rows_7, cfg=phys_cfg, seed=1, populate_boxes=True)
    for p in s.players:
        if p.alive:
            px, py = p.cell
            assert 0 <= px < s.width and 0 <= py < s.height
            assert s.grid[s.idx(px, py)] == EMPTY

    rows_center_a = [
        "#########", "#.......#", "#.#.#.#.#", "#...A...#", "#.#.#.#.#",
        "#.......#", "#.#.#.#.#", "#......B#", "#########",
    ]
    s2 = from_layout(rows_center_a, cfg=phys_cfg, seed=1)
    obs_cells = {c for o in s2.obstacles for c in physics.obstacle_cells(o, s2.width)}
    assert s2.player_cell(0) not in obs_cells

    # Nieciągłe znaczniki A i C bez B nie porzucają gracza C
    rows_ac = [
        "#######", "#A....#", "#.#.#.#", "#.....#", "#.#.#.#", "#....C#", "#######",
    ]
    s_ac = from_layout(rows_ac)
    assert len(s_ac.players) == 3
    assert s_ac.players[2].alive and s_ac.players[2].cell == (5, 5)


def test_from_layout_with_manual_boxes_clears_obstacle_track_when_enabled(phys_cfg):
    rows = [
        "#########", "#A......#", "#.#.#.#.#", "#.+...+.#", "#.#.#.#.#",
        "#.......#", "#.#.#.#.#", "#......B#", "#########",
    ]
    s = from_layout(rows, cfg=phys_cfg)
    assert all(s.grid[3 * s.width + x] != BOX for x in range(1, s.width - 1))


def test_player_explicit_false_and_zero_overrides_take_precedence(phys_cfg):
    p = Player(0, 1.0, 1.0, can_kick=False, custom_max_bombs=0)
    assert p.has_kick(phys_cfg) is False
    assert p.effective_max_bombs(phys_cfg) == 0
