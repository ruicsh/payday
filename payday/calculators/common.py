from payday.annual_allowance import calc_annual_allowance, find_max_pension_for_funcs
from payday.models import AnnualAllowanceResult, StepLine, StudentLoanPlan, StudentLoanResult
from payday.student_loan import calc_postgraduate_loan, calc_student_loan
from payday.tax_years import TAX_YEAR_2026_27, TaxYear


def budget_for_gross_salary(
    target_gross: int, include_er_pension: bool = True, tax_year: TaxYear = TAX_YEAR_2026_27
) -> int:
    """Budget needed to achieve ``target_gross``.

    Inverse of :func:`payday.calculators.common.solve_gross_salary`.
    Canonical inverse kept beside the forward solver so the two cannot
    drift (shared coefficients derived from the same constants).

    Args:
        target_gross: Target gross salary to achieve.
        include_er_pension: Whether employer pension contributions are
            included in the budget. Defaults to True.
        tax_year: Tax year whose rates apply. Defaults to
            ``TAX_YEAR_2026_27``.

    Returns:
        Budget needed to achieve ``target_gross``.
    """
    target_gross = max(target_gross, 0)

    levy_coeff = 1 + tax_year.apprenticeship_levy_rate
    er_coeff = levy_coeff + tax_year.ni_employer_rate
    er_offset = tax_year.ni_employer_rate * tax_year.ni_secondary_threshold

    if target_gross <= tax_year.ni_secondary_threshold:
        return round(target_gross * levy_coeff)

    if not include_er_pension or target_gross <= tax_year.pension_trigger:
        return round(target_gross * er_coeff - er_offset)

    if target_gross <= tax_year.pension_qualifying_upper_limit:
        with_pension_coeff = er_coeff + tax_year.pension_employer_rate
        pension_offset = er_offset + tax_year.pension_employer_rate * tax_year.pension_qualifying_lower_limit
        return round(target_gross * with_pension_coeff - pension_offset)

    pension_cap_offset = (
        tax_year.pension_employer_rate
        * (tax_year.pension_qualifying_upper_limit - tax_year.pension_qualifying_lower_limit)
        - er_offset
    )
    return round(target_gross * er_coeff + pension_cap_offset)


def solve_gross_salary(budget: int, include_er_pension: bool = True, tax_year: TaxYear = TAX_YEAR_2026_27) -> int:
    """Closed-form solution for umbrella gross salary.

    Budget = Gross + Er NI + Levy (+ Er Pension, optional).

    Case A: Gross <= 5000 (No Er NI, No Er Pension)
    Budget = Gross + Gross * 0.005 = 1.005 * Gross
    Limit: Budget <= 5000 * 1.005 = 5025

    Case B: Gross > 5000 (Er NI, No Er Pension)
    Budget = Gross + 0.15*(Gross - 5000) + 0.005*Gross = 1.155*Gross - 750

    When include_er_pension=True, Case B is split further:

    Case C: 10000 < Gross <= 50270 (Er NI, Er Pension 3% of qualifying)
    Budget = Gross + 0.15*(Gross - 5000) + 0.005*Gross + 0.03*(Gross - 6240)
    Budget = 1.155*Gross - 750 + 0.03*Gross - 187.20 = 1.185*Gross - 937.20
    Limit: Budget <= 1.185*50270 - 937.20 = 58632.75

    Case D: Gross > 50270 (Er NI, Er Pension capped)
    Budget = Gross + 0.15*(Gross - 5000) + 0.005*Gross + 0.03*(50270 - 6240)
    Budget = 1.155*Gross - 750 + 1320.90 = 1.155*Gross + 570.90

    Args:
        budget: Total budget available for gross salary plus
            employer costs.
        include_er_pension: Whether employer pension contributions
            are included in the budget. Defaults to True.
        tax_year: Tax year whose rates apply. Defaults to
            ``TAX_YEAR_2026_27``.

    Returns:
        Gross salary that fits within ``budget``.
    """
    levy_coeff = 1 + tax_year.apprenticeship_levy_rate
    er_coeff = levy_coeff + tax_year.ni_employer_rate
    er_offset = tax_year.ni_employer_rate * tax_year.ni_secondary_threshold
    with_pension_coeff = er_coeff + tax_year.pension_employer_rate
    pension_offset = er_offset + tax_year.pension_employer_rate * tax_year.pension_qualifying_lower_limit
    pension_cap_offset = (
        tax_year.pension_employer_rate
        * (tax_year.pension_qualifying_upper_limit - tax_year.pension_qualifying_lower_limit)
        - er_offset
    )

    if budget <= tax_year.ni_secondary_threshold * levy_coeff:
        return round(budget / levy_coeff)

    if not include_er_pension:
        return round((budget + er_offset) / er_coeff)

    # include_er_pension=True
    if budget <= tax_year.pension_trigger * er_coeff - er_offset:
        return round((budget + er_offset) / er_coeff)

    pension_cap_budget = tax_year.pension_qualifying_upper_limit * with_pension_coeff - pension_offset
    if budget <= round(pension_cap_budget):
        return round((budget + pension_offset) / with_pension_coeff)

    return round((budget - pension_cap_offset) / er_coeff)


def paystream_ec_charges(gross: int, weeks: float, tax_year: TaxYear = TAX_YEAR_2026_27) -> tuple[int, int, int]:
    """PayStream Employer Contribution pension charges for *gross*.

    Employer pays the full auto-enrolment total (employee + employer
    rates, currently 8%) of weekly qualifying earnings; the umbrella
    retains Employer Pension Saving at employer NI + levy rates on the
    pension (PayStream "Pension Arrangement Comparison").

    Args:
        gross: Contract gross salary (£) over *weeks*.
        weeks: Contract length in weeks.
        tax_year: Tax year whose limits/rates apply.

    Returns:
        Tuple ``(pension, saving, qualifying_earnings)``, annual contract
        amounts rounded from weekly pennies.
    """
    if weeks <= 0 or gross <= 0:
        return 0, 0, 0
    weekly_gross = gross / weeks
    trigger_week = tax_year.pension_trigger / 52
    if weekly_gross <= trigger_week:
        return 0, 0, 0
    lel_week = tax_year.pension_qualifying_lower_limit / 52
    uel_week = tax_year.pension_qualifying_upper_limit / 52
    qe_week = max(0.0, min(weekly_gross, uel_week) - lel_week)
    ec_rate = tax_year.pension_employee_rate + tax_year.pension_employer_rate
    pension_week = round(qe_week * ec_rate, 2)
    saving_rate = tax_year.ni_employer_rate + tax_year.apprenticeship_levy_rate
    saving_week = round(pension_week * saving_rate, 2)
    return round(pension_week * weeks), round(saving_week * weeks), round(qe_week * weeks)


def paystream_ec_max_charges(weeks: float, tax_year: TaxYear = TAX_YEAR_2026_27) -> tuple[int, int, int]:
    """Maximum PayStream EC charges (at the weekly QE cap) for *weeks*.

    Args:
        weeks: Contract length in weeks.
        tax_year: Tax year whose limits/rates apply.

    Returns:
        Tuple ``(pension, saving, qualifying_earnings)`` at the cap.
    """
    if weeks <= 0:
        return 0, 0, 0
    cap_gross = round(tax_year.pension_qualifying_upper_limit / 52 * weeks)
    return paystream_ec_charges(cap_gross, weeks, tax_year=tax_year)


def solve_paystream_gross(budget: int, weeks: float, tax_year: TaxYear = TAX_YEAR_2026_27) -> int:
    """Gross salary from *budget* before EC pension/saving charges.

    Fixed-point solve: pension depends on gross, gross depends on pension.

    Args:
        budget: Budget for gross plus employer costs, before EC pension.
        weeks: Contract length in weeks (0 = no EC pension).
        tax_year: Tax year whose rates apply.

    Returns:
        Gross salary (£) fitting within *budget* after pension charges.
    """
    gross = solve_gross_salary(budget, include_er_pension=False, tax_year=tax_year)
    for _ in range(8):
        pension, saving, _qe = paystream_ec_charges(gross, weeks, tax_year=tax_year)
        new_gross = solve_gross_salary(max(0, budget - pension - saving), include_er_pension=False, tax_year=tax_year)
        if new_gross == gross:
            break
        gross = new_gross
    return gross


def paystream_max_pension(
    annual_assignment: int,
    annual_margin: int,
    admin_charge: int,
    weeks: float = 0,
    other_income: float = 0,
    existing_income: float = 0,
    existing_dividends: float = 0,
    cap: int | None = None,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> int:
    """Canonical PayStream taper cap — shared by calculator and CLI.

    PayStream: threshold(p) = gross(p) + p + other + existing,
    adjusted(p) = threshold(p) + employer pension (sacrifice counted
    once), where gross(p) solves assignment - p - margin - admin
    - employer pension - saving = gross + ER NI + Levy.

    Keeping this in one place prevents CLI/calculator drift.

    Args:
        annual_assignment: Annual assignment value before margin,
            admin charge and salary sacrifice.
        annual_margin: Annual umbrella margin deducted from the
            assignment.
        admin_charge: Annual PayStream salary-sacrifice admin charge.
        weeks: Contract weeks for the EC pension charge. Defaults to 0
            (no pension charge).
        other_income: Other taxable income included in threshold
            income. Defaults to 0.
        existing_income: Income already earned this tax year, included
            in threshold income. Defaults to 0.
        existing_dividends: Dividends already received this tax year,
            included in threshold income. Defaults to 0.
        cap: Maximum sacrifice to consider; ``None`` uses the tax
            year's Annual Allowance.
        tax_year: Tax year whose rates apply. Defaults to
            ``TAX_YEAR_2026_27``.

    Returns:
        Maximum PayStream salary sacrifice allowed by the tapered
        Annual Allowance.
    """
    if cap is None:
        cap = tax_year.annual_allowance

    # Cache gross(p) to avoid double solve when adj(p) calls thr(p).
    gross_cache: dict[int, int] = {}

    def _thr(p: int) -> int:
        """Threshold income for candidate sacrifice ``p``.

        Args:
            p: Candidate annual salary sacrifice.

        Returns:
            Threshold income gross(p) + p + other + existing.
        """
        g = gross_cache.get(p)
        if g is None:
            sac_budget = max(0, annual_assignment - p - annual_margin - admin_charge)
            g = solve_paystream_gross(sac_budget, weeks, tax_year=tax_year)
            gross_cache[p] = g
        return round(g + p + other_income + existing_income + existing_dividends)

    def _adj(p: int) -> int:
        """Adjusted income for candidate sacrifice ``p``.

        Args:
            p: Candidate annual salary sacrifice.

        Returns:
            Adjusted income, equal to threshold income.
        """
        # Adjusted = threshold plus the employer pension input (the
        # sacrifice is already added back in threshold, counted once).
        _thr(p)
        pension_charge = paystream_ec_charges(gross_cache[p], weeks, tax_year=tax_year)[0]
        return _thr(p) + pension_charge

    return find_max_pension_for_funcs(_thr, _adj, cap=cap, tax_year=tax_year)


def tapered_sacrifice_cap_inside_ir35(
    annual_assignment: int,
    annual_margin: int,
    *,
    is_paystream: bool = False,
    admin_charge: int = 0,
    weeks: float = 0,
    other_income: float = 0,
    existing_income: float = 0,
    existing_dividends: float = 0,
    cap: int | None = None,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> int:
    """Canonical tapered Annual Allowance cap for Inside IR35 sacrifice.

    PayStream: threshold/adjusted depend on the sacrifice itself, so
    delegate to :func:`paystream_max_pension`. Generic umbrella:
    threshold = gross-without-sacrifice + other + existing (constant).

    Args:
        annual_assignment: Annual assignment value before margin and
            salary sacrifice.
        annual_margin: Annual umbrella margin deducted from the
            assignment.
        is_paystream: Whether the PayStream model applies. Defaults
            to False.
        admin_charge: Annual PayStream admin charge. Defaults to 0.
        weeks: Contract weeks for the PayStream EC pension. Defaults
            to 0 (no pension charge).
        other_income: Other taxable income included in threshold
            income. Defaults to 0.
        existing_income: Income already earned this tax year, included
            in threshold income. Defaults to 0.
        existing_dividends: Dividends already received this tax year,
            included in threshold income. Defaults to 0.
        cap: Upper bound to apply to the resulting cap; ``None``
            returns the uncapped tapered allowance.
        tax_year: Tax year whose rates apply. Defaults to
            ``TAX_YEAR_2026_27``.

    Returns:
        Maximum salary sacrifice allowed by the tapered Annual
        Allowance, capped at ``cap`` when provided.
    """
    if is_paystream:
        return paystream_max_pension(
            annual_assignment,
            annual_margin,
            admin_charge,
            weeks=weeks,
            other_income=other_income,
            existing_income=existing_income,
            existing_dividends=existing_dividends,
            cap=cap,
            tax_year=tax_year,
        )
    budget = annual_assignment - annual_margin
    ref_gross = solve_gross_salary(budget, tax_year=tax_year)
    threshold = round(ref_gross + other_income + existing_income + existing_dividends)
    # Adjusted = threshold for salary sacrifice (counted once, PTM057100).
    result = calc_annual_allowance(threshold, threshold, tax_year=tax_year).annual_allowance
    return result if cap is None else min(result, cap)


def tapered_sacrifice_cap_paye(salary: int, other_income: float = 0, tax_year: TaxYear = TAX_YEAR_2026_27) -> int:
    """Canonical tapered Annual Allowance cap for PAYE salary sacrifice.

    Threshold income is salary + other income (the sacrifice add-back
    cancels). Adjusted income equals threshold income for salary
    sacrifice (PTM057100: net income + pension input, with the
    sacrificed amount already added back in threshold income), so the
    cap does not shrink as the sacrifice grows.

    Args:
        salary: Annual PAYE gross salary before salary sacrifice.
        other_income: Other taxable income included in threshold
            income. Defaults to 0.
        tax_year: Tax year whose rates apply. Defaults to
            ``TAX_YEAR_2026_27``.

    Returns:
        Maximum salary sacrifice allowed by the tapered Annual
        Allowance.
    """
    threshold_income = round(salary + other_income)
    return calc_annual_allowance(threshold_income, threshold_income, tax_year=tax_year).annual_allowance


def student_loan_results(
    income: float,
    student_loan_plan: StudentLoanPlan | None,
    postgraduate_loan: bool,
    existing_income: float = 0,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> tuple[StudentLoanResult | None, StudentLoanResult | None, int]:
    """Undergraduate and postgraduate results and their combined repayment.

    Shared by all four calculators. The composition of
    ``existing_income`` differs per mode and is the caller's job.

    Args:
        income: Income for the tax year to calculate repayments on.
        student_loan_plan: Undergraduate loan plan (``"plan1"``,
            ``"plan2"``, ``"plan4"`` or ``"plan5"``), or ``None`` for no
            undergraduate repayment.
        postgraduate_loan: Whether a Postgraduate Loan (Plan 3)
            repayment applies.
        existing_income: Amount already earned this tax year that
            consumes the repayment threshold. Defaults to 0.
        tax_year: Tax year whose rates apply. Defaults to
            ``TAX_YEAR_2026_27``.

    Returns:
        Tuple of undergraduate result (or ``None``), postgraduate result
        (or ``None``), and their combined repayment.
    """
    sl_result = (
        calc_student_loan(income, student_loan_plan, existing_income, tax_year=tax_year) if student_loan_plan else None
    )
    pgl_result = calc_postgraduate_loan(income, existing_income, tax_year=tax_year) if postgraduate_loan else None
    sl_total = (sl_result.repayment if sl_result else 0) + (pgl_result.repayment if pgl_result else 0)
    return sl_result, pgl_result, sl_total


def student_loan_steps(
    sl_result: StudentLoanResult | None,
    pgl_result: StudentLoanResult | None,
) -> list[StepLine]:
    """Waterfall lines for student-loan repayments (shared labels/order).

    Args:
        sl_result: Undergraduate student loan result, or ``None``.
        pgl_result: Postgraduate loan result, or ``None``.

    Returns:
        Waterfall lines for any repayments present, in shared order.
    """
    steps: list[StepLine] = []
    if sl_result:
        steps.append(StepLine("Student Loan", -sl_result.repayment, indent=1))
    if pgl_result:
        steps.append(StepLine("Postgraduate Loan (Plan 3)", -pgl_result.repayment, indent=1))
    return steps


def tapered_aa_step(aa_result: AnnualAllowanceResult | None) -> StepLine | None:
    """Tapered Annual Allowance note line, or ``None`` when not tapered.

    Args:
        aa_result: Annual Allowance result to inspect, or ``None``.

    Returns:
        Note line naming the tapered allowance, or ``None`` when the
        allowance is not tapered.
    """
    if aa_result and aa_result.tapered:
        return StepLine(
            f"Annual Allowance (tapered to £{aa_result.annual_allowance:,})",
            0,
            indent=1,
        )
    return None


def require_non_negative(label: str, value: float) -> None:
    """Raise ``ValueError`` when *value* is negative.

    Args:
        label: Field name used in the error message.
        value: Amount to check.

    Raises:
        ValueError: If *value* is less than 0, with message
            ``f"{label} must be >= 0"``.
    """
    if value < 0:
        raise ValueError(f"{label} must be >= 0")
