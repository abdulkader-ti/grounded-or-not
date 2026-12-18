"""Compare the previous Python checker's saved predictions against the current code."""
from collections import Counter
import json
from pathlib import Path

from checker import check


def evaluate(cases):
    totals = Counter()
    wrong_support = Counter()
    misses = []
    for case in cases:
        expected = case["expected"]
        predictions = {"previous": case["previous"]}
        for label, enabled in [("rules", False), ("hybrid", True)]:
            report = check(case["reference"], case["answer"], use_model=enabled)
            predictions[label] = ", ".join(claim["verdict"] for claim in report["claims"])
        for method, verdict in predictions.items():
            totals[method] += verdict == expected
            wrong_support[method] += "supported" in verdict.split(", ") and expected != "supported"
        if predictions["hybrid"] != expected:
            misses.append((case, predictions["hybrid"]))
    for method in ("previous", "rules", "hybrid"):
        print(f"  {method:10}  {totals[method]:2}/{len(cases)} matched   {wrong_support[method]} false approvals")
    return misses


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    data = Path(__file__).with_name("evaluation.jsonl")
    cases = [json.loads(line) for line in data.read_text(encoding="utf-8").splitlines()]
    for group in dict.fromkeys(case["set"] for case in cases):
        print(group)
        misses = evaluate([c for c in cases if c["set"] == group])
        if "--errors" in sys.argv:
            for case, verdict in misses:
                print(f"  Policy: {case['reference']}\n  Answer: {case['answer']}")
                print(f"  Expected {case['expected']}, got {verdict}\n")
