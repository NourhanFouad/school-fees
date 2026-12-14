# School fees

A fee book for a small school: each student's year fee split into dated
installments, payments recorded against them, what is still owed, what is late,
and a receipt for every payment.

**This is a demonstration build, not a production system.** It runs on SQLite,
has no logins, sends no messages to families, exports nothing to accounting,
and ships with sample students. Read "What is not real" before showing it to a
school.

## What it does

- **Today** - students, billed, collected, outstanding, and the families who are
  late with how much, plus today's payments.
- **Students** (`/students`) - everyone with billed, paid, balance and a status
  of paid, part paid, owing or late; filterable.
- **A student's page** - the installments with due dates and how much of each is
  covered, a form to take a payment (cash or bank) and the payment history.
- **Overdue** (`/overdue`) - only the families past a due date, with how much is
  late and how much they owe in total.
- **Receipt** - every payment has a printable receipt with the school name, the
  student, the class, the amount and how it came in.

The money rules are real: the year fee is split into equal installments with the
rounding on the last one, payments are applied to the oldest installment first,
a payment larger than the balance is refused, and "late" only counts
installments whose due date has passed, so a family paying on schedule is never
marked late.

## What is not real

- No accounts or logins: anyone who can reach the app can take a payment.
- No messages to families, no reminders, no SMS or WhatsApp.
- No accounting export, no tax invoice, no bank reconciliation. A payment is
  typed in by hand.
- No sibling discounts, scholarships, refunds, or mid-year fee changes.
- The students, guardians and payments are sample data.

## Run it

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
flask --app app seed-demo
flask --app app run
```

Then open http://127.0.0.1:5000.

## Tests

```bash
python3 -m pytest -q
```

37 tests: installment splitting and rounding, balances, oldest-first allocation,
overdue arithmetic, the overpayment refusal, statuses, the summary totals, and
the pages that show them.

## Layout

```
app/__init__.py      Flask app, schema, routes
app/fees.py          installments, payments, balances and overdue rules
app/demo.py          sample students with a term of payments
app/templates/       today, students, student, add student, overdue, receipt
app/static/style.css shared stylesheet plus the fee pages and print rules
tests/               rules and page tests
```
