"""게임 시작점. 각 모듈을 연결만 한다. (연결 규칙: docs/INTERFACES.md)

실행: python main.py         플레이 모드 (시연용: 오프닝 → 타이틀 → 전투 → 결과, 마이크)
      python main.py --demo  플레이 모드 + 빠른 모드 (몬스터 체력을 줄여 2분 안팎에 끝남)
      python main.py --test  테스트 모드 (개발용: 바로 전투, 키보드, 화면 위에 TEST MODE)
      python main.py --auto  자동 시연 (마이크 없이 컴퓨터가 혼자 한 판을 플레이, 발표 백업용)
      python main.py --gallery  도감 (주문 8개의 연출과 몬스터 4마리의 특징 행동을 하나씩 또는 전부 보기)
"""
import argparse
import copy
import os
import sys
import time
from collections import Counter

from rich.control import Control

# 영어 Windows(cp1252) 등에서도 한글 출력이 멈추지 않게 항상 UTF-8로 내보낸다
for _stream in (sys.stdout, sys.stderr):
    _stream.reconfigure(encoding="utf-8", errors="replace")


def enable_ansi():
    """Windows 콘솔이 색 코드(ANSI)를 해석하게 켠다.
    exe를 더블클릭해 열린 기본 콘솔 창은 이 설정이 꺼져 있어, 색과 게이지 대신 [1m 같은 글자가 그대로 찍힌다."""
    if os.name != "nt":
        return
    import ctypes

    kernel32 = ctypes.windll.kernel32
    handle = kernel32.GetStdHandle(-11)  # -11 = 표준 출력
    mode = ctypes.c_uint32()
    if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):  # 파일·파이프로 보낼 때는 콘솔이 아니라 건너뛴다
        kernel32.SetConsoleMode(handle, mode.value | 0x0004)  # 0x0004 = ENABLE_VIRTUAL_TERMINAL_PROCESSING


enable_ansi()

import config
from ascii_art.intro import boot_lines, ending_lines
from ascii_art.monster import image_to_ascii
from ascii_art.spell_text import spell_banner
from battle.engine import (STAGES, advance_stage, apply_upgrade, get_reward_cards, level_up, monster_turn,
                           new_battle, player_turn, winner)
from battle.spells import SPELLS
from ui import effects, menu, screen, sound
from voice.autopilot import AutoPilot
from voice.recognizer import MENU, KeyboardListener, VoiceListener


class QuitGame(Exception):
    """전투 중 메뉴에서 Q(게임 종료)를 골랐을 때. main()이 받아 조용히 끝낸다."""


def show_listening(heard, remaining, level=0.0):
    """마이크로 듣는 동안 화면 맨 아래 한 줄에 남은 시간, 소리 크기 막대, 들린 말을 보여 준다.
    막대가 움직이면 마이크에 목소리가 들어가고 있다는 뜻이다."""
    left = f"{remaining:4.1f}초" if remaining is not None else ""
    filled = round(level * 10)
    bar = "#" * filled + "." * (10 - filled)
    print(f"\r  [마이크] 듣는 중... {left} | 소리 [{bar}] | {heard}".ljust(80), end="", flush=True)


def show_autopilot(spoken, _remaining):
    """자동 시연 중 화면 맨 아래 줄: 컴퓨터가 지금 '말하는' 주문."""
    print(f"\r  [AUTO] 자동 시연 | 외치는 중: {spoken}".ljust(70), end="", flush=True)


def make_listener(input_mode):
    """입력 방식에 맞는 listener. 마이크나 음성 모델이 없으면 멈추지 않고 키보드 입력으로 바꾼다."""
    if input_mode == "auto":
        return AutoPilot(SPELLS, on_status=show_autopilot,
                         speak_delay=0.08 if config.EFFECT_DELAY > 0 else 0)
    if input_mode == "keyboard":
        return KeyboardListener(SPELLS)
    try:
        listener = VoiceListener(config.VOSK_MODEL_PATH, SPELLS,
                                 min_confidence=config.VOICE_MIN_CONFIDENCE,
                                 reject_unknown=config.VOICE_REJECT_UNKNOWN,
                                 device=config.MIC_DEVICE,
                                 timeout=config.VOICE_TIMEOUT,
                                 on_status=lambda heard, left: show_listening(heard, left, listener.level))
        return listener
    except Exception as error:  # 모델 폴더 없음, 마이크 없음 등 (발표장에서 꺼지지 않게)
        screen.console.print(f"[bold yellow][WARN] 음성 입력을 시작하지 못했습니다: {error}[/]")
        screen.console.print("[yellow]  - 모델: README의 '4. Vosk 모델 내려받기' 또는 환경 변수 VOSK_MODEL_PATH[/]")
        screen.console.print("[yellow]  - 마이크: python -m voice.recognizer --devices 로 번호 확인 후 MIC_DEVICE[/]")
        screen.console.print("[bold]키보드 입력으로 계속합니다. (마이크 없이 보여 주려면 python main.py --auto)[/]")
        input("Enter를 누르면 시작합니다> ")
        return KeyboardListener(SPELLS)


def stage_target(stage):
    """다음 목적지 안내 문구 (예: "/tmp | 버그 고블린 (STAGE 2/4)")."""
    return f"{screen.room_path(stage)} | {STAGES[stage][0]} (STAGE {stage}/{len(STAGES)})"


def run_level_up(listener, state, pilot=None):
    """중간 스테이지를 깨면 LEVEL UP 화면: 자동 보상(최대치 증가, 회복)을 보여 주고 보상 카드 하나를 듣고 적용한다.
    카드는 "one / two / three"를 외치거나 1/2/3을 입력해 고른다. 기록 문장 목록을 돌려준다."""
    before = {key: getattr(state, key) for key in ("player_max_hp", "player_hp", "player_max_mp", "player_mp")}
    logs = [level_up(state)]
    cards = get_reward_cards(state)
    choices = {}
    for index, (value, _, _) in enumerate(cards):
        choices[menu.CARD_WORDS[index]] = value
        choices[str(index + 1)] = value

    def page(selected=None):
        return menu.level_up_screen(state, before, cards, len(STAGES), stage_target(state.stage + 1), selected)

    value = None
    sound.play("levelup")
    while value is None:  # 못 알아들으면 다시 듣는다
        screen.console.clear()
        screen.console.print(page())
        if pilot:
            time.sleep(config.EFFECT_DELAY * 2)  # 자동 시연: 보는 사람이 화면을 읽을 시간
        value = listener.listen(choices)
    # 고른 카드를 잠깐 강조해서 무엇을 골랐는지 보여 준다
    screen.console.clear()
    screen.console.print(page(selected=[v for v, _, _ in cards].index(value)))
    sound.play("select")
    time.sleep(config.EFFECT_DELAY * 1.5)
    logs.append(apply_upgrade(state, value))
    return logs


def maximize_window():
    """Windows 콘솔 창을 최대화하고 제목을 바꾼다. 게임 화면이 40줄 정도라 기본 크기 창에서는 잘린다."""
    if os.name != "nt" or not sys.stdout.isatty():
        return
    import ctypes

    ctypes.windll.kernel32.SetConsoleTitleW("VOICE SHELL")
    hwnd = ctypes.windll.kernel32.GetConsoleWindow()
    if hwnd:
        ctypes.windll.user32.ShowWindow(hwnd, 3)  # 3 = 최대화
        time.sleep(0.3)  # 창 크기가 바뀐 뒤에 화면 크기를 다시 읽게 기다린다


def play_intro(lines=None):
    """부팅 오프닝(또는 받은 엔딩 로그)을 한 줄씩 보여 준다. 아무 키나 누르면 건너뛴다.
    자동 입력(파이프)일 때나 연출을 끈 때(EFFECT_DELAY 0)는 건너뛴다."""
    if not sys.stdin.isatty() or config.EFFECT_DELAY <= 0:
        return
    try:
        import msvcrt  # Windows에서 키 눌림 확인
    except ImportError:
        msvcrt = None

    screen.console.clear()
    screen.console.print("")
    for line, delay in lines or boot_lines():
        screen.console.print(line)
        # 로그 줄마다 짧은 소리: 실패는 경고음, 성공은 확인음
        if "[FAIL]" in line:
            sound.play("error")
        elif "[ OK ]" in line:
            sound.play("ok")
        end = time.monotonic() + delay
        while time.monotonic() < end:
            if msvcrt and msvcrt.kbhit():
                msvcrt.getwch()  # 누른 키는 버린다
                return
            time.sleep(0.05)


def fit_monster_art(path, budget=None, max_width=None):
    """몬스터 그림을 적 칸 높이(budget 줄)에 꽉 차게 만든다. 창이 크면 크게, 작으면 작게 (MONSTER_ART_WIDTH 폭이 기준).
    max_width를 주지 않으면 전투 화면에서 TARGET 칸을 뺀 폭까지만 쓴다."""
    base = config.MONSTER_ART_WIDTH
    budget = budget or screen.monster_art_lines()
    max_width = max_width or screen.monster_art_cols()

    def height(art):
        return len(art.strip("\n").splitlines()) or 1

    width = int(base * budget / height(image_to_ascii(path, base)))
    width = max(10, min(width, max_width, 110))
    art = image_to_ascii(path, width)
    while width > 10 and height(art) > budget:  # 반올림으로 한 줄 넘치면 조금씩 줄인다
        width -= 2
        art = image_to_ascii(path, width)
    return art


def load_monster_arts(budget=None, max_width=None):
    """스테이지별 몬스터 아스키 그림을 미리 만들어 둔다. 그림 파일이 없는 스테이지는 기본 그림을 쓴다."""
    default = fit_monster_art(config.MONSTER_IMAGE, budget, max_width)
    arts = {}
    for stage in STAGES:
        path = config.MONSTER_IMAGE_DIR / config.STAGE_MONSTER_IMAGES.get(stage, "")
        arts[stage] = fit_monster_art(str(path), budget, max_width) if path.is_file() else default
    return arts


def intro_art_lines():
    """스테이지 소개 카드에 넣을 그림 줄 수 (큰 글씨·안내 줄·테두리를 뺀 나머지)"""
    return max(4, min(16, screen.console.height - 22))


def show_stage_intro(stage, intro_arts):
    """스테이지 시작 카드를 잠깐 보여 준다. EFFECT_DELAY가 0이면(CI) 건너뛴다."""
    if config.EFFECT_DELAY <= 0:
        return
    screen.console.clear()
    screen.console.print(menu.stage_intro_screen(stage, intro_arts.get(stage, "")))
    sound.play("boss" if stage == len(STAGES) else "stage")
    time.sleep(config.EFFECT_DELAY * 2.5)


def show_title_reveal():
    """타이틀 큰 글씨가 왼쪽부터 써지는 등장 연출"""
    if config.EFFECT_DELAY <= 0:
        return
    sound.play("boot")
    for step in range(1, 13):
        if step == 1:
            screen.console.clear()
        else:
            screen.console.control(Control.home())  # 지우지 않고 덮어써서 깜빡임을 줄인다
        screen.console.print(menu.title_screen(reveal=step / 12))
        time.sleep(0.06)


# 결과 랭크 기준: (랭크, 최소 인식률, 최소 남은 체력 비율). 위에서부터 처음 맞는 것. 지면 C
RANKS = (("S", 0.9, 0.5), ("A", 0.75, 0.25), ("B", 0.0, 0.0))


def rank(won, recognized, missed, hp, max_hp):
    """결과 화면의 랭크. 이기면 명령 인식률과 남은 체력으로 S/A/B, 지면 C."""
    if not won:
        return "C"
    total = recognized + missed
    rate = recognized / total if total else 0
    for name, min_rate, min_hp in RANKS:
        if rate >= min_rate and hp >= max_hp * min_hp:
            return name
    return "B"


def play_frames(frames, draw):
    """연출 프레임을 차례로 그린다 (전투와 도감이 함께 씀). draw(그리기 인자..., frame=True)로 한 장씩 그린다.
    EFFECT_DELAY가 0이면(CI) 건너뛰고 False를 돌려준다."""
    if config.EFFECT_DELAY <= 0:
        return False
    step = config.EFFECT_DELAY / 6  # hold 1 = 0.2초 (기본 EFFECT_DELAY 1.2 기준)
    last = None
    for f in frames:
        # 맞는 순간에 효과음 (몬스터 피격 / 내가 맞음). 같은 장면이 이어지면 한 번만
        now = "hit" if f.hit else "damage" if f.player_hit else None
        if now and now != last:
            sound.play(now)
        last = now
        draw(banner=f.banner, banner_style=f.style, art=f.art, art_style=f.art_style,
             hit=f.hit, player_hit=f.player_hit, popup=f.popup, popup_style=f.popup_style,
             shown=f.shown, frame=True)
        time.sleep(step * f.hold)
    return True


def take_snapshot(state):
    """턴 전후로 바뀐 값을 비교해 결과 카드(effects.result_frames)에 넘긴다.
    얼음·방화벽 표시도 담아서, 연출이 끝나기 전에는 주문 전 상태로 보이게 한다."""
    return {"monster_hp": state.monster_hp, "player_hp": state.player_hp, "player_mp": state.player_mp,
            "monster_frozen": state.monster_frozen, "shield": state.shield}


def run_battle(listener, arts, input_mode, test_mode, monster_hp_rate=1.0, intro_arts=None):
    """4연전 한 판을 진행하고 (이겼는지, 결과 통계)를 돌려준다. intro_arts를 주면 스테이지마다 소개 카드를 보여 준다."""
    state = new_battle(monster_hp_rate)
    pilot = listener if isinstance(listener, AutoPilot) else None
    if pilot:
        pilot.state = state  # 자동 시연은 지금 상태를 보고 주문을 고른다
    logs = []
    stats = {"spells": Counter(), "recognized": 0, "missed": 0}
    start = time.monotonic()
    action = "입력하세요" if input_mode == "keyboard" else "외치세요"
    if input_mode == "voice" and isinstance(listener, KeyboardListener):
        action = "입력하세요 (마이크 없음)"  # make_listener가 키보드로 바꾼 경우

    def draw(art=None, frame=False, shown=None, **kwargs):
        # art: 연출 중 잠깐 바꾼 몬스터 그림, frame: 연출 프레임이면 지우지 않고 덮어쓴다 (깜빡임 줄이기)
        # shown: 이 프레임에서만 다르게 보여 줄 값 (체력 게이지가 조금씩 줄어드는 연출). 실제 state는 바꾸지 않는다
        art = art or arts[state.stage]
        view = copy.copy(state)
        for name, value in (shown or {}).items():
            setattr(view, name, value)
        if test_mode:
            # 테스트 모드는 맨 위에 TEST MODE 줄을 붙여 시연 화면과 구분한다
            if frame:
                screen.console.control(Control.home())
            else:
                screen.console.clear()
            screen.console.print(menu.test_banner(view, input_mode))
            screen.console.print(screen.render(view, art, **kwargs))
        elif frame:
            screen.show_frame(view, art, **kwargs)
        else:
            screen.show(view, art, **kwargs)

    def play(frames):
        return play_frames(frames, lambda **kwargs: draw(logs=logs, **kwargs))

    def snapshot():
        return take_snapshot(state)

    def effect_width():
        return max(20, screen.console.width - 4)  # SPELL 칸 안쪽 폭 (테두리 2 + 여백 2)

    if intro_arts is not None:
        show_stage_intro(state.stage, intro_arts)
    while winner(state) is None:
        # 1. 영창
        # 배운 주문만 안내한다 (나머지는 상점에서 배운다)
        prompt = f"STAGE {state.stage}/{len(STAGES)} | 주문을 {action}: " + " / ".join(state.known_spells)
        if input_mode == "auto":
            prompt += "\n[AUTO] 자동 시연 (Ctrl+C 종료)"
        elif input_mode == "voice" and not isinstance(listener, KeyboardListener):
            prompt += "\n(안 되면 키보드로 치고 Enter | Esc: 메뉴)"
        else:
            prompt += "\n(menu 입력: 메뉴)"
        draw(logs=logs, prompt=prompt)
        spell_key = listener.listen()
        if spell_key == MENU:
            # 전투 중 메뉴: 턴은 그대로 두고 멈춘다. 시작 화면으로 가면 이번 판은 결과 없이 끝난다
            sound.play("select")
            if pause_menu(state, arts) == "t":
                return None, stats
            continue

        # 2. 주문 발동과 피격 연출 (못 알아들으면 None → player_turn이 턴을 넘긴다)
        if spell_key and getattr(listener, "last_source", None) == "keyboard":
            logs.append("[WARN] 비상 키보드 입력")  # 세계관상 키보드는 고장 난 상태라 경고로 남긴다
        before = snapshot()
        log = player_turn(state, spell_key)
        logs.append(log)
        if spell_key is None:
            stats["missed"] += 1
        else:
            stats["recognized"] += 1
            stats["spells"][spell_key] += 1
        # 입력 → 주문 인식 → MP 사용 카드, 주문마다 고유 연출, 결과 카드 (ui.effects). 건너뛰면 큰 글씨 주문 이름만 보여 준다
        source = "auto" if pilot else getattr(listener, "last_source", "keyboard")
        after = snapshot()
        frames = effects.cast_frames(spell_key, log, source, SPELLS, before, after, effect_width())
        frames += effects.spell_frames(spell_key, log, arts[state.stage], effect_width())
        for f in frames:
            f.shown = f.shown or before  # 결과 카드 전까지 게이지는 주문 전 값 그대로
        if spell_key and not log.startswith("[FAIL]"):
            frames += effects.result_frames(log, state.monster_name, before, after)
            sound.play(sound.KIND_SOUNDS.get(SPELLS[spell_key].kind, "cast"))
        else:
            sound.play("fail")
        if not play(frames):
            if spell_key is None or log.startswith("[FAIL]"):
                draw(logs=logs)
            else:
                spell = SPELLS[spell_key]
                draw(banner=spell_banner(spell.display), logs=logs, hit=spell.kind == "attack")
            time.sleep(config.EFFECT_DELAY)
        if winner(state):
            draw(logs=logs)  # 승패 배너 (SYSTEM RESTORED / SEGMENTATION FAULT)
            time.sleep(config.EFFECT_DELAY)
            break
        if state.awaiting_upgrade:
            # 중간 스테이지를 깨면 몬스터 반격 없이 LEVEL UP 화면에서 보상을 고르고 다음 몬스터 방으로 간다
            before = screen.privilege_name(state.stage)
            logs.extend(run_level_up(listener, state, pilot))
            logs.append(f"[ OK ] cd {screen.room_path(state.stage)}")
            # 권한 상승 (docs/CONCEPT.md: 레벨업 = guest → user → admin → root). 다음 화면에 배너가 뜬다
            logs.append(f"[ OK ] PERMISSION GRANTED: {before} -> {screen.privilege_name(state.stage)}")
            if intro_arts is not None:
                show_stage_intro(state.stage, intro_arts)
            continue

        # 3. 몬스터 반격
        before = snapshot()
        name = state.monster_name
        log = monster_turn(state)
        logs.append(log)
        frames = effects.enemy_frames(name)
        frames += effects.monster_frames(log, arts[state.stage], effect_width())
        for f in frames:
            f.shown = f.shown or before
        frames += effects.result_frames(log, name, before, snapshot())
        if before["shield"] and not state.shield and state.player_hp == before["player_hp"]:
            sound.play("block")  # 방화벽이 공격을 막았다
        if not play(frames):
            draw(logs=logs)
            time.sleep(config.EFFECT_DELAY)
        if winner(state):
            draw(logs=logs)
            time.sleep(config.EFFECT_DELAY)

    stats["seconds"] = time.monotonic() - start
    stats["turns"] = stats["recognized"] + stats["missed"]  # 내가 명령한 횟수 (state.turn은 몬스터 차례에만 오른다)
    stats["stage"] = f"{state.stage}/{len(STAGES)}"
    stats["hp_left"] = f"{max(0, state.player_hp)}/{state.player_max_hp}"
    stats["rank"] = rank(winner(state) == "player", stats["recognized"], stats["missed"],
                         state.player_hp, state.player_max_hp)
    return winner(state) == "player", stats


def pause_menu(state, arts):
    """전투 중 메뉴. Enter면 None(전투 계속), T면 "t"(시작 화면으로)를 돌려주고, Q면 QuitGame을 낸다."""
    while True:
        key = show_page(menu.pause_screen(state, len(STAGES)))
        if key == "":
            return None
        if key == "h":
            show_page(menu.spell_list_screen(SPELLS))
        elif key == "g":
            if gallery_mode(arts, back="전투로 돌아가기") == "t":
                return "t"
        elif key == "t":
            return "t"
        elif key == "q":
            raise QuitGame


def show_page(renderable, pilot=None, answer="", hold=2):
    """전투 밖 화면을 보여 주고 키 입력 하나를 받는다. 자동 시연이면 hold배만큼 보여 준 뒤 answer를 고른 것으로 한다."""
    screen.console.clear()
    screen.console.print(renderable)
    if pilot:
        time.sleep(config.EFFECT_DELAY * hold)
        return answer
    return input("> ").strip().lower()


# ---------- 도감: 주문 연출과 몬스터 특징 행동을 하나씩 보여 준다 (규칙은 실제 전투 엔진 그대로) ----------

def gallery_words():
    """도감에서 몬스터를 고를 때 쓰는 영어 이름 (그림 파일 이름과 같다. 예: {1: "slime"})"""
    return {stage: os.path.splitext(config.STAGE_MONSTER_IMAGES.get(stage, ""))[0] for stage in STAGES}


def gallery_items():
    """도감 번호 순서: 주문(1~8) 다음 몬스터(9~12). [("spell", 주문) 또는 ("monster", 스테이지)]"""
    return [("spell", key) for key in SPELLS] + [("monster", stage) for stage in STAGES]


def gallery_pick(answer):
    """도감 입력 → ("spell", 주문) / ("monster", 스테이지) / None. 번호, 주문 이름, 몬스터 영어·한글 이름을 받는다."""
    answer = answer.strip().lower()
    items = gallery_items()
    if answer.isdigit() and 1 <= int(answer) <= len(items):
        return items[int(answer) - 1]
    for key, spell in SPELLS.items():
        if answer in (key, spell.display.lower(), *spell.phrases):
            return "spell", key
    for stage, word in gallery_words().items():
        if answer and (answer == word or answer in STAGES[stage][0]):
            return "monster", stage
    return None


def gallery_state(stage):
    """도감용 전투 상태: 그 스테이지 몬스터, 주문 8개를 모두 배운 마법사."""
    state = new_battle()
    while state.stage < stage:
        advance_stage(state)
    state.known_spells = list(SPELLS)
    return state


class Gallery:
    """도감 한 장면: 전투 화면에 상태를 그리고, 실제 엔진으로 주문·몬스터 턴을 돌려 전투와 같은 연출을 보여 준다."""

    def __init__(self, state, art, auto):
        self.state, self.art, self.auto = state, art, auto
        self.logs = []

    def draw(self, frame=False, shown=None, art=None, **kwargs):
        # art: 연출 중 잠깐 바꾼 몬스터 그림, shown: 이 프레임에서만 다르게 보여 줄 값 (전투의 draw와 같다)
        view = copy.copy(self.state)
        for name, value in (shown or {}).items():
            setattr(view, name, value)
        (screen.show_frame if frame else screen.show)(view, art or self.art, logs=self.logs, **kwargs)

    def pause(self, prompt, hold=1.0):
        """다음 장면 전에 잠깐 멈춘다 (화면 아래 명령 칸에 무엇을 보여 줄지 안내)."""
        self.draw(prompt=prompt)
        time.sleep(config.EFFECT_DELAY * hold)

    def cast(self, key):
        """마법사가 key 주문을 쓴다 (전투의 1~2단계와 같은 연출과 소리)."""
        before = take_snapshot(self.state)
        log = player_turn(self.state, key)
        self.logs.append(log)
        width = max(20, screen.console.width - 4)
        frames = effects.cast_frames(key, log, "auto", SPELLS, before, take_snapshot(self.state), width)
        frames += effects.spell_frames(key, log, self.art, width)
        for f in frames:
            f.shown = f.shown or before
        frames += effects.result_frames(log, self.state.monster_name, before, take_snapshot(self.state))
        sound.play(sound.KIND_SOUNDS.get(SPELLS[key].kind, "cast"))
        if not play_frames(frames, self.draw):
            self.draw()

    def enemy(self):
        """몬스터가 한 번 행동한다 (전투의 3단계와 같은 연출과 소리)."""
        before = take_snapshot(self.state)
        name = self.state.monster_name
        log = monster_turn(self.state)
        self.logs.append(log)
        frames = effects.enemy_frames(name)
        frames += effects.monster_frames(log, self.art, max(20, screen.console.width - 4))
        for f in frames:
            f.shown = f.shown or before
        frames += effects.result_frames(log, name, before, take_snapshot(self.state))
        if before["shield"] and not self.state.shield:
            sound.play("block")
        if not play_frames(frames, self.draw):
            self.draw()

    def finish(self):
        """장면 끝: 자동 재생이면 잠깐 보여 주고, 아니면 입력을 기다린다. 시작 화면으로 가려면 "t"를 돌려준다."""
        if self.auto:
            self.pause("도감 | 자동 재생 중 (Ctrl+C 종료)", hold=1.5)
            return ""
        self.draw(prompt="도감 | [Enter] 도감 목록으로 | [T] 시작 화면으로")
        return input("> ").strip().lower()


def gallery_spell(key, arts, auto=False):
    """주문 하나: 1스테이지 슬라임에게 써서 연출과 결과를 보여 준다."""
    state = gallery_state(1)
    state.player_hp = state.player_max_hp * 6 // 10  # heal·drain 회복이 보이게 체력을 조금 깎아 둔다
    if SPELLS[key].kind == "mana":
        state.player_mp = 10  # focus 마나 회복이 보이게
    scene = Gallery(state, arts[1], auto)
    spell = SPELLS[key]
    scene.logs.append(f"[ OK ] 도감: {spell.display} | MP {spell.mana_cost} | {spell.desc}")
    scene.pause(f"도감 | {spell.display} 시전 준비...")
    scene.cast(key)
    return scene.finish()


def gallery_monster(stage, arts, intro_arts, auto=False):
    """몬스터 하나: 스테이지 소개 카드 뒤에 그 몬스터의 특징 행동을 실제 엔진으로 재현한다 (menu.GALLERY_MONSTER_SHOWS)."""
    show_stage_intro(stage, intro_arts)
    state = gallery_state(stage)
    scene = Gallery(state, arts[stage], auto)
    scene.logs.append(f"[ OK ] 도감: {state.monster_name} | {screen.TRAIT_HINTS.get(stage, '')}")
    if stage == 1:
        state.monster_hp -= 20  # 체력이 줄어 있어야 메모리 누수로 차오르는 게 보인다
        scene.pause("도감 | 슬라임의 공격과 메모리 누수")
        scene.enemy()
    elif stage == 2:
        state.turn = 1  # 첫 공격은 맞고, 다음 공격(3턴째)은 버그로 빗나간다
        scene.pause("도감 | 고블린의 공격")
        scene.enemy()
        scene.pause("도감 | 다음 공격은 빗나갈 차례 (TARGET 칸 예고)")
        scene.enemy()
    elif stage == 3:
        state.monster_hp = 10  # fireball 한 방에 쓰러졌다가 되살아난다
        scene.pause("도감 | fireball로 쓰러뜨리면...")
        scene.cast("fireball")
    else:
        state.monster_hp = state.monster_max_hp // 4  # 체력 30% 아래: 폭주 (늘 강화 공격, 그림이 깨진다)
        scene.pause("도감 | 체력이 낮아진 드래곤의 폭주 공격")
        scene.enemy()
    return scene.finish()


def gallery_mode(arts, back="시작 화면으로"):
    """도감 목록: 번호나 이름으로 하나를 골라 보거나, A로 전부 차례로 자동 재생한다. Enter나 Q로 돌아간다.
    하나를 본 뒤 T를 고르면 "t"를 돌려준다 (부른 쪽이 시작 화면으로 간다). back: 목록의 Enter 안내"""
    intro_arts = load_monster_arts(intro_art_lines(), screen.console.width - 8)

    def show(item, auto):
        kind, value = item
        if kind == "spell":
            return gallery_spell(value, arts, auto)
        return gallery_monster(value, arts, intro_arts, auto)

    while True:
        answer = show_page(menu.gallery_screen(SPELLS, gallery_words(), back)).strip().lower()
        if answer in ("", "q"):
            return None
        sound.play("select")
        if answer == "a":
            for item in gallery_items():
                show(item, auto=True)
            continue
        item = gallery_pick(answer)
        if item and show(item, auto=False) == "t":
            return "t"


def play_mode(listener, arts, input_mode, monster_hp_rate, gallery_first=False):
    """시연용 흐름: 오프닝 → 타이틀 → 미션 안내 → (스테이지 소개 → 전투) x4 → 결과 → 타이틀. 자동 시연은 한 판 뒤 끝난다.
    listener가 None이면 전투를 시작할 때 만든다. gallery_first면 오프닝 대신 도감부터 보여 주고 타이틀로 간다 (--gallery)"""
    pilot = listener if isinstance(listener, AutoPilot) else None
    intro_arts = load_monster_arts(intro_art_lines(), screen.console.width - 8)
    if gallery_first:
        gallery_mode(arts)
    else:
        play_intro()
        show_title_reveal()
    while True:
        key = show_page(menu.title_screen(demo=monster_hp_rate != 1.0, auto=pilot is not None), pilot, "")
        if key == "q":
            return
        if key == "h":
            show_page(menu.spell_list_screen(SPELLS))
        elif key == "g":
            gallery_mode(arts)
        elif key == "":
            # 시연 중 실수로 다른 키를 눌러도 시작되지 않게 Enter만 받는다
            sound.play("select")
            if show_page(menu.mission_screen(auto=pilot is not None), pilot, "", hold=3) == "q":
                continue
            listener = listener or make_listener(input_mode)
            won, stats = run_battle(listener, arts, input_mode, test_mode=False,
                                    monster_hp_rate=monster_hp_rate, intro_arts=intro_arts)
            if won is None:
                continue  # 전투 중 메뉴에서 시작 화면으로 (결과 없이 타이틀)
            sound.play("victory" if won else "defeat")
            play_intro(ending_lines(won))
            show_page(menu.result_screen(won, stats), pilot, "q")
            if pilot:
                time.sleep(config.EFFECT_DELAY * 2)  # 결과 화면을 조금 더 보여 주고 끝낸다
                return


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", "--keyboard", dest="test", action="store_true",
                        help="테스트 모드: 메뉴 없이 바로 전투, 키보드 입력, 화면 위에 TEST MODE")
    parser.add_argument("--demo", action="store_true",
                        help="시연용 빠른 모드: 몬스터 체력을 줄여 2분 안팎에 끝난다 (배율: DEMO_HP_RATE)")
    parser.add_argument("--auto", action="store_true",
                        help="자동 시연: 마이크 없이 컴퓨터가 혼자 한 판을 플레이하며 주문 연출을 보여 준다 "
                             "(AUTO_HP_RATE 체력, Ctrl+C로 종료)")
    parser.add_argument("--gallery", action="store_true",
                        help="도감: 주문 8개의 연출과 몬스터 4마리의 특징 행동을 하나씩 또는 전부 보기")
    args = parser.parse_args()

    maximize_window()
    sound.prepare()
    input_mode = "keyboard" if args.test else "auto" if args.auto else config.INPUT_MODE
    monster_hp_rate = config.AUTO_HP_RATE if args.auto else config.DEMO_HP_RATE if args.demo else 1.0
    arts = load_monster_arts()

    try:
        if args.gallery:
            # 도감은 키보드로만 고르므로 마이크는 전투를 시작할 때 연다. 도감을 나가면 시작 화면으로 간다
            play_mode(None, arts, input_mode, monster_hp_rate, gallery_first=True)
            return
        listener = make_listener(input_mode)  # 마이크 안내에서 Ctrl+C를 눌러도 오류 없이 끝나게 try 안에서 만든다
        if args.test:
            won, _ = run_battle(listener, arts, input_mode, test_mode=True,
                                monster_hp_rate=monster_hp_rate)
            if won is not None:  # None: 전투 중 메뉴에서 그만둠
                screen.console.print(spell_banner("VICTORY" if won else "GAME OVER"))
        else:
            play_mode(listener, arts, input_mode, monster_hp_rate)
    except (KeyboardInterrupt, QuitGame):
        pass  # Ctrl+C나 전투 중 메뉴의 Q로 끄면 오류 메시지 없이 끝낸다


if __name__ == "__main__":
    main()
