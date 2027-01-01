# Changelog

All notable changes to Assay are recorded here. This project is pre-1.0; APIs and file formats
may change without notice.

## [Unreleased]

### Added

- `json_schema` adapter (`AdapterKind.JsonSchema`, `adapter = "json_schema"`): builds a JSON
  Schema from signature outputs and sends provider-native structured-output fields for
  OpenAI-compatible (`response_format` with `json_schema`), Anthropic (`output_config.format`),
  and Gemini (`generationConfig.responseJsonSchema`) requests. OpenAI-compatible requests use
  `strict` when every output is a required scalar or enum. Native schema fields are sent only
  when every output is a scalar or enum; `list` and `json` outputs stay prompt-based JSON.
  Cache keys include the schema and strict flag.
- Parse-repair retries in `predict`: `[lm] parse_retries` (default 1, max 8) appends the failed
  reply and a repair message with the parse error and requested output fields, then resends;
  usage sums all attempts and traces keep the repair turns.
- JSON parsing coercion accepts stringly typed ints, floats, bools (`true`/`false`/`yes`/`no`/
  `1`/`0`), and lists; XML and Chat bool fields accept `yes`/`no`/`1`/`0`.
- Seven new tests (61 total) cover schema generation, provider request bodies, live schema
  forwarding and validation, cache-key sensitivity, type coercion, repair retries and
  exhaustion, schema-bearing `predict`, and spec parsing of `json_schema` and `parse_retries`.

### Changed

- Upgraded the Blood toolchain pin from `0.0.28` to `0.0.29`. `blood pkg update` moved
  `package.lock` to `refs/tags/v0.0.29`, `workspace.blood` grants are unchanged, and CI now
  installs Blood 0.0.29. `blood check`, `blood lint`, all 61 tests, and both CLI builds pass
  on 0.0.29.

## [0.1.0] - 2027-01-01

### Added

- `assay.core` package (`packages/assay-core`, namespace `assay.core`, `caps: []`):
  - Core types for signatures, fields, examples, demos, messages, usage, traces, predictions,
    compiled module state, program specs, tools, and metric results.
  - `LmClient` and `ToolRunner` effect services with deterministic test layers; both are
    `shareable` services so bounded parallel workers can call them.
  - XML (default), Chat marker (`[[ ## field ## ]]`), and JSON adapters with tolerant parsing
    and structured `ParseError` feedback.
  - `Predict`, `ChainOfThought`, basic `ReAct` loop, and sequential pipelines with upstream
    bindings (`module.field`).
  - `assay.toml` parser for `[program]`, `[lm]`, optional `[reflection_lm]`, and `[[modules]]`
    with typed fields, bindings, and tools.
  - JSONL and CSV dataset loaders and deterministic train/validation splitting.
  - Compiled program JSON serialization and DSPy 3.5 state-only JSON export/import.
  - 10 deterministic tests covering adapters, spec parsing (including tools), datasets, codec,
    a two-module pipeline, and a ReAct tool call with mock LM and tool layers.
- `assay.metrics` package (`packages/assay-metrics`, namespace `assay.metrics`,
  `caps: [.Process]`):
  - `MetricConfig` and `parse_metric_config` with field, normalization, threshold, pattern,
    rubric, command, and timeout options.
  - Pure metrics: `exact_match`, `token_f1`, `contains`, `regex`, `json_valid`, and
    `json_field_match` (`expected_field` accepts a JSON object or JSON string; comparison
    applies case, whitespace, and punctuation options).
  - `eval_llm_judge` (rubric plus `LmClient` judge) and `eval_exec_metric` (shell command with
    JSON stdin/stdout and timeout).
  - 8 offline tests covering every metric, config parsing, judge parsing, and shell execution
    with timeout and nonzero-exit errors.
- `assay.lm` package (`packages/assay-lm`, namespace `assay.lm`, deps `http` and `bsqlite`):
  - Provider codecs for OpenAI-compatible, Anthropic, and Gemini: endpoints, auth headers,
    request bodies, response text/usage parsing, and error messages.
  - Pure control helpers: token-bucket RPM/TPM rate limiter, exponential backoff with seeded
    jitter, numeric `Retry-After` parsing, pricing table and USD cost estimation, token
    estimates, and SHA-256 content-addressed cache keys.
  - `pkg/bsqlite` WAL store with `cache_entries`, `runs`, `trials`, and `pareto_entries`
    tables and typed save/load/clear helpers; Pareto replacement is transactional.
  - `LmClient.Live` layer with HTTP transport through `http.Client`, cache reuse before auth
    header checks, token-bucket waits on every attempt including retries, 429/5xx retries,
    auth/HTTP/rate-limit errors, config sampling fallbacks, and cost accounting.
  - `config_from_lm_config` and `resolve_api_key`.
  - 12 offline tests covering codecs, cache keys, backoff, pricing, limiter, SQLite stores,
    live layer through `http.Client.Stub` (cache reuse, auth failure, 429 retry exhaustion,
    config sampling defaults), and environment key lookup.
- `assay.opt` package (`packages/assay-opt`, namespace `assay.opt`, deps `assay.core`,
  `assay.metrics`, `assay.lm`; caps are the union of its dependencies' capabilities):
  - Bounded-concurrency evaluator (`evaluate`, `evaluate_with_progress`, `summarize`,
    `percentile_ms`, `worker_count`) over a scoped `fork` worker pool with 1-128 workers and
    dynamic example claiming (Blood 0.0.28's `std.tasks.for_n_bounded` caps at 64), progress
    callbacks on the caller thread, input-order results, zero-score capture of LM/scorer
    failures, and summary stats for mean score, pass rate, latency p50/p95/p99, cache hit rate,
    tokens, USD cost, and errors.
  - `Scorer` shareable service with `Scorer.Metric` (pure metrics and `llm_judge`) and
    `Scorer.MetricExec` (adds `std.sys.Process` for `exec`).
  - `bootstrap_few_shot` and `bootstrap_random_search` with teacher rollouts, trace-verified
    demos, seeded validation candidate subsets, trials, lineage, and run/trial persistence.
  - `mipro_v2` with grounded instruction proposals, bootstrapped and seeded demo sets,
    categorical TPE over instruction and demo choices, minibatch trials, full-validation
    checkpoints, and resume.
  - `gepa` with a store-persisted per-example Pareto frontier, frontier parent sampling,
    minibatch failure reflection, deterministic mutation fallback, lineage, budgets
    (`max_metric_calls`, `max_usd`, `max_generations`), and resume.
  - `simba` with seeded minibatch variance mining against seed-demo rollouts, winning-rollout
    demos, introspective rule synthesis, candidate validation, and resume.
  - SQLite checkpoint/resume through `assay.lm`'s `runs`, `trials`, and `pareto_entries`
    tables; `checkpoint_db: ""` disables persistence.
  - 14 offline deterministic tests using a scripted LM, `TicketScorer`, `MemFs`, and
    `PoolTasks`; each optimizer improves the synthetic ticket task from 0.5 to 1.0 with fixed
    seeds. Tests cover evaluator summaries/progress/bounded concurrency (including >64
    concurrent workers with input order preserved and load balancing when an example blocks),
    LM/scorer failure capture, `Scorer.Metric` (`llm_judge`) and `Scorer.MetricExec` (`exec`), BootstrapFewShot/
    BootstrapRS resume and corrupt-checkpoint rejection, MIPROv2 resume, GEPA
    frontier/lineage/budgets and resume, and SIMBA winning demos/synthesis/resume.
- `assay.cli` package (`packages/assay-cli`, namespace `assay.cli`, entry `assay.cli.main`, deps
  `assay.core`, `assay.metrics`, `assay.opt`, `assay.lm`, `http`, `tls`):
  - `@derive(cli.Command)` interface for `assay init`, `run`, `eval`, `optimize`, `diff`,
    `export-dspy`, and `cache stats|clear`, including help/version and exit codes `0`/`1`/`2`.
  - `init` writes a starter `assay.toml` (ticket-router), sample train/validation datasets, and
    `.assay/`, refusing overwrites without `--force`.
  - `run` evaluates one input from `--input`, `--input-file`, or stdin and prints `RunResult`
    JSON; `eval` prints a JSON report with `summary` and optional verbose per-example results,
    and exits `1` with an `assay: N of M example(s) failed` stderr notice while still printing
    the report when any example fails.
  - `optimize` dispatches `bootstrap_few_shot`, `bootstrap_rs` (stored as
    `bootstrap_random_search`), `mipro_v2`, `gepa`, and `simba`, maps common flags
    (`--seed`, `--threshold`, `--max-concurrency`, `--checkpoint-db`, `--run-id`, `--resume`,
    `--out`) and optimizer knobs (`--max-candidates`, `--num-trials`, `--max-trials`,
    `--num-candidates`, `--max-generations`, `--max-metric-calls`, `--max-usd`) to optimizer
    configs, rejects `[reflection_lm]` connection settings (`provider`, `base_url`,
    `api_key_env`) that differ from `[lm]` while allowing a different reflection model and
    temperature, writes compiled JSON, and prints a JSON summary.
  - `diff` compares program, adapter, optimizer, scores, history, module order, module
    instructions, demos, and signatures, or prints `identical`; `export-dspy` writes
    DSPy 3.5 state-only JSON to stdout or `-o`; `cache stats|clear` reports or clears SQLite
    cache entries without creating a missing database.
  - Live wrappers provide `http.Client.Host` plus `tls.Unaudited` in `main`, resolve API keys
    with `assay.lm.resolve_api_key`, provide `LmClient.Live`, `Scorer.MetricExec`, and
    `ToolRunner.Disabled`, and create cache/checkpoint parent directories. Blood's default
    HTTP client rejects plain `http://`, so the CLI is HTTPS-only by default.
  - Ten offline tests (`cli_tests.blood`) exercise all commands, `eval` failure exit, explicit
    and default compiled programs, `reflection_lm` match/mismatch handling, full diff fields,
    and config/dataset/metric/API-key/compiled-state/cache errors through `exec_words` with
    `MemFs`, `Clock.Fixed`, `Env.Fixed`, `Stdio.Capture`, `Process.Test`,
    `Tasks.Deterministic`, and `http.Client.Stub`; no live provider calls are made.
- Workspace dependencies locked for `http`, `bsqlite`, `html`, `schedule`, `tls`, and `tls.io`.
  `tls` is a direct `.Fs`-capped dependency of `assay.lm` and `assay.cli`; workspace grants cover
  `http`'s `schedule` and `tls.io` transitive dependencies, and `package.lock` pins `tls` to
  the toolchain tag.
- Local mock-server benchmark scripts and measured Assay vs DSPy 3.5.1 overhead results in
  `benchmarks/` and README Speed (`docs/widgets/` charts). `benchmarks/run_bench.py` accepts
  `--concurrency` lists and records peak RSS and binary size; the 2,000-example scale run is in
  `benchmarks/results/bench_scale.json`.
- `assay.cli.bench.main` (`packages/assay-cli/bench_main.blood`), a benchmark-only entry that
  enables cleartext loopback/private HTTP for the local mock server; the default
  `assay.cli.main` entry keeps HTTPS-only, private-address-refusing transport.
- `examples/` with `ticket-router`, `json-extractor`, and `math-cot` projects (each 32 train
  and 32 validation rows) plus `examples/verify.py` for offline `eval`, `run`, `optimize`,
  `export-dspy`, and `diff` checks against a deterministic mock LLM.
- `SKILL.md` for coding agents, and expanded README Python/DSPy 3.5 interop documentation
  covering state-only export, matching DSPy module/signature field order, chain-of-thought
  `reasoning`, metadata, and unsupported pickle directories.
- Open-source project files: README, roadmap, contributing guide, code of conduct, security
  policy, CI workflow, lint config, issue templates, and MIT license.
- Blood workspace pinned to toolchain `0.0.28` with locked first-party dependencies.

### Fixed

- `export-dspy` now writes signature fields input-first then output-first so DSPy 3.5.1
  positional `Signature.load_state` assigns field prefixes and descriptions to the correct
  fields; the Blood export test asserts the field order.

### Changed

- Evaluator worker clamp raised from 64 to 128 workers (still capped by example count), with
  tests for the 128 clamp; CLI help and docs updated to 1-128.
- Evaluator now uses a scoped `fork` worker pool instead of `std.tasks.for_n_bounded`, whose
  runtime caps workers at 64 (`PAR_MAX_RUNS`) in Blood 0.0.28. Workers claim the next example
  index from a shared atomic counter and the main thread restores input order, so the 65-128
  worker range is truly concurrent and a slow request does not block idle workers. The
  2,000-example benchmark at concurrency 128 dropped from about 0.80 s to 0.416 s (4,803
  examples/s). Added regression assertions for more than 64 concurrent workers, result order,
  and dynamic load balancing with a blocked example.
- Checked blood.so (home, learn, packages, collections/http, and project pages including
  `anomalyco/blood-benchmarks`): no existing Assay listing; its HTTP benchmark project uses
  `--lto thin`, which the README benchmark build follows.
- `benchmarks/run_bench.py` supports comma-separated `--concurrency` values limited to 1-128,
  `--file-name`, peak RSS measurement per side, and binary size reporting. It now parses every
  evaluation output, requires a 1.0 `mean_score` on both sides plus zero Assay errors, and
  records the checked scores in result JSON; `benchmarks/dspy_eval.py` normalizes DSPy 3.5.1's
  0-100 score to a 0-1 `mean_score` and reports `score_percent`. The 500-example run now
  includes concurrency 16, 64, and 128; both `results/bench.json` and
  `results/bench_scale.json` were rerun with the scoped fork pool and the `--opt 3 --lto thin`
  benchmark build (8.07 MB), and the README Speed charts and tables were updated from the new
  measurements.
- README now leads with the measured speed selling point and generated dark-theme PNG images:
  `docs/speed-hero.png` and `docs/widgets/{throughput,scale,cold-start}.png`.
  `benchmarks/widgets` (`assay.bench.widgets`) renders them from `bench.json` and
  `bench_scale.json` with Blood's `image`, `text.font`, and `svg` packages, replacing the Python
  Pillow script and the plain SVG charts.

### Not yet available

- TUI dashboard, C ABI/shared library, and Python wrapper. See [PLAN.md](PLAN.md).
- Live-provider integration tests (all LM, optimizer, and CLI tests use offline stubs,
  scripted LMs, and unit inputs), and live optimizer quality measurements.
- Optimizer coverage is single-module only; GEPA's `max_usd` is checked between calls rather
  than reserved before the run (baseline, reflection, or candidate evaluation can cross it),
  checkpoint/trial/Pareto writes are separate SQL statements rather than one transaction, and
  reflection/proposal helpers have deterministic fallbacks.
- CLI defaults to HTTPS-only transport (plain `http://` URLs are refused by Blood's HTTP
  client); `eval` prints its JSON report even when per-example errors occur (it exits `1` and
  reports the failed count on stderr); `[reflection_lm]` in the CLI must share `provider`,
  `base_url`, and `api_key_env` with `[lm]`; relative paths resolve from the current working
  directory; live commands resolve the API key before cache hits; local cache hits do not
  populate provider-reported `cached_tokens`/`cache_hit_rate`; `--threshold` sets the
  optimizer threshold only.
- Numeric `Retry-After` only; Blood TLS is pre-alpha and unaudited.
