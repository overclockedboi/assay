# Examples

Three small, self-contained Assay projects. Each has `assay.toml` plus 32 training and 32
validation JSONL rows:

| Directory | Program | Adapter | Default metric / recommended metric |
|---|---|---|---|
| `ticket-router/` | 4-class ticket classifier (`billing`, `technical`, `account`, `other`) | `xml` | `exact_match:field=department` |
| `json-extractor/` | Structured contact extractor returning a JSON `result` object | `json` | `json_field_match:field=result` |
| `math-cot/` | Chain-of-thought arithmetic solver | `xml` | `exact_match:field=answer` |

Each example README has live-provider commands for `eval`, `optimize`, and `export-dspy`.
The checked-in configs point at OpenAI's HTTPS endpoint and expect `OPENAI_API_KEY`.

## Offline verification

The examples have a reproducible offline check that uses a deterministic local mock LLM
server. It rewrites copies of the configs to use loopback HTTP and disables the cache. Build
the benchmark-only CLI entry, which enables cleartext loopback HTTP, and run the verifier:

```sh
blood build assay.cli.bench.main -o /tmp/assay-bench-bin
python3 examples/verify.py --assay-bin /tmp/assay-bench-bin
```

For each example, `verify.py` checks the split sizes (30-50 rows each), unique ids, JSON
shape, then runs `eval`, `run`, `optimize`, `export-dspy`, and `diff` with the real CLI binary.
Use `--only <name>` to check one example. The default `assay.cli.main` build remains
HTTPS-only and refuses private addresses; `assay.cli.bench.main` is a separate benchmark and
example-verification entry.
