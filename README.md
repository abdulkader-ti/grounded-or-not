# Grounded or not?

A Python CLI that checks a support reply against a short English policy. Each claim gets a verdict, a reason and, when available, the policy line behind it.

## Try it

You need Python 3.11 or newer with pip. Open a terminal in the repository folder and run the demo.

```sh
python run.py
```

The demo checks ten sample replies. The first run needs internet access. It finds [uv](https://docs.astral.sh/uv/) or installs it inside `.runner/`, sets up a compatible Python environment and downloads about 96 MB of model files. The checker verifies the files against pinned SHA-256 hashes and reuses them from `.model/`. Inference runs on the CPU. Your text stays on your machine.

| Task | Command |
| --- | --- |
| Check two UTF-8 files and print JSON | `python run.py policy.txt reply.txt` |
| Run the tests and evaluation | `python run.py --verify` |
| Try the rules without installing or downloading anything | `python run.py --rules-only` |

On systems where Python is named `python3`, use that in place of `python`. If you already have uv, `uv run checker.py` runs the same demo.

## What counts as support?

Suppose the policy says “Refunds take 3–5 business days.”

| Reply | Verdict | Why |
| --- | --- | --- |
| At most 2 business days | Contradicted | Even the fastest refund would be late. |
| At most 4 business days | Unsupported | Day five is possible. The reply rules it out. |
| At most 5 business days | Supported | Every possible refund day fits. |

For the four-day promise, the checker tries replacing 4 with 5 and checks the edited claim against the whole policy before suggesting it. A permission works differently. A three-day rental limit allows a two-day rental.

## How it works

[check(reference, answer)](checker.py) returns `claims` and `missing`. Mark a required policy line with `! ` to check for omissions.

1. [Split](language.py) simple clauses and preserve the original text for citations. Normalize equivalent phrases such as “each day” and “per day.”
2. Rank passages by TF-IDF similarity, ignoring amounts. The correct price on the wrong item can be a misleading match.
3. Check wording, negation, [quantities](quantities.py) and [schedules](schedule.py) across the policy. If direct rules disagree, report insufficient support and show both citations.
4. For unresolved claims, try up to two relevant passages with a [local inference model](inference.py). A paraphrase normally has to work in both directions. For a choice like “phone or email,” the checker also tries removing the unclaimed option and checks whether the remaining statement still matches.

## Where it works and where it fails

I changed “per day” to “each day” and broke the first version. A [regression test](test_checker.py) now tries seven phrasings with both the right and wrong prices. Another test checks 441 pairs of delivery windows against an independent list of possible days.

The [evaluation](evaluation.jsonl) contains synthetic examples written with Codex. The previous column uses recorded outputs from [the earlier Python version](https://github.com/abdulkader-ti/grounded-or-not/tree/05eb99d1efb31a48fb6306da364090cdeb1cadc1). Each score counts exact verdict matches.

| Cases | Previous | Current rules | Rules + model |
| --- | ---: | ---: | ---: |
| Earlier examples | 62/62 | 62/62 | 62/62 |
| Development | 32/60 | 21/60 | 44/60 |
| Original 48 | 28/48 | 30/48 | 46/48 |
| Follow-up | 21/48 | 17/48 | 36/48 |
| Held out | 17/48 | 16/48 | 18/48 |

I used the first four groups while developing the checker. The last group pairs each of 16 new policies with a supported, a contradicted and an unsupported claim. The checker got all 16 unsupported claims right but only two of the other 32. For example, it wrongly rejected a Tuesday day pass. The opening hours and the visitor restrictions were in different sentences.

With more time I’d test how to combine adjacent rules without transferring a benefit from one plan or customer to another. To inspect every miss, run `python run.py --verify --errors`.

The model is [DeBERTa-v3-xsmall for natural language inference](https://huggingface.co/cross-encoder/nli-deberta-v3-xsmall). The numeric checks draw on [EQUATE](https://aclanthology.org/K19-1033/), and the paired edits follow [CheckList](https://aclanthology.org/2020.acl-main.442/).
