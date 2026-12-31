# Changelog

All notable changes to Assay are recorded here. This project is pre-1.0; APIs and file formats
may change without notice.

## [Unreleased]

### Added

- `assay.core` package (`packages/assay-core`, namespace `assay.core`, `caps: []`):
  - Core types for signatures, fields, examples, demos, messages, usage, traces, predictions,
    compiled module state, program specs, tools, and metric results.
  - `LmClient` and `ToolRunner` effect services with deterministic test layers.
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
- Workspace dependencies locked for `http`, `bsqlite`, `html`, `schedule`, `tls`, and `tls.io`,
  with transitive grants in `workspace.blood`.
- Open-source project files: README, roadmap, contributing guide, code of conduct, security
  policy, CI workflow, lint config, issue templates, and MIT license.
- Blood workspace pinned to toolchain `0.0.28` with locked first-party dependencies.

### Not yet available

- Optimizers, parallel evaluator, CLI, TUI, C ABI, Python wrapper, benchmarks, examples, and
  `SKILL.md`. See [PLAN.md](PLAN.md).
- Live-provider integration tests (all LM tests use offline stubs and unit inputs), numeric
  `Retry-After` only, and optimizer resume wiring.
