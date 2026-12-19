"""Authentication and role-based access control decorators."""

from functools import wraps
from typing import Callable

from flask import current_app, flash, g, redirect, request, session, url_for

from models.user_model import get_user_by_id


def home_endpoint_for_role(role: str) -> str:
    """Return the default landing endpoint for a given user role."""
    if role == "admin":
        return "products.list_products_view"
    return "billing.index"


def load_current_user() -> None:
    """Populate `g.current_user` from the active session, if valid."""
    user_id = session.get("user_id")
    if user_id is None:
        g.current_user = None
        return

    user = get_user_by_id(user_id, db_path=current_app.config["DATABASE_PATH"])
    if user is None:
        session.clear()
        g.current_user = None
        return

    g.current_user = user


def login_required(view: Callable) -> Callable:
    """Require an authenticated user session for the wrapped route."""

    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if g.get("current_user") is None:
            flash("Please log in to access this page.", "warning")
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)

    return wrapped_view


def role_required(*allowed_roles: str) -> Callable:
    """Require both authentication and membership in `allowed_roles`."""

    def decorator(view: Callable) -> Callable:
        @wraps(view)
        def wrapped_view(*args, **kwargs):
            user = g.get("current_user")
            if user is None:
                flash("Please log in to access this page.", "warning")
                return redirect(url_for("auth.login", next=request.path))

            if user["role"] not in allowed_roles:
                flash(
                    "Access denied: your account does not have permission to view that page.",
                    "danger",
                )
                return redirect(url_for(home_endpoint_for_role(user["role"])))

            return view(*args, **kwargs)

        return wrapped_view

    return decorator


def admin_required(view: Callable) -> Callable:
    """Restrict a route exclusively to admin users."""
    return role_required("admin")(view)
