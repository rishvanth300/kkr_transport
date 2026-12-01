from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class PersonalExpense(models.Model):
    """Super Admin personal expense record (kept separate from company operations)."""

    CATEGORY_CHOICES = [
        ("food", "Food"),
        ("travel", "Travel"),
        ("shopping", "Shopping"),
        ("personal_bills", "Personal Bills"),
        ("entertainment", "Entertainment"),
        ("accommodation", "Accommodation"),
        ("other", "Other"),
    ]

    PAYMENT_METHOD_CHOICES = [
        ("cash", "Cash"),
        ("bank", "Bank Transfer"),
        ("upi", "UPI"),
        ("card", "Card"),
        ("cheque", "Cheque"),
        ("other", "Other"),
    ]

    super_admin = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="personal_expenses",
    )
    title = models.CharField("Expense Title", max_length=200)
    category = models.CharField(max_length=30, choices=CATEGORY_CHOICES)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    expense_date = models.DateField("Expense Date")
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHOD_CHOICES)
    description = models.TextField("Description / Notes", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-expense_date", "-id"]
        indexes = [
            models.Index(fields=["super_admin", "expense_date"]),
            models.Index(fields=["expense_date"]),
            models.Index(fields=["category"]),
        ]

    def __str__(self):
        return f"{self.title} ({self.amount})"

    def clean(self):
        errors = {}
        if not (self.title or "").strip():
            errors["title"] = "Expense title is required."
        if self.amount is None or self.amount <= Decimal("0.00"):
            errors["amount"] = "Amount must be greater than zero."
        if errors:
            raise ValidationError(errors)
