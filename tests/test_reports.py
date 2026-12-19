"""Tests for admin analytics dashboard, pandas KPIs, Plotly charts, and CSV exports."""

from datetime import date
from pathlib import Path

import pytest

from app import create_app
from config import TestConfig
from database.seed_data import seed_database
from reports.analytics import build_dashboard_analytics


@pytest.fixture()
def reports_env(tmp_path: Path):
    db_file = tmp_path / "reports_test.db"
    ref_date = date(2026, 12, 17)
    seed_database(db_path=db_file, reference_date=ref_date, reset=True)

    class CustomTestConfig(TestConfig):
        DATABASE_PATH = str(db_file)
        SECRET_KEY = "test-secret-key"

    app = create_app(CustomTestConfig)
    return app, db_file, ref_date


def _login(client, username: str, password: str):
    return client.post(
        "/login",
        data={"username": username, "password": password},
        follow_redirects=True,
    )


def test_reports_require_admin_role(reports_env) -> None:
    app, _, _ = reports_env
    anon_client = app.test_client()
    for path in ("/reports/", "/reports/export/daily_sales"):
        resp = anon_client.get(path, follow_redirects=True)
        assert resp.status_code == 200
        assert b"Please log in to access this page." in resp.data

    cashier_client = app.test_client()
    _login(cashier_client, "cashier", "cashier123")
    for path in ("/reports/", "/reports/export/low_stock"):
        blocked = cashier_client.get(path, follow_redirects=True)
        assert blocked.status_code == 200
        assert b"Access denied" in blocked.data
        assert b"My Recent Bills" in blocked.data


def test_analytics_kpis_charts_and_reports_computation(reports_env) -> None:
    _, db_file, ref_date = reports_env

    full = build_dashboard_analytics(
        start_date="2026-07-01",
        end_date="2026-12-17",
        metric="revenue",
        db_path=db_file,
        reference_date=ref_date,
    )
    kpis = full["kpis"]
    assert kpis["bill_count"] == 560
    assert kpis["total_revenue"] > 0
    assert kpis["avg_bill_value"] == pytest.approx(
        kpis["total_revenue"] / kpis["bill_count"], abs=0.02
    )
    assert kpis["stock_turnover_ratio"] > 0
    assert kpis["low_stock_count"] >= 5
    assert 0 < kpis["top_category_share"] <= 100
    assert kpis["top_category_name"] != "N/A"

    # Narrower range returns fewer bills
    narrow = build_dashboard_analytics(
        start_date="2026-12-01",
        end_date="2026-12-17",
        metric="quantity",
        db_path=db_file,
        reference_date=ref_date,
    )
    assert 0 < narrow["kpis"]["bill_count"] < full["kpis"]["bill_count"]
    assert "Units Sold" in narrow["charts"]["top_products"]
    assert "Quantity" in narrow["charts"]["category_share"]

    # Operational report tables
    assert len(full["tables"]["low_stock"]) == kpis["low_stock_count"]
    assert all(
        row["stock_qty"] <= row["reorder_level"]
        for row in full["tables"]["low_stock"]
    )
    assert len(full["tables"]["expiring"]) >= 5
    assert all(row["days_remaining"] <= 15 for row in full["tables"]["expiring"])
    assert len(full["tables"]["slow_moving"]) >= 5
    assert all(
        row["units_sold_30d"] <= 2 for row in full["tables"]["slow_moving"]
    )


def test_analytics_handles_empty_date_range_gracefully(reports_env) -> None:
    _, db_file, ref_date = reports_env
    empty = build_dashboard_analytics(
        start_date="2099-01-01",
        end_date="2099-01-31",
        metric="revenue",
        db_path=db_file,
        reference_date=ref_date,
    )
    assert empty["kpis"]["bill_count"] == 0
    assert empty["kpis"]["total_revenue"] == 0.0
    assert empty["kpis"]["avg_bill_value"] == 0.0
    assert empty["kpis"]["top_category_name"] == "N/A"
    assert "No sales recorded" in empty["charts"]["daily_trend"]


def test_dashboard_route_and_metric_toggle(reports_env) -> None:
    app, _, _ = reports_env
    client = app.test_client()
    _login(client, "admin", "admin123")

    resp = client.get("/reports/?start_date=2026-07-01&end_date=2026-12-17")
    assert resp.status_code == 200
    assert b"Analytics Dashboard" in resp.data
    assert b"Total Revenue" in resp.data
    assert b"Average Bill Value" in resp.data
    assert b"Stock Turnover Ratio" in resp.data
    assert b"Low-Stock Alert Report" in resp.data
    assert b"Expiry Report" in resp.data
    assert b"Slow-Moving Products" in resp.data
    assert b"plotly" in resp.data.lower()

    qty_resp = client.get(
        "/reports/?start_date=2026-07-01&end_date=2026-12-17&metric=quantity"
    )
    assert qty_resp.status_code == 200
    assert b"Units Sold" in qty_resp.data

    # Invalid date range falls back cleanly with warning flash
    bad_range = client.get("/reports/?start_date=2026-12-31&end_date=2026-01-01")
    assert bad_range.status_code == 200
    assert b"Start date cannot be after end date" in bad_range.data


def test_all_report_csv_exports(reports_env) -> None:
    app, _, _ = reports_env
    client = app.test_client()
    _login(client, "admin", "admin123")

    expected_headers = {
        "daily_sales": b"sale_date,bill_count,units_sold,total_revenue,avg_bill_value",
        "monthly_sales": b"month,bill_count,units_sold,total_revenue,avg_bill_value",
        "top_products": b"product_id,name,category,supplier_name,units_sold,total_revenue,stock_qty",
        "slow_moving": b"product_id,name,category,supplier_name,stock_qty,unit_price,units_sold_30d",
        "low_stock": b"product_id,name,category,stock_qty,reorder_level,shortage",
        "expiring": b"product_id,name,category,expiry_date,days_remaining,status",
    }

    for report_name, header_bytes in expected_headers.items():
        resp = client.get(
            f"/reports/export/{report_name}?start_date=2026-07-01&end_date=2026-12-17"
        )
        assert resp.status_code == 200
        assert "text/csv" in resp.content_type
        assert header_bytes in resp.data

    unknown = client.get("/reports/export/nonexistent", follow_redirects=True)
    assert unknown.status_code == 200
    assert b"Unknown report requested" in unknown.data
