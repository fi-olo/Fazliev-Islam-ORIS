import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sqlite3

import pytest
from werkzeug.security import generate_password_hash

from app_bank import create_app, get_db, init_db

@pytest.fixture(scope="session")
def password_hash():
    return generate_password_hash("TestPassword123")


@pytest.fixture
def app(tmp_path, password_hash):
    application = create_app({
        "TESTING": True,
        "DATABASE": tmp_path / "test.sqlite3",
        "SECRET_KEY": "test_secret_key",
    })
    with application.app_context():
        init_db(application)
        connection = get_db(application)
        connection.executemany(
            "INSERT INTO users (id, username, email, password) VALUES (?, ?, ?, ?)",
            [
                (1, "alice", "alice@example.com", password_hash),
                (2, "bob", "bob@example.com", password_hash),
            ],
        )
        connection.executemany(
            "INSERT INTO accounts (id, holder, card, balance, user_id) VALUES (?, ?, ?, ?, ?)",
            [
                (1, "Alice Holder", "1111-2222-3333-4444", 1000.0, 1),
                (2, "Bob Holder", "5555-6666-7777-8888", 500.0, 2),
            ],
        )
        connection.execute(
            "INSERT INTO history (account_id, type, amount, comment) "
            "VALUES (1, 'Пополнение', 1000, 'Начальный баланс')"
        )
        connection.commit()

    yield application


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def db(app):
    connection = sqlite3.connect(app.config["DATABASE"])
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    yield connection
    connection.close()


@pytest.fixture
def authenticated_client(client):
    response = client.post(
        "/login",
        data={"email": "alice@example.com", "password": "TestPassword123"},
    )
    assert response.status_code == 302
    return client


@pytest.fixture
def bob_client(app):
    c = app.test_client()
    response = c.post(
        "/login",
        data={"email": "bob@example.com", "password": "TestPassword123"},
    )
    assert response.status_code == 302
    return c


@pytest.fixture
def anonymous_client(app):
    return app.test_client()