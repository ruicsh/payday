from dataclasses import dataclass
from datetime import date

from payday.calculators.common import student_loan_steps, tapered_aa_step
from payday.high_income_child_benefit_charge import apply_hicbc_inputs, hicbc_result_and_steps
from payday.models import (
    AnnualAllowanceResult,
    CanonicalRegion,
    EmployeeNIResult,
    EmployerNIResult,
    HICBCResult,
    IncomeTaxResult,
    InsideIR35BreakdownInputs,
    NICategory,
    PensionMethod,
    StepLine,
    StudentLoanPlan,
    StudentLoanResult,
)
from payday.tax_years import TAX_YEAR_2026_27, TaxYear


@dataclass(frozen=True)
class CalculationContext:
    """Values needed to build Inside IR35 steps and recorded inputs.

    Attributes:
        effective_gross: Gross salary after any salary sacrifice.
        it_result: Income Tax result for ``effective_gross``.
        ee_ni_result: Employee NI result for ``effective_gross``.
        pension_deduction: Pension amount deducted from take-home.
        sl_total: Combined student/postgraduate loan repayment.
        existing_income: Income already earned this tax year.
        existing_dividends: Dividends already received this tax year.
        other_income: Other taxable income.
        effective_days: Effective (pro-rated) working days.
        pa: Personal Allowance before remaining-PA deduction.
        tapered: Whether the Personal Allowance was tapered.
        sacrifice_frequency: ``"monthly"`` or ``"daily"`` sacrifice label mode.
        months: Contract months used for the monthly sacrifice divisor
            and for pro-rating.
        salary_sacrifice: Annual salary sacrifice amount (after cap).
        is_paystream: Whether the PayStream umbrella model applies.
        annual_assignment: Annual assignment value before deductions.
        annual_margin: Annual umbrella margin.
        admin_charge: Annual PayStream admin charge.
        ref_er_ni_total: Reference employer NI without sacrifice (PayStream).
        er_ni_saving: Employer NI saving passed back (PayStream).
        levy: Apprenticeship Levy amount.
        gross: Gross salary before salary-sacrifice adjustment.
        er_ni_result: Employer NI result for ``gross``.
        er_pension_contribution: Employer pension contribution.
        sl_result: Undergraduate student loan result, or ``None``.
        pgl_result: Postgraduate loan result, or ``None``.
        aa_result: Annual Allowance result.
        ani: Adjusted net income for the HICBC advisory.
        has_child_benefit: Whether HICBC applies.
        num_children: Number of children for HICBC.
        day_rate: Daily assignment rate.
        working_days: Number of working days on the contract.
        umbrella_margin_weekly: Weekly umbrella margin.
        ni_category: NI category letter.
        region: ``"scotland"`` for Scottish rates, or ``None``.
        period_label: Contract period label, when pro-rated.
        start_date: Contract start date, when provided.
        pension_method: Pension method.
        student_loan_plan: Undergraduate loan plan, or ``None``.
        postgraduate_loan: Whether a Postgraduate Loan applies.
        hicbc_result: High Income Child Benefit Charge result, or
            ``None``. Defaults to ``None`` at steps construction; the
            computed result is passed to ``build_inputs`` separately.
        employer_pension_saving_charge: Annual PayStream Employer
            Pension Saving charge. Defaults to 0.
        tax_year: Tax year whose rates apply.
    """

    effective_gross: int
    it_result: IncomeTaxResult
    ee_ni_result: EmployeeNIResult
    pension_deduction: int
    sl_total: int
    existing_income: float
    existing_dividends: float
    other_income: float
    effective_days: int
    pa: int
    tapered: bool
    sacrifice_frequency: str
    months: int
    salary_sacrifice: int
    is_paystream: bool
    annual_assignment: int
    annual_margin: int
    admin_charge: int
    ref_er_ni_total: int
    er_ni_saving: int
    levy: int
    gross: int
    er_ni_result: EmployerNIResult
    er_pension_contribution: int
    sl_result: StudentLoanResult | None
    pgl_result: StudentLoanResult | None
    aa_result: AnnualAllowanceResult
    ani: int
    has_child_benefit: bool
    num_children: int
    day_rate: int
    working_days: int
    umbrella_margin_weekly: int
    ni_category: NICategory
    region: CanonicalRegion | None
    period_label: str | None
    start_date: date | None
    pension_method: PensionMethod
    student_loan_plan: StudentLoanPlan | None
    postgraduate_loan: bool
    hicbc_result: HICBCResult | None = None
    employer_pension_saving_charge: int = 0
    tax_year: TaxYear = TAX_YEAR_2026_27


def build_steps_and_take_home(
    ctx: CalculationContext,
) -> tuple[list[StepLine], int, int, int, HICBCResult | None]:
    """Build waterfall steps and take-home figures for ``calculate``.

    Args:
        ctx: Step-building inputs (see ``CalculationContext``).

    Returns:
        Tuple of waterfall steps, annual take-home, 20-day take-home,
        year taxable income, and the HICBC result (or ``None``).
    """
    annual_take_home = (
        ctx.effective_gross - ctx.it_result.total_tax - ctx.ee_ni_result.total_ni - ctx.pension_deduction - ctx.sl_total
    )

    year_taxable_income = round(ctx.effective_gross + ctx.existing_income + ctx.existing_dividends + ctx.other_income)
    take_home_20_day = round(annual_take_home / ctx.effective_days * 20)

    remaining_pa = max(0, ctx.pa - round(ctx.existing_income + ctx.other_income))
    pa_label = "Personal Allowance" + (" (tapered)" if ctx.tapered else "")

    if ctx.sacrifice_frequency == "daily":
        sacrifice_label = "Daily Sacrifice"
        sacrifice_divisor = ctx.effective_days
    else:
        sacrifice_label = "Monthly Sacrifice"
        sacrifice_divisor = ctx.months

    if ctx.salary_sacrifice:
        if ctx.is_paystream:
            steps = [
                StepLine("Assignment Rate", ctx.annual_assignment),
                StepLine("Salary Sacrifice", -ctx.salary_sacrifice, indent=1),
                StepLine(
                    sacrifice_label,
                    -(ctx.salary_sacrifice // sacrifice_divisor),
                    indent=2,
                ),
                StepLine("Umbrella Margin", -ctx.annual_margin, indent=1),
                StepLine("PayStream Admin Charge", -ctx.admin_charge, indent=1),
                StepLine(
                    f"Employer NI ({int(ctx.tax_year.ni_employer_rate * 100)}%)",
                    -ctx.ref_er_ni_total,
                    indent=1,
                ),
                StepLine(
                    "Employer NI saving (passed back)",
                    ctx.er_ni_saving,
                    indent=1,
                ),
                StepLine(
                    f"Apprenticeship Levy ({ctx.tax_year.apprenticeship_levy_rate * 100}%)",
                    -ctx.levy,
                    indent=1,
                ),
                StepLine("Employer Pension", -ctx.er_pension_contribution, indent=1),
                StepLine("Employer Pension Saving", -ctx.employer_pension_saving_charge, indent=1),
                StepLine("Gross Salary", ctx.gross, is_subtotal=True),
            ]
        else:
            steps = [
                StepLine("Assignment Rate", ctx.annual_assignment),
                StepLine("Salary Sacrifice", -ctx.salary_sacrifice, indent=1),
                StepLine(
                    sacrifice_label,
                    -(ctx.salary_sacrifice // sacrifice_divisor),
                    indent=2,
                ),
                StepLine("Umbrella Margin", -ctx.annual_margin, indent=1),
                StepLine(
                    f"Employer NI ({int(ctx.tax_year.ni_employer_rate * 100)}%)",
                    -ctx.er_ni_result.total_er_ni,
                    indent=1,
                ),
                StepLine(
                    f"Apprenticeship Levy ({ctx.tax_year.apprenticeship_levy_rate * 100}%)",
                    -ctx.levy,
                    indent=1,
                ),
                StepLine("Gross Salary", ctx.gross, is_subtotal=True),
            ]
    else:
        steps = [
            StepLine("Assignment Rate", ctx.annual_assignment),
            StepLine("Umbrella Margin", -ctx.annual_margin, indent=1),
            StepLine(
                f"Employer NI ({int(ctx.tax_year.ni_employer_rate * 100)}%)",
                -ctx.er_ni_result.total_er_ni,
                indent=1,
            ),
            StepLine(
                f"Apprenticeship Levy ({ctx.tax_year.apprenticeship_levy_rate * 100}%)",
                -ctx.levy,
                indent=1,
            ),
            StepLine(
                "Employer Pension"
                if ctx.is_paystream
                else f"Employer Pension ({int(ctx.tax_year.pension_employer_rate * 100)}%)",
                -ctx.er_pension_contribution,
                indent=1,
            ),
        ]
        if ctx.is_paystream:
            steps.append(StepLine("Employer Pension Saving", -ctx.employer_pension_saving_charge, indent=1))
        steps.append(StepLine("Gross Salary", ctx.gross, is_subtotal=True))

    steps += [
        StepLine(pa_label, -remaining_pa, indent=1),
        StepLine("Taxable Income", ctx.it_result.taxable_income, indent=1),
        StepLine("Income Tax", -ctx.it_result.total_tax, indent=1),
        StepLine("Employee NI", -ctx.ee_ni_result.total_ni, indent=1),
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

    aa_step = tapered_aa_step(ctx.aa_result)
    if aa_step:
        steps.append(aa_step)

    # HICBC advisory (shared helper).
    hicbc_result, hicbc_steps = hicbc_result_and_steps(
        ctx.ani, has_child_benefit=ctx.has_child_benefit, num_children=ctx.num_children, tax_year=ctx.tax_year
    )
    steps.extend(hicbc_steps)

    steps += [
        StepLine("Annual Take-Home", annual_take_home, is_subtotal=True),
        StepLine("20-Day Take-Home", take_home_20_day),
        StepLine("Year Taxable Income", year_taxable_income, is_subtotal=True),
    ]

    return steps, annual_take_home, take_home_20_day, year_taxable_income, hicbc_result


def build_inputs(ctx: CalculationContext, hicbc_result: HICBCResult | None) -> InsideIR35BreakdownInputs:
    """Build the recorded inputs dict for ``calculate``.

    Args:
        ctx: Input values (see ``CalculationContext``).
        hicbc_result: High Income Child Benefit Charge result computed
            by ``build_steps_and_take_home``, or ``None``.

    Returns:
        Inside IR35 inputs dict, with optional keys present only
        under the conditions previously applied inline in
        ``calculate``.
    """
    inputs: InsideIR35BreakdownInputs = {
        "day_rate": ctx.day_rate,
        "working_days": ctx.working_days,
        "margin_weekly": ctx.umbrella_margin_weekly,
        "effective_working_days": ctx.effective_days,
    }
    if ctx.ni_category.upper() != "A":
        inputs["ni_category"] = ctx.ni_category.upper()
    if ctx.other_income:
        inputs["other_income"] = ctx.other_income
    if ctx.aa_result and ctx.aa_result.tapered:
        inputs["annual_allowance"] = ctx.aa_result.annual_allowance
        inputs["threshold_income"] = ctx.aa_result.threshold_income
        inputs["adjusted_income"] = ctx.aa_result.adjusted_income
    if ctx.region == "scotland":
        inputs["region"] = "scotland"
    if ctx.period_label and ctx.start_date is not None:
        inputs["start_date"] = ctx.start_date.isoformat()
        inputs["contract_months"] = ctx.months
        inputs["contract_period"] = ctx.period_label
    if ctx.existing_income:
        inputs["existing_income"] = ctx.existing_income
    if ctx.existing_dividends:
        inputs["existing_dividends"] = ctx.existing_dividends
    if ctx.is_paystream:
        inputs["is_paystream"] = True
    if ctx.admin_charge:
        inputs["admin_charge"] = ctx.admin_charge
    if ctx.er_pension_contribution and ctx.is_paystream:
        inputs["employer_pension"] = ctx.er_pension_contribution
        inputs["employer_pension_saving"] = ctx.employer_pension_saving_charge
    if ctx.pension_method == "net_pay":
        inputs["pension_method"] = "net_pay"
    if ctx.salary_sacrifice:
        inputs["salary_sacrifice"] = ctx.salary_sacrifice
        if ctx.is_paystream:
            inputs["er_ni_saving"] = ctx.er_ni_saving
    if ctx.student_loan_plan:
        inputs["student_loan_plan"] = ctx.student_loan_plan
    if ctx.postgraduate_loan:
        inputs["postgraduate_loan"] = True
    apply_hicbc_inputs(inputs, hicbc_result, ctx.has_child_benefit, tax_year=ctx.tax_year)
    return inputs
