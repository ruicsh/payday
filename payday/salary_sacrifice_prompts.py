"""Salary sacrifice interactive and config prompts for the Payday CLI."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import cast

from payday.calculators.common import (
    paystream_ec_charges,
    solve_paystream_gross,
    tapered_sacrifice_cap_inside_ir35,
    tapered_sacrifice_cap_paye,
)
from payday.calculators.optimal_sacrifice import (
    calc_optimal_sacrifice_inside_ir35,
    calc_optimal_sacrifice_paye,
)
from payday.config import ConfigDict
from payday.formatters import format_gbp
from payday.high_income_child_benefit_charge import recommended_ani_cap
from payday.prompts import prompt_int
from payday.tax_year import months_in_tax_year_from
from payday.tax_years import TAX_YEAR_2026_27, TaxYear


class SacrificeChoice(int):
    """Annual sacrifice amount that also carries its frequency.

    Subclasses :class:`int` so existing ``int`` comparisons keep working
    (``SacrificeChoice(50000, "monthly") == 50000``) while callers that
    need the frequency can read ``.frequency`` (``"monthly"`` or ``"daily"``).

    Attributes:
        frequency: Sacrifice frequency, ``"monthly"`` or ``"daily"``.
    """

    frequency: str

    def __new__(cls, amount: int, frequency: str = "monthly") -> SacrificeChoice:
        """Create a sacrifice choice carrying an amount and a frequency.

        Args:
            amount: Annual sacrifice amount.
            frequency: Sacrifice frequency, ``"monthly"`` or ``"daily"``.
                Defaults to ``"monthly"``.

        Returns:
            SacrificeChoice with value ``amount`` and ``.frequency`` set
            to ``frequency``.
        """
        obj = int.__new__(cls, amount)
        obj.frequency = frequency
        return obj


def _max_sacrifice(
    gross: int,
    mode: str,
    annual_margin: int = 0,
    admin_charge: int = 0,
    paystream_weeks: float = 0,
    tapered_max: int | None = None,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> int:
    """Return the maximum feasible annual salary sacrifice for *mode*.

    *tapered_max* is the tapered Annual Allowance cap for this earner
    (``None`` → standard £60k). The result is the minimum of the budget
    constraint and the allowance.

    Args:
        gross: Gross annual pay/assignment (£) bounding the sacrifice.
        mode: Calculation mode: ``"paye"`` or ``"inside_ir35"``. Any
            other mode returns 0.
        annual_margin: Annualised umbrella margin (£) deducted from
            the budget cap (Inside IR35 only).
        admin_charge: Annual admin charge (£) deducted from the budget
            cap (Inside IR35 only).
        paystream_weeks: Contract weeks for the PayStream EC pension
            charge (Inside IR35 only). Defaults to 0.
        tapered_max: Tapered Annual Allowance cap for this earner
            (£/yr), or ``None`` for the standard £60k cap.
        tax_year: Tax year whose Annual Allowance applies when
            ``tapered_max`` is ``None``. Defaults to
            ``TAX_YEAR_2026_27``.

    Returns:
        Maximum feasible annual salary sacrifice (£/yr) for ``mode``.
    """
    cap = tapered_max if tapered_max is not None else tax_year.annual_allowance
    if mode == "paye":
        return min(gross, cap)
    if mode == "inside_ir35":
        ref_gross = solve_paystream_gross(gross - annual_margin - admin_charge, paystream_weeks, tax_year=tax_year)
        pension_total = sum(paystream_ec_charges(ref_gross, paystream_weeks, tax_year=tax_year)[:2])
        max_within_budget = max(0, gross - annual_margin - admin_charge - pension_total - 1)
        return min(max_within_budget, cap)
    return 0


def _tapered_sacrifice_cap(
    gross: int,
    mode: str,
    *,
    other_income: float = 0,
    existing_income: float = 0,
    existing_dividends: float = 0,
    annual_margin: int = 0,
    admin_charge: int = 0,
    paystream_weeks: float = 0,
    is_paystream: bool = False,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> int:
    """Compute the tapered Annual Allowance cap for a salary-sacrifice.

    Delegates to the canonical per-mode helpers in the calculators so
    the CLI never offers (or auto-selects) a sacrifice the calculator
    would later silently cap.

    Args:
        gross: Gross annual pay/assignment (£).
        mode: Calculation mode: ``"paye"`` or ``"inside_ir35"``. Any
            other mode returns the standard Annual Allowance cap for
            ``tax_year``.
        other_income: Other taxable income (£) for the taper calculation.
        existing_income: Employment income already earned this tax
            year (£), used for the Inside IR35 taper.
        existing_dividends: Dividends already received this tax year
            (£), used for the Inside IR35 taper.
        annual_margin: Annualised umbrella margin (£) (Inside IR35 only).
        admin_charge: Annual admin charge (£) (Inside IR35 only).
        is_paystream: Whether the umbrella is PayStream (Inside IR35 only).
        tax_year: Tax year whose rates apply. Defaults to
            ``TAX_YEAR_2026_27``.

    Returns:
        Tapered Annual Allowance cap (£/yr) for this earner.
    """
    if mode == "paye":
        return tapered_sacrifice_cap_paye(gross, other_income, tax_year=tax_year)
    if mode == "inside_ir35":
        return tapered_sacrifice_cap_inside_ir35(
            gross,
            annual_margin,
            is_paystream=is_paystream,
            admin_charge=admin_charge,
            weeks=paystream_weeks,
            other_income=other_income,
            existing_income=existing_income,
            existing_dividends=existing_dividends,
            cap=tax_year.annual_allowance,
            tax_year=tax_year,
        )
    return tax_year.annual_allowance


def _calc_auto_sacrifice(
    gross: int,
    mode: str,
    cap: int,
    *,
    annual_margin: int = 0,
    admin_charge: int = 0,
    paystream_weeks: float = 0,
    existing_income: float = 0,
    existing_dividends: float = 0,
    other_income: float = 0,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> int:
    """Auto-calculated annual sacrifice targeting *cap* ANI (per mode).

    Args:
        gross: Gross annual pay/assignment (£).
        mode: Calculation mode: ``"paye"`` or ``"inside_ir35"``. Any
            other mode returns 0.
        cap: Taxable income (ANI) cap (£) to target.
        annual_margin: Annualised umbrella margin (£) (Inside IR35 only).
        admin_charge: Annual admin charge (£) (Inside IR35 only).
        existing_income: Employment income already earned this tax
            year (£) (Inside IR35 only).
        existing_dividends: Dividends already received this tax year
            (£) (Inside IR35 only).
        other_income: Other taxable income (£) included in ANI.
        tax_year: Tax year whose rates apply. Defaults to
            ``TAX_YEAR_2026_27``.

    Returns:
        Auto-calculated annual salary sacrifice (£/yr) targeting
        ``cap`` ANI for ``mode``.
    """
    if mode == "paye":
        return calc_optimal_sacrifice_paye(gross, cap=cap, other_income=other_income, tax_year=tax_year)
    if mode == "inside_ir35":
        return calc_optimal_sacrifice_inside_ir35(
            gross,
            annual_margin,
            cap=cap,
            existing_income=existing_income,
            existing_dividends=existing_dividends,
            other_income=other_income,
            admin_charge=admin_charge,
            weeks=paystream_weeks,
            tax_year=tax_year,
        )
    return 0


def _calc_auto_sacrifice_capped_to_taper(
    gross: int,
    mode: str,
    cap: int,
    *,
    annual_margin: int = 0,
    admin_charge: int = 0,
    paystream_weeks: float = 0,
    existing_income: float = 0,
    existing_dividends: float = 0,
    other_income: float = 0,
    tapered_max: int,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> tuple[int, bool]:
    """Calculate the auto sacrifice for *cap*, capped at *tapered_max*.

    Args:
        gross: Gross annual pay/assignment (£).
        mode: Calculation mode: ``"paye"`` or ``"inside_ir35"``.
        cap: Taxable income (ANI) cap (£) to target.
        annual_margin: Annualised umbrella margin (£) (Inside IR35 only).
        admin_charge: Annual admin charge (£) (Inside IR35 only).
        existing_income: Employment income already earned this tax
            year (£) (Inside IR35 only).
        existing_dividends: Dividends already received this tax year
            (£) (Inside IR35 only).
        other_income: Other taxable income (£) included in ANI.
        tapered_max: Tapered Annual Allowance cap (£/yr) limiting the
            calculated sacrifice.
        tax_year: Tax year whose rates apply. Defaults to
            ``TAX_YEAR_2026_27``.

    Returns:
        Tuple ``(amount, capped_for_taper)``: annual sacrifice (£/yr)
        after capping at ``tapered_max``, and whether that cap reduced
        the calculated amount.
    """
    result = _calc_auto_sacrifice(
        gross,
        mode,
        cap,
        annual_margin=annual_margin,
        admin_charge=admin_charge,
        paystream_weeks=paystream_weeks,
        existing_income=existing_income,
        existing_dividends=existing_dividends,
        other_income=other_income,
        tax_year=tax_year,
    )
    capped_for_taper = False
    if result > tapered_max:
        result = tapered_max
        capped_for_taper = True
    return result, capped_for_taper


def _config_fixed_sacrifice_choice(
    sac_val: int,
    *,
    is_daily: bool,
    gross: int,
    mode: str,
    annual_margin: int,
    admin_charge: int,
    paystream_weeks: float = 0,
    tapered_max: int = 0,
    per_period: int | None = None,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> SacrificeChoice:
    """Resolve a fixed per-period amount from config to an annual sacrifice.

    Args:
        sac_val: Fixed per-period sacrifice amount from config (£).
        is_daily: Whether the config amount is per day (otherwise per
            month).
        gross: Gross annual pay/assignment (£) bounding the sacrifice.
        mode: Calculation mode: ``"paye"`` or ``"inside_ir35"``.
        annual_margin: Annualised umbrella margin (£) (Inside IR35 only).
        admin_charge: Annual admin charge (£) (Inside IR35 only).
        tapered_max: Tapered Annual Allowance cap (£/yr).
        per_period: Number of periods in the year used to annualise
            ``sac_val`` (working days for a daily amount, contract
            months for a monthly amount), or ``None`` when unavailable.
        tax_year: Tax year whose Annual Allowance applies. Defaults
            to ``TAX_YEAR_2026_27``.

    Returns:
        :class:`SacrificeChoice` with the annual amount (capped as in
        the cap notes printed here) and the ``"daily"``/``"monthly"``
        frequency matching ``is_daily``.

    Raises:
        ValueError: If ``sac_val`` is negative, or ``per_period`` is
            ``None`` (a daily sacrifice with no working days).
    """
    label = "Daily" if is_daily else "Monthly"
    frequency = "daily" if is_daily else "monthly"
    if sac_val < 0:
        raise ValueError(f"salary sacrifice must be >= 0, got {sac_val}")
    if per_period is None:
        raise ValueError("daily_salary_sacrifice requires working days")
    annual = sac_val * per_period
    # Inside IR35 is also budget-capped (assignment − margin);
    # PAYE fixed amounts are only capped by the allowance.
    ceiling = (
        _max_sacrifice(
            gross,
            mode,
            annual_margin,
            admin_charge,
            paystream_weeks=paystream_weeks,
            tapered_max=tapered_max,
            tax_year=tax_year,
        )
        if mode == "inside_ir35"
        else tapered_max
    )
    result = min(annual, ceiling)
    if result < annual:
        if tapered_max <= ceiling and tapered_max < tax_year.annual_allowance:
            print(f"Note: Salary sacrifice capped to tapered Annual Allowance £{tapered_max:,}/yr.")
        elif tapered_max <= ceiling:
            print(f"Note: Salary sacrifice capped at £{tapered_max:,}/yr.")
        else:
            print(f"Note: Salary sacrifice capped to available budget £{ceiling:,}/yr.")
    print(f"{label} salary sacrifice [ENTER=auto, or 'max'] (£): {sac_val}")
    return SacrificeChoice(result, frequency)


def _config_max_sacrifice_choice(
    gross: int,
    mode: str,
    *,
    annual_margin: int,
    admin_charge: int,
    paystream_weeks: float = 0,
    tapered_max: int = 0,
    frequency: str = "monthly",
    auto_no_target: bool = False,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> SacrificeChoice:
    """Resolve a config ``"max"``/no-target auto sacrifice to the maximum.

    Args:
        gross: Gross annual pay/assignment (£) bounding the sacrifice.
        mode: Calculation mode: ``"paye"`` or ``"inside_ir35"``.
        annual_margin: Annualised umbrella margin (£) (Inside IR35 only).
        admin_charge: Annual admin charge (£) (Inside IR35 only).
        tapered_max: Tapered Annual Allowance cap (£/yr).
        frequency: Sacrifice frequency, ``"monthly"`` or ``"daily"``.
        auto_no_target: ``True`` for config ``"auto"`` with no income
            target (echoed as ``auto`` with an income-target note);
            ``False`` for config ``"max"``.
        tax_year: Tax year whose Annual Allowance applies. Defaults
            to ``TAX_YEAR_2026_27``.

    Returns:
        :class:`SacrificeChoice` with the maximum annual sacrifice and
        ``frequency``.
    """
    label = "Daily" if frequency == "daily" else "Monthly"
    result = _max_sacrifice(
        gross,
        mode,
        annual_margin,
        admin_charge,
        paystream_weeks=paystream_weeks,
        tapered_max=tapered_max,
        tax_year=tax_year,
    )
    if auto_no_target:
        print(f"{label} salary sacrifice [ENTER=auto, or 'max'] (£): auto")
        print("Income target: none (maxing pension)")
    else:
        print(f"{label} salary sacrifice [ENTER=auto, or 'max'] (£): max")
    if tapered_max < tax_year.annual_allowance:
        print(f"Note: Maximum sacrifice capped to tapered Annual Allowance £{tapered_max:,}/yr.")
    return SacrificeChoice(result, frequency)


def _config_income_target_cap(config: ConfigDict, effective_default_cap: int) -> int:
    """Resolve the taxable income cap for a config ``"auto"`` sacrifice.

    Args:
        config: Config dict holding ``income_target``. The ``False``
            (no-target) case is handled by the caller and must not
            reach this helper.
        effective_default_cap: Default cap (£) offered when
            ``income_target`` is ``None`` or ``True``.

    Returns:
        Taxable income (ANI) cap (£): the prompted default when
        ``income_target`` is ``None``/``True``, otherwise the config
        ``income_target`` value unchanged.
    """
    raw_target = config.get("income_target")
    if raw_target is None or raw_target is True:
        return prompt_int(
            "Taxable income cap",
            default=effective_default_cap,
            min_val=1,
            default_fmt=format_gbp,
        )
    return cast(int, raw_target)


def _config_auto_sacrifice_choice(
    gross: int,
    mode: str,
    cap: int,
    *,
    annual_margin: int,
    admin_charge: int,
    paystream_weeks: float = 0,
    existing_income: float = 0,
    existing_dividends: float = 0,
    other_income: float = 0,
    tapered_max: int = 0,
    frequency: str = "monthly",
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> SacrificeChoice:
    """Resolve a config ``"auto"`` sacrifice targeted at *cap*.

    Args:
        gross: Gross annual pay/assignment (£).
        mode: Calculation mode: ``"paye"`` or ``"inside_ir35"``.
        cap: Taxable income (ANI) cap (£) to target.
        annual_margin: Annualised umbrella margin (£) (Inside IR35 only).
        admin_charge: Annual admin charge (£) (Inside IR35 only).
        existing_income: Employment income already earned this tax
            year (£) (Inside IR35 only).
        existing_dividends: Dividends already received this tax year
            (£) (Inside IR35 only).
        other_income: Other taxable income (£) included in ANI.
        tapered_max: Tapered Annual Allowance cap (£/yr).
        frequency: Sacrifice frequency, ``"monthly"`` or ``"daily"``.
        tax_year: Tax year whose rates apply. Defaults to
            ``TAX_YEAR_2026_27``.

    Returns:
        :class:`SacrificeChoice` with the auto-calculated annual
        sacrifice (0 when gross is already at/below ``cap``) and
        ``frequency``.
    """
    label = "Daily" if frequency == "daily" else "Monthly"
    result, capped_for_taper = _calc_auto_sacrifice_capped_to_taper(
        gross,
        mode,
        cap,
        annual_margin=annual_margin,
        admin_charge=admin_charge,
        paystream_weeks=paystream_weeks,
        existing_income=existing_income,
        existing_dividends=existing_dividends,
        other_income=other_income,
        tapered_max=tapered_max,
        tax_year=tax_year,
    )
    if result == 0:
        print("Gross is already at or below cap — no sacrifice needed (payday.json).")
        return SacrificeChoice(0, frequency)
    print(f"{label} salary sacrifice [ENTER=auto, or 'max'] (£): auto")
    print(f"Income target: {format_gbp(cap)}")
    if capped_for_taper:
        print(
            f"Note: Auto sacrifice capped to tapered Annual Allowance "
            f"£{tapered_max:,}/yr (income target not fully met)."
        )
    return SacrificeChoice(result, frequency)


def _prompt_sacrifice_frequency(mode: str, working_days: int | None) -> str:
    """Choose the sacrifice frequency for interactive prompting.

    Args:
        mode: Calculation mode: ``"paye"`` or ``"inside_ir35"``.
        working_days: Net working days in the contract period; required
            for a daily choice.

    Returns:
        ``"monthly"`` for PAYE (no choice offered) or the chosen
        ``"monthly"``/``"daily"`` for Inside IR35.

    Raises:
        ValueError: If ``"daily"`` is chosen with no ``working_days``.
    """
    if mode != "inside_ir35":
        return "monthly"
    while True:
        freq_input = input("Salary sacrifice per day or per month? [m/d]: ").strip().lower()
        if not freq_input or freq_input in ("m", "monthly", "month"):
            frequency = "monthly"
            break
        if freq_input in ("d", "daily", "day"):
            frequency = "daily"
            break
        print("Error: Enter 'm' for monthly or 'd' for daily.")
    if frequency == "daily" and working_days is None:
        raise ValueError("daily salary sacrifice requires working days")
    return frequency


def _interactive_max_sacrifice_choice(
    gross: int,
    mode: str,
    *,
    annual_margin: int,
    admin_charge: int,
    paystream_weeks: float = 0,
    tapered_max: int = 0,
    frequency: str = "monthly",
    working_days: int | None = None,
    contract_months: int = 12,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> SacrificeChoice:
    """Resolve an interactive ``max`` amount entry to the maximum sacrifice.

    Args:
        gross: Gross annual pay/assignment (£) bounding the sacrifice.
        mode: Calculation mode: ``"paye"`` or ``"inside_ir35"``.
        annual_margin: Annualised umbrella margin (£) (Inside IR35 only).
        admin_charge: Annual admin charge (£) (Inside IR35 only).
        tapered_max: Tapered Annual Allowance cap (£/yr).
        frequency: Sacrifice frequency, ``"monthly"`` or ``"daily"``.
        working_days: Net working days in the contract period (daily
            display divisor).
        contract_months: Contract months in the tax year (monthly
            display divisor).
        tax_year: Tax year whose Annual Allowance applies. Defaults
            to ``TAX_YEAR_2026_27``.

    Returns:
        :class:`SacrificeChoice` with the maximum annual sacrifice and
        ``frequency``.
    """
    annual_sacrifice = _max_sacrifice(
        gross,
        mode,
        annual_margin,
        admin_charge,
        paystream_weeks=paystream_weeks,
        tapered_max=tapered_max,
        tax_year=tax_year,
    )
    if tapered_max < tax_year.annual_allowance:
        print(f"Note: Maximum sacrifice capped to tapered Annual Allowance £{tapered_max:,}/yr.")

    if frequency == "daily" and working_days:
        per_day = annual_sacrifice // working_days
        print(f"Maximum sacrifice: £{annual_sacrifice:,}/yr (£{per_day:,}/day).")
    else:
        monthly = annual_sacrifice // contract_months
        print(f"Maximum sacrifice: £{annual_sacrifice:,}/yr (£{monthly:,}/mo).")
    return SacrificeChoice(annual_sacrifice, frequency)


def _interactive_fixed_sacrifice_choice(
    user_input: str,
    *,
    gross: int,
    mode: str,
    annual_margin: int,
    admin_charge: int,
    paystream_weeks: float = 0,
    tapered_max: int = 0,
    frequency: str = "monthly",
    working_days: int | None = None,
    contract_months: int = 12,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> SacrificeChoice | None:
    """Resolve an interactive fixed amount entry to an annual sacrifice.

    Args:
        user_input: Raw amount entry entered interactively (£/period).
        gross: Gross annual pay/assignment (£) bounding the sacrifice.
        mode: Calculation mode: ``"paye"`` or ``"inside_ir35"``.
        annual_margin: Annualised umbrella margin (£) (Inside IR35 only).
        admin_charge: Annual admin charge (£) (Inside IR35 only).
        tapered_max: Tapered Annual Allowance cap (£/yr).
        frequency: Sacrifice frequency, ``"monthly"`` or ``"daily"``.
        working_days: Net working days in the contract period (daily
            annualisation).
        contract_months: Contract months in the tax year (monthly
            annualisation).
        tax_year: Tax year whose Annual Allowance applies. Defaults
            to ``TAX_YEAR_2026_27``.

    Returns:
        :class:`SacrificeChoice` with the annual amount (capped as in
        the cap notes printed here) and ``frequency``, or ``None``
        when the entry is invalid or negative and must be re-prompted.
    """
    try:
        val = int(user_input)
        if val < 0:
            print("Error: Value must be at least 0.")
            return None
        if frequency == "daily":
            assert working_days is not None
            annual = val * working_days
        else:
            annual = val * contract_months
        if annual > tapered_max:
            if frequency == "daily" and working_days:
                per_day_cap = tapered_max // working_days
                cap_label = (
                    f"£{tapered_max:,}/yr (£{per_day_cap:,}/day)"
                    if tapered_max < tax_year.annual_allowance
                    else f"£{tax_year.annual_allowance:,}/yr (£{per_day_cap:,}/day)"
                )
                print(f"Note: Salary sacrifice capped at {cap_label}.")
                if tapered_max < tax_year.annual_allowance:
                    print(f"      (tapered Annual Allowance £{tapered_max:,})")
            else:
                per_mo_cap = tapered_max // contract_months
                cap_label = (
                    f"£{tapered_max:,}/yr (£{per_mo_cap:,}/mo)"
                    if tapered_max < tax_year.annual_allowance
                    else f"£{tax_year.annual_allowance:,}/yr (£{per_mo_cap:,}/mo)"
                )
                print(f"Note: Salary sacrifice capped at {cap_label}.")
                if tapered_max < tax_year.annual_allowance:
                    print(f"      (tapered Annual Allowance £{tapered_max:,})")
            annual = tapered_max
        ceiling = (
            _max_sacrifice(
                gross,
                mode,
                annual_margin,
                admin_charge,
                paystream_weeks=paystream_weeks,
                tapered_max=tapered_max,
                tax_year=tax_year,
            )
            if mode == "inside_ir35"
            else annual
        )
        if annual > ceiling:
            print(f"Note: Salary sacrifice capped to available budget £{ceiling:,}/yr.")
            annual = ceiling
        return SacrificeChoice(annual, frequency)
    except ValueError:
        print("Error: Please enter a whole number.")
        return None


def _print_interactive_auto_sacrifice(
    *,
    annual_sacrifice: int,
    capped_for_taper: bool,
    tapered_max: int,
    gross: int,
    frequency: str,
    working_days: int | None,
    contract_months: int,
    cap: int,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> None:
    """Print the cap/auto-calculated notes for an interactive auto sacrifice.

    Args:
        annual_sacrifice: Auto-calculated annual sacrifice (£/yr), already
            capped at ``tapered_max``.
        capped_for_taper: Whether ``tapered_max`` reduced the calculated
            amount.
        tapered_max: Tapered Annual Allowance cap (£/yr).
        gross: Gross annual pay/assignment (£).
        frequency: Sacrifice frequency, ``"monthly"`` or ``"daily"``.
        working_days: Net working days in the contract period (daily
            display divisor).
        contract_months: Contract months in the tax year (monthly
            display divisor).
        cap: Taxable income (ANI) cap (£) targeted.
        tax_year: Tax year whose Annual Allowance applies. Defaults
            to ``TAX_YEAR_2026_27``.
    """
    was_capped = annual_sacrifice == tapered_max and tapered_max < gross
    if was_capped:
        if capped_for_taper and tapered_max < tax_year.annual_allowance:
            print(
                f"Note: Salary sacrifice capped to tapered Annual Allowance "
                f"£{tapered_max:,}/yr (income target not fully met)."
            )
        else:
            print(f"Note: Salary sacrifice capped at £{tapered_max:,}/yr.")

    if frequency == "daily" and working_days:
        per_day = annual_sacrifice // working_days
        print(f"Auto-calculated: £{annual_sacrifice:,}/yr (£{per_day:,}/day) sacrifice.")
    else:
        monthly = annual_sacrifice // contract_months
        print(f"Auto-calculated: £{annual_sacrifice:,}/yr (£{monthly:,}/mo) sacrifice.")
    print(f"Income target: {format_gbp(cap)}")


@dataclass(frozen=True)
class _SacrificePromptContext:
    """Inputs to the salary-sacrifice dispatch phases.

    Attributes:
        gross: Gross annual pay/assignment (£) bounding the sacrifice.
        tapered_max: Tapered Annual Allowance cap (£/yr) for this
            earner, computed once in ``prompt_salary_sacrifice``.
        effective_default_cap: Default taxable income (ANI) cap (£/yr)
            for the auto target (Child Benefit-aware), computed once
            in ``prompt_salary_sacrifice``.
        mode: Calculation mode: ``"paye"`` or ``"inside_ir35"``.
        start_date: Contract start date, or ``None`` for a full tax
            year. Determines contract months for a monthly sacrifice.
        working_days: Net working days in the contract period; required
            to convert a daily sacrifice to an annual amount.
        annual_margin: Annualised umbrella margin (£) (Inside IR35 only).
        admin_charge: Annual admin charge (£) (Inside IR35 only).
        paystream_weeks: Contract weeks for the PayStream EC pension.
        is_paystream: Whether the umbrella is PayStream. In config mode,
            a daily sacrifice requires PayStream.
        existing_income: Employment income already earned this tax
            year (£) for the taper calculation.
        existing_dividends: Dividends already received this tax year
            (£) for the taper calculation.
        other_income: Other taxable income (£) included in ANI.
        default_cap: Default taxable income (ANI) cap (£) for the auto
            target when no Child Benefit is claimed.
        has_child_benefit: Whether Child Benefit is claimed. When true,
            the auto target defaults to £60,000 (HICBC threshold)
            instead of ``default_cap``.
        config: Optional config dict (see ``prompt_salary_sacrifice``
            for the sacrifice keys).
        tax_year: Tax year whose rates apply. Defaults to
            ``TAX_YEAR_2026_27``.
    """

    gross: int
    tapered_max: int
    effective_default_cap: int
    mode: str = "paye"
    start_date: date | None = None
    working_days: int | None = None
    annual_margin: int = 0
    admin_charge: int = 0
    paystream_weeks: float = 0
    is_paystream: bool = False
    existing_income: float = 0
    existing_dividends: float = 0
    other_income: float = 0
    default_cap: int = 100_000
    has_child_benefit: bool = False
    config: ConfigDict | None = None
    tax_year: TaxYear = TAX_YEAR_2026_27


def _resolve_config_sacrifice(ctx: _SacrificePromptContext) -> SacrificeChoice | None:
    """Resolve a config-driven salary sacrifice, if config decides it.

    Resolves the full config dispatch in order: the enabled gate, the
    both-amounts conflict, the no-amount case (falls through to
    interactive prompting), the PayStream check for a daily amount,
    and ``True`` normalised to ``"auto"``.

    Args:
        ctx: Prompt inputs (see :class:`_SacrificePromptContext`).

    Returns:
        :class:`SacrificeChoice` when config decides the sacrifice
        (including ``0`` when sacrifice is disabled in config), or
        ``None`` to fall through to interactive prompting.

    Raises:
        ValueError: If both ``monthly_salary_sacrifice`` and
            ``daily_salary_sacrifice`` are set in config; if a config
            daily sacrifice is used without PayStream; if a fixed
            config amount is negative; or if a daily sacrifice has no
            ``working_days`` to convert it to annual.
    """
    sac_val: int | str | bool | None = None
    frequency = "monthly"

    config = ctx.config
    if config:
        if not config.get("salary_sacrifice_enabled"):
            return SacrificeChoice(0, "monthly")

        contract_months = 12 if ctx.start_date is None else months_in_tax_year_from(ctx.start_date)

        ds = config.get("daily_salary_sacrifice")
        ms = config.get("monthly_salary_sacrifice")
        if ds is not None and ms is not None:
            raise ValueError("set either 'monthly_salary_sacrifice' or 'daily_salary_sacrifice', not both")

        if ds is not None or ms is not None:
            is_daily = ds is not None
            sac_val = ds if is_daily else ms
            frequency: str = "daily" if is_daily else "monthly"
            per_period = ctx.working_days if is_daily else contract_months

            if is_daily and not ctx.is_paystream:
                raise ValueError("'daily_salary_sacrifice' requires PayStream (is_paystream: true)")

            if sac_val is True:
                sac_val = "auto"

            if isinstance(sac_val, int):
                return _config_fixed_sacrifice_choice(
                    sac_val,
                    is_daily=is_daily,
                    gross=ctx.gross,
                    mode=ctx.mode,
                    annual_margin=ctx.annual_margin,
                    admin_charge=ctx.admin_charge,
                    paystream_weeks=ctx.paystream_weeks,
                    tapered_max=ctx.tapered_max,
                    per_period=per_period,
                    tax_year=ctx.tax_year,
                )

        if sac_val == "max":
            return _config_max_sacrifice_choice(
                ctx.gross,
                ctx.mode,
                annual_margin=ctx.annual_margin,
                admin_charge=ctx.admin_charge,
                paystream_weeks=ctx.paystream_weeks,
                tapered_max=ctx.tapered_max,
                frequency=frequency,
                auto_no_target=False,
                tax_year=ctx.tax_year,
            )

        if sac_val == "auto":
            raw_target = config.get("income_target")
            if raw_target is False:
                return _config_max_sacrifice_choice(
                    ctx.gross,
                    ctx.mode,
                    annual_margin=ctx.annual_margin,
                    admin_charge=ctx.admin_charge,
                    paystream_weeks=ctx.paystream_weeks,
                    tapered_max=ctx.tapered_max,
                    frequency=frequency,
                    auto_no_target=True,
                    tax_year=ctx.tax_year,
                )
            cap = _config_income_target_cap(config, ctx.effective_default_cap)
            return _config_auto_sacrifice_choice(
                ctx.gross,
                ctx.mode,
                cap,
                annual_margin=ctx.annual_margin,
                admin_charge=ctx.admin_charge,
                paystream_weeks=ctx.paystream_weeks,
                existing_income=ctx.existing_income,
                existing_dividends=ctx.existing_dividends,
                other_income=ctx.other_income,
                tapered_max=ctx.tapered_max,
                frequency=frequency,
                tax_year=ctx.tax_year,
            )

    return None


def _run_interactive_sacrifice(ctx: _SacrificePromptContext) -> SacrificeChoice:
    """Run the interactive salary-sacrifice prompt.

    Asks the y/N question, chooses the frequency, then prompts for
    the amount until a valid sacrifice is entered.

    Args:
        ctx: Prompt inputs (see :class:`_SacrificePromptContext`).

    Returns:
        :class:`SacrificeChoice` with the annual sacrifice amount and
        its frequency, or ``0`` (``"monthly"``) when the y/N question
        is declined or the gross is already at/below the auto cap.

    Raises:
        ValueError: If ``"daily"`` is chosen with no ``working_days``.
    """
    answer = input("Would you like to make a salary sacrifice for a personal pension? [y/N]: ").strip().lower()
    if answer != "y":
        return SacrificeChoice(0, "monthly")
    contract_months = 12 if ctx.start_date is None else months_in_tax_year_from(ctx.start_date)

    frequency = _prompt_sacrifice_frequency(ctx.mode, ctx.working_days)

    label = "Daily" if frequency == "daily" else "Monthly"

    while True:
        user_input = input(f"{label} salary sacrifice [ENTER=auto, or 'max'] (£): ").strip()

        if not user_input:
            cap = prompt_int(
                "Taxable income cap",
                default=ctx.effective_default_cap,
                min_val=1,
                default_fmt=format_gbp,
            )
            annual_sacrifice, capped_for_taper = _calc_auto_sacrifice_capped_to_taper(
                ctx.gross,
                ctx.mode,
                cap,
                annual_margin=ctx.annual_margin,
                admin_charge=ctx.admin_charge,
                paystream_weeks=ctx.paystream_weeks,
                existing_income=ctx.existing_income,
                existing_dividends=ctx.existing_dividends,
                other_income=ctx.other_income,
                tapered_max=ctx.tapered_max,
                tax_year=ctx.tax_year,
            )

            if annual_sacrifice == 0:
                print("Your gross is already at or below the cap — no sacrifice needed.")
                return SacrificeChoice(0, frequency)

            _print_interactive_auto_sacrifice(
                annual_sacrifice=annual_sacrifice,
                capped_for_taper=capped_for_taper,
                tapered_max=ctx.tapered_max,
                gross=ctx.gross,
                frequency=frequency,
                working_days=ctx.working_days,
                contract_months=contract_months,
                cap=cap,
                tax_year=ctx.tax_year,
            )
            return SacrificeChoice(annual_sacrifice, frequency)

        if user_input.lower() == "max":
            return _interactive_max_sacrifice_choice(
                ctx.gross,
                ctx.mode,
                annual_margin=ctx.annual_margin,
                admin_charge=ctx.admin_charge,
                paystream_weeks=ctx.paystream_weeks,
                tapered_max=ctx.tapered_max,
                frequency=frequency,
                working_days=ctx.working_days,
                contract_months=contract_months,
                tax_year=ctx.tax_year,
            )

        fixed_sacrifice = _interactive_fixed_sacrifice_choice(
            user_input,
            gross=ctx.gross,
            mode=ctx.mode,
            annual_margin=ctx.annual_margin,
            admin_charge=ctx.admin_charge,
            tapered_max=ctx.tapered_max,
            frequency=frequency,
            working_days=ctx.working_days,
            contract_months=contract_months,
            tax_year=ctx.tax_year,
        )
        if fixed_sacrifice is not None:
            return fixed_sacrifice


def prompt_salary_sacrifice(
    gross: int,
    *,
    mode: str = "paye",
    start_date: date | None = None,
    working_days: int | None = None,
    annual_margin: int = 0,
    admin_charge: int = 0,
    is_paystream: bool = False,
    existing_income: float = 0,
    existing_dividends: float = 0,
    other_income: float = 0,
    default_cap: int = 100_000,
    has_child_benefit: bool = False,
    config: ConfigDict | None = None,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> SacrificeChoice:
    """Prompt whether to make a salary sacrifice for a personal pension.

    *working_days* is required to convert a daily sacrifice to annual.
    In config mode the daily option is restricted to the PayStream
    umbrella; in manual mode daily is offered for any Inside IR35
    umbrella via an explicit monthly/daily choice.

    In config mode, ``salary_sacrifice_enabled`` gates the prompt;
    ``daily_salary_sacrifice``/``monthly_salary_sacrifice`` may be a
    per-period amount, ``True``/``"auto"`` (auto-calculated against
    ``income_target``, or the maximum when ``income_target`` is
    ``False``), or ``"max"``. When neither amount is set, prompting
    falls through to the interactive y/N question.

    Args:
        gross: Gross annual pay/assignment (£) bounding the sacrifice.
        mode: Calculation mode: ``"paye"`` (default) or ``"inside_ir35"``.
        start_date: Contract start date, or ``None`` for a full tax
            year. Determines contract months for a monthly sacrifice.
        working_days: Net working days in the contract period; required
            to convert a daily sacrifice to an annual amount.
        annual_margin: Annualised umbrella margin (£) (Inside IR35 only).
        admin_charge: Annual admin charge (£) (Inside IR35 only).
        paystream_weeks: Contract weeks for the PayStream EC pension.
        is_paystream: Whether the umbrella is PayStream. In config mode,
            a daily sacrifice requires PayStream.
        existing_income: Employment income already earned this tax
            year (£) for the taper calculation.
        existing_dividends: Dividends already received this tax year
            (£) for the taper calculation.
        other_income: Other taxable income (£) included in ANI.
        default_cap: Default taxable income (ANI) cap (£) for the auto
            target when no Child Benefit is claimed. Defaults to
            100_000.
        has_child_benefit: Whether Child Benefit is claimed. When true,
            the auto target defaults to £60,000 (HICBC threshold)
            instead of ``default_cap``.
        config: Optional config dict (see above for the sacrifice keys).
        tax_year: Tax year whose rates apply. Defaults to
            ``TAX_YEAR_2026_27``.

    Returns:
        :class:`SacrificeChoice` (``int`` subclass) whose value is the
        *annual* sacrifice amount and whose ``.frequency`` is
        ``"monthly"`` or ``"daily"``. Returns 0 (``"monthly"``) when
        sacrifice is declined, disabled in config, or already at/below
        the cap.

    Raises:
        ValueError: If both ``monthly_salary_sacrifice`` and
            ``daily_salary_sacrifice`` are set in config; if a config
            daily sacrifice is used without PayStream; if a fixed
            config amount is negative; or if a daily sacrifice has no
            ``working_days`` to convert it to annual.
    """
    paystream_weeks = working_days / 5 if is_paystream and working_days else 0
    tapered_max = _tapered_sacrifice_cap(
        gross,
        mode,
        other_income=other_income,
        existing_income=existing_income,
        existing_dividends=existing_dividends,
        annual_margin=annual_margin,
        admin_charge=admin_charge,
        paystream_weeks=paystream_weeks,
        is_paystream=is_paystream,
        tax_year=tax_year,
    )
    effective_default_cap = (
        recommended_ani_cap(has_child_benefit, tax_year=tax_year) if has_child_benefit else default_cap
    )
    ctx = _SacrificePromptContext(
        gross=gross,
        tapered_max=tapered_max,
        effective_default_cap=effective_default_cap,
        mode=mode,
        start_date=start_date,
        working_days=working_days,
        annual_margin=annual_margin,
        admin_charge=admin_charge,
        paystream_weeks=paystream_weeks,
        is_paystream=is_paystream,
        existing_income=existing_income,
        existing_dividends=existing_dividends,
        other_income=other_income,
        default_cap=default_cap,
        has_child_benefit=has_child_benefit,
        config=config,
        tax_year=tax_year,
    )
    config_choice = _resolve_config_sacrifice(ctx)
    if config_choice is not None:
        return config_choice
    return _run_interactive_sacrifice(ctx)
