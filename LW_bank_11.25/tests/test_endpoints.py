import pytest


class TestGetEndpoints:

    def test_index_for_authenticated(self, authenticated_client):
        resp = authenticated_client.get("/")
        assert resp.status_code == 200

    def test_index_redirects_anonymous(self, anonymous_client):
        resp = anonymous_client.get("/")
        assert resp.status_code == 302
        assert "/login" in resp.headers["Location"]

    def test_stats(self, authenticated_client):
        resp = authenticated_client.get("/stats")
        assert resp.status_code == 200
        assert "1500" in resp.get_data(as_text=True)  # 1000 + 500


class TestNotFound:

    def test_detail_nonexistent(self, authenticated_client):
        resp = authenticated_client.get("/accounts/999")
        assert resp.status_code == 404

    def test_edit_nonexistent(self, authenticated_client):
        resp = authenticated_client.get("/accounts/999/edit")
        assert resp.status_code == 404


class TestAuthentication:

    def test_login_success(self, client):
        resp = client.post(
            "/login",
            data={"email": "alice@example.com", "password": "TestPassword123"},
            follow_redirects=False,
        )
        assert resp.status_code == 302
        assert resp.headers["Location"].endswith("/")

    def test_login_wrong_password(self, client):
        resp = client.post(
            "/login",
            data={"email": "alice@example.com", "password": "nope"},
        )
        assert resp.status_code == 200
        assert "Неверные логин и/или пароль" in resp.get_data(as_text=True)

    def test_login_unknown_email(self, client):
        resp = client.post(
            "/login",
            data={"email": "ghost@example.com", "password": "whatever"},
        )
        assert "Неверные логин и/или пароль" in resp.get_data(as_text=True)

    def test_logout_clears_session(self, authenticated_client):
        with authenticated_client.session_transaction() as sess:
            assert "user_id" in sess
        authenticated_client.get("/logout")
        with authenticated_client.session_transaction() as sess:
            assert "user_id" not in sess


class TestAccessControl:

    @pytest.mark.parametrize(
        "method, path",
        [
            ("get", "/"),
            ("get", "/accounts/1"),
            ("get", "/accounts/add"),
            ("get", "/accounts/1/edit"),
            ("post", "/accounts/1/delete"),
            ("get", "/transfer"),
            ("post", "/transfer"),
        ],
    )
    def test_protected_redirect_anonymous(self, anonymous_client, method, path):
        resp = getattr(anonymous_client, method)(path, follow_redirects=False)
        assert resp.status_code == 302
        assert "/login" in resp.headers["Location"]

    def test_bob_cannot_view_alice_account(self, bob_client):
        resp = bob_client.get("/accounts/1")
        assert resp.status_code == 403

    def test_bob_cannot_edit_alice_account(self, bob_client):
        resp = bob_client.post(
            "/accounts/1/edit",
            data={"holder": "Hack", "card": "HACK-0000", "balance": "1"},
        )
        assert resp.status_code == 403

    def test_bob_cannot_delete_alice_account(self, bob_client):
        resp = bob_client.post("/accounts/1/delete")
        assert resp.status_code == 403


class TestCrudWithDbState:

    def test_add_account_persists(self, authenticated_client, db):
        resp = authenticated_client.post(
            "/accounts/add",
            data={"holder": "Persist", "card": "PERS-1234", "balance": "777"},
            follow_redirects=True,
        )
        assert resp.status_code == 200

        row = db.execute(
            "SELECT * FROM accounts WHERE card = 'PERS-1234'"
        ).fetchone()
        assert row is not None
        assert row["holder"] == "Persist"
        assert row["balance"] == 777.0
        assert row["user_id"] == 1

    def test_edit_account_updates_db(self, authenticated_client, db):
        resp = authenticated_client.post(
            "/accounts/1/edit",
            data={"holder": "Updated", "card": "UPD-9999", "balance": "1234"},
            follow_redirects=True,
        )
        assert resp.status_code == 200

        row = db.execute("SELECT * FROM accounts WHERE id = 1").fetchone()
        assert row["holder"] == "Updated"
        assert row["card"] == "UPD-9999"
        assert row["balance"] == 1234.0

    def test_delete_account_removes(self, authenticated_client, db):
        resp = authenticated_client.post("/accounts/1/delete", follow_redirects=True)
        assert resp.status_code == 200

        row = db.execute("SELECT * FROM accounts WHERE id = 1").fetchone()
        assert row is None

    def test_add_account_invalid_balance(self, authenticated_client, db):
        resp = authenticated_client.post(
            "/accounts/add",
            data={"holder": "Bad", "card": "BAD-0001", "balance": "-5"},
        )
        assert resp.status_code == 200
        assert "Баланс не может быть отрицательным" in resp.get_data(as_text=True)

        row = db.execute(
            "SELECT * FROM accounts WHERE card = 'BAD-0001'"
        ).fetchone()
        assert row is None  # запись не создана


class TestTransfer:

    def test_transfer_updates_balances_and_creates_history(
        self, authenticated_client, db
    ):
        # alice переводит 200 на счёт bob
        resp = authenticated_client.post(
            "/transfer",
            data={"from_id": "1", "to_id": "2", "amount": "200"},
            follow_redirects=True,
        )
        assert resp.status_code == 200

        alice_acc = db.execute("SELECT balance FROM accounts WHERE id = 1").fetchone()
        bob_acc = db.execute("SELECT balance FROM accounts WHERE id = 2").fetchone()
        assert alice_acc["balance"] == 800.0
        assert bob_acc["balance"] == 700.0

        history = db.execute(
            "SELECT * FROM history WHERE account_id IN (1, 2) ORDER BY id"
        ).fetchall()
        assert len(history) == 3  # 1 исходная + 2 новые

    @pytest.mark.parametrize(
        "from_id, to_id, amount, error_text",
        [
            ("", "", "10", "Счёт отправителя обязателен"),
            ("1", "1", "10", "Нельзя перевести на тот же счёт"),
            ("1", "2", "-5", "Сумма должна быть больше нуля"),
            ("1", "2", "abc", "Сумма должна быть числом"),
            ("1", "2", "999999", "Недостаточно средств на счёте отправителя"),
        ],
    )
    def test_transfer_validation_errors(
        self, authenticated_client, from_id, to_id, amount, error_text
    ):
        resp = authenticated_client.post(
            "/transfer",
            data={"from_id": from_id, "to_id": to_id, "amount": amount},
        )
        assert resp.status_code == 200
        assert error_text in resp.get_data(as_text=True)