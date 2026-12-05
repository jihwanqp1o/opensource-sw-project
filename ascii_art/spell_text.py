"""주문 이름을 큰 아스키 글씨로 만든다. pyfiglet 글꼴에는 한글이 없으므로 영어만 넣는다."""
import pyfiglet

# standard 같은 글꼴은 \ 를 많이 쓰는데, 한국어 Windows 콘솔 글꼴은 \ 를 ₩로 그려 글자가 깨져 보인다.
# clr4x6은 #만으로 그려서 어느 콘솔에서나 같게 보인다 (5줄)
FONT = "clr4x6"


def spell_banner(text) -> str:
    return pyfiglet.figlet_format(text, font=FONT).rstrip()


if __name__ == "__main__":
    # 단독 실행: python -m ascii_art.spell_text
    print(spell_banner("FIREBALL"))
