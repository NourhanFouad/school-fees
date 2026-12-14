"""A small school's fee book: installments, payments, balances, receipts.

The demo build runs on SQLite and is started with `flask --app app run`.
"""

import os
import sqlite3
from datetime import date, datetime
from pathlib import Path

from flask import Flask, flash, g, redirect, render_template, request, url_for

from app import fees

SCHEMA = """
CREATE TABLE IF NOT EXISTS students (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    class_name TEXT NOT NULL,
    guardian_phone TEXT,
    joined_on TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS charges (
    id INTEGER PRIMARY KEY,
    student_id INTEGER NOT NULL REFERENCES students(id),
    label TEXT NOT NULL,
    amount_cents INTEGER NOT NULL,
    due_on TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY,
    student_id INTEGER NOT NULL REFERENCES students(id),
    amount_cents INTEGER NOT NULL,
    method TEXT NOT NULL,
    paid_on TEXT NOT NULL,
    at TEXT NOT NULL,
    note TEXT
);
"""


def get_db():
    if "db" not in g:
        from flask import current_app

        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def today():
    from flask import current_app

    pinned = current_app.config.get("TODAY")
    if pinned:
        return pinned if isinstance(pinned, date) else date.fromisoformat(str(pinned))
    return date.today()


def now():
    from flask import current_app

    pinned = current_app.config.get("NOW")
    if pinned:
        return pinned if isinstance(pinned, datetime) else datetime.fromisoformat(str(pinned))
    return datetime.now()


def money(cents):
    return "EGP %.2f" % (cents / 100)


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", "demo-only-not-a-secret"),
        DATABASE=os.environ.get("DATABASE", str(Path(app.instance_path) / "fees.sqlite")),
        SCHOOL_NAME=os.environ.get("SCHOOL_NAME", "Nile Valley School"),
    )
    if test_config:
        app.config.update(test_config)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)

    app.teardown_appcontext(close_db)
    app.jinja_env.filters["money"] = money

    with app.app_context():
        db = get_db()
        db.executescript(SCHEMA)
        db.commit()

    @app.get("/")
    def dashboard():
        db = get_db()
        day = today()
        rows = fees.students_with_balances(db, day)
        return render_template(
            "dashboard.html",
            summary=fees.summary(db, day),
            overdue=fees.overdue_students(db, day),
            payments=fees.payments_between(db, day, day),
            today=day.isoformat(),
            recent=[row for row in rows if row["status"] != fees.PAID][:6],
        )

    @app.get("/students")
    def students():
        db = get_db()
        day = today()
        wanted = request.args.get("status", "all")
        rows = fees.students_with_balances(db, day)
        if wanted != "all":
            rows = [row for row in rows if row["status"] == wanted]
        counts = {
            "all": len(fees.students_with_balances(db, day)),
            "paid": len([r for r in fees.students_with_balances(db, day) if r["status"] == fees.PAID]),
            "overdue": len([r for r in fees.students_with_balances(db, day) if r["status"] == fees.OVERDUE]),
            "due": len([r for r in fees.students_with_balances(db, day) if r["status"] in (fees.DUE, fees.PART)]),
        }
        return render_template("students.html", rows=rows, wanted=wanted, counts=counts, today=day.isoformat())

    @app.route("/students/new", methods=("GET", "POST"))
    def new_student():
        db = get_db()
        if request.method == "POST":
            try:
                student_id = fees.add_student(
                    db,
                    request.form.get("name", ""),
                    request.form.get("class_name", ""),
                    request.form.get("guardian_phone", ""),
                    int(round(float(request.form.get("fee") or 0) * 100)),
                    date.fromisoformat(request.form.get("first_due") or today().isoformat()),
                    int(request.form.get("installments") or 3),
                )
            except fees.FeeError as error:
                flash(str(error), "error")
            except ValueError:
                flash("The fee, the number of installments or the date could not be read.", "error")
            else:
                flash("Student added and the fee split into installments.", "success")
                return redirect(url_for("student", student_id=student_id))
        return render_template("new_student.html", default_due=today())

    @app.get("/students/<int:student_id>")
    def student(student_id):
        db = get_db()
        row = fees.student(db, student_id)
        if row is None:
            return ("No such student", 404)
        day = today()
        return render_template(
            "student.html",
            student=row,
            charges=fees.allocation(db, student_id),
            payments=fees.payments_for(db, student_id),
            billed=fees.billed(db, student_id),
            paid=fees.paid(db, student_id),
            balance=fees.balance(db, student_id),
            overdue=fees.overdue_cents(db, student_id, day),
            status=fees.status(db, student_id, day),
            today=day,
        )

    @app.post("/students/<int:student_id>/payments")
    def add_payment(student_id):
        db = get_db()
        try:
            amount = int(round(float(request.form.get("amount") or 0) * 100))
            payment_id = fees.record_payment(
                db, student_id, amount, request.form.get("method", ""), now(), request.form.get("note", "")
            )
        except fees.FeeError as error:
            flash(str(error), "error")
            return redirect(url_for("student", student_id=student_id))
        except ValueError:
            flash("The amount could not be read.", "error")
            return redirect(url_for("student", student_id=student_id))
        flash("Payment recorded.", "success")
        return redirect(url_for("receipt", payment_id=payment_id))

    @app.get("/payments/<int:payment_id>")
    def receipt(payment_id):
        db = get_db()
        row = fees.payment(db, payment_id)
        if row is None:
            return ("No such payment", 404)
        return render_template(
            "receipt.html",
            payment=row,
            student=fees.student(db, row["student_id"]),
            school=app.config["SCHOOL_NAME"],
        )

    @app.get("/overdue")
    def overdue():
        db = get_db()
        day = today()
        return render_template(
            "overdue.html",
            rows=fees.overdue_students(db, day),
            summary=fees.summary(db, day),
            today=day.isoformat(),
        )

    @app.cli.command("seed-demo")
    def seed_demo_command():
        from app.demo import seed_demo

        seed_demo(get_db())
        print("Seeded sample students and payments.")

    @app.get("/health")
    def health():
        return {"status": "ok", "today": today().isoformat()}

    return app
