"""Render README SVG widgets from benchmarks/results/bench.json (measured values only)."""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(HERE, "results", "bench.json")
OUT = os.path.join(ROOT, "docs", "widgets")

FONT = "-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif"
ASSAY = "#2563eb"
DSPY = "#f59e0b"
INK = "#0f172a"
MUTED = "#64748b"
BORDER = "#e2e8f0"
BG = "#ffffff"


def esc(text):
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def write(name, svg):
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, name), "w") as f:
        f.write(svg)


def throughput_svg(data):
    c16 = data["summary"]["c16"]
    c64 = data["summary"]["c64"]
    width, height = 760, 300
    max_rate = max(c16["assay_examples_per_s"], c64["assay_examples_per_s"])
    bar_max = 420.0
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="Throughput comparison">',
        f'<rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="14" fill="{BG}" stroke="{BORDER}"/>',
        f'<text x="28" y="40" font-family="{FONT}" font-size="18" font-weight="700" fill="{INK}">Throughput: Assay vs DSPy 3.5.1</text>',
        f'<text x="28" y="64" font-family="{FONT}" font-size="12" fill="{MUTED}">{data["examples"]} examples · {esc(data["hardware"])} · mock LLM latency {data["mock_latency_ms"]:.0f} ms · XML adapter · no cache · {data["reps"]} runs median</text>',
    ]
    groups = [
        ("Concurrency 16", 100, c16),
        ("Concurrency 64", 205, c64),
    ]
    for label, y, row in groups:
        parts.append(
            f'<text x="28" y="{y}" font-family="{FONT}" font-size="13" font-weight="600" fill="{INK}">{label}</text>'
        )
        parts.append(
            f'<text x="732" y="{y}" text-anchor="end" font-family="{FONT}" font-size="13" font-weight="700" fill="{ASSAY}">{row["speedup"]:.2f}× faster</text>'
        )
        for idx, (name, color, rate) in enumerate(
            [("Assay", ASSAY, row["assay_examples_per_s"]), ("DSPy 3.5.1", DSPY, row["dspy_examples_per_s"])]
        ):
            by = y + 14 + idx * 32
            bw = max(4.0, bar_max * rate / max_rate)
            parts.append(
                f'<text x="28" y="{by + 21}" font-family="{FONT}" font-size="12" fill="{MUTED}">{name}</text>'
            )
            parts.append(
                f'<rect x="130" y="{by}" width="{bw:.1f}" height="26" rx="6" fill="{color}"/>'
            )
            parts.append(
                f'<text x="{130 + bw + 10:.1f}" y="{by + 18}" font-family="{FONT}" font-size="12" font-weight="600" fill="{INK}">{rate:,.0f} examples/s</text>'
            )
    parts.append("</svg>")
    return "\n".join(parts)


def cold_svg(data):
    assay_ms = data["assay_cold_start_ms"]
    dspy_ms = data["dspy_import_ms"]
    width, height = 760, 168
    max_ms = max(assay_ms, dspy_ms)
    bar_max = 360.0
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="Cold start comparison">',
        f'<rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="14" fill="{BG}" stroke="{BORDER}"/>',
        f'<text x="28" y="40" font-family="{FONT}" font-size="18" font-weight="700" fill="{INK}">Cold start</text>',
        f'<text x="28" y="62" font-family="{FONT}" font-size="12" fill="{MUTED}">Assay binary launch (--version) vs Python import dspy</text>',
    ]
    for idx, (name, color, ms) in enumerate(
        [("Assay binary", ASSAY, assay_ms), ("DSPy import", DSPY, dspy_ms)]
    ):
        by = 80 + idx * 34
        bw = max(4.0, bar_max * ms / max_ms)
        parts.append(f'<text x="28" y="{by + 21}" font-family="{FONT}" font-size="12" fill="{MUTED}">{name}</text>')
        parts.append(f'<rect x="150" y="{by}" width="{bw:.1f}" height="26" rx="6" fill="{color}"/>')
        parts.append(
            f'<text x="{150 + bw + 10:.1f}" y="{by + 18}" font-family="{FONT}" font-size="12" font-weight="600" fill="{INK}">{ms:.1f} ms</text>'
        )
    parts.append("</svg>")
    return "\n".join(parts)


def main():
    with open(SRC) as f:
        data = json.load(f)
    data["reps"] = len(data["runs"]["c16"]["assay"])
    write("throughput.svg", throughput_svg(data))
    write("cold-start.svg", cold_svg(data))
    print(f"wrote {OUT}/throughput.svg and {OUT}/cold-start.svg")


if __name__ == "__main__":
    main()
