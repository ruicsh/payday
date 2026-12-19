import json
import math
from pathlib import Path
from typing import Any, NoReturn, cast

from payday.constants import VALID_NI_CATEGORIES, VALID_PENSION_METHODS
from payday.tax_year import parse_start_date, validate_start_date
from payday.tax_years import DEFAULT_TAX_YEAR, TAX_YEARS

# Validated config file contents. load_config checks every key/value
# against FIELD_TYPES below; values stay heterogeneous across fields.
ConfigDict = dict[str, Any]

VALID_MODES = {"paye": 1, "inside_ir35": 2, "outside_ir35": 3, "sole_trader": 4}
VALID_SACRIFICE_KEYWORDS = {"max", "auto"}
VALID_REGIONS = {"scotland", "england", "wales", "northern_ireland", "rest_of_uk"}
VALID_STUDENT_LOAN_PLANS = {"plan1", "plan2", "plan4", "plan5"}
VALID_VAT_SCHEMES = {"standard", "flat_rate", "none"}
# Boolean fields accept both true and false as legitimate values.
BOOLEAN_FIELDS = {
    "salary_sacrifice_enabled",
    "is_paystream",
    "postgraduate_loan",
    "employment_allowance",
    "has_child_benefit",
    "vat_registered",
    "is_first_year_sole_trader",
}
# Fields where false is a sentinel meaning "off / no value".
FALSE_SENTINEL_FIELDS = {"income_target"}
FIELD_TYPES = {
    "mode": (str, int),
    "salary": (int, type(None)),
    "day_rate": (int, type(None)),
    "start_date": (str, bool, type(None)),
    "existing_income": (float, int, bool, type(None)),
    "existing_dividends": (float, int, bool, type(None)),
    "existing_self_employment": (float, int, bool, type(None)),
    "other_income": (float, int, bool, type(None)),
    "days_off": (int, bool, type(None)),
    "working_days": (int, bool, type(None)),
    "umbrella_margin": (int, bool, type(None)),
    "is_paystream": (bool, type(None)),
    "salary_sacrifice_enabled": (bool, type(None)),
    "monthly_salary_sacrifice": (int, str, bool, type(None)),
    "daily_salary_sacrifice": (int, str, bool, type(None)),
    "income_target": (int, bool, type(None)),
    "director_salary": (int, bool, type(None)),
    "director_pension": (int, bool, type(None)),
    "company_expenses": (int, bool, type(None)),
    "retained_profit": (int, bool, type(None)),
    "employment_allowance": (bool, type(None)),
    "vat_registered": (bool, type(None)),
    "vat_scheme": (str, type(None)),
    "vat_flat_rate": (float, int, bool, type(None)),
    "business_expenses": (int, bool, type(None)),
    "personal_pension": (int, bool, type(None)),
    "is_first_year_sole_trader": (bool, type(None)),
    "region": (str, type(None)),
    "student_loan_plan": (str, type(None)),
    "postgraduate_loan": (bool, type(None)),
    "has_child_benefit": (bool, type(None)),
    "num_children": (int, bool, type(None)),
    "pension_method": (str, type(None)),
    "ni_category": (str, type(None)),
    "tax_year": (str, type(None)),
}
_ALL_FIELDS = list(FIELD_TYPES)


def _config_error(message: str) -> NoReturn:
    """Raise a config ``ValueError``.

    Config errors are uniformly ``ValueError`` (caught in ``__main__``),
    even for wrong-type values where ``TypeError`` might otherwise fit.

    Args:
        message: Error message naming the field and the problem.

    Raises:
        ValueError: Always.
    """
    raise ValueError(message)


def _validate_field(key: str, value: Any) -> None:
    """Validate a single config field value.

    Args:
        key: Config field name, checked against ``FIELD_TYPES``.
        value: Value supplied for ``key`` in the config file.

    Raises:
        ValueError: If the value has the wrong type, is a boolean where
            a numeric or boolean value is not allowed, or fails the
            field-specific range or allowed-value check (mode, start-date
            format, income amounts, sacrifice keywords, region, loan
            plan, VAT scheme or rate, pension method, or NI category).
    """

    allowed = FIELD_TYPES[key]
    if _handle_boolean_value(key, value, allowed):
        return
    _validate_value_type(key, value, allowed)
    _validate_mode(key, value)
    _validate_start_date(key, value)
    _validate_salary_sacrifice(key, value)
    _validate_existing_amounts(key, value)
    _validate_int_range(key, value)
    _validate_non_negative_amounts(key, value)
    _validate_vat_flat_rate(key, value)
    _validate_allowed_values(key, value)


def _handle_boolean_value(key: str, value: Any, allowed: tuple[type[Any], ...]) -> bool:
    """Handle a boolean config value before the remaining checks.

    Args:
        key: Config field name.
        value: Value supplied for ``key`` in the config file.
        allowed: Types allowed for ``key``, from ``FIELD_TYPES``.

    Returns:
        ``True`` when ``value`` is a boolean and validation is complete
        (the caller should return), ``False`` when validation should
        continue with the type and field-specific checks.

    Raises:
        ValueError: If ``value`` is a boolean for a field that does not
            allow booleans, or is ``False`` for a field that is neither
            a boolean field nor a false-sentinel field.
    """

    if not isinstance(value, bool):
        return False
    if bool not in allowed:
        raise ValueError(f"'{key}': expected numeric type, got boolean")
    if key not in BOOLEAN_FIELDS:
        if value is False:
            if key in FALSE_SENTINEL_FIELDS:
                return True
            raise ValueError(f"'{key}': use 'true' for default, or 'null' to prompt")
        return True
    return False


def _validate_value_type(key: str, value: Any, allowed: tuple[type[Any], ...]) -> None:
    """Validate a config value against the types allowed for its field.

    Args:
        key: Config field name.
        value: Value supplied for ``key`` in the config file.
        allowed: Types allowed for ``key``, from ``FIELD_TYPES``.

    Raises:
        ValueError: If ``value`` is not an instance of ``allowed``.
    """

    if not isinstance(value, allowed):
        _config_error(f"'{key}': expected {allowed}, got {type(value).__name__}")


def _validate_mode(key: str, value: Any) -> None:
    """Validate the ``mode`` field value.

    Args:
        key: Config field name; only ``"mode"`` is checked.
        value: Value supplied for ``key`` in the config file.

    Raises:
        ValueError: If ``value`` is a string not in ``VALID_MODES``, or
            an integer other than 1, 2, 3, or 4.
    """

    if key != "mode":
        return
    if isinstance(value, str) and value not in VALID_MODES:
        raise ValueError(f"'mode': must be one of {', '.join(VALID_MODES)}, got '{value}'")
    if isinstance(value, int) and value not in (1, 2, 3, 4):
        raise ValueError(f"'mode': must be 1, 2, 3, or 4, got {value}")


def _validate_start_date(key: str, value: Any) -> None:
    """Validate the ``start_date`` field format.

    Args:
        key: Config field name; only ``"start_date"`` is checked.
        value: Value supplied for ``key`` in the config file.

    Raises:
        ValueError: If ``value`` is a string that is not a valid
            zero-padded ``YYYY-MM-DD`` date. (Range against the
            selected tax year is checked in ``load_config`` once the
            ``tax_year`` field is known.)
    """

    if key != "start_date" or not isinstance(value, str):
        return
    parse_start_date(value)


def _validate_salary_sacrifice(key: str, value: Any) -> None:
    """Validate a salary sacrifice field value.

    Args:
        key: Config field name; only ``monthly_salary_sacrifice`` and
            ``daily_salary_sacrifice`` are checked.
        value: Value supplied for ``key`` in the config file.

    Raises:
        ValueError: If ``value`` is a string other than a valid sacrifice
            keyword, or a negative integer.
    """

    if key not in ("monthly_salary_sacrifice", "daily_salary_sacrifice"):
        return
    if isinstance(value, str):
        if value not in VALID_SACRIFICE_KEYWORDS:
            raise ValueError(
                f"'{key}': string must be one of {', '.join(sorted(VALID_SACRIFICE_KEYWORDS))}, got '{value}'"
            )
    elif isinstance(value, int) and value < 0:
        raise ValueError(f"'{key}': must be >= 0, got {value}")


def _validate_existing_amounts(key: str, value: Any) -> None:
    """Validate an existing-income amount field value.

    Args:
        key: Config field name; only ``existing_income``,
            ``existing_dividends``, ``existing_self_employment``, and
            ``other_income`` are checked.
        value: Value supplied for ``key`` in the config file.

    Raises:
        ValueError: If ``value`` is a non-finite float, or a negative
            number.
    """

    if key not in ("existing_income", "existing_dividends", "existing_self_employment", "other_income"):
        return
    if value is None:
        return
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError(f"'{key}': must be a finite number, got {value}")
    if isinstance(value, (int, float)) and not isinstance(value, bool) and value < 0:
        raise ValueError(f"'{key}': must be >= 0, got {value}")


def _validate_int_range(key: str, value: Any) -> None:
    """Validate integer range rules for count config fields.

    Args:
        key: Config field name.
        value: Value supplied for ``key`` in the config file.

    Raises:
        ValueError: If ``value`` is out of range for ``key``:
            ``working_days``, ``income_target``, or ``num_children``
            below 1, or ``days_off`` or ``umbrella_margin`` below 0.
    """

    if key == "days_off" and isinstance(value, int) and not isinstance(value, bool):
        if value < 0:
            raise ValueError(f"'days_off': must be >= 0, got {value}")

    elif key == "working_days" and isinstance(value, int) and not isinstance(value, bool):
        if value < 1:
            raise ValueError(f"'working_days': must be >= 1, got {value}")

    elif key == "umbrella_margin" and isinstance(value, int) and not isinstance(value, bool):
        if value < 0:
            raise ValueError(f"'umbrella_margin': must be >= 0, got {value}")

    elif key == "income_target" and isinstance(value, int) and not isinstance(value, bool):
        if value < 1:
            raise ValueError(f"'income_target': must be >= 1, got {value}")

    elif key == "num_children" and value is not None and (not isinstance(value, int) or value < 1):
        raise ValueError(f"'num_children': must be >= 1, got {value}")


def _validate_non_negative_amounts(key: str, value: Any) -> None:
    """Validate that a money amount config field is not negative.

    Args:
        key: Config field name; only ``director_salary``,
            ``director_pension``, ``company_expenses``,
            ``retained_profit``, ``business_expenses``, and
            ``personal_pension`` are checked.
        value: Value supplied for ``key`` in the config file.

    Raises:
        ValueError: If ``value`` is a negative integer for ``key``.
    """

    if key == "director_salary" and isinstance(value, int) and value < 0:
        raise ValueError(f"'director_salary': must be >= 0, got {value}")

    elif key == "director_pension" and isinstance(value, int) and value < 0:
        raise ValueError(f"'director_pension': must be >= 0, got {value}")

    elif (
        key in ("company_expenses", "retained_profit", "business_expenses", "personal_pension")
        and isinstance(value, int)
        and value < 0
    ):
        raise ValueError(f"'{key}': must be >= 0, got {value}")


def _validate_vat_flat_rate(key: str, value: Any) -> None:
    """Validate the ``vat_flat_rate`` field value.

    Args:
        key: Config field name; only ``"vat_flat_rate"`` is checked.
        value: Value supplied for ``key`` in the config file.

    Raises:
        ValueError: If ``value`` is not a number, or is not strictly
            between 0 and 1.
    """

    if key != "vat_flat_rate" or value is None:
        return
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValueError(f"'vat_flat_rate': must be a number between 0 and 1, got {value}")
    elif not (0 < float(value) < 1):
        raise ValueError(f"'vat_flat_rate': must be between 0 and 1 (e.g. 0.165 for 16.5%), got {value}")


def _validate_allowed_values(key: str, value: Any) -> None:
    """Validate a config field value against its allowed values.

    Args:
        key: Config field name.
        value: Value supplied for ``key`` in the config file.

    Raises:
        ValueError: If ``value`` is not an allowed value for ``key``
            (``region``, ``student_loan_plan``, ``vat_scheme``,
            ``pension_method``, or ``tax_year``), or is not a known
            ``ni_category``
            (compared case-insensitively via ``str.upper``).
    """

    if key == "region" and value is not None:
        if value not in VALID_REGIONS:
            raise ValueError(f"'region': must be one of {', '.join(sorted(VALID_REGIONS))}, got '{value}'")

    elif key == "student_loan_plan" and value is not None:
        if value not in VALID_STUDENT_LOAN_PLANS:
            raise ValueError(
                f"'student_loan_plan': must be one of {', '.join(sorted(VALID_STUDENT_LOAN_PLANS))}, got '{value}'"
            )

    elif key == "vat_scheme" and value is not None:
        if value not in VALID_VAT_SCHEMES:
            raise ValueError(f"'vat_scheme': must be one of {', '.join(sorted(VALID_VAT_SCHEMES))}, got '{value}'")

    elif key == "pension_method" and value is not None:
        if value not in VALID_PENSION_METHODS:
            raise ValueError(
                f"'pension_method': must be one of {', '.join(sorted(VALID_PENSION_METHODS))}, got '{value}'"
            )

    elif (
        key == "ni_category"
        and value is not None
        and (not isinstance(value, str) or value.upper() not in VALID_NI_CATEGORIES)
    ):
        raise ValueError(f"'ni_category': must be one of {', '.join(sorted(VALID_NI_CATEGORIES))}, got '{value}'")

    elif key == "tax_year" and value is not None and value not in TAX_YEARS:
        raise ValueError(f"'tax_year': must be one of {', '.join(sorted(TAX_YEARS))}, got '{value}'")


def load_config(path: str) -> ConfigDict | None:
    """Load and validate a JSON config file.

    Every ``FIELD_TYPES`` key is present in the result, defaulting to
    ``None`` when absent from the file; supplied values are checked by
    ``_validate_field``.

    Args:
        path: Path to the JSON config file to load.

    Returns:
        The validated config, with every known field present, or
        ``None`` when the file does not exist.

    Raises:
        ValueError: If the file cannot be read, is not valid JSON
            (including non-standard JSON constants), is not a JSON
            object, contains an unknown key, contains an invalid field
            value, or sets both ``monthly_salary_sacrifice`` and
            ``daily_salary_sacrifice``.
    """

    filepath = Path(path)
    if not filepath.exists():
        return None

    def _reject_constant(name: str) -> None:
        """Reject a non-standard JSON constant by raising ``ValueError``."""

        raise ValueError(f"Invalid JSON in {path}: non-standard constant {name}")

    try:
        text = filepath.read_text()
    except (OSError, UnicodeDecodeError) as e:
        raise ValueError(f"Can't read config {path}: {e}") from e
    try:
        parsed: object = json.loads(text, parse_constant=_reject_constant)
    except json.JSONDecodeError as e:
        raise ValueError(f"Invalid JSON in {path}: {e}") from e

    if not isinstance(parsed, dict):
        _config_error(f"Config must be a JSON object, got {type(parsed).__name__}")

    config: ConfigDict = dict.fromkeys(_ALL_FIELDS)
    # isinstance above validates dict-ness; keys are checked against
    # FIELD_TYPES in the loop, values by _validate_field.
    raw_dict = cast("dict[str, Any]", parsed)

    for key in raw_dict:
        if key not in FIELD_TYPES:
            raise ValueError(f"Unknown config key: '{key}'")
        _validate_field(key, raw_dict[key])
        config[key] = raw_dict[key]

    start_date_value = config.get("start_date")
    if isinstance(start_date_value, str):
        tax_year_label = config.get("tax_year")
        tax_year = TAX_YEARS[tax_year_label] if isinstance(tax_year_label, str) else DEFAULT_TAX_YEAR
        validate_start_date(parse_start_date(start_date_value), tax_year)

    if config.get("monthly_salary_sacrifice") is not None and config.get("daily_salary_sacrifice") is not None:
        raise ValueError("set either 'monthly_salary_sacrifice' or 'daily_salary_sacrifice', not both")

    return config


def generate_template(path: str) -> None:
    """Write a template config file with every field null except mode.

    The template contains every ``FIELD_TYPES`` key with ``mode`` set
    to ``"paye"`` and all other fields null. It is written as
    pretty-printed JSON, and a confirmation naming the path is printed.

    Args:
        path: Path of the template file to write.
    """

    filepath = Path(path)
    template: dict[str, str | int | None] = dict.fromkeys(_ALL_FIELDS)
    template["mode"] = "paye"
    filepath.write_text(json.dumps(template, indent=2) + "\n")
    print(f"Template written to {filepath}")
