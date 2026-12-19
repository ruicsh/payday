"""Payday — UK Salary Calculator (2026/27).

Public API: the four mode calculators and the shared
:class:`~payday.models.SalaryBreakdown` result type. Tax primitives
live in their submodules (``payday.income_tax``,
``payday.national_insurance``, …) and remain importable directly.
"""

from payday.calculators import (
    InsideIR35Calculator,
    OutsideIR35Calculator,
    PAYECalculator,
    SoleTraderCalculator,
)
from payday.models import SalaryBreakdown

__all__ = [
    "InsideIR35Calculator",
    "OutsideIR35Calculator",
    "PAYECalculator",
    "SalaryBreakdown",
    "SoleTraderCalculator",
]
