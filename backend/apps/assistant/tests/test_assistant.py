"""Help assistant: built-in answers, links, permissions, no AI."""

import pytest

from apps.assistant import matcher
from apps.assistant.topics import TOPICS
from apps.households.services import add_member
from conftest import login, make_user

db = pytest.mark.django_db


def everyone(_code):
    return True


@pytest.mark.parametrize(
    "question, topic",
    [
        ("How do I add an expense?", "add-expense"),
        ("bijli bill kaise pay kare", "bills"),
        ("invite my wife", "invite"),
        ("download report in excel", "reports"),
        ("home loan emi", "loans"),
        ("who changed my entry", "edit-entry"),
        ("edit expense", "edit-entry"),
        ("papa ko paise bheje", "support"),
        ("forgot my password", "password"),
        ("upgrade to premium", "plans"),
    ],
)
def test_common_questions_find_the_right_topic(question, topic):
    assert matcher.answer(question, everyone)["topic"]["id"] == topic


def test_unknown_question_offers_topics():
    a = matcher.answer("hello there", everyone)
    assert a["topic"] is None and len(a["related"]) >= 4
    assert matcher.answer("   ", everyone)["topic"] is None


def test_topics_are_well_formed():
    ids = [t["id"] for t in TOPICS]
    assert len(ids) == len(set(ids))
    for t in TOPICS:
        assert t["answer"].count("**") % 2 == 0, t["id"]
        assert t["link"] == "" or t["link"].startswith("/"), t["id"]


@db
def test_api_answers_and_hides_pages_you_cannot_open(api, alice, alice_household):
    h = alice_household
    url = f"/api/v1/households/{h.id}/assistant"
    login(api, alice)
    assert len(api.get(url).data["suggestions"]) >= 4
    r = api.post(url, {"question": "how to pay EMI on home loan"}, format="json")
    assert r.status_code == 200 and r.data["topic"]["link"] == "/loans"
    assert api.post(url, {"question": ""}, format="json").status_code == 400

    viewer = make_user("viewer@example.com")
    add_member(household=h, user=viewer, role_code="viewer")
    login(api, viewer)
    r = api.post(url, {"question": "how do I add an expense"}, format="json")
    allowed = {t["id"] for t in r.data["related"]} | (
        {r.data["topic"]["id"]} if r.data["topic"] else set()
    )
    assert "add-expense" not in allowed  # viewers cannot add expenses

    stranger = make_user("stranger@example.com")
    login(api, stranger)
    assert api.get(url).status_code in (403, 404)
