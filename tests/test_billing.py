"""Tests for multi-item billing, transactional rollback, validation, and invoices."""

from datetime import date
from pathlib import Path

import pytest

from app import create_app
from config import TestConfig
from database.db import get_connection
from database.seed_data import seed_database


@pytest.fixture()
def billing_env(tmp_path: Path):
    db_file = tmp_path / "billing_test.db"
    seed_database(db_path=db_file, reference_date=date(2026, 12, 17), reset=True)

    class CustomTestConfig(TestConfig):
        DATABASE_PATH = str(db_file)
        SECRET_KEY = "test-secret-key"

    app = create_app(CustomTestConfig)
    return app, db_file


def _login(client, username: str, password: str):
    return client.post(
        "/login",
        data={"username": username, "password": password},
        follow_redirects=True,
    )


def _get_product(db_file: Path, name: str):
    conn = get_connection(db_file)
    try:
        return dict(
            conn.execute(
                "SELECT product_id, name, unit_price, stock_qty FROM products WHERE name = ?",
                (name,),
            ).fetchone()
        )
    finally:
        conn.close()


def _counts(db_file: Path):
    conn = get_connection(db_file)
    try:
        sales_count = conn.execute("SELECT COUNT(*) FROM sales").fetchone()[0]
        items_count = conn.execute("SELECT COUNT(*) FROM sale_items").fetchone()[0]
        return sales_count, items_count
    finally:
        conn.close()


def test_multi_item_billing_with_percent_discount_deducts_stock(billing_env) -> None:
    app, db_file = billing_env
    client = app.test_client()
    _login(client, "cashier", "cashier123")

    p1 = _get_product(db_file, "Whole Milk 1L")
    p2 = _get_product(db_file, "Basmati Rice 2kg")
    before_sales, before_items = _counts(db_file)

    resp = client.post(
        "/billing/checkout",
        data={
            "product_id": [str(p1["product_id"]), str(p2["product_id"])],
            "quantity": ["2", "3"],
            "discount_type": "percent",
            "discount_value": "10",
            "sale_date": "2026-12-17",
            "sale_time": "14:30:00",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"INVOICE #" in resp.data
    assert b"Whole Milk 1L" in resp.data
    assert b"Basmati Rice 2kg" in resp.data

    expected_subtotal = round(2 * p1["unit_price"] + 3 * p2["unit_price"], 2)
    expected_discount = round(expected_subtotal * 0.10, 2)
    expected_total = round(expected_subtotal - expected_discount, 2)
    assert f"₹{expected_subtotal:,.2f}".encode("utf-8") in resp.data
    assert f"-₹{expected_discount:,.2f}".encode("utf-8") in resp.data
    assert f"₹{expected_total:,.2f}".encode("utf-8") in resp.data

    # Verify stock deducted accurately and counts increased
    p1_after = _get_product(db_file, "Whole Milk 1L")
    p2_after = _get_product(db_file, "Basmati Rice 2kg")
    assert p1_after["stock_qty"] == p1["stock_qty"] - 2
    assert p2_after["stock_qty"] == p2["stock_qty"] - 3

    after_sales, after_items = _counts(db_file)
    assert after_sales == before_sales + 1
    assert after_items == before_items + 2


def test_multi_item_billing_with_flat_discount(billing_env) -> None:
    app, db_file = billing_env
    client = app.test_client()
    _login(client, "admin", "admin123")

    p1 = _get_product(db_file, "Basmati Rice 2kg")
    resp = client.post(
        "/billing/checkout",
        data={
            "product_id": [str(p1["product_id"])],
            "quantity": ["2"],
            "discount_type": "flat",
            "discount_value": "2.50",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    expected_total = round(2 * p1["unit_price"] - 2.50, 2)
    assert f"₹{expected_total:,.2f}".encode("utf-8") in resp.data


def test_transaction_rolls_back_when_second_item_exceeds_stock(billing_env) -> None:
    app, db_file = billing_env
    client = app.test_client()
    _login(client, "cashier", "cashier123")

    p1 = _get_product(db_file, "Whole Milk 1L")
    p2 = _get_product(db_file, "Greek Yogurt Plain 500g")
    before_sales, before_items = _counts(db_file)

    resp = client.post(
        "/billing/checkout",
        data={
            "product_id": [str(p1["product_id"]), str(p2["product_id"])],
            "quantity": ["3", str(p2["stock_qty"] + 5)],
            "discount_type": "none",
            "discount_value": "0",
        },
    )
    assert resp.status_code == 400
    assert b"Insufficient stock" in resp.data

    # Item 1 stock must remain untouched (full rollback)
    assert _get_product(db_file, "Whole Milk 1L")["stock_qty"] == p1["stock_qty"]
    assert _get_product(db_file, "Greek Yogurt Plain 500g")["stock_qty"] == p2["stock_qty"]
    assert _counts(db_file) == (before_sales, before_items)


def test_duplicate_product_rows_cannot_exceed_stock(billing_env) -> None:
    app, db_file = billing_env
    client = app.test_client()
    _login(client, "cashier", "cashier123")

    p = _get_product(db_file, "Fresh Paneer 200g")
    half_plus = p["stock_qty"]

    resp = client.post(
        "/billing/checkout",
        data={
            "product_id": [str(p["product_id"]), str(p["product_id"])],
            "quantity": [str(half_plus), "1"],
            "discount_type": "none",
            "discount_value": "0",
        },
    )
    assert resp.status_code == 400
    assert b"Insufficient stock" in resp.data
    assert _get_product(db_file, "Fresh Paneer 200g")["stock_qty"] == p["stock_qty"]


@pytest.mark.parametrize(
    "payload,expected_fragment",
    [
        (
            {"product_id": [], "quantity": []},
            b"Please add at least one product",
        ),
        (
            {"product_id": ["1"], "quantity": ["0"]},
            b"greater than 0",
        ),
        (
            {"product_id": ["1"], "quantity": ["-3"]},
            b"greater than 0",
        ),
        (
            {"product_id": ["1"], "quantity": ["abc"]},
            b"greater than 0",
        ),
        (
            {
                "product_id": ["1"],
                "quantity": ["1"],
                "discount_type": "flat",
                "discount_value": "-5",
            },
            b"cannot be negative",
        ),
        (
            {
                "product_id": ["1"],
                "quantity": ["1"],
                "discount_type": "percent",
                "discount_value": "120",
            },
            b"cannot exceed 100%",
        ),
        (
            {
                "product_id": ["1"],
                "quantity": ["1"],
                "sale_date": "2026-02-30",
            },
            b"Sale date must be a valid date",
        ),
        (
            {
                "product_id": ["1"],
                "quantity": ["1"],
                "sale_time": "25:99:00",
            },
            b"Sale time must be a valid time",
        ),
    ],
)
def test_billing_validation_rejects_bad_inputs(
    billing_env, payload, expected_fragment: bytes
) -> None:
    app, db_file = billing_env
    client = app.test_client()
    _login(client, "cashier", "cashier123")
    before_sales, before_items = _counts(db_file)

    resp = client.post("/billing/checkout", data=payload)
    assert resp.status_code == 400
    assert expected_fragment in resp.data
    assert _counts(db_file) == (before_sales, before_items)


def test_flat_discount_exceeding_subtotal_is_rejected(billing_env) -> None:
    app, db_file = billing_env
    client = app.test_client()
    _login(client, "cashier", "cashier123")
    p1 = _get_product(db_file, "Whole Milk 1L")

    resp = client.post(
        "/billing/checkout",
        data={
            "product_id": [str(p1["product_id"])],
            "quantity": ["1"],
            "discount_type": "flat",
            "discount_value": "999.00",
        },
    )
    assert resp.status_code == 400
    assert b"cannot exceed bill subtotal" in resp.data
    assert _get_product(db_file, "Whole Milk 1L")["stock_qty"] == p1["stock_qty"]


def test_receipt_csv_download_and_cashier_ownership_rbac(billing_env) -> None:
    app, db_file = billing_env
    conn = get_connection(db_file)
    try:
        admin_sale_id = conn.execute(
            """
            SELECT s.sale_id
            FROM sales s
            JOIN users u ON u.user_id = s.user_id
            WHERE u.username = 'admin'
            ORDER BY s.sale_id DESC
            LIMIT 1
            """
        ).fetchone()[0]
        cashier_sale_id = conn.execute(
            """
            SELECT s.sale_id
            FROM sales s
            JOIN users u ON u.user_id = s.user_id
            WHERE u.username = 'cashier'
            ORDER BY s.sale_id DESC
            LIMIT 1
            """
        ).fetchone()[0]
    finally:
        conn.close()

    # Cashier can view & download own bill
    cashier_client = app.test_client()
    _login(cashier_client, "cashier", "cashier123")

    own_receipt = cashier_client.get(f"/billing/receipt/{cashier_sale_id}")
    assert own_receipt.status_code == 200
    assert f"INVOICE #{cashier_sale_id}".encode() in own_receipt.data

    own_csv = cashier_client.get(f"/billing/receipt/{cashier_sale_id}/csv")
    assert own_csv.status_code == 200
    assert "text/csv" in own_csv.content_type
    assert b"Final Total" in own_csv.data

    # Cashier cannot view or download admin's bill
    blocked_receipt = cashier_client.get(
        f"/billing/receipt/{admin_sale_id}", follow_redirects=True
    )
    assert blocked_receipt.status_code == 200
    assert b"Access denied" in blocked_receipt.data

    blocked_csv = cashier_client.get(
        f"/billing/receipt/{admin_sale_id}/csv", follow_redirects=True
    )
    assert blocked_csv.status_code == 200
    assert b"Access denied" in blocked_csv.data

    # Admin can view any bill
    admin_client = app.test_client()
    _login(admin_client, "admin", "admin123")
    any_receipt = admin_client.get(f"/billing/receipt/{cashier_sale_id}")
    assert any_receipt.status_code == 200
    assert f"INVOICE #{cashier_sale_id}".encode() in any_receipt.data
