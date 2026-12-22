"""The same calls on both databases. PostgreSQL only runs when TEST_DATABASE_URL points at an empty one."""
import os

import pytest

from app.db import open_database
from tests.conftest import GOOD_VERDICT

POSTGRES = os.environ.get("TEST_DATABASE_URL")


@pytest.fixture(params=["sqlite", "postgres"])
def db(request, tmp_path):
    if request.param == "postgres" and not POSTGRES:
        pytest.skip("TEST_DATABASE_URL is not set")
    database = open_database(POSTGRES if request.param == "postgres" else str(tmp_path / "t.db"))
    yield database
    database.close()


def test_a_debate_is_saved_and_read_back(db):
    text = "It's 100% \"safe\"? ÄÖ 🙂 %s ?; DROP TABLE debates;--"
    debate_id = db.create_debate(text, "investor")
    db.add_message(debate_id, "agent", 1, "Why?")
    db.add_message(debate_id, "user", 1, text)
    debate = db.get_debate(debate_id)
    assert debate["decision"] == text and debate["status"] == "active" and debate["verdict"] is None
    assert debate["messages"] == [
        {"role": "agent", "round": 1, "content": "Why?"},
        {"role": "user", "round": 1, "content": text},
    ]
    assert debate_id not in [d["id"] for d in db.history()]
    db.save_verdict(debate_id, GOOD_VERDICT)
    debate = db.get_debate(debate_id)
    assert debate["status"] == "done" and debate["total"] == 26 and debate["verdict"] == GOOD_VERDICT
    assert db.history()[0]["id"] == debate_id
    assert db.get_debate("nope") is None


def test_leaderboard_is_sorted_by_total(db):
    for total in (40, 38, 39):
        db.save_verdict(db.create_debate("x", "lawyer"), {**GOOD_VERDICT, "total": total})
    assert [d["total"] for d in db.leaderboard()][:3] == [40, 39, 38]


def test_the_nul_character_does_not_break_saving(db):
    debate = db.get_debate(db.create_debate("a\x00b", "parent"))
    assert debate["decision"].replace("\x00", "") == "ab"
