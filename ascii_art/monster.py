"""몬스터 이미지를 아스키 문자로 바꾼다. 글자마다 그림의 원래 색도 함께 담는다."""
from PIL import Image

# 어두운 픽셀부터 밝은 픽셀 순서. 공백이 없어서 검은 테두리도 (흐린 색 글자로) 형체가 남는다
CHARS = ".:-=+*#%@"
MIN_BRIGHT = 90  # 검은 바탕에서도 보이도록, 이보다 어두운 색은 이 밝기까지 끌어올린다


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
    box = img.getbbox()  # 투명한 여백은 잘라 내서 그림이 칸을 꽉 채우게 한다
    if box:
        img = img.crop(box)
    # 터미널 글자는 세로로 길어서 높이를 절반 정도로 줄여야 비율이 맞는다
    height = max(1, int(img.height / img.width * width * 0.5))
    img = img.resize((width, height))

    lines, colors = [], []
    for y in range(height):
        row, row_colors = "", []
        for x in range(width):
            r, g, b, a = img.getpixel((x, y))
            if a < 128:  # 투명한 부분은 공백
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
