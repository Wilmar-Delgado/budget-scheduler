from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.test import TestCase

from budgets.models import Expense, ExpenseOccurrence, IncomeProfile, Paycheck
from budgets.services.scheduling import (
    display_status,
    generate_paychecks,
    next_pay_date,
    sync_occurrences,
)

User = get_user_model()


class SchedulingTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="scheduler", password="pass12345")
        self.profile = IncomeProfile.objects.create(
            user=self.user,
            name="Primary",
            net_amount=Decimal("2500.00"),
            frequency=IncomeProfile.Frequency.BIWEEKLY,
            next_pay_date=date(2026, 11, 25),
        )

    def test_biweekly_generation_alternates_groups_and_is_idempotent(self):
        first = generate_paychecks(self.profile, horizon=5, today=date(2026, 11, 17))
        self.assertEqual(len(first), 5)
        dates = list(
            self.profile.paychecks.order_by("pay_date").values_list("pay_date", "group")
        )
        self.assertEqual(
            dates,
            [
                (date(2026, 11, 25), "A"),
                (date(2026, 12, 9), "B"),
                (date(2026, 12, 23), "A"),
                (date(2027, 1, 6), "B"),
                (date(2027, 1, 20), "A"),
            ],
        )
        second = generate_paychecks(self.profile, horizon=5, today=date(2026, 11, 17))
        self.assertEqual(second, [])
        self.assertEqual(self.profile.paychecks.count(), 5)

    def test_past_anchor_still_fills_the_future_horizon(self):
        historical = Paycheck.objects.create(
            income_profile=self.profile,
            pay_date=date(2026, 11, 25),
            net_amount=Decimal("1111.00"),
            group=Paycheck.Group.A,
        )
        today = date(2026, 12, 16)
        generate_paychecks(self.profile, horizon=4, today=today)
        future = list(
            self.profile.paychecks.filter(pay_date__gte=today).order_by("pay_date")
        )
        self.assertEqual(
            [(item.pay_date, item.group) for item in future],
            [
                (date(2026, 12, 23), "A"),
                (date(2027, 1, 6), "B"),
                (date(2027, 1, 20), "A"),
                (date(2027, 2, 3), "B"),
            ],
        )
        historical.refresh_from_db()
        self.assertEqual(historical.net_amount, Decimal("1111.00"))
        self.assertEqual(generate_paychecks(self.profile, horizon=4, today=today), [])

    def test_weekly_and_semimonthly_dates(self):
        self.assertEqual(next_pay_date(date(2026, 11, 25), "weekly"), date(2026, 12, 2))
        self.assertEqual(next_pay_date(date(2026, 12, 1), "semimonthly"), date(2026, 12, 15))
        self.assertEqual(next_pay_date(date(2026, 12, 15), "semimonthly"), date(2027, 1, 1))
        self.assertEqual(next_pay_date(date(2026, 12, 10), "semimonthly"), date(2026, 12, 15))
        self.assertEqual(next_pay_date(date(2026, 12, 20), "semimonthly"), date(2027, 1, 1))
        self.profile.frequency = IncomeProfile.Frequency.WEEKLY
        self.profile.next_pay_date = date(2026, 12, 1)
        self.profile.save(update_fields=["frequency", "next_pay_date"])
        generate_paychecks(self.profile, horizon=3, today=date(2026, 12, 16))
        future = list(
            self.profile.paychecks.filter(pay_date__gte=date(2026, 12, 16))
            .order_by("pay_date")
            .values_list("pay_date", flat=True)
        )
        self.assertEqual(
            future,
            [date(2026, 12, 22), date(2026, 12, 29), date(2027, 1, 5)],
        )

    def test_duplicate_occurrence_is_rejected_and_repeat_sync_is_empty(self):
        generate_paychecks(self.profile, horizon=2, today=date(2026, 11, 17))
        expense = Expense.objects.create(
            user=self.user,
            name="Groceries",
            default_amount=Decimal("40.00"),
            frequency=Expense.Frequency.PER_PAYCHECK,
        )
        created = sync_occurrences(self.profile)
        self.assertEqual(len(created), 2)
        self.assertEqual(sync_occurrences(self.profile), [])
        first, second = list(self.profile.paychecks.order_by("pay_date")[:2])
        self.assertEqual(
            ExpenseOccurrence.objects.filter(expense=expense).count(),
            2,
        )
        with self.assertRaises(IntegrityError):
            ExpenseOccurrence.objects.create(
                expense=expense,
                paycheck=first,
                scheduled_for=first.pay_date,
                amount=Decimal("40.00"),
            )
        self.assertNotEqual(first.id, second.id)

    def test_new_paychecks_use_current_net_amount_without_changing_history(self):
        generate_paychecks(self.profile, horizon=1, today=date(2026, 11, 17))
        original = self.profile.paychecks.get(pay_date=date(2026, 11, 25))
        self.profile.net_amount = Decimal("2600.00")
        self.profile.save(update_fields=["net_amount"])
        generate_paychecks(self.profile, horizon=2, today=date(2026, 11, 17))
        original.refresh_from_db()
        self.assertEqual(original.net_amount, Decimal("2500.00"))
        newer = self.profile.paychecks.get(pay_date=date(2026, 12, 9))
        self.assertEqual(newer.net_amount, Decimal("2600.00"))

    def test_recurring_assignment_rules(self):
        generate_paychecks(self.profile, horizon=4, today=date(2026, 11, 17))
        rent = Expense.objects.create(
            user=self.user,
            name="Rent",
            default_amount=Decimal("800.00"),
            frequency=Expense.Frequency.MONTHLY,
            default_group=Paycheck.Group.A,
        )
        groceries = Expense.objects.create(
            user=self.user,
            name="Groceries",
            default_amount=Decimal("150.00"),
            frequency=Expense.Frequency.PER_PAYCHECK,
            default_group=Paycheck.Group.A,
        )
        trip = Expense.objects.create(
            user=self.user,
            name="Trip",
            default_amount=Decimal("400.00"),
            frequency=Expense.Frequency.ONCE,
            is_recurring=False,
            remaining_payments=1,
            default_group=Paycheck.Group.B,
        )
        utilities = Expense.objects.create(
            user=self.user,
            name="Utilities",
            default_amount=Decimal("70.00"),
            frequency=Expense.Frequency.MONTHLY,
            is_variable=True,
            default_group=Paycheck.Group.B,
            end_date=date(2026, 12, 15),
        )
        created = sync_occurrences(self.profile)
        self.assertGreater(len(created), 0)
        rent_dates = set(
            ExpenseOccurrence.objects.filter(expense=rent).values_list(
                "paycheck__pay_date", flat=True
            )
        )
        grocery_count = ExpenseOccurrence.objects.filter(expense=groceries).count()
        trip_dates = list(
            ExpenseOccurrence.objects.filter(expense=trip).values_list(
                "paycheck__pay_date", flat=True
            )
        )
        utility_dates = set(
            ExpenseOccurrence.objects.filter(expense=utilities).values_list(
                "paycheck__pay_date", flat=True
            )
        )
        self.assertEqual(rent_dates, {date(2026, 11, 25), date(2026, 12, 23)})
        self.assertEqual(grocery_count, 4)
        self.assertEqual(trip_dates, [date(2026, 12, 9)])
        self.assertEqual(utility_dates, {date(2026, 12, 9)})
        again = sync_occurrences(self.profile)
        self.assertEqual(again, [])

    def test_display_status_does_not_auto_complete(self):
        paycheck = Paycheck.objects.create(
            income_profile=self.profile,
            pay_date=date(2026, 11, 11),
            net_amount=Decimal("2500.00"),
            group=Paycheck.Group.A,
        )
        self.assertEqual(display_status(paycheck, date(2026, 11, 17)), "overdue")
        self.assertEqual(paycheck.status, Paycheck.Status.UPCOMING)
        self.assertEqual(
            display_status(paycheck, date(2026, 11, 11)),
            "today",
        )

    def test_should_not_assign_inactive_expense(self):
        generate_paychecks(self.profile, horizon=1, today=date(2026, 11, 17))
        expense = Expense.objects.create(
            user=self.user,
            name="Old",
            default_amount=Decimal("10.00"),
            is_active=False,
        )
        paycheck = self.profile.paychecks.first()
        self.assertEqual(sync_occurrences(self.profile), [])
        self.assertFalse(expense.occurrences.exists())

    def test_weekly_and_biweekly_share_paychecks_without_duplicates(self):
        start = date(2026, 11, 25)
        checks = generate_paychecks(self.profile, horizon=3, today=start)
        weekly = Expense.objects.create(
            user=self.user, name="Food", default_amount="10.25",
            frequency="weekly", next_due_date=start, is_variable=True,
        )
        biweekly = Expense.objects.create(
            user=self.user, name="Loan", default_amount="25.00",
            frequency="biweekly", next_due_date=date(2026, 11, 27),
        )
        sync_occurrences(self.profile)
        self.assertEqual(
            list(weekly.occurrences.order_by("due_date").values_list("due_date", flat=True)),
            [start, date(2026, 12, 2), date(2026, 12, 9),
             date(2026, 12, 16), date(2026, 12, 23)],
        )
        self.assertEqual(weekly.occurrences.filter(paycheck=checks[0]).count(), 2)
        self.assertEqual(
            list(biweekly.occurrences.order_by("due_date").values_list("due_date", flat=True)),
            [date(2026, 11, 27), date(2026, 12, 11)],
        )
        self.assertEqual(sync_occurrences(self.profile), [])

    def test_calendar_month_end_and_inclusive_end_date(self):
        generate_paychecks(self.profile, horizon=14, today=self.profile.next_pay_date)
        expense = Expense.objects.create(
            user=self.user, name="Rent", default_amount="950.00",
            frequency="monthly", next_due_date=date(2027, 1, 31),
            end_date=date(2027, 3, 31),
        )
        sync_occurrences(self.profile)
        self.assertEqual(
            list(expense.occurrences.order_by("due_date").values_list("due_date", flat=True)),
            [date(2027, 1, 31), date(2027, 2, 28), date(2027, 3, 31)],
        )

    def test_payment_limit_and_nonrecurring_flag_survive_extension(self):
        start = self.profile.next_pay_date
        generate_paychecks(self.profile, horizon=2, today=start)
        limited = Expense.objects.create(
            user=self.user, name="Installments", default_amount="12.50",
            frequency="weekly", remaining_payments=4,
        )
        single = Expense.objects.create(
            user=self.user, name="Repair", default_amount="20.00",
            frequency="weekly", is_recurring=False,
        )
        sync_occurrences(self.profile)
        generate_paychecks(self.profile, horizon=5, today=start)
        sync_occurrences(self.profile)
        self.assertEqual(limited.occurrences.count(), 4)
        self.assertEqual(single.occurrences.count(), 1)
        self.assertEqual(sync_occurrences(self.profile), [])

    def test_repeated_legacy_due_dates_do_not_double_charge_paid_checks(self):
        start = self.profile.next_pay_date
        checks = generate_paychecks(self.profile, horizon=3, today=start)
        expense = Expense.objects.create(
            user=self.user, name="Legacy", default_amount="20.00",
            frequency="biweekly", next_due_date=start,
        )
        for check in checks[:2]:
            expense.occurrences.create(
                paycheck=check, amount="19.00", due_date=start, status="paid",
            )
        created = sync_occurrences(self.profile)
        self.assertEqual([item.paycheck for item in created], checks[2:])
        self.assertEqual(expense.occurrences.filter(status="paid", amount="19.00").count(), 2)
        self.assertEqual(sync_occurrences(self.profile), [])
