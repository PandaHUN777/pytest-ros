"""EpisodeMonitor condition and status evaluation, without ROS (issue #4).

Conditions are set through the private ``_update_condition()`` because the
monitor has no public setter yet (issue #4).
"""

import pytest

ISSUE_4 = "#4: status definitions are not validated; https://github.com/seantfish/pytest-ros/issues/4"


@pytest.fixture
def monitor(make_monitor):
    return make_monitor()


def test_builtin_statuses_start_false(monitor):
    assert monitor.get_condition("episode_timeout") is None
    assert monitor.get_status("timeout") is False
    assert monitor.get_status("complete") is False


def test_new_condition_is_pending(monitor):
    monitor.register_condition("ready")
    assert monitor.get_condition("ready") is None


def test_unknown_condition_value_is_none(monitor):
    assert monitor.get_condition("never_registered") is None


@pytest.mark.parametrize("values, expected", [
    ((True, True), True),
    ((True, False), False),
    ((True, None), False),
    ((None, None), False),
])
def test_all_trigger(monitor, values, expected):
    for name, value in zip("ab", values):
        monitor.register_condition(name)
        monitor._update_condition(name, value)
    monitor.register_status("both", ["a", "b"], trigger="ALL")
    assert monitor.get_status("both") is expected


@pytest.mark.parametrize("values, expected", [
    ((False, True), True),
    ((False, False), False),
    ((None, False), False),
    ((None, None), False),
])
def test_any_trigger(monitor, values, expected):
    for name, value in zip("ab", values):
        monitor.register_condition(name)
        monitor._update_condition(name, value)
    monitor.register_status("either", ["a", "b"], trigger="ANY")
    assert monitor.get_status("either") is expected


def test_default_trigger_is_all(monitor):
    for name in "ab":
        monitor.register_condition(name)
    monitor._update_condition("a", True)
    monitor.register_status("both", ["a", "b"])
    assert monitor.get_status("both") is False
    monitor._update_condition("b", True)
    assert monitor.get_status("both") is True


def test_status_follows_condition_changes(monitor):
    monitor.register_condition("a")
    monitor.register_status("s", ["a"])
    monitor._update_condition("a", True)
    assert monitor.get_status("s") is True
    monitor._update_condition("a", False)
    assert monitor.get_status("s") is False


def test_status_without_conditions_is_false(monitor):
    monitor.register_status("empty", [])
    assert monitor.get_status("empty") is False


def test_unregistered_status_is_false(monitor):
    assert monitor.get_status("missing") is False


def test_nested_statuses(monitor):
    for name in ("a", "b", "c"):
        monitor.register_condition(name)
    monitor.register_status("inner", ["a", "b"], trigger="ALL")
    monitor.register_status("outer", ["inner", "c"], trigger="ANY")
    monitor.register_status("top", ["outer"], trigger="ALL")

    assert monitor.get_status("top") is False
    monitor._update_condition("a", True)
    monitor._update_condition("b", True)
    assert monitor.get_status("inner") is True
    assert monitor.get_status("top") is True
    monitor._update_condition("b", False)
    assert monitor.get_status("top") is False
    monitor._update_condition("c", True)
    assert monitor.get_status("top") is True


def test_duplicate_status_registration_keeps_the_first(monitor):
    monitor.register_condition("a")
    monitor.register_condition("b")
    monitor._update_condition("a", True)
    monitor.register_status("s", ["a"])
    monitor.register_status("s", ["b"])
    assert monitor.get_status("s") is True


def test_add_condition_to_status(monitor):
    monitor.register_condition("a")
    monitor.register_condition("b")
    monitor._update_condition("a", True)
    monitor.register_status("s", ["a"])
    monitor.add_condition_to_status("s", "b")
    assert monitor.get_status("s") is False
    monitor._update_condition("b", True)
    assert monitor.get_status("s") is True


def test_add_condition_to_unknown_status_does_not_create_it(monitor):
    monitor.register_condition("a")
    monitor.add_condition_to_status("missing", "a")
    assert "missing" not in monitor._statuses


def test_complete_follows_added_conditions(monitor):
    monitor.register_condition("done")
    monitor.add_condition_to_status("complete", "done")
    assert monitor.get_status("complete") is False
    monitor._update_condition("done", True)
    assert monitor.get_status("complete") is True


def test_complete_follows_timeout(monitor):
    monitor._update_condition("episode_timeout", True)
    assert monitor.get_status("timeout") is True
    assert monitor.get_status("complete") is True


# Open defects from issue #4.

@pytest.mark.xfail(reason=ISSUE_4, strict=True)
def test_invalid_trigger_is_rejected(monitor):
    monitor.register_condition("a")
    with pytest.raises(ValueError):
        monitor.register_status("s", ["a"], trigger="SOME")


@pytest.mark.xfail(reason=ISSUE_4, strict=True)
def test_unknown_condition_is_rejected_at_registration(monitor):
    with pytest.raises((ValueError, KeyError)):
        monitor.register_status("s", ["never_registered"])


@pytest.mark.xfail(reason=ISSUE_4, strict=True)
def test_cyclic_statuses_are_rejected(monitor):
    monitor.register_status("a", ["b"])
    with pytest.raises(ValueError):
        monitor.register_status("b", ["a"])
        monitor.get_status("a")


@pytest.mark.xfail(reason=ISSUE_4, strict=True)
def test_self_referencing_status_is_rejected(monitor):
    with pytest.raises(ValueError):
        monitor.register_status("loop", ["loop"])
        monitor.get_status("loop")
