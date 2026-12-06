"""Rich를 사용해 턴제 전투 화면을 그린다."""
import re
import sys
import time

from rich.console import Console, Group
from rich.control import Control
from rich import box
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from battle.engine import (DRAGON_RAGE_RATE, GOBLIN_MISS_EVERY, SLIME_REGEN, STAGES,
                           ZOMBIE_REVIVE_RATE)
from ascii_art.spell_text import spell_banner
from battle.spells import SPELLS
from ui.effects import SPELL_COLORS

console = Console(force_terminal=True, legacy_windows=False)


def _get_hp_color(current, maximum):
    """체력 비율에 따른 게이지 색상을 돌려준다."""
    if maximum <= 0:
        return "bright_red"

    rate = current / maximum
    if rate >= 0.7:
        return "bright_green"
    if rate < 0.3:
        return "bright_red"
    return "yellow"


def _gauge(label, value, maximum, width, color=None):
    """'HP [게이지] 80/100' 한 줄. 게이지는 색칠한 공백으로 그린다.
    ■, █ 같은 문자는 한국어 콘솔 글꼴에서 두 칸으로 그려져 줄이 밀리기 때문이다."""
    color = color or _get_hp_color(value, maximum)
    total = max(maximum, 1)
    filled = round(width * max(0, min(value, total)) / total)
    line = Text(no_wrap=True, overflow="crop")
    line.append(f"{label} ", style=f"bold {color}")
    line.append(" " * filled, style=f"on {color}")
    line.append(" " * (width - filled), style="on grey23")
    line.append(f" {value}/{max(maximum, 0)}", style=f"bold {color}")
    return line


# 메시지 창(주문 큰 글씨, 최근 기록) 줄 수. pyfiglet standard 글꼴이 최대 6줄이라 6으로 고정해 화면이 들썩이지 않게 한다.
SPELL_LINES = 6
# 몬스터 칸 아래에 보여 줄 특징 안내 (docs/CONCEPT.md, 수치는 battle.engine에서 가져온다)
TRAIT_HINTS = {
    1: f"특징 | 메모리 누수: 몬스터 턴마다 체력 +{SLIME_REGEN}",
    2: f"특징 | 버그: {GOBLIN_MISS_EVERY}턴마다 공격이 빗나감",
    3: f"특징 | 좀비 프로세스: 쓰러지면 체력 {ZOMBIE_REVIVE_RATE:.0%}로 한 번 되살아남",
    4: f"특징 | 커널 패닉: 체력 {DRAGON_RAGE_RATE:.0%} 아래에서 폭주 (강화 공격만)",
}


def privilege_name(level):
    """스테이지(권한 레벨)를 터미널 권한 이름으로 바꾼다. 몬스터를 쓰러뜨릴 때마다 한 단계 오른다."""
    if level <= 1:
        return "guest"
    if level == 2:
        return "user"
    if level == 3:
        return "admin"
    return "root"


# 스테이지별 몬스터가 있는 경로 (세계관: 던전은 디렉터리 트리, docs/CONCEPT.md)
STAGE_PATHS = {1: "/home", 2: "/tmp", 3: "/var/log", 4: "/root"}


def room_path(stage):
    """스테이지의 몬스터 방 경로 (예: 3 → /var/log). 프롬프트에 현재 위치로 쓴다."""
    return STAGE_PATHS.get(stage, "~")


def route_line(stage, cleared=0):
    """게임 목표가 늘 보이게 하는 진행도 줄: [v] /home -> [>] /tmp -> [ ] /var/log -> [ ] /root (BOSS).
    stage: 지금 싸우는 스테이지, cleared: 쓰러뜨린 수 (기본은 stage - 1)."""
    cleared = cleared or stage - 1
    line = Text(justify="center", no_wrap=True, overflow="crop")
    line.append("GOAL ", style="bold bright_white")
    for number, path in STAGE_PATHS.items():
        if number > 1:
            line.append("  ->  ", style="dim green")
        if number <= cleared:
            line.append(f"[v] {path}", style="green")
        elif number == stage:
            line.append(f"[>] {path}", style="black on bright_green")
        else:
            line.append(f"[ ] {path}", style="dim white")
        if number == len(STAGE_PATHS):
            line.append(" BOSS", style="bold bright_red" if number > cleared else "green")
    return line


def _split_prompt(prompt):
    """main.py가 준 안내를 (할 일, 덧붙일 안내 줄들)로 나눈다.
    첫 줄 "STAGE 1/4 | 주문을 외치세요: fireball / ..."에서 스테이지와 주문 목록은 다른 칸에 있으니 "주문을 외치세요"만 남긴다."""
    lines = (prompt or "").split("\n")
    first = lines[0]
    if first.startswith("STAGE "):
        first = first.split(" | ", 1)[-1].split(":", 1)[0]
    return first, [line for line in lines[1:] if line]


def _next_attack(state, stage, ahead=0):
    """몬스터의 ahead+1번째 다음 행동 예고 (글, 색). battle.engine.monster_turn이 확인하는 순서 그대로:
    얼음 → 방화벽 → 고블린 빗나감 → 공격 (강화 공격은 한 턴 걸러, 폭주 중인 드래곤은 늘). 값은 읽기만 한다.
    얼음과 방화벽은 바로 다음 공격에만 걸리고, 그 뒤는 지금 체력 그대로라고 보고 예고한다."""
    if state.monster_hp <= 0 or stage not in STAGES:
        return None
    _, _, base_attack, empowered_attack = STAGES[stage]
    frozen = getattr(state, "monster_frozen", False)
    if ahead == 0 and frozen:
        return "멈춤 (얼음)", "black on cyan"
    if ahead == (1 if frozen else 0) and getattr(state, "shield", False):  # 얼어서 멈춘 턴에는 방화벽이 남는다
        return "방화벽이 막음", "black on bright_cyan"
    if stage == 2 and (state.turn + 1 + ahead) % GOBLIN_MISS_EVERY == 0:
        return "빗나갈 차례 (버그)", "black on bright_yellow"
    # 강화 여부는 공격할 때마다 바뀐다 (얼어서 멈춘 턴은 바뀌지 않음)
    flips = ahead - 1 if frozen else ahead
    empowered = getattr(state, "monster_is_empowered", False) != (flips % 2 == 1)
    if empowered or _raging(state, stage):
        return f"강화 공격 {empowered_attack} 데미지", "bold white on red"
    return f"공격 {base_attack} 데미지", "black on yellow"


def _raging(state, stage):
    return stage == 4 and 0 < state.monster_hp < state.monster_max_hp * DRAGON_RAGE_RATE


def _status_badges(state, stage):
    """적에게 걸린 상태 (얼음, 커널 패닉 폭주, 부활) → [(글, 색)]"""
    badges = []
    if getattr(state, "monster_frozen", False):
        badges.append(("FROZEN", "black on cyan"))
    if _raging(state, stage):
        badges.append(("KERNEL PANIC", "bold white on red"))
    if getattr(state, "monster_revived", False):
        badges.append(("RESPAWNED", "black on bright_yellow"))
    return badges


def _enemy_badges(state, stage):
    """창이 좁아 TARGET 칸이 없을 때 그림 아래에 한 줄로: 다음 행동과 상태."""
    badges = Text(no_wrap=True, overflow="crop", justify="center")
    upcoming = _next_attack(state, stage)
    items = ([(f"다음: {upcoming[0]}", upcoming[1])] if upcoming else []) + _status_badges(state, stage)
    for label, style in items:
        if badges:
            badges.append("  ")
        badges.append(f" {label} ", style=style)
    return badges


def _target_width():
    """몬스터 옆 TARGET 정보 칸 폭. 창이 좁으면 0 (정보 칸 없이 그림 아래에 배지 한 줄)."""
    return 0 if console.width < 90 else max(34, min(46, console.width // 4))


def _target_panel(state, stage, height, hit=False):
    """몬스터 옆 정보 칸: 정체, 특징, 다음 행동 예고, 상태, 남은 적. 무엇을 조심해야 할지 한눈에 보이게 한다."""
    hint = TRAIT_HINTS.get(stage, "")
    kind = hint.split(": ", 1)[0].split("| ")[-1]  # "특징 | 버그: 3턴마다 ..." → "버그"
    trait = hint.split(": ", 1)[-1]
    rows = []

    def label(name):
        return Text(name, style="bold bright_green")

    rows.append(label("정체"))
    rows.append(Text(f" {kind}", style="bold bright_white"))
    rows.append(label("특징"))
    rows.append(Text(f" {trait}", style="yellow"))
    rows.append(Text(""))
    rows.append(label("다음 행동 예고"))
    # 창이 넉넉하면 3턴 앞까지 (언제 막아야 할지 미리 보이게)
    for ahead in range(3 if height >= 18 else 1):
        upcoming = _next_attack(state, stage, ahead)
        next_text = Text(no_wrap=True, overflow="crop")
        next_text.append(" 다음 턴 " if ahead == 0 else f" {ahead + 1}턴 뒤 ", style="bright_white" if ahead == 0 else "dim")
        if upcoming:
            # 바로 다음 행동은 배지(배경색), 그 뒤는 같은 색 글자만 써서 덜 눈에 띄게
            next_text.append(f" {upcoming[0]} ", style=upcoming[1] if ahead == 0 else upcoming[1].split(" on ")[-1])
        else:
            next_text.append("없음 (쓰러짐)", style="dim")
        rows.append(next_text)
        if not upcoming:
            break
    rows.append(label("상태"))
    status = Text(" ")
    for index, (name, style) in enumerate(_status_badges(state, stage)):
        if index:
            status.append(" ")
        status.append(f" {name} ", style=style)
    if not status.plain.strip():
        status.append("정상", style="dim")
    rows.append(status)
    rows.append(Text(""))
    left = len(STAGES) - stage + 1
    rows.append(Text.assemble(("남은 적 ", "bold bright_green"), (f"{left}마리", "bright_white"),
                              ("  (보스 포함)" if stage < len(STAGES) else "  (마지막!)", "dim")))
    return Panel(
        Group(*rows),
        title="[bold bright_red] TARGET | HIT! [/]" if hit else "[bold bright_green] TARGET [/]",
        box=box.ASCII,
        border_style="bright_red" if hit else "bright_green",
        height=height,
        padding=(0, 1),
    )


def _bonus_text(state):
    """상태에 전달된 강화 수치 중 0보다 큰 항목만 짧게 표시한다."""
    bonuses = []
    attack = getattr(state, "bonus_attack", 0)
    heal = getattr(state, "bonus_heal", 0)
    crit = getattr(state, "bonus_crit", 0)
    if attack > 0:
        bonuses.append(f"공격+{attack}")
    if heal > 0:
        bonuses.append(f"힐+{heal}")
    if crit > 0:
        bonuses.append(f"치명+{crit:.0%}")
    return bonuses


def _ascii_banner(message):
    """터미널에서 깨지지 않도록 ASCII 테두리 배너를 만든다."""
    border = "+" + "-" * (len(message) + 2) + "+"
    return f"{border}\n| {message} |\n{border}"


def _art_rows(monster_art, max_lines=None):
    """몬스터 그림 → (줄, 그 줄의 글자별 색 목록 또는 None) 목록. 위아래 빈 줄을 빼고 표시 줄 수를 제한한다.
    줄 길이를 모두 맞춰서, 가운데 정렬을 해도 줄끼리 어긋나지 않고 그림 모양이 그대로 남게 한다."""
    colors = getattr(monster_art, "colors", None) or []
    lead = len(monster_art) - len(monster_art.lstrip("\n"))  # 앞에서 지운 빈 줄 수 (색 줄 번호를 맞춘다)
    body = monster_art.strip("\n")
    lines = body.split("\n") if body else []
    rows = [(line, colors[lead + i] if lead + i < len(colors) else None) for i, line in enumerate(lines)]
    if max_lines is not None and len(rows) > max_lines:
        rows = rows[:1] if max_lines == 1 else rows[:max_lines - 1] + [("...", None)]
    width = max((len(line) for line, _ in rows), default=0)
    return [(line.ljust(width), row) for line, row in rows]


def _append_art_line(text, line, colors, style=None):
    """그림 한 줄을 text에 붙인다. style을 주면(연출) 그 색 하나로, 아니면 그림의 원래 색으로 글자마다 칠한다.
    빈칸은 칠하지 않는다: 줄 길이를 공백으로 맞춰 두어서, 배경색 연출(번개 번쩍임 등)이 공백까지 칠하면 그림이 사각형으로 덮인다."""
    if style or not colors:
        style = style or "bright_green"
        for run in re.findall(r" +|[^ ]+", line):
            text.append(run, style=None if run[0] == " " else style)
        return
    start = 0
    for end in range(1, len(line) + 1):  # 같은 색이 이어지는 글자는 한 번에 붙인다
        color = colors[start] if start < len(colors) else None
        if end == len(line) or (colors[end] if end < len(colors) else None) != color:
            text.append(line[start:end], style=color or "bright_green")
            start = end


def colored_art(monster_art, style=None):
    """몬스터 그림을 색칠한 Text로 (스테이지 소개 카드 등에서 씀). style을 주면 그 색 하나로 칠한다."""
    text = Text(no_wrap=True, overflow="crop")
    for index, (line, colors) in enumerate(_art_rows(monster_art)):
        if index:
            text.append("\n")
        _append_art_line(text, line, colors, style)
    return text


def _log_style(log_line):
    if "[FAIL]" in log_line or "마나가 부족하다" in log_line:
        return "bold bright_red"
    if "[WARN]" in log_line:
        return "bold yellow"
    if "[ OK ]" in log_line:
        return "bold bright_green"
    return "bright_green"


def _tip(state, stage):
    """처음 하는 사람을 위한 한 줄 도움말: 지금 상황에서 외치면 좋은 주문. 없으면 빈 문자열.
    값은 state에서 읽기만 하고, 배운 주문 중 마나가 되는 것만 권한다."""
    known = getattr(state, "known_spells", [])
    mp = getattr(state, "player_mp", None)
    if mp is None or state.monster_hp <= 0 or state.player_hp <= 0:
        return ""

    def can(key):
        return key in known and mp >= SPELLS[key].mana_cost

    if state.player_hp <= state.player_max_hp * 0.3:
        cures = [k for k in ("heal", "drain") if can(k)]
        if cures:
            return f"체력 위험! {' / '.join(cures)} 로 회복"
    if not any(can(k) for k in known if SPELLS[k].kind in ("attack", "drain", "freeze")):
        if can("focus"):
            return "MP 부족: focus 로 마나 회복"
        if can("shield"):
            return "MP 부족: shield 로 버티면 MP +10"
        return "MP 부족: 이번 턴을 넘기면 MP +10"
    raging = stage == 4 and state.monster_hp < state.monster_max_hp * DRAGON_RAGE_RATE
    guarded = state.shield or getattr(state, "monster_frozen", False)
    if (getattr(state, "monster_is_empowered", False) or raging) and not guarded:
        guards = [k for k in ("shield", "ice") if can(k)]
        if guards:
            return f"다음 공격이 강함: {' / '.join(guards)} 로 막기"
    return ""


def _command_rows(state, action, hints, busy):
    """명령 칸: 지금 할 일, 그리고 배운 주문마다 (이름, MP, 효과). 마나가 모자란 주문은 흐린 빨강으로."""
    stage = getattr(state, "stage", 1)
    known = getattr(state, "known_spells", list(SPELLS))
    mp = getattr(state, "player_mp", None)

    head = Text(no_wrap=True, overflow="crop")
    head.append(f"{privilege_name(stage)}@voice-shell:{room_path(stage)}$ ", style="green")
    head.append("주문 실행 중..." if busy else (action or "주문을 외치세요"), style="bold bright_white")
    tip = "" if busy else _tip(state, stage)
    if tip:
        head.append("   ")
        head.append(" TIP ", style="black on bright_yellow")
        head.append(f" {tip}", style="bold bright_yellow")

    # 이름과 MP는 늘 다 보이게 최소 폭을 주고, 창이 좁으면 효과 설명만 잘린다
    table = Table.grid(padding=(0, 2), expand=True)
    table.add_column(no_wrap=True, min_width=11)
    table.add_column(justify="right", no_wrap=True, min_width=5)
    table.add_column(no_wrap=True, overflow="crop", ratio=1)
    for key in known:
        spell = SPELLS[key]
        affordable = mp is None or mp >= spell.mana_cost
        effect = spell.desc.split(": ", 1)[-1]
        if affordable:
            table.add_row(Text(f"> {key}", style=f"bold {SPELL_COLORS.get(key, 'bright_green')}"),
                          Text(f"MP {spell.mana_cost}", style="bright_cyan"),
                          Text(effect, style="white"))
        else:
            table.add_row(Text(f"  {key}", style="dim red"), Text(f"MP {spell.mana_cost}", style="dim red"),
                          Text(f"{effect} (MP 부족)", style="dim red"))
    extra = [Text(line, style="bright_cyan", no_wrap=True, overflow="crop") for line in hints]
    return [head, table, *extra], 1 + len(known) + len(extra)


def _player_rows(state, width, bar_width):
    """내 상태 칸: 이름과 권한, HP, MP, 방화벽과 강화 수치."""
    stage = getattr(state, "stage", 1)
    name = Text(no_wrap=True, overflow="crop")
    name.append("마법사 ", style="bold bright_white")
    name.append(f" {privilege_name(stage)} ", style="black on bright_green")
    rows = [name,
            _gauge("HP", state.player_hp, state.player_max_hp, bar_width)]
    player_mp = getattr(state, "player_mp", None)
    player_max_mp = getattr(state, "player_max_mp", None)
    if player_mp is not None and player_max_mp is not None:
        rows.append(_gauge("MP", player_mp, player_max_mp, bar_width, color="bright_blue"))
    extra = Text(no_wrap=True, overflow="crop")
    if state.shield:
        extra.append(" SHIELD ", style="black on bright_cyan")
        extra.append(" 다음 공격을 막음  ", style="bright_cyan")
    bonuses = _bonus_text(state)
    if bonuses:
        extra.append(" ".join(bonuses), style="green")
    if extra:
        rows.append(extra)
    return rows


def monster_art_lines():
    """몬스터 그림에 쓸 수 있는 줄 수 (주문 8개를 다 배워 명령 칸이 가장 클 때 기준). main.py가 그림 크기를 정할 때 쓴다."""
    bottom_height = 1 + len(SPELLS) + 1 + 2  # 할 일 + 주문 + 안내 한 줄 + 테두리
    enemy_height = console.height - (SPELL_LINES + 2) - bottom_height - 1
    extra = 3 if _target_width() else 4  # 진행도 1, 빈 줄 + HP (+ 좁은 창이면 배지 한 줄)
    return max(4, enemy_height - 2 - extra)


def monster_art_cols():
    """몬스터 그림에 쓸 수 있는 칸 수 (옆의 TARGET 칸을 뺀 폭). main.py가 그림 폭을 정할 때 쓴다."""
    target = _target_width()
    return max(20, console.width - 4 - (target + 1 if target else 0))


def render(state, monster_art, banner=None, logs=(), hit=False, prompt="",
           banner_style=None, art_style=None, player_hit=False, popup=None, popup_style=None):
    """전투 화면을 Rich 렌더러블로 만든다. JRPG 전투 화면처럼 위는 적, 가운데는 메시지 창, 아래는 내 상태와 명령.
    창 높이를 끝까지 쓰고(맨 아래 한 줄은 마이크 상태 줄), 칸 높이는 고정이라 연출 중에 화면이 들썩이지 않는다.
    banner_style, art_style, player_hit는 연출(ui.effects)용: 메시지 창 색, 몬스터 그림 색, 플레이어 피격 표시.
    popup은 몬스터 그림 가운데에 겹쳐 띄울 큰 글씨 (데미지 숫자 등), popup_style은 그 색."""
    logs = list(logs)
    stage = getattr(state, "stage", 1)
    terminal_result = None
    if state.player_hp <= 0:
        terminal_result = "SEGMENTATION FAULT"
    elif stage >= len(STAGES) and state.monster_hp <= 0:
        terminal_result = "SYSTEM RESTORED"
    promotion = bool(logs and "[ OK ] PERMISSION GRANTED" in logs[-1])

    if banner is not None and banner_style:
        # 연출 프레임은 정해 준 색 그대로 보여 준다 (승패 배너보다 먼저)
        banner_text = banner
    elif terminal_result:
        banner_text = _ascii_banner(terminal_result)
        banner_style = "bold bright_red" if state.player_hp <= 0 else "bold bright_green"
    elif promotion:
        banner_text = _ascii_banner("PERMISSION GRANTED")
        banner_style = "bold bright_green"
    else:
        banner_text = banner
        banner_style = banner_style or ("bold bright_red" if hit else "bold bright_green")

    # ---------- 아래: 내 상태(왼쪽) + 명령(오른쪽) ----------
    action, hints = _split_prompt(prompt)
    command_items, command_lines = _command_rows(state, action, hints, busy=bool(banner) and not prompt)
    left_width = max(24, console.width * 2 // 5)
    bar_width = max(6, left_width - 18)  # 테두리·여백 4 + "HP " 3 + " 100/100" 8 + 여유 3
    player_items = _player_rows(state, left_width, bar_width)
    bottom_height = max(command_lines, len(player_items), 4) + 2
    player = Panel(
        Group(*player_items),
        title="[bold bright_red] PLAYER | 공격 받음! [/]" if player_hit else "[bold bright_green] PLAYER [/]",
        box=box.ASCII,
        border_style="bright_red" if player_hit else "bright_green",
        height=bottom_height,
        padding=(0, 1),
    )
    command = Panel(
        Group(*command_items),
        title="[bold bright_green] COMMAND | 쓸 수 있는 주문 [/]",
        box=box.ASCII,
        border_style="bright_green",
        height=bottom_height,
        padding=(0, 1),
    )
    bottom = Table.grid(expand=True, padding=(0, 1))
    bottom.add_column(width=left_width - 1)
    bottom.add_column(ratio=1)
    bottom.add_row(player, command)

    # ---------- 가운데: 메시지 창 (주문 큰 글씨, 아니면 최근 기록) ----------
    message_height = SPELL_LINES + 2
    if banner_text:
        # 큰 글씨는 여러 줄 그대로 보여 주고, 창이 좁으면 줄마다 오른쪽만 자른다
        message_body = Text(banner_text, justify="center", no_wrap=True, overflow="crop", style=banner_style)
    else:
        message_body = Text(no_wrap=True, overflow="crop")
        recent = logs[-SPELL_LINES:] or [f"{state.monster_name}이(가) 나타났다! 아래 주문 중 하나를 외치세요."]
        for index, log_line in enumerate(recent):
            if index:
                message_body.append("\n")
            message_body.append(log_line, style=_log_style(log_line))
    message = Panel(
        message_body,
        title="[bold bright_green] MESSAGE [/]",
        box=box.ASCII,
        border_style="bright_red" if hit or state.player_hp <= 0 else "bright_green",
        height=message_height,
        padding=(0, 1),
    )

    # ---------- 위: 적 (남은 높이를 모두 쓴다) ----------
    # -1: 화면 맨 아래 마이크 상태 줄("듣는 중...") 자리. 없으면 창이 한 줄 밀려 맨 윗줄이 잘린다
    enemy_height = max(7, console.height - message_height - bottom_height - 1)
    target_width = _target_width()
    # 테두리 2, 진행도 1, 빈 줄 + HP 2 (+ TARGET 칸이 없으면 배지 한 줄)
    art_lines = max(1, enemy_height - 2 - (3 if target_width else 4))
    art = _art_rows(monster_art, art_lines)
    # 그림을 칸 가운데에 두고, HP와 배지는 늘 칸 맨 아래에 둔다 (위아래를 빈 줄로 채워 높이를 고정)
    pad = art_lines - len(art)
    art = [("", None)] * (pad // 2) + art + [("", None)] * (pad - pad // 2)
    # 연출 색이 없으면 그림의 원래 색 그대로. 맞은 순간만 빨갛게
    art_style = art_style or ("bold bright_red" if hit else None)
    # 데미지 숫자는 그림 가운데 줄들을 덮어써서 몬스터 위에 뜬 것처럼 보이게 한다
    popup_lines = spell_banner(popup).splitlines()[:art_lines] if popup else []
    top = (art_lines - len(popup_lines)) // 2
    art_text = Text(justify="center", no_wrap=True, overflow="crop")
    for index, (line, colors) in enumerate(art):
        if index:
            art_text.append("\n")
        if top <= index < top + len(popup_lines):
            art_text.append(popup_lines[index - top], style=popup_style or "bold bright_yellow")
        else:
            _append_art_line(art_text, line, colors, art_style)
    art_cols = console.width - 4 - (target_width + 1 if target_width else 0)
    hp_line = _gauge("HP", state.monster_hp, state.monster_max_hp, max(10, min(40, art_cols * 2 // 3)))
    hp_line.justify = "center"
    route = route_line(stage, len(STAGES) if terminal_result == "SYSTEM RESTORED" else 0)
    if target_width:
        # 왼쪽은 몬스터 그림과 HP, 오른쪽은 TARGET 정보 칸
        body = Table.grid(expand=True, padding=(0, 1, 0, 0))
        body.add_column(ratio=1)
        body.add_column(width=target_width)
        body.add_row(Group(art_text, Text(""), hp_line), _target_panel(state, stage, enemy_height - 3, hit))
        content = Group(route, body)
        subtitle = "[bold bright_red] HIT! [/]" if hit else None
    else:
        content = Group(route, art_text, Text(""), hp_line, _enemy_badges(state, stage))
        subtitle = "[bold bright_red] HIT! [/]" if hit else f"[yellow] {TRAIT_HINTS.get(stage, '')} [/]"
    enemy = Panel(
        content,
        title=f"[bold bright_white] ENEMY | {state.monster_name} [/][bright_green] STAGE {stage}/{len(STAGES)} | TURN {state.turn} [/]",
        subtitle=subtitle,
        box=box.ASCII,
        border_style="bright_red" if hit else "bright_green",
        height=enemy_height,
        padding=(0, 1),
    )

    return Group(enemy, message, bottom)


def show(*args, **kwargs):
    """현재 화면을 지우고 전투 화면을 다시 그린다."""
    console.clear()
    console.print(render(*args, **kwargs))


def show_frame(*args, **kwargs):
    """연출 프레임용: 화면을 지우지 않고 맨 위부터 덮어써서 깜빡임을 줄인다. 인자는 render와 같다."""
    console.control(Control.home())
    console.print(render(*args, **kwargs))


if __name__ == "__main__":
    # 단독 실행: python -m ui.screen  (가짜 값으로 전투 화면을 그리고, 주문·몬스터 연출을 차례로 재생)
    import os
    from types import SimpleNamespace

    from ui import effects

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    delay = float(os.getenv("EFFECT_DELAY", "1.2")) / 10  # main.py와 같은 속도, 0이면 마지막 프레임만

    test_state = SimpleNamespace(
        monster_name="메모리 누수 슬라임",
        player_hp=57, player_max_hp=100, player_mp=25, player_max_mp=50,
        known_spells=list(SPELLS),
        monster_hp=20, monster_max_hp=80,
        shield=True, turn=4, stage=1,
        bonus_attack=10, bonus_heal=15, bonus_crit=0.15,
    )
    test_art = "    .---.\n   ( o o )\n  /  ~  \\\n  \\_____/"
    test_logs = ["[ OK ] fireball 실행: 25 데미지", "[WARN] 메모리 누수 슬라임의 기본 공격: 15 데미지",
                 "[FAIL] 마나가 부족하다: meteor에 MP 30 필요 (현재 25). 턴이 넘어갑니다."]
    show(test_state, test_art, logs=test_logs, prompt="STAGE 1/4 | 주문을 외치세요: fireball")

    width = max(20, console.width - 4)
    sequences = [effects.spell_frames(key, "[ OK ]", test_art, width) for key in SPELLS]
    sequences.append(effects.monster_frames("[WARN] 슬라임의 기본 공격: 15 데미지", test_art, width))
    for frames in sequences:
        for frame in (frames if delay > 0 else frames[-1:]):
            show_frame(test_state, frame.art or test_art, banner=frame.banner, banner_style=frame.style,
                       art_style=frame.art_style, hit=frame.hit, player_hit=frame.player_hit,
                       logs=test_logs, prompt="주문 발동!")
            time.sleep(delay * frame.hold)
    show(test_state, test_art, logs=["[ OK ] PERMISSION GRANTED: guest -> user"], prompt="")

    # 다음 행동 예고가 전투 엔진의 실제 결과와 같은지 확인 (얼음·방화벽·강화·빗나감·폭주 조합을 무작위로)
    import copy
    import random

    from battle import engine

    rng = random.Random(1)
    for _ in range(500):
        check = engine.new_battle()
        check.stage = rng.randint(1, len(STAGES))
        check.monster_max_hp, check.monster_hp = 100, rng.randint(1, 100)
        check.turn, check.monster_is_empowered = rng.randint(1, 9), rng.random() < 0.5
        check.monster_frozen, check.shield = rng.random() < 0.3, rng.random() < 0.3
        check.player_hp = check.player_max_hp = 10 ** 6
        sim = copy.deepcopy(check)
        for ahead in range(3):
            label = _next_attack(check, check.stage, ahead)[0]
            log = engine.monster_turn(sim)
            sim.monster_hp = check.monster_hp  # 예고는 지금 체력 그대로라고 보고 한다
            expected = ("멈춤" if "일시정지" in log else "방화벽" if "방화벽이" in log else "빗나갈" if "빗나갔다" in log
                        else "강화" if "강화 공격" in log or "폭주 공격" in log else "공격")
            assert label.startswith(expected), (label, log)
    print("[ OK ] 다음 행동 예고가 전투 엔진 결과와 일치")
