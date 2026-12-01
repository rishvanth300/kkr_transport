from django.urls import path

from . import views

app_name = "expenses"

urlpatterns = [
    path("", views.expense_tracker, name="tracker"),
    path("add/", views.expense_add, name="add"),
    path("<int:expense_id>/edit/", views.expense_edit, name="edit"),
    path("<int:expense_id>/delete/", views.expense_delete, name="delete"),
]
