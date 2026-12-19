# GreenLeaf Grocers — Inventory & Sales Management System

A Flask + SQLite web application for a small grocery retailer. It combines inventory
management, supplier records, a multi-item point-of-sale (POS) billing engine, printable
invoices, and a pandas/Plotly analytics dashboard with CSV reporting.

The application is built as a Flask app factory with blueprints, thin data-access modules,
schema-level constraints, and role-based access control for two roles: **admin** and
**cashier**.

---

## 1. Features

### Inventory management (admin)
- Product catalog with search by product or supplier name, category filter, and
  low-stock-only filter.
- Create, edit, and delete products. Deletion is blocked when a product appears in
  existing sales records (foreign-key guard with a friendly message).
- Low-stock detection (`stock_qty <= reorder_level`) and expiry flags
  (expired / expiring within `EXPIRY_ALERT_DAYS`, default 15 days).
- CSV bulk import with row-level validation, per-row error reporting, duplicate skipping,
  and a downloadable sample template.
- CSV export of the currently filtered product list.

### Supplier management (admin)
- Supplier list with search across name, email, and phone, plus linked product counts.
- Create, edit, and delete suppliers. Deletion is blocked while products reference the
  supplier.

### Billing / POS (admin + cashier)
- Multi-row cart with live JavaScript subtotal, discount, and total preview.
- Discounts: none, percentage (0–100), or flat amount (cannot exceed subtotal).
- Checkout runs in a **single SQLite transaction** (`BEGIN IMMEDIATE`) that validates
  every line, inserts the sale header and line items, and deducts stock atomically.
  Any failure rolls back the whole bill, including earlier lines.
- Duplicate product rows in one submission are aggregated before the stock check.
- Printable invoice/receipt page and itemized CSV invoice download.
- Cashiers can only view/download their own bills; admins can view all bills.

### Analytics & reports (admin)
- Date-range filter and a Revenue / Quantity metric toggle.
- KPI cards: total revenue, bill count, average bill value, stock turnover ratio,
  low-stock count, and top category revenue share.
- Interactive Plotly charts: daily sales trend, monthly sales trend, top 10 products,
  and category-wise sales share (donut).
- Operational report tables: low stock, expiry within 15 days, slow-moving products
  (≤ 2 units sold in the last 30 days), top products, monthly sales, and daily sales.
- One-click CSV export for all six report tables.

### Authentication & RBAC
- Session-based login with hashed passwords (`werkzeug.security`).
- Anonymous users are redirected to `/login` with a flash message.
- Cashiers are redirected away from admin-only routes with an "Access denied" message.
- Role-specific landing pages: admin → product inventory, cashier → billing workspace.

---

## 2. Tech stack

| Layer | Technology |
|---|---|
| Web framework | Flask ≥ 3.0 (app factory + blueprints) |
| Database | SQLite 3 (stdlib `sqlite3`, foreign keys enabled per connection) |
| Analytics | pandas ≥ 2.2 |
| Charts | Plotly ≥ 5.22 (`plotly.graph_objects`, `make_subplots`) |
| Auth/security | Werkzeug password hashing, Flask sessions |
| Templating | Jinja2, Bootstrap 5.3.3 + Bootstrap Icons (CDN), custom `style.css` |
| Tests | pytest ≥ 8.0 |

`matplotlib` is listed in `requirements.txt` but is not imported by the current code.

---

## 3. Project structure

```
greenleaf_inventory_system/
├── app.py                      # Flask app factory, blueprint registration
├── config.py                   # Config and TestConfig classes
├── requirements.txt
├── instance/
│   └── greenleaf.db            # Runtime SQLite database (generated/seeded)
├── database/
│   ├── db.py                   # Connections, db_session, init_db/reset helpers
│   ├── schema.sql              # Tables, CHECK constraints, FKs, indexes
│   └── seed_data.py            # Realistic seed data generator (users, suppliers, products, sales)
├── models/
│   ├── product_model.py        # Product CRUD, filters, bulk insert
│   ├── sales_model.py          # Billing transaction, receipts, recent bills
│   ├── supplier_model.py       # Supplier CRUD
│   └── user_model.py           # User lookup and credential verification
├── routes/
│   ├── auth.py                 # /, /login, /logout, current-user hook
│   ├── products.py             # Inventory CRUD, CSV import/export
│   ├── suppliers.py            # Supplier CRUD
│   ├── billing.py              # POS checkout, receipts, CSV invoices
│   └── reports.py              # Analytics dashboard and CSV report exports
├── reports/
│   └── analytics.py            # pandas KPIs, report builders, Plotly charts
├── utils/
│   ├── decorators.py           # login_required, role_required, admin_required
│   └── validators.py           # Form, date/time, billing, and CSV validation
├── templates/                  # Jinja2 templates (base, auth, products, suppliers, billing, reports)
├── static/css/style.css        # GreenLeaf theme and print styles
└── tests/                      # 36 pytest tests across 5 files
```

---

## 4. Setup and running

### Prerequisites
- Python 3.10+ (verified here with Python 3.13.4)
- pip

### Install

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### Seed the database (first run)

`create_app()` creates the tables automatically, but it does **not** create users. Seed
the sample data once so you can log in:

```powershell
python -m database.seed_data
```

This resets `instance/greenleaf.db` and inserts:

- 2 users (`admin`, `cashier`)
- 7 suppliers
- 60 products across all 7 categories
- 560 sales with ~1,600+ line items spanning roughly the last 150 days

Seeding is idempotent when `reset=False`: if users already exist, it returns the existing
counts without inserting anything. `seed_database()` requires `num_sales >= 500` and
accepts an explicit `reference_date` (used by the tests for deterministic dates).

### Run

```powershell
python app.py
```

Open <http://127.0.0.1:5000>. The development server runs with `debug=True` on Flask's
default port 5000.

### Default credentials

| Role | Username | Password |
|---|---|---|
| Admin | `admin` | `admin123` |
| Cashier | `cashier` | `cashier123` |

These are seed/demo credentials and are also displayed on the login page. Change them
before any real deployment.

### Configuration

Settings live in `config.py` and can be overridden with environment variables:

| Setting | Default | Override |
|---|---|---|
| `SECRET_KEY` | `dev-greenleaf-secret-key-change-me` | `SECRET_KEY` env var |
| `DATABASE_PATH` | `instance/greenleaf.db` | `GREENLEAF_DB_PATH` env var |
| `SCHEMA_PATH` | `database/schema.sql` | — |
| `LOW_STOCK_DEFAULT_THRESHOLD` | `10` | — (used as the default reorder level on the add-product form) |
| `EXPIRY_ALERT_DAYS` | `15` | — |
| `TESTING` | `False` | `TestConfig` sets it to `True` |

`TestConfig` points at `instance/test_greenleaf.db`, but the test fixtures override
`DATABASE_PATH` with a per-test temporary file.

---

## 5. Roles and permissions

| Capability | Anonymous | Cashier | Admin |
|---|---|---|---|
| Log in / log out | ✅ | ✅ | ✅ |
| POS billing & checkout | ❌ | ✅ | ✅ |
| View/download own invoices | ❌ | ✅ | ✅ |
| View/download any invoice | ❌ | ❌ | ✅ |
| Product CRUD, CSV import/export | ❌ | ❌ | ✅ |
| Supplier CRUD | ❌ | ❌ | ✅ |
| Analytics dashboard & report exports | ❌ | ❌ | ✅ |

Anonymous requests to protected routes redirect to `/login?next=...`; authenticated users
without the required role are redirected to their own home page with an access-denied
flash message.

---

## 6. Routes

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/` | any | Redirect to role home (or login) |
| GET/POST | `/login` | anonymous | Authenticate; invalid credentials return HTTP 401 |
| GET/POST | `/logout` | any | Clear session |
| GET | `/products/` | admin | Inventory list with search/category/low-stock filters |
| GET/POST | `/products/add` | admin | Create product |
| GET/POST | `/products/<id>/edit` | admin | Update product |
| POST | `/products/<id>/delete` | admin | Delete product (blocked if sold) |
| GET/POST | `/products/import` | admin | CSV bulk import |
| GET | `/products/import/template` | admin | Download sample CSV |
| GET | `/products/export` | admin | Export filtered products as CSV |
| GET | `/suppliers/` | admin | Supplier list with search |
| GET/POST | `/suppliers/add` | admin | Create supplier |
| GET/POST | `/suppliers/<id>/edit` | admin | Update supplier |
| POST | `/suppliers/<id>/delete` | admin | Delete supplier (blocked if linked) |
| GET | `/billing/` | admin, cashier | POS workspace + own recent bills |
| POST | `/billing/checkout` | admin, cashier | Validate and commit a bill |
| GET | `/billing/receipt/<id>` | owner or admin | Printable invoice |
| GET | `/billing/receipt/<id>/csv` | owner or admin | CSV invoice download |
| GET | `/reports/` | admin | Analytics dashboard |
| GET | `/reports/export/<report_name>` | admin | CSV export of a report table |

Valid `report_name` values: `daily_sales`, `monthly_sales`, `top_products`,
`slow_moving`, `low_stock`, `expiring`.

---

## 7. Database design

`database/schema.sql` defines five normalized tables:

- **users** — `user_id`, unique `username`, `password_hash`, `role` restricted to
  `admin` / `cashier`.
- **suppliers** — `supplier_id`, unique `name`, `phone`, unique `email`.
- **products** — `product_id`, unique `name`, `category` restricted to the seven
  categories, non-negative `unit_price` / `stock_qty` / `reorder_level`, optional
  `expiry_date` validated as `YYYY-MM-DD` via `GLOB`, and `supplier_id` FK
  (`ON UPDATE CASCADE`, `ON DELETE RESTRICT`).
- **sales** — `sale_id`, `sale_date` (`YYYY-MM-DD`), `sale_time` (`HH:MM:SS`),
  non-negative `total_amount`, and `user_id` FK.
- **sale_items** — `sale_id` FK (`ON DELETE CASCADE`), `product_id` FK
  (`ON DELETE RESTRICT`), positive `quantity`, and the unit `price` captured at sale time.

Indexes cover product category, supplier, and expiry, plus sale date, sale user, and
sale-item lookups. `database/db.py` enables `PRAGMA foreign_keys = ON` for every
connection and wraps writes in a commit/rollback context manager.

Because prices are stored per sale item, historical invoices stay correct even if a
product's current `unit_price` later changes.

---

## 8. CSV import format

Required columns (case-insensitive headers):

`name`, `category`, `unit_price`, `stock_qty`, `reorder_level`

Plus a supplier reference: either `supplier_id` **or** `supplier_name` (alias
`supplier`). `expiry_date` is optional and must be `YYYY-MM-DD` when present.

Example:

```csv
name,category,unit_price,stock_qty,reorder_level,expiry_date,supplier_name
Organic Kefir 500ml,Dairy,4.49,24,8,2027-02-15,MeadowBrook Dairy Co.
Bamboo Dish Brush,Household,3.99,18,5,,EcoHome Essentials Ltd.
```

Validation behavior:

- Missing required headers → the whole upload is rejected (HTTP 400).
- Bad rows (invalid category, negative/non-numeric price or quantity, bad date, unknown
  supplier, duplicate name inside the file) are skipped and listed in the result panel.
- Names that already exist in the database are skipped and reported as duplicates.
- Blank lines are ignored; UTF-8 (with or without BOM) and Latin-1 fallback are supported.

Categories: `Dairy`, `Produce`, `Grains`, `Beverages`, `Snacks`, `Bakery`, `Household`.

---

## 9. Analytics definitions

Computed in `reports/analytics.py`:

| Metric / report | Definition |
|---|---|
| Total revenue | Sum of `sales.total_amount` in the selected range |
| Bill count | Number of sales in range |
| Average bill value | Total revenue ÷ bill count |
| Units sold | Sum of `sale_items.quantity` in range |
| Stock turnover ratio | Units sold ÷ current stock units (all products) |
| Low-stock count | Products where `stock_qty <= reorder_level` |
| Top category share | Revenue share of the highest-revenue category in range |
| Top products | Top 10 by revenue or units, depending on the metric toggle |
| Slow-moving | ≤ 2 units sold in the last 30 days (all-time last-sale date shown) |
| Expiring | Expiry date on/before today + 15 days (includes already expired) |
| Default range | Last 179 days through today |

Charts are server-rendered Plotly HTML. The daily trend chart embeds the Plotly CDN
script once; the other charts reuse it. When a range has no sales, charts render a
friendly "no data" placeholder instead of failing.

---

## 10. Testing

Run the full suite from the project root:

```powershell
python -m pytest -q
```

Verified result: **36 passed**.

| Test file | Tests | Coverage focus |
|---|---|---|
| `tests/test_auth_and_rbac.py` | 5 | Login/logout, invalid credentials, anonymous redirects, cashier restrictions |
| `tests/test_billing.py` | 14 | Percent/flat discounts, stock deduction, full rollback, duplicate rows, 8 invalid-input cases, discount limits, invoice ownership RBAC |
| `tests/test_database.py` | 5 | Schema creation, CHECK/FK constraints, seed counts/content, seed idempotency, app-factory DB init |
| `tests/test_products_and_suppliers.py` | 7 | Product CRUD, filters, delete guards, supplier CRUD, CSV import/export/template |
| `tests/test_reports.py` | 5 | Admin-only access, KPI/chart/report math, empty ranges, metric toggle, all six CSV exports |

Each test module seeds its own SQLite file under pytest's `tmp_path`, so tests do not
touch `instance/greenleaf.db` and can run repeatedly in any order.

---

## 11. Operational notes and limitations

- The bundled server is Flask's development server with `debug=True`; use a production
  WSGI server and disable debug for real deployments.
- `SECRET_KEY` has an insecure development default — set the `SECRET_KEY` environment
  variable in production.
- Forms do not include CSRF tokens; add Flask-WTF or equivalent before exposing the app
  publicly.
- Monetary values use SQLite `REAL`; for stricter accounting, migrate to integer cents
  or `Decimal`.
- UI styling, Bootstrap, icons, and Plotly are loaded from CDNs, so the interface (and
  charts) need internet access unless those assets are vendored locally.
- Schema changes are applied via idempotent `CREATE TABLE IF NOT EXISTS`; there is no
  migration framework yet.
- Seed data is generated relative to the current date, so dashboards reflect a recent
  ~150-day window after each reseed.
