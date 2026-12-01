from django.contrib import admin

from .models import PersonalExpense


@admin.register(PersonalExpense)
class PersonalExpenseAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "amount", "expense_date", "payment_method", "super_admin")
    list_filter = ("category", "payment_method", "expense_date")
    search_fields = ("title", "description")
