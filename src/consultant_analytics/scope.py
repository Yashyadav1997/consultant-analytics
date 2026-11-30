"""Scoping and pricing an engagement from the client's side of the table.

Fixed fee F: the client gains L * R * m - F per month if the engagement lifts revenue by a fraction L
on monthly revenue R at incremental contribution margin m. Break-even lift is F / (R * m).

Hybrid fee (base B plus a share p of the incremental revenue): the client gains L * R * (m - p) - B and
the consultant earns B + p * L * R. Break-even lift is B / (R * (m - p)), which exists only if p < m:
a consultant who takes a share of incremental *revenue* larger than the client's margin on it leaves the
client worse off on every extra rupee.

Nothing here predicts what lift an engagement will achieve. It shows what each fee structure requires and
how risk is shared between the two sides.
"""

from __future__ import annotations

from dataclasses import dataclass

from analytics_core.schema import DataError

DEFAULT_LIFTS = (0.0, 0.02, 0.05, 0.10, 0.15)


@dataclass
class ScopeRow:
    lift: float
    incremental_revenue: float
    client_net: float
    consultant_income: float


@dataclass
class Scope:
    monthly_revenue: float
    margin: float
    base_fee: float
    performance_share: float
    break_even_lift: float
    rows: list
    notes: list


def scope(monthly_revenue, margin, base_fee, performance_share=0.0, lifts=DEFAULT_LIFTS) -> Scope:
    if monthly_revenue <= 0:
        raise DataError("monthly revenue must be positive")
    if not 0 < margin <= 1:
        raise DataError("margin must be in (0, 1]")
    if base_fee < 0:
        raise DataError("base fee must not be negative")
    if not 0 <= performance_share < 1:
        raise DataError("performance share must be in [0, 1)")
    if performance_share >= margin:
        raise DataError(f"a performance share of {performance_share:.0%} of incremental revenue is not below the {margin:.0%} margin on it, "
                        "so the client loses on every extra rupee; lower the share or measure the share against incremental profit instead")
    if base_fee == 0 and performance_share == 0:
        raise DataError("both the base fee and the performance share are zero")
    be = base_fee / (monthly_revenue * (margin - performance_share))
    rows = []
    for L in lifts:
        inc = L * monthly_revenue
        rows.append(ScopeRow(L, inc, inc * (margin - performance_share) - base_fee, base_fee + performance_share * inc))
    notes = []
    if base_fee > 0 and be > 0.15:
        notes.append(f"Break-even needs a {be:.1%} revenue lift. That is a large requirement; consider narrowing scope or lowering the base fee.")
    if performance_share > 0:
        notes.append("A performance component needs the measurement agreed before the work starts: the baseline, the window, who computes it, and a design "
                     "(holdout or geo split) able to detect an effect of the size at stake. See `test-size`.")
        notes.append(f"With zero lift the consultant earns only the base fee ({base_fee:,.0f}); anything above that depends on results the consultant can influence but not control.")
    if performance_share == 0:
        notes.append("A fixed fee puts all outcome risk on the client. It is simple and avoids measurement disputes.")
    return Scope(monthly_revenue, margin, base_fee, performance_share, be, rows, notes)


def render_scope(s: Scope, currency="") -> str:
    kind = "fixed fee" if s.performance_share == 0 else f"base fee plus {s.performance_share:.0%} of incremental revenue"
    lines = [f"Engagement scope ({kind})", "",
             f"  Client monthly revenue            {currency}{s.monthly_revenue:,.0f}",
             f"  Incremental contribution margin   {s.margin:.1%}",
             f"  Base fee per month                {currency}{s.base_fee:,.0f}",
             f"  Performance share                 {s.performance_share:.1%} of incremental revenue", "",
             f"  Break-even revenue lift for the client: {s.break_even_lift:.1%}", "",
             f"  {'revenue lift':>12s} {'incremental revenue':>20s} {'client net per month':>22s} {'consultant income':>19s}"]
    for r in s.rows:
        lines.append(f"  {r.lift:12.0%} {currency}{r.incremental_revenue:>19,.0f} {currency}{r.client_net:>21,.0f} {currency}{r.consultant_income:>18,.0f}")
    lines += ["", "Notes"] + [f"  - {n}" for n in s.notes]
    lines.append("  - These rows are scenarios, not forecasts. They say what each outcome would mean, not how likely it is.")
    return "\n".join(lines)
