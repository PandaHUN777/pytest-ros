"""Command construction and shell safety for ROSProcessManager (issue #1)."""

import os

import pytest

from pytest_ros import process as process_module
from pytest_ros.process import ROSProcessManager


@pytest.fixture
def manager():
    manager = ROSProcessManager()
    yield manager
    manager.terminate_all()


class RecordingPopen:
    """Replaces the Popen class used by the manager and records the call instead of starting a process."""

    calls = []

    def __init__(self, args, **kwargs):
        self.args = args
        self.kwargs = kwargs
        self.pid = 999_999_999
        # Report the fake process as already reaped so cleanup sends no signals.
        self.returncode = 0
        RecordingPopen.calls.append(self)
    def poll(self):
        return self.returncode
    def wait(self, timeout=None):
        return self.returncode


@pytest.fixture
def recorded_popen(monkeypatch):
    RecordingPopen.calls = []
    monkeypatch.setattr(process_module, "ManagedProcess", RecordingPopen)
    # The recorded "process" does not exist, so cleanup has nothing to kill.
    monkeypatch.setattr(process_module.psutil, "process_iter", lambda attrs: iter(()))
    return RecordingPopen.calls


# Current behavior that must keep working.

def test_launch_passes_simple_arguments(manager, fake_ros2):
    manager.launch("my_pkg", "demo.launch.py", ["use_sim_time:=true", "rate:=10"])
    assert fake_ros2.calls() == [["launch", "my_pkg", "demo.launch.py", "use_sim_time:=true", "rate:=10"]]


def test_launch_without_arguments(manager, fake_ros2):
    manager.launch("my_pkg", "demo.launch.py")
    assert fake_ros2.calls() == [["launch", "my_pkg", "demo.launch.py"]]


def test_runner_tags_environment_and_tracks_process(manager, recorded_popen):
    proc = manager.launch("my_pkg", "demo.launch.py")
    (call,) = recorded_popen
    assert call.kwargs["env"][manager.tag] == manager.session_id
    assert manager.tag == "ROS_SESSION_ID"
    assert proc in manager.processes


def test_runner_starts_a_new_process_group(manager, recorded_popen):
    manager.run("my_pkg", "node")
    (call,) = recorded_popen
    assert call.kwargs.get("preexec_fn") is os.setsid or call.kwargs.get("start_new_session") is True


def test_each_manager_has_its_own_session_id():
    assert ROSProcessManager().session_id != ROSProcessManager().session_id


# Regression tests for issue #1.

def test_run_passes_package_executable_and_arguments(manager, fake_ros2):
    manager.run("my_pkg", "my_node", ["--ros-args", "-p", "rate:=10"])
    assert fake_ros2.calls() == [["run", "my_pkg", "my_node", "--ros-args", "-p", "rate:=10"]]


def test_launch_keeps_argument_with_spaces_as_one_argument(manager, fake_ros2):
    manager.launch("my_pkg", "demo.launch.py", ["greeting:=hello world"])
    assert fake_ros2.calls() == [["launch", "my_pkg", "demo.launch.py", "greeting:=hello world"]]


@pytest.mark.parametrize("payload", [
    "x:=1; echo injected > {marker}",
    "x:=$(echo injected > {marker})",
    "x:=1 | tee {marker}",
    "x:=1 > {marker}",
])
def test_launch_passes_shell_metacharacters_literally(manager, fake_ros2, tmp_path, payload):
    marker = tmp_path / "injected"
    argument = payload.format(marker=marker)
    manager.launch("my_pkg", "demo.launch.py", [argument])
    calls = fake_ros2.calls()
    assert not marker.exists(), "the shell interpreted the argument"
    assert calls == [["launch", "my_pkg", "demo.launch.py", argument]]


def test_launch_calls_popen_with_argument_list_and_no_shell(manager, recorded_popen):
    manager.launch("my_pkg", "demo.launch.py", ["a:=1", "b:=two words"])
    (call,) = recorded_popen
    assert call.args == ["ros2", "launch", "my_pkg", "demo.launch.py", "a:=1", "b:=two words"]
    assert not call.kwargs.get("shell")


def test_run_calls_popen_without_shell(manager, recorded_popen):
    manager.run("my_pkg", "my_node", ["--ros-args", "-r", "__ns:=/robot"])
    (call,) = recorded_popen
    assert call.args == ["ros2", "run", "my_pkg", "my_node", "--ros-args", "-r", "__ns:=/robot"]
    assert not call.kwargs.get("shell")
