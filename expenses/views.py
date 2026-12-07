import calendar
import json
from functools import wraps
from datetime import date, timedelta
from decimal import Decimal

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Sum
from django.db.models.functions import Coalesce, TruncMonth
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from dashboard.services import get_trip_financial_metrics

from .forms import PersonalExpenseForm
from .models import PersonalExpense


def superadmin_required(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect("accounts:login")
        if not request.user.is_superuser:
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return wrapped


def _parse_date(val):
    if not val:
        return None
    try:
        return date.fromisoformat(val)
    except Exception:
        return None


def _base_qs(request):
    # Super Admin-only module; scope to the current super admin's records.
    return PersonalExpense.objects.filter(super_admin=request.user)


def _operational_profit():
    # Use existing company operational profit (trip revenue - trip expenses). Unchanged.
    metrics = get_trip_financial_metrics()
    return metrics.get("total_profit") or Decimal("0.00")


@superadmin_required
@never_cache
def expense_tracker(request):
    qs = _base_qs(request)
    today = timezone.localdate()

    date_from = _parse_date(request.GET.get("date_from"))
    date_to = _parse_date(request.GET.get("date_to"))
    category = (request.GET.get("category") or "").strip()
    search = (request.GET.get("q") or "").strip()
    month_filter = (request.GET.get("month") or "").strip()  # YYYY-MM

    filtered = qs
    if date_from:
        filtered = filtered.filter(expense_date__gte=date_from)
    if date_to:
        filtered = filtered.filter(expense_date__lte=date_to)
    if category:
        filtered = filtered.filter(category=category)
    if month_filter:
        try:
            y, m = [int(x) for x in month_filter.split("-", 1)]
            start = date(y, m, 1)
            last_day = calendar.monthrange(y, m)[1]
            end = date(y, m, last_day)
            filtered = filtered.filter(expense_date__gte=start, expense_date__lte=end)
        except Exception:
            pass
    if search:
        filtered = filtered.filter(title__icontains=search)

    total_personal = qs.aggregate(total=Coalesce(Sum("amount"), Decimal("0.00")))["total"]
    current_month_start = today.replace(day=1)
    current_month_exp = qs.filter(expense_date__gte=current_month_start, expense_date__lte=today).aggregate(
        total=Coalesce(Sum("amount"), Decimal("0.00"))
    )["total"]
    prev_month_end = current_month_start - timedelta(days=1)
    prev_month_start = prev_month_end.replace(day=1)
    previous_month_exp = qs.filter(expense_date__gte=prev_month_start, expense_date__lte=prev_month_end).aggregate(
        total=Coalesce(Sum("amount"), Decimal("0.00"))
    )["total"]

    operational_profit = _operational_profit()
    adjusted_profit = (operational_profit or Decimal("0.00")) - (total_personal or Decimal("0.00"))

    # Monthly trend (last 12 months incl current)
    trend_labels, trend_values = [], []
    for i in range(11, -1, -1):
        y = today.year
        m = today.month - i
        while m <= 0:
            m += 12
            y -= 1
        start = date(y, m, 1)
        end = date(y, m, calendar.monthrange(y, m)[1])
        val = qs.filter(expense_date__gte=start, expense_date__lte=end).aggregate(
            total=Coalesce(Sum("amount"), Decimal("0.00"))
        )["total"] or Decimal("0.00")
        trend_labels.append(start.strftime("%b %Y"))
        trend_values.append(float(val))

    # Category-wise distribution (all records)
    cat_rows = (
        qs.values("category")
        .annotate(total=Coalesce(Sum("amount"), Decimal("0.00")), count=Count("id"))
        .order_by("category")
    )
    cat_label_map = dict(PersonalExpense.CATEGORY_CHOICES)
    category_chart = {
        "labels": [cat_label_map.get(r["category"], r["category"]) for r in cat_rows],
        "values": [float(r["total"] or 0) for r in cat_rows],
    }

    paginator = Paginator(filtered, 15)
    page_obj = paginator.get_page(request.GET.get("page"))

    form = PersonalExpenseForm()
    context = {
        "is_super_admin": True,
        "active_nav": "personal_expenses",
        "form": form,
        "page_obj": page_obj,
        "expenses": page_obj.object_list,
        "total_personal_expenses": total_personal,
        "current_month_expenses": current_month_exp,
        "previous_month_expenses": previous_month_exp,
        "operational_profit": operational_profit,
        "adjusted_profit": adjusted_profit,
        "total_entries": qs.count(),
        "trend_labels_json": json.dumps(trend_labels),
        "trend_values_json": json.dumps(trend_values),
        "category_chart_json": json.dumps(category_chart),
        "filters": {
            "date_from": request.GET.get("date_from", ""),
            "date_to": request.GET.get("date_to", ""),
            "category": category,
            "q": search,
            "month": month_filter,
        },
        "category_choices": PersonalExpense.CATEGORY_CHOICES,
        "category_label_map": cat_label_map,
    }
    return render(request, "expenses/expense_tracker.html", context)


@superadmin_required
@require_POST
@never_cache
def expense_add(request):
    form = PersonalExpenseForm(request.POST)
    if form.is_valid():
        obj = form.save(commit=False)
        obj.super_admin = request.user
        obj.full_clean()
        obj.save()
        messages.success(request, "Personal expense added successfully.")
    else:
        messages.error(request, "Could not add expense. Please check the form values.")
    return redirect("expenses:tracker")


@superadmin_required
@never_cache
def expense_edit(request, expense_id):
    obj = get_object_or_404(_base_qs(request), pk=expense_id)
    if request.method == "POST":
        form = PersonalExpenseForm(request.POST, instance=obj)
        if form.is_valid():
            expense = form.save(commit=False)
            expense.super_admin = request.user
            expense.full_clean()
            expense.save()
            messages.success(request, "Personal expense updated successfully.")
            return redirect("expenses:tracker")
    else:
        form = PersonalExpenseForm(instance=obj)
    return render(
        request,
        "expenses/expense_edit.html",
        {"is_super_admin": True, "active_nav": "personal_expenses", "form": form, "expense": obj},
    )


@superadmin_required
@require_POST
@never_cache
def expense_delete(request, expense_id):
    obj = get_object_or_404(_base_qs(request), pk=expense_id)
    obj.delete()
    messages.success(request, "Personal expense deleted.")
    return redirect("expenses:tracker")
