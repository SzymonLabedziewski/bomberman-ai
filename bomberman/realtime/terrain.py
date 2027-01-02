"""Podłoża: wpływ na chód gracza i ślizg bomb (docs/zasady.md, rozdział 8).

Jednostki: pola, sekundy. `accel` to przyspieszenie gracza w stronę zadanej prędkości, gdy trzyma kierunek,
`brake` to hamowanie, gdy puści klawisze. Wartość `INSTANT` oznacza natychmiastową zmianę prędkości.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

INSTANT = 1e9


@dataclass(frozen=True)
class Terrain:
    key: str                  # znak w warstwie `floor`
    name: str
    speed_mult: float         # mnożnik prędkości gracza
    accel: float              # przyspieszenie gracza (pola/s²)
    brake: float              # hamowanie gracza bez wciśniętego kierunku (pola/s²)
    bomb_friction_mult: float  # mnożnik tarcia ślizgających się bomb
    kick_mult: float          # mnożnik prędkości kopnięcia bomby stojącej na tym polu
    skid_brake: float = INSTANT  # aktywne hamowanie przy przeciwnym zwrocie (pola/s²)


GRASS = Terrain("g", "Trawa", 1.0, INSTANT, INSTANT, 1.0, 1.0, INSTANT)
# Przyjemny ślizg: da się skręcać i hamować, ale nadal czuć rozpęd (ok. 0,6 s do zatrzymania).
# Aktywne hamowanie (skid_brake = 26.0) pozwala szybko wyhamować przy nagłym zwrocie i płynnie nabrać prędkości w nową stronę.
ICE = Terrain("i", "Lód", 1.0, 14.0, 7.0, 0.3, 1.0, 26.0)
SAND = Terrain("s", "Piasek", 0.7, 30.0, 40.0, 2.0, 0.75, 50.0)

TERRAINS: dict[str, Terrain] = {t.key: t for t in (GRASS, ICE, SAND)}
PRESETS = ("grass", "ice", "sand", "mixed")


def terrain_of(char: str) -> Terrain:
    return TERRAINS.get(char, GRASS)


def generate_floor(preset: str, width: int, height: int, seed: int, n_players: int = 2) -> list[str]:
    """Warstwa podłoża jako lista znaków (po jednym na pole). `mixed` jest symetryczne względem środka."""
    if preset not in PRESETS:
        raise ValueError(f"nieznany preset podłoża {preset!r}; dostępne: {', '.join(PRESETS)}")
    n = width * height
    if preset == "grass":
        return ["g"] * n
    if preset == "ice":
        return ["i"] * n
    if preset == "sand":
        return ["s"] * n
    floor = ["g"] * n
    rng = random.Random(seed * 31 + 7)
    blobs = max(2, (width * height) // 30)
    all_corners = [(1, 1), (width - 2, height - 2), (width - 2, 1), (1, height - 2)]
    starts = set(all_corners[: max(2, min(4, int(n_players)))])
    for _ in range(blobs):
        kind = rng.choice("is")
        cx, cy = rng.randrange(1, width - 1), rng.randrange(1, height - 1)
        radius = rng.choice((1, 1, 2))
        for y in range(max(1, cy - radius), min(height - 1, cy + radius + 1)):
            for x in range(max(1, cx - radius), min(width - 1, cx + radius + 1)):
                if abs(x - cx) + abs(y - cy) > radius:
                    continue
                mx, my = width - 1 - x, height - 1 - y
                if any(
                    abs(x - sx) + abs(y - sy) <= 2 or abs(mx - sx) + abs(my - sy) <= 2
                    for sx, sy in starts
                ):
                    continue
                floor[y * width + x] = kind
                floor[my * width + mx] = kind
    return floor


def floor_rows(floor: list[str], width: int) -> list[str]:
    return ["".join(floor[i:i + width]) for i in range(0, len(floor), width)]


def floor_from_rows(rows: list[str], width: int, height: int) -> list[str]:
    if len(rows) != height or any(len(r) != width for r in rows):
        raise ValueError("warstwa podłoża ma zły rozmiar")
    out: list[str] = []
    for row in rows:
        for ch in row:
            if ch not in TERRAINS:
                raise ValueError(f"nieznany znak podłoża {ch!r}")
            out.append(ch)
    return out
