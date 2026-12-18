from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from budgets.models import Expense, ExpenseOccurrence, IncomeProfile, Paycheck
from budgets.services.scheduling import ensure_schedule

User = get_user_model()


class OwnershipIsolationTests(APITestCase):
    def setUp(self):
        self.password = "owner-pass-123"
        self.user_a = User.objects.create_user(username="user_a", password=self.password)
        self.user_b = User.objects.create_user(username="user_b", password=self.password)
        self.profile_a = IncomeProfile.objects.create(
            user=self.user_a,
            name="A Studio",
            net_amount=Decimal("2500.00"),
            frequency=IncomeProfile.Frequency.BIWEEKLY,
            next_pay_date=date(2026, 11, 25),
        )
        self.profile_b = IncomeProfile.objects.create(
            user=self.user_b,
            name="B Studio",
            net_amount=Decimal("3000.00"),
            frequency=IncomeProfile.Frequency.BIWEEKLY,
            next_pay_date=date(2026, 11, 25),
        )
        ensure_schedule(self.profile_a, today=date(2026, 11, 17))
        ensure_schedule(self.profile_b, today=date(2026, 11, 17))
        self.expense_a = Expense.objects.create(
            user=self.user_a,
            name="Rent",
            default_amount=Decimal("800.00"),
            category="Housing",
            frequency=Expense.Frequency.MONTHLY,
            default_group=Paycheck.Group.A,
        )
        self.expense_b = Expense.objects.create(
            user=self.user_b,
            name="Secret Rent",
            default_amount=Decimal("900.00"),
            frequency=Expense.Frequency.MONTHLY,
            default_group=Paycheck.Group.A,
        )
        ensure_schedule(self.profile_a, today=date(2026, 11, 17))
        ensure_schedule(self.profile_b, today=date(2026, 11, 17))
        self.paycheck_b = Paycheck.objects.filter(income_profile=self.profile_b).earliest("pay_date")
        self.occurrence_b = ExpenseOccurrence.objects.filter(expense=self.expense_b).first()

    def test_unauthenticated_requests_are_rejected(self):
        endpoints = [
            "/api/income-profiles/",
            "/api/expenses/",
            "/api/paychecks/",
            "/api/expense-occurrences/",
            "/api/dashboard/",
            "/api/paychecks/history/",
        ]
        for url in endpoints:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 401, url)

    def test_user_cannot_list_another_users_income_profiles(self):
        self.client.force_login(self.user_a)
        response = self.client.get("/api/income-profiles/")
        ids = {item["id"] for item in response.data}
        self.assertIn(self.profile_a.id, ids)
        self.assertNotIn(self.profile_b.id, ids)

    def test_user_cannot_retrieve_another_users_paycheck(self):
        self.client.force_login(self.user_a)
        response = self.client.get(f"/api/paychecks/{self.paycheck_b.id}/")
        self.assertEqual(response.status_code, 404)

    def test_user_cannot_modify_or_archive_another_users_expense(self):
        self.client.force_login(self.user_a)
        patch = self.client.patch(
            f"/api/expenses/{self.expense_b.id}/",
            {"name": "Hacked"},
            format="json",
        )
        archive = self.client.post(f"/api/expenses/{self.expense_b.id}/archive/")
        self.assertEqual(patch.status_code, 404)
        self.assertEqual(archive.status_code, 404)
        self.expense_b.refresh_from_db()
        self.assertEqual(self.expense_b.name, "Secret Rent")
        self.assertTrue(self.expense_b.is_active)

    def test_user_cannot_assign_expense_to_another_users_paycheck(self):
        self.client.force_login(self.user_a)
        occurrence = ExpenseOccurrence.objects.filter(expense=self.expense_a).first()
        response = self.client.patch(
            f"/api/expense-occurrences/{occurrence.id}/",
            {"paycheck": self.paycheck_b.id},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertNotIn("belong", str(response.data).lower())
        self.assertNotIn("secret", str(response.data).lower())
        occurrence.refresh_from_db()
        self.assertNotEqual(occurrence.paycheck_id, self.paycheck_b.id)

    def test_reorder_hides_another_users_paycheck_id(self):
        self.client.force_login(self.user_a)
        missing = self.client.post(
            "/api/expense-occurrences/reorder/",
            {"paycheck": 999999, "order": [1]},
            format="json",
        )
        foreign = self.client.post(
            "/api/expense-occurrences/reorder/",
            {"paycheck": self.paycheck_b.id, "order": [1]},
            format="json",
        )
        self.assertEqual(missing.status_code, 400)
        self.assertEqual(foreign.status_code, 400)
        self.assertIn("does not exist", str(missing.data))
        self.assertIn("does not exist", str(foreign.data))
        self.assertNotIn("belong", str(foreign.data).lower())

    def test_user_cannot_access_another_users_summaries_or_guessed_ids(self):
        self.client.force_login(self.user_a)
        dashboard = self.client.get("/api/dashboard/")
        names = []
        for paycheck in dashboard.data["paychecks"]:
            names.extend(item["expense_name"] for item in paycheck["occurrences"])
        self.assertNotIn("Secret Rent", names)
        guessed = self.client.get(f"/api/expense-occurrences/{self.occurrence_b.id}/")
        self.assertEqual(guessed.status_code, 404)
        history = self.client.get("/api/paychecks/history/")
        history_ids = {item["id"] for item in history.data}
        self.assertNotIn(self.paycheck_b.id, history_ids)

    def test_foreign_paycheck_creation_and_occurrence_update_are_rejected(self):
        self.client.force_login(self.user_a)
        response = self.client.post("/api/expenses/", {
            "name": "Rejected", "default_amount": "75.00", "paycheck": self.paycheck_b.pk,
        }, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Expense.objects.filter(name="Rejected").exists())
        response = self.client.patch(
            f"/api/expense-occurrences/{self.occurrence_b.pk}/",
            {"status": "paid"}, format="json",
        )
        self.assertEqual(response.status_code, 404)
        self.occurrence_b.refresh_from_db()
        self.assertEqual(self.occurrence_b.status, "planned")
