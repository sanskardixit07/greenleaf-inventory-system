"""Admin-only analytics dashboard and CSV report export routes."""

from datetime import date, timedelta
from typing import Tuple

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

from reports.analytics import DEFAULT_LOOKBACK_DAYS, build_dashboard_analytics
from utils.decorators import admin_required
from utils.validators import parse_iso_date


reports_bp = Blueprint("reports", __name__, url_prefix="/reports")

VALID_REPORTS = {
    "daily_sales",
    "monthly_sales",
    "top_products",
    "slow_moving",
    "low_stock",
    "expiring",
}


def _extract_filter_params() -> Tuple[str, str, str]:
    """Validate and resolve start_date, end_date, and metric query parameters."""
    today = date.today()
    default_end = today.isoformat()
    default_start = (today - timedelta(days=DEFAULT_LOOKBACK_DAYS)).isoformat()

    raw_start = (request.args.get("start_date") or "").strip()
    raw_end = (request.args.get("end_date") or "").strip()
    raw_metric = (request.args.get("metric") or "revenue").strip().lower()

    start_ok, parsed_start = parse_iso_date(raw_start)
    end_ok, parsed_end = parse_iso_date(raw_end)

    if not start_ok or not end_ok:
        flash("Invalid date format provided; using default date range.", "warning")
        start_date, end_date = default_start, default_end
    else:
        start_date = parsed_start or default_start
        end_date = parsed_end or default_end

    if start_date > end_date:
        flash("Start date cannot be after end date; using default date range.", "warning")
        start_date, end_date = default_start, default_end

    metric = "quantity" if raw_metric == "quantity" else "revenue"
    return start_date, end_date, metric


@reports_bp.route("/", methods=["GET"])
@admin_required
def dashboard():
    """Render the admin analytics dashboard with KPIs, charts, and report tables."""
    start_date, end_date, metric = _extract_filter_params()
    analytics = build_dashboard_analytics(
        start_date=start_date,
        end_date=end_date,
        metric=metric,
        db_path=current_app.config["DATABASE_PATH"],
    )
    return render_template("reports/dashboard.html", analytics=analytics)


@reports_bp.route("/export/<string:report_name>", methods=["GET"])
@admin_required
def export_report(report_name: str):
    """Export one of the analytics report tables as a CSV download."""
    if report_name not in VALID_REPORTS:
        flash("Unknown report requested for export.", "warning")
        return redirect(url_for("reports.dashboard"))

    start_date, end_date, metric = _extract_filter_params()
    analytics = build_dashboard_analytics(
        start_date=start_date,
        end_date=end_date,
        metric=metric,
        db_path=current_app.config["DATABASE_PATH"],
    )
    df = analytics["dataframes"][report_name]
    csv_text = df.to_csv(index=False)

    return Response(
        csv_text,
        mimetype="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename=greenleaf_{report_name}.csv"
        },
    )
