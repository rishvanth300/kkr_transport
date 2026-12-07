from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import User

from .models import Staff


class StaffInline(admin.StackedInline):
    model = Staff
    extra = 0


class CustomUserAdmin(UserAdmin):
    inlines = [StaffInline]

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        # The Staff inline is saved after the User; if the phone number changed
        # there, update the username used for login to match it.
        staff = getattr(form.instance, "staff_profile", None)
        if staff and staff.phone_number != form.instance.username:
            form.instance.username = staff.phone_number
            form.instance.save(update_fields=["username"])


@admin.register(Staff)
class StaffAdmin(admin.ModelAdmin):
    list_display = ("display_name", "user", "phone_number", "is_active", "created_at")
    search_fields = ("display_name", "user__username", "phone_number")

    def save_model(self, request, obj, form, change):
        """Keep auth_user.username in sync with the phone login identifier."""
        super().save_model(request, obj, form, change)
        if obj.user.username != obj.phone_number:
            obj.user.username = obj.phone_number
            obj.user.save(update_fields=["username"])


admin.site.unregister(User)
admin.site.register(User, CustomUserAdmin)
