"""게임 시작점. 각 모듈을 연결만 한다. (연결 규칙: docs/INTERFACES.md)

실행: python main.py         플레이 모드 (시연용: 오프닝 → 타이틀 → 전투 → 결과, 마이크)
      python main.py --demo  플레이 모드 + 빠른 모드 (몬스터 체력을 줄여 2분 안팎에 끝남)
      python main.py --test  테스트 모드 (개발용: 바로 전투, 키보드, 화면 위에 TEST MODE)
      python main.py --auto  자동 시연 (마이크 없이 컴퓨터가 혼자 한 판을 플레이, 발표 백업용)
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
from ascii_art.intro import boot_lines
from ascii_art.monster import image_to_ascii
from ascii_art.spell_text import spell_banner
from battle.engine import (STAGES, apply_upgrade, get_shop_options, monster_turn, new_battle,
                           player_turn, room_event, winner)
from battle.spells import SPELLS
from ui import effects, menu, screen
from voice.autopilot import AutoPilot
from voice.recognizer import KeyboardListener, VoiceListener
from world import dungeon


def show_listening(heard, remaining):
    """마이크로 듣는 동안 화면 맨 아래 한 줄에 남은 시간과 들린 말을 보여 준다."""
    left = f"{remaining:4.1f}초" if remaining is not None else ""
    print(f"\r  [마이크] 듣는 중... {left} | {heard}".ljust(70), end="", flush=True)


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
        return VoiceListener(config.VOSK_MODEL_PATH, SPELLS,
                             min_confidence=config.VOICE_MIN_CONFIDENCE,
                             reject_unknown=config.VOICE_REJECT_UNKNOWN,
                             device=config.MIC_DEVICE,
                             timeout=config.VOICE_TIMEOUT,
                             on_status=show_listening)
    except Exception as error:  # 모델 폴더 없음, 마이크 없음 등 (발표장에서 꺼지지 않게)
        screen.console.print(f"[bold yellow][WARN] 음성 입력을 시작하지 못했습니다: {error}[/]")
        screen.console.print("[yellow]  - 모델: README의 '4. Vosk 모델 내려받기' 또는 환경 변수 VOSK_MODEL_PATH[/]")
        screen.console.print("[yellow]  - 마이크: python -m voice.recognizer --devices 로 번호 확인 후 MIC_DEVICE[/]")
        screen.console.print("[bold]키보드 입력으로 계속합니다. (마이크 없이 보여 주려면 python main.py --auto)[/]")
        input("Enter를 누르면 시작합니다> ")
        return KeyboardListener(SPELLS)


def choose_upgrade(state, pilot=None):
    """스테이지를 깨면 상점(스탯 강화 또는 주문 설치) 화면을 보여 주고 번호 하나를 받아 적용한다."""
    while True:
        key = show_page(menu.upgrade_screen(state, get_shop_options(state), len(STAGES)),
                        pilot, pilot and pilot.shop_choice(state))
        try:
            return apply_upgrade(state, key)
        except ValueError:
            continue  # 1/2/3이 아니면 다시 묻는다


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


def play_intro():
    """부팅 오프닝을 한 줄씩 보여 준다. 아무 키나 누르면 건너뛴다. 자동 입력(파이프)일 때는 건너뛴다."""
    if not sys.stdin.isatty():
        return
    try:
        import msvcrt  # Windows에서 키 눌림 확인
    except ImportError:
        msvcrt = None

    screen.console.clear()
    for line, delay in boot_lines():
        screen.console.print(line)
        end = time.monotonic() + delay
        while time.monotonic() < end:
            if msvcrt and msvcrt.kbhit():
                msvcrt.getwch()  # 누른 키는 버린다
                return
            time.sleep(0.05)


def fit_monster_art(path):
    """몬스터 그림을 적 칸 높이에 꽉 차게 만든다. 창이 크면 크게, 작으면 작게 (MONSTER_ART_WIDTH 폭이 기준)."""
    base = config.MONSTER_ART_WIDTH
    budget = screen.monster_art_lines()

    def height(art):
        return len(art.strip("\n").splitlines()) or 1

    width = int(base * budget / height(image_to_ascii(path, base)))
    width = max(20, min(width, screen.console.width - 8, 110))
    art = image_to_ascii(path, width)
    while width > 20 and height(art) > budget:  # 반올림으로 한 줄 넘치면 조금씩 줄인다
        width -= 2
        art = image_to_ascii(path, width)
    return art


def load_monster_arts():
    """스테이지별 몬스터 아스키 그림을 미리 만들어 둔다. 그림 파일이 없는 스테이지는 기본 그림을 쓴다."""
    default = fit_monster_art(config.MONSTER_IMAGE)
    arts = {}
    for stage in STAGES:
        path = config.MONSTER_IMAGE_DIR / config.STAGE_MONSTER_IMAGES.get(stage, "")
        arts[stage] = fit_monster_art(str(path)) if path.is_file() else default
    return arts


def load_room_arts():
    """던전 방 그림 (갈림길, 회복 샘, 보물). 그림 파일이 없으면 빈 글자."""
    arts = {}
    for kind, name in config.ROOM_IMAGES.items():
        path = config.ROOM_IMAGE_DIR / name
        arts[kind] = image_to_ascii(str(path), config.ROOM_ART_WIDTH) if path.is_file() else ""
    return arts


def explore(listener, state, path, draw_page, room_arts):
    """몬스터를 쓰러뜨린 뒤 다음 몬스터 방까지 던전을 이동한다. 지나간 방은 path에 쌓고 기록 문장들을 돌려준다.
    갈림길에서는 방향을 듣고, 길이 하나뿐이면 바로 지나간다."""
    logs = []
    while True:
        here = path[-1]
        ways = dungeon.exits(here.key)
        if len(ways) == 1:
            direction = ways[0][0]
        else:
            # 갈 수 있는 방향만 듣게 해서 다른 말과 헷갈리지 않게 한다
            choices = {p: d for p, d in dungeon.DIRECTION_PHRASES.items() if d in here.exits}
            direction = None
            while direction not in here.exits:
                draw_page(menu.fork_screen(here, ways, path, room_arts["fork"]))
                direction = listener.listen(choices)
        room = dungeon.get_room(dungeon.move(here.key, direction))
        path.append(room)
        if room.kind in ("monster", "boss"):
            logs.append(f"[ OK ] cd {room.name}")
            return logs
        log = room_event(state, room.kind)
        logs.append(log)
        draw_page(menu.room_screen(room, log, room_arts[room.kind]))
        time.sleep(config.EFFECT_DELAY)


def run_battle(listener, arts, input_mode, test_mode, monster_hp_rate=1.0):
    """4연전 한 판을 진행하고 (이겼는지, 결과 통계)를 돌려준다."""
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
        """연출 프레임을 차례로 그린다. EFFECT_DELAY가 0이면(CI) 건너뛰고 False를 돌려준다."""
        if config.EFFECT_DELAY <= 0:
            return False
        step = config.EFFECT_DELAY / 6  # hold 1 = 0.2초 (기본 EFFECT_DELAY 1.2 기준)
        for f in frames:
            draw(logs=logs, banner=f.banner, banner_style=f.style, art=f.art, art_style=f.art_style,
                 hit=f.hit, player_hit=f.player_hit, popup=f.popup, popup_style=f.popup_style,
                 shown=f.shown, frame=True)
            time.sleep(step * f.hold)
        return True

    def snapshot():
        # 턴 전후로 바뀐 값을 비교해 결과 카드(effects.result_frames)에 넘긴다
        return {"monster_hp": state.monster_hp, "player_hp": state.player_hp, "player_mp": state.player_mp}

    def effect_width():
        return max(20, screen.console.width - 4)  # SPELL 칸 안쪽 폭 (테두리 2 + 여백 2)

    def draw_page(renderable):
        # 던전 화면 (테스트 모드면 TEST MODE 줄을 위에 붙인다)
        screen.console.clear()
        if test_mode:
            screen.console.print(menu.test_banner(state, input_mode))
        screen.console.print(renderable)

    path = [dungeon.get_room(dungeon.START)]  # 지나온 방 (첫 방은 1스테이지 몬스터 방)
    room_arts = load_room_arts()

    while winner(state) is None:
        # 1. 영창
        # 배운 주문만 안내한다 (나머지는 상점에서 배운다)
        prompt = f"STAGE {state.stage}/{len(STAGES)} | 주문을 {action}: " + " / ".join(state.known_spells)
        if input_mode == "voice" and not isinstance(listener, KeyboardListener):
            prompt += "\n(안 되면 키보드로 치고 Enter)"
        elif input_mode == "auto":
            prompt += "\n[AUTO] 자동 시연 (Ctrl+C 종료)"
        draw(logs=logs, prompt=prompt)
        spell_key = listener.listen()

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
            # 중간 스테이지를 깨면 몬스터 반격 없이 업그레이드를 고르고 다음 몬스터로 넘어간다
            before = screen.privilege_name(state.stage)
            logs.append(choose_upgrade(state, pilot))
            # 다음 몬스터 방까지 던전 이동 (갈림길에서 방향을 외친다)
            logs.extend(explore(listener, state, path, draw_page, room_arts))
            # 권한 상승 (docs/CONCEPT.md: 레벨업 = guest → user → admin → root). 다음 화면에 배너가 뜬다
            logs.append(f"[ OK ] PERMISSION GRANTED: {before} -> {screen.privilege_name(state.stage)}")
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
        if not play(frames):
            draw(logs=logs)
            time.sleep(config.EFFECT_DELAY)
        if winner(state):
            draw(logs=logs)
            time.sleep(config.EFFECT_DELAY)

    stats["seconds"] = time.monotonic() - start
    stats["turns"] = state.turn
    stats["stage"] = f"{state.stage}/{len(STAGES)}"
    return winner(state) == "player", stats


def show_page(renderable, pilot=None, answer=""):
    """전투 밖 화면을 보여 주고 키 입력 하나를 받는다. 자동 시연이면 잠깐 보여 준 뒤 answer를 고른 것으로 한다."""
    screen.console.clear()
    screen.console.print(renderable)
    if pilot:
        time.sleep(config.EFFECT_DELAY * 2)
        return answer
    return input("> ").strip().lower()


def play_mode(listener, arts, input_mode, monster_hp_rate):
    """시연용 흐름: 오프닝 → 타이틀 → 전투 → 결과 → 타이틀. 자동 시연은 한 판 뒤 끝난다."""
    pilot = listener if isinstance(listener, AutoPilot) else None
    play_intro()
    while True:
        key = show_page(menu.title_screen(demo=monster_hp_rate != 1.0, auto=pilot is not None), pilot, "")
        if key == "q":
            return
        if key == "h":
            show_page(menu.spell_list_screen(SPELLS))
        elif key == "":
            # 시연 중 실수로 다른 키를 눌러도 시작되지 않게 Enter만 받는다
            won, stats = run_battle(listener, arts, input_mode, test_mode=False,
                                    monster_hp_rate=monster_hp_rate)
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
                             "(빠른 모드 체력, Ctrl+C로 종료)")
    args = parser.parse_args()

    maximize_window()
    input_mode = "keyboard" if args.test else "auto" if args.auto else config.INPUT_MODE
    monster_hp_rate = config.DEMO_HP_RATE if args.demo or args.auto else 1.0
    arts = load_monster_arts()

    try:
        listener = make_listener(input_mode)  # 마이크 안내에서 Ctrl+C를 눌러도 오류 없이 끝나게 try 안에서 만든다
        if args.test:
            won, _ = run_battle(listener, arts, input_mode, test_mode=True,
                                monster_hp_rate=monster_hp_rate)
            screen.console.print(spell_banner("VICTORY" if won else "GAME OVER"))
        else:
            play_mode(listener, arts, input_mode, monster_hp_rate)
    except KeyboardInterrupt:
        pass  # Ctrl+C로 끄면 오류 메시지 없이 끝낸다


if __name__ == "__main__":
    main()
