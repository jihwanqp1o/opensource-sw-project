"""Rich를 사용해 턴제 전투 화면을 그린다."""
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
from battle.spells import SPELLS
from world.dungeon import ROOMS

console = Console(force_terminal=True, legacy_windows=False)


def _get_hp_color(current, maximum):
    """체력 비율에 따른 진행 바 색상을 돌려준다."""
    if maximum <= 0:
        return "bright_red"

    rate = current / maximum
    if rate >= 0.7:
        return "bright_green"
    if rate < 0.3:
        return "bright_red"
    return "yellow"


def _hp_bar(label, hp, max_hp, color=None, width=14):
    """자원 수치와 진행 바를 한 줄로 만든다."""
    color = color or _get_hp_color(hp, max_hp)
    total = max(max_hp, 1)
    completed = max(0, min(hp, total))
    displayed_max = max(max_hp, 0)
    filled = round(width * completed / total)

    row = Table.grid(padding=(0, 1))
    row.add_column(no_wrap=True, overflow="crop")
    row.add_column(no_wrap=True, overflow="crop")
    row.add_column(justify="right", no_wrap=True, overflow="crop")
    row.add_row(
        Text(label, style=f"bold {color}"),
        Text("■" * filled + "□" * (width - filled), style=color, no_wrap=True),
        Text(f"{hp}/{displayed_max}", style=f"bold {color}"),
    )
    return row


# 주문 큰 글씨(pyfiglet standard 글꼴)는 최대 6줄이다. 칸 높이를 고정해 화면이 들썩이지 않게 한다.
SPELL_LINES = 6
LOG_LINES = 4
# 몬스터 칸 아래에 보여 줄 특징 안내 (docs/CONCEPT.md, 수치는 battle.engine에서 가져온다)
TRAIT_HINTS = {
    1: f"메모리 누수: 몬스터 턴마다 체력 +{SLIME_REGEN}",
    2: f"버그: {GOBLIN_MISS_EVERY}턴마다 공격이 빗나감",
    3: f"좀비 프로세스: 쓰러지면 체력 {ZOMBIE_REVIVE_RATE:.0%}로 한 번 되살아남",
    4: f"커널 패닉: 체력 {DRAGON_RAGE_RATE:.0%} 아래에서 폭주 (강화 공격만)",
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


def _action_width():
    """ACTION 칸 안쪽 폭 (아래 줄을 기록 3 : ACTION 2로 나눈다)."""
    return max(20, console.width * 2 // 5 - 4)


def _mana_cost_text(state, width):
    """배운 주문과 MP를 폭에 맞게 여러 줄로 나눈다. 지금 마나로 못 쓰는 주문은 흐린 빨강."""
    known = getattr(state, "known_spells", list(SPELLS))
    mp = getattr(state, "player_mp", None)
    rows = []
    row = Text()
    for key in known:
        cost = SPELLS[key].mana_cost
        label = f"{key} {cost}"
        if row and len(row) + 2 + len(label) > width:
            rows.append(row)
            row = Text()
        if row:
            row.append("  ")
        affordable = mp is None or mp >= cost
        row.append(key, style="bold bright_green" if affordable else "dim red")
        row.append(f" {cost}", style="bright_cyan" if affordable else "dim red")
    if row:
        rows.append(row)
    return rows


def _room_path(stage):
    """스테이지의 몬스터 방 경로 (예: 3 → /var/log). 프롬프트에 현재 위치로 쓴다."""
    for room in ROOMS.values():
        if room.stage == stage:
            return room.name
    return "~"


def _action_lines(prompt, privilege, stage):
    """main.py가 준 안내를 터미널 프롬프트 모양의 Text 줄들로 바꾼다.
    첫 줄의 스테이지와 주문 목록은 다른 칸에 있으니 "주문을 외치세요"만 남기고, 둘째 줄부터(비상 입력 안내 등)는 그대로 둔다."""
    lines = (prompt or "").split("\n")
    first = lines[0]
    if first.startswith("STAGE "):
        first = first.split(" | ", 1)[-1].split(":", 1)[0]
    shell = f"{privilege}@voice-shell:{_room_path(stage)}$"
    action = first or "주문을 외치세요"
    head = [f"{shell} {action}"]
    if Text(head[0]).cell_len > _action_width():
        # 창이 좁으면 할 일("주문을 외치세요")이 잘리지 않게 두 줄로 나눈다
        head = [shell, action]

    def line(text, style):
        return Text(text, style=style, justify="center", no_wrap=True, overflow="crop")

    return [line(text, "bold bright_green") for text in head] + [line(text, "bright_cyan") for text in lines[1:]]


def _enemy_badges(state, stage):
    """적 상태를 한눈에: 얼음, 커널 패닉 폭주, 부활 여부, 다음 공격 세기 (값은 state와 STAGES에서 읽기만 한다)."""
    badges = Text(no_wrap=True, overflow="crop")

    def add(label, style):
        if badges:
            badges.append(" ")
        badges.append(f" {label} ", style=style)

    frozen = getattr(state, "monster_frozen", False)
    raging = stage == 4 and 0 < state.monster_hp < state.monster_max_hp * DRAGON_RAGE_RATE
    if frozen:
        add("FROZEN", "bold black on cyan")
    if raging:
        add("KERNEL PANIC", "bold white on red")
    if getattr(state, "monster_revived", False):
        add("RESPAWNED", "bold black on yellow")
    if state.monster_hp > 0 and stage in STAGES:
        _, _, base_attack, empowered_attack = STAGES[stage]
        if frozen:
            add("다음 공격: 멈춤", "cyan")
        elif getattr(state, "monster_is_empowered", False) or raging:
            add(f"다음 공격: 강화 {empowered_attack}", "bold bright_red")
        else:
            add(f"다음 공격: {base_attack}", "yellow")
    return badges


def _bonus_text(state):
    """상태에 전달된 강화 수치 중 0보다 큰 항목만 짧게 표시한다 (좁은 창에서도 잘리지 않게)."""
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


def _art_line_budget(state, spell_height, action_lines):
    """다른 패널 높이를 고려해 몬스터 그림에 쓸 줄 수를 정한다."""
    status_lines = 3 + 2  # 상태 칸: 3줄 + 테두리
    bottom_lines = max(LOG_LINES + 2, action_lines + 2)
    # +1: 화면 아래 마이크 상태 줄("듣는 중...") 자리. 없으면 창이 한 줄 밀려 맨 윗줄이 잘린다
    fixed = status_lines + spell_height + bottom_lines + 2 + 1
    return max(1, console.height - fixed)


def _compact_monster_art(monster_art, max_lines):
    """아트의 바깥 공백을 정리하고 표시 줄 수를 제한한다."""
    lines = monster_art.strip("\n").splitlines()
    if len(lines) <= max_lines:
        return "\n".join(lines)
    if max_lines == 1:
        return lines[0]
    return "\n".join((*lines[:max_lines - 1], "..."))


def render(state, monster_art, banner=None, logs=(), hit=False, prompt="",
           banner_style=None, art_style=None, player_hit=False):
    """전투 상태를 Rich 렌더러블로 만든다.
    banner_style, art_style, player_hit는 연출(ui.effects)용: 주문 칸 색, 몬스터 그림 색, 플레이어 피격 표시."""
    logs = list(logs)
    stage = getattr(state, "stage", 1)
    privilege = privilege_name(stage)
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

    cost_rows = _mana_cost_text(state, _action_width())
    action_lines = _action_lines(prompt, privilege, stage)
    spell_height = SPELL_LINES + 2 if banner_text else 3
    monster_art = _compact_monster_art(
        monster_art,
        _art_line_budget(state, spell_height, len(cost_rows) + len(action_lines)),
    )
    monster = Panel(
        Text(monster_art, style=art_style or ("bold bright_red" if hit else "bright_green"),
             justify="center", no_wrap=True, overflow="crop"),
        title=f"[bold bright_green] {state.monster_name} [/]",
        subtitle="[bold bright_red]HIT![/]" if hit else f"[dim] {TRAIT_HINTS.get(stage, 'ENEMY')} [/]",
        box=box.ASCII,
        border_style="bright_red" if hit else "bright_green",
        padding=(0, 1),
    )

    # 상태 칸: 왼쪽은 나(YOU), 오른쪽은 적(ENEMY). 높이는 늘 3줄 (STATUS_LINES)
    bar_width = max(8, console.width // 2 - 24)
    you = Table.grid(padding=(0, 1))
    you.add_column(no_wrap=True, overflow="crop")
    head = Text.assemble(("YOU ", "bold white"), (f" {privilege} ", "bold black on bright_green"))
    if state.shield:
        head.append("  ")
        head.append(" SHIELD ", style="bold black on bright_cyan")
    bonuses = _bonus_text(state)
    if bonuses:
        head.append("  " + " ".join(bonuses), style="green")
    you.add_row(head)
    you.add_row(_hp_bar("HP ", state.player_hp, state.player_max_hp, width=bar_width))
    player_mp = getattr(state, "player_mp", None)
    player_max_mp = getattr(state, "player_max_mp", None)
    if player_mp is not None and player_max_mp is not None:
        you.add_row(_hp_bar("MEM", player_mp, player_max_mp, color="bright_blue", width=bar_width))
    else:
        you.add_row(Text(""))

    enemy = Table.grid(padding=(0, 1))
    enemy.add_column(no_wrap=True, overflow="crop")
    enemy.add_row(Text.assemble(("ENEMY ", "bold white"),
                                (f"STAGE {stage}/{len(STAGES)}  TURN {state.turn}", "bright_green")))
    enemy.add_row(_hp_bar("HP ", state.monster_hp, state.monster_max_hp, width=bar_width))
    enemy.add_row(_enemy_badges(state, stage))

    status_grid = Table.grid(expand=True, padding=(0, 2))
    status_grid.add_column(ratio=1, overflow="crop")
    status_grid.add_column(ratio=1, overflow="crop")
    status_grid.add_row(you, enemy)
    status = Panel(
        status_grid,
        title="[bold bright_red] PLAYER HIT [/]" if player_hit else "[bold bright_green] BATTLE STATUS [/]",
        box=box.ASCII,
        border_style="bright_red" if player_hit else "bright_green",
        padding=(0, 1),
    )

    # 큰 글씨는 여러 줄 그대로 보여 주고, 창이 좁으면 줄마다 오른쪽만 자른다
    spell_text = Text(banner_text or "주문을 기다리는 중...", justify="center",
                      no_wrap=True, overflow="crop")
    if banner_text:
        spell_text.stylize(banner_style)
    else:
        spell_text.stylize("bright_green")
    spell = Panel(
        spell_text,
        title="[bold bright_green] SPELL | COMMAND [/]",
        box=box.ASCII,
        border_style="bright_red" if hit or state.player_hp <= 0 else "bright_green",
        height=spell_height,
        padding=(0, 1),
    )

    recent_logs = logs[-LOG_LINES:]
    log_content = Text(no_wrap=True, overflow="crop")
    if recent_logs:
        for index, log_line in enumerate(recent_logs):
            if index:
                log_content.append("\n")
            if "[FAIL]" in log_line or "마나가 부족하다" in log_line:
                style = "bold bright_red"
            elif "[WARN]" in log_line:
                style = "bold yellow"
            elif "[ OK ]" in log_line:
                style = "bold bright_green"
            else:
                style = "bright_green"
            log_content.append(log_line, style=style)
    else:
        log_content.append("전투 기록이 없습니다.", style="bright_green")
    prompt_lines = action_lines + list(cost_rows)
    log = Panel(
        log_content,
        title="[bold bright_green] BATTLE LOG | RECENT [/]",
        box=box.ASCII,
        border_style="bright_green",
        height=max(LOG_LINES, len(prompt_lines)) + 2,  # ACTION 칸과 높이를 맞춘다
        padding=(0, 1),
    )
    prompt_panel = Panel(
        Group(*prompt_lines),
        title="[bold bright_green] ACTION [/]",
        box=box.ASCII,
        border_style="bright_green",
        padding=(0, 1),
    )

    bottom = Table.grid(expand=True, padding=(0, 1))
    bottom.add_column(ratio=3, overflow="crop")
    bottom.add_column(ratio=2, overflow="crop")
    bottom.add_row(log, prompt_panel)

    return Group(monster, status, spell, bottom)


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
    show(test_state, test_art, logs=["[ OK ] PERMISSION GRANTED: guest → user"], prompt="")
