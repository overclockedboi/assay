<p align="center">
  <img src="docs/banner.png" alt="Assay — native DSPy 3.5-compatible prompt compiler and optimizer in Blood" width="100%">
</p>

# Assay

[![CI](https://github.com/overclockedboi/assay/actions/workflows/ci.yml/badge.svg)](https://github.com/overclockedboi/assay/actions/workflows/ci.yml)
[![Listed on blood.so](https://blood.so/badges/overclockedboi--assay.svg)](https://blood.so/project/overclockedboi--assay/?utm_source=github&utm_medium=badge)

**A native DSPy 3.5-compatible prompt compiler and optimizer, written in [Blood](https://github.com/anomalyco/blood).**

<p align="center">
  <img src="docs/speed-hero.png" alt="Assay is 5.19x faster than DSPy 3.5.1 on the 2,000-example mock-LLM benchmark: 0.416 s vs 2.161 s at 128 workers" width="100%">
</p>

<p align="center">
  <strong>5.19× faster than DSPy 3.5.1 on the 2,000-example mock-LLM benchmark</strong> · 4,803 examples/s at 128 workers · 58.7 MB peak RSS · 8.07 MB native binary
</p>

<p align="center">
  <sub>Measured on a local mock LLM with 20 ms latency, 2,000 examples, XML adapter, no cache; median of 3 runs on Apple M3 Pro. <a href="#speed">See the Speed section ↓</a></sub>
</p>

Assay is an early-stage project. Its goal is a small native binary and Blood library that can
define declarative LLM programs, run parallel evaluations with caching, optimize prompts with
GEPA, MIPROv2, SIMBA, and BootstrapFewShot, and exchange compiled prompt state with Python DSPy.

> **Status: early development.** `assay.core`, `assay.metrics`, `assay.lm`, `assay.opt`, and
> `assay.cli` exist today. Three runnable examples are in `examples/`, and `SKILL.md` gives
> coding agents working notes. There is no FFI library or Python wrapper yet. LM providers and
> the SQLite cache/run store are implemented and tested offline against an HTTP stub; evaluator
> and optimizer tests use a deterministic scripted LM. CI makes no live provider calls.

## What works now

### `packages/assay-core` (namespace `assay.core`, `caps: []`)

- **Data model**: `FieldType`, `FieldSpec`, `Signature`, `Example`, `Demo`, `Message`, `Usage`,
  `LmRequest` / `LmResponse`, `LmError`, `StepTrace`, `Prediction`, `ModuleState`,
  `CompiledProgram`, `ProgramSpec`, `ModuleSpec`, `ToolSpec`, `MetricResult`.
- **Effects**: `LmClient` and `ToolRunner` are `shareable` services so bounded parallel workers
  can call them. Tests inject a deterministic layer, so core tests need no network and use no API
  keys.
- **Adapters**:
  - `XMLAdapter` (default) with `<field>...</field>` tags, field descriptions, enum hints,
    markdown-fence stripping, out-of-order parsing, case-insensitive enum matching, and
    actionable `ParseError` messages. Falls back to JSON when XML tags are absent and the
    response contains a JSON object.
  - `ChatAdapter` with `[[ ## field ## ]]` markers and `[[ ## completed ## ]]`.
  - `JSONAdapter` with strict JSON object output, fenced-JSON extraction, and type/enum checks.
  - `JsonSchemaAdapter` (`adapter = "json_schema"`): JSON output plus a JSON Schema built from
    the signature outputs (types, enums, descriptions, required fields,
    `additionalProperties: false`). Requests carry provider-native structured-output fields:
    OpenAI-compatible `response_format` (`json_schema`, with `strict` when every output is a
    required scalar or enum), Anthropic `output_config.format`, and Gemini
    `generationConfig.responseJsonSchema`. Native schema fields are sent only when every
    output is a scalar or enum; `list` and `json` outputs stay prompt-based JSON because they
    are untyped.
- **Validation repair**: `predict` retries up to `[lm] parse_retries` times (default 1, max 8)
  after a parse error. Each retry appends the failed reply and a user message with the parse
  error and requested output fields; usage adds up all attempts. JSON parsing also coerces
  stringly typed values from weaker or local models (`"42"` for an int, `"0.5"` for a float,
  `"yes"`/`"1"` for a bool, or a JSON array string for a list).
- **Modules and pipelines**: `Predict`, `ChainOfThought` (injects a `reasoning` output), and a
  basic `ReAct` loop with a step budget and a pluggable `ToolRunner`. `Pipeline` runs modules in
  order and binds inputs to upstream outputs such as `classify.department`. Tests cover the
  two-module pipeline and a ReAct tool call followed by a final answer.
- **Declarative specs**: `parse_program_toml` reads `assay.toml` (`[program]`, `[lm]`,
  optional `[reflection_lm]`, `[[modules]]`, field types, bindings, tools) using `pkg/toml`.
- **Datasets**: JSONL and CSV loaders, plus deterministic train/validation splitting.
- **Compiled state**: pretty JSON save/parse for `CompiledProgram`.
- **DSPy 3.5 interop**: `export_dspy_state` writes the state-only JSON shape used by DSPy 3.5
  (`predictor -> traces/train/demos/signature/lm` plus `metadata.dependency_versions`), with
  signature fields ordered inputs first, then outputs, to match DSPy 3.5.1 positional loading.
  `import_dspy_state` and `merge_dspy_states` read that shape back. CI does not install
  `dspy`, so live Python loads are not part of CI.

### `packages/assay-metrics` (namespace `assay.metrics`, `caps: [.Process]`)

- **Pure metrics**: `exact_match`, `token_f1`, `contains`, `regex`, `json_valid`, and
  `json_field_match`, each with configurable field selection, normalization, threshold, and
  feedback. `parse_metric_config` parses specs such as
  `exact_match:field=answer,ignore_case=true` or
  `json_field_match:field=answer,expected_field=answer,threshold=0.9`. For
  `json_field_match`, `expected_field` selects a field in the example whose value is a JSON
  object or a JSON string containing an object; when omitted, the whole expected map is
  compared. `ignore_case`, `normalize_whitespace`, and `strip_punctuation` apply to field
  comparison.
- **Judge metric**: `eval_llm_judge` sends a rubric plus expected and predicted text through the
  `LmClient` service and parses `{"score": ..., "feedback": "..."}` JSON.
- **External metric**: `eval_exec_metric` sends `{example, prediction, trace}` JSON on stdin to a
  shell command and reads `{"score": ..., "feedback": "..."}` JSON from stdout. It has a
  configurable timeout (`timeout_ms`, default 30 seconds) and clear errors.
- Eight offline tests cover every metric, the config parser, the judge layer, and shell commands.

### `packages/assay-lm` (namespace `assay.lm`)

- **Provider codecs** for OpenAI-compatible, Anthropic, and Gemini APIs: endpoint URLs, auth
  headers, request body encoding (including `response_format` JSON Schema for OpenAI-compatible
  APIs, `output_config.format` for Anthropic, and `responseJsonSchema` for Gemini), response
  parsing (text and token usage), and error message extraction. API keys are sent in headers,
  never in URLs.
- **Live layer** `LmClient.Live(config: LiveLmConfig)`: sends requests through `pkg/http`'s
  `http.Client`, caches responses by content key, retries 429 and 5xx responses and retryable
  transport errors (each attempt consumes rate-limit tokens), honors numeric `Retry-After`
  seconds, and records USD cost from a pricing table. Request `temperature` and `max_tokens`
  apply when non-zero; otherwise the layer uses the config values. `resolve_api_key` reads the
  standard environment variable (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`) or a
  named variable.
- **Pure control logic**: token-bucket requests-per-minute and tokens-per-minute limiter;
  exponential backoff with deterministic seeded jitter; pricing lookup and cost estimation;
  token estimates; SHA-256 content-addressed cache keys over provider, base URL, model,
  sampling parameters, seed, and message order/content.
- **SQLite store** through `pkg/bsqlite` in WAL mode: `cache_entries` for LM responses, and
  `runs`, `trials`, and `pareto_entries` tables with save/load helpers for `--resume`.
  Replacing a run's Pareto entries is transactional.
- Fourteen offline tests cover all three provider codecs, structured-output request bodies,
  structured schema forwarding in the live layer, cache keys, backoff, pricing, the token
  bucket, SQLite cache and run-store round-trips, the live layer through `http.Client.Stub`
  (including cache reuse, auth errors, rate-limit retries, and config sampling defaults), and
  environment key lookup.

> **TLS warning:** HTTPS requests use Blood's `pkg/tls` stack through `pkg/http`. Blood's TLS and
> cryptography packages are early pre-alpha and unaudited. Do not use them in production.

### `packages/assay-opt` (namespace `assay.opt`, deps `assay.core`, `assay.metrics`, `assay.lm`)

The package declares the union of its workspace dependencies' capabilities
(`caps: [.Clock, .Env, .Fs, .Net, .Process, .Random, .Scheduler, .Stdio]`) because Blood requires
a package to declare the capabilities of its dependencies; `assay.metrics` needs `.Process` and
`assay.lm` declares all eight. The evaluator itself needs only `std.tasks`, the LM and tool
services, and a `Scorer`.

- **Bounded-concurrency evaluator** (`evaluator.blood`): `evaluate(spec, program, examples,
  max_concurrency)` starts `worker_count(max_concurrency, examples.len())` scoped `fork` tasks
  (1 to 128 workers, never more than the example count). Workers claim the next example index
  from a shared atomic counter and return `(index, result)` pairs, so slow requests do not
  block idle workers and the main thread restores input order. This bypasses Blood 0.0.29's
  `std.tasks.for_n_bounded` 64-worker cap, so 65-128 workers are really concurrent. LM and
  scorer failures become zero-score `ExampleResult` entries with `error` text instead of
  aborting the run. `summarize` / `EvalSummary` report mean score, pass rate, nearest-rank
  latency p50/p95/p99, cache hit rate (cached prompt tokens / prompt tokens, clamped to 1.0),
  prompt/completion/cached tokens, USD cost, and errors. `evaluate_with_progress` runs examples
  in worker-sized batches through `evaluate` and calls the callback on the caller thread after
  each result with `(completed, total, mean_score_so_far)`.
- **Scoring effect**: `Scorer` is a `shareable` service. `Scorer.Metric(cfg, judge)` covers pure
  metrics and `llm_judge` through `assay.metrics`; `Scorer.MetricExec(cfg, judge)` additionally
  needs `std.sys.Process` for `exec` metrics.
- **Optimizers** (`bootstrap.blood`, `mipro.blood`, `gepa.blood`, `simba.blood`): each takes a
  `ProgramSpec`, examples, and a config struct; every optimizer optimizes the **first module**
  of a multi-module program and returns `OptimizeResult` (`program`, baseline/best scores,
  final validation report, trials, lineage, metric calls, generations, cost, resumed flag).
  - `bootstrap_few_shot`: teacher rollout with labeled seed demos, trace-verified demos, and
    seeded candidate demo subsets over validation.
  - `bootstrap_random_search`: teacher-verified plus labeled demos, then seeded random demo
    subsets over validation (BootstrapRS).
  - `mipro_v2`: grounded instruction proposals with deterministic dedupe,
    bootstrapped/labeled and seeded demo sets, categorical TPE over instruction and demo-set
    choices (median good/bad split with smoothed good/bad weights), minibatch trials, and
    full-validation checkpoints on the checkpoint interval, final trial, first trial, or a new
    best minibatch. MIPROv2 trial and lineage `score` fields are minibatch scores;
    `best_score` and `validation` come from full validation, and `program.history` records
    the baseline, full-validation checkpoints, and the final validation score.
  - `gepa`: per-example Pareto frontier persisted in `pareto_entries`; parent sampling from the
    frontier owner of a seeded validation example; reflection on a failed-result minibatch;
    instruction mutation with a deterministic correction fallback; lineage with parent ids;
    budgets `max_metric_calls`, `max_usd`, and `max_generations`. `max_metric_calls` counts
    every evaluated example including baseline and final validation. `max_usd` is checked
    between calls, not reserved up front: baseline validation runs before the first check,
    reflection can cross the limit before the loop stops, and a candidate evaluation can
    cross it after the pre-evaluation check, so spend can exceed `max_usd` by baseline or one
    call's cost. Baseline evaluation is clamped to the metric-call budget when the budget is
    smaller than validation.
  - `simba`: seeded minibatches from train (or validation when train is empty), baseline versus
    seed-labeled-demo rollouts, mean absolute per-example score difference as batch variance,
    top-half high-variance batches, demos from passing seed rollouts where the baseline
    failed, rule synthesis from wins and failures, and candidates for rules only, winning
    demos, rules plus demos, and seeded demo variants.
- **Checkpoint/resume**: set `checkpoint_db` to a SQLite path, set `run_id` to a run name, and
  set `resume = true` to continue a run. Runs, trial results, and GEPA's Pareto frontier use
  `assay.lm`'s `runs`, `trials`, and `pareto_entries` tables (`payload` columns hold JSON
  checkpoints or `TrialResult` JSON). With `checkpoint_db: ""` no store is opened. MIPROv2 and
  GEPA skip already evaluated trials/generations; SIMBA restores mined state and extends its
  candidate list to `num_candidates`; BootstrapFewShot and BootstrapRS reload the saved
  program and trial history and rerun rollouts for remaining configured candidates, and reject
  a corrupt saved program payload. Checkpoint payloads include per-candidate results (including
  traces), so large runs produce large rows. Run, trial, and Pareto writes are separate SQL
  statements rather than one transaction, so a crash between them can leave a trial row newer
  than its run checkpoint.
- **Fourteen offline tests** (`opt_tests.blood`) cover summary percentiles/cache hit rate/errors,
  progress callbacks, `Scorer.Metric` with `llm_judge`, `Scorer.MetricExec` with `exec`, LM and
  scorer error capture, bounded concurrency (`max_active` never exceeds the worker cap), more
  than 64 concurrent workers with input order preserved, dynamic load balancing when one
  example blocks, both bootstrap optimizers with persistence and resume, corrupt-checkpoint
  rejection, MIPROv2 with resume, GEPA frontier/lineage/resume and all three budgets (including
  post-reflection USD stopping), and SIMBA winning demos/synthesis/resume. The synthetic ticket-classification
  task uses a fixed-seed `ScriptedLm`, `TicketScorer`, `std.sys.MemFs`, and `PoolTasks`; every
  optimizer improves validation from 0.5 to 1.0. These tests prove the wiring and search loops
  offline, not live-model quality.

Known limits of `assay-opt`:

- Only the first module is optimized; multi-module prompts share no joint search yet.
- Reflection, proposal, and rule-synthesis helpers fall back to appending deterministic
  correction/tactic text when the reflection LM fails or returns an unchanged instruction.
- MIPROv2's TPE is a small categorical implementation: median good/bad split, smoothed
  good/bad ratios, one weighted sample per dimension, then a random untried pair when needed.
- GEPA reflects on failed results but evaluates every candidate on full validation;
  `minibatch_size` limits the reflected failure set, not evaluation cost. `max_usd` is not a
  hard pre-flight reservation: baseline, reflection, and candidate evaluation can each cross
  the limit before the next check (see above).
- SIMBA's "high variance" is mean absolute score difference between baseline and seed-demo
  rollouts on each mined batch; it keeps the top half sorted by variance.
- Optimizers have not been run against live providers in CI, and progress callbacks are not
  invoked from worker threads.

### `packages/assay-cli` (namespace `assay.cli`, entry `assay.cli.main`)

`assay` is the native command-line front end over `assay.core`, `assay.metrics`, `assay.lm`,
and `assay.opt`. It uses `@derive(cli.Command)` for parsing, help, and version output, and
provides the live layers (`http.Client.Host`, `tls.Unaudited`, `assay.lm.LmClient.Live`,
`assay.opt.Scorer.MetricExec`, `assay.core.ToolRunner.Disabled`) from `main`.

| Command | What it does |
|---|---|
| `assay init [DIR] [--force]` | Writes starter `assay.toml` (ticket-router, OpenAI gpt-4o-mini, XML adapter), `data/train.jsonl`, `data/val.jsonl`, and `.assay/`. Refuses to overwrite existing files without `--force`. |
| `assay run [--config PATH] [--compiled PATH] [--input JSON \| --input-file PATH]` | Runs one input (default stdin) and prints `RunResult` JSON. Uses `compiled.json` when present and `--compiled` is omitted, otherwise the baseline program. |
| `assay eval [--config PATH] [--data PATH] [--compiled PATH] [--metric SPEC] [--max-concurrency N] [--verbose]` | Evaluates a JSONL dataset (default `data/val.jsonl`) with `assay.opt.evaluate`. Prints JSON with `program`, `metric`, `source`, `summary`, and `results` (empty unless `--verbose`). |
| `assay optimize ...` | Runs one optimizer and writes compiled program JSON. Prints a JSON summary (`program`, canonical `optimizer`, `out`, `baseline_score`, `best_score`, `validation`, `trials`, `metric_calls`, `generations`, `cost_usd`, `resumed`). |
| `assay diff LEFT RIGHT` | Compares two compiled JSON files: program, adapter, optimizer, scores, history, module order, module instructions, demos, and signatures; prints `identical` when equal. |
| `assay export-dspy PROGRAM [-o PATH] [--dspy-version VER]` | Writes DSPy 3.5 state-only JSON to stdout or `-o` file (default version `3.5.1`). |
| `assay cache stats\|clear [--config PATH] [--db PATH]` | Reports or clears `cache_entries`; the DB comes from `--db` or `lm.cache_db` in config (default `.assay/cache.sqlite` from `init`). A missing DB reports `0 entries` / `removed 0 entries` without creating a file. |

Defaults and behavior:

- `--config` defaults to `assay.toml`; `--compiled` defaults to `compiled.json` when that file
  exists, otherwise the baseline program; `--data` defaults to `data/val.jsonl`. Relative paths
  in config values and flags resolve from the current working directory.
- The default metric is `exact_match:field=<first module output>`; use `--metric` for any
  `assay.metrics.parse_metric_config` spec.
- `--max-concurrency` overrides `lm.max_concurrency`; the evaluator clamps workers to 1-128
  and a CLI value of `0` maps to 1.
- `optimize` defaults: `--optimizer bootstrap_few_shot`, `--train data/train.jsonl`, `--val
  data/val.jsonl`, `--out compiled.json`, `--checkpoint-db .assay/runs.sqlite`. Accepted
  optimizer names are `bootstrap_few_shot`, `bootstrap_rs` (stored as
  `bootstrap_random_search`), `mipro_v2`, `gepa`, and `simba`, plus aliases `fewshot`,
  `bootstrap-few-shot`, `bootstrap-rs`, `bootstrap_random_search`, `mipro`, and `mipro-v2`.
  Knobs map to optimizer config fields: `--max-candidates` (BootstrapFewShot), `--num-trials`
  (BootstrapRS), `--max-trials` (MIPROv2), `--num-candidates` (SIMBA), and `--max-generations`
  / `--max-metric-calls` / `--max-usd` (GEPA). `--seed` defaults to 0, `--threshold` (0-1,
  clamped) sets the optimizer pass threshold (not the metric threshold), and `--run-id`
  defaults to `<program>:<canonical optimizer>`. `--resume` continues that run id from
  `--checkpoint-db`. The compiled program is always written to `--out`. If `[reflection_lm]`
  is present, its `provider`, `base_url`, and `api_key_env` must match `[lm]`; the reflection
  model and temperature are forwarded through the single `LmClient.Live` layer. Mismatched
  connection settings make `optimize` exit `1` with an `assay: reflection_lm ...` error.
- `init` records `cache_db = ".assay/cache.sqlite"`; `run`, `eval`, and `optimize` create
  parent directories for cache and checkpoint paths when needed.
- Exit codes: `0` on success (including `--help`/`--version` and `eval` with no per-example
  failures), `1` on command failures (bad config/dataset/compiled file, missing API key,
  optimizer failure) or when `eval` records errors in `summary.errors`, and `2` on CLI usage
  errors. On per-example failures `eval` still prints its JSON report and writes
  `assay: N of M example(s) failed` to stderr. Command errors go to stderr as `assay: ...`.
- Live transport: the entry point provides `http.Client.Host` plus `tls.Unaudited`, resolves
  the provider key with `assay.lm.resolve_api_key`, and uses `assay.opt.Scorer.MetricExec`
  and `assay.core.ToolRunner.Disabled`. Blood's HTTP client defaults reject plain `http://`
  URLs (HTTPS only); the separate benchmark entry `assay.cli.bench.main`
  (`packages/assay-cli/bench_main.blood`) enables loopback HTTP and private addresses for local
  mock-server benchmarks and example verification. The default binary does not enable it.
- Local response-cache hits are served before HTTP, but the stored response's
  `cached_tokens` is provider-reported, so `summary.cache_hit_rate` is not a local cache-hit
  ratio; use `cache stats` for entry counts.

Known limits of `assay-cli`:

- Ten offline tests (`cli_tests.blood`) call `exec_words` under `MemFs`, `Clock.Fixed`,
  `Env.Fixed`, `Stdio.Capture`, `Process.Test`, `Tasks.Deterministic`, and
  `http.Client.Stub`. They cover parsing/help/version/usage errors, `init` and `--force`,
  `run` from flag/file/stdin and error cases, `eval` summary/verbose/failure-exit/cache and
  cache commands, dispatch of all five optimizers, BootstrapFewShot checkpoint/resume,
  `reflection_lm` match/mismatch handling, explicit `--compiled` and default `compiled.json`,
  unknown optimizer handling, config/dataset/metric/key/compiled-state errors, `diff`
  (adapter, history, signatures, module order), and `export-dspy`. No live provider calls are
  made in tests.
- There is no TUI dashboard, C ABI/FFI library, or Python wrapper yet.
- Optimizers still optimize only the first module, inherited from `assay-opt`.
- `eval` writes its JSON report, adds `assay: N of M example(s) failed` to stderr, and exits `1`
  when per-example LM/scorer errors are recorded; machine consumers should check `summary.errors`.
- Live commands resolve the provider API key before evaluating, so a cache-only `eval` still
  needs the environment variable; `[reflection_lm]` must share `provider`, `base_url`, and
  `api_key_env` with `[lm]` (only model and temperature may differ).

## Not built yet

| Component | Status |
|---|---|
| `packages/assay-cli` TUI dashboard | Planned |
| `packages/assay-ffi` and `python/assay_opt` ctypes bridge | Planned |

See [PLAN.md](PLAN.md) for the full roadmap and design notes. Known limits of the current code
are listed there too: LM provider codecs and optimizers are tested offline, numeric
`Retry-After` only, optimizers target the first module only, GEPA's `max_usd` is checked
between calls rather than reserved up front, checkpoint/trial/Pareto writes are not one
transaction, and the CLI defaults to HTTPS-only transport.

## Requirements

- [Blood](https://github.com/anomalyco/blood) **0.0.29** (pinned in `workspace.blood`)
- Clang 16 or newer (Blood compiles native code with it)
- Optional for local benchmarks: Python 3 with DSPy 3.5.1 for the comparison
- For regenerating README charts: a TrueType font (Avenir Next, DejaVu Sans, Liberation Sans,
  Arial, or Helvetica); `blood pkg fetch` gets the first-party `image`, `text.font`, and `svg`
  packages used by `benchmarks/widgets`

Verify the toolchain:

```sh
blood --version   # blood 0.0.29 (...)
```

## Quick start

Run the checks and tests, then build the CLI from the repository root:

```sh
git clone https://github.com/overclockedboi/assay.git
cd assay

blood pkg fetch
blood check
blood lint
blood test
blood build assay.cli.main -o ./assay

./assay --version
./assay init ./demo
# Set OPENAI_API_KEY (and point [lm].base_url at an HTTPS endpoint), then:
cd ./demo
../assay eval
```

CLI relative paths (`assay.toml`, `data/...`, `compiled.json`, `--out`, cache and checkpoint
DBs) resolve from the current working directory, so run project commands from inside the
project directory and use `../assay` for the binary outside it.

Expected result: `blood check` is clean, `blood lint` exits 0 (only advice-level findings such
as `needless_clone` remain), and all 61 tests pass: 15 in `assay.core`, 8 in `assay.metrics`,
14 in `assay.lm`, 14 in `assay.opt`, and 10 in `assay.cli`. No network, API keys, or external
processes beyond the offline shell commands in the exec metric test are needed for the
checks; `run`, `eval`, and `optimize` need a provider API key and a reachable HTTPS endpoint
unless you use test layers or a stub.

## Speed

Measured on 2026-12-31 on an arm64 Mac (Apple M3 Pro, 11 CPUs, Darwin 27.4.0), Blood 0.0.28,
Python 3.13.3, DSPy 3.5.1. Both programs classify the same 500 tickets with the XML adapter, no
response cache, and the same local OpenAI-compatible mock LLM server (fixed 20 ms latency, zero
token cost, no network). Both score 100% exact match. Wall time is the median of 3 end-to-end
runs and includes process startup. The benchmark binary is built with
`blood build assay.cli.bench.main --opt 3 --lto thin -o /tmp/assay-bench-bin` (8.07 MB;
`--lto thin` follows Blood's HTTP benchmark guidance and was slightly faster than the default
build in a side check). The separate benchmark entry enables loopback HTTP and private
addresses so it can reach the mock server; the default CLI keeps HTTPS-only transport and
refuses private addresses. `run_bench.py` parses every evaluation output, requires a
`mean_score` of 1.0 on both sides and zero Assay errors, and records those checked scores under
`scores` in each result JSON.

Research note (2026-12-31): blood.so was checked (home, learn, packages, collections/http, and
project pages including `anomalyco/blood-benchmarks`); at the time it had no Assay listing. Its
HTTP benchmark project is the source of the `--lto thin` guidance, and the local Blood 0.0.28
guide documents the `for_n_bounded` 64-worker cap.

The evaluator uses a scoped `fork` worker pool, not `std.tasks.for_n_bounded`: Blood's
`for_n_bounded` runtime caps workers at 64 (`PAR_MAX_RUNS`), so the 128-worker setting used to
run at only 64 workers. Workers now claim the next example index from a shared atomic counter
and return `(index, result)` pairs, so concurrency 128 is real, one slow request does not block
idle workers, and input order is preserved. On the 2,000-example scale run below, concurrency
128 improved from about 0.80 s before this change to 0.416 s (4,803 examples/s).

![Throughput on 500 examples: Assay reaches 3,655 examples/s at 128 workers, 5.26x faster than DSPy 3.5.1 at 695 examples/s](docs/widgets/throughput.png)

![Cold start: Assay launches in 3.8 ms vs 30.8 ms to import DSPy 3.5.1, 8.1x faster](docs/widgets/cold-start.png)

| Concurrency | Assay | DSPy 3.5.1 | Assay speedup |
|---|---|---|---|
| 16 | 0.854 s (586 examples/s) | 1.256 s (398 examples/s) | 1.47x |
| 64 | 0.236 s (2,116 examples/s) | 0.668 s (748 examples/s) | 2.83x |
| 128 | 0.137 s (3,655 examples/s) | 0.719 s (695 examples/s) | 5.26x |

### Scale run

A second run on the same machine and stack used the same task and mock server with 2,000
examples and concurrency 16, 64, and 128 (median of 3 runs). Concurrency 128 now runs 128
concurrent workers through the scoped `fork` pool (see above). The loopback-enabled benchmark
binary (`assay.cli.bench.main`, built with `--opt 3 --lto thin`) was 8.07 MB (8,458,252
bytes). Peak RSS is the maximum resident set size of one evaluation process, measured with
`getrusage(RUSAGE_CHILDREN)` around a fresh child.

| Concurrency | Assay | DSPy 3.5.1 | Assay speedup | Assay peak RSS | DSPy peak RSS |
|---|---|---|---|---|---|
| 16 | 3.201 s (625 examples/s) | 3.918 s (510 examples/s) | 1.22x | 44.0 MB | 101.9 MB |
| 64 | 0.789 s (2,534 examples/s) | 2.205 s (907 examples/s) | 2.79x | 51.2 MB | 108.5 MB |
| 128 | 0.416 s (4,803 examples/s) | 2.161 s (925 examples/s) | 5.19x | 58.7 MB | 114.2 MB |

![Throughput on 2,000 examples: Assay reaches 4,803 examples/s at 128 workers, 5.19x faster than DSPy 3.5.1 at 925 examples/s](docs/widgets/scale.png)

DSPy end-to-end times varied across the 3 runs (for example, 4.143/3.918/3.814 s at 2,000
examples, concurrency 16; see `benchmarks/results/bench_scale.json`); the tables report
medians of 3 runs, so speedup ratios are point estimates for this run set.

Raw results are in `benchmarks/results/bench.json` and `benchmarks/results/bench_scale.json`;
the throughput and cold-start charts use the 500-example run and the scale chart uses the
2,000-example run. These numbers only measure overhead with a local mock
server and no network latency. They do not measure real provider throughput or optimizer
quality. Raw results and the benchmark scripts are in `benchmarks/` (`mock_llm.py`,
`dspy_eval.py`, `run_bench.py`, `widgets/`, `results/bench.json`,
`results/bench_scale.json`). Build the loopback-enabled benchmark binary with
`blood build assay.cli.bench.main --opt 3 --lto thin -o /tmp/assay-bench-bin`. Rerun the
500-example baseline with `python3 benchmarks/run_bench.py --assay-bin /tmp/assay-bench-bin
--python <python with dspy 3.5.1> --concurrency 16,64,128` and the scale run with
`--examples 2000 --concurrency 16,64,128 --out benchmarks/results --file-name bench_scale.json`.
Regenerate the hero image and PNG charts from the result JSON files with
`blood run assay.bench.widgets.main --release` from the repository root (needs a TrueType font;
uses Blood's `text.font`, `svg`, and `image` packages).

All Assay product code (core, metrics, LM client, optimizer, and CLI) is Blood, and the README
charts are generated by Blood too (`benchmarks/widgets`). Python is needed for the DSPy 3.5.1
comparison (`benchmarks/dspy_eval.py` plus the DSPy package) and is still used by local
developer tooling (`benchmarks/run_bench.py`, `mock_llm.py`, `examples/verify.py`) that drives
both programs against a mock server; none of that Python ships in Assay. Blood can serve HTTP
too (`pkg/http`); the mock server is test tooling, not part of Assay.

## Repository layout

```text
assay/
├── workspace.blood          # Members (packages/*, benchmarks/widgets), toolchain 0.0.29, dependency grants
├── package.lock             # Locked first-party deps (including image, svg, text.font)
├── blood-lint.json          # Lint configuration
├── packages/
│   ├── assay-core/
│   │   ├── package.blood    # name: assay.core, caps: [], deps: toml, csv
│   │   ├── types.blood      # Data model and effects
│   │   ├── adapters.blood   # XML, Chat, JSON, and JSON Schema adapters
│   │   ├── run.blood        # Predict, ChainOfThought, ReAct, pipelines
│   │   ├── spec.blood       # assay.toml loader
│   │   ├── dataset.blood    # JSONL/CSV loaders and split
│   │   ├── codec.blood      # CompiledProgram JSON and DSPy 3.5 state codec
│   │   └── core_tests.blood # 15 deterministic tests
│   ├── assay-metrics/
│   │   ├── package.blood    # name: assay.metrics, caps: [.Process]
│   │   ├── metrics.blood    # Pure metrics, LLM judge, exec metric
│   │   └── metrics_tests.blood # 8 offline tests
│   ├── assay-lm/
│   │   ├── package.blood    # name: assay.lm, deps: http, tls, bsqlite
│   │   ├── codecs.blood     # OpenAI-compatible, Anthropic, Gemini codecs
│   │   ├── control.blood    # Rate limiter, backoff, pricing, cache keys
│   │   ├── store.blood      # SQLite cache and run store
│   │   ├── live.blood       # LmClient.Live HTTP layer
│   │   └── lm_tests.blood   # 14 offline tests
│   ├── assay-opt/
│   │   ├── package.blood    # name: assay.opt, deps: core, metrics, lm
│   │   ├── types.blood      # Scorer, configs, result types
│   │   ├── evaluator.blood  # Bounded-concurrency evaluator and summaries
│   │   ├── common.blood     # RNG, demos, reflection prompts, checkpoint helpers
│   │   ├── bootstrap.blood  # BootstrapFewShot and BootstrapRS
│   │   ├── mipro.blood      # MIPROv2 with categorical TPE
│   │   ├── gepa.blood       # GEPA frontier, reflection, budgets
│   │   ├── simba.blood      # SIMBA variance mining and rule synthesis
│   │   └── opt_tests.blood  # 14 offline tests
│   └── assay-cli/
│       ├── package.blood    # name: assay.cli, entry: assay.cli.main, deps: core, metrics, opt, lm, http, tls
│       ├── types.blood      # @derive(cli.Command) enum, output and error types
│       ├── project.blood    # file/dataset helpers and init, diff, export-dspy, cache
│       ├── commands.blood   # dispatch, exec_words, live run/eval/optimize
│       ├── main.blood       # entry providing http.Client.Host + tls.Unaudited
│       ├── bench_main.blood # benchmark-only loopback entry assay.cli.bench.main
│       └── cli_tests.blood  # 10 offline CLI tests
├── examples/                # ticket-router, json-extractor, math-cot (32 train/val rows each)
│   ├── verify.py            # Offline CLI verification against a local mock LLM
│   └── README.md
├── benchmarks/              # Local mock-server benchmark scripts and 500/2,000-example results
│   └── widgets/             # assay.bench.widgets: Blood PNG chart generator (image, text.font, svg)
├── docs/                    # Banner, icon, speed hero image, and banner generator
│   └── widgets/             # Generated PNG speed charts
├── SKILL.md                 # Guide for coding agents using or contributing to Assay
├── PLAN.md                  # Roadmap and design notes
├── CONTRIBUTING.md
├── CODE_OF_CONDUCT.md
├── SECURITY.md
├── CHANGELOG.md
└── LICENSE                  # MIT
```

## Library examples

### Run a persisted program

Define your own provider layer for `assay.core.LmClient` (or wrap `assay.lm.LmClient.Live`), and
provide `ToolRunner` if you use ReAct tools:

```blood
let spec = assay.core.parse_program_toml(toml_text)?
let compiled = assay.core.baseline_program(spec.clone())

provide { MyLmClient, assay.core.ToolRunner.Disabled } {
    let result = assay.core.run_program(spec, compiled, inputs)?
    let answer = result.outputs.get_view("answer")
}
```

### Score a prediction

```blood
let cfg = assay.metrics.parse_metric_config("json_field_match:field=answer,expected_field=answer,threshold=0.9")?
let score = assay.metrics.eval_metric(cfg, example, prediction)?
```

For `llm_judge`, provide an `assay.core.LmClient` layer; for `exec`, provide
`std.sys.Process` (or `std.sys.Host` in a test or `main`).

### Evaluate a compiled program

`evaluate` needs the task services plus a `Scorer` layer; concurrency is clamped to 1-128
workers and never exceeds the number of examples. Workers run as scoped `fork` tasks, not
through `std.tasks.for_n_bounded`, which caps at 64 workers in Blood 0.0.29:

```blood
let metric = assay.metrics.parse_metric_config("exact_match:field=department")?
let program = assay.core.baseline_program(spec.clone())
let report = provide {
    std.tasks.PoolTasks,
    MyLmClient,
    assay.opt.Scorer.Metric(metric, spec.lm.clone()),
    assay.core.ToolRunner.Disabled,
} {
    assay.opt.evaluate(spec.clone(), program.clone(), val.clone(), 8)
}
let mean = report.summary.mean_score
```

The optimizer functions (`bootstrap_few_shot`, `bootstrap_random_search`, `mipro_v2`, `gepa`,
and `simba`) also need a `std.sys.Fs` layer for checkpoint access, even when `checkpoint_db` is
empty; tests provide `std.sys.MemFs`.

### Use the live provider layer

```blood
let cfg = assay.lm.config_from_lm_config(spec.lm)
cfg.api_key = assay.lm.resolve_api_key(cfg.provider, spec.lm.api_key_env)?
// Fill model/base_url/pricing as needed, then:
provide { http.Client.Host, assay.lm.LmClient.Live(cfg) } {
    let response = assay.core.LmClient.complete(request)?
}
```

`LiveLmConfig` supports `provider`, `model`, `base_url`, `api_key`, `temperature`, `max_tokens`,
`rpm_limit`, `tpm_limit`, `backoff`, `cache_db`, `pricing`, and `timeout_ms`. Request fields
`response_schema` and `response_strict` carry structured-output settings; the live layer
forwards them and includes them in cache keys. If a request leaves
`temperature` at `0.0` or `max_tokens` at `0`, the config values are used. In tests, replace
`http.Client.Host`, the clock, and the filesystem with `http.Client.Stub`, `std.sys.Clock.Fixed`,
and `std.sys.MemFs`, as `packages/assay-lm/lm_tests.blood` does. The layer needs `http.Client`,
`std.sys.Clock`, and `std.sys.Fs`; `assay.lm` declares the union of `http` and `bsqlite`
capabilities for its live and store layers, while its codecs and control helpers declare no
effects.

### Python and DSPy 3.5 interop

DSPy 3.5 `.save("program.json")` stores learned state, not program architecture: the user must
recreate the same program and call `.load(path)`. Assay's `export-dspy` writes that state-only
shape. Each Assay module becomes one top-level predictor key:

```json
{
  "classify": {
    "traces": [],
    "train": [],
    "demos": [{ "ticket": "No invoice", "department": "billing" }],
    "signature": {
      "instructions": "Classify the ticket.",
      "fields": [
        { "prefix": "ticket:", "description": "Customer ticket text" },
        { "prefix": "department:", "description": "Target team" }
      ]
    },
    "lm": null
  },
  "metadata": {
    "dependency_versions": { "python": "3.13", "dspy": "3.5.1", "cloudpickle": "3.1" }
  }
}
```

DSPy 3.5.1 loads signature fields by position against the candidate signature, so Assay writes
input fields first and output fields second; field descriptions and prefixes replace those on
the Python signature. Loading needs a Python `dspy.Module` with the same flat predictor
attribute name (`classify`) and matching signature fields in input/output order:

```python
import dspy

class ClassifyTicket(dspy.Signature):
    """Placeholder; load_state replaces this with the exported instruction."""
    ticket: str = dspy.InputField(desc="Customer ticket text")
    department: str = dspy.OutputField(desc="Target team")

class TicketRouter(dspy.Module):
    def __init__(self):
        super().__init__()
        self.classify = dspy.Predict(ClassifyTicket)

program = TicketRouter()
program.load("dspy_state.json")
# program.classify.signature.instructions and demos now come from Assay.
```

Export from the CLI with `assay export-dspy compiled.json -o dspy_state.json`; each example
under `examples/` has a matching config for this state shape. For a `chain_of_thought` module,
Assay exports the extra `reasoning` output in the signature field list, so the Python signature
needs a matching field to keep positional alignment. `traces` and `train` are empty, demos are
flat JSON objects with input and output keys merged, and `lm` is always `null`, so DSPy's
default load does not restore an LM or endpoint. Only state-only `.json` files are supported,
not DSPy whole-program pickle directories. Reverse import into Assay is library-only today
(`assay.core.import_dspy_state` and `merge_dspy_states`, which read module ids, instructions,
and demos but not field types); there is no `import-dspy` CLI command or Python wrapper yet.
CI does not install DSPy, so Python loads are not covered by Blood tests.

## Design notes

- **Blood 0.0.29 facts used here:** JSON comes from `std.json`; TOML, CSV, regex, HTTP, and
  SQLite come from first-party packages; the CLI uses `@derive(cli.Command)`; the evaluator
  uses scoped `std.tasks` fork workers (clamped to 1-128; `for_n_bounded` caps at 64 in
  0.0.29) and optimizers use `std.tasks`; storage uses `pkg/bsqlite`.
- **Pure core:** `assay.core` declares `caps: []`. Execution effects are explicit `needs` clauses
  and tests provide deterministic layers.
- **No stubs:** implemented code paths are covered by tests; untested edge cases and planned
  packages are listed openly above and in [PLAN.md](PLAN.md).
- **Interop target:** DSPy 3.5.1 state-only JSON, XMLAdapter as the default format, with
  ChatAdapter and JSONAdapter available.

## Contributing

Issues and pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) first. All
participants must follow the [Code of Conduct](CODE_OF_CONDUCT.md). Report security problems
as described in [SECURITY.md](SECURITY.md).

## License

MIT. See [LICENSE](LICENSE).

## Acknowledgements

- [DSPy](https://github.com/stanfordnlp/dspy) (MIT) for the declarative signature, adapter, and
  optimizer ideas and the JSON state format that Assay targets.
- [Blood](https://github.com/anomalyco/blood) for the language, compiler, standard library, and
  first-party packages.

Assay is an independent project and is not affiliated with the DSPy or Blood projects.
