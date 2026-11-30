# consultant-analytics

A small toolkit for independent marketing consultants who work with one client at a time. It does three jobs that come up in almost every engagement, and it does them with stated assumptions rather than confident-sounding numbers:

1. **`diagnose`**: turn a prospect's exports into a client-ready diagnostic. Findings are ranked, and each one carries its evidence (computed from the files), why it matters, and the question to ask the client next.
2. **`scope`**: show what a fixed fee, or a base fee plus a share of incremental revenue, requires of the client's revenue, and how outcome risk is split between you and them.
3. **`test-size`**: work out how many visitors, and how many days, a conversion test needs, so you do not promise a result that cannot be measured in the time available.

It runs locally on files you give it. It makes no network calls and sends nothing anywhere, so client exports stay on your machine (handle them in line with your confidentiality agreements).

> **Status: version 0.1, early.** Tested on seeded, invented data only (30 automated tests here, two key checks confirmed to fail when the code is deliberately broken, plus the 30 in `analytics-core`). It has not been run on a real client's exports. The accounting engine comes from the shared package [analytics-core](https://github.com/Yashyadav1997/analytics-core).

## Try it

Python 3.10 or later. The only dependency is `analytics-core`, which `pip install .` fetches from its git repository (while that repository is private, git needs credentials with access to it).

```bash
pip install .                    # or run in place: PYTHONPATH=src python -m consultant_analytics ...
consultant-analytics demo --out demo-data
consultant-analytics diagnose --orders demo-data/orders.csv --costs demo-data/costs.csv \
    --analytics demo-data/analytics.csv --ledger demo-data/ledger.csv --client "Demo Brand" --by "Your Name" --out diagnostic.md
consultant-analytics scope --revenue 10000000 --margin 0.2 --fee 200000
consultant-analytics scope --revenue 10000000 --margin 0.2 --fee 100000 --performance-share 0.05 --lifts 0,5,10
consultant-analytics test-size --baseline 0.02 --lift 0.10 --visitors-per-day 3000
```

## `diagnose`

Needs `orders.csv` and `costs.csv`; an `analytics.csv` and `ledger.csv` pair (given together) adds the reconciliation findings. Column definitions are in the `d2c-analytics` README. The report has five parts: what was analysed, key numbers, findings, what the analysis cannot tell you, and a note that findings come from fixed rules.

Rules (thresholds are defaults for starting a conversation, not benchmarks): loaded CAC at least 1.5x media-only CAC; acquisition cost not repaid within the observed window; analytics revenue more than 5% from the ledger; reconciliation components large and of opposite sign (errors cancelling); more than 10% of ledger revenue untracked; duplicates or phantom ids above 2% of analytics revenue; purchase-like event names not being counted; a small recent sample; and missing ledger or cost coverage.

On the invented demo it produces seven findings, three of them high severity, for example: loaded CAC is 2.01x the media-only figure; analytics revenue is 19.1% below the ledger; 348 repeat transaction ids add 4.8% to analytics revenue.

## `scope`

For a fixed fee F, the client gains `lift x revenue x margin - F` each month, so the break-even lift is `F / (revenue x margin)`. A base fee B plus a share p of incremental revenue changes the client's margin on each extra rupee to `margin - p`, with break-even lift `B / (revenue x (margin - p))`. The tool refuses a share at or above the client's margin on that revenue, since the client would lose on every extra rupee.

```
Engagement scope (fixed fee)
  Break-even revenue lift for the client: 10.0%

  revenue lift  incremental revenue   client net per month   consultant income
            0%                   0              -200,000            200,000
            5%             500,000              -100,000            200,000
           10%           1,000,000                     0            200,000
           15%           1,500,000               100,000            200,000
```

The rows are scenarios, not forecasts. The tool does not predict what lift an engagement will achieve.

## `test-size`

A two-arm conversion test, 5% significance, 80% power, normal approximation. For a 2% baseline and a 10% relative lift it needs 80,679 visitors per arm, which is about 54 days at 3,000 visitors a day, and a test that long may not fit your engagement. `--exposed-share` accounts for the change reaching only part of the traffic (which dilutes the measurable effect), and `--split` for an uneven split. It assumes randomised visitors and a decision made at the planned sample size, with no peeking.

## What it does not do

- **No attribution and no incrementality.** It cannot say which channel works or what your work achieved.
- **Consistency, not provenance.** It checks whether the files agree with one another and cannot tell whether they are complete or cover the same period and revenue definition.
- **Gross profit only, one currency, monthly granularity.** Costs are matched by calendar month.
- **Findings are rules.** They are prompts for questions, and a clean report does not mean the numbers are right.
- **Not financial or legal advice.** Fee structures have contractual and tax consequences this tool does not consider.
- **The demo is invented**, and its numbers are not benchmarks.

## Provenance

The engine is the shared `analytics-core` package (see `docs/design-notes.md`). The formulas descend from the course repository [Marketing-Analytics](https://github.com/Yashyadav1997/Marketing-Analytics): Modules 1 and 3 (economics and reconciliation) and Module 5 (sample size).

## Development

```bash
PYTHONPATH=src:../analytics-core/src python -m unittest discover -s tests
```

No licence has been chosen yet; until one is added, all rights are reserved.
