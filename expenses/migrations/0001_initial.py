# Generated for Personal Expense Tracker module
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="PersonalExpense",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=200, verbose_name="Expense Title")),
                ("category", models.CharField(choices=[("food", "Food"), ("travel", "Travel"), ("shopping", "Shopping"), ("personal_bills", "Personal Bills"), ("entertainment", "Entertainment"), ("accommodation", "Accommodation"), ("other", "Other")], max_length=30)),
                ("amount", models.DecimalField(decimal_places=2, max_digits=12)),
                ("expense_date", models.DateField(verbose_name="Expense Date")),
                ("payment_method", models.CharField(choices=[("cash", "Cash"), ("bank", "Bank Transfer"), ("upi", "UPI"), ("card", "Card"), ("cheque", "Cheque"), ("other", "Other")], max_length=20)),
                ("description", models.TextField(blank=True, verbose_name="Description / Notes")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("super_admin", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="personal_expenses", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ["-expense_date", "-id"],
            },
        ),
        migrations.AddIndex(
            model_name="personalexpense",
            index=models.Index(fields=["super_admin", "expense_date"], name="expenses_pe_sa_date_idx"),
        ),
        migrations.AddIndex(
            model_name="personalexpense",
            index=models.Index(fields=["expense_date"], name="expenses_pe_date_idx"),
        ),
        migrations.AddIndex(
            model_name="personalexpense",
            index=models.Index(fields=["category"], name="expenses_pe_cat_idx"),
        ),
    ]
