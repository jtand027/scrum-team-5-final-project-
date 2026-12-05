import hmac
import os
import secrets
from functools import wraps

from flask import Flask, flash, redirect, render_template, request, session, url_for
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from models import Admin, Reservation, db
from seating import (COLS, ROWS, build_chart, get_cost_matrix,
                     make_reservation_code, total_sales)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("DB_PATH") or os.path.join(BASE_DIR, "data", "reservations.db")
MAX_NAME = 50

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
    SQLALCHEMY_DATABASE_URI=f"sqlite:///file:{DB_PATH}?mode=rw&uri=true",
    SESSION_COOKIE_SAMESITE="Lax",
)
db.init_app(app)


def csrf_token():
    return session.setdefault("csrf", secrets.token_hex(16))


app.jinja_env.globals["csrf_token"] = csrf_token


@app.before_request
def check_csrf():
    if request.method == "POST":
        sent = request.form.get("csrf", "")
        if not hmac.compare_digest(sent.encode(), session.get("csrf", "").encode()) or not sent:
            flash("Your form expired. Please try again.", "error")
            return redirect(url_for("index"))


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        username = session.get("admin")
        if not username or db.session.get(Admin, username) is None:
            session.pop("admin", None)
            flash("Please log in as an administrator first.", "error")
            return redirect(url_for("admin_login"))
        return view(*args, **kwargs)
    return wrapped


def all_reservations():
    return db.session.scalars(db.select(Reservation).order_by(Reservation.id)).all()


def parse_seat(value, maximum, label, errors):
    if not value:
        errors.append(f"Please select a seat {label}.")
    elif not (value.isascii() and value.isdigit() and len(value) <= 2
              and 1 <= int(value) <= maximum):
        errors.append(f"Seat {label} must be a number from 1 to {maximum}.")
    else:
        return int(value) - 1
    return None


def parse_name(value, label, errors):
    name = " ".join(value.split())
    if not name:
        errors.append(f"Please enter a {label}.")
    elif len(name) > MAX_NAME:
        errors.append(f"The {label} must be {MAX_NAME} characters or fewer.")
    elif not name.isprintable() or not any(c.isalpha() for c in name):
        errors.append(f"Please enter a valid {label}.")
    return name


@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        option = request.form.get("option")
        if option == "reserve":
            return redirect(url_for("reserve"))
        if option == "admin":
            return redirect(url_for("admin_login"))
        flash("Please choose an option from the menu.", "error")
    return render_template("index.html", chart=build_chart(all_reservations()))


@app.route("/reserve", methods=["GET", "POST"])
def reserve():
    if request.method == "POST":
        errors = []
        first = parse_name(request.form.get("first_name", ""), "first name", errors)
        last = parse_name(request.form.get("last_name", ""), "last name", errors)
        row = parse_seat(request.form.get("seat_row", ""), ROWS, "row", errors)
        col = parse_seat(request.form.get("seat_column", ""), COLS, "column", errors)
        if not errors:
            db.session.execute(text("BEGIN IMMEDIATE"))
            taken = db.session.scalar(db.select(Reservation.id).filter_by(
                seat_row=row, seat_column=col).limit(1))
            if taken is not None:
                db.session.rollback()
                errors.append(f"Row {row + 1}, seat {col + 1} is already taken. "
                              "Please choose another seat.")
            else:
                code = make_reservation_code(first)
                db.session.add(Reservation(passenger_name=f"{first} {last}",
                                           seat_row=row, seat_column=col, code=code))
                db.session.commit()
                session["confirmation"] = {
                    "name": f"{first} {last}", "row": row + 1, "col": col + 1,
                    "price": get_cost_matrix()[row][col], "code": code}
                return redirect(url_for("confirmation"))
        for error in errors:
            flash(error, "error")
    return render_template("reserve.html", form=request.form,
                           chart=build_chart(all_reservations()), costs=get_cost_matrix())


@app.route("/confirmation")
def confirmation():
    details = session.get("confirmation")
    if not details:
        return redirect(url_for("reserve"))
    return render_template("confirmation.html", r=details,
                           chart=build_chart(all_reservations()), costs=get_cost_matrix())


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if not username or not password:
            flash("Please enter both a username and a password.", "error")
        else:
            admin = db.session.get(Admin, username)
            if admin and hmac.compare_digest(str(admin.password).encode(), password.encode()):
                session["admin"] = admin.username
                return redirect(url_for("admin"))
            flash("Invalid username or password.", "error")
    return render_template("login.html", form=request.form)


@app.route("/admin")
@admin_required
def admin():
    reservations = all_reservations()
    return render_template("admin.html", reservations=reservations,
                           total=total_sales(reservations),
                           chart=build_chart(reservations), costs=get_cost_matrix())


@app.post("/admin/delete/<int:reservation_id>")
@admin_required
def delete_reservation(reservation_id):
    result = db.session.execute(db.delete(Reservation).where(
        Reservation.id == min(reservation_id, 2**63 - 1)))
    db.session.commit()
    if result.rowcount:
        flash("Reservation deleted.", "success")
    else:
        flash("That reservation no longer exists.", "error")
    return redirect(url_for("admin"))


@app.post("/admin/logout")
def logout():
    session.pop("admin", None)
    flash("You have been logged out.", "success")
    return redirect(url_for("index"))


@app.errorhandler(404)
@app.errorhandler(405)
def not_found(error):
    return render_template("error.html", message="That page does not exist."), error.code


@app.errorhandler(SQLAlchemyError)
def database_error(error):
    db.session.rollback()
    app.logger.exception("Database error")
    return render_template("error.html", message="The reservations database is unavailable. "
                           "Check that data/reservations.db exists and try again."), 500


@app.errorhandler(500)
def server_error(error):
    return render_template("error.html", message="Something went wrong. Please try again."), 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5002)
