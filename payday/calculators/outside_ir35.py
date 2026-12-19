from dataclasses import dataclass
from datetime import date

from payday.annual_allowance import find_max_pension_for_funcs
from payday.calculators.common import require_non_negative
from payday.calculators.outside_ir35_steps import CalculationContext, build_inputs, personal_results_and_steps
from payday.corporation_tax import calc_corporation_tax
from payday.models import (
    CanonicalRegion,
    CorporationTaxResult,
    EmployerNIResult,
    NICategory,
    OutsideIR35BreakdownInputs,
    SalaryBreakdown,
    StudentLoanPlan,
    VatScheme,
)
from payday.national_insurance import calc_employer_ni
from payday.tax_year import pro_rate_contract
from payday.tax_years import TAX_YEAR_2026_27, TaxYear


def _profit_split(
    revenue: int,
    vat_profit: int,
    salary: int,
    er_ni_total: int,
    pension: int,
    expenses: int,
    retained_profit: int,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> tuple[int, CorporationTaxResult, int, int, int]:
    """Company profit → CT → retained/dividends split.

    Single implementation shared by the main calculation and the
    Annual Allowance threshold probe (which needs the same split for
    candidate pension amounts).

    Args:
        revenue: Company revenue for the period.
        vat_profit: Flat Rate VAT surplus included in profit.
        salary: Director salary deducted from revenue.
        er_ni_total: Employer NI deducted from revenue.
        pension: Director pension deducted from revenue.
        expenses: Allowable company expenses deducted from revenue.
        retained_profit: Profit retained in the company, capped at
            post-tax profit.
        tax_year: Tax year whose rates apply. Defaults to
            ``TAX_YEAR_2026_27``.

    Returns:
        Tuple of company profit, corporation tax result, post-tax
        profit, retained profit and dividends.
    """
    profit = revenue + vat_profit - salary - er_ni_total - pension - expenses
    ct_result = calc_corporation_tax(profit, tax_year=tax_year)
    post_tax_profit = profit - ct_result.total_ct
    retained = min(retained_profit, max(0, post_tax_profit))
    dividends = max(0, post_tax_profit - retained)
    return profit, ct_result, post_tax_profit, retained, dividends


def _validate_calculate(
    working_days: int,
    day_rate: int,
    director_pension: int,
    effective_days: int | None,
    existing_income: float,
    existing_dividends: float,
    other_income: float,
    director_salary: int | None,
    company_expenses: int,
    retained_profit: int,
    vat_scheme: VatScheme | None,
    vat_flat_rate: float | None,
) -> None:
    """Validate ``OutsideIR35Calculator.calculate`` arguments.

    Args:
        working_days: Number of working days on the contract.
        day_rate: Daily company rate.
        director_pension: Annual director pension contribution.
        effective_days: Optional overriding working-days count.
        existing_income: Income already earned in this tax year.
        existing_dividends: Dividends already received this tax year.
        other_income: Other taxable income.
        director_salary: Annual director salary, when provided.
        company_expenses: Annual allowable company running costs.
        retained_profit: Profit retained in the company.
        vat_scheme: VAT scheme, when provided.
        vat_flat_rate: Flat-rate VAT percentage, when provided.

    Raises:
        ValueError: If any checked argument is out of range.
    """
    if working_days <= 0:
        raise ValueError("working_days must be > 0")
    require_non_negative("day_rate", day_rate)
    require_non_negative("director_pension", director_pension)
    if effective_days is not None and effective_days <= 0:
        raise ValueError("effective_days must be > 0")
    if existing_income < 0 or existing_dividends < 0 or other_income < 0:
        raise ValueError("existing/other income must be >= 0")
    if director_salary is not None:
        require_non_negative("director_salary", director_salary)
    require_non_negative("company_expenses", company_expenses)
    require_non_negative("retained_profit", retained_profit)
    if vat_scheme is not None and vat_scheme not in (
        "standard",
        "flat_rate",
        "none",
    ):
        raise ValueError("vat_scheme must be 'standard', 'flat_rate', or 'none'")
    if vat_flat_rate is not None and not (0 < float(vat_flat_rate) < 1):
        raise ValueError("vat_flat_rate must be between 0 and 1")


def _vat_flat_rate_profit(
    revenue: int,
    vat_registered: bool,
    vat_scheme: VatScheme | None,
    vat_flat_rate: float | None,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> tuple[int, float]:
    """Flat Rate VAT surplus included in company profit.

    Args:
        revenue: Company revenue for the period.
        vat_registered: Whether VAT modelling is enabled.
        vat_scheme: VAT scheme, when provided.
        vat_flat_rate: Flat-rate VAT percentage as a decimal, when
            provided.
        tax_year: Tax year whose rates apply. Defaults to
            ``TAX_YEAR_2026_27``.

    Returns:
        Tuple of the VAT profit amount and the resolved flat rate.
        The resolved rate is returned alongside the profit because
        ``calculate`` still needs it for the pension-cap recursion,
        the waterfall step label and the recorded inputs.
    """
    # VAT Flat Rate Scheme — profit from keeping the difference between
    # 20% VAT charged to client and the lower flat-rate % paid to HMRC
    # on VAT-inclusive turnover (gross = revenue × 1.2).
    # Only when vat_registered + flat_rate; standard scheme is cash-neutral.
    # Surplus = VAT charged (revenue × 20%) − flat payment (gross × flat_rate)
    #         = revenue × 0.20 − revenue × 1.2 × flat_rate
    #         = gross × (1/6 − flat_rate). Taxable as trading income
    # per BIM31585 (turnover = net + surplus; e.g. gross 84k, VAT 14k,
    # flat 6% → payment 5,040, turnover 78,960 = 70k net + 8,960 surplus).
    # See https://www.gov.uk/vat-flat-rate-scheme/how-much-you-pay
    # and BIM31585 (flat_rate VAT is taxable trading income).
    flat_rate = tax_year.vat_flat_rate_default if vat_flat_rate is None else float(vat_flat_rate)
    if vat_registered and vat_scheme == "flat_rate":
        vat_profit = round(
            revenue * tax_year.vat_standard_rate - revenue * (1 + tax_year.vat_standard_rate) * flat_rate
        )
        # Surplus can be small (e.g. 16.5% limited cost → £240 on £120k)
        # or even negative if flat_rate > 16.666%; negative reduces profit.
    else:
        vat_profit = 0
    return vat_profit, flat_rate


def _salary_and_employer_ni(
    director_salary: int | None,
    employment_allowance: bool,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> tuple[int, EmployerNIResult, int, int]:
    """Director salary and Employer NI, net of Employment Allowance.

    Args:
        director_salary: Annual director salary, when provided;
            ``None`` uses £12,570, the Primary Threshold.
        employment_allowance: When True, reduces Employer NI by up
            to the Employment Allowance.
        tax_year: Tax year whose rates apply. Defaults to
            ``TAX_YEAR_2026_27``.

    Returns:
        Tuple of director salary, gross Employer NI result on that
        salary, Employer NI total after Employment Allowance, and
        Employment Allowance used.
    """
    # Director salary — default is £12,570 (Primary Threshold / Personal Allowance),
    # the tax-optimal salary for a single-director Ltd. Configurable via
    # director_salary. See https://www.gov.uk/guidance/rates-and-thresholds-for-employers-2026-to-2027
    salary = tax_year.personal_allowance if director_salary is None else director_salary
    er_ni_gross_result = calc_employer_ni(salary, tax_year=tax_year)

    # Employment Allowance — £10,500 for 2026/27, opt-in.
    # Single-director companies (sole director as only employee) cannot claim:
    # https://www.gov.uk/government/publications/employment-allowance-more-detailed-guidance
    er_ni_total = er_ni_gross_result.total_er_ni
    ea_used = 0
    if employment_allowance:
        ea_used = min(er_ni_total, tax_year.employment_allowance)
        er_ni_total = er_ni_total - ea_used
    return salary, er_ni_gross_result, er_ni_total, ea_used


@dataclass(frozen=True)
class _DirectorPensionContext:
    """Inputs for ``_capped_director_pension``.

    Attributes:
        day_rate: Daily company rate forwarded to the capped
            ``calculate`` re-entry.
        working_days: Number of working days on the contract.
        start_date: Contract start date, when provided.
        existing_income: Income already earned this tax year.
        existing_dividends: Dividends already received this tax year.
        other_income: Other taxable income.
        effective_days: Effective working days, when provided.
        director_salary: Annual director salary, when provided.
        director_pension: Annual director pension contribution
            requested.
        company_expenses: Annual allowable company running costs.
        retained_profit: Profit retained in the company.
        employment_allowance: Whether Employment Allowance applies.
        vat_registered: Whether VAT modelling is enabled.
        vat_scheme: VAT scheme, when provided.
        flat_rate: Resolved flat-rate VAT percentage as a decimal.
        region: ``"scotland"`` for Scottish Income Tax, or ``None``.
        student_loan_plan: Undergraduate loan plan, or ``None``.
        postgraduate_loan: Whether a Postgraduate Loan applies.
        has_child_benefit: Whether High Income Child Benefit Charge
            applies.
        num_children: Number of children for the High Income Child
            Benefit Charge advisory.
        ni_category: NI category letter.
        aa_recursed: Whether this call is already the Annual
            Allowance capped re-entry.
        revenue: Company revenue for the period.
        vat_profit: Flat Rate VAT surplus included in profit.
        salary: Director salary deducted from revenue.
        er_ni_total: Employer NI after Employment Allowance,
            deducted from revenue.
        tax_year: Tax year whose rates apply.
    """

    day_rate: int
    working_days: int
    start_date: date | None
    existing_income: float
    existing_dividends: float
    other_income: float
    effective_days: int | None
    director_salary: int | None
    director_pension: int
    company_expenses: int
    retained_profit: int
    employment_allowance: bool
    vat_registered: bool
    vat_scheme: VatScheme | None
    flat_rate: float
    region: CanonicalRegion | None
    student_loan_plan: StudentLoanPlan | None
    postgraduate_loan: bool
    has_child_benefit: bool
    num_children: int
    ni_category: NICategory
    aa_recursed: bool
    revenue: int
    vat_profit: int
    salary: int
    er_ni_total: int
    tax_year: TaxYear = TAX_YEAR_2026_27


def _capped_director_pension(
    ctx: _DirectorPensionContext,
) -> int | SalaryBreakdown[OutsideIR35BreakdownInputs]:
    """Director pension capped at the tapered Annual Allowance.

    Args:
        ctx: Pension-cap inputs (see ``_DirectorPensionContext``).

    Returns:
        The capped director pension, or the ``SalaryBreakdown`` from
        the ``calculate`` re-entry with ``_aa_recursed=True`` when the
        requested pension exceeds the tapered Annual Allowance.
    """
    # Director pension contributions are an allowable expense that reduces
    # company profit (and therefore CT). Capped at the tapered Annual
    # Allowance (£60k standard, £10k floor when threshold>£200k and
    # adjusted>£260k). Use binary search with correct threshold/
    # adjusted functions since dividends (and thus threshold) depend
    # on the pension.
    pension_requested = min(ctx.director_pension, ctx.tax_year.annual_allowance)
    if pension_requested and not ctx.aa_recursed:
        thr_cache: dict[int, int] = {}

        def _thr_out(p: int) -> int:
            """Threshold income for candidate pension ``p``.

            Args:
                p: Candidate annual director pension.

            Returns:
                Threshold income salary + dividends + other +
                existing.
            """
            cached = thr_cache.get(p)
            if cached is not None:
                return cached
            _, _, _, _, divs = _profit_split(
                ctx.revenue,
                ctx.vat_profit,
                ctx.salary,
                ctx.er_ni_total,
                p,
                ctx.company_expenses,
                ctx.retained_profit,
                tax_year=ctx.tax_year,
            )
            thr = round(ctx.salary + divs + ctx.other_income + ctx.existing_income + ctx.existing_dividends)
            thr_cache[p] = thr
            return thr

        def _adj_out(p: int) -> int:
            """Adjusted income for candidate pension ``p``.

            Args:
                p: Candidate annual director pension.

            Returns:
                Adjusted income, threshold income plus ``p``.
            """
            return _thr_out(p) + p

        max_allowed = find_max_pension_for_funcs(_thr_out, _adj_out, cap=pension_requested, tax_year=ctx.tax_year)
        if pension_requested > max_allowed:
            return OutsideIR35Calculator.calculate(
                day_rate=ctx.day_rate,
                working_days=ctx.working_days,
                start_date=ctx.start_date,
                existing_income=ctx.existing_income,
                existing_dividends=ctx.existing_dividends,
                other_income=ctx.other_income,
                effective_days=ctx.effective_days,
                director_salary=ctx.director_salary,
                director_pension=max_allowed,
                company_expenses=ctx.company_expenses,
                retained_profit=ctx.retained_profit,
                employment_allowance=ctx.employment_allowance,
                vat_registered=ctx.vat_registered,
                vat_scheme=ctx.vat_scheme,
                vat_flat_rate=ctx.flat_rate,
                region=ctx.region,
                student_loan_plan=ctx.student_loan_plan,
                postgraduate_loan=ctx.postgraduate_loan,
                has_child_benefit=ctx.has_child_benefit,
                num_children=ctx.num_children,
                ni_category=ctx.ni_category,
                tax_year=ctx.tax_year,
                _aa_recursed=True,
            )
    return pension_requested


class OutsideIR35Calculator:
    """Outside IR35 (limited company) calculator.

    Computes company revenue through corporation tax to dividends,
    then personal tax and student loan, ending in the 20-day take-home
    figure. All methods are static; the calculator holds no instance
    state.
    """

    @staticmethod
    def calculate(
        day_rate: int,
        working_days: int,
        start_date: date | None = None,
        existing_income: float = 0,
        existing_dividends: float = 0,
        other_income: float = 0,
        effective_days: int | None = None,
        director_salary: int | None = None,
        director_pension: int = 0,
        company_expenses: int = 0,
        retained_profit: int = 0,
        employment_allowance: bool = False,
        vat_registered: bool = False,
        vat_scheme: VatScheme | None = None,
        vat_flat_rate: float | None = None,
        region: CanonicalRegion | None = None,
        student_loan_plan: StudentLoanPlan | None = None,
        postgraduate_loan: bool = False,
        has_child_benefit: bool = False,
        num_children: int = 1,
        ni_category: NICategory = "A",
        tax_year: TaxYear = TAX_YEAR_2026_27,
        _aa_recursed: bool = False,
    ) -> SalaryBreakdown[OutsideIR35BreakdownInputs]:
        """Outside IR35: Revenue → CT → dividends → tax → Student Loan → 20-day.

        IR35 context: https://www.gov.uk/guidance/understanding-off-payroll-working-ir35
        Income Tax: https://www.gov.uk/income-tax-rates
        Scottish Income Tax: https://www.gov.uk/scottish-income-tax
        Employer NI: https://www.gov.uk/guidance/rates-and-thresholds-for-employers-2026-to-2027
        Employment Allowance: https://www.gov.uk/claim-employment-allowance
        Detailed guidance:
        https://www.gov.uk/government/publications/employment-allowance-more-detailed-guidance
        HMRC manual: https://www.gov.uk/hmrc-internal-manuals/national-insurance-manual/nim06545
        Corporation Tax: https://www.gov.uk/corporation-tax-rates
        Dividend Tax: https://www.gov.uk/tax-on-dividends
        Student Loan: https://www.gov.uk/repaying-your-student-loan/what-you-pay
        VAT Flat Rate Scheme: https://www.gov.uk/vat-flat-rate-scheme
        VAT Flat Rate — how much you pay:
        https://www.gov.uk/vat-flat-rate-scheme/how-much-you-pay
        VAT Notice 733 (Flat Rate Scheme):
        https://www.gov.uk/guidance/flat-rate-scheme-for-small-businesses-vat-notice-733--2
        BIM31585 (Computation of trading profits — flat rate):
        https://www.gov.uk/hmrc-internal-manuals/business-income-manual/bim31585

        Outside IR35 repayments are modelled as Self Assessment on total
        personal income (salary + dividends); the repayment base includes
        existing income/dividends already earned this tax year.

        Args:
            day_rate: Daily company rate. Must be >= 0.
            working_days: Number of working days on the contract.
                Must be > 0.
            start_date: Contract start date used to pro-rate the
                contract; ``None`` means the full tax year. Must fall
                within ``tax_year``.
            existing_income: Income already earned in this tax year.
                It reduces the remaining Personal Allowance, rate bands
                and student loan threshold available for dividends.
                Defaults to 0. Must be >= 0.
            existing_dividends: Dividends already received this tax
                year. Defaults to 0. Must be >= 0.
            other_income: Other taxable income included in adjusted net
                income. Defaults to 0. Must be >= 0.
            effective_days: If provided, overrides the pro-rated
                working_days count. Must be > 0 when provided.
            director_salary: Annual director salary (default £12,570 —
                the Primary Threshold). Values above the threshold
                incur Income Tax and Employee NI on the salary itself
                (Scottish rates apply when ``region`` is
                ``"scotland"``). Values below £5,000 incur zero Employer
                NI. Must be >= 0 when provided.
            director_pension: Annual director pension contribution.
                Defaults to 0. Must be >= 0.
            company_expenses: Annual allowable company running costs
                (accountancy, insurance, software, etc.) deducted
                before Corporation Tax. See
                https://www.gov.uk/expenses-if-youre-self-employed and
                https://www.gov.uk/limited-company-expenses Defaults
                to 0. Must be >= 0.
            retained_profit: Profit retained in the company and not
                distributed as dividends (subject to CT, defers
                dividend tax). Defaults to 0. Must be >= 0.
            employment_allowance: When True reduces Employer NI by up
                to £10,500 (2026/27). Single-director companies (sole
                director as only employee) cannot claim. See
                single-director guidance above. Defaults to False.
            vat_registered: When True enables VAT modelling. Defaults
                to False.
            vat_scheme: ``"standard"`` (cash-neutral, no profit
                effect), ``"flat_rate"`` (charges 20% VAT to client,
                pays ``vat_flat_rate`` on VAT-inclusive turnover to
                HMRC, keeps the difference as taxable trading income —
                see BIM31585), or ``"none"`` (default, not
                VAT-registered).
            vat_flat_rate: When ``vat_scheme`` is ``"flat_rate"``, the
                flat-rate % as a decimal (default 0.165 = 16.5% limited
                cost trader since 1 Apr 2017 per VAT Notice 733 ¶4.4;
                sector rates 4%–14.5% otherwise). The flat-rate surplus
                is taxable for Corporation Tax and flows into Company
                Profit before CT (BIM31585). Must be between 0 and 1
                when provided.
            region: ``"scotland"`` for Scottish Income Tax on the
                salary slice; dividends always use UK rates.
            student_loan_plan: ``"plan1"``/``"plan2"``/``"plan4"``/
                ``"plan5"`` or ``None``.
            postgraduate_loan: Stacks a 6% Postgraduate Loan (Plan 3)
                repayment on top (England & Wales only). Defaults to
                False.
            has_child_benefit: Whether High Income Child Benefit Charge
                applies. Defaults to False.
            num_children: Number of children for the High Income Child
                Benefit Charge advisory. Defaults to 1.
            ni_category: NI category letter (``"A"`` default,
                ``"B"``/``"C"``/``"Z"``).
            tax_year: Tax year whose rates apply. Defaults to
                ``TAX_YEAR_2026_27``.

        Returns:
            SalaryBreakdown (mode "Outside IR35") with waterfall
            steps, annual and 20-day take-home, and income tax,
            employee NI, employer NI, corporation tax, dividend tax,
            Annual Allowance, student loan, postgraduate loan and High
            Income Child Benefit Charge results.

        Raises:
            ValueError: If ``working_days`` <= 0, ``day_rate`` < 0,
                ``director_pension`` < 0, ``effective_days`` <= 0 when
                provided,
                ``existing_income``/``existing_dividends``/
                ``other_income`` < 0, ``director_salary`` < 0 when
                provided, ``company_expenses`` < 0,
                ``retained_profit`` < 0, ``vat_scheme`` is not
                ``"standard"``/``"flat_rate"``/``"none"``,
                ``vat_flat_rate`` is not between 0 and 1, or
                ``start_date`` falls outside ``tax_year``.
        """
        _validate_calculate(
            working_days=working_days,
            day_rate=day_rate,
            director_pension=director_pension,
            effective_days=effective_days,
            existing_income=existing_income,
            existing_dividends=existing_dividends,
            other_income=other_income,
            director_salary=director_salary,
            company_expenses=company_expenses,
            retained_profit=retained_profit,
            vat_scheme=vat_scheme,
            vat_flat_rate=vat_flat_rate,
        )

        months, prorated_days, period_label = pro_rate_contract(working_days, start_date, tax_year=tax_year)
        if effective_days is None:
            effective_days = prorated_days

        revenue = day_rate * effective_days

        vat_profit, flat_rate = _vat_flat_rate_profit(
            revenue, vat_registered, vat_scheme, vat_flat_rate, tax_year=tax_year
        )

        salary, er_ni_gross_result, er_ni_total, ea_used = _salary_and_employer_ni(
            director_salary, employment_allowance, tax_year=tax_year
        )

        pension_result = _capped_director_pension(
            _DirectorPensionContext(
                day_rate=day_rate,
                working_days=working_days,
                start_date=start_date,
                existing_income=existing_income,
                existing_dividends=existing_dividends,
                other_income=other_income,
                effective_days=effective_days,
                director_salary=director_salary,
                director_pension=director_pension,
                company_expenses=company_expenses,
                retained_profit=retained_profit,
                employment_allowance=employment_allowance,
                vat_registered=vat_registered,
                vat_scheme=vat_scheme,
                flat_rate=flat_rate,
                region=region,
                student_loan_plan=student_loan_plan,
                postgraduate_loan=postgraduate_loan,
                has_child_benefit=has_child_benefit,
                num_children=num_children,
                ni_category=ni_category,
                aa_recursed=_aa_recursed,
                revenue=revenue,
                vat_profit=vat_profit,
                salary=salary,
                er_ni_total=er_ni_total,
                tax_year=tax_year,
            )
        )
        if isinstance(pension_result, SalaryBreakdown):
            return pension_result
        pension = pension_result

        # Company running costs (accountancy, insurance, software, etc.)
        # are allowable expenses reducing profit before Corporation Tax.
        expenses = company_expenses

        profit, ct_result, post_tax_profit, retained, dividends = _profit_split(
            revenue, vat_profit, salary, er_ni_total, pension, expenses, retained_profit, tax_year=tax_year
        )

        ctx = CalculationContext(
            salary=salary,
            dividends=dividends,
            pension=pension,
            expenses=expenses,
            retained=retained,
            profit=profit,
            ct_result=ct_result,
            post_tax_profit=post_tax_profit,
            revenue=revenue,
            er_ni_gross_result=er_ni_gross_result,
            ea_used=ea_used,
            vat_profit=vat_profit,
            flat_rate=flat_rate,
            existing_income=existing_income,
            existing_dividends=existing_dividends,
            other_income=other_income,
            region=region,
            ni_category=ni_category,
            student_loan_plan=student_loan_plan,
            postgraduate_loan=postgraduate_loan,
            has_child_benefit=has_child_benefit,
            num_children=num_children,
            day_rate=day_rate,
            working_days=working_days,
            employment_allowance=employment_allowance,
            vat_registered=vat_registered,
            vat_scheme=vat_scheme,
            period_label=period_label,
            start_date=start_date,
            months=months,
            effective_days=effective_days,
            tax_year=tax_year,
        )
        (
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
        ) = personal_results_and_steps(ctx)

        inputs = build_inputs(ctx, net_dividends=net_dividends, aa_result=aa_result, hicbc_result=hicbc_result)

        return SalaryBreakdown(
            mode="Outside IR35",
            inputs=inputs,
            steps=steps,
            annual_take_home=take_home,
            display_take_home=take_home_20_day,
            year_taxable_income=year_taxable_income,
            income_tax=it_result,
            employee_ni=ee_ni_result,
            employer_ni=er_ni_gross_result,
            corporation_tax=ct_result,
            dividend_tax=div_tax_result,
            annual_allowance=aa_result,
            student_loan=sl_result,
            postgraduate_loan=pgl_result,
            hicbc=hicbc_result,
            tax_year=tax_year,
        )
