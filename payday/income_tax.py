from payday.models import IncomeTaxResult
from payday.tax_years import TAX_YEAR_2026_27, TaxYear


def _normalise_region(region: str | None) -> str:
    """Normalise a tax region name to ``"scotland"`` or ``"rest_of_uk"``.

    Args:
        region: Region name; only ``"scotland"`` selects Scottish rates.

    Returns:
        ``"scotland"`` when *region* is ``"scotland"``, otherwise
        ``"rest_of_uk"``.
    """
    if region == "scotland":
        return "scotland"
    return "rest_of_uk"


def calc_adjusted_net_income(
    employment_income: float = 0,
    self_employment_income: int = 0,
    property_income: int = 0,
    savings_interest: int = 0,
    dividend_income: float = 0,
    pension_income: int = 0,
    other_taxable_income: int = 0,
    gross_pension_contributions: int = 0,
    trading_losses: int = 0,
    gift_aid_donations: int = 0,
    relief_at_source_pension: int = 0,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> int:
    """Compute adjusted net income (ANI) for personal allowance tapering.

    https://www.gov.uk/guidance/adjusted-net-income

    Per HMRC guidance:
      Step 1: Sum all taxable income - gross pension contributions - losses.
      Step 2: Subtract grossed-up Gift Aid donations (amount x 1.25).
      Step 3: Subtract grossed-up relief-at-source pension (amount x 1.25).

    Args:
        employment_income: Employment income. Defaults to 0.
        self_employment_income: Self-employment income. Defaults to 0.
        property_income: Property income. Defaults to 0.
        savings_interest: Savings interest income. Defaults to 0.
        dividend_income: Dividend income. Defaults to 0.
        pension_income: Pension income. Defaults to 0.
        other_taxable_income: Other taxable income. Defaults to 0.
        gross_pension_contributions: Gross pension contributions,
            subtracted in Step 1. Defaults to 0.
        trading_losses: Trading losses, subtracted in Step 1.
            Defaults to 0.
        gift_aid_donations: Gift Aid donations, grossed up by 1.25 and
            subtracted in Step 2. Defaults to 0.
        relief_at_source_pension: Relief-at-source pension contributions,
            grossed up by 1.25 and subtracted in Step 3. Defaults to 0.
        tax_year: Tax year whose rates apply. Defaults to 2026/27.

    Returns:
        Adjusted net income as an integer amount.

    Example:
        >>> calc_adjusted_net_income(employment_income=50000)
        50000
        >>> # Bill: income 115k (85k SE + 20k property + 10k interest), gross pension 10k
        >>> calc_adjusted_net_income(
        ...     self_employment_income=85000, property_income=20000,
        ...     savings_interest=10000, gross_pension_contributions=10000,
        ... )
        105000
        >>> # Clara: income 70k (65k emp + 5k interest), gross pension 4750, Gift Aid 1000
        >>> calc_adjusted_net_income(
        ...     employment_income=65000, savings_interest=5000,
        ...     gross_pension_contributions=4750, gift_aid_donations=1000,
        ... )
        64000
    """
    net_income = (
        employment_income
        + self_employment_income
        + property_income
        + savings_interest
        + dividend_income
        + pension_income
        + other_taxable_income
        - gross_pension_contributions
        - trading_losses
    )

    ani = net_income
    if gift_aid_donations:
        ani -= round(gift_aid_donations * 1.25)
    if relief_at_source_pension:
        ani -= round(relief_at_source_pension * 1.25)

    return round(ani)


def calc_personal_allowance(
    adjusted_net_income: float,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> tuple[int, bool]:
    """Return (personal_allowance, tapered_flag).

    Income Tax: https://www.gov.uk/income-tax-rates
    ANI: https://www.gov.uk/guidance/adjusted-net-income

    Standard allowance £12,570. Reduces by £1 per £2 over £100,000.
    Zero at £125,140 or above.

    Args:
        adjusted_net_income: Adjusted net income amount.
        tax_year: Tax year whose rates apply. Defaults to 2026/27.

    Returns:
        Tuple of (personal allowance, tapered flag).

    Example:
        >>> calc_personal_allowance(50000)
        (12570, False)
        >>> calc_personal_allowance(110000)
        (7570, True)
        >>> calc_personal_allowance(125140)
        (0, True)
    """
    if adjusted_net_income <= tax_year.pa_taper_threshold:
        return tax_year.personal_allowance, False

    reduction = int((adjusted_net_income - tax_year.pa_taper_threshold) * tax_year.pa_taper_rate)
    pa = max(0, tax_year.personal_allowance - reduction)
    return pa, True


def _tax_components(
    taxable: float,
    basic_band_width: int,
    higher_band_limit: int,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> tuple[float, float, float, int, int, int]:
    """Compute tax band breakdown for a taxable income amount.

    Args:
        taxable: Taxable income amount above the Personal Allowance.
        basic_band_width: Width of the basic-rate band.
        higher_band_limit: Taxable income at which the additional rate starts.

    Returns:
        Tuple of (basic band, higher band, additional band, basic tax,
        higher tax, additional tax).
    """
    basic = min(taxable, basic_band_width)
    higher = max(0, min(taxable, higher_band_limit) - basic_band_width)
    additional = max(0, taxable - higher_band_limit)
    basic_tax = round(basic * tax_year.basic_rate)
    higher_tax = round(higher * tax_year.higher_rate)
    additional_tax = round(additional * tax_year.additional_rate)
    return basic, higher, additional, basic_tax, higher_tax, additional_tax


def _tax_components_scotland(
    taxable: float,
    basic_rate_band_extension: int = 0,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> tuple[float, float, float, float, float, float]:
    """Scottish 6-band breakdown for a taxable income amount.

    Source: https://www.gov.uk/scottish-income-tax

    Bands (taxable income, i.e. income − PA):
      Starter 19%  : 0–3,967
      Basic 20%    : 3,968–16,956
      Intermediate : 16,957–31,092
      Higher 42%   : 31,093–62,430
      Advanced 45% : 62,431–125,140
      Top 48%      : >125,140

    Returns only band widths — the caller computes tax on the
    *difference* band (combined − existing) to avoid double rounding.

    Args:
        taxable: Taxable income amount above the Personal Allowance.
        basic_rate_band_extension: Gross relief-at-source pension.
            FA 2004 s192(4A): the Scottish basic rate limit and every
            higher Scottish rate limit increase by the gross
            contribution; the starter limit is not extended. Defaults
            to 0.

    Returns:
        Tuple of six band widths (starter, basic, intermediate, higher,
        advanced, top).
    """
    ext = basic_rate_band_extension
    # Scottish thresholds as taxable-income uppers (limit - PA; the
    # advanced limit is already a taxable-income limit).
    starter_upper = tax_year.scottish_starter_band_limit - tax_year.personal_allowance
    basic_upper = tax_year.scottish_basic_band_limit - tax_year.personal_allowance
    intermediate_upper = tax_year.scottish_intermediate_band_limit - tax_year.personal_allowance
    higher_upper = tax_year.scottish_higher_band_limit - tax_year.personal_allowance
    advanced_upper = tax_year.scottish_advanced_band_limit
    starter = min(taxable, starter_upper)
    basic = max(0, min(taxable, basic_upper + ext) - starter_upper)
    intermediate = max(
        0,
        min(taxable, intermediate_upper + ext) - (basic_upper + ext),
    )
    higher = max(
        0,
        min(taxable, higher_upper + ext) - (intermediate_upper + ext),
    )
    advanced = max(
        0,
        min(taxable, advanced_upper + ext) - (higher_upper + ext),
    )
    top = max(0, taxable - (advanced_upper + ext))
    return starter, basic, intermediate, higher, advanced, top


def _income_tax_scotland(
    total_taxable: float,
    existing_taxable: float,
    personal_allowance: int,
    taxable_income: float,
    region: str,
    basic_rate_band_extension: int,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> IncomeTaxResult:
    """Compute the IncomeTaxResult using Scottish rates.

    Each band is the difference between the combined (salary plus
    existing income) breakdown and the existing-income-only breakdown
    from ``_tax_components_scotland``; tax is charged on each
    difference band.

    Args:
        total_taxable: Taxable income for salary plus existing income.
        existing_taxable: Taxable income from existing income alone.
        personal_allowance: Personal Allowance amount.
        taxable_income: Income taxable after allowances, for display.
        region: Normalised region (``"scotland"``).
        basic_rate_band_extension: Gross relief-at-source pension
            amount extending the Scottish rate limits.

    Returns:
        IncomeTaxResult with the Scottish band fields populated and
        the rUK ``additional`` band 0.
    """
    sc, bc, ic, hc, ac, tc = _tax_components_scotland(total_taxable, basic_rate_band_extension, tax_year)
    se, be, ie, he, ae, te = _tax_components_scotland(existing_taxable, basic_rate_band_extension, tax_year)

    starter_band = sc - se
    basic_band = bc - be
    intermediate_band = ic - ie
    higher_band = hc - he
    advanced_band = ac - ae
    top_band = tc - te

    starter_tax = round(starter_band * tax_year.scottish_starter_rate)
    basic_tax = round(basic_band * tax_year.scottish_basic_rate)
    intermediate_tax = round(intermediate_band * tax_year.scottish_intermediate_rate)
    higher_tax = round(higher_band * tax_year.scottish_higher_rate)
    advanced_tax = round(advanced_band * tax_year.scottish_advanced_rate)
    top_tax = round(top_band * tax_year.scottish_top_rate)

    total_tax = starter_tax + basic_tax + intermediate_tax + higher_tax + advanced_tax + top_tax
    # For rUK fields, basic/higher map to Scottish basic (20%) / higher (42%);
    # additional is unused for Scotland.
    additional_band = 0
    additional_tax = 0

    return IncomeTaxResult(
        personal_allowance=personal_allowance,
        tapered=(personal_allowance < tax_year.personal_allowance),
        taxable_income=round(taxable_income),
        basic_band=round(basic_band),
        basic_tax=basic_tax,
        higher_band=round(higher_band),
        higher_tax=higher_tax,
        additional_band=round(additional_band),
        additional_tax=additional_tax,
        total_tax=total_tax,
        region=region,
        starter_band=round(starter_band),
        starter_tax=starter_tax,
        intermediate_band=round(intermediate_band),
        intermediate_tax=intermediate_tax,
        advanced_band=round(advanced_band),
        advanced_tax=advanced_tax,
        top_band=round(top_band),
        top_tax=top_tax,
    )


def _income_tax_ruk(
    total_taxable: float,
    existing_taxable: float,
    personal_allowance: int,
    taxable_income: float,
    region: str,
    basic_rate_band_extension: int,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> IncomeTaxResult:
    """Compute the IncomeTaxResult using rest-of-UK rates.

    Each band is the difference between the combined (salary plus
    existing income) breakdown and the existing-income-only breakdown
    from ``_tax_components``; tax is charged on each difference band.

    Args:
        total_taxable: Taxable income for salary plus existing income.
        existing_taxable: Taxable income from existing income alone.
        personal_allowance: Personal Allowance amount.
        taxable_income: Income taxable after allowances, for display.
        region: Normalised region (``"rest_of_uk"``).
        basic_rate_band_extension: Gross relief-at-source pension
            amount extending the basic-rate band width and the higher
            rate limit.

    Returns:
        IncomeTaxResult with the Scottish band fields 0.
    """
    basic_band_width = (
        tax_year.basic_rate_band_limit - tax_year.personal_allowance + basic_rate_band_extension
    )  # 37,700 + extension
    # Higher rate limit also increases by the extension (FA 2004 s192(4)).
    higher_band_limit = tax_year.higher_rate_band_limit + basic_rate_band_extension

    bc, hc, ac, *_ = _tax_components(total_taxable, basic_band_width, higher_band_limit, tax_year)
    be, he, ae, *_ = _tax_components(existing_taxable, basic_band_width, higher_band_limit, tax_year)

    basic_band = bc - be
    higher_band = hc - he
    additional_band = ac - ae
    basic_tax = round(basic_band * tax_year.basic_rate)
    higher_tax = round(higher_band * tax_year.higher_rate)
    additional_tax = round(additional_band * tax_year.additional_rate)

    total_tax = basic_tax + higher_tax + additional_tax

    # Scotland-specific fields stay 0 for rUK.
    starter_band = 0
    starter_tax = 0
    intermediate_band = 0
    intermediate_tax = 0
    advanced_band = 0
    advanced_tax = 0
    top_band = 0
    top_tax = 0

    return IncomeTaxResult(
        personal_allowance=personal_allowance,
        tapered=(personal_allowance < tax_year.personal_allowance),
        taxable_income=round(taxable_income),
        basic_band=round(basic_band),
        basic_tax=basic_tax,
        higher_band=round(higher_band),
        higher_tax=higher_tax,
        additional_band=round(additional_band),
        additional_tax=additional_tax,
        total_tax=total_tax,
        region=region,
        starter_band=starter_band,
        starter_tax=starter_tax,
        intermediate_band=intermediate_band,
        intermediate_tax=intermediate_tax,
        advanced_band=advanced_band,
        advanced_tax=advanced_tax,
        top_band=top_band,
        top_tax=top_tax,
    )


def calc_income_tax(
    salary: float,
    personal_allowance: int,
    existing_income: float = 0,
    region: str | None = None,
    basic_rate_band_extension: int = 0,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> IncomeTaxResult:
    """Compute full IncomeTaxResult for a given salary and PA.

    Income Tax: https://www.gov.uk/income-tax-rates
    Scottish Income Tax: https://www.gov.uk/scottish-income-tax

    rUK Bands (2026/27):
      - 0%: £0 to personal_allowance
      - 20%: personal_allowance+1 to £50,270
      - 40%: £50,271 to £125,140
      - 45%: above £125,140

    Scotland Bands (2026/27, non-savings non-dividend income):
      - 0%:        up to £12,570
      - 19% Starter:       £12,571–£16,537
      - 20% Basic:         £16,538–£29,526
      - 21% Intermediate:  £29,527–£43,662
      - 42% Higher:        £43,663–£75,000
      - 45% Advanced:      £75,001–£125,140
      - 48% Top:           over £125,140

    Args:
        salary: Salary amount to compute Income Tax on.
        personal_allowance: Personal Allowance amount.
        existing_income: Income already earned in this tax year. It
            reduces the remaining Personal Allowance and rate bands
            available for *salary*. Defaults to 0.
        region: ``"scotland"`` for Scottish rates, anything else (or
            None) for rest-of-UK (England/Wales/NI). Aliases
            ``england``/``wales``/``northern_ireland`` normalise to
            rest_of_uk. Defaults to None.
        basic_rate_band_extension: Gross relief-at-source pension
            amount (``0`` for net-pay / no relief-at-source). FA 2004
            s192(4) (rUK) and s192(4A) (Scotland): the basic rate limit
            and every higher rate limit increase by the gross
            contribution (starter limit unchanged in Scotland).
            Defaults to 0.
        tax_year: Tax year whose rates apply. Defaults to 2026/27.

    Returns:
        IncomeTaxResult with the Personal Allowance, tapered flag,
        taxable income, band amounts, band taxes, total tax, and
        region-specific fields.

    Example:
        >>> res = calc_income_tax(50000, 12570)
        >>> res.total_tax
        7486
    """
    region = _normalise_region(region)

    total_taxable = max(0, salary + existing_income - personal_allowance)
    existing_taxable = max(0, existing_income - personal_allowance)

    # Remaining PA for display
    remaining_pa = max(0, personal_allowance - existing_income)
    taxable_income = max(0, salary - remaining_pa)

    if region == "scotland":
        return _income_tax_scotland(
            total_taxable,
            existing_taxable,
            personal_allowance,
            taxable_income,
            region,
            basic_rate_band_extension,
            tax_year,
        )
    return _income_tax_ruk(
        total_taxable,
        existing_taxable,
        personal_allowance,
        taxable_income,
        region,
        basic_rate_band_extension,
        tax_year,
    )
