"""전투 밖 화면: 타이틀(메인), 미션 안내, 스테이지 소개, 주문 목록, 결과, LEVEL UP, 테스트 모드 표시줄. 받은 값만 보여 준다."""

from rich.align import Align
from rich import box
from rich.console import Group
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from ascii_art.spell_text import spell_banner
from ui.effects import SPELL_COLORS
from battle.engine import STAGES
from ui.screen import STAGE_PATHS, TRAIT_HINTS, colored_art, console, privilege_name, route_line

TITLE = "VOICE SHELL"
SUBTITLE = "터미널 속 마법사"
TAGLINE = "키보드가 고장 난 낡은 터미널. 목소리로 명령을 외쳐 시스템을 복구하세요."
GOAL = "오류 생물 4마리를 물리치고 /root 를 되찾아 시스템을 복구하라"
GREEN = "bright_green"
# 스테이지 소개 카드에 나오는 몬스터 대사 (docs/CONCEPT.md "몬스터 대사")
MONSTER_LINES = {
    1: "꾸르륵... 메모리를... 조금만... 더 줘...",
    2: "키히히! 가끔 빗나가는 건 버그가 아니라 기능이라고!",
    3: "kill 해도... 소용없다... 나는... 다시... 일어난다...",
    4: "SYSTEM HALTED. 이 /root 는 이제 나의 둥지다.",
}
FRAME_WIDTH = 92


def _frame(content, title, border_style=GREEN, subtitle=None):
    """화면을 비우고 고정 너비 프레임을 중앙에 배치한다. 높이는 내용만큼 (고정하면 방 그림과 안내가 잘린다)."""
    console.clear()
    panel = Panel(
        content,
        title=title,
        subtitle=subtitle,
        border_style=border_style,
        box=box.ASCII,  # 이중선·굵은 선 문자는 한국어 콘솔에서 두 칸으로 그려져 테두리가 어긋난다
        width=FRAME_WIDTH,
        padding=(1, 3),
    )
    # 창 높이를 알려 줘야 세로 가운데에 놓인다 (-1: 맨 아래 입력 줄 자리). 창보다 길면 잘리지 않게 그대로 둔다
    room = console.height - 1
    fits = len(console.render_lines(panel, console.options.update(width=FRAME_WIDTH), pad=False)) <= room
    return Align.center(panel, vertical="middle", height=room if fits else None)


def _trait(stage):
    """TRAIT_HINTS의 "특징 | 메모리 누수: 몬스터 턴마다 체력 +5"에서 설명 부분만"""
    return TRAIT_HINTS.get(stage, "").split(": ", 1)[-1]


def title_screen(demo=False, auto=False, reveal=None):
    """타이틀(메인) 화면. 메뉴 키는 main.py에서 받는다. demo=True면 오른쪽 아래에 빠른 모드, auto=True면 자동 시연 표시.
    reveal: 등장 연출용. 큰 글씨를 왼쪽부터 그만큼만(0~1) 보여 주고, 다 보이기 전에는 메뉴를 숨긴다."""
    banner = spell_banner(TITLE)
    if reveal is not None and reveal < 1:
        lines = banner.splitlines()
        cut = int(max(len(line) for line in lines) * reveal)
        # 아직 안 보이는 칸은 빈칸, 경계에는 커서처럼 _ 를 둔다
        banner = "\n".join(line[:cut].ljust(cut) + ("_" if index == len(lines) - 1 else " ") for index, line in enumerate(lines))
        return _frame(Group(
            Align.center(Text(banner, style=f"bold {GREEN}")),
            Align.center(Text("booting voice shell ...", style="dim green")),
        ), "[bold bright_green] admin@voice-shell:~ [/]")
    menu = Table.grid(padding=(0, 2))
    menu.add_row(Text("[Enter]", style="black on bright_green"), Text("시스템 복구 시작", style="white"))
    menu.add_row(Text("[H]", style="black on bright_green"), Text("주문 목록", style="white"))
    menu.add_row(Text("[G]", style="black on bright_green"), Text("도감 (주문 연출과 몬스터 보기)", style="white"))
    menu.add_row(Text("[Q]", style="black on bright_green"), Text("종료", style="white"))

    goal = Text(justify="center")
    goal.append(" 목표 ", style="black on bright_yellow")
    goal.append(f" {GOAL}", style="bold bright_yellow")
    return _frame(Group(
        Align.center(Text(banner, style=f"bold {GREEN}")),
        Align.center(Text(SUBTITLE, style="bold white")),
        Align.center(Text(TAGLINE, style="dim green")),
        Text(""),
        goal,
        route_line(1, -1),
        Text(""),
        Align.center(menu),
    ), "[bold bright_green] admin@voice-shell:~ [/]",
       subtitle="[black on bright_cyan] AUTO DEMO | 컴퓨터가 혼자 플레이 [/]" if auto
       else "[bold bright_cyan] DEMO [/]" if demo else None)


def mission_screen(auto=False):
    """시작 전 미션 안내: 목표, 4연전 지도(경로, 몬스터, 특징, 처치 후 권한), 플레이 방법."""
    route = Table(box=box.ASCII, border_style="green", header_style="bold bright_green", padding=(0, 1))
    route.add_column("STAGE", justify="center", no_wrap=True)
    route.add_column("경로", style="bright_cyan", no_wrap=True)
    route.add_column("오류 생물", style="bold white", no_wrap=True)
    route.add_column("특징", style="yellow")
    route.add_column("처치하면", style="green", no_wrap=True)
    for stage, (name, _, _, _) in STAGES.items():
        boss = stage == len(STAGES)
        route.add_row(f"{stage}" + (" BOSS" if boss else ""), STAGE_PATHS.get(stage, ""),
                      Text(name, style="bold bright_red" if boss else "bold white"), _trait(stage),
                      "시스템 복구!" if boss else f"{privilege_name(stage + 1)} 권한")

    steps = Table.grid(padding=(0, 1))
    steps.add_column(style="black on bright_green", no_wrap=True)
    steps.add_column(style="white")
    steps.add_row(" 1 ", "화면 아래 COMMAND 칸의 주문을 마이크에 외친다 (예: fireball)")
    steps.add_row(" 2 ", "주문마다 MP가 든다. 몬스터 HP를 0으로 만들면 처치")
    steps.add_row(" 3 ", "처치하면 LEVEL UP! 보상 카드를 one / two / three 로 골라 강해진다")
    steps.add_row(" 4 ", "내 HP가 0이 되면 SEGMENTATION FAULT (패배)")

    goal = Text(justify="center")
    goal.append(" 목표 ", style="black on bright_yellow")
    goal.append(f" {GOAL}", style="bold bright_yellow")
    return _frame(Group(
        Align.center(Text(spell_banner("MISSION"), style=f"bold {GREEN}")),
        goal,
        Text(""),
        Align.center(route),
        Text(""),
        Align.center(steps),
        Text(""),
        Align.center(Text("잠시 후 출동합니다..." if auto else "[Enter] 출동", style="bold bright_cyan")),
    ), "[bold bright_green] MISSION BRIEFING [/]")


def stage_intro_screen(stage, art=""):
    """스테이지 시작 카드: 큰 STAGE 번호, 진행도, 이동한 경로, 몬스터 이름과 그림, 특징."""
    name = STAGES[stage][0]
    boss = stage == len(STAGES)
    color = "bright_red" if boss else GREEN
    head = Text(justify="center")
    head.append(f"$ cd {STAGE_PATHS.get(stage, '~')}", style="bright_cyan")
    appear = Text(justify="center")
    appear.append(name, style=f"bold {'bright_red' if boss else 'bright_white'}")
    appear.append(" 이(가) 나타났다!", style="white")
    line = Text(f'"{MONSTER_LINES.get(stage, "")}"', style="italic bright_magenta", justify="center")
    trait = Text(justify="center")
    trait.append(" 특징 ", style="black on yellow")
    trait.append(f" {_trait(stage)}", style="yellow")
    return _frame(Group(
        Align.center(Text(spell_banner(f"STAGE {stage}"), style=f"bold {color}")),
        *([Align.center(Text(" WARNING: BOSS ", style="bold white on red"))] if boss else []),
        route_line(stage),
        Text(""),
        head,
        appear,
        line,
        Align.center(colored_art(art)) if art else Text(""),
        trait,
    ), f"[bold {color}] STAGE {stage}/{len(STAGES)} | {STAGE_PATHS.get(stage, '')} [/]", border_style=color)


def spell_list_screen(spells):
    """주문마다 말하는 법, 마나, 효과, 얻는 방법을 보여 준다."""
    table = Table(
        border_style="bright_cyan",
        header_style="bold bright_green",
        expand=True,
        box=box.ASCII,
        padding=(0, 1),
    )
    table.add_column("주문", style="bold bright_green", no_wrap=True)
    table.add_column("말하는 법", style="bright_cyan")
    table.add_column("MP", justify="right", style="bold bright_yellow", no_wrap=True)
    table.add_column("효과", style="white")
    table.add_column("얻는 법", style="dim green", no_wrap=True)
    for spell in spells.values():
        # 주문 이름은 전투 연출과 같은 색 (ui.effects.SPELL_COLORS)
        name = Text(spell.display, style=f"bold {SPELL_COLORS.get(spell.key, GREEN)}")
        table.add_row(name, " / ".join(spell.phrases), str(spell.mana_cost), spell.desc,
                      "처음부터" if spell.starter else "LEVEL UP")

    return _frame(Group(
        table,
        Align.center(Text(
            "주문을 말하고 잠깐 멈추면 인식됩니다. 마나는 몬스터 턴마다 10 회복.",
            style="dim green",
        )),
        Align.center(Text("[Enter] 돌아가기", style="bold bright_cyan")),
    ), "[bold bright_green] 주문 목록 | SPELL INDEX [/]")


def pause_screen(state, total_stages):
    """전투 중 메뉴(일시정지): 지금 상황 한 줄과 메뉴. 키는 main.py의 pause_menu가 받는다."""
    status = Text(justify="center")
    status.append(f" STAGE {state.stage}/{total_stages} ", style="black on bright_green")
    status.append(f"  {state.monster_name}  ", style="bold white")
    status.append(f"HP {state.monster_hp}/{state.monster_max_hp}", style="bright_red")
    me = Text(justify="center")
    me.append(f"마법사 {privilege_name(state.stage)}  ", style="bold bright_green")
    me.append(f"HP {state.player_hp}/{state.player_max_hp}  ", style="bright_green")
    me.append(f"MP {state.player_mp}/{state.player_max_mp}", style="bright_blue")

    keys = Table.grid(padding=(0, 2))
    for key, label in (("[Enter]", "계속하기"), ("[H]", "주문 목록"), ("[G]", "도감 (주문 연출과 몬스터 보기)"),
                       ("[T]", "시작 화면으로 (이번 판은 끝남)"), ("[Q]", "게임 종료")):
        keys.add_row(Text(key, style="black on bright_green"), Text(label, style="white"))
    return _frame(Group(
        Align.center(Text(spell_banner("PAUSE"), style=f"bold {GREEN}")),
        Text(""),
        status,
        me,
        Text(""),
        Align.center(keys),
        Text(""),
        Align.center(Text("전투 중 메뉴: 마이크 모드는 Esc, 키보드 모드는 menu 입력", style="dim green")),
    ), "[bold bright_green] MENU | 일시정지 [/]")


# 도감에서 몬스터를 고르면 보여 주는 특징 행동 (main.py의 gallery_monster가 이 순서대로 재현한다)
GALLERY_MONSTER_SHOWS = {
    1: "공격 + 메모리 누수로 체력 회복",
    2: "공격 다음 턴에 빗나감 (버그)",
    3: "쓰러졌다가 되살아남",
    4: "체력 30% 아래 폭주 공격",
}


def gallery_screen(spells, monster_words, back="시작 화면으로"):
    """도감: 주문(1~8)과 오류 생물(9~12) 목록. 번호나 이름을 입력하면 main.py가 전투 화면에서 연출을 보여 준다.
    monster_words: {스테이지: 입력할 영어 이름} (예: {1: "slime"}), back: Enter를 누르면 돌아갈 곳 안내"""
    spell_table = Table(box=box.ASCII, border_style="bright_cyan", header_style="bold bright_green",
                        expand=True, padding=(0, 1))
    spell_table.add_column("번호", justify="right", style="bold bright_white", no_wrap=True)
    spell_table.add_column("주문", no_wrap=True)
    spell_table.add_column("MP", justify="right", style="bold bright_yellow", no_wrap=True)
    spell_table.add_column("효과", style="white")
    spell_table.add_column("얻는 법", style="dim green", no_wrap=True)
    for number, spell in enumerate(spells.values(), 1):
        spell_table.add_row(str(number), Text(spell.display, style=f"bold {SPELL_COLORS.get(spell.key, GREEN)}"),
                            str(spell.mana_cost), spell.desc, "처음부터" if spell.starter else "LEVEL UP")

    monster_table = Table(box=box.ASCII, border_style="bright_red", header_style="bold bright_green",
                          expand=True, padding=(0, 1))
    monster_table.add_column("번호", justify="right", style="bold bright_white", no_wrap=True)
    monster_table.add_column("이름", style="bright_cyan", no_wrap=True)
    monster_table.add_column("오류 생물", style="bold white", no_wrap=True)
    monster_table.add_column("보여 주는 것", style="yellow")
    for stage, (name, _, _, _) in STAGES.items():
        boss = " (BOSS)" if stage == len(STAGES) else ""
        monster_table.add_row(str(len(spells) + stage), monster_words.get(stage, ""), name + boss,
                              GALLERY_MONSTER_SHOWS.get(stage, ""))

    keys = Table.grid(padding=(0, 2))
    keys.add_row(Text("[번호/이름]", style="black on bright_green"), Text("하나 골라 보기 (예: 3, meteor, dragon)", style="white"))
    keys.add_row(Text("[A]", style="black on bright_green"), Text("전부 차례로 자동 재생 (발표용)", style="white"))
    keys.add_row(Text("[Enter]", style="black on bright_green"), Text(back, style="white"))
    return _frame(Group(
        Text(" 주문 SPELLS ", style="black on bright_cyan"),
        spell_table,
        Text(""),
        Text(" 오류 생물 MONSTERS ", style="black on bright_red"),
        monster_table,
        Text(""),
        Align.center(keys),
    ), "[bold bright_green] 도감 | GALLERY [/]")


# 랭크별 색과 한마디 (기준은 main.py의 RANKS)
RANK_STYLES = {
    "S": ("bright_yellow", "완벽한 영창! 전설의 관리자"),
    "A": ("bright_green", "훌륭해요. 거의 다 한 번에 알아들었어요"),
    "B": ("bright_cyan", "복구 성공! 더 또렷하게 외치면 S도 가능"),
    "C": ("bright_red", "다음에는 heal 과 shield 를 섞어 보세요"),
}


def _rank_rows(grade):
    """결과 화면의 큰 RANK 글씨와 한마디. grade가 없으면 빈 목록."""
    if not grade:
        return []
    color, comment = RANK_STYLES.get(grade, ("white", ""))
    return [
        Text(""),
        Align.center(Text(spell_banner(f"RANK {grade}"), style=f"bold {color}")),
        Align.center(Text(comment, style=f"bold {color}")),
        Align.center(Text("S: 인식률 90% + 체력 50% 이상 / A: 인식률 75% + 체력 25% 이상", style="dim white")),
    ]


def result_screen(won, stats):
    """전투 결과. stats: 걸린 초, 턴 수, 주문별 사용 횟수, 인식 성공·실패 횟수"""
    headline = "SYSTEM RESTORED" if won else "SEGMENTATION FAULT"
    color = GREEN if won else "bright_red"

    table = Table.grid(padding=(0, 2))
    table.add_column(style="white")
    table.add_column(style="bold bright_cyan")
    table.add_row("걸린 시간", f"{stats['seconds']:.0f}초")
    table.add_row("턴 수", str(stats["turns"]))
    # 많이 쓴 4개만 보여 주고 나머지는 개수만 (한 줄에 들어가게)
    common = stats["spells"].most_common()
    used = ", ".join(f"{key} {n}회" for key, n in common[:4]) or "-"
    if len(common) > 4:
        used += f" 외 {len(common) - 4}종"
    table.add_row("사용한 주문", used)
    total = stats["recognized"] + stats["missed"]
    table.add_row("명령 인식", f"{stats['recognized']}/{total}회" if total else "-")
    if "hp_left" in stats:
        table.add_row("남은 체력", stats["hp_left"])

    stage_line = (
        Align.center(Text(f"도달 스테이지   {stats['stage']}", style=f"bold {GREEN}"))
        if "stage" in stats else None
    )
    reached = int(str(stats.get("stage", "1")).split("/")[0])
    cleared = len(STAGES) if won else reached - 1
    story = ("커널 패닉 드래곤 제거 완료. root 권한을 되찾았습니다." if won
             else f"{STAGE_PATHS.get(reached, '~')} 에서 쓰러졌습니다. 다시 도전하세요!")
    return _frame(Group(
        Align.center(Text(spell_banner(headline), style=f"bold {color}")),
        Align.center(Text(story, style=f"bold {'bright_white' if won else 'bright_red'}")),
        route_line(reached, cleared if cleared else -1),
        Text(""),
        *([stage_line] if stage_line else []),
        Align.center(table),
        *_rank_rows(stats.get("rank")),
        Align.center(Text("[Enter] 타이틀로", style="bold bright_cyan")),
    ), f"[bold {color}] SYSTEM REPORT [/]", border_style=color)


# 보상 카드를 고를 때 외치는 말 (Vosk 영어 모델 어휘에 있는 단어). 키보드로는 1/2/3
CARD_WORDS = ("one", "two", "three")


def level_up_screen(state, before, cards, total_stages, next_target="", selected=None):
    """몬스터를 쓰러뜨린 뒤의 LEVEL UP 화면: 권한 상승, 능력치 이전 -> 지금, 보상 카드, 다음 목적지.
    before: 레벨업 전 {"player_max_hp", "player_hp", "player_max_mp", "player_mp"},
    cards: battle.engine.get_reward_cards(state), selected: 고른 카드 번호(0부터, 고른 뒤 잠깐 보여 줄 때)."""
    stage = state.stage
    head = Text(justify="center")
    head.append("권한 상승   ", style="white")
    head.append(privilege_name(stage), style="green")
    head.append("  ->  ", style="white")
    head.append(privilege_name(stage + 1), style=f"bold {GREEN}")

    stats = Table.grid(padding=(0, 3))
    for _ in range(4):
        stats.add_column(justify="right")
    rows = (("최대 HP", "player_max_hp"), ("HP", "player_hp"), ("최대 MP", "player_max_mp"), ("MP", "player_mp"))
    for label, key in rows:
        old, new = before[key], getattr(state, key)
        stats.add_row(Text(label, style="white"), Text(str(old), style="green"), Text("->", style="green"),
                      Text(f"{new}" + (f"  (+{new - old})" if new > old else ""),
                           style=f"bold {GREEN}" if new > old else "green"))

    card_row = Table.grid(padding=(0, 2))
    panels = []
    for index, (_, title, desc) in enumerate(cards):
        chosen = selected == index
        body = Group(Text(title, style="bold bright_white", justify="center"),
                     Text(desc, style="white", justify="center"))
        panels.append(Panel(
            body,
            title=f"[bold {'bright_white' if chosen else GREEN}] [{index + 1}] {CARD_WORDS[index].upper()} [/]",
            subtitle="[bold bright_white] 선택! [/]" if chosen else None,
            box=box.ASCII, width=26, height=6, padding=(0, 1),
            border_style="bold bright_white" if chosen else ("green" if selected is not None else GREEN),
        ))
        card_row.add_column()
    card_row.add_row(*panels)

    words = " / ".join(CARD_WORDS[:len(cards)])
    numbers = " / ".join(str(i + 1) for i in range(len(cards)))
    return _frame(Group(
        Align.center(Text(spell_banner("LEVEL UP"), style=f"bold {GREEN}")),
        Text(""),
        Align.center(head),
        Align.center(Text(f"[ OK ] {state.monster_name} 처치   STAGE {stage}/{total_stages} CLEAR",
                          style="green")),
        Text(""),
        Align.center(stats),
        Text(""),
        Align.center(Text("보상을 하나 고르세요", style="bold bright_white")),
        Align.center(Text(f"{words} 를 외치거나 {numbers} 입력 후 Enter", style="bright_cyan")),
        Align.center(card_row),
        Align.center(Text(f"다음 목적지: {next_target}", style="green")) if next_target else Text(""),
    ), "[bold bright_green] LEVEL UP [/]")


def test_banner(state, input_mode):
    """테스트 모드에서 화면 맨 위에 붙는 한 줄. 시연 화면과 한눈에 구분된다."""
    stage = f" | 스테이지 {state.stage}" if hasattr(state, "stage") else ""
    return Text(
        f" TEST MODE{stage} | 입력: {input_mode} | 플레이어 {state.player_hp}/{state.player_max_hp}"
        + (f" | 마나 {state.player_mp}/{state.player_max_mp}" if hasattr(state, "player_mp") else "")
        + f" | 몬스터 {state.monster_hp}/{state.monster_max_hp} | 턴 {state.turn}"
        f" | 실드 {'ON' if state.shield else 'OFF'} ",
        style="black on yellow",
    )


if __name__ == "__main__":
    # 단독 실행: python -m ui.menu  (화면 예시를 차례로 출력)
    from collections import Counter
    from types import SimpleNamespace

    from battle.spells import SPELLS

    def show_test_screen(renderable):
        console.clear()
        console.print(renderable)

    previews = [
        title_screen(reveal=0.5),
        title_screen(),
        mission_screen(),
        stage_intro_screen(1, "  .---.\n ( o o )\n  '---'"),
        stage_intro_screen(4),
        spell_list_screen(SPELLS),
        result_screen(True, {"seconds": 83, "turns": 5, "recognized": 5, "missed": 1,
                             "spells": Counter(fireball=3, shield=1, heal=1),
                             "stage": "4/4", "hp_left": "70/130", "rank": "A"}),
        result_screen(False, {"seconds": 40, "turns": 4, "recognized": 3, "missed": 1,
                              "spells": Counter(fireball=3), "stage": "2/4", "rank": "C"}),
    ]
    previews.append(level_up_screen(
        SimpleNamespace(stage=1, monster_name="슬라임", player_max_hp=110, player_hp=90,
                        player_max_mp=60, player_mp=45),
        {"player_max_hp": 100, "player_hp": 50, "player_max_mp": 50, "player_mp": 15},
        [("ice", "새 주문: ice", "MP 15 | 프로세스 일시정지"),
         ("1", "공격 강화", "모든 공격 주문 데미지 +10"),
         ("3", "마력 강화", "힐 +15, 크리티컬 +15%, 최대 마나 +10")],
        4, "/tmp | 버그 고블린 (STAGE 2/4)",
    ))
    previews.append(pause_screen(
        SimpleNamespace(stage=2, monster_name="버그 고블린", monster_hp=40, monster_max_hp=70,
                        player_hp=80, player_max_hp=110, player_mp=30, player_max_mp=60), 4))
    for preview in previews:
        show_test_screen(preview)
