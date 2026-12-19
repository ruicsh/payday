"""Tests for TaxYear parameterisation (payday/tax_years.py)."""

import unittest
from dataclasses import replace

from payday import constants
from payday.calculators.pay_as_you_earn import PAYECalculator
from payday.formatters import format_breakdown
from payday.income_tax import calc_personal_allowance
from payday.models import SalaryBreakdown
from payday.tax_years import DEFAULT_TAX_YEAR, TAX_YEAR_2026_27, TAX_YEARS


class TestTaxYearRegistry(unittest.TestCase):
    def test_registry_contains_2026_27(self):
        self.assertEqual(TAX_YEARS, {"2026/27": TAX_YEAR_2026_27})
        self.assertIs(DEFAULT_TAX_YEAR, TAX_YEAR_2026_27)

    def test_constants_alias_tax_year_2026_27(self):
        self.assertEqual(constants.PERSONAL_ALLOWANCE, TAX_YEAR_2026_27.personal_allowance)
        self.assertEqual(constants.BASIC_RATE, TAX_YEAR_2026_27.basic_rate)
        self.assertEqual(constants.NI_EMPLOYER_RATE, TAX_YEAR_2026_27.ni_employer_rate)
        self.assertEqual(constants.ANNUAL_ALLOWANCE, TAX_YEAR_2026_27.annual_allowance)
        self.assertEqual(constants.HICBC_LOWER_THRESHOLD, TAX_YEAR_2026_27.hicbc_lower_threshold)
        self.assertEqual(
            constants.TAXABLE_BASIC_BAND_LIMIT,
            TAX_YEAR_2026_27.basic_rate_band_limit - TAX_YEAR_2026_27.personal_allowance,
        )

    def test_salary_breakdown_defaults_to_2026_27(self):
        bd = SalaryBreakdown(mode="PAYE", inputs={}, steps=[], annual_take_home=0, display_take_home=0)
        self.assertIs(bd.tax_year, TAX_YEAR_2026_27)


class TestCustomTaxYear(unittest.TestCase):
    def test_personal_allowance_uses_custom_taper_threshold(self):
        # ANI 110k: default threshold 100k tapers PA by 5,000; a 120k
        # threshold leaves the full allowance intact.
        self.assertEqual(calc_personal_allowance(110_000), (7_570, True))
        custom = replace(TAX_YEAR_2026_27, pa_taper_threshold=120_000)
        self.assertEqual(calc_personal_allowance(110_000, tax_year=custom), (12_570, False))

    def test_calculator_uses_custom_tax_year(self):
        custom = replace(TAX_YEAR_2026_27, basic_rate=0.50)
        default_bd = PAYECalculator.calculate(50_000)
        custom_bd = PAYECalculator.calculate(50_000, tax_year=custom)

        self.assertIs(custom_bd.tax_year, custom)
        self.assertNotEqual(custom_bd.annual_take_home, default_bd.annual_take_home)
        self.assertLess(custom_bd.annual_take_home, default_bd.annual_take_home)

    def test_formatter_uses_breakdown_tax_year_label(self):
        custom = replace(TAX_YEAR_2026_27, label="2030/31")
        bd = PAYECalculator.calculate(50_000, tax_year=custom)

        rendered = format_breakdown(bd)

        self.assertIn("2030/31", rendered)
        self.assertNotIn("2026/27", rendered)


class TestCustomTaxYearCalculators(unittest.TestCase):
    def test_inside_ir35_uses_custom_tax_year(self):
        from payday.calculators.inside_ir35 import InsideIR35Calculator

        custom = replace(TAX_YEAR_2026_27, basic_rate=0.50)
        default_bd = InsideIR35Calculator.calculate(600, 227)
        custom_bd = InsideIR35Calculator.calculate(600, 227, tax_year=custom)

        self.assertIs(custom_bd.tax_year, custom)
        self.assertLess(custom_bd.annual_take_home, default_bd.annual_take_home)

    def test_outside_ir35_uses_custom_tax_year(self):
        from payday.calculators.outside_ir35 import OutsideIR35Calculator

        custom = replace(TAX_YEAR_2026_27, ct_main_rate=0.50)
        default_bd = OutsideIR35Calculator.calculate(600, 227)
        custom_bd = OutsideIR35Calculator.calculate(600, 227, tax_year=custom)

        self.assertIs(custom_bd.tax_year, custom)
        self.assertGreater(custom_bd.corporation_tax.total_ct, default_bd.corporation_tax.total_ct)

    def test_sole_trader_uses_custom_tax_year(self):
        from payday.calculators.sole_trader import SoleTraderCalculator

        custom = replace(TAX_YEAR_2026_27, ni_class4_main_rate=0.50)
        default_bd = SoleTraderCalculator.calculate(500, 240)
        custom_bd = SoleTraderCalculator.calculate(500, 240, tax_year=custom)

        self.assertIs(custom_bd.tax_year, custom)
        self.assertGreater(custom_bd.class4_ni.total_ni, default_bd.class4_ni.total_ni)


class TestCliTaxYearPlumbing(unittest.TestCase):
    def test_run_once_passes_config_tax_year_to_calculator(self):
        from unittest.mock import patch

        from payday.command_line_interface import run_once
        from payday.models import SalaryBreakdown

        bd = SalaryBreakdown(mode="PAYE", inputs={}, steps=[], annual_take_home=0, display_take_home=0)
        config = {"mode": "paye", "salary": 50000, "salary_sacrifice_enabled": False, "tax_year": "2026/27"}
        with patch("payday.command_line_interface.PAYECalculator.calculate", return_value=bd) as mock_calc:
            run_once(config)

        mock_calc.assert_called_once()
        self.assertIs(mock_calc.call_args.kwargs.get("tax_year"), TAX_YEAR_2026_27)


class TestConfigTaxYear(unittest.TestCase):
    def test_validate_field_accepts_registered_label(self):
        from payday.config import _validate_field

        _validate_field("tax_year", "2026/27")
        _validate_field("tax_year", None)

    def test_validate_field_rejects_unknown_label(self):
        from payday.config import _validate_field

        with self.assertRaises(ValueError):
            _validate_field("tax_year", "1999/00")

    def test_cli_resolver_defaults_and_rejects(self):
        from payday.command_line_interface import _tax_year_from_config

        self.assertIs(_tax_year_from_config(None), TAX_YEAR_2026_27)
        self.assertIs(_tax_year_from_config({}), TAX_YEAR_2026_27)
        self.assertIs(_tax_year_from_config({"tax_year": "2026/27"}), TAX_YEAR_2026_27)
        with self.assertRaises(ValueError):
            _tax_year_from_config({"tax_year": "1999/00"})


if __name__ == "__main__":
    unittest.main()
