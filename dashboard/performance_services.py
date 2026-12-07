"""Monthly driver/truck performance analytics for Admin Dashboard and Truck Overview.

All metrics are derived from existing TripSheet records (trip_date, driver_bata,
driver/vehicle relations). TripSheet has no completed/cancelled status field in the
current schema, so every recorded TripSheet in the selected range is treated as a
qualifying completed/recorded load (centralized here for future refinement).
"""

import calendar
from datetime import date
from decimal import Decimal

from django.db.models import Count, Sum, Value, DecimalField
from django.db.models.functions import Coalesce
from django.utils import timezone


MONEY_ZERO = Value(Decimal("0.00"), output_field=DecimalField(max_digits=12, decimal_places=2))


def _today():
    return timezone.localdate()


def parse_selected_month(year_raw, month_raw, today=None):
    """Validate and resolve selected month/year. Defaults to current month."""
    today = today or _today()
    try:
        year = int(year_raw) if year_raw not in (None, "") else today.year
    except (TypeError, ValueError):
        year = today.year
    try:
        month = int(month_raw) if month_raw not in (None, "") else today.month
    except (TypeError, ValueError):
        month = today.month
    if month < 1 or month > 12:
        month = today.month
    if year < 2000 or year > 2100:
        year = today.year
    start_date = date(year, month, 1)
    last_day = calendar.monthrange(year, month)[1]
    end_date = date(year, month, last_day)
    return {
        "year": year,
        "month": month,
        "start_date": start_date,
        "end_date": end_date,
        "last_day": last_day,
        "month_label": start_date.strftime("%B %Y"),
    }


def _applicable_days(selection, today=None):
    """Days applicable for utilization/idle metrics (excludes future dates in current month)."""
    today = today or _today()
    start = selection["start_date"]
    end = selection["end_date"]
    if start > today:
        return 0, "future"
    if end <= today:
        return selection["last_day"], "past"
    # current month (today within month)
    days = (today - start).days + 1
    if days < 0:
        days = 0
    if days > selection["last_day"]:
        days = selection["last_day"]
    return days, "current"


def month_selector_context(year_raw=None, month_raw=None):
    today = _today()
    selection = parse_selected_month(year_raw, month_raw, today=today)
    applicable_days, period_state = _applicable_days(selection, today=today)
    selection.update({
        "applicable_days": applicable_days,
        "period_state": period_state,  # past | current | future
        "today": today,
        "is_future_month": period_state == "future",
    })
    return selection


def qualifying_trips_qs(start_date, end_date):
    """Qualifying recorded trip/load records in range (all TripSheets; no status field)."""
    from trips.models import TripSheet

    return TripSheet.objects.filter(trip_date__gte=start_date, trip_date__lte=end_date)


def _money(val):
    if val is None:
        return Decimal("0.00")
    return Decimal(val).quantize(Decimal("0.01"))


def _pct(numerator, denominator):
    if not denominator:
        return 0.0
    try:
        return float((Decimal(numerator) / Decimal(denominator)) * Decimal("100"))
    except Exception:
        return 0.0


def get_driver_monthly_performance(selection):
    """Driver-wise Bata and monthly trip target performance for selected month."""
    from fleet.models import Driver

    start = selection["start_date"]
    end = selection["end_date"]
    qs = qualifying_trips_qs(start, end)

    trip_stats = {
        row["driver_id"]: row
        for row in qs.values("driver_id").annotate(
            completed_trips=Count("id"),
            monthly_bata=Coalesce(Sum("driver_bata"), MONEY_ZERO),
        )
    }

    drivers = list(Driver.objects.all().order_by("driver_name", "id"))
    rows = []
    total_bata = Decimal("0.00")
    for d in drivers:
        stat = trip_stats.get(d.id) or {}
        completed = int(stat.get("completed_trips") or 0)
        bata = _money(stat.get("monthly_bata"))
        target = int(getattr(d, "monthly_trip_target", 15) or 15)
        if target < 1:
            target = 15
        remaining = max(target - completed, 0)
        achievement = _pct(completed, target) if target > 0 else 0.0
        achieved = completed >= target
        total_bata += bata
        rows.append({
            "driver": d,
            "driver_id": d.id,
            "driver_name": d.driver_name,
            "monthly_bata": bata,
            "monthly_bata_float": float(bata),
            "target_trips": target,
            "completed_trips": completed,
            "remaining_trips": remaining,
            "achievement_percentage": round(achievement, 2),
            "achieved": achieved,
            "status": "Target achieved" if achieved else "In progress",
        })

    # Chart: sort by Bata desc, but keep stable readable labels (include zero-bata drivers)
    chart_rows = sorted(rows, key=lambda r: (-r["monthly_bata_float"], r["driver_name"].lower()))
    bata_chart = {
        "labels": [r["driver_name"] for r in chart_rows],
        "bata": [r["monthly_bata_float"] for r in chart_rows],
        "trips": [r["completed_trips"] for r in chart_rows],
    }
    target_chart = {
        "labels": [r["driver_name"] for r in rows],
        "completed": [r["completed_trips"] for r in rows],
        "targets": [r["target_trips"] for r in rows],
        "remaining": [r["remaining_trips"] for r in rows],
        "achievement": [r["achievement_percentage"] for r in rows],
    }
    return {
        "rows": rows,
        "total_bata": _money(total_bata),
        "total_completed_trips": sum(r["completed_trips"] for r in rows),
        "bata_chart": bata_chart,
        "target_chart": target_chart,
    }


def get_truck_monthly_performance(selection, include_trip_details=False):
    """Truck-wise monthly trip/load/utilization metrics for selected month."""
    from fleet.models import Vehicle
    from trips.models import TripSheet

    start = selection["start_date"]
    end = selection["end_date"]
    applicable_days = int(selection.get("applicable_days") or 0)
    calendar_days = int(selection.get("last_day") or 0)
    today = selection.get("today") or _today()

    qs = qualifying_trips_qs(start, end)
    # For current month, exclude future-dated records from "actual" loaded-day/idle
    # calculations (defensive; trips should not be future-dated in normal use).
    actual_qs = qs
    if selection.get("period_state") == "current":
        actual_qs = qs.filter(trip_date__lte=today)
    elif selection.get("period_state") == "future":
        actual_qs = qs.none()

    trip_stats = {
        row["vehicle_id"]: row
        for row in qs.values("vehicle_id").annotate(completed_trips=Count("id"))
    }
    loaded_stats = {
        row["vehicle_id"]: row
        for row in actual_qs.values("vehicle_id").annotate(
            loaded_days=Count("trip_date", distinct=True)
        )
    }

    vehicles = list(Vehicle.objects.all().order_by("vehicle_number"))
    rows = []
    for v in vehicles:
        trips = int((trip_stats.get(v.id) or {}).get("completed_trips") or 0)
        loaded_days = int((loaded_stats.get(v.id) or {}).get("loaded_days") or 0)
        if loaded_days > applicable_days:
            loaded_days = applicable_days
        no_load_days = max(applicable_days - loaded_days, 0)
        utilization = _pct(loaded_days, applicable_days) if applicable_days > 0 else 0.0
        rows.append({
            "vehicle": v,
            "vehicle_id": v.id,
            "vehicle_number": v.vehicle_number,
            "completed_trips": trips,
            "loaded_days": loaded_days,
            "no_recorded_load_days": no_load_days,
            "utilization_percentage": round(utilization, 2),
            "calendar_days": calendar_days,
            "applicable_days": applicable_days,
            "trip_details": [],
        })

    if include_trip_details:
        trip_map = {r["vehicle_id"]: r for r in rows}
        details = (
            qs.select_related("driver", "vehicle")
            .order_by("vehicle__vehicle_number", "-trip_date", "-id")
        )
        for t in details:
            row = trip_map.get(t.vehicle_id)
            if row is None:
                continue
            row["trip_details"].append({
                "id": t.id,
                "trip_date": t.trip_date,
                "driver_name": getattr(t.driver, "driver_name", ""),
                "company_name": t.company_name,
                "from_location": t.from_location,
                "to_location": t.to_location,
                "profit": t.profit,
                "total_revenue": t.total_revenue,
            })

    def chart_payload(key, label):
        sorted_rows = sorted(rows, key=lambda r: (-r[key], r["vehicle_number"]))
        return {
            "labels": [r["vehicle_number"] for r in sorted_rows],
            "values": [r[key] for r in sorted_rows],
            "metric": label,
        }

    trips_chart = chart_payload("completed_trips", "Completed Trips")
    utilization_chart = chart_payload("utilization_percentage", "Utilization %")
    idle_chart = chart_payload("no_recorded_load_days", "No Recorded Load Days")
    loaded_vs_idle_chart = {
        "labels": [r["vehicle_number"] for r in rows],
        "loaded_days": [r["loaded_days"] for r in rows],
        "no_recorded_load_days": [r["no_recorded_load_days"] for r in rows],
    }

    total_loaded_days = sum(r["loaded_days"] for r in rows)
    total_no_load_days = sum(r["no_recorded_load_days"] for r in rows)
    total_completed_trips = sum(r["completed_trips"] for r in rows)

    return {
        "rows": rows,
        "total_trucks": len(rows),
        "total_completed_trips": total_completed_trips,
        "total_loaded_days": total_loaded_days,
        "total_no_recorded_load_days": total_no_load_days,
        "trips_chart": trips_chart,
        "utilization_chart": utilization_chart,
        "idle_chart": idle_chart,
        "loaded_vs_idle_chart": loaded_vs_idle_chart,
    }
