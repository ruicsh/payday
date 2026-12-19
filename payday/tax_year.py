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


def parse_start_date(value: str) -> date:
    """Parse an ISO ``YYYY-MM-DD`` contract start date.

    Args:
        value: Date string in ``YYYY-MM-DD`` form (zero-padded).

    Returns:
        The parsed date.

    Raises:
        ValueError: If ``value`` is not a valid zero-padded
            ``YYYY-MM-DD`` date.
    """
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise ValueError(f"start_date must be YYYY-MM-DD, got '{value}'") from None
    if parsed.isoformat() != value:
        raise ValueError(f"start_date must be YYYY-MM-DD, got '{value}'")
    return parsed


def validate_start_date(start_date: date, tax_year: TaxYear = TAX_YEAR_2026_27) -> date:
    """Validate that a contract start date falls within a tax year.

    Args:
        start_date: Contract start date to check.
        tax_year: Tax year the date must fall within.

    Returns:
        The validated start date, unchanged.

    Raises:
        ValueError: If ``start_date`` is before the tax year start or
            after the tax year end.
    """
    if not tax_year.start <= start_date <= tax_year.end:
        raise ValueError(
            f"start_date must be within tax year {tax_year.label} "
            f"({tax_year.start.isoformat()} to {tax_year.end.isoformat()}), got {start_date.isoformat()}"
        )
    return start_date


def months_in_tax_year_from(start_date: date) -> int:
    """Number of calendar months touched from *start_date* through March.

    A mid-month start counts its starting month (a payroll month is
    still touched). The tax year runs April 6 – April 5; the 12
    earnings months are April through March.

    Args:
        start_date: Contract start date.

    Returns:
        Number of calendar months from the start month through March.
    """
    start_month = start_date.month
    # Position in the tax-year earnings calendar:
    #   Apr(1)  May(2)  Jun(3)  Jul(4)  Aug(5)  Sep(6)
    #   Oct(7)  Nov(8)  Dec(9)  Jan(10) Feb(11) Mar(12)
    position = start_month - 3 if start_month >= 4 else start_month + 9

    return 12 - position + 1


def pro_rate_contract(
    working_days: int,
    start_date: date | None,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> tuple[int, int, str | None]:
    """Compute contract months, effective days, and display label.

    Effective days scale *working_days* (the full-tax-year net count)
    by the exact fraction of working days (Mon–Fri minus bank
    holidays) falling on/after *start_date*: days off already baked
    into *working_days* scale proportionally with the period.

    Args:
        working_days: Full-tax-year working days to pro-rate.
        start_date: Contract start date, or None for a full-year
            contract.
        tax_year: Tax year supplying calendar dates and holidays.

    Returns:
        Tuple of (tax_year_months_touched, effective_days,
        contract_period_label_or_None).

    Raises:
        ValueError: If *start_date* falls outside *tax_year*.
    """
    if start_date is None:
        return 12, working_days, None
    validate_start_date(start_date, tax_year)
    months = months_in_tax_year_from(start_date)
    full_available = working_days_in_full_tax_year(tax_year)
    period_available = working_days_in_contract_period(start_date, tax_year)
    effective_days = round(working_days * period_available / full_available)
    return months, effective_days, contract_period_label(start_date, tax_year)


def contract_period_label(
    start_date: date,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> str:
    """Return a human-readable contract period label.

    Args:
        start_date: Contract start date.
        tax_year: Tax year supplying the period end.

    Returns:
        Label like ``'17 Aug 2026–5 Apr 2027 (8 months)'``.
    """
    months = months_in_tax_year_from(start_date)
    suffix = "month" if months == 1 else "months"
    end = tax_year.end
    return f"{start_date.day} {MONTH_NAMES[start_date.month]} {start_date.year}–{end.day} {MONTH_NAMES[end.month]} {end.year} ({months} {suffix})"


TAX_YEAR_START: date = TAX_YEAR_2026_27.start
TAX_YEAR_END: date = TAX_YEAR_2026_27.end


def working_days_in_full_tax_year(tax_year: TaxYear = TAX_YEAR_2026_27) -> int:
    """Return the number of working days in the full 2026/27 tax year.

    Args:
        tax_year: Tax year supplying dates and bank holidays.

    Returns:
        Working days from the tax year start through its end,
        excluding England & Wales bank holidays.
    """
    return working_days_in_range(tax_year.start, tax_year.end, set(tax_year.bank_holidays_england_wales))


def working_days_in_contract_period(start_date: date, tax_year: TaxYear = TAX_YEAR_2026_27) -> int:
    """Return working days from the contract start through the tax year end.

    Args:
        start_date: Contract start date; must fall within *tax_year*.
        tax_year: Tax year supplying dates and bank holidays.

    Returns:
        Working days from *start_date* through the tax year end,
        excluding England & Wales bank holidays.

    Raises:
        ValueError: If *start_date* falls outside *tax_year*.
    """
    validate_start_date(start_date, tax_year)
    return working_days_in_range(start_date, tax_year.end, set(tax_year.bank_holidays_england_wales))
