# Assay Roadmap and Plan

Status: early development, 2026-12-31
Workspace: `packages/*`, Blood toolchain pinned to `0.0.29`
Scope: native DSPy 3.5-compatible prompt compiler and optimizer in Blood

## 1. Goal

Build **Assay**, a native LLM program compiler and prompt optimizer in Blood, with two users in
mind:

1. **CLI and library users**: define signatures and pipelines in `assay.toml`, evaluate datasets
   with caching and bounded concurrency, optimize prompts with BootstrapFewShot, BootstrapRS,
   MIPROv2, GEPA, and SIMBA, and export compiled state.
2. **Python/TypeScript DSPy users**: export DSPy 3.5 state-only JSON that loads into an existing
   DSPy program, and optionally call Assay through a thin zero-dependency Python `ctypes` bridge
   and a C ABI shared library.

## 2. Verified platform facts (Blood 0.0.29)

Checked against the installed toolchain and skill:

- JSON: `std.json` (`std.json.Value`, `@derive(std.Json)`). There is no `pkg/json`.
- Toml, CSV, regex: first-party packages, all pure and locked here.
- CLI: `@derive(cli.Command)` is part of `std`.
- Concurrency: `std.tasks` (`Tasks` service, scope frames with `max_concurrency`). Packages
  declare the `.Scheduler` capability.
- Storage: `pkg/bsqlite` has capabilities `[Clock, Fs, Random, Stdio]` and supports WAL
  (`PRAGMA journal_mode=WAL`) with parameter binding and owned row sets.
- HTTP: `pkg/http` has `[Clock, Fs, Net, Process, Random, Scheduler]`; HTTPS uses Blood's TLS
  stack from `pkg/tls`, which is early pre-alpha and unaudited. `http.Client` needs
  `http.Client.Host` at program roots or `http.Client.Stub` in tests.
- Terminal UI: `pkg/tui` / `pkg/terminal` need `Env` and FFI, so a TUI stays inside the CLI
  package. Core packages must stay FFI-free.
- C ABI: `blood build --emit cdylib --emit-header` and `@derive(abi.C)` exist.
- Deterministic tests: `std.sys.MemFs`, `std.sys.Clock.{Fixed,Test}`, `std.sys.Env.Fixed/Test`,
  `std.sys.Stdio.Capture`, `std.sys.Process.Test`, `http.Client.Stub`, and custom effect layers.

DSPy facts (dspy 3.5.1, released 2026-12-18):

- `XMLAdapter` is the default adapter in 3.5. `ChatAdapter` uses `[[ ## field ## ]]` markers and
  ends with `[[ ## completed ## ]]`. `JSONAdapter` prefers structured output and falls back to
  plain JSON text.
- `program.save("x.json")` is state-only: each predictor has `traces`, `train`, `demos`,
  `signature` (`instructions` plus `fields` with `prefix` and `description`), and `lm`, with a
  `metadata.dependency_versions` block. Loading needs the same program structure. Whole-program
  saving is a separate cloudpickle directory format that Assay does not target.

## 3. Workspace layout

```text
assay/
├── workspace.blood              # members: ["packages/*", "benchmarks/widgets"], toolchain: "0.0.29", grants for http's transitive deps
├── package.lock                 # locked bsqlite, color, csv, html, http, image, regex, schedule, svg, text.font, tls, tls.io, toml, xml
├── packages/
│   ├── assay-core/              # IMPLEMENTED
│   ├── assay-metrics/           # IMPLEMENTED
│   ├── assay-lm/                # IMPLEMENTED
│   ├── assay-opt/               # IMPLEMENTED
│   ├── assay-cli/               # IMPLEMENTED (offline-tested commands + loopback benchmark entry)
│   └── assay-ffi/               # planned
├── python/assay_opt/            # planned ctypes wrapper
├── benchmarks/                  # local mock-server benchmarks (500 and 2,000 examples), widgets/ Blood chart generator
├── examples/                    # IMPLEMENTED ticket-router, json-extractor, math-cot + verify.py
├── README.md
├── SKILL.md                     # IMPLEMENTED coding-agent guide
└── PLAN.md
```

## 4. Current progress

### Phase 0: Toolchain grounding - done

- Verified `blood 0.0.28`, read the installed skill and reference guides, and checked package
  names and capability sets.
- Created the workspace, pinned `0.0.28`, locked first-party packages, and added
  `blood-lint.json`.

### Phase 1: `assay-core` - implemented, refinements possible

Implemented and tested in `packages/assay-core`:

- Types and effects: signatures, fields, examples, demos, messages, usage, LM errors, traces,
  compiled state, tool specs, `LmClient`, and `ToolRunner`.
- Adapters: XML (default), Chat, JSON, JSON Schema; tolerant parsing; structured `ParseError`.
- Modules: `Predict`, `ChainOfThought`, basic `ReAct` loop, sequential `Pipeline` with
  `module.field` bindings.
- `assay.toml` parsing with `pkg/toml`; JSONL and CSV dataset loading; deterministic split.
- Compiled program JSON and DSPy 3.5 state-only JSON export/import.
- 15 deterministic tests, all passing, with mock `LmClient` layers and no network. Tests cover
  the adapters, spec parsing (including tools, `reflection_lm`, `json_schema`, and
  `parse_retries`), datasets, codec, JSON Schema output, coercion, repair retries and
  exhaustion, schema-bearing `predict`, a two-module pipeline, and a ReAct tool call followed
  by a final answer.
- Post-0.1.0 additions: `json_schema` adapter with native structured outputs for
  OpenAI-compatible, Anthropic, and Gemini requests (sent when every output is a scalar or
  enum; `list` and `json` outputs stay prompt-based JSON); `[lm] parse_retries` repair loop in
  `predict`; stringly typed int/float/bool/list coercion in JSON parsing. Core and LM suites
  now have 15 and 14 tests (61 tests total; later phase gates record counts at the time they
  ran).

Known limits in Phase 1:

- `json_schema` strict mode applies only when every output is a required scalar or enum; a
  provider that rejects a schema does not trigger an automatic fallback adapter. Signatures
  with untyped `list` or `json` outputs skip native schema fields.
- `FieldType.List` is a JSON array field; recursive typed lists are not implemented.
- ReAct parses XML-style final answers; the tool protocol is simple and has no rich typed tool
  arguments yet. Only the success path of a tool call is tested.
- DSPy import/export is covered by Blood round-trip tests, and the README documents loading
  exported state in Python; CI does not install `dspy`, so Python loads are not automated in
  CI. Signature fields export input-first then output-first to match DSPy 3.5.1 positional
  loading; prefixes are lowercase `name:` labels.
- TOML metric and optimizer sections are not parsed yet.

Gate: `blood check`, `blood test`, and `blood lint` pass.

### Phase 2: `assay-metrics` and `assay-lm` - implemented, refinements possible

`assay-metrics` (`packages/assay-metrics`, namespace `assay.metrics`, `caps: [.Process]`):

- `MetricConfig` and `parse_metric_config` for `name:key=value,...` specs.
- Pure metrics: `exact_match`, `token_f1`, `contains`, `regex`, `json_valid`,
  `json_field_match`, with field selection, case/whitespace/punctuation options, threshold, and
  feedback.
- `eval_llm_judge`: judge model through `assay.core.LmClient`, rubric, and JSON score/feedback
  parsing (tolerates code fences and surrounding text).
- `json_field_match` honors `expected_field` (JSON object or JSON string in the example) and
  applies `ignore_case`, `normalize_whitespace`, and `strip_punctuation` when comparing fields.
- `eval_exec_metric`: `{example, prediction, trace}` JSON on stdin, `{score, feedback}` JSON on
  stdout, subprocess timeout (`timeout_ms`, default 30 seconds), and clear errors.
- 8 offline tests, all passing.

`assay-lm` (`packages/assay-lm`, namespace `assay.lm`, `deps: http, bsqlite`):

- `codecs.blood`: OpenAI-compatible, Anthropic, and Gemini endpoint/auth-header/body/response
  codecs; text and usage extraction; error message extraction.
- `control.blood`: token-bucket RPM/TPM limiter (`new_rate_limiter`, `reserve_rate`), exponential
  backoff with deterministic seeded jitter (`backoff_delay_ms`), numeric `Retry-After` parsing,
  pricing lookup and cost estimation, token estimates, SHA-256 content-addressed `cache_key`.
- `store.blood`: `pkg/bsqlite` cache and run store in WAL mode with `cache_entries`, `runs`,
  `trials`, and `pareto_entries` tables and typed save/load/clear helpers; Pareto replacement
  runs in one transaction.
- `live.blood`: `LiveLmConfig`, `config_from_lm_config`, `resolve_api_key`, and the
  `LmClient.Live` layer using `http.Client`; cache lookup/write, token-bucket waits on every
  attempt (including retries), retries on 429/5xx and retryable transport errors,
  auth/rate-limit/HTTP error mapping, config sampling fallbacks for `temperature` and
  `max_tokens`, and cost accounting. Cache hits are served before API-key header checks.
- 12 offline tests, all passing: all three codecs, response/error parsing, cache key behavior,
  backoff/retry-after/pricing, rate limiter, SQLite cache and run-store round-trips, live layer
  through `http.Client.Stub` (cache reuse, auth failure, 429 retry exhaustion, config sampling
  defaults), and environment key lookup.
- Workspace dependencies locked: `http`, `bsqlite`, `html`, `schedule`, `tls`, `tls.io`;
  `tls` is a direct `.Fs`-capped dependency of `assay.lm` and `assay.cli`, and workspace grants
  cover `http`'s `schedule` and `tls.io` transitive dependencies.

Known limits in Phase 2:

- Provider codecs and the live layer have not been tested against real OpenAI, Anthropic, or
  Gemini endpoints. CI uses offline stub and unit tests only.
- `Retry-After` parsing supports numeric seconds; HTTP-date values are ignored.
- Anthropic/Gemini request mapping is basic (system prompt joined, roles mapped, no tool/vision
  blocks); `seed` is sent to OpenAI-compatible and Gemini, not Anthropic.
- The live layer enforces one request at a time per layer instance and uses a mutex for its
  limiter; `assay-opt`'s evaluator schedules bounded workers, but no live optimizer run is part
  of CI yet.
- TLS is Blood's pre-alpha, unaudited stack from `pkg/tls`/`pkg/http`. Do not use it in
  production.
- `runs`, `trials`, and `pareto_entries` helpers are used by Phase 3 optimizers for
  checkpoint/resume and the GEPA frontier.
- The default pricing table contains reference list prices; pass your own table or update it
  when prices change.

Gate: `blood check`, `blood test` (30 tests total), and `blood lint` pass (exit 0; only
advice-level findings remain).

### Phase 3: `assay-opt` - implemented, offline-tested, refinements possible

`assay-opt` (`packages/assay-opt`, namespace `assay.opt`, deps `assay.core`, `assay.metrics`,
`assay.lm`; caps are the union of its dependencies: `Clock`, `Env`, `Fs`, `Net`, `Process`,
`Random`, `Scheduler`, `Stdio`):

- **Evaluator** (`evaluator.blood`): `evaluate` and `evaluate_with_progress` use scoped
  `fork` tasks with 1-128 workers, never more than the example count; workers claim example
  indices from a shared atomic counter and results are restored to input order, which avoids
  stragglers and bypasses Blood 0.0.29's `std.tasks.for_n_bounded` 64-worker cap. LM and scorer
  failures are captured as zero-score `ExampleResult` errors; result order is preserved.
  `EvalSummary` reports mean score, pass rate, nearest-rank latency p50/p95/p99, cache hit rate
  (cached prompt tokens / prompt tokens), prompt/completion/cached tokens, USD cost, and errors.
  Progress callbacks run on the caller thread after each result in a worker-sized batch.
- **Scorer** (`types.blood`): `shareable service Scorer`; `Scorer.Metric` wraps pure metrics and
  `llm_judge`; `Scorer.MetricExec` adds `std.sys.Process` for `exec`. `assay.core.LmClient`
  and `ToolRunner` were marked `shareable` so bounded workers can call them.
- **BootstrapFewShot and BootstrapRS** (`bootstrap.blood`): teacher rollout with labeled seed
  demos and trace-verified demos, then seeded candidate demo subsets over validation. Both
  persist runs and trials and reload the saved program/trial history on resume.
- **MIPROv2** (`mipro.blood`): grounded instruction proposals with deterministic dedupe,
  bootstrapped/labeled and seeded demo sets, pure-Blood categorical TPE over instruction and
  demo-set choices (median good/bad split, smoothed good/bad ratios, random untried fallback),
  minibatch trials, full-validation checkpoints on an interval, the final trial, the first
  trial, or a new best minibatch, plus checkpoint/resume that skips evaluated trials and can
  extend `max_trials`. Trial and lineage `score` values are minibatch scores; `best_score`
  and `validation` are computed from full validation, while `program.history` records the
  baseline, full-validation checkpoint scores, and the final validation score.
- **GEPA** (`gepa.blood`): per-example Pareto frontier stored in `pareto_entries`; parent
  sampled from the frontier owner of a seeded validation example; reflection on failed results
  from the parent minibatch with deterministic correction fallback; full-validation candidate
  evaluation; per-example frontier updates only on strict score improvement; lineage parent
  ids; budgets `max_metric_calls` (all evaluated examples, baseline clamped if the budget is
  below validation length), `max_usd` (checked between calls, not reserved up front: baseline
  runs before the first check, reflection can cross the limit before stopping, and a candidate
  evaluation can cross it after the pre-evaluation check), and `max_generations`;
  checkpoint/resume restores candidates, frontier, lineage, RNG state, budget counters, trials,
  and generation index.
- **SIMBA** (`simba.blood`): seeded minibatches from train (or validation when train is
  empty), baseline versus seed-labeled-demo rollouts, mean absolute per-example score
  difference as batch variance, top-half high-variance batches, demos mined from passing seed
  rollouts where the baseline failed, rule synthesis from wins/failures, validation of rule,
  demo, combined, and seeded demo-variant candidates, and checkpoint/resume that restores
  mined state and extends the candidate list to `num_candidates`.
- **Checkpoint/resume**: `runs` payloads hold JSON optimizer checkpoints, `trials` payloads
  hold `TrialResult` JSON, and GEPA's `pareto_entries` payloads hold frontier entries.
  `checkpoint_db: ""` disables persistence. These are separate SQL writes, not one
  transaction, so a crash between writes can leave a trial row newer than its run checkpoint.
  BootstrapFewShot/BootstrapRS resume rejects a corrupt saved program payload.
- **Fourteen offline deterministic tests** (`opt_tests.blood`): summary/percentiles, progress
  callbacks, `Scorer.Metric` with `llm_judge`, `Scorer.MetricExec` with `exec`, LM/scorer
  failure capture, bounded concurrency (including >64 concurrent workers with input order
  preserved and dynamic load balancing when one example blocks), BootstrapFewShot and
  BootstrapRS with persistence and
  resume, corrupt-checkpoint rejection, MIPROv2 with resume, GEPA frontier/lineage/resume and
  all three budgets (including post-reflection USD stopping), and SIMBA winning demos/synthesis/
  resume. On the synthetic ticket-classification task every optimizer improves validation from
  0.5 to 1.0 with fixed seeds using a scripted LM and `MemFs`; CI needs no network or API keys.
- Existing 30 tests still pass: 10 core, 8 metrics, 12 lm.

Known limits in Phase 3:

- Optimizers only optimize the first module of a multi-module program.
- Reflection, proposal, and rule-synthesis helpers use deterministic fallback text when the
  reflection LM fails or returns an unchanged instruction.
- MIPROv2's TPE is deliberately small: categorical median split and smoothed good/bad ratios,
  not a full density estimator; it falls back to a random untried pair when one exists.
- GEPA reflects on a failed minibatch but evaluates candidates on full validation, so
  `minibatch_size` does not cap evaluation cost; `max_usd` is soft between calls and baseline,
  reflection, or candidate evaluation can cross it before the next check; baseline validation
  is clamped when `max_metric_calls` is smaller than validation length.
- SIMBA's variance is mean absolute score difference against seed-demo rollouts and it keeps
  the top half of mined batches; synthesized candidates are not iterated after validation.
- BootstrapFewShot/BootstrapRS resume reloads the saved program and trial history but reruns
  the teacher rollout for any remaining configured candidates rather than restoring the full
  demo pool; metric/cost totals on resume cover that invocation.
- Optimizers have not been validated against live providers; tests use a scripted LM.
- Checkpoint payloads contain per-candidate results with traces, so large runs make large
  `runs` rows.
- Progress callbacks run after worker-sized batches complete, not from worker threads.

Gate: `blood check`, `blood test` (44 tests total), and `blood lint` pass (exit 0; only
advice-level findings remain).

### Phase 4: `assay-cli` commands implemented; TUI, `assay-ffi`, Python wrapper planned

Implemented in `packages/assay-cli` (namespace `assay.cli`, entry `assay.cli.main`, deps
`assay.core`, `assay.metrics`, `assay.opt`, `assay.lm`, `http`, `tls`):

- `assay init [DIR] [--force]` writes a starter `assay.toml` (ticket-router, OpenAI
  gpt-4o-mini, XML adapter), `data/train.jsonl`, `data/val.jsonl`, and `.assay/`; it refuses to
  overwrite existing files without `--force`.
- `assay run [--config PATH] [--compiled PATH] [--input JSON | --input-file PATH]` runs one
  input from a flag, file, or stdin and prints `RunResult` JSON. Without `--compiled`, it uses
  `compiled.json` when present, otherwise the baseline program.
- `assay eval [--config PATH] [--data PATH] [--compiled PATH] [--metric SPEC]
  [--max-concurrency N] [--verbose]` evaluates a JSONL dataset through `assay.opt.evaluate`
  with `Scorer.MetricExec` and prints JSON (`program`, `metric`, `source`, `summary`, and
  optional per-example `results`). The default metric is `exact_match` on the first module
  output field; `--max-concurrency` overrides `lm.max_concurrency` (0 maps to 1, evaluator
  clamps to 1-128).
- `assay optimize` dispatches all five optimizers (`bootstrap_few_shot`, `bootstrap_rs` stored
  as `bootstrap_random_search`, `mipro_v2`, `gepa`, `simba`) with common flags `--config`,
  `--train`, `--val`, `--metric`, `--optimizer`, `--out`, `--checkpoint-db`, `--run-id`,
  `--resume`, `--seed`, `--threshold`, `--max-concurrency`, and optimizer knobs
  `--max-candidates`, `--num-trials`, `--max-trials`, `--num-candidates`, `--max-generations`,
  `--max-metric-calls`, and `--max-usd`. It prints a JSON summary (`program`, canonical
  `optimizer`, `out`, scores, validation summary, trial/metric-call/generation counts, cost,
  and `resumed`) and writes compiled state to `--out` (default `compiled.json`). Checkpoints go
  to `--checkpoint-db` (default `.assay/runs.sqlite`).
- `assay diff LEFT RIGHT` compares two compiled JSON files (program, adapter, optimizer,
  scores, history, module order, module instructions, demos, and signatures) or prints
  `identical`.
- `assay export-dspy PROGRAM [-o PATH] [--dspy-version VER]` writes DSPy 3.5 state-only JSON
  to stdout or a file (default version `3.5.1`).
- `assay cache stats|clear [--config PATH] [--db PATH]` reports or clears the SQLite
  `cache_entries` table; a missing database reports zero without creating a file.
- Exit codes: `0` success (including help/version and `eval` with no per-example errors), `1`
  command/config/IO/LM/optimizer failures or `eval` runs with errors in `summary.errors`, and
  `2` usage errors through `cli.report`. Errors go to stderr prefixed `assay: `; a failing
  `eval` still writes its JSON report and adds `assay: N of M example(s) failed` to stderr.
- `main` provides `http.Client.Host` and `tls.Unaudited`; live commands resolve keys with
  `assay.lm.resolve_api_key`, provide `assay.lm.LmClient.Live`, `assay.opt.Scorer.MetricExec`,
  and `assay.core.ToolRunner.Disabled`, and create parent directories for cache and checkpoint
  paths. Blood's default HTTP client rejects plain `http://` URLs, so the CLI is HTTPS-only by
  default; loopback HTTP is enabled only in the separate benchmark build noted in README.
- Relative paths in config values and flags resolve from the current working directory. If
  `[reflection_lm]` is present, `optimize` requires its `provider`, `base_url`, and
  `api_key_env` to match `[lm]` (the reflection model and temperature may differ; they are
  forwarded through the single `LmClient.Live` layer). Mismatches exit `1` with an `assay:`
  error. Live commands resolve the API key before evaluating, even for cache hits.
- **Ten offline CLI tests** (`cli_tests.blood`) call `exec_words` under `MemFs`,
  `Clock.Fixed`, `Env.Fixed`, `Stdio.Capture`, `Process.Test`, `Tasks.Deterministic`, and
  `http.Client.Stub`. They cover parsing/help/version/usage errors, `init` and `--force`,
  `run` flag/file/stdin and error cases, `eval` summary/verbose/failure-exit/cache and
  `cache stats|clear`, BootstrapFewShot checkpoint/resume, dispatch of all five optimizers,
  `reflection_lm` match/mismatch handling, explicit `--compiled` and default `compiled.json`,
  unknown-optimizer handling, missing/invalid config/dataset/metric/API-key/compiled-state/
  cache errors, `diff` (adapter, history, signatures, module order), and `export-dspy`
  stdout/file output. Existing 44 tests still pass, for 54 total.

Known limits of the implemented CLI:

- Live-provider execution and the real host binary are not part of CI; tests substitute the
  HTTP stub and deterministic layers, and no live provider call was made by this change.
- `summary.cache_hit_rate` comes from provider-reported `cached_tokens`; a local response-cache
  hit does not change it. `cache stats` reports local entry counts.
- `eval` records per-example failures as zero scores with `errors` in the summary, still
  prints its JSON report, writes `assay: N of M example(s) failed` to stderr, and exits `1`
  when any example fails.
- `--threshold` sets the optimizer pass threshold, not the metric config threshold.
- Optimizers target only the first module, as in `assay-opt`.

Still planned for this phase:

- Live `pkg/tui` dashboard when attached to a TTY: program, optimizer, score delta, progress,
  Pareto size, requests/sec, tokens/sec, cache hit rate, latency, and USD cost. Automatic clean
  line output for `--no-tui`, `--json`, and non-TTY runs.
- `assay-ffi`: `assay_eval_json`, `assay_optimize_json`, `assay_string_free`,
  `assay_version`; built with `--emit cdylib --emit-header`; no panic across the ABI.
- `python/assay_opt`: stdlib `ctypes` and `json` only; `evaluate`, `optimize`, and
  `load_dspy_state`.

Gate for the CLI subset: `blood check`, `blood test` (54 tests), `blood lint` exit 0 with no
warnings, and `blood build assay.cli.main` succeed. Full Phase 4 gate including TUI, FFI, and
Python smoke tests remains pending.

### Phase 5: Benchmarks, examples, docs - implemented

- `benchmarks/` contains the local HTTP mock LLM server and Assay vs DSPy 3.5.1 benchmark
  scripts. The 500-example baseline (concurrency 16, 64, and 128) is in
  `benchmarks/results/bench.json`; the 2,000-example scale run (concurrency 16, 64, and 128,
  median of 3 runs, peak RSS, and binary size) is in `benchmarks/results/bench_scale.json`.
  Measured numbers are in README's Speed section. Both use a 20 ms mock latency, no response
  cache, XMLAdapter, and 100% exact match; `run_bench.py` parses every evaluation output,
  requires `mean_score` 1.0 on both sides plus zero Assay errors, records scores in the JSON,
  and limits `--concurrency` to 1-128 to match the evaluator clamp. A separate loopback entry `assay.cli.bench.main`
  (`packages/assay-cli/bench_main.blood`) enables cleartext loopback/private HTTP for local
  mock servers; the default CLI remains HTTPS-only. The evaluator worker clamp was raised
  from 64 to 128, but Blood 0.0.28's `for_n_bounded` still capped real workers at 64; the
  evaluator now uses a scoped `fork` pool with dynamic example claiming, a regression test
  checks >64 concurrent workers with input order and load balancing, and the 2,000-example
  concurrency-128 median dropped from about 0.80 s to 0.416 s (4,803 examples/s) using the
  `--opt 3 --lto thin` benchmark build (`--lto thin` was a small secondary gain over the
  default build). Local Blood 0.0.28 docs and blood.so were checked: blood.so has no existing
  Assay listing, but its HTTP benchmark project supports the `--lto thin` guidance. All
  product code is Blood; Python is only for the DSPy 3.5.1 comparison and local
  benchmark/example harness.
- `examples/` contains `ticket-router`, `json-extractor`, and `math-cot`. Each has
  `assay.toml`, 32 training rows, 32 validation rows (within the requested 30-50 per split),
  and a README with live-provider commands. `examples/verify.py` checks split sizes, unique
  ids, and JSON shape, then runs `eval`, `run`, `optimize`, `export-dspy`, and `diff` on
  temporary copies against the local mock server through the real CLI binary.
- Python interop documentation in README covers `assay export-dspy`, loading the state into a
  matching DSPy 3.5.1 `dspy.Module` with input-first/output-second signature order,
  `chain_of_thought`'s extra `reasoning` field, empty `traces`/`train`, flattened demos,
  `lm: null`, library-only reverse import, and unsupported whole-program pickle directories.
  The export field order was corrected from output-first to input-first to match DSPy 3.5.1
  positional loading.
- `SKILL.md` gives coding agents commands, config schema, metrics, optimizer options,
  examples, verification steps, limits, and repository rules.
- Final gate: `blood check`, `blood test` (54 tests), `blood lint` (exit 0, 0 warnings),
  `blood build assay.cli.main`, and `blood build assay.cli.bench.main` (including the
  `--opt 3 --lto thin` benchmark build) pass; both benchmarks were rerun at concurrency
  16/64/128; all three examples pass `examples/verify.py`; no stubs or warnings. Live-provider throughput and optimizer quality
  were not measured; no live provider calls are part of the gates.
- Not in Phase 5: TUI, `assay-ffi`, and the Python wrapper remain planned Phase 4 items.

## 5. Quality rules

- No `TODO`, `unimplemented`, stubbed optimizers, or skipped tests.
- Never invent benchmark numbers. Report only measurements from a real run.
- Keep `assay.core` pure (`caps: []`); put I/O, network, processes, and FFI in dedicated packages
  with narrow capability sets.
- Every external I/O and nondeterminism goes through a typed effect, so tests can inject
  deterministic layers.
- Pin Blood 0.0.29. Upgrade deliberately, rerun gates, and update `package.lock`.
- Document supported and unsupported behavior honestly, especially DSPy interop limits and
  unaudited TLS.
