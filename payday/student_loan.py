from payday.models import StudentLoanPlan, StudentLoanResult
from payday.tax_years import TAX_YEAR_2026_27, TaxYear

VALID_STUDENT_LOAN_PLANS: set[str] = {"plan1", "plan2", "plan4", "plan5"}


def _above_threshold(income: float, threshold: int, existing_income: float = 0) -> float:
    """Income from *income* that sits above *threshold* after existing income.

    Returned unrounded: repayment is rounded once at the end (rounding
    the excess first can shift the repayment by £1 for float inputs).

    Args:
        income: Current income amount.
        threshold: Repayment threshold amount.
        existing_income: Income already earned this tax year, reducing
            the remaining threshold. Defaults to 0.

    Returns:
        Amount of *income* above the remaining threshold, unrounded.
    """
    remaining_threshold = max(0, threshold - existing_income)
    return max(0.0, income - remaining_threshold)


def calc_student_loan(
    income: float,
    plan: StudentLoanPlan,
    existing_income: float = 0,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> StudentLoanResult:
    """Student Loan Plan 1/2/4/5 repayment (9% above threshold).

    Source: https://www.gov.uk/repaying-your-student-loan/what-you-pay

    The plan is fixed by where the loan was *funded* and when the course
    started, not where the borrower now lives: SAAS (Scotland) = plan4,
    Student Finance NI = plan1, England = plan1/plan2/plan5 by start
    date, Wales = plan1/plan2.

    Args:
        income: Current income amount.
        plan: Student loan plan, one of ``"plan1"``, ``"plan2"``,
            ``"plan4"``, or ``"plan5"``.
        existing_income: Income already earned this tax year. It
            reduces the remaining threshold before the current *income*
            repays. Defaults to 0.
        tax_year: Tax year whose rates apply. Defaults to 2026/27.

    Returns:
        StudentLoanResult with plan, threshold, rate, income above the
        threshold, and repayment.

    Raises:
        ValueError: Plan is not a valid student loan plan.

    Example:
        >>> calc_student_loan(35000, "plan2").repayment
        505
    """
    if plan not in VALID_STUDENT_LOAN_PLANS:
        raise ValueError(f"Unknown student loan plan: '{plan}'")
    plan_thresholds: dict[str, int] = {
        "plan1": tax_year.student_loan_plan1_threshold,
        "plan2": tax_year.student_loan_plan2_threshold,
        "plan4": tax_year.student_loan_plan4_threshold,
        "plan5": tax_year.student_loan_plan5_threshold,
    }
    threshold = plan_thresholds[plan]
    above = _above_threshold(income, threshold, existing_income)
    repayment = round(above * tax_year.student_loan_undergraduate_rate)
    return StudentLoanResult(
        plan=plan,
        threshold=threshold,
        rate=tax_year.student_loan_undergraduate_rate,
        income_above_threshold=round(above),
        repayment=repayment,
    )


def calc_postgraduate_loan(
    income: float,
    existing_income: float = 0,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> StudentLoanResult:
    """Postgraduate Loan (Plan 3) repayment (6% above £21,000; England & Wales only).

    Source: https://www.gov.uk/repaying-your-student-loan/what-you-pay

    Stacks on top of an undergraduate plan repayment. Postgraduate loans
    funded by Scotland and Northern Ireland are not Plan 3 — they repay
    under the Plan 4 (Scotland) and Plan 1 (Northern Ireland) systems
    instead (see calc_student_loan), combined with the undergraduate
    debt. Lifelong Learning Entitlement and Advanced Learner Loans also
    have no separate parameters: they repay on Plan 5 (post-Aug 2023)
    or Plan 2 (pre-2023) terms.

    Args:
        income: Current income amount.
        existing_income: Income already earned this tax year, reducing
            the remaining threshold. Defaults to 0.
        tax_year: Tax year whose rates apply. Defaults to 2026/27.

    Returns:
        StudentLoanResult with plan ``"postgraduate"``, threshold, rate,
        income above the threshold, and repayment.

    Example:
        >>> calc_postgraduate_loan(30000).repayment
        540
    """
    threshold = tax_year.student_loan_postgraduate_threshold
    above = _above_threshold(income, threshold, existing_income)
    repayment = round(above * tax_year.student_loan_postgraduate_rate)
    return StudentLoanResult(
        plan="postgraduate",
        threshold=threshold,
        rate=tax_year.student_loan_postgraduate_rate,
        income_above_threshold=round(above),
        repayment=repayment,
    )
