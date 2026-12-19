from dataclasses import dataclass

from payday.annual_allowance import (
    calc_adjusted_income,
    calc_annual_allowance,
)
from payday.calculators.common import (
    require_non_negative,
    student_loan_results,
    student_loan_steps,
    tapered_aa_step,
    tapered_sacrifice_cap_paye,
)
from payday.constants import DEFAULT_PENSION_METHOD, VALID_PENSION_METHODS
from payday.high_income_child_benefit_charge import apply_hicbc_inputs, hicbc_result_and_steps
from payday.income_tax import (
    calc_adjusted_net_income,
    calc_income_tax,
    calc_personal_allowance,
)
from payday.models import (
    AnnualAllowanceResult,
    CanonicalRegion,
    EmployeeNIResult,
    HICBCResult,
    IncomeTaxResult,
    NICategory,
    PayeBreakdownInputs,
    PensionMethod,
    PensionResult,
    SalaryBreakdown,
    StepLine,
    StudentLoanPlan,
    StudentLoanResult,
)
from payday.national_insurance import calc_employee_ni
from payday.pension import (
    calc_pension,
    employee_net_contribution,
    pension_tax_params,
)
from payday.tax_years import TAX_YEAR_2026_27, TaxYear


def _validate_calculate(
    pension_method: PensionMethod,
    salary: int,
    salary_sacrifice: int,
    other_income: float,
) -> None:
    """Validate the checked ``PAYECalculator.calculate`` arguments.

    Args:
        pension_method: Pension method to validate against the valid
            pension methods.
        salary: Annual gross salary before salary sacrifice.
        salary_sacrifice: Annual salary sacrifice amount.
        other_income: Other taxable income for the tax year.

    Raises:
        ValueError: If ``pension_method`` is not a valid pension
            method, ``salary`` < 0, ``salary_sacrifice`` < 0, or
            ``other_income`` < 0.
    """
    if pension_method not in VALID_PENSION_METHODS:
        raise ValueError(f"pension_method must be one of {sorted(VALID_PENSION_METHODS)}, got '{pension_method}'")
    require_non_negative("salary", salary)
    require_non_negative("salary_sacrifice", salary_sacrifice)
    require_non_negative("other_income", other_income)


def _aa_result_and_capped_sacrifice(
    salary: int,
    salary_sacrifice: int,
    other_income: float,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> tuple[int, AnnualAllowanceResult | None, PensionResult]:
    """Cap salary sacrifice by the tapered Annual Allowance and compute it.

    Args:
        salary: Annual gross salary before salary sacrifice.
        salary_sacrifice: Annual salary sacrifice amount requested.
        other_income: Other taxable income for the tax year.
        tax_year: Tax year whose rates apply. Defaults to
            ``TAX_YEAR_2026_27``.

    Returns:
        Tuple of the (possibly capped) salary sacrifice amount, the
        Annual Allowance result, and the pre-computed auto-enrolment
        pension result for ``salary``.
    """
    # Annual Allowance taper — cap salary sacrifice when threshold/
    # adjusted income triggers the taper. Per-mode isolation: threshold
    # is salary + other_income (add-back cancels), adjusted = threshold
    # + sacrifice. See annual_allowance.py for HMRC definitions.
    aa_result = None
    # Pre-compute auto-enrolment pension for AA when no sacrifice
    _auto_pension = calc_pension(salary, tax_year=tax_year)
    _auto_employee = _auto_pension.employee_contribution
    _auto_employer = _auto_pension.employer_contribution
    if salary_sacrifice:
        threshold_income = round(salary + other_income)
        max_allowed = tapered_sacrifice_cap_paye(salary, other_income, tax_year=tax_year)
        salary_sacrifice = min(salary_sacrifice, max_allowed)
        # Adjusted = threshold for salary sacrifice (counted once).
        adjusted_income = threshold_income
        aa_result = calc_annual_allowance(threshold_income, adjusted_income, tax_year=tax_year)
    else:
        # No sacrifice: still compute AA for display when tapered (auto-enrolment).
        # For AA, threshold = total income − gross employee contribution
        # (net-pay reduces taxable pay; RAS subtracts grossed-up — both = G)
        # and adjusted = threshold + total pension input (Er + G).
        threshold_income = round(salary - _auto_employee + other_income)
        pension_input = _auto_employee + _auto_employer
        adjusted_income = calc_adjusted_income(threshold_income, pension_input, tax_year=tax_year)
        aa_result = calc_annual_allowance(threshold_income, adjusted_income, tax_year=tax_year)
        # Auto-enrolment is only ~£3.5k so it never exceeds AA; no capping needed.
    return salary_sacrifice, aa_result, _auto_pension


def _pension_and_ani(
    salary_sacrifice: int,
    effective_gross: int,
    other_income: float,
    pension_method: PensionMethod,
    auto_pension: PensionResult,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> tuple[PensionResult, int, int, int]:
    """Compute the workplace pension result and adjusted net income.

    Args:
        salary_sacrifice: Annual salary sacrifice amount (already
            capped by the Annual Allowance taper).
        effective_gross: Gross salary after salary sacrifice.
        other_income: Other taxable income for the tax year.
        pension_method: Workplace pension method, ``"net_pay"`` or
            ``"relief_at_source"``.
        auto_pension: Pre-computed auto-enrolment pension result for
            the gross salary, reused when there is no sacrifice.
        tax_year: Tax year whose rates apply. Defaults to
            ``TAX_YEAR_2026_27``.

    Returns:
        Tuple of the pension result, taxable gross amount, basic-rate
        band extension, and adjusted net income.
    """
    # Pension + ANI for the non-sacrifice branch (method-aware)
    if salary_sacrifice:
        pension_result = PensionResult(
            eligible=False,
            qualifying_earnings=0,
            employee_contribution=0,
            employer_contribution=0,
        )
        # No workplace pension when sacrificing; method irrelevant
        taxable_gross = effective_gross
        band_extension = 0
        ani = calc_adjusted_net_income(
            employment_income=round(effective_gross + other_income),
            tax_year=tax_year,
        )
    else:
        # No sacrifice: effective_gross == salary, reuse the
        # auto-enrolment pension computed above for the AA check.
        pension_result = auto_pension
        _gross_employee = pension_result.employee_contribution
        taxable_gross, band_extension = pension_tax_params(
            effective_gross, _gross_employee, pension_method, tax_year=tax_year
        )
        if pension_method == "net_pay":
            ani = calc_adjusted_net_income(
                employment_income=round(taxable_gross + other_income),
                tax_year=tax_year,
            )
        else:  # relief_at_source: deduct the gross amount directly
            # (grossing a rounded net amount back up can drift ANI by £1)
            ani = calc_adjusted_net_income(
                employment_income=round(effective_gross + other_income),
                gross_pension_contributions=_gross_employee,
                tax_year=tax_year,
            )
    return pension_result, taxable_gross, band_extension, ani


@dataclass(frozen=True)
class _StepsContext:
    """Context for assembling PAYE waterfall steps and the HICBC advisory.

    Attributes:
        salary: Annual gross salary before salary sacrifice.
        salary_sacrifice: Annual salary sacrifice amount (already
            capped by the Annual Allowance taper).
        other_income: Other taxable income for the tax year.
        effective_gross: Gross salary after salary sacrifice.
        pa_label: Personal Allowance step label, including the tapered
            suffix when applicable.
        pa: Personal Allowance amount applied.
        it_result: Income tax calculation result.
        ni_result: Employee National Insurance calculation result.
        pension_deduction: Pension amount deducted from take-home pay.
        sl_result: Undergraduate student loan result, or ``None``.
        pgl_result: Postgraduate loan result, or ``None``.
        aa_result: Annual Allowance result, or ``None``.
        ani: Adjusted net income in pounds.
        has_child_benefit: Whether High Income Child Benefit Charge
            applies.
        num_children: Number of children for the High Income Child
            Benefit Charge advisory.
        annual_take_home: Annual take-home amount, in pounds.
        monthly_take_home: Monthly take-home amount, in pounds.
        tax_year: Tax year whose rates apply.
    """

    salary: int
    salary_sacrifice: int
    other_income: float
    effective_gross: int
    pa_label: str
    pa: int
    it_result: IncomeTaxResult
    ni_result: EmployeeNIResult
    pension_deduction: int
    sl_result: StudentLoanResult | None
    pgl_result: StudentLoanResult | None
    aa_result: AnnualAllowanceResult | None
    ani: int
    has_child_benefit: bool
    num_children: int
    annual_take_home: int
    monthly_take_home: int
    tax_year: TaxYear = TAX_YEAR_2026_27


def _paye_steps_and_hicbc(ctx: _StepsContext) -> tuple[list[StepLine], HICBCResult | None, int]:
    """Assemble the PAYE waterfall steps and the HICBC advisory result.

    Args:
        ctx: Step assembly context.

    Returns:
        Tuple of the waterfall steps, the High Income Child Benefit
        Charge result (or ``None`` when not applicable), and the year
        taxable income.
    """
    steps = [
        StepLine("Annual Gross Salary", ctx.salary),
    ]

    if ctx.salary_sacrifice:
        steps.append(StepLine("Salary Sacrifice", -ctx.salary_sacrifice, indent=1))
        steps.append(StepLine("Monthly Sacrifice", -(ctx.salary_sacrifice // 12), indent=2))
        steps.append(StepLine("Adjusted Gross Salary", ctx.effective_gross, is_subtotal=True))

    steps += [
        StepLine(ctx.pa_label, -ctx.pa, indent=1),
        StepLine("Taxable Income", ctx.it_result.taxable_income, indent=1),
        StepLine("Income Tax", -ctx.it_result.total_tax, indent=1),
        StepLine("National Insurance", -ctx.ni_result.total_ni, indent=1),
    ]

    if not ctx.salary_sacrifice:
        steps.append(
            StepLine(
                "Pension Contribution",
                -ctx.pension_deduction,
                indent=1,
            )
        )

    steps += student_loan_steps(ctx.sl_result, ctx.pgl_result)

    # Annual Allowance taper note — only when tapered below £60k.
    aa_step = tapered_aa_step(ctx.aa_result)
    if aa_step:
        steps.append(aa_step)

    # HICBC advisory (shared helper).
    hicbc_result, hicbc_steps = hicbc_result_and_steps(
        ctx.ani, has_child_benefit=ctx.has_child_benefit, num_children=ctx.num_children, tax_year=ctx.tax_year
    )
    steps.extend(hicbc_steps)

    year_taxable_income = round(ctx.effective_gross + ctx.other_income)

    steps += [
        StepLine("Annual Take-Home", ctx.annual_take_home, is_subtotal=True),
        StepLine("Monthly Take-Home", ctx.monthly_take_home),
        StepLine("Year Taxable Income", year_taxable_income, is_subtotal=True),
    ]
    return steps, hicbc_result, year_taxable_income


def _build_inputs(
    salary: int,
    ni_category: NICategory,
    other_income: float,
    aa_result: AnnualAllowanceResult | None,
    region: CanonicalRegion | None,
    pension_method: PensionMethod,
    salary_sacrifice: int,
    student_loan_plan: StudentLoanPlan | None,
    postgraduate_loan: bool,
    hicbc_result: HICBCResult | None,
    has_child_benefit: bool,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> PayeBreakdownInputs:
    """Build the PAYE breakdown inputs dict recorded on the result.

    Args:
        salary: Annual gross salary before salary sacrifice.
        ni_category: NI category letter.
        other_income: Other taxable income for the tax year.
        aa_result: Annual Allowance result, or ``None``.
        region: ``"scotland"`` for Scottish rates, anything else for
            rUK.
        pension_method: Workplace pension method, ``"net_pay"`` or
            ``"relief_at_source"``.
        salary_sacrifice: Annual salary sacrifice amount (already
            capped by the Annual Allowance taper).
        student_loan_plan: ``"plan1"``/``"plan2"``/``"plan4"``/
            ``"plan5"`` or ``None``.
        postgraduate_loan: Whether a Postgraduate Loan (Plan 3)
            repayment applies.
        hicbc_result: High Income Child Benefit Charge result, or
            ``None`` when not applicable.
        has_child_benefit: Whether High Income Child Benefit Charge
            applies.
        tax_year: Tax year whose rates apply. Defaults to
            ``TAX_YEAR_2026_27``.

    Returns:
        Inputs dict recorded on the PAYE breakdown, with each
        conditional key present only when its condition holds.
    """
    inputs: PayeBreakdownInputs = {"salary": salary}
    if ni_category.upper() != "A":
        inputs["ni_category"] = ni_category.upper()
    if other_income:
        inputs["other_income"] = other_income
    if aa_result and aa_result.tapered:
        inputs["annual_allowance"] = aa_result.annual_allowance
        inputs["threshold_income"] = aa_result.threshold_income
        inputs["adjusted_income"] = aa_result.adjusted_income
    if region == "scotland":
        inputs["region"] = "scotland"
    if pension_method == "net_pay":
        inputs["pension_method"] = "net_pay"
    if salary_sacrifice:
        inputs["salary_sacrifice"] = salary_sacrifice
    if student_loan_plan:
        inputs["student_loan_plan"] = student_loan_plan
    if postgraduate_loan:
        inputs["postgraduate_loan"] = True
    apply_hicbc_inputs(inputs, hicbc_result, has_child_benefit, tax_year=tax_year)
    return inputs


class PAYECalculator:
    """PAYE (employed) calculator.

    Computes gross salary through income tax, employee NI, pension and
    student loan to the monthly take-home figure. All methods are
    static; the calculator holds no instance state.
    """

    @staticmethod
    def calculate(
        salary: int,
        salary_sacrifice: int = 0,
        other_income: float = 0,
        region: CanonicalRegion | None = None,
        student_loan_plan: StudentLoanPlan | None = None,
        postgraduate_loan: bool = False,
        has_child_benefit: bool = False,
        num_children: int = 1,
        pension_method: PensionMethod = DEFAULT_PENSION_METHOD,
        ni_category: NICategory = "A",
        tax_year: TaxYear = TAX_YEAR_2026_27,
    ) -> SalaryBreakdown[PayeBreakdownInputs]:
        """PAYE: Gross → IT + EE NI + Pension + Student Loan → take-home (monthly).

        Income Tax: https://www.gov.uk/income-tax-rates
        Scottish Income Tax: https://www.gov.uk/scottish-income-tax
        Employee NI:
        https://www.gov.uk/government/publications/rates-and-allowances-national-insurance-contributions
        Pension: https://www.gov.uk/workplace-pensions/what-you-your-employer-and-the-government-pay
        Pension Annual Allowance: https://www.gov.uk/tax-on-your-private-pension/annual-allowance
        Tapered Annual Allowance:
        https://www.gov.uk/guidance/pension-schemes-work-out-your-tapered-annual-allowance
        Student Loan: https://www.gov.uk/repaying-your-student-loan/what-you-pay
        Pension tax relief: https://www.gov.uk/tax-on-your-private-pension/pension-tax-relief

        Args:
            salary: Annual gross salary before salary sacrifice. Must
                be >= 0.
            salary_sacrifice: Annual salary sacrifice amount. Defaults
                to 0. Must be >= 0.
            other_income: All other taxable income (savings, property,
                etc.) for the tax year. It reduces the remaining
                Personal Allowance / rate bands and feeds the Annual
                Allowance taper. Defaults to 0. Must be >= 0.
            region: ``"scotland"`` for Scottish rates, anything else
                for rUK.
            student_loan_plan: ``"plan1"``/``"plan2"``/``"plan4"``/
                ``"plan5"`` or ``None``.
            postgraduate_loan: Stacks a 6% Postgraduate Loan (Plan 3)
                repayment on top (England & Wales only). Defaults to
                False.
            has_child_benefit: Whether High Income Child Benefit Charge
                applies. Defaults to False.
            num_children: Number of children for the High Income Child
                Benefit Charge advisory. Defaults to 1.
            pension_method: ``"relief_at_source"`` (default — the most
                common workplace scheme, e.g. NEST; member pays 80% from
                net pay, provider claims 20% basic-rate relief and the
                basic-rate band is extended) or ``"net_pay"``
                (contribution deducted before tax; relief at marginal
                rate). Only applies to the auto-enrolment workplace
                pension; salary sacrifice is handled separately.
            ni_category: NI category letter (``"A"`` default).
            tax_year: Tax year whose rates apply. Defaults to
                ``TAX_YEAR_2026_27``.

        Returns:
            SalaryBreakdown (mode "PAYE") with waterfall steps, annual
            and monthly take-home, and income tax, employee NI,
            pension, Annual Allowance, student loan, postgraduate loan
            and High Income Child Benefit Charge results.

        Raises:
            ValueError: If ``pension_method`` is not a valid pension
                method, ``salary`` < 0, ``salary_sacrifice`` < 0, or
                ``other_income`` < 0.
        """
        _validate_calculate(pension_method, salary, salary_sacrifice, other_income)
        salary_sacrifice, aa_result, _auto_pension = _aa_result_and_capped_sacrifice(
            salary, salary_sacrifice, other_income, tax_year=tax_year
        )

        effective_gross = salary - salary_sacrifice

        pension_result, taxable_gross, band_extension, ani = _pension_and_ani(
            salary_sacrifice, effective_gross, other_income, pension_method, _auto_pension, tax_year=tax_year
        )
        pa, tapered = calc_personal_allowance(ani, tax_year=tax_year)
        if salary_sacrifice:
            it_result = calc_income_tax(
                effective_gross,
                pa,
                existing_income=round(other_income),
                region=region,
                tax_year=tax_year,
            )
        else:
            it_result = calc_income_tax(
                taxable_gross,
                pa,
                existing_income=round(other_income),
                region=region,
                basic_rate_band_extension=band_extension,
                tax_year=tax_year,
            )
        ni_result = calc_employee_ni(effective_gross, ni_category, tax_year=tax_year)

        sl_result, pgl_result, sl_total = student_loan_results(
            effective_gross, student_loan_plan, postgraduate_loan, tax_year=tax_year
        )

        # Take-home deducts the member amount (net for RAS, full for net_pay)
        pension_deduction = (
            0
            if salary_sacrifice
            else employee_net_contribution(pension_result.employee_contribution, pension_method, tax_year=tax_year)
        )
        annual_take_home = effective_gross - it_result.total_tax - ni_result.total_ni - pension_deduction - sl_total
        monthly_take_home = annual_take_home // 12

        pa_label = "Personal Allowance" + (" (tapered)" if tapered else "")

        steps, hicbc_result, year_taxable_income = _paye_steps_and_hicbc(
            _StepsContext(
                salary=salary,
                salary_sacrifice=salary_sacrifice,
                other_income=other_income,
                effective_gross=effective_gross,
                pa_label=pa_label,
                pa=pa,
                it_result=it_result,
                ni_result=ni_result,
                pension_deduction=pension_deduction,
                sl_result=sl_result,
                pgl_result=pgl_result,
                aa_result=aa_result,
                ani=ani,
                has_child_benefit=has_child_benefit,
                num_children=num_children,
                annual_take_home=annual_take_home,
                monthly_take_home=monthly_take_home,
                tax_year=tax_year,
            )
        )

        inputs = _build_inputs(
            salary=salary,
            ni_category=ni_category,
            other_income=other_income,
            aa_result=aa_result,
            region=region,
            pension_method=pension_method,
            salary_sacrifice=salary_sacrifice,
            student_loan_plan=student_loan_plan,
            postgraduate_loan=postgraduate_loan,
            hicbc_result=hicbc_result,
            has_child_benefit=has_child_benefit,
            tax_year=tax_year,
        )

        return SalaryBreakdown(
            mode="PAYE",
            inputs=inputs,
            steps=steps,
            annual_take_home=annual_take_home,
            display_take_home=monthly_take_home,
            year_taxable_income=year_taxable_income,
            income_tax=it_result,
            employee_ni=ni_result,
            pension=pension_result,
            annual_allowance=aa_result,
            student_loan=sl_result,
            postgraduate_loan=pgl_result,
            hicbc=hicbc_result,
            tax_year=tax_year,
        )
