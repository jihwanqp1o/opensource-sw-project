"""몬스터 이미지를 아스키 문자로 바꾼다. 글자마다 그림의 원래 색도 함께 담는다."""
from PIL import Image

# 픽셀 하나 = 글자 하나. 명암은 글자 색이 보여 주므로 기호는 촘촘한 # 하나로 통일한다
# (밝기마다 . : = 처럼 다른 기호를 쓰면 작은 그림에서 점이 흩뿌려진 것처럼 지저분해진다).
# 여러 기호를 쓰고 싶으면 어두운 것부터 밝은 것 순서로 적는다. 예: ".:-=+*#%@"
CHARS = "#"
MIN_BRIGHT = 90  # 검은 바탕에서도 보이도록, 이보다 어두운 색은 이 밝기까지 끌어올린다
BLACK = 24  # 이보다 어두운 픽셀(픽셀 그림의 검은 테두리, 바닥 그림자)은 빈칸. 검은 화면에서는 빈칸이 곧 테두리다


class MonsterArt(str):
    """아스키 그림 문자열. 보통 str처럼 쓰고, colors에는 줄마다 글자별 색("#rrggbb", 빈칸은 None)이 들어 있다.
    연출(ui.effects)이 글자를 바꾸거나 밀어도 colors를 함께 옮기면 원래 색을 유지할 수 있다."""

    def __new__(cls, text, colors=()):
        art = super().__new__(cls, text)
        art.colors = [list(row) for row in colors]
        return art


def _visible(r, g, b):
    """어두운 색을 같은 색감으로 밝혀 검은 화면에서도 보이게 한 "#rrggbb"."""
    top = max(r, g, b)
    if top < MIN_BRIGHT:
        if top == 0:
            r = g = b = top = 1
        scale = MIN_BRIGHT / top
        r, g, b = (min(255, int(v * scale)) for v in (r, g, b))
    return f"#{r:02x}{g:02x}{b:02x}"


def image_to_ascii(path, width=40) -> str:
    img = Image.open(path).convert("RGBA")
    # 투명하거나 검은 여백은 잘라 내서 그림이 칸을 꽉 채우게 한다
    shown = Image.new("L", img.size)
    shown.putdata([255 if a >= 128 and max(r, g, b) >= BLACK else 0 for r, g, b, a in img.getdata()])
    box = shown.getbbox()
    if box:
        img = img.crop(box)
    # 터미널 글자는 세로로 길어서 높이를 절반 정도로 줄여야 비율이 맞는다
    height = max(1, int(img.height / img.width * width * 0.5))
    # 작은 픽셀 그림을 키울 때는 픽셀 경계가 번지지 않게 가장 가까운 픽셀을 쓴다
    img = img.resize((width, height), Image.NEAREST if img.width < width else Image.BOX)

    lines, colors = [], []
    for y in range(height):
        row, row_colors = "", []
        for x in range(width):
            r, g, b, a = img.getpixel((x, y))
            if a < 128 or max(r, g, b) < BLACK:  # 투명한 부분과 검은 테두리는 공백
                row += " "
                row_colors.append(None)
                continue
            brightness = (r * 299 + g * 587 + b * 114) // 1000  # 0~255
            row += CHARS[brightness * (len(CHARS) - 1) // 255]
            row_colors.append(_visible(r, g, b))
        # 오른쪽 공백을 자르지 않는다: 줄 길이가 같아야 화면 가운데 정렬에서 줄끼리 어긋나지 않는다
        lines.append(row)
        colors.append(row_colors)
    return MonsterArt("\n".join(lines), colors)


if __name__ == "__main__":
    # 단독 실행: python -m ascii_art.monster  (그림 파일의 색으로 칠해서 보여 준다)
    from rich.console import Console
    from rich.text import Text

    import config

    art = image_to_ascii(config.MONSTER_IMAGE, config.MONSTER_ART_WIDTH)
    text = Text()
    for line, row in zip(art.split("\n"), art.colors):
        for ch, color in zip(line, row):
            text.append(ch, style=color)
        text.append("\n")
    Console().print(text)
