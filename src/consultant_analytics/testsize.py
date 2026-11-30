"""How big must a conversion test be, and can it be measured inside the time available?

Two-arm test on a rate, two-sided z-test, normal approximation (the formula in Module 5 of the course
repository). It is a planning aid for deciding whether a promised effect can be measured at all.
"""

from __future__ import annotations

from math import ceil
from statistics import NormalDist

from analytics_core.schema import DataError

_N = NormalDist()


def n_per_arm(baseline: float, rel_lift: float, alpha: float = 0.05, power: float = 0.80) -> int:
    if not 0 < baseline < 1:
        raise DataError("baseline conversion rate must be between 0 and 1")
    if rel_lift <= 0:
        raise DataError("relative lift must be positive")
    p1 = baseline * (1 + rel_lift)
    if p1 >= 1:
        raise DataError("baseline x (1 + lift) must stay below 1")
    za, zb = _N.inv_cdf(1 - alpha / 2), _N.inv_cdf(power)
    var = baseline * (1 - baseline) + p1 * (1 - p1)
    return ceil((za + zb) ** 2 * var / (p1 - baseline) ** 2)


def min_detectable_lift(baseline: float, n: int, alpha=0.05, power=0.80) -> float:
    lo, hi = 1e-6, min(5.0, (1 - 1e-9) / baseline - 1)
    if n_per_arm(baseline, hi, alpha, power) > n:
        return float("inf")
    for _ in range(80):
        mid = (lo + hi) / 2
        if n_per_arm(baseline, mid, alpha, power) > n:
            lo = mid
        else:
            hi = mid
    return hi


def plan(baseline, rel_lift, daily_visitors=None, exposed_share=1.0, split=0.5):
    """Returns dict. `exposed_share` is the share of visitors the change actually reaches; unreached visitors
    dilute the measurable effect, so the effective lift is exposed_share * rel_lift. `split` is the share of
    traffic in the smaller arm (0.5 is an even split)."""
    if not 0 < exposed_share <= 1 or not 0 < split <= 0.5:
        raise DataError("exposed_share must be in (0, 1] and split in (0, 0.5]")
    eff = rel_lift * exposed_share
    n = n_per_arm(baseline, eff)
    out = dict(baseline=baseline, rel_lift=rel_lift, effective_lift=eff, n_per_arm=n)
    if daily_visitors:
        total = ceil(n / split) if split < 0.5 else 2 * n         # smaller arm must still reach n
        out.update(total_visitors=total, days=ceil(total / daily_visitors), daily_visitors=daily_visitors,
                   detectable_in_30_days=min_detectable_lift(baseline, int(30 * daily_visitors * split)) / exposed_share)
    return out


def render_plan(p) -> str:
    lines = ["Test size (two arms, 5% significance, 80% power)", "",
             f"  Baseline conversion rate      {p['baseline']:.2%}",
             f"  Lift to detect (relative)     {p['rel_lift']:.1%}" + (f"  (diluted to {p['effective_lift']:.1%} because only part of the traffic is reached)" if p['effective_lift'] != p['rel_lift'] else ""),
             f"  Visitors needed per arm       {p['n_per_arm']:,}"]
    if "days" in p:
        lines += [f"  Total visitors needed         {p['total_visitors']:,}",
                  f"  At {p['daily_visitors']:,.0f} visitors a day       about {p['days']} days",
                  f"  Smallest lift detectable in 30 days at this traffic: {p['detectable_in_30_days']:.1%} (relative, among those reached)"
                  if p["detectable_in_30_days"] != float("inf") else "  In 30 days this traffic cannot detect any lift below the model's range."]
        if p["days"] > 60:
            lines.append(f"  This needs about {p['days']} days. If that exceeds the engagement window, promise a bolder change, a bigger audience, or a decision made without this test.")
    lines += ["", "  Assumes visitors are randomised, conversions are counted once per visitor, and the decision is made at the planned sample size (no peeking)."]
    return "\n".join(lines)
