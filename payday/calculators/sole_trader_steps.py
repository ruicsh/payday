from dataclasses import dataclass
from datetime import date

from payday.calculators.common import student_loan_steps, tapered_aa_step
from payday.high_income_child_benefit_charge import apply_hicbc_inputs, hicbc_result_and_steps
from payday.models import (
    AnnualAllowanceResult,
    CanonicalRegion,
    Class4NIResult,
    HICBCResult,
    IncomeTaxResult,
    SoleTraderBreakdownInputs,
    StepLine,
    StudentLoanPlan,
    StudentLoanResult,
)
from payday.tax_years import TAX_YEAR_2026_27, TaxYear


@dataclass(frozen=True)
class CalculationContext:
    """Context for assembling sole-trader waterfall steps and Self Assessment cash.

    Attributes:
        turnover: Turnover for the contract period.
        business_expenses: Allowable expenses deducted from turnover.
        trading_profit: Trading profit after business expenses.
        pension: Capped net personal pension contribution (relief at
            source).
        taxable_profit: Profit amount shown as taxable after pension.
        pa_label: Personal Allowance step label, including the tapered
            suffix when applicable.
        remaining_pa: Personal Allowance remaining after existing
            income.
        it_result: Income tax calculation result.
        class4_result: Class 4 National Insurance calculation result.
        sl_result: Undergraduate student loan result, or ``None``.
        pgl_result: Postgraduate loan result, or ``None``.
        aa_result: Annual Allowance result, or ``None``.
        ani: Adjusted net income in pounds.
        has_child_benefit: Whether High Income Child Benefit Charge
            applies.
        num_children: Number of children for the High Income Child
            Benefit Charge advisory.
        is_first_year_sole_trader: Whether payments on account apply
            to the Self Assessment bill.
        annual_take_home: Annual take-home amount, in pounds.
        take_home_20_day: Take-home amount scaled to 20 days, in
            pounds.
        year_taxable_income: Income taxable for the year, including
            existing and other income, in pounds.
        day_rate: Daily rate.
        working_days: Number of working days on the contract.
        effective_days: Pro-rated working-days count actually used.
        other_income: Other taxable income for the tax year.
        region: ``"scotland"`` for Scottish rates, anything else for
            rUK.
        start_date: Contract start date, or ``None`` for the full
            tax year.
        months: Number of months in the pro-rated contract period.
        period_label: Pro-rated contract period label, or ``None``
            for the full tax year.
        existing_income: Employment income already earned this tax
            year.
        existing_self_employment: Self-employment profit already
            earned this tax year.
        student_loan_plan: ``"plan1"``/``"plan2"``/``"plan4"``/
            ``"plan5"`` or ``None``.
        postgraduate_loan: Whether a Postgraduate Loan (Plan 3)
            repayment applies.
        hicbc_result: High Income Child Benefit Charge result, or
            ``None`` when not applicable. Defaults to ``None`` at
            steps construction; the computed result is passed to
            ``build_inputs`` separately.
        tax_year: Tax year whose rates apply.
    """

    turnover: int
    business_expenses: int
    trading_profit: int
    pension: int
    taxable_profit: int
    pa_label: str
    remaining_pa: int
    it_result: IncomeTaxResult
    class4_result: Class4NIResult
    sl_result: StudentLoanResult | None
    pgl_result: StudentLoanResult | None
    aa_result: AnnualAllowanceResult | None
    ani: int
    has_child_benefit: bool
    num_children: int
    is_first_year_sole_trader: bool
    annual_take_home: int
    take_home_20_day: int
    year_taxable_income: int
    day_rate: int
    working_days: int
    effective_days: int
    other_income: float
    region: CanonicalRegion | None
    start_date: date | None
    months: int
    period_label: str | None
    existing_income: float
    existing_self_employment: float
    student_loan_plan: StudentLoanPlan | None
    postgraduate_loan: bool
    hicbc_result: HICBCResult | None = None
    tax_year: TaxYear = TAX_YEAR_2026_27


def sole_trader_steps_and_hicbc(ctx: CalculationContext) -> tuple[list[StepLine], HICBCResult | None, int, int]:
    """Assemble the sole-trader waterfall steps and Self Assessment cash.

    Args:
        ctx: Step assembly context.

    Returns:
        Tuple of the waterfall steps, the High Income Child Benefit
        Charge result (or ``None`` when not applicable), the Self
        Assessment bill, and the cash needed for Self Assessment.
    """
    steps = [
        StepLine("Turnover", ctx.turnover),
    ]
    if ctx.business_expenses:
        steps.append(StepLine("Business Expenses", -ctx.business_expenses, indent=1))
    steps.append(StepLine("Trading Profit", ctx.trading_profit, is_subtotal=True))
    if ctx.pension:
        steps.append(StepLine("Personal Pension", -ctx.pension, indent=1))
        steps.append(StepLine("Taxable Profit", ctx.taxable_profit, is_subtotal=True))
    steps += [
        StepLine(ctx.pa_label, -ctx.remaining_pa, indent=1),
        StepLine("Taxable Income", ctx.it_result.taxable_income, indent=1),
        StepLine("Income Tax", -ctx.it_result.total_tax, indent=1),
        StepLine("Class 4 NI", -ctx.class4_result.total_ni, indent=1),
    ]
    steps += student_loan_steps(ctx.sl_result, ctx.pgl_result)
    aa_step = tapered_aa_step(ctx.aa_result)
    if aa_step:
        steps.append(aa_step)

    # HICBC advisory (shared helper).
    hicbc_result, hicbc_steps = hicbc_result_and_steps(
        ctx.ani, has_child_benefit=ctx.has_child_benefit, num_children=ctx.num_children, tax_year=ctx.tax_year
    )
    steps.extend(hicbc_steps)

    # Payments on Account — cash needed for Self Assessment.
    # HMRC requires two 50% advance payments towards next year's bill
    # when the current Self Assessment bill (Income Tax + Class 4 NI)
    # exceeds the tax year's payments-on-account threshold. First-year
    # cash outflow is therefore 200% of the bill (balancing payment +
    # 2 × the tax year's payments-on-account rate).
    # https://www.gov.uk/understand-self-assessment-bill/payments-on-account
    # Note: student loan and HICBC are collected via Self Assessment but
    # are excluded from the payments-on-account base.
    self_assessment_bill = ctx.it_result.total_tax + ctx.class4_result.total_ni
    if ctx.is_first_year_sole_trader and self_assessment_bill > ctx.tax_year.payments_on_account_threshold:
        cash_needed = round(self_assessment_bill * (1 + 2 * ctx.tax_year.payments_on_account_rate))
    else:
        cash_needed = self_assessment_bill

    steps += [
        StepLine("Annual Take-Home", ctx.annual_take_home, is_subtotal=True),
        StepLine("20-Day Take-Home", ctx.take_home_20_day),
        StepLine("Year Taxable Income", ctx.year_taxable_income, is_subtotal=True),
        StepLine("Cash Needed for Self Assessment", cash_needed),
    ]
    return steps, hicbc_result, self_assessment_bill, cash_needed


def build_inputs(
    ctx: CalculationContext,
    hicbc_result: HICBCResult | None,
    self_assessment_bill: int,
    cash_needed: int,
) -> SoleTraderBreakdownInputs:
    """Build the sole-trader breakdown inputs dict recorded on the result.

    Args:
        ctx: Inputs assembly context.
        hicbc_result: High Income Child Benefit Charge result computed
            by ``sole_trader_steps_and_hicbc``, or ``None``.
        self_assessment_bill: Self Assessment bill, in pounds,
            computed by ``sole_trader_steps_and_hicbc``.
        cash_needed: Cash needed for Self Assessment, in pounds,
            computed by ``sole_trader_steps_and_hicbc``.

    Returns:
        Inputs dict recorded on the sole-trader breakdown, with each
        conditional key present only when its condition holds.
    """
    aa_result = ctx.aa_result
    period_label = ctx.period_label
    inputs: SoleTraderBreakdownInputs = {
        "day_rate": ctx.day_rate,
        "working_days": ctx.working_days,
        "effective_working_days": ctx.effective_days,
    }
    if ctx.other_income:
        inputs["other_income"] = ctx.other_income
    if aa_result and aa_result.tapered:
        inputs["annual_allowance"] = aa_result.annual_allowance
        inputs["threshold_income"] = aa_result.threshold_income
        inputs["adjusted_income"] = aa_result.adjusted_income
    if ctx.business_expenses:
        inputs["business_expenses"] = ctx.business_expenses
    if ctx.pension:
        inputs["personal_pension"] = ctx.pension
    if ctx.region == "scotland":
        inputs["region"] = "scotland"
    if period_label and ctx.start_date is not None:
        inputs["start_date"] = ctx.start_date.isoformat()
        inputs["contract_months"] = ctx.months
        inputs["contract_period"] = period_label
    if ctx.existing_income:
        inputs["existing_income"] = ctx.existing_income
    if ctx.existing_self_employment:
        inputs["existing_self_employment"] = ctx.existing_self_employment
    if ctx.student_loan_plan:
        inputs["student_loan_plan"] = ctx.student_loan_plan
    if ctx.postgraduate_loan:
        inputs["postgraduate_loan"] = True
    if ctx.is_first_year_sole_trader:
        inputs["is_first_year_sole_trader"] = True
    # Always expose the Self Assessment cash figure (used by the
    # "Cash Needed for Self Assessment" step and for programmatic access
    # via SalaryBreakdown.self_assessment_cash_needed).
    inputs["self_assessment_bill"] = self_assessment_bill
    inputs["self_assessment_cash_needed"] = cash_needed
    apply_hicbc_inputs(inputs, hicbc_result, ctx.has_child_benefit, tax_year=ctx.tax_year)
    return inputs
