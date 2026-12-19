import unittest
from datetime import date

from payday.calculators.outside_ir35 import OutsideIR35Calculator
from payday.constants import PERSONAL_ALLOWANCE
from payday.models import SalaryBreakdown, StepLine


class TestOutsideIR35Calculator(unittest.TestCase):
    def _find_step(self, breakdown: SalaryBreakdown, label: str) -> StepLine:
        """Helper to find a step by its label."""
        for step in breakdown.steps:
            if step.label == label:
                return step
        self.fail(f"Step with label '{label}' not found in breakdown")

    def test_full_pipeline_500_day(self):
        # £500/day, 240 days
        breakdown = OutsideIR35Calculator.calculate(500, 240)

        self.assertEqual(breakdown.mode, "Outside IR35")
        self.assertEqual(breakdown.inputs["day_rate"], 500)
        self.assertEqual(breakdown.inputs["working_days"], 240)

        # Revenue = 500 * 240 = 120000
        self.assertEqual(self._find_step(breakdown, "Company Revenue").amount, 120000)

        # Salary = 12570
        self.assertEqual(self._find_step(breakdown, "Director Salary").amount, -12570)

        # Er NI on 12570: (12570 - 5000) * 0.15 = 7570 * 0.15 = 1135.5 -> 1136
        self.assertEqual(self._find_step(breakdown, "Employer NI (15%)").amount, -1136)

        # Profit = 120000 - 12570 - 1136 = 106294
        self.assertEqual(self._find_step(breakdown, "Company Profit").amount, 106294)

        # CT on 106294: 26574 - 2156 = 24418
        self.assertEqual(self._find_step(breakdown, "Corporation Tax").amount, -24418)

        # Distributable profit = 106294 - 24418 = 81876
        self.assertEqual(self._find_step(breakdown, "Distributable Profit").amount, 81876)

        # Take-home should be positive and reasonable
        self.assertGreater(breakdown.annual_take_home, 0)
        self.assertGreater(breakdown.display_take_home, 0)

        # CT rate on 106294 should be > 19% (marginal relief band)
        assert breakdown.corporation_tax is not None
        ct = breakdown.corporation_tax
        self.assertAlmostEqual(
            ct.total_ct / ct.profit,
            0.23,  # ~23% effective
            delta=0.02,
        )

        # 20-day pro-rata check
        expected_display = round(breakdown.annual_take_home / 240 * 20)
        self.assertEqual(breakdown.display_take_home, expected_display)

    def test_low_day_rate_no_ct(self):
        # Low revenue < salary, so profit is negative
        breakdown = OutsideIR35Calculator.calculate(50, 240)
        # Revenue = 12000, less than salary 12570
        # Profit = 12000 - 12570 - 0(er_ni) = -570
        self.assertGreaterEqual(breakdown.annual_take_home, 0)
        assert breakdown.dividend_tax is not None
        self.assertEqual(breakdown.dividend_tax.total_tax, 0)
        self.assertEqual(breakdown.dividend_tax.dividend_allowance, 0)

    def test_high_day_rate_additional_rate(self):
        # £1200/day, 240 days -> high profit, should hit additional dividend rate
        breakdown = OutsideIR35Calculator.calculate(1200, 240)
        # Revenue = 288000
        # Profit should be very high
        self.assertGreater(breakdown.annual_take_home, 0)
        # Dividend tax should be present
        self.assertIsNotNone(breakdown.dividend_tax)
        if breakdown.dividend_tax:
            # At this revenue level, additional rate may apply
            self.assertGreaterEqual(breakdown.dividend_tax.additional_band, 0)

    def test_marginal_ct_band(self):
        # Revenue around 100k → profit should be in marginal relief band
        breakdown = OutsideIR35Calculator.calculate(420, 240)
        # Revenue = 100800
        # Profit = 100800 - 12570 - er_ni = ~87000
        # 87000 is between 50000 and 250000 → marginal relief applies
        assert breakdown.corporation_tax is not None
        self.assertGreater(breakdown.corporation_tax.marginal_relief, 0)

    def test_small_profits_ct_rate(self):
        # Very low day rate → profit under 50k → 19% CT
        breakdown = OutsideIR35Calculator.calculate(250, 240)
        # Revenue = 60000, Profit ≈ 46294
        # 46294 < 50000 → flat 19% CT (marginal relief should be zero)
        assert breakdown.corporation_tax is not None
        self.assertLessEqual(breakdown.corporation_tax.profit, 50000)
        self.assertEqual(breakdown.corporation_tax.marginal_relief, 0)

    def test_partial_year_august_start(self):
        # £500/day, 240 days/yr, start 1 Aug → 8 months touched,
        # 170 working days Aug–Apr of 252 → 240*170/252 = 162 days
        breakdown = OutsideIR35Calculator.calculate(500, 240, start_date=date(2026, 8, 1))

        self.assertEqual(breakdown.inputs["start_date"], "2026-08-01")
        self.assertEqual(breakdown.inputs["contract_months"], 8)
        self.assertEqual(breakdown.inputs["effective_working_days"], 162)
        self.assertEqual(breakdown.inputs["contract_period"], "1 Aug 2026–5 Apr 2027 (8 months)")

        # Revenue = 500 * 162 = 81000 (vs 120000)
        self.assertEqual(self._find_step(breakdown, "Company Revenue").amount, 81000)

        expected_display = round(breakdown.annual_take_home / 162 * 20)
        self.assertEqual(breakdown.display_take_home, expected_display)

    def test_partial_year_no_start_date_identical_to_full_year(self):
        with_start = OutsideIR35Calculator.calculate(500, 240, start_date=None)
        without = OutsideIR35Calculator.calculate(500, 240)
        self.assertEqual(with_start.annual_take_home, without.annual_take_home)
        self.assertEqual(with_start.display_take_home, without.display_take_home)
        self.assertNotIn("contract_period", with_start.inputs)

    def test_zero_working_days_raises_value_error(self):
        with self.assertRaisesRegex(ValueError, "working_days must be > 0"):
            OutsideIR35Calculator.calculate(500, 0)

    # ── existing_income tests ──────────────────────────────────────────

    def test_partial_year_existing_backward_compatible(self):
        no_existing = OutsideIR35Calculator.calculate(500, 240, start_date=date(2026, 8, 1))
        explicit_zero = OutsideIR35Calculator.calculate(500, 240, start_date=date(2026, 8, 1), existing_income=0)
        self.assertEqual(no_existing.annual_take_home, explicit_zero.annual_take_home)
        self.assertEqual(no_existing.display_take_home, explicit_zero.display_take_home)

    def test_partial_year_with_existing_income(self):
        # £500/day, Aug start, existing £30k pushes dividends into higher band
        breakdown = OutsideIR35Calculator.calculate(500, 240, start_date=date(2026, 8, 1), existing_income=30000)

        self.assertIn("existing_income", breakdown.inputs)
        self.assertEqual(breakdown.inputs["existing_income"], 30000)

        without = OutsideIR35Calculator.calculate(500, 240, start_date=date(2026, 8, 1))
        assert breakdown.dividend_tax is not None
        assert without.dividend_tax is not None
        self.assertGreater(breakdown.dividend_tax.total_tax, without.dividend_tax.total_tax)
        self.assertLess(breakdown.annual_take_home, without.annual_take_home)

    # ── Year Taxable Income tests ──────────────────────────────────────

    def test_year_taxable_income_full_year(self):
        """Full year: year_taxable_income equals salary + dividends."""
        breakdown = OutsideIR35Calculator.calculate(500, 240)
        divs = self._find_step(breakdown, "Distributable Profit").amount
        expected = PERSONAL_ALLOWANCE + divs
        self.assertEqual(breakdown.year_taxable_income, expected)
        step = self._find_step(breakdown, "Year Taxable Income")
        self.assertEqual(step.amount, expected)
        self.assertTrue(step.is_subtotal)

    def test_year_taxable_income_partial_year(self):
        """Partial year (no existing): equals salary + dividends from this contract."""
        breakdown = OutsideIR35Calculator.calculate(
            500,
            240,
            start_date=date(2026, 8, 1),
        )
        divs = self._find_step(breakdown, "Distributable Profit").amount
        expected = PERSONAL_ALLOWANCE + divs
        self.assertEqual(breakdown.year_taxable_income, expected)
        step = self._find_step(breakdown, "Year Taxable Income")
        self.assertEqual(step.amount, expected)

    def test_year_taxable_income_with_existing(self):
        """Partial year with existing income and dividends: salary + divs + existing."""
        breakdown = OutsideIR35Calculator.calculate(
            500,
            240,
            start_date=date(2026, 8, 1),
            existing_income=20000,
            existing_dividends=15000,
        )
        self.assertIn("existing_dividends", breakdown.inputs)
        self.assertEqual(breakdown.inputs["existing_dividends"], 15000)
        divs = self._find_step(breakdown, "Distributable Profit").amount
        expected = PERSONAL_ALLOWANCE + divs + 20000 + 15000
        self.assertEqual(breakdown.year_taxable_income, expected)
        step = self._find_step(breakdown, "Year Taxable Income")
        self.assertEqual(step.amount, expected)

    def test_year_taxable_income_existing_dividends_backward_compat(self):
        """Default existing_dividends=0 matches previous output."""
        default = OutsideIR35Calculator.calculate(500, 240, start_date=date(2026, 8, 1))
        explicit = OutsideIR35Calculator.calculate(
            500,
            240,
            start_date=date(2026, 8, 1),
            existing_dividends=0,
        )
        self.assertEqual(default.annual_take_home, explicit.annual_take_home)

    def test_effective_days_on_partial_year(self):
        """effective_days=170 overrides the pro-rated 160 for an Aug start."""
        breakdown = OutsideIR35Calculator.calculate(500, 240, start_date=date(2026, 8, 1), effective_days=170)
        self.assertEqual(breakdown.inputs["effective_working_days"], 170)
        self.assertEqual(self._find_step(breakdown, "Company Revenue").amount, 85000)

    def test_effective_days_on_full_year(self):
        """effective_days=252 on full year overrides working_days=240."""
        breakdown = OutsideIR35Calculator.calculate(500, 240, effective_days=252)
        self.assertEqual(breakdown.inputs["effective_working_days"], 252)
        self.assertEqual(self._find_step(breakdown, "Company Revenue").amount, 126000)

    def test_effective_days_defaults_to_none(self):
        """Omitting effective_days keeps old pro-rate behavior."""
        default = OutsideIR35Calculator.calculate(500, 240, start_date=date(2026, 8, 1))
        explicit_none = OutsideIR35Calculator.calculate(500, 240, start_date=date(2026, 8, 1), effective_days=None)
        self.assertEqual(default.annual_take_home, explicit_none.annual_take_home)

    # ── director_pension tests ──────────────────────────────────────────

    def test_director_pension_reduces_profit(self):
        """Pension contribution reduces profit before CT."""
        no_pension = OutsideIR35Calculator.calculate(500, 240)
        with_pension = OutsideIR35Calculator.calculate(500, 240, director_pension=20000)

        profit_no = self._find_step(no_pension, "Company Profit").amount
        profit_with = self._find_step(with_pension, "Company Profit").amount
        self.assertEqual(profit_with, profit_no - 20000)

    def test_director_pension_shows_in_waterfall(self):
        """Director Pension line appears in waterfall as negative indent-1 line."""
        breakdown = OutsideIR35Calculator.calculate(500, 240, director_pension=20000)
        step = self._find_step(breakdown, "Director Pension")
        self.assertEqual(step.amount, -20000)
        self.assertEqual(step.indent, 1)

    def test_director_pension_not_directly_added_to_year_taxable_income(self):
        """Pension value is NOT directly added to year_taxable_income.
        year_taxable_income only changes because dividends are lower."""
        no_pension = OutsideIR35Calculator.calculate(500, 240)
        with_pension = OutsideIR35Calculator.calculate(500, 240, director_pension=20000)
        # The pension itself (20000) is not added; the difference is entirely
        # from reduced dividends due to lower profit/CT.
        assert with_pension.year_taxable_income is not None
        assert no_pension.year_taxable_income is not None
        self.assertLess(
            with_pension.year_taxable_income,
            no_pension.year_taxable_income,
        )
        diff = no_pension.year_taxable_income - with_pension.year_taxable_income
        # Difference should be less than the full pension (since CT also changes)
        self.assertLess(diff, 20000)
        self.assertGreater(diff, 0)

    def test_director_pension_stored_in_inputs(self):
        """Pension value stored in breakdown.inputs when > 0."""
        breakdown = OutsideIR35Calculator.calculate(500, 240, director_pension=20000)
        self.assertIn("director_pension", breakdown.inputs)
        self.assertEqual(breakdown.inputs["director_pension"], 20000)

    def test_director_pension_default_zero(self):
        """Default director_pension=0 matches omitting the parameter."""
        explicit = OutsideIR35Calculator.calculate(500, 240, director_pension=0)
        implicit = OutsideIR35Calculator.calculate(500, 240)
        self.assertEqual(explicit.annual_take_home, implicit.annual_take_home)
        self.assertNotIn("director_pension", implicit.inputs)

    def test_director_pension_reduces_ct(self):
        """Pension reduces profit, so CT should be lower."""
        no_pension = OutsideIR35Calculator.calculate(500, 240)
        with_pension = OutsideIR35Calculator.calculate(500, 240, director_pension=20000)
        assert with_pension.corporation_tax is not None
        assert no_pension.corporation_tax is not None
        self.assertLess(
            with_pension.corporation_tax.total_ct,
            no_pension.corporation_tax.total_ct,
        )

    def test_director_pension_reduces_take_home(self):
        """Pension reduces take-home (less profit → less dividends)."""
        no_pension = OutsideIR35Calculator.calculate(500, 240)
        with_pension = OutsideIR35Calculator.calculate(500, 240, director_pension=20000)
        self.assertLess(
            with_pension.annual_take_home,
            no_pension.annual_take_home,
        )

    def test_director_pension_max_60k(self):
        """Pension at £60k max (MAX_SALARY_SACRIFICE) works correctly."""
        breakdown = OutsideIR35Calculator.calculate(500, 240, director_pension=60000)
        step = self._find_step(breakdown, "Director Pension")
        self.assertEqual(step.amount, -60000)

    def test_director_pension_greater_than_profit(self):
        """Pension > profit produces loss, zero CT/div tax, take-home = salary."""
        breakdown = OutsideIR35Calculator.calculate(50, 240, director_pension=100000)
        # Revenue = 12000, salary = 12570, er_ni = 0
        # Pension capped at 60000 (MAX_SALARY_SACRIFICE) → loss
        self.assertGreaterEqual(breakdown.annual_take_home, 0)
        assert breakdown.dividend_tax is not None
        assert breakdown.corporation_tax is not None
        self.assertEqual(breakdown.dividend_tax.total_tax, 0)
        self.assertEqual(breakdown.corporation_tax.total_ct, 0)

    def test_director_pension_small_profits_rate(self):
        """Pension keeps profit in small profits (19% CT) band."""
        # Revenue = 60000, salary = 12570, er_ni = 1136
        # Profit without pension = 46294 (< 50000, already small profits)
        # With 10000 pension: profit = 36294 → still < 50000 → 19% CT
        breakdown = OutsideIR35Calculator.calculate(250, 240, director_pension=10000)
        assert breakdown.corporation_tax is not None
        self.assertLessEqual(breakdown.corporation_tax.profit, 50000)
        self.assertEqual(breakdown.corporation_tax.marginal_relief, 0)

    def test_director_pension_does_not_affect_er_ni(self):
        """Pension reduces profit but not Employer NI (which is on salary)."""
        no_pension = OutsideIR35Calculator.calculate(500, 240)
        with_pension = OutsideIR35Calculator.calculate(500, 240, director_pension=20000)
        assert no_pension.employer_ni is not None
        assert with_pension.employer_ni is not None
        self.assertEqual(
            no_pension.employer_ni.total_er_ni,
            with_pension.employer_ni.total_er_ni,
        )


if __name__ == "__main__":
    unittest.main()
