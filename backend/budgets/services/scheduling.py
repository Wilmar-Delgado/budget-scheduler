import calendar
from datetime import date, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from budgets.models import Expense, ExpenseOccurrence, Paycheck


def user_today(user, today=None):
    if today is not None:
        return today
    tz_name = settings.TIME_ZONE
    preference = getattr(user, "preference", None)
    if preference and preference.timezone:
        tz_name = preference.timezone
    try:
        tz = ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        tz = ZoneInfo("UTC")
    return timezone.now().astimezone(tz).date()


def display_status(paycheck, today):
    if paycheck.status == Paycheck.Status.RECEIVED:
        return "received"
    if paycheck.pay_date == today:
        return "today"
    if paycheck.pay_date < today:
        return "overdue"
    return "upcoming"


def add_months(value, months):
    month_index = value.month - 1 + months
    year = value.year + month_index // 12
    month = month_index % 12 + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def next_pay_date(current, frequency):
    if frequency == "weekly":
        return current + timedelta(days=7)
    if frequency == "biweekly":
        return current + timedelta(days=14)
    if frequency == "monthly":
        return add_months(current, 1)
    if frequency == "semimonthly":
        # Pay on the 1st and the 15th.
        if current.day < 15:
            return current.replace(day=15)
        return add_months(current.replace(day=1), 1)
    return current + timedelta(days=14)


def opposite_group(group):
    return Paycheck.Group.B if group == Paycheck.Group.A else Paycheck.Group.A


def _starting_point(profile):
    last = profile.paychecks.order_by("-pay_date").first()
    if last is None:
        return profile.next_pay_date, Paycheck.Group.A
    return (
        next_pay_date(last.pay_date, profile.frequency),
        opposite_group(last.group),
    )


@transaction.atomic
def generate_paychecks(profile, *, horizon=None, today=None):
    horizon = horizon or getattr(settings, "PAYCHECK_HORIZON", 12)
    today = today or user_today(profile.user)
    future_count = profile.paychecks.filter(pay_date__gte=today).count()
    if future_count >= horizon:
        return []

    pay_date, group = _starting_point(profile)
    created = []
    # Walk from the anchor, including earlier dates, until the future horizon is full.
    max_steps = horizon + 1040
    steps = 0
    while future_count < horizon and steps < max_steps:
        paycheck, was_created = Paycheck.objects.get_or_create(
            income_profile=profile,
            pay_date=pay_date,
            defaults={
                "net_amount": profile.net_amount,
                "group": group,
                "status": Paycheck.Status.UPCOMING,
            },
        )
        if was_created:
            created.append(paycheck)
            if pay_date >= today:
                future_count += 1
        pay_date = next_pay_date(pay_date, profile.frequency)
        group = opposite_group(paycheck.group)
        steps += 1
    return created


def schedule_slots(expense, paychecks, existing):
    """Yield (original due date, funding paycheck) through the last payday."""
    if not paychecks or not expense.is_active:
        return
    once = not expense.is_recurring or expense.frequency == Expense.Frequency.ONCE
    if once and existing:
        return
    first, last = paychecks[0].pay_date, paychecks[-1].pay_date
    stop = min(last, expense.end_date or last)
    anchor = expense.next_due_date
    if not once and expense.frequency == Expense.Frequency.PER_PAYCHECK:
        for check in paychecks:
            if (anchor or first) <= check.pay_date <= stop:
                yield check.pay_date, check
        return

    # For undated templates the preferred group seeds the calendar only once.
    if anchor is None:
        anchor = min(existing, default=None) or next(
            (p.pay_date for p in paychecks if p.group == expense.default_group), None
        )
    if anchor is None or anchor > stop:
        return
    if once:
        yield anchor, max(
            (p for p in paychecks if p.pay_date <= anchor),
            key=lambda p: p.pay_date,
            default=paychecks[0],
        )
        return

    monthly = expense.frequency == Expense.Frequency.MONTHLY
    days = 7 if expense.frequency == Expense.Frequency.WEEKLY else 14
    if monthly:
        index = (first.year - anchor.year) * 12 + first.month - anchor.month
    else:
        index = (first - anchor).days // days
    index = max(index, 0)
    position = 0
    while True:
        # Always calculate from the anchor so February cannot shift March.
        if monthly:
            due = add_months(anchor, index)
        else:
            due = anchor + timedelta(days=index * days)
        if due > stop:
            return
        index += 1
        if due < first:
            continue
        while position + 1 < len(paychecks) and paychecks[position + 1].pay_date <= due:
            position += 1
        yield due, paychecks[position]


def extends_schedule(expense, changes):
    """Only relax bounds on an otherwise unchanged recurring calendar."""
    if not expense.is_active or not expense.is_recurring or expense.frequency == Expense.Frequency.ONCE:
        return False
    for field in ("is_active", "is_recurring", "frequency", "next_due_date", "default_group"):
        if field in changes and changes[field] != getattr(expense, field):
            return False

    extended = False
    for field in ("remaining_payments", "end_date"):
        old = getattr(expense, field)
        new = changes.get(field, old)
        if new == old:
            continue
        if old is None or (new is not None and new < old):
            return False
        extended = True
    return extended


@transaction.atomic
def sync_occurrences(profile, *, edited_expense=None):
    checks = profile.paychecks.filter(status=Paycheck.Status.UPCOMING).order_by("pay_date")
    expenses = Expense.objects.select_for_update().filter(user=profile.user, is_active=True)
    if edited_expense is not None:
        expenses = expenses.filter(pk=edited_expense.pk)
        checks = checks.select_for_update()
        today = user_today(profile.user)
    paychecks = list(checks)
    created = []
    next_order = {}
    for expense in expenses.order_by("id"):
        rows = expense.occurrences.select_related("paycheck")
        if edited_expense is not None:
            rows = rows.select_for_update(of=("self",))
        existing = set()
        legacy_checks = set()
        monthly_slots = set()
        remaining = expense.remaining_payments
        for row in rows:
            # Older records predate scheduled_for and may repeat the same due date.
            slot = row.scheduled_for or row.due_date or row.paycheck.pay_date
            if row.scheduled_for is None:
                legacy_checks.add(row.paycheck_id)
                if expense.frequency == Expense.Frequency.PER_PAYCHECK:
                    slot = row.paycheck.pay_date
            elif expense.frequency == Expense.Frequency.MONTHLY:
                monthly_slots.add((row.paycheck_id, slot))
            existing.add(slot)
            if remaining is not None and row.status != ExpenseOccurrence.Status.SKIPPED:
                remaining -= 1
        slots = schedule_slots(expense, paychecks, existing)
        if edited_expense is not None:
            # Never guess how to reconcile moved, legacy or re-anchored future payments.
            slots = [(due, check) for due, check in slots if check.pay_date >= today]
            eligible = {(due, check.pk) for due, check in slots}
            if any(
                (row.scheduled_for, row.paycheck_id) not in eligible
                for row in rows if row.paycheck.pay_date >= today and row.paycheck.status == Paycheck.Status.UPCOMING
            ):
                continue
        for due, paycheck in slots:
            if remaining is not None and remaining <= 0:
                break
            # The old scheduler stored one item per check, sometimes with a
            # stale due date. Credit that item once before filling extra slots.
            if paycheck.pk in legacy_checks:
                legacy_checks.remove(paycheck.pk)
                continue
            if due in existing:
                continue
            # Moving a monthly due date between the first and the preceding
            # month-end must not bill the same paycheck again. Only match
            # adjacent boundary dates, not every payment on that paycheck.
            if monthly_slots and expense.is_recurring:
                if due.day == 1 and (paycheck.pk, due - timedelta(days=1)) in monthly_slots:
                    continue
                if due.day == calendar.monthrange(due.year, due.month)[1] and (
                    paycheck.pk, due + timedelta(days=1)
                ) in monthly_slots:
                    continue
            if paycheck.pk not in next_order:
                last = paycheck.expense_occurrences.order_by("-sort_order").first()
                next_order[paycheck.pk] = last.sort_order + 1 if last else 0
            occurrence = ExpenseOccurrence.objects.create(
                expense=expense,
                paycheck=paycheck,
                amount=expense.default_amount,
                due_date=due,
                scheduled_for=due,
                sort_order=next_order[paycheck.pk],
            )
            created.append(occurrence)
            next_order[paycheck.pk] += 1
            if remaining is not None:
                remaining -= 1
    return created


@transaction.atomic
def ensure_schedule(profile, *, horizon=None, today=None):
    created_paychecks = generate_paychecks(profile, horizon=horizon, today=today)
    created_occurrences = sync_occurrences(profile)
    return created_paychecks, created_occurrences
