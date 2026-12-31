"""Render the README speed images (PNG) from the measured benchmark result files.

Uses only values from benchmarks/results/bench.json (500 examples) and
benchmarks/results/bench_scale.json (2,000 examples); nothing is invented.
Requires Pillow and a TrueType font (Avenir Next, DejaVu Sans, Liberation Sans,
Arial, or Helvetica).

Usage:
  python3 -m pip install pillow
  python3 benchmarks/make_widgets.py
"""
import json
import math
import os

try:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
except ImportError as exc:
    raise SystemExit("make_widgets.py needs Pillow: python3 -m pip install pillow") from exc

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BENCH = os.path.join(HERE, "results", "bench.json")
SCALE = os.path.join(HERE, "results", "bench_scale.json")
DOCS = os.path.join(ROOT, "docs")
WIDGETS = os.path.join(DOCS, "widgets")

AVENIR = "/System/Library/Fonts/Avenir Next.ttc"
AVENIR_FACES = {"heavy": 8, "bold": 0, "demi": 2, "medium": 5, "regular": 7}
FALLBACKS = {
    "heavy": (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/Library/Fonts/Arial Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
    ),
    "bold": (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/Library/Fonts/Arial Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
    ),
    "demi": (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/Library/Fonts/Arial.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
    ),
    "medium": (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/Library/Fonts/Arial.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
    ),
    "regular": (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/Library/Fonts/Arial.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
    ),
}

BG_TOP = (15, 2, 5)
BG_BOTTOM = (49, 6, 12)
WHITE = (248, 250, 252, 255)
SOFT = (238, 214, 218, 255)
MUTED = (190, 151, 158, 255)
FAINT = (139, 106, 113, 255)
RED_BRIGHT = (255, 86, 102, 255)
RED_DARK = (159, 18, 57, 255)
AMBER = (245, 158, 11, 255)
AMBER_DARK = (180, 83, 9, 255)
CARD_TOP = (38, 11, 18, 255)
CARD_BOTTOM = (23, 7, 11, 255)
CARD_BORDER = (255, 255, 255, 28)

_FONTS = {}


def font(size, weight="regular"):
    key = (size, weight)
    if key in _FONTS:
        return _FONTS[key]
    loaded = None
    if os.path.exists(AVENIR):
        loaded = ImageFont.truetype(AVENIR, size, index=AVENIR_FACES[weight])
    else:
        for path in FALLBACKS.get(weight, ()):
            if os.path.exists(path):
                loaded = ImageFont.truetype(path, size)
                break
    if loaded is None:
        raise RuntimeError(
            "make_widgets.py needs a TrueType font: Avenir Next, DejaVu Sans, "
            "Liberation Sans, Arial, or Helvetica."
        )
    _FONTS[key] = loaded
    return loaded


def require_fields(mapping, fields, where):
    if not isinstance(mapping, dict):
        raise SystemExit(f"{where} must be an object")
    for field in fields:
        if field not in mapping:
            raise SystemExit(f"{where} is missing '{field}'")


def validate_benchmark(data, name, cold=False):
    require_fields(
        data,
        (
            "examples",
            "hardware",
            "blood",
            "python",
            "dspy",
            "mock_latency_ms",
            "assay_binary_mb",
            "runs",
            "summary",
        ),
        name,
    )
    if not data["summary"]:
        raise SystemExit(f"{name}: summary is empty")
    for key, row in data["summary"].items():
        require_fields(
            row,
            (
                "concurrency",
                "assay_wall_s",
                "dspy_wall_s",
                "assay_examples_per_s",
                "dspy_examples_per_s",
                "speedup",
                "assay_peak_rss_mb",
                "dspy_peak_rss_mb",
            ),
            f"{name}: summary[{key}]",
        )
    if not data["runs"]:
        raise SystemExit(f"{name}: runs is empty")
    first_run = next(iter(data["runs"].values()))
    if not isinstance(first_run, dict) or not first_run.get("assay"):
        raise SystemExit(f"{name}: runs entries need a non-empty 'assay' list")
    data["reps"] = len(first_run["assay"])
    if cold:
        require_fields(data, ("assay_cold_start_ms", "dspy_import_ms"), name)
        if data["assay_cold_start_ms"] <= 0 or data["dspy_import_ms"] <= 0:
            raise SystemExit(f"{name}: cold-start timings must be positive")


def sorted_rows(data):
    return sorted(data["summary"].items(), key=lambda item: item[1]["concurrency"])


def dspy_label(data):
    return f"DSPy {data['dspy']}"


def python_version(data):
    return str(data["python"]).split()[-1]


def vertical_gradient(width, height, top, bottom):
    img = Image.new("RGBA", (width, height))
    draw = ImageDraw.Draw(img)
    for y in range(height):
        t = y / max(1, height - 1)
        color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)) + (255,)
        draw.line([(0, y), (width, y)], fill=color)
    return img


def make_background(width, height, glows=None):
    img = vertical_gradient(width, height, BG_TOP, BG_BOTTOM)
    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(glow)
    for box, color in glows or []:
        draw.ellipse(box, fill=color)
    glow = glow.filter(ImageFilter.GaussianBlur(110))
    img = Image.alpha_composite(img, glow)

    dots = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    dot_draw = ImageDraw.Draw(dots)
    for y in range(26, height, 30):
        for x in range(26, width, 30):
            dot_draw.ellipse((x, y, x + 2, y + 2), fill=(255, 255, 255, 15))
    img = Image.alpha_composite(img, dots)

    frame = ImageDraw.Draw(img)
    frame.rounded_rectangle((0, 0, width - 1, height - 1), radius=0, outline=(255, 255, 255, 24), width=2)
    return img


def draw_text(draw, xy, text, loaded, fill, anchor="lt", tracking=0):
    if tracking:
        x, y = xy
        for ch in text:
            draw.text((x, y), ch, font=loaded, fill=fill, anchor="lt")
            x += draw.textlength(ch, font=loaded) + tracking
        return
    draw.text(xy, text, font=loaded, fill=fill, anchor=anchor)


def card(base, box, radius=20, top=CARD_TOP, bottom=CARD_BOTTOM, border=CARD_BORDER):
    x0, y0, x1, y1 = box
    width, height = x1 - x0, y1 - y0
    gradient = vertical_gradient(width, height, top, bottom)
    mask = Image.new("L", (width, height), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, width - 1, height - 1), radius=radius, fill=255)
    base.paste(gradient, (x0, y0), mask)
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    ImageDraw.Draw(overlay).rounded_rectangle(
        (0, 0, width - 1, height - 1), radius=radius, outline=border, width=2
    )
    base.alpha_composite(overlay, (x0, y0))


def gradient_bar(base, box, top, bottom, radius=10):
    x0, y0, x1, y1 = box
    width, height = max(1, x1 - x0), max(1, y1 - y0)
    gradient = vertical_gradient(width, height, top, bottom)
    mask = Image.new("L", (width, height), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, width - 1, height - 1), radius=radius, fill=255)
    base.paste(gradient, (x0, y0), mask)


def pill(draw, box, text, loaded, fill, outline, text_fill):
    draw.rounded_rectangle(box, radius=(box[3] - box[1]) // 2, fill=fill, outline=outline, width=2)
    draw.text(
        ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2),
        text,
        font=loaded,
        fill=text_fill,
        anchor="mm",
    )


def save(img, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.convert("RGB").save(path, "PNG", optimize=True)


def hero_image(scale, out_path):
    rows = sorted_rows(scale)
    headline = rows[-1][1]
    concurrency = headline["concurrency"]
    assay = headline["assay_wall_s"]
    dspy = headline["dspy_wall_s"]
    rate = headline["assay_examples_per_s"]
    speedup = headline["speedup"]
    rss = headline["assay_peak_rss_mb"]
    dspy_rss = headline["dspy_peak_rss_mb"]
    binary_mb = scale["assay_binary_mb"]
    examples = scale["examples"]
    latency = scale["mock_latency_ms"]
    dspy_name = dspy_label(scale)
    reps = scale["reps"]

    width, height = 1600, 600
    img = make_background(
        width,
        height,
        glows=[
            ((-220, -180, 560, 520), (215, 32, 42, 105)),
            ((1040, -240, 1800, 430), (150, 24, 34, 100)),
            ((920, 260, 1750, 780), (210, 70, 18, 55)),
            ((430, 360, 1120, 760), (160, 20, 48, 45)),
        ],
    )
    draw = ImageDraw.Draw(img)

    draw_tracked = font(18, "demi")
    pill(draw, (72, 60, 372, 106), "", draw_tracked, (58, 13, 21, 255), (255, 96, 112, 255), RED_BRIGHT)
    draw_text(draw, (96, 73), "NATIVE BLOOD · SPEED", draw_tracked, RED_BRIGHT, tracking=2)
    draw_text(draw, (1528, 83), f"ASSAY vs {dspy_name}", font(21, "medium"), MUTED, anchor="rt")

    big = font(114, "heavy")
    draw_text(draw, (68, 128), f"{speedup:.2f}×", big, RED_BRIGHT)
    number_width = draw.textlength(f"{speedup:.2f}×", font=big)
    draw_text(draw, (68 + number_width + 24, 128), "faster", big, WHITE)
    draw_text(draw, (74, 274), f"than {dspy_name}", font(62, "heavy"), WHITE)
    draw_text(
        draw,
        (76, 364),
        f"{examples:,} examples · {concurrency} concurrent workers · {latency:.0f} ms mock LLM",
        font(25, "medium"),
        SOFT,
    )
    draw_text(
        draw,
        (76, 406),
        f"on the local mock-LLM benchmark · XML adapter · no cache · median of {reps} runs",
        font(20, "regular"),
        MUTED,
    )
    draw_text(
        draw,
        (72, 548),
        f"{scale['hardware']} · Blood {scale['blood']} · Python {python_version(scale)} / {dspy_name}",
        font(17, "medium"),
        FAINT,
    )

    card_w, card_h, gap = 320, 172, 24
    start_x, start_y = 880, 128
    cards = [
        (
            f"WALL TIME · {examples:,} EXAMPLES",
            f"{assay:.3f} s",
            f"{dspy_name}: {dspy:.3f} s",
        ),
        ("THROUGHPUT", f"{rate:,.0f}", f"examples / second · {concurrency} workers"),
        ("PEAK RSS", f"{rss:.1f} MB", f"{dspy_name}: {dspy_rss:.1f} MB"),
        ("NATIVE BINARY", f"{binary_mb:.2f} MB", f"Blood {scale['blood']} · no Python runtime"),
    ]
    for idx, (label, value, sub) in enumerate(cards):
        col = idx % 2
        row_idx = idx // 2
        x0 = start_x + col * (card_w + gap)
        y0 = start_y + row_idx * (card_h + gap)
        card(img, (x0, y0, x0 + card_w, y0 + card_h))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((x0 + 24, y0 + 27, x0 + 30, y0 + card_h - 27), radius=3, fill=RED_BRIGHT)
        draw_text(d, (x0 + 48, y0 + 24), label, font(13, "demi"), MUTED, tracking=0.8)
        draw_text(d, (x0 + 46, y0 + 56), value, font(48, "heavy"), WHITE)
        draw_text(d, (x0 + 48, y0 + 124), sub, font(17, "medium"), SOFT)

    save(img, out_path)


def throughput_chart(data, out_path):
    rows = sorted_rows(data)
    dspy_name = dspy_label(data)
    width = 1400
    panel_x0, panel_x1 = 48, 1352
    panel_top, panel_height, panel_gap = 146, 174, 16
    height = panel_top + len(rows) * panel_height + (len(rows) - 1) * panel_gap + 62
    img = make_background(
        width,
        height,
        glows=[
            ((-220, -180, 520, 430), (205, 32, 42, 88)),
            ((1050, -260, 1650, 360), (150, 22, 34, 78)),
            ((880, 380, 1650, 980), (210, 70, 18, 42)),
        ],
    )
    draw = ImageDraw.Draw(img)
    title = f"Throughput: Assay vs {dspy_name}"
    draw_text(draw, (64, 48), title, font(35, "demi"), WHITE)
    subtitle = (
        f"{data['examples']:,} examples · {data['mock_latency_ms']:.0f} ms mock LLM · XML adapter · "
        f"no cache · median of {data['reps']} runs · {data['hardware']}"
    )
    draw_text(draw, (64, 101), subtitle, font(18, "regular"), MUTED)

    legend_font = font(18, "medium")
    assay_w = draw.textlength("Assay", font=legend_font)
    dspy_w = draw.textlength(dspy_name, font=legend_font)
    legend_width = 12 + 8 + assay_w + 28 + 12 + 8 + dspy_w
    legend_x = panel_x1 - 24 - legend_width
    draw.rounded_rectangle((legend_x, 62, legend_x + 12, 74), radius=6, fill=RED_BRIGHT)
    draw_text(draw, (legend_x + 20, 56), "Assay", legend_font, WHITE)
    second_x = legend_x + 20 + assay_w + 28
    draw.rounded_rectangle((second_x, 62, second_x + 12, 74), radius=6, fill=AMBER)
    draw_text(draw, (second_x + 20, 56), dspy_name, legend_font, SOFT)

    max_rate = max(
        max(row["assay_examples_per_s"], row["dspy_examples_per_s"])
        for _, row in rows
    )
    max_tick = max(1000, int(math.ceil(max_rate / 1000.0)) * 1000)
    bar_x = 240
    bar_max_w = 560
    value_x = bar_x + bar_max_w + 30
    value_font = font(19, "demi")
    label_font = font(19, "medium")
    header_font = font(23, "demi")
    speed_font = font(18, "demi")

    for idx, (key, row) in enumerate(rows):
        top = panel_top + idx * (panel_height + panel_gap)
        card(img, (panel_x0, top, panel_x1, top + panel_height), radius=18)
        d = ImageDraw.Draw(img)
        concurrency = row["concurrency"]
        draw_text(d, (panel_x0 + 28, top + 16), f"Concurrency {concurrency}", header_font, WHITE)
        pill_text = f"{row['speedup']:.2f}× faster"
        pill_w = int(d.textlength(pill_text, font=speed_font)) + 40
        pill(d, (panel_x1 - 26 - pill_w, top + 12, panel_x1 - 26, top + 48), pill_text, speed_font,
             (66, 14, 24, 255), (255, 96, 112, 255), (255, 150, 160, 255))

        bars_top = top + 58
        bars_bottom = top + panel_height - 16
        for tick in range(1000, max_tick, 1000):
            tx = bar_x + int(bar_max_w * tick / max_tick)
            d.line((tx, bars_top + 2, tx, bars_bottom - 2), fill=(66, 30, 37, 255), width=1)

        for row_idx, (name, rate, top_color, bottom_color, text_color, sub_label) in enumerate(
            [
                (
                    "Assay",
                    row["assay_examples_per_s"],
                    RED_BRIGHT,
                    RED_DARK,
                    WHITE,
                    f"{row['assay_wall_s']:.3f} s",
                ),
                (
                    dspy_name,
                    row["dspy_examples_per_s"],
                    AMBER,
                    AMBER_DARK,
                    SOFT,
                    f"{row['dspy_wall_s']:.3f} s",
                ),
            ]
        ):
            by = bars_top + row_idx * 50
            bh = 40
            bw = max(6, int(round(bar_max_w * rate / max_tick)))
            gradient_bar(img, (bar_x, by, bar_x + bw, by + bh), top_color, bottom_color, radius=10)
            d = ImageDraw.Draw(img)
            draw_text(d, (panel_x0 + 28, by + 20), name, label_font, WHITE if row_idx == 0 else SOFT, anchor="lm")
            draw_text(d, (value_x, by + 20), f"{rate:,.0f} examples/s", value_font, text_color, anchor="lm")
            draw_text(d, (panel_x1 - 28, by + 20), sub_label, font(16, "medium"), MUTED, anchor="rm")

    footer = (
        f"Measured on {data['hardware']} · Blood {data['blood']} · Python {python_version(data)} / "
        f"{dspy_name} · local mock LLM benchmark"
    )
    draw_text(draw, (64, height - 38), footer, font(15, "regular"), FAINT)
    save(img, out_path)


def cold_chart(data, out_path):
    assay_ms = data["assay_cold_start_ms"]
    dspy_ms = data["dspy_import_ms"]
    dspy_name = dspy_label(data)
    width, height = 1400, 446
    img = make_background(
        width,
        height,
        glows=[
            ((-200, -160, 500, 380), (205, 32, 42, 78)),
            ((1030, -200, 1640, 360), (150, 22, 34, 70)),
        ],
    )
    draw = ImageDraw.Draw(img)
    draw_text(draw, (64, 48), "Cold start: Assay binary vs Python import dspy", font(33, "demi"), WHITE)
    draw_text(
        draw,
        (64, 99),
        f"Median time to launch the Assay binary (--version) vs import {dspy_name}",
        font(18, "regular"),
        MUTED,
    )
    card(img, (48, 144, 1352, 374), radius=18)
    d = ImageDraw.Draw(img)
    speed = dspy_ms / assay_ms if assay_ms > 0 else 0.0
    pill_text = f"{speed:.1f}× faster start"
    speed_font = font(18, "demi")
    pill_w = int(d.textlength(pill_text, font=speed_font)) + 40
    pill(d, (1326 - pill_w, 160, 1326, 196), pill_text, speed_font,
         (66, 14, 24, 255), (255, 96, 112, 255), (255, 150, 160, 255))
    max_ms = max(assay_ms, dspy_ms)
    max_tick = max(10, int(math.ceil(max_ms / 10.0)) * 10)
    bar_x, bar_max_w = 262, 700
    for idx, (name, ms, top_color, bottom_color, text_color) in enumerate(
        [
            ("Assay binary", assay_ms, RED_BRIGHT, RED_DARK, WHITE),
            ("DSPy import", dspy_ms, AMBER, AMBER_DARK, SOFT),
        ]
    ):
        by = 218 + idx * 68
        bh = 44
        bw = max(6, int(round(bar_max_w * ms / max_tick)))
        gradient_bar(img, (bar_x, by, bar_x + bw, by + bh), top_color, bottom_color, radius=10)
        d = ImageDraw.Draw(img)
        draw_text(d, (76, by + 22), name, font(21, "medium"), WHITE if idx == 0 else SOFT, anchor="lm")
        draw_text(d, (bar_x + bw + 16, by + 22), f"{ms:.1f} ms", font(22, "demi"), text_color, anchor="lm")
    draw_text(
        draw,
        (64, height - 36),
        f"Startup only; excludes the evaluation · {data['hardware']} · median launch/import time",
        font(15, "regular"),
        FAINT,
    )
    save(img, out_path)


def load_json(path, name):
    try:
        with open(path) as f:
            return json.load(f)
    except OSError as exc:
        raise SystemExit(f"cannot read {name}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise SystemExit(f"{name} is not valid JSON: {exc}") from exc


def main():
    bench = load_json(BENCH, "benchmark result")
    scale = load_json(SCALE, "scale benchmark result")
    validate_benchmark(bench, "bench.json", cold=True)
    validate_benchmark(scale, "bench_scale.json")
    outputs = [
        (os.path.join(DOCS, "speed-hero.png"), lambda path: hero_image(scale, path)),
        (os.path.join(WIDGETS, "throughput.png"), lambda path: throughput_chart(bench, path)),
        (os.path.join(WIDGETS, "scale.png"), lambda path: throughput_chart(scale, path)),
        (os.path.join(WIDGETS, "cold-start.png"), lambda path: cold_chart(bench, path)),
    ]
    for path, render in outputs:
        render(path)
    print("wrote " + ", ".join(path for path, _ in outputs))


if __name__ == "__main__":
    main()
