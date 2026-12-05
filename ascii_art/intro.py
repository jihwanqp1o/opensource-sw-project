"""게임을 켜면 나오는 부팅 오프닝과, 끝났을 때의 엔딩 로그. 10초 안에 콘셉트(키보드 고장, 음성 명령)가 전달되게 한다.

문구와 분위기는 docs/CONCEPT.md의 "오프닝"을 따른다. 화면에 찍는 건 main.py가 한다.
"""

from rich.cells import cell_len

OK = "[bold bright_green][ OK ][/]"
FAIL = "[bold bright_red][FAIL][/]"


def _row(label, status, note=""):
    """'메모리 검사 ....... [ OK ] 설명' 한 줄. 한글은 화면에서 두 칸이라 칸 수를 세어 점선 끝을 맞춘다."""
    dots = "." * max(3, 24 - cell_len(label))
    return f"{label} {dots} {status}" + (f" {note}" if note else "")


def boot_lines() -> list[tuple[str, float]]:
    """(출력할 한 줄, 그 줄을 찍은 뒤 기다릴 초) 목록. 글자는 rich 색 표시를 쓸 수 있다."""
    return [
        ("[bright_green]VOICE SHELL BIOS v0.1[/]", 0.6),
        ("", 0.2),
        (_row("메모리 검사", FAIL, "오류 생물 4개체 감지"), 1.0),
        ("  - /home      메모리 누수 슬라임", 0.3),
        ("  - /tmp       버그 고블린", 0.3),
        ("  - /var/log   좀비 프로세스", 0.3),
        ("  - /root      [bold bright_red]커널 패닉 드래곤[/]", 0.8),
        (_row("키보드", FAIL, "응답 없음"), 1.0),
        (_row("마이크", OK), 0.8),
        ("", 0.2),
        ("[bold white]음성 명령 모드로 전환합니다.[/]", 0.8),
        ("[bold white]관리자님, 주문을 외쳐 시스템을 복구해 주세요.[/]", 1.8),
    ]



def ending_lines(won: bool) -> list[tuple[str, float]]:
    """엔딩 로그. 이기면 오프닝에서 고장 났던 것들이 하나씩 고쳐지고, 지면 커널 패닉으로 멈춘다."""
    if won:
        return [
            ("[bright_green]$ sudo systemctl restore --all[/]", 0.8),
            ("", 0.2),
            (_row("메모리 누수 정리", OK, "/home"), 0.4),
            (_row("버그 패치", OK, "/tmp"), 0.4),
            (_row("좀비 프로세스 회수", OK, "/var/log"), 0.4),
            (_row("커널 복구", OK, "/root"), 0.8),
            (_row("키보드", OK, "[bold bright_white]응답 확인![/]"), 1.0),
            ("", 0.2),
            ("[bold white]모든 오류 생물이 사라졌습니다. 터미널이 다시 숨을 쉽니다.[/]", 1.0),
            ("[bold bright_green]수고하셨습니다, 관리자님.[/]", 1.8),
        ]
    return [
        ("[bold bright_red]Kernel panic - not syncing: wizard process killed[/]", 0.8),
        ("", 0.2),
        (_row("관리자 마법사", FAIL, "응답 없음"), 0.6),
        (_row("오류 생물", FAIL, "시스템 장악 중"), 0.6),
        ("", 0.2),
        ("[bold white]시스템이 멈췄습니다. 재부팅 후 다시 도전하세요.[/]", 1.6),
    ]


if __name__ == "__main__":
    # 단독 실행: python -m ascii_art.intro  (오프닝이 한 줄씩 찍힌다)
    import time

    from rich.console import Console

    console = Console()
    for lines in (boot_lines(), ending_lines(True), ending_lines(False)):
        for line, delay in lines:
            console.print(line)
            time.sleep(delay)
        console.print("")
