"""Sample students and a term of payments for the demo.

Installments and payment dates are relative to the day it is seeded, so the
demo always shows a mix of paid, part-paid and overdue families.
"""

from datetime import date, datetime, timedelta

from app import fees

# name, class, guardian phone, fee EGP, first installment days from today, payments
# each payment: (amount EGP, method, days from today)
STUDENTS = [
    ("Malak Hassan", "Grade 3A", "0100 111 2233", 18000, -95, [(6000, "cash", -95), (6000, "bank", -60), (6000, "cash", -20)]),
    ("Youssef Adel", "Grade 3A", "0100 222 3344", 18000, -95, [(6000, "cash", -90)]),
    ("Nour Ibrahim", "Grade 4B", "0100 333 4455", 21000, -95, [(7000, "bank", -94), (7000, "bank", -50)]),
    ("Ali Mostafa", "Grade 4B", "0100 444 5566", 21000, -95, [(21000, "bank", -92)]),
    ("Hana Samir", "Grade 5C", "0100 555 6677", 24000, -70, [(8000, "cash", -70), (4000, "cash", 0)]),
    ("Ziad Fouad", "Grade 5C", "0100 666 7788", 24000, -70, []),
    ("Farida Nabil", "Grade 6A", "0100 777 8899", 26000, -40, [(13000, "bank", -38)]),
    ("Mariam Zaki", "Grade 6A", "0100 888 9900", 26000, -40, []),
]


def seed_demo(db, as_of=None):
    day = as_of or date.today()
    if db.execute("SELECT COUNT(*) AS n FROM students").fetchone()["n"]:
        return
    for name, class_name, phone, fee, first_due, payments in STUDENTS:
        student_id = fees.add_student(
            db,
            name,
            class_name,
            phone,
            fee * 100,
            day + timedelta(days=first_due),
            installments=3,
        )
        for amount, method, offset in payments:
            moment = datetime.combine(day + timedelta(days=offset), datetime.min.time()).replace(hour=10)
            fees.record_payment(db, student_id, amount * 100, method, moment, "Term 1")
