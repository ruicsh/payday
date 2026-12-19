from datetime import date

from payday.annual_allowance import (
    calc_annual_allowance,
    find_max_pension_sole_trader,
)
from payday.calculators.common import (
    require_non_negative,
    student_loan_results,
)
from payday.calculators.sole_trader_steps import (
    CalculationContext,
    build_inputs,
    sole_trader_steps_and_hicbc,
)
from payday.income_tax import (
    calc_adjusted_net_income,
    calc_income_tax,
    calc_personal_allowance,
)
from payday.models import (
    AnnualAllowanceResult,
    CanonicalRegion,
    Class4NIResult,
    IncomeTaxResult,
    SalaryBreakdown,
    SoleTraderBreakdownInputs,
    StudentLoanPlan,
    StudentLoanResult,
)
from payday.national_insurance import calc_class4_ni
from payday.tax_year import pro_rate_contract
from payday.tax_years import TAX_YEAR_2026_27, TaxYear


def _validate_calculate(
    working_days: int,
    day_rate: int,
    effective_days: int | None,
    existing_income: float,
    existing_self_employment: float,
    other_income: float,
    business_expenses: int,
    personal_pension: int,
) -> None:
    """Validate the checked ``SoleTraderCalculator.calculate`` arguments.

    Args:
        working_days: Number of working days on the contract.
        day_rate: Daily rate.
        effective_days: Overriding pro-rated working-days count, or
            ``None`` when not provided.
        existing_income: Employment income already earned this tax
            year.
        existing_self_employment: Self-employment profit already
            earned this tax year.
        other_income: Other taxable income for the tax year.
        business_expenses: Allowable expenses deducted from turnover
            before profit.
        personal_pension: Net personal pension contribution (relief
            at source).

    Raises:
        ValueError: If ``working_days`` <= 0, ``day_rate`` < 0,
            ``effective_days`` <= 0 when provided,
            ``existing_income``/``existing_self_employment``/
            ``other_income`` < 0, ``business_expenses`` < 0,
            ``personal_pension`` < 0, or ``start_date`` falls outside
            ``tax_year``.
    """
    if working_days <= 0:
        raise ValueError("working_days must be > 0")
    require_non_negative("day_rate", day_rate)
    if effective_days is not None and effective_days <= 0:
        raise ValueError("effective_days must be > 0")
    if existing_income < 0 or existing_self_employment < 0 or other_income < 0:
        raise ValueError("existing/other income must be >= 0")
    require_non_negative("business_expenses", business_expenses)
    require_non_negative("personal_pension", personal_pension)


def _capped_personal_pension(
    trading_profit: int,
    other_income: float,
    existing_income: float,
    existing_self_employment: float,
    personal_pension: int,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> tuple[int, int]:
    """Cap the personal pension at the tapered Annual Allowance.

    Args:
        trading_profit: Trading profit for the tax year.
        other_income: Other taxable income for the tax year.
        existing_income: Employment income already earned this tax
            year.
        existing_self_employment: Self-employment profit already
            earned this tax year.
        personal_pension: Net personal pension contribution (relief
            at source) requested.
        tax_year: Tax year whose rates apply. Defaults to
            ``TAX_YEAR_2026_27``.

    Returns:
        Tuple of the capped net personal pension contribution and the
        total income used for the Annual Allowance test.
    """
    # Personal pension (net amount paid in, relief at source): capped
    # at the tapered Annual Allowance applied to the GROSS input.
    # Threshold = total_income - pension*1.25, adjusted = total_income.
    total_income_for_aa = round(trading_profit + other_income + existing_income + existing_self_employment)
    if personal_pension:
        pension = find_max_pension_sole_trader(
            total_income_for_aa, cap=min(personal_pension, tax_year.annual_allowance), tax_year=tax_year
        )
    else:
        pension = 0
    return pension, total_income_for_aa


def _income_tax_and_class4(
    trading_profit: int,
    pension: int,
    total_income_for_aa: int,
    existing_income: float,
    existing_self_employment: float,
    other_income: float,
    region: CanonicalRegion | None,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> tuple[int, int, int, str, IncomeTaxResult, AnnualAllowanceResult | None, Class4NIResult]:
    """Compute adjusted net income, income tax, Annual Allowance display and Class 4 NI.

    Args:
        trading_profit: Trading profit for the tax year.
        pension: Capped net personal pension contribution (relief at
            source).
        total_income_for_aa: Total income used for the Annual
            Allowance test.
        existing_income: Employment income already earned this tax
            year.
        existing_self_employment: Self-employment profit already
            earned this tax year.
        other_income: Other taxable income for the tax year.
        region: ``"scotland"`` for Scottish rates, anything else for
            rUK.
        tax_year: Tax year whose rates apply. Defaults to
            ``TAX_YEAR_2026_27``.

    Returns:
        Tuple of taxable profit, adjusted net income, the Personal
        Allowance remaining amount, the Personal Allowance label, the
        income tax result, the Annual Allowance display result, and
        the Class 4 NI result.
    """
    # Income Tax is on trading profit: a relief-at-source pension is
    # not deducted from profit — relief above the provider's 20% is
    # given by extending the basic-rate band by the gross amount
    # (FA 2004 s192(4)). Class 4 NI is likewise on trading profit.
    taxable_profit = trading_profit
    gross_pension = round(pension * 1.25)

    # ANI for PA taper: self-employment + employment + other, less
    # relief-at-source gross-up (pension × 1.25).
    ani = calc_adjusted_net_income(
        employment_income=round(existing_income + other_income),
        self_employment_income=round(trading_profit + existing_self_employment),
        relief_at_source_pension=pension,
        tax_year=tax_year,
    )
    pa, tapered = calc_personal_allowance(ani, tax_year=tax_year)

    # Existing income for income tax bands: employment + prior self-employment + other
    existing_for_it = round(existing_income + existing_self_employment + other_income)
    it_result = calc_income_tax(
        taxable_profit,
        pa,
        existing_income=existing_for_it,
        region=region,
        basic_rate_band_extension=gross_pension,
        tax_year=tax_year,
    )

    # Annual Allowance for display (total_income = trading + other + existing).
    threshold_aa = total_income_for_aa - round(pension * 1.25)
    adjusted_aa = total_income_for_aa
    aa_result = calc_annual_allowance(threshold_aa, adjusted_aa, tax_year=tax_year)

    class4_result = calc_class4_ni(trading_profit, existing_self_employment=existing_self_employment, tax_year=tax_year)

    remaining_pa = max(0, pa - existing_for_it)
    pa_label = "Personal Allowance" + (" (tapered)" if tapered else "")

    return taxable_profit, ani, remaining_pa, pa_label, it_result, aa_result, class4_result


def _student_loans_and_take_home(
    taxable_profit: int,
    it_result: IncomeTaxResult,
    class4_result: Class4NIResult,
    trading_profit: int,
    pension: int,
    effective_days: int,
    existing_income: float,
    existing_self_employment: float,
    other_income: float,
    student_loan_plan: StudentLoanPlan | None,
    postgraduate_loan: bool,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> tuple[StudentLoanResult | None, StudentLoanResult | None, int, int, int]:
    """Compute student/postgraduate loan results and take-home figures.

    Args:
        taxable_profit: Profit amount shown as taxable after pension.
        it_result: Income tax calculation result.
        class4_result: Class 4 National Insurance calculation result.
        trading_profit: Trading profit for the tax year.
        pension: Capped net personal pension contribution (relief at
            source).
        effective_days: Pro-rated working-days count used to scale
            the 20-day take-home figure.
        existing_income: Employment income already earned this tax
            year.
        existing_self_employment: Self-employment profit already
            earned this tax year.
        other_income: Other taxable income for the tax year.
        student_loan_plan: ``"plan1"``/``"plan2"``/``"plan4"``/
            ``"plan5"`` or ``None``.
        postgraduate_loan: Whether a Postgraduate Loan (Plan 3)
            repayment applies.
        tax_year: Tax year whose rates apply. Defaults to
            ``TAX_YEAR_2026_27``.

    Returns:
        Tuple of the undergraduate student loan result (or ``None``),
        the postgraduate loan result (or ``None``), the annual
        take-home, the 20-day take-home, and the year taxable income,
        all in pounds.
    """
    # Student loan via Self Assessment on total income (profit + existing).
    # RAS pension does not reduce taxable income, so the base is
    # trading profit, plus total existing.
    total_income_for_sl = taxable_profit
    existing_total = existing_income + existing_self_employment

    sl_result, pgl_result, sl_total = student_loan_results(
        total_income_for_sl, student_loan_plan, postgraduate_loan, existing_total, tax_year=tax_year
    )

    annual_take_home = trading_profit - it_result.total_tax - class4_result.total_ni - sl_total - pension
    # Clamp to 0 if loss-making after expenses/pension/tax?
    # Allow negative? Use max(0, ...) for display? Keep actual.
    take_home_20_day = round(annual_take_home / effective_days * 20) if effective_days else 0

    year_taxable_income = round(taxable_profit + existing_income + existing_self_employment + other_income)

    return sl_result, pgl_result, annual_take_home, take_home_20_day, year_taxable_income


class SoleTraderCalculator:
    """Sole trader (self-employed) calculator.

    Computes turnover through expenses to trading profit, then income
    tax and Class 4 NI, ending in the 20-day take-home figure. All
    methods are static; the calculator holds no instance state.
    """

    @staticmethod
    def calculate(
        day_rate: int,
        working_days: int,
        start_date: date | None = None,
        existing_income: float = 0,
        existing_self_employment: float = 0,
        other_income: float = 0,
        business_expenses: int = 0,
        personal_pension: int = 0,
        effective_days: int | None = None,
        region: CanonicalRegion | None = None,
        student_loan_plan: StudentLoanPlan | None = None,
        postgraduate_loan: bool = False,
        has_child_benefit: bool = False,
        num_children: int = 1,
        is_first_year_sole_trader: bool = False,
        tax_year: TaxYear = TAX_YEAR_2026_27,
    ) -> SalaryBreakdown[SoleTraderBreakdownInputs]:
        """Sole Trader (self-employed): Turnover → expenses → profit → IT + Class 4 NI → 20-day.

        Sole trader setup: https://www.gov.uk/set-up-sole-trader
        Self-employed National Insurance: https://www.gov.uk/self-employed-national-insurance-rates
        Rates and allowances:
        https://www.gov.uk/government/publications/rates-and-allowances-national-insurance-contributions
        Income Tax: https://www.gov.uk/income-tax-rates
        Scottish Income Tax: https://www.gov.uk/scottish-income-tax
        Allowable expenses: https://www.gov.uk/expenses-if-youre-self-employed
        Pension tax relief: https://www.gov.uk/tax-on-your-private-pension/pension-tax-relief
        Annual allowance: https://www.gov.uk/tax-on-your-private-pension/annual-allowance
        Student Loan: https://www.gov.uk/repaying-your-student-loan/what-you-pay

        Sole-trader student-loan repayments are via Self Assessment on total
        income (trading profit + existing income + existing self-employment).
        Class 2 NI is treated as paid above £7,105 (no compulsory charge
        since 6 Apr 2024) — only Class 4 (6%/2%) is deducted in take-home.

        Args:
            day_rate: Daily rate. Must be >= 0.
            working_days: Number of working days on the contract.
                Must be > 0.
            start_date: Contract start date used to pro-rate the
                contract; ``None`` means the full tax year. Must fall
                within ``tax_year``.
            existing_income: Employment income already earned this tax
                year. It reduces the remaining Personal Allowance and
                rate bands. Defaults to 0. Must be >= 0.
            existing_self_employment: Self-employment profit already
                earned this tax year. It reduces PA/rate bands AND
                remaining Class 4 NI bands. Defaults to 0. Must be
                >= 0.
            other_income: Other taxable income for the tax year,
                included in adjusted net income. Defaults to 0. Must
                be >= 0.
            business_expenses: Allowable expenses deducted from
                turnover before profit
                (https://www.gov.uk/expenses-if-youre-self-employed).
                Defaults to 0. Must be >= 0.
            personal_pension: Net personal pension contribution
                (relief at source). Basic-rate relief (20%) is claimed
                by the provider; higher-rate relief is via the extended
                basic-rate band by the gross amount (FA 2004 s192(4)) —
                trading profit itself is not reduced, and Class 4 NI
                is on trading profit before pension. Annual allowance
                £60,000
                (https://www.gov.uk/tax-on-your-private-pension/annual-allowance).
                Defaults to 0. Must be >= 0.
            effective_days: If provided, overrides the pro-rated
                working_days count. Must be > 0 when provided.
            region: ``"scotland"`` for Scottish rates, anything else
                for rUK.
            student_loan_plan: ``"plan1"``/``"plan2"``/``"plan4"``/
                ``"plan5"`` or ``None``.
            postgraduate_loan: Stacks a 6% Postgraduate Loan (Plan 3)
                repayment on top (England & Wales only). Defaults to
                False.
            has_child_benefit: Drives the HICBC advisory (with
                ``num_children``). Defaults to False.
            num_children: Number of children for the HICBC advisory.
                Defaults to 1.
            is_first_year_sole_trader: When true and the Self
                Assessment bill (Income Tax + Class 4 NI) exceeds
                £1,000, two 50% payments on account apply — cash needed
                is 200% of the bill (balancing payment +
                2 × the payments-on-account rate). Does not affect
                take-home.
                https://www.gov.uk/understand-self-assessment-bill/payments-on-account
                Defaults to False.
            tax_year: Tax year whose rates apply. Defaults to
                ``TAX_YEAR_2026_27``.

        Returns:
            SalaryBreakdown (mode "Sole Trader") with waterfall steps,
            annual and 20-day take-home, and income tax, Class 4 NI,
            Annual Allowance, student loan, postgraduate loan and High
            Income Child Benefit Charge results, plus the Self
            Assessment cash needed.

        Raises:
            ValueError: If ``working_days`` <= 0, ``day_rate`` < 0,
                ``effective_days`` <= 0 when provided,
                ``existing_income``/``existing_self_employment``/
                ``other_income`` < 0, ``business_expenses`` < 0, or
                ``personal_pension`` < 0.
        """
        _validate_calculate(
            working_days,
            day_rate,
            effective_days,
            existing_income,
            existing_self_employment,
            other_income,
            business_expenses,
            personal_pension,
        )

        months, prorated_days, period_label = pro_rate_contract(working_days, start_date, tax_year=tax_year)
        if effective_days is None:
            effective_days = prorated_days

        turnover = day_rate * effective_days
        trading_profit = max(0, turnover - business_expenses)

        pension, total_income_for_aa = _capped_personal_pension(
            trading_profit, other_income, existing_income, existing_self_employment, personal_pension, tax_year=tax_year
        )

        taxable_profit, ani, remaining_pa, pa_label, it_result, aa_result, class4_result = _income_tax_and_class4(
            trading_profit,
            pension,
            total_income_for_aa,
            existing_income,
            existing_self_employment,
            other_income,
            region,
            tax_year=tax_year,
        )

        sl_result, pgl_result, annual_take_home, take_home_20_day, year_taxable_income = _student_loans_and_take_home(
            taxable_profit,
            it_result,
            class4_result,
            trading_profit,
            pension,
            effective_days,
            existing_income,
            existing_self_employment,
            other_income,
            student_loan_plan,
            postgraduate_loan,
            tax_year=tax_year,
        )

        ctx = CalculationContext(
            turnover=turnover,
            business_expenses=business_expenses,
            trading_profit=trading_profit,
            pension=pension,
            taxable_profit=taxable_profit,
            pa_label=pa_label,
            remaining_pa=remaining_pa,
            it_result=it_result,
            class4_result=class4_result,
            sl_result=sl_result,
            pgl_result=pgl_result,
            aa_result=aa_result,
            ani=ani,
            has_child_benefit=has_child_benefit,
            num_children=num_children,
            is_first_year_sole_trader=is_first_year_sole_trader,
            annual_take_home=annual_take_home,
            take_home_20_day=take_home_20_day,
            year_taxable_income=year_taxable_income,
            day_rate=day_rate,
            working_days=working_days,
            effective_days=effective_days,
            other_income=other_income,
            region=region,
            start_date=start_date,
            months=months,
            period_label=period_label,
            existing_income=existing_income,
            existing_self_employment=existing_self_employment,
            student_loan_plan=student_loan_plan,
            postgraduate_loan=postgraduate_loan,
            tax_year=tax_year,
        )

        steps, hicbc_result, self_assessment_bill, cash_needed = sole_trader_steps_and_hicbc(ctx)

        inputs = build_inputs(ctx, hicbc_result, self_assessment_bill, cash_needed)

        return SalaryBreakdown(
            mode="Sole Trader",
            inputs=inputs,
            steps=steps,
            annual_take_home=annual_take_home,
            display_take_home=take_home_20_day,
            year_taxable_income=year_taxable_income,
            income_tax=it_result,
            class4_ni=class4_result,
            annual_allowance=aa_result,
            student_loan=sl_result,
            postgraduate_loan=pgl_result,
            hicbc=hicbc_result,
            self_assessment_cash_needed=cash_needed,
            tax_year=tax_year,
        )
