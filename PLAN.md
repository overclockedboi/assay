# Assay Roadmap and Plan

Status: early development, 2026-12-31
Workspace: `packages/*`, Blood toolchain pinned to `0.0.28`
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

## 2. Verified platform facts (Blood 0.0.28)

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
├── workspace.blood              # members: ["packages/*"], toolchain: "0.0.28", grants for http deps
├── package.lock                 # locked bsqlite, csv, html, http, regex, schedule, tls, tls.io, toml
├── packages/
│   ├── assay-core/              # IMPLEMENTED
│   ├── assay-metrics/           # IMPLEMENTED
│   ├── assay-lm/                # IMPLEMENTED
│   ├── assay-opt/               # planned
│   ├── assay-cli/               # planned
│   └── assay-ffi/               # planned
├── python/assay_opt/            # planned ctypes wrapper
├── benchmarks/                  # planned local mock-server benchmark
├── examples/                    # planned ticket-router, json-extractor, math-cot
├── README.md
├── SKILL.md                     # planned agent skill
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
- Adapters: XML (default), Chat, JSON; tolerant parsing; structured `ParseError`.
- Modules: `Predict`, `ChainOfThought`, basic `ReAct` loop, sequential `Pipeline` with
  `module.field` bindings.
- `assay.toml` parsing with `pkg/toml`; JSONL and CSV dataset loading; deterministic split.
- Compiled program JSON and DSPy 3.5 state-only JSON export/import.
- 10 deterministic tests, all passing, with mock `LmClient` layers and no network. Tests cover
  the adapters, spec parsing (including tools and `reflection_lm`), datasets, codec, a two-module
  pipeline, and a ReAct tool call followed by a final answer.

Known limits in Phase 1:

- `FieldType.List` is a JSON array field; recursive typed lists are not implemented.
- ReAct parses XML-style final answers; the tool protocol is simple and has no rich typed tool
  arguments yet. Only the success path of a tool call is tested.
- DSPy import/export is covered by round-trip tests in Blood, not yet against live Python
  `dspy 3.5.1`. Field prefixes may need alignment per program.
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
- Workspace dependencies locked: `http`, `bsqlite`, `html`, `schedule`, `tls`, `tls.io`; grants
  for `http` transitive deps live in `workspace.blood`.

Known limits in Phase 2:

- Provider codecs and the live layer have not been tested against real OpenAI, Anthropic, or
  Gemini endpoints. CI uses offline stub and unit tests only.
- `Retry-After` parsing supports numeric seconds; HTTP-date values are ignored.
- Anthropic/Gemini request mapping is basic (system prompt joined, roles mapped, no tool/vision
  blocks); `seed` is sent to OpenAI-compatible and Gemini, not Anthropic.
- The live layer enforces one request at a time per layer instance and uses a mutex for its
  limiter; parallel scheduling arrives with `assay-opt`'s evaluator.
- TLS is Blood's pre-alpha, unaudited stack from `pkg/tls`/`pkg/http`. Do not use it in
  production.
- `runs`, `trials`, and `pareto_entries` helpers exist, but no optimizer uses them yet.
- The default pricing table contains reference list prices; pass your own table or update it
  when prices change.

Gate: `blood check`, `blood test` (30 tests total), and `blood lint` pass (exit 0; only
advice-level findings remain).

### Phase 3: `assay-opt` - next

- Bounded-concurrency `Evaluator` using `std.tasks` with progress callbacks, mean score, pass
  rate, latency p50/p95/p99, cache hit rate, tokens, and USD cost.
- `BootstrapFewShot` and `BootstrapRS`: teacher/student rollouts, trace-verified demos, seeded
  candidate subsets over validation.
- `MIPROv2`: bootstrapped demo sets, grounded instruction proposal, and a pure-Blood TPE
  optimizer over instruction and demo choices with minibatches and full validation checkpoints.
- `GEPA`: per-example Pareto frontier, parent sampling, minibatch reflection on failed
  trajectories and metric feedback, instruction mutation, lineage tracking, and budgets
  (`max_metric_calls`, `max_usd`, `max_generations`).
- `SIMBA`: high-variance minibatch mining, winning-rollout demos, and introspective rule
  synthesis from wins versus failures.
- SQLite checkpoint/resume wiring through `assay.lm`'s run store.
- Offline deterministic tests proving each optimizer improves validation score on synthetic
  tasks, with fixed seeds.

Gate: `blood check`, `blood test`, `blood lint`.

### Phase 4: `assay-cli`, TUI, `assay-ffi`, Python wrapper - planned

- `assay init`, `run`, `eval`, `optimize`, `diff`, `export-dspy`, and `cache stats|clear`, built
  with `@derive(cli.Command)`.
- Live `pkg/tui` dashboard when attached to a TTY: program, optimizer, score delta, progress,
  Pareto size, requests/sec, tokens/sec, cache hit rate, latency, and USD cost. Automatic clean
  line output for `--no-tui`, `--json`, and non-TTY runs.
- `assay-ffi`: `assay_eval_json`, `assay_optimize_json`, `assay_string_free`,
  `assay_version`; built with `--emit cdylib --emit-header`; no panic across the ABI.
- `python/assay_opt`: stdlib `ctypes` and `json` only; `evaluate`, `optimize`, and
  `load_dspy_state`.

Gate: `blood check`, `blood test`, `blood lint`, `blood build`, CLI smoke tests, and Python
smoke test.

### Phase 5: Benchmarks, examples, docs - planned

- Local HTTP mock LLM server with fixed latency and deterministic responses.
- Benchmark workloads comparing Assay and Python DSPy 3.5.1 (or an asyncio baseline plus
  instructions for DSPy) across 500-2,000 examples at concurrency 16, 64, and 128. Record wall
  time, throughput, cold start, peak RSS, and binary size. Publish only measured numbers with
  hardware and version metadata.
- Examples: `ticket-router`, `json-extractor`, `math-cot`, each with 30-50 train/validation rows.
- `README.md` with measured results and Python interop; `SKILL.md` for coding agents.

Final gate: full check, test, lint, build; run the benchmark; verify every example; no stubs
or warnings.

## 5. Quality rules

- No `TODO`, `unimplemented`, stubbed optimizers, or skipped tests.
- Never invent benchmark numbers. Report only measurements from a real run.
- Keep `assay.core` pure (`caps: []`); put I/O, network, processes, and FFI in dedicated packages
  with narrow capability sets.
- Every external I/O and nondeterminism goes through a typed effect, so tests can inject
  deterministic layers.
- Pin Blood 0.0.28. Upgrade deliberately, rerun gates, and update `package.lock`.
- Document supported and unsupported behavior honestly, especially DSPy interop limits and
  unaudited TLS.
