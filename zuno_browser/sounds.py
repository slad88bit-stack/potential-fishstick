"""Zuno Browser — лёгкие 8-bit звуки интерфейса (синтезируются в WAV при первом запуске)."""
from __future__ import annotations

import struct
import wave
from pathlib import Path
from typing import Any

from PyQt6.QtCore import QObject, QUrl

from config_store import DATA_DIR

try:  # QtMultimedia может отсутствовать в нестандартных сборках
    from PyQt6.QtMultimedia import QSoundEffect

    HAS_AUDIO = True
except Exception:  # pragma: no cover
    QSoundEffect = None  # type: ignore[assignment,misc]
    HAS_AUDIO = False

SOUND_DEFS: dict[str, list[tuple[int, int]]] = {
    "tab_open": [(660, 40), (880, 55)],
    "tab_close": [(520, 40), (330, 60)],
    "mode": [(440, 35), (660, 35), (990, 55)],
    "done": [(523, 70), (659, 70), (784, 70), (1047, 150)],
    "click": [(900, 22)],
    "warn": [(220, 90), (180, 120)],
}


def _synth(path: Path, notes: list[tuple[int, int]]) -> None:
    rate = 22050
    frames = bytearray()
    for freq, ms in notes:
        n = int(rate * ms / 1000)
        for i in range(n):
            if freq <= 0:
                value = 0.0
            else:
                phase = (i * freq / rate) % 1.0
                value = 1.0 if phase < 0.5 else -1.0  # квадратная волна — «чиптюн»
                attack = min(1.0, i / (rate * 0.004))
                release = min(1.0, (n - i) / (rate * 0.012))
                value *= attack * release * 0.22
            frames += struct.pack("<h", int(value * 32767))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))


class SoundManager(QObject):
    def __init__(self, config: Any) -> None:
        super().__init__()
        self.config = config
        self.effects: dict[str, Any] = {}
        if not HAS_AUDIO:
            return
        folder = DATA_DIR / "sounds"
        folder.mkdir(parents=True, exist_ok=True)
        for name, notes in SOUND_DEFS.items():
            path = folder / f"{name}.wav"
            try:
                if not path.exists():
                    _synth(path, notes)
                effect = QSoundEffect(self)
                effect.setSource(QUrl.fromLocalFile(str(path)))
                effect.setVolume(0.35)
                self.effects[name] = effect
            except Exception as exc:  # звук — не критичная функция
                print(f"[Zuno] Звук '{name}' недоступен: {exc}")

    def play(self, name: str) -> None:
        if not self.config.get("settings.sound", True):
            return
        effect = self.effects.get(name)
        if effect is not None:
            effect.play()
