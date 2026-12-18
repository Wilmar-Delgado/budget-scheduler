from django.conf import settings
from django.db import models


class UserPreference(models.Model):
    class Currency(models.TextChoices):
        CAD = "CAD", "CAD - Canadian Dollar"
        USD = "USD", "USD - US Dollar"

    class DateFormat(models.TextChoices):
        LONG = "MMMM D, YYYY", "MMMM D, YYYY"
        ISO = "YYYY-MM-DD", "YYYY-MM-DD"
        US = "MM/DD/YYYY", "MM/DD/YYYY"

    class Theme(models.TextChoices):
        MIDNIGHT_BURGUNDY = "midnight_burgundy", "Midnight Burgundy"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="preference",
    )
    display_name = models.CharField(max_length=150, blank=True)
    currency = models.CharField(
        max_length=3,
        choices=Currency.choices,
        default=Currency.CAD,
    )
    date_format = models.CharField(
        max_length=32,
        choices=DateFormat.choices,
        default=DateFormat.LONG,
    )
    timezone = models.CharField(max_length=64, default="America/Winnipeg")
    theme = models.CharField(
        max_length=40,
        choices=Theme.choices,
        default=Theme.MIDNIGHT_BURGUNDY,
    )

    def __str__(self):
        return f"Preferences for {self.user}"
