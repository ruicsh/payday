# high_income_child_benefit_charge.py — High Income Child Benefit Charge (2026/27)
# Source: https://www.gov.uk/child-benefit-tax-charge
#
# HICBC claws back Child Benefit when the higher earner's Adjusted Net
# Income (ANI) exceeds £60,000, with 1% charge per £200 above £60k
# (ITEPA s.681C), i.e. linearly from 0% at £60k to 100% at £80k.
# Per s.681C(3) the percentage and the final charge are each rounded
# *down* to the nearest whole number/pound. The charge is collected
# via Self Assessment on the higher earner.

from typing import Any, cast

from payday.models import (
    HICBCResult,
    InsideIR35BreakdownInputs,
    OutsideIR35BreakdownInputs,
    PayeBreakdownInputs,
    SoleTraderBreakdownInputs,
    StepLine,
)
from payday.tax_years import TAX_YEAR_2026_27, TaxYear


def child_benefit_annual(num_children: int = 1, tax_year: TaxYear = TAX_YEAR_2026_27) -> int:
    """Annual Child Benefit amount for *num_children* (weekly × 52).

    The weekly award × 52 is rounded *down* to the nearest pound as an
    approximation; the HICBC charge itself is always floored per
    ITEPA s.681C(3) (see also the LITRG step-by-step example).

    Args:
        num_children: Number of children claimed for. Values below 1
            return 0.
        tax_year: Tax year whose rates apply. Defaults to 2026/27.

    Returns:
        Annual Child Benefit amount in pounds, floored to the nearest
        pound.
    """

    if num_children < 1:
        return 0
    weekly = (
        tax_year.child_benefit_first_child_weekly + (num_children - 1) * tax_year.child_benefit_additional_child_weekly
    )
    return int(weekly * 52)


def hicbc_charge_rate(ani: float, tax_year: TaxYear = TAX_YEAR_2026_27) -> float:
    """Charge as fraction of Child Benefit (0.0–1.0) for a given ANI.

    0% at/under £60k, 100% at/over £80k, 1% per *complete* £200 in
    between — i.e. floor division, per ITEPA s.681C(3)(b) ("rounded
    down to the nearest whole number").

    Args:
        ani: Adjusted net income in pounds.
        tax_year: Tax year whose rates apply. Defaults to 2026/27.

    Returns:
        Charge rate as a fraction of Child Benefit, from 0.0 at or
        below £60k to 1.0 at or above £80k.

    Example:
        >>> hicbc_charge_rate(60000)
        0.0
        >>> hicbc_charge_rate(70000)
        0.5
        >>> hicbc_charge_rate(80000)
        1.0
    """

    if ani <= tax_year.hicbc_lower_threshold:
        return 0.0
    if ani >= tax_year.hicbc_upper_threshold:
        return 1.0
    # HMRC: 1% per complete £200 → floor, not round
    excess = int(ani) - tax_year.hicbc_lower_threshold
    pct = excess // 200  # complete £200 increments
    return pct * 0.01


def calc_hicbc(
    ani: float,
    annual_benefit: float | None = None,
    *,
    num_children: int = 1,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> int:
    """HICBC charge in £ for a given ANI.

    Per ITEPA s.681C(3)(a) the charge is rounded *down* to the nearest pound.

    Args:
        ani: Adjusted net income in pounds.
        annual_benefit: Annual Child Benefit amount in pounds. When
            provided, it overrides ``num_children``.
        num_children: Number of children used to derive the annual
            benefit when ``annual_benefit`` is not provided.
        tax_year: Tax year whose rates apply. Defaults to 2026/27.

    Returns:
        High Income Child Benefit Charge in pounds, floored to the
        nearest pound.
    """

    if annual_benefit is None:
        annual_benefit = child_benefit_annual(num_children, tax_year)
    rate = hicbc_charge_rate(ani, tax_year)
    return int(annual_benefit * rate)


def hicbc_effective_marginal_rate(
    ani_before: int,
    ani_after: int,
    annual_benefit: float | None = None,
    *,
    num_children: int = 1,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> float:
    """Extra effective marginal rate from HICBC between two ANIs.

    Public utility to substantiate the README's ~47% (1 child) / ~56%
    (3 children) effective-marginal claims when 40% higher-rate IT is
    combined with the HICBC clawback over the £60k–£80k band. Not used
    in the main calculation path — the charge itself is advisory.

    Args:
        ani_before: Adjusted net income before the change, in pounds.
        ani_after: Adjusted net income after the change, in pounds.
        annual_benefit: Annual Child Benefit amount in pounds. When
            provided, it overrides ``num_children``.
        num_children: Number of children used to derive the annual
            benefit when ``annual_benefit`` is not provided.
        tax_year: Tax year whose rates apply. Defaults to 2026/27.

    Returns:
        Extra effective marginal rate as a fraction, or 0.0 when
        ``ani_before`` equals ``ani_after``.

    Example:
        >>> round(hicbc_effective_marginal_rate(60000, 80000, num_children=1) * 100)
        7
    """

    if annual_benefit is None:
        annual_benefit = child_benefit_annual(num_children, tax_year)
    if ani_before == ani_after:
        return 0.0
    charge_before = calc_hicbc(ani_before, annual_benefit, tax_year=tax_year)
    charge_after = calc_hicbc(ani_after, annual_benefit, tax_year=tax_year)
    return (charge_after - charge_before) / (ani_after - ani_before)


def recommended_ani_cap(has_child_benefit: bool, tax_year: TaxYear = TAX_YEAR_2026_27) -> int:
    """Recommended ANI cap for salary-sacrifice auto targeting.

    The cap is 100_000 for the personal-allowance taper by default, or
    60_000 — the HICBC threshold — when claiming Child Benefit.
    Callers that have an explicit ``income_target`` should honour it;
    this is only the *default* when none is supplied.

    Args:
        has_child_benefit: Whether Child Benefit is claimed.
        tax_year: Tax year whose rates apply. Defaults to 2026/27.

    Returns:
        Recommended adjusted net income cap in pounds: 60_000 when
        Child Benefit is claimed, otherwise 100_000.

    Example:
        >>> recommended_ani_cap(False)
        100000
        >>> recommended_ani_cap(True)
        60000
    """

    if has_child_benefit:
        return tax_year.hicbc_lower_threshold
    return tax_year.pa_taper_threshold


def hicbc_result_and_steps(
    ani: int,
    *,
    has_child_benefit: bool = False,
    num_children: int = 1,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> tuple[HICBCResult | None, list[StepLine]]:
    """Shared HICBC helper for all calculators.

    Returns ``(HICBCResult | None, list[StepLine])`` — the advisory
    result (or ``None`` when not applicable) and the waterfall step(s)
    to append. Single place to keep labels, thresholds, and rounding
    consistent across the four calculation modes.

    Args:
        ani: Adjusted net income in pounds.
        has_child_benefit: Whether Child Benefit is claimed. When
            false, no result or steps are produced.
        num_children: Number of children used to derive the annual
            Child Benefit amount.
        tax_year: Tax year whose rates apply. Defaults to 2026/27.

    Returns:
        The advisory ``HICBCResult`` (or ``None`` when not applicable)
        and the waterfall step(s) to append.
    """

    if not has_child_benefit:
        return None, []

    annual_benefit = child_benefit_annual(num_children, tax_year)
    charge_rate = hicbc_charge_rate(ani, tax_year)
    charge = calc_hicbc(ani, annual_benefit, tax_year=tax_year)

    result = HICBCResult(
        ani=ani,
        has_child_benefit=True,
        lower_threshold=tax_year.hicbc_lower_threshold,
        upper_threshold=tax_year.hicbc_upper_threshold,
        charge_rate=charge_rate,
        annual_benefit=annual_benefit,
        charge=charge,
    )

    if charge_rate == 0:
        step = StepLine(
            f"Child Benefit (HICBC 0% — ANI £{ani:,} ≤ £{tax_year.hicbc_lower_threshold:,}, "
            f"advisory — not included in take-home)",
            0,
            indent=1,
        )
    elif charge_rate < 1.0:
        step = StepLine(
            f"Child Benefit (HICBC {charge_rate:.0%} — £{charge:,} of £{annual_benefit:,} "
            f"clawed back, advisory — not included in take-home)",
            0,
            indent=1,
        )
    else:
        step = StepLine(
            f"Child Benefit (HICBC 100% — £{annual_benefit:,} clawed back at ANI £{ani:,}, "
            f"advisory — not included in take-home)",
            0,
            indent=1,
        )

    return result, [step]


def apply_hicbc_inputs(
    inputs: PayeBreakdownInputs | InsideIR35BreakdownInputs | OutsideIR35BreakdownInputs | SoleTraderBreakdownInputs,
    hicbc_result: HICBCResult | None,
    has_child_benefit: bool,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> None:
    """Populate HICBC-related keys in a calculator's ``inputs`` dict.

    Centralises the 3-line fragment duplicated across the four
    calculators; ``hicbc_result`` is always present when
    ``has_child_benefit`` is True.

    Args:
        inputs: Calculator inputs dict to populate in place.
        hicbc_result: Advisory HICBC result, recorded when Child
            Benefit is claimed.
        has_child_benefit: Whether Child Benefit is claimed.
        tax_year: Tax year whose rates apply. Defaults to 2026/27.
    """

    data = cast(dict[str, Any], inputs)
    if has_child_benefit and hicbc_result is not None:
        data["has_child_benefit"] = True
        data["hicbc_charge"] = hicbc_result.charge
        data["hicbc_rate"] = hicbc_result.charge_rate
