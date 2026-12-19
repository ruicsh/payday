from datetime import date

from payday.bank_holidays import working_days_in_range
from payday.tax_years import TAX_YEAR_2026_27, TaxYear

MONTH_NAMES: dict[int, str] = {
    1: "Jan",
    2: "Feb",
    3: "Mar",
    4: "Apr",
    5: "May",
    6: "Jun",
    7: "Jul",
    8: "Aug",
    9: "Sep",
    10: "Oct",
    11: "Nov",
    12: "Dec",
}


def months_in_tax_year(start_month: int) -> int:
    """Number of complete earnings months remaining in the 2026/27 tax year.

    Counts months from *start_month* (1=Jan...12=Dec) through March.
    The tax year runs April 6 – April 5. The 12 earnings months are
    April through March.

    Args:
        start_month: Calendar month (1=Jan...12=Dec) to count from.

    Returns:
        Number of complete earnings months remaining in the tax year.

    Raises:
        ValueError: start_month is not in 1-12.
    """
    if not 1 <= start_month <= 12:
        raise ValueError(f"start_month must be 1-12, got {start_month}")

    # Position in the tax-year earnings calendar:
    #   Apr(1)  May(2)  Jun(3)  Jul(4)  Aug(5)  Sep(6)
    #   Oct(7)  Nov(8)  Dec(9)  Jan(10) Feb(11) Mar(12)
    position = start_month - 3 if start_month >= 4 else start_month + 9

    return 12 - position + 1


def pro_rate_days(annual_days: int, months: int) -> int:
    """Pro-rate *annual_days* across *months* in a 12-month tax year.

    Args:
        annual_days: Annual number of days to pro-rate.
        months: Number of months in the 12-month tax year.

    Returns:
        Pro-rated number of days, rounded.

    Raises:
        ValueError: months is not in 1-12.
    """
    if not 1 <= months <= 12:
        raise ValueError(f"months must be 1-12, got {months}")
    return round(annual_days * months / 12)


def pro_rate_contract(
    working_days: int,
    start_month: int | None,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> tuple[int, int, str | None]:
    """Compute contract months, effective days, and display label.

    When *start_month* is None, returns full-year values.

    Args:
        working_days: Full-year working days to pro-rate.
        start_month: Contract start month (1=Jan...12=Dec), or None for
            a full-year contract.
        tax_year: Tax year supplying calendar dates and holidays.

    Returns:
        Tuple of (tax_year_months, effective_days,
        contract_period_label_or_None).

    Raises:
        ValueError: start_month is not None and not in 1-12 (propagated
            from months_in_tax_year).
    """
    if start_month is None:
        return 12, working_days, None
    months = months_in_tax_year(start_month)
    return (
        months,
        pro_rate_days(working_days, months),
        contract_period_label(start_month, months, tax_year),
    )


def contract_period_label(
    start_month: int,
    months: int,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> str:
    """Return a human-readable contract period label.

    Args:
        start_month: Contract start month (1=Jan...12=Dec).
        months: Number of contract months.
        tax_year: Tax year supplying the calendar year for the label.

    Returns:
        Label like ``'Aug 2026–Apr 2027 (8 months)'``.
    """
    cal_year = tax_year.start_year if start_month >= 4 else tax_year.start_year + 1
    end_year = tax_year.start_year + 1
    suffix = "month" if months == 1 else "months"
    return f"{MONTH_NAMES[start_month]} {cal_year}–Apr {end_year} ({months} {suffix})"


TAX_YEAR_START: date = TAX_YEAR_2026_27.start
TAX_YEAR_END: date = TAX_YEAR_2026_27.end


def contract_start_date(start_month: int, tax_year: TaxYear = TAX_YEAR_2026_27) -> date:
    """Return the first calendar day of the contract month in the relevant year.

    Args:
        start_month: Contract start month (1=Jan...12=Dec).
        tax_year: Tax year supplying the calendar year.

    Returns:
        First calendar day of the contract month.
    """
    cal_year = tax_year.start_year if start_month >= 4 else tax_year.start_year + 1
    return date(cal_year, start_month, 1)


def working_days_in_full_tax_year(tax_year: TaxYear = TAX_YEAR_2026_27) -> int:
    """Return the number of working days in the full 2026/27 tax year.

    Args:
        tax_year: Tax year supplying dates and bank holidays.

    Returns:
        Working days from the tax year start through its end,
        excluding England & Wales bank holidays.
    """
    return working_days_in_range(tax_year.start, tax_year.end, set(tax_year.bank_holidays_england_wales))


def working_days_in_contract_period(start_month: int, tax_year: TaxYear = TAX_YEAR_2026_27) -> int:
    """Return working days from the contract start through the tax year end.

    The contract start is the first calendar day of *start_month* in the
    relevant tax-year calendar year, clamped to TAX_YEAR_START.

    Args:
        start_month: Contract start month (1=Jan...12=Dec).
        tax_year: Tax year supplying dates and bank holidays.

    Returns:
        Working days from the contract start through the tax year end,
        excluding England & Wales bank holidays.
    """
    start = max(contract_start_date(start_month, tax_year), tax_year.start)
    return working_days_in_range(start, tax_year.end, set(tax_year.bank_holidays_england_wales))
