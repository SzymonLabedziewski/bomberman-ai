"""Dokładność zegara: na Windows domyślne ziarno timera to ok. 15,6 ms, co psuje pętlę 60 Hz."""

from __future__ import annotations

import sys

_enabled = False


def enable_high_resolution_timer() -> bool:
    """Włącza ziarno 1 ms (winmm.timeBeginPeriod). Poza Windows nic nie robi."""
    global _enabled
    if _enabled or not sys.platform.startswith("win"):
        return False
    try:
        import ctypes
        ctypes.windll.winmm.timeBeginPeriod(1)  # type: ignore[attr-defined]
    except Exception:
        return False
    _enabled = True
    return True


def disable_high_resolution_timer() -> None:
    global _enabled
    if not _enabled:
        return
    try:
        import ctypes
        ctypes.windll.winmm.timeEndPeriod(1)  # type: ignore[attr-defined]
    except Exception:
        pass
    _enabled = False
