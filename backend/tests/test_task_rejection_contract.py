from pydantic import ValidationError
import pytest

from app.tasks import StatusChange


def test_reject_is_a_supported_review_action():
    payload = StatusChange(action="reject", reason="Insufficient supporting details")
    assert payload.action == "reject"
    assert payload.reason == "Insufficient supporting details"


def test_reject_reason_is_optional_at_schema_level_but_required_by_transition_handler():
    # The API model permits omission so the endpoint can return its consistent
    # domain-specific 422 response rather than a generic request validation error.
    payload = StatusChange(action="reject")
    assert payload.reason is None


def test_unknown_task_action_is_rejected():
    with pytest.raises(ValidationError):
        StatusChange(action="delete")
