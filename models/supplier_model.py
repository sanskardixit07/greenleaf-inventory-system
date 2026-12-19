"""Supplier CRUD data access helpers."""

import sqlite3
from typing import List, Optional, Tuple

from database.db import PathLike, db_session, get_connection


def list_suppliers(
    search: Optional[str] = None, db_path: Optional[PathLike] = None
) -> List[dict]:
    """Return all suppliers with linked product counts, optionally filtered by search."""
    conn = get_connection(db_path)
    try:
        query = """
            SELECT
                s.supplier_id,
                s.name,
                s.phone,
                s.email,
                COUNT(p.product_id) AS product_count
            FROM suppliers s
            LEFT JOIN products p ON p.supplier_id = s.supplier_id
        """
        params: List[str] = []
        if search and search.strip():
            term = f"%{search.strip()}%"
            query += " WHERE s.name LIKE ? OR s.email LIKE ? OR s.phone LIKE ?"
            params.extend([term, term, term])
        query += " GROUP BY s.supplier_id ORDER BY s.name ASC"
        rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_supplier_by_id(
    supplier_id: int, db_path: Optional[PathLike] = None
) -> Optional[dict]:
    """Fetch a single supplier by ID."""
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            "SELECT supplier_id, name, phone, email FROM suppliers WHERE supplier_id = ?",
            (supplier_id,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_supplier_by_name(
    name: str, db_path: Optional[PathLike] = None
) -> Optional[dict]:
    """Fetch a single supplier by case-insensitive name."""
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            "SELECT supplier_id, name, phone, email FROM suppliers WHERE LOWER(name) = LOWER(?)",
            (name.strip(),),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def create_supplier(
    name: str, phone: str, email: str, db_path: Optional[PathLike] = None
) -> Tuple[bool, str, Optional[int]]:
    """Insert a new supplier. Returns (success, message, supplier_id)."""
    try:
        with db_session(db_path) as conn:
            cursor = conn.execute(
                "INSERT INTO suppliers (name, phone, email) VALUES (?, ?, ?)",
                (name.strip(), phone.strip(), email.strip()),
            )
            return True, f"Supplier '{name.strip()}' added successfully.", cursor.lastrowid
    except sqlite3.IntegrityError:
        return False, "A supplier with that name or email already exists.", None


def update_supplier(
    supplier_id: int,
    name: str,
    phone: str,
    email: str,
    db_path: Optional[PathLike] = None,
) -> Tuple[bool, str]:
    """Update an existing supplier. Returns (success, message)."""
    try:
        with db_session(db_path) as conn:
            cursor = conn.execute(
                """
                UPDATE suppliers
                SET name = ?, phone = ?, email = ?
                WHERE supplier_id = ?
                """,
                (name.strip(), phone.strip(), email.strip(), supplier_id),
            )
            if cursor.rowcount == 0:
                return False, "Supplier not found."
            return True, f"Supplier '{name.strip()}' updated successfully."
    except sqlite3.IntegrityError:
        return False, "Another supplier with that name or email already exists."


def delete_supplier(
    supplier_id: int, db_path: Optional[PathLike] = None
) -> Tuple[bool, str]:
    """Delete a supplier if no products depend on it."""
    try:
        with db_session(db_path) as conn:
            cursor = conn.execute(
                "DELETE FROM suppliers WHERE supplier_id = ?",
                (supplier_id,),
            )
            if cursor.rowcount == 0:
                return False, "Supplier not found."
            return True, "Supplier deleted successfully."
    except sqlite3.IntegrityError:
        return (
            False,
            "Cannot delete supplier because one or more products are linked to it.",
        )
