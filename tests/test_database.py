"""Tests for database schema initialization, constraints, and seed data."""

from datetime import date, timedelta
from pathlib import Path
import sqlite3

import pytest
from werkzeug.security import check_password_hash

from app import create_app
from config import TestConfig
from database.db import get_connection, init_db
from database.seed_data import CATEGORIES, seed_database


def test_init_db_supports_custom_test_path(tmp_path: Path) -> None:
    db_file = tmp_path / "isolated_test.db"
    resolved = init_db(db_path=db_file)

    assert Path(resolved).exists()
    conn = get_connection(db_file)
    try:
        tables = {
            row["name"]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        assert {"users", "suppliers", "products", "sales", "sale_items"}.issubset(
            tables
        )
        fk_enabled = conn.execute("PRAGMA foreign_keys").fetchone()[0]
        assert fk_enabled == 1
    finally:
        conn.close()


def test_schema_constraints_enforced(tmp_path: Path) -> None:
    db_file = tmp_path / "constraints.db"
    init_db(db_path=db_file)

    conn = get_connection(db_file)
    try:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                ("baduser", "hash", "manager"),
            )

        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO products (
                    name, category, unit_price, stock_qty, reorder_level, expiry_date, supplier_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                ("Missing Supplier Item", "Dairy", 2.5, 10, 5, "2027-01-01", 999),
            )
    finally:
        conn.close()


def test_seed_database_populates_expected_records(tmp_path: Path) -> None:
    db_file = tmp_path / "seeded_test.db"
    ref_date = date(2026, 12, 17)

    summary = seed_database(db_path=db_file, reference_date=ref_date, reset=True)
    assert summary["seeded"] is True
    assert summary["users"] == 2
    assert 5 <= summary["suppliers"] <= 8
    assert summary["products"] >= 55
    assert summary["sales"] >= 500
    assert summary["sale_items"] >= summary["sales"]

    conn = get_connection(db_file)
    try:
        # Verify default users and password hashes
        users = {
            r["username"]: r
            for r in conn.execute("SELECT username, password_hash, role FROM users")
        }
        assert set(users.keys()) == {"admin", "cashier"}
        assert users["admin"]["role"] == "admin"
        assert users["cashier"]["role"] == "cashier"
        assert check_password_hash(users["admin"]["password_hash"], "admin123")
        assert check_password_hash(users["cashier"]["password_hash"], "cashier123")

        # Verify all 7 product categories are populated
        found_categories = {
            r["category"]
            for r in conn.execute("SELECT DISTINCT category FROM products")
        }
        assert found_categories == set(CATEGORIES)

        # Verify low-stock items exist
        low_stock_count = conn.execute(
            "SELECT COUNT(*) FROM products WHERE stock_qty <= reorder_level"
        ).fetchone()[0]
        assert low_stock_count >= 5

        # Verify items expiring within the next 15 days exist
        cutoff = (ref_date + timedelta(days=15)).isoformat()
        expiring_soon_count = conn.execute(
            """
            SELECT COUNT(*) FROM products
            WHERE expiry_date IS NOT NULL
              AND expiry_date >= ?
              AND expiry_date <= ?
            """,
            (ref_date.isoformat(), cutoff),
        ).fetchone()[0]
        assert expiring_soon_count >= 5

        # Verify sales span several months (>= 120 days)
        min_date, max_date = conn.execute(
            "SELECT MIN(sale_date), MAX(sale_date) FROM sales"
        ).fetchone()
        span_days = (date.fromisoformat(max_date) - date.fromisoformat(min_date)).days
        assert span_days >= 120

        # Verify every sale total_amount matches sum(quantity * price)
        mismatches = conn.execute(
            """
            SELECT s.sale_id, s.total_amount, ROUND(SUM(si.quantity * si.price), 2) AS calc_total
            FROM sales s
            JOIN sale_items si ON si.sale_id = s.sale_id
            GROUP BY s.sale_id
            HAVING ABS(s.total_amount - calc_total) > 0.01
            """
        ).fetchall()
        assert mismatches == []

        # Verify slow-moving products in the last 30 days exist
        recent_cutoff = (ref_date - timedelta(days=30)).isoformat()
        slow_moving = conn.execute(
            """
            SELECT p.product_id, p.name, COALESCE(SUM(
                CASE WHEN s.sale_date >= ? THEN si.quantity ELSE 0 END
            ), 0) AS recent_qty
            FROM products p
            LEFT JOIN sale_items si ON si.product_id = p.product_id
            LEFT JOIN sales s ON s.sale_id = si.sale_id
            GROUP BY p.product_id
            HAVING recent_qty <= 2
            """,
            (recent_cutoff,),
        ).fetchall()
        assert len(slow_moving) >= 5
    finally:
        conn.close()


def test_seed_database_is_idempotent_without_reset(tmp_path: Path) -> None:
    db_file = tmp_path / "idempotent.db"
    first = seed_database(db_path=db_file, reset=True)
    second = seed_database(db_path=db_file, reset=False)

    assert first["seeded"] is True
    assert second["seeded"] is False
    assert second["products"] == first["products"]
    assert second["sales"] == first["sales"]


def test_create_app_initializes_test_database(tmp_path: Path) -> None:
    class CustomTestConfig(TestConfig):
        DATABASE_PATH = str(tmp_path / "app_test.db")

    app = create_app(CustomTestConfig)
    assert app.config["TESTING"] is True
    assert Path(CustomTestConfig.DATABASE_PATH).exists()
