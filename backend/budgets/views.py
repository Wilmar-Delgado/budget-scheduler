from django.core.paginator import InvalidPage, Paginator
from django.db import IntegrityError, transaction
from django.db.models import Prefetch, Q
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import Expense, ExpenseOccurrence, IncomeProfile, Paycheck
from .serializers import (
    ExpenseOccurrenceSerializer,
    ExpenseSerializer,
    IncomeProfileSerializer,
    PaycheckHistorySerializer,
    PaycheckSerializer,
    PaycheckUpdateSerializer,
    ReorderOccurrencesSerializer,
)
from .services.calculations import combined_remaining, paycheck_totals
from .services.scheduling import ensure_schedule, extends_schedule, sync_occurrences, user_today


def active_income_profile(user):
    # Expenses are user-wide. Never guess which income funds them.
    try:
        return IncomeProfile.objects.get(user=user, is_active=True)
    except IncomeProfile.DoesNotExist:
        return None
    except IncomeProfile.MultipleObjectsReturned:
        raise ValidationError("Multiple active income profiles. Keep one active to schedule expenses.")


def paycheck_queryset(user, *, include_skipped=True):
    occurrences = ExpenseOccurrence.objects.filter(expense__user=user).select_related("expense")
    if not include_skipped:
        occurrences = occurrences.exclude(status=ExpenseOccurrence.Status.SKIPPED)
    return (
        Paycheck.objects.filter(income_profile__user=user)
        .select_related("income_profile")
        .prefetch_related(Prefetch(
            "expense_occurrences",
            queryset=occurrences,
        ))
    )


class IncomeProfileViewSet(viewsets.ModelViewSet):
    serializer_class = IncomeProfileSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        return IncomeProfile.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class ExpenseViewSet(viewsets.ModelViewSet):
    serializer_class = ExpenseSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        queryset = Expense.objects.filter(user=self.request.user)
        search = self.request.query_params.get("search")
        if search:
            queryset = queryset.filter(name__icontains=search)
        characteristic = self.request.query_params.get("characteristic")
        if characteristic == "recurring":
            queryset = queryset.filter(is_recurring=True)
        elif characteristic == "temporary":
            queryset = queryset.filter(
                Q(is_recurring=False)
                | Q(remaining_payments__isnull=False)
                | Q(end_date__isnull=False)
                | Q(frequency=Expense.Frequency.ONCE)
            ).distinct()
        elif characteristic == "variable":
            queryset = queryset.filter(is_variable=True)
        elif characteristic == "flexible":
            queryset = queryset.filter(is_flexible=True)
        return queryset

    @transaction.atomic
    def perform_create(self, serializer):
        profile = active_income_profile(self.request.user)
        paycheck = serializer.validated_data.pop("paycheck", None)
        if paycheck and paycheck.income_profile != profile:
            raise ValidationError({"paycheck": "Select an active income profile's paycheck."})
        expense = serializer.save(user=self.request.user)
        if paycheck:
            due = expense.next_due_date or paycheck.pay_date
            per_paycheck = expense.frequency == Expense.Frequency.PER_PAYCHECK
            ExpenseOccurrence.objects.create(
                expense=expense,
                paycheck=paycheck,
                amount=expense.default_amount,
                due_date=due,
                scheduled_for=paycheck.pay_date if per_paycheck else due,
                sort_order=paycheck.expense_occurrences.count(),
            )
        elif profile:
            ensure_schedule(profile)

    @transaction.atomic
    def perform_update(self, serializer):
        # Re-read under lock so concurrent edits compare against the committed limits.
        serializer.instance = self.get_queryset().select_for_update().get(pk=serializer.instance.pk)
        extend = extends_schedule(serializer.instance, serializer.validated_data)
        expense = serializer.save()
        if extend:
            profile = active_income_profile(self.request.user)
            if profile is not None:
                sync_occurrences(profile, edited_expense=expense)

    @action(detail=True, methods=["post"])
    def archive(self, request, pk=None):
        expense = self.get_object()
        expense.is_active = False
        expense.save(update_fields=["is_active"])
        return Response(self.get_serializer(expense).data)


class PaycheckViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = PaycheckSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return paycheck_queryset(self.request.user)

    @action(detail=False, methods=["post"])
    def generate(self, request):
        profile = active_income_profile(request.user)
        if profile is None:
            raise ValidationError("An active income profile is required.")
        created_paychecks, created_occurrences = ensure_schedule(profile)
        paychecks = self.get_queryset().filter(income_profile=profile).order_by("pay_date")
        return Response(
            {
                "created_paychecks": len(created_paychecks),
                "created_occurrences": len(created_occurrences),
                "paychecks": PaycheckSerializer(
                    paychecks,
                    many=True,
                    context={"request": request},
                ).data,
            }
        )

    @action(detail=True, methods=["post"], url_path="confirm-received")
    def confirm_received(self, request, pk=None):
        paycheck = self.get_object()
        paycheck.status = Paycheck.Status.RECEIVED
        paycheck.received_at = timezone.now()
        paycheck.save(update_fields=["status", "received_at"])
        return Response(self.get_serializer(paycheck).data)

    @action(detail=True, methods=["patch"], url_path="net-amount")
    def update_net_amount(self, request, pk=None):
        paycheck = self.get_object()
        serializer = PaycheckUpdateSerializer(
            paycheck, data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        paycheck = self.get_queryset().get(pk=paycheck.pk)
        return Response(PaycheckSerializer(paycheck, context={"request": request}).data)

    @action(detail=False, methods=["get"])
    def history(self, request):
        queryset = self.get_queryset().order_by("-pay_date", "-pk")
        params = request.query_params
        context = {"request": request}
        # Preserve the original list contract for callers without timeline parameters.
        if "page" not in params and "period" not in params:
            return Response(PaycheckHistorySerializer(queryset, many=True, context=context).data)

        today = user_today(request.user)
        period = params.get("period", "all")
        if period == "past":
            queryset = queryset.filter(pay_date__lt=today)
        elif period == "upcoming":
            queryset = queryset.filter(pay_date__gte=today)
        elif period != "all":
            raise ValidationError({"period": "Choose all, past or upcoming."})

        if period != "past":
            queryset = queryset.order_by("pay_date", "pk")
        paginator = Paginator(queryset, 10)
        try:
            page = paginator.page(params.get("page", 1))
        except InvalidPage as exc:
            raise ValidationError({"page": "Invalid history page."}) from exc
        return Response({
            "today": today.isoformat(),
            "pages": paginator.num_pages,
            "results": PaycheckHistorySerializer(page.object_list, many=True, context=context).data,
        })


class ExpenseOccurrenceViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = ExpenseOccurrenceSerializer
    permission_classes = [IsAuthenticated]

    def perform_update(self, serializer):
        try:
            with transaction.atomic():
                serializer.save()
        except IntegrityError as exc:
            raise ValidationError(
                "That scheduled payment already exists."
            ) from exc

    def get_queryset(self):
        queryset = (
            ExpenseOccurrence.objects.filter(
                expense__user=self.request.user, paycheck__income_profile__user=self.request.user
            )
            .select_related("expense", "paycheck", "paycheck__income_profile")
        )
        paycheck_id = self.request.query_params.get("paycheck")
        if paycheck_id:
            queryset = queryset.filter(paycheck_id=paycheck_id)
        return queryset

    @action(detail=False, methods=["post"])
    def reorder(self, request):
        serializer = ReorderOccurrencesSerializer(
            data=request.data,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        paycheck = serializer.validated_data["paycheck"]
        order = serializer.validated_data["order"]
        occurrences = {
            occurrence.id: occurrence
            for occurrence in ExpenseOccurrence.objects.filter(
                paycheck=paycheck,
                expense__user=request.user,
                id__in=order,
            )
        }
        if set(occurrences) != set(order):
            raise ValidationError(
                {"order": "All occurrence IDs must belong to the selected paycheck."}
            )
        with transaction.atomic():
            for index, occurrence_id in enumerate(order):
                occurrence = occurrences[occurrence_id]
                if occurrence.sort_order != index:
                    occurrence.sort_order = index
                    occurrence.save(update_fields=["sort_order"])
        return Response(ExpenseOccurrenceSerializer(
            self.get_queryset().filter(paycheck=paycheck),
            many=True,
            context={"request": request},
        ).data)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def dashboard(request):
    profile = active_income_profile(request.user)
    if profile is None:
        return Response(
            {
                "income_profile": None,
                "paychecks": [],
                "combined_remaining": "0.00",
                "healthy": True,
                "offset": 0,
                "has_previous": False,
                "has_next": False,
                "next_payday": None,
            }
        )

    today = user_today(request.user)
    paychecks = list(
        paycheck_queryset(request.user, include_skipped=False)
        .filter(income_profile=profile)
        .order_by("pay_date")
    )
    try:
        offset = int(request.query_params.get("offset", 0))
    except (TypeError, ValueError):
        offset = 0

    start_index = 0
    for index, paycheck in enumerate(paychecks):
        if paycheck.pay_date >= today:
            start_index = index
            break
    else:
        start_index = max(len(paychecks) - 2, 0)
    last_start = max(len(paychecks) - 2, 0)
    start_index = min(start_index, last_start)
    window_start = max(0, min(start_index + offset, last_start))
    window = paychecks[window_start : window_start + 2]
    serialized = PaycheckSerializer(
        window, many=True, context={"request": request}
    ).data
    totals = [
        {
            "remaining_available": paycheck_totals(item)["remaining_available"],
        }
        for item in window
    ]
    remaining = combined_remaining(totals)
    next_payday = next((item for item in paychecks if item.pay_date >= today), None)
    return Response(
        {
            "income_profile": IncomeProfileSerializer(profile).data,
            "paychecks": serialized,
            "combined_remaining": remaining,
            "healthy": remaining >= 0,
            "offset": window_start - start_index,
            "has_previous": window_start > 0,
            "has_next": window_start + 2 < len(paychecks),
            "next_payday": (
                {
                    "id": next_payday.id,
                    "pay_date": next_payday.pay_date,
                }
                if next_payday
                else None
            ),
        }
    )
