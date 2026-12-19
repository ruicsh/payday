from typing import TypedDict

from payday.income_tax import calc_adjusted_net_income, calc_personal_allowance
from payday.models import DividendTaxResult
from payday.tax_years import TAX_YEAR_2026_27, TaxYear


class _DividendBands(TypedDict):
    """Dividend band and tax breakdown for one dividend computation.

    Attributes:
        dividend_allowance: Amount of dividends covered by the dividend
            allowance.
        taxable_dividends: Dividends remaining after Personal Allowance
            and the dividend allowance.
        basic_band: Amount of taxable dividends in the basic-rate band.
        basic_tax: Tax on the basic-band amount.
        higher_band: Amount of taxable dividends in the higher-rate band.
        higher_tax: Tax on the higher-band amount.
        additional_band: Amount of taxable dividends in the
            additional-rate band.
        additional_tax: Tax on the additional-band amount.
        total_tax: Total dividend tax across all bands.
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


def _compute_dividend_tax_bands(
    dividends: int,
    total_employment: float,
    ani: int,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> _DividendBands:
    """Core dividend tax computation for a given dividend amount.

    Returns a dict with all band and tax values plus allowance breakdown.

    Args:
        dividends: Dividend amount to compute tax on.
        total_employment: Total employment income, used to consume the
            Personal Allowance and rate bands before dividends.
        ani: Adjusted net income, used for the Personal Allowance taper.

    Returns:
        _DividendBands dict with dividend allowance, taxable dividends,
        band amounts, band taxes, and total tax.
    """
    pa, _ = calc_personal_allowance(ani, tax_year)

    # Taxable income band widths (after allowances, independent of PA):
    # Basic: £0-£37,700; Higher: £37,701-£125,140 (87,440 wide); Additional above.
    basic_band_width = tax_year.taxable_basic_band_limit
    higher_band_width = tax_year.taxable_higher_band_limit - tax_year.taxable_basic_band_limit

    taxable_employment = max(0, total_employment - pa)
    # Unused PA offsets dividends (employment income is set against the
    # PA first, dividends last): https://www.gov.uk/tax-on-dividends
    remaining_pa = max(0, pa - total_employment)
    dividends_after_pa = max(0, dividends - remaining_pa)

    dividend_allowance = min(dividends_after_pa, tax_year.dividend_allowance)
    remaining_dividends = max(0, dividends_after_pa - dividend_allowance)

    basic_consumed_by_employment = min(taxable_employment, basic_band_width)
    basic_band_remaining = basic_band_width - basic_consumed_by_employment

    allowance_in_basic = min(dividend_allowance, basic_band_remaining)
    basic_for_taxable_dividends = basic_band_remaining - allowance_in_basic

    div_basic_band = min(remaining_dividends, basic_for_taxable_dividends)
    div_basic_tax = round(div_basic_band * tax_year.dividend_basic_rate)

    remaining_after_basic = max(0, remaining_dividends - div_basic_band)

    higher_consumed_by_employment = max(
        0,
        min(taxable_employment, basic_band_width + higher_band_width) - basic_band_width,
    )
    # Any allowance not used in the basic band sits in the higher band
    # and consumes higher-band space.
    allowance_in_higher = dividend_allowance - allowance_in_basic
    higher_band_remaining = max(0, higher_band_width - higher_consumed_by_employment - allowance_in_higher)

    div_higher_band = min(remaining_after_basic, higher_band_remaining)
    div_higher_tax = round(div_higher_band * tax_year.dividend_higher_rate)

    div_additional_band = max(0, remaining_after_basic - div_higher_band)
    div_additional_tax = round(div_additional_band * tax_year.dividend_additional_rate)

    total_tax = div_basic_tax + div_higher_tax + div_additional_tax

    bands: _DividendBands = {
        "dividend_allowance": dividend_allowance,
        "taxable_dividends": remaining_dividends,
        "basic_band": div_basic_band,
        "basic_tax": div_basic_tax,
        "higher_band": div_higher_band,
        "higher_tax": div_higher_tax,
        "additional_band": div_additional_band,
        "additional_tax": div_additional_tax,
        "total_tax": total_tax,
    }
    return bands


def calc_dividend_tax(
    dividends: int,
    salary: int,
    existing_income: float = 0,
    existing_dividends: float = 0,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> DividendTaxResult:
    """Tax on dividends, stacked on top of salary (and optional existing income).

    Dividend Tax: https://www.gov.uk/tax-on-dividends
    Income Tax: https://www.gov.uk/income-tax-rates (band limits used for
    stacking)

    - £500 dividend allowance at 0% (separate from Personal Allowance)
    - Basic rate: 10.75% (taxable income £0–£37,700)
    - Higher rate: 35.75% (taxable income £37,701–£125,140)
    - Additional rate: 39.35% (taxable income above £125,140)
    - Personal Allowance consumed by salary + existing_income first.
    - Adjusted net income = salary + existing_income + dividends +
      existing_dividends determines PA taper.

    Args:
        dividends: Dividend amount being distributed now.
        salary: Salary amount that dividend tax is stacked on top of.
        existing_income: Income already earned in the current tax year
            (e.g. from a previous contract). It consumes Personal
            Allowance and rate bands before *salary* and dividends are
            considered. Defaults to 0.
        existing_dividends: Dividends already received in this tax year.
            They consume the £500 dividend allowance and rate band space
            before the *dividends* being distributed now. Defaults to 0.
        tax_year: Tax year whose rates apply. Defaults to 2026/27.

    Returns:
        DividendTaxResult with the dividend allowance, taxable dividends,
        band amounts, band taxes, and total tax attributable to
        *dividends*.

    Example:
        >>> res = calc_dividend_tax(40000, 12570)
        >>> res.total_tax
        4821
    """
    total_employment = salary + existing_income
    total_dividends = dividends + existing_dividends

    ani = calc_adjusted_net_income(
        employment_income=total_employment,
        dividend_income=total_dividends,
        tax_year=tax_year,
    )

    # Compute on combined (existing + new) and on existing alone, then diff
    combined = _compute_dividend_tax_bands(round(dividends + existing_dividends), total_employment, ani, tax_year)

    if existing_dividends:
        existing = _compute_dividend_tax_bands(round(existing_dividends), total_employment, ani, tax_year)
        result: _DividendBands = {
            "dividend_allowance": combined["dividend_allowance"] - existing["dividend_allowance"],
            "taxable_dividends": combined["taxable_dividends"] - existing["taxable_dividends"],
            "basic_band": combined["basic_band"] - existing["basic_band"],
            "basic_tax": combined["basic_tax"] - existing["basic_tax"],
            "higher_band": combined["higher_band"] - existing["higher_band"],
            "higher_tax": combined["higher_tax"] - existing["higher_tax"],
            "additional_band": combined["additional_band"] - existing["additional_band"],
            "additional_tax": combined["additional_tax"] - existing["additional_tax"],
            "total_tax": combined["total_tax"] - existing["total_tax"],
        }
    else:
        result = combined

    return DividendTaxResult(
        dividend_allowance=result["dividend_allowance"],
        taxable_dividends=result["taxable_dividends"],
        basic_band=result["basic_band"],
        basic_tax=result["basic_tax"],
        higher_band=result["higher_band"],
        higher_tax=result["higher_tax"],
        additional_band=result["additional_band"],
        additional_tax=result["additional_tax"],
        total_tax=result["total_tax"],
    )
