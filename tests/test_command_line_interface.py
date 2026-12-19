import unittest
from io import StringIO
from typing import Any
from unittest.mock import MagicMock, patch

from payday.command_line_interface import main, run_once


class TestSelectMode(unittest.TestCase):
    @patch("builtins.input", side_effect=["3"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_select_mode_interactive(self, mock_stdout: StringIO, mock_input: MagicMock):
        from payday.command_line_interface import select_mode

        result = select_mode()
        self.assertEqual(result, 3)

    def test_select_mode_config_paye(self):
        from payday.command_line_interface import select_mode

        result = select_mode({"mode": "paye"})
        self.assertEqual(result, 1)

    def test_select_mode_config_inside_ir35_string(self):
        from payday.command_line_interface import select_mode

        result = select_mode({"mode": "inside_ir35"})
        self.assertEqual(result, 2)

    def test_select_mode_config_outside_ir35_int(self):
        from payday.command_line_interface import select_mode

        result = select_mode({"mode": 3})
        self.assertEqual(result, 3)

    def test_select_mode_config_none_shows_menu(self):
        from payday.command_line_interface import select_mode

        with patch("builtins.input", return_value="2"):
            result = select_mode(None)
        self.assertEqual(result, 2)


class TestRunOnce(unittest.TestCase):
    @patch("payday.command_line_interface.OutsideIR35Calculator.calculate")
    @patch(
        "builtins.input",
        side_effect=[
            "3",  # mode: Outside IR35
            "500",  # day rate
            "2026-08-01",  # start date (Aug → partial year)
            "20000",  # existing income
            "15000",  # existing dividends
            "",  # other income (default 0)
            "",  # days off (default 25)
            "",  # accept default working days
            "n",  # region Scotland? [y/N] → no
            "",  # NI category [A]
            "",  # director salary (default £12,570)
            "",  # company expenses (default 0)
            "",  # director pension (default 0)
            "",  # retained profit (default 0)
            "n",  # employment allowance
            "n",  # VAT registered? → no
            "n",  # child benefit? [y/N]
            "",  # student loan plan (none)
            "n",  # postgraduate loan
        ],
    )
    @patch("sys.stdout", new_callable=StringIO)
    def test_run_once_mode3_passes_existing_dividends(
        self, mock_stdout: StringIO, mock_input: MagicMock, mock_calc: MagicMock
    ):
        """Mode 3 should prompt for existing dividends and pass them to the calculator."""
        from payday.models import SalaryBreakdown

        mock_calc.return_value = SalaryBreakdown(
            mode="Outside IR35",
            inputs={},
            steps=[],
            annual_take_home=0,
            display_take_home=0,
        )
        run_once()
        mock_calc.assert_called_once()
        _, kwargs = mock_calc.call_args
        self.assertIn("existing_dividends", kwargs)
        self.assertEqual(kwargs["existing_dividends"], 15000)

    @patch("payday.command_line_interface.OutsideIR35Calculator.calculate")
    @patch(
        "builtins.input",
        side_effect=[
            "3",  # mode: Outside IR35
            "500",  # day rate
            "",  # start month (full year → no existing prompts)
            "",  # other income (default 0)
            "",  # days off (default 25)
            "",  # accept default working days
            "n",  # region Scotland? [y/N] → no
            "",  # NI category [A]
            "",  # director salary (default £12,570)
            "",  # company expenses (default 0)
            "",  # director pension (default 0)
            "",  # retained profit (default 0)
            "n",  # employment allowance
            "n",  # VAT registered? → no
            "n",  # child benefit? [y/N]
            "",  # student loan plan (none)
            "n",  # postgraduate loan
        ],
    )
    @patch("sys.stdout", new_callable=StringIO)
    def test_run_once_mode3_skips_existing_dividends_for_full_year(
        self, mock_stdout: StringIO, mock_input: MagicMock, mock_calc: MagicMock
    ):
        """Full year (no start_date) should skip the existing dividends prompt entirely."""
        from payday.models import SalaryBreakdown

        mock_calc.return_value = SalaryBreakdown(
            mode="Outside IR35",
            inputs={},
            steps=[],
            annual_take_home=0,
            display_take_home=0,
        )
        run_once()
        mock_calc.assert_called_once()
        _, kwargs = mock_calc.call_args
        self.assertEqual(kwargs.get("existing_dividends"), 0)

    @patch("payday.command_line_interface.PAYECalculator.calculate")
    @patch("builtins.input", side_effect=["n"])  # only "run again?" prompt
    @patch("sys.stdout", new_callable=StringIO)
    def test_run_once_paye_full_config(self, mock_stdout: StringIO, mock_input: MagicMock, mock_calc: MagicMock):
        """PAYE with full config should skip all prompts."""
        from payday.models import SalaryBreakdown

        mock_calc.return_value = SalaryBreakdown(
            mode="PAYE",
            inputs={},
            steps=[],
            annual_take_home=0,
            display_take_home=0,
        )
        config = {"mode": "paye", "salary": 50000, "salary_sacrifice_enabled": False}
        run_once(config)
        mock_calc.assert_called_once()
        args, kwargs = mock_calc.call_args
        self.assertEqual(args[0], 50000)
        self.assertEqual(kwargs.get("salary_sacrifice"), 0)
        self.assertEqual(kwargs.get("other_income"), 0.0)
        self.assertEqual(kwargs.get("region"), "rest_of_uk")
        self.assertIsNone(kwargs.get("student_loan_plan"))
        self.assertFalse(kwargs.get("postgraduate_loan"))
        # has_child_benefit defaults to False when absent from config
        self.assertFalse(kwargs.get("has_child_benefit"))

    @patch("payday.command_line_interface.InsideIR35Calculator.calculate")
    @patch("builtins.input", side_effect=["n"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_run_once_inside_ir35_full_config(self, mock_stdout: StringIO, mock_input: MagicMock, mock_calc: MagicMock):
        """Inside IR35 with full config should skip all prompts."""
        from payday.models import SalaryBreakdown

        mock_calc.return_value = SalaryBreakdown(
            mode="Inside IR35",
            inputs={},
            steps=[],
            annual_take_home=0,
            display_take_home=0,
        )
        config = {
            "mode": "inside_ir35",
            "day_rate": 600,
            "start_date": "2026-04-06",
            "existing_income": 10000,
            "existing_dividends": 5000,
            "days_off": 25,
            "umbrella_margin": 25,
            "salary_sacrifice_enabled": False,
        }
        run_once(config)
        mock_calc.assert_called_once()
        kwargs: dict[str, Any] = mock_calc.call_args[1] if len(mock_calc.call_args) > 1 else {}
        self.assertEqual(kwargs.get("existing_dividends"), 5000)

    @patch("payday.command_line_interface.InsideIR35Calculator.calculate")
    @patch("builtins.input")
    @patch("sys.stdout", new_callable=StringIO)
    def test_run_once_inside_ir35_config_salary_sacrifice(
        self, mock_stdout: StringIO, mock_input: MagicMock, mock_calc: MagicMock
    ):
        """Inside IR35 config with salary sacrifice should use config value, not prompt."""
        from payday.models import SalaryBreakdown

        mock_calc.return_value = SalaryBreakdown(
            mode="Inside IR35",
            inputs={},
            steps=[],
            annual_take_home=0,
            display_take_home=0,
        )
        config = {
            "mode": "inside_ir35",
            "day_rate": 600,
            "start_date": "2026-04-06",
            "existing_income": 10000,
            "existing_dividends": 5000,
            "days_off": 25,
            "umbrella_margin": 25,
            "is_paystream": True,
            "salary_sacrifice_enabled": True,
            "monthly_salary_sacrifice": 2000,
            "income_target": 60000,
        }
        run_once(config)
        mock_calc.assert_called_once()
        kwargs: dict[str, Any] = mock_calc.call_args[1] if len(mock_calc.call_args) > 1 else {}
        self.assertEqual(kwargs.get("salary_sacrifice"), 24000)
        output = mock_stdout.getvalue()
        self.assertIn("Monthly salary sacrifice [ENTER=auto, or 'max'] (£): 2000", output)
        # input() should NOT be called (no interactive prompts)
        mock_input.assert_not_called()

    @patch("payday.command_line_interface.OutsideIR35Calculator.calculate")
    @patch("builtins.input", side_effect=["n"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_run_once_outside_ir35_full_config(
        self, mock_stdout: StringIO, mock_input: MagicMock, mock_calc: MagicMock
    ):
        """Outside IR35 with full config should skip all prompts."""
        from payday.models import SalaryBreakdown

        mock_calc.return_value = SalaryBreakdown(
            mode="Outside IR35",
            inputs={},
            steps=[],
            annual_take_home=0,
            display_take_home=0,
        )
        config = {
            "mode": "outside_ir35",
            "day_rate": 500,
            "start_date": True,
            "existing_income": True,
            "existing_dividends": True,
            "days_off": 25,
            "working_days": 200,
            "director_salary": True,
            "company_expenses": True,
            "director_pension": True,
            "retained_profit": True,
            "employment_allowance": False,
        }
        run_once(config)
        mock_calc.assert_called_once()

    @patch("payday.command_line_interface.OutsideIR35Calculator.calculate")
    @patch("builtins.input", side_effect=["n"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_run_once_outside_ir35_config_with_director_pension(
        self, mock_stdout: StringIO, mock_input: MagicMock, mock_calc: MagicMock
    ):
        """Config with director_pension set passes value without prompting."""
        from payday.models import SalaryBreakdown

        mock_calc.return_value = SalaryBreakdown(
            mode="Outside IR35",
            inputs={},
            steps=[],
            annual_take_home=0,
            display_take_home=0,
        )
        config = {
            "mode": "outside_ir35",
            "day_rate": 500,
            "start_date": True,
            "existing_income": True,
            "existing_dividends": True,
            "days_off": 25,
            "working_days": 200,
            "director_salary": True,
            "company_expenses": True,
            "director_pension": 25000,
            "retained_profit": True,
            "employment_allowance": False,
        }
        run_once(config)
        mock_calc.assert_called_once()
        _, kwargs = mock_calc.call_args
        self.assertEqual(kwargs.get("director_pension"), 25000)
        # No interactive prompts (all values from config)
        self.assertEqual(mock_input.call_count, 0)

    @patch("payday.command_line_interface.OutsideIR35Calculator.calculate")
    @patch(
        "builtins.input",
        side_effect=[
            "3",  # mode: Outside IR35
            "500",  # day rate
            "",  # start month (full year)
            "",  # other income (default 0)
            "",  # days off (default 25)
            "",  # accept default working days
            "n",  # region Scotland? [y/N] → no
            "",  # NI category [A]
            "",  # director salary (default £12,570)
            "",  # company expenses (default 0)
            "",  # director pension (default 0)
            "",  # retained profit (default 0)
            "n",  # employment allowance
            "n",  # VAT registered? → no
            "n",  # child benefit? [y/N]
            "",  # student loan plan (none)
            "n",  # postgraduate loan
        ],
    )
    @patch("sys.stdout", new_callable=StringIO)
    def test_run_once_mode3_director_pension_default(
        self, mock_stdout: StringIO, mock_input: MagicMock, mock_calc: MagicMock
    ):
        """Outside IR35: empty director pension prompt defaults to 0."""
        from payday.models import SalaryBreakdown

        mock_calc.return_value = SalaryBreakdown(
            mode="Outside IR35",
            inputs={},
            steps=[],
            annual_take_home=0,
            display_take_home=0,
        )
        run_once()
        mock_calc.assert_called_once()
        _, kwargs = mock_calc.call_args
        self.assertEqual(kwargs.get("director_pension"), 0)

    @patch("payday.command_line_interface.OutsideIR35Calculator.calculate")
    @patch(
        "builtins.input",
        side_effect=[
            "3",  # mode: Outside IR35
            "500",  # day rate
            "",  # start month (full year)
            "",  # other income (default 0)
            "",  # days off (default 25)
            "",  # accept default working days
            "n",  # region Scotland? [y/N] → no
            "",  # NI category [A]
            "",  # director salary (default £12,570)
            "",  # company expenses (default 0)
            "20000",  # director pension
            "",  # retained profit (default 0)
            "n",  # employment allowance
            "n",  # VAT registered? → no
            "n",  # child benefit? [y/N]
            "",  # student loan plan (none)
            "n",  # postgraduate loan
        ],
    )
    @patch("sys.stdout", new_callable=StringIO)
    def test_run_once_mode3_director_pension_entered(
        self, mock_stdout: StringIO, mock_input: MagicMock, mock_calc: MagicMock
    ):
        """Outside IR35: entered director pension is passed to calculator."""
        from payday.models import SalaryBreakdown

        mock_calc.return_value = SalaryBreakdown(
            mode="Outside IR35",
            inputs={},
            steps=[],
            annual_take_home=0,
            display_take_home=0,
        )
        run_once()
        mock_calc.assert_called_once()
        _, kwargs = mock_calc.call_args
        self.assertEqual(kwargs.get("director_pension"), 20000)

    @patch("payday.command_line_interface.OutsideIR35Calculator.calculate")
    @patch(
        "builtins.input",
        side_effect=[
            "3",  # mode: Outside IR35
            "500",  # day rate
            "",  # start month (full year)
            "",  # other income (default 0)
            "",  # days off (default 25)
            "",  # accept default working days
            "n",  # region Scotland? [y/N] → no
            "",  # NI category [A]
            "",  # director salary (default £12,570)
            "",  # company expenses (default 0)
            "60000",  # max director pension
            "",  # retained profit (default 0)
            "n",  # employment allowance
            "n",  # VAT registered? → no
            "n",  # child benefit? [y/N]
            "",  # student loan plan (none)
            "n",  # postgraduate loan
        ],
    )
    @patch("sys.stdout", new_callable=StringIO)
    def test_run_once_mode3_director_pension_max(
        self, mock_stdout: StringIO, mock_input: MagicMock, mock_calc: MagicMock
    ):
        """Outside IR35: max director pension (60000) passes through."""
        from payday.models import SalaryBreakdown

        mock_calc.return_value = SalaryBreakdown(
            mode="Outside IR35",
            inputs={},
            steps=[],
            annual_take_home=0,
            display_take_home=0,
        )
        run_once()
        mock_calc.assert_called_once()
        _, kwargs = mock_calc.call_args
        self.assertEqual(kwargs.get("director_pension"), 60000)


class TestMainErrorHandling(unittest.TestCase):
    @patch("payday.command_line_interface.run_once", side_effect=ValueError("boom"))
    @patch("sys.stdout", new_callable=StringIO)
    def test_main_value_error_exits_cleanly(self, mock_stdout: StringIO, mock_run_once: MagicMock):
        with self.assertRaises(SystemExit) as ctx:
            main()
        self.assertEqual(ctx.exception.code, 1)
        self.assertIn("Error: boom", mock_stdout.getvalue())


class TestMainModuleMissingConfig(unittest.TestCase):
    @patch("payday.__main__.payday_main")
    @patch("payday.__main__.select_contract")
    @patch("sys.argv", ["payday", "--config", "/nonexistent/payday-test.json"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_explicit_missing_config_exits_without_picker(
        self, mock_stdout: StringIO, mock_select: MagicMock, mock_payday_main: MagicMock
    ):
        from payday.__main__ import main as module_main

        with self.assertRaises(SystemExit) as ctx:
            module_main()
        self.assertEqual(ctx.exception.code, 1)
        mock_select.assert_not_called()
        mock_payday_main.assert_not_called()


if __name__ == "__main__":
    unittest.main()
