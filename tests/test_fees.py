from datetime import date, datetime, timedelta

import pytest

from app import fees

TODAY = date.today()
NOW = datetime.combine(TODAY, datetime.min.time()).replace(hour=11)


def sid(db, name):
    return db.execute("SELECT id FROM students WHERE name = ?", (name,)).fetchone()["id"]


def test_a_fee_is_split_into_three_equal_installments(db):
    student_id = fees.add_student(db, "Test Child", "Grade 1A", "0100", 3000000, TODAY)
    charges = fees.charges_for(db, student_id)
    assert [row["amount_cents"] for row in charges] == [1000000, 1000000, 1000000]
    assert [row["due_on"] for row in charges] == [
        TODAY.isoformat(),
        (TODAY + timedelta(days=30)).isoformat(),
        (TODAY + timedelta(days=60)).isoformat(),
    ]


def test_the_rounding_lands_on_the_last_installment(db):
    student_id = fees.add_student(db, "Test Child", "Grade 1A", "0100", 100000, TODAY)
    assert [row["amount_cents"] for row in fees.charges_for(db, student_id)] == [33333, 33333, 33334]


def test_one_installment_is_allowed(db):
    student_id = fees.add_student(db, "Test Child", "Grade 1A", "0100", 500000, TODAY, installments=1)
    assert len(fees.charges_for(db, student_id)) == 1


def test_a_student_needs_a_name_a_class_and_a_fee(db):
    with pytest.raises(fees.FeeError):
        fees.add_student(db, " ", "Grade 1A", "0100", 100000, TODAY)
    with pytest.raises(fees.FeeError):
        fees.add_student(db, "Test Child", "", "0100", 100000, TODAY)
    with pytest.raises(fees.FeeError):
        fees.add_student(db, "Test Child", "Grade 1A", "0100", 0, TODAY)


def test_a_fee_needs_at_least_one_installment(db):
    with pytest.raises(fees.FeeError):
        fees.add_student(db, "Test Child", "Grade 1A", "0100", 100000, TODAY, installments=0)


def test_billed_paid_and_balance(db):
    student_id = sid(db, "Nour Ibrahim")
    assert fees.billed(db, student_id) == 2100000
    assert fees.paid(db, student_id) == 1400000
    assert fees.balance(db, student_id) == 700000


def test_a_payment_is_recorded_and_moves_the_balance(db):
    student_id = sid(db, "Ziad Fouad")
    before = fees.balance(db, student_id)
    payment_id = fees.record_payment(db, student_id, 500000, "cash", NOW, "Term 1")
    assert fees.balance(db, student_id) == before - 500000
    row = fees.payment(db, payment_id)
    assert row["method"] == "cash"
    assert row["paid_on"] == TODAY.isoformat()
    assert row["note"] == "Term 1"


def test_a_payment_must_be_positive_and_of_a_known_kind(db):
    student_id = sid(db, "Ziad Fouad")
    with pytest.raises(fees.FeeError):
        fees.record_payment(db, student_id, 0, "cash", NOW)
    with pytest.raises(fees.FeeError):
        fees.record_payment(db, student_id, 1000, "cheque", NOW)


def test_paying_more_than_is_owed_is_refused(db):
    student_id = sid(db, "Malak Hassan")
    assert fees.balance(db, student_id) == 0
    with pytest.raises(fees.FeeError):
        fees.record_payment(db, student_id, 100, "cash", NOW)


def test_paying_the_whole_balance_is_allowed(db):
    student_id = sid(db, "Ziad Fouad")
    owed = fees.balance(db, student_id)
    fees.record_payment(db, student_id, owed, "bank", NOW)
    assert fees.balance(db, student_id) == 0
    assert fees.status(db, student_id, TODAY) == fees.PAID


def test_payments_cover_the_oldest_installment_first(db):
    student_id = sid(db, "Nour Ibrahim")
    rows = fees.allocation(db, student_id)
    assert [row["covered"] for row in rows] == [700000, 700000, 0]
    assert [row["left"] for row in rows] == [0, 0, 700000]


def test_overdue_counts_only_installments_past_their_date(db):
    # Farida has paid 13000 of 26000: the first installment is covered, the
    # second is part covered and late, the third is not due yet.
    student_id = sid(db, "Farida Nabil")
    rows = fees.allocation(db, student_id)
    due_dates = [row["charge"]["due_on"] for row in rows]
    assert due_dates[0] < TODAY.isoformat() < due_dates[2]
    assert fees.overdue_cents(db, student_id, TODAY) == rows[1]["left"]


def test_someone_paid_up_is_not_overdue(db):
    student_id = sid(db, "Malak Hassan")
    assert fees.overdue_cents(db, student_id, TODAY) == 0
    assert fees.status(db, student_id, TODAY) == fees.PAID


def test_someone_with_nothing_paid_yet_is_owing_not_part_paid(db):
    student_id = fees.add_student(db, "Test Child", "Grade 1A", "0100", 300000, TODAY + timedelta(days=10))
    assert fees.status(db, student_id, TODAY) == fees.DUE


def test_a_part_paid_installment_that_is_late_shows_as_overdue(db):
    student_id = sid(db, "Youssef Adel")
    assert fees.status(db, student_id, TODAY) == fees.OVERDUE
    assert fees.overdue_cents(db, student_id, TODAY) == 1200000


def test_status_after_a_part_payment_on_time(db):
    student_id = fees.add_student(db, "Test Child", "Grade 1A", "0100", 300000, TODAY + timedelta(days=10))
    fees.record_payment(db, student_id, 100000, "cash", NOW)
    assert fees.status(db, student_id, TODAY) == fees.PART


def test_summary_totals(db):
    summary = fees.summary(db, TODAY)
    assert summary["students"] == 8
    assert summary["billed_cents"] == 1800000 * 2 + 2100000 * 2 + 2400000 * 2 + 2600000 * 2
    assert summary["collected_cents"] == 1800000 + 600000 + 2100000 + 1400000 + 1200000 + 0 + 1300000 + 0
    assert summary["outstanding_cents"] == summary["billed_cents"] - summary["collected_cents"]
    assert summary["overdue_students"] == 6


def test_overdue_students_are_the_ones_with_late_money(db):
    names = [row["student"]["name"] for row in fees.overdue_students(db, TODAY)]
    assert "Malak Hassan" not in names
    assert "Ziad Fouad" in names
    assert len(names) == 6


def test_payments_between_a_window(db):
    rows = fees.payments_between(db, TODAY, TODAY)
    assert len(rows) == 1
    assert rows[0]["name"] == "Hana Samir"
    rows = fees.payments_between(db, TODAY - timedelta(days=100), TODAY)
    assert len(rows) == 10
    assert rows[0]["name"]


def test_recording_a_payment_for_an_unknown_student(db):
    with pytest.raises(fees.FeeError):
        fees.record_payment(db, 9999, 1000, "cash", NOW)
