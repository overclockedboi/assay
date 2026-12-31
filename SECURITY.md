# Security Policy

Assay is pre-1.0 and not production-ready. Treat it as experimental software.

## Supported versions

No version is currently supported for production use. Security fixes are applied to the latest
state of the `main` branch.

## Reporting a vulnerability

Do **not** open a public issue for security problems.

Use GitHub's private vulnerability reporting on this repository:

1. Open the repository's **Security** tab.
2. Select **Report a vulnerability**.
3. Describe the problem, affected files or versions, reproduction steps, and impact.

If private reporting is unavailable, contact the maintainer [@overclockedboi](https://github.com/overclockedboi)
through GitHub to arrange a private channel.

What to include:

- A short summary and severity estimate
- Steps to reproduce, or a minimal proof of concept
- The Assay commit and Blood version (`blood --version`)
- Any suggested fix or mitigation

Do not include real API keys, tokens, or customer data in reports. If a secret may have leaked,
revoke it first.

## Scope notes

- `assay.core` performs no network, file, or process I/O. It parses untrusted model output and
  dataset text, so crashes or incorrect parsing from hostile input are in scope.
- `assay.lm` (HTTP providers, cache/run store), `assay.opt` (evaluator and optimizers),
  `assay.cli` (config/dataset/stdin parsing, file writes, live provider calls via HTTP and
  `exec_metric` subprocesses), the C ABI boundary, and the planned Python wrapper have more
  relevant attack surface. CI tests these offline; reports about live provider, SQLite, CLI,
  cache, or checkpoint handling are in scope.
- `assay.cli` defaults to Blood's `http.Client.Host` plus `tls.Unaudited`, which rejects plain
  `http://` URLs and uses TLS for HTTPS. The separate benchmark entry `assay.cli.bench.main`
  (`packages/assay-cli/bench_main.blood`) enables cleartext HTTP and private/loopback addresses
  for local mock servers used by `benchmarks/` and `examples/verify.py`; it is not part of the
  default CLI or production surface.
- TLS support uses Blood's `pkg/tls` stack through `pkg/http`. Blood marks it as pre-alpha and
  unaudited, not for production use. That limitation belongs in the report context.
- Model prompts, tool calls, and `exec_metric` commands can run arbitrary user-supplied
  operations by design; `assay eval` and `assay optimize` use `Scorer.MetricExec`, which can
  execute a configured shell metric command. Reports should show a boundary escape, not
  expected behavior of a command the user configured.

## Disclosure

Please give the maintainer a reasonable opportunity to respond and release a fix before public
disclosure. Credit is given in the release notes unless you prefer otherwise.
