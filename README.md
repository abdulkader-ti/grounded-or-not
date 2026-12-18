# Grounded or not?

[Try the checker](https://abdulkader-ti.github.io/grounded-or-not/) · [Read the matching rules](check.js) · [See the tests](check.test.js)

A camera costs $18 a day. A tripod costs $6. If a support reply says the **tripod costs $18**, every word and number appears in the policy. The price is still wrong.

That example shaped the main rule here. Each claim needs a match in **one policy statement**. The checker never borrows a price from another line.

## Run it

With Node.js 20 or newer, run all six examples from the project directory.

```sh
node cli.js
```

Run the tests with `node --test`. There are no dependencies, API keys or install steps.

To check your own text, run `node cli.js policy.txt answer.txt` with two UTF-8 files. It prints JSON. The browser and CLI both call `check(reference, answer)` from [check.js](check.js).

## What comes back

The [mixed example](examples.js) has two sentences and three claims.

| Claim | Verdict | Why |
| --- | --- | --- |
| You can rent a camera for up to three days. | Supported | Line 1 allows up to 3 days. |
| A tripod costs $18 per day | Contradicted | Line 3 says $6 per day. |
| delivery is free. | Unsupported | The policy says nothing about delivery. |

Each result includes the original claim, a verdict, a reason and any relevant policy quotes with line numbers. In the demo, click a line number to select the passage. Try changing the tripod price to `$6.00`.

**Unsupported** means the checker couldn't verify the claim. It also uses this verdict when two policy statements disagree, with both quotes for review.

To flag omissions, start a policy line with `!` and a space, as in `! You must bring photo ID.` The `missing` list contains marked facts that no supported claim covers. Only the caller knows which facts the customer needs.

## How it decides

1. Split on line breaks and sentence boundaries. Split some joined clauses when both have a subject and a recognizable verb. Keep common conditions attached.
2. Compare the wording in order after normalizing case, punctuation, contractions, small numbers and a few permission phrases. Keep units and negation.
3. Check for a direct reversal or a different fixed value in the same statement. A shared opening alone can explain a miss, like an added “with insurance included”, but can't establish support.

## Where it breaks

“Returns are free” and “We cover the cost of returns” mean much the same thing here. This checker misses that paraphrase. It can also approve too much if a condition is on a separate line. Keep a rule and its exceptions together.

With more time, I'd build a small set of paraphrases paired with near misses, like “five days” versus “five business days”. I'd use it to measure how many valid replies a broader matcher recovers and how many wrong ones it lets through.
