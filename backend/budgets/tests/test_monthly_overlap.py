from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from budgets.models import Expense, ExpenseOccurrence, IncomeProfile
from budgets.services.scheduling import ensure_schedule, generate_paychecks


class MonthlyOverlapTests(APITestCase):
    start = date(2026, 11, 25)

    def setUp(self):
        self.user = get_user_model().objects.create_user(username="renter")
        self.client.force_login(self.user)
        self.profile = IncomeProfile.objects.create(
            user=self.user, name="Salary", net_amount="2500", next_pay_date=self.start,
        )
        self.rent = Expense.objects.create(
            user=self.user, name="Rent", default_amount="800", frequency="monthly",
            next_due_date=date(2027, 1, 1),
        )

    def generate(self, horizon=13):
        return ensure_schedule(self.profile, horizon=horizon, today=self.start)

    @patch("budgets.views.user_today", return_value=date(2026, 12, 17))
    def test_edit_to_month_end_then_sync_does_not_bill_rent_twice(self, _today):
        _, rows = self.generate()
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[0].paycheck.pay_date, date(2026, 12, 23))
        self.assertEqual(self.generate(), ([], []))
        rows[1].status = "paid"
        rows[1].save(update_fields=["status"])
        before = list(self.rent.occurrences.values())
        response = self.client.patch(
            f"/api/expenses/{self.rent.pk}/",
            {"next_due_date": "2026-12-31", "default_group": "B"}, format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.generate(), ([], []))
        self.assertEqual(list(self.rent.occurrences.values()), before)
        card = self.client.get("/api/dashboard/").data["paychecks"][0]
        self.assertEqual([item["id"] for item in card["occurrences"]], [rows[0].pk])
        self.assertEqual(card["planned_total"], Decimal("800.00"))
        _, added = self.generate(horizon=15)
        self.assertEqual([row.scheduled_for for row in added], [date(2027, 5, 31)])
        self.assertEqual(self.generate(horizon=15), ([], []))

    def test_reverse_shift_and_every_paycheck(self):
        self.rent.next_due_date = date(2026, 12, 31)
        self.rent.save()
        self.generate()
        self.rent.next_due_date = date(2027, 1, 1)
        self.rent.save()
        groceries = Expense.objects.create(
            user=self.user, name="Groceries", default_amount="150", frequency="per_paycheck",
        )
        checks, added = self.generate()
        self.assertFalse(checks)
        self.assertEqual(len(added), 13)
        self.assertTrue(all(row.expense_id == groceries.pk for row in added))
        self.assertEqual(self.generate(), ([], []))

    def test_distinct_monthly_dates_can_share_one_paycheck(self):
        self.profile.frequency = "monthly"
        self.profile.next_pay_date = date(2027, 1, 30)
        self.profile.save()
        self.rent.next_due_date = date(2027, 1, 31)
        self.rent.save()
        checks = generate_paychecks(self.profile, horizon=3, today=self.start)
        # With February's paycheck already received, two distinct monthly
        # due dates legitimately draw on the same upcoming paycheck.
        checks[1].status = "received"
        checks[1].save(update_fields=["status"])
        _, rows = self.generate(horizon=3)
        self.assertEqual([row.scheduled_for for row in rows], [date(2027, 1, 31), date(2027, 2, 28)])
        self.assertEqual([row.paycheck_id for row in rows], [checks[0].pk, checks[0].pk])
        self.assertEqual(self.generate(horizon=3), ([], []))

    @patch("budgets.views.user_today", return_value=date(2026, 12, 17))
    def test_existing_overlap_is_neither_rewritten_nor_hidden(self, _today):
        _, rows = self.generate()
        duplicate = self.rent.occurrences.create(
            paycheck=rows[0].paycheck, amount="800.00",
            scheduled_for=date(2026, 12, 31), due_date=date(2026, 12, 31),
        )
        self.rent.next_due_date = duplicate.scheduled_for
        self.rent.save()
        before = list(self.rent.occurrences.values())
        self.assertEqual(self.generate(), ([], []))
        self.assertEqual(list(self.rent.occurrences.values()), before)
        card = self.client.get("/api/dashboard/").data["paychecks"][0]
        self.assertEqual([item["id"] for item in card["occurrences"]], [rows[0].pk, duplicate.pk])
        self.assertEqual(card["planned_total"], Decimal("1600.00"))

    @patch("budgets.views.user_today", return_value=date(2026, 12, 17))
    def test_skipped_monthly_overlap_stays_in_history_only_after_sync(self, _today):
        _, rows = self.generate()
        original = rows[0]
        original.status = ExpenseOccurrence.Status.SKIPPED
        original.save(update_fields=["status"])
        retained = self.rent.occurrences.create(
            paycheck=original.paycheck, amount="800.00",
            scheduled_for=date(2026, 12, 31), due_date=date(2026, 12, 31),
        )
        self.rent.next_due_date = retained.scheduled_for
        self.rent.save()
        self.assertEqual(self.generate(), ([], []))
        card = self.client.get("/api/dashboard/").data["paychecks"][0]
        detail = self.client.get(f"/api/paychecks/{original.paycheck_id}/").data
        self.assertEqual([item["id"] for item in card["occurrences"]], [retained.pk])
        self.assertEqual(card["item_count"], 1)
        self.assertEqual(
            {item["id"]: item["status"] for item in detail["occurrences"]},
            {original.pk: "skipped", retained.pk: "planned"},
        )
        for response in (card, detail):
            self.assertEqual(response["planned_total"], Decimal("800.00"))
            self.assertEqual(response["paid_total"], Decimal("0.00"))
