"""UK tax year definitions: rate/threshold data keyed by tax year.

Each :data:`TaxYear` bundles every rate, threshold, and date the
calculators need for one tax year. ``payday.constants`` re-exports the
2026/27 values under their historical names; calculators accept a
``tax_year`` parameter defaulting to :data:`TAX_YEAR_2026_27`, so callers
using the defaults get the 2026/27 figures exactly as before. Rolling to
a new tax year means adding one ``TaxYear`` instance and registering it
in :data:`TAX_YEARS`.
"""

from dataclasses import dataclass
from datetime import date

from payday.bank_holidays import ENGLAND_WALES_2026_27


@dataclass(frozen=True)
class TaxYear:
    """All rates, thresholds, and dates for one UK tax year.

    Attributes:
        label: Tax year label, e.g. ``"2026/27"``.
        start: Tax year start date (6 April).
        end: Tax year end date (5 April following).
        start_year: Calendar year in which the tax year starts.
        bank_holidays_england_wales: England & Wales bank holidays.
        personal_allowance: Income Tax Personal Allowance in pounds.
        pa_taper_threshold: Adjusted net income where the Personal
            Allowance taper begins.
        pa_taper_rate: Personal Allowance reduction per pound over the
            taper threshold.
        basic_rate_band_limit: Gross income where the basic rate ends.
        higher_rate_band_limit: Gross income where the additional rate
            begins.
        basic_rate: Basic-rate Income Tax rate.
        higher_rate: Higher-rate Income Tax rate.
        additional_rate: Additional-rate Income Tax rate.
        taxable_basic_band_limit: Taxable income where the basic band ends.
        taxable_higher_band_limit: Taxable income where the additional
            band begins.
        scottish_starter_band_limit: Scottish starter band upper limit.
        scottish_basic_band_limit: Scottish basic band upper limit.
        scottish_intermediate_band_limit: Scottish intermediate band
            upper limit.
        scottish_higher_band_limit: Scottish higher band upper limit.
        scottish_advanced_band_limit: Scottish advanced band upper limit.
        scottish_starter_rate: Scottish starter rate.
        scottish_basic_rate: Scottish basic rate.
        scottish_intermediate_rate: Scottish intermediate rate.
        scottish_higher_rate: Scottish higher rate.
        scottish_advanced_rate: Scottish advanced rate.
        scottish_top_rate: Scottish top rate.
        ni_primary_threshold: Employee NI primary threshold.
        ni_upper_earnings_limit: Employee NI upper earnings limit.
        ni_main_rate: Employee NI main rate (category A).
        ni_upper_rate: Employee NI upper rate (category A).
        ni_secondary_threshold: Employer NI secondary threshold.
        ni_employer_rate: Employer NI rate.
        apprenticeship_levy_rate: Apprenticeship Levy rate.
        ni_employee_main_rate_b: Category B employee main rate.
        ni_deferred_rate: Category Z deferred employee rate.
        ct_small_profits_rate: Corporation Tax small-profits rate.
        ct_main_rate: Corporation Tax main rate.
        ct_lower_limit: Corporation Tax lower limit for marginal relief.
        ct_upper_limit: Corporation Tax upper limit for marginal relief.
        ct_marginal_relief_fraction: Marginal relief fraction.
        dividend_allowance: Dividend allowance in pounds.
        dividend_basic_rate: Basic-rate dividend tax rate.
        dividend_higher_rate: Higher-rate dividend tax rate.
        dividend_additional_rate: Additional-rate dividend tax rate.
        pension_trigger: Auto-enrolment pension trigger.
        pension_qualifying_lower_limit: Pension qualifying earnings
            lower limit.
        pension_qualifying_upper_limit: Pension qualifying earnings
            upper limit.
        pension_employee_rate: Auto-enrolment employee pension rate.
        pension_employer_rate: Auto-enrolment employer pension rate.
        relief_at_source_net_rate: Member net rate under relief at source.
        annual_allowance: Pension Annual Allowance in pounds.
        aa_taper_threshold_income: Threshold income for AA taper.
        aa_taper_adjusted_income: Adjusted income for AA taper.
        aa_taper_min: Minimum tapered Annual Allowance.
        student_loan_plan1_threshold: Student Loan Plan 1 threshold.
        student_loan_plan2_threshold: Student Loan Plan 2 threshold.
        student_loan_plan4_threshold: Student Loan Plan 4 threshold.
        student_loan_plan5_threshold: Student Loan Plan 5 threshold.
        student_loan_postgraduate_threshold: Postgraduate Loan (Plan 3)
            threshold.
        student_loan_undergraduate_rate: Undergraduate loan rate.
        student_loan_postgraduate_rate: Postgraduate loan rate.
        ni_class4_lower_profits_limit: Class 4 lower profits limit.
        ni_class4_upper_profits_limit: Class 4 upper profits limit.
        ni_class4_small_profits_threshold: Class 4 small profits threshold.
        ni_class4_main_rate: Class 4 main rate.
        ni_class4_upper_rate: Class 4 upper rate.
        ni_class2_weekly_rate: Class 2 weekly rate (voluntary).
        employment_allowance: Employment Allowance amount in pounds.
        vat_standard_rate: Standard VAT rate.
        vat_flat_rate_default: Default Flat Rate Scheme percentage.
        paystream_admin_charge_weekly: PayStream weekly admin charge
            including VAT, in pounds.
        hicbc_lower_threshold: HICBC clawback lower threshold (ANI).
        hicbc_upper_threshold: HICBC clawback upper threshold (ANI).
        payments_on_account_threshold: Self Assessment bill threshold
            for payments on account.
        payments_on_account_rate: Payments on account rate (each).
        child_benefit_first_child_weekly: Weekly Child Benefit for the
            first child, in pounds.
        child_benefit_additional_child_weekly: Weekly Child Benefit per
            additional child, in pounds.
    """

    label: str
    start: date
    end: date
    start_year: int
    bank_holidays_england_wales: tuple[date, ...]
    personal_allowance: int
    pa_taper_threshold: int
    pa_taper_rate: float
    basic_rate_band_limit: int
    higher_rate_band_limit: int
    basic_rate: float
    higher_rate: float
    additional_rate: float
    taxable_basic_band_limit: int
    taxable_higher_band_limit: int
    scottish_starter_band_limit: int
    scottish_basic_band_limit: int
    scottish_intermediate_band_limit: int
    scottish_higher_band_limit: int
    scottish_advanced_band_limit: int
    scottish_starter_rate: float
    scottish_basic_rate: float
    scottish_intermediate_rate: float
    scottish_higher_rate: float
    scottish_advanced_rate: float
    scottish_top_rate: float
    ni_primary_threshold: int
    ni_upper_earnings_limit: int
    ni_main_rate: float
    ni_upper_rate: float
    ni_secondary_threshold: int
    ni_employer_rate: float
    apprenticeship_levy_rate: float
    ni_employee_main_rate_b: float
    ni_deferred_rate: float
    ct_small_profits_rate: float
    ct_main_rate: float
    ct_lower_limit: int
    ct_upper_limit: int
    ct_marginal_relief_fraction: float
    dividend_allowance: int
    dividend_basic_rate: float
    dividend_higher_rate: float
    dividend_additional_rate: float
    pension_trigger: int
    pension_qualifying_lower_limit: int
    pension_qualifying_upper_limit: int
    pension_employee_rate: float
    pension_employer_rate: float
    relief_at_source_net_rate: float
    annual_allowance: int
    aa_taper_threshold_income: int
    aa_taper_adjusted_income: int
    aa_taper_min: int
    student_loan_plan1_threshold: int
    student_loan_plan2_threshold: int
    student_loan_plan4_threshold: int
    student_loan_plan5_threshold: int
    student_loan_postgraduate_threshold: int
    student_loan_undergraduate_rate: float
    student_loan_postgraduate_rate: float
    ni_class4_lower_profits_limit: int
    ni_class4_upper_profits_limit: int
    ni_class4_small_profits_threshold: int
    ni_class4_main_rate: float
    ni_class4_upper_rate: float
    ni_class2_weekly_rate: float
    employment_allowance: int
    vat_standard_rate: float
    vat_flat_rate_default: float
    paystream_admin_charge_weekly: float
    hicbc_lower_threshold: int
    hicbc_upper_threshold: int
    payments_on_account_threshold: int
    payments_on_account_rate: float
    child_benefit_first_child_weekly: float
    child_benefit_additional_child_weekly: float


# 2026/27 figures. Sources: the GOV.UK pages cited alongside each constant
# in payday/constants.py (which re-exports these values).
TAX_YEAR_2026_27 = TaxYear(
    label="2026/27",
    start=date(2026, 4, 6),
    end=date(2027, 4, 5),
    start_year=2026,
    bank_holidays_england_wales=tuple(ENGLAND_WALES_2026_27),
    personal_allowance=12_570,
    pa_taper_threshold=100_000,
    pa_taper_rate=0.5,
    basic_rate_band_limit=50_270,
    higher_rate_band_limit=125_140,
    basic_rate=0.20,
    higher_rate=0.40,
    additional_rate=0.45,
    taxable_basic_band_limit=50_270 - 12_570,
    taxable_higher_band_limit=125_140,
    scottish_starter_band_limit=16_537,
    scottish_basic_band_limit=29_526,
    scottish_intermediate_band_limit=43_662,
    scottish_higher_band_limit=75_000,
    scottish_advanced_band_limit=125_140,
    scottish_starter_rate=0.19,
    scottish_basic_rate=0.20,
    scottish_intermediate_rate=0.21,
    scottish_higher_rate=0.42,
    scottish_advanced_rate=0.45,
    scottish_top_rate=0.48,
    ni_primary_threshold=12_570,
    ni_upper_earnings_limit=50_270,
    ni_main_rate=0.08,
    ni_upper_rate=0.02,
    ni_secondary_threshold=5_000,
    ni_employer_rate=0.15,
    apprenticeship_levy_rate=0.005,
    ni_employee_main_rate_b=0.0185,
    ni_deferred_rate=0.02,
    ct_small_profits_rate=0.19,
    ct_main_rate=0.25,
    ct_lower_limit=50_000,
    ct_upper_limit=250_000,
    ct_marginal_relief_fraction=3 / 200,
    dividend_allowance=500,
    dividend_basic_rate=0.1075,
    dividend_higher_rate=0.3575,
    dividend_additional_rate=0.3935,
    pension_trigger=10_000,
    pension_qualifying_lower_limit=6_240,
    pension_qualifying_upper_limit=50_270,
    pension_employee_rate=0.05,
    pension_employer_rate=0.03,
    relief_at_source_net_rate=0.80,
    annual_allowance=60_000,
    aa_taper_threshold_income=200_000,
    aa_taper_adjusted_income=260_000,
    aa_taper_min=10_000,
    student_loan_plan1_threshold=26_900,
    student_loan_plan2_threshold=29_385,
    student_loan_plan4_threshold=33_795,
    student_loan_plan5_threshold=25_000,
    student_loan_postgraduate_threshold=21_000,
    student_loan_undergraduate_rate=0.09,
    student_loan_postgraduate_rate=0.06,
    ni_class4_lower_profits_limit=12_570,
    ni_class4_upper_profits_limit=50_270,
    ni_class4_small_profits_threshold=7_105,
    ni_class4_main_rate=0.06,
    ni_class4_upper_rate=0.02,
    ni_class2_weekly_rate=3.65,
    employment_allowance=10_500,
    vat_standard_rate=0.20,
    vat_flat_rate_default=0.165,
    paystream_admin_charge_weekly=8.40,
    hicbc_lower_threshold=60_000,
    hicbc_upper_threshold=80_000,
    payments_on_account_threshold=1_000,
    payments_on_account_rate=0.5,
    child_benefit_first_child_weekly=27.05,
    child_benefit_additional_child_weekly=17.90,
)


def ni_category_params(tax_year: TaxYear) -> dict[str, dict[str, float]]:
    """Return employee NI category parameters for a tax year.

    Args:
        tax_year: Tax year whose employee NI rates apply.

    Returns:
        Mapping from NI category letter (``"A"``, ``"B"``, ``"C"``,
        ``"Z"``) to a dict with ``employee_main_rate`` and
        ``employee_upper_rate``.
    """
    return {
        "A": {
            "employee_main_rate": tax_year.ni_main_rate,
            "employee_upper_rate": tax_year.ni_upper_rate,
        },
        "B": {
            "employee_main_rate": tax_year.ni_employee_main_rate_b,
            "employee_upper_rate": tax_year.ni_upper_rate,
        },
        "C": {
            "employee_main_rate": 0.0,
            "employee_upper_rate": 0.0,
        },
        "Z": {
            "employee_main_rate": tax_year.ni_deferred_rate,
            "employee_upper_rate": tax_year.ni_deferred_rate,
        },
    }


TAX_YEARS: dict[str, TaxYear] = {TAX_YEAR_2026_27.label: TAX_YEAR_2026_27}

DEFAULT_TAX_YEAR = TAX_YEAR_2026_27
