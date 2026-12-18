from decimal import Decimal

from budgets.models import ExpenseOccurrence

ZERO = Decimal("0.00")


def paycheck_totals(paycheck, occurrences=None):
    if occurrences is None:
        occurrences = list(paycheck.expense_occurrences.all())
    planned = ZERO
    paid = ZERO
    for occurrence in occurrences:
        if occurrence.status != ExpenseOccurrence.Status.SKIPPED:
            planned += occurrence.amount
        if occurrence.status == ExpenseOccurrence.Status.PAID:
            paid += occurrence.amount
    remaining = paycheck.net_amount - planned
    return {
        "planned_total": planned,
        "paid_total": paid,
        "remaining_available": remaining,
        "item_count": len(occurrences),
    }


def combined_remaining(paychecks_with_totals):
    total = ZERO
    for item in paychecks_with_totals:
        total += item["remaining_available"]
    return total
