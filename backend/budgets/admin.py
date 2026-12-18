
from django.contrib import admin

from .models import (
    IncomeProfile,
    Paycheck,
    Expense,
    ExpenseOccurrence,
)


@admin.register(IncomeProfile)
class IncomeProfileAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "user",
        "net_amount",
        "frequency",
        "next_pay_date",
        "is_active",
    )
    list_filter = ("frequency", "is_active")


@admin.register(Paycheck)
class PaycheckAdmin(admin.ModelAdmin):
    list_display = (
        "pay_date",
        "income_profile",
        "net_amount",
        "group",
        "status",
    )
    list_filter = ("status", "group")


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "default_amount",
        "frequency",
        "default_group",
        "is_recurring",
        "is_variable",
        "is_flexible",
    )
    search_fields = ("name", "category")
    list_filter = (
        "frequency",
        "is_recurring",
        "is_variable",
        "is_flexible",
    )


@admin.register(ExpenseOccurrence)
class ExpenseOccurrenceAdmin(admin.ModelAdmin):
    list_display = (
        "expense",
        "paycheck",
        "amount",
        "due_date",
        "status",
    )
    list_filter = ("status",)
