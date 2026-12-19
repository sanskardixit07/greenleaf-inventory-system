# GreenLeaf Grocers — Project Verification & Completion Report

**Date:** 2026-12-19
**Project:** GreenLeaf Grocers Inventory & Sales Management System
**Scope of this task:** Inspect the existing codebase, verify the pytest suite, and
document the system. No application code was modified.

---

## 1. Executive summary

The existing Flask + SQLite application was inspected end to end and the automated test
suite was executed without changes.

| Item | Result |
|---|---|
| Application code changes | None (inspection only) |
| Test suite | `python -m pytest -q` |
| Result | **36 passed, 0 failed, 0 skipped** |
| Runtime | 61.12 seconds |
| Python | 3.13.4 on Windows |
| Deliverables | `README.md`, `report.md` |
| Remaining implementation work | None identified for the stated feature set |

All documented features are present in the codebase and covered by passing tests:
authentication and RBAC, product/supplier CRUD, CSV import/export, transactional
multi-item billing with discounts, printable/CSV invoices, and the pandas/Plotly
analytics dashboard with CSV report exports.

---

## 2. Method

1. Enumerated every project file (excluding `__pycache__`, `.pytest_cache`, and the
   runtime database).
2. Read the application factory, configuration, schema, seed generator, data-access
   modules, route blueprints, validators, decorators, analytics module, templates, and
   stylesheet.
3. Ran the complete pytest suite from the project root.
4. Queried `instance/greenleaf.db` read-only to capture the current seeded data state for
   this report.
5. Checked the local server endpoint (`http://127.0.0.1:5000`) at inspection time.
6. Wrote `README.md` (usage/architecture documentation) and this `report.md` strictly
   from the observed code and results.

---

## 3. Test verification

### Command

```powershell
python -m pytest -q
```

### Output

```
....................................                                     [100%]
36 passed in 61.12s (0:01:01)
```

### Coverage by test module

| Test file | Tests | What is verified |
|---|---|---|
| `tests/test_auth_and_rbac.py` | 5 | Anonymous redirects with flash, invalid login returns 401, admin navigation, cashier blocked from all admin routes, logout clears session |
| `tests/test_billing.py` | 14 | Multi-item percent discount + exact stock deduction, flat discount, rollback when a later line exceeds stock, duplicate-line aggregation cannot oversell, 8 parametrized invalid-input cases, flat discount > subtotal rejected, invoice view/CSV download plus cashier ownership restrictions and admin override |
| `tests/test_database.py` | 5 | Custom test DB path creation, FK/CHECK enforcement (bad role, missing supplier), seed content/counts/date span/total consistency, seed idempotency, app factory initializes DB |
| `tests/test_products_and_suppliers.py` | 7 | Product create/edit/delete lifecycle, search + category + low-stock filters, delete guard for sold products, supplier CRUD + FK delete guard, CSV import validation/skip counts, missing-column rejection, export and template downloads |
| `tests/test_reports.py` | 5 | Admin-only dashboard/exports, KPI and report-table math against a known seed, empty-date-range handling, dashboard rendering + metric toggle + invalid range fallback, all six CSV exports |
| **Total** | **36** | |

### Test isolation

Each test module builds its own database under pytest's `tmp_path` and overrides
`TestConfig.DATABASE_PATH`, so the suite neither depends on nor mutates
`instance/greenleaf.db`. Tests are deterministic: fixtures seed with
`reference_date=date(2026, 12, 17)` and `seed=42`.

### Interpretation

The suite passes on the first run in this environment. No flaky, skipped, or
environment-dependent tests were observed. Runtime (~61 s) is dominated by seeding
560 sales and computing pandas analytics in the reports fixtures.

---

## 4. Implementation status by module

| Module | Status | Notes |
|---|---|---|
| App factory (`app.py`) | Complete | `create_app()` loads config, initializes schema, registers 5 blueprints |
| Configuration (`config.py`) | Complete | `Config` + `TestConfig`; env overrides for secret and DB path |
| Schema (`database/schema.sql`) | Complete | 5 tables, CHECK constraints, FK actions, 7 indexes |
| DB helpers (`database/db.py`) | Complete | Row factory, FK pragma, commit/rollback context manager, optional reset |
| Seed data (`database/seed_data.py`) | Complete | 2 users, 7 suppliers, 60 products, 560 sales; idempotent; weighted product popularity; engineered low-stock/expiry/slow-moving cases |
| Auth & RBAC (`routes/auth.py`, `utils/decorators.py`) | Complete | Session auth, password hashing, role landing pages, `next` redirect hardening (only same-site paths) |
| Products (`routes/products.py`, `models/product_model.py`) | Complete | CRUD, search/filters, low-stock/expiry flags, CSV import/export/template |
| Suppliers (`routes/suppliers.py`, `models/supplier_model.py`) | Complete | CRUD, search, linked-product counts, FK delete guard |
| Billing (`routes/billing.py`, `models/sales_model.py`) | Complete | Atomic multi-line checkout, discount rules, duplicate aggregation, stock deduction, receipt + CSV, ownership checks |
| Validation (`utils/validators.py`) | Complete | Supplier/product forms, ISO date/time, billing payload, CSV header/row validation |
| Analytics (`reports/analytics.py`, `routes/reports.py`) | Complete | KPIs, daily/monthly aggregation, top products, category share, slow-moving, low stock, expiry, Plotly charts, 6 CSV exports |
| UI (`templates/`, `static/css/style.css`) | Complete | Jinja2 + Bootstrap 5.3.3, responsive sidebar/offcanvas, flash messages, print styles for receipts, client-side bill preview |
| Tests (`tests/`) | Complete | 36 passing tests across 5 modules |

### Notable implementation strengths

- **Transactional integrity:** checkout uses `BEGIN IMMEDIATE`, re-reads stock inside the
  transaction, and conditionally updates with `WHERE stock_qty >= ?`, so concurrent or
  duplicate-line overselling cannot pass the check.
- **Price history:** `sale_items.price` snapshots the unit price at sale time, keeping
  old invoices accurate after product edits.
- **Database-level validation:** CHECK constraints and FK actions back up the Python
  validators rather than relying on them alone.
- **Friendly error handling:** integrity errors are translated into actionable messages
  (duplicate product, unknown supplier, delete-blocked-by-sales) instead of stack traces.
- **Analytics resilience:** empty date ranges, empty tables, and missing sales render
  placeholder charts and zeroed KPIs instead of raising.
- **Test design:** fixtures exercise real SQLite files and the Flask test client, not
  mocks, so routes, SQL, templates, and business rules are tested together.

---

## 5. Current data snapshot (`instance/greenleaf.db`)

Captured read-only at inspection time. Values depend on when the database was last
seeded (seed data is generated relative to the seeding date).

| Metric | Value |
|---|---|
| Users | 2 (`admin`, `cashier`) |
| Suppliers | 7 |
| Products | 60 |
| Sales | 560 |
| Sale items | 1,687 |
| Sales date range | 2026-07-21 → 2026-12-18 |
| Total recorded revenue | $17,978.10 |
| Low-stock products (`stock_qty <= reorder_level`) | 9 |
| Products expiring within 15 days | 15 |
| Products already expired | 0 |
| Slow-moving products (≤ 2 units in last 30 days) | 9 |
| Database file size | 192 KB |

Category distribution: Produce 10; Dairy 9; Beverages 9; Bakery 8; Grains 8;
Household 8; Snacks 8.

Revenue by category: Dairy $4,364.02; Produce $3,525.46; Bakery $2,964.68;
Household $2,087.60; Beverages $1,802.42; Snacks $1,771.45; Grains $1,462.47.

Sales by user: cashier 471 bills / $15,373.92; admin 89 bills / $2,604.18.

Slow-moving set: Chia Seeds 300g, Matcha Ceremonial Tin 50g, Seaweed Crisps Multipack,
Gluten-Free Seeded Loaf, Beeswax Food Wraps 3-Pack (0 units), plus Cinnamon Raisin
Brioche (1), Dragon Fruit Single, Quinoa Tricolor 500g, and Dried Mango Slices 150g (2).

These figures confirm the seeded database satisfies the analytics test expectations:
≥ 500 sales, ≥ 120-day span, ≥ 5 low-stock items, ≥ 5 expiring items, and ≥ 5
slow-moving products.

---

## 6. Runtime verification

- `python -m pytest -q` → 36 passed (see section 3).
- An HTTP request to `http://127.0.0.1:5000/` at inspection time returned a connection
  error, i.e. the development server was not running during this review. UI behavior was
  therefore verified through the Flask test client and template review.
- To start the application:

  ```powershell
  python -m database.seed_data   # only needed if instance/greenleaf.db is empty
  python app.py
  ```

  Then open <http://127.0.0.1:5000> and log in as `admin` / `admin123` or
  `cashier` / `cashier123`.

---

## 7. Risks, limitations, and recommendations

These are observations, not defects in the requested feature set.

| Area | Observation | Recommendation |
|---|---|---|
| Deployment | `app.py` runs Flask's dev server with `debug=True` | Use a production WSGI server (waitress/gunicorn) and disable debug |
| Secrets | `SECRET_KEY` defaults to a hard-coded development value | Set the `SECRET_KEY` environment variable per environment |
| CSRF | POST forms (login, CRUD, checkout) have no CSRF tokens | Add Flask-WTF / CSRF protection before public exposure |
| Money type | Amounts stored as SQLite `REAL` and rounded in Python | Migrate to integer cents or `Decimal` for strict accounting |
| Dependencies | `matplotlib` is required in `requirements.txt` but unused; versions use lower bounds only | Remove unused dependency and pin/lock versions for reproducible builds |
| Assets | Bootstrap, Bootstrap Icons, and Plotly load from CDNs | Vendor assets locally for offline/air-gapped use |
| Migrations | Schema applied with `CREATE TABLE IF NOT EXISTS`; no migration tool | Add Alembic-style migrations if the schema evolves |
| Auth hardening | No rate limiting or account lockout on login | Add throttling for repeated failed logins |
| Audit trail | Sales record the cashier, but product/supplier edits are not audited | Add an audit log if regulatory traceability is needed |
| Test coverage | Strong on routes, billing, and analytics; validators lack direct unit tests | Add focused unit tests for `utils/validators.py` edge cases |

---

## 8. Conclusion

The GreenLeaf Grocers system is functionally complete for the requested scope. The full
pytest suite passes (36/36) on the first run, the seeded database supports all dashboard
reports, and the code organization (factory + blueprints + data-access modules + validators
+ analytics) is consistent and maintainable.

The only outstanding items were documentation and verification, both completed here:
`README.md` documents setup, roles, routes, schema, CSV format, analytics definitions, and
testing, while this `report.md` records the verification evidence, module status, data
snapshot, and follow-up recommendations. No application files were altered.
