from django.conf import settings
from django.db import models


class IncomeProfile(models.Model):
    class Frequency(models.TextChoices):
        WEEKLY = "weekly", "Weekly"
        BIWEEKLY = "biweekly", "Biweekly"
        SEMIMONTHLY = "semimonthly", "Semi-monthly"
        MONTHLY = "monthly", "Monthly"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="income_profiles",
    )
    name = models.CharField(max_length=100)
    net_amount = models.DecimalField(max_digits=10, decimal_places=2)
    frequency = models.CharField(
        max_length=20,
        choices=Frequency.choices,
        default=Frequency.BIWEEKLY,
    )
    next_pay_date = models.DateField()
    is_active = models.BooleanField(default=True)

    class Meta:
        indexes = [
            models.Index(fields=["user", "is_active"]),
        ]

    def __str__(self):
        return self.name


class Paycheck(models.Model):
    class Status(models.TextChoices):
        UPCOMING = "upcoming", "Upcoming"
        RECEIVED = "received", "Received"

    class Group(models.TextChoices):
        A = "A", "Group A"
        B = "B", "Group B"

    income_profile = models.ForeignKey(
        IncomeProfile,
        on_delete=models.CASCADE,
        related_name="paychecks",
    )
    pay_date = models.DateField()
    net_amount = models.DecimalField(max_digits=10, decimal_places=2)
    group = models.CharField(max_length=1, choices=Group.choices)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.UPCOMING,
    )
    received_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["pay_date"]
        constraints = [
            models.UniqueConstraint(
                fields=["income_profile", "pay_date"],
                name="unique_income_pay_date",
            ),
        ]
        indexes = [
            models.Index(fields=["income_profile", "pay_date"]),
            models.Index(fields=["status"]),
        ]

    def __str__(self):
        return f"{self.pay_date} - {self.group}"


class Expense(models.Model):
    class Frequency(models.TextChoices):
        ONCE = "once", "One-time"
        WEEKLY = "weekly", "Weekly"
        BIWEEKLY = "biweekly", "Biweekly"
        MONTHLY = "monthly", "Monthly"
        PER_PAYCHECK = "per_paycheck", "Every paycheck"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="expenses",
    )
    name = models.CharField(max_length=150)
    default_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
    )
    category = models.CharField(max_length=100, blank=True)
    frequency = models.CharField(
        max_length=20,
        choices=Frequency.choices,
        default=Frequency.MONTHLY,
    )
    next_due_date = models.DateField(null=True, blank=True)
    default_group = models.CharField(
        max_length=1,
        choices=Paycheck.Group.choices,
        default=Paycheck.Group.A,
    )

    is_recurring = models.BooleanField(default=True)
    is_variable = models.BooleanField(default=False)
    is_flexible = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    end_date = models.DateField(null=True, blank=True)
    remaining_payments = models.PositiveIntegerField(
        null=True,
        blank=True,
    )
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["name"]
        indexes = [
            models.Index(fields=["user", "is_active"]),
        ]

    @property
    def is_temporary(self):
        return (
            self.frequency == self.Frequency.ONCE
            or self.end_date is not None
            or self.remaining_payments is not None
            or not self.is_recurring
        )

    def __str__(self):
        return self.name


class ExpenseOccurrence(models.Model):
    class Status(models.TextChoices):
        PLANNED = "planned", "Planned"
        PAID = "paid", "Paid"
        SKIPPED = "skipped", "Skipped"

    expense = models.ForeignKey(
        Expense,
        on_delete=models.PROTECT,
        related_name="occurrences",
    )
    paycheck = models.ForeignKey(
        Paycheck,
        on_delete=models.PROTECT,
        related_name="expense_occurrences",
    )

    amount = models.DecimalField(max_digits=10, decimal_places=2)
    due_date = models.DateField(null=True, blank=True)
    # Original recurrence slot stays fixed when a user edits or moves a payment.
    scheduled_for = models.DateField(null=True, editable=False)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PLANNED,
    )
    sort_order = models.PositiveIntegerField(default=0)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["sort_order", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["expense", "scheduled_for"],
                name="unique_expense_schedule_date",
            ),
        ]
        indexes = [
            models.Index(fields=["paycheck", "sort_order"]),
            models.Index(fields=["status"]),
        ]

    def __str__(self):
        return f"{self.expense.name} - {self.paycheck.pay_date}"
