"""Validation helpers for suppliers, products, and CSV bulk imports."""

import csv
from datetime import date, datetime, time
import io
import re
from typing import Any, Dict, Iterable, List, Mapping, Optional, Set, Tuple

from database.seed_data import CATEGORIES


CANONICAL_CATEGORIES: Dict[str, str] = {cat.lower(): cat for cat in CATEGORIES}
ISO_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ISO_TIME_PATTERN = re.compile(r"^\d{2}:\d{2}(:\d{2})?$")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def parse_iso_date(raw_value: Optional[str]) -> Tuple[bool, Optional[str]]:
    """Validate an optional YYYY-MM-DD date string."""
    if raw_value is None:
        return True, None
    cleaned = raw_value.strip()
    if not cleaned:
        return True, None
    if not ISO_DATE_PATTERN.match(cleaned):
        return False, None
    try:
        parsed = date.fromisoformat(cleaned)
    except ValueError:
        return False, None
    return True, parsed.isoformat()


def _parse_non_negative_int(raw_value: Any) -> Optional[int]:
    """Parse a strict non-negative integer string or int."""
    if raw_value is None:
        return None
    text = str(raw_value).strip()
    if not text or not re.fullmatch(r"-?\d+", text):
        return None
    val = int(text)
    return val if val >= 0 else None


def _parse_non_negative_float(raw_value: Any) -> Optional[float]:
    """Parse a non-negative float."""
    if raw_value is None:
        return None
    text = str(raw_value).strip()
    if not text:
        return None
    try:
        val = float(text)
    except ValueError:
        return None
    if val < 0 or val != val:  # guard against negative and NaN
        return None
    return round(val, 2)


def validate_supplier_form(
    form_data: Mapping[str, Any],
) -> Tuple[Dict[str, str], List[str]]:
    """Validate supplier form fields."""
    name = (form_data.get("name") or "").strip()
    phone = (form_data.get("phone") or "").strip()
    email = (form_data.get("email") or "").strip()

    errors: List[str] = []
    if not name:
        errors.append("Supplier name is required.")
    if not phone:
        errors.append("Phone number is required.")
    if not email or not EMAIL_PATTERN.match(email):
        errors.append("A valid email address is required.")

    return {"name": name, "phone": phone, "email": email}, errors


def validate_product_form(
    form_data: Mapping[str, Any], valid_supplier_ids: Set[int]
) -> Tuple[Dict[str, Any], List[str]]:
    """Validate single-product create/edit form input."""
    errors: List[str] = []

    name = (form_data.get("name") or "").strip()
    if not name:
        errors.append("Product name is required.")

    raw_category = (form_data.get("category") or "").strip()
    category = CANONICAL_CATEGORIES.get(raw_category.lower())
    if category is None:
        errors.append(
            f"Category must be one of: {', '.join(CATEGORIES)}."
        )

    unit_price = _parse_non_negative_float(form_data.get("unit_price"))
    if unit_price is None:
        errors.append("Unit price must be a number greater than or equal to 0.")

    stock_qty = _parse_non_negative_int(form_data.get("stock_qty"))
    if stock_qty is None:
        errors.append("Stock quantity must be a whole number >= 0.")

    reorder_level = _parse_non_negative_int(form_data.get("reorder_level"))
    if reorder_level is None:
        errors.append("Reorder level must be a whole number >= 0.")

    date_ok, expiry_date = parse_iso_date(form_data.get("expiry_date"))
    if not date_ok:
        errors.append("Expiry date must use YYYY-MM-DD format (or leave blank).")

    supplier_id: Optional[int] = _parse_non_negative_int(form_data.get("supplier_id"))
    if supplier_id is None or supplier_id not in valid_supplier_ids:
        errors.append("Please select a valid supplier.")

    cleaned = {
        "name": name,
        "category": category or raw_category,
        "unit_price": unit_price if unit_price is not None else 0.0,
        "stock_qty": stock_qty if stock_qty is not None else 0,
        "reorder_level": reorder_level if reorder_level is not None else 10,
        "expiry_date": expiry_date,
        "supplier_id": supplier_id,
    }
    return cleaned, errors


def parse_and_validate_products_csv(
    raw_bytes: bytes, suppliers: Iterable[Mapping[str, Any]]
) -> Tuple[List[Dict[str, Any]], List[str], Optional[str]]:
    """Parse and validate a CSV upload for bulk product import.

    Returns (valid_rows, row_errors, header_error).
    Malformed rows are skipped and reported in `row_errors`.
    """
    if not raw_bytes:
        return [], [], "The uploaded CSV file is empty."

    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = raw_bytes.decode("latin-1")
        except UnicodeDecodeError:
            return [], [], "Could not decode CSV file. Please upload a UTF-8 CSV."

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        return [], [], "CSV file is missing a header row."

    normalized_headers = [
        (h or "").strip().lower() for h in reader.fieldnames if h is not None
    ]
    header_set = set(normalized_headers)

    required_base = {"name", "category", "unit_price", "stock_qty", "reorder_level"}
    missing_base = sorted(required_base - header_set)
    has_supplier_col = bool(
        header_set.intersection({"supplier_id", "supplier_name", "supplier"})
    )

    if missing_base or not has_supplier_col:
        missing_parts = list(missing_base)
        if not has_supplier_col:
            missing_parts.append("supplier_id or supplier_name")
        return (
            [],
            [],
            f"Missing required CSV column(s): {', '.join(missing_parts)}.",
        )

    suppliers_by_id: Dict[int, int] = {}
    suppliers_by_name: Dict[str, int] = {}
    for sup in suppliers:
        sid = int(sup["supplier_id"])
        suppliers_by_id[sid] = sid
        suppliers_by_name[str(sup["name"]).strip().lower()] = sid

    valid_rows: List[Dict[str, Any]] = []
    row_errors: List[str] = []
    seen_names: Set[str] = set()

    for row_num, raw_row in enumerate(reader, start=2):
        row = {
            (k or "").strip().lower(): (v.strip() if isinstance(v, str) else "")
            for k, v in raw_row.items()
            if k is not None
        }

        # Skip completely blank lines silently
        if not any(row.values()):
            continue

        row_issues: List[str] = []
        name = row.get("name", "")
        if not name:
            row_issues.append("missing product name")
        elif name.lower() in seen_names:
            row_issues.append(f"duplicate product name '{name}' inside CSV")

        category = CANONICAL_CATEGORIES.get(row.get("category", "").lower())
        if category is None:
            row_issues.append(f"invalid category '{row.get('category', '')}'")

        unit_price = _parse_non_negative_float(row.get("unit_price"))
        if unit_price is None:
            row_issues.append(
                f"invalid unit_price '{row.get('unit_price', '')}' (must be >= 0)"
            )

        stock_qty = _parse_non_negative_int(row.get("stock_qty"))
        if stock_qty is None:
            row_issues.append(
                f"invalid stock_qty '{row.get('stock_qty', '')}' (must be integer >= 0)"
            )

        reorder_level = _parse_non_negative_int(row.get("reorder_level"))
        if reorder_level is None:
            row_issues.append(
                f"invalid reorder_level '{row.get('reorder_level', '')}' (must be integer >= 0)"
            )

        date_ok, expiry_date = parse_iso_date(row.get("expiry_date", ""))
        if not date_ok:
            row_issues.append(
                f"invalid expiry_date '{row.get('expiry_date', '')}' (expected YYYY-MM-DD)"
            )

        supplier_id: Optional[int] = None
        if row.get("supplier_id"):
            parsed_sid = _parse_non_negative_int(row.get("supplier_id"))
            if parsed_sid is not None and parsed_sid in suppliers_by_id:
                supplier_id = parsed_sid
        elif row.get("supplier_name") or row.get("supplier"):
            sup_name = (row.get("supplier_name") or row.get("supplier")).lower()
            supplier_id = suppliers_by_name.get(sup_name)

        if supplier_id is None:
            sup_val = (
                row.get("supplier_id")
                or row.get("supplier_name")
                or row.get("supplier")
                or "<empty>"
            )
            row_issues.append(f"unknown supplier '{sup_val}'")

        if row_issues:
            label = name or "<unnamed>"
            row_errors.append(f"Row {row_num} ({label}): {'; '.join(row_issues)}.")
            continue

        seen_names.add(name.lower())
        valid_rows.append(
            {
                "_row_num": row_num,
                "name": name,
                "category": category,
                "unit_price": unit_price,
                "stock_qty": stock_qty,
                "reorder_level": reorder_level,
                "expiry_date": expiry_date,
                "supplier_id": supplier_id,
            }
        )

    return valid_rows, row_errors, None


def parse_iso_time(raw_value: Optional[str]) -> Tuple[bool, Optional[str]]:
    """Validate an optional HH:MM or HH:MM:SS time string and normalize to HH:MM:SS."""
    if raw_value is None:
        return True, None
    cleaned = raw_value.strip()
    if not cleaned:
        return True, None
    if not ISO_TIME_PATTERN.match(cleaned):
        return False, None
    normalized = f"{cleaned}:00" if len(cleaned) == 5 else cleaned
    try:
        parsed = time.fromisoformat(normalized)
    except ValueError:
        return False, None
    return True, parsed.strftime("%H:%M:%S")


def validate_billing_submission(
    product_ids: List[str],
    quantities: List[str],
    discount_type: Optional[str] = "none",
    discount_value: Optional[str] = "0",
    sale_date_raw: Optional[str] = None,
    sale_time_raw: Optional[str] = None,
) -> Tuple[Dict[str, Any], List[str]]:
    """Validate multi-item billing input before opening a database transaction."""
    errors: List[str] = []

    date_ok, parsed_date = parse_iso_date(sale_date_raw)
    if not date_ok:
        errors.append("Sale date must be a valid date in YYYY-MM-DD format.")
    sale_date = parsed_date or date.today().isoformat()

    time_ok, parsed_time = parse_iso_time(sale_time_raw)
    if not time_ok:
        errors.append("Sale time must be a valid time in HH:MM or HH:MM:SS format.")
    sale_time = parsed_time or datetime.now().strftime("%H:%M:%S")

    norm_discount_type = (discount_type or "none").strip().lower()
    if norm_discount_type not in ("none", "percent", "flat"):
        errors.append("Discount type must be 'none', 'percent', or 'flat'.")
        norm_discount_type = "none"

    raw_discount = "0" if discount_value is None or not str(discount_value).strip() else discount_value
    parsed_discount = _parse_non_negative_float(raw_discount)
    if parsed_discount is None:
        errors.append("Discount value cannot be negative and must be a valid number.")
        parsed_discount = 0.0
    elif norm_discount_type == "percent" and parsed_discount > 100:
        errors.append("Percentage discount cannot exceed 100%.")

    if norm_discount_type == "none":
        parsed_discount = 0.0

    # Pair product IDs and quantities, ignoring completely empty trailing template rows
    if len(product_ids) != len(quantities):
        errors.append("Mismatched product and quantity entries in bill submission.")
        return {}, errors

    aggregated_items: Dict[int, int] = {}
    for idx, (raw_pid, raw_qty) in enumerate(zip(product_ids, quantities), start=1):
        pid_text = (raw_pid or "").strip()
        qty_text = (raw_qty or "").strip()
        if not pid_text and not qty_text:
            continue

        pid = _parse_non_negative_int(pid_text)
        if pid is None or pid <= 0:
            errors.append(f"Line {idx}: please select a valid product.")
            continue

        qty = _parse_non_negative_int(qty_text)
        if qty is None or qty <= 0:
            errors.append(
                f"Line {idx}: quantity must be a whole number greater than 0."
            )
            continue

        aggregated_items[pid] = aggregated_items.get(pid, 0) + qty

    if not aggregated_items and not errors:
        errors.append("Please add at least one product to the bill.")
    elif not aggregated_items and errors:
        pass

    cleaned = {
        "sale_date": sale_date,
        "sale_time": sale_time,
        "discount_type": norm_discount_type,
        "discount_value": parsed_discount,
        "items": [
            {"product_id": pid, "quantity": qty}
            for pid, qty in aggregated_items.items()
        ],
    }
    return cleaned, errors

