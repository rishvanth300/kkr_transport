# KKR Transport

Django-based transport management application for KKR Transport. It provides role-based access (Super Admin and Staff), fleet master data management (vehicles/drivers/companies), trip sheet operations with server-calculated financials, driver bata/advance settlement tracking, and dashboard/financial summaries.

This README describes the application as implemented in the current source code.

## 1. Project overview

- **Framework**: Django 5.2 (server-rendered templates)
- **Database**: PostgreSQL (`django.db.backends.postgresql`)
- **Authentication**: Django auth with phone-number login identifier (stored in `auth_user.username`)
- **Roles**:
  - **Super Admin**: Django superuser (`is_superuser=True`)
  - **Staff**: non-superuser user with an active `accounts.Staff` profile and active user account
- **Primary domains**:
  - Accounts/login and staff profiles
  - Dashboard and staff administration
  - Fleet (vehicles and drivers; a historical `Company` model was removed)
  - Trips (trip sheets, diesel entries, driver advances, driver payments, bata allocations)
  - Expenses (Super Admin personal expense tracker at `/expenses/`)
  - Reports app scaffold (not installed, no active routes/views implemented)

## 2. Technology stack

- Python + Django (`Django==5.2.18`)
- PostgreSQL driver: `psycopg[binary]>=3.1,<4`
- Environment loading: `python-dotenv>=1.0,<2`
- Frontend: Django templates (`templates/` and app template folders), static assets (`static/`)
- Time zone: `Asia/Kolkata` (`USE_TZ=True`)

## 3. Complete folder structure (top-level)

```text
.
├─ .env / .env.example          # Runtime environment configuration
├─ manage.py                   # Django management entrypoint
├─ requirements.txt            # Python dependencies
├─ README.md                   # Project documentation
├─ LICENSE
├─ config/                     # Django project package (settings, root URLs, WSGI/ASGI)
├─ accounts/                   # Staff profile, login/logout/home routing
├─ dashboard/                  # Role decorators, dashboards, staff management, metrics services
├─ fleet/                      # Company/Vehicle/Driver models, forms, views, admin
├─ trips/                      # Trip sheets, diesel, advances/allocations, finance services
├─ reports/                    # Placeholder app (no URL routes)
├─ templates/                  # Shared/base templates
├─ static/                     # Static assets
└─ media/                      # Uploaded/media files (runtime)
```

## 4. Folder and module responsibilities

### `config/`
- `settings.py`: Environment-driven settings (secret key, debug, hosts, DB, installed apps, middleware, templates, static/media, session/auth defaults, trip finance default `DEFAULT_DRIVER_BATA_PERCENTAGE`).
- `urls.py`: Root routes (`/`, `/healthz`, `/accounts/`, `/dashboard/`, `/fleet/`, `/trips/`, `/expenses/`, `/admin/`).
- `asgi.py`, `wsgi.py`: ASGI/WSGI application entrypoints.
- `__init__.py`: Package marker.

### `accounts/`
- `models.py`: `Staff` (OneToOne to `AUTH_USER_MODEL`, display name, unique phone number, active flag).
- `views.py`: Phone-number login view (`AccountLoginView`), logout, role-based home redirect.
- `urls.py`: `login/`, `logout/`, and app home.
- `admin.py`: Staff admin and inline on Django `User` admin.
- `apps.py`: App config.
- `migrations/`: Staff schema history.

### `dashboard/`
- `views.py`: Authorization decorators (`superadmin_required`, `staff_required`, `dashboard_access_required`), staff CRUD/password/reset/toggle actions, dashboards (super admin, staff home, trucks, drivers, financial overview, audit logs).
- `services.py`: Date/filter resolution, trip/operational/financial aggregations, chart and vehicle distribution data, vehicle financial summary helpers.
- `forms.py`: Super Admin staff creation/edit and password reset forms (atomic user/profile updates).
- `urls.py`: Dashboard and staff-management routes.
- `apps.py`: App config.

### `fleet/`
- `models.py`: `Vehicle`, `Driver` (optional assignment to vehicle). `Company` no longer exists (created in `0003_company`, deleted in `0005_delete_company`).
- `forms.py`: Vehicle registration and driver create/edit forms with normalization/validation (registration uniqueness, mobile/licence validation, etc.).
- `views.py`: Vehicle add/detail/financial views and driver list/add/detail/edit views.
- `urls.py`: Fleet routes.
- `admin.py`: Admin registrations/search/list configuration.
- `migrations/`: Fleet schema history (vehicle, driver, company creation then deletion).

### `trips/`
- `models.py`: `TripSheet`, `DieselEntry`, `DriverAdvance`, `DriverBataAllocation`, `DriverPayment`; financial fields, validation, helper properties/aliases, and calculation trigger hook.
- `services.py`: Canonical trip financial calculation, diesel-entry synchronization/aggregation support, atomic trip save, driver finance summaries/outstanding calculations, advance+allocation creation, scoped trip queryset.
- `forms.py`: Truck selection, trip sheet form (truck-first selected vehicle handling, defaults/normalization/validation), driver advance form with optional same-driver trip allocation.
- `views.py`: Trip dashboard/list/filtering, truck-first create flow, detail/edit/delete/print, driver finance list/detail, advance creation.
- `urls.py`: Trip routes.
- `admin.py`: Trip/admin inlines and save hooks to keep derived financials consistent.
- `migrations/`: Trips schema history (including company FK → `company_name` transition and bata percentage fields).

### `expenses/` (new in this revision)
- `models.py`: `PersonalExpense`, scoped by FK to the Super Admin's `auth_user` (`PROTECT`), amount `Decimal(12,2)`, date, category, payment method.
- `views.py`: Super Admin-only tracker with filters, monthly trend, category chart, paginated list, add/edit/delete (all `@superadmin_required`).
- `admin.py`: Admin is restricted to superusers and scoped to their own records.
- `migrations/`: `0001_initial` (model + indexes), `0002` (index renames only).

### `reports/`
- `apps.py`, `urls.py`, `views.py`, `__init__.py`: Scaffold only; `urlpatterns` is empty, no report views are implemented, and the app is **not** in `INSTALLED_APPS`.

### `templates/` and app templates
- `templates/base.html`, `templates/dashboard/layout.html`: Shared base/layout templates.
- App template folders contain page templates for accounts, dashboard, fleet, trips, and reports scaffold UI.

## 5. Python file inventory (responsibilities)

| File | Responsibility |
|---|---|
| `manage.py` | CLI entrypoint; sets `DJANGO_SETTINGS_MODULE=config.settings`. |
| `config/settings.py` | Project configuration, DB/auth/static/media/session, finance default setting. |
| `config/urls.py` | Root URL dispatch and health endpoint. |
| `config/asgi.py` / `config/wsgi.py` | Server interface entrypoints. |
| `accounts/models.py` | Staff profile data model. |
| `accounts/views.py` | Login, logout, role/home routing. |
| `accounts/urls.py` | Accounts URL patterns. |
| `accounts/admin.py` | Admin integration for staff/users. |
| `dashboard/forms.py` | Staff account create/edit/password-reset forms. |
| `dashboard/views.py` | Access control, staff admin actions, dashboard pages. |
| `dashboard/services.py` | Aggregations, date/filter logic, charts/distribution summaries. |
| `dashboard/urls.py` | Dashboard/staff-management URL patterns. |
| `fleet/models.py` | Company, vehicle, driver schema. |
| `fleet/forms.py` | Fleet input validation and normalization. |
| `fleet/views.py` | Fleet CRUD/detail/financial pages. |
| `fleet/urls.py` | Fleet URL patterns. |
| `fleet/admin.py` | Fleet admin configuration. |
| `trips/models.py` | Trip and driver-finance transaction schema, validation, derived-value helpers. |
| `trips/services.py` | Trip financial calculations, persistence helpers, driver finance computations. |
| `trips/forms.py` | Trip and advance form validation/workflow support. |
| `trips/views.py` | Trip workflow/pages, filters, settlements context, driver finance pages. |
| `trips/urls.py` | Trips URL patterns. |
| `trips/admin.py` | Trip admin behavior and recalculation hooks. |
| `reports/views.py` / `reports/urls.py` | Placeholder (no implemented routes). |

> Note: `__init__.py`, `apps.py`, and migration files are standard/supporting modules; migrations define schema evolution and must not be edited retroactively.

## 6. Application execution flow

1. **Request entry**: Browser/client hits `config.urls` routes.
2. **Authentication** (`accounts`):
   - `/accounts/login/` authenticates via Django auth (phone number used as username).
   - On success, users are redirected by role (super admin dashboard, active staff dashboard, or fallback).
   - `/accounts/logout/` logs out via POST and redirects to login.
3. **Authorization** (`dashboard.views` decorators):
   - Super-admin-only actions use `superadmin_required`.
   - Operational dashboards/fleet/trips pages generally use `dashboard_access_required` (superuser or active staff profile required).
4. **Dashboard/operations**:
   - Dashboard pages render metrics and records via `dashboard.services` and app querysets.
   - Super Admin manages staff accounts and can toggle/edit/reset passwords.
5. **Fleet management** (`fleet`):
   - Vehicles and drivers are created/edited/viewed; drivers may be assigned to vehicles.
   - Vehicle financial view uses trip aggregates for a selected vehicle.
6. **Trip workflow** (`trips`, truck-first):
   - User selects an existing vehicle (`/trips/add/` flow), selection is validated/stored, then trip form is submitted.
   - `trips.services.calculate_trip_financials` computes derived values server-side; `save_trip_sheet` validates and saves atomically and syncs diesel summary/entries behavior.
   - Trip list/dashboard/filter views aggregate and display trip financials.
   - Driver advances and bata allocations are recorded as separate financial transactions; settlement context is shown on trip/detail/print and driver finance pages.
7. **Admin** (`/admin/`): Django admin for supported models with trip recalculation hooks.

## 7. Database table relationships and dependencies

### Core relationships
- `auth_user` (Django built-in)
  - `accounts_staff.user` → **OneToOne** to `auth_user` (`on_delete=CASCADE`)
- `fleet_vehicle`
  - `fleet_driver.assigned_vehicle` → **FK (nullable)** to `fleet_vehicle` (`on_delete=SET_NULL`)
- `trips_tripsheet`
  - `driver` → **FK** to `fleet_driver` (`PROTECT`)
  - `vehicle` → **FK** to `fleet_vehicle` (`PROTECT`)
  - `created_by` → **FK** to `auth_user` (`PROTECT`)
  - `company_name` is stored as text on `TripSheet` (current schema)
- `trips_dieselentry`
  - `trip_sheet` → **FK** to `trips_tripsheet` (`CASCADE`)
- `trips_driveradvance`
  - `driver` → **FK** to `fleet_driver` (`PROTECT`)
  - `recorded_by` → **FK** to `auth_user` (`PROTECT`)
- `trips_driverbataallocation`
  - `advance` → **FK** to `trips_driveradvance` (`PROTECT`)
  - `trip_sheet` → **FK** to `trips_tripsheet` (`PROTECT`)
  - `allocated_by` → **FK** to `auth_user` (`PROTECT`)
- `fleet_company` **does not exist** on a fresh database: it was created in `fleet/0003_company.py` and removed in `fleet/0005_delete_company.py`. Trip company is represented by `TripSheet.company_name` text.
- `trips_driverpayment`: `driver` FK → `fleet_driver` (`PROTECT`), `recorded_by` FK → `auth_user` (`PROTECT`).
- `expenses_personalexpense`: `super_admin` FK → `auth_user` (`PROTECT`).

### Foreign-key dependency hierarchy (creation order)
1. Django/auth core tables (including `auth_user`)
2. `fleet_vehicle` (independent). `fleet_company` is created in `fleet/0003` and dropped in `fleet/0005` after `trips/0002` removes the company FK.
3. `fleet_driver` (optional dependency on `fleet_vehicle`)
4. `accounts_staff` (depends on `auth_user`)
5. `trips_tripsheet` (depends on `fleet_driver`, `fleet_vehicle`, `auth_user`), `trips_driveradvance`/`trips_driverpayment` (depend on `fleet_driver`, `auth_user`)
6. `trips_dieselentry` (depends on `trips_tripsheet`), `trips_driverbataallocation` (depends on `trips_driveradvance`, `trips_tripsheet`, `auth_user`), `expenses_personalexpense` (depends on `auth_user`)

> Do not manually create/drop production tables to "fix" dependencies; rely on Django migrations in order.
> `fleet/0005_delete_company.py` depends on `trips/0002` so the `company` FK is removed before
> the `fleet_company` table is dropped. This is required for clean/test databases.

### TripSheet column count (corrected)

`trips_tripsheet` has **30 database columns** — not 33 (no README revision contained a "33" claim):

| Group | Columns |
|---|---|
| Primary key | `id` |
| Trip identity | `trip_date`, `company_name`, `driver_id`, `vehicle_id`, `from_location`, `to_location`, `load_type` |
| Distance | `starting_km`, `closing_km`, `distance_km` |
| Revenue & diesel | `total_revenue`, `diesel_quantity`, `diesel_price_per_litre`, `diesel_cost`, `mileage` |
| Expenses | `loading_cost`, `unloading_cost`, `toll_cost`, `bata_percentage`, `driver_bata`, `load_commission`, `maintenance_cost`, `other_expenses`, `other_expense_note` |
| Derived totals | `total_cost`, `profit` |
| Audit | `created_by_id`, `created_at`, `updated_at` |

That is 29 declared model fields plus the implicit `id` (3 of the 29 are FK id columns).
The old `company_id` FK was removed by `trips/0002_trip_financial_enhancements.py`.

### DriverPayment schema (as implemented)

`trips_driverpayment` (created by `trips/0003_driverpayment.py`):

| Field | Type | Null/blank | Default | Notes |
|---|---|---|---|---|
| `id` | BigAutoField | PK | auto | |
| `driver` | FK → `fleet.Driver` | not null | — | `PROTECT`, related_name `payments` |
| `amount` | Decimal(12,2) | not null | — | must be > 0 (`clean()`); no DB check constraint |
| `payment_date` | DateField | not null | `timezone.localdate` (callable) | future dates accepted |
| `payment_method` | CharField(20), choices cash/bank/upi/cheque/other | not null | `"cash"` | |
| `reference` | CharField(100) | blank | `""` | free text |
| `description` | CharField(255) | blank | `""` | free text |
| `recorded_by` | FK → `AUTH_USER_MODEL` | not null | — | `PROTECT`, related_name `recorded_driver_payments` |
| `created_at` | DateTimeField | not null | auto | `auto_now_add` |

Ordering: `-payment_date, -id`. **Business purpose:** `DriverPayment` records *other* cash paid
to a driver (not an advance); it is never allocated to trip bata. `DriverAdvance` has the same
field shape but can be allocated to trips through `DriverBataAllocation`. Both reduce the driver's
outstanding bata exactly once as cash paid.

### DieselEntry relationship and aggregation

`DieselEntry` (`trips_dieselentry`) stores **individual diesel fill-ups** (`quantity_litres`
Decimal(10,3), `price_per_litre` Decimal(12,2), `cost` Decimal(12,2), `filled_at`, `note`,
`created_at`), FK → `TripSheet` with `CASCADE`. `cost` is always recomputed as
`quantity × price` in `save()`.

`TripSheet.diesel_quantity`, `diesel_price_per_litre` and `diesel_cost` are **aggregate summary
fields** used by all views/reports. There is no user-facing CRUD for entries — they are managed
via Django admin (inline or standalone). Rules:

- A single entry is kept in sync from the trip summary (`sync_primary_diesel_entry`).
- When multiple entries exist they are the source of truth: `diesel_quantity = Sum(quantity_litres)`,
  `diesel_cost = Sum(cost)`, `diesel_price_per_litre` = weighted average. No double counting.
- Editing/deleting an entry through admin calls `recalculate_trip_from_entries` so trip
  totals/mileage/profit are updated atomically.
- `calculate_trip_financials` must not overwrite an authoritative aggregate cost; the
  `diesel_cost_override` parameter preserves it.

## 8. Financial calculation semantics (as implemented)

- **Trip distance**: `closing_km - starting_km` (non-negative)
- **Diesel cost**: `diesel_quantity * diesel_price_per_litre`
- **Mileage**: `distance_km / diesel_quantity` when quantity > 0, else `None`
- **Driver bata (trip expense)**: `total_revenue * bata_percentage / 100` (stored per trip)
- **Trip total cost (expenses)**: diesel + loading + unloading + toll + driver bata + load commission + maintenance + other expenses
- **Trip profit**: `total_revenue - total_cost`
- **Driver advances and bata allocations** are separate financial transactions tracked outside trip expense/profit totals. All calculations use Python `Decimal`; `q2`/`q3` quantise with `ROUND_HALF_UP`. Derived values are calculated from the quantised stored values so `total_cost` equals the sum of its components and `profit = total_revenue - total_cost`. Zero diesel quantity produces `mileage = None` (no division by zero). Bata percentage is clamped to 0–100.
- **Driver outstanding balance:** `max(total bata earned − (all advances + all other payments), 0)`. Bata allocations record where the cash was applied; they are never subtracted again. Per-trip "remaining bata" = `max(trip bata − allocations for that trip, 0)`. "Previous outstanding" excludes the current trip's bata and its allocations; the two figures reconcile to the global balance.

## 9. How Django communicates with PostgreSQL

- Database connection is configured in `config/settings.py` under `DATABASES["default"]` using environment variables:
  - `DATABASE_URL` takes precedence when set (for Neon, use its pooled connection string).
  - Otherwise, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT` configure a direct PostgreSQL connection.
- Neon connections use Django connection health checks and disable server-side cursors for compatibility with the transaction pooler. `DATABASE_URL_UNPOOLED` is intended for schema migrations.
- Django ORM models/migrations define schema and queries.
- At runtime, Django uses `psycopg` to execute SQL against PostgreSQL for ORM operations, aggregations, and transactions (e.g. atomic trip save/advance allocation flows).
- Schema changes are applied through Django migrations (`python manage.py migrate`), not manual table edits.

## 10. Setup and local run

### Prerequisites
- Python (compatible with Django 5.2)
- PostgreSQL server/database accessible with configured credentials
- Virtual environment recommended

### Install
```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### Configure environment
Create/update `.env` (see `.env.example`) with at least:
- `SECRET_KEY`
- `DEBUG`
- `ALLOWED_HOSTS`
- `DATABASE_URL` for Neon, or `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT` for another PostgreSQL server
- Optional: `SESSION_COOKIE_AGE`, `DEFAULT_DRIVER_BATA_PERCENTAGE`

### Run
```powershell
python manage.py migrate
python manage.py runserver
```

Create an initial Super Admin if needed:
```powershell
python manage.py createsuperuser
```

## 11. Main URLs

- `/` → redirects to login
- `/healthz` → health JSON response
- `/accounts/login/` → login
- `/accounts/logout/` → logout (POST)
- `/dashboard/` → staff dashboard (role-routed behavior)
- `/dashboard/super-admin/` → super admin dashboard
- `/dashboard/financial/` → financial overview
- `/fleet/...` → vehicle/driver management routes
- `/trips/...` → trip sheet workflow, lists, details, driver finance, advances, payments
- `/expenses/...` → Super Admin personal expense tracker (all other roles receive HTTP 403)
- `/admin/` → Django admin (staff accounts have `is_staff=False` and cannot enter)

> `/reports/` has no active routes in current implementation.

## 12. Running migrations safely (existing application)

- **Do not delete or modify existing migration files**.
- **Do not rename existing database tables or model fields** unless explicitly planned as a separate, reviewed schema-change effort.
- Apply migrations in order with:
  ```powershell
  python manage.py migrate
  ```
- Before applying migrations in production/staging:
  - back up the database
  - verify environment points to the intended database
  - review pending migrations: `python manage.py showmigrations`
  - deploy during a controlled window if schema/data migrations are involved
- If a migration/data issue is suspected, stop and investigate; do not hand-edit migration history to "force" consistency.

## 13. Running tests and checks

```powershell
python manage.py check
python manage.py test
```

`npm run build` runs Django's system check; this server-rendered app has no separate JavaScript build step.

Notes:
- Test database creation requires appropriate PostgreSQL permissions for the configured user.
- For performance-sensitive changes, compare query counts on key flows (trip lists/detail, driver finance, dashboards) before/after in a representative environment.

## 14. Production deployment checklist

`config/settings.py` keeps development convenient (`DEBUG=True`, wildcard hosts, insecure key
fallback) but **fails fast when `DEBUG=False`** unless the required environment is supplied:

**Must be supplied by the deployment environment**
- `SECRET_KEY` — long random value (startup fails with the fallback key in production).
- `DEBUG=False`.
- `ALLOWED_HOSTS` — comma-separated explicit hostnames (wildcard rejected in production).
- `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT`.
- Optional but recommended: `CSRF_TRUSTED_ORIGINS` (e.g. `https://kkr.example.com`),
  `POSTGRES_SSLMODE=require`, `CONN_MAX_AGE`, `SECURE_SSL_REDIRECT`, `SECURE_HSTS_SECONDS`,
  `DEFAULT_DRIVER_BATA_PERCENTAGE`, `SESSION_COOKIE_AGE`.

**Applied automatically when `DEBUG=False`**
- `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, HSTS, nosniff, referrer/opener policies,
  `SECURE_PROXY_SSL_HEADER` (`X-Forwarded-Proto: https`), `ManifestStaticFilesStorage`,
  console logging with `django.request`/`django.security` loggers.

**Deployment steps**
1. Keep `.env` out of the repository (already gitignored); never commit credentials.
2. `pip install -r requirements.txt`; run `python manage.py check --deploy`.
3. Back up the database, then `python manage.py migrate` (the migration graph now orders
   `fleet.0005` after `trips.0002` so fresh databases migrate cleanly).
4. `python manage.py collectstatic --noinput`; serve `staticfiles/` through the reverse proxy.
5. Run with a production WSGI/ASGI server (gunicorn/uvicorn) behind HTTPS; ensure the proxy
   sets `X-Forwarded-Proto: https` and forwards the Host header.
6. Ensure the DB user has permission to create the test database if tests are run on the server.
7. Monitor `/healthz` (liveness only) and application logs; restrict access if desired.
8. On password resets, existing staff sessions are revoked by the application.

**Not yet implemented (operator responsibility):** media file serving (no upload fields are
currently in use), external audit trail storage (the audit-log UI is a stub), rate limiting on
login, and a readiness endpoint that checks database connectivity.

## 15. Known implementation notes (current code)

- `reports` app is currently a placeholder (not installed, no URLs exposed).
- Trip financial derivations are centralized in `trips.services` and also enforced in admin save hooks to keep stored derived values consistent.
- Driver finance views compute totals and settlement context from stored trip/advance/payment/allocation records; advances/allocations are treated as separate from trip expenses and company profit.
- `staff_required` in `dashboard/views.py` is unused; access control uses `superadmin_required`, `dashboard_access_required` and the expenses app's decorator.
- Financial dashboards are visible to all active staff by existing design; Super Admin-only areas are staff management, `/expenses/`, trip deletion and Django admin.
