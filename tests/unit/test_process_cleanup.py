"""Process termination and reaping for ROSProcessManager (issue #2).

Processes are started through ``launch()`` with the fake ``ros2`` from
``tests/support/fake_ros2.py``, so these tests exercise real process groups
and signals without ROS. They need a POSIX system.
"""

import pytest
import psutil

from pytest_ros.process import ROSProcessManager
from support.fake_ros import wait_until

ISSUE_2 = "#2: cleanup sends SIGKILL at once and never reaps; https://github.com/seantfish/pytest-ros/issues/2"

# Upper bound for stop_process() to finish, including any grace period a fix adds.
CLEANUP_DEADLINE = 15.0


def is_gone(pid):
    """True if ``pid`` is no longer running (exited, or a zombie awaiting reaping)."""
    try:
        return psutil.Process(pid).status() == psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return True


@pytest.fixture
def manager():
    manager = ROSProcessManager()
    yield manager
    manager.terminate_all()


def start(manager, fake_ros2, reap_leftovers, mode):
    fake_ros2.mode(mode)
    proc = manager.launch("fake_pkg", "fake.launch.py")
    info = fake_ros2.wait_ready()
    reap_leftovers.extend(pid for pid in (proc.pid, info["pid"], info["child"]) if pid)
    return proc, info


# Current behavior that must keep working.

def test_stop_process_kills_the_whole_process_group(manager, fake_ros2, reap_leftovers):
    proc, info = start(manager, fake_ros2, reap_leftovers, "spawn-child")
    manager.stop_process(proc)
    assert wait_until(lambda: is_gone(info["pid"]))
    assert wait_until(lambda: is_gone(info["child"]))


def test_stop_process_stops_tracking_the_process(manager, fake_ros2, reap_leftovers):
    proc, _ = start(manager, fake_ros2, reap_leftovers, "sleep")
    manager.stop_process(proc)
    assert proc not in manager.processes


def test_stop_process_twice_is_safe(manager, fake_ros2, reap_leftovers):
    proc, _ = start(manager, fake_ros2, reap_leftovers, "sleep")
    manager.stop_process(proc)
    manager.stop_process(proc)


def test_stop_process_after_process_exited_and_was_reaped(manager, fake_ros2):
    fake_ros2.mode("exit")
    proc = manager.launch("fake_pkg", "fake.launch.py")
    proc.wait(timeout=10)
    manager.stop_process(proc)
    assert proc not in manager.processes


def test_terminate_all_kills_children_that_left_the_group(manager, fake_ros2, reap_leftovers):
    # The escaped child runs in its own session, so killpg() cannot reach it.
    # terminate_all() finds it through the ROS_SESSION_ID environment tag.
    _, info = start(manager, fake_ros2, reap_leftovers, "escape")
    manager.terminate_all()
    assert wait_until(lambda: is_gone(info["pid"]))
    assert wait_until(lambda: is_gone(info["child"]))


def test_terminate_all_ignores_other_sessions(manager, fake_ros2, reap_leftovers):
    other = ROSProcessManager()
    _, info = start(other, fake_ros2, reap_leftovers, "sleep")
    manager.terminate_all()
    assert not is_gone(info["pid"])
    other.terminate_all()
    assert wait_until(lambda: is_gone(info["pid"]))


def test_terminate_all_twice_is_safe(manager, fake_ros2, reap_leftovers):
    start(manager, fake_ros2, reap_leftovers, "sleep")
    manager.terminate_all()
    manager.terminate_all()


# Open defects from issue #2.

@pytest.mark.xfail(reason=ISSUE_2, strict=True)
def test_stop_process_sends_sigterm_first(manager, fake_ros2, reap_leftovers):
    proc, info = start(manager, fake_ros2, reap_leftovers, "trap-term")
    manager.stop_process(proc)
    assert wait_until(lambda: is_gone(info["pid"]), timeout=CLEANUP_DEADLINE)
    assert fake_ros2.signal_events() == ["term"]


@pytest.mark.xfail(reason=ISSUE_2, strict=True)
def test_stop_process_escalates_when_sigterm_is_ignored(manager, fake_ros2, reap_leftovers):
    proc, info = start(manager, fake_ros2, reap_leftovers, "ignore-term")
    manager.stop_process(proc)
    assert wait_until(lambda: is_gone(info["pid"]), timeout=CLEANUP_DEADLINE)
    assert "term" in fake_ros2.signal_events()


@pytest.mark.xfail(reason=ISSUE_2, strict=True)
def test_stop_process_reaps_the_direct_child(manager, fake_ros2, reap_leftovers):
    proc, _ = start(manager, fake_ros2, reap_leftovers, "sleep")
    manager.stop_process(proc)
    # returncode is only set once the child has been waited for.
    assert proc.returncode is not None


@pytest.mark.xfail(reason=ISSUE_2, strict=True)
def test_terminate_all_reaps_and_forgets_processes(manager, fake_ros2, reap_leftovers):
    proc, _ = start(manager, fake_ros2, reap_leftovers, "sleep")
    manager.terminate_all()
    assert proc.returncode is not None
    assert manager.processes == []
