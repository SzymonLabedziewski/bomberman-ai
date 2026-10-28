"""Rysunek architektury do sprawozdania: python report/rysunki/architektura.py"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

# klucz: (x, y, szerokość, wysokość, podpis)
BOXES = {
    "engine": (0.6, 3.2, 2.2, 1.0, "engine\nzasady + fizyka, step()"),
    "ai": (0.6, 1.2, 2.2, 1.0, "ai\npredict, escape_path,\nPlanner, MC, QLearner"),
    "exp": (3.4, 1.2, 2.2, 1.0, "experiments\nrunner, metryki, analiza"),
    "server": (3.4, 3.2, 2.2, 1.0, "server.py\nWebSocket,\nsummary.json"),
    "results": (3.4, -0.6, 2.2, 0.9, "results/\nCSV, wykresy, summary.json"),
    "menu": (6.9, 4.5, 2.2, 0.7, "Menu"),
    "game": (6.9, 3.3, 2.2, 0.75, "Gra + nakładki AI"),
    "res": (6.9, 1.75, 2.2, 0.75, "Ekran wyników\ni turniej"),
}

# (początek, koniec, podpis, przesunięcie podpisu)
ARROWS = [
    ((1.7, 2.2), (1.7, 3.2), "symuluje\nprzyszłość", (0.55, 0.0)),
    ((3.4, 1.7), (2.8, 1.7), "", (0, 0)),
    ((3.4, 3.7), (2.8, 3.7), "", (0, 0)),
    ((3.6, 3.2), (2.6, 2.2), "", (0, 0)),
    ((4.5, 1.2), (4.5, 0.3), "", (0, 0)),
    ((5.6, 3.9), (6.9, 3.9), "stan JSON", (0.0, 0.18)),
    ((6.9, 3.5), (5.6, 3.5), "wejście gracza", (0.0, -0.18)),
    ((5.6, 3.3), (6.9, 2.15), "wyniki, postęp", (0.0, 0.0)),
    ((8.0, 4.5), (8.0, 4.05), "", (0, 0)),
]


def main() -> None:
    fig, ax = plt.subplots(figsize=(9.5, 5.6))
    ax.set_xlim(0.1, 9.5)
    ax.set_ylim(-0.8, 5.8)
    ax.axis("off")
    ax.add_patch(FancyBboxPatch((0.3, 0.95), 5.6, 3.85, boxstyle="round,pad=0.05", fc="#eef3fb", ec="#5577aa"))
    ax.text(0.45, 4.5, "Python: rdzeń projektu (jedno źródło prawdy)", fontsize=10, color="#334f80", weight="bold")
    ax.add_patch(FancyBboxPatch((6.6, 1.5), 2.8, 4.1, boxstyle="round,pad=0.05", fc="#f1f8ee", ec="#5b9a4a"))
    ax.text(6.75, 5.35, "Godot 4: prezentacja", fontsize=10, color="#3d6e30", weight="bold")
    for key, (x, y, w, h, label) in BOXES.items():
        fc = "#fff7e6" if key == "results" else "white"
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.03", fc=fc, ec="#444444"))
        ax.text(x + w / 2, y + h / 2, label, ha="center", va="center", fontsize=9)
    for start, end, label, (ox, oy) in ARROWS:
        ax.add_patch(FancyArrowPatch(start, end, arrowstyle="-|>", mutation_scale=12, color="#555555", lw=1.1,
                                     shrinkA=2, shrinkB=2))
        if label:
            mx, my = (start[0] + end[0]) / 2 + ox, (start[1] + end[1]) / 2 + oy
            ax.text(mx, my, label, ha="center", va="center", fontsize=8, color="#333333",
                    bbox={"fc": "white", "ec": "none", "pad": 1, "alpha": 0.9})
    out = Path(__file__).with_name("architektura.png")
    fig.savefig(out, dpi=160, bbox_inches="tight")
    print(out)


if __name__ == "__main__":
    main()
