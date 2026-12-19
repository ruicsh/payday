from dataclasses import dataclass
from typing import Any, Literal, TypedDict

from payday.tax_years import TAX_YEAR_2026_27, TaxYear

CalculatorMode = Literal["PAYE", "Inside IR35", "Outside IR35", "Sole Trader"]
StudentLoanPlan = Literal["plan1", "plan2", "plan4", "plan5"]
PensionMethod = Literal["net_pay", "relief_at_source"]
NICategory = Literal["A", "B", "C", "Z"]
VatScheme = Literal["none", "standard", "flat_rate"]
CanonicalRegion = Literal["rest_of_uk", "scotland"]


@dataclass
class IncomeTaxResult:
    """Income tax calculation result, split by tax band.

    Scotland-specific bands are 0 for the rest of the UK and populated
    when ``region == "scotland"``. The ``basic``/``higher`` labels are
    shared (Scot basic 20% == rUK basic 20%, Scot higher 42% != rUK
    higher 40%). ``additional`` stays 0 for Scotland; ``advanced``/``top``
    replace it there.

    Attributes:
        personal_allowance: Personal allowance applied, in pounds.
        tapered: Whether the personal allowance was tapered.
        taxable_income: Income taxable after allowances, in pounds.
        basic_band: Amount of taxable income in the basic-rate band.
        basic_tax: Tax charged on ``basic_band``.
        higher_band: Amount of taxable income in the higher-rate band.
        higher_tax: Tax charged on ``higher_band``.
        additional_band: Amount of taxable income in the additional-rate
            band. Stays 0 for Scotland, where ``advanced_band``/``top_band``
            apply instead.
        additional_tax: Tax charged on ``additional_band``.
        total_tax: Total income tax charged across all bands.
        region: Tax region, ``"rest_of_uk"`` by default or ``"scotland"``
            when the Scotland bands are populated.
        starter_band: Scotland only: amount of taxable income in the
            starter band. 0 for the rest of the UK.
        starter_tax: Scotland only: tax charged on ``starter_band``.
        intermediate_band: Scotland only: amount of taxable income in
            the intermediate band. 0 for the rest of the UK.
        intermediate_tax: Scotland only: tax charged on
            ``intermediate_band``.
        advanced_band: Scotland only: amount of taxable income in the
            advanced band, replacing the additional band. 0 for the rest
            of the UK.
        advanced_tax: Scotland only: tax charged on ``advanced_band``.
        top_band: Scotland only: amount of taxable income in the top
            band, replacing the additional band. 0 for the rest of the UK.
        top_tax: Scotland only: tax charged on ``top_band``.
    """

    personal_allowance: int
    tapered: bool
    taxable_income: int
    basic_band: int
    basic_tax: int
    higher_band: int
    higher_tax: int
    additional_band: int
    additional_tax: int
    total_tax: int
    region: str = "rest_of_uk"
    starter_band: int = 0
    starter_tax: int = 0
    intermediate_band: int = 0
    intermediate_tax: int = 0
    advanced_band: int = 0
    advanced_tax: int = 0
    top_band: int = 0
    top_tax: int = 0


@dataclass
class EmployeeNIResult:
    """Employee National Insurance calculation result, split by band.

    Attributes:
        below_pt: Earnings at or below the primary threshold, not
            charged at the main rate.
        main_band: Earnings between the primary threshold and the upper
            earnings limit, charged at the main rate.
        main_ni: National Insurance charged on ``main_band``.
        upper_band: Earnings above the upper earnings limit, charged
            at the upper rate.
        upper_ni: National Insurance charged on ``upper_band``.
        total_ni: Total employee National Insurance.
    """

    below_pt: int
    main_band: int
    main_ni: int
    upper_band: int
    upper_ni: int
    total_ni: int


@dataclass
class EmployerNIResult:
    """Employer National Insurance calculation result.

    Attributes:
        below_st: Earnings at or below the secondary threshold, not
            charged employer National Insurance.
        above_st: Earnings above the secondary threshold, charged
            employer National Insurance.
        total_er_ni: Total employer National Insurance.
    """

    below_st: int
    above_st: int
    total_er_ni: int


@dataclass
class CorporationTaxResult:
    """Corporation tax calculation result.

    Attributes:
        profit: Company profit subject to corporation tax.
        full_rate_tax: Tax calculated at the full (main) rate, before
            marginal relief.
        marginal_relief: Marginal relief deducted from ``full_rate_tax``.
        total_ct: Total corporation tax after marginal relief.
    """

    profit: int
    full_rate_tax: int
    marginal_relief: int
    total_ct: int


@dataclass
class DividendTaxResult:
    """Dividend tax calculation result, split by tax band.

    Attributes:
        dividend_allowance: Dividend allowance applied, in pounds.
        taxable_dividends: Dividends taxable after the dividend
            allowance, in pounds.
        basic_band: Amount of taxable dividends in the basic-rate band.
        basic_tax: Tax charged on ``basic_band``.
        higher_band: Amount of taxable dividends in the higher-rate band.
        higher_tax: Tax charged on ``higher_band``.
        additional_band: Amount of taxable dividends in the
            additional-rate band.
        additional_tax: Tax charged on ``additional_band``.
        total_tax: Total dividend tax charged across all bands.
    """

    dividend_allowance: int | float
    taxable_dividends: int | float
    basic_band: int | float
    basic_tax: int
    higher_band: int | float
    higher_tax: int
    additional_band: int | float
    additional_tax: int
    total_tax: int


@dataclass
class PensionResult:
    """Pension auto-enrolment calculation result.

    Attributes:
        eligible: Whether the earner is eligible for auto-enrolment.
        qualifying_earnings: Earnings qualifying for pension
            contributions, in pounds.
        employee_contribution: Employee pension contribution, in pounds.
        employer_contribution: Employer pension contribution, in pounds.
    """

    eligible: bool
    qualifying_earnings: int
    employee_contribution: int
    employer_contribution: int


@dataclass
class AnnualAllowanceResult:
    """Pension annual allowance calculation result.

    Attributes:
        threshold_income: Threshold income used for the annual
            allowance taper test, in pounds.
        adjusted_income: Adjusted income used for the annual allowance
            taper test, in pounds.
        standard_allowance: Standard annual allowance before tapering,
            in pounds.
        annual_allowance: Annual allowance after tapering, in pounds.
        tapered: Whether the annual allowance was tapered.
    """

    threshold_income: int
    adjusted_income: int
    standard_allowance: int
    annual_allowance: int
    tapered: bool


@dataclass
class HICBCResult:
    """High Income Child Benefit Charge calculation result.

    Attributes:
        ani: Adjusted net income, in pounds.
        has_child_benefit: Whether Child Benefit is claimed.
        lower_threshold: Adjusted net income at which the clawback
            starts, in pounds.
        upper_threshold: Adjusted net income at which the clawback
            reaches 100%, in pounds.
        charge_rate: Fraction of Child Benefit charged, from 0.0 to 1.0.
        annual_benefit: Annual Child Benefit amount, in pounds.
        charge: High Income Child Benefit Charge, in pounds.
    """

    ani: int
    has_child_benefit: bool
    lower_threshold: int
    upper_threshold: int
    charge_rate: float
    annual_benefit: int
    charge: int


@dataclass
class StudentLoanResult:
    """Student loan repayment calculation result.

    Attributes:
        plan: Student loan plan identifier.
        threshold: Annual income threshold above which repayments
            apply, in pounds.
        rate: Repayment rate applied to income above the threshold.
        income_above_threshold: Income above ``threshold`` subject to
            repayment, in pounds.
        repayment: Student loan repayment due, in pounds.
    """

    plan: str
    threshold: int
    rate: float
    income_above_threshold: int
    repayment: int


@dataclass
class Class4NIResult:
    """Self-employed Class 4 National Insurance calculation result.

    Attributes:
        below_lpl: Profits at or below the lower profits limit, not
            charged at the main rate.
        main_band: Profits between the lower and upper profits limits,
            charged at the main rate.
        main_ni: National Insurance charged on ``main_band``.
        upper_band: Profits above the upper profits limit, charged at
            the upper rate.
        upper_ni: National Insurance charged on ``upper_band``.
        total_ni: Total Class 4 National Insurance.
    """

    below_lpl: int
    main_band: int
    main_ni: int
    upper_band: int
    upper_ni: int
    total_ni: int


@dataclass
class StepLine:
    """A single line in a salary breakdown waterfall.

    Attributes:
        label: Line label text.
        amount: Amount shown for the line, in pounds.
        indent: Indentation level for the line.
        is_subtotal: Whether the line is a subtotal, drawn with a
            separator before it.
    """

    label: str
    amount: int | float
    indent: int = 0
    is_subtotal: bool = False


# Calculator inputs recorded on a breakdown (display + CLI taper notes).
# Keys are the config field names each calculator echoes back; tests and
# the formatter read them by name. Each TypedDict is ``total=False``
# because calculators only record a subset of keys, conditionally.
class PayeBreakdownInputs(TypedDict, total=False):
    """PAYE calculator inputs recorded on its breakdown."""

    salary: int
    ni_category: str
    other_income: float
    annual_allowance: int
    threshold_income: int
    adjusted_income: int
    region: CanonicalRegion
    pension_method: PensionMethod
    salary_sacrifice: int
    student_loan_plan: StudentLoanPlan
    postgraduate_loan: bool
    has_child_benefit: bool
    hicbc_charge: int
    hicbc_rate: float


class InsideIR35BreakdownInputs(TypedDict, total=False):
    """Inside IR35 calculator inputs recorded on its breakdown."""

    day_rate: int
    working_days: int
    margin_weekly: int
    effective_working_days: int
    ni_category: str
    other_income: float
    annual_allowance: int
    threshold_income: int
    adjusted_income: int
    region: CanonicalRegion
    start_date: str
    contract_months: int
    contract_period: str
    existing_income: float
    existing_dividends: float
    is_paystream: bool
    admin_charge: int
    employer_pension: int
    employer_pension_saving: int
    pension_method: PensionMethod
    salary_sacrifice: int
    er_ni_saving: int
    student_loan_plan: StudentLoanPlan
    postgraduate_loan: bool
    has_child_benefit: bool
    hicbc_charge: int
    hicbc_rate: float


class OutsideIR35BreakdownInputs(TypedDict, total=False):
    """Outside IR35 calculator inputs recorded on its breakdown."""

    day_rate: int
    working_days: int
    effective_working_days: int
    salary: int
    net_dividends: int
    ni_category: str
    other_income: float
    annual_allowance: int
    threshold_income: int
    adjusted_income: int
    director_pension: int
    company_expenses: int
    retained_profit: int
    employment_allowance: bool
    employment_allowance_used: int
    vat_registered: bool
    vat_scheme: VatScheme
    vat_flat_rate: float
    vat_profit: int
    region: CanonicalRegion
    start_date: str
    contract_months: int
    contract_period: str
    existing_income: float
    existing_dividends: float
    student_loan_plan: StudentLoanPlan
    postgraduate_loan: bool
    has_child_benefit: bool
    hicbc_charge: int
    hicbc_rate: float


class SoleTraderBreakdownInputs(TypedDict, total=False):
    """Sole trader calculator inputs recorded on its breakdown."""

    day_rate: int
    working_days: int
    effective_working_days: int
    other_income: float
    annual_allowance: int
    threshold_income: int
    adjusted_income: int
    business_expenses: int
    personal_pension: int
    region: CanonicalRegion
    start_date: str
    contract_months: int
    contract_period: str
    existing_income: float
    existing_self_employment: float
    student_loan_plan: StudentLoanPlan
    postgraduate_loan: bool
    is_first_year_sole_trader: bool
    self_assessment_bill: int
    self_assessment_cash_needed: int
    has_child_benefit: bool
    hicbc_charge: int
    hicbc_rate: float


@dataclass
class SalaryBreakdown[InputsT]:
    """Complete result of one salary calculation mode.

    Attributes:
        mode: Calculation mode, one of the ``CalculatorMode`` literals.
        inputs: Calculator inputs recorded for display and CLI taper
            notes. Keys are the config field names each calculator
            echoes back.
        steps: Waterfall lines making up the breakdown.
        annual_take_home: Annual take-home amount, in pounds.
        display_take_home: Take-home amount for display: monthly for
            PAYE, or scaled to 20 days for day-rate modes, in pounds.
        year_taxable_income: Income taxable for the year, including any
            existing and other income, in pounds. ``None`` when the
            calculator does not record it.
        income_tax: Income tax result, or ``None`` when not applicable.
        employee_ni: Employee National Insurance result, or ``None``
            when not applicable.
        employer_ni: Employer National Insurance result, or ``None``
            when not applicable.
        corporation_tax: Corporation tax result, or ``None`` when not
            applicable.
        dividend_tax: Dividend tax result, or ``None`` when not
            applicable.
        pension: Pension result, or ``None`` when not applicable.
        annual_allowance: Pension annual allowance result, or ``None``
            when not applicable.
        student_loan: Student loan repayment result, or ``None`` when
            not applicable.
        postgraduate_loan: Postgraduate loan repayment result, or
            ``None`` when not applicable.
        class4_ni: Class 4 National Insurance result, or ``None`` when
            not applicable.
        hicbc: High Income Child Benefit Charge result, or ``None``
            when not applicable.
        self_assessment_cash_needed: Cash needed for the Self
            Assessment bill, including payments on account where
            applicable, in pounds. ``None`` when not applicable.
        tax_year: Tax year whose rates produced this breakdown.
    """

    mode: CalculatorMode
    inputs: InputsT
    steps: list[StepLine]
    annual_take_home: int
    display_take_home: int
    year_taxable_income: int | None = None
    income_tax: IncomeTaxResult | None = None
    employee_ni: EmployeeNIResult | None = None
    employer_ni: EmployerNIResult | None = None
    corporation_tax: CorporationTaxResult | None = None
    dividend_tax: DividendTaxResult | None = None
    pension: PensionResult | None = None
    annual_allowance: AnnualAllowanceResult | None = None
    student_loan: StudentLoanResult | None = None
    postgraduate_loan: StudentLoanResult | None = None
    class4_ni: Class4NIResult | None = None
    hicbc: HICBCResult | None = None
    self_assessment_cash_needed: int | None = None
    tax_year: TaxYear = TAX_YEAR_2026_27


# Unspecialised breakdown for consumers that handle every mode alike
# (formatters, CLI orchestration).
AnySalaryBreakdown = SalaryBreakdown[Any]
