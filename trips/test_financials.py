"""Additional regression tests for financial calculations and data integrity."""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from fleet.models import Driver, Vehicle
from trips.models import (
    DieselEntry, DriverAdvance, DriverBataAllocation, DriverPayment, TripSheet,
)
from trips.services import (
    calculate_trip_financials, get_driver_financial_summary,
    get_driver_outstanding_bata, recalculate_trip_from_entries, save_trip_sheet,
)


User = get_user_model()


class FinancialCalculationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_superuser(
            username="admin", password="Str0ngPass!23", email="admin@example.com"
        )
        self.vehicle = Vehicle.objects.create(
            vehicle_number="TN01AB1234", vehicle_make="Tata", vehicle_model="Ace",
            manufacturing_year=2020, wheel_configuration=6,
            fc_expiry_date=timezone.localdate(), insurance_expiry_date=timezone.localdate(),
            pollution_certificate_expiry_date=timezone.localdate(),
        )
        self.driver = Driver.objects.create(
            driver_name="Driver One", mobile_number="9999999999", address="Addr",
            driving_licence_number="DL12345", licence_expiry_date=timezone.localdate(),
            assigned_vehicle=self.vehicle,
        )

    def _trip(self, **kwargs):
        values = dict(
            trip_date=timezone.localdate(), company_name="ACME", driver=self.driver,
            vehicle=self.vehicle, from_location="A", to_location="B",
            starting_km=Decimal("100"), closing_km=Decimal("160"),
            total_revenue=Decimal("1000"), diesel_quantity=Decimal("10"),
            diesel_price_per_litre=Decimal("100"), bata_percentage=Decimal("15"),
            loading_cost=Decimal("0"), unloading_cost=Decimal("0"), toll_cost=Decimal("0"),
            load_commission=Decimal("0"), maintenance_cost=Decimal("0"),
            other_expenses=Decimal("0"), created_by=self.user,
        )
        values.update(kwargs)
        trip = TripSheet(**values)
        calculate_trip_financials(trip)
        return trip

    def test_all_formulas_and_internal_consistency(self):
        t = self._trip(
            diesel_quantity=Decimal("20.5"), diesel_price_per_litre=Decimal("95.5"),
            loading_cost=Decimal("50"), unloading_cost=Decimal("40"), toll_cost=Decimal("25"),
            load_commission=Decimal("15"), maintenance_cost=Decimal("10"),
            other_expenses=Decimal("5"), bata_percentage=Decimal("12.5"),
        )
        self.assertEqual(t.distance_km, Decimal("60.00"))
        self.assertEqual(t.diesel_cost, Decimal("1957.75"))
        self.assertEqual(t.driver_bata, Decimal("125.00"))
        self.assertEqual(t.mileage, Decimal("2.93"))
        expected_cost = (
            t.diesel_cost + t.loading_cost + t.unloading_cost + t.toll_cost
            + t.driver_bata + t.load_commission + t.maintenance_cost + t.other_expenses
        )
        self.assertEqual(t.total_cost, expected_cost)
        self.assertEqual(t.profit, t.total_revenue - t.total_cost)

    def test_zero_diesel_quantity_has_no_mileage_and_no_division_error(self):
        t = self._trip(diesel_quantity=Decimal("0"), diesel_price_per_litre=Decimal("0"))
        self.assertIsNone(t.mileage)
        self.assertEqual(t.diesel_cost, Decimal("0.00"))

    def test_negative_distance_is_clamped(self):
        t = self._trip(starting_km=Decimal("200"), closing_km=Decimal("150"))
        self.assertEqual(t.distance_km, Decimal("0.00"))
        self.assertIsNone(t.mileage)

    def test_bata_percentage_is_clamped_to_0_100(self):
        t = self._trip(bata_percentage=Decimal("-5"))
        self.assertEqual(t.bata_percentage, Decimal("0.00"))
        t = self._trip(bata_percentage=Decimal("500"))
        self.assertEqual(t.bata_percentage, Decimal("100.00"))
        self.assertEqual(t.driver_bata, t.total_revenue)

    def test_invalid_model_values_are_rejected_by_clean(self):
        t = self._trip(total_revenue=Decimal("-1"))
        from django.core.exceptions import ValidationError
        with self.assertRaises(ValidationError):
            t.full_clean(exclude=["created_by"])

    def test_edit_recalculates_existing_trip(self):
        t = self._trip()
        t.save()
        t.total_revenue = Decimal("2500")
        save_trip_sheet(t)
        t.refresh_from_db()
        self.assertEqual(t.driver_bata, Decimal("375.00"))
        self.assertEqual(t.profit, Decimal("1125.00"))


class DieselEntryTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_superuser(
            username="admin", password="Str0ngPass!23", email="admin@example.com"
        )
        self.vehicle = Vehicle.objects.create(
            vehicle_number="TN01AB1234", vehicle_make="Tata", vehicle_model="Ace",
            manufacturing_year=2020, wheel_configuration=6,
            fc_expiry_date=timezone.localdate(), insurance_expiry_date=timezone.localdate(),
            pollution_certificate_expiry_date=timezone.localdate(),
        )
        self.driver = Driver.objects.create(
            driver_name="Driver One", mobile_number="9999999999", address="Addr",
            driving_licence_number="DL12345", licence_expiry_date=timezone.localdate(),
            assigned_vehicle=self.vehicle,
        )

    def _create_trip(self, qty, price):
        t = TripSheet(
            trip_date=timezone.localdate(), company_name="ACME", driver=self.driver,
            vehicle=self.vehicle, from_location="A", to_location="B",
            starting_km=Decimal("0"), closing_km=Decimal("100"),
            total_revenue=Decimal("1000"), diesel_quantity=Decimal(qty),
            diesel_price_per_litre=Decimal(price), bata_percentage=Decimal("15"),
            created_by=self.user,
        )
        save_trip_sheet(t)
        return t

    def test_diesel_entry_is_synced_from_trip_summary(self):
        t = self._create_trip("10", "100")
        self.assertEqual(t.diesel_entries.count(), 1)
        e = t.diesel_entries.get()
        self.assertEqual(e.quantity_litres, Decimal("10.000"))
        self.assertEqual(e.cost, Decimal("1000.00"))

    def test_multiple_entries_aggregation_keeps_cost_and_price_consistent(self):
        t = self._create_trip("10", "100")
        DieselEntry.objects.create(trip_sheet=t, quantity_litres=Decimal("5"), price_per_litre=Decimal("80"))
        # service path must derive a weighted average and not lose the aggregated cost
        recalculate_trip_from_entries(t)
        t.refresh_from_db()
        self.assertEqual(t.diesel_quantity, Decimal("15.000"))
        self.assertEqual(t.diesel_cost, Decimal("1400.00"))
        self.assertEqual(t.diesel_price_per_litre, Decimal("93.33"))

    def test_deleting_entry_recalculates_trip_totals(self):
        t = self._create_trip("10", "100")
        e2 = DieselEntry.objects.create(trip_sheet=t, quantity_litres=Decimal("5"), price_per_litre=Decimal("80"))
        recalculate_trip_from_entries(t)
        e2.delete()
        recalculate_trip_from_entries(t)
        t.refresh_from_db()
        self.assertEqual(t.diesel_quantity, Decimal("10.000"))
        self.assertEqual(t.diesel_cost, Decimal("1000.00"))
        self.assertEqual(t.diesel_price_per_litre, Decimal("100.00"))


class DriverFinanceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_superuser(
            username="admin", password="Str0ngPass!23", email="admin@example.com"
        )
        self.vehicle = Vehicle.objects.create(
            vehicle_number="TN01AB1234", vehicle_make="Tata", vehicle_model="Ace",
            manufacturing_year=2020, wheel_configuration=6,
            fc_expiry_date=timezone.localdate(), insurance_expiry_date=timezone.localdate(),
            pollution_certificate_expiry_date=timezone.localdate(),
        )
        self.driver = Driver.objects.create(
            driver_name="Driver One", mobile_number="9999999999", address="Addr",
            driving_licence_number="DL12345", licence_expiry_date=timezone.localdate(),
            assigned_vehicle=self.vehicle,
        )
        self.trips = []
        for i in range(2):
            t = TripSheet(
                trip_date=timezone.localdate(), company_name="ACME", driver=self.driver,
                vehicle=self.vehicle, from_location="A", to_location="B",
                starting_km=Decimal("0"), closing_km=Decimal("100"),
                total_revenue=Decimal("1000"), diesel_quantity=Decimal("0"),
                diesel_price_per_litre=Decimal("0"), bata_percentage=Decimal("10"),
                created_by=self.user,
            )
            save_trip_sheet(t)
            self.trips.append(t)

    def test_advance_allocation_and_outstanding_balances(self):
        adv = DriverAdvance(
            driver=self.driver, amount=Decimal("100"), payment_date=timezone.localdate(),
            payment_method="cash", recorded_by=self.user,
        )
        adv.full_clean()
        adv.save()
        allocation = DriverBataAllocation(
            advance=adv, trip_sheet=self.trips[0], amount_allocated=Decimal("60"),
            allocated_by=self.user,
        )
        allocation.full_clean()
        allocation.save()

        self.assertEqual(adv.allocated_amount, Decimal("60.00"))
        self.assertEqual(adv.unallocated_amount, Decimal("40.00"))
        self.assertEqual(self.trips[0].bata_outstanding, Decimal("40.00"))
        # Bata earned 200, cash paid 100 -> outstanding 100 (allocations not double counted).
        self.assertEqual(get_driver_outstanding_bata(self.driver), Decimal("100.00"))
        summary = get_driver_financial_summary(self.driver)
        self.assertEqual(summary["balance_due"], Decimal("100.00"))
        self.assertEqual(summary["unallocated_advances"], Decimal("40.00"))
        # Other-trips outstanding excludes this trip's bata (100) and the 60
        # of cash applied to it: 100 - (100 - 60) = 60. Together with this
        # trip's remaining 40 it reconciles to the global 100.
        self.assertEqual(
            get_driver_outstanding_bata(self.driver, exclude_trip=self.trips[0]),
            Decimal("60.00"),
        )

    def test_over_allocation_is_rejected(self):
        adv = DriverAdvance.objects.create(
            driver=self.driver, amount=Decimal("20"), payment_date=timezone.localdate(),
            payment_method="cash", recorded_by=self.user,
        )
        with self.assertRaises(Exception):
            DriverBataAllocation(
                advance=adv, trip_sheet=self.trips[0], amount_allocated=Decimal("50"),
                allocated_by=self.user,
            ).full_clean()

    def test_other_payment_reduces_outstanding_without_allocation(self):
        DriverPayment.objects.create(
            driver=self.driver, amount=Decimal("75"), payment_date=timezone.localdate(),
            payment_method="cash", recorded_by=self.user,
        )
        self.assertEqual(get_driver_outstanding_bata(self.driver), Decimal("125.00"))


class AccessAndCrudRegressionTests(TestCase):
    def setUp(self):
        self.superuser = User.objects.create_superuser(
            username="admin", password="Str0ngPass!23", email="admin@example.com"
        )
        self.staff_user = User.objects.create_user(username="9999999999", password="Str0ngPass!23")
        from accounts.models import Staff
        Staff.objects.create(
            user=self.staff_user, display_name="Staff", phone_number="9999999999"
        )
        self.vehicle = Vehicle.objects.create(
            vehicle_number="TN01AB1234", vehicle_make="Tata", vehicle_model="Ace",
            manufacturing_year=2020, wheel_configuration=6,
            fc_expiry_date=timezone.localdate(), insurance_expiry_date=timezone.localdate(),
            pollution_certificate_expiry_date=timezone.localdate(),
        )
        self.driver = Driver.objects.create(
            driver_name="Driver One", mobile_number="8888888888", address="Addr",
            driving_licence_number="DL12345", licence_expiry_date=timezone.localdate(),
            assigned_vehicle=self.vehicle,
        )

    def test_staff_cannot_access_expenses_or_staff_management(self):
        self.client.force_login(self.staff_user)
        self.assertEqual(self.client.get(reverse("expenses:tracker")).status_code, 403)
        self.assertEqual(self.client.get(reverse("dashboard:super_admin")).status_code, 403)
        self.assertEqual(self.client.get(reverse("dashboard:create_staff")).status_code, 403)

    def test_inactive_staff_is_denied_dashboard(self):
        self.staff_user.is_active = False
        self.staff_user.save(update_fields=["is_active"])
        self.client.force_login(self.staff_user)
        # Django's session backend rejects inactive users, so the request is
        # anonymous and redirected to login rather than served a dashboard.
        resp = self.client.get(reverse("dashboard:home"))
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse("accounts:login"), resp["Location"])

    def test_non_numeric_driver_parameter_does_not_crash(self):
        self.client.force_login(self.superuser)
        self.assertEqual(self.client.get(reverse("trips:advance_create") + "?driver=abc").status_code, 200)
        self.assertEqual(self.client.get(reverse("trips:payment_create") + "?driver=abc").status_code, 200)

    def test_trip_edit_honours_changed_vehicle(self):
        trip = TripSheet(
            trip_date=timezone.localdate(), company_name="ACME", driver=self.driver,
            vehicle=self.vehicle, from_location="A", to_location="B",
            starting_km=Decimal("0"), closing_km=Decimal("100"),
            total_revenue=Decimal("1000"), diesel_quantity=Decimal("0"),
            diesel_price_per_litre=Decimal("0"), bata_percentage=Decimal("15"),
            created_by=self.superuser,
        )
        save_trip_sheet(trip)
        other = Vehicle.objects.create(
            vehicle_number="TN99ZZ9999", vehicle_make="Tata", vehicle_model="Ace",
            manufacturing_year=2021, wheel_configuration=6,
            fc_expiry_date=timezone.localdate(), insurance_expiry_date=timezone.localdate(),
            pollution_certificate_expiry_date=timezone.localdate(),
        )
        self.client.force_login(self.superuser)
        payload = {
            "trip_date": timezone.localdate().isoformat(), "company_name": "ACME",
            "driver": str(self.driver.id), "vehicle": str(other.id),
            "from_location": "A", "to_location": "B", "load_type": "",
            "starting_km": "0", "closing_km": "100", "total_revenue": "1000",
            "diesel_quantity": "0", "diesel_price_per_litre": "0",
            "bata_percentage": "15", "loading_cost": "0", "unloading_cost": "0",
            "toll_cost": "0", "load_commission": "0", "maintenance_cost": "0",
            "other_expenses": "0", "other_expense_note": "",
        }
        resp = self.client.post(reverse("trips:edit", args=[trip.pk]), payload)
        self.assertEqual(resp.status_code, 302)
        trip.refresh_from_db()
        self.assertEqual(trip.vehicle_id, other.id)

    def test_staff_cannot_delete_trip(self):
        trip = TripSheet(
            trip_date=timezone.localdate(), company_name="ACME", driver=self.driver,
            vehicle=self.vehicle, from_location="A", to_location="B",
            starting_km=Decimal("0"), closing_km=Decimal("100"),
            total_revenue=Decimal("1000"), diesel_quantity=Decimal("0"),
            diesel_price_per_litre=Decimal("0"), bata_percentage=Decimal("15"),
            created_by=self.superuser,
        )
        save_trip_sheet(trip)
        self.client.force_login(self.staff_user)
        resp = self.client.post(reverse("trips:delete", args=[trip.pk]))
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(TripSheet.objects.filter(pk=trip.pk).exists())
