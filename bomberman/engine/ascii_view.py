"""Podgląd stanu w terminalu (do debugowania bez Godota)."""

from __future__ import annotations

from bomberman.engine import physics
from bomberman.engine.state import BOX, WALL, GameState


def render(state: GameState, names: list[str] | None = None) -> str:
    w, h = state.width, state.height
    canvas = [["#" if state.grid[y * w + x] == WALL else "+" if state.grid[y * w + x] == BOX else "."
               for x in range(w)] for y in range(h)]
    for c in state.flames:
        if 0 <= c < w * h:
            canvas[c // w][c % w] = "*"
    for o in state.obstacles:
        for c in physics.obstacle_cells(o, w):
            if 0 <= c < w * h:
                canvas[c // w][c % w] = "O"
    bomb_cells = set()
    for b in state.bombs:
        x, y = b.cell
        if 0 <= x < w and 0 <= y < h:
            bomb_cells.add((x, y))
            canvas[y][x] = str(max(0, min(b.timer, 9)))
    marks = "ABCD"
    for p in state.players:
        if p.alive:
            continue
        x, y = p.cell
        if 0 <= x < w and 0 <= y < h:
            canvas[y][x] = "x"
    for p in state.players:
        if not p.alive:
            continue
        x, y = p.cell
        if 0 <= x < w and 0 <= y < h:
            letter = marks[p.id] if 0 <= p.id < len(marks) else str(p.id + 1)
            canvas[y][x] = letter.lower() if (x, y) in bomb_cells else letter
    lines = ["".join(row) for row in canvas]
    labels = names or [f"Gracz {i + 1}" for i in range(len(state.players))]
    status = "  ".join(
        f"{marks[p.id] if 0 <= p.id < len(marks) else p.id + 1}="
        f"{labels[p.id] if 0 <= p.id < len(labels) else f'Gracz {p.id + 1}'}"
        f"{'' if p.alive else ' (martwy)'}"
        for p in state.players
    )
    lines.append(f"tick {state.tick}  {status}")
    return "\n".join(lines)
