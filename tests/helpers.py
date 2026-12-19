"""Shared test helpers for Outside IR35 waterfall assertions."""

from payday.models import SalaryBreakdown, StepLine


class FindMixin:
    """Step lookup and waterfall reconciliation helpers for breakdown tests."""

    def _find(self, bd: SalaryBreakdown, label: str) -> StepLine:
        for s in bd.steps:
            if s.label == label:
                return s
        raise AssertionError(f"Step '{label}' not found")

    def _assert_waterfall_reconciles(self, bd: SalaryBreakdown) -> None:
        """Assert company subtotals and Take-Home reconcile with the waterfall.

        Company Profit / Distributable are linear running sums from revenue.
        Take-Home is verified as salary - IT - EE NI + net_dividends - loans
        (salary was subtracted to get profit, so a flat cumulative sum would
        be misleading). Informational lines are skipped.

        Raises AssertionError (rather than calling self.assertEquals) so the
        helper type-checks as a plain mixin without a TestCase base.
        """
        skip_labels = {"20-Day Take-Home", "Year Taxable Income"}
        running = 0
        for step in bd.steps:
            if step.label in skip_labels:
                continue
            if step.label == "Take-Home":
                salary = bd.inputs.get("salary", 0)
                net_divs = bd.inputs.get("net_dividends", 0)
                it = bd.income_tax.total_tax if bd.income_tax else 0
                ee = bd.employee_ni.total_ni if bd.employee_ni else 0
                sl = bd.student_loan.repayment if bd.student_loan else 0
                pgl = bd.postgraduate_loan.repayment if bd.postgraduate_loan else 0
                expected = salary - it - ee + net_divs - sl - pgl
                if step.amount != expected:
                    raise AssertionError(
                        f"Take-Home {step.amount} != expected {expected} "
                        f"(salary {salary} - IT {it} - EE {ee} + net_divs {net_divs} - SL {sl} - PGL {pgl})"
                    )
                if step.amount != bd.annual_take_home:
                    raise AssertionError(f"Take-Home {step.amount} != annual_take_home {bd.annual_take_home}")
                # Don't feed Take-Home into running for subsequent checks (informational)
                continue
            if step.is_subtotal:
                if step.amount != running:
                    raise AssertionError(f"Subtotal '{step.label}' {step.amount} != running sum {running}")
                running = step.amount
            else:
                running += step.amount
