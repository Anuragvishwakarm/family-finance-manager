import pytest
from django.db import DatabaseError, connection, transaction

from apps.audit.models import AuditLog
from apps.core.tenancy import household_context
from apps.households.services import add_member
from conftest import PASSWORD, login

pytestmark = pytest.mark.django_db


def test_actions_are_logged_and_listed_newest_first(api, alice, bob, alice_household):
    member = add_member(household=alice_household, user=bob, role_code="member")
    login(api, alice)
    api.patch(f"/api/v1/households/{alice_household.id}", {"name": "Sharma Parivar"})
    api.delete(f"/api/v1/households/{alice_household.id}/members/{member.id}")
    response = api.get(f"/api/v1/households/{alice_household.id}/audit-logs")
    assert response.status_code == 200
    actions = [row["action"] for row in response.data["results"]]
    assert actions[:3] == ["member.removed", "household.updated", "household.created"]
    first = response.data["results"][1]
    assert first["actor_name"] == "Alice Sharma"
    assert first["changes"] == {"name": ["Sharma Family", "Sharma Parivar"]}


def test_audit_log_is_append_only_for_the_app(alice_household):
    with household_context(alice_household.id):
        assert AuditLog.objects.count() >= 1
        for sql in ("UPDATE audit_logs SET action = 'x'", "DELETE FROM audit_logs"):
            with pytest.raises(DatabaseError, match="permission denied"):
                with transaction.atomic(), connection.cursor() as cursor:
                    cursor.execute(sql)


def test_audit_log_of_other_household_is_invisible(api, alice, alice_household, bob_household):
    with household_context(alice_household.id):
        ids = set(AuditLog.objects.values_list("household_id", flat=True))
    assert ids == {alice_household.id}
    login(api, alice)
    assert api.get(f"/api/v1/households/{bob_household.id}/audit-logs").status_code == 404


def test_failed_login_is_recorded(api, alice, monkeypatch):
    """Login rows have no household, so the app cannot read them back; we
    watch the writes instead (a failing INSERT would raise here)."""
    from apps.audit import services

    seen = []
    real = services.record
    monkeypatch.setattr(
        services, "record", lambda action, **kw: (seen.append(action), real(action, **kw))
    )
    api.post("/api/v1/auth/login", {"email": "alice@example.com", "password": "nope-nope-1"})
    api.post("/api/v1/auth/login", {"email": "alice@example.com", "password": PASSWORD})
    assert seen == ["user.login_failed", "user.login"]
