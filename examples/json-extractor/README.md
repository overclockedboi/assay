# json-extractor

A single-module structured extractor that returns a JSON object with `name`, `email`, and
`country` fields. It uses the JSON adapter and the `json_field_match:field=result` metric so
each expected field is scored separately.

Files:

- `assay.toml`: OpenAI `gpt-4o-mini`, JSON adapter, `extract` predict module.
- `data/train.jsonl`: 32 labeled training contacts.
- `data/val.jsonl`: 32 labeled validation contacts.

From this directory, with `cd` set here and a built `assay` binary at the repository root:

```sh
# Set OPENAI_API_KEY and point [lm].base_url at a reachable HTTPS endpoint first.
../../assay eval --metric json_field_match:field=result
../../assay optimize --metric json_field_match:field=result --optimizer bootstrap_few_shot --max-candidates 2
../../assay export-dspy compiled.json -o dspy_state.json
```

Because the metric is passed with `--metric`, include it on both `eval` and `optimize`. Without
`--metric`, the CLI falls back to `exact_match` on the serialized `result` field text.

To check the example offline against a deterministic mock server, build the loopback-enabled
benchmark binary and run the verifier from the repository root:

```sh
blood build assay.cli.bench.main -o /tmp/assay-bench-bin
python3 examples/verify.py --assay-bin /tmp/assay-bench-bin --only json-extractor
```

`verify.py` runs `eval`, `run`, `optimize`, `export-dspy`, and `diff` on temporary copies of
this example. The default `assay.cli.main` binary still refuses plain `http://` and private
addresses.
