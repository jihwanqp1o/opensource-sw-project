"""주문과 몬스터 행동마다 고유한 연출 프레임을 만든다. 화면을 직접 그리지 않고 프레임 목록만 돌려준다.

프레임 하나는 SPELL 칸(최대 6줄)에 보일 글과 색, 그리고 몬스터 그림을 잠깐 바꿀 때의 그림과 색이다.
main.py가 프레임을 차례로 screen.render(..., banner=, banner_style=, art_style=, ...)로 그린다.
결과(데미지, 크리티컬, 부활 등)는 battle.engine이 돌려준 기록 문장에서 읽기만 하고 계산하지 않는다.
"""
from dataclasses import dataclass
import random
import re
from typing import Optional

from ascii_art.monster import MonsterArt
from ascii_art.spell_text import spell_banner

HEIGHT = 6  # SPELL 칸 줄 수 (ui.screen.SPELL_LINES와 같다)

# 주문별 색. 기본 화면은 초록 터미널 톤이고, 주문 연출만 저마다의 색을 쓴다.
SPELL_COLORS = {
    "fireball": "orange1",
    "lightning": "bright_yellow",
    "shield": "bright_cyan",
    "heal": "spring_green1",
    "ice": "cyan",
    "meteor": "red1",
    "focus": "bright_blue",
    "drain": "magenta",
}


@dataclass
class Frame:
    banner: str                       # SPELL 칸에 보일 글 (여러 줄)
    style: str                        # banner 색
    art: Optional[str] = None         # 몬스터 그림을 바꿀 때 (None이면 원래 그림)
    art_style: Optional[str] = None   # 몬스터 그림 색 (None이면 기본)
    hit: bool = False                 # 몬스터 칸을 피격 상태(빨간 테두리)로
    player_hit: bool = False          # 플레이어 상태 칸을 피격 상태로
    hold: float = 1.0                 # 이 프레임을 보여 줄 시간 배율
    popup: Optional[str] = None       # 몬스터 그림 위에 띄울 큰 글씨 (데미지 숫자 등)
    popup_style: Optional[str] = None
    shown: Optional[dict] = None      # 이 프레임에서 잠깐 다르게 보여 줄 값 (체력 게이지가 줄어드는 연출, 예: {"monster_hp": 20})


# ---------- 그리기 도구 ----------

class _Canvas:
    """폭 width, 높이 HEIGHT의 글자 판. 판 밖으로 나간 글자는 버린다."""

    def __init__(self, width):
        self.width = width
        self.rows = [[" "] * width for _ in range(HEIGHT)]

    def put(self, x, y, text):
        if not 0 <= y < HEIGHT:
            return self
        for i, ch in enumerate(text):
            if 0 <= x + i < self.width and ch != "\0":
                self.rows[y][x + i] = ch
        return self

    def block(self, x, y, lines):
        for dy, line in enumerate(lines):
            self.put(x, y + dy, line)
        return self

    def center(self, y, text):
        return self.put((self.width - len(text)) // 2, y, text)

    def __str__(self):
        return "\n".join("".join(row) for row in self.rows)


def _keep_colors(art, text, colors=None):
    """바꾼 그림 text에 원래 그림의 글자별 색(MonsterArt.colors)을 붙인다. 글자 자리가 그대로면 colors 생략."""
    original = getattr(art, "colors", None)
    if original is None:
        return text
    return MonsterArt(text, original if colors is None else colors)


def _scatter(art, rng, ratio, chars):
    """그림의 글자 일부(ratio)를 chars 중 하나로 바꾼다 (불꽃, 서리, 잡음 등)."""
    return _keep_colors(art, "".join(rng.choice(chars) if ch not in " \n" and rng.random() < ratio else ch
                                     for ch in art))


def _shift_line(line, colors, dx):
    """한 줄을 dx칸 옆으로 민다. 빈 줄은 그대로 둔다 (공백 줄이 되면 화면 정리에서 지워지지 않아 높이가 바뀐다)."""
    if dx >= 0:
        return (" " * dx + line if line else line), ([None] * dx + colors if line else colors)
    return line[-dx:], colors[-dx:]


def _shift(art, dx):
    """그림을 dx칸 옆으로 민다 (흔들림, 돌진)."""
    original = getattr(art, "colors", None) or []
    lines, colors = [], []
    for i, line in enumerate(art.split("\n")):
        line, row = _shift_line(line, original[i] if i < len(original) else [], dx)
        lines.append(line)
        colors.append(row)
    return _keep_colors(art, "\n".join(lines), colors)


def _fade_rows(art, visible):
    """아래에서부터 visible 비율만큼만 그림을 보여 준다 (되살아남)."""
    lines = art.split("\n")
    keep = round(len(lines) * visible)
    return _keep_colors(art, "\n".join(line if i >= len(lines) - keep else " " * len(line)
                                       for i, line in enumerate(lines)))


GLITCH_CHARS = "0123456789ABCDEF$!?<>/"


def glitch(art, rng, amount=0.3):
    """오류 생물이 깨지는 모양: 줄 일부가 옆으로 어긋나고(amount 비율), 글자 일부가 16진수 쓰레기로 바뀐다.
    맞았을 때와 드래곤이 폭주할 때 잠깐 보여 준다."""
    original = getattr(art, "colors", None) or []
    lines, colors = [], []
    for i, line in enumerate(art.split("\n")):
        row = original[i] if i < len(original) else []
        if line.strip() and rng.random() < amount:
            line, row = _shift_line(line, row, rng.choice((-3, -2, 2, 3, 4)))
        line = "".join(rng.choice(GLITCH_CHARS) if ch != " " and rng.random() < amount / 3 else ch for ch in line)
        lines.append(line)
        colors.append(row)
    return _keep_colors(art, "\n".join(lines), colors)


def _title(key, color, hold=5.0, art_style=None, hit=False):
    """연출의 마지막: 주문 이름 큰 글씨."""
    return Frame(spell_banner(key.upper()), f"bold {color}", art_style=art_style, hit=hit, hold=hold)


# ---------- 주문별 연출 ----------

def _fireball(art, width, rng):
    color = SPELL_COLORS["fireball"]
    ball = ("  .~~.", "~(@@@)>", "  '~~'")
    frames = []
    end = width - 10
    for step in range(7):
        x = end * step // 6
        canvas = _Canvas(width)
        for tx in range(0, x, 3):  # 지나간 자리에 불씨
            canvas.put(tx + rng.randint(0, 2), rng.choice((1, 2, 3)), rng.choice(".,'`"))
        canvas.block(x, 1, ball)
        frames.append(Frame(str(canvas), f"bold {color}", hold=0.6))
    # \ 는 한국어 콘솔에서 ₩로 보여서 쓰지 않는다
    booms = (("*  |  *", "-- * --", "*  |  *"),
             ("*  *  |  *  *", "--- BOOM! ---", "*  *  |  *  *"),
             (".  *  '  .  *", "*  ' ~ ~ '  *", "'  .  *  '  ."))
    for i, boom in enumerate(booms):
        canvas = _Canvas(width)
        for dy, line in enumerate(boom):
            canvas.center(1 + dy, line)
        frames.append(Frame(str(canvas), f"bold {('yellow1', color, 'red1')[i]}",
                            art=_scatter(art, rng, (0.25, 0.5, 0.2)[i], "^*%#"),
                            art_style=f"bold {('yellow1', color, 'red1')[i]}", hit=True, hold=0.8))
    frames.append(_title("fireball", color, hit=True))
    return frames


def _bolt(width, rng, column):
    canvas = _Canvas(width)
    x = column
    for y in range(HEIGHT):
        step = rng.choice((-1, 1))
        canvas.put(x, y, "/" if step < 0 else "|")  # \ 는 한국어 콘솔에서 ₩로 보인다
        if rng.random() < 0.35:  # 갈래
            canvas.put(x + step * 2, y, "|" if step < 0 else "/")
        x += step
    return canvas


def _lightning(art, width, rng, critical):
    color = SPELL_COLORS["lightning"]
    sky = _Canvas(width)
    for _ in range(width // 6):
        sky.put(rng.randrange(width), rng.randrange(2), rng.choice(".'`"))
    frames = [Frame(str(sky), "dim white", art_style="dim", hold=1.0)]
    for flash in range(3 if critical else 2):
        bolts = _Canvas(width)
        for column in (width // 3, width // 2, 2 * width // 3)[: 1 + flash]:
            for y, row in enumerate(_bolt(width, rng, column + rng.randint(-4, 4)).rows):
                for x, ch in enumerate(row):
                    if ch != " ":
                        bolts.put(x, y, ch)
        frames.append(Frame(str(bolts), f"bold {color}", art_style="black on bright_yellow",
                            hit=True, hold=0.5))
        frames.append(Frame(str(sky), "dim white", art=_scatter(art, rng, 0.15, "~*"),
                            art_style=f"bold {color}", hit=True, hold=0.4))
    if critical:
        frames.append(Frame(spell_banner("CRITICAL!"), "black on bright_yellow",
                            art_style="black on white", hit=True, hold=4))
    frames.append(_title("lightning", color, hit=True))
    return frames


def _shield(art, width, rng):
    color = SPELL_COLORS["shield"]
    frames = []
    wall_width = min(width - 4, 44)
    for built in range(1, HEIGHT + 1):  # 아래부터 벽돌을 쌓는다
        canvas = _Canvas(width)
        for row in range(HEIGHT - built, HEIGHT):
            offset = 2 if row % 2 else 0
            canvas.center(row, ("[##]" * (wall_width // 4 + 1))[offset: offset + wall_width])
        frames.append(Frame(str(canvas), f"bold {color}", hold=0.45))
    canvas = _Canvas(width)
    for row in range(HEIGHT):
        canvas.center(row, ("[##]" * (wall_width // 4 + 1))[(2 if row % 2 else 0):][:wall_width])
    canvas.center(2, "  FIREWALL  ").center(3, "   ONLINE   ")
    frames.append(Frame(str(canvas), f"black on {color}", hold=3))
    frames.append(_title("shield", color))
    return frames


def _heal(art, width, rng):
    color = SPELL_COLORS["heal"]
    particles = []
    frames = []
    for step in range(8):
        particles = [(x, y - 1) for x, y in particles if y > 0]
        particles += [(rng.randrange(2, width - 2), HEIGHT - 2) for _ in range(width // 12)]
        canvas = _Canvas(width)
        for x, y in particles:
            canvas.put(x, y, rng.choice("+*+."))
        filled = (step + 1) * 20 // 8
        canvas.center(HEIGHT - 1, f" restoring [{'#' * filled}{'.' * (20 - filled)}] {(step + 1) * 100 // 8:3}% ")
        frames.append(Frame(str(canvas), f"bold {color}", hold=0.5))
    frames.append(_title("heal", color))
    return frames


def _ice(art, width, rng):
    color = SPELL_COLORS["ice"]
    frames = []
    for step in range(1, 7):  # 왼쪽부터 서리가 번진다
        canvas = _Canvas(width)
        for x in range(width * step // 6):
            for y in range(HEIGHT):
                if rng.random() < 0.18:
                    canvas.put(x, y, rng.choice("*+.'"))
        frames.append(Frame(str(canvas), f"bold {color}", art=_scatter(art, rng, step / 12, "*#"),
                            art_style=f"bold {color}" if step > 3 else None, hold=0.5))
    frames.append(Frame(spell_banner("FROZEN"), f"black on {color}",
                        art_style="bold bright_white on dark_cyan", hit=True, hold=4))
    frames.append(_title("ice", color, art_style=f"bold {color}"))
    return frames


def _meteor(art, width, rng):
    color = SPELL_COLORS["meteor"]
    rock = (" .--.", "(@@@@)", " '--'")
    frames = []
    for step in range(6):  # 오른쪽 위에서 가운데 아래로 떨어진다
        x = width - 10 - (width // 2 - 8) * step // 5
        y = step * 3 // 5 - 1
        canvas = _Canvas(width)
        for t in range(1, 6):  # 꼬리
            canvas.put(x + 5 + t * 2, y - t + 1, "//")
        canvas.block(x, y, rock)
        frames.append(Frame(str(canvas), f"bold {color}", hold=0.5))
    for i, dx in enumerate((4, -4, 3, -2, 1)):  # 충돌과 화면 흔들림
        canvas = _Canvas(width)
        for _ in range(width // 3):
            canvas.put(rng.randrange(width), rng.randrange(HEIGHT), rng.choice(".*'#"))
        canvas.center(2, " K A - B O O M ")
        frames.append(Frame(str(canvas), f"bold {('white', color, 'yellow1', color, 'red3')[i]}",
                            art=_shift(_scatter(art, rng, 0.3, "#%@"), dx + 4),
                            art_style=f"bold {('white', color, 'yellow1', color, 'red3')[i]}",
                            hit=True, hold=0.4))
    frames.append(_title("meteor", color, hit=True))
    return frames


def _focus(art, width, rng):
    color = SPELL_COLORS["focus"]
    frames = []
    for step in range(7):  # 양쪽에서 메모리 조각이 가운데로 모인다
        canvas = _Canvas(width)
        reach = (width // 2 - 8) * step // 6
        for y in (1, 3):
            canvas.put(reach, y, ">>>").put(width - 3 - reach, y, "<<<")
        filled = step * 10 // 6
        canvas.center(2, f"MEM [{'=' * filled}{' ' * (10 - filled)}]")
        canvas.center(HEIGHT - 1, "flushing cache...")
        frames.append(Frame(str(canvas), f"bold {color}", hold=0.5))
    frames.append(_title("focus", color))
    return frames


def _drain(art, width, rng):
    color = SPELL_COLORS["drain"]
    frames = []
    for step in range(8):  # 몬스터(오른쪽)에서 플레이어(왼쪽)로 리소스가 흘러온다
        canvas = _Canvas(width)
        canvas.put(1, 2, "<< PLAYER").put(width - 11, 2, "MONSTER >>")
        for i in range(10):
            x = width - 12 - ((step * 6 + i * 7) % (width - 22))
            y = 1 + round(1.5 + 1.5 * (((x // 4) % 4) - 1.5) / 1.5)
            canvas.put(x, y, "o" if i % 2 else "*")
        frames.append(Frame(str(canvas), f"bold {color}", art_style=f"bold {color}" if step % 2 else None,
                            hit=step % 2 == 1, hold=0.45))
    frames.append(_title("drain", color, hit=True))
    return frames


def _failed(key, width, rng):
    """마나 부족·설치 안 됨: 주문 이름이 깨지며 꺼진다."""
    name = spell_banner(key.upper())
    frames = [Frame(_scatter(name, rng, ratio, "#%@&?!"), "bold bright_red", hold=0.5)
              for ratio in (0.1, 0.35, 0.7)]
    frames.append(Frame(spell_banner("ERROR"), "bold bright_red", hit=False, hold=4))
    return frames


def _no_signal(width, rng):
    """인식 실패: 잡음 화면."""
    frames = []
    for _ in range(4):
        canvas = _Canvas(width)
        for y in range(HEIGHT):
            for x in range(width):
                if rng.random() < 0.25:
                    canvas.put(x, y, rng.choice(".:'`"))
        canvas.center(2, "  NO SIGNAL  ").center(3, "  ? ? ?  ")
        frames.append(Frame(str(canvas), "dim white", hold=0.5))
    return frames


def _revive(art, width):
    """좀비 프로세스가 아래에서부터 다시 일어난다."""
    frames = [Frame(spell_banner("kill -9"), "bold bright_red", art=_fade_rows(art, 0), hold=4)]
    for visible in (0.25, 0.5, 0.75, 1.0):
        canvas = _Canvas(width).center(2, "[WARN] process respawning...")
        frames.append(Frame(str(canvas), "bold yellow", art=_fade_rows(art, visible),
                            art_style="bold yellow", hold=0.5))
    frames.append(Frame(spell_banner("RESPAWN"), "bold yellow", art_style="bold yellow", hold=4))
    return frames


_SPELL_EFFECTS = {
    "fireball": _fireball,
    "shield": _shield,
    "heal": _heal,
    "ice": _ice,
    "meteor": _meteor,
    "focus": _focus,
    "drain": _drain,
}


def spell_frames(spell_key, log, art, width, seed=None):
    """플레이어 차례의 연출. spell_key가 None이면 인식 실패, log는 battle.engine.player_turn이 돌려준 문장."""
    rng = random.Random(seed)
    if spell_key is None:
        return _no_signal(width, rng)
    if log.startswith("[FAIL]"):
        return _failed(spell_key, width, rng)
    if spell_key == "lightning":
        frames = _lightning(art, width, rng, critical="크리티컬" in log)
    else:
        frames = _SPELL_EFFECTS[spell_key](art, width, rng)
    for f in frames:
        if f.hit and f.art is None:  # 맞는 순간에는 몬스터 그림이 깨진다 (오류 생물)
            f.art = glitch(art, rng)
    if "되살아났다" in log:
        frames += _revive(art, width)
    return frames


def monster_frames(log, art, width, seed=None):
    """몬스터 차례의 연출. log는 battle.engine.monster_turn이 돌려준 문장."""
    rng = random.Random(seed)
    damage = re.search(r"(\d+) 데미지", log)
    damage = int(damage.group(1)) if damage else 0
    frames = []
    if "메모리 누수" in log:  # 슬라임이 체력을 되찾는다
        leak = re.search(r"체력 \+(\d+)", log)
        canvas = _Canvas(width).center(2, f"memory leak  +{leak.group(1) if leak else ''} HP")
        frames.append(Frame(str(canvas), "bold bright_green", art_style="bold bright_green", hold=0.8))
    if "일시정지" in log:
        frames.append(Frame(spell_banner("FROZEN"), f"bold {SPELL_COLORS['ice']}",
                            art_style="bold bright_white on dark_cyan", hold=5))
        return frames

    raging = "폭주" in log
    blocked = "막았다" in log
    missed = "빗나갔다" in log
    stop = width // 2 + 4 if blocked else width  # 방화벽 위치 (막히면 여기서 멈춘다)
    for step in range(4):  # 세 줄 할퀴기가 위에서 아래로 그어진다
        canvas = _Canvas(width)
        reveal = min(HEIGHT, (step + 1) * HEIGHT // 3)
        for claw in range(3):
            x0 = width // 2 - 8 + claw * 5 + (6 if missed else 0)
            for y in range(reveal):
                # 오른쪽 위에서 왼쪽 아래로 긋는다 (\ 는 한국어 콘솔에서 ₩로 보여 / 만 쓴다). 빗나가면 옆으로 크게 휜다
                x = x0 + (HEIGHT - 1 - y) * (3 if missed else 1)
                if x < stop:
                    canvas.put(x, y, "//")
        if raging:
            canvas.put(1, 0, "!! KERNEL PANIC !!").put(width - 19, 0, "!! KERNEL PANIC !!")
        if blocked:
            for y in range(HEIGHT):
                canvas.put(stop, y, "|#|")
            if step >= 2:
                for _ in range(4):
                    canvas.put(stop - rng.randint(1, 4), rng.randrange(HEIGHT), "*")
        moved = _shift(art, step % 2 * 2)
        frames.append(Frame(str(canvas), "bold bright_red", art=glitch(moved, rng, 0.5) if raging else moved,
                            art_style="bold bright_red" if raging else None, hold=0.45))

    if blocked:
        frames.append(Frame(spell_banner("BLOCKED"), f"black on {SPELL_COLORS['shield']}", hold=5))
    elif missed:
        frames.append(Frame(spell_banner("MISS"), "bold yellow", art=_shift(art, 6), hold=5))
    else:
        frames.append(Frame(spell_banner(f"-{damage} HP"), "bold bright_red", player_hit=True, hold=1))
        frames.append(Frame(spell_banner(f"-{damage} HP"), "bold white on red", player_hit=True, hold=1))
        frames.append(Frame(spell_banner(f"-{damage} HP"), "bold bright_red", player_hit=True, hold=2))
    return frames


# ---------- 턴 진행 안내 (누가 무엇을 했고 결과가 어떻게 됐는지) ----------
# 연출은 화려하지만 순식간에 지나가 무슨 일이 일어났는지 알기 어려워서, 주문 앞뒤에 카드를 끼워 넣는다.
# 1) cast_frames: 음성 입력 → 주문 인식 → MP 사용 (어떻게 작동하는지)
# 2) spell_frames: 주문 연출
# 3) result_frames: 체력 게이지가 줄어들고 데미지 숫자가 몬스터 위에 뜬다 (결과)
# 4) enemy_frames → monster_frames → result_frames: 몬스터 차례도 같은 순서

SOURCE_LABELS = {"voice": "음성 입력", "keyboard": "키보드 입력", "auto": "자동 시연 음성"}


def _strip_tag(log):
    """'[ OK ] fireball 실행: ...'에서 앞의 태그를 뗀다."""
    return re.sub(r"^\[[^\]]*\]\s*", "", log)


def cast_frames(spell_key, log, source, spells, before, after, width):
    """플레이어 차례 시작 카드. 단계가 하나씩 켜진다: [1] 입력 → [2] 주문 인식 → [3] MP 사용.
    spells: battle.spells.SPELLS, before/after: 주문 전후 값 {"player_mp": ..}, source: "voice"/"keyboard"/"auto"."""
    failed = spell_key is None or log.startswith("[FAIL]")
    spell = spells.get(spell_key) if spell_key else None
    heard = f'"{spell_key}"' if spell_key else '"???"'
    steps = [f"[1] {SOURCE_LABELS.get(source, '입력')} {heard}"]
    if spell_key is None:
        steps.append("[2] 인식 실패")
        steps.append("[3] 턴이 넘어감")
    elif failed:
        steps.append(f"[2] 주문 인식: {spell.display}")
        steps.append("[3] 실행 실패")
    else:
        steps.append(f"[2] 주문 인식: {spell.display}")
        steps.append(f"[3] MP {spell.mana_cost} 사용 ({before['player_mp']} -> {after['player_mp']})")
    if spell_key is None:
        effect = "주문을 알아듣지 못했다. 또렷하게 한 단어로 외쳐 보세요"
    elif failed:
        effect = _strip_tag(log)
    else:
        effect = "효과: " + spell.desc.split(": ", 1)[-1]

    color = "bright_red" if failed else SPELL_COLORS.get(spell_key, "bright_green")
    frames = []
    for shown_steps in range(1, len(steps) + 2):
        lines = ["[ YOUR TURN ]  마법사의 차례", ""]
        lines.append("   ->   ".join(steps[:shown_steps]))
        lines.append("")
        lines.append(effect if shown_steps > len(steps) else "")
        frames.append(Frame("\n".join(lines), f"bold {color}", hold=3 if shown_steps <= len(steps) else 6))
    return frames


def enemy_frames(monster_name):
    """몬스터 차례 시작 카드."""
    text = f"[ ENEMY TURN ]  {monster_name}의 차례\n\n{monster_name}이(가) 움직인다!"
    return [Frame(text, "bold bright_red", art_style="bold bright_red", hold=5)]


def result_frames(log, monster_name, before, after):
    """결과 카드: 바뀐 값(체력, 마나)을 before에서 after로 조금씩 움직이고, 몬스터가 맞으면 그림 위에 데미지 숫자를 띄운다.
    before/after: {"monster_hp", "player_hp", "player_mp"} (main.py가 턴 전후 state에서 읽어 준다)."""
    names = {"monster_hp": f"{monster_name} HP", "player_hp": "마법사 HP", "player_mp": "마법사 MP"}
    changes = [f"{names[k]}  {before[k]} -> {after[k]}" for k in names if before[k] != after[k]]
    narration = _strip_tag(log)
    text = f"\n{narration}\n\n" + "      ".join(changes)
    style = "bold bright_red" if log.startswith(("[FAIL]", "[WARN]")) else "bold bright_white"

    monster_delta = after["monster_hp"] - before["monster_hp"]
    popup = f"{monster_delta:+d}" if monster_delta else None
    popup_style = "bold bright_green" if monster_delta > 0 else "bold bright_yellow"
    player_hit = after["player_hp"] < before["player_hp"]
    steps = 6
    frames = []
    for step in range(1, steps + 1):
        shown = {k: round(before[k] + (after[k] - before[k]) * step / steps) for k in names}
        frames.append(Frame(text, style, popup=popup, popup_style=popup_style, shown=shown,
                            hit=monster_delta < 0, player_hit=player_hit, hold=0.7))
    frames.append(Frame(text, style, popup=popup, popup_style=popup_style, hold=7))
    return frames


if __name__ == "__main__":
    # 단독 실행: python -m ui.effects  (연출마다 프레임 수와 마지막 프레임을 출력)
    from rich.console import Console
    from rich.text import Text

    console = Console()
    test_art = "    .---.\n   ( o o )\n  /  ~  \\\n  \\_____/"
    cases = [(key, f"[ OK ] {key} 실행: 25 데미지") for key in SPELL_COLORS]
    cases += [("lightning", "[ OK ] lightning 크리티컬! 과전압으로 50 데미지"),
              ("fireball", "[ OK ] fireball 실행: 25 데미지 / [WARN] kill 실패: 좀비 프로세스가 되살아났다"),
              ("meteor", "[FAIL] 마나가 부족하다"), (None, "[FAIL] 명령을 인식하지 못했습니다")]
    for key, log in cases:
        frames = spell_frames(key, log, test_art, 80, seed=1)
        console.print(f"[bold]{key} ({len(frames)} 프레임)[/] {log}")
        console.print(Text(frames[len(frames) // 2].banner, style=frames[len(frames) // 2].style))
    for log in ("[WARN] 버그 고블린의 기본 공격: 15 데미지", "[ OK ] 방화벽이 슬라임의 강화 공격을 막았다 (0 데미지)",
                "[ OK ] 버그 발생: 버그 고블린의 기본 공격이 엉뚱한 곳으로 빗나갔다 (0 데미지)",
                "[ OK ] 프로세스 일시정지: 좀비의 공격이 멈췄다 (0 데미지)",
                "[WARN] 커널 패닉 드래곤의 폭주 공격: 25 데미지"):
        frames = monster_frames(log, test_art, 80, seed=1)
        console.print(f"[bold]monster ({len(frames)} 프레임)[/] {log}")
        sample = frames[min(1, len(frames) - 1)]
        console.print(Text(sample.banner, style=sample.style))
    console.print("[ OK ] 모든 연출 프레임 생성 정상")
