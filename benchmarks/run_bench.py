"""Benchmark Assay CLI and DSPy 3.5.1 on the same local mock-LLM task.

Both programs classify the same tickets with the XMLAdapter format, send requests to the same
local OpenAI-compatible mock server (fixed 20 ms latency, zero token cost), use no response
cache, and must score 100% exact match. Every command output is parsed and checked for a 1.0
mean score (and zero Assay errors); checked scores are recorded in the result JSON. Results
are wall-clock medians over 3 runs. Peak resident memory is measured once per side and
concurrency with a fresh child wrapper around resource.getrusage(RUSAGE_CHILDREN), and binary
size is the benchmark build's file size.

The Assay binary must be built with loopback HTTP enabled (README tables use thin LTO):
  blood build assay.cli.bench.main --opt 3 --lto thin -o /tmp/assay-bench-bin

Concurrency values are limited to 1-128 because Assay clamps its evaluator at 128 workers.

Usage:
  python3 benchmarks/run_bench.py --assay-bin /tmp/assay-bench-bin \
      --python /tmp/assay-bench-venv/bin/python --out benchmarks/results
"""
import argparse
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))

RSS_HELPER = (
    "import json, resource, subprocess, sys\n"
    "p = subprocess.run(sys.argv[1:], capture_output=True, text=True)\n"
    "if p.returncode != 0:\n"
    "    sys.stderr.write(p.stderr)\n"
    "    sys.exit(p.returncode)\n"
    "rss = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss\n"
    "mb = rss / (1024 * 1024) if sys.platform == 'darwin' else rss / 1024\n"
    "print(json.dumps({'peak_rss_mb': round(mb, 1), 'stdout': p.stdout}))\n"
)


def make_dataset(path: str, count: int):
    tickets = [
        ("Please refund my invoice #{i}", "billing"),
        ("App crashes on login #{i}", "technical"),
        ("Wrong charge on my card #{i}", "billing"),
        ("Dashboard bug on page #{i}", "technical"),
    ]
    with open(path, "w") as f:
        for i in range(count):
            ticket, dept = tickets[i % 4]
            row = {
                "id": f"ex{i}",
                "inputs": {"ticket": ticket.format(i=i)},
                "expected": {"department": dept},
            }
            f.write(json.dumps(row) + "\n")


def write_toml(path: str, port: int):
    text = f'''[program]
name = "ticket-router"
adapter = "xml"

[lm]
provider = "openai"
model = "gpt-4o-mini"
base_url = "http://127.0.0.1:{port}/v1"
temperature = 0.0
max_concurrency = 16
rpm_limit = 0
tpm_limit = 0
cache_db = ""

[[modules]]
id = "classify"
kind = "predict"
instruction = "Classify the customer ticket."
inputs = [
  {{ name = "ticket", type = "string", desc = "Customer ticket text" }}
]
outputs = [
  {{ name = "department", type = "enum(billing,technical)", desc = "Target team" }}
]
'''
    with open(path, "w") as f:
        f.write(text)


def wait_ready(port: int, timeout: float = 5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/v1/chat/completions", timeout=0.2)
        except Exception as err:
            if "400" in str(err) or "501" in str(err) or "405" in str(err):
                return
            time.sleep(0.1)
            continue
        return
    raise RuntimeError("mock server did not start")


def run_timed(cmd, env=None):
    t0 = time.perf_counter()
    proc = subprocess.run(cmd, capture_output=True, text=True, env=env)
    elapsed = time.perf_counter() - t0
    if proc.returncode != 0:
        raise RuntimeError(f"command failed: {' '.join(cmd)}\n{proc.stderr[-2000:]}")
    return elapsed, proc.stdout


def measure_peak_rss_mb(cmd, env=None):
    proc = subprocess.run(
        [sys.executable, "-c", RSS_HELPER] + list(cmd),
        capture_output=True,
        text=True,
        env=env,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"peak RSS measurement failed: {' '.join(cmd)}\n{proc.stderr[-2000:]}")
    payload = json.loads(proc.stdout.strip())
    return payload["peak_rss_mb"], payload["stdout"]


def parse_concurrency(text: str):
    values = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        value = int(part)
        if value < 1 or value > 128:
            raise argparse.ArgumentTypeError("concurrency values must be between 1 and 128")
        if value not in values:
            values.append(value)
    if not values:
        raise argparse.ArgumentTypeError("give at least one concurrency value")
    return values


def assay_command(args, config: str, data: str, concurrency: int):
    return [
        args.assay_bin,
        "eval",
        "--config",
        config,
        "--data",
        data,
        "--max-concurrency",
        str(concurrency),
    ]


def dspy_command(args, port: int, data: str, concurrency: int):
    return [
        args.python,
        os.path.join(HERE, "dspy_eval.py"),
        "--base-url",
        f"http://127.0.0.1:{port}/v1",
        "--data",
        data,
        "--concurrency",
        str(concurrency),
    ]


def check_assay_output(stdout: str, examples: int):
    report = json.loads(stdout)
    summary = report["summary"]
    count = int(summary["count"])
    errors = int(summary["errors"])
    mean_score = float(summary["mean_score"])
    if count != examples or errors != 0 or abs(mean_score - 1.0) > 1e-9:
        raise RuntimeError(
            f"unexpected assay eval summary: count={count} errors={errors} mean_score={mean_score}"
        )
    return {"count": count, "mean_score": mean_score, "errors": errors}


def check_dspy_output(stdout: str, examples: int, concurrency: int):
    result = json.loads(stdout)
    got_examples = int(result["examples"])
    got_concurrency = int(result["concurrency"])
    mean_score = float(result["mean_score"])
    if got_examples != examples or got_concurrency != concurrency or abs(mean_score - 1.0) > 1e-9:
        raise RuntimeError(
            "unexpected dspy eval result: "
            f"examples={got_examples} concurrency={got_concurrency} mean_score={mean_score}"
        )
    return {"examples": got_examples, "mean_score": mean_score}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--assay-bin", required=True)
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--out", default=os.path.join(HERE, "results"))
    parser.add_argument("--file-name", default="bench.json")
    parser.add_argument("--examples", type=int, default=500)
    parser.add_argument("--latency-ms", type=float, default=20.0)
    parser.add_argument("--reps", type=int, default=3)
    parser.add_argument(
        "--concurrency",
        type=parse_concurrency,
        default=[16, 64],
        help="comma-separated worker counts from 1 to 128 (default: 16,64)",
    )
    args = parser.parse_args()
    if args.examples < 1:
        parser.error("--examples must be positive")
    if args.reps < 1:
        parser.error("--reps must be positive")

    os.makedirs(args.out, exist_ok=True)
    port = 18090
    work = tempfile.mkdtemp(prefix="assay-bench-")
    data = os.path.join(work, "val.jsonl")
    config = os.path.join(work, "assay.toml")
    make_dataset(data, args.examples)
    write_toml(config, port)

    server = subprocess.Popen(
        [sys.executable, os.path.join(HERE, "mock_llm.py"), "--port", str(port), "--latency-ms", str(args.latency_ms)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    env = dict(os.environ)
    env["OPENAI_API_KEY"] = "bench-key"

    binary_bytes = os.path.getsize(args.assay_bin)
    results = {
        "date": time.strftime("%Y-%m-%d"),
        "hardware": f"{platform.machine()} / {platform.system()} {platform.release()}",
        "blood": "0.0.29",
        "python": subprocess.run([args.python, "--version"], capture_output=True, text=True).stdout.strip(),
        "dspy": subprocess.run(
            [args.python, "-c", "import dspy; print(dspy.__version__)"], capture_output=True, text=True
        ).stdout.strip(),
        "mock_latency_ms": args.latency_ms,
        "examples": args.examples,
        "reps": args.reps,
        "assay_binary_bytes": binary_bytes,
        "assay_binary_mb": round(binary_bytes / (1024 * 1024), 2),
        "runs": {},
        "scores": {},
    }
    try:
        wait_ready(port)

        # Cold start: process launch plus module import / binary start.
        assay_cold = [run_timed([args.assay_bin, "--version"])[0] for _ in range(5)]
        results["assay_cold_start_ms"] = round(statistics.median(assay_cold) * 1000, 1)
        dspy_cold = [
            run_timed([args.python, "-c", "import dspy"])[0] for _ in range(3)
        ]
        results["dspy_import_ms"] = round(statistics.median(dspy_cold) * 1000, 1)

        for concurrency in args.concurrency:
            key = f"c{concurrency}"
            results["runs"][key] = {"assay": [], "dspy": []}

        warmup_concurrency = args.concurrency[0]
        # Warm up each side once, then measure.
        _, warm_assay_out = run_timed(
            assay_command(args, config, data, warmup_concurrency),
            env,
        )
        check_assay_output(warm_assay_out, args.examples)
        _, warm_dspy_out = run_timed(
            dspy_command(args, port, data, warmup_concurrency)
        )
        check_dspy_output(warm_dspy_out, args.examples, warmup_concurrency)

        for rep in range(args.reps):
            for concurrency in args.concurrency:
                key = f"c{concurrency}"
                assay_wall, assay_out = run_timed(
                    assay_command(args, config, data, concurrency),
                    env,
                )
                dspy_wall, dspy_out = run_timed(
                    dspy_command(args, port, data, concurrency)
                )
                results["scores"][key] = {
                    "assay": check_assay_output(assay_out, args.examples),
                    "dspy": check_dspy_output(dspy_out, args.examples, concurrency),
                }
                print(
                    f"rep {rep + 1} {key}: assay={assay_wall:.3f}s dspy_end_to_end={dspy_wall:.3f}s",
                    flush=True,
                )
                results["runs"][key]["assay"].append(round(assay_wall, 4))
                results["runs"][key]["dspy"].append(round(dspy_wall, 4))

        results["peak_rss_mb"] = {}
        for concurrency in args.concurrency:
            key = f"c{concurrency}"
            assay_rss, assay_out = measure_peak_rss_mb(
                assay_command(args, config, data, concurrency),
                env,
            )
            check_assay_output(assay_out, args.examples)
            dspy_rss, dspy_out = measure_peak_rss_mb(
                dspy_command(args, port, data, concurrency)
            )
            check_dspy_output(dspy_out, args.examples, concurrency)
            results["peak_rss_mb"][key] = {"assay": assay_rss, "dspy": dspy_rss}

        summary = {}
        for key, row in results["runs"].items():
            a = statistics.median(row["assay"])
            d = statistics.median(row["dspy"])
            summary[key] = {
                "concurrency": int(key[1:]),
                "assay_wall_s": round(a, 3),
                "dspy_wall_s": round(d, 3),
                "assay_examples_per_s": round(args.examples / a, 1),
                "dspy_examples_per_s": round(args.examples / d, 1),
                "speedup": round(d / a, 2),
                "assay_peak_rss_mb": results["peak_rss_mb"][key]["assay"],
                "dspy_peak_rss_mb": results["peak_rss_mb"][key]["dspy"],
            }
        results["summary"] = summary

        out_path = os.path.join(args.out, args.file_name)
        with open(out_path, "w") as f:
            json.dump(results, f, indent=2)
            f.write("\n")
        print(json.dumps(results, indent=2))
    finally:
        server.terminate()
        try:
            server.wait(timeout=3)
        except Exception:
            server.kill()


if __name__ == "__main__":
    main()
