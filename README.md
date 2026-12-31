# Assay

[![CI](https://github.com/overclockedboi/assay/actions/workflows/ci.yml/badge.svg)](https://github.com/overclockedboi/assay/actions/workflows/ci.yml)

**A native DSPy 3.5-compatible prompt compiler and optimizer, written in [Blood](https://github.com/anomalyco/blood).**

Assay is an early-stage project. Its goal is a small native binary and Blood library that can
define declarative LLM programs, run parallel evaluations with caching, optimize prompts with
GEPA, MIPROv2, SIMBA, and BootstrapFewShot, and exchange compiled prompt state with Python DSPy.

> **Status: early development.** `assay.core`, `assay.metrics`, and `assay.lm` exist today. There
> is no optimizer package, CLI, FFI library, Python wrapper, or benchmark yet. LM providers and the
> SQLite cache/run store are implemented and tested offline against an HTTP stub; CI makes no live
> provider calls.

## What works now

### `packages/assay-core` (namespace `assay.core`, `caps: []`)

- **Data model**: `FieldType`, `FieldSpec`, `Signature`, `Example`, `Demo`, `Message`, `Usage`,
  `LmRequest` / `LmResponse`, `LmError`, `StepTrace`, `Prediction`, `ModuleState`,
  `CompiledProgram`, `ProgramSpec`, `ModuleSpec`, `ToolSpec`, `MetricResult`.
- **Effects**: `LmClient` and `ToolRunner` services. Tests inject a deterministic layer, so
  core tests need no network and use no API keys.
- **Adapters**:
  - `XMLAdapter` (default) with `<field>...</field>` tags, field descriptions, enum hints,
    markdown-fence stripping, out-of-order parsing, case-insensitive enum matching, and
    actionable `ParseError` messages. Falls back to JSON when XML tags are absent and the
    response contains a JSON object.
  - `ChatAdapter` with `[[ ## field ## ]]` markers and `[[ ## completed ## ]]`.
  - `JSONAdapter` with strict JSON object output, fenced-JSON extraction, and type/enum checks.
- **Modules and pipelines**: `Predict`, `ChainOfThought` (injects a `reasoning` output), and a
  basic `ReAct` loop with a step budget and a pluggable `ToolRunner`. `Pipeline` runs modules in
  order and binds inputs to upstream outputs such as `classify.department`. Tests cover the
  two-module pipeline and a ReAct tool call followed by a final answer.
- **Declarative specs**: `parse_program_toml` reads `assay.toml` (`[program]`, `[lm]`,
  optional `[reflection_lm]`, `[[modules]]`, field types, bindings, tools) using `pkg/toml`.
- **Datasets**: JSONL and CSV loaders, plus deterministic train/validation splitting.
- **Compiled state**: pretty JSON save/parse for `CompiledProgram`.
- **DSPy 3.5 interop**: `export_dspy_state` writes the state-only JSON shape used by DSPy 3.5
  (`predictor -> traces/train/demos/signature/lm` plus `metadata.dependency_versions`).
  `import_dspy_state` and `merge_dspy_states` read that shape back. It is not yet tested
  against a live `dspy` installation in CI.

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
  headers, request body encoding, response parsing (text and token usage), and error message
  extraction. API keys are sent in headers, never in URLs.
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
- Twelve offline tests cover all three provider codecs, cache keys, backoff, pricing, the token
  bucket, SQLite cache and run-store round-trips, the live layer through `http.Client.Stub`
  (including cache reuse, auth errors, rate-limit retries, and config sampling defaults), and
  environment key lookup.

> **TLS warning:** HTTPS requests use Blood's `pkg/tls` stack through `pkg/http`. Blood's TLS and
> cryptography packages are early pre-alpha and unaudited. Do not use them in production.

## Not built yet

| Component | Status |
|---|---|
| `packages/assay-opt` (parallel evaluator, BootstrapFewShot, BootstrapRS, MIPROv2, GEPA, SIMBA) | Planned |
| `packages/assay-cli` (`init`, `run`, `eval`, `optimize`, `diff`, `export-dspy`, `cache`) | Planned |
| `packages/assay-ffi` and `python/assay_opt` ctypes bridge | Planned |
| `benchmarks/`, `examples/`, `SKILL.md` | Planned |

See [PLAN.md](PLAN.md) for the full roadmap and design notes. Known limits of the current code
are listed there too: LM provider codecs are tested offline, numeric `Retry-After` only, and the
SQLite checkpoints are not yet used by an optimizer.

## Requirements

- [Blood](https://github.com/anomalyco/blood) **0.0.28** (pinned in `workspace.blood`)
- Clang 16 or newer (Blood compiles native code with it)

Verify the toolchain:

```sh
blood --version   # blood 0.0.28 (...)
```

## Quick start

There is no CLI binary yet. Run the checks and tests from the repository root:

```sh
git clone https://github.com/overclockedboi/assay.git
cd assay

blood pkg fetch
blood check
blood lint
blood test
```

Expected result: `blood check` is clean, `blood lint` exits 0 (only advice-level findings such
as `needless_clone` remain), and all 30 tests pass: 10 in `assay.core`, 8 in `assay.metrics`,
and 12 in `assay.lm`. No network, API keys, or external processes beyond the offline shell
commands in the exec metric test are needed.

## Repository layout

```text
assay/
├── workspace.blood          # Workspace members, toolchain pin (0.0.28), and dependency grants
├── package.lock             # Locked first-party deps (bsqlite, csv, html, http, regex, schedule, tls, tls.io, toml)
├── blood-lint.json          # Lint configuration
├── packages/
│   ├── assay-core/
│   │   ├── package.blood    # name: assay.core, caps: [], deps: toml, csv
│   │   ├── types.blood      # Data model and effects
│   │   ├── adapters.blood   # XML, Chat, and JSON adapters
│   │   ├── run.blood        # Predict, ChainOfThought, ReAct, pipelines
│   │   ├── spec.blood       # assay.toml loader
│   │   ├── dataset.blood    # JSONL/CSV loaders and split
│   │   ├── codec.blood      # CompiledProgram JSON and DSPy 3.5 state codec
│   │   └── core_tests.blood # 10 deterministic tests
│   ├── assay-metrics/
│   │   ├── package.blood    # name: assay.metrics, caps: [.Process]
│   │   ├── metrics.blood    # Pure metrics, LLM judge, exec metric
│   │   └── metrics_tests.blood # 8 offline tests
│   └── assay-lm/
│       ├── package.blood    # name: assay.lm, deps: http, bsqlite
│       ├── codecs.blood     # OpenAI-compatible, Anthropic, Gemini codecs
│       ├── control.blood    # Rate limiter, backoff, pricing, cache keys
│       ├── store.blood      # SQLite cache and run store
│       ├── live.blood       # LmClient.Live HTTP layer
│       └── lm_tests.blood   # 12 offline tests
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
`rpm_limit`, `tpm_limit`, `backoff`, `cache_db`, `pricing`, and `timeout_ms`. If a request leaves
`temperature` at `0.0` or `max_tokens` at `0`, the config values are used. In tests, replace
`http.Client.Host`, the clock, and the filesystem with `http.Client.Stub`, `std.sys.Clock.Fixed`,
and `std.sys.MemFs`, as `packages/assay-lm/lm_tests.blood` does. The layer needs `http.Client`,
`std.sys.Clock`, and `std.sys.Fs`; `assay.lm` declares the union of `http` and `bsqlite`
capabilities for its live and store layers, while its codecs and control helpers declare no
effects.

### DSPy 3.5 state format

DSPy 3.5 `.save("program.json")` stores learned state, not program architecture: the user must
recreate the same program and call `.load(path)`. Assay's export writes that state-only shape.
Each Assay module becomes one predictor key:

```json
{
  "classify": {
    "traces": [],
    "train": [],
    "demos": [{ "ticket": "No invoice", "department": "billing" }],
    "signature": {
      "instructions": "Classify the ticket.",
      "fields": [{ "prefix": "department:", "description": "Target team" }]
    },
    "lm": null
  },
  "metadata": {
    "dependency_versions": { "python": "3.13", "dspy": "3.5.1", "cloudpickle": "3.1" }
  }
}
```

Assay does not support DSPy whole-program pickle directories. Field prefixes are simple
`name:` labels today and may need alignment with a specific Python program's signature.

## Design notes

- **Blood 0.0.28 facts used here:** JSON comes from `std.json`; TOML, CSV, regex, HTTP, and
  SQLite come from first-party packages; the CLI will use `@derive(cli.Command)`; concurrency
  will use `std.tasks`; storage uses `pkg/bsqlite`.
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
