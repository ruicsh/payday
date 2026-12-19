import unittest
from datetime import date
from io import StringIO
from unittest.mock import MagicMock, patch

from payday.salary_sacrifice_prompts import prompt_salary_sacrifice


class TestPromptSalarySacrificeConfig(unittest.TestCase):
    @patch("sys.stdout", new_callable=StringIO)
    def test_prompt_salary_sacrifice_config_disabled(self, mock_stdout: StringIO):
        config = {"salary_sacrifice_enabled": False}
        result = prompt_salary_sacrifice(100_000, config=config)
        self.assertEqual(result, 0)

    @patch("sys.stdout", new_callable=StringIO)
    def test_prompt_salary_sacrifice_config_manual(self, mock_stdout: StringIO):
        config = {"salary_sacrifice_enabled": True, "monthly_salary_sacrifice": 2000}
        result = prompt_salary_sacrifice(100_000, config=config)
        self.assertEqual(result, 24000)

    @patch("sys.stdout", new_callable=StringIO)
    def test_prompt_salary_sacrifice_daily_manual(self, mock_stdout: StringIO):
        config = {"salary_sacrifice_enabled": True, "daily_salary_sacrifice": 50}
        result = prompt_salary_sacrifice(
            150_000,
            mode="inside_ir35",
            working_days=227,
            is_paystream=True,
            config=config,
        )
        self.assertEqual(result, 50 * 227)

    @patch("sys.stdout", new_callable=StringIO)
    def test_prompt_salary_sacrifice_daily_capped_at_60k(self, mock_stdout: StringIO):
        config = {"salary_sacrifice_enabled": True, "daily_salary_sacrifice": 300}
        result = prompt_salary_sacrifice(
            150_000,
            mode="inside_ir35",
            working_days=227,
            is_paystream=True,
            config=config,
        )
        self.assertEqual(result, 60_000)

    @patch("sys.stdout", new_callable=StringIO)
    def test_prompt_salary_sacrifice_daily_requires_paystream(self, mock_stdout: StringIO):
        config = {"salary_sacrifice_enabled": True, "daily_salary_sacrifice": 50}
        with self.assertRaises(ValueError):
            prompt_salary_sacrifice(
                150_000,
                mode="inside_ir35",
                working_days=227,
                is_paystream=False,
                config=config,
            )

    @patch("sys.stdout", new_callable=StringIO)
    def test_prompt_salary_sacrifice_daily_requires_working_days(self, mock_stdout: StringIO):
        config = {"salary_sacrifice_enabled": True, "daily_salary_sacrifice": 50}
        with self.assertRaises(ValueError):
            prompt_salary_sacrifice(
                150_000,
                mode="inside_ir35",
                is_paystream=True,
                config=config,
            )

    @patch("builtins.input", side_effect=[""])
    @patch("sys.stdout", new_callable=StringIO)
    def test_prompt_salary_sacrifice_daily_auto(self, mock_stdout: StringIO, mock_input: MagicMock):
        config = {
            "salary_sacrifice_enabled": True,
            "daily_salary_sacrifice": "auto",
            "income_target": False,
        }
        result = prompt_salary_sacrifice(
            150_000,
            mode="inside_ir35",
            annual_margin=5_000,
            admin_charge=1_000,
            is_paystream=True,
            config=config,
        )
        self.assertEqual(result, 60_000)
        mock_input.assert_not_called()
        output = mock_stdout.getvalue()
        self.assertIn("Daily salary sacrifice", output)

    @patch("sys.stdout", new_callable=StringIO)
    def test_prompt_salary_sacrifice_daily_max(self, mock_stdout: StringIO):
        config = {"salary_sacrifice_enabled": True, "daily_salary_sacrifice": "max"}
        result = prompt_salary_sacrifice(
            150_000,
            mode="inside_ir35",
            annual_margin=5_000,
            admin_charge=1_000,
            is_paystream=True,
            config=config,
        )
        self.assertEqual(result, 60_000)

    @patch("sys.stdout", new_callable=StringIO)
    def test_prompt_salary_sacrifice_daily_true_triggers_auto(self, mock_stdout: StringIO):
        config = {
            "salary_sacrifice_enabled": True,
            "daily_salary_sacrifice": True,
            "income_target": False,
        }
        result = prompt_salary_sacrifice(
            150_000,
            mode="inside_ir35",
            annual_margin=5_000,
            admin_charge=1_000,
            is_paystream=True,
            config=config,
        )
        self.assertEqual(result, 60_000)

    @patch("sys.stdout", new_callable=StringIO)
    def test_prompt_salary_sacrifice_both_monthly_and_daily_conflict(self, mock_stdout: StringIO):
        config = {
            "salary_sacrifice_enabled": True,
            "monthly_salary_sacrifice": 2000,
            "daily_salary_sacrifice": 50,
        }
        with self.assertRaises(ValueError):
            prompt_salary_sacrifice(
                150_000,
                mode="inside_ir35",
                working_days=227,
                is_paystream=True,
                config=config,
            )

    @patch("sys.stdout", new_callable=StringIO)
    def test_prompt_salary_sacrifice_config_max(self, mock_stdout: StringIO):
        config = {"salary_sacrifice_enabled": True, "monthly_salary_sacrifice": "max"}
        result = prompt_salary_sacrifice(150_000, config=config)
        self.assertEqual(result, 60_000)

    @patch("builtins.input", side_effect=[""])
    @patch("sys.stdout", new_callable=StringIO)
    def test_prompt_salary_sacrifice_config_auto(self, mock_stdout: StringIO, mock_input: MagicMock):
        config = {"salary_sacrifice_enabled": True, "monthly_salary_sacrifice": "auto"}
        result = prompt_salary_sacrifice(150_000, config=config)
        self.assertEqual(result, 50_000)

    @patch("builtins.input", side_effect=[""])
    @patch("sys.stdout", new_callable=StringIO)
    def test_prompt_salary_sacrifice_config_true_triggers_auto(self, mock_stdout: StringIO, mock_input: MagicMock):
        config = {"salary_sacrifice_enabled": True, "monthly_salary_sacrifice": True}
        result = prompt_salary_sacrifice(150_000, config=config)
        self.assertEqual(result, 50_000)
        output = mock_stdout.getvalue()
        self.assertIn("auto", output)

    @patch("builtins.input", side_effect=[""])
    @patch("sys.stdout", new_callable=StringIO)
    def test_prompt_salary_sacrifice_config_auto_with_cap_true(self, mock_stdout: StringIO, mock_input: MagicMock):
        config = {
            "salary_sacrifice_enabled": True,
            "monthly_salary_sacrifice": "auto",
            "income_target": True,
        }
        result = prompt_salary_sacrifice(150_000, config=config)
        self.assertEqual(result, 50_000)
        mock_input.assert_called_once_with("Taxable income cap [£100,000]: ")

    @patch("builtins.input", side_effect=["80000"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_prompt_salary_sacrifice_config_auto_cap_none_prompts(self, mock_stdout: StringIO, mock_input: MagicMock):
        """Config with monthly_salary_sacrifice='auto' and no cap should prompt."""
        config = {
            "salary_sacrifice_enabled": True,
            "monthly_salary_sacrifice": "auto",
        }
        result = prompt_salary_sacrifice(150_000, config=config)
        self.assertEqual(result, 60_000)
        mock_input.assert_called_once_with("Taxable income cap [£100,000]: ")

    @patch("builtins.input", side_effect=[""])
    @patch("sys.stdout", new_callable=StringIO)
    def test_prompt_salary_sacrifice_config_auto_no_target_paye(self, mock_stdout: StringIO, mock_input: MagicMock):
        """income_target=false with auto should max out pension (no prompt)."""
        config = {
            "salary_sacrifice_enabled": True,
            "monthly_salary_sacrifice": "auto",
            "income_target": False,
        }
        result = prompt_salary_sacrifice(150_000, config=config)
        self.assertEqual(result, 60_000)
        mock_input.assert_not_called()
        output = mock_stdout.getvalue()
        self.assertIn("Income target: none", output)

    @patch("builtins.input", side_effect=[""])
    @patch("sys.stdout", new_callable=StringIO)
    def test_prompt_salary_sacrifice_config_auto_no_target_inside_ir35(
        self, mock_stdout: StringIO, mock_input: MagicMock
    ):
        """income_target=false with auto should max out within budget (IR35)."""
        config = {
            "salary_sacrifice_enabled": True,
            "monthly_salary_sacrifice": "auto",
            "income_target": False,
        }
        result = prompt_salary_sacrifice(
            150_000,
            mode="inside_ir35",
            annual_margin=5_000,
            admin_charge=1_000,
            config=config,
        )
        self.assertEqual(result, 60_000)
        mock_input.assert_not_called()


class TestPromptSalarySacrificeInteractive(unittest.TestCase):
    @patch("builtins.input", side_effect=["n"])
    def test_salary_sacrifice_no_lowercase(self, mock_input: MagicMock):
        """Entering 'n' returns 0."""
        result = prompt_salary_sacrifice(0)
        self.assertEqual(result, 0)

    @patch("builtins.input", side_effect=["N"])
    def test_salary_sacrifice_no_uppercase(self, mock_input: MagicMock):
        """Entering 'N' returns 0."""
        result = prompt_salary_sacrifice(0)
        self.assertEqual(result, 0)

    @patch("builtins.input", side_effect=[""])
    def test_salary_sacrifice_default_no(self, mock_input: MagicMock):
        """Empty input returns 0 (defaults to no)."""
        result = prompt_salary_sacrifice(0)
        self.assertEqual(result, 0)

    @patch("builtins.input", side_effect=["y", "5000"])
    def test_salary_sacrifice_yes_with_amount(self, mock_input: MagicMock):
        """Entering 'y' then a monthly amount; result is annual (×12)."""
        result = prompt_salary_sacrifice(150_000)
        self.assertEqual(result, 60000)  # 5000 × 12

    @patch("builtins.input", side_effect=["y", "6001"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_salary_sacrifice_manual_capped_at_60k(self, mock_stdout: StringIO, mock_input: MagicMock):
        """Monthly amount exceeding £60k/yr gets capped at £60k with warning."""
        result = prompt_salary_sacrifice(150_000)
        self.assertEqual(result, 60_000)
        self.assertIn("capped", mock_stdout.getvalue())

    @patch("builtins.input", side_effect=["y", "abc", "3000"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_salary_sacrifice_retry_on_invalid(self, mock_stdout: StringIO, mock_input: MagicMock):
        """Entering non-numeric amount retries and accepts valid input."""
        result = prompt_salary_sacrifice(150_000)
        self.assertEqual(result, 36000)  # 3000 × 12
        self.assertIn("Error: Please enter a whole number", mock_stdout.getvalue())

    @patch("builtins.input", side_effect=["yes"])
    def test_salary_sacrifice_not_strict_y(self, mock_input: MagicMock):
        """'yes' is not 'y', so it returns 0 (only bare 'y' counts)."""
        result = prompt_salary_sacrifice(0)
        self.assertEqual(result, 0)

    @patch("builtins.input", side_effect=["y", "4350"])
    def test_salary_sacrifice_partial_year(self, mock_input: MagicMock):
        """Partial-year contract: monthly sacrifice × contract months, not 12."""
        result = prompt_salary_sacrifice(0, start_date=date(2026, 8, 1))
        self.assertEqual(result, 34800)  # 4350 × 8, not 4350 × 12

    @patch("builtins.input", side_effect=["y", "", ""])
    @patch("sys.stdout", new_callable=StringIO)
    def test_salary_sacrifice_auto_calc_paye(self, mock_stdout: StringIO, mock_input: MagicMock):
        """ENTER on amount → auto-calc mode: 150k with default cap → 50k/yr."""
        result = prompt_salary_sacrifice(150_000, mode="paye")
        self.assertEqual(result, 50_000)
        output = mock_stdout.getvalue()
        self.assertIn("Auto-calculated", output)
        self.assertIn("£50,000/yr", output)
        self.assertIn("£4,166/mo", output)

    @patch("builtins.input", side_effect=["y", "", ""])
    @patch("sys.stdout", new_callable=StringIO)
    def test_salary_sacrifice_auto_calc_below_cap(self, mock_stdout: StringIO, mock_input: MagicMock):
        """Auto-calc when gross is already below cap: prints info and returns 0."""
        result = prompt_salary_sacrifice(50_000, mode="paye")
        self.assertEqual(result, 0)
        output = mock_stdout.getvalue()
        self.assertIn("already at or below the cap", output)

    @patch("builtins.input", side_effect=["y", "", "80000"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_salary_sacrifice_auto_calc_custom_cap(self, mock_stdout: StringIO, mock_input: MagicMock):
        """Auto-calc with a custom cap of £80k instead of default £100k."""
        result = prompt_salary_sacrifice(130_000, mode="paye")
        self.assertEqual(result, 50_000)

    @patch("builtins.input", side_effect=["y", "", "", ""])
    @patch("sys.stdout", new_callable=StringIO)
    def test_salary_sacrifice_auto_calc_inside_ir35(self, mock_stdout: StringIO, mock_input: MagicMock):
        """Auto-calc for Inside IR35: 144k assignment, 1200 margin, 100k cap."""
        result = prompt_salary_sacrifice(
            144_000,
            mode="inside_ir35",
            annual_margin=1200,
        )
        self.assertEqual(result, 28_050)
        output = mock_stdout.getvalue()
        self.assertIn("Auto-calculated", output)

    @patch("builtins.input", side_effect=["y", "", ""])
    @patch("sys.stdout", new_callable=StringIO)
    def test_salary_sacrifice_auto_calc_capped_at_60k(self, mock_stdout: StringIO, mock_input: MagicMock):
        """Auto-calc: 160k gross, 100k cap → capped at £60k with warning (no taper)."""
        result = prompt_salary_sacrifice(160_000, mode="paye")
        self.assertEqual(result, 60_000)
        output = mock_stdout.getvalue()
        self.assertIn("capped", output)

    @patch("builtins.input", side_effect=["y", "", ""])
    @patch("sys.stdout", new_callable=StringIO)
    def test_salary_sacrifice_auto_calc_capped_tapered(self, mock_stdout: StringIO, mock_input: MagicMock):
        """Auto-calc: 300k gross, 100k cap → capped to tapered AA (£40,000) with warning."""
        result = prompt_salary_sacrifice(300_000, mode="paye")
        self.assertEqual(result, 40_000)
        output = mock_stdout.getvalue()
        self.assertIn("tapered", output.lower())
        self.assertIn("40,000", output)

    @patch("builtins.input", side_effect=["y", "max"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_salary_sacrifice_max_paye(self, mock_stdout: StringIO, mock_input: MagicMock):
        """Typing 'max' on PAYE with salary > 60k returns 60k (the cap)."""
        result = prompt_salary_sacrifice(150_000, mode="paye")
        self.assertEqual(result, 60_000)
        output = mock_stdout.getvalue()
        self.assertIn("Maximum sacrifice", output)
        self.assertIn("£60,000/yr", output)
        self.assertIn("£5,000/mo", output)

    @patch("builtins.input", side_effect=["y", "max"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_salary_sacrifice_max_paye_below_cap(self, mock_stdout: StringIO, mock_input: MagicMock):
        """Typing 'max' on PAYE with salary < 60k returns the full salary."""
        result = prompt_salary_sacrifice(30_000, mode="paye")
        self.assertEqual(result, 30_000)
        output = mock_stdout.getvalue()
        self.assertIn("Maximum sacrifice", output)

    @patch("builtins.input", side_effect=["y", "MAX"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_salary_sacrifice_max_case_insensitive(self, mock_stdout: StringIO, mock_input: MagicMock):
        """Typing 'MAX' (uppercase) also triggers max mode."""
        result = prompt_salary_sacrifice(150_000, mode="paye")
        self.assertEqual(result, 60_000)

    @patch("builtins.input", side_effect=["y", "", "max"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_salary_sacrifice_max_inside_ir35(self, mock_stdout: StringIO, mock_input: MagicMock):
        """Typing 'max' on Inside IR35 with enough budget returns 60k."""
        result = prompt_salary_sacrifice(144_000, mode="inside_ir35", annual_margin=1200)
        self.assertEqual(result, 60_000)
        output = mock_stdout.getvalue()
        self.assertIn("Maximum sacrifice", output)

    @patch("builtins.input", side_effect=["y", "max"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_salary_sacrifice_max_partial_year(self, mock_stdout: StringIO, mock_input: MagicMock):
        """Partial-year contract: annual max still 60k, monthly = 60k / contract_months."""
        result = prompt_salary_sacrifice(150_000, mode="paye", start_date=date(2026, 8, 1))
        self.assertEqual(result, 60_000)
        output = mock_stdout.getvalue()
        self.assertIn("£7,500/mo", output)  # 60000 / 8 = 7500

    @patch("builtins.input", side_effect=["y", "d", "50"])
    def test_salary_sacrifice_manual_daily_amount(self, mock_input: MagicMock):
        """Manual daily: y → daily → 50/day × 227 days = annual."""
        result = prompt_salary_sacrifice(150_000, mode="inside_ir35", working_days=227)
        self.assertEqual(result, 50 * 227)
        self.assertEqual(result.frequency, "daily")

    @patch("builtins.input", side_effect=["y", "d", "100"])
    def test_salary_sacrifice_manual_daily_generic_umbrella(self, mock_input: MagicMock):
        """Manual daily works for any Inside IR35 umbrella, not just PayStream."""
        result = prompt_salary_sacrifice(
            150_000,
            mode="inside_ir35",
            working_days=227,
            is_paystream=False,
        )
        self.assertEqual(result, 100 * 227)
        self.assertEqual(result.frequency, "daily")

    @patch("builtins.input", side_effect=["y", "d", "500"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_salary_sacrifice_manual_daily_capped_at_60k(self, mock_stdout: StringIO, mock_input: MagicMock):
        """Daily amount exceeding £60k/yr is capped with per-day warning."""
        result = prompt_salary_sacrifice(150_000, mode="inside_ir35", working_days=227)
        self.assertEqual(result, 60_000)
        self.assertEqual(result.frequency, "daily")
        output = mock_stdout.getvalue()
        self.assertIn("capped", output)
        self.assertIn("/day", output)

    @patch("builtins.input", side_effect=["y", "d", "max"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_salary_sacrifice_manual_daily_max(self, mock_stdout: StringIO, mock_input: MagicMock):
        """Max with daily frequency returns 60k and shows per-day figure."""
        result = prompt_salary_sacrifice(
            150_000,
            mode="inside_ir35",
            working_days=227,
            annual_margin=5_000,
            admin_charge=1_000,
        )
        self.assertEqual(result, 60_000)
        self.assertEqual(result.frequency, "daily")
        output = mock_stdout.getvalue()
        self.assertIn("Maximum sacrifice", output)
        self.assertIn("/day", output)

    @patch("builtins.input", side_effect=["y", "d", "", ""])
    @patch("sys.stdout", new_callable=StringIO)
    def test_salary_sacrifice_manual_daily_auto(self, mock_stdout: StringIO, mock_input: MagicMock):
        """Auto with daily frequency calculates correctly and shows per-day."""
        result = prompt_salary_sacrifice(
            144_000,
            mode="inside_ir35",
            annual_margin=1_200,
            working_days=227,
        )
        # 144k assignment, 1.2k margin, 100k cap → known annual 28,050
        self.assertEqual(result, 28_050)
        self.assertEqual(result.frequency, "daily")
        output = mock_stdout.getvalue()
        self.assertIn("Auto-calculated", output)
        self.assertIn("/day", output)

    @patch("builtins.input", side_effect=["y", "m", "2000"])
    def test_salary_sacrifice_manual_monthly_explicit(self, mock_input: MagicMock):
        """Explicit monthly choice: y → monthly → 2000/mo × 12 = annual."""
        result = prompt_salary_sacrifice(150_000, mode="inside_ir35", working_days=227)
        self.assertEqual(result, 2000 * 12)
        self.assertEqual(result.frequency, "monthly")

    @patch("builtins.input", side_effect=["y", "", "2000"])
    def test_salary_sacrifice_manual_empty_frequency_defaults_monthly(self, mock_input: MagicMock):
        """Empty frequency input defaults to monthly."""
        result = prompt_salary_sacrifice(150_000, mode="inside_ir35", working_days=227)
        self.assertEqual(result, 2000 * 12)
        self.assertEqual(result.frequency, "monthly")

    @patch("builtins.input", side_effect=["y", "x", "d", "50"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_salary_sacrifice_manual_daily_invalid_frequency_retry(self, mock_stdout: StringIO, mock_input: MagicMock):
        """Invalid frequency input retries until valid daily."""
        result = prompt_salary_sacrifice(150_000, mode="inside_ir35", working_days=227)
        self.assertEqual(result, 50 * 227)
        self.assertEqual(result.frequency, "daily")
        output = mock_stdout.getvalue()
        self.assertIn("Error: Enter 'm' for monthly or 'd' for daily.", output)

    @patch("builtins.input", side_effect=["y", "d"])
    def test_salary_sacrifice_manual_daily_requires_working_days(self, mock_input: MagicMock):
        """Daily manual without working_days raises ValueError."""
        with self.assertRaises(ValueError):
            prompt_salary_sacrifice(150_000, mode="inside_ir35", working_days=None)

    def test_sacrifice_choice_is_int_subclass(self):
        """SacrificeChoice behaves as int while carrying frequency."""
        from payday.salary_sacrifice_prompts import SacrificeChoice

        choice = SacrificeChoice(50_000, "daily")
        self.assertEqual(choice, 50_000)
        self.assertEqual(choice.frequency, "daily")
        self.assertIsInstance(choice, int)
        daily = SacrificeChoice(10 * 227, "daily")
        self.assertEqual(int(daily), 10 * 227)
        self.assertEqual(SacrificeChoice(2000 * 12, "monthly").frequency, "monthly")

    @patch("builtins.input", side_effect=["y", "5000"])
    def test_salary_sacrifice_paye_manual_no_frequency_prompt(self, mock_input: MagicMock):
        """PAYE manual path does not prompt for daily/monthly frequency."""
        result = prompt_salary_sacrifice(150_000, mode="paye")
        self.assertEqual(result, 5000 * 12)
        self.assertEqual(result.frequency, "monthly")
        # Only two prompts: y/N and amount — ensure no extra call
        self.assertEqual(mock_input.call_count, 2)


class TestPromptSalarySacrificeBounds(unittest.TestCase):
    @patch("sys.stdout", new_callable=StringIO)
    def test_config_numeric_inside_capped_to_budget(self, mock_stdout: StringIO):
        config = {"salary_sacrifice_enabled": True, "monthly_salary_sacrifice": 6000}
        result = prompt_salary_sacrifice(
            48000,
            mode="inside_ir35",
            working_days=227,
            annual_margin=1200,
            config=config,
        )
        self.assertEqual(int(result), 48000 - 1200 - 1)

    @patch("sys.stdout", new_callable=StringIO)
    def test_config_negative_sacrifice_raises(self, mock_stdout: StringIO):
        config = {"salary_sacrifice_enabled": True, "monthly_salary_sacrifice": -500}
        with self.assertRaises(ValueError):
            prompt_salary_sacrifice(100000, mode="paye", config=config)

    @patch("builtins.input", side_effect=["y", "1000"])
    @patch("sys.stdout", new_callable=StringIO)
    def test_enabled_with_null_amount_asks_yes_no_then_amount(self, mock_stdout: StringIO, mock_input: MagicMock):
        config = {"salary_sacrifice_enabled": True, "monthly_salary_sacrifice": None}
        result = prompt_salary_sacrifice(100000, mode="paye", config=config)
        self.assertEqual(int(result), 12000)
        self.assertEqual(result.frequency, "monthly")
        # Config-enabled with no amount still asks the y/N question first.
        self.assertIn("Would you like to make a salary sacrifice", mock_input.call_args_list[0].args[0])


if __name__ == "__main__":
    unittest.main()
