import pytest


class TestSessionContents:

    def test_session_contains_user_data_after_login(self, authenticated_client, db):
        with authenticated_client.session_transaction() as sess:
            assert "user_id" in sess
            assert sess["user_id"] == 1
            assert sess["username"] == "alice"

    def test_logout_clears_session(self, authenticated_client):
        with authenticated_client.session_transaction() as sess:
            assert "user_id" in sess

        authenticated_client.get("/logout")

        with authenticated_client.session_transaction() as sess:
            assert "user_id" not in sess
            assert "username" not in sess

