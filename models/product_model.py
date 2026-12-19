"""Product CRUD and bulk import data access helpers."""

import sqlite3
from typing import Any, Dict, List, Optional, Tuple

from database.db import PathLike, db_session, get_connection


def list_products(
    search: Optional[str] = None,
    category: Optional[str] = None,
    low_stock_only: bool = False,
    db_path: Optional[PathLike] = None,
) -> List[dict]:
    """Return products joined with supplier info, filtered by search, category, and stock."""
    conn = get_connection(db_path)
    try:
        query = """
            SELECT
                p.product_id,
                p.name,
                p.category,
                p.unit_price,
                p.stock_qty,
                p.reorder_level,
                p.expiry_date,
                p.supplier_id,
                s.name AS supplier_name
            FROM products p
            JOIN suppliers s ON s.supplier_id = p.supplier_id
            WHERE 1 = 1
        """
        params: List[Any] = []

        if search and search.strip():
            term = f"%{search.strip()}%"
            query += " AND (p.name LIKE ? OR s.name LIKE ?)"
            params.extend([term, term])

        if category and category.strip():
            query += " AND p.category = ?"
            params.append(category.strip())

        if low_stock_only:
            query += " AND p.stock_qty <= p.reorder_level"

        query += " ORDER BY p.name ASC"
        rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_product_by_id(
    product_id: int, db_path: Optional[PathLike] = None
) -> Optional[dict]:
    """Fetch a single product with supplier name by ID."""
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            """
            SELECT
                p.product_id,
                p.name,
                p.category,
                p.unit_price,
                p.stock_qty,
                p.reorder_level,
                p.expiry_date,
                p.supplier_id,
                s.name AS supplier_name
            FROM products p
            JOIN suppliers s ON s.supplier_id = p.supplier_id
            WHERE p.product_id = ?
            """,
            (product_id,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def create_product(
    data: Dict[str, Any], db_path: Optional[PathLike] = None
) -> Tuple[bool, str, Optional[int]]:
    """Create a new product record. Returns (success, message, product_id)."""
    try:
        with db_session(db_path) as conn:
            cursor = conn.execute(
                """
                INSERT INTO products (
                    name, category, unit_price, stock_qty, reorder_level, expiry_date, supplier_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data["name"],
                    data["category"],
                    data["unit_price"],
                    data["stock_qty"],
                    data["reorder_level"],
                    data["expiry_date"],
                    data["supplier_id"],
                ),
            )
            return True, f"Product '{data['name']}' added successfully.", cursor.lastrowid
    except sqlite3.IntegrityError as exc:
        msg = str(exc).lower()
        if "unique" in msg:
            return False, f"A product named '{data['name']}' already exists.", None
        if "foreign key" in msg:
            return False, "Selected supplier does not exist.", None
        return False, "Unable to save product due to a data constraint error.", None


def update_product(
    product_id: int, data: Dict[str, Any], db_path: Optional[PathLike] = None
) -> Tuple[bool, str]:
    """Update an existing product record. Returns (success, message)."""
    try:
        with db_session(db_path) as conn:
            cursor = conn.execute(
                """
                UPDATE products
                SET name = ?,
                    category = ?,
                    unit_price = ?,
                    stock_qty = ?,
                    reorder_level = ?,
                    expiry_date = ?,
                    supplier_id = ?
                WHERE product_id = ?
                """,
                (
                    data["name"],
                    data["category"],
                    data["unit_price"],
                    data["stock_qty"],
                    data["reorder_level"],
                    data["expiry_date"],
                    data["supplier_id"],
                    product_id,
                ),
            )
            if cursor.rowcount == 0:
                return False, "Product not found."
            return True, f"Product '{data['name']}' updated successfully."
    except sqlite3.IntegrityError as exc:
        msg = str(exc).lower()
        if "unique" in msg:
            return False, f"Another product named '{data['name']}' already exists."
        if "foreign key" in msg:
            return False, "Selected supplier does not exist."
        return False, "Unable to update product due to a data constraint error."


def delete_product(
    product_id: int, db_path: Optional[PathLike] = None
) -> Tuple[bool, str]:
    """Delete a product if it has no associated sales history."""
    try:
        with db_session(db_path) as conn:
            cursor = conn.execute(
                "DELETE FROM products WHERE product_id = ?",
                (product_id,),
            )
            if cursor.rowcount == 0:
                return False, "Product not found."
            return True, "Product deleted successfully."
    except sqlite3.IntegrityError:
        return (
            False,
            "Cannot delete this product because it appears in existing sales records.",
        )


def bulk_insert_products(
    rows: List[Dict[str, Any]], db_path: Optional[PathLike] = None
) -> Tuple[int, List[str]]:
    """Insert validated product dicts, skipping duplicates gracefully.

    Returns (inserted_count, row_error_messages).
    """
    inserted = 0
    errors: List[str] = []

    with db_session(db_path) as conn:
        for item in rows:
            row_num = item.get("_row_num", "?")
            try:
                conn.execute(
                    """
                    INSERT INTO products (
                        name, category, unit_price, stock_qty, reorder_level, expiry_date, supplier_id
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item["name"],
                        item["category"],
                        item["unit_price"],
                        item["stock_qty"],
                        item["reorder_level"],
                        item["expiry_date"],
                        item["supplier_id"],
                    ),
                )
                inserted += 1
            except sqlite3.IntegrityError as exc:
                msg = str(exc).lower()
                if "unique" in msg:
                    errors.append(
                        f"Row {row_num} ({item['name']}): product already exists and was skipped."
                    )
                else:
                    errors.append(
                        f"Row {row_num} ({item['name']}): database constraint error ({exc})."
                    )

    return inserted, errors
