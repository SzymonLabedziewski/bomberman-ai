"""Dokładność zegara: na Windows domyślne ziarno timera to ok. 15,6 ms, co psuje pętlę 60 Hz."""

from __future__ import annotations

import sys
import threading

_lock = threading.Lock()
_refcount = 0


def enable_high_resolution_timer() -> bool:
    """Włącza ziarno 1 ms (winmm.timeBeginPeriod) z licznikiem referencji. Poza Windows nic nie robi."""
    global _refcount
    if not sys.platform.startswith("win"):
        return False
    with _lock:
        if _refcount == 0:
            try:
                import ctypes
                ctypes.windll.winmm.timeBeginPeriod(1)  # type: ignore[attr-defined]
            except Exception:
                return False
        _refcount += 1
        return True


def disable_high_resolution_timer() -> None:
    """Zwalnia jedną referencję timera 1 ms; przy spadku do 0 wywołuje timeEndPeriod(1)."""
    global _refcount
    if not sys.platform.startswith("win"):
        return
    with _lock:
        if _refcount <= 0:
            _refcount = 0
            return
        _refcount -= 1
        if _refcount == 0:
            try:
                import ctypes
                ctypes.windll.winmm.timeEndPeriod(1)  # type: ignore[attr-defined]
            except Exception:
                pass
