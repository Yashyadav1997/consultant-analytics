"""Command line: consultant-analytics {demo,diagnose,scope,test-size}."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from analytics_core import demo as core_demo
from analytics_core.economics import COST_CATEGORIES, validate_orders
from analytics_core.reconcile import load_analytics, load_ledger
from analytics_core.schema import DataError, parse_date, parse_money, parse_month, read_table, require_unique
from .diagnose import diagnose, render
from .scope import DEFAULT_LIFTS, render_scope, scope
from .testsize import plan, render_plan


def load_orders(path):
    rows = read_table(path, required={"order_id": str.strip, "customer_id": str.strip, "order_date": parse_date, "gross_value": parse_money,
                                      "discount": parse_money, "cogs": parse_money, "status": lambda s: s.strip().lower()})
    require_unique(rows, "order_id", "orders")
    validate_orders(rows)
    return rows


def load_costs(path):
    rows = read_table(path, required={"month": parse_month, "category": lambda s: s.strip().lower(), "amount": parse_money})
    for r in rows:
        if r["category"] not in COST_CATEGORIES:
            r["category"] = "other"
    return rows


def cmd_demo(a):
    core_demo.generate(a.out, seed=a.seed)
    print(f"Wrote invented sample files to {a.out}.")
    print(f"Try: consultant-analytics diagnose --orders {a.out}/orders.csv --costs {a.out}/costs.csv --analytics {a.out}/analytics.csv --ledger {a.out}/ledger.csv --client 'Demo Brand'")
    return 0


def cmd_diagnose(a):
    if bool(a.analytics) != bool(a.ledger):
        raise DataError("--analytics and --ledger must be given together")
    res = diagnose(load_orders(a.orders), load_costs(a.costs), load_analytics(a.analytics) if a.analytics else None,
                   load_ledger(a.ledger) if a.ledger else None, currency=a.currency)
    text = render(res, client=a.client, by=a.by, currency=a.currency)
    if a.out:
        Path(a.out).write_text(text)
        print(f"Wrote {a.out} ({len(res['findings'])} findings)")
    else:
        print(text)
    return 0


def cmd_scope(a):
    lifts = tuple(float(x) / 100 for x in a.lifts.split(",")) if a.lifts else DEFAULT_LIFTS
    print(render_scope(scope(a.revenue, a.margin, a.fee, a.performance_share, lifts), currency=a.currency))
    return 0


def cmd_test_size(a):
    print(render_plan(plan(a.baseline, a.lift, a.visitors_per_day, a.exposed_share, a.split)))
    return 0


def build_parser():
    p = argparse.ArgumentParser(prog="consultant-analytics", description="Diagnose, scope and size tests for client work. Runs locally; nothing is uploaded.")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="command", required=True)
    d = sub.add_parser("demo", help="write invented sample files")
    d.add_argument("--out", default="demo-data"); d.add_argument("--seed", type=int, default=42); d.set_defaults(func=cmd_demo)
    g = sub.add_parser("diagnose", help="a client-ready diagnostic from a prospect's exports")
    g.add_argument("--orders", required=True); g.add_argument("--costs", required=True)
    g.add_argument("--analytics"); g.add_argument("--ledger")
    g.add_argument("--client", default="the client"); g.add_argument("--by", default=""); g.add_argument("--currency", default="")
    g.add_argument("--out"); g.set_defaults(func=cmd_diagnose)
    s = sub.add_parser("scope", help="what a fixed or base-plus-performance fee requires of the client's revenue")
    s.add_argument("--revenue", type=float, required=True, help="client's monthly revenue")
    s.add_argument("--margin", type=float, required=True, help="incremental contribution margin, 0-1")
    s.add_argument("--fee", type=float, required=True, help="monthly fixed or base fee")
    s.add_argument("--performance-share", type=float, default=0.0, help="share of incremental revenue, 0-1")
    s.add_argument("--lifts", help="comma-separated revenue lifts in percent, e.g. 0,2,5,10")
    s.add_argument("--currency", default=""); s.set_defaults(func=cmd_scope)
    t = sub.add_parser("test-size", help="visitors and days needed to detect a conversion lift")
    t.add_argument("--baseline", type=float, required=True, help="baseline conversion rate, e.g. 0.02")
    t.add_argument("--lift", type=float, required=True, help="relative lift to detect, e.g. 0.10")
    t.add_argument("--visitors-per-day", type=float); t.add_argument("--exposed-share", type=float, default=1.0)
    t.add_argument("--split", type=float, default=0.5); t.set_defaults(func=cmd_test_size)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except DataError as exc:
        print(f"Input problem:\n{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
