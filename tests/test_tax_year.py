import unittest
from datetime import date

from payday.tax_year import (
    TAX_YEAR_END,
    TAX_YEAR_START,
    contract_period_label,
    months_in_tax_year_from,
    parse_start_date,
    pro_rate_contract,
    validate_start_date,
    working_days_in_contract_period,
    working_days_in_full_tax_year,
)


class TestParseStartDate(unittest.TestCase):
    def test_parse_valid(self):
        self.assertEqual(parse_start_date("2026-08-17"), date(2026, 8, 17))

    def test_parse_invalid_format(self):
        with self.assertRaises(ValueError):
            parse_start_date("17/08/2026")

    def test_parse_unpadded_rejected(self):
        with self.assertRaises(ValueError):
            parse_start_date("2026-8-17")

    def test_parse_basic_format_rejected(self):
        with self.assertRaises(ValueError):
            parse_start_date("20260817")


class TestValidateStartDate(unittest.TestCase):
    def test_bounds_inclusive(self):
        self.assertEqual(validate_start_date(date(2026, 4, 6)), date(2026, 4, 6))
        self.assertEqual(validate_start_date(date(2027, 4, 5)), date(2027, 4, 5))

    def test_before_tax_year_raises(self):
        with self.assertRaises(ValueError):
            validate_start_date(date(2026, 4, 5))

    def test_after_tax_year_raises(self):
        with self.assertRaises(ValueError):
            validate_start_date(date(2027, 4, 6))


class TestMonthsInTaxYearFrom(unittest.TestCase):
    def test_august(self):
        # Aug → months 5-12 = 8 months (mid-month counts its month)
        self.assertEqual(months_in_tax_year_from(date(2026, 8, 17)), 8)

    def test_april(self):
        # Apr → months 1-12 = full year
        self.assertEqual(months_in_tax_year_from(date(2026, 4, 6)), 12)

    def test_march(self):
        # Mar → last month = 1 month
        self.assertEqual(months_in_tax_year_from(date(2027, 3, 15)), 1)

    def test_january(self):
        # Jan → position 10, months 10-12 = 3 months
        self.assertEqual(months_in_tax_year_from(date(2027, 1, 1)), 3)

    def test_december(self):
        # Dec → position 9, months 9-12 = 4 months
        self.assertEqual(months_in_tax_year_from(date(2026, 12, 1)), 4)

    def test_may(self):
        # May → position 2, months 2-12 = 11 months
        self.assertEqual(months_in_tax_year_from(date(2026, 5, 1)), 11)

    def test_july(self):
        # Jul → position 4, months 4-12 = 9 months
        self.assertEqual(months_in_tax_year_from(date(2026, 7, 1)), 9)


class TestContractPeriodLabel(unittest.TestCase):
    def test_august_first(self):
        label = contract_period_label(date(2026, 8, 1))
        self.assertEqual(label, "1 Aug 2026–5 Apr 2027 (8 months)")

    def test_august_mid_month(self):
        label = contract_period_label(date(2026, 8, 17))
        self.assertEqual(label, "17 Aug 2026–5 Apr 2027 (8 months)")

    def test_january(self):
        label = contract_period_label(date(2027, 1, 1))
        self.assertEqual(label, "1 Jan 2027–5 Apr 2027 (3 months)")

    def test_april(self):
        label = contract_period_label(date(2026, 4, 6))
        self.assertEqual(label, "6 Apr 2026–5 Apr 2027 (12 months)")

    def test_march(self):
        label = contract_period_label(date(2027, 3, 1))
        self.assertEqual(label, "1 Mar 2027–5 Apr 2027 (1 month)")


class TestProRateContract(unittest.TestCase):
    def test_full_year(self):
        months, days, label = pro_rate_contract(240, None)
        self.assertEqual(months, 12)
        self.assertEqual(days, 240)
        self.assertIsNone(label)

    def test_august_first(self):
        # 170 working days Aug–Apr of 252 full-year → 240*170/252 = 162
        months, days, label = pro_rate_contract(240, date(2026, 8, 1))
        self.assertEqual(months, 8)
        self.assertEqual(days, 162)
        self.assertEqual(label, "1 Aug 2026–5 Apr 2027 (8 months)")

    def test_august_mid_month(self):
        # 160 working days from 17 Aug → 240*160/252 = 152
        months, days, label = pro_rate_contract(240, date(2026, 8, 17))
        self.assertEqual(months, 8)
        self.assertEqual(days, 152)
        self.assertEqual(label, "17 Aug 2026–5 Apr 2027 (8 months)")

    def test_january(self):
        # 64 working days Jan–Apr → 240*64/252 = 61
        months, days, label = pro_rate_contract(240, date(2027, 1, 1))
        self.assertEqual(months, 3)
        self.assertEqual(days, 61)
        self.assertEqual(label, "1 Jan 2027–5 Apr 2027 (3 months)")

    def test_tax_year_start_is_full_year_days(self):
        months, days, _ = pro_rate_contract(240, date(2026, 4, 6))
        self.assertEqual(months, 12)
        self.assertEqual(days, 240)

    def test_out_of_range_raises(self):
        with self.assertRaises(ValueError):
            pro_rate_contract(240, date(2025, 8, 1))


class TestTaxYearBounds(unittest.TestCase):
    def test_tax_year_start(self):
        self.assertEqual(TAX_YEAR_START, date(2026, 4, 6))

    def test_tax_year_end(self):
        self.assertEqual(TAX_YEAR_END, date(2027, 4, 5))

    def test_working_days_full_year(self):
        self.assertEqual(working_days_in_full_tax_year(), 252)

    def test_working_days_contract_august(self):
        self.assertEqual(working_days_in_contract_period(date(2026, 8, 1)), 170)

    def test_working_days_contract_august_mid_month(self):
        self.assertEqual(working_days_in_contract_period(date(2026, 8, 17)), 160)

    def test_working_days_contract_january(self):
        self.assertEqual(working_days_in_contract_period(date(2027, 1, 1)), 64)

    def test_working_days_contract_april_full_year(self):
        self.assertEqual(working_days_in_contract_period(date(2026, 4, 6)), 252)

    def test_working_days_contract_march(self):
        self.assertEqual(working_days_in_contract_period(date(2027, 3, 1)), 24)

    def test_working_days_contract_out_of_range_raises(self):
        with self.assertRaises(ValueError):
            working_days_in_contract_period(date(2027, 4, 6))


if __name__ == "__main__":
    unittest.main()
