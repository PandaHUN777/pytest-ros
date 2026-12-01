"""EpisodeMonitor waiting, timeout, completion, and executor behavior (issues #3, #5)."""

import threading
import time

import pytest

from pytest_ros.monitor import EpisodeMonitor
from support.fake_ros import wait_until

SPIN_TIMEOUT = EpisodeMonitor.SPIN_TIMEOUT_SEC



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


# Executor waiting (issue #5).

def test_executor_does_not_spin_with_zero_timeout(make_monitor, fake_rclpy):
    make_monitor()
    executor = fake_rclpy.executors[-1]
    assert wait_until(lambda: executor.spin_count >= 3)
    assert all(t is not None and t > 0 for t in executor.spin_timeouts), executor.spin_timeouts
    assert max(executor.spin_timeouts) <= SPIN_TIMEOUT


def test_idle_executor_spin_rate_is_bounded(make_monitor, fake_rclpy):
    # The fake spin returns after max(timeout, 1 ms), so a zero-timeout loop
    # would spin hundreds of times here.
    make_monitor()
    executor = fake_rclpy.executors[-1]
    before = executor.spin_count
    time.sleep(0.5)
    spins = executor.spin_count - before
    assert spins <= 0.5 / SPIN_TIMEOUT + 3, spins


def test_shutdown_joins_even_if_executor_does_not_wake_the_thread(make_monitor, fake_rclpy, monkeypatch):
    monitor = make_monitor()
    executor = fake_rclpy.executors[-1]
    # Make shutdown() leave a spin in progress running to its full timeout.
    monkeypatch.setattr(executor, "shutdown", lambda timeout_sec=None: True)
    started = time.monotonic()
    monitor.shutdown()
    assert not monitor._spin_thread.is_alive()
    assert time.monotonic() - started < SPIN_TIMEOUT + 0.5


def test_episode_timeout_fires_within_documented_tolerance(make_monitor):
    timeout = 0.3
    monitor = make_monitor()
    monitor.set_timeout(timeout)
    started = time.monotonic()
    assert wait_until(lambda: monitor.get_condition("episode_timeout"), timeout=5.0, interval=0.002)
    elapsed = time.monotonic() - started
    # Allow extra time for thread scheduling on a loaded runner.
    assert timeout <= elapsed < timeout + SPIN_TIMEOUT + 0.2, elapsed


# Timeout handling in wait_for_status() (issue #3).

def test_wait_without_timeout_does_not_raise(monitor):
    # The ros_monitor fixture creates monitors with timeout=None.
    set_later(monitor, "goal", True, 0.2)
    assert monitor.wait_for_status("success", poll_interval=0.02) is True


def test_wait_timeout_keeps_timeout_status_valid(monitor, fake_rclpy):
    # A slow callback holds the executor thread, so wait_for_status() reaches
    # its own timeout branch before the executor notices the episode timeout.
    fake_rclpy.executors[-1].spin_delay = 2.0
    time.sleep(0.05)
    monitor.set_timeout(0.2)
    assert monitor.wait_for_status("success", poll_interval=0.02) is False
    assert isinstance(monitor._statuses["timeout"], dict)
    assert monitor.get_status("timeout") is True
    assert monitor.get_condition("episode_timeout") is True




def test_wait_with_timeout_cleared_does_not_time_out(make_monitor):
    monitor = make_monitor(timeout=0.1)
    monitor.register_condition("goal")
    monitor.register_status("success", ["goal"])
    monitor.set_timeout(None)
    set_later(monitor, "goal", True, 0.3)
    assert monitor.wait_for_status("success", poll_interval=0.02) is True
    assert monitor.get_status("timeout") is False


def test_wait_timeout_is_measured_on_the_episode_clock(monitor):
    # The deadline comes from set_timeout(), not from the start of the wait.
    monitor.set_timeout(0.4)
    time.sleep(0.3)
    started = time.monotonic()
    assert monitor.wait_for_status("success", poll_interval=0.02) is False
    assert time.monotonic() - started < 0.3


def test_status_evaluation_works_after_timeout(monitor):
    monitor.set_timeout(0.1)
    assert monitor.wait_for_status("success", poll_interval=0.02) is False
    assert monitor.get_status("timeout") is True
    assert monitor.get_status("success") is False
    # A second wait returns at once instead of raising.
    assert monitor.wait_for_status("timeout") is True
    assert monitor.wait_for_status("success") is False
    # Conditions still update and statuses still resolve.
    monitor._update_condition("goal", True)
    assert monitor.get_status("success") is True


@pytest.mark.parametrize("new_timeout", [10.0, None])
def test_set_timeout_clears_an_expired_timeout(monitor, new_timeout):
    monitor.set_timeout(0.1)
    assert monitor.wait_for_status("success", poll_interval=0.02) is False
    assert monitor.get_status("complete") is True

    monitor.set_timeout(new_timeout)
    # Give the executor thread several spins to re-fire if it still would.
    time.sleep(3 * SPIN_TIMEOUT)
    assert monitor.get_condition("episode_timeout") is None
    assert monitor.get_status("timeout") is False
    assert monitor.get_status("complete") is False
    set_later(monitor, "goal", True, 0.1)
    assert monitor.wait_for_status("success", poll_interval=0.02) is True


def test_timeout_fires_again_after_being_reset(monitor):
    monitor.set_timeout(0.1)
    assert monitor.wait_for_status("success", poll_interval=0.02) is False
    monitor.set_timeout(0.2)
    assert monitor.get_status("timeout") is False
    assert monitor.wait_for_status("success", poll_interval=0.02) is False
    assert monitor.get_status("timeout") is True


def test_executor_wait_stays_positive_across_timeout_expiry(make_monitor, fake_rclpy):
    # The remaining time is read once per spin, so the wait passed to
    # spin_once() cannot go negative when the deadline passes mid-check.
    monitor = make_monitor()
    executor = fake_rclpy.executors[-1]
    monitor.set_timeout(0.15)
    assert wait_until(lambda: monitor.get_condition("episode_timeout"), timeout=5.0)
    before = executor.spin_count
    assert wait_until(lambda: executor.spin_count >= before + 3)
    assert all(t is not None and 0 < t <= SPIN_TIMEOUT for t in executor.spin_timeouts), executor.spin_timeouts
