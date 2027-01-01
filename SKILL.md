---
name: assay
description: Use Assay, a Blood 0.0.29 CLI and library for prompt programs, dataset evaluation, prompt optimization, and DSPy 3.5 state export. Use when running or changing Assay, writing assay.toml programs, evaluating or optimizing datasets, exporting DSPy state, or contributing Blood code.
---

# Assay

Assay is an early-development, native Blood tool for declaring prompt programs in `assay.toml`,
running them through OpenAI-compatible, Anthropic, or Gemini APIs, evaluating JSONL datasets,
optimizing prompts/demos with five optimizers, and exporting learned state as DSPy 3.5 JSON.
It is a Blood workspace pinned to toolchain `0.0.29`.

## Ground rules for coding agents

- Use Blood `0.0.29`. Read the installed Blood skill at
  `~/.blood/toolchains/0.0.29/share/skill/` before editing `.blood` files.
- Check package APIs with `blood pkg search <name>` and `blood map --sig '<pattern>'` instead of
  guessing.
- Do not add stubs, `TODO`, `unimplemented`, fake results, or skipped tests.
- Keep `assay.core` pure (`caps: []`). Put I/O, network, process, and FFI effects in their own
  packages and inject deterministic layers in tests.
- Put `needs` before `fails` on functions; use typed error enums; tests must not call live LLM
  APIs.
- Never invent benchmark numbers. Report only real measurements with hardware and versions.
- License is MIT. Keep docs honest about limits and unsupported behavior.

## Build and checks

From the repository root:

```sh
blood check
blood test          # 61 tests, all offline
blood lint          # exits 0; advice-level findings remain, no warnings
blood build assay.cli.main -o assay
blood build assay.cli.bench.main --opt 3 --lto thin -o /tmp/assay-bench-bin   # loopback benchmark entry
python3 examples/verify.py --assay-bin /tmp/assay-bench-bin
```

`assay.cli.main` is the normal CLI and refuses plain `http://` and private addresses.
`assay.cli.bench.main` (`packages/assay-cli/bench_main.blood`) enables loopback/private HTTP
only for the local mock-server benchmarks and example verifier. Do not merge that transport
into the default entry.

## Repository map

- `packages/assay-core`: pure types, XML/Chat/JSON/JSON Schema adapters, `Predict`, `ChainOfThought`,
  `ReAct`, pipelines, `assay.toml` parser, JSONL/CSV datasets, compiled JSON, DSPy state codec.
- `packages/assay-metrics`: pure metrics, LLM judge, exec metric, metric spec parser.
- `packages/assay-lm`: provider codecs, rate limiter/backoff/pricing/cache keys, SQLite cache
  and run store, `LmClient.Live` over `http.Client`.
- `packages/assay-opt`: bounded evaluator, `Scorer`, and `bootstrap_few_shot`,
  `bootstrap_random_search`, `mipro_v2`, `gepa`, `simba`.
- `packages/assay-cli`: `assay init|run|eval|optimize|diff|export-dspy|cache`, `TUI`/FFI/Python
  wrapper not yet built.
- `examples/`: `ticket-router`, `json-extractor`, `math-cot` plus `verify.py`.
- `benchmarks/`: local mock LLM server, Assay vs DSPy 3.5.1 scripts, results in
  `benchmarks/results/bench.json` (500 examples) and `bench_scale.json` (2,000 examples), and
  `benchmarks/widgets` (`assay.bench.widgets`), the native Blood PNG chart generator using
  `image`, `text.font`, and `svg`.
- `README.md`, `PLAN.md`, `CHANGELOG.md`, `SECURITY.md`, `CONTRIBUTING.md`.

## CLI quick reference

Defaults: `--config assay.toml`, `--data data/val.jsonl`, `--train data/train.jsonl`,
`--out compiled.json`, `--checkpoint-db .assay/runs.sqlite`; relative paths resolve from the
current directory. `run` and `eval` use `compiled.json` as input when present, otherwise the
baseline program. `optimize` starts from the baseline program and writes `--out`.
`--max-concurrency` overrides `lm.max_concurrency`; `0` maps to `1`, and the evaluator clamps
workers to `1-128`. The evaluator uses a scoped `fork` worker pool that claims example indices
dynamically because Blood 0.0.29's `std.tasks.for_n_bounded` caps at 64 workers.

| Command | Purpose |
|---|---|
| `assay init [DIR] [--force]` | Write starter config, sample train/val JSONL, and `.assay/`. |
| `assay run [--input JSON \| --input-file PATH]` | Run one input (default stdin) and print `RunResult` JSON. |
| `assay eval [--metric SPEC] [--max-concurrency N] [--verbose]` | Evaluate a JSONL split and print a JSON report. Default metric is `exact_match` on the first module output; `--verbose` includes per-example results. |
| `assay optimize [--optimizer NAME] ...` | Run one optimizer and write compiled JSON plus a JSON summary. |
| `assay diff LEFT RIGHT` | Compare two compiled files field by field; prints `identical` or differences. |
| `assay export-dspy PROGRAM [-o PATH] [--dspy-version VER]` | Write DSPy 3.5 state-only JSON (default version `3.5.1`). |
| `assay cache stats\|clear [--db PATH]` | Show or clear LM response cache entries without creating a missing DB. |

Exit codes: `0` success, `1` command/runtime failure or `eval` with per-example errors, `2`
CLI usage error. `eval` still prints its JSON report on per-example failures and writes
`assay: N of M example(s) failed` to stderr.

Optimizer names: `bootstrap_few_shot` (default), `bootstrap_rs` (stored as
`bootstrap_random_search`), `mipro_v2`, `gepa`, `simba`; aliases `fewshot`,
`bootstrap-few-shot`, `bootstrap-rs`, `bootstrap_random_search`, `mipro`, `mipro-v2`.
Knobs: `--max-candidates` (BootstrapFewShot), `--num-trials` (BootstrapRS), `--max-trials`
(MIPROv2), `--num-candidates` (SIMBA), `--max-generations` / `--max-metric-calls` /
`--max-usd` (GEPA). `--threshold` is the optimizer pass threshold (0-1), not the metric
threshold. `--resume` continues `--run-id` (default `<program>:<canonical optimizer>`) from
`--checkpoint-db`. Optimizers currently optimize only the first module.

If `[reflection_lm]` is set, its `provider`, `base_url`, and `api_key_env` must match `[lm]`;
only model and temperature may differ. Live commands resolve the provider key from
`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, or `GEMINI_API_KEY` (or `api_key_env`) before cache
lookup. The normal CLI requires HTTPS; Blood TLS is pre-alpha and unaudited.

## `assay.toml` essentials

```toml
[program]
name = "ticket-router"
adapter = "xml"                  # xml, chat, json, or json_schema

[lm]
provider = "openai"              # openai, anthropic, or gemini
model = "gpt-4o-mini"
base_url = "https://api.openai.com/v1"
temperature = 0.0
max_concurrency = 8
rpm_limit = 0
tpm_limit = 0
cache_db = ".assay/cache.sqlite"
parse_retries = 1                # retries after parse errors, 0-8 (default 1)

[[modules]]
id = "classify"
kind = "predict"                 # predict, chain_of_thought, or react
instruction = "Classify the customer ticket into billing, technical, account, or other."
inputs = [
  { name = "ticket", type = "string", desc = "Customer ticket text" }
]
outputs = [
  { name = "department", type = "enum(billing,technical,account,other)", desc = "Target team" }
]

# Optional pipeline module:
# [[modules]]
# id = "reply"
# inputs = [{ name = "dept", type = "string" }]
# bindings = [{ input = "dept", source = "classify.department" }]
# max_steps = 8              # ReAct step budget
```

Field types: `string`/`str`, `int`/`integer`, `float`/`number`, `bool`/`boolean`,
`list`/`array`, `json`/`object`, and `enum(a,b,...)`. A module must declare at least one
output. The `json_schema` adapter attaches a JSON Schema built from the module outputs and
uses each provider's native structured-output request fields (OpenAI-compatible
`response_format`, Anthropic `output_config.format`, Gemini `responseJsonSchema`). Native
schema fields are sent only when every output is a scalar or enum; `list` and `json` outputs
stay prompt-based JSON because they are untyped. OpenAI `strict` is on only when every output
is a required scalar or enum. `parse_retries` in `[lm]` retries a failed parse with the error
and requested fields in a follow-up user message; JSON parsing also accepts stringly typed
values (`"42"`, `"yes"`, `"[1,2]"`).

`chain_of_thought` adds an optional `reasoning` output before declared outputs. ReAct
modules accept `tools` entries (`name`, `description`, `kind`, and command details); the CLI
provides `ToolRunner.Disabled`, so tool execution is not enabled by the default binary.

Dataset rows are nested JSON objects: `{ "id": optional, "inputs": { ... },
"expected": { ... } }`; `inputs` is required and must be an object, while `id`, `expected`,
and `metadata` are optional. Metrics are `name[:key=value,...]`: `exact_match`, `token_f1`,
`contains`, `regex`, `json_valid`, `json_field_match` (`expected_field` selects an example
field whose value is a JSON object or JSON string; omit it to compare the whole expected
map), `llm_judge`, and `exec` (JSON on stdin/stdout, timeout). Normalization options include
`ignore_case`, `normalize_whitespace`, `strip_punctuation`, `threshold`, and `field`. Examples:
`exact_match:field=department`, `json_field_match:field=result`, `exact_match:field=answer`.

## Examples and offline verification

Each example has `assay.toml`, 32 training rows, 32 validation rows, and a README with live
commands:

| Example | Program | Adapter | Recommended metric |
|---|---|---|---|
| `examples/ticket-router` | 4-class ticket classifier | `xml` | `exact_match:field=department` |
| `examples/json-extractor` | JSON contact extractor | `json` | `json_field_match:field=result` |
| `examples/math-cot` | Chain-of-thought arithmetic solver | `xml` | `exact_match:field=answer` |

`examples/verify.py --assay-bin <binary> [--only NAME]` rewrites temporary config copies to
use a local mock server and disables the cache, then checks split sizes/id uniqueness/shape and
runs `eval`, `run`, `optimize`, `export-dspy`, and `diff` through the real CLI binary.

## Python and DSPy 3.5 interop

`assay export-dspy compiled.json -o dspy_state.json` writes DSPy state-only JSON:

- Top-level keys are module ids. Each has `traces: []`, `train: []`, `demos` (flat objects with
  input/output keys), `signature` (`instructions`, `fields` with `prefix` and `description`),
  and `lm: null`.
- `signature.fields` are ordered inputs first, then outputs, because DSPy 3.5.1
  `Signature.load_state` zips fields positionally. Do not reorder them to output-first.
- Signature field names for `chain_of_thought` include the extra `reasoning` output before
  declared outputs. Match this in the Python `dspy.Signature` or use a placeholder field.
- Load with `dspy.Module.load("dspy_state.json")` on a module with the same flat predictor
  attribute names and matching signature field order. Use `dspy.Predict` with that signature.
- `lm` is `null`, so loading does not restore an LM or endpoint. DSPy pickle directories are
  unsupported. Reverse import is library-only (`import_dspy_state`, `merge_dspy_states`); there
  is no `import-dspy` CLI command or Python wrapper. CI does not install DSPy, so Python loads
  are documented and locally checked, not CI-tested.

## Benchmarks

`benchmarks/run_bench.py` compares Assay with DSPy 3.5.1 against a local OpenAI-compatible
mock server (20 ms latency, zero token cost, no cache, XMLAdapter, 100% exact match). Build
`assay.cli.bench.main` first (the README tables use `--opt 3 --lto thin`; plain build also
works). It supports comma-separated `--concurrency` values from 1 to 128, `--examples`,
`--reps`, `--out`, and `--file-name`; it asserts both sides score 1.0 with zero Assay errors
and records scores, binary size, and per-side peak RSS. See README Speed for measured
500-example (16/64/128) and 2,000-example (16/64/128) results; do not claim results without a
real run. Regenerate the README hero and charts from the result JSON files with
`blood run assay.bench.widgets.main --release` from the repository root (needs a TrueType font).
All Assay product code and the chart generator are Blood; Python is only for the DSPy 3.5.1
comparison and local benchmark/example scripts.

## Known limits

- TUI dashboard, `packages/assay-ffi`, and `python/assay_opt` are not built yet.
- Optimizers optimize the first module only; GEPA's `max_usd` is checked between calls, not
  reserved up front; checkpoint/trial/Pareto writes are separate SQL statements.
- Reflection/proposal helpers have deterministic fallbacks; MIPROv2 uses a small categorical
  TPE; GEPA evaluates candidates on full validation.
- Live provider calls are untested in CI (tests use stubs/scripted LMs); local cache hits do
  not populate provider-reported cached tokens; only numeric `Retry-After` is parsed.
- Blood TLS is pre-alpha and unaudited; CLI `[reflection_lm]` connection fields must match
  `[lm]`.
