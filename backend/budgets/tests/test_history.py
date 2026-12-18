from datetime import date, timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from budgets.models import Expense, ExpenseOccurrence, IncomeProfile, Paycheck


class PaycheckHistoryTests(APITestCase):
    url = "/api/paychecks/history/"
    today = date(2026, 12, 17)

    def setUp(self):
        self.user = get_user_model().objects.create_user(username="viewer")
        self.client.force_login(self.user)
        self.profile = IncomeProfile.objects.create(
            user=self.user, name="Salary", net_amount="3000", next_pay_date=self.today
        )

    def check_for(self, days, profile=None):
        return Paycheck.objects.create(
            income_profile=profile or self.profile, net_amount="750.25",
            pay_date=self.today + timedelta(days=days), group="B" if days % 2 else "A",
        )

    @patch("budgets.views.user_today", return_value=today)
    def test_filter_before_pagination_and_include_today(self, _today):
        for days in range(-12, 3):
            self.check_for(days)
        past = self.client.get(self.url, {"period": "past", "page": 1}).data
        self.assertEqual(past["pages"], 2)
        self.assertEqual(len(past["results"]), 10)
        self.assertEqual(past["results"][0]["pay_date"], "2026-12-16")
        older = self.client.get(self.url, {"period": "past", "page": 2}).data
        self.assertEqual([row["pay_date"] for row in older["results"]], ["2026-12-06", "2026-12-05"])
        upcoming = self.client.get(self.url, {"period": "upcoming"}).data
        self.assertEqual([row["pay_date"] for row in upcoming["results"]],
                         ["2026-12-17", "2026-12-18", "2026-12-19"])
        self.assertEqual(upcoming["today"], self.today.isoformat())
        self.assertEqual(len(self.client.get(self.url).data), 15)

    @patch("budgets.views.user_today", return_value=today)
    def test_all_pages_follow_period_order_without_gaps_or_duplicates(self, _today):
        checks = {day: self.check_for(day) for day in reversed(range(-12, 13)) if day != 0}
        # Two profiles can share a payday at the boundary between pages.
        other_profile = IncomeProfile.objects.create(
            user=self.user, name="Old salary", net_amount="900",
            next_pay_date=self.today, is_active=False,
        )
        same_day = self.check_for(10, other_profile)
        past = [checks[day].pk for day in range(-12, 0)]
        upcoming = [checks[day].pk for day in range(1, 13)]
        upcoming.insert(10, same_day.pk)
        for period, expected in [
            ("all", past + upcoming), ("past", past[::-1]), ("upcoming", upcoming),
        ]:
            with self.subTest(period=period):
                actual = []
                pages = (len(expected) + 9) // 10
                for page in range(1, pages + 1):
                    data = self.client.get(self.url, {"period": period, "page": page}).data
                    self.assertEqual(data["pages"], pages)
                    actual.extend(row["id"] for row in data["results"])
                self.assertEqual(actual, expected)

    def test_empty_invalid_and_foreign_records(self):
        other = get_user_model().objects.create_user(username="other")
        profile = IncomeProfile.objects.create(
            user=other, name="Salary", net_amount="1000", next_pay_date=self.today
        )
        foreign = self.check_for(0, profile)
        self.assertEqual(self.client.get(self.url, {"page": 1, "user": other.pk}).data["results"], [])
        self.assertEqual(self.client.get(f"/api/paychecks/{foreign.pk}/").status_code, 404)
        for params in ({"period": "completed"}, {"page": 0}, {"page": "x"}, {"page": 2}):
            self.assertEqual(self.client.get(self.url, params).status_code, 400)
        self.client.logout()
        self.assertEqual(self.client.get(self.url, {"page": 1}).status_code, 401)

    def test_history_matches_detail_and_dashboard_without_rewriting_payments(self):
        check = self.check_for(-1)
        expense = Expense.objects.create(user=self.user, name="Rent", default_amount="850")
        for i, (amount, status) in enumerate([("800", "paid"), ("1.25", "planned"), ("70", "skipped")]):
            ExpenseOccurrence.objects.create(
                paycheck=check, expense=expense, amount=amount, status=status,
                scheduled_for=check.pay_date + timedelta(days=i),
            )
        before = list(ExpenseOccurrence.objects.values())
        row = self.client.get(self.url, {"page": 1}).data["results"][0]
        detail = self.client.get(f"/api/paychecks/{check.pk}/").data
        dashboard = self.client.get("/api/dashboard/").data["paychecks"][0]
        self.assertNotIn("occurrences", row)
        self.assertEqual(dashboard["item_count"], 2)
        self.assertEqual([item["status"] for item in dashboard["occurrences"]], ["paid", "planned"])
        self.assertEqual(detail["item_count"], 3)
        self.assertEqual(detail["occurrences"][2]["status"], "skipped")
        self.assertEqual(detail["occurrences"][2]["amount"], "70.00")
        for key, value in {"net_amount": "750.25", "paid_total": "800.00",
                           "planned_total": "801.25", "remaining_available": "-51.00"}.items():
            self.assertEqual(str(row[key]), value)
            self.assertEqual(row[key], detail[key])
            self.assertEqual(row[key], dashboard[key])
        self.assertEqual(detail["occurrences"][0]["amount"], "800.00")
        self.assertEqual(before, list(ExpenseOccurrence.objects.values()))
        self.assertEqual(Paycheck.objects.count(), 1)
