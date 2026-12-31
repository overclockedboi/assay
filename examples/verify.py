"""Verify the three checked-in examples end to end with a local mock LLM.

Requires a loopback-enabled Assay benchmark build:
  blood build assay.cli.bench.main -o /tmp/assay-bench-bin
  python3 examples/verify.py --assay-bin /tmp/assay-bench-bin

The script checks dataset counts and shapes, then on temporary copies of each example
(rewritten to use the local mock server and no cache) runs eval, run, optimize,
export-dspy, and diff through the real CLI binary.
"""
import argparse
import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))

EXAMPLES = {
    "ticket-router": {
        "metric": "exact_match:field=department",
        "input_key": "ticket",
        "output_key": "department",
        "expected_keys": ("department",),
        "output_kind": "string",
    },
    "json-extractor": {
        "metric": "json_field_match:field=result",
        "input_key": "text",
        "output_key": "result",
        "expected_keys": ("name", "email", "country"),
        "output_kind": "json",
    },
    "math-cot": {
        "metric": "exact_match:field=answer",
        "input_key": "problem",
        "output_key": "answer",
        "expected_keys": ("answer",),
        "output_kind": "string",
    },
}

BILLING_WORDS = (
    "invoice",
    "refund",
    "charge",
    "billing",
    "payment",
    "card",
    "receipt",
    "subscription",
    "tax",
    "overcharged",
)
TECHNICAL_WORDS = (
    "crash",
    "bug",
    "error",
    "dashboard",
    "api",
    "timeout",
    "sync",
    "outage",
    "loading",
    "broken",
    "exception",
    "500",
)
ACCOUNT_WORDS = (
    "password",
    "profile",
    "username",
    "two-factor",
    "account locked",
    "account is locked",
    "account was locked",
    "security settings",
    "verification code",
    "email address",
)
ALLOWED_DEPARTMENTS = ("billing", "technical", "account", "other")


def classify_ticket(text: str) -> str:
    lower = text.lower()
    if any(word in lower for word in BILLING_WORDS):
        return "billing"
    if any(word in lower for word in TECHNICAL_WORDS):
        return "technical"
    if any(word in lower for word in ACCOUNT_WORDS):
        return "account"
    return "other"


def eval_arithmetic(expr: str) -> int:
    node = ast.parse(expr, mode="eval").body

    def walk(item):
        if isinstance(item, ast.Constant) and isinstance(item.value, int):
            return item.value
        if isinstance(item, ast.UnaryOp) and isinstance(item.op, ast.USub):
            return -walk(item.operand)
        if isinstance(item, ast.BinOp):
            left = walk(item.left)
            right = walk(item.right)
            if isinstance(item.op, ast.Add):
                return left + right
            if isinstance(item.op, ast.Sub):
                return left - right
            if isinstance(item.op, ast.Mult):
                return left * right
        raise ValueError(f"unsupported arithmetic expression: {expr}")

    return walk(node)


def mock_reply(prompt: str) -> str:
    if "Extract the contact name" in prompt:
        matches = re.findall(
            r"Name:\s*([^;\n}\"<]+);\s*Email:\s*([^;\n}\"<]+);\s*Country:\s*([^;\n}\"<]+)",
            prompt,
        )
        if not matches:
            raise ValueError("contact fields not found in prompt")
        name, email, country = (part.strip() for part in matches[-1])
        return json.dumps({"result": {"name": name, "email": email, "country": country}})

    if "Solve the arithmetic expression" in prompt:
        matches = re.findall(r"Compute\s+([0-9+\-*()\s]+)\.", prompt)
        if not matches:
            raise ValueError("arithmetic expression not found in prompt")
        expr = matches[-1].strip()
        answer = eval_arithmetic(expr)
        return f"<reasoning>Work through {expr} step by step.</reasoning>\n<answer>{answer}</answer>"

    tickets = re.findall(r"<ticket>(.*?)</ticket>", prompt, re.S)
    ticket_text = tickets[-1] if tickets else prompt
    return f"<department>{classify_ticket(ticket_text)}</department>"


class MockHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        try:
            body = json.loads(raw)
            messages = body.get("messages", [])
            prompt = "\n".join(str(m.get("content", "")) for m in messages)
            content = mock_reply(prompt)
        except Exception as err:
            self.send_error(400, str(err))
            return
        payload = {
            "id": "chatcmpl-mock",
            "object": "chat.completion",
            "model": body.get("model", "mock"),
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": content},
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 24, "completion_tokens": 12, "total_tokens": 36},
        }
        data = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def load_rows(path: str):
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def validate_example(name: str, spec: dict):
    base = os.path.join(HERE, name)
    config_path = os.path.join(base, "assay.toml")
    if not os.path.isfile(config_path):
        raise AssertionError(f"{name}: missing assay.toml")
    splits = {}
    for split in ("train", "val"):
        path = os.path.join(base, "data", f"{split}.jsonl")
        rows = load_rows(path)
        if not 30 <= len(rows) <= 50:
            raise AssertionError(f"{name}: {split} has {len(rows)} rows; expected 30-50")
        ids = [row.get("id") for row in rows]
        if len(set(ids)) != len(ids) or not all(ids):
            raise AssertionError(f"{name}: {split} ids are missing or not unique")
        for row in rows:
            inputs = row.get("inputs", {})
            expected = row.get("expected", {})
            if not isinstance(inputs.get(spec["input_key"]), str) or not inputs[spec["input_key"]].strip():
                raise AssertionError(f"{name}: {split} row {row.get('id')} has no {spec['input_key']} input")
            for key in spec["expected_keys"]:
                if key not in expected:
                    raise AssertionError(f"{name}: {split} row {row.get('id')} missing expected {key}")
            if name == "ticket-router":
                if expected["department"] not in ALLOWED_DEPARTMENTS:
                    raise AssertionError(f"{name}: bad department label")
                actual_department = classify_ticket(inputs["ticket"])
                if actual_department != expected["department"]:
                    raise AssertionError(
                        f"{name}: {split} row {row.get('id')} expected {expected['department']} but mock classifies as {actual_department}"
                    )
            if name == "math-cot":
                expr = re.search(r"Compute\s+(.+)\.$", inputs["problem"])
                if not expr:
                    raise AssertionError(f"{name}: bad arithmetic input")
                actual = str(eval_arithmetic(expr.group(1).strip()))
                if actual != expected["answer"]:
                    raise AssertionError(f"{name}: row {row.get('id')} expected {expected['answer']} but expression is {actual}")
        splits[split] = rows
    return config_path, splits


def run_cli(assay_bin: str, args, cwd: str, env: dict) -> str:
    proc = subprocess.run(
        [assay_bin] + list(args),
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f"command failed ({proc.returncode}): {' '.join(args)}\nstdout: {proc.stdout[-800:]}\nstderr: {proc.stderr[-800:]}"
        )
    return proc.stdout


def verify_example(name: str, spec: dict, assay_bin: str, port: int):
    config_path, splits = validate_example(name, spec)
    train = splits["train"]
    val = splits["val"]
    env = dict(os.environ)
    env["OPENAI_API_KEY"] = "verify-key"
    with tempfile.TemporaryDirectory(prefix=f"assay-example-{name}-") as work:
        local_config = os.path.join(work, "assay.toml")
        shutil.copyfile(config_path, local_config)
        with open(local_config) as f:
            text = f.read()
        old_url = 'base_url = "https://api.openai.com/v1"'
        old_cache = 'cache_db = ".assay/cache.sqlite"'
        if old_url not in text or old_cache not in text:
            raise AssertionError(f"{name}: config does not contain expected base_url/cache_db lines")
        text = text.replace(old_url, f'base_url = "http://127.0.0.1:{port}/v1"')
        text = text.replace(old_cache, 'cache_db = ""')
        with open(local_config, "w") as f:
            f.write(text)
        shutil.copytree(os.path.join(HERE, name, "data"), os.path.join(work, "data"))

        eval_out = run_cli(
            assay_bin,
            [
                "eval",
                "--config",
                "assay.toml",
                "--data",
                "data/val.jsonl",
                "--metric",
                spec["metric"],
            ],
            work,
            env,
        )
        report = json.loads(eval_out)
        summary = report["summary"]
        if summary["count"] != len(val) or summary["errors"] != 0:
            raise AssertionError(f"{name}: eval summary mismatch: {summary}")
        if abs(summary["mean_score"] - 1.0) > 1e-9:
            raise AssertionError(f"{name}: expected mock score 1.0, got {summary['mean_score']}")

        first = val[0]
        run_out = run_cli(
            assay_bin,
            [
                "run",
                "--config",
                "assay.toml",
                "--input",
                json.dumps(first["inputs"]),
            ],
            work,
            env,
        )
        prediction = json.loads(run_out)
        actual = prediction["outputs"].get(spec["output_key"])
        expected = (
            first["expected"]
            if spec["output_kind"] == "json"
            else first["expected"][spec["expected_keys"][0]]
        )
        if actual != expected:
            raise AssertionError(f"{name}: run output {actual!r} != {expected!r}")

        optimize_out = run_cli(
            assay_bin,
            [
                "optimize",
                "--config",
                "assay.toml",
                "--metric",
                spec["metric"],
                "--optimizer",
                "bootstrap_few_shot",
                "--max-candidates",
                "2",
                "--out",
                "compiled.json",
                "--checkpoint-db",
                "runs.sqlite",
                "--seed",
                "7",
            ],
            work,
            env,
        )
        optimized = json.loads(optimize_out)
        if optimized["program"] != name or optimized["optimizer"] != "bootstrap_few_shot":
            raise AssertionError(f"{name}: optimize summary has wrong program/optimizer")
        if abs(optimized["best_score"] - 1.0) > 1e-9 or optimized["resumed"]:
            raise AssertionError(f"{name}: optimize summary mismatch: {optimized}")
        if optimized["validation"]["count"] != len(val) or optimized["validation"]["errors"] != 0:
            raise AssertionError(f"{name}: validation summary mismatch")
        if optimized["trials"] != 2:
            raise AssertionError(f"{name}: expected 2 bootstrap candidates")
        with open(os.path.join(work, "compiled.json")) as f:
            compiled = json.load(f)
        if compiled["name"] != name or compiled["optimizer"] != "bootstrap_few_shot":
            raise AssertionError(f"{name}: compiled program mismatch")

        run_cli(
            assay_bin,
            ["export-dspy", "compiled.json", "-o", "dspy_state.json"],
            work,
            env,
        )
        with open(os.path.join(work, "dspy_state.json")) as f:
            state = json.load(f)
        module_id = "classify" if name == "ticket-router" else "extract" if name == "json-extractor" else "solve"
        if module_id not in state:
            raise AssertionError(f"{name}: exported DSPy state missing module {module_id}")
        fields = state[module_id]["signature"]["fields"]
        if not fields or fields[0]["prefix"] != f"{spec['input_key']}:":
            raise AssertionError(f"{name}: DSPy signature fields must start with the input field")
        versions = state["metadata"]["dependency_versions"]
        if versions.get("dspy") != "3.5.1":
            raise AssertionError(f"{name}: unexpected DSPy version metadata")

        diff_out = run_cli(
            assay_bin,
            ["diff", "compiled.json", "compiled.json"],
            work,
            env,
        )
        if diff_out.strip() != "identical":
            raise AssertionError(f"{name}: diff of identical programs failed")

        print(
            f"ok {name}: train={len(train)} val={len(val)} eval={summary['mean_score']:.2f} "
            f"optimize={optimized['best_score']:.2f} trials={optimized['trials']} dspy=exported diff=identical"
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--assay-bin", required=True, help="loopback-enabled assay benchmark binary")
    parser.add_argument("--only", choices=sorted(EXAMPLES), help="verify one example")
    args = parser.parse_args()

    if not os.path.isfile(args.assay_bin):
        parser.error(f"assay binary not found: {args.assay_bin}")

    class Server(ThreadingHTTPServer):
        request_queue_size = 128
        daemon_threads = True

    server = Server(("127.0.0.1", 0), MockHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        names = [args.only] if args.only else list(EXAMPLES)
        for name in names:
            verify_example(name, EXAMPLES[name], os.path.abspath(args.assay_bin), port)
        print(f"verified {len(names)} example(s)")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


if __name__ == "__main__":
    try:
        main()
    except AssertionError as err:
        print(f"verify failed: {err}", file=sys.stderr)
        sys.exit(1)
