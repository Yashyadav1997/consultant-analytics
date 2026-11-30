# Design notes

## Decided

- **Audience:** an independent consultant working on one client at a time. That removes the multi-client isolation problem that shaped `agency-analytics`, and puts the weight on *deliverables* and on *not over-promising*.
- **Three commands, each answering a question a consultant is asked:** what is wrong with this prospect's numbers (`diagnose`), can they afford my fee and who carries the risk (`scope`), and can this test be measured in the time we have (`test-size`).
- **Every finding is shaped as evidence, consequence, and a question.** A consultant's value in a first meeting is the question they ask next, so the report is built to produce questions.
- **Refuse bad structures.** A performance share at or above the client's margin on incremental revenue is rejected outright, since it leaves the client worse off on each extra rupee.
- **Say what is not known.** Reports include a "what this cannot tell you" section, and the fee scenarios are labelled as scenarios.
- **No dependencies, local only.** Client exports never leave the machine.

## Shared code

`src/consultant_analytics/core/` is copied from `d2c-analytics` at commit 6d79202, which includes the fix for months with no cost rows reporting a CAC of zero. Three products now carry copies of the same core (d2c-analytics, agency-analytics, consultant-analytics). That is the point at which extracting a shared package is justified, since there are now three real consumers of the same functions. It has not been done here; it would be a change across all three repositories and should be agreed first.

## Not decided (these belong to the product owner)

- Pricing, licence, and whether any of it is open-source.
- Whether a hosted or no-install version (for consultants who will not use a command line) is worth building, and with what data protection.
- Whether to add a branded deliverable format (slides or PDF) on top of the Markdown report.

## Known gaps

- Never run on a real client's files.
- The diagnostic rules are mine, with defaults that have not been calibrated on real engagements.
- `scope` models revenue lift only, not cost savings or time-limited effects.
- Windows and macOS were not tested.
