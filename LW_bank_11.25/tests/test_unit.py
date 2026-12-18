import pytest
import sqlite3
from flask import session


class TestValidateAccountForm:

    def test_valid(self, app):
        errors, balance = app.validate_account_form("John", "1234", "500")
        assert errors == []
        assert balance == 500.0

    @pytest.mark.parametrize(
        "holder, card, balance_raw, expected_error",
        [
            ("", "1234", "100", "Имя владельца обязательно"),
            ("John", "", "100", "Номер карты обязателен"),
            ("John", "1234", "", "Баланс обязателен"),
            ("John", "1234", "-5", "Баланс не может быть отрицательным"),
            ("John", "1234", "abc", "Баланс должен быть числом"),
        ],
    )
    def test_errors(self, app, holder, card, balance_raw, expected_error):
        errors, _ = app.validate_account_form(holder, card, balance_raw)
        assert expected_error in errors

    @pytest.mark.parametrize("balance_raw", ["0", "0.01", "1000000"])
    def test_balance_boundaries_ok(self, app, balance_raw):
        errors, _ = app.validate_account_form("John", "1234", balance_raw)
        assert errors == []


class TestAppendAccount:

    def test_inserts_row(self, app, db):
        with app.app_context():
            app.append_account("New", "NEW-CARD", 250.0, 1)
        row = db.execute(
            "SELECT * FROM accounts WHERE card = 'NEW-CARD'"
        ).fetchone()
        assert row is not None
        assert row["holder"] == "New"
        assert row["balance"] == 250.0

    def test_duplicate_card_raises_integrity_error(self, app, db):
        with app.app_context():
            with pytest.raises(sqlite3.IntegrityError):
                app.append_account("Dup", "1111-2222-3333-4444", 1.0, 1)


class TestIsOwner:

    def test_owner(self, app, authenticated_client, db):
        with app.test_request_context():
            session["user_id"] = 1
            account = dict(db.execute("SELECT * FROM accounts WHERE id = 1").fetchone())
            assert app.is_owner(account) is True

    def test_not_owner(self, app, bob_client, db):
        with app.test_request_context():
            from flask import session
            session["user_id"] = 2
            account = dict(db.execute("SELECT * FROM accounts WHERE id = 1").fetchone())
            assert app.is_owner(account) is False


class TestAllAccount:

    def test_sort_asc(self, app):
        with app.app_context():
            rows = app.all_account(sort_by="balance")
            balances = [r["balance"] for r in rows]
            assert balances == sorted(balances)

    def test_query_filter(self, app):
        with app.app_context():
            rows = app.all_account(query="Alice")
            assert len(rows) == 1
            assert rows[0]["holder"] == "Alice Holder"

    def test_min_max_filter(self, app):
        with app.app_context():
            rows = app.all_account(min_balance="600", max_balance="1500")
            assert [r["holder"] for r in rows] == ["Alice Holder"]