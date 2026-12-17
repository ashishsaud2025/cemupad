"""Draws docs/cemupad.ico and docs/cemupad-icon.png. Run: python tools/make_icon.py"""
from pathlib import Path
from PIL import Image, ImageDraw

S, K = 1024, 4                      # final size, supersampling factor
BG, EDGE = (22, 27, 33), (42, 50, 60)
TEAL, DARK = (62, 201, 176), (11, 31, 27)


def draw(size=S * K):
    f = size / 1024
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, size - 1, size - 1], 224 * f, fill=EDGE)
    d.rounded_rectangle([14 * f, 14 * f, size - 15 * f, size - 15 * f], 212 * f, fill=BG)

    body = Image.new("L", (size, size), 0)
    b = ImageDraw.Draw(body)
    b.rounded_rectangle([170 * f, 330 * f, 854 * f, 640 * f], 150 * f, fill=255)
    for cx in (290, 734):                       # grips
        b.ellipse([(cx - 150) * f, 440 * f, (cx + 150) * f, 800 * f], fill=255)
    b.rounded_rectangle([250 * f, 270 * f, 380 * f, 370 * f], 40 * f, fill=255)   # left bumper
    b.rounded_rectangle([644 * f, 270 * f, 774 * f, 370 * f], 40 * f, fill=255)   # right bumper
    img.paste(Image.new("RGBA", (size, size), TEAL), (0, 0), body)

    d = ImageDraw.Draw(img)
    # d-pad
    cx, cy, arm, th = 320, 510, 78, 52
    d.rounded_rectangle([(cx - arm) * f, (cy - th / 2) * f, (cx + arm) * f, (cy + th / 2) * f], 14 * f, fill=DARK)
    d.rounded_rectangle([(cx - th / 2) * f, (cy - arm) * f, (cx + th / 2) * f, (cy + arm) * f], 14 * f, fill=DARK)
    # face buttons
    for x, y in ((704, 440), (770, 510), (704, 580), (638, 510)):
        d.ellipse([(x - 30) * f, (y - 30) * f, (x + 30) * f, (y + 30) * f], fill=DARK)
    # centre pills
    for x in (452, 572):
        d.rounded_rectangle([(x - 24) * f, 484 * f, (x + 24) * f, 536 * f], 22 * f, fill=DARK)
    return img.resize((1024, 1024), Image.LANCZOS)


if __name__ == "__main__":
    out = Path(__file__).resolve().parents[1] / "docs"
    icon = draw()
    icon.save(out / "cemupad-icon.png")
    icon.save(out / "cemupad.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
