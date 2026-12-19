"""Multi-item billing engine, recent bills, and printable/CSV invoice routes."""

import csv
from datetime import date
import io
from typing import Any, Dict, List

from flask import (
    Blueprint,
    Response,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    url_for,
)

from models.product_model import list_products
from models.sales_model import (
    create_sale_transaction,
    get_sale_with_items,
    list_recent_sales_by_user,
)
from utils.decorators import role_required
from utils.validators import validate_billing_submission


billing_bp = Blueprint("billing", __name__, url_prefix="/billing")


def _render_billing_page(
    cart_rows: List[Dict[str, str]] | None = None,
    discount_type: str = "none",
    discount_value: str = "0",
    sale_date: str = "",
    sale_time: str = "",
    status_code: int = 200,
):
    """Render the POS billing page with product catalog and user's recent bills."""
    db_path = current_app.config["DATABASE_PATH"]
    products = list_products(db_path=db_path)
    recent_bills = list_recent_sales_by_user(
        user_id=g.current_user["user_id"],
        limit=25,
        db_path=db_path,
    )

    product_catalog = [
        {
            "product_id": p["product_id"],
            "name": p["name"],
            "category": p["category"],
            "unit_price": round(float(p["unit_price"]), 2),
            "stock_qty": int(p["stock_qty"]),
        }
        for p in products
    ]

    default_rows = cart_rows or [{"product_id": "", "quantity": "1"}]

    return (
        render_template(
            "billing/index.html",
            products=products,
            product_catalog=product_catalog,
            recent_bills=recent_bills,
            cart_rows=default_rows,
            form_state={
                "discount_type": discount_type,
                "discount_value": discount_value,
                "sale_date": sale_date or date.today().isoformat(),
                "sale_time": sale_time,
            },
        ),
        status_code,
    )


def _authorize_bill_access(sale: Dict[str, Any]) -> bool:
    """Allow admins to view any bill and cashiers to view only their own bills."""
    user = g.current_user
    if user["role"] == "admin":
        return True
    return int(sale["user_id"]) == int(user["user_id"])


@billing_bp.route("/", methods=["GET"])
@role_required("admin", "cashier")
def index():
    """Render the billing workspace and the logged-in user's recent bills."""
    return _render_billing_page()


@billing_bp.route("/checkout", methods=["POST"])
@role_required("admin", "cashier")
def checkout():
    """Validate and persist a multi-item bill inside a single SQLite transaction."""
    product_ids = request.form.getlist("product_id") or request.form.getlist(
        "product_id[]"
    )
    quantities = request.form.getlist("quantity") or request.form.getlist("quantity[]")
    discount_type = (request.form.get("discount_type") or "none").strip()
    discount_value = (request.form.get("discount_value") or "0").strip()
    sale_date = (request.form.get("sale_date") or "").strip()
    sale_time = (request.form.get("sale_time") or "").strip()

    preserved_rows = [
        {"product_id": pid, "quantity": qty}
        for pid, qty in zip(product_ids, quantities)
    ] or [{"product_id": "", "quantity": "1"}]

    cleaned, errors = validate_billing_submission(
        product_ids=product_ids,
        quantities=quantities,
        discount_type=discount_type,
        discount_value=discount_value,
        sale_date_raw=sale_date,
        sale_time_raw=sale_time,
    )
    if errors:
        for err in errors:
            flash(err, "danger")
        return _render_billing_page(
            cart_rows=preserved_rows,
            discount_type=discount_type,
            discount_value=discount_value,
            sale_date=sale_date,
            sale_time=sale_time,
            status_code=400,
        )

    ok, message, sale_id = create_sale_transaction(
        user_id=g.current_user["user_id"],
        items=cleaned["items"],
        sale_date=cleaned["sale_date"],
        sale_time=cleaned["sale_time"],
        discount_type=cleaned["discount_type"],
        discount_value=cleaned["discount_value"],
        db_path=current_app.config["DATABASE_PATH"],
    )
    if not ok or sale_id is None:
        flash(message, "danger")
        return _render_billing_page(
            cart_rows=preserved_rows,
            discount_type=discount_type,
            discount_value=discount_value,
            sale_date=sale_date,
            sale_time=sale_time,
            status_code=400,
        )

    flash(message, "success")
    return redirect(url_for("billing.receipt", sale_id=sale_id))


@billing_bp.route("/receipt/<int:sale_id>", methods=["GET"])
@role_required("admin", "cashier")
def receipt(sale_id: int):
    """Display a printable/PDF-ready invoice for a completed bill."""
    sale = get_sale_with_items(
        sale_id, db_path=current_app.config["DATABASE_PATH"]
    )
    if sale is None:
        flash("Bill not found.", "warning")
        return redirect(url_for("billing.index"))

    if not _authorize_bill_access(sale):
        flash("Access denied: you can only view your own bills.", "danger")
        return redirect(url_for("billing.index"))

    return render_template("billing/receipt.html", sale=sale)


@billing_bp.route("/receipt/<int:sale_id>/csv", methods=["GET"])
@role_required("admin", "cashier")
def receipt_csv(sale_id: int):
    """Download an itemized CSV invoice for a completed bill."""
    sale = get_sale_with_items(
        sale_id, db_path=current_app.config["DATABASE_PATH"]
    )
    if sale is None:
        flash("Bill not found.", "warning")
        return redirect(url_for("billing.index"))

    if not _authorize_bill_access(sale):
        flash("Access denied: you can only download your own bills.", "danger")
        return redirect(url_for("billing.index"))

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["GreenLeaf Grocers - Invoice"])
    writer.writerow(["Bill #", sale["sale_id"]])
    writer.writerow(["Date", sale["sale_date"]])
    writer.writerow(["Time", sale["sale_time"]])
    writer.writerow(["Cashier", sale["cashier_username"]])
    writer.writerow([])
    writer.writerow(["Product", "Category", "Quantity", "Unit Price", "Line Total"])

    for item in sale["items"]:
        writer.writerow(
            [
                item["product_name"],
                item["category"],
                item["quantity"],
                f"{item['price']:.2f}",
                f"{item['line_total']:.2f}",
            ]
        )

    writer.writerow([])
    writer.writerow(["", "", "", "Subtotal", f"{sale['subtotal']:.2f}"])
    writer.writerow(["", "", "", "Discount", f"{sale['discount_amount']:.2f}"])
    writer.writerow(["", "", "", "Final Total", f"{sale['total_amount']:.2f}"])

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename=greenleaf_bill_{sale_id}.csv"
        },
    )
