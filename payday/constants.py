# constants.py - UK Tax Bands and Rates for 2026/27
#
# Values live on the TaxYear instance in payday/tax_years.py; this module
# re-exports the 2026/27 figures under their historical names. New code
# should take a TaxYear parameter instead of importing these aliases.

from typing import TYPE_CHECKING

from payday.tax_years import TAX_YEAR_2026_27, ni_category_params

if TYPE_CHECKING:
    from payday.models import PensionMethod

_Y = TAX_YEAR_2026_27

# Income Tax (England, Wales, NI)
# Source: https://www.gov.uk/income-tax-rates
PERSONAL_ALLOWANCE: int = _Y.personal_allowance
PA_TAPER_THRESHOLD: int = _Y.pa_taper_threshold
PA_TAPER_RATE: float = _Y.pa_taper_rate  # £1 reduction per £2 over threshold
BASIC_RATE_BAND_LIMIT: int = _Y.basic_rate_band_limit  # end of basic rate band
HIGHER_RATE_BAND_LIMIT: int = _Y.higher_rate_band_limit  # end of higher rate band
BASIC_RATE: float = _Y.basic_rate
HIGHER_RATE: float = _Y.higher_rate
ADDITIONAL_RATE: float = _Y.additional_rate
# Taxable-income (after allowances) band edges, shared by income tax and
# dividend tax stacking:
#   basic 0-37,700; higher 37,701-125,140; additional over 125,140.
TAXABLE_BASIC_BAND_LIMIT: int = _Y.taxable_basic_band_limit  # 37,700
TAXABLE_HIGHER_BAND_LIMIT: int = _Y.taxable_higher_band_limit  # 125,140

# Income Tax (Scotland — non-savings, non-dividend income)
# Source: https://www.gov.uk/scottish-income-tax
# PA and its £100k taper are UK-wide (same PERSONAL_ALLOWANCE / PA_TAPER_*).
SCOTTISH_STARTER_BAND_LIMIT: int = _Y.scottish_starter_band_limit
SCOTTISH_BASIC_BAND_LIMIT: int = _Y.scottish_basic_band_limit
SCOTTISH_INTERMEDIATE_BAND_LIMIT: int = _Y.scottish_intermediate_band_limit
SCOTTISH_HIGHER_BAND_LIMIT: int = _Y.scottish_higher_band_limit
SCOTTISH_ADVANCED_BAND_LIMIT: int = _Y.scottish_advanced_band_limit
SCOTTISH_STARTER_RATE: float = _Y.scottish_starter_rate
SCOTTISH_BASIC_RATE: float = _Y.scottish_basic_rate
SCOTTISH_INTERMEDIATE_RATE: float = _Y.scottish_intermediate_rate
SCOTTISH_HIGHER_RATE: float = _Y.scottish_higher_rate
SCOTTISH_ADVANCED_RATE: float = _Y.scottish_advanced_rate
SCOTTISH_TOP_RATE: float = _Y.scottish_top_rate

# National Insurance (Employee, Cat A)
# Source: https://www.gov.uk/government/publications/rates-and-allowances-national-insurance-contributions
NI_PRIMARY_THRESHOLD: int = _Y.ni_primary_threshold
NI_UPPER_EARNINGS_LIMIT: int = _Y.ni_upper_earnings_limit
NI_MAIN_RATE: float = _Y.ni_main_rate
NI_UPPER_RATE: float = _Y.ni_upper_rate

# National Insurance (Employer)
# Source: https://www.gov.uk/guidance/rates-and-thresholds-for-employers-2026-to-2027
NI_SECONDARY_THRESHOLD: int = _Y.ni_secondary_threshold
NI_EMPLOYER_RATE: float = _Y.ni_employer_rate
APPRENTICESHIP_LEVY_RATE: float = (
    _Y.apprenticeship_levy_rate
)  # Source: https://www.gov.uk/guidance/pay-apprenticeship-levy

# National Insurance — Category letters (Class 1 employee rates) (2026/27)
# Source: https://www.gov.uk/national-insurance-rates-letters
# Source: https://www.gov.uk/government/publications/rates-and-allowances-national-insurance-contributions
# Employee main rate applies between PT and UEL; upper rate above UEL.
# Only letters that change employee take-home are supported. H/M/V carry the
# standard employee rates (same as A) and their employer zero-rate relief is
# inapplicable to the tool's employer-NI scenarios (umbrella contractors and
# Ltd-company directors), so they are not offered.
NI_EMPLOYEE_MAIN_RATE_B: float = _Y.ni_employee_main_rate_b  # married women's / widows' reduced rate
NI_DEFERRED_RATE: float = _Y.ni_deferred_rate  # employee deferment (Z)

NI_CATEGORIES: dict[str, dict[str, float]] = ni_category_params(TAX_YEAR_2026_27)
VALID_NI_CATEGORIES: frozenset[str] = frozenset(NI_CATEGORIES)

# Corporation Tax (Financial Year 2026)
# Source: https://www.gov.uk/corporation-tax-rates
CT_SMALL_PROFITS_RATE: float = _Y.ct_small_profits_rate
CT_MAIN_RATE: float = _Y.ct_main_rate
CT_LOWER_LIMIT: int = _Y.ct_lower_limit
CT_UPPER_LIMIT: int = _Y.ct_upper_limit
CT_MARGINAL_RELIEF_FRACTION: float = _Y.ct_marginal_relief_fraction

# Dividend Tax
# Source: https://www.gov.uk/tax-on-dividends
DIVIDEND_ALLOWANCE: int = _Y.dividend_allowance
DIVIDEND_BASIC_RATE: float = _Y.dividend_basic_rate
DIVIDEND_HIGHER_RATE: float = _Y.dividend_higher_rate
DIVIDEND_ADDITIONAL_RATE: float = _Y.dividend_additional_rate

# Pension (Auto-Enrolment)
# Source: https://www.gov.uk/workplace-pensions/what-you-your-employer-and-the-government-pay
PENSION_TRIGGER: int = _Y.pension_trigger
PENSION_QUALIFYING_LOWER_LIMIT: int = _Y.pension_qualifying_lower_limit
PENSION_QUALIFYING_UPPER_LIMIT: int = _Y.pension_qualifying_upper_limit
PENSION_EMPLOYEE_RATE: float = _Y.pension_employee_rate
PENSION_EMPLOYER_RATE: float = _Y.pension_employer_rate

# Pension — Relief at Source
# Source: https://www.gov.uk/tax-on-your-private-pension/pension-tax-relief
# Workplace schemes using relief at source (e.g. NEST) deduct the member
# contribution from net pay. The member pays 80% from net pay; the provider
# claims 20% basic-rate relief from HMRC and credits it to the pot.
RELIEF_AT_SOURCE_NET_RATE: float = _Y.relief_at_source_net_rate

# Workplace pension scheme methods for auto-enrolment contributions.
VALID_PENSION_METHODS: "set[PensionMethod]" = {"net_pay", "relief_at_source"}
DEFAULT_PENSION_METHOD: "PensionMethod" = "relief_at_source"

# Pension Annual Allowance (2026/27)
# Source: https://www.gov.uk/tax-on-your-private-pension/annual-allowance
ANNUAL_ALLOWANCE: int = _Y.annual_allowance
AA_TAPER_THRESHOLD_INCOME: int = _Y.aa_taper_threshold_income
AA_TAPER_ADJUSTED_INCOME: int = _Y.aa_taper_adjusted_income
AA_TAPER_MIN: int = _Y.aa_taper_min

# Salary Sacrifice (capped at the standard Annual Allowance)
MAX_SALARY_SACRIFICE: int = _Y.annual_allowance

# Student Loan repayment (2026/27)
# Source: https://www.gov.uk/repaying-your-student-loan/what-you-pay
STUDENT_LOAN_PLAN1_THRESHOLD: int = _Y.student_loan_plan1_threshold
STUDENT_LOAN_PLAN2_THRESHOLD: int = _Y.student_loan_plan2_threshold
STUDENT_LOAN_PLAN4_THRESHOLD: int = _Y.student_loan_plan4_threshold
STUDENT_LOAN_PLAN5_THRESHOLD: int = _Y.student_loan_plan5_threshold
STUDENT_LOAN_POSTGRADUATE_THRESHOLD: int = _Y.student_loan_postgraduate_threshold
STUDENT_LOAN_UNDERGRADUATE_RATE: float = _Y.student_loan_undergraduate_rate
STUDENT_LOAN_POSTGRADUATE_RATE: float = _Y.student_loan_postgraduate_rate

# National Insurance (Self-employed — Class 4)
# Source: https://www.gov.uk/self-employed-national-insurance-rates
# Source: https://www.gov.uk/government/publications/rates-and-allowances-national-insurance-contributions
# Class 2 is treated as paid above the Small Profits Threshold (£7,105) since
# 6 Apr 2024 — no compulsory charge, so take-home only includes Class 4.
# Source: https://www.gov.uk/self-employed-national-insurance-rates
NI_CLASS4_LOWER_PROFITS_LIMIT: int = _Y.ni_class4_lower_profits_limit
NI_CLASS4_UPPER_PROFITS_LIMIT: int = _Y.ni_class4_upper_profits_limit
NI_CLASS4_SMALL_PROFITS_THRESHOLD: int = _Y.ni_class4_small_profits_threshold
NI_CLASS4_MAIN_RATE: float = _Y.ni_class4_main_rate
NI_CLASS4_UPPER_RATE: float = _Y.ni_class4_upper_rate
NI_CLASS2_WEEKLY_RATE: float = _Y.ni_class2_weekly_rate  # voluntary only below SPT; not charged in take-home

# Employment Allowance (2026/27)
# Source: https://www.gov.uk/claim-employment-allowance
# Source: https://www.gov.uk/government/publications/employment-allowance-more-detailed-guidance
# Raised from £5,000 to £10,500 from April 2025; unchanged for 2026/27.
# Single-director companies (sole director as only employee) cannot claim:
# See https://www.gov.uk/government/publications/employment-allowance-more-detailed-guidance
# and https://www.gov.uk/hmrc-internal-manuals/national-insurance-manual/nim06545
EMPLOYMENT_ALLOWANCE: int = _Y.employment_allowance

# VAT — Flat Rate Scheme (FRS) (2026/27)
# Source: https://www.gov.uk/vat-flat-rate-scheme
# Source: https://www.gov.uk/vat-flat-rate-scheme/how-much-you-pay
# Source: https://www.gov.uk/guidance/flat-rate-scheme-for-small-businesses-vat-notice-733--2
# Standard VAT rate charged to clients is 20%. Under FRS the company pays
# HMRC a lower flat-rate % of its VAT-inclusive turnover (gross = net × 1.2)
# and keeps the difference as taxable trading income (see BIM31585).
# Limited cost trader rate is 16.5% since 1 April 2017 (VAT Notice 733 ¶4.4);
# other sector rates range 4%–14.5% for non-limited-cost businesses.
VAT_STANDARD_RATE: float = _Y.vat_standard_rate
VAT_FLAT_RATE_DEFAULT: float = _Y.vat_flat_rate_default  # limited cost trader (16.5%)

# PayStream salary-sacrifice administration charge (weekly, incl. 20% VAT)
# Source: PayStream "Salary Sacrifice — Contractor FAQs" (paystream-salary-sacrifice.pdf)
# £7.00 + 20% VAT = £8.40/week; charged only when sacrificing through PayStream.
PAYSTREAM_ADMIN_CHARGE_WEEKLY: float = _Y.paystream_admin_charge_weekly


# High Income Child Benefit Charge (HICBC) (2026/27)
# Source: https://www.gov.uk/child-benefit-tax-charge
# Clawback starts at £60,000 ANI, fully wipes out benefit at £80,000.
# Charge = 1% per £200 of ANI above £60k (i.e. linearly over £20k band).
HICBC_LOWER_THRESHOLD: int = _Y.hicbc_lower_threshold
HICBC_UPPER_THRESHOLD: int = _Y.hicbc_upper_threshold

# Payments on Account (Self Assessment — Sole Trader)
# Source: https://www.gov.uk/understand-self-assessment-bill/payments-on-account
# If your Self Assessment bill (Income Tax + Class 4 NI) exceeds £1,000 you
# must make two advance payments of 50% each towards next year's bill
# (31 Jan + 31 Jul). First-year cash outflow is therefore 200% of the bill.
PAYMENTS_ON_ACCOUNT_THRESHOLD: int = _Y.payments_on_account_threshold
PAYMENTS_ON_ACCOUNT_RATE: float = _Y.payments_on_account_rate

# Child Benefit rates (2026/27 weekly)
# Source: https://www.gov.uk/child-benefit-rates
CHILD_BENEFIT_FIRST_CHILD_WEEKLY: float = _Y.child_benefit_first_child_weekly
CHILD_BENEFIT_ADDITIONAL_CHILD_WEEKLY: float = _Y.child_benefit_additional_child_weekly
