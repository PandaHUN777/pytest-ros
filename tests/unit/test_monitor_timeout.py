"""EpisodeMonitor waiting, timeout, completion, and executor behavior (issues #3, #5)."""

import threading
import time

import pytest

from support.fake_ros import wait_until

ISSUE_3 = "#3: wait_for_status() timeout handling; https://github.com/seantfish/pytest-ros/issues/3"
ISSUE_5 = "#5: executor busy-spins with timeout_sec=0.0; https://github.com/seantfish/pytest-ros/issues/5"


def set_later(monitor, condition, value, delay):
    timer = threading.Timer(delay, monitor._update_condition, args=(condition, value))
    timer.daemon = True
    timer.start()
    return timer


@pytest.fixture
def monitor(make_monitor):
    monitor = make_monitor()
    monitor.register_condition("goal")
    monitor.register_status("success", ["goal"])
    return monitor


def test_wait_returns_true_when_status_becomes_true(monitor):
    monitor.set_timeout(10.0)
    set_later(monitor, "goal", True, 0.2)
    started = time.monotonic()
    assert monitor.wait_for_status("success", poll_interval=0.02) is True
    assert time.monotonic() - started < 5.0


def test_wait_returns_true_at_once_if_status_already_true(monitor):
    monitor._update_condition("goal", True)
    assert monitor.wait_for_status("success") is True


def test_wait_returns_false_after_configured_timeout(monitor):
    monitor.set_timeout(0.3)
    started = time.monotonic()
    assert monitor.wait_for_status("success", poll_interval=0.02) is False
    elapsed = time.monotonic() - started
    assert 0.25 <= elapsed < 3.0
    assert monitor.get_condition("episode_timeout") is True
    assert monitor.get_status("timeout") is True
    assert monitor.get_status("complete") is True


def test_wait_returns_false_when_complete_triggers_first(monitor):
    monitor.register_condition("failed")
    monitor.add_condition_to_status("complete", "failed")
    monitor.set_timeout(10.0)
    set_later(monitor, "failed", True, 0.2)
    started = time.monotonic()
    assert monitor.wait_for_status("success", poll_interval=0.02) is False
    assert time.monotonic() - started < 5.0
    assert monitor.get_status("timeout") is False


def test_wait_returns_true_when_success_also_completes(monitor):
    monitor.add_condition_to_status("complete", "success")
    monitor.set_timeout(10.0)
    set_later(monitor, "goal", True, 0.1)
    assert monitor.wait_for_status("success", poll_interval=0.02) is True


def test_constructor_timeout_triggers_episode_timeout(make_monitor):
    monitor = make_monitor(timeout=0.2)
    assert wait_until(lambda: monitor.get_status("timeout"), timeout=5.0)


def test_set_timeout_restarts_the_episode_clock(make_monitor):
    # The first sleep stays well under the original timeout so a slow runner
    # cannot trip it; the total sleep exceeds it, so a clock that was not
    # restarted would report a timeout.
    monitor = make_monitor(timeout=1.0)
    time.sleep(0.2)
    monitor.set_timeout(10.0)
    time.sleep(1.0)
    assert monitor.get_status("timeout") is False


def test_shutdown_stops_thread_and_destroys_node(make_monitor, fake_rclpy):
    monitor = make_monitor()
    monitor.shutdown()
    assert not monitor._spin_thread.is_alive()
    assert monitor.node.destroyed
    assert fake_rclpy.executors[-1].is_shutdown


def test_executor_processes_the_monitor_node(make_monitor, fake_rclpy):
    monitor = make_monitor()
    executor = fake_rclpy.executors[-1]
    assert executor.nodes == [monitor.node]
    assert wait_until(lambda: executor.spin_count > 0)


# Open defects from issues #3 and #5.

@pytest.mark.xfail(reason=ISSUE_3, raises=TypeError, strict=True)
def test_wait_without_timeout_does_not_raise(monitor):
    # The ros_monitor fixture creates monitors with timeout=None.
    set_later(monitor, "goal", True, 0.2)
    assert monitor.wait_for_status("success", poll_interval=0.02) is True


@pytest.mark.xfail(reason=ISSUE_3, strict=True)
def test_wait_timeout_keeps_timeout_status_valid(monitor, fake_rclpy):
    # A slow callback holds the executor thread, so wait_for_status() reaches
    # its own timeout branch before the executor notices the episode timeout.
    # That branch replaces the "timeout" status definition with True.
    fake_rclpy.executors[-1].spin_delay = 2.0
    time.sleep(0.05)
    monitor.set_timeout(0.2)
    assert monitor.wait_for_status("success", poll_interval=0.02) is False
    assert isinstance(monitor._statuses["timeout"], dict)
    assert monitor.get_status("timeout") is True
    assert monitor.get_condition("episode_timeout") is True


@pytest.mark.xfail(reason=ISSUE_5, strict=True)
def test_executor_does_not_spin_with_zero_timeout(make_monitor, fake_rclpy):
    make_monitor()
    executor = fake_rclpy.executors[-1]
    assert wait_until(lambda: executor.spin_count >= 3)
    assert all(t is not None and t > 0 for t in executor.spin_timeouts), executor.spin_timeouts
