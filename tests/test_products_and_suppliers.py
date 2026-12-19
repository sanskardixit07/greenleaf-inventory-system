"""Tests for Product CRUD, Supplier CRUD, filtering, and CSV bulk import."""

from datetime import date
import io
from pathlib import Path

import pytest

from app import create_app
from config import TestConfig
from database.db import get_connection
from database.seed_data import seed_database
from models.product_model import list_products
from models.supplier_model import list_suppliers


@pytest.fixture()
def admin_client(tmp_path: Path):
    db_file = tmp_path / "crud_test.db"
    seed_database(db_path=db_file, reference_date=date(2026, 12, 17), reset=True)

    class CustomTestConfig(TestConfig):
        DATABASE_PATH = str(db_file)
        SECRET_KEY = "test-secret-key"

    app = create_app(CustomTestConfig)
    client = app.test_client()
    client.post("/login", data={"username": "admin", "password": "admin123"})
    return client, db_file


def test_product_crud_lifecycle(admin_client) -> None:
    client, db_file = admin_client
    suppliers = list_suppliers(db_path=db_file)
    supplier_id = suppliers[0]["supplier_id"]

    # Create
    create_resp = client.post(
        "/products/add",
        data={
            "name": "Organic Oat Milk 1L",
            "category": "Dairy",
            "unit_price": "4.25",
            "stock_qty": "30",
            "reorder_level": "10",
            "expiry_date": "2027-01-20",
            "supplier_id": str(supplier_id),
        },
        follow_redirects=True,
    )
    assert create_resp.status_code == 200
    assert b"added successfully" in create_resp.data

    created = [
        p for p in list_products(search="Organic Oat Milk 1L", db_path=db_file)
    ][0]

    # Edit
    edit_resp = client.post(
        f"/products/{created['product_id']}/edit",
        data={
            "name": "Organic Oat Milk Barista 1L",
            "category": "Beverages",
            "unit_price": "4.75",
            "stock_qty": "12",
            "reorder_level": "10",
            "expiry_date": "2027-02-01",
            "supplier_id": str(supplier_id),
        },
        follow_redirects=True,
    )
    assert edit_resp.status_code == 200
    assert b"updated successfully" in edit_resp.data
    assert b"Organic Oat Milk Barista 1L" in edit_resp.data

    # Delete
    del_resp = client.post(
        f"/products/{created['product_id']}/delete", follow_redirects=True
    )
    assert del_resp.status_code == 200
    assert b"Product deleted successfully." in del_resp.data


def test_product_search_category_and_low_stock_filters(admin_client) -> None:
    client, _ = admin_client

    resp_search = client.get("/products/?q=Whole+Milk")
    assert resp_search.status_code == 200
    assert b"Whole Milk 1L" in resp_search.data
    assert b"Basmati Rice 2kg" not in resp_search.data

    resp_low_stock = client.get("/products/?category=Dairy&low_stock=1")
    assert resp_low_stock.status_code == 200
    assert b"Greek Yogurt Plain 500g" in resp_low_stock.data
    assert b"Whole Milk 1L" not in resp_low_stock.data


def test_product_delete_with_sales_fails_gracefully(admin_client) -> None:
    client, db_file = admin_client
    conn = get_connection(db_file)
    try:
        sold_product_id = conn.execute(
            "SELECT product_id FROM sale_items LIMIT 1"
        ).fetchone()[0]
    finally:
        conn.close()

    resp = client.post(
        f"/products/{sold_product_id}/delete", follow_redirects=True
    )
    assert resp.status_code == 200
    assert b"Cannot delete this product" in resp.data


def test_supplier_crud_and_fk_delete_guard(admin_client) -> None:
    client, db_file = admin_client

    # Add
    add_resp = client.post(
        "/suppliers/add",
        data={
            "name": "FreshCoast Imports",
            "phone": "+1-555-300-1122",
            "email": "hello@freshcoast.com",
        },
        follow_redirects=True,
    )
    assert add_resp.status_code == 200
    assert b"FreshCoast Imports" in add_resp.data

    added = [s for s in list_suppliers(search="FreshCoast", db_path=db_file)][0]

    # Edit
    edit_resp = client.post(
        f"/suppliers/{added['supplier_id']}/edit",
        data={
            "name": "FreshCoast Organic Imports",
            "phone": "+1-555-300-9988",
            "email": "orders@freshcoast.com",
        },
        follow_redirects=True,
    )
    assert edit_resp.status_code == 200
    assert b"FreshCoast Organic Imports" in edit_resp.data

    # Delete unused supplier succeeds
    del_ok = client.post(
        f"/suppliers/{added['supplier_id']}/delete", follow_redirects=True
    )
    assert del_ok.status_code == 200
    assert b"Supplier deleted successfully." in del_ok.data

    # Delete supplier with linked products is blocked cleanly
    linked_supplier_id = list_suppliers(db_path=db_file)[0]["supplier_id"]
    del_blocked = client.post(
        f"/suppliers/{linked_supplier_id}/delete", follow_redirects=True
    )
    assert del_blocked.status_code == 200
    assert b"Cannot delete supplier" in del_blocked.data


def test_csv_import_validates_and_skips_malformed_rows(admin_client) -> None:
    client, db_file = admin_client
    csv_content = "\n".join(
        [
            "name,category,unit_price,stock_qty,reorder_level,expiry_date,supplier_name",
            "Organic Kefir 500ml,Dairy,4.49,20,8,2027-02-15,MeadowBrook Dairy Co.",
            "Bad Price Apple,Produce,-1.50,10,5,2027-01-15,SunValley Organic Farms",
            "Bad Stock Rice,Grains,5.00,-4,5,2027-06-01,HarvestMill Grains & Pulses",
            "Bad Date Bread,Bakery,3.99,12,5,15-02-2027,GoldenCrust Artisan Bakery",
            "Bad Supplier Item,Snacks,2.50,10,5,2027-05-01,NonExistent Supplier",
            "Whole Milk 1L,Dairy,3.49,10,5,2027-02-01,MeadowBrook Dairy Co.",
            "Steel Scrubber 2ct,Household,2.99,15,5,,EcoHome Essentials Ltd.",
        ]
    ).encode("utf-8")

    resp = client.post(
        "/products/import",
        data={"csv_file": (io.BytesIO(csv_content), "products.csv")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 200
    assert b"Imported: 2" in resp.data
    assert b"Skipped: 5" in resp.data
    assert b"Bad Price Apple" in resp.data
    assert b"Bad Stock Rice" in resp.data
    assert b"Bad Date Bread" in resp.data
    assert b"Bad Supplier Item" in resp.data
    assert b"Whole Milk 1L" in resp.data

    assert len(list_products(search="Organic Kefir 500ml", db_path=db_file)) == 1
    assert len(list_products(search="Steel Scrubber 2ct", db_path=db_file)) == 1
    assert len(list_products(search="Bad Price Apple", db_path=db_file)) == 0


def test_csv_import_rejects_missing_required_columns(admin_client) -> None:
    client, _ = admin_client
    bad_csv = b"name,category,unit_price\nTest Item,Dairy,2.99\n"

    resp = client.post(
        "/products/import",
        data={"csv_file": (io.BytesIO(bad_csv), "bad.csv")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 400
    assert b"Missing required CSV column(s)" in resp.data


def test_csv_export_and_template_download(admin_client) -> None:
    client, _ = admin_client

    tmpl = client.get("/products/import/template")
    assert tmpl.status_code == 200
    assert "text/csv" in tmpl.content_type
    assert b"supplier_name" in tmpl.data

    exp = client.get("/products/export?category=Dairy")
    assert exp.status_code == 200
    assert "text/csv" in exp.content_type
    assert b"Whole Milk 1L" in exp.data
