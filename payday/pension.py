from payday.models import PensionMethod, PensionResult
from payday.tax_years import TAX_YEAR_2026_27, TaxYear


def employee_net_contribution(
    employee_contribution: int,
    method: PensionMethod = "relief_at_source",
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> int:
    """Member amount deducted from take-home for a gross employee contribution.

    For ``relief_at_source`` the member pays 80% from net pay and the
    provider claims 20% basic-rate relief
    (https://www.gov.uk/tax-on-your-private-pension/pension-tax-relief);
    for ``net_pay`` the member pays the full gross amount (deducted
    before tax).

    Args:
        employee_contribution: Gross employee contribution figure from
            :func:`calc_pension`.
        method: Pension tax method, ``"relief_at_source"`` or
            ``"net_pay"``. Defaults to ``"relief_at_source"``.
        tax_year: Tax year whose rates apply. Defaults to 2026/27.

    Returns:
        Member amount deducted from take-home.
    """
    if method == "relief_at_source":
        return round(employee_contribution * tax_year.relief_at_source_net_rate)
    return employee_contribution


def pension_tax_params(
    effective_gross: int,
    gross_employee: int,
    method: PensionMethod,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> tuple[int, int]:
    """Return ``(taxable_gross, band_extension)`` for the pension method.

    * ``net_pay``: taxable is reduced by the gross contribution, no
      extension.
    * ``relief_at_source``: full gross is taxable; basic-rate band
      extended by the gross contribution (HMRC extends 20%/21% band).

    Args:
        effective_gross: Effective gross amount before the pension
            method is applied.
        gross_employee: Gross employee pension contribution.
        method: Pension tax method, ``"net_pay"`` or
            ``"relief_at_source"``.
        tax_year: Tax year whose rates apply. Defaults to 2026/27.

    Returns:
        Tuple of (taxable gross, basic-rate band extension).
    """
    if method == "net_pay":
        return max(0, effective_gross - gross_employee), 0
    return effective_gross, gross_employee


def calc_pension(salary: int, tax_year: TaxYear = TAX_YEAR_2026_27) -> PensionResult:
    """Calculate auto-enrolment pension contributions.

    Pension:
        https://www.gov.uk/workplace-pensions/what-you-your-employer-and-the-government-pay

    Rules:
    - If salary <= PENSION_TRIGGER, no auto-enrolment (eligible = False).
    - Qualifying earnings = Salary between LEL (£6,240) and UEL (£50,270).
    - Employee contribution = 5% of qualifying earnings.
    - Employer contribution = 3% of qualifying earnings.

    Args:
        salary: Salary amount.
        tax_year: Tax year whose rates apply. Defaults to 2026/27.

    Returns:
        PensionResult with eligibility, qualifying earnings, and employee
        and employer contributions.
    """
    if salary <= tax_year.pension_trigger:
        return PensionResult(
            eligible=False,
            qualifying_earnings=0,
            employee_contribution=0,
            employer_contribution=0,
        )

    # Qualifying earnings are capped between LEL and UEL
    basis = min(salary, tax_year.pension_qualifying_upper_limit)
    qualifying_earnings = max(0, basis - tax_year.pension_qualifying_lower_limit)

    employee_contribution = round(qualifying_earnings * tax_year.pension_employee_rate)
    employer_contribution = round(qualifying_earnings * tax_year.pension_employer_rate)

    return PensionResult(
        eligible=True,
        qualifying_earnings=qualifying_earnings,
        employee_contribution=employee_contribution,
        employer_contribution=employer_contribution,
    )
