"""Proste geometrie planszy używane przez Planner do oceny ataków."""

from __future__ import annotations

from bomberman.engine.state import BOX, DIR4, EMPTY, WALL, Cell, GameState


def _blast_cells(state: GameState, center: Cell, radius: int) -> set[Cell]:
    """Pola krzyża wybuchu; ściana i skrzynia zatrzymują promień."""
    width = state.width
    cells = {center}
    for dx, dy in DIR4:
        cell = center
        for _ in range(radius):
            cell += dy * width + dx
            if state.grid[cell] == WALL:
                break
            cells.add(cell)
            if state.grid[cell] == BOX:
                break
    return cells


def attack_cells(state: GameState, target: Cell, radius: int) -> set[Cell]:
    """Pola, z których bomba może dosięgnąć celu w linii prostej."""
    width = state.width
    cells: set[Cell] = set()
    for delta in (-width, width, -1, 1):
        cell = target
        for _ in range(radius):
            cell += delta
            if state.grid[cell] != EMPTY:
                break
            cells.add(cell)
    return cells


def box_neighbours(state: GameState) -> set[Cell]:
    """Puste pola sąsiadujące ze skrzyniami."""
    width = state.width
    result: set[Cell] = set()
    for cell, value in enumerate(state.grid):
        if value == BOX:
            result.update(neighbor for neighbor in (cell - width, cell + width, cell - 1, cell + 1)
                          if state.grid[neighbor] == EMPTY)
    return result
