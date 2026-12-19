from payday.calculators.common import budget_for_gross_salary, paystream_ec_charges
from payday.tax_years import TAX_YEAR_2026_27, TaxYear


def calc_optimal_sacrifice_paye(
    gross: int,
    cap: int | None = None,
    *,
    other_income: float = 0,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> int:
    """Return the minimum annual sacrifice so ANI is at or under the cap.

    Default cap is £100,000, the PA taper threshold. For PAYE,
    ANI = (gross - sacrifice) + other_income. The minimum sacrifice is::

        sacrifice = max(0, gross + other_income - cap)

    ``other_income`` is included so the £60k HICBC target is hit when
    savings/property income pushes ANI into the clawback band
    (regression: PAYE £75k + £10k other → 15k sacrifice left ANI at
    £70k; correct is £25k → ANI £60k). When ``other_income`` alone
    breaches ``cap``, no sacrifice can fix it.

    Args:
        gross: Annual PAYE gross salary before salary sacrifice.
        cap: Target adjusted net income cap. Defaults to the tax
            year's PA taper threshold (£100,000 in 2026/27).
        other_income: Other taxable income included in adjusted net
            income. Defaults to 0.
        tax_year: Tax year whose rates apply. Defaults to
            ``TAX_YEAR_2026_27``.

    Returns:
        Minimum annual salary sacrifice needed to bring adjusted net
        income to or under ``cap``, clamped to the feasible range.
    """
    if cap is None:
        cap = tax_year.pa_taper_threshold
    if cap <= 0:
        return 0
    effective_cap = cap - other_income
    if effective_cap <= 0:
        return 0
    return min(max(0, gross - int(effective_cap)), tax_year.annual_allowance)


def inverse_solve_gross_salary(
    target_gross: int,
    include_er_pension: bool = True,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> int:
    """Return the budget needed to achieve ``target_gross``.

    Thin wrapper over the canonical inverse beside the forward solver
    (:func:`payday.calculators.common.budget_for_gross_salary`).

    Args:
        target_gross: Target gross salary to achieve.
        include_er_pension: Whether employer pension contributions are
            included in the budget. Defaults to True.
        tax_year: Tax year whose rates apply. Defaults to
            ``TAX_YEAR_2026_27``.

    Returns:
        Budget needed to achieve ``target_gross``.
    """
    return budget_for_gross_salary(target_gross, include_er_pension, tax_year=tax_year)


def calc_optimal_sacrifice_inside_ir35(
    annual_assignment: int,
    annual_margin: int,
    cap: int | None = None,
    *,
    existing_income: float = 0,
    existing_dividends: float = 0,
    other_income: float = 0,
    admin_charge: int = 0,
    weeks: float = 0,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> int:
    """Return the optimal annual sacrifice so ANI is at or under the cap.

    For an Inside IR35 contractor, ANI is::

        effective_gross + existing_income + existing_dividends
        + other_income

    So the target is ``effective_gross ≤ cap − existing_income −
    existing_dividends − other_income``.

    ``admin_charge`` is the annual PayStream salary-sacrifice admin
    charge (weekly £8.40 incl. VAT). It is deducted from the budget
    alongside the margin, so the sacrifice fits within the reduced pot.

    If existing/other income already breaches the cap, return 0 (can't
    fix). Otherwise compute the target gross, find the required budget
    via the inverse gross-salary solver, and work out the sacrifice.

    Args:
        annual_assignment: Annual assignment value before margin and
            salary sacrifice.
        annual_margin: Annual umbrella margin deducted from the
            assignment.
        cap: Target adjusted net income cap. Defaults to the tax
            year's PA taper threshold (£100,000 in 2026/27).
        existing_income: Income already earned this tax year. Defaults
            to 0.
        existing_dividends: Dividends already received this tax year.
            Defaults to 0.
        other_income: Other taxable income included in adjusted net
            income. Defaults to 0.
        admin_charge: Annual PayStream salary-sacrifice admin charge
            (weekly £8.40 incl. VAT), deducted from the budget alongside
            the margin. Defaults to 0.
        weeks: Contract weeks for the PayStream EC pension charge at
            the target gross. Defaults to 0 (no pension charge).
        tax_year: Tax year whose rates apply. Defaults to
            ``TAX_YEAR_2026_27``.

    Returns:
        Optimal annual salary sacrifice for bringing adjusted net
        income to or under ``cap``, or 0 when existing/other income
        already breaches the cap and no sacrifice can fix it.
    """
    if cap is None:
        cap = tax_year.pa_taper_threshold
    if cap <= 0:
        return 0

    target_gross = max(0, cap - existing_income - existing_dividends - other_income)

    # If the target is too small to make a meaningful difference, give up
    if target_gross <= 500:
        return 0

    target_budget = inverse_solve_gross_salary(round(target_gross), include_er_pension=False, tax_year=tax_year)

    pension_total = sum(paystream_ec_charges(round(target_gross), weeks, tax_year=tax_year)[:2])
    sacrifice = annual_assignment - target_budget - annual_margin - admin_charge - pension_total
    # Clamp to feasible range: at least 0, at most budget − 1
    budget = annual_assignment - annual_margin - admin_charge - pension_total
    sacrifice = max(0, min(sacrifice, budget - 1))
    sacrifice = min(sacrifice, tax_year.annual_allowance)
    return sacrifice
