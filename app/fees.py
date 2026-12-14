"""School fee rules: installments, payments, balances and what is overdue.

Everything works on a plain sqlite3 connection so the rules can be tested
without a web request. Dates are ISO strings (YYYY-MM-DD); money is in cents.
"""

from datetime import date, datetime, timedelta

PAID = "paid"
PART = "part"
OVERDUE = "overdue"
DUE = "due"


class FeeError(ValueError):
    """Raised when a student or a payment cannot be recorded."""


def iso(day):
    return day.isoformat() if isinstance(day, date) else str(day)


def parse(value):
    return date.fromisoformat(str(value)[:10])


def add_student(
    db,
    name,
    class_name,
    guardian_phone,
    total_cents,
    first_due,
    installments=3,
    interval_days=30,
):
    """Enrol a student and split the year's fee into dated installments."""
    name = (name or "").strip()
    if not name:
        raise FeeError("A student needs a name.")
    if not (class_name or "").strip():
        raise FeeError("A student needs a class.")
    total = int(total_cents)
    if total <= 0:
        raise FeeError("The fee needs to be more than zero.")
    count = int(installments)
    if count < 1:
        raise FeeError("A fee needs at least one installment.")
    cur = db.execute(
        "INSERT INTO students (name, class_name, guardian_phone, joined_on) VALUES (?, ?, ?, ?)",
        (name, class_name.strip(), (guardian_phone or "").strip(), date.today().isoformat()),
    )
    student_id = cur.lastrowid
    base = total // count
    for index in range(count):
        amount = base if index < count - 1 else total - base * (count - 1)
        due = parse(first_due) + timedelta(days=interval_days * index)
        db.execute(
            "INSERT INTO charges (student_id, label, amount_cents, due_on) VALUES (?, ?, ?, ?)",
            (student_id, "Installment %d of %d" % (index + 1, count), amount, iso(due)),
        )
    db.commit()
    return student_id


def student(db, student_id):
    return db.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()


def students(db):
    return db.execute("SELECT * FROM students ORDER BY class_name, name").fetchall()


def charges_for(db, student_id):
    return db.execute(
        "SELECT * FROM charges WHERE student_id = ? ORDER BY due_on, id", (student_id,)
    ).fetchall()


def payments_for(db, student_id):
    return db.execute(
        "SELECT * FROM payments WHERE student_id = ? ORDER BY paid_on DESC, id DESC",
        (student_id,),
    ).fetchall()


def billed(db, student_id):
    row = db.execute(
        "SELECT COALESCE(SUM(amount_cents), 0) AS total FROM charges WHERE student_id = ?",
        (student_id,),
    ).fetchone()
    return row["total"]


def paid(db, student_id):
    row = db.execute(
        "SELECT COALESCE(SUM(amount_cents), 0) AS total FROM payments WHERE student_id = ?",
        (student_id,),
    ).fetchone()
    return row["total"]


def balance(db, student_id):
    return billed(db, student_id) - paid(db, student_id)


def allocation(db, student_id):
    """Which installments the money so far has covered, oldest first."""
    pool = paid(db, student_id)
    out = []
    for charge in charges_for(db, student_id):
        covered = min(pool, charge["amount_cents"])
        pool -= covered
        out.append({"charge": charge, "covered": covered, "left": charge["amount_cents"] - covered})
    return out


def overdue_cents(db, student_id, as_of):
    total = 0
    for row in allocation(db, student_id):
        if row["left"] > 0 and parse(row["charge"]["due_on"]) < as_of:
            total += row["left"]
    return total


def status(db, student_id, as_of):
    owed = balance(db, student_id)
    if owed <= 0:
        return PAID
    if overdue_cents(db, student_id, as_of) > 0:
        return OVERDUE
    return PART if paid(db, student_id) > 0 else DUE


def record_payment(db, student_id, amount_cents, method, at=None, note=""):
    if student(db, student_id) is None:
        raise FeeError("Unknown student.")
    amount = int(amount_cents)
    if amount <= 0:
        raise FeeError("A payment needs to be more than zero.")
    if method not in ("cash", "bank"):
        raise FeeError("Say whether the payment was cash or bank.")
    owed = balance(db, student_id)
    if amount > owed:
        raise FeeError(
            "That is more than the EGP %.2f still owed." % (owed / 100)
        )
    moment = at if isinstance(at, datetime) else (at or datetime.now())
    cur = db.execute(
        "INSERT INTO payments (student_id, amount_cents, method, paid_on, at, note)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (student_id, amount, method, iso(moment.date()), moment.isoformat(timespec="minutes"), note or ""),
    )
    db.commit()
    return cur.lastrowid


def payment(db, payment_id):
    return db.execute("SELECT * FROM payments WHERE id = ?", (payment_id,)).fetchone()


def students_with_balances(db, as_of):
    out = []
    for row in students(db):
        out.append(
            {
                "student": row,
                "billed": billed(db, row["id"]),
                "paid": paid(db, row["id"]),
                "balance": balance(db, row["id"]),
                "overdue": overdue_cents(db, row["id"], as_of),
                "status": status(db, row["id"], as_of),
            }
        )
    return out


def overdue_students(db, as_of):
    return [row for row in students_with_balances(db, as_of) if row["overdue"] > 0]


def summary(db, as_of):
    rows = students_with_balances(db, as_of)
    return {
        "students": len(rows),
        "billed_cents": sum(row["billed"] for row in rows),
        "collected_cents": sum(row["paid"] for row in rows),
        "outstanding_cents": sum(row["balance"] for row in rows),
        "overdue_cents": sum(row["overdue"] for row in rows),
        "overdue_students": len([row for row in rows if row["overdue"] > 0]),
    }


def payments_between(db, start, end):
    return db.execute(
        "SELECT p.*, s.name, s.class_name FROM payments p JOIN students s ON s.id = p.student_id"
        " WHERE p.paid_on >= ? AND p.paid_on <= ? ORDER BY p.at DESC",
        (iso(start), iso(end)),
    ).fetchall()
