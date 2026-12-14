from datetime import date

from app import fees

TODAY = date.today()


def test_dashboard_totals(client, db):
    html = client.get("/").get_data(as_text=True)
    summary = fees.summary(db, TODAY)
    assert "Students" in html
    assert "EGP %.2f" % (summary["billed_cents"] / 100) in html
    assert "EGP %.2f" % (summary["outstanding_cents"] / 100) in html
    assert "6 families" in html


def test_dashboard_lists_the_late_families(client):
    html = client.get("/").get_data(as_text=True)
    assert "Ziad Fouad" in html
    assert "Malak Hassan" not in html


def test_students_page_lists_everyone_with_balances(client):
    html = client.get("/students").get_data(as_text=True)
    assert "8 students" in html
    assert "Nour Ibrahim" in html
    assert "EGP 21000.00" in html


def test_students_filter_for_late_families(client):
    html = client.get("/students?status=overdue").get_data(as_text=True)
    assert "Ziad Fouad" in html
    assert "Malak Hassan" not in html


def test_students_filter_for_paid_families(client):
    html = client.get("/students?status=paid").get_data(as_text=True)
    assert "Malak Hassan" in html
    assert "Ziad Fouad" not in html


def test_student_page_shows_installments_and_payments(client, db):
    student_id = db.execute("SELECT id FROM students WHERE name = 'Nour Ibrahim'").fetchone()["id"]
    html = client.get(f"/students/{student_id}").get_data(as_text=True)
    assert "Nour Ibrahim" in html
    assert "Installment 1 of 3" in html
    assert "EGP 14000.00" in html
    assert "Take a payment" in html
    assert "Bank transfer" in html


def test_unknown_student_is_a_404(client):
    assert client.get("/students/999").status_code == 404


def test_adding_a_student_splits_the_fee(client, db):
    response = client.post(
        "/students/new",
        data={
            "name": "Test Child",
            "class_name": "Grade 1A",
            "guardian_phone": "0100 000 0000",
            "fee": "3000",
            "installments": 3,
            "first_due": TODAY.isoformat(),
        },
        follow_redirects=True,
    )
    html = response.get_data(as_text=True)
    assert "Student added and the fee split into installments." in html
    assert "Installment 3 of 3" in html
    row = db.execute("SELECT * FROM students WHERE name = 'Test Child'").fetchone()
    assert fees.billed(db, row["id"]) == 300000


def test_adding_a_student_without_a_class_is_refused(client, db):
    before = db.execute("SELECT COUNT(*) AS n FROM students").fetchone()["n"]
    response = client.post(
        "/students/new",
        data={"name": "Test Child", "class_name": "", "fee": "3000", "first_due": TODAY.isoformat()},
        follow_redirects=True,
    )
    assert "A student needs a class." in response.get_data(as_text=True)
    assert db.execute("SELECT COUNT(*) AS n FROM students").fetchone()["n"] == before


def test_a_fee_that_cannot_be_read_is_refused(client):
    response = client.post(
        "/students/new",
        data={"name": "Test Child", "class_name": "Grade 1A", "fee": "abc", "first_due": TODAY.isoformat()},
        follow_redirects=True,
    )
    assert "could not be read" in response.get_data(as_text=True)


def test_recording_a_payment_goes_to_a_receipt(client, db):
    student_id = db.execute("SELECT id FROM students WHERE name = 'Ziad Fouad'").fetchone()["id"]
    response = client.post(
        f"/students/{student_id}/payments",
        data={"amount": "5000", "method": "cash", "note": "Term 1"},
        follow_redirects=True,
    )
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "Fee receipt" in html
    assert "EGP 5000.00" in html
    assert "Ziad Fouad" in html
    assert fees.balance(db, student_id) == 2400000 - 500000


def test_paying_more_than_is_owed_is_refused_on_the_page(client, db):
    student_id = db.execute("SELECT id FROM students WHERE name = 'Malak Hassan'").fetchone()["id"]
    response = client.post(
        f"/students/{student_id}/payments", data={"amount": "100", "method": "cash"}, follow_redirects=True
    )
    assert "still owed" in response.get_data(as_text=True)


def test_an_amount_that_cannot_be_read_is_refused(client, db):
    student_id = db.execute("SELECT id FROM students WHERE name = 'Ziad Fouad'").fetchone()["id"]
    response = client.post(
        f"/students/{student_id}/payments", data={"amount": "abc", "method": "cash"}, follow_redirects=True
    )
    assert "The amount could not be read." in response.get_data(as_text=True)


def test_a_fully_paid_student_has_no_payment_form(client, db):
    student_id = db.execute("SELECT id FROM students WHERE name = 'Ali Mostafa'").fetchone()["id"]
    html = client.get(f"/students/{student_id}").get_data(as_text=True)
    assert "This fee is fully paid." in html


def test_overdue_page_lists_late_families(client):
    html = client.get("/overdue").get_data(as_text=True)
    assert "Hana Samir" in html
    assert "Malak Hassan" not in html
    assert "Take payment" in html


def test_receipt_for_an_unknown_payment_is_a_404(client):
    assert client.get("/payments/999").status_code == 404


def test_health(client):
    assert client.get("/health").get_json()["today"] == TODAY.isoformat()
