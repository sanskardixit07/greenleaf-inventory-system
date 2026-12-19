"""Admin supplier management routes."""

from typing import Dict

from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)

from models.supplier_model import (
    create_supplier,
    delete_supplier,
    get_supplier_by_id,
    list_suppliers,
    update_supplier,
)
from utils.decorators import admin_required
from utils.validators import validate_supplier_form


suppliers_bp = Blueprint("suppliers", __name__, url_prefix="/suppliers")


@suppliers_bp.route("/", methods=["GET"])
@admin_required
def list_suppliers_view():
    """Display all suppliers with optional text search."""
    search = (request.args.get("q") or "").strip()
    suppliers = list_suppliers(
        search=search, db_path=current_app.config["DATABASE_PATH"]
    )
    return render_template(
        "suppliers/list.html",
        suppliers=suppliers,
        search=search,
    )


@suppliers_bp.route("/add", methods=["GET", "POST"])
@admin_required
def add_supplier():
    """Create a new supplier."""
    form_data: Dict[str, str] = {"name": "", "phone": "", "email": ""}

    if request.method == "POST":
        cleaned, errors = validate_supplier_form(request.form)
        form_data = cleaned
        if errors:
            for err in errors:
                flash(err, "danger")
            return (
                render_template(
                    "suppliers/form.html", mode="add", supplier=form_data
                ),
                400,
            )

        ok, message, _ = create_supplier(
            cleaned["name"],
            cleaned["phone"],
            cleaned["email"],
            db_path=current_app.config["DATABASE_PATH"],
        )
        if not ok:
            flash(message, "danger")
            return (
                render_template(
                    "suppliers/form.html", mode="add", supplier=form_data
                ),
                400,
            )

        flash(message, "success")
        return redirect(url_for("suppliers.list_suppliers_view"))

    return render_template("suppliers/form.html", mode="add", supplier=form_data)


@suppliers_bp.route("/<int:supplier_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_supplier(supplier_id: int):
    """Edit an existing supplier."""
    db_path = current_app.config["DATABASE_PATH"]
    supplier = get_supplier_by_id(supplier_id, db_path=db_path)
    if supplier is None:
        flash("Supplier not found.", "warning")
        return redirect(url_for("suppliers.list_suppliers_view"))

    if request.method == "POST":
        cleaned, errors = validate_supplier_form(request.form)
        form_data = {**cleaned, "supplier_id": supplier_id}
        if errors:
            for err in errors:
                flash(err, "danger")
            return (
                render_template(
                    "suppliers/form.html", mode="edit", supplier=form_data
                ),
                400,
            )

        ok, message = update_supplier(
            supplier_id,
            cleaned["name"],
            cleaned["phone"],
            cleaned["email"],
            db_path=db_path,
        )
        if not ok:
            flash(message, "danger")
            return (
                render_template(
                    "suppliers/form.html", mode="edit", supplier=form_data
                ),
                400,
            )

        flash(message, "success")
        return redirect(url_for("suppliers.list_suppliers_view"))

    return render_template("suppliers/form.html", mode="edit", supplier=supplier)


@suppliers_bp.route("/<int:supplier_id>/delete", methods=["POST"])
@admin_required
def delete_supplier_route(supplier_id: int):
    """Delete a supplier if no products reference it."""
    ok, message = delete_supplier(
        supplier_id, db_path=current_app.config["DATABASE_PATH"]
    )
    flash(message, "success" if ok else "danger")
    return redirect(url_for("suppliers.list_suppliers_view"))
