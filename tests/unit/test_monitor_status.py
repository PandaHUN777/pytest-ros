"""EpisodeMonitor condition and status evaluation, without ROS."""
import threading
import pytest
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
        monitor.set_condition(name, value)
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
        monitor.set_condition(name, value)
    monitor.register_status("either", ["a", "b"], trigger="ANY")
    assert monitor.get_status("either") is expected


def test_default_trigger_is_all(monitor):
    for name in "ab":
        monitor.register_condition(name)
    monitor.set_condition("a", True)
    monitor.register_status("both", ["a", "b"])
    assert monitor.get_status("both") is False
    monitor.set_condition("b", True)
    assert monitor.get_status("both") is True


def test_status_follows_condition_changes(monitor):
    monitor.register_condition("a")
    monitor.register_status("s", ["a"])
    monitor.set_condition("a", True)
    assert monitor.get_status("s") is True
    monitor.set_condition("a", False)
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
    monitor.set_condition("a", True)
    monitor.set_condition("b", True)
    assert monitor.get_status("inner") is True
    assert monitor.get_status("top") is True
    monitor.set_condition("b", False)
    assert monitor.get_status("top") is False
    monitor.set_condition("c", True)
    assert monitor.get_status("top") is True


def test_duplicate_status_registration_keeps_the_first(monitor):
    monitor.register_condition("a")
    monitor.register_condition("b")
    monitor.set_condition("a", True)
    monitor.register_status("s", ["a"])
    monitor.register_status("s", ["b"])
    assert monitor.get_status("s") is True


def test_add_condition_to_status(monitor):
    monitor.register_condition("a")
    monitor.register_condition("b")
    monitor.set_condition("a", True)
    monitor.register_status("s", ["a"])
    monitor.add_condition_to_status("s", "b")
    assert monitor.get_status("s") is False
    monitor.set_condition("b", True)
    assert monitor.get_status("s") is True


def test_add_condition_to_unknown_status_does_not_create_it(monitor):
    monitor.register_condition("a")
    with pytest.raises(ValueError, match="missing"):
        monitor.add_condition_to_status("missing", "a")
    assert "missing" not in monitor._statuses


def test_complete_follows_added_conditions(monitor):
    monitor.register_condition("done")
    monitor.add_condition_to_status("complete", "done")
    assert monitor.get_status("complete") is False
    monitor.set_condition("done", True)
    assert monitor.get_status("complete") is True


def test_complete_follows_timeout(monitor):
    monitor.set_condition("episode_timeout", True)
    assert monitor.get_status("timeout") is True
    assert monitor.get_status("complete") is True


# Validation.
@pytest.mark.parametrize("trigger", ["SOME", "any", "", None, "NONE"])
def test_invalid_trigger_is_rejected(monitor, trigger):
    monitor.register_condition("a")
    with pytest.raises(ValueError, match="trigger"):
        monitor.register_status("s", ["a"], trigger=trigger)
    assert "s" not in monitor._statuses
def test_unknown_condition_is_rejected_at_registration(monitor):
    with pytest.raises(ValueError, match="never_registered"):
        monitor.register_status("s", ["never_registered"])
    assert "s" not in monitor._statuses
def test_unknown_condition_cannot_be_added_to_status(monitor):
    with pytest.raises(ValueError, match="never_registered"):
        monitor.add_condition_to_status("complete", "never_registered")
    assert monitor.get_status("complete") is False
def test_cyclic_statuses_are_rejected(monitor):
    monitor.register_condition("c")
    monitor.register_status("a", ["c"])
    monitor.register_status("b", ["a"])
    with pytest.raises(ValueError, match="cycle"):
        monitor.add_condition_to_status("a", "b")
    assert monitor.get_status("b") is False
def test_longer_cycle_is_rejected(monitor):
    monitor.register_condition("c")
    monitor.register_status("a", ["c"])
    monitor.register_status("b", ["a"])
    monitor.register_status("top", ["b"])
    with pytest.raises(ValueError, match="cycle"):
        monitor.add_condition_to_status("a", "top")
def test_forward_reference_is_rejected(monitor):
    with pytest.raises(ValueError):
        monitor.register_status("a", ["b"])
def test_self_referencing_status_is_rejected(monitor):
    with pytest.raises(ValueError):
        monitor.register_status("loop", ["loop"])
    monitor.register_condition("c")
    monitor.register_status("s", ["c"])
    with pytest.raises(ValueError, match="cycle"):
        monitor.add_condition_to_status("s", "s")
def test_shared_nested_status_is_not_a_cycle(monitor):
    monitor.register_condition("c")
    monitor.register_status("inner", ["c"])
    monitor.register_status("left", ["inner"])
    monitor.register_status("both", ["left", "inner"])
    monitor.set_condition("c", True)
    assert monitor.get_status("both") is True
def test_status_name_cannot_shadow_condition(monitor):
    monitor.register_condition("a")
    with pytest.raises(ValueError):
        monitor.register_status("a", [])
def test_condition_name_cannot_shadow_status(monitor):
    with pytest.raises(ValueError):
        monitor.register_condition("complete")
# Manual conditions and completion.
def test_set_condition_rejects_unknown_condition(monitor):
    with pytest.raises(KeyError):
        monitor.set_condition("never_registered", True)
def test_set_condition_rejects_status(monitor):
    with pytest.raises(ValueError):
        monitor.set_condition("complete", True)
def test_set_condition_rejects_topic_condition(monitor):
    monitor.register_topic_condition("hello", "/chatter", object)
    with pytest.raises(ValueError):
        monitor.set_condition("hello", True)
@pytest.mark.parametrize("value", [1, 0, "yes"])
def test_set_condition_rejects_non_bool(monitor, value):
    monitor.register_condition("a")
    with pytest.raises(ValueError):
        monitor.set_condition("a", value)
def test_set_condition_can_reset_to_pending(monitor):
    monitor.register_condition("a")
    monitor.set_condition("a", True)
    monitor.set_condition("a", None)
    assert monitor.get_condition("a") is None
def test_mark_complete(monitor):
    assert monitor.get_status("complete") is False
    monitor.mark_complete()
    assert monitor.get_status("complete") is True
    assert monitor.get_status("timeout") is False
def test_mark_complete_ends_wait(monitor):
    monitor.register_condition("never")
    monitor.register_status("success", ["never"])
    monitor.set_timeout(10.0)
    threading.Timer(0.1, monitor.mark_complete).start()
    assert monitor.wait_for_status("success", poll_interval=0.01) is False
    assert monitor.get_status("complete") is True
    assert monitor.get_status("timeout") is False
# Concurrency.
def test_concurrent_updates_and_reads(monitor):
    names = [f"c{i}" for i in range(20)]
    for name in names:
        monitor.register_condition(name)
    monitor.register_status("all", names[:10], trigger="ALL")
    monitor.register_status("any", names[10:], trigger="ANY")
    monitor.register_status("top", ["all", "any"], trigger="ALL")
    errors = []
    stop = threading.Event()
    def guard(fn):
        def run():
            try:
                fn()
            except Exception as exc:  # pragma: no cover - reported below
                errors.append(exc)
        return run
    def writer(name):
        for i in range(300):
            monitor.set_condition(name, i % 2 == 0)
        monitor.set_condition(name, True)
    def reader():
        while not stop.is_set():
            monitor.get_status("top")
            monitor.get_condition("all")
    def registrar():
        for i in range(200):
            monitor.register_condition(f"extra{i}")
            monitor.register_status(f"extra_status{i}", [f"extra{i}"])
    readers = [threading.Thread(target=guard(reader)) for _ in range(4)]
    writers = [threading.Thread(target=guard(lambda n=n: writer(n))) for n in names]
    writers.append(threading.Thread(target=guard(registrar)))
    for t in readers + writers:
        t.start()
    for t in writers:
        t.join()
    stop.set()
    for t in readers:
        t.join()
    assert errors == []
    assert monitor.get_status("top") is True
def test_status_evaluation_holds_the_lock(monitor):
    """A status read sees a consistent snapshot while a writer waits."""
    monitor.register_condition("a")
    monitor.register_status("s", ["a"])
    acquired = threading.Event()
    with monitor._lock:
        t = threading.Thread(target=lambda: (monitor.set_condition("a", True), acquired.set()))
        t.start()
        assert not acquired.wait(0.1)
        assert monitor.get_status("s") is False
    t.join(1.0)
    assert monitor.get_status("s") is True
