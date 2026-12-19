from payday.models import Class4NIResult, EmployeeNIResult, EmployerNIResult, NICategory
from payday.tax_years import TAX_YEAR_2026_27, TaxYear, ni_category_params


def _ni_category_params(category: NICategory, tax_year: TaxYear = TAX_YEAR_2026_27) -> dict[str, float]:
    """Return NI category parameters for a category letter.

    Args:
        category: NI category letter, matched case-insensitively.
        tax_year: Tax year whose rates apply. Defaults to 2026/27.

    Returns:
        Parameter dict for the category.

    Raises:
        ValueError: Category is not a known NI category.
    """
    categories = ni_category_params(tax_year)
    key = category.upper()
    if key not in categories:
        raise ValueError(f"Unknown NI category '{category}'. Expected one of {', '.join(sorted(categories))}")
    return categories[key]


def calc_employee_ni(
    salary: int,
    category: NICategory = "A",
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> EmployeeNIResult:
    """Employee Class 1 NI (2026/27).

    Employee NI:
        https://www.gov.uk/government/publications/rates-and-allowances-national-insurance-contributions
    Category letters: https://www.gov.uk/national-insurance-rates-letters

    Category A (standard): 0% to PT, 8% PT-UEL, 2% above UEL
    Category B (married women/widows): 1.85% PT-UEL, 2% above
    Category C (over State Pension age): 0% (no employee NI)
    Category Z (under-21 deferment): 2% above PT

    Args:
        salary: Salary amount.
        category: NI category letter. Defaults to ``"A"``.
        tax_year: Tax year whose rates apply. Defaults to 2026/27.

    Returns:
        EmployeeNIResult with amounts below the Primary Threshold, in
        the main and upper bands, and the corresponding NI and total NI.

    Raises:
        ValueError: Category is not a known NI category (propagated
            from _ni_category_params).

    Example:
        >>> calc_employee_ni(50000).total_ni
        2994
        >>> calc_employee_ni(50000, "B").total_ni
        692
        >>> calc_employee_ni(50000, "C").total_ni
        0
    """
    params = _ni_category_params(category, tax_year)
    main_rate = float(params["employee_main_rate"])
    upper_rate = float(params["employee_upper_rate"])

    below_pt = min(salary, tax_year.ni_primary_threshold)

    main_band = max(0, min(salary, tax_year.ni_upper_earnings_limit) - tax_year.ni_primary_threshold)
    main_ni = round(main_band * main_rate)

    upper_band = max(0, salary - tax_year.ni_upper_earnings_limit)
    upper_ni = round(upper_band * upper_rate)

    total_ni = main_ni + upper_ni

    # Zero-rate categories (e.g. C — over State Pension age) owe no employee
    # NI: all earnings sit below the chargeable threshold (below_pt = salary)
    # and every chargeable band is zero.
    if main_rate == 0.0 and upper_rate == 0.0:
        below_pt = salary
        main_band = 0
        main_ni = 0
        upper_band = 0
        upper_ni = 0
        total_ni = 0

    return EmployeeNIResult(
        below_pt=below_pt,
        main_band=main_band,
        main_ni=main_ni,
        upper_band=upper_band,
        upper_ni=upper_ni,
        total_ni=total_ni,
    )


def calc_employer_ni(gross_salary: int, tax_year: TaxYear = TAX_YEAR_2026_27) -> EmployerNIResult:
    """Employer NI on gross salary (2026/27).

    Employer NI:
        https://www.gov.uk/guidance/rates-and-thresholds-for-employers-2026-to-2027

    - 0% on earnings up to £5,000
    - 15% on earnings above £5,000

    Args:
        gross_salary: Gross salary amount.
        tax_year: Tax year whose rates apply. Defaults to 2026/27.

    Returns:
        EmployerNIResult with amounts below and above the Secondary
        Threshold, and total employer NI.

    Example:
        >>> calc_employer_ni(50000).total_er_ni
        6750
    """
    below_st = min(gross_salary, tax_year.ni_secondary_threshold)
    above_st = max(0, gross_salary - tax_year.ni_secondary_threshold)
    total_er_ni = round(above_st * tax_year.ni_employer_rate)

    return EmployerNIResult(below_st=below_st, above_st=above_st, total_er_ni=total_er_ni)


def calc_class4_ni(
    profit: float,
    existing_self_employment: float = 0,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> Class4NIResult:
    """Self-employed Class 4 National Insurance (2026/27).

    Self-employed NI rates:
        https://www.gov.uk/self-employed-national-insurance-rates
    Rates and allowances:
        https://www.gov.uk/government/publications/rates-and-allowances-national-insurance-contributions

    - 0% on profits up to £12,570 (Lower Profits Limit)
    - 6% on £12,571 to £50,270
    - 2% on profits above £50,270

    Class 2 is treated as paid above the Small Profits Threshold
    (£7,105) since 6 Apr 2024 — no compulsory charge — so only Class 4
    is included in take-home. Voluntary Class 2 (£3.65/week) below the
    threshold is not modelled.

    Args:
        profit: Self-employment profit amount.
        existing_self_employment: Self-employment profit already earned
            this tax year. It consumes the remaining Class 4 bands — the
            returned result is only the NI attributable to *profit*.
            Defaults to 0.
        tax_year: Tax year whose rates apply. Defaults to 2026/27.

    Returns:
        Class4NIResult with amounts below the Lower Profits Limit, in
        the main and upper bands, and the corresponding NI and total NI
        attributable to *profit*.

    Example:
        >>> calc_class4_ni(30000).total_ni
        1046
        >>> calc_class4_ni(75000).total_ni
        2757
        >>> calc_class4_ni(10000).total_ni
        0
    """
    total = profit + existing_self_employment
    existing = existing_self_employment

    def _main_band(amount: float) -> float:
        """Class 4 main-band width of *amount* between the profit limits."""
        return max(
            0.0,
            min(amount, tax_year.ni_class4_upper_profits_limit) - tax_year.ni_class4_lower_profits_limit,
        )

    def _upper_band(amount: float) -> float:
        """Class 4 upper-band width of *amount* above the upper profits limit."""
        return max(0.0, amount - tax_year.ni_class4_upper_profits_limit)

    total_main = _main_band(total)
    existing_main = _main_band(existing)
    main_band = total_main - existing_main
    main_ni = round(main_band * tax_year.ni_class4_main_rate)

    total_upper = _upper_band(total)
    existing_upper = _upper_band(existing)
    upper_band = total_upper - existing_upper
    upper_ni = round(upper_band * tax_year.ni_class4_upper_rate)

    below_lpl = min(round(total), tax_year.ni_class4_lower_profits_limit) - min(
        round(existing), tax_year.ni_class4_lower_profits_limit
    )
    # Clamp below_lpl to profit when profit is small
    if profit <= tax_year.ni_class4_lower_profits_limit:
        below_lpl = (
            round(min(profit, tax_year.ni_class4_lower_profits_limit - existing))
            if existing < tax_year.ni_class4_lower_profits_limit
            else 0
        )
        below_lpl = max(0, below_lpl)

    total_ni = main_ni + upper_ni

    return Class4NIResult(
        below_lpl=round(below_lpl),
        main_band=round(main_band),
        main_ni=main_ni,
        upper_band=round(upper_band),
        upper_ni=upper_ni,
        total_ni=total_ni,
    )
