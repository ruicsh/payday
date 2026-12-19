from payday.models import AnySalaryBreakdown


def format_gbp(amount: float) -> str:
    """Format pounds with commas and optional negative sign.

    Args:
        amount: Amount in pounds to format. Fractional pounds are
            rounded to the nearest pound.

    Returns:
        The amount formatted with a ``£`` sign and thousands
        separators, prefixed with ``-`` when negative.

    Example:
        >>> format_gbp(50000)
        '£50,000'
        >>> format_gbp(-3421)
        '-£3,421'
        >>> format_gbp(30000.51)
        '£30,001'
    """
    if amount < 0:
        return f"-£{-amount:,.0f}"
    return f"£{amount:,.0f}"


def _day_rate_context(breakdown: AnySalaryBreakdown) -> str:
    """Build day-rate suffix for modes with day rates.

    Args:
        breakdown: Breakdown whose recorded inputs supply the day
            rate, working days, and contract period.

    Returns:
        A suffix naming the day rate and day count, with the contract
        period when recorded, or an empty string when no day rate or
        day count is recorded.
    """
    day_rate = breakdown.inputs.get("day_rate")
    days = breakdown.inputs.get("effective_working_days") or breakdown.inputs.get("working_days")
    period = breakdown.inputs.get("contract_period")
    if day_rate and days:
        suffix = f", {period}" if period else ""
        return f"  ({format_gbp(day_rate)}/day × {days} days{suffix})"
    return ""


def _mode_title(breakdown: AnySalaryBreakdown) -> str:
    """Return a human-readable title for the mode.

    Args:
        breakdown: Breakdown whose mode and recorded inputs supply
            the title text and any Scotland, contract-period, or
            existing-income suffixes.

    Returns:
        The mode title for the breakdown's tax year, with ``[Scotland]``,
        the contract period, and existing income appended when recorded.
    """
    label = breakdown.tax_year.label
    titles = {
        "PAYE": f"PAYE Salary Breakdown — {label}",
        "Inside IR35": f"Inside IR35 (Umbrella) — {label}",
        "Outside IR35": f"Outside IR35 (Ltd Co) — {label}",
        "Sole Trader": f"Sole Trader (Self-Employed) — {label}",
    }
    title = titles.get(breakdown.mode, f"{breakdown.mode} — {label}")
    if breakdown.inputs.get("region") == "scotland":
        title += "  [Scotland]"
    period = breakdown.inputs.get("contract_period")
    if period:
        title += f"  ({period})"
    existing = breakdown.inputs.get("existing_income")
    if existing:
        title += f"  [existing: {format_gbp(existing)}]"
    return title


def format_breakdown(breakdown: AnySalaryBreakdown) -> str:
    """Format a SalaryBreakdown into a terminal-friendly waterfall table.

    Each step is rendered as an indented label with its amount
    right-aligned, subtotals preceded by a separator, day-rate context
    on assignment/revenue lines for day-rate modes, and a
    salary/dividend/retained-profit breakdown on the Outside IR35
    Take-Home line when those inputs are recorded.

    Args:
        breakdown: Breakdown to format, including its steps and the
            recorded inputs used for the title and line annotations.

    Returns:
        The breakdown rendered as newline-joined table lines.
    """
    lines: list[str] = []
    width = 46
    col_gap = 2  # Min space between label end and amount start

    # ── Header ──
    lines.append("═" * width)
    lines.append(f"  {_mode_title(breakdown)}")
    lines.append("═" * width)

    for step in breakdown.steps:
        # If a subtotal, draw separator before it
        if step.is_subtotal:
            lines.append("  " + "─" * (width - 4))

        label = "  " * (step.indent + 1) + step.label + ":"
        amount = format_gbp(step.amount)

        # Day rate context for assignment/revenue lines
        day_ctx = ""
        if step.label in (
            "Assignment Rate",
            "Company Revenue",
            "Turnover",
        ) and breakdown.mode in (
            "Inside IR35",
            "Outside IR35",
            "Sole Trader",
        ):
            day_ctx = _day_rate_context(breakdown)

        # Outside IR35 Take-Home gets salary/dividend breakdown
        extra = ""
        if step.label == "Take-Home" and breakdown.mode == "Outside IR35":
            salary = breakdown.inputs.get("salary", breakdown.tax_year.personal_allowance)
            net_divs = breakdown.inputs.get("net_dividends")
            if net_divs is None:
                net_divs = breakdown.annual_take_home - salary
            extra = f"    (Salary: {format_gbp(salary)}  |  Dividends: {format_gbp(net_divs)})"
            retained = breakdown.inputs.get("retained_profit")
            if retained:
                extra += f"  |  Retained: {format_gbp(retained)}"

        # Calculate padding to right-align the amount
        content = amount + day_ctx
        padding = max(col_gap, width - len(label) - len(content))

        if extra:
            lines.append(f"{label}{' ' * (padding)}{content}")
            lines.append(extra)
        else:
            lines.append(f"{label}{' ' * (padding)}{content}")

    lines.append("═" * width)
    return "\n".join(lines)
