"""Tests for authentication, session handling, and role-based access control."""

from datetime import date
from pathlib import Path

import pytest

from app import create_app
from config import TestConfig
from database.seed_data import seed_database


@pytest.fixture()
def seeded_app(tmp_path: Path):
    db_file = tmp_path / "auth_test.db"
    seed_database(db_path=db_file, reference_date=date(2026, 12, 17), reset=True)

    class CustomTestConfig(TestConfig):
        DATABASE_PATH = str(db_file)
        SECRET_KEY = "test-secret-key"

    app = create_app(CustomTestConfig)
    return app


def _login(client, username: str, password: str, follow_redirects: bool = True):
    return client.post(
        "/login",
        data={"username": username, "password": password},
        follow_redirects=follow_redirects,
    )


def test_unauthenticated_access_redirects_to_login_with_flash(seeded_app) -> None:
    client = seeded_app.test_client()
    for path in ("/products/", "/suppliers/", "/billing/"):
        resp = client.get(path, follow_redirects=True)
        assert resp.status_code == 200
        assert b"Please log in to access this page." in resp.data


def test_invalid_login_shows_friendly_flash(seeded_app) -> None:
    client = seeded_app.test_client()
    resp = _login(client, "admin", "wrong-password", follow_redirects=False)
    assert resp.status_code == 401
    assert b"Invalid username or password." in resp.data


def test_admin_login_and_navigation(seeded_app) -> None:
    client = seeded_app.test_client()
    resp = _login(client, "admin", "admin123")
    assert resp.status_code == 200
    assert b"Welcome back, admin!" in resp.data
    assert b"Product Inventory" in resp.data
    assert b"Suppliers" in resp.data
    assert b"CSV Import" in resp.data


def test_cashier_login_and_rbac_restrictions(seeded_app) -> None:
    client = seeded_app.test_client()
    resp = _login(client, "cashier", "cashier123")
    assert resp.status_code == 200
    assert b"Welcome back, cashier!" in resp.data
    assert b"My Recent Bills" in resp.data
    assert b"CSV Import" not in resp.data

    # Cashier is blocked from all admin routes with friendly flash message
    admin_only_paths = (
        "/products/",
        "/products/add",
        "/products/import",
        "/products/export",
        "/suppliers/",
        "/suppliers/add",
    )
    for path in admin_only_paths:
        blocked = client.get(path, follow_redirects=True)
        assert blocked.status_code == 200
        assert b"Access denied" in blocked.data
        assert b"My Recent Bills" in blocked.data


def test_logout_clears_session(seeded_app) -> None:
    client = seeded_app.test_client()
    _login(client, "admin", "admin123")

    logout_resp = client.post("/logout", follow_redirects=True)
    assert logout_resp.status_code == 200
    assert b"You have been logged out." in logout_resp.data

    after = client.get("/products/", follow_redirects=True)
    assert b"Please log in to access this page." in after.data
