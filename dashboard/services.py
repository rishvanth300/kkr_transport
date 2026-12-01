"""Helpers for building dashboard statistics from existing database models."""

import calendar
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.db.models import Q, Sum, Count, F, DecimalField, ExpressionWrapper
from django.db.models.functions import Coalesce, TruncDay, TruncMonth, TruncYear
from django.utils import timezone

from accounts.models import Staff


def get_staff_metrics():
    """Return staff-related metrics derived from current Staff records."""
    staff_qs = Staff.objects.select_related("user")
    recent_staff = list(staff_qs[:5])
    return {
        "total_staff": staff_qs.count(),
        "active_staff": staff_qs.filter(is_active=True, user__is_active=True).count(),
        # A staff member is inactive when either flag is false; count each
        # person once instead of summing two overlapping filters.
        "inactive_staff": staff_qs.filter(Q(is_active=False) | Q(user__is_active=False)).count(),
        "recent_staff": recent_staff,
        "staff_members": list(staff_qs),
    }


def _parse_date(val):
    if not val:
        return None
    try:
        return datetime.strptime(val, "%Y-%m-%d").date()
    except Exception:
        return None


def resolve_date_range(filters):
    """
    Resolve date range from filters.
    Supports period=daily|monthly|yearly|custom with appropriate inputs.
    Falls back to custom date_from/date_to when period not specified.
    """
    filters = filters or {}
    period = (filters.get("period") or "").strip().lower()
    date_from = _parse_date(filters.get("date_from"))
    date_to = _parse_date(filters.get("date_to"))
    month = filters.get("month")
    year = filters.get("year")
    day = filters.get("day") or filters.get("date")

    if period == "daily":
        d = _parse_date(day) or date_from or date_to
        if d:
            return d, d, period
    elif period == "monthly":
        try:
            y = int(year) if year else (date_from.year if date_from else None)
            m = int(month) if month else (date_from.month if date_from else None)
            if y and m:
                start = datetime(y, m, 1).date()
                if m == 12:
                    end = datetime(y + 1, 1, 1).date()
                else:
                    end = datetime(y, m + 1, 1).date()
                # inclusive end = last day of month
                from datetime import timedelta
                end = end - timedelta(days=1)
                return start, end, period
        except Exception:
            pass
    elif period == "yearly":
        try:
            y = int(year) if year else (date_from.year if date_from else None)
            if y:
                return datetime(y, 1, 1).date(), datetime(y, 12, 31).date(), period
        except Exception:
            pass
    elif period == "custom":
        return date_from, date_to, period

    # Backward-compatible fallback: explicit date range/month/year fields
    if date_from or date_to:
        return date_from, date_to, "custom" if (date_from and date_to) else period
    try:
        if year and month:
            y = int(year); m = int(month)
            start = datetime(y, m, 1).date()
            from datetime import timedelta
            if m == 12:
                end = (datetime(y + 1, 1, 1).date() - timedelta(days=1))
            else:
                end = (datetime(y, m + 1, 1).date() - timedelta(days=1))
            return start, end, "monthly"
        if year:
            y = int(year)
            return datetime(y, 1, 1).date(), datetime(y, 12, 31).date(), "yearly"
    except Exception:
        pass
    return None, None, period or ""


def apply_trip_filters(qs, filters=None):
    filters = filters or {}
    company = (filters.get("company") or "").strip()
    driver = filters.get("driver") or ""
    vehicle = filters.get("vehicle") or ""

    date_from, date_to, _period = resolve_date_range(filters)
    if company:
        # company may be id (legacy) or name text
        if str(company).isdigit():
            # legacy: no longer supported, ignore numeric id filter
            pass
        else:
            qs = qs.filter(company_name__icontains=company)
    if driver:
        qs = qs.filter(driver_id=driver)
    if vehicle:
        qs = qs.filter(vehicle_id=vehicle)
    if date_from:
        qs = qs.filter(trip_date__gte=date_from)
    if date_to:
        qs = qs.filter(trip_date__lte=date_to)
    return qs


def _filtered_trip_qs(filters=None):
    from trips.models import TripSheet
    qs = TripSheet.objects.all()
    return apply_trip_filters(qs, filters)


def get_trip_financial_metrics(filters=None):
    """Aggregate trip financials from actual TripSheet records (no duplicate joins)."""
    from trips.models import TripSheet, DriverAdvance, DriverPayment
    from fleet.models import Vehicle

    qs = _filtered_trip_qs(filters)
    agg = qs.aggregate(
        total_trips=Count("id", distinct=True),
        total_revenue=Coalesce(Sum("total_revenue"), Decimal("0.00")),
        total_expenses=Coalesce(Sum("total_cost"), Decimal("0.00")),
        total_profit=Coalesce(Sum("profit"), Decimal("0.00")),
        total_diesel=Coalesce(Sum("diesel_cost"), Decimal("0.00")),
        total_distance=Coalesce(Sum("distance_km"), Decimal("0.00")),
        total_bata_earned=Coalesce(Sum("driver_bata"), Decimal("0.00")),
        total_vehicles_used=Count("vehicle", distinct=True),
    )

    # Pending bata must reflect the filtered period/trips: aggregate the earned
    # bata from the filtered queryset, not from all historical trips.
    bata_map = {
        row["driver_id"]: (row["total"] or Decimal("0.00"))
        for row in qs.values("driver_id").annotate(
            total=Coalesce(Sum("driver_bata"), Decimal("0.00"))
        )
    }
    driver_ids = list(bata_map)
    pending_bata = Decimal("0.00")
    if driver_ids:
        adv_map = {
            row["driver_id"]: (row["total"] or Decimal("0.00"))
            for row in DriverAdvance.objects.filter(driver_id__in=driver_ids)
            .values("driver_id")
            .annotate(total=Coalesce(Sum("amount"), Decimal("0.00")))
        }
        pay_map = {
            row["driver_id"]: (row["total"] or Decimal("0.00"))
            for row in DriverPayment.objects.filter(driver_id__in=driver_ids)
            .values("driver_id")
            .annotate(total=Coalesce(Sum("amount"), Decimal("0.00")))
        }
        for did in driver_ids:
            bata = bata_map.get(did, Decimal("0.00"))
            paid = adv_map.get(did, Decimal("0.00")) + pay_map.get(did, Decimal("0.00"))
            pending_bata += max(bata - paid, Decimal("0.00"))

    agg["pending_driver_bata"] = pending_bata
    agg["financial_available"] = qs.exists()
    agg["total_vehicles"] = Vehicle.objects.count()
    agg["active_vehicles"] = agg["total_vehicles_used"] or 0
    return agg


def get_trip_chart_data(filters=None):
    """Monthly (or period-appropriate) revenue/expenses/profit series for Chart.js."""
    qs = _filtered_trip_qs(filters)
    date_from, date_to, period = resolve_date_range(filters or {})
    # choose truncation
    if period == "daily":
        trunc = TruncDay("trip_date")
        fmt = "%d %b %Y"
    elif period == "yearly":
        trunc = TruncMonth("trip_date")
        fmt = "%b %Y"
    else:
        trunc = TruncMonth("trip_date")
        fmt = "%b %Y"

    series = (
        qs.annotate(bucket=trunc)
        .values("bucket")
        .annotate(
            revenue=Coalesce(Sum("total_revenue"), Decimal("0.00")),
            expenses=Coalesce(Sum("total_cost"), Decimal("0.00")),
            profit=Coalesce(Sum("profit"), Decimal("0.00")),
        )
        .order_by("bucket")
    )
    labels, revenue, expenses, profit = [], [], [], []
    for row in series:
        b = row["bucket"]
        try:
            labels.append(b.strftime(fmt) if b else "")
        except Exception:
            labels.append(str(b) if b else "")
        revenue.append(float(row["revenue"] or 0))
        expenses.append(float(row["expenses"] or 0))
        profit.append(float(row["profit"] or 0))
    return {"labels": labels, "revenue": revenue, "expenses": expenses, "profit": profit}


def get_vehicle_distribution_data(filters=None):
    """Vehicle-wise revenue/expense/profit distribution for donut charts."""
    qs = _filtered_trip_qs(filters)
    rows = (
        qs.values("vehicle_id", "vehicle__vehicle_number")
        .annotate(
            revenue=Coalesce(Sum("total_revenue"), Decimal("0.00")),
            expenses=Coalesce(Sum("total_cost"), Decimal("0.00")),
            profit=Coalesce(Sum("profit"), Decimal("0.00")),
        )
        .order_by("vehicle__vehicle_number")
    )
    data = []
    for r in rows:
        rev = float(r["revenue"] or 0)
        exp = float(r["expenses"] or 0)
        prof = float(r["profit"] or 0)
        data.append({
            "vehicle_id": r["vehicle_id"],
            "vehicle_number": r["vehicle__vehicle_number"] or "Unknown",
            "revenue": rev,
            "expenses": exp,
            "profit": prof,
        })

    def pct(values):
        total = sum(values)
        if not total:
            return [0 for _ in values]
        return [(v / total * 100.0) if total else 0 for v in values]

    labels = [d["vehicle_number"] for d in data]
    revenues = [d["revenue"] for d in data]
    expenses = [d["expenses"] for d in data]
    profits_raw = [d["profit"] for d in data]
    # For profit donut, show positive contribution share; keep raw for display
    profits_for_chart = [max(p, 0.0) for p in profits_raw]
    return {
        "labels": labels,
        "revenue": revenues,
        "expenses": expenses,
        "profit": profits_raw,
        "profit_chart": profits_for_chart,
        "revenue_pct": pct(revenues),
        "expenses_pct": pct(expenses),
        "profit_pct": pct(profits_for_chart),
        "rows": data,
    }


def get_top_and_loss_trips(filters=None, limit=5):
    qs = _filtered_trip_qs(filters).select_related("driver", "vehicle")
    top = qs.order_by("-profit")[:limit]
    loss = qs.filter(profit__lt=0).order_by("profit")[:limit]
    return {"top_profit_trips": list(top), "loss_trips": list(loss)}


def get_operational_metrics(filters=None):
    """Return operational and financial metrics available in the current schema."""
    from fleet.models import Driver, Vehicle

    total_trucks = Vehicle.objects.count()
    total_drivers = Driver.objects.count()
    financial = get_trip_financial_metrics(filters)
    return {
        "total_trucks": total_trucks,
        "total_drivers": total_drivers,
        "total_revenue": financial["total_revenue"],
        "total_expenses": financial["total_expenses"],
        "total_profit": financial["total_profit"],
        "total_trips": financial["total_trips"],
        "total_diesel_expense": financial["total_diesel"],
        "total_distance": financial.get("total_distance", Decimal("0.00")),
        "pending_driver_bata": financial["pending_driver_bata"],
        "trucks_available": True,
        "drivers_available": True,
        "financial_available": financial["financial_available"],
        "audit_logs_available": False,
        "audit_logs": [],
    }


def get_vehicle_financial_summary(vehicle, filters=None):
    """Financial summary for a single vehicle (all figures from its trip records)."""
    from trips.models import TripSheet

    qs = TripSheet.objects.filter(vehicle=vehicle)
    qs = apply_trip_filters(qs, filters)
    agg = qs.aggregate(
        total_trips=Count("id", distinct=True),
        total_revenue=Coalesce(Sum("total_revenue"), Decimal("0.00")),
        total_expenses=Coalesce(Sum("total_cost"), Decimal("0.00")),
        net_profit=Coalesce(Sum("profit"), Decimal("0.00")),
        total_distance=Coalesce(Sum("distance_km"), Decimal("0.00")),
        diesel_expenses=Coalesce(Sum("diesel_cost"), Decimal("0.00")),
        toll_expenses=Coalesce(Sum("toll_cost"), Decimal("0.00")),
        loading_expenses=Coalesce(Sum("loading_cost"), Decimal("0.00")),
        unloading_expenses=Coalesce(Sum("unloading_cost"), Decimal("0.00")),
        driver_bata=Coalesce(Sum("driver_bata"), Decimal("0.00")),
        maintenance_expenses=Coalesce(Sum("maintenance_cost"), Decimal("0.00")),
        other_expenses=Coalesce(Sum("other_expenses"), Decimal("0.00")),
        load_commission=Coalesce(Sum("load_commission"), Decimal("0.00")),
    )
    # Keep expense breakdown explicit; include commission in total_expenses via stored total_cost
    trips = list(
        qs.select_related("driver").order_by("-trip_date", "-id")
    )
    return {
        "vehicle": vehicle,
        "totals": agg,
        "trips": trips,
        "financial_available": qs.exists(),
    }

def get_truck_overview_data(month=None, year=None, vehicle_id=None):
    """Return truck distribution and monthly activity data for the dashboard Truck Overview.

    - Trip counts and active days are based on actual TripSheet records.
    - Active day: a calendar day with >= 1 recorded trip for the truck.
    - Stopped day: day in selected month with no recorded trip, within the truck's
      operational window (not before vehicle created/registered date, not future).
    - Explicit maintenance/unavailable exclusion records: NOT IMPLEMENTED (no such model).
    """
    from fleet.models import Vehicle
    from trips.models import TripSheet

    today = timezone.localdate()
    try:
        year_i = int(year) if year else today.year
        month_i = int(month) if month else today.month
        if month_i < 1 or month_i > 12:
            raise ValueError
    except Exception:
        year_i, month_i = today.year, today.month

    days_in_month = calendar.monthrange(year_i, month_i)[1]
    month_start = date(year_i, month_i, 1)
    month_end = date(year_i, month_i, days_in_month)
    # Calendar/counting window: from month start (1st) up to current date for ongoing month;
    # full month for past months; none for future months.
    if month_start > today:
        display_end = None
    elif month_end > today:
        display_end = today
    else:
        display_end = month_end
    display_days_in_month = display_end.day if display_end else 0

    vehicles_qs = Vehicle.objects.all().order_by("vehicle_number")
    selected_vehicle = None
    if vehicle_id:
        try:
            selected_vehicle = vehicles_qs.filter(pk=int(vehicle_id)).first()
        except Exception:
            selected_vehicle = None
        if selected_vehicle:
            vehicles_qs = vehicles_qs.filter(pk=selected_vehicle.pk)

    # Aggregate trip counts and active dates per vehicle for selected month (DB-backed)
    trips_qs = TripSheet.objects.filter(
        trip_date__gte=month_start, trip_date__lte=month_end
    )
    if vehicle_id and selected_vehicle:
        trips_qs = trips_qs.filter(vehicle_id=selected_vehicle.pk)

    trip_counts = {
        row["vehicle_id"]: (row["total"] or 0)
        for row in trips_qs.values("vehicle_id").annotate(total=Count("id"))
    }
    # Unique active dates per vehicle
    active_dates_map = {}
    for row in trips_qs.values("vehicle_id", "trip_date").distinct():
        active_dates_map.setdefault(row["vehicle_id"], set()).add(row["trip_date"])

    trucks = []
    for v in Vehicle.objects.all().order_by("vehicle_number") if not selected_vehicle else [selected_vehicle]:
        trips_total = int(trip_counts.get(v.id, 0))
        active_dates = active_dates_map.get(v.id, set())
        # Activity is based on trip sheet dates (trip_date) for the selected month window (1st..as-of day).
        # Do not use vehicle record creation date to block historical trip days.
        reg_date = month_start
        effective_end = display_end
        # No operational/counting days if outside window
        if effective_end is None or reg_date > effective_end:
            calendar_days = 0
            active_days = 0
        else:
            calendar_days = (effective_end - reg_date).days + 1
            active_days = sum(1 for d in active_dates if reg_date <= d <= effective_end)
        stopped_days = max(calendar_days - active_days, 0)

        # Calendar visualization from 1st of month up to current/update day (or month end for past months)
        day_cells = []
        if display_end is not None:
            for day in range(1, display_end.day + 1):
                d = date(year_i, month_i, day)
                if d in active_dates:
                    state = "active"
                    code = "A"
                else:
                    state = "stopped"
                    code = "S"
                day_cells.append({"day": day, "date": d.isoformat(), "state": state, "code": code})

        trucks.append({
            "id": v.id,
            "vehicle_number": v.vehicle_number,
            "total_trips": trips_total,
            "status": "Active" if trips_total > 0 else "No Trips",
            "active_days": active_days,
            "stopped_days": stopped_days,
            "calendar_days": calendar_days,
            "month_days": display_days_in_month,
            "days": day_cells,
        })

    total_registered = Vehicle.objects.count()
    # "Active trucks" interpreted as trucks with recorded trips in selected month (DB-backed)
    active_trucks = sum(1 for t in trucks if t["total_trips"] > 0) if not selected_vehicle else (1 if trucks and trucks[0]["total_trips"] > 0 else 0)
    no_trip_trucks = (len(trucks) - active_trucks) if selected_vehicle else sum(1 for t in trucks if t["total_trips"] == 0)
    with_trips = active_trucks

    # For "all trucks" distribution use all vehicles counts in month; for single selection reflect selection
    all_counts = trip_counts
    if selected_vehicle:
        dist_active = 1 if trucks and trucks[0]["total_trips"] > 0 else 0
        dist_no = 1 - dist_active
        dist_with = dist_active
        dist_total = 1
    else:
        all_trucks_list = []
        # recompute quickly over all vehicles for distribution when no filter
        all_veh = list(Vehicle.objects.all().order_by("vehicle_number"))
        dist_active = 0
        dist_no = 0
        for v in all_veh:
            c = int(all_counts.get(v.id, 0))
            if c > 0:
                dist_active += 1
            else:
                dist_no += 1
        dist_with = dist_active
        dist_total = len(all_veh)

    return {
        "month": month_i,
        "year": year_i,
        "month_label": date(year_i, month_i, 1).strftime("%B %Y"),
        "days_in_month": days_in_month,
        "display_days_in_month": display_days_in_month,
        "as_of_day": display_end.day if display_end else None,
        "total_registered": total_registered,
        "distribution": {
            "labels": ["Total Registered", "Active (with trips)", "No trips in month", "With recorded trips"],
            "values": [dist_total, dist_active, dist_no, dist_with],
        },
        "trucks": trucks,
        "all_vehicles": list(Vehicle.objects.order_by("vehicle_number").values("id", "vehicle_number")),
        "selected_vehicle_id": int(vehicle_id) if vehicle_id and str(vehicle_id).isdigit() else "",
    }
