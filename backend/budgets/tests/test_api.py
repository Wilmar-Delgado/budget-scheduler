from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from budgets.models import Expense, ExpenseOccurrence, IncomeProfile, Paycheck
from budgets.services.calculations import paycheck_totals
from budgets.services.scheduling import ensure_schedule

User = get_user_model()


class BudgetApiTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="planner", password="pass12345")
        self.client.force_login(self.user)
        self.profile = IncomeProfile.objects.create(
            user=self.user,
            name="Northstar Studio",
            net_amount=Decimal("2500.00"),
            frequency=IncomeProfile.Frequency.BIWEEKLY,
            next_pay_date=date(2026, 11, 25),
        )

    def test_income_crud_and_validation(self):
        listing = self.client.get("/api/income-profiles/")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.data[0]["name"], "Northstar Studio")
        created = self.client.post(
            "/api/income-profiles/",
            {
                "name": "Side gig",
                "net_amount": "-1.00",
                "frequency": "weekly",
                "next_pay_date": "2026-12-01",
            },
            format="json",
        )
        self.assertEqual(created.status_code, 400)
        updated = self.client.patch(
            f"/api/income-profiles/{self.profile.id}/",
            {"name": "Primary salary"},
            format="json",
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.data["name"], "Primary salary")

    def test_expense_crud_archive_and_filters(self):
        created = self.client.post(
            "/api/expenses/",
            {
                "name": "Phone",
                "default_amount": "93.40",
                "category": "Utilities",
                "frequency": "monthly",
                "default_group": "A",
                "is_recurring": True,
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201)
        expense_id = created.data["id"]
        listed = self.client.get("/api/expenses/?search=pho&characteristic=recurring")
        self.assertEqual(len(listed.data), 1)
        archived = self.client.post(f"/api/expenses/{expense_id}/archive/")
        self.assertFalse(archived.data["is_active"])

    def test_dashboard_totals_and_occurrence_updates(self):
        Expense.objects.create(
            user=self.user,
            name="Rent",
            default_amount=Decimal("800.00"),
            category="Housing",
            frequency=Expense.Frequency.MONTHLY,
            default_group=Paycheck.Group.A,
        )
        Expense.objects.create(
            user=self.user,
            name="Groceries",
            default_amount=Decimal("150.00"),
            category="Food",
            frequency=Expense.Frequency.PER_PAYCHECK,
            is_variable=True,
        )
        anchor = date.today() + timedelta(days=3)
        self.profile.next_pay_date = anchor
        self.profile.save(update_fields=["next_pay_date"])
        empty = self.client.get("/api/dashboard/")
        self.assertEqual(empty.status_code, 200)
        self.assertEqual(empty.data["paychecks"], [])
        self.assertEqual(Paycheck.objects.filter(income_profile=self.profile).count(), 0)
        generated = self.client.post("/api/paychecks/generate/")
        self.assertEqual(generated.status_code, 200)
        self.assertGreater(generated.data["created_paychecks"], 0)
        dashboard = self.client.get("/api/dashboard/")
        self.assertEqual(dashboard.status_code, 200)
        self.assertEqual(len(dashboard.data["paychecks"]), 2)
        first = dashboard.data["paychecks"][0]
        self.assertEqual(first["pay_date"], anchor.isoformat())
        self.assertEqual(first["group"], "A")
        self.assertEqual(Decimal(first["planned_total"]), Decimal("950.00"))
        self.assertEqual(Decimal(first["remaining_available"]), Decimal("1550.00"))
        occurrence_id = first["occurrences"][0]["id"]
        paid = self.client.patch(
            f"/api/expense-occurrences/{occurrence_id}/",
            {"status": "paid"},
            format="json",
        )
        self.assertEqual(paid.status_code, 200)
        self.assertEqual(paid.data["status"], "paid")
        self.assertIsNotNone(paid.data["paid_at"])
        refreshed = self.client.get("/api/dashboard/")
        planned = Decimal(refreshed.data["paychecks"][0]["planned_total"])
        paid_total = Decimal(refreshed.data["paychecks"][0]["paid_total"])
        remaining = Decimal(refreshed.data["paychecks"][0]["remaining_available"])
        self.assertEqual(planned, Decimal("950.00"))
        self.assertGreater(paid_total, Decimal("0.00"))
        self.assertEqual(remaining, Decimal("2500.00") - planned)

    def test_reassign_reorder_and_history(self):
        ensure_schedule(self.profile, today=date(2026, 11, 17))
        expense = Expense.objects.create(
            user=self.user,
            name="Loan",
            default_amount=Decimal("87.47"),
            frequency=Expense.Frequency.MONTHLY,
            default_group=Paycheck.Group.A,
        )
        ensure_schedule(self.profile, today=date(2026, 11, 17))
        first, second = list(self.profile.paychecks.order_by("pay_date")[:2])
        occurrence = ExpenseOccurrence.objects.get(expense=expense, paycheck=first)
        moved = self.client.patch(
            f"/api/expense-occurrences/{occurrence.id}/",
            {"paycheck": second.id, "amount": "90.00"},
            format="json",
        )
        self.assertEqual(moved.status_code, 200)
        occurrence.refresh_from_db()
        self.assertEqual(occurrence.paycheck_id, second.id)
        self.assertEqual(occurrence.amount, Decimal("90.00"))
        other = Expense.objects.create(
            user=self.user,
            name="Phone",
            default_amount=Decimal("10.00"),
            frequency=Expense.Frequency.ONCE,
            is_recurring=False,
            default_group=Paycheck.Group.B,
        )
        ensure_schedule(self.profile, today=date(2026, 11, 17))
        ids = list(
            ExpenseOccurrence.objects.filter(paycheck=second)
            .order_by("sort_order", "id")
            .values_list("id", flat=True)
        )
        reordered = self.client.post(
            "/api/expense-occurrences/reorder/",
            {"paycheck": second.id, "order": list(reversed(ids))},
            format="json",
        )
        self.assertEqual(reordered.status_code, 200)
        before = Paycheck.objects.filter(income_profile=self.profile).count()
        history = self.client.get("/api/paychecks/history/")
        self.assertGreaterEqual(len(history.data), 2)
        self.assertEqual(
            Paycheck.objects.filter(income_profile=self.profile).count(),
            before,
        )
        confirm = self.client.post(f"/api/paychecks/{first.id}/confirm-received/")
        self.assertEqual(confirm.data["status"], "received")
        amount = self.client.patch(
            f"/api/paychecks/{first.id}/net-amount/",
            {"net_amount": "2400.00"},
            format="json",
        )
        self.assertEqual(Decimal(amount.data["net_amount"]), Decimal("2400.00"))
        self.assertTrue(ExpenseOccurrence.objects.filter(expense=other).exists())

    def test_paid_expenses_are_not_subtracted_twice(self):
        paycheck = Paycheck.objects.create(
            income_profile=self.profile,
            pay_date=date(2026, 11, 25),
            net_amount=Decimal("2500.00"),
            group=Paycheck.Group.A,
        )
        expense = Expense.objects.create(
            user=self.user,
            name="Rent",
            default_amount=Decimal("800.00"),
        )
        ExpenseOccurrence.objects.create(
            expense=expense,
            paycheck=paycheck,
            amount=Decimal("800.00"),
            status=ExpenseOccurrence.Status.PAID,
        )
        totals = paycheck_totals(paycheck)
        self.assertEqual(totals["planned_total"], Decimal("800.00"))
        self.assertEqual(totals["paid_total"], Decimal("800.00"))
        self.assertEqual(totals["remaining_available"], Decimal("1700.00"))

    def test_ambiguous_profiles_and_inactive_history(self):
        other = IncomeProfile.objects.create(
            user=self.user, name="Other", net_amount="100.00",
            next_pay_date=self.profile.next_pay_date,
        )
        old = Paycheck.objects.create(
            income_profile=other, pay_date=other.next_pay_date, group="A", net_amount="100.00",
        )
        self.assertEqual(self.client.get("/api/dashboard/").status_code, 400)
        self.assertEqual(self.client.post("/api/paychecks/generate/").status_code, 400)
        self.assertFalse(self.profile.paychecks.exists())
        other.is_active = False
        other.save()
        self.assertEqual(self.client.get("/api/dashboard/").data["paychecks"], [])
        generated = self.client.post("/api/paychecks/generate/")
        self.assertEqual(generated.status_code, 200)
        self.assertNotIn(old.pk, [p["id"] for p in generated.data["paychecks"]])

    def test_dashboard_offsets_match_navigation_without_writes(self):
        from unittest.mock import patch

        start = self.profile.next_pay_date
        ensure_schedule(self.profile, today=start, horizon=5)
        with patch("budgets.views.user_today", return_value=start + timedelta(days=28)):
            for offset, actual, previous, following in [
                (-9, -2, False, True), (-1, -1, True, True),
                (0, 0, True, True), (1, 1, True, False), (9, 1, True, False),
            ]:
                data = self.client.get("/api/dashboard/", {"offset": offset}).data
                self.assertEqual(data["offset"], actual)
                self.assertEqual(data["has_previous"], previous)
                self.assertEqual(data["has_next"], following)
                expected = start + timedelta(days=14 * (2 + actual))
                self.assertEqual(data["paychecks"][0]["pay_date"], expected.isoformat())
        self.assertEqual(self.profile.paychecks.count(), 5)

    def test_creation_rolls_back_when_scheduling_fails(self):
        from unittest.mock import patch
        from rest_framework.exceptions import ValidationError

        with patch("budgets.views.ensure_schedule", side_effect=ValidationError("Failed")):
            response = self.client.post("/api/expenses/", {"name": "Bill", "default_amount": "1.20"})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Expense.objects.exists())
        self.assertFalse(ExpenseOccurrence.objects.exists())

    def test_variable_reassignment_preserves_slot_paid_timestamp_and_totals(self):
        expense = Expense.objects.create(
            user=self.user, name="Food", default_amount="10.25", is_variable=True,
            frequency="weekly", next_due_date=self.profile.next_pay_date,
        )
        start = self.profile.next_pay_date
        checks, _ = ensure_schedule(self.profile, today=start, horizon=2)
        row = expense.occurrences.get(due_date=start)
        url = f"/api/expense-occurrences/{row.pk}/"
        moved = self.client.patch(url, {
            "amount": "12.34", "paycheck": checks[1].pk, "status": "paid",
        }, format="json")
        self.assertEqual(moved.status_code, 200)
        edited = self.client.patch(url, {"due_date": "2026-11-26"}, format="json")
        self.assertEqual(edited.data["paid_at"], moved.data["paid_at"])
        self.assertEqual(ensure_schedule(self.profile, today=start, horizon=2), ([], []))
        totals = paycheck_totals(checks[1])
        self.assertEqual(totals["paid_total"], Decimal("12.34"))
        self.assertEqual(totals["planned_total"], Decimal("22.59"))
        self.assertEqual(totals["remaining_available"], Decimal("2477.41"))
