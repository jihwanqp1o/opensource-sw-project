"""전투 밖 화면: 타이틀(메인), 주문 목록, 결과, LEVEL UP, 테스트 모드 표시줄. 받은 값만 보여 준다."""

from rich.align import Align
from rich import box
from rich.console import Group
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from ascii_art.spell_text import spell_banner
from ui.effects import SPELL_COLORS
from ui.screen import console, privilege_name

TITLE = "VOICE SHELL"
SUBTITLE = "터미널 속 마법사"
TAGLINE = "키보드가 고장 난 낡은 터미널. 목소리로 명령을 외쳐 시스템을 복구하세요."
GREEN = "bright_green"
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


def title_screen(demo=False, auto=False):
    """타이틀(메인) 화면. 메뉴 키는 main.py에서 받는다. demo=True면 오른쪽 아래에 빠른 모드, auto=True면 자동 시연 표시."""
    menu = Table.grid(padding=(0, 2))
    menu.add_row(Text("[Enter]", style="black on bright_green"), Text("시스템 복구 시작", style="white"))
    menu.add_row(Text("[H]", style="black on bright_green"), Text("주문 목록", style="white"))
    menu.add_row(Text("[Q]", style="black on bright_green"), Text("종료", style="white"))

    return _frame(Group(
        Align.center(Text(spell_banner(TITLE), style=f"bold {GREEN}")),
        Align.center(Text(SUBTITLE, style="bold white")),
        Align.center(Text(TAGLINE, style="dim green")),
        Align.center(menu),
    ), "[bold bright_green] admin@voice-shell:~ [/]",
       subtitle="[black on bright_cyan] AUTO DEMO | 컴퓨터가 혼자 플레이 [/]" if auto
       else "[bold bright_cyan] DEMO [/]" if demo else None)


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
                      "처음부터" if spell.starter else "상점")

    return _frame(Group(
        table,
        Align.center(Text(
            "주문을 말하고 잠깐 멈추면 인식됩니다. 마나는 몬스터 턴마다 10 회복.",
            style="dim green",
        )),
        Align.center(Text("[Enter] 돌아가기", style="bold bright_cyan")),
    ), "[bold bright_green] 주문 목록 | SPELL INDEX [/]")


def result_screen(won, stats):
    """전투 결과. stats: 걸린 초, 턴 수, 주문별 사용 횟수, 인식 성공·실패 횟수"""
    headline = "SYSTEM RESTORED" if won else "SEGMENTATION FAULT"
    color = GREEN if won else "bright_red"

    table = Table.grid(padding=(0, 2))
    table.add_column(style="white")
    table.add_column(style="bold bright_cyan")
    table.add_row("걸린 시간", f"{stats['seconds']:.0f}초")
    table.add_row("턴 수", str(stats["turns"]))
    used = ", ".join(f"{key} {n}회" for key, n in stats["spells"].most_common()) or "-"
    table.add_row("사용한 주문", used)
    total = stats["recognized"] + stats["missed"]
    table.add_row("명령 인식", f"{stats['recognized']}/{total}회" if total else "-")

    stage_line = (
        Align.center(Text(f"도달 스테이지   {stats['stage']}", style=f"bold {GREEN}"))
        if "stage" in stats else None
    )
    return _frame(Group(
        Align.center(Text(spell_banner(headline), style=f"bold {color}")),
        *([stage_line] if stage_line else []),
        Align.center(table),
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
        title_screen(),
        spell_list_screen(SPELLS),
        result_screen(True, {"seconds": 83, "turns": 5, "recognized": 5, "missed": 1,
                             "spells": Counter(fireball=3, shield=1, heal=1),
                             "stage": "4/4"}),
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
    for preview in previews:
        show_test_screen(preview)
