"""Flask application factory for GreenLeaf Grocers."""

from typing import Optional, Type

from flask import Flask

from config import Config
from database.db import init_db
from routes.auth import auth_bp
from routes.billing import billing_bp
from routes.products import products_bp
from routes.reports import reports_bp
from routes.suppliers import suppliers_bp


def format_inr(value: object) -> str:
    """Format a numeric amount as Indian Rupees with 2 decimals and grouping."""
    try:
        amount = float(value)
    except (TypeError, ValueError):
        amount = 0.0
    return f"₹{amount:,.2f}"


def create_app(config_object: Optional[Type[Config]] = None) -> Flask:
    """Create and configure the GreenLeaf Grocers Flask application."""
    app = Flask(__name__)
    app.config.from_object(config_object or Config)
    app.jinja_env.filters["inr"] = format_inr

    init_db(
        db_path=app.config["DATABASE_PATH"],
        schema_path=app.config["SCHEMA_PATH"],
    )

    app.register_blueprint(auth_bp)
    app.register_blueprint(products_bp)
    app.register_blueprint(suppliers_bp)
    app.register_blueprint(billing_bp)
    app.register_blueprint(reports_bp)

    return app


if __name__ == "__main__":
    application = create_app()
    application.run(debug=True)
