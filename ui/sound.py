"""효과음: 8비트 게임기 같은 소리를 코드로 합성해 Windows winsound로 튼다. 소리 파일은 저장소에 넣지 않는다.

처음 쓸 때 임시 폴더에 wav를 만들어 두고, play(이름)은 기다리지 않고 바로 돌아온다 (새 소리가 앞 소리를 끊는다).
Windows가 아니거나, config.SOUND가 꺼져 있거나, 연출을 건너뛰는 중(EFFECT_DELAY 0)이면 아무것도 하지 않는다.
"""
import math
import random
import struct
import tempfile
import wave
import zlib
from pathlib import Path

import config

try:
    import winsound
except ImportError:  # Windows가 아니면 소리 없이 진행
    winsound = None

RATE = 22050
VOLUME = 0.22

# 소리 이름 → 조각 목록. 조각: (모양, 시작 주파수, 끝 주파수, 길이 ms). 모양: square(삑), noise(치익), rest(쉼)
SOUNDS = {
    "boot": [("square", 523, 523, 70), ("square", 659, 659, 70), ("square", 784, 784, 70), ("square", 1047, 1047, 200)],
    "select": [("square", 988, 988, 50), ("square", 1319, 1319, 90)],
    "ok": [("square", 1319, 1319, 40)],
    "error": [("square", 220, 220, 90), ("rest", 0, 0, 30), ("square", 220, 220, 90)],
    "stage": [("square", 440, 440, 90), ("rest", 0, 0, 40), ("square", 660, 660, 160)],
    "boss": [("square", 620, 620, 160), ("square", 420, 420, 160)] * 3,
    "cast": [("square", 300, 1200, 180)],
    "heal": [("square", 784, 784, 80), ("square", 988, 988, 80), ("square", 1175, 1175, 80), ("square", 1568, 1568, 180)],
    "shield": [("square", 880, 880, 60), ("square", 1760, 1760, 60), ("square", 880, 880, 160)],
    "freeze": [("square", 2093, 1568, 120), ("square", 2093, 1568, 120)],
    "mana": [("square", 400, 900, 120), ("square", 600, 1200, 160)],
    "fail": [("square", 180, 180, 120), ("rest", 0, 0, 40), ("square", 140, 140, 220)],
    "hit": [("noise", 0, 0, 60), ("square", 330, 90, 180)],
    "damage": [("noise", 0, 0, 90), ("square", 200, 70, 200)],
    "block": [("square", 1400, 1400, 40), ("square", 700, 700, 120)],
    "levelup": [("square", 523, 523, 90), ("square", 659, 659, 90), ("square", 784, 784, 90),
                ("square", 1047, 1047, 90), ("rest", 0, 0, 40), ("square", 784, 784, 90), ("square", 1047, 1047, 320)],
    "victory": [("square", 523, 523, 120), ("square", 523, 523, 120), ("square", 523, 523, 120), ("square", 523, 523, 300),
                ("square", 415, 415, 300), ("square", 466, 466, 300), ("square", 523, 523, 160), ("rest", 0, 0, 60),
                ("square", 466, 466, 120), ("square", 523, 523, 600)],
    "defeat": [("square", 392, 392, 220), ("square", 330, 330, 220), ("square", 262, 262, 220), ("square", 196, 160, 700)],
}

# 주문 종류(battle.spells의 kind) → 소리
KIND_SOUNDS = {"attack": "cast", "drain": "cast", "heal": "heal", "shield": "shield", "freeze": "freeze", "mana": "mana"}

_folder = None


def _samples(parts):
    """조각 목록 → -1~1 사이 소리 값 목록. 조각마다 끝을 살짝 줄여 딱 소리가 나지 않게 한다."""
    rng = random.Random(7)  # 노이즈도 매번 같은 소리
    out = []
    for shape, start, end, ms in parts:
        count = int(RATE * ms / 1000)
        phase = 0.0
        for i in range(count):
            t = i / max(1, count - 1)
            fade = min(1.0, (count - i) / (RATE * 0.01))  # 마지막 10ms 줄이기
            if shape == "rest":
                value = 0.0
            elif shape == "noise":
                value = rng.uniform(-1, 1) * (1 - t)
            else:
                phase += (start + (end - start) * t) / RATE
                value = 1.0 if math.fmod(phase, 1.0) < 0.5 else -1.0
            out.append(value * fade)
    return out


def _file(name):
    """소리 이름의 wav 파일 경로. 없으면 만든다."""
    global _folder
    if _folder is None:
        _folder = Path(tempfile.gettempdir()) / "voice_shell_sounds"
        _folder.mkdir(exist_ok=True)
    # 소리 모양을 바꾸면 이름도 바뀌게 내용의 체크섬을 붙인다 (예전 임시 파일을 다시 쓰지 않게)
    path = _folder / f"{name}-{zlib.crc32(repr((RATE, VOLUME, SOUNDS[name])).encode()):08x}.wav"
    if not path.is_file():
        data = b"".join(struct.pack("<h", int(v * VOLUME * 32767)) for v in _samples(SOUNDS[name]))
        with wave.open(str(path), "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(RATE)
            wav.writeframes(data)
    return path


def prepare():
    """모든 효과음 파일을 미리 만들어 둔다. 전투 중 처음 틀 때 멈칫하지 않게 게임 시작 때 부른다."""
    if winsound is None or not config.SOUND or config.EFFECT_DELAY <= 0:
        return
    for name in SOUNDS:
        try:
            _file(name)
        except OSError:
            return  # 임시 폴더에 못 쓰면 소리 없이 진행


def play(name):
    """소리를 튼다 (기다리지 않음). 소리를 못 내는 환경이면 조용히 넘어간다."""
    if winsound is None or not config.SOUND or config.EFFECT_DELAY <= 0 or name not in SOUNDS:
        return
    try:
        winsound.PlaySound(str(_file(name)), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
    except (RuntimeError, OSError):
        pass  # 스피커가 없는 컴퓨터 등


if __name__ == "__main__":
    # 단독 실행: python -m ui.sound  (모든 효과음을 차례로 들려준다)
    import time

    for sound_name, parts in SOUNDS.items():
        print(sound_name)
        play(sound_name)
        time.sleep(sum(ms for *_, ms in parts) / 1000 + 0.4)
