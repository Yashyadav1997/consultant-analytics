"""A client-ready diagnostic from a prospect's exports.

Each finding carries its evidence (numbers computed from the files), why it matters, and the question to ask
the client next. Findings are rules with stated thresholds, not benchmarks: they are prompts for a
conversation, ordered by how much a mistake would cost.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from analytics_core.economics import cohort_curves, monthly_economics, pooled_payback
from analytics_core.reconcile import reconcile

LOADED_VS_PLATFORM = 1.5      # flag when loaded CAC is at least this multiple of media-only CAC
RECON_GAP = 0.05
UNTRACKED_SHARE = 0.10
SMALL_SHARE = 0.02
MIN_NEW = 30


@dataclass
class Finding:
    severity: str            # high, medium, info
    key: str
    title: str
    evidence: str
    why: str
    ask: str


ORDER = {"high": 0, "medium": 1, "info": 2}


def _money(x, cur):
    return f"{cur}{x:,.0f}"


def diagnose(orders, costs, analytics=None, ledger=None, currency="") -> dict:
    cur = currency
    rows3 = monthly_economics(orders, costs, window=3)
    rows1 = monthly_economics(orders, costs, window=1)
    findings: list[Finding] = []
    facts: dict = {}
    dates = [o["order_date"] for o in orders]
    facts["period"] = (min(dates).isoformat(), max(dates).isoformat())
    facts["orders"] = len(orders)
    facts["customers"] = len({o["customer_id"] for o in orders})

    with_cac = [r for r in rows3 if r.loaded_cac is not None and r.platform_cac]
    if with_cac:
        last = with_cac[-1]
        facts.update(month=last.month, loaded_cac=last.loaded_cac, platform_cac=last.platform_cac,
                     gross_margin=last.gross_margin, break_even_roas=last.break_even_roas, new_customers=last.new_customers)
        ratio = last.loaded_cac / last.platform_cac
        if ratio >= LOADED_VS_PLATFORM:
            findings.append(Finding("high", "cac_understated", "Loaded CAC is far above the media-only figure",
                f"Loaded CAC is {_money(last.loaded_cac, cur)} against {_money(last.platform_cac, cur)} on media spend alone ({ratio:.2f}x), for the 3 months ending {last.month}.",
                "If scaling decisions are judged against the media-only figure, they leave out agency, creative, tools and team time.",
                "Which CAC does the team report and act on, which costs does it exclude, and who owns each of them?"))
        if last.break_even_roas:
            findings.append(Finding("info", "break_even", "Break-even ROAS is a floor, and it is worth knowing which target is in use",
                f"Gross margin is {last.gross_margin:.1%}, so first-order break-even ROAS is {last.break_even_roas:.2f}x, before any cost other than goods.",
                "A campaign target set without reference to margin can be profitable on the platform and loss-making in the business.",
                "What ROAS target do you set for campaigns, and how was it chosen?"))
        if last.new_customers < MIN_NEW:
            findings.append(Finding("info", "small_sample", "The most recent CAC rests on few customers",
                f"Only {last.new_customers} new customers fall in that 3-month window.", "A CAC from so few customers moves a lot by chance.",
                "Is there a longer window or a similar period I can use to check this?"))
    else:
        findings.append(Finding("medium", "no_cac", "No month has both costs and new customers, so CAC could not be computed",
            "Either costs.csv has no rows for the months with new customers, or the orders file has no delivered first orders there.",
            "Without CAC the rest of the unit-economics picture cannot be checked.", "Can you send monthly costs covering the same months as the orders?"))

    cohorts = cohort_curves(orders)
    ages, curve, cac, pb = pooled_payback(cohorts, {r.month: r.loaded_cac for r in rows1})
    if cac is not None and curve:
        facts.update(weighted_cac=cac, payback=pb, window=ages[-1])
        if pb is None:
            findings.append(Finding("high", "payback", "Gross profit has not repaid the acquisition cost inside the observed window",
                f"Pooled cumulative gross profit per customer reaches {_money(curve[-1], cur)} after {ages[-1]} months, against a weighted loaded CAC of {_money(cac, cur)}.",
                "Unless repeat purchasing is much stronger later, each customer acquired is a net cash outflow, and growth consumes cash.",
                "What does the repeat-purchase pattern look like beyond this window, and how is the business funded while customers repay?"))

    if analytics is not None and ledger is not None:
        wf = reconcile(analytics, ledger)
        facts.update(ledger_total=wf.ledger_total, analytics_total=wf.analytics_total, net_gap=wf.net_gap / wf.ledger_total)
        if abs(wf.net_gap) / wf.ledger_total > RECON_GAP:
            findings.append(Finding("high", "recon_gap", "The analytics revenue figure does not match finance's",
                f"Analytics shows {_money(wf.analytics_total, cur)} against a ledger of {_money(wf.ledger_total, cur)} ({wf.net_gap / wf.ledger_total:+.1%}).",
                "Any CAC, ROAS or conversion rate built on analytics revenue inherits this gap.", "Which of the two figures does the team treat as the truth, and why?"))
        if wf.offsetting:
            comp = sum(abs(v) for _, v in wf.components)
            findings.append(Finding("high", "offsetting", "Errors in the tracking are cancelling each other out",
                f"The reconciliation components total {_money(comp, cur)} in absolute size against a net gap of {_money(abs(wf.net_gap), cur)}.",
                "A small net difference here is not evidence of good data; a fix to one problem would make the totals look worse.", "Has anyone itemised the difference between analytics and the ledger?"))
        if wf.untracked_total / wf.ledger_total > UNTRACKED_SHARE:
            findings.append(Finding("medium", "untracked", "A meaningful share of real orders never appears in analytics",
                f"{wf.untracked_n:,} ledger orders worth {_money(wf.untracked_total, cur)} ({wf.untracked_total / wf.ledger_total:.1%} of ledger revenue) have no matching analytics purchase.",
                "Consent, blockers, tag failures and unrecognised event names all produce this; it understates conversions and distorts ROAS.",
                "What are the consent rate, any ad-blocker estimate, and is server-side tracking in place?"))
        if wf.analytics_total and wf.duplicate_total / wf.analytics_total > SMALL_SHARE:
            findings.append(Finding("medium", "duplicates", "Purchases are being counted more than once",
                f"{wf.duplicate_n:,} repeat copies of a transaction id add {_money(wf.duplicate_total, cur)} ({wf.duplicate_total / wf.analytics_total:.1%} of analytics revenue).",
                "Inflates revenue, conversion rate and ROAS.", "Does the order-confirmation page fire the purchase event on refresh, or do two tags fire it?"))
        if wf.analytics_total and wf.phantom_total / wf.analytics_total > SMALL_SHARE:
            findings.append(Finding("medium", "phantom", "Analytics records purchases the ledger does not",
                f"{wf.phantom_n:,} analytics transaction ids worth {_money(wf.phantom_total, cur)} are absent from the ledger.",
                "A common cause is a purchase event firing on orders later cancelled or returned.", "Is the event sent at checkout or after payment and fulfilment?"))
        if wf.variant_rows:
            names = ", ".join(sorted(wf.variant_rows))
            findings.append(Finding("medium", "event_names", "Event names that look like purchases are not being counted",
                f"Event name(s) {names} appear in the export but are not the standard purchase event.", "Dashboards filtering on the standard name silently drop these.",
                "Why do these names exist, and which reports depend on them?"))
    else:
        findings.append(Finding("medium", "no_ledger", "The analytics numbers could not be checked against finance",
            "No analytics export and ledger pair was supplied.", "Every revenue-based metric in the client's reporting is unverified until it is reconciled with the ledger.",
            "Can finance export order-level net revenue for the same period?"))
    findings.sort(key=lambda f: (ORDER[f.severity], f.key))
    return dict(findings=findings, facts=facts)


def render(result, client="the client", by="", currency="") -> str:
    f, facts = result["findings"], result["facts"]
    cur = currency
    out = [f"# Diagnostic: {client}", "", f"Prepared {date.today().isoformat()}" + (f" by {by}" if by else "") + ".", "",
           "## What was analysed", "",
           f"- Orders {facts['period'][0]} to {facts['period'][1]}: {facts['orders']:,} orders, {facts['customers']:,} customers",
           "- Files supplied: orders and costs" + ("; analytics export and ledger" if "ledger_total" in facts else "; no analytics/ledger pair"), "",
           "## Key numbers", ""]
    if "loaded_cac" in facts:
        out += [f"- Loaded CAC, 3 months to {facts['month']}: {_money(facts['loaded_cac'], cur)} (media only: {_money(facts['platform_cac'], cur)})",
                f"- Gross margin {facts['gross_margin']:.1%}; first-order break-even ROAS {facts['break_even_roas']:.2f}x"]
    if "weighted_cac" in facts:
        out.append("- Payback: " + (f"{facts['payback']:.1f} months" if facts["payback"] is not None else f"not repaid within {facts['window']} months") + f" (weighted loaded CAC {_money(facts['weighted_cac'], cur)})")
    if "ledger_total" in facts:
        out.append(f"- Analytics vs ledger revenue: {facts['net_gap']:+.1%}")
    out += ["", "## Findings", ""]
    if not f:
        out.append("No rule-based finding was triggered. That does not mean the numbers are right; it means none of the checks here fired.")
    for i, x in enumerate(f, 1):
        out += [f"### {i}. {x.title}  ({x.severity})", "", f"**Evidence.** {x.evidence}", "", f"**Why it matters.** {x.why}", "", f"**Ask the client.** {x.ask}", ""]
    out += ["## What this analysis cannot tell you", "",
            "- Which channel or campaign is working. It does no attribution and measures no incrementality.",
            "- Whether the exports are complete or cover the same period and revenue definition; it checks consistency, not provenance.",
            "- What an engagement would achieve. Any lift target needs an agreed baseline and a test able to detect it.",
            "- Anything about costs and customers outside the files supplied.", "",
            "Findings come from fixed rules with stated thresholds. They are prompts for a conversation, not a verdict.", ""]
    return "\n".join(out)
