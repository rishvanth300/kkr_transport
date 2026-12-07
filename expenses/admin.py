from django.contrib import admin

from .models import PersonalExpense


@admin.register(PersonalExpense)
class PersonalExpenseAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "amount", "expense_date", "payment_method", "super_admin")
    list_filter = ("category", "payment_method", "expense_date")
    search_fields = ("title", "description")

    def has_module_permission(self, request):
        """Personal expenses are Super Admin-only, in admin as well as in views."""
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser and (obj is None or obj.super_admin_id == request.user.pk)

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser and (obj is None or obj.super_admin_id == request.user.pk)

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser:
            return qs.filter(super_admin=request.user)
        return qs.none()
