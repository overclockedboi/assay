# Assay

[![CI](https://github.com/overclockedboi/assay/actions/workflows/ci.yml/badge.svg)](https://github.com/overclockedboi/assay/actions/workflows/ci.yml)

**A native DSPy 3.5-compatible prompt compiler and optimizer, written in [Blood](https://github.com/anomalyco/blood).**

Assay is an early-stage project. Its goal is a small native binary and Blood library that can
define declarative LLM programs, run parallel evaluations with caching, optimize prompts with
GEPA, MIPROv2, SIMBA, and BootstrapFewShot, and exchange compiled prompt state with Python DSPy.

> **Status: early development.** Only the `assay.core` package exists today. It has no CLI,
> no network providers, no optimizers, and no benchmarks yet. The sections below separate
> what works now from what is planned.

## What works now

`packages/assay-core` (namespace `assay.core`) is a pure Blood package with `caps: []`:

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

## Not built yet

| Component | Status |
|---|---|
| `packages/assay-lm` (HTTP providers, rate limits, retries, SQLite cache/run store) | Planned |
| `packages/assay-metrics` (exact match, token F1, JSON, regex, LLM judge, exec metric) | Planned |
| `packages/assay-opt` (parallel evaluator, BootstrapFewShot, BootstrapRS, MIPROv2, GEPA, SIMBA) | Planned |
| `packages/assay-cli` (`init`, `run`, `eval`, `optimize`, `diff`, `export-dspy`, `cache`) | Planned |
| `packages/assay-ffi` and `python/assay_opt` ctypes bridge | Planned |
| `benchmarks/`, `examples/`, `SKILL.md` | Planned |

See [PLAN.md](PLAN.md) for the full roadmap and design notes.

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

Expected result: `blood check` is clean, `blood lint` exits 0 (`blood-lint.json` allows the
`clone_in_loop` rule), and all 10 tests in `packages/assay-core/core_tests.blood` pass.

## Repository layout

```text
assay/
├── workspace.blood          # Workspace members and toolchain pin (0.0.28)
├── package.lock             # Locked first-party dependencies (csv, toml)
├── blood-lint.json          # Lint configuration
├── packages/
│   └── assay-core/
│       ├── package.blood    # name: assay.core, caps: [], deps: toml, csv
│       ├── types.blood      # Data model and effects
│       ├── adapters.blood   # XML, Chat, and JSON adapters
│       ├── run.blood        # Predict, ChainOfThought, ReAct, pipelines
│       ├── spec.blood       # assay.toml loader
│       ├── dataset.blood    # JSONL/CSV loaders and split
│       ├── codec.blood      # CompiledProgram JSON and DSPy 3.5 state codec
│       └── core_tests.blood # 10 deterministic tests
├── PLAN.md                  # Roadmap and design notes
├── CONTRIBUTING.md
├── CODE_OF_CONDUCT.md
├── SECURITY.md
├── CHANGELOG.md
└── LICENSE                  # MIT
```

## Core API

The current package is used directly from Blood. Define your own provider layer for
`assay.core.LmClient` (and `ToolRunner` if you use ReAct tools), then run a program:

```blood
let spec = assay.core.parse_program_toml(toml_text)?
let compiled = assay.core.baseline_program(spec.clone())

provide { MyLmClient, assay.core.ToolRunner.Disabled } {
    let result = assay.core.run_program(spec, compiled, inputs)?
    let answer = result.outputs.get_view("answer")
}
```

`MyLmClient` is a layer you define; no network provider ships yet. The test file
`packages/assay-core/core_tests.blood` defines private deterministic mock layers that show the
layer shape and keep tests offline.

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

- **Blood 0.0.28 facts used here:** JSON comes from `std.json`; TOML and CSV come from the
  first-party `toml` and `csv` packages; the CLI will use `@derive(cli.Command)`; concurrency
  will use `std.tasks`; storage will use `pkg/bsqlite`; the TUI will use `pkg/tui`.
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
