"""Overlay a style-prompt card on each Glimmer still.

Usage: python3 make_cards.py   (writes cards/out/NN-slug-card.png and a sheet)
"""
import os
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from styles import STYLES, COMMON

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(HERE, "out")
SERIF_B = "/usr/share/fonts/truetype/crosextra/Caladea-Bold.ttf"
SERIF = "/usr/share/fonts/truetype/crosextra/Caladea-Regular.ttf"
SERIF_I = "/usr/share/fonts/truetype/crosextra/Caladea-Italic.ttf"
MONO = "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Regular.ttf"
ACCENT = (255, 176, 92)


def wrap(draw, text, font, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if draw.textlength(trial, font=font) <= width:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def card(style):
    img = Image.open(os.path.join(ROOT, style["slug"], "out", "still.png")).convert("RGB")
    W, H = img.size
    m = 40
    side, vert = style["place"]
    narrow = side != "full"
    pad = 30 if narrow else 38
    cw = 540 if narrow else W - 2 * m
    tw = cw - 2 * pad
    x_card = {"full": m, "left": m, "right": W - m - cw}[side]

    f_label = ImageFont.truetype(MONO, 17 if narrow else 19)
    f_title = ImageFont.truetype(SERIF_B, 38 if narrow else 46)
    f_body = ImageFont.truetype(SERIF, 25 if narrow else 28)
    f_motion = ImageFont.truetype(SERIF_I, 21 if narrow else 24)
    f_foot = ImageFont.truetype(MONO, 15 if narrow else 17)
    lh_title, lh_body, lh_motion = (44, 32, 27) if narrow else (52, 36, 31)

    probe = ImageDraw.Draw(img)
    title = wrap(probe, style["name"], f_title, tw)
    body = wrap(probe, style["prompt"], f_body, tw)
    motion = wrap(probe, "For video: " + style["motion"], f_motion, tw)
    ch = (pad + 22 + 16 + len(title) * lh_title + 16 + len(body) * lh_body
          + 16 + len(motion) * lh_motion + 26 + 20 + pad)
    y0 = m if vert == "top" else H - m - ch
    box = (x_card, y0, x_card + cw, y0 + ch)

    region = img.crop(box).filter(ImageFilter.GaussianBlur(28))
    region = Image.blend(region, Image.new("RGB", region.size, (8, 9, 14)), 0.74)
    mask = Image.new("L", region.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, cw - 1, ch - 1), 24, fill=255)
    img.paste(region, box[:2], mask)

    d = ImageDraw.Draw(img)
    d.rounded_rectangle(box, 24, outline=(120, 120, 135), width=1)
    x, y = x_card + pad, y0 + pad
    d.text((x, y), f"GLIMMER  ·  STYLE {style['num']}", font=f_label, fill=(200, 200, 210))
    y += 22 + 16
    for line in title:
        d.text((x, y), line, font=f_title, fill=(250, 246, 238))
        y += lh_title
    y += 16
    for line in body:
        if "[SUBJECT]" in line:
            pre, post = line.split("[SUBJECT]", 1)
            d.text((x, y), pre, font=f_body, fill=(232, 228, 220))
            px = x + d.textlength(pre, font=f_body)
            d.text((px, y), "[SUBJECT]", font=f_body, fill=ACCENT)
            px += d.textlength("[SUBJECT]", font=f_body)
            d.text((px, y), post, font=f_body, fill=(232, 228, 220))
        else:
            d.text((x, y), line, font=f_body, fill=(232, 228, 220))
        y += lh_body
    y += 16
    for line in motion:
        d.text((x, y), line, font=f_motion, fill=(178, 178, 190))
        y += lh_motion
    y += 26
    d.line((x, y - 13, x + tw, y - 13), fill=(90, 90, 100), width=1)
    d.text((x, y), "Replace [SUBJECT] with your own scene.", font=f_foot, fill=(150, 150, 162))
    return img


def main():
    os.makedirs(OUT, exist_ok=True)
    thumbs = []
    for s in STYLES:
        im = card(s)
        im.save(os.path.join(OUT, f"{s['slug']}-card.png"))
        thumbs.append(im.resize((540, 675), Image.LANCZOS))
    sheet = Image.new("RGB", (540 * 5, 675))
    for i, t in enumerate(thumbs):
        sheet.paste(t, (i * 540, 0))
    sheet.save(os.path.join(OUT, "cards-sheet.jpg"), quality=90)


if __name__ == "__main__":
    main()
