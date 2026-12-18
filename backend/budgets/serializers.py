from decimal import Decimal

from rest_framework import serializers

from .models import Expense, ExpenseOccurrence, IncomeProfile, Paycheck
from .services.calculations import paycheck_totals
from .services.scheduling import display_status, user_today


class IncomeProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = IncomeProfile
        fields = [
            "id",
            "name",
            "net_amount",
            "frequency",
            "next_pay_date",
            "is_active",
        ]

    def validate_net_amount(self, value):
        if value < Decimal("0.00"):
            raise serializers.ValidationError("Net amount cannot be negative.")
        return value


class ExpenseSerializer(serializers.ModelSerializer):
    paycheck = serializers.PrimaryKeyRelatedField(
        queryset=Paycheck.objects.none(), required=False, write_only=True
    )
    is_temporary = serializers.BooleanField(read_only=True)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        if request and request.user.is_authenticated:
            self.fields["paycheck"].queryset = Paycheck.objects.filter(
                income_profile__user=request.user, status=Paycheck.Status.UPCOMING
            )

    def validate(self, attrs):
        paycheck = attrs.get("paycheck")
        if paycheck:
            if self.instance:
                raise serializers.ValidationError("Move individual occurrences instead.")
            due = attrs.get("next_due_date") or paycheck.pay_date
            if (
                not attrs.get("is_active", True)
                or attrs.get("remaining_payments") == 0
                or (attrs.get("end_date") and due > attrs["end_date"])
            ):
                raise serializers.ValidationError("Expense is outside its payment schedule.")
        return attrs

    class Meta:
        model = Expense
        fields = [
            "id",
            "name",
            "default_amount",
            "paycheck",
            "category",
            "frequency",
            "next_due_date",
            "default_group",
            "is_recurring",
            "is_variable",
            "is_flexible",
            "is_active",
            "is_temporary",
            "end_date",
            "remaining_payments",
            "notes",
        ]

    def validate_default_amount(self, value):
        if value < Decimal("0.00"):
            raise serializers.ValidationError("Amount cannot be negative.")
        return value


def _owned_queryset(field_name, user):
    if field_name == "paycheck":
        return Paycheck.objects.filter(income_profile__user=user)
    if field_name == "expense":
        return Expense.objects.filter(user=user)
    return None


class ExpenseOccurrenceSerializer(serializers.ModelSerializer):
    expense_name = serializers.CharField(source="expense.name", read_only=True)
    category = serializers.CharField(source="expense.category", read_only=True)
    is_variable = serializers.BooleanField(source="expense.is_variable", read_only=True)
    is_flexible = serializers.BooleanField(source="expense.is_flexible", read_only=True)
    is_temporary = serializers.BooleanField(source="expense.is_temporary", read_only=True)
    paycheck_date = serializers.DateField(source="paycheck.pay_date", read_only=True)
    paycheck_group = serializers.CharField(source="paycheck.group", read_only=True)

    class Meta:
        model = ExpenseOccurrence
        fields = [
            "id",
            "expense",
            "expense_name",
            "category",
            "is_variable",
            "is_flexible",
            "is_temporary",
            "paycheck",
            "paycheck_date",
            "paycheck_group",
            "amount",
            "due_date",
            "status",
            "sort_order",
            "paid_at",
        ]
        read_only_fields = ["paid_at"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            return
        for name in ("paycheck", "expense"):
            if name in self.fields:
                self.fields[name].queryset = _owned_queryset(name, user)

    def validate_amount(self, value):
        if value < Decimal("0.00"):
            raise serializers.ValidationError("Amount cannot be negative.")
        return value

    def validate(self, attrs):
        request = self.context["request"]
        expense = attrs.get("expense") or getattr(self.instance, "expense", None)
        paycheck = attrs.get("paycheck") or getattr(self.instance, "paycheck", None)
        if self.instance and expense != self.instance.expense:
            raise serializers.ValidationError({"expense": "Cannot change the expense."})
        if expense and expense.user_id != request.user.id:
            raise serializers.ValidationError({"expense": "Invalid expense."})
        if paycheck and paycheck.income_profile.user_id != request.user.id:
            raise serializers.ValidationError({"paycheck": "Invalid paycheck."})
        if expense and paycheck and expense.user_id != paycheck.income_profile.user_id:
            raise serializers.ValidationError("Invalid expense or paycheck.")
        return attrs

    def update(self, instance, validated_data):
        new_status = validated_data.get("status", instance.status)
        if new_status == ExpenseOccurrence.Status.PAID and instance.status != new_status:
            from django.utils import timezone

            validated_data.setdefault("paid_at", timezone.now())
        elif instance.status == ExpenseOccurrence.Status.PAID and new_status != instance.status:
            validated_data["paid_at"] = None
        return super().update(instance, validated_data)


class ReorderOccurrencesSerializer(serializers.Serializer):
    paycheck = serializers.PrimaryKeyRelatedField(queryset=Paycheck.objects.none())
    order = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=False,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            self.fields["paycheck"].queryset = Paycheck.objects.filter(
                income_profile__user=user
            )


class PaycheckUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Paycheck
        fields = ["id", "net_amount"]

    def validate_net_amount(self, value):
        if value < Decimal("0.00"):
            raise serializers.ValidationError("Net amount cannot be negative.")
        return value


class PaycheckSerializer(serializers.ModelSerializer):
    display_status = serializers.SerializerMethodField()
    planned_total = serializers.SerializerMethodField()
    paid_total = serializers.SerializerMethodField()
    remaining_available = serializers.SerializerMethodField()
    item_count = serializers.SerializerMethodField()
    occurrences = ExpenseOccurrenceSerializer(source="expense_occurrences", many=True, read_only=True)

    class Meta:
        model = Paycheck
        fields = [
            "id",
            "income_profile",
            "pay_date",
            "net_amount",
            "group",
            "status",
            "display_status",
            "received_at",
            "planned_total",
            "paid_total",
            "remaining_available",
            "item_count",
            "occurrences",
        ]
        read_only_fields = [
            "income_profile",
            "pay_date",
            "group",
            "status",
            "received_at",
        ]

    def _today(self):
        request = self.context["request"]
        return user_today(request.user)

    def _totals(self, obj):
        cache = self.context.setdefault("_paycheck_totals", {})
        if obj.pk not in cache:
            cache[obj.pk] = paycheck_totals(obj, list(obj.expense_occurrences.all()))
        return cache[obj.pk]

    def get_display_status(self, obj):
        return display_status(obj, self._today())

    def get_planned_total(self, obj):
        return self._totals(obj)["planned_total"]

    def get_paid_total(self, obj):
        return self._totals(obj)["paid_total"]

    def get_remaining_available(self, obj):
        return self._totals(obj)["remaining_available"]

    def get_item_count(self, obj):
        return self._totals(obj)["item_count"]


class PaycheckHistorySerializer(PaycheckSerializer):
    class Meta(PaycheckSerializer.Meta):
        fields = [
            "id",
            "income_profile",
            "pay_date",
            "net_amount",
            "group",
            "status",
            "display_status",
            "received_at",
            "planned_total",
            "paid_total",
            "remaining_available",
            "item_count",
        ]
