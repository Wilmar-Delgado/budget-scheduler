from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    ExpenseOccurrenceViewSet,
    ExpenseViewSet,
    IncomeProfileViewSet,
    PaycheckViewSet,
    dashboard,
)

router = DefaultRouter()
router.register(r"income-profiles", IncomeProfileViewSet, basename="income-profile")
router.register(r"expenses", ExpenseViewSet, basename="expense")
router.register(r"paychecks", PaycheckViewSet, basename="paycheck")
router.register(
    r"expense-occurrences",
    ExpenseOccurrenceViewSet,
    basename="expense-occurrence",
)

urlpatterns = [
    path("dashboard/", dashboard, name="dashboard"),
    path("", include(router.urls)),
]
