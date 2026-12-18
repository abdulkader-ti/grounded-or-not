# Grounded or not?

A Python checker for support replies. It returns a verdict for each claim, the policy line it used, and sometimes a one-number correction that passes a second check.

## Run it

From the repository directory, run the examples with [uv](https://docs.astral.sh/uv/getting-started/installation/).

```sh
uv run checker.py
```

On the first run, uv installs the dependencies and the checker downloads about 96 MB of model files from Hugging Face. It verifies both files and caches them in `.model/`. The text stays on your machine. No API key is needed.

For an entirely offline first run with Python 3.11 or newer, use `python checker.py --rules-only`. This skips the paraphrase model.

| Task | Command |
| --- | --- |
| Check two UTF-8 files and print JSON | `uv run checker.py policy.txt answer.txt` |
| Run the tests | `uv run python -m unittest` |
| Compare the methods and inspect each miss | `uv run evaluate.py --errors` |

## A claim can be possible and still overpromise

Suppose the policy says “Refunds take 3–5 business days.”

| Reply | Verdict | Reason |
| --- | --- | --- |
| At most 2 business days | Contradicted | Even the fastest refund would be late. |
| At most 4 business days | Unsupported | Day five is a counterexample. |
| At most 5 business days | Supported | Every possible refund day fits. |

The checker tries replacing the 4 with numbers from the cited rule. It offers 5 only after checking the edited claim against the full policy. A permission works differently. If customers may rent a canoe for up to three days, a two-day rental is allowed.

## How it decides

Start with [check(reference, answer)](checker.py). It returns `claims` and `missing`.

1. [Split the text](language.py) into sentences and simple clauses. Keep the original quotes and line numbers. Normalize wording such as “each day” and “per day.”
2. Rank policy passages with TF-IDF. A high similarity score helps find a quote. It cannot earn a supported verdict.
3. Check wording, negation and [quantities](quantities.py) against each statement. Keep the amount tied to its subject, currency and unit. If the policy directly supports and contradicts a claim, show both passages for review.
4. For unresolved claims, [run a small local model](inference.py) on the closest passage. It checks the pair in both directions. Both scores must clear 0.90 for the same label, with extra checks for numbers, conditions and negation. This is a conservative heuristic. The score is not a calibrated probability of correctness.

A result marked `review` can include a related quotation even when it provides insufficient evidence. To check omissions, start a policy line with `!` and a space. A required fact must follow from a supported answer claim, so a vague but true reply can still miss required detail.

## Did the model help?

One edit exposed a bug in the first version. Changing “$6 per day” to “$6 each day” lost the match. [The tests](test_checker.py) now make seven equivalent edits and then try the wrong price in each. Another test checks all 441 pairs of short delivery windows by enumerating possible days independently of the interval code.

The [evaluation cases](evaluation.jsonl) are synthetic examples generated with Codex. Each row includes the expected label and the recorded prediction from [the previous checker](https://github.com/abdulkader-ti/grounded-or-not/blob/4d25628d95d7b23dac0d69b897891429bb19329f/check.js). Here are the label matches.

| Cases | Previous checker | Python rules | Rules + local model |
| --- | ---: | ---: | ---: |
| Earlier examples | 59/62 | 62/62 | 62/62 |
| Harder development cases | 19/60 | 19/60 | 32/60 |
| Fresh cases | 20/48 | 20/48 | 28/48 |

The last 48 cases were set aside until the hybrid was built. The hybrid kept all 20 correct baseline verdicts and added eight. It made no false approvals on this set, but missed ten valid claims and ten contradictions, labeling them unsupported. These small, synthetic results don't estimate performance on real tickets.

For example, the checker misses that “weekends” includes Sunday. With more time I'd test calendar logic on a separate set of opening hours, holidays and exceptions.

The model is the quantized [cross-encoder/nli-deberta-v3-xsmall](https://huggingface.co/cross-encoder/nli-deberta-v3-xsmall). The quantity comparisons draw on [EQUATE](https://aclanthology.org/K19-1033/), and the paired edits follow [CheckList](https://aclanthology.org/2020.acl-main.442/).
