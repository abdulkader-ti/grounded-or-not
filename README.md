# Grounded or not?

[Try the checker](https://abdulkader-ti.github.io/grounded-or-not/) · [Matching rules](check.js) · [Quantity comparisons](quantity.js)

Changing “per day” to “each day” broke the first version. It lost the match whether the price was right or wrong.

Now try the **Mixed** example. The camera costs $18 per day and the tripod costs $6. The reply says “Tripods cost $18 each day.” Click **Line 3** to see the evidence, then **Try $18 → $6**. The price verdict changes. The free delivery promise still has no support.

## Run it

With Node.js 20 or newer, run the eight examples from the project directory.

```sh
node cli.js
```

There are no packages to install or API keys to supply. The demo runs entirely in the browser.

To check two UTF-8 files, run `node cli.js policy.txt answer.txt`. It prints the JSON returned by `check(reference, answer)`. Each claim has its original text, verdict, reason, source passages with line numbers and an optional suggested edit.

## What counts as support?

Each claim needs evidence from a single policy statement. The checker splits simple compound sentences, normalizes common wording and checks for negation. For quantities it also compares the subject, unit and possible values.

Try **Overpromise**. The policy says refunds take **3–5 business days**.

| The reply promises | Verdict | Reason |
| --- | --- | --- |
| At most 2 business days | Contradicted | Even day 3 misses the deadline. |
| At most 4 business days | Unsupported | Day 5 is a counterexample. |
| At most 5 business days | Supported | Every possible refund day fits. |

A permission works differently. If you can borrow up to three books, borrowing two is allowed. If a repair takes up to three days, a two-day turnaround isn't guaranteed.

Two more checks use the same comparison in different ways.

- **Suggested edits.** When a claim contains one numeral, try numbers from its cited rule. Offer an edit only if the revised claim passes a fresh check against the whole policy.
- **Missing facts.** Start a policy line with `!` and a space to require it. Check coverage in reverse. “Within six days” can be true while still leaving out a required five-day guarantee.

## How I checked it

`node --test` runs the examples and regression tests. One test rewrites a rate seven ways, then swaps in the wrong price for each. Another checks all 441 pairs of windows on a six-day calendar by counting days independently of the interval code.

`node evaluate.js` prints every miss on [30 additional synthetic cases](evaluate.js). The [first version](https://github.com/abdulkader-ti/grounded-or-not/tree/c1be9ba) matched 13 labels. The revised version matched 29. Codex generated these cases separately from the development examples. They cover specific English constructions, so the score says little about performance on real support tickets.

The miss is useful. “All studio bookings are final and cannot be refunded” contradicts “Studio bookings are refundable.” The checker flags it as unsupported because it misses the paraphrase. It can also lose a condition written on a separate line. I'd next test how often exceptions get separated from their rules in longer policies.

The quantity representation borrows an idea from [EQUATE](https://aclanthology.org/K19-1033/). The paired edits follow the behavioral testing approach in [CheckList](https://aclanthology.org/2020.acl-main.442/).
