"""Authentication and landing routes for GreenLeaf Grocers."""

from flask import (
    Blueprint,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from models.user_model import verify_user_credentials
from utils.decorators import home_endpoint_for_role, load_current_user


auth_bp = Blueprint("auth", __name__)


@auth_bp.before_app_request
def attach_current_user() -> None:
    """Attach the authenticated user to `flask.g` on every request."""
    load_current_user()


@auth_bp.route("/")
def index():
    """Redirect authenticated users to their role-specific home page."""
    if g.get("current_user") is None:
        return redirect(url_for("auth.login"))
    return redirect(url_for(home_endpoint_for_role(g.current_user["role"])))


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    """Render login form and authenticate user credentials."""
    if g.get("current_user") is not None:
        return redirect(url_for(home_endpoint_for_role(g.current_user["role"])))

    username = ""
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""

        user = verify_user_credentials(
            username, password, db_path=current_app.config["DATABASE_PATH"]
        )
        if user is None:
            flash("Invalid username or password. Please try again.", "danger")
            return render_template("auth/login.html", username=username), 401

        session.clear()
        session["user_id"] = user["user_id"]
        session["username"] = user["username"]
        session["role"] = user["role"]
        flash(f"Welcome back, {user['username']}!", "success")

        next_url = request.args.get("next") or request.form.get("next") or ""
        if next_url.startswith("/") and not next_url.startswith("//"):
            return redirect(next_url)
        return redirect(url_for(home_endpoint_for_role(user["role"])))

    return render_template("auth/login.html", username=username)


@auth_bp.route("/logout", methods=["GET", "POST"])
def logout():
    """Clear the active session and redirect to login."""
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("auth.login"))
