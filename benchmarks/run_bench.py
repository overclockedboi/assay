"""Benchmark Assay CLI and DSPy 3.5.1 on the same local mock-LLM task.

Both programs classify the same tickets with the XMLAdapter format, send requests to the same
local OpenAI-compatible mock server (fixed 20 ms latency, zero token cost), use no response
cache, and report 100% exact-match score. Results are wall-clock medians over 3 runs.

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
ROOT = os.path.dirname(HERE)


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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--assay-bin", required=True)
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--out", default=os.path.join(HERE, "results"))
    parser.add_argument("--examples", type=int, default=500)
    parser.add_argument("--latency-ms", type=float, default=20.0)
    parser.add_argument("--reps", type=int, default=3)
    args = parser.parse_args()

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

    results = {
        "date": time.strftime("%Y-%m-%d"),
        "hardware": f"{platform.machine()} / {platform.system()} {platform.release()}",
        "blood": "0.0.28",
        "python": subprocess.run([args.python, "--version"], capture_output=True, text=True).stdout.strip(),
        "dspy": subprocess.run(
            [args.python, "-c", "import dspy; print(dspy.__version__)"], capture_output=True, text=True
        ).stdout.strip(),
        "mock_latency_ms": args.latency_ms,
        "examples": args.examples,
        "runs": {},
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

        for concurrency in (16, 64):
            key = f"c{concurrency}"
            results["runs"][key] = {"assay": [], "dspy": []}

        # Warm-up each side once, then measure.
        run_timed([args.assay_bin, "eval", "--config", config, "--data", data, "--max-concurrency", "16"], env)
        run_timed(
            [
                args.python,
                os.path.join(HERE, "dspy_eval.py"),
                "--base-url",
                f"http://127.0.0.1:{port}/v1",
                "--data",
                data,
                "--concurrency",
                "16",
            ]
        )

        for rep in range(args.reps):
            for concurrency in (16, 64):
                key = f"c{concurrency}"
                assay_times = []
                dspy_times = []
                assay_wall, _ = run_timed(
                    [
                        args.assay_bin,
                        "eval",
                        "--config",
                        config,
                        "--data",
                        data,
                        "--max-concurrency",
                        str(concurrency),
                    ],
                    env,
                )
                assay_times.append(assay_wall)
                dspy_wall, dspy_out = run_timed(
                    [
                        args.python,
                        os.path.join(HERE, "dspy_eval.py"),
                        "--base-url",
                        f"http://127.0.0.1:{port}/v1",
                        "--data",
                        data,
                        "--concurrency",
                        str(concurrency),
                    ]
                )
                dspy_times.append(dspy_wall)
                print(
                    f"rep {rep + 1} {key}: assay={assay_wall:.3f}s dspy_end_to_end={dspy_wall:.3f}s",
                    flush=True,
                )
                results["runs"][key]["assay"].append(round(assay_wall, 4))
                results["runs"][key]["dspy"].append(round(dspy_wall, 4))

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
            }
        results["summary"] = summary

        with open(os.path.join(args.out, "bench.json"), "w") as f:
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
