from payday.models import CorporationTaxResult
from payday.tax_years import TAX_YEAR_2026_27, TaxYear


def calc_corporation_tax(profit: int, tax_year: TaxYear = TAX_YEAR_2026_27) -> CorporationTaxResult:
    """Corporation Tax with Marginal Relief (financial year 2026).

    Corporation Tax: https://www.gov.uk/corporation-tax-rates
    Legislation: Finance Act 2021, Schedule 1 (inserting CTA10/Part 3A)
    HMRC Manual: CTM03925 (Marginal Relief formula)

    The calculation follows CTA10/S18B formula: (F x (U - A)) x (N / A)
    where F is the relief fraction (3/200), U is the upper limit
    (£250,000), A is augmented profits, and N is taxable total profits.

    Note: This implementation assumes N = A (no exempt distributions).
    The formula then simplifies to: (Profit x 25%) - (3/200 x (250,000 -
    Profit)).

    - 19% if profit ≤ £50,000 (Small Profits Rate)
    - 25% - relief if £50,000 < profit ≤ £250,000 (Marginal Relief)
    - 25% if profit > £250,000 (Main Rate)

    Args:
        profit: Taxable profit amount.
        tax_year: Tax year whose rates apply. Defaults to 2026/27.

    Returns:
        CorporationTaxResult with the profit, tax at the full rate,
        marginal relief, and total Corporation Tax.

    Example:
        >>> res = calc_corporation_tax(100000)
        >>> res.total_ct
        22750
    """
    if profit <= 0:
        return CorporationTaxResult(0, 0, 0, 0)

    if profit <= tax_year.ct_lower_limit:
        total_ct = round(profit * tax_year.ct_small_profits_rate)
        return CorporationTaxResult(profit, total_ct, 0, total_ct)

    full_rate_tax = round(profit * tax_year.ct_main_rate)

    if profit <= tax_year.ct_upper_limit:
        marginal_relief = round((tax_year.ct_upper_limit - profit) * tax_year.ct_marginal_relief_fraction)
        total_ct = full_rate_tax - marginal_relief
        return CorporationTaxResult(profit, full_rate_tax, marginal_relief, total_ct)

    return CorporationTaxResult(profit, full_rate_tax, 0, full_rate_tax)
