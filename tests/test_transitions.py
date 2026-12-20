import pytest

from src.workflow import allows_transition


@pytest.mark.parametrize("before,after,allowed", [
    ("pending", "assigned", True),
    ("pending", "received", False),
    ("assigned", "cancelled", True),
    ("picked_up", "cancelled", False),
    ("delivered", "received", True),
    ("received", "assigned", False),
])
def test_transport_rules(before, after, allowed):
    assert allows_transition(before, after) is allowed
