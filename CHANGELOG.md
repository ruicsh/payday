# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Tax-year parameterisation: new `payday/tax_years.py` with a frozen
  `TaxYear` dataclass bundling every rate, threshold, and date for a tax
  year plus the `TAX_YEAR_2026_27` instance (registered in `TAX_YEARS`).
  All primitive calculators and mode calculators accept a trailing
  `tax_year` parameter defaulting to 2026/27; `SalaryBreakdown` carries
  its `tax_year`, and formatters label output from it. The CLI selects
  the year via an optional `tax_year` config key (label from
  `TAX_YEARS`, default 2026/27). Adding a future
  tax year is now one new instance in `TAX_YEARS`.
- Public API exports: `payday.PAYECalculator`, `payday.InsideIR35Calculator`,
  `payday.OutsideIR35Calculator`, `payday.SoleTraderCalculator`, and
  `payday.SalaryBreakdown` (also exported from `payday.calculators`).
- Google-style docstrings (`Args:`/`Returns:`/`Raises:`/`Attributes:`) on all
  public classes, methods, and functions, including previously undocumented
  items in `payday/__main__.py`, `payday/bank_holidays.py`,
  `payday/config.py`, `payday/models.py`, `payday/tax_year.py`, and the four
  calculator classes.
- `Installation`, `Quick Start`, and `Development` sections in `README.md`.
- This changelog.
- PayStream Employer Contribution pension in the Inside IR35 model: 8% of
  qualifying earnings (capped weekly) and retained Employer Pension Saving
  deducted from the assignment budget and shown as explicit waterfall
  lines, with the pension amount included in Annual Allowance adjusted
  income.

### Changed

- **Breaking:** `start_month` (1–12) replaced by `start_date`
  (`YYYY-MM-DD`) everywhere — config key, interactive prompt
  (`prompt_start_date`), calculator `start_date` parameters, and
  recorded breakdown inputs. The date must fall within the selected
  tax year. Mid-year working days are now counted exactly from the
  start date (Mon–Fri minus bank holidays to 5 April) instead of
  pro-rated by whole months; period labels show the exact date
  (e.g. `17 Aug 2026–5 Apr 2027 (8 months)`), with `contract_months`
  still counting calendar months touched. `months_in_tax_year`,
  `pro_rate_days`, and `contract_start_date` are removed in favour of
  `months_in_tax_year_from`, `parse_start_date`, and
  `validate_start_date`.
- `payday/constants.py` values are now aliases of
  `TAX_YEAR_2026_27` fields (same names/values; new code should take a
  `TaxYear` parameter instead of importing them).
- Minimum supported Python is now 3.12 (dropped 3.10 and 3.11). Ruff
  `target-version` and pyright `pythonVersion` are `py312`/`3.12`, and CI
  tests Python 3.12 and 3.13.
- Renamed abbreviated modules for clarity: `payday/hicbc.py` ->
  `payday/high_income_child_benefit_charge.py`, `payday/cli.py` ->
  `payday/command_line_interface.py`, and `payday/calculators/paye.py` ->
  `payday/calculators/pay_as_you_earn.py` (tests renamed to match).
- Pyright strict mode now reports missing type stubs
  (`reportMissingTypeStubs = true`).
- Shortened two GOV.UK source URLs in docstrings and comments to their
  canonical publication pages so every line fits the 120-character limit.
- Tests moved from `payday/tests/` to top-level `tests/` so they are no
  longer shipped inside the package; `just`/CI discover tests from `tests/`.
- `VALID_PENSION_METHODS` and `DEFAULT_PENSION_METHOD` moved from
  `payday/config.py` to `payday/constants.py` (calculators no longer import
  the config layer).
- Typed contracts: `CalculatorMode`, `StudentLoanPlan`, `PensionMethod`,
  `NICategory`, `VatScheme`, and `CanonicalRegion` literal types in
  `payday/models.py`; `SalaryBreakdown` is generic over per-mode
  `TypedDict` inputs (`PayeBreakdownInputs`, `InsideIR35BreakdownInputs`,
  `OutsideIR35BreakdownInputs`, `SoleTraderBreakdownInputs`) instead of
  `dict[str, Any]`.
- `budget_for_gross_salary` moved from `payday/calculators/inside_ir35.py`
  to `payday/calculators/common.py`; shared `require_non_negative`
  validation helper added to `common.py`.
- CLI split: all prompt helpers moved from `payday/command_line_interface.py`
  to new `payday/prompts.py`; the CLI module keeps mode selection, per-mode
  runners, and `main` (1,846 -> 498 lines).
- Decomposed the longest functions into private helpers with unchanged
  behaviour: validation preambles, step assembly, PayStream/generic gross
  solving, VAT profit, and salary-sacrifice prompt resolution
  (`prompt_salary_sacrifice` 325 -> 241 lines; `calculate` methods
  (Inside IR35/Outside IR35/Sole Trader/PAYE)
  448/435/279/240 -> 324/279/207/167 lines including docstrings).
- Step-assembly helpers in all four calculators now take a frozen
  step-context dataclass (`_StepsContext` for PAYE, `CalculationContext`
  in the `*_steps` modules) instead of 17-30 explicit parameters.
- Salary-sacrifice prompts split into `payday/salary_sacrifice_prompts.py`
  (`prompts.py` 1,783 -> 944 lines); `calc_income_tax` split into Scotland
  and rUK helpers (135 -> 84 lines).
- Umbrella gross solver (`solve_gross_salary`), `paystream_max_pension`,
  and both tapered sacrifice caps moved to `payday/calculators/common.py`;
  prompt modules now import caps from `common` instead of the mode
  calculators.
- Further decomposition with unchanged behaviour: inside/outside/sole
  tax and Annual Allowance blocks extracted, outside salary/ER-NI and
  director-pension cap blocks extracted, `config._validate_field` split
  into per-category helpers (134 -> 27 lines), and sacrifice-prompt
  dispatch bundled into a `_SacrificePromptContext`
  (`prompt_salary_sacrifice` 241 -> 111 lines).
- Per-mode `inputs` dict construction centralised into `_build_inputs`
  helpers in all four calculators.
- CLI tests split by subject: `tests/test_prompts.py`,
  `tests/test_salary_sacrifice_prompts.py`, and a slim
  `tests/test_command_line_interface.py` (152 tests in total).

### Fixed

- Salary-sacrifice prompting: config with `salary_sacrifice_enabled: true`
  but no amount again asks the interactive y/N question first, and the
  config-auto zero-sacrifice message matches the config path wording.
- Outside IR35 formatter: Take-Home annotation again synthesizes the
  Dividends figure from annual take-home when `net_dividends` is not
  recorded in inputs.
- Added missing return annotations (`-> AnySalaryBreakdown` on the four `_run_*`
  helpers in `payday/command_line_interface.py`; tuple return on
  `_tax_components` in `payday/income_tax.py`).
- Wrapped lines exceeding 120 characters in source and tests.
