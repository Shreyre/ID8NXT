# ID8NXT: claim checker

Give it a policy document and an AI answer. It splits the answer into claims and says, for each one,
whether the policy backs it up, with the policy sentence and the reason so a person can check.

**Try it in your browser:** https://shreyre.github.io/ID8NXT/ (`index.html`, which runs this same `checker.py` using
[Pyodide](https://pyodide.org))

## Run it

Needs Python 3 (tested on 3.13). Nothing to install.

```
python checker.py                            # run the example cases
python checker.py reference.txt answer.txt   # check your own files
python -m unittest                           # run the tests
```

From code: `check(reference, answer)` returns a list of `{claim, verdict, evidence, reason}`.

## Verdicts

Examples use the policy line "Unopened items can be returned within 30 days."

| Verdict | Meaning | Example answer |
|---|---|---|
| `supported` | every word and number is in one policy sentence | "You can return unopened items within 30 days." |
| `partial` | mostly there, but something was added or a condition was dropped | "You can return items within 30 days." |
| `contradicted` | same subject, but a different number or the opposite yes/no | "Unopened items can be returned within 60 days." |
| `unsupported` | no policy sentence covers it (invented or off topic) | "Members get a birthday discount." |

## How it works

1. Split the answer and the policy into sentences.
2. Reduce each to its meaningful words, its numbers with units, and whether it is negative.
3. Find the policy sentence that shares the most words with the claim.
4. Compare numbers, yes/no, conditions ("only", "unopened", "business" days) and who acts ("we" or "the customer").

It is strict on purpose. Wrongly saying "supported" lets a bad answer reach a customer, while wrongly saying
"partial" only costs someone a quick look.

The examples are in `cases.json`: the three required ones, plus contradiction, off topic, and a mixed answer.

## How I checked it

The example cases passed straight away, which proved little because they were written alongside the code.
So I wrote three more policies (68 claims), deciding the right verdict for each before running it. They found real bugs:

- "We pay for return shipping" was `supported` when the policy says *customers* pay.
- "Parking costs $12 per night", copied word for word, was `contradicted` because the same policy sentence
  went on to say "and cannot be reserved".

Both are fixed and have tests. The final version agrees with my verdict on 52 of the 68. None of the 16 misses is a
false `supported`; 15 are too cautious or too vague, and one is a false `contradicted`. The first two policies shaped
the fixes, so the third is the fairest score: 17 of 22.

## Where it gets it wrong

It compares words, not meaning. `test_known_mistakes` pins an example of each of these:

- **Swapped roles or numbers pass.** "Buyers refund sellers" is `supported` by "Sellers refund buyers". This is the
  most serious gap, because it is a confident wrong answer.
- **Paraphrases fail.** "You get your money back if the box is sealed" is `unsupported`.
- **Numbers must match exactly.** "Within 20 days" is `contradicted` by a 30-day window, though it is true.

It also reads each sentence alone, so "It does not cover water damage" loses what "it" is, and it only knows the
conditions in a short word list. It does not report facts the answer left out.

## What I'd change

I'd keep the number and condition checks, and replace the word matching with a small local entailment model (one trained
to judge whether one sentence follows from another). That targets both swapped roles and paraphrases. Before that I'd
collect real assistant answers labelled by the support team, so I could measure whether it actually helped.

## How it was built

With AI tools. Codex read the brief and proposed a plan. I pushed back on it, mainly because it counted "customers can
return items within 30 days" as supported when the policy says *unopened* items. Codex's sandbox could not write files
on this Windows machine, so the code was written with Claude Code from the revised plan.
