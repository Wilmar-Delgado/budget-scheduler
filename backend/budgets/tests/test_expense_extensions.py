from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from budgets.models import Expense, ExpenseOccurrence, IncomeProfile, Paycheck
from budgets.services.scheduling import sync_occurrences


class ExpenseExtensionTests(APITestCase):
    start = date(2026, 12, 23)

    def setUp(self):
        today = patch("budgets.services.scheduling.user_today", return_value=self.start)
        today.start()
        self.addCleanup(today.stop)
        self.user = get_user_model().objects.create_user(username="owner")
        self.client.force_login(self.user)
        self.profile = IncomeProfile.objects.create(
            user=self.user, name="Salary", net_amount="2000", next_pay_date=self.start,
        )
        self.checks = [
            Paycheck.objects.create(
                income_profile=self.profile, net_amount="2000",
                pay_date=self.start + timedelta(days=14 * i), group="B" if i % 2 else "A",
            )
            for i in range(4)
        ]
        self.expense = Expense.objects.create(
            user=self.user, name="Installment", default_amount="532", frequency="per_paycheck",
            next_due_date=self.start, end_date=self.checks[1].pay_date, remaining_payments=1,
        )
        self.url = f"/api/expenses/{self.expense.pk}/"

    def edit(self, **changes):
        response = self.client.patch(self.url, changes, format="json")
        self.assertEqual(response.status_code, 200, response.data)

    def test_limit_extension_is_scoped_inclusive_and_idempotent(self):
        original, = sync_occurrences(self.profile)
        unrelated = Expense.objects.create(
            user=self.user, name="Other", default_amount="10", frequency="per_paycheck",
        )
        self.edit(remaining_payments=2)
        self.edit(remaining_payments=2)
        self.edit(remaining_payments=None)
        rows = self.expense.occurrences.order_by("scheduled_for")
        self.assertEqual(list(rows.values_list("paycheck_id", "scheduled_for")), [
            (original.paycheck_id, self.start), (self.checks[1].pk, date(2027, 1, 6)),
        ])
        self.assertEqual(rows.last().amount, Decimal("532.00"))
        self.assertFalse(unrelated.occurrences.exists())
        self.assertEqual(self.profile.paychecks.count(), 4)

    def test_end_extension_keeps_manual_and_paid_rows_and_respects_total_limit(self):
        self.expense.remaining_payments = 3
        self.expense.save()
        paid, manual = sync_occurrences(self.profile)
        paid.status = "paid"
        paid.save()
        manual.amount = Decimal("123.45")
        manual.save()
        before = list(self.expense.occurrences.values())
        self.edit(end_date=None, default_amount="600")
        self.assertEqual(list(self.expense.occurrences.filter(pk__in=[paid.pk, manual.pk]).values()), before)
        added = self.expense.occurrences.exclude(pk__in=[paid.pk, manual.pk]).get()
        self.assertEqual(added.paycheck_id, self.checks[2].pk)
        self.assertEqual(added.amount, Decimal("600.00"))

    def test_no_backfill_or_received_paycheck_writes(self):
        self.expense.next_due_date = None
        self.expense.end_date = None
        self.expense.save()
        self.checks[2].status = "received"
        self.checks[2].save()
        with patch("budgets.services.scheduling.user_today", return_value=self.checks[1].pay_date):
            self.edit(remaining_payments=3)
        self.assertEqual(list(self.expense.occurrences.order_by("scheduled_for").values_list(
            "paycheck_id", flat=True)), [self.checks[1].id, self.checks[3].id])

    def test_weekly_slots_can_share_one_paycheck(self):
        self.expense.frequency = "weekly"
        self.expense.save()
        sync_occurrences(self.profile)
        self.edit(remaining_payments=3)
        self.assertEqual(self.expense.occurrences.filter(paycheck=self.checks[0]).count(), 2)
        self.assertEqual(self.expense.occurrences.count(), 3)

    def test_monthly_reanchor_and_subsequent_extension_do_not_double_bill(self):
        self.expense.frequency = "monthly"
        self.expense.next_due_date = date(2027, 1, 1)
        self.expense.end_date = None
        self.expense.save()
        sync_occurrences(self.profile)
        before = list(self.expense.occurrences.values())
        self.edit(next_due_date="2026-12-31", remaining_payments=2)
        self.edit(remaining_payments=3)
        self.assertEqual(list(self.expense.occurrences.values()), before)

    def test_changes_to_cadence_or_group_do_not_trigger_generation(self):
        self.edit(default_group="B", remaining_payments=2)
        self.edit(frequency="weekly", remaining_payments=None)
        self.edit(name="Updated")
        self.assertFalse(self.expense.occurrences.exists())

    def test_other_user_cannot_extend(self):
        self.client.force_login(get_user_model().objects.create_user(username="other"))
        response = self.client.patch(self.url, {"remaining_payments": 2}, format="json")
        self.assertEqual(response.status_code, 404)
        self.expense.refresh_from_db()
        self.assertEqual(self.expense.remaining_payments, 1)
        self.assertFalse(self.expense.occurrences.exists())

    def test_partial_sync_failure_rolls_back_definition_and_inserts(self):
        self.edit(end_date="2027-02-03", remaining_payments=1, default_group="B")
        create = ExpenseOccurrence.objects.create
        with patch.object(ExpenseOccurrence.objects, "create") as mocked:
            def fail_second(**fields):
                if mocked.call_count == 2:
                    raise RuntimeError("second insert failed")
                return create(**fields)

            mocked.side_effect = fail_second
            with self.assertRaisesRegex(RuntimeError, "second insert failed"):
                self.edit(remaining_payments=3)
        self.expense.refresh_from_db()
        self.assertEqual(self.expense.remaining_payments, 1)
        self.assertFalse(self.expense.occurrences.exists())
