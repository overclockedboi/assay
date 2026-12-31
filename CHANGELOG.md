# Changelog

All notable changes to Assay are recorded here. This project is pre-1.0; APIs and file formats
may change without notice.

## [Unreleased]

### Added

- Initial `assay.core` package (`packages/assay-core`, namespace `assay.core`, `caps: []`):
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
- Blood workspace pinned to toolchain `0.0.28` with locked `toml` and `csv` dependencies.
- Open-source project files: README, roadmap, contributing guide, code of conduct, security
  policy, CI workflow, lint config, issue templates, and MIT license.

### Not yet available

- LM providers, rate limiting, caches, metrics, optimizers, CLI, TUI, C ABI, Python wrapper,
  benchmarks, and examples. See [PLAN.md](PLAN.md).
