"""All interactive and config prompt helpers for the Payday CLI."""

from __future__ import annotations

import math
from collections.abc import Callable
from datetime import date
from typing import cast

from payday.config import ConfigDict
from payday.constants import (
    DEFAULT_PENSION_METHOD,
    VALID_NI_CATEGORIES,
    VALID_PENSION_METHODS,
)
from payday.models import (
    CanonicalRegion,
    NICategory,
    PensionMethod,
    StudentLoanPlan,
    VatScheme,
)
from payday.tax_year import (
    contract_period_label,
    parse_start_date,
    validate_start_date,
    working_days_in_contract_period,
    working_days_in_full_tax_year,
)
from payday.tax_years import DEFAULT_TAX_YEAR, TaxYear


def _prompt_number(
    prompt: str,
    *,
    parse: Callable[[str], float],
    parse_error: str,
    default: float | None = None,
    min_val: float | None = None,
    max_val: float | None = None,
    default_fmt: Callable[[float], str] = str,
    config_value: float | bool | None = None,
) -> float:
    """Shared prompt loop behind :func:`prompt_int`/:func:`prompt_float`.

    Args:
        prompt: Prompt text shown to the user. Also used as the prefix
            in echoed config-mode output and in ``ValueError`` messages.
        parse: Callable converting the entered (or config) string to a
            float.
        parse_error: Error message printed when interactive ``parse``
            fails; the prompt then repeats.
        default: Default returned on empty interactive input, or when
            ``config_value`` is ``True``. ``None`` means no default.
        min_val: Minimum acceptable value, or ``None`` for no lower bound.
        max_val: Maximum acceptable value, or ``None`` for no upper bound.
        default_fmt: Formatter used to show ``default`` in the prompt.
            Defaults to ``str``.
        config_value: Single pre-extracted value (callers read it from
            the config dict); ``True`` means "use the default". When
            not ``None``, the value is echoed instead of prompting.

    Returns:
        Parsed value as a float: the interactive entry, the default,
        or the validated config value.

    Raises:
        ValueError: If ``config_value`` is ``True`` but ``default`` is
            ``None``, if ``config_value`` cannot be parsed by ``parse``,
            is not finite, or falls outside ``min_val``/``max_val``.
            Interactive invalid input is re-prompted, not raised.
    """
    if config_value is True:
        if default is None:
            raise ValueError(f"{prompt}: config value true has no default")
        print(f"{prompt} [{default_fmt(default)}]: {default}")
        return float(default)
    if config_value is not None:
        val = parse(str(config_value))
        prompt_suffix = f" [{default_fmt(default)}]:" if default is not None else ":"
        print(f"{prompt}{prompt_suffix} {config_value}")
        if not math.isfinite(val):
            raise ValueError(f"{prompt}: config value {val} is not a finite number")
        if min_val is not None and val < min_val:
            raise ValueError(f"{prompt}: config value {val} is below minimum {min_val}")
        if max_val is not None and val > max_val:
            raise ValueError(f"{prompt}: config value {val} is above maximum {max_val}")
        return val

    while True:
        display_prompt = f"{prompt} [{default_fmt(default)}]: " if default is not None else f"{prompt}: "
        user_input = input(display_prompt).strip()

        if not user_input and default is not None:
            return float(default)

        try:
            val = parse(user_input)
        except ValueError:
            print(parse_error)
            continue
        if not math.isfinite(val):
            print("Error: Please enter a finite number.")
            continue
        if min_val is not None and val < min_val:
            print(f"Error: Value must be at least {min_val}.")
            continue
        if max_val is not None and val > max_val:
            print(f"Error: Value must be no more {max_val}.")
            continue
        return val


def prompt_int(
    prompt: str,
    *,
    default: int | None = None,
    min_val: int | None = None,
    max_val: int | None = None,
    default_fmt: Callable[[float], str] = str,
    config_value: int | None = None,
) -> int:
    """Prompt user for an integer with validation and optional default.

    Note: unlike other prompt functions that receive the full ``config`` dict,
    this function takes a single *pre-extracted* value via ``config_value``.
    Callers extract the field from config before passing it in.

    Args:
        prompt: Prompt text shown to the user.
        default: Default returned on empty interactive input, or when
            ``config_value`` is ``True``. ``None`` means no default.
        min_val: Minimum acceptable value, or ``None`` for no lower bound.
        max_val: Maximum acceptable value, or ``None`` for no upper bound.
        default_fmt: Formatter used to show ``default`` in the prompt.
            Defaults to ``str``.
        config_value: Single pre-extracted value (callers extract it
            from the config dict before passing it in).

    Returns:
        Entered (or default/config) value as an int.

    Raises:
        ValueError: Propagated from :func:`_prompt_number` when
            ``config_value`` is ``True`` with no ``default``, or when
            ``config_value`` cannot be parsed as an integer, is not
            finite, or falls outside ``min_val``/``max_val``.
            Interactive invalid input is re-prompted, not raised.
    """
    result = _prompt_number(
        prompt,
        parse=lambda s: float(int(s)),
        parse_error="Error: Please enter a whole number.",
        default=default,
        min_val=min_val,
        max_val=max_val,
        default_fmt=default_fmt,
        config_value=config_value,
    )
    return int(result)


def prompt_float(
    prompt: str,
    *,
    default: float | None = None,
    min_val: float | None = None,
    max_val: float | None = None,
    default_fmt: Callable[[float], str] = str,
    config_value: float | None = None,
) -> float:
    """Prompt user for a number with validation and optional default.

    Note: unlike other prompt functions that receive the full ``config`` dict,
    this function takes a single *pre-extracted* value via ``config_value``.
    Callers extract the field from config before passing it in.

    Args:
        prompt: Prompt text shown to the user.
        default: Default returned on empty interactive input, or when
            ``config_value`` is ``True``. ``None`` means no default.
        min_val: Minimum acceptable value, or ``None`` for no lower bound.
        max_val: Maximum acceptable value, or ``None`` for no upper bound.
        default_fmt: Formatter used to show ``default`` in the prompt.
            Defaults to ``str``.
        config_value: Single pre-extracted value (callers extract it
            from the config dict before passing it in).

    Returns:
        Entered (or default/config) value as a float.

    Raises:
        ValueError: Propagated from :func:`_prompt_number` when
            ``config_value`` is ``True`` with no ``default``, or when
            ``config_value`` cannot be parsed as a number, is not
            finite, or falls outside ``min_val``/``max_val``.
            Interactive invalid input is re-prompted, not raised.
    """
    return _prompt_number(
        prompt,
        parse=float,
        parse_error="Error: Please enter a number.",
        default=default,
        min_val=min_val,
        max_val=max_val,
        default_fmt=default_fmt,
        config_value=config_value,
    )


def prompt_start_date(
    config: ConfigDict | None = None,
    *,
    tax_year: TaxYear = DEFAULT_TAX_YEAR,
) -> date | None:
    """Prompt for contract start date (YYYY-MM-DD). None means full tax year.

    Args:
        config: Optional config dict. ``start_date`` may be ``True``
            (full year), an ISO ``YYYY-MM-DD`` string (or ``date``), or
            absent/null to prompt interactively. Config values are
            echoed instead of prompting.
        tax_year: Tax year the start date must fall within.

    Returns:
        Contract start date, or ``None`` for a full tax year.

    Raises:
        ValueError: If config ``start_date`` is not a valid
            ``YYYY-MM-DD`` date or falls outside ``tax_year``.
    """
    if config and "start_date" in config:
        val = config["start_date"]
        if val is True:
            print("Contract start date (YYYY-MM-DD), ENTER for full year: full year")
            return None
        if val is not None:
            parsed = validate_start_date(val if isinstance(val, date) else parse_start_date(str(val)), tax_year)
            print(f"Contract start date (YYYY-MM-DD), ENTER for full year: {parsed.isoformat()}")
            return parsed

    while True:
        user_input = input("Contract start date (YYYY-MM-DD), ENTER for full year: ").strip()
        if not user_input:
            return None
        try:
            return validate_start_date(parse_start_date(user_input), tax_year)
        except ValueError:
            print(
                f"Error: Enter a date as YYYY-MM-DD within {tax_year.label} "
                f"({tax_year.start.isoformat()} to {tax_year.end.isoformat()}), "
                "or press ENTER for full year."
            )


def _prompt_existing_amount(
    field: str,
    label: str,
    start_date: date | None,
    config: ConfigDict | None,
) -> float:
    """Shared prompt for income already earned this tax year (partial year only).

    Args:
        field: Config key holding the amount (e.g. ``existing_income``).
        label: Prompt label shown to the user, including the (£) unit.
        start_date: Contract start date, or ``None`` for a full tax
            year. ``None`` returns 0.0 without prompting when no config
            value is present.
        config: Optional config dict. A value of ``True`` means 0; any
            other present value is echoed and returned as a float.

    Returns:
        Amount already earned this tax year (£) as a float; 0.0 for a
        full tax year, and when the config value is ``True``.
    """
    if config and field in config:
        val = config[field]
        if val is True:
            print(f"{label} [0]: 0")
            return 0.0
        if val is not None:
            print(f"{label} [0]: {val}")
            return float(val)
    if start_date is None:
        return 0.0
    return prompt_float(label, default=0, min_val=0)


def prompt_existing_income(
    start_date: date | None,
    config: ConfigDict | None = None,
) -> float:
    """Prompt for employment income already earned this tax year (partial year only).

    Args:
        start_date: Contract start date, or ``None`` for a full tax
            year (returns 0.0 without prompting unless config sets
            ``existing_income``).
        config: Optional config dict; ``existing_income`` may be
            ``True`` (0), a value to echo and return, or absent/null
            to prompt interactively.

    Returns:
        Employment income already earned this tax year (£) as a float.
    """
    return _prompt_existing_amount(
        "existing_income",
        "Existing employment income already earned this tax year (£)",
        start_date,
        config,
    )


def prompt_existing_dividends(
    start_date: date | None,
    config: ConfigDict | None = None,
) -> float:
    """Prompt for dividends already received this tax year (partial year only).

    Args:
        start_date: Contract start date, or ``None`` for a full tax
            year (returns 0.0 without prompting unless config sets
            ``existing_dividends``).
        config: Optional config dict; ``existing_dividends`` may be
            ``True`` (0), a value to echo and return, or absent/null
            to prompt interactively.

    Returns:
        Dividends already received this tax year (£) as a float.
    """
    return _prompt_existing_amount(
        "existing_dividends",
        "Existing dividends already received this tax year (£)",
        start_date,
        config,
    )


def prompt_existing_self_employment(
    start_date: date | None,
    config: ConfigDict | None = None,
) -> float:
    """Prompt for self-employment profit already earned this tax year (partial year only).

    For sole traders this consumes both Income Tax bands and Class 4 NI bands.
    See: https://www.gov.uk/self-employed-national-insurance-rates

    Args:
        start_date: Contract start date, or ``None`` for a full tax
            year (returns 0.0 without prompting unless config sets
            ``existing_self_employment``).
        config: Optional config dict; ``existing_self_employment`` may
            be ``True`` (0), a value to echo and return, or absent/null
            to prompt interactively.

    Returns:
        Self-employment profit already earned this tax year (£) as a float.
    """
    return _prompt_existing_amount(
        "existing_self_employment",
        "Existing self-employment profit already earned this tax year (£)",
        start_date,
        config,
    )


def prompt_other_income(config: ConfigDict | None = None) -> float:
    """Prompt for other taxable income (savings, property, etc.) for AA taper.

    Other income is all taxable income outside the main employment /
    self-employment / dividend income for this calculation. It feeds both
    the Annual Allowance taper (threshold / adjusted income) and the
    Personal Allowance taper via ANI.

    See: https://www.gov.uk/guidance/pension-schemes-work-out-your-tapered-annual-allowance

    Args:
        config: Optional config dict. In config mode, absent/null (or
            ``True``) falls back to the £0 default without prompting
            (full-config runs must not block on prompts — see
            test_run_once_*_full_config); a present value is echoed
            and returned.

    Returns:
        Other taxable income this tax year (£) as a float.
    """
    if config is not None:
        val = config.get("other_income")
        if val is True or val is None:
            # Config mode: absent/null falls back to the £0 default
            # (full-config runs must not block on prompts — see
            # test_run_once_*_full_config).
            print("Other taxable income this tax year (£) [0]: 0")
            return 0.0
        print(f"Other taxable income this tax year (£) [0]: {val}")
        return float(val)
    return prompt_float(
        "Other taxable income this tax year (£)",
        default=0,
        min_val=0,
    )


def prompt_has_child_benefit(config: ConfigDict | None = None) -> bool:
    """Ask whether the household claims Child Benefit (for HICBC).

    When ``has_child_benefit`` is true the salary-sacrifice auto-target
    defaults to £60,000 (HICBC threshold) instead of £100,000
    (PA taper).  See https://www.gov.uk/child-benefit-tax-charge

    Args:
        config: Optional config dict. ``has_child_benefit`` is echoed
            when present; absent/null in config mode returns ``False``
            without prompting.

    Returns:
        ``True`` if Child Benefit is claimed (interactive answer
        ``"y"``), otherwise ``False``.
    """
    if config is not None:
        val = config.get("has_child_benefit")
        if val is not None:
            print(f"Do you (or your partner) receive Child Benefit? [y/N]: {'yes' if val else 'no'}")
            return bool(val)
        return False
    answer = input("Do you (or your partner) receive Child Benefit? [y/N]: ").strip().lower()
    return answer == "y"


def prompt_num_children(
    config: ConfigDict | None = None,
    *,
    has_child_benefit: bool = False,
) -> int:
    """Prompt for number of children receiving Child Benefit.

    Only relevant when *has_child_benefit* is true; otherwise returns 1
    (the default, unused). Config value ``num_children`` is validated
    as >=1; when absent defaults to 1.

    Args:
        config: Optional config dict. ``num_children`` may be ``True``
            (defaults to 1), a count to echo and return, or absent/null
            (defaults to 1 in config mode).
        has_child_benefit: Whether Child Benefit is claimed. When
            ``False``, returns 1 immediately without prompting.

    Returns:
        Number of children receiving Child Benefit (1 when unused).

    Raises:
        ValueError: If config ``num_children`` is less than 1.
    """
    if not has_child_benefit:
        return 1
    if config is not None:
        val = config.get("num_children")
        if val is not None:
            if val is True:
                print("Number of children receiving Child Benefit [1]: 1")
                return 1
            print(f"Number of children receiving Child Benefit [1]: {val}")
            if val < 1:
                raise ValueError(f"num_children: must be >= 1, got {val}")
            return int(val)
        return 1
    return prompt_int(
        "Number of children receiving Child Benefit",
        default=1,
        min_val=1,
    )


def prompt_is_first_year_sole_trader(config: ConfigDict | None = None) -> bool:
    """Ask whether this is the first year as a sole trader (for Payments on Account).

    When true and the Self Assessment bill (Income Tax + Class 4 NI) exceeds
    £1,000, HMRC requires two 50% payments on account — cash needed is 200%
    of the bill. https://www.gov.uk/understand-self-assessment-bill/payments-on-account

    Args:
        config: Optional config dict. ``is_first_year_sole_trader`` is
            echoed when present; absent/null in config mode returns
            ``False`` without prompting.

    Returns:
        ``True`` if this is the first year as a sole trader
        (interactive answer ``"y"``), otherwise ``False``.
    """
    if config is not None:
        val = config.get("is_first_year_sole_trader")
        if val is not None:
            print(f"Is this your first year as a sole trader? [y/N]: {'yes' if val else 'no'}")
            return bool(val)
        return False
    answer = input("Is this your first year as a sole trader? [y/N]: ").strip().lower()
    return answer == "y"


def prompt_paystream(config: ConfigDict | None = None) -> bool:
    """Ask whether the umbrella company is PayStream. True = PayStream.

    Args:
        config: Optional config dict. ``is_paystream`` is echoed when
            present; otherwise the user is prompted (even in config
            mode when the key is absent).

    Returns:
        ``True`` if the umbrella is PayStream (interactive answer
        ``"y"``), otherwise ``False``.
    """
    if config and config.get("is_paystream") is not None:
        val = config["is_paystream"]
        print(f"Is your umbrella company PayStream? [y/N]: {'yes' if val else 'no'}")
        return bool(val)
    answer = input("Is your umbrella company PayStream? [y/N]: ").strip().lower()
    return answer == "y"


def prompt_employment_allowance(config: ConfigDict | None = None) -> bool:
    """Ask whether the company can claim Employment Allowance.

    Single-director companies (sole director as only employee) cannot claim.
    See https://www.gov.uk/claim-employment-allowance and
    https://www.gov.uk/government/publications/employment-allowance-more-detailed-guidance

    Args:
        config: Optional config dict. ``employment_allowance`` is echoed
            when present; absent/null in config mode returns ``False``
            without prompting.

    Returns:
        ``True`` if the company can claim Employment Allowance
        (interactive answer ``"y"``), otherwise ``False``.
    """
    if config is not None:
        val = config.get("employment_allowance")
        if val is not None:
            print(f"Can your company claim Employment Allowance? [y/N]: {'yes' if val else 'no'}")
            return bool(val)
        return False
    answer = (
        input("Can your company claim Employment Allowance? (single-director companies cannot) [y/N]: ").strip().lower()
    )
    return answer == "y"


def prompt_vat_registered(config: ConfigDict | None = None) -> bool:
    """Ask whether the company is VAT-registered.

    When ``vat_registered`` is true the Flat Rate Scheme may apply.
    See https://www.gov.uk/vat-flat-rate-scheme

    Args:
        config: Optional config dict. ``vat_registered`` is echoed when
            present; absent/null in config mode defaults to not
            registered without prompting.

    Returns:
        ``True`` if the company is VAT-registered (interactive answer
        ``"y"``), otherwise ``False``.
    """
    if config and config.get("vat_registered") is not None:
        val = config["vat_registered"]
        print(f"Is your company VAT-registered? [y/N]: {'yes' if val else 'no'}")
        return bool(val)
    if config is not None:
        # Config-file mode but vat_registered absent/null → default not registered
        return False
    answer = input("Is your company VAT-registered? [y/N]: ").strip().lower()
    return answer == "y"


def prompt_vat_scheme(config: ConfigDict | None = None, *, vat_registered: bool = False) -> VatScheme:
    """Ask which VAT scheme applies.

    Only prompts when *vat_registered* is True. In config mode with
    ``vat_registered`` true but no ``vat_scheme``, defaults to
    ``"standard"`` without prompting (cash-neutral) unless the user
    opts in.

    See https://www.gov.uk/vat-flat-rate-scheme
    and https://www.gov.uk/vat-flat-rate-scheme/how-much-you-pay

    Args:
        config: Optional config dict. ``vat_scheme`` is echoed when
            present and validated against the allowed values.
        vat_registered: Whether the company is VAT-registered. When
            ``False``, returns ``"none"`` without prompting.

    Returns:
        ``"standard"`` (cash-neutral), ``"flat_rate"`` (keeps
        VAT flat-rate surplus as taxable profit — see BIM31585), or
        ``"none"`` (not VAT-registered).

    Raises:
        ValueError: If config ``vat_scheme`` is not ``"standard"``,
            ``"flat_rate"``, or ``"none"``.
    """
    if not vat_registered:
        return "none"
    if config and config.get("vat_scheme") is not None:
        raw = config["vat_scheme"]
        print(f"VAT scheme [standard/flat_rate/none]: {raw}")
        if raw not in ("standard", "flat_rate", "none"):
            raise ValueError(f"vat_scheme: must be standard, flat_rate, or none, got {raw}")
        return cast(VatScheme, str(raw))
    if config is not None and config.get("vat_scheme") is None:
        # Config-file mode with vat_registered true but no scheme: default standard without prompt
        # to preserve existing behaviour (cash-neutral) unless user opts in.
        return "standard"
    while True:
        raw = input("VAT scheme [standard/flat_rate/none] [standard]: ").strip().lower()
        if not raw or raw == "standard":
            return "standard"
        if raw in ("flat_rate", "flat-rate", "flat", "frs"):
            return "flat_rate"
        if raw == "none":
            return "none"
        print("Error: Enter 'standard', 'flat_rate', or 'none'.")


def prompt_vat_flat_rate(
    config: ConfigDict | None = None,
    *,
    vat_scheme: str = "none",
    tax_year: TaxYear = DEFAULT_TAX_YEAR,
) -> float | None:
    """Ask for the Flat Rate VAT % (as decimal) when scheme is flat_rate.

    Default is ``tax_year.vat_flat_rate_default`` (0.165, i.e. 16.5%
    limited cost trader since 1 Apr 2017 per VAT Notice 733 ¶4.4, for
    the default tax year). Sector rates otherwise 4%–14.5%.

    See https://www.gov.uk/guidance/flat-rate-scheme-for-small-businesses-vat-notice-733--2

    Interactive input accepts ``16.5``, ``16.5%``, or ``0.165``.

    Args:
        config: Optional config dict. ``vat_flat_rate`` may be ``True``
            (``tax_year.vat_flat_rate_default``), a decimal rate to
            validate and return, or absent/null in config mode (returns
            the default without prompting).
        vat_scheme: VAT scheme. Only prompts (or reads config) when
            ``"flat_rate"``.
        tax_year: Tax year supplying the default flat rate.
            Defaults to ``DEFAULT_TAX_YEAR``.

    Returns:
        Flat Rate VAT rate as a decimal (e.g. 0.165), or ``None`` when
        ``vat_scheme`` is not ``"flat_rate"``.

    Raises:
        ValueError: If config ``vat_flat_rate`` is not between 0 and 1.
    """
    if vat_scheme != "flat_rate":
        return None
    default_pct = f"{tax_year.vat_flat_rate_default * 100:.1f}"
    if config and config.get("vat_flat_rate") is not None:
        raw = config["vat_flat_rate"]
        if raw is True:
            print(f"Flat Rate VAT % [{default_pct}]: {default_pct}")
            return tax_year.vat_flat_rate_default
        print(f"Flat Rate VAT % [{default_pct}]: {float(raw) * 100:.1f}")
        val = float(raw)
        if not (0 < val < 1):
            raise ValueError(f"vat_flat_rate: must be between 0 and 1, got {val}")
        return val
    if config is not None and config.get("vat_flat_rate") is None:
        # Config-file mode but flat_rate scheme without explicit rate → default
        return tax_year.vat_flat_rate_default
    while True:
        raw = input(f"Flat Rate VAT % [{default_pct}]: ").strip()
        if not raw:
            return tax_year.vat_flat_rate_default
        try:
            # Accept "16.5", "16.5%", "0.165"
            cleaned = raw.replace("%", "").strip()
            val = float(cleaned)
            if val > 1:
                val = val / 100
            if not (0 < val < 1):
                print("Error: Enter a percentage between 0 and 100 (e.g. 16.5).")
                continue
            return val
        except ValueError:
            print("Error: Enter a percentage (e.g. 16.5 for 16.5%).")


def prompt_region(config: ConfigDict | None = None) -> CanonicalRegion:
    """Ask whether the taxpayer is a Scottish taxpayer.

    When *config* is provided (config-file mode) and ``region`` is absent
    (``None``), defaults to ``rest_of_uk`` without prompting — mirroring
    that England/Wales/NI share one rate set.

    Args:
        config: Optional config dict. ``region`` is echoed (yes/no for
            Scotland) when present; absent/null in config mode defaults
            to ``rest_of_uk`` without prompting.

    Returns:
        ``"scotland"`` or ``"rest_of_uk"`` (aliases ``england``/``wales``/
        ``northern_ireland`` normalise to rest_of_uk).
    """
    if config is not None:
        val = config.get("region")
        if val is not None:
            print(f"Is your tax region Scotland? [y/N]: {'yes' if val == 'scotland' else 'no'}")
            return "scotland" if val == "scotland" else "rest_of_uk"
        return "rest_of_uk"
    answer = input("Is your tax region Scotland? [y/N]: ").strip().lower()
    return "scotland" if answer == "y" else "rest_of_uk"


def prompt_pension_method(config: ConfigDict | None = None) -> PensionMethod:
    """Ask for the workplace pension arrangement type.

    Only applies to the auto-enrolment workplace pension.

    When *config* is provided and ``pension_method`` is absent (``None``),
    defaults to ``relief_at_source`` without prompting.

    Pension tax relief: https://www.gov.uk/tax-on-your-private-pension/pension-tax-relief

    Args:
        config: Optional config dict. ``pension_method`` is validated
            and echoed when present; absent/null in config mode
            defaults to ``DEFAULT_PENSION_METHOD`` without prompting.

    Returns:
        ``"relief_at_source"`` (default — member pays 80% from net pay,
        provider claims 20% basic-rate relief and the basic-rate band is extended)
        or ``"net_pay"`` (contribution deducted before tax; relief at marginal
        rate).

    Raises:
        ValueError: If config ``pension_method`` is not a valid method.
    """
    if config is not None:
        val = config.get("pension_method")
        if val is not None:
            if val not in VALID_PENSION_METHODS:
                raise ValueError(
                    f"pension_method: must be one of {', '.join(sorted(VALID_PENSION_METHODS))}, got '{val}'"
                )
            print(f"Workplace pension scheme [relief_at_source/net_pay] [{DEFAULT_PENSION_METHOD}]: {val}")
            return val
        return DEFAULT_PENSION_METHOD
    while True:
        raw = input(f"Workplace pension scheme [relief_at_source/net_pay] [{DEFAULT_PENSION_METHOD}]: ").strip().lower()
        if not raw or raw == "relief_at_source" or raw in ("ras", "relief"):
            return DEFAULT_PENSION_METHOD
        if raw in ("net_pay", "netpay", "net"):
            return "net_pay"
        print("Error: Enter 'relief_at_source' or 'net_pay'.")


def prompt_ni_category(config: ConfigDict | None = None) -> NICategory:
    """Ask for the NI category letter.

    Case-insensitive. In config mode absent/null means Category A
    (standard).

    Args:
        config: Optional config dict. ``ni_category`` is validated
            (case-insensitively), upper-cased, and echoed when present;
            absent/null in config mode returns ``"A"``.

    Returns:
        One of ``"A"``/``"B"``/``"C"``/``"Z"`` (default ``"A"``).

    Raises:
        ValueError: If config ``ni_category`` is not a valid category.
    """
    if config is not None:
        val = config.get("ni_category")
        if val is not None:
            upper = str(val).upper()
            if upper not in VALID_NI_CATEGORIES:
                raise ValueError(f"ni_category: must be one of {', '.join(sorted(VALID_NI_CATEGORIES))}, got '{val}'")
            print(f"NI category letter [A/B/C/Z] [A]: {upper}")
            return cast(NICategory, upper)
        return "A"
    while True:
        raw = input("NI category letter [A/B/C/Z] [A]: ").strip().upper()
        if not raw or raw == "A":
            return "A"
        if raw in VALID_NI_CATEGORIES:
            return cast(NICategory, raw)
        print(f"Error: Enter one of {', '.join(sorted(VALID_NI_CATEGORIES))}.")


def prompt_student_loan(
    config: ConfigDict | None = None,
) -> tuple[StudentLoanPlan | None, bool]:
    """Prompt for student loan plan and postgraduate loan.

    The plan is set by where the loan was funded, not where you now live:
    SAAS (Scotland) = Plan 4, Student Finance NI = Plan 1, England =
    Plan 1/2/5 by course start date, Wales = Plan 1/2. The undergraduate
    plan and Plan 3 postgraduate loan stack independently — a borrower can
    hold both at once.

    Args:
        config: Optional config dict. In config mode absent/null means
            no loan (no prompt, no repayment); ``student_loan_plan``
            and ``postgraduate_loan`` are echoed when set.

    Returns:
        Tuple ``(student_loan_plan, postgraduate_loan)`` where plan is
        one of ``"plan1"``/``"plan2"``/``"plan4"``/``"plan5"`` or
        ``None``, and postgraduate is a bool (the Plan 3 Postgraduate
        Loan, England & Wales only).
    """
    if config is not None:
        plan = config.get("student_loan_plan")
        pgl = bool(config.get("postgraduate_loan"))
        if plan:
            print(f"Student loan plan: {plan}")
        else:
            print("Student loan plan: none")
        print(f"Postgraduate Loan (Plan 3): {'yes' if pgl else 'no'}")
        return plan, pgl

    # Interactive: undergraduate plan
    print(
        "Hint: your plan is set by where you were funded — SAAS=Plan 4, "
        "NI=Plan 1, England=Plan 1/2/5, Wales=Plan 1/2 by course start date."
    )
    plan: StudentLoanPlan | None = None
    while True:
        raw = input("Student loan plan [1/2/4/5, ENTER for none]: ").strip().lower()
        if not raw:
            plan = None
            break
        # Accept "1", "plan1", "plan 1", etc.
        normalised = raw.replace(" ", "").replace("plan", "")
        if normalised in ("1", "2", "4", "5"):
            plan = cast(StudentLoanPlan, f"plan{normalised}")
            break
        print("Error: Enter 1, 2, 4, 5, or press ENTER for none.")

    pgl_answer = input("Do you have a Postgraduate Loan (Plan 3)? [y/N]: ").strip().lower()
    has_pgl = pgl_answer == "y"
    return plan, has_pgl


def _resolve_days_off(config: ConfigDict, default: int = 25) -> int:
    """Extract days_off from config, using ``default`` when True or absent.

    Args:
        config: Config dict holding ``days_off``.
        default: Days off used when ``days_off`` is ``True`` or absent.
            Defaults to 25.

    Returns:
        Resolved days off as an int.
    """
    raw = config.get("days_off")
    return default if raw is True or raw is None else raw


def prompt_working_days(
    start_date: date | None,
    config: ConfigDict | None = None,
    tax_year: TaxYear = DEFAULT_TAX_YEAR,
) -> tuple[int, int]:
    """Prompt for working days with holiday-aware defaults and manual override.

    Available days are Mon–Fri minus E&W bank holidays (full tax year
    for ``start_date=None``, otherwise the contract period). Config
    ``working_days``/``days_off`` (``True`` or explicit values) resolve
    the result without the interactive override prompt.

    Args:
        start_date: Contract start date, or ``None`` for a full tax
            year.
        config: Optional config dict. ``working_days``/``days_off`` may
            be ``True`` (defaults: 25 days off) or explicit values;
            when both are absent the user is prompted interactively.
        tax_year: Tax year supplying working days and the period label.
            Defaults to ``DEFAULT_TAX_YEAR``.

    Returns:
        Tuple ``(net_working_days, days_off_taken)``.
    """
    if start_date is None:
        available = working_days_in_full_tax_year(tax_year)
        period = tax_year.label
    else:
        available = working_days_in_contract_period(start_date, tax_year)
        period = contract_period_label(start_date, tax_year)

    print(f"Working days available in {period} (Mon–Fri minus E&W bank holidays): {available}")

    if config and config.get("working_days") is True:
        days_off = _resolve_days_off(config)
        net = max(1, available - days_off)
        print(f"Days off you'll take (annual leave, sick, etc.) [25]: {days_off}")
        return net, days_off

    if config and config.get("working_days") is not None:
        net = config["working_days"]
        days_off = _resolve_days_off(config)
        print(f"Press ENTER to accept {net} working days, or type a custom value: {net}")
        return net, days_off

    if config and config.get("days_off") is True:
        days_off = 25
        print(f"Days off you'll take (annual leave, sick, etc.) [25]: {days_off}")
        net = max(1, available - days_off)
        return net, days_off

    if config and config.get("days_off") is not None:
        days_off = config["days_off"]
        print(f"Days off you'll take (annual leave, sick, etc.) [25]: {days_off}")
        net = max(1, available - days_off)
        return net, days_off

    days_off = prompt_int(
        "Days off you'll take (annual leave, sick, etc.)",
        default=25,
        min_val=0,
    )

    net = max(1, available - days_off)

    while True:
        user_input = input(f"Press ENTER to accept {net} working days, or type a custom value: ").strip()
        if not user_input:
            return net, days_off
        try:
            val = int(user_input)
            if val < 1:
                print("Error: Value must be at least 1.")
                continue
            if val > 365:
                print("Error: Value must be no more 365.")
                continue
            return val, days_off
        except ValueError:
            print("Error: Please enter a whole number.")
