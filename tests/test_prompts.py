import unittest
from datetime import date
from io import StringIO
from unittest.mock import MagicMock, patch

from payday.prompts import (
    prompt_employment_allowance,
    prompt_existing_income,
    prompt_float,
    prompt_int,
    prompt_ni_category,
    prompt_other_income,
    prompt_paystream,
    prompt_student_loan,
    prompt_working_days,
)


class TestPromptNICategory(unittest.TestCase):
    def test_config_absent_defaults_to_a(self):
        self.assertEqual(prompt_ni_category({}), "A")

    def test_config_present_normalises_upper(self):
        self.assertEqual(prompt_ni_category({"ni_category": "z"}), "Z")

    def test_config_present_valid(self):
        for cat in ("A", "B", "C", "Z"):
            self.assertEqual(prompt_ni_category({"ni_category": cat}), cat)

    @patch("builtins.input", side_effect=["X", "b"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_manual_invalid_then_valid(self, mock_stdout: StringIO, mock_input: MagicMock):
        self.assertEqual(prompt_ni_category(), "B")
        self.assertIn("Error", mock_stdout.getvalue())

    @patch("builtins.input", side_effect=[""])
    @patch("sys.stdout", new_callable=StringIO)
    def test_manual_empty_defaults_to_a(self, mock_stdout: StringIO, mock_input: MagicMock):
        self.assertEqual(prompt_ni_category(), "A")

    @patch("builtins.input", side_effect=["c"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_manual_lowercase_c(self, mock_stdout: StringIO, mock_input: MagicMock):
        self.assertEqual(prompt_ni_category(), "C")

    def test_config_invalid_raises(self):
        for bad in ("X", "H", "M", "V"):
            with self.assertRaises(ValueError):
                prompt_ni_category({"ni_category": bad})


class TestPromptIntFloat(unittest.TestCase):
    def test_prompt_int_config_value(self):
        result = prompt_int("Enter number", config_value=42)
        self.assertEqual(result, 42)

    def test_prompt_int_config_value_default_ignored(self):
        result = prompt_int("Enter number", default=10, config_value=99)
        self.assertEqual(result, 99)

    def test_prompt_float_config_value(self):
        result = prompt_float("Enter amount", config_value=12345.67)
        self.assertEqual(result, 12345.67)

    def test_prompt_int_config_true_uses_default(self):
        result = prompt_int("Enter number", default=10, config_value=True)
        self.assertEqual(result, 10)

    def test_prompt_float_config_true_uses_default(self):
        result = prompt_float("Enter amount", default=5.5, config_value=True)
        self.assertEqual(result, 5.5)

    def test_prompt_int_config_value_raises_on_min_violation(self):
        with self.assertRaises(ValueError):
            prompt_int("Enter number", min_val=10, config_value=5)

    def test_prompt_int_config_value_raises_on_max_violation(self):
        with self.assertRaises(ValueError):
            prompt_int("Enter number", max_val=100, config_value=200)

    def test_prompt_float_config_value_raises_on_min_violation(self):
        with self.assertRaises(ValueError):
            prompt_float("Enter amount", min_val=1.0, config_value=0.0)

    def test_prompt_float_config_value_raises_on_max_violation(self):
        with self.assertRaises(ValueError):
            prompt_float("Enter amount", max_val=10.0, config_value=20.0)

    @patch("sys.stdout", new_callable=StringIO)
    def test_prompt_int_config_true_prints_message(self, mock_stdout: StringIO):
        prompt_int("Enter number", default=10, config_value=True)
        output = mock_stdout.getvalue()
        self.assertIn("Enter number [10]: 10", output)

    @patch("sys.stdout", new_callable=StringIO)
    def test_prompt_float_config_true_prints_message(self, mock_stdout: StringIO):
        prompt_float("Enter amount", default=5.5, config_value=True)
        output = mock_stdout.getvalue()
        self.assertIn("Enter amount [5.5]: 5.5", output)

    @patch("builtins.input", side_effect=["42"])
    def test_prompt_int_valid(self, mock_input: MagicMock):
        result = prompt_int("Enter number")
        self.assertEqual(result, 42)

    @patch("builtins.input", side_effect=[""])
    def test_prompt_int_default(self, mock_input: MagicMock):
        result = prompt_int("Enter number", default=240)
        self.assertEqual(result, 240)

    @patch("builtins.input", side_effect=["5", "15"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_prompt_int_min_bound(self, mock_stdout: StringIO, mock_input: MagicMock):
        # First input 5 is < 10, second input 15 is valid
        result = prompt_int("Enter number", min_val=10)
        self.assertEqual(result, 15)
        self.assertIn("Error: Value must be at least 10", mock_stdout.getvalue())

    @patch("builtins.input", side_effect=["25", "15"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_prompt_int_max_bound(self, mock_stdout: StringIO, mock_input: MagicMock):
        # First input 25 is > 20, second input 15 is valid
        result = prompt_int("Enter number", max_val=20)
        self.assertEqual(result, 15)
        self.assertIn("Error: Value must be no more 20", mock_stdout.getvalue())

    @patch("builtins.input", side_effect=["abc", "123"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_prompt_int_non_integer(self, mock_stdout: StringIO, mock_input: MagicMock):
        result = prompt_int("Enter number")
        self.assertEqual(result, 123)
        self.assertIn("Error: Please enter a whole number", mock_stdout.getvalue())

    @patch("builtins.input", side_effect=["", "99"])
    def test_prompt_int_no_default_retry(self, mock_input: MagicMock):
        # Empty input with no default should retry
        result = prompt_int("Enter number")
        self.assertEqual(result, 99)
        self.assertEqual(mock_input.call_count, 2)


class TestPromptStartDate(unittest.TestCase):
    def test_prompt_start_date_config(self):
        from payday.prompts import prompt_start_date

        result = prompt_start_date(config={"start_date": "2026-04-06"})
        self.assertEqual(result, date(2026, 4, 6))

    def test_prompt_start_date_config_out_of_range_raises(self):
        from payday.prompts import prompt_start_date

        with self.assertRaises(ValueError):
            prompt_start_date(config={"start_date": "2026-13-45"})
        with self.assertRaises(ValueError):
            prompt_start_date(config={"start_date": "2026-04-05"})
        with self.assertRaises(ValueError):
            prompt_start_date(config={"start_date": "2027-04-06"})

    def test_prompt_start_date_config_true_default(self):
        from payday.prompts import prompt_start_date

        result = prompt_start_date(config={"start_date": True})
        self.assertIsNone(result)

    @patch("builtins.input", return_value="2026-08-17")
    def test_prompt_start_date_config_null_prompts(self, mock_input: MagicMock):
        from payday.prompts import prompt_start_date

        result = prompt_start_date(config={"start_date": None})
        self.assertEqual(result, date(2026, 8, 17))
        mock_input.assert_called_once()

    @patch("builtins.input", side_effect=["17/08/2026", "2026-08-17"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_prompt_start_date_interactive_invalid_then_valid(self, mock_stdout: StringIO, mock_input: MagicMock):
        from payday.prompts import prompt_start_date

        result = prompt_start_date()
        self.assertEqual(result, date(2026, 8, 17))
        self.assertIn("Error: Enter a date as YYYY-MM-DD", mock_stdout.getvalue())


class TestPromptExistingAmounts(unittest.TestCase):
    def test_prompt_existing_income_config(self):
        result = prompt_existing_income(date(2026, 8, 1), config={"existing_income": 30000})
        self.assertEqual(result, 30000)

    def test_prompt_existing_income_config_true_default(self):
        result = prompt_existing_income(date(2026, 8, 1), config={"existing_income": True})
        self.assertEqual(result, 0)

    @patch("sys.stdout", new_callable=StringIO)
    def test_prompt_existing_income_config_true_prints_message(self, mock_stdout: StringIO):
        prompt_existing_income(date(2026, 8, 1), config={"existing_income": True})
        output = mock_stdout.getvalue()
        self.assertIn("Existing employment income already earned this tax year (£) [0]: 0", output)

    @patch("builtins.input", return_value="3000")
    def test_prompt_existing_income_config_null_prompts(self, mock_input: MagicMock):
        result = prompt_existing_income(date(2026, 8, 1), config={"existing_income": None})
        self.assertEqual(result, 3000)

    def test_prompt_existing_dividends_config(self):
        from payday.prompts import prompt_existing_dividends

        result = prompt_existing_dividends(date(2026, 8, 1), config={"existing_dividends": 15000})
        self.assertEqual(result, 15000)

    def test_prompt_existing_dividends_config_true_default(self):
        from payday.prompts import prompt_existing_dividends

        result = prompt_existing_dividends(date(2026, 8, 1), config={"existing_dividends": True})
        self.assertEqual(result, 0)

    @patch("sys.stdout", new_callable=StringIO)
    def test_prompt_existing_dividends_config_true_prints_message(self, mock_stdout: StringIO):
        from payday.prompts import prompt_existing_dividends

        prompt_existing_dividends(date(2026, 8, 1), config={"existing_dividends": True})
        output = mock_stdout.getvalue()
        self.assertIn("Existing dividends already received this tax year (£) [0]: 0", output)

    @patch("builtins.input", return_value="5000")
    def test_prompt_existing_dividends_config_null_prompts(self, mock_input: MagicMock):
        from payday.prompts import prompt_existing_dividends

        result = prompt_existing_dividends(date(2026, 8, 1), config={"existing_dividends": None})
        self.assertEqual(result, 5000)

    def test_prompt_existing_income_full_year_returns_zero(self):
        """Full year (start_date=None) never prompts."""
        result = prompt_existing_income(None)
        self.assertEqual(result, 0)

    @patch("builtins.input", side_effect=["30000"])
    def test_prompt_existing_income_partial_year(self, mock_input: MagicMock):
        """Partial year prompts and returns entered value."""
        result = prompt_existing_income(date(2026, 8, 1))
        self.assertEqual(result, 30000)

    @patch("builtins.input", side_effect=[""])
    def test_prompt_existing_income_defaults_to_zero(self, mock_input: MagicMock):
        """Partial year with empty input defaults to 0."""
        result = prompt_existing_income(date(2026, 8, 1))
        self.assertEqual(result, 0)

    def test_prompt_existing_dividends_full_year_returns_zero(self):
        """Full year (start_date=None) never prompts."""
        from payday.prompts import prompt_existing_dividends

        result = prompt_existing_dividends(None)
        self.assertEqual(result, 0)

    @patch("builtins.input", side_effect=["15000"])
    def test_prompt_existing_dividends_partial_year(self, mock_input: MagicMock):
        """Partial year prompts and returns entered value."""
        from payday.prompts import prompt_existing_dividends

        result = prompt_existing_dividends(date(2026, 8, 1))
        self.assertEqual(result, 15000)

    @patch("builtins.input", side_effect=[""])
    def test_prompt_existing_dividends_defaults_to_zero(self, mock_input: MagicMock):
        """Partial year with empty input defaults to 0."""
        from payday.prompts import prompt_existing_dividends

        result = prompt_existing_dividends(date(2026, 8, 1))
        self.assertEqual(result, 0)


class TestPromptPaystreamRegion(unittest.TestCase):
    def test_prompt_paystream_config_true(self):
        result = prompt_paystream(config={"is_paystream": True})
        self.assertTrue(result)

    def test_prompt_paystream_config_false(self):
        result = prompt_paystream(config={"is_paystream": False})
        self.assertFalse(result)

    @patch("sys.stdout", new_callable=StringIO)
    def test_prompt_paystream_config_true_prints_message(self, mock_stdout: StringIO):
        prompt_paystream(config={"is_paystream": True})
        output = mock_stdout.getvalue()
        self.assertIn("Is your umbrella company PayStream? [y/N]: yes", output)

    @patch("builtins.input", return_value="y")
    def test_prompt_paystream_yes(self, mock_input: MagicMock):
        result = prompt_paystream()
        self.assertTrue(result)

    @patch("builtins.input", return_value="n")
    def test_prompt_paystream_no(self, mock_input: MagicMock):
        result = prompt_paystream()
        self.assertFalse(result)

    @patch("builtins.input", return_value="")
    def test_prompt_paystream_default_no(self, mock_input: MagicMock):
        result = prompt_paystream()
        self.assertFalse(result)

    @patch("builtins.input", return_value="y")
    def test_prompt_region_yes(self, mock_input: MagicMock):
        from payday.prompts import prompt_region

        self.assertEqual(prompt_region(), "scotland")

    @patch("builtins.input", return_value="n")
    def test_prompt_region_no(self, mock_input: MagicMock):
        from payday.prompts import prompt_region

        self.assertEqual(prompt_region(), "rest_of_uk")

    @patch("builtins.input", return_value="")
    def test_prompt_region_default_no(self, mock_input: MagicMock):
        from payday.prompts import prompt_region

        self.assertEqual(prompt_region(), "rest_of_uk")

    def test_prompt_region_config_scotland(self):
        from payday.prompts import prompt_region

        with patch("sys.stdout", new_callable=StringIO):
            self.assertEqual(prompt_region(config={"region": "scotland"}), "scotland")

    def test_prompt_region_config_alias_normalises(self):
        from payday.prompts import prompt_region

        for alias in ("england", "wales", "northern_ireland", "rest_of_uk"):
            with patch("sys.stdout", new_callable=StringIO):
                self.assertEqual(prompt_region(config={"region": alias}), "rest_of_uk")

    def test_prompt_region_config_absent_defaults(self):
        from payday.prompts import prompt_region

        self.assertEqual(prompt_region(config={"region": None}), "rest_of_uk")
        self.assertEqual(prompt_region(config={}), "rest_of_uk")


class TestPromptWorkingDaysConfig(unittest.TestCase):
    @patch("sys.stdout", new_callable=StringIO)
    def test_prompt_working_days_config_days_off(self, mock_stdout: StringIO):
        from payday.prompts import prompt_working_days

        result, days_off = prompt_working_days(None, config={"days_off": 10})
        self.assertEqual(days_off, 10)
        self.assertEqual(result, 242)

    @patch("sys.stdout", new_callable=StringIO)
    def test_prompt_working_days_config_override(self, mock_stdout: StringIO):
        from payday.prompts import prompt_working_days

        result, days_off = prompt_working_days(None, config={"days_off": 10, "working_days": 200})
        self.assertEqual(days_off, 10)
        self.assertEqual(result, 200)

    @patch("sys.stdout", new_callable=StringIO)
    def test_prompt_working_days_config_days_off_true(self, mock_stdout: StringIO):
        from payday.prompts import prompt_working_days

        result, days_off = prompt_working_days(None, config={"days_off": True})
        self.assertEqual(days_off, 25)
        self.assertEqual(result, 227)

    @patch("sys.stdout", new_callable=StringIO)
    def test_prompt_working_days_config_working_days_true(self, mock_stdout: StringIO):
        from payday.prompts import prompt_working_days

        result, days_off = prompt_working_days(None, config={"working_days": True})
        self.assertEqual(days_off, 25)
        self.assertEqual(result, 227)
        output = mock_stdout.getvalue()
        self.assertIn("Days off you'll take (annual leave, sick, etc.) [25]: 25", output)

    @patch("sys.stdout", new_callable=StringIO)
    def test_prompt_working_days_config_override_no_days_off(self, mock_stdout: StringIO):
        """Explicit working_days with absent days_off should default to 25."""
        from payday.prompts import prompt_working_days

        result, days_off = prompt_working_days(None, config={"working_days": 200})
        self.assertEqual(result, 200)
        self.assertEqual(days_off, 25)

    @patch("sys.stdout", new_callable=StringIO)
    def test_prompt_working_days_config_working_days_true_with_days_off(self, mock_stdout: StringIO):
        from payday.prompts import prompt_working_days

        result, days_off = prompt_working_days(None, config={"working_days": True, "days_off": 10})
        self.assertEqual(days_off, 10)
        self.assertEqual(result, 242)


class TestPromptWorkingDays(unittest.TestCase):
    @patch("builtins.input", side_effect=["", ""])
    @patch("sys.stdout", new_callable=StringIO)
    def test_full_year_defaults(self, mock_stdout: StringIO, mock_input: MagicMock):
        """Full year: 252 available, default 25 days-off → 227 net, accept."""
        result, days_off = prompt_working_days(None)
        self.assertEqual(result, 227)
        self.assertEqual(days_off, 25)
        output = mock_stdout.getvalue()
        self.assertIn("252", output)

    @patch("builtins.input", side_effect=["10", ""])
    @patch("sys.stdout", new_callable=StringIO)
    def test_full_year_custom_days_off(self, mock_stdout: StringIO, mock_input: MagicMock):
        """Full year: 10 days-off → 242 net."""
        result, days_off = prompt_working_days(None)
        self.assertEqual(result, 242)
        self.assertEqual(days_off, 10)

    @patch("builtins.input", side_effect=["", "240"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_full_year_manual_override(self, mock_stdout: StringIO, mock_input: MagicMock):
        """Override at final prompt: enter 240 instead of default 227."""
        result, days_off = prompt_working_days(None)
        self.assertEqual(result, 240)
        self.assertEqual(days_off, 25)

    @patch("builtins.input", side_effect=["", ""])
    @patch("sys.stdout", new_callable=StringIO)
    def test_august_start_shows_period_specific_count(self, mock_stdout: StringIO, mock_input: MagicMock):
        """1 Aug start: 170 available, -25 → 145 net."""
        result, _ = prompt_working_days(date(2026, 8, 1))
        self.assertEqual(result, 145)
        output = mock_stdout.getvalue()
        self.assertIn("170", output)

    @patch("builtins.input", side_effect=["", "abc", "200"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_manual_override_invalid_then_valid(self, mock_stdout: StringIO, mock_input: MagicMock):
        """Non-numeric override retries, then accepts 200."""
        result, _ = prompt_working_days(None)
        self.assertEqual(result, 200)
        self.assertIn("Error: Please enter a whole number", mock_stdout.getvalue())

    @patch("builtins.input", side_effect=["25", ""])
    @patch("sys.stdout", new_callable=StringIO)
    def test_march_start_clamps_to_one(self, mock_stdout: StringIO, mock_input: MagicMock):
        """March: 24 available, 25 days-off → net clamped to 1 (not 0)."""
        result, days_off = prompt_working_days(date(2027, 3, 1))
        self.assertEqual(result, 1)
        self.assertEqual(days_off, 25)


class TestPromptStudentLoan(unittest.TestCase):
    # ── interactive mode ────────────────────────────────────────────

    @patch("builtins.input", side_effect=["", "n"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_enter_means_none(self, mock_stdout: StringIO, mock_input: MagicMock):
        plan, pgl = prompt_student_loan(None)
        self.assertIsNone(plan)
        self.assertFalse(pgl)

    @patch("builtins.input", side_effect=["1", "n"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_digit_maps_to_plan(self, mock_stdout: StringIO, mock_input: MagicMock):
        plan, pgl = prompt_student_loan(None)
        self.assertEqual(plan, "plan1")
        self.assertFalse(pgl)

    @patch("builtins.input", side_effect=["2", "y"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_digit_2_with_postgraduate(self, mock_stdout: StringIO, mock_input: MagicMock):
        plan, pgl = prompt_student_loan(None)
        self.assertEqual(plan, "plan2")
        self.assertTrue(pgl)

    @patch("builtins.input", side_effect=["plan4", "n"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_plan_prefix_accepted(self, mock_stdout: StringIO, mock_input: MagicMock):
        plan, _ = prompt_student_loan(None)
        self.assertEqual(plan, "plan4")

    @patch("builtins.input", side_effect=["plan 1", "n"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_plan_with_space_accepted(self, mock_stdout: StringIO, mock_input: MagicMock):
        plan, _ = prompt_student_loan(None)
        self.assertEqual(plan, "plan1")

    @patch("builtins.input", side_effect=["PLAN5", "n"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_uppercase_normalised(self, mock_stdout: StringIO, mock_input: MagicMock):
        plan, _ = prompt_student_loan(None)
        self.assertEqual(plan, "plan5")

    @patch("builtins.input", side_effect=["3", "plan2", "n"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_invalid_then_valid_retries(self, mock_stdout: StringIO, mock_input: MagicMock):
        plan, _ = prompt_student_loan(None)
        self.assertEqual(plan, "plan2")
        self.assertIn("Error: Enter 1, 2, 4, 5", mock_stdout.getvalue())

    @patch("builtins.input", side_effect=["", "y"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_postgraduate_only_no_undergrad(self, mock_stdout: StringIO, mock_input: MagicMock):
        plan, pgl = prompt_student_loan(None)
        self.assertIsNone(plan)
        self.assertTrue(pgl)

    # ── config mode (no prompts) ──────────────────────────────────

    @patch("builtins.input")
    @patch("sys.stdout", new_callable=StringIO)
    def test_config_none_means_no_loan(self, mock_stdout: StringIO, mock_input: MagicMock):
        plan, pgl = prompt_student_loan({})
        self.assertIsNone(plan)
        self.assertFalse(pgl)
        mock_input.assert_not_called()
        self.assertIn("Student loan plan: none", mock_stdout.getvalue())
        self.assertIn("Postgraduate Loan (Plan 3): no", mock_stdout.getvalue())

    @patch("builtins.input")
    @patch("sys.stdout", new_callable=StringIO)
    def test_config_with_plan_and_pgl(self, mock_stdout: StringIO, mock_input: MagicMock):
        plan, pgl = prompt_student_loan({"student_loan_plan": "plan1", "postgraduate_loan": True})
        self.assertEqual(plan, "plan1")
        self.assertTrue(pgl)
        mock_input.assert_not_called()
        self.assertIn("Student loan plan: plan1", mock_stdout.getvalue())
        self.assertIn("Postgraduate Loan (Plan 3): yes", mock_stdout.getvalue())

    @patch("builtins.input")
    @patch("sys.stdout", new_callable=StringIO)
    def test_config_null_postgraduate(self, mock_stdout: StringIO, mock_input: MagicMock):
        plan, pgl = prompt_student_loan({"student_loan_plan": None, "postgraduate_loan": None})
        self.assertIsNone(plan)
        self.assertFalse(pgl)
        mock_input.assert_not_called()


class TestPromptOtherIncomeNull(unittest.TestCase):
    @patch("builtins.input")
    @patch("sys.stdout", new_callable=StringIO)
    def test_null_returns_default_without_prompt(self, mock_stdout: StringIO, mock_input: MagicMock):
        # Config mode contract: absent/null other_income defaults to £0
        # so full-config runs never block on a prompt.
        self.assertEqual(prompt_other_income({"other_income": None}), 0.0)
        mock_input.assert_not_called()

    @patch("builtins.input")
    @patch("sys.stdout", new_callable=StringIO)
    def test_true_returns_zero_without_prompt(self, mock_stdout: StringIO, mock_input: MagicMock):
        self.assertEqual(prompt_other_income({"other_income": True}), 0.0)
        mock_input.assert_not_called()


class TestPromptEmploymentAllowanceNull(unittest.TestCase):
    @patch("builtins.input")
    @patch("sys.stdout", new_callable=StringIO)
    def test_null_means_not_claimed_without_prompt(self, mock_stdout: StringIO, mock_input: MagicMock):
        self.assertIs(prompt_employment_allowance({"employment_allowance": None}), False)
        mock_input.assert_not_called()


class TestPromptNumberSentinels(unittest.TestCase):
    def test_prompt_int_true_without_default_raises(self):
        with self.assertRaises(ValueError):
            prompt_int("Enter number", config_value=True)

    def test_prompt_float_true_without_default_raises(self):
        with self.assertRaises(ValueError):
            prompt_float("Enter amount", config_value=True)

    def test_prompt_float_config_infinite_raises(self):
        with self.assertRaises(ValueError):
            prompt_float("Enter amount", config_value=float("inf"))

    @patch("builtins.input", side_effect=["nan", "5"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_prompt_float_manual_nan_rejected_then_valid(self, mock_stdout: StringIO, mock_input: MagicMock):
        self.assertEqual(prompt_float("Enter amount", min_val=0), 5.0)
        self.assertIn("Error", mock_stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
