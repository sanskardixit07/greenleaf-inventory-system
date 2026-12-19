"""Pandas-powered analytics, KPI calculations, Plotly charts, and report builders."""

from datetime import date, timedelta
from typing import Any, Dict, Optional, Tuple

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from database.db import PathLike, get_connection


DEFAULT_LOOKBACK_DAYS = 179
SLOW_MOVING_WINDOW_DAYS = 30
SLOW_MOVING_MAX_UNITS = 2
EXPIRY_WINDOW_DAYS = 15

GREENLEAF_PRIMARY = "#1f6f4a"
GREENLEAF_ACCENT = "#2d936c"
GREENLEAF_SLATE = "#4b6b5c"
CATEGORY_PALETTE = [
    "#1f6f4a",
    "#2d936c",
    "#47a8bd",
    "#f59e0b",
    "#6366f1",
    "#ec4899",
    "#64748b",
]


def load_analytics_frames(
    db_path: Optional[PathLike] = None,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Load products, sales, and sale_items tables into pandas DataFrames."""
    conn = get_connection(db_path)
    try:
        products_df = pd.read_sql_query(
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
                s.name AS supplier_name,
                s.phone AS supplier_phone,
                s.email AS supplier_email
            FROM products p
            JOIN suppliers s ON s.supplier_id = p.supplier_id
            """,
            conn,
        )
        sales_df = pd.read_sql_query(
            """
            SELECT sale_id, sale_date, sale_time, user_id, total_amount
            FROM sales
            """,
            conn,
        )
        sale_items_df = pd.read_sql_query(
            """
            SELECT sale_item_id, sale_id, product_id, quantity, price
            FROM sale_items
            """,
            conn,
        )
    finally:
        conn.close()

    if not sales_df.empty:
        sales_df["total_amount"] = sales_df["total_amount"].astype(float)
    if not sale_items_df.empty:
        sale_items_df["quantity"] = sale_items_df["quantity"].astype(int)
        sale_items_df["price"] = sale_items_df["price"].astype(float)
        sale_items_df["line_revenue"] = (
            sale_items_df["quantity"] * sale_items_df["price"]
        ).round(2)
    else:
        sale_items_df["line_revenue"] = pd.Series(dtype="float64")

    return products_df, sales_df, sale_items_df


def _build_enriched_items(
    products_df: pd.DataFrame,
    sales_df: pd.DataFrame,
    sale_items_df: pd.DataFrame,
) -> pd.DataFrame:
    """Join sale_items with sales dates and product metadata."""
    cols = [
        "sale_item_id",
        "sale_id",
        "sale_date",
        "product_id",
        "name",
        "category",
        "supplier_name",
        "stock_qty",
        "quantity",
        "price",
        "line_revenue",
    ]
    if sale_items_df.empty or sales_df.empty or products_df.empty:
        return pd.DataFrame(columns=cols)

    merged = (
        sale_items_df.merge(
            sales_df[["sale_id", "sale_date"]], on="sale_id", how="inner"
        )
        .merge(
            products_df[
                ["product_id", "name", "category", "supplier_name", "stock_qty"]
            ],
            on="product_id",
            how="inner",
        )
    )
    return merged[cols]


def compute_kpis(
    products_df: pd.DataFrame,
    filtered_sales: pd.DataFrame,
    filtered_items: pd.DataFrame,
) -> Dict[str, Any]:
    """Compute dashboard KPI summary metrics for the selected date range."""
    bill_count = int(len(filtered_sales))
    total_revenue = (
        round(float(filtered_sales["total_amount"].sum()), 2) if bill_count > 0 else 0.0
    )
    avg_bill_value = round(total_revenue / bill_count, 2) if bill_count > 0 else 0.0

    units_sold = (
        int(filtered_items["quantity"].sum()) if not filtered_items.empty else 0
    )
    current_stock_units = (
        int(products_df["stock_qty"].sum()) if not products_df.empty else 0
    )
    stock_turnover_ratio = (
        round(units_sold / current_stock_units, 2)
        if current_stock_units > 0
        else 0.0
    )

    low_stock_count = (
        int((products_df["stock_qty"] <= products_df["reorder_level"]).sum())
        if not products_df.empty
        else 0
    )

    top_category_name = "N/A"
    top_category_share = 0.0
    if not filtered_items.empty:
        cat_rev = (
            filtered_items.groupby("category", as_index=False)["line_revenue"]
            .sum()
            .sort_values("line_revenue", ascending=False)
        )
        total_cat_rev = float(cat_rev["line_revenue"].sum())
        if total_cat_rev > 0 and not cat_rev.empty:
            top_row = cat_rev.iloc[0]
            top_category_name = str(top_row["category"])
            top_category_share = round(
                (float(top_row["line_revenue"]) / total_cat_rev) * 100.0, 1
            )

    return {
        "total_revenue": total_revenue,
        "bill_count": bill_count,
        "avg_bill_value": avg_bill_value,
        "units_sold": units_sold,
        "current_stock_units": current_stock_units,
        "stock_turnover_ratio": stock_turnover_ratio,
        "low_stock_count": low_stock_count,
        "top_category_name": top_category_name,
        "top_category_share": top_category_share,
    }


def _aggregate_sales_period(
    filtered_sales: pd.DataFrame,
    filtered_items: pd.DataFrame,
    period_col: str,
) -> pd.DataFrame:
    """Aggregate bill count, revenue, units sold, and average bill value by date/month."""
    output_cols = [period_col, "bill_count", "units_sold", "total_revenue", "avg_bill_value"]
    if filtered_sales.empty:
        return pd.DataFrame(columns=output_cols)

    sales_work = filtered_sales.copy()
    if period_col == "month":
        sales_work["month"] = sales_work["sale_date"].str.slice(0, 7)

    sales_agg = sales_work.groupby(period_col, as_index=False).agg(
        bill_count=("sale_id", "count"),
        total_revenue=("total_amount", "sum"),
    )

    if not filtered_items.empty:
        items_work = filtered_items.copy()
        if period_col == "month":
            items_work["month"] = items_work["sale_date"].str.slice(0, 7)
        units_agg = items_work.groupby(period_col, as_index=False).agg(
            units_sold=("quantity", "sum")
        )
        merged = sales_agg.merge(units_agg, on=period_col, how="left")
        merged["units_sold"] = merged["units_sold"].fillna(0).astype(int)
    else:
        merged = sales_agg
        merged["units_sold"] = 0

    merged["total_revenue"] = merged["total_revenue"].round(2)
    merged["avg_bill_value"] = (
        merged["total_revenue"] / merged["bill_count"].replace(0, 1)
    ).round(2)
    return merged[output_cols].sort_values(period_col).reset_index(drop=True)


def build_top_products_df(
    filtered_items: pd.DataFrame, limit: int = 10, sort_by: str = "revenue"
) -> pd.DataFrame:
    """Compute top selling products sorted by revenue or units sold."""
    cols = [
        "product_id",
        "name",
        "category",
        "supplier_name",
        "units_sold",
        "total_revenue",
        "stock_qty",
    ]
    if filtered_items.empty:
        return pd.DataFrame(columns=cols)

    sort_order = (
        ["units_sold", "total_revenue"]
        if sort_by == "quantity"
        else ["total_revenue", "units_sold"]
    )
    grouped = (
        filtered_items.groupby(
            ["product_id", "name", "category", "supplier_name", "stock_qty"],
            as_index=False,
        )
        .agg(
            units_sold=("quantity", "sum"),
            total_revenue=("line_revenue", "sum"),
        )
        .sort_values(sort_order, ascending=[False, False])
        .head(limit)
        .reset_index(drop=True)
    )
    grouped["total_revenue"] = grouped["total_revenue"].round(2)
    return grouped[cols]


def build_category_share_df(filtered_items: pd.DataFrame) -> pd.DataFrame:
    """Compute category-level units sold and revenue share."""
    cols = ["category", "units_sold", "total_revenue", "revenue_share_pct", "units_share_pct"]
    if filtered_items.empty:
        return pd.DataFrame(columns=cols)

    grouped = (
        filtered_items.groupby("category", as_index=False)
        .agg(
            units_sold=("quantity", "sum"),
            total_revenue=("line_revenue", "sum"),
        )
        .sort_values("total_revenue", ascending=False)
        .reset_index(drop=True)
    )
    grouped["total_revenue"] = grouped["total_revenue"].round(2)
    total_rev = float(grouped["total_revenue"].sum())
    total_units = int(grouped["units_sold"].sum())
    grouped["revenue_share_pct"] = (
        ((grouped["total_revenue"] / total_rev) * 100.0).round(1)
        if total_rev > 0
        else 0.0
    )
    grouped["units_share_pct"] = (
        ((grouped["units_sold"] / total_units) * 100.0).round(1)
        if total_units > 0
        else 0.0
    )
    return grouped[cols]


def build_slow_moving_df(
    products_df: pd.DataFrame,
    all_items_df: pd.DataFrame,
    reference_date: date,
    window_days: int = SLOW_MOVING_WINDOW_DAYS,
    max_units: int = SLOW_MOVING_MAX_UNITS,
) -> pd.DataFrame:
    """Find products with little or no sales in the last `window_days` days."""
    cols = [
        "product_id",
        "name",
        "category",
        "supplier_name",
        "stock_qty",
        "unit_price",
        "units_sold_30d",
        "revenue_30d",
        "last_sale_date",
    ]
    if products_df.empty:
        return pd.DataFrame(columns=cols)

    cutoff_30d = (reference_date - timedelta(days=window_days)).isoformat()

    if all_items_df.empty:
        recent_agg = pd.DataFrame(
            columns=["product_id", "units_sold_30d", "revenue_30d"]
        )
        last_sale_agg = pd.DataFrame(columns=["product_id", "last_sale_date"])
    else:
        recent_items = all_items_df[all_items_df["sale_date"] >= cutoff_30d]
        recent_agg = recent_items.groupby("product_id", as_index=False).agg(
            units_sold_30d=("quantity", "sum"),
            revenue_30d=("line_revenue", "sum"),
        )
        last_sale_agg = all_items_df.groupby("product_id", as_index=False).agg(
            last_sale_date=("sale_date", "max")
        )

    merged = (
        products_df[
            ["product_id", "name", "category", "supplier_name", "stock_qty", "unit_price"]
        ]
        .merge(recent_agg, on="product_id", how="left")
        .merge(last_sale_agg, on="product_id", how="left")
    )
    merged["units_sold_30d"] = merged["units_sold_30d"].fillna(0).astype(int)
    merged["revenue_30d"] = merged["revenue_30d"].fillna(0.0).round(2)
    merged["last_sale_date"] = merged["last_sale_date"].fillna("Never")

    slow = merged[merged["units_sold_30d"] <= max_units].sort_values(
        ["units_sold_30d", "stock_qty"], ascending=[True, False]
    )
    return slow[cols].reset_index(drop=True)


def build_low_stock_df(products_df: pd.DataFrame) -> pd.DataFrame:
    """Return products where stock_qty <= reorder_level, sorted by urgency."""
    cols = [
        "product_id",
        "name",
        "category",
        "stock_qty",
        "reorder_level",
        "shortage",
        "unit_price",
        "supplier_name",
        "supplier_phone",
        "supplier_email",
    ]
    if products_df.empty:
        return pd.DataFrame(columns=cols)

    low = products_df[products_df["stock_qty"] <= products_df["reorder_level"]].copy()
    if low.empty:
        return pd.DataFrame(columns=cols)

    low["shortage"] = (low["reorder_level"] - low["stock_qty"]).astype(int)
    low = low.sort_values(["stock_qty", "shortage"], ascending=[True, False])
    return low[cols].reset_index(drop=True)


def build_expiry_df(
    products_df: pd.DataFrame,
    reference_date: date,
    window_days: int = EXPIRY_WINDOW_DAYS,
) -> pd.DataFrame:
    """Return products already expired or expiring within `window_days` days."""
    cols = [
        "product_id",
        "name",
        "category",
        "expiry_date",
        "days_remaining",
        "status",
        "stock_qty",
        "unit_price",
        "stock_value_at_risk",
        "supplier_name",
    ]
    if products_df.empty:
        return pd.DataFrame(columns=cols)

    cutoff = (reference_date + timedelta(days=window_days)).isoformat()
    exp = products_df[
        products_df["expiry_date"].notna() & (products_df["expiry_date"] <= cutoff)
    ].copy()
    if exp.empty:
        return pd.DataFrame(columns=cols)

    exp_dates = pd.to_datetime(exp["expiry_date"]).dt.date
    exp["days_remaining"] = exp_dates.apply(lambda d: (d - reference_date).days)
    exp["status"] = exp["days_remaining"].apply(
        lambda d: "Expired" if d < 0 else "Expiring Soon"
    )
    exp["stock_value_at_risk"] = (exp["stock_qty"] * exp["unit_price"]).round(2)
    exp = exp.sort_values(["days_remaining", "stock_value_at_risk"], ascending=[True, False])
    return exp[cols].reset_index(drop=True)


def _empty_chart_html(title: str, message: str, include_js: Any = False) -> str:
    """Render a clean placeholder Plotly figure when a period has no data."""
    fig = go.Figure()
    fig.add_annotation(
        text=message,
        xref="paper",
        yref="paper",
        x=0.5,
        y=0.5,
        showarrow=False,
        font={"size": 14, "color": "#5c6b63"},
    )
    fig.update_layout(
        title=title,
        height=320,
        margin={"l": 20, "r": 20, "t": 48, "b": 20},
        paper_bgcolor="white",
        plot_bgcolor="white",
        xaxis={"visible": False},
        yaxis={"visible": False},
    )
    return fig.to_html(full_html=False, include_plotlyjs=include_js)


def _build_trend_chart(
    df: pd.DataFrame,
    x_col: str,
    title: str,
    metric: str,
    include_js: Any,
) -> str:
    """Create a dual-axis trend chart for Revenue/Units and Bill Count."""
    if df.empty:
        return _empty_chart_html(title, "No sales recorded in selected date range.", include_js)

    y_col = "total_revenue" if metric == "revenue" else "units_sold"
    y_label = "Revenue (₹)" if metric == "revenue" else "Units Sold"

    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(
        go.Bar(
            x=df[x_col].tolist(),
            y=df[y_col].tolist(),
            name=y_label,
            marker_color=GREENLEAF_PRIMARY,
            opacity=0.88,
        ),
        secondary_y=False,
    )
    fig.add_trace(
        go.Scatter(
            x=df[x_col].tolist(),
            y=df["bill_count"].tolist(),
            name="Bills",
            mode="lines+markers",
            line={"color": "#d97706", "width": 2.5},
            marker={"size": 6},
        ),
        secondary_y=True,
    )

    fig.update_layout(
        title=title,
        height=330,
        margin={"l": 40, "r": 40, "t": 48, "b": 40},
        paper_bgcolor="white",
        plot_bgcolor="#f9fbfa",
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "right", "x": 1},
        hovermode="x unified",
    )
    fig.update_yaxes(title_text=y_label, secondary_y=False, rangemode="tozero")
    fig.update_yaxes(title_text="Bills", secondary_y=True, rangemode="tozero", showgrid=False)
    if x_col == "month":
        fig.update_xaxes(type="category")

    return fig.to_html(full_html=False, include_plotlyjs=include_js)


def _build_top_products_chart(
    top_df: pd.DataFrame, metric: str, include_js: Any = False
) -> str:
    """Create a horizontal bar chart for Top 10 Selling Products."""
    title = (
        "Top 10 Selling Products (Revenue)"
        if metric == "revenue"
        else "Top 10 Selling Products (Units Sold)"
    )
    if top_df.empty:
        return _empty_chart_html(title, "No product sales in selected date range.", include_js)

    sort_col = "total_revenue" if metric == "revenue" else "units_sold"
    ordered = top_df.sort_values(sort_col, ascending=True)

    fig = go.Figure(
        go.Bar(
            x=ordered[sort_col].tolist(),
            y=ordered["name"].tolist(),
            orientation="h",
            marker_color=GREENLEAF_ACCENT,
            text=[
                f"₹{v:,.2f}" if metric == "revenue" else f"{int(v)} units"
                for v in ordered[sort_col].tolist()
            ],
            textposition="auto",
        )
    )
    fig.update_layout(
        title=title,
        height=360,
        margin={"l": 160, "r": 24, "t": 48, "b": 36},
        paper_bgcolor="white",
        plot_bgcolor="#f9fbfa",
        xaxis_title="Revenue (₹)" if metric == "revenue" else "Units Sold",
    )
    return fig.to_html(full_html=False, include_plotlyjs=include_js)


def _build_category_share_chart(
    cat_df: pd.DataFrame, metric: str, include_js: Any = False
) -> str:
    """Create a donut chart for Category-wise Sales Share."""
    title = (
        "Category-Wise Sales Share (Revenue)"
        if metric == "revenue"
        else "Category-Wise Sales Share (Quantity)"
    )
    if cat_df.empty:
        return _empty_chart_html(title, "No category sales in selected date range.", include_js)

    val_col = "total_revenue" if metric == "revenue" else "units_sold"
    fig = go.Figure(
        go.Pie(
            labels=cat_df["category"].tolist(),
            values=cat_df[val_col].tolist(),
            hole=0.45,
            marker={"colors": CATEGORY_PALETTE},
            textinfo="label+percent",
        )
    )
    fig.update_layout(
        title=title,
        height=360,
        margin={"l": 20, "r": 20, "t": 48, "b": 20},
        paper_bgcolor="white",
        showlegend=True,
    )
    return fig.to_html(full_html=False, include_plotlyjs=include_js)


def build_dashboard_analytics(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    metric: str = "revenue",
    db_path: Optional[PathLike] = None,
    reference_date: Optional[date] = None,
) -> Dict[str, Any]:
    """Compute all KPIs, charts, and report tables for the analytics dashboard."""
    ref_date = reference_date or date.today()
    resolved_end = end_date or ref_date.isoformat()
    resolved_start = start_date or (ref_date - timedelta(days=DEFAULT_LOOKBACK_DAYS)).isoformat()
    norm_metric = "quantity" if metric == "quantity" else "revenue"

    products_df, sales_df, sale_items_df = load_analytics_frames(db_path=db_path)
    all_items_df = _build_enriched_items(products_df, sales_df, sale_items_df)

    if sales_df.empty:
        filtered_sales = sales_df
        filtered_items = all_items_df
    else:
        mask = (sales_df["sale_date"] >= resolved_start) & (
            sales_df["sale_date"] <= resolved_end
        )
        filtered_sales = sales_df[mask].copy()
        filtered_items = all_items_df[
            (all_items_df["sale_date"] >= resolved_start)
            & (all_items_df["sale_date"] <= resolved_end)
        ].copy()

    kpis = compute_kpis(products_df, filtered_sales, filtered_items)
    daily_sales_df = _aggregate_sales_period(filtered_sales, filtered_items, "sale_date")
    monthly_sales_df = _aggregate_sales_period(filtered_sales, filtered_items, "month")

    top_sort_df = build_top_products_df(filtered_items, limit=10, sort_by=norm_metric)

    category_share_df = build_category_share_df(filtered_items)
    slow_moving_df = build_slow_moving_df(
        products_df, all_items_df, reference_date=ref_date
    )
    low_stock_df = build_low_stock_df(products_df)
    expiry_df = build_expiry_df(products_df, reference_date=ref_date)

    # First chart embeds Plotly CDN script once; others reuse it
    charts = {
        "daily_trend": _build_trend_chart(
            daily_sales_df,
            "sale_date",
            "Daily Sales Trend",
            norm_metric,
            include_js="cdn",
        ),
        "monthly_trend": _build_trend_chart(
            monthly_sales_df,
            "month",
            "Monthly Sales Trend",
            norm_metric,
            include_js=False,
        ),
        "top_products": _build_top_products_chart(
            top_sort_df, norm_metric, include_js=False
        ),
        "category_share": _build_category_share_chart(
            category_share_df, norm_metric, include_js=False
        ),
    }

    return {
        "start_date": resolved_start,
        "end_date": resolved_end,
        "metric": norm_metric,
        "kpis": kpis,
        "charts": charts,
        "tables": {
            "daily_sales": daily_sales_df.sort_values("sale_date", ascending=False).to_dict("records"),
            "monthly_sales": monthly_sales_df.sort_values("month", ascending=False).to_dict("records"),
            "top_products": top_sort_df.to_dict("records"),
            "slow_moving": slow_moving_df.to_dict("records"),
            "low_stock": low_stock_df.to_dict("records"),
            "expiring": expiry_df.to_dict("records"),
        },
        "dataframes": {
            "daily_sales": daily_sales_df,
            "monthly_sales": monthly_sales_df,
            "top_products": top_sort_df,
            "slow_moving": slow_moving_df,
            "low_stock": low_stock_df,
            "expiring": expiry_df,
        },
    }
