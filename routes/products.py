"""Admin product management, search/filtering, and CSV import/export routes."""

import csv
from datetime import date, timedelta
import io
from typing import Any, Dict, List

from flask import (
    Blueprint,
    Response,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)

from database.seed_data import CATEGORIES
from models.product_model import (
    bulk_insert_products,
    create_product,
    delete_product,
    get_product_by_id,
    list_products,
    update_product,
)
from models.supplier_model import list_suppliers
from utils.decorators import admin_required
from utils.validators import parse_and_validate_products_csv, validate_product_form


products_bp = Blueprint("products", __name__, url_prefix="/products")


def _enrich_product_flags(
    products: List[Dict[str, Any]], alert_days: int
) -> List[Dict[str, Any]]:
    """Annotate product dicts with low-stock and expiry status flags for the UI."""
    today = date.today()
    soon_cutoff = today + timedelta(days=alert_days)

    for p in products:
        p["is_out_of_stock"] = p["stock_qty"] == 0
        p["is_low_stock"] = p["stock_qty"] <= p["reorder_level"]

        exp = p.get("expiry_date")
        if not exp:
            p["expiry_status"] = "none"
        else:
            exp_date = date.fromisoformat(exp)
            if exp_date < today:
                p["expiry_status"] = "expired"
            elif exp_date <= soon_cutoff:
                p["expiry_status"] = "soon"
            else:
                p["expiry_status"] = "ok"
    return products


@products_bp.route("/", methods=["GET"])
@admin_required
def list_products_view():
    """Display inventory catalog with search, category, and low-stock filters."""
    search = (request.args.get("q") or "").strip()
    category = (request.args.get("category") or "").strip()
    low_stock_only = request.args.get("low_stock") in ("1", "true", "on")

    db_path = current_app.config["DATABASE_PATH"]
    alert_days = int(current_app.config.get("EXPIRY_ALERT_DAYS", 15))
    products = _enrich_product_flags(
        list_products(
            search=search,
            category=category,
            low_stock_only=low_stock_only,
            db_path=db_path,
        ),
        alert_days=alert_days,
    )

    low_stock_count = sum(1 for p in products if p["is_low_stock"])
    expiring_count = sum(
        1 for p in products if p["expiry_status"] in ("soon", "expired")
    )

    return render_template(
        "products/list.html",
        products=products,
        categories=CATEGORIES,
        filters={"q": search, "category": category, "low_stock": low_stock_only},
        summary={
            "total": len(products),
            "low_stock": low_stock_count,
            "expiring": expiring_count,
        },
        alert_days=alert_days,
    )


@products_bp.route("/add", methods=["GET", "POST"])
@admin_required
def add_product():
    """Create a new product record."""
    db_path = current_app.config["DATABASE_PATH"]
    suppliers = list_suppliers(db_path=db_path)
    valid_supplier_ids = {s["supplier_id"] for s in suppliers}

    form_data: Dict[str, Any] = {
        "name": "",
        "category": "",
        "unit_price": "",
        "stock_qty": "0",
        "reorder_level": str(current_app.config.get("LOW_STOCK_DEFAULT_THRESHOLD", 10)),
        "expiry_date": "",
        "supplier_id": "",
    }

    if request.method == "POST":
        form_data = dict(request.form)
        cleaned, errors = validate_product_form(request.form, valid_supplier_ids)
        if errors:
            for err in errors:
                flash(err, "danger")
            return (
                render_template(
                    "products/form.html",
                    mode="add",
                    product=form_data,
                    categories=CATEGORIES,
                    suppliers=suppliers,
                ),
                400,
            )

        ok, message, _ = create_product(cleaned, db_path=db_path)
        if not ok:
            flash(message, "danger")
            return (
                render_template(
                    "products/form.html",
                    mode="add",
                    product=form_data,
                    categories=CATEGORIES,
                    suppliers=suppliers,
                ),
                400,
            )

        flash(message, "success")
        return redirect(url_for("products.list_products_view"))

    return render_template(
        "products/form.html",
        mode="add",
        product=form_data,
        categories=CATEGORIES,
        suppliers=suppliers,
    )


@products_bp.route("/<int:product_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_product(product_id: int):
    """Edit an existing product record."""
    db_path = current_app.config["DATABASE_PATH"]
    product = get_product_by_id(product_id, db_path=db_path)
    if product is None:
        flash("Product not found.", "warning")
        return redirect(url_for("products.list_products_view"))

    suppliers = list_suppliers(db_path=db_path)
    valid_supplier_ids = {s["supplier_id"] for s in suppliers}

    if request.method == "POST":
        form_data = dict(request.form)
        form_data["product_id"] = product_id
        cleaned, errors = validate_product_form(request.form, valid_supplier_ids)
        if errors:
            for err in errors:
                flash(err, "danger")
            return (
                render_template(
                    "products/form.html",
                    mode="edit",
                    product=form_data,
                    categories=CATEGORIES,
                    suppliers=suppliers,
                ),
                400,
            )

        ok, message = update_product(product_id, cleaned, db_path=db_path)
        if not ok:
            flash(message, "danger")
            return (
                render_template(
                    "products/form.html",
                    mode="edit",
                    product=form_data,
                    categories=CATEGORIES,
                    suppliers=suppliers,
                ),
                400,
            )

        flash(message, "success")
        return redirect(url_for("products.list_products_view"))

    return render_template(
        "products/form.html",
        mode="edit",
        product=product,
        categories=CATEGORIES,
        suppliers=suppliers,
    )


@products_bp.route("/<int:product_id>/delete", methods=["POST"])
@admin_required
def delete_product_route(product_id: int):
    """Delete a product if it has no linked sales history."""
    db_path = current_app.config["DATABASE_PATH"]
    ok, message = delete_product(product_id, db_path=db_path)
    flash(message, "success" if ok else "danger")
    return redirect(url_for("products.list_products_view"))


@products_bp.route("/import", methods=["GET", "POST"])
@admin_required
def import_products():
    """Bulk-import products from an uploaded CSV file with row-level validation."""
    db_path = current_app.config["DATABASE_PATH"]
    import_result = None

    if request.method == "POST":
        uploaded = request.files.get("csv_file")
        if uploaded is None or not uploaded.filename:
            flash("Please choose a CSV file to upload.", "danger")
            return render_template("products/import.html", import_result=None), 400

        suppliers = list_suppliers(db_path=db_path)
        raw_bytes = uploaded.read()
        valid_rows, row_errors, header_error = parse_and_validate_products_csv(
            raw_bytes, suppliers
        )

        if header_error:
            flash(header_error, "danger")
            return render_template("products/import.html", import_result=None), 400

        inserted_count, db_errors = bulk_insert_products(valid_rows, db_path=db_path)
        all_errors = row_errors + db_errors
        import_result = {
            "imported_count": inserted_count,
            "skipped_count": len(all_errors),
            "errors": all_errors,
        }

        if inserted_count > 0 and not all_errors:
            flash(f"Successfully imported {inserted_count} product(s).", "success")
        elif inserted_count > 0:
            flash(
                f"Imported {inserted_count} product(s); skipped {len(all_errors)} malformed or duplicate row(s).",
                "warning",
            )
        else:
            flash(
                f"No products were imported. {len(all_errors)} row(s) had validation errors.",
                "danger",
            )

    return render_template("products/import.html", import_result=import_result)


@products_bp.route("/import/template", methods=["GET"])
@admin_required
def download_import_template():
    """Provide a downloadable sample CSV template for product imports."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "name",
            "category",
            "unit_price",
            "stock_qty",
            "reorder_level",
            "expiry_date",
            "supplier_name",
        ]
    )
    writer.writerow(
        [
            "Organic Kefir 500ml",
            "Dairy",
            "4.49",
            "24",
            "8",
            "2027-02-15",
            "MeadowBrook Dairy Co.",
        ]
    )
    writer.writerow(
        [
            "Bamboo Dish Brush",
            "Household",
            "3.99",
            "18",
            "5",
            "",
            "EcoHome Essentials Ltd.",
        ]
    )

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition": "attachment; filename=greenleaf_products_template.csv"
        },
    )


@products_bp.route("/export", methods=["GET"])
@admin_required
def export_products():
    """Export filtered products as a CSV file."""
    search = (request.args.get("q") or "").strip()
    category = (request.args.get("category") or "").strip()
    low_stock_only = request.args.get("low_stock") in ("1", "true", "on")

    products = list_products(
        search=search,
        category=category,
        low_stock_only=low_stock_only,
        db_path=current_app.config["DATABASE_PATH"],
    )

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "product_id",
            "name",
            "category",
            "unit_price",
            "stock_qty",
            "reorder_level",
            "expiry_date",
            "supplier_id",
            "supplier_name",
        ]
    )
    for p in products:
        writer.writerow(
            [
                p["product_id"],
                p["name"],
                p["category"],
                f"{p['unit_price']:.2f}",
                p["stock_qty"],
                p["reorder_level"],
                p["expiry_date"] or "",
                p["supplier_id"],
                p["supplier_name"],
            ]
        )

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition": "attachment; filename=greenleaf_products_export.csv"
        },
    )
