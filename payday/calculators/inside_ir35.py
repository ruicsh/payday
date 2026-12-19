from datetime import date

from payday.annual_allowance import (
    calc_adjusted_income,
    calc_annual_allowance,
)
from payday.calculators.common import (
    budget_for_gross_salary as budget_for_gross_salary,
)
from payday.calculators.common import (
    paystream_ec_charges,
    paystream_ec_max_charges,
    require_non_negative,
    solve_gross_salary,
    solve_paystream_gross,
    student_loan_results,
    tapered_sacrifice_cap_inside_ir35,
)
from payday.calculators.common import (
    paystream_max_pension as paystream_max_pension,
)
from payday.calculators.inside_ir35_steps import (
    CalculationContext,
    build_inputs,
    build_steps_and_take_home,
)
from payday.constants import DEFAULT_PENSION_METHOD, VALID_PENSION_METHODS
from payday.income_tax import (
    calc_adjusted_net_income,
    calc_income_tax,
    calc_personal_allowance,
)
from payday.models import (
    AnnualAllowanceResult,
    CanonicalRegion,
    EmployeeNIResult,
    IncomeTaxResult,
    InsideIR35BreakdownInputs,
    NICategory,
    PensionMethod,
    PensionResult,
    SalaryBreakdown,
    StudentLoanPlan,
)
from payday.national_insurance import calc_employee_ni, calc_employer_ni
from payday.pension import (
    calc_pension,
    employee_net_contribution,
    pension_tax_params,
)
from payday.tax_year import pro_rate_contract
from payday.tax_years import TAX_YEAR_2026_27, TaxYear


class InsideIR35Calculator:
    """Inside IR35 (umbrella) calculator.

    Computes the umbrella assignment breakdown from assignment rate
    through employer costs to gross pay, then income tax, employee NI,
    pension and student loan, ending in the 20-day take-home figure.
    All methods are static; the calculator holds no instance state.
    """

    @staticmethod
    def calculate(
        day_rate: int,
        working_days: int,
        umbrella_margin_weekly: int = 25,
        start_date: date | None = None,
        existing_income: float = 0,
        existing_dividends: float = 0,
        other_income: float = 0,
        salary_sacrifice: int = 0,
        is_paystream: bool = False,
        sacrifice_frequency: str = "monthly",
        effective_days: int | None = None,
        region: CanonicalRegion | None = None,
        student_loan_plan: StudentLoanPlan | None = None,
        postgraduate_loan: bool = False,
        has_child_benefit: bool = False,
        num_children: int = 1,
        pension_method: PensionMethod = DEFAULT_PENSION_METHOD,
        ni_category: NICategory = "A",
        tax_year: TaxYear = TAX_YEAR_2026_27,
    ) -> SalaryBreakdown[InsideIR35BreakdownInputs]:
        """Inside IR35: Assignment → Er costs → gross → IT + EE NI + Pension + Student Loan → 20-day.

        IR35 context: https://www.gov.uk/guidance/understanding-off-payroll-working-ir35
        Umbrella company guidance:
        https://www.gov.uk/guidance/working-through-an-umbrella-company
        Scottish Income Tax: https://www.gov.uk/scottish-income-tax
        Student Loan: https://www.gov.uk/repaying-your-student-loan/what-you-pay
        Pension tax relief: https://www.gov.uk/tax-on-your-private-pension/pension-tax-relief

        Args:
            day_rate: Daily assignment rate. Must be >= 0.
            working_days: Number of working days on the contract.
                Must be > 0.
            umbrella_margin_weekly: Weekly umbrella margin deducted
                from the assignment rate. Defaults to 25. Must be >= 0.
            start_date: Contract start date used to pro-rate the
                contract; ``None`` means the full tax year. Must fall
                within ``tax_year``.
            existing_income: Income already earned in this tax year.
                It reduces the remaining Personal Allowance, rate bands
                and student loan threshold available to this contract.
                Defaults to 0. Must be >= 0.
            existing_dividends: Dividends already received this tax
                year. Defaults to 0. Must be >= 0.
            other_income: Other taxable income included in adjusted net
                income and the Personal Allowance calculation. Defaults
                to 0. Must be >= 0.
            salary_sacrifice: Annual salary sacrifice amount. Defaults
                to 0. Must be >= 0, and must not exceed the available
                budget (see Raises).
            is_paystream: Selects the PayStream umbrella
                salary-sacrifice model (net-pay pot, employer-NI saving
                passed back as additional gross, plus a weekly admin
                charge). Otherwise a generic umbrella applies a direct
                gross reduction and retains the employer-cost saving.
                Defaults to False.
            sacrifice_frequency: ``"monthly"`` (default) or ``"daily"``;
                only affects the per-period breakdown line.
            effective_days: If provided, overrides the pro-rated
                working_days count. Must be > 0 when provided.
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
            ni_category: NI category letter (``"A"`` default,
                ``"B"``/``"C"``/``"Z"``).
            tax_year: Tax year whose rates apply. Defaults to
                ``TAX_YEAR_2026_27``.

        Returns:
            SalaryBreakdown (mode "Inside IR35") with waterfall steps,
            annual and 20-day take-home, and income tax, employee NI,
            employer NI, pension, Annual Allowance, student loan,
            postgraduate loan and High Income Child Benefit Charge
            results.

        Raises:
            ValueError: If ``pension_method`` is not a valid pension
                method, ``working_days`` <= 0, ``day_rate`` < 0,
                ``umbrella_margin_weekly`` < 0, ``salary_sacrifice``
                < 0, ``effective_days`` <= 0 when provided,
                ``existing_income``/``existing_dividends``/
                ``other_income`` < 0, ``salary_sacrifice`` exceeds
                the available budget, or ``start_date`` falls outside
                ``tax_year``.
        """
        InsideIR35Calculator._validate_calculate(
            pension_method=pension_method,
            working_days=working_days,
            day_rate=day_rate,
            umbrella_margin_weekly=umbrella_margin_weekly,
            salary_sacrifice=salary_sacrifice,
            effective_days=effective_days,
            existing_income=existing_income,
            existing_dividends=existing_dividends,
            other_income=other_income,
        )

        months, prorated_days, period_label = pro_rate_contract(working_days, start_date, tax_year=tax_year)
        if effective_days is None:
            effective_days = prorated_days

        annual_assignment = day_rate * effective_days

        # Calculate annual margin
        # Assuming 5 working days per week, so weeks = effective_days / 5
        weeks = effective_days / 5
        annual_margin = round(umbrella_margin_weekly * weeks)

        budget = annual_assignment - annual_margin

        # Preserve original sacrifice for budget-exceed check, then cap
        # to the tapered Annual Allowance before solving gross.
        original_sacrifice = salary_sacrifice
        original_admin = (
            round(tax_year.paystream_admin_charge_weekly * weeks) if is_paystream and original_sacrifice else 0
        )
        original_pension_total = (
            sum(paystream_ec_max_charges(weeks, tax_year=tax_year)[:2]) if is_paystream and original_sacrifice else 0
        )
        if original_sacrifice >= budget - original_admin - original_pension_total:
            raise ValueError("salary_sacrifice exceeds available budget")

        # Annual Allowance taper — cap salary sacrifice when threshold/
        # adjusted income triggers the taper.
        if salary_sacrifice:
            admin_est = round(tax_year.paystream_admin_charge_weekly * weeks) if is_paystream else 0
            max_allowed = tapered_sacrifice_cap_inside_ir35(
                annual_assignment,
                annual_margin,
                is_paystream=is_paystream,
                admin_charge=admin_est,
                weeks=weeks if is_paystream else 0,
                other_income=other_income,
                existing_income=existing_income,
                existing_dividends=existing_dividends,
                cap=salary_sacrifice,
                tax_year=tax_year,
            )
            salary_sacrifice = min(salary_sacrifice, max_allowed)

        # PayStream salary-sacrifice administration charge (weekly, incl. VAT).
        # Charged only when sacrificing through PayStream.
        admin_charge = 0
        employer_pension_charge = 0
        employer_pension_saving_charge = 0
        if is_paystream and salary_sacrifice:
            admin_charge = round(tax_year.paystream_admin_charge_weekly * weeks)

        er_ni_saving = 0
        ref_er_ni_total = 0
        ec_qe = 0

        if salary_sacrifice:
            if is_paystream:
                gross, ref_er_ni_total, er_ni_saving = InsideIR35Calculator._paystream_gross_with_sacrifice(
                    annual_assignment,
                    salary_sacrifice,
                    annual_margin,
                    admin_charge,
                    weeks=weeks,
                    tax_year=tax_year,
                )
                charges = paystream_ec_charges(gross, weeks, tax_year=tax_year)
                employer_pension_charge, employer_pension_saving_charge, ec_qe = charges
            else:
                gross = InsideIR35Calculator._generic_gross_with_sacrifice(budget, salary_sacrifice, tax_year=tax_year)

            effective_gross = gross
            er_ni_result = calc_employer_ni(gross, tax_year=tax_year)
            levy = round(gross * tax_year.apprenticeship_levy_rate)
            er_pension_contribution = employer_pension_charge
            pension_result = PensionResult(
                eligible=bool(employer_pension_charge),
                qualifying_earnings=ec_qe if is_paystream else 0,
                employee_contribution=0,
                employer_contribution=employer_pension_charge,
            )
        elif is_paystream:
            gross = solve_paystream_gross(budget, weeks, tax_year=tax_year)
            effective_gross = gross
            er_ni_result = calc_employer_ni(gross, tax_year=tax_year)
            levy = round(gross * tax_year.apprenticeship_levy_rate)
            charges = paystream_ec_charges(gross, weeks, tax_year=tax_year)
            employer_pension_charge, employer_pension_saving_charge, ec_qe = charges
            er_pension_contribution = employer_pension_charge
            pension_result = PensionResult(
                eligible=bool(employer_pension_charge),
                qualifying_earnings=ec_qe,
                employee_contribution=0,
                employer_contribution=employer_pension_charge,
            )
        else:
            gross = InsideIR35Calculator.solve_gross_salary(budget, tax_year=tax_year)
            effective_gross = gross
            er_ni_result = calc_employer_ni(gross, tax_year=tax_year)
            levy = round(gross * tax_year.apprenticeship_levy_rate)
            # effective_gross == gross on this path; one pension calc serves both.
            er_pension = calc_pension(gross, tax_year=tax_year)
            ee_pension = er_pension
            er_pension_contribution = er_pension.employer_contribution
            pension_result = PensionResult(
                eligible=ee_pension.eligible,
                qualifying_earnings=ee_pension.qualifying_earnings,
                employee_contribution=ee_pension.employee_contribution,
                employer_contribution=er_pension.employer_contribution,
            )

        # Pension deduction for take-home (net for RAS, full for net_pay)
        pension_deduction = 0
        if not salary_sacrifice:
            pension_deduction = employee_net_contribution(
                pension_result.employee_contribution, pension_method, tax_year=tax_year
            )

        ani, pa, tapered, it_result, ee_ni_result = InsideIR35Calculator._ani_pa_income_tax_and_employee_ni(
            salary_sacrifice=salary_sacrifice,
            effective_gross=effective_gross,
            employee_pension_contribution=pension_result.employee_contribution,
            pension_method=pension_method,
            existing_income=existing_income,
            existing_dividends=existing_dividends,
            other_income=other_income,
            region=region,
            ni_category=ni_category,
            tax_year=tax_year,
        )

        sl_result, pgl_result, sl_total = student_loan_results(
            effective_gross, student_loan_plan, postgraduate_loan, existing_income, tax_year=tax_year
        )

        aa_result = InsideIR35Calculator._annual_allowance_display_result(
            salary_sacrifice=salary_sacrifice,
            effective_gross=effective_gross,
            employee_pension_contribution=pension_result.employee_contribution,
            employer_pension_contribution=pension_result.employer_contribution,
            existing_income=existing_income,
            existing_dividends=existing_dividends,
            other_income=other_income,
            tax_year=tax_year,
        )

        ctx = CalculationContext(
            effective_gross=effective_gross,
            it_result=it_result,
            ee_ni_result=ee_ni_result,
            pension_deduction=pension_deduction,
            sl_total=sl_total,
            existing_income=existing_income,
            existing_dividends=existing_dividends,
            other_income=other_income,
            effective_days=effective_days,
            pa=pa,
            tapered=tapered,
            sacrifice_frequency=sacrifice_frequency,
            months=months,
            salary_sacrifice=salary_sacrifice,
            is_paystream=is_paystream,
            annual_assignment=annual_assignment,
            annual_margin=annual_margin,
            admin_charge=admin_charge,
            ref_er_ni_total=ref_er_ni_total,
            er_ni_saving=er_ni_saving,
            levy=levy,
            gross=gross,
            er_ni_result=er_ni_result,
            er_pension_contribution=er_pension_contribution,
            sl_result=sl_result,
            pgl_result=pgl_result,
            aa_result=aa_result,
            ani=ani,
            has_child_benefit=has_child_benefit,
            num_children=num_children,
            day_rate=day_rate,
            working_days=working_days,
            umbrella_margin_weekly=umbrella_margin_weekly,
            ni_category=ni_category,
            region=region,
            period_label=period_label,
            start_date=start_date,
            pension_method=pension_method,
            student_loan_plan=student_loan_plan,
            postgraduate_loan=postgraduate_loan,
            employer_pension_saving_charge=employer_pension_saving_charge,
            tax_year=tax_year,
        )

        steps, annual_take_home, take_home_20_day, year_taxable_income, hicbc_result = build_steps_and_take_home(ctx)

        inputs = build_inputs(ctx, hicbc_result)

        return SalaryBreakdown(
            mode="Inside IR35",
            inputs=inputs,
            steps=steps,
            annual_take_home=annual_take_home,
            display_take_home=take_home_20_day,
            year_taxable_income=year_taxable_income,
            income_tax=it_result,
            employee_ni=ee_ni_result,
            employer_ni=er_ni_result,
            pension=pension_result,
            annual_allowance=aa_result,
            student_loan=sl_result,
            postgraduate_loan=pgl_result,
            hicbc=hicbc_result,
            tax_year=tax_year,
        )

    @staticmethod
    def _validate_calculate(
        pension_method: PensionMethod,
        working_days: int,
        day_rate: int,
        umbrella_margin_weekly: int,
        salary_sacrifice: int,
        effective_days: int | None,
        existing_income: float,
        existing_dividends: float,
        other_income: float,
    ) -> None:
        """Validate ``calculate`` inputs, in the original check order.

        Args:
            pension_method: Pension method to check against the valid set.
            working_days: Number of working days; must be > 0.
            day_rate: Daily assignment rate; must be >= 0.
            umbrella_margin_weekly: Weekly umbrella margin; must be >= 0.
            salary_sacrifice: Annual salary sacrifice; must be >= 0.
            effective_days: Effective working days; must be > 0 when given.
            existing_income: Income already earned; must be >= 0.
            existing_dividends: Dividends already received; must be >= 0.
            other_income: Other taxable income; must be >= 0.

        Raises:
            ValueError: If any input fails its check, with the message
                for the first failing check.
        """
        if pension_method not in VALID_PENSION_METHODS:
            raise ValueError(f"pension_method must be one of {sorted(VALID_PENSION_METHODS)}, got '{pension_method}'")
        if working_days <= 0:
            raise ValueError("working_days must be > 0")
        require_non_negative("day_rate", day_rate)
        require_non_negative("umbrella_margin_weekly", umbrella_margin_weekly)
        require_non_negative("salary_sacrifice", salary_sacrifice)
        if effective_days is not None and effective_days <= 0:
            raise ValueError("effective_days must be > 0")
        if existing_income < 0 or existing_dividends < 0 or other_income < 0:
            raise ValueError("existing/other income must be >= 0")

    @staticmethod
    def _paystream_gross_with_sacrifice(
        annual_assignment: int,
        salary_sacrifice: int,
        annual_margin: int,
        admin_charge: int,
        weeks: float = 0,
        tax_year: TaxYear = TAX_YEAR_2026_27,
    ) -> tuple[int, int, int]:
        """Gross salary under the PayStream salary-sacrifice model.

        Args:
            annual_assignment: Annual assignment value before deductions.
            salary_sacrifice: Annual salary sacrifice amount.
            annual_margin: Annual umbrella margin.
            admin_charge: Annual PayStream admin charge.
            weeks: Contract weeks for the EC pension charge. Defaults to 0.
            tax_year: Tax year whose rates apply. Defaults to
                ``TAX_YEAR_2026_27``.

        Returns:
            Tuple of gross salary, reference employer NI, and employer
            NI saving passed back.
        """
        # Net-pay pot: the sacrifice (and admin charge) come off the
        # assignment before employer costs, so the employer NI reduction
        # is passed back to the contractor as additional gross pay.
        # G solves: A - S - M - admin = G + ER NI + Levy + EC pension + saving.
        sac_budget = annual_assignment - salary_sacrifice - annual_margin - admin_charge
        gross = solve_paystream_gross(sac_budget, weeks, tax_year=tax_year)
        # Reference gross (no sacrifice) so the passed-back ER NI saving
        # can be shown as an explicit line.
        ref_budget = annual_assignment - annual_margin - admin_charge
        ref_gross = solve_paystream_gross(ref_budget, weeks, tax_year=tax_year)
        ref_er_ni_total = calc_employer_ni(ref_gross, tax_year=tax_year).total_er_ni
        er_ni_saving = ref_er_ni_total - calc_employer_ni(gross, tax_year=tax_year).total_er_ni
        return gross, ref_er_ni_total, er_ni_saving

    @staticmethod
    def _generic_gross_with_sacrifice(budget: int, salary_sacrifice: int, tax_year: TaxYear = TAX_YEAR_2026_27) -> int:
        """Gross salary under the generic umbrella salary-sacrifice model.

        Args:
            budget: Budget for gross plus employer costs, before sacrifice.
            salary_sacrifice: Annual salary sacrifice amount.
            tax_year: Tax year whose rates apply. Defaults to
                ``TAX_YEAR_2026_27``.

        Returns:
            Gross salary after the direct sacrifice reduction.
        """
        # Generic umbrella: a direct gross reduction. The employer NI
        # (and levy) saving is retained by the umbrella, not passed back.
        ref_gross = InsideIR35Calculator.solve_gross_salary(budget, tax_year=tax_year)
        gross = max(0, ref_gross - salary_sacrifice)
        return gross

    @staticmethod
    def _ani_pa_income_tax_and_employee_ni(
        salary_sacrifice: int,
        effective_gross: int,
        employee_pension_contribution: int,
        pension_method: PensionMethod,
        existing_income: float,
        existing_dividends: float,
        other_income: float,
        region: CanonicalRegion | None,
        ni_category: NICategory,
        tax_year: TaxYear = TAX_YEAR_2026_27,
    ) -> tuple[int, int, bool, IncomeTaxResult, EmployeeNIResult]:
        """ANI / PA / Income Tax — method-aware, plus employee NI.

        Args:
            salary_sacrifice: Annual salary sacrifice amount; selects
                the sacrifice branch when non-zero.
            effective_gross: Gross salary after any salary sacrifice.
            employee_pension_contribution: Gross employee pension
                contribution (pension tax params / RAS ANI only).
            pension_method: ``"relief_at_source"`` or ``"net_pay"``.
            existing_income: Income already earned this tax year,
                stacked on gross for ANI and rate bands.
            existing_dividends: Dividends already received this tax
                year, included in ANI.
            other_income: Other taxable income stacked on gross for
                ANI and the Personal Allowance.
            region: ``"scotland"`` for Scottish rates, anything else
                for rUK.
            ni_category: NI category letter for employee NI.
            tax_year: Tax year whose rates apply. Defaults to
                ``TAX_YEAR_2026_27``.

        Returns:
            Tuple of adjusted net income, Personal Allowance
            (before remaining-PA deduction), whether it was tapered,
            the Income Tax result, and the Employee NI result.
        """
        # ANI / PA / Income Tax — method-aware
        if salary_sacrifice:
            ani = calc_adjusted_net_income(
                employment_income=round(effective_gross + existing_income + other_income),
                dividend_income=existing_dividends,
                tax_year=tax_year,
            )
            pa, tapered = calc_personal_allowance(ani, tax_year=tax_year)
            total_existing_for_pa = round(existing_income + other_income)
            it_result = calc_income_tax(
                effective_gross,
                pa,
                existing_income=total_existing_for_pa,
                region=region,
                tax_year=tax_year,
            )
        else:
            taxable_gross, band_extension = pension_tax_params(
                effective_gross, employee_pension_contribution, pension_method, tax_year=tax_year
            )
            if pension_method == "net_pay":
                ani = calc_adjusted_net_income(
                    employment_income=round(taxable_gross + existing_income + other_income),
                    dividend_income=existing_dividends,
                    tax_year=tax_year,
                )
            else:  # relief_at_source — full gross taxed, ANI reduced by gross
                ani = calc_adjusted_net_income(
                    employment_income=round(effective_gross + existing_income + other_income),
                    dividend_income=existing_dividends,
                    gross_pension_contributions=employee_pension_contribution,
                    tax_year=tax_year,
                )
            pa, tapered = calc_personal_allowance(ani, tax_year=tax_year)
            total_existing_for_pa = round(existing_income + other_income)
            it_result = calc_income_tax(
                taxable_gross,
                pa,
                existing_income=total_existing_for_pa,
                region=region,
                basic_rate_band_extension=band_extension,
                tax_year=tax_year,
            )
        ee_ni_result = calc_employee_ni(effective_gross, ni_category, tax_year=tax_year)
        return ani, pa, tapered, it_result, ee_ni_result

    @staticmethod
    def _annual_allowance_display_result(
        salary_sacrifice: int,
        effective_gross: int,
        employee_pension_contribution: int,
        employer_pension_contribution: int,
        existing_income: float,
        existing_dividends: float,
        other_income: float,
        tax_year: TaxYear = TAX_YEAR_2026_27,
    ) -> AnnualAllowanceResult:
        """Annual Allowance result for display (per-mode isolation).

        Args:
            salary_sacrifice: Annual salary sacrifice amount; selects
                the sacrifice branch when non-zero.
            effective_gross: Gross salary after any salary sacrifice.
            employee_pension_contribution: Gross employee pension
                contribution (non-sacrifice branch only).
            employer_pension_contribution: Employer pension
                contribution (PayStream sacrifice branch, else 0).
            existing_income: Income already earned this tax year,
                included in threshold income.
            existing_dividends: Dividends already received this tax
                year, included in threshold income.
            other_income: Other taxable income included in threshold
                income.
            tax_year: Tax year whose rates apply. Defaults to
                ``TAX_YEAR_2026_27``.

        Returns:
            Annual Allowance result for the display/taper note.
        """
        if salary_sacrifice:
            threshold_income = round(
                effective_gross + salary_sacrifice + other_income + existing_income + existing_dividends
            )
            # Adjusted = threshold plus employer pension input (sacrifice
            # already added back in threshold, counted once).
            adjusted_income = threshold_income + employer_pension_contribution
            aa_result = calc_annual_allowance(threshold_income, adjusted_income, tax_year=tax_year)
        else:
            # Threshold = total income − gross employee contribution (both methods:
            # net-pay reduces pay; RAS subtracts grossed-up — both equal gross).
            threshold_income = round(
                effective_gross - employee_pension_contribution + other_income + existing_income + existing_dividends
            )
            pension_input = employee_pension_contribution + employer_pension_contribution
            adjusted_income = calc_adjusted_income(threshold_income, pension_input, tax_year=tax_year)
            aa_result = calc_annual_allowance(threshold_income, adjusted_income, tax_year=tax_year)
        return aa_result

    @staticmethod
    def solve_gross_salary(budget: int, include_er_pension: bool = True, tax_year: TaxYear = TAX_YEAR_2026_27) -> int:
        """Solve the umbrella gross salary for a given budget.

        Delegates to :func:`payday.calculators.common.solve_gross_salary`.

        Args:
            budget: Total employer budget (gross + employer costs).
            include_er_pension: Whether employer pension sits inside
                the budget.
            tax_year: Tax year whose rates apply. Defaults to 2026/27.

        Returns:
            Gross salary in pounds funded by ``budget``.
        """
        return solve_gross_salary(budget, include_er_pension, tax_year=tax_year)
