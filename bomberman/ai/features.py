"""Proste geometrie planszy używane przez Planner do oceny ataków."""

from __future__ import annotations

from bomberman.engine.state import BOX, DIR4, EMPTY, WALL, Cell, GameState


def _blast_cells(state: GameState, center: Cell, radius: int) -> set[Cell]:
    """Pola krzyża wybuchu; ściana i skrzynia zatrzymują promień."""
    w, h = state.width, state.height
    grid = state.grid
    if not (0 <= center < len(grid)):
        return set()
    cx, cy = center % w, center // w
    cells = {center}
    for dx, dy in DIR4:
        nx, ny = cx, cy
        for _ in range(radius):
            nx += dx
            ny += dy
            if not (0 <= nx < w and 0 <= ny < h):
                break
            cell = ny * w + nx
            if grid[cell] == WALL:
                break
            cells.add(cell)
            if grid[cell] == BOX:
                break
    return cells


def attack_cells(state: GameState, target: Cell, radius: int) -> set[Cell]:
    """Pola, z których bomba może dosięgnąć celu w linii prostej."""
    w, h = state.width, state.height
    grid = state.grid
    if not (0 <= target < len(grid)):
        return set()
    tx, ty = target % w, target // w
    cells: set[Cell] = set()
    for dx, dy in DIR4:
        nx, ny = tx, ty
        for _ in range(radius):
            nx += dx
            ny += dy
            if not (0 <= nx < w and 0 <= ny < h):
                break
            cell = ny * w + nx
            if grid[cell] != EMPTY:
                break
            cells.add(cell)
    return cells


def box_neighbours(state: GameState) -> set[Cell]:
    """Puste pola sąsiadujące ze skrzyniami."""
    w, h = state.width, state.height
    grid = state.grid
    result: set[Cell] = set()
    for cell, value in enumerate(grid):
        if value != BOX:
            continue
        cx, cy = cell % w, cell // w
        for dx, dy in DIR4:
            nx, ny = cx + dx, cy + dy
            if 0 <= nx < w and 0 <= ny < h:
                neighbor = ny * w + nx
                if grid[neighbor] == EMPTY:
                    result.add(neighbor)
    return result
