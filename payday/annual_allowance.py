from collections.abc import Callable

from payday.models import AnnualAllowanceResult
from payday.tax_years import TAX_YEAR_2026_27, TaxYear


def calc_annual_allowance(
    threshold_income: float,
    adjusted_income: float,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> AnnualAllowanceResult:
    """Calculate the tapered Annual Allowance for 2026/27.

    Annual Allowance:
        https://www.gov.uk/tax-on-your-private-pension/annual-allowance
    Tapered Annual Allowance:
        https://www.gov.uk/guidance/pension-schemes-work-out-your-tapered-annual-allowance

    Rules (2026/27):

    - Standard allowance is £60,000.
    - Taper only applies when threshold income > £200,000 AND adjusted
      income > £260,000.
    - Reduction is £1 for every £2 of adjusted income over £260,000.
    - Floored at £10,000.

    Args:
        threshold_income: Threshold income amount.
        adjusted_income: Adjusted income amount.
        tax_year: Tax year whose rates apply. Defaults to 2026/27.

    Returns:
        AnnualAllowanceResult with the standard and (possibly tapered)
        annual allowance, and whether the allowance was tapered.

    Example:
        >>> calc_annual_allowance(150_000, 150_000).annual_allowance
        60000
        >>> calc_annual_allowance(150_000, 300_000).annual_allowance
        60000
        >>> calc_annual_allowance(210_000, 260_000).annual_allowance
        60000
        >>> calc_annual_allowance(210_000, 270_000).annual_allowance
        55000
        >>> calc_annual_allowance(300_000, 360_000).annual_allowance
        10000
        >>> calc_annual_allowance(360_000, 400_000).annual_allowance
        10000
    """
    threshold_income = round(threshold_income)
    adjusted_income = round(adjusted_income)

    if threshold_income <= tax_year.aa_taper_threshold_income or adjusted_income <= tax_year.aa_taper_adjusted_income:
        return AnnualAllowanceResult(
            threshold_income=threshold_income,
            adjusted_income=adjusted_income,
            standard_allowance=tax_year.annual_allowance,
            annual_allowance=tax_year.annual_allowance,
            tapered=False,
        )

    reduction = int((adjusted_income - tax_year.aa_taper_adjusted_income) * 0.5)
    tapered_allowance = max(tax_year.aa_taper_min, tax_year.annual_allowance - reduction)

    return AnnualAllowanceResult(
        threshold_income=threshold_income,
        adjusted_income=adjusted_income,
        standard_allowance=tax_year.annual_allowance,
        annual_allowance=tapered_allowance,
        tapered=True,
    )


def calc_threshold_income(
    total_income: float,
    salary_sacrifice: float = 0,
    relief_at_source_pension: float = 0,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> int:
    """Compute threshold income for AA taper.

    Threshold income:
        https://www.gov.uk/guidance/pension-schemes-work-out-your-tapered-annual-allowance

    Threshold income = total taxable income + salary sacrifice / flexible
    remuneration add-back - grossed-up relief-at-source pension
    contributions.

    Args:
        total_income: Total taxable income.
        salary_sacrifice: Salary sacrifice / flexible remuneration
            add-back amount. Defaults to 0.
        relief_at_source_pension: Net relief-at-source pension
            contributions; grossed up by 1.25 before subtraction.
            Defaults to 0.
        tax_year: Tax year whose rates apply. Defaults to 2026/27.

    Returns:
        Threshold income as an integer amount.

    Example:
        >>> calc_threshold_income(300_000, salary_sacrifice=60_000)
        360000
        >>> calc_threshold_income(300_000, salary_sacrifice=0, relief_at_source_pension=10_000)
        287500
    """
    grossed_relief = round(relief_at_source_pension * 1.25) if relief_at_source_pension else 0
    return round(total_income + salary_sacrifice - grossed_relief)


def calc_adjusted_income(
    threshold_income: float,
    pension_input_amount: float = 0,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> int:
    """Compute adjusted income for AA taper.

    Adjusted income = threshold income + pension input amounts that are
    *not* already added back in threshold income. Salary sacrifice must
    not be passed here when threshold income already includes the
    sacrifice add-back (PTM057100: adjusted = net income + total pension
    input minus member contributions, so a sacrificed amount is counted
    exactly once).

    Args:
        threshold_income: Threshold income amount.
        pension_input_amount: Pension input amounts not already added
            back in threshold income. Defaults to 0.
        tax_year: Tax year whose rates apply. Defaults to 2026/27.

    Returns:
        Adjusted income as an integer amount.

    Example:
        >>> calc_adjusted_income(300_000, 60_000)
        360000
    """
    return round(threshold_income + pension_input_amount)


def find_max_pension_for_threshold(
    threshold_income: float,
    *,
    get_adjusted_for_pension: Callable[[int], int] | None = None,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> int:
    """Return the maximum pension contribution that does not exceed the tapered AA.

    For the common case where adjusted = threshold + pension, solves
    pension <= AA(threshold, threshold + pension) analytically. Not valid
    for salary sacrifice, where adjusted = threshold (the sacrifice is
    already added back into threshold income).

    When a custom ``get_adjusted_for_pension`` callable is supplied it
    will be used to compute adjusted income for each candidate pension
    (e.g. Inside IR35 where adjusted depends on the solved gross).

    Uses binary search over [0, ANNUAL_ALLOWANCE] so integer rounding
    is handled correctly regardless of formula.

    Args:
        threshold_income: Threshold income amount.
        get_adjusted_for_pension: Optional callable mapping a candidate
            pension contribution to its adjusted income. When None, the
            default adjusted income is threshold income plus the pension
            contribution.
        tax_year: Tax year whose rates apply. Defaults to 2026/27.

    Returns:
        Maximum pension contribution that does not exceed the tapered
        Annual Allowance.
    """
    threshold_income = round(threshold_income)

    # Fast path: if threshold <= 200k, no taper ever triggers.
    if threshold_income <= tax_year.aa_taper_threshold_income:
        return tax_year.annual_allowance

    if get_adjusted_for_pension is None:

        def _default_adjusted(p: int) -> int:
            """Default adjusted income: threshold income plus pension *p*."""
            return round(threshold_income + p)

        get_adjusted = _default_adjusted
    else:
        get_adjusted = get_adjusted_for_pension

    lo, hi = 0, tax_year.annual_allowance
    best = 0
    while lo <= hi:
        mid = (lo + hi) // 2
        adjusted = get_adjusted(mid)
        aa = calc_annual_allowance(threshold_income, adjusted, tax_year).annual_allowance
        if mid <= aa:
            best = mid
            lo = mid + 1
        else:
            hi = mid - 1
    return best


def find_max_pension_for_funcs(
    threshold_for_pension: Callable[[int], int],
    adjusted_for_pension: Callable[[int], int],
    cap: int | None = None,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> int:
    """Return maximum pension where pension <= AA(threshold(p), adjusted(p)).

    Both callables are ``(p: int) -> int``. Uses binary search assuming
    monotonicity: ``p <= AA(thr(p), adj(p))`` is decreasing (if feasible
    at p, all smaller p are feasible). Valid for Inside IR35 (generic &
    PayStream) and Outside IR35 where adjusted increases with pension.

    Caches threshold results to avoid double ``calc_corporation_tax`` /
    ``solve_gross_salary`` calls when ``adjusted(p)`` is derived from
    ``threshold(p)``.

    Args:
        threshold_for_pension: Callable mapping a candidate pension
            contribution to its threshold income.
        adjusted_for_pension: Callable mapping a candidate pension
            contribution to its adjusted income.
        cap: Upper bound for the pension search. Defaults to
            ANNUAL_ALLOWANCE.
        tax_year: Tax year whose rates apply. Defaults to 2026/27.

    Returns:
        Maximum pension contribution satisfying
        ``pension <= AA(threshold(pension), adjusted(pension))``.
    """
    effective_cap = tax_year.annual_allowance if cap is None else cap
    lo, hi = 0, min(effective_cap, tax_year.annual_allowance)
    best = 0
    thr_cache: dict[int, int] = {}
    while lo <= hi:
        mid = (lo + hi) // 2
        thr = thr_cache.get(mid)
        if thr is None:
            thr = threshold_for_pension(mid)
            thr_cache[mid] = thr
        adj = adjusted_for_pension(mid)
        # If adjusted is thr+p (PayStream/Outside pattern) the thr call
        # inside adjusted is redundant; cache hit avoids recomputation.
        # For generic callers, adjusted is independent — cache still helps
        # when the caller memoizes internally.
        aa = calc_annual_allowance(thr, adj, tax_year).annual_allowance
        if mid <= aa:
            best = mid
            lo = mid + 1
        else:
            hi = mid - 1
    return best


def find_max_pension_sole_trader(
    total_income: float,
    cap: int | None = None,
    tax_year: TaxYear = TAX_YEAR_2026_27,
) -> int:
    """Return maximum NET relief-at-source pension for a sole trader.

    *p* is the net amount paid in; the Annual Allowance applies to the
    gross input ``round(p * 1.25)``, so feasibility compares gross to
    the tapered allowance: ``round(p*1.25) <= AA(total - round(p*1.25),
    total)`` (adjusted income = total for RAS personal pensions).

    Feasibility is monotone in *p*: while threshold income stays above
    £200k the allowance is constant, and dropping threshold to £200k
    would need a gross input above £60,000 whenever adjusted income
    exceeds £260,000 — itself above the allowance. Binary search
    therefore matches brute force.

    Args:
        total_income: Total income amount.
        cap: Upper bound for the net pension search. Defaults to
            ANNUAL_ALLOWANCE.
        tax_year: Tax year whose rates apply. Defaults to 2026/27.

    Returns:
        Maximum net relief-at-source pension contribution.
    """
    total = round(total_income)
    effective_cap = tax_year.annual_allowance if cap is None else cap
    hi = min(effective_cap, tax_year.annual_allowance)
    if hi <= 0:
        return 0

    def _feasible(p: int) -> bool:
        """Return whether net pension *p* grosses up to within the tapered allowance."""
        gross = round(p * 1.25)
        aa = calc_annual_allowance(total - gross, total, tax_year).annual_allowance
        return gross <= aa

    lo, bound, best = 0, hi, 0
    while lo <= bound:
        mid = (lo + bound) // 2
        if _feasible(mid):
            best = mid
            lo = mid + 1
        else:
            bound = mid - 1
    return best
