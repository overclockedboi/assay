# math-cot

A single-module `chain_of_thought` solver for small integer arithmetic problems. The module
declares one `answer` output, and `chain_of_thought` automatically adds an optional `reasoning`
output before it. It uses the XML adapter and the default `exact_match:field=answer` metric.

Files:

- `assay.toml`: OpenAI `gpt-4o-mini`, XML adapter, `solve` chain-of-thought module.
- `data/train.jsonl`: 32 training arithmetic problems.
- `data/val.jsonl`: 32 validation arithmetic problems.

From this directory, with `cd` set here and a built `assay` binary at the repository root:

```sh
# Set OPENAI_API_KEY and point [lm].base_url at a reachable HTTPS endpoint first.
../../assay eval --metric exact_match:field=answer
../../assay optimize --optimizer bootstrap_few_shot --max-candidates 2
../../assay export-dspy compiled.json -o dspy_state.json
```

To check the example offline against a deterministic mock server, build the loopback-enabled
benchmark binary and run the verifier from the repository root:

```sh
blood build assay.cli.bench.main -o /tmp/assay-bench-bin
python3 examples/verify.py --assay-bin /tmp/assay-bench-bin --only math-cot
```

`verify.py` runs `eval`, `run`, `optimize`, `export-dspy`, and `diff` on temporary copies of
this example. The default `assay.cli.main` binary still refuses plain `http://` and private
addresses.
