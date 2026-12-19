"""Sales and billing data access with single-transaction checkout."""

from typing import Any, Dict, List, Optional, Tuple

from database.db import PathLike, db_session, get_connection


class BillingTransactionError(Exception):
    """Raised when a billing transaction fails validation or stock checks."""


def list_recent_sales_by_user(
    user_id: int, limit: int = 25, db_path: Optional[PathLike] = None
) -> List[dict]:
    """Fetch recent sales created by a specific user with item counts."""
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """
            SELECT
                s.sale_id,
                s.sale_date,
                s.sale_time,
                s.total_amount,
                u.username,
                COUNT(si.sale_item_id) AS line_count,
                COALESCE(SUM(si.quantity), 0) AS total_units
            FROM sales s
            JOIN users u ON u.user_id = s.user_id
            LEFT JOIN sale_items si ON si.sale_id = s.sale_id
            WHERE s.user_id = ?
            GROUP BY s.sale_id
            ORDER BY s.sale_date DESC, s.sale_time DESC, s.sale_id DESC
            LIMIT ?
            """,
            (user_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_sale_with_items(
    sale_id: int, db_path: Optional[PathLike] = None
) -> Optional[dict]:
    """Fetch a complete bill with header metadata, line items, and discount breakdown."""
    conn = get_connection(db_path)
    try:
        sale_row = conn.execute(
            """
            SELECT
                s.sale_id,
                s.sale_date,
                s.sale_time,
                s.user_id,
                s.total_amount,
                u.username AS cashier_username,
                u.role AS cashier_role
            FROM sales s
            JOIN users u ON u.user_id = s.user_id
            WHERE s.sale_id = ?
            """,
            (sale_id,),
        ).fetchone()
        if sale_row is None:
            return None

        item_rows = conn.execute(
            """
            SELECT
                si.sale_item_id,
                si.product_id,
                p.name AS product_name,
                p.category,
                si.quantity,
                si.price,
                ROUND(si.quantity * si.price, 2) AS line_total
            FROM sale_items si
            JOIN products p ON p.product_id = si.product_id
            WHERE si.sale_id = ?
            ORDER BY si.sale_item_id ASC
            """,
            (sale_id,),
        ).fetchall()

        items = [dict(r) for r in item_rows]
        subtotal = round(sum(float(item["line_total"]) for item in items), 2)
        total_amount = round(float(sale_row["total_amount"]), 2)
        discount_amount = round(max(0.0, subtotal - total_amount), 2)

        sale = dict(sale_row)
        sale["items"] = items
        sale["subtotal"] = subtotal
        sale["discount_amount"] = discount_amount
        sale["total_amount"] = total_amount
        return sale
    finally:
        conn.close()


def create_sale_transaction(
    user_id: int,
    items: List[Dict[str, int]],
    sale_date: str,
    sale_time: str,
    discount_type: str = "none",
    discount_value: float = 0.0,
    db_path: Optional[PathLike] = None,
) -> Tuple[bool, str, Optional[int]]:
    """Create a multi-item sale and deduct product stock inside one SQLite transaction.

    Rolls back the entire transaction if any item is missing, fails validation,
    has insufficient stock, or if the discount exceeds the subtotal.
    """
    if not items:
        return False, "Please add at least one product to the bill.", None

    try:
        with db_session(db_path) as conn:
            conn.execute("BEGIN IMMEDIATE;")

            resolved_lines: List[Tuple[int, int, float]] = []
            subtotal = 0.0

            for entry in items:
                pid = int(entry["product_id"])
                qty = int(entry["quantity"])
                if qty <= 0:
                    raise BillingTransactionError(
                        "Item quantity must be greater than 0."
                    )

                product = conn.execute(
                    """
                    SELECT product_id, name, unit_price, stock_qty
                    FROM products
                    WHERE product_id = ?
                    """,
                    (pid,),
                ).fetchone()

                if product is None:
                    raise BillingTransactionError(
                        f"Product ID #{pid} does not exist."
                    )

                available = int(product["stock_qty"])
                if qty > available:
                    raise BillingTransactionError(
                        f"Insufficient stock for '{product['name']}': "
                        f"requested {qty}, only {available} available."
                    )

                unit_price = round(float(product["unit_price"]), 2)
                subtotal = round(subtotal + (qty * unit_price), 2)
                resolved_lines.append((pid, qty, unit_price))

            if discount_type == "percent":
                if discount_value < 0 or discount_value > 100:
                    raise BillingTransactionError(
                        "Percentage discount must be between 0 and 100."
                    )
                discount_amount = round(subtotal * (discount_value / 100.0), 2)
            elif discount_type == "flat":
                if discount_value < 0:
                    raise BillingTransactionError(
                        "Discount amount cannot be negative."
                    )
                if discount_value > subtotal:
                    raise BillingTransactionError(
                        f"Flat discount (₹{discount_value:.2f}) cannot exceed "
                        f"bill subtotal (₹{subtotal:.2f})."
                    )
                discount_amount = round(discount_value, 2)
            else:
                discount_amount = 0.0

            final_total = round(max(0.0, subtotal - discount_amount), 2)

            sale_cursor = conn.execute(
                """
                INSERT INTO sales (sale_date, sale_time, user_id, total_amount)
                VALUES (?, ?, ?, ?)
                """,
                (sale_date, sale_time, user_id, final_total),
            )
            sale_id = int(sale_cursor.lastrowid)

            for pid, qty, unit_price in resolved_lines:
                conn.execute(
                    """
                    INSERT INTO sale_items (sale_id, product_id, quantity, price)
                    VALUES (?, ?, ?, ?)
                    """,
                    (sale_id, pid, qty, unit_price),
                )
                stock_cursor = conn.execute(
                    """
                    UPDATE products
                    SET stock_qty = stock_qty - ?
                    WHERE product_id = ? AND stock_qty >= ?
                    """,
                    (qty, pid, qty),
                )
                if stock_cursor.rowcount != 1:
                    raise BillingTransactionError(
                        f"Stock update failed for product ID #{pid}."
                    )

            return True, f"Bill #{sale_id} completed successfully.", sale_id
    except BillingTransactionError as exc:
        return False, str(exc), None
