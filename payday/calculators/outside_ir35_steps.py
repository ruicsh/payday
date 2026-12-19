from dataclasses import dataclass
from datetime import date

from payday.annual_allowance import calc_annual_allowance
from payday.calculators.common import student_loan_results, student_loan_steps, tapered_aa_step
from payday.dividend_tax import calc_dividend_tax
from payday.high_income_child_benefit_charge import apply_hicbc_inputs, hicbc_result_and_steps
from payday.income_tax import calc_adjusted_net_income, calc_income_tax, calc_personal_allowance
from payday.models import (
    AnnualAllowanceResult,
    CanonicalRegion,
    CorporationTaxResult,
    DividendTaxResult,
    EmployeeNIResult,
    EmployerNIResult,
    HICBCResult,
    IncomeTaxResult,
    NICategory,
    OutsideIR35BreakdownInputs,
    StepLine,
    StudentLoanPlan,
    StudentLoanResult,
    VatScheme,
)
from payday.national_insurance import calc_employee_ni
from payday.tax_years import TAX_YEAR_2026_27, TaxYear


@dataclass(frozen=True)
class CalculationContext:
    """Inputs for ``personal_results_and_steps`` and ``build_inputs``.

    Merges the former steps and inputs context field sets into one
    context constructed by ``calculate`` before the personal-results
    step. ``effective_days`` is the resolved (pro-rated) working-days
    count, as ``calculate`` fills it from the pro-rated contract
    before constructing this context. ``net_dividends``,
    ``aa_result`` and ``hicbc_result`` are computed by
    ``personal_results_and_steps`` itself, so they carry defaults
    here and ``calculate`` passes the computed values to
    ``build_inputs`` as explicit parameters.

    Attributes:
        salary: Director salary.
        dividends: Dividends for the period.
        pension: Director pension deducted from revenue.
        expenses: Allowable company expenses deducted from revenue.
        retained: Profit retained in the company.
        profit: Company profit before corporation tax.
        ct_result: Corporation tax result on ``profit``.
        post_tax_profit: Profit after corporation tax.
        revenue: Company revenue for the period.
        er_ni_gross_result: Employer NI result on ``salary`` before
            Employment Allowance.
        ea_used: Employment Allowance amount used against Employer NI.
        vat_profit: Flat Rate VAT surplus included in profit.
        flat_rate: Resolved flat-rate VAT percentage as a decimal.
        existing_income: Income already earned in this tax year.
        existing_dividends: Dividends already received this tax year.
        other_income: Other taxable income.
        region: ``"scotland"`` for Scottish Income Tax on the salary
            slice, or ``None``.
        ni_category: NI category letter.
        student_loan_plan: Undergraduate loan plan, or ``None``.
        postgraduate_loan: Whether a Postgraduate Loan (Plan 3)
            repayment applies.
        has_child_benefit: Whether High Income Child Benefit Charge
            applies.
        num_children: Number of children for the High Income Child
            Benefit Charge advisory.
        day_rate: Daily company rate.
        working_days: Number of working days on the contract.
        employment_allowance: Whether Employment Allowance applies.
        vat_registered: Whether VAT modelling is enabled.
        vat_scheme: VAT scheme, when provided.
        period_label: Contract period label, when pro-rated.
        start_date: Contract start date, when provided.
        months: Contract months used for pro-rating.
        effective_days: Effective (pro-rated) working days used for
            the 20-day take-home figure.
        net_dividends: Dividends net of dividend tax, computed by
            ``personal_results_and_steps``; default placeholder.
        aa_result: Annual Allowance result, computed by
            ``personal_results_and_steps``; default placeholder.
        hicbc_result: High Income Child Benefit Charge result,
            computed by ``personal_results_and_steps``; default
            placeholder.
        tax_year: Tax year whose rates apply.
    """

    salary: int
    dividends: int
    pension: int
    expenses: int
    retained: int
    profit: int
    ct_result: CorporationTaxResult
    post_tax_profit: int
    revenue: int
    er_ni_gross_result: EmployerNIResult
    ea_used: int
    vat_profit: int
    flat_rate: float
    existing_income: float
    existing_dividends: float
    other_income: float
    region: CanonicalRegion | None
    ni_category: NICategory
    student_loan_plan: StudentLoanPlan | None
    postgraduate_loan: bool
    has_child_benefit: bool
    num_children: int
    day_rate: int
    working_days: int
    employment_allowance: bool
    vat_registered: bool
    vat_scheme: VatScheme | None
    period_label: str | None
    start_date: date | None
    months: int
    effective_days: int
    net_dividends: int = 0
    aa_result: AnnualAllowanceResult | None = None
    hicbc_result: HICBCResult | None = None
    tax_year: TaxYear = TAX_YEAR_2026_27


def personal_results_and_steps(
    ctx: CalculationContext,
) -> tuple[
    IncomeTaxResult,
    EmployeeNIResult,
    DividendTaxResult,
    AnnualAllowanceResult,
    int,
    StudentLoanResult | None,
    StudentLoanResult | None,
    int,
    int,
    int,
    list[StepLine],
    HICBCResult | None,
]:
    """Personal tax results, take-home and waterfall steps.

    Runs from the salary income-tax slice through the take-home and
    20-day computation and the steps construction, for the company
    figures already computed by ``calculate``.

    Args:
        ctx: Calculation inputs (see ``CalculationContext``).

    Returns:
        Tuple of income tax result, employee NI result, dividend tax
        result, Annual Allowance result, net dividends, student loan
        result, postgraduate loan result, take-home, 20-day take-home,
        year taxable income, waterfall steps and High Income Child
        Benefit Charge result. This is exactly what ``calculate``
        needs afterwards for its recorded inputs and return value.
    """
    # Personal Allowance depends on total adjusted net income (salary +
    # dividends + existing + other). Computed here for the salary income-tax
    # slice and to keep stacking consistent with dividend_tax (which
    # recomputes it internally from the same inputs).
    ani = calc_adjusted_net_income(
        employment_income=round(ctx.salary + ctx.existing_income + ctx.other_income),
        dividend_income=ctx.dividends + ctx.existing_dividends,
        tax_year=ctx.tax_year,
    )
    pa, _tapered = calc_personal_allowance(ani, tax_year=ctx.tax_year)

    # Income Tax + Employee NI on the salary slice (zero when <= PA / PT).
    # Mirrors inside_ir35.py which computes IT + EE NI on gross salary.
    it_result = calc_income_tax(
        ctx.salary,
        pa,
        existing_income=round(ctx.existing_income + ctx.other_income),
        region=ctx.region,
        tax_year=ctx.tax_year,
    )
    ee_ni_result = calc_employee_ni(ctx.salary, ctx.ni_category, tax_year=ctx.tax_year)

    div_tax_result = calc_dividend_tax(
        ctx.dividends,
        ctx.salary,
        existing_income=round(ctx.existing_income + ctx.other_income),
        existing_dividends=ctx.existing_dividends,
        tax_year=ctx.tax_year,
    )

    # Annual Allowance (for display) — threshold is total income
    # (salary + dividends + other + existing), adjusted adds pension.
    threshold_income = round(
        ctx.salary + ctx.dividends + ctx.other_income + ctx.existing_income + ctx.existing_dividends
    )
    adjusted_income = round(threshold_income + ctx.pension)
    aa_result = calc_annual_allowance(threshold_income, adjusted_income, tax_year=ctx.tax_year)

    # Take-home = salary (net of IT + EE NI) + net dividends - Student Loan.
    # Student loan via Self Assessment is on total income (salary + dividends).
    net_dividends = ctx.dividends - div_tax_result.total_tax
    total_personal_income = ctx.salary + ctx.dividends
    existing_total = ctx.existing_income + ctx.existing_dividends

    sl_result, pgl_result, sl_total = student_loan_results(
        total_personal_income, ctx.student_loan_plan, ctx.postgraduate_loan, existing_total, tax_year=ctx.tax_year
    )

    take_home = ctx.salary - it_result.total_tax - ee_ni_result.total_ni + net_dividends - sl_total

    take_home_20_day = round(take_home / ctx.effective_days * 20) if ctx.effective_days else 0

    year_taxable_income = round(
        ctx.salary + ctx.dividends + ctx.existing_income + ctx.existing_dividends + ctx.other_income
    )

    steps = [
        StepLine("Company Revenue", ctx.revenue),
        StepLine("Director Salary", -ctx.salary, indent=1),
        StepLine(
            f"Employer NI ({int(ctx.tax_year.ni_employer_rate * 100)}%)", -ctx.er_ni_gross_result.total_er_ni, indent=1
        ),
    ]
    if ctx.ea_used:
        steps.append(StepLine("Employment Allowance", ctx.ea_used, indent=1))
    if ctx.vat_profit:
        steps.append(StepLine(f"Flat Rate VAT Surplus ({ctx.flat_rate:.1%})", ctx.vat_profit, indent=1))
    if ctx.expenses:
        steps.append(StepLine("Company Expenses", -ctx.expenses, indent=1))
    if ctx.pension:
        steps.append(StepLine("Director Pension", -ctx.pension, indent=1))
    steps += [
        StepLine("Company Profit", ctx.profit, is_subtotal=True),
        StepLine("Corporation Tax", -ctx.ct_result.total_ct, indent=1),
        StepLine("Distributable Profit", ctx.post_tax_profit, is_subtotal=True),
    ]
    if ctx.retained:
        steps.append(StepLine("Retained in Company", -ctx.retained, indent=1))
    # Salary income tax / NI only shown when non-zero (preserves existing output when salary = £12,570)
    if it_result.total_tax:
        steps.append(StepLine("Income Tax", -it_result.total_tax, indent=1))
    if ee_ni_result.total_ni:
        steps.append(StepLine("Employee NI", -ee_ni_result.total_ni, indent=1))
    steps.append(StepLine("Dividend Tax", -div_tax_result.total_tax, indent=1))
    steps += student_loan_steps(sl_result, pgl_result)
    aa_step = tapered_aa_step(aa_result)
    if aa_step:
        steps.append(aa_step)

    # HICBC advisory (shared helper).
    hicbc_result, hicbc_steps = hicbc_result_and_steps(
        ani, has_child_benefit=ctx.has_child_benefit, num_children=ctx.num_children, tax_year=ctx.tax_year
    )
    steps.extend(hicbc_steps)

    steps += [
        StepLine("Take-Home", take_home, is_subtotal=True),
        StepLine("20-Day Take-Home", take_home_20_day),
        StepLine("Year Taxable Income", year_taxable_income, is_subtotal=True),
    ]
    return (
        it_result,
        ee_ni_result,
        div_tax_result,
        aa_result,
        net_dividends,
        sl_result,
        pgl_result,
        take_home,
        take_home_20_day,
        year_taxable_income,
        steps,
        hicbc_result,
    )


def build_inputs(
    ctx: CalculationContext,
    net_dividends: int | None = None,
    aa_result: AnnualAllowanceResult | None = None,
    hicbc_result: HICBCResult | None = None,
) -> OutsideIR35BreakdownInputs:
    """Build the recorded inputs dict for ``calculate``.

    Args:
        ctx: Input values (see ``CalculationContext``).
        net_dividends: Dividends net of dividend tax, computed by
            ``personal_results_and_steps``. Overrides
            ``ctx.net_dividends`` when provided.
        aa_result: Annual Allowance result, computed by
            ``personal_results_and_steps``. Overrides
            ``ctx.aa_result`` when provided.
        hicbc_result: High Income Child Benefit Charge result,
            computed by ``personal_results_and_steps``. Overrides
            ``ctx.hicbc_result`` when provided.

    Returns:
        Outside IR35 inputs dict, with optional keys present only
        under the conditions previously applied inline in
        ``calculate``.
    """
    resolved_net_dividends = ctx.net_dividends if net_dividends is None else net_dividends
    resolved_aa_result = ctx.aa_result if aa_result is None else aa_result
    resolved_hicbc_result = ctx.hicbc_result if hicbc_result is None else hicbc_result
    inputs: OutsideIR35BreakdownInputs = {
        "day_rate": ctx.day_rate,
        "working_days": ctx.working_days,
        "effective_working_days": ctx.effective_days,
        "salary": ctx.salary,
        "net_dividends": resolved_net_dividends,
    }
    if ctx.ni_category.upper() != "A":
        inputs["ni_category"] = ctx.ni_category.upper()
    if ctx.other_income:
        inputs["other_income"] = ctx.other_income
    if resolved_aa_result and resolved_aa_result.tapered:
        inputs["annual_allowance"] = resolved_aa_result.annual_allowance
        inputs["threshold_income"] = resolved_aa_result.threshold_income
        inputs["adjusted_income"] = resolved_aa_result.adjusted_income
    if ctx.pension:
        inputs["director_pension"] = ctx.pension
    if ctx.expenses:
        inputs["company_expenses"] = ctx.expenses
    if ctx.retained:
        inputs["retained_profit"] = ctx.retained
    if ctx.employment_allowance:
        inputs["employment_allowance"] = True
        if ctx.ea_used:
            inputs["employment_allowance_used"] = ctx.ea_used
    if ctx.vat_registered:
        inputs["vat_registered"] = True
        inputs["vat_scheme"] = ctx.vat_scheme or "none"
        if ctx.vat_scheme == "flat_rate":
            inputs["vat_flat_rate"] = ctx.flat_rate
            inputs["vat_profit"] = ctx.vat_profit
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
    if ctx.student_loan_plan:
        inputs["student_loan_plan"] = ctx.student_loan_plan
    if ctx.postgraduate_loan:
        inputs["postgraduate_loan"] = True
    apply_hicbc_inputs(inputs, resolved_hicbc_result, ctx.has_child_benefit, tax_year=ctx.tax_year)
    return inputs
