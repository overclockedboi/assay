"""Evaluate a DSPy 3.5.1 XMLAdapter Predict program on a JSONL dataset.

Uses the same mock LLM server and the same task as `assay eval`.
"""
import argparse
import json
import time

import dspy


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:18080/v1")
    parser.add_argument("--model", default="openai/gpt-4o-mini")
    parser.add_argument("--data", required=True)
    parser.add_argument("--concurrency", type=int, default=16)
    parser.add_argument("--warmup-only", action="store_true")
    args = parser.parse_args()

    rows = []
    with open(args.data) as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))

    lm = dspy.LM(
        model=args.model,
        api_base=args.base_url,
        api_key="bench-key",
        cache=False,
        temperature=0.0,
        max_tokens=64,
        num_retries=0,
    )
    dspy.configure(lm=lm, adapter=dspy.XMLAdapter())

    class ClassifyTicket(dspy.Signature):
        """Classify the customer ticket."""

        ticket: str = dspy.InputField(desc="Customer ticket text")
        department: str = dspy.OutputField(desc="Target team")

    predict = dspy.Predict(ClassifyTicket)
    devset = [
        dspy.Example(ticket=r["inputs"]["ticket"], department=r["expected"]["department"]).with_inputs("ticket")
        for r in rows
    ]

    def metric(example, pred, trace=None):
        return 1.0 if str(getattr(pred, "department", "")).strip().lower() == example.department else 0.0

    # Warm up imports and one model call, matching Assay's cold-start measurement boundary.
    t_start = time.perf_counter()
    if args.warmup_only:
        out = predict(ticket=rows[0]["inputs"]["ticket"])
        cold = time.perf_counter() - t_start
        print(json.dumps({"cold_start_s": cold, "warmup_department": out.department}))
        return

    evaluator = dspy.Evaluate(
        devset=devset,
        metric=metric,
        num_threads=args.concurrency,
        display_progress=False,
        display_table=False,
        return_all_scores=False,
        provide_traceback=False,
    )
    t0 = time.perf_counter()
    score = evaluator(predict)
    elapsed = time.perf_counter() - t0
    # DSPy 3.5.1 returns an EvaluationResult whose score is a 0-100 percentage;
    # report mean_score on the same 0-1 scale as Assay and keep the raw percentage.
    score_percent = float(score)
    print(
        json.dumps(
            {
                "examples": len(rows),
                "concurrency": args.concurrency,
                "mean_score": score_percent / 100.0,
                "score_percent": score_percent,
                "wall_s": elapsed,
                "examples_per_s": len(rows) / elapsed if elapsed > 0 else 0.0,
            }
        )
    )


if __name__ == "__main__":
    main()
