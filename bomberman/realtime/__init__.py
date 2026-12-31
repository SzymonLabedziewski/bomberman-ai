"""Silnik czasu rzeczywistego (ruch ciągły, 60 Hz) dla gry na żywo.

Silnik dyskretny (`bomberman.engine`) obsługuje tryb klasyczny i benchmarki botów.
Boty grają w tym silniku przez adapter (`bomberman.realtime.bots`), który zamienia stan ciągły
na dyskretny `GameState`.
"""
