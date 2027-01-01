# Contributing to Assay

Thanks for your interest. Assay is early work in progress, so small, focused changes are the
easiest to review and merge.

## Ground rules

- **Use Blood 0.0.29.** The version is pinned in `workspace.blood`. Other versions may change
  syntax or standard library APIs. Read the installed Blood skill (`SKILL.md` under
  `~/.blood/toolchains/<version>/share/skill/`) before writing `.blood` code.
- **Check signatures before writing helpers.** Run `blood pkg search <name>` and
  `blood map --sig '<pattern>'` instead of guessing from Rust, Zig, or Go.
- **Do not add stubs.** A function or optimizer is either complete and tested, or it is not
  merged. No `TODO`, `unimplemented`, fake results, or skipped tests.
- **Keep the core pure.** `packages/assay-core` has `caps: []`. Put file, network, process, and
  FFI use in separate packages with narrow capabilities, and expose them through typed effects
  so tests can inject deterministic layers.
- **No invented benchmarks.** Performance claims must come from a committed benchmark script
  run on real hardware, with the hardware and versions recorded.
- **One topic per pull request.** Update `PLAN.md` or `CHANGELOG.md` when behavior changes.
- **You own what you submit.** AI-assisted contributions are allowed, but you are responsible
  for correctness, licensing, and tests.

## Development setup

Requirements: Blood 0.0.29 and Clang 16 or newer.

```sh
blood --version
blood pkg fetch
blood check
blood lint
blood test
```

After changing a `package.blood` dependency, run `blood pkg lock` and commit the updated
`package.lock`. First-party dependencies must use `source: .Blood` and stay pinned to the
toolchain tag.

## Gates

Every pull request must pass:

```sh
blood check
blood lint
blood test
```

`blood build` and any smoke tests listed in `PLAN.md` are also required once a package adds a
binary or C ABI target. `blood-lint.json` allows only `clone_in_loop` today; do not add new
allowances without a clear reason in the pull request.

## Tests

- Put tests in `*_tests.blood` beside the code they cover.
- Use `provide { ... }` to inject deterministic layers. Never call real LLM APIs in tests.
- Cover normal input, error paths, and at least one edge case. For adapters, include malformed
  output. For optimizers, prove baseline-to-optimized improvement on a fixed-seed task.
- `blood test` runs only code reached by tests. Make sure every public function has a caller in
  tests or in a tested path.

## Code style

- Public items use `pub`; helpers use `priv` or stay private. Add `///` docs to public items.
- Follow Blood naming and error conventions: explicit `fails { ... }` error enums, `needs { ... }`
  effects, `snake_case` functions and types in `UpperCamel`.
- Borrow by default. Use `mut` and `move` only where ownership requires it.
- Run `blood lint --fix` before opening a pull request.
- Keep comments short and about behavior or reasons, not restating code.

## Commits and pull requests

- Write an imperative subject line under 72 characters. Use the body to explain why.
- Describe what changed, how you tested it, and any known limits.
- Link the issue the change addresses when one exists.
- Do not commit secrets, `.assay/`, SQLite databases, or local tool state.

## Reporting issues

Use the issue templates for bugs and feature requests. For security problems, follow
[SECURITY.md](SECURITY.md) instead of opening a public issue.

## License

By contributing, you agree that your contributions are licensed under the MIT License in
[LICENSE](LICENSE).
