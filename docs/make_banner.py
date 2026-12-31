"""Build the README banner (docs/banner.png) and icon (docs/icon.png) from the tube artwork.

Usage:
  python3 docs/make_banner.py <source.webp>
"""
import sys
from collections import deque

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = "docs"
AVENIR = "/System/Library/Fonts/Avenir Next.ttc"


def font(size, face=0):
    return ImageFont.truetype(AVENIR, size, index=face)  # 0 Bold, 2 Demi Bold, 5 Medium, 7 Regular, 8 Heavy


def cutout(src: Image.Image) -> Image.Image:
    """Make the near-white background transparent by flood filling from the edges."""
    im = src.convert("RGBA")
    w, h = im.size
    px = im.load()
    seen = bytearray(w * h)
    q = deque()

    def is_bg(x, y):
        r, g, b, a = px[x, y]
        return a < 8 or (r > 238 and g > 238 and b > 238 and max(r, g, b) - min(r, g, b) < 16)

    for x in range(w):
        for y in (0, h - 1):
            if is_bg(x, y) and not seen[y * w + x]:
                seen[y * w + x] = 1
                q.append((x, y))
    for y in range(h):
        for x in (0, w - 1):
            if is_bg(x, y) and not seen[y * w + x]:
                seen[y * w + x] = 1
                q.append((x, y))
    while q:
        x, y = q.popleft()
        r, g, b, _ = px[x, y]
        px[x, y] = (r, g, b, 0)
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < w and 0 <= ny < h and not seen[ny * w + nx] and is_bg(nx, ny):
                seen[ny * w + nx] = 1
                q.append((nx, ny))
    # soften the cut edge slightly
    return im


def make_icon(src: Image.Image) -> Image.Image:
    im = cutout(src)
    bbox = im.getbbox()
    im = im.crop(bbox)
    return im


def gradient_bg(w, h):
    base = Image.new("RGBA", (w, h))
    # vertical dark gradient with subtle color cast
    top = (18, 2, 4)
    bottom = (58, 6, 10)
    px = base.load()
    for y in range(h):
        t = y / max(1, h - 1)
        c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)) + (255,)
        for x in range(w):
            px[x, y] = c
    # colored glow blobs behind the tubes and title
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((-180, -140, 560, 520), fill=(220, 38, 38, 100))       # bright red
    gd.ellipse((120, 260, 760, 860), fill=(153, 27, 27, 100))         # crimson
    gd.ellipse((380, -220, 980, 320), fill=(127, 29, 29, 110))        # dark red
    gd.ellipse((900, 260, 1700, 900), fill=(234, 88, 12, 60))         # ember orange
    gd.ellipse((520, 60, 1240, 620), fill=(190, 18, 60, 50))          # blood rose behind title
    glow = glow.filter(ImageFilter.GaussianBlur(120))
    base = Image.alpha_composite(base, glow)

    # faint dot grid
    grid = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(grid)
    for y in range(28, h, 28):
        for x in range(28, w, 28):
            draw.ellipse((x, y, x + 2, y + 2), fill=(255, 255, 255, 16))
    base = Image.alpha_composite(base, grid)

    # vignette frame
    frame = ImageDraw.Draw(base)
    frame.rounded_rectangle((0, 0, w - 1, h - 1), radius=0, outline=(255, 255, 255, 22), width=2)
    return base


def _drip_layer(size, x, y, length, width, base=(158, 5, 11, 240), bright=(214, 18, 24, 235)):
    """One glossy blood drip hanging down from (x, y)."""
    W, H = size
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    body_w = max(2.0, width * 0.62)
    # tapered run
    d.rounded_rectangle((x - body_w / 2, y, x + body_w / 2, y + length), radius=body_w / 2, fill=base)
    # thicker hanging bulb
    r = width * 0.66
    cy = y + length
    d.ellipse((x - r, cy - r, x + r, cy + r), fill=base)
    # darker edge shadow on the right
    d.ellipse((x + r * 0.15, cy - r * 0.85, x + r * 0.95, cy + r * 0.85), fill=(96, 2, 6, 120))
    # bright inner core
    d.rounded_rectangle((x - body_w * 0.18, y + 2, x + body_w * 0.18, y + length - r * 0.2), radius=body_w * 0.2, fill=bright)
    d.ellipse((x - r * 0.25, cy - r * 0.5, x + r * 0.35, cy + r * 0.1), fill=(240, 70, 70, 190))
    # specular highlight
    d.ellipse((x - r * 0.62, cy - r * 0.48, x - r * 0.12, cy - r * 0.02), fill=(255, 190, 190, 210))
    # connect to the top edge
    d.rounded_rectangle((x - body_w * 0.7, y - 4, x + body_w * 0.7, y + 6), radius=body_w * 0.5, fill=base)
    return lay


def _splat_layer(size, x, y, radius, seed=1):
    """Small irregular blood splatter cluster around (x, y)."""
    import math
    import random

    rng = random.Random(seed)
    W, H = size
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    d.ellipse((x - radius, y - radius * 0.72, x + radius, y + radius * 0.72), fill=(150, 4, 10, 235))
    d.ellipse((x - radius * 0.42, y - radius * 0.42, x + radius * 0.05, y - radius * 0.05), fill=(236, 68, 68, 170))
    for _ in range(14):
        ang = rng.uniform(0, math.tau)
        dist = rng.uniform(radius * 1.3, radius * 4.2)
        r = rng.uniform(1.2, radius * 0.34)
        px = x + math.cos(ang) * dist
        py = y + math.sin(ang) * dist * 0.82
        if 0 <= px < W and 0 <= py < H:
            d.ellipse((px - r, py - r * 0.9, px + r, py + r * 0.9), fill=(146, 4, 10, 225))
            if r > 2.4:
                d.ellipse((px - r * 0.5, py - r * 0.6, px - r * 0.05, py - r * 0.15), fill=(240, 90, 90, 160))
    return lay


def add_blood(banner, title_x, title_y, title_font):
    W, H = banner.size
    # Drips under each title letter, starting at the real glyph bottom.
    letters = "Assay"
    specs = [
        (0, 0.52, 78, 16),
        (1, 0.48, 36, 11),
        (2, 0.60, 54, 12),
        (3, 0.50, 30, 10),
        (4, 0.44, 104, 15),
    ]
    for idx, frac, length, width in specs:
        ch = letters[idx]
        prefix = letters[:idx]
        cw = title_font.getlength(ch)
        cx = title_x + title_font.getlength(prefix)
        bbox = title_font.getbbox(ch)
        bottom = title_y + bbox[3]
        x = cx + cw * frac
        lay = _drip_layer((W, H), x, bottom - 5, length, width)
        banner = Image.alpha_composite(banner, lay)

    # Blood leaking from under the tube caps and a small pool at the base.
    for x, length, width in [(196, 56, 13), (342, 92, 15), (494, 44, 12)]:
        lay = _drip_layer((W, H), x, 196, length, width)
        banner = Image.alpha_composite(banner, lay)

    # Pool under the tubes.
    pool = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    pd = ImageDraw.Draw(pool)
    pd.ellipse((132, 548, 566, 598), fill=(112, 2, 7, 235))
    pd.ellipse((164, 554, 534, 588), fill=(168, 6, 12, 235))
    pd.ellipse((210, 561, 430, 573), fill=(226, 52, 52, 150))
    banner = Image.alpha_composite(banner, pool)

    # Splatter near the tubes and title.
    for x, y, r, seed in [(600, 300, 8, 4), (608, 500, 6, 7), (1260, 560, 7, 9), (520, 120, 5, 12), (1210, 250, 4, 15)]:
        lay = _splat_layer((W, H), x, y, r, seed)
        banner = Image.alpha_composite(banner, lay)

    return banner


def draw_pill(draw, x, y, text, fill, text_fill, fnt, pad_x=18, pad_y=10, outline=None):
    box = draw.textbbox((0, 0), text, font=fnt)
    tw, th = box[2] - box[0], box[3] - box[1]
    w = tw + pad_x * 2
    h = th + pad_y * 2 + 3
    draw.rounded_rectangle((x, y, x + w, y + h), radius=h // 2, fill=fill, outline=outline, width=1)
    draw.text((x + pad_x - box[0], y + pad_y - box[1] + 2), text, font=fnt, fill=text_fill)
    return w, h


def main():
    src_path = sys.argv[1]
    src = Image.open(src_path)
    icon = make_icon(src)
    icon.save(f"{ROOT}/icon.png")

    W, H = 1600, 620
    banner = gradient_bg(W, H)

    # Tube artwork on the left with a soft drop shadow.
    target_h = 540
    scale = target_h / icon.height
    tubes = icon.resize((int(icon.width * scale), target_h), Image.LANCZOS)
    tx = 90
    ty = (H - target_h) // 2 + 8

    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    alpha = tubes.split()[3].point(lambda v: int(v * 0.55))
    sh = Image.new("RGBA", tubes.size, (0, 0, 0, 0))
    sh.putalpha(alpha)
    shadow.paste(sh, (tx + 10, ty + 22))
    shadow = shadow.filter(ImageFilter.GaussianBlur(26))
    banner = Image.alpha_composite(banner, shadow)
    banner.alpha_composite(tubes, (tx, ty))

    draw = ImageDraw.Draw(banner)

    # Right-hand text block
    x0 = 640
    # eyebrow pill
    pw, _ = draw_pill(
        draw, x0, 92, "NATIVE  ·  DSPY 3.5-COMPATIBLE  ·  BLOOD",
        fill=(58, 10, 14, 235), text_fill=(254, 226, 226, 255), fnt=font(19, 2),
        outline=(248, 113, 113, 220),
    )

    # Title
    title_font = font(168, 8)
    draw.text((x0 - 6, 128), "Assay", font=title_font, fill=(255, 255, 255, 255))
    # thin accent gradient rule under title
    for i in range(520):
        t = i / 519
        r = int(248 + (127 - 248) * t)
        g = int(113 + (29 - 113) * t)
        b = int(113 + (29 - 113) * t)
        draw.line((x0, 348, x0 + i, 348), fill=(r, g, b, 255), width=4)

    tag_font = font(38, 5)
    draw.text((x0, 374), "Native prompt compiler and optimizer", font=tag_font, fill=(254, 226, 226, 255))
    draw.text((x0, 424), "for DSPy 3.5 programs, written in Blood.", font=tag_font, fill=(254, 226, 226, 255))

    # Feature pills
    pills = ["XMLAdapter", "GEPA", "MIPROv2", "SIMBA", "BootstrapFewShot"]
    px, py = x0, 506
    pf = font(22, 2)
    colors = [
        ((127, 29, 29, 255), (254, 226, 226, 255), (248, 113, 113, 255)),
        ((153, 27, 27, 255), (254, 202, 202, 255), (252, 165, 165, 255)),
        ((185, 28, 28, 255), (255, 228, 230, 255), (252, 165, 165, 255)),
        ((120, 20, 20, 255), (254, 215, 200, 255), (251, 146, 60, 255)),
        ((87, 13, 18, 255), (254, 226, 226, 255), (239, 68, 68, 255)),
    ]
    for i, label in enumerate(pills):
        fill, tcol, outline = colors[i % len(colors)]
        w, h = draw_pill(draw, px, py, label, fill=(0, 0, 0, 0), text_fill=tcol, fnt=pf, outline=(0, 0, 0, 0))
        # translucent pill body composited properly
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        od.rounded_rectangle((px, py, px + w, py + h), radius=h // 2, fill=fill, outline=outline, width=1)
        banner = Image.alpha_composite(banner, overlay)
        draw = ImageDraw.Draw(banner)
        box = draw.textbbox((0, 0), label, font=pf)
        draw.text((px + 18 - box[0], py + 10 - box[1] + 2), label, font=pf, fill=tcol)
        px += w + 14

    banner = add_blood(banner, x0 - 6, 128, title_font)
    banner.save(f"{ROOT}/banner.png", optimize=True)
    print(f"wrote {ROOT}/banner.png ({W}x{H}) and {ROOT}/icon.png ({icon.width}x{icon.height})")


if __name__ == "__main__":
    main()
