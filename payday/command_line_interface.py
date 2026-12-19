from __future__ import annotations

import sys

from payday.calculators.inside_ir35 import InsideIR35Calculator
from payday.calculators.outside_ir35 import OutsideIR35Calculator
from payday.calculators.pay_as_you_earn import PAYECalculator
from payday.calculators.sole_trader import SoleTraderCalculator
from payday.config import VALID_MODES, ConfigDict
from payday.formatters import format_breakdown
from payday.models import AnySalaryBreakdown
from payday.prompts import (
    prompt_employment_allowance,
    prompt_existing_dividends,
    prompt_existing_income,
    prompt_existing_self_employment,
    prompt_has_child_benefit,
    prompt_int,
    prompt_is_first_year_sole_trader,
    prompt_ni_category,
    prompt_num_children,
    prompt_other_income,
    prompt_paystream,
    prompt_pension_method,
    prompt_region,
    prompt_start_date,
    prompt_student_loan,
    prompt_vat_flat_rate,
    prompt_vat_registered,
    prompt_vat_scheme,
    prompt_working_days,
)
from payday.salary_sacrifice_prompts import prompt_salary_sacrifice
from payday.tax_years import DEFAULT_TAX_YEAR, TAX_YEARS, TaxYear


def _tax_year_from_config(config: ConfigDict | None) -> TaxYear:
    """Resolve the tax year from config, defaulting to ``DEFAULT_TAX_YEAR``.

    Args:
        config: Optional config dict; ``tax_year`` holds a label from
            ``TAX_YEARS`` (validated at load time by ``load_config``).

    Returns:
        The resolved ``TaxYear``.

    Raises:
        ValueError: If ``tax_year`` is present but not a known label.
    """
    if not config:
        return DEFAULT_TAX_YEAR
    label = config.get("tax_year")
    if label is None:
        return DEFAULT_TAX_YEAR
    matched = TAX_YEARS.get(label) if isinstance(label, str) else None
    if matched is None:
        raise ValueError(f"tax_year must be one of {sorted(TAX_YEARS)}, got '{label}'")
    return matched


def select_mode(config: ConfigDict | None = None) -> int:
    """Display mode menu and return 1, 2, 3, or 4.

    Args:
        config: Optional config dict. ``mode`` (name or number) is
            resolved via ``VALID_MODES`` and echoed when present;
            otherwise the menu is shown and the user is prompted.

    Returns:
        Mode number: 1 (Regular PAYE), 2 (Inside IR35 (Umbrella)),
        3 (Outside IR35 (Ltd Co)), or 4 (Sole Trader (Self-Employed)).
    """
    if config and config.get("mode") is not None:
        raw = config["mode"]
        mode = VALID_MODES[raw] if isinstance(raw, str) else raw
        print(f"\nChoice [1/2/3/4]: {mode}")
        return mode

    print("\n╔═══════════════════════════════════════╗")
    print("║      Payday - UK Salary Calculator    ║")
    print(f"║            {_tax_year_from_config(config).label} Tax Year           ║")
    print("╚═══════════════════════════════════════╝")
    print("\nSelect calculation mode:")
    print("  [1] Regular PAYE")
    print("  [2] Inside IR35 (Umbrella)")
    print("  [3] Outside IR35 (Ltd Co)")
    print("  [4] Sole Trader (Self-Employed)")

    return prompt_int("\nChoice [1/2/3/4]", min_val=1, max_val=4)


def _print_taper_cap_note(
    breakdown: AnySalaryBreakdown,
    requested: int,
    key: str,
    label: str,
) -> None:
    """Surface calculator-side tapered-AA capping (estimate drift safety net).

    Prints a note only when the breakdown records a tapered Annual
    Allowance and the stored ``key`` input differs from ``requested``.

    Args:
        breakdown: Calculated breakdown carrying ``annual_allowance``
            and ``inputs``.
        requested: Originally requested amount (£/yr) for ``key``.
        key: ``breakdown.inputs`` key holding the capped amount.
        label: Display label used in the printed note.
    """
    aa = breakdown.annual_allowance
    if aa and aa.tapered and breakdown.inputs.get(key) is not None and breakdown.inputs[key] != requested:
        print(
            f"Note: {label} capped to tapered Annual Allowance "
            f"£{breakdown.inputs[key]:,}/yr "
            f"(requested £{requested:,})."
        )


def _run_paye(config: ConfigDict | None = None, tax_year: TaxYear = DEFAULT_TAX_YEAR) -> AnySalaryBreakdown:
    """Collect PAYE inputs, calculate the breakdown, and surface any tapered-cap note.

    Args:
        config: Optional config dict supplying prompt values without
            interactive prompting (keys as read by the prompt helpers:
            ``region``, ``ni_category``, ``salary``, ``other_income``,
            ``has_child_benefit``, ``num_children``, the salary
            sacrifice keys, ``pension_method``, ``student_loan_plan``,
            ``postgraduate_loan``). ``None`` prompts interactively.
        tax_year: Tax year for rates, allowances, and prompts.
            Defaults to ``DEFAULT_TAX_YEAR``.

    Returns:
        Calculated PAYE salary breakdown.
    """
    print("\n═══════════════════════════════════════")
    print("  Regular PAYE")
    print("═══════════════════════════════════════")
    region = prompt_region(config)
    ni_category = prompt_ni_category(config)
    salary = prompt_int(
        "Enter your annual gross salary (£)",
        min_val=0,
        config_value=config.get("salary") if config else None,
    )
    other_income = prompt_other_income(config)
    has_child_benefit = prompt_has_child_benefit(config)
    num_children = prompt_num_children(config, has_child_benefit=has_child_benefit)
    salary_sacrifice = prompt_salary_sacrifice(
        salary,
        mode="paye",
        other_income=other_income,
        has_child_benefit=has_child_benefit,
        config=config,
        tax_year=tax_year,
    )
    pension_method = prompt_pension_method(config)
    student_loan_plan, postgraduate_loan = prompt_student_loan(config)
    breakdown = PAYECalculator.calculate(
        salary,
        salary_sacrifice=int(salary_sacrifice),
        other_income=other_income,
        region=region,
        student_loan_plan=student_loan_plan,
        postgraduate_loan=postgraduate_loan,
        has_child_benefit=has_child_benefit,
        num_children=num_children,
        pension_method=pension_method,
        ni_category=ni_category,
        tax_year=tax_year,
    )
    _print_taper_cap_note(breakdown, int(salary_sacrifice), "salary_sacrifice", "Salary sacrifice")
    return breakdown


def _run_inside_ir35(config: ConfigDict | None = None, tax_year: TaxYear = DEFAULT_TAX_YEAR) -> AnySalaryBreakdown:
    """Collect Inside IR35 umbrella inputs, calculate the breakdown, and surface any tapered-cap note.

    Args:
        config: Optional config dict supplying prompt values without
            interactive prompting (keys as read by the prompt helpers:
            ``day_rate``, ``start_date``, ``existing_income``,
            ``existing_dividends``, ``other_income``, ``working_days``,
            ``days_off``, ``umbrella_margin``, ``is_paystream``,
            ``region``, ``ni_category``, ``has_child_benefit``,
            ``num_children``, ``student_loan_plan``,
            ``postgraduate_loan``, ``pension_method``, and the salary
            sacrifice keys). ``None`` prompts interactively.
        tax_year: Tax year for rates, allowances, and prompts.
            Defaults to ``DEFAULT_TAX_YEAR``.

    Returns:
        Calculated Inside IR35 salary breakdown.
    """
    print("\n═══════════════════════════════════════")
    print("  Inside IR35 (Umbrella Company)")
    print("═══════════════════════════════════════")
    day_rate = prompt_int(
        "Enter your day rate (£)",
        min_val=1,
        config_value=config.get("day_rate") if config else None,
    )
    start_date = prompt_start_date(config, tax_year=tax_year)
    existing_income = prompt_existing_income(start_date, config)
    existing_dividends = prompt_existing_dividends(start_date, config)
    other_income = prompt_other_income(config)

    net_working_days, _ = prompt_working_days(start_date, config, tax_year=tax_year)
    margin = prompt_int(
        "Umbrella weekly margin (£)",
        default=25,
        min_val=0,
        config_value=config.get("umbrella_margin") if config else None,
    )
    is_paystream = prompt_paystream(config)
    region = prompt_region(config)
    ni_category = prompt_ni_category(config)
    has_child_benefit = prompt_has_child_benefit(config)
    num_children = prompt_num_children(config, has_child_benefit=has_child_benefit)
    student_loan_plan, postgraduate_loan = prompt_student_loan(config)

    weeks = net_working_days / 5
    annual_margin = round(margin * weeks)

    annual_assignment = day_rate * net_working_days

    annual_admin_charge = round(tax_year.paystream_admin_charge_weekly * weeks) if is_paystream else 0

    pension_method = prompt_pension_method(config)
    sacrifice_choice = prompt_salary_sacrifice(
        annual_assignment,
        mode="inside_ir35",
        start_date=start_date,
        working_days=net_working_days,
        annual_margin=annual_margin,
        admin_charge=annual_admin_charge,
        is_paystream=is_paystream,
        existing_income=existing_income,
        existing_dividends=existing_dividends,
        other_income=other_income,
        has_child_benefit=has_child_benefit,
        config=config,
        tax_year=tax_year,
    )
    breakdown = InsideIR35Calculator.calculate(
        day_rate,
        net_working_days,
        margin,
        start_date,
        existing_income,
        existing_dividends=existing_dividends,
        other_income=other_income,
        salary_sacrifice=int(sacrifice_choice),
        is_paystream=is_paystream,
        sacrifice_frequency=sacrifice_choice.frequency,
        effective_days=net_working_days,
        region=region,
        student_loan_plan=student_loan_plan,
        postgraduate_loan=postgraduate_loan,
        has_child_benefit=has_child_benefit,
        num_children=num_children,
        pension_method=pension_method,
        ni_category=ni_category,
        tax_year=tax_year,
    )
    _print_taper_cap_note(breakdown, int(sacrifice_choice), "salary_sacrifice", "Salary sacrifice")
    return breakdown


def _run_outside_ir35(config: ConfigDict | None = None, tax_year: TaxYear = DEFAULT_TAX_YEAR) -> AnySalaryBreakdown:
    """Collect Outside IR35 (limited company) inputs, calculate the breakdown, and surface any tapered-cap note.

    Args:
        config: Optional config dict supplying prompt values without
            interactive prompting (keys as read by the prompt helpers:
            ``day_rate``, ``start_date``, ``existing_income``,
            ``existing_dividends``, ``other_income``, ``working_days``,
            ``days_off``, ``region``, ``ni_category``,
            ``director_salary``, ``company_expenses``,
            ``director_pension``, ``retained_profit``,
            ``employment_allowance``, ``vat_registered``,
            ``vat_scheme``, ``vat_flat_rate``, ``has_child_benefit``,
            ``num_children``, ``student_loan_plan``,
            ``postgraduate_loan``). ``None`` prompts interactively.
        tax_year: Tax year for rates, allowances, and prompts.
            Defaults to ``DEFAULT_TAX_YEAR``.

    Returns:
        Calculated Outside IR35 salary breakdown.
    """
    print("\n═══════════════════════════════════════")
    print("  Outside IR35 (Limited Company)")
    print("═══════════════════════════════════════")
    day_rate = prompt_int(
        "Enter your day rate (£)",
        min_val=1,
        config_value=config.get("day_rate") if config else None,
    )
    start_date = prompt_start_date(config, tax_year=tax_year)
    existing_income = prompt_existing_income(start_date, config)
    existing_dividends = prompt_existing_dividends(start_date, config)
    other_income = prompt_other_income(config)

    net_working_days, _ = prompt_working_days(start_date, config, tax_year=tax_year)

    region = prompt_region(config)
    ni_category = prompt_ni_category(config)
    director_salary = prompt_int(
        "Director salary (£)",
        default=12_570,
        min_val=0,
        config_value=config.get("director_salary") if config else None,
    )
    company_expenses = prompt_int(
        "Annual company expenses (accountancy, insurance, etc.) (£)",
        default=0,
        min_val=0,
        config_value=config.get("company_expenses") if config else None,
    )
    director_pension = prompt_int(
        "Director pension contribution (£)",
        default=0,
        min_val=0,
        max_val=tax_year.annual_allowance,
        config_value=config.get("director_pension") if config else None,
    )
    retained_profit = prompt_int(
        "Profit retained in company (£)",
        default=0,
        min_val=0,
        config_value=config.get("retained_profit") if config else None,
    )
    employment_allowance = prompt_employment_allowance(config)
    vat_registered = prompt_vat_registered(config)
    vat_scheme = prompt_vat_scheme(config, vat_registered=vat_registered)
    vat_flat_rate = prompt_vat_flat_rate(config, vat_scheme=vat_scheme, tax_year=tax_year)
    has_child_benefit = prompt_has_child_benefit(config)
    num_children = prompt_num_children(config, has_child_benefit=has_child_benefit)
    student_loan_plan, postgraduate_loan = prompt_student_loan(config)

    breakdown = OutsideIR35Calculator.calculate(
        day_rate,
        net_working_days,
        start_date,
        existing_income,
        existing_dividends=existing_dividends,
        other_income=other_income,
        effective_days=net_working_days,
        director_salary=director_salary,
        director_pension=director_pension,
        company_expenses=company_expenses,
        retained_profit=retained_profit,
        employment_allowance=employment_allowance,
        vat_registered=vat_registered,
        vat_scheme=vat_scheme,
        vat_flat_rate=vat_flat_rate,
        region=region,
        student_loan_plan=student_loan_plan,
        postgraduate_loan=postgraduate_loan,
        has_child_benefit=has_child_benefit,
        num_children=num_children,
        ni_category=ni_category,
        tax_year=tax_year,
    )
    _print_taper_cap_note(breakdown, director_pension, "director_pension", "Director pension")
    return breakdown


def _run_sole_trader(config: ConfigDict | None = None, tax_year: TaxYear = DEFAULT_TAX_YEAR) -> AnySalaryBreakdown:
    """Collect sole-trader inputs, calculate the breakdown, and surface any tapered-cap note.

    Args:
        config: Optional config dict supplying prompt values without
            interactive prompting (keys as read by the prompt helpers:
            ``day_rate``, ``start_date``, ``existing_income``,
            ``existing_self_employment``, ``other_income``,
            ``working_days``, ``days_off``, ``business_expenses``,
            ``personal_pension``, ``region``, ``has_child_benefit``,
            ``num_children``, ``student_loan_plan``,
            ``postgraduate_loan``, ``is_first_year_sole_trader``).
            ``None`` prompts interactively.
        tax_year: Tax year for rates, allowances, and prompts.
            Defaults to ``DEFAULT_TAX_YEAR``.

    Returns:
        Calculated sole trader salary breakdown.
    """
    print("\n═══════════════════════════════════════")
    print("  Sole Trader (Self-Employed)")
    print("═══════════════════════════════════════")
    day_rate = prompt_int(
        "Enter your day rate (£)",
        min_val=1,
        config_value=config.get("day_rate") if config else None,
    )
    start_date = prompt_start_date(config, tax_year=tax_year)
    existing_income = prompt_existing_income(start_date, config)
    existing_self_employment = prompt_existing_self_employment(start_date, config)
    other_income = prompt_other_income(config)

    net_working_days, _ = prompt_working_days(start_date, config, tax_year=tax_year)

    business_expenses = prompt_int(
        "Annual business expenses (£)",
        default=0,
        min_val=0,
        config_value=config.get("business_expenses") if config else None,
    )
    personal_pension = prompt_int(
        "Personal pension contribution (£)",
        default=0,
        min_val=0,
        max_val=tax_year.annual_allowance,
        config_value=config.get("personal_pension") if config else None,
    )
    region = prompt_region(config)
    has_child_benefit = prompt_has_child_benefit(config)
    num_children = prompt_num_children(config, has_child_benefit=has_child_benefit)
    student_loan_plan, postgraduate_loan = prompt_student_loan(config)
    is_first_year_sole_trader = prompt_is_first_year_sole_trader(config)

    breakdown = SoleTraderCalculator.calculate(
        day_rate,
        net_working_days,
        start_date,
        existing_income,
        existing_self_employment=existing_self_employment,
        other_income=other_income,
        business_expenses=business_expenses,
        personal_pension=personal_pension,
        effective_days=net_working_days,
        region=region,
        student_loan_plan=student_loan_plan,
        postgraduate_loan=postgraduate_loan,
        has_child_benefit=has_child_benefit,
        num_children=num_children,
        is_first_year_sole_trader=is_first_year_sole_trader,
        tax_year=tax_year,
    )
    _print_taper_cap_note(breakdown, personal_pension, "personal_pension", "Personal pension")
    return breakdown


def run_once(config: ConfigDict | None = None) -> None:
    """One full cycle: select mode → prompt → calculate → display.

    Dispatches to the per-mode runner for the selected mode (unknown
    modes return silently) and prints the formatted breakdown.

    Args:
        config: Optional config dict forwarded to ``select_mode`` and
            the per-mode runner. ``None`` prompts interactively.
    """
    mode = select_mode(config)
    runners = {
        1: _run_paye,
        2: _run_inside_ir35,
        3: _run_outside_ir35,
        4: _run_sole_trader,
    }
    runner = runners.get(mode)
    if runner is None:
        return
    tax_year = _tax_year_from_config(config)
    breakdown = runner(config, tax_year)
    print("\n" + format_breakdown(breakdown))


def main(config: ConfigDict | None = None) -> None:
    """Main entry point. Loops run_once() until user quits.

    After each calculation, prompts to run another; exits cleanly on
    ``KeyboardInterrupt``/``EOFError`` and reports ``ValueError`` with
    exit code 1.

    Args:
        config: Optional config dict forwarded to each ``run_once``
            call. ``None`` prompts interactively.
    """
    try:
        while True:
            run_once(config)
            again = input("\nRun another calculation? [y/N]: ").strip().lower()
            if again != "y":
                print("Goodbye!")
                break
    except KeyboardInterrupt:
        print("\nExiting...")
        sys.exit(0)
    except EOFError:
        print("\nExiting...")
        sys.exit(0)
    except ValueError as e:
        print(f"Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
