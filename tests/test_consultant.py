import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from consultant_analytics import cli, diagnose as D, scope as SC, testsize as T  # noqa: E402
from consultant_analytics.core import demo as core_demo, economics as E  # noqa: E402
from consultant_analytics.core.reconcile import load_analytics, load_ledger  # noqa: E402
from consultant_analytics.core.schema import DataError  # noqa: E402


class Scope(unittest.TestCase):
    def test_fixed_fee_matches_course_example(self):
        s = SC.scope(10_000_000, 0.20, 200_000)
        self.assertAlmostEqual(s.break_even_lift, 0.10)
        by = {round(r.lift, 2): r for r in s.rows}
        self.assertAlmostEqual(by[0.0].client_net, -200_000)
        self.assertAlmostEqual(by[0.10].client_net, 0.0)
        self.assertAlmostEqual(by[0.15].client_net, 100_000)
        self.assertTrue(all(r.consultant_income == 200_000 for r in s.rows))

    def test_hybrid(self):
        s = SC.scope(10_000_000, 0.20, 100_000, 0.05)
        self.assertAlmostEqual(s.break_even_lift, 100_000 / (10_000_000 * 0.15))
        by = {round(r.lift, 2): r for r in s.rows}
        self.assertAlmostEqual(by[0.10].client_net, 1_000_000 * 0.15 - 100_000)
        self.assertAlmostEqual(by[0.10].consultant_income, 100_000 + 0.05 * 1_000_000)
        self.assertAlmostEqual(by[0.0].consultant_income, 100_000)

    def test_client_net_plus_consultant_income_equals_incremental_margin(self):
        s = SC.scope(8_000_000, 0.25, 50_000, 0.10, lifts=(0.03, 0.08))
        for r in s.rows:
            self.assertAlmostEqual(r.client_net + r.consultant_income, r.incremental_revenue * 0.25)

    def test_share_at_or_above_margin_refused(self):
        with self.assertRaises(DataError):
            SC.scope(10_000_000, 0.20, 100_000, 0.20)

    def test_bad_inputs(self):
        for args in ((0, 0.2, 1), (1e6, 0, 1), (1e6, 1.5, 1), (1e6, 0.2, -1), (1e6, 0.2, 0, 0), (1e6, 0.2, 1, 1.0)):
            with self.assertRaises(DataError, msg=str(args)):
                SC.scope(*args)

    def test_large_requirement_noted(self):
        notes = " ".join(SC.scope(1_000_000, 0.20, 100_000).notes)
        self.assertIn("large requirement", notes)

    def test_performance_note_mentions_measurement(self):
        self.assertIn("measurement agreed", " ".join(SC.scope(10_000_000, 0.2, 1, 0.05).notes))


class TestSize(unittest.TestCase):
    def test_matches_course_figure(self):
        self.assertAlmostEqual(T.n_per_arm(0.02, 0.10), 80_679, delta=800)

    def test_halving_the_lift_roughly_quadruples_the_sample(self):
        self.assertTrue(3.6 < T.n_per_arm(0.02, 0.05) / T.n_per_arm(0.02, 0.10) < 4.4)

    def test_inverse(self):
        n = T.n_per_arm(0.02, 0.15)
        self.assertAlmostEqual(T.min_detectable_lift(0.02, n), 0.15, places=3)

    def test_days(self):
        p = T.plan(0.02, 0.10, daily_visitors=3000)
        self.assertEqual(p["days"], -(-2 * p["n_per_arm"] // 3000))

    def test_dilution_raises_requirement(self):
        full = T.plan(0.06, 0.20)["n_per_arm"]
        diluted = T.plan(0.06, 0.20, exposed_share=0.3)["n_per_arm"]
        self.assertGreater(diluted, 8 * full)

    def test_unequal_split_needs_more_total_traffic(self):
        even = T.plan(0.02, 0.10, daily_visitors=1000, split=0.5)["total_visitors"]
        lopsided = T.plan(0.02, 0.10, daily_visitors=1000, split=0.1)["total_visitors"]
        self.assertGreater(lopsided, even)

    def test_bad_inputs(self):
        for args in ((0, 0.1), (1.0, 0.1), (0.02, 0), (0.6, 1.0)):
            with self.assertRaises(DataError, msg=str(args)):
                T.n_per_arm(*args)

    def test_long_test_warned(self):
        self.assertIn("exceeds the engagement window", T.render_plan(T.plan(0.002, 0.10, daily_visitors=1000)))


class Diagnose(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.d = Path(cls.tmp.name)
        core_demo.generate(cls.d, seed=42)
        cls.orders, cls.costs = cli.load_orders(cls.d / "orders.csv"), cli.load_costs(cls.d / "costs.csv")
        cls.analytics, cls.ledger = load_analytics(cls.d / "analytics.csv"), load_ledger(cls.d / "ledger.csv")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def keys(self, res):
        return [f.key for f in res["findings"]]

    def test_full_demo_triggers_expected_findings(self):
        res = D.diagnose(self.orders, self.costs, self.analytics, self.ledger)
        for k in ("cac_understated", "payback", "recon_gap", "duplicates", "event_names", "untracked", "break_even"):
            self.assertIn(k, self.keys(res), k)

    def test_findings_sorted_by_severity(self):
        order = [D.ORDER[f.severity] for f in D.diagnose(self.orders, self.costs, self.analytics, self.ledger)["findings"]]
        self.assertEqual(order, sorted(order))

    def test_every_finding_has_evidence_why_and_a_question(self):
        for f in D.diagnose(self.orders, self.costs, self.analytics, self.ledger)["findings"]:
            self.assertTrue(f.evidence and f.why and f.ask.endswith("?"), f.key)

    def test_without_ledger_says_so_and_skips_reconciliation_findings(self):
        res = D.diagnose(self.orders, self.costs)
        self.assertIn("no_ledger", self.keys(res))
        self.assertNotIn("recon_gap", self.keys(res))

    def test_evidence_numbers_come_from_the_data(self):
        res = D.diagnose(self.orders, self.costs, self.analytics, self.ledger)
        led = sum(r["net_revenue"] for r in self.ledger)
        text = D.render(res, client="X")
        self.assertIn(f"{led:,.0f}", text)

    def test_render_has_limits_section_and_no_causal_claims(self):
        text = D.render(D.diagnose(self.orders, self.costs, self.analytics, self.ledger), client="Acme", by="Me")
        self.assertIn("What this analysis cannot tell you", text)
        self.assertIn("Prepared", text)
        self.assertIn("by Me", text)
        self.assertNotIn("caused", text)

    def test_clean_books_trigger_no_reconciliation_findings(self):
        led = [{"order_id": o["order_id"], "net_revenue": o["gross_value"] - o["discount"]} for o in self.orders if o["status"] == "delivered"]
        ana = [{"transaction_id": r["order_id"], "value": (r["net_revenue"], False), "event_name": "purchase"} for r in led]
        res = D.diagnose(self.orders, self.costs, ana, led)
        for k in ("recon_gap", "offsetting", "untracked", "duplicates", "phantom", "event_names", "no_ledger"):
            self.assertNotIn(k, self.keys(res), k)

    def test_no_costs_for_months_gives_no_cac_finding_not_zero(self):
        res = D.diagnose(self.orders, [dict(month="2020-01", category="media", amount=1.0)])
        self.assertIn("no_cac", self.keys(res))
        self.assertNotIn("cac_understated", self.keys(res))

    def test_small_sample_flagged(self):
        orders = [dict(order_id=f"o{i}", customer_id=f"c{i}", order_date=date(2026, 3, 1 + i), gross_value=1000.0, discount=0.0, cogs=400.0, status="delivered") for i in range(5)]
        orders.append(dict(order_id="late", customer_id="c0", order_date=date(2026, 5, 20), gross_value=1000.0, discount=0.0, cogs=400.0, status="delivered"))
        costs = [dict(month="2026-03", category="media", amount=1000.0), dict(month="2026-03", category="agency", amount=2000.0)]
        self.assertIn("small_sample", self.keys(D.diagnose(orders, costs)))


class Cli(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.d = Path(cls.tmp.name)
        core_demo.generate(cls.d, seed=1, months=6, new_per_month=200)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_diagnose_to_file(self):
        target = self.d / "r.md"
        code, out, _ = self.run_cli("diagnose", "--orders", str(self.d / "orders.csv"), "--costs", str(self.d / "costs.csv"),
                                    "--analytics", str(self.d / "analytics.csv"), "--ledger", str(self.d / "ledger.csv"), "--client", "Acme", "--out", str(target))
        self.assertEqual(code, 0)
        self.assertIn("# Diagnostic: Acme", target.read_text())

    def test_analytics_without_ledger_is_an_input_error(self):
        code, _, err = self.run_cli("diagnose", "--orders", str(self.d / "orders.csv"), "--costs", str(self.d / "costs.csv"), "--analytics", str(self.d / "analytics.csv"))
        self.assertEqual(code, 2)
        self.assertIn("together", err)

    def test_scope_and_test_size(self):
        code, out, _ = self.run_cli("scope", "--revenue", "10000000", "--margin", "0.2", "--fee", "200000")
        self.assertEqual(code, 0)
        self.assertIn("10.0%", out)
        code, out, _ = self.run_cli("test-size", "--baseline", "0.02", "--lift", "0.1", "--visitors-per-day", "3000")
        self.assertEqual(code, 0)
        self.assertIn("80,6", out)

    def test_bad_values_exit_2(self):
        code, _, err = self.run_cli("scope", "--revenue", "1000", "--margin", "0.2", "--fee", "10", "--performance-share", "0.3")
        self.assertEqual(code, 2)
        self.assertIn("loses on every extra rupee", err)

    def test_demo_command(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.run_cli("demo", "--out", d)[0], 0)
            self.assertTrue((Path(d) / "ledger.csv").exists())


class VendoredCore(unittest.TestCase):
    def test_includes_the_zero_cac_fix(self):
        orders = [dict(order_id="1", customer_id="A", order_date=date(2026, 2, 5), gross_value=1000.0, discount=0.0, cogs=400.0, status="delivered")]
        rows = E.monthly_economics(orders, [dict(month="2026-01", category="media", amount=500.0)])
        self.assertIsNone(rows[0].loaded_cac)


if __name__ == "__main__":
    unittest.main()
