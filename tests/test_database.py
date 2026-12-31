from __future__ import annotations

from uuid import uuid4

from app import database


def test_password_hash_is_not_plain_text_and_verifies():
    encoded = database.hash_password("a-very-strong-test-password")
    assert encoded != "a-very-strong-test-password"
    assert encoded.startswith("scrypt$")
    assert database.verify_password("a-very-strong-test-password", encoded)
    assert not database.verify_password("wrong-password", encoded)


def test_github_token_is_encrypted_at_rest(signed_in):
    user_id = signed_in["user"]["id"]
    token = "github_pat_" + "q" * 40
    database.save_github_credential(user_id, token)
    assert database.get_github_credential(user_id) == token
    from sqlalchemy import select
    with database.db_session() as db:
        row = db.scalar(select(database.GitHubCredential).where(database.GitHubCredential.user_id == user_id))
        assert row.encrypted_token != token
        assert token not in row.encrypted_token
    database.delete_github_credential(user_id)
    assert database.get_github_credential(user_id) is None


def test_usage_limit_includes_instance_wide_cap(signed_in):
    from sqlalchemy import func, select

    first_id = signed_in["user"]["id"]
    second = database.create_user(f"{uuid4().hex}@example.test", "Another-Strong-Password-42!")
    with database.db_session() as db:
        current_count = db.scalar(select(func.count(database.UsageEvent.id))) or 0
    global_limit = current_count + 1
    assert database.record_usage(first_id, "chat", daily_limit=10, global_daily_limit=global_limit)
    assert not database.record_usage(second["id"], "analysis", daily_limit=10, global_daily_limit=global_limit)
