"""Payday calculators package.

Exports the four mode calculators. Importing from submodules directly
(e.g. ``payday.calculators.inside_ir35``) remains supported.
"""

from payday.calculators.inside_ir35 import InsideIR35Calculator
from payday.calculators.outside_ir35 import OutsideIR35Calculator
from payday.calculators.pay_as_you_earn import PAYECalculator
from payday.calculators.sole_trader import SoleTraderCalculator

__all__ = [
    "InsideIR35Calculator",
    "OutsideIR35Calculator",
    "PAYECalculator",
    "SoleTraderCalculator",
]
