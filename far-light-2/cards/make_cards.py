"""Overlay a style-prompt card on each Far Light II still.

Usage: python3 make_cards.py   (writes cards/out/NN-slug-card.png and a sheet)
"""
import os
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from styles import STYLES

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(HERE, "out")
SERIF = "/usr/share/fonts/truetype/crosextra/Caladea-Regular.ttf"
SERIF_B = "/usr/share/fonts/truetype/crosextra/Caladea-Bold.ttf"
SERIF_I = "/usr/share/fonts/truetype/crosextra/Caladea-Italic.ttf"
MONO = "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Regular.ttf"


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
    m = 48                      # outer margin
    side, vert = style["place"]   # keep the lone figure visible
    narrow = side != "full"
    pad = 38 if narrow else 44
    cw = 600 if narrow else W - 2 * m
    tw = cw - 2 * pad
    x_card = {"full": m, "left": m, "right": W - m - cw}[side]

    f_label = ImageFont.truetype(MONO, 20 if narrow else 22)
    f_title = ImageFont.truetype(SERIF_B, 44 if narrow else 54)
    f_body = ImageFont.truetype(SERIF, 30 if narrow else 33)
    f_motion = ImageFont.truetype(SERIF_I, 25 if narrow else 27)
    f_foot = ImageFont.truetype(MONO, 18 if narrow else 20)

    probe = ImageDraw.Draw(img)
    body = wrap(probe, style["prompt"], f_body, tw)
    motion = wrap(probe, "For video: " + style["motion"], f_motion, tw)
    title = wrap(probe, style["name"], f_title, tw)
    lh_body, lh_motion = (40, 33) if narrow else (44, 36)
    lh_title = 52 if narrow else 60
    ch = (pad + 26 + 18 + len(title) * lh_title + 26 + len(body) * lh_body + 22
          + len(motion) * lh_motion + 30 + 24 + pad)
    if vert == "top":
        y0 = m
    elif vert == "bottom":
        y0 = H - m - ch
    else:
        y0 = int(vert * H - ch / 2)
    box = (x_card, y0, x_card + cw, y0 + ch)

    # frosted panel: blur what is behind the card, darken it, round the corners
    region = img.crop(box).filter(ImageFilter.GaussianBlur(28))
    shade = Image.new("RGB", region.size, (8, 9, 14))
    region = Image.blend(region, shade, 0.72)
    mask = Image.new("L", region.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, cw - 1, ch - 1), 26, fill=255)
    img.paste(region, box[:2], mask)

    d = ImageDraw.Draw(img)
    d.rounded_rectangle(box, 26, outline=(255, 255, 255, 60), width=1)
    x, y = x_card + pad, y0 + pad
    d.text((x, y), f"FAR LIGHT II  ·  STYLE {style['num']}", font=f_label, fill=(200, 200, 210))
    y += 26 + 18
    for line in title:
        d.text((x, y), line, font=f_title, fill=(250, 246, 238))
        y += lh_title
    y += 26
    for line in body:
        # draw [SUBJECT] in an accent colour
        if "[SUBJECT]" in line:
            pre, post = line.split("[SUBJECT]", 1)
            d.text((x, y), pre, font=f_body, fill=(232, 228, 220))
            px = x + d.textlength(pre, font=f_body)
            d.text((px, y), "[SUBJECT]", font=f_body, fill=(255, 176, 92))
            px += d.textlength("[SUBJECT]", font=f_body)
            d.text((px, y), post, font=f_body, fill=(232, 228, 220))
        else:
            d.text((x, y), line, font=f_body, fill=(232, 228, 220))
        y += lh_body
    y += 22
    for line in motion:
        d.text((x, y), line, font=f_motion, fill=(178, 178, 190))
        y += lh_motion
    y += 30
    d.line((x, y - 14, x + tw, y - 14), fill=(90, 90, 100), width=1)
    d.text((x, y), "Replace [SUBJECT] with your own scene.", font=f_foot, fill=(150, 150, 162))
    return img


def main():
    os.makedirs(OUT, exist_ok=True)
    thumbs = []
    for s in STYLES:
        if not os.path.exists(os.path.join(ROOT, s["slug"], "out", "still.png")):
            continue
        im = card(s)
        im.save(os.path.join(OUT, f"{s['slug']}-card.png"))
        thumbs.append(im.resize((540, 960), Image.LANCZOS))
    sheet = Image.new("RGB", (540 * 3, 960 * 2))
    for i, t in enumerate(thumbs):
        sheet.paste(t, ((i % 3) * 540, (i // 3) * 960))
    sheet.save(os.path.join(OUT, "cards-sheet.jpg"), quality=90)


if __name__ == "__main__":
    main()
