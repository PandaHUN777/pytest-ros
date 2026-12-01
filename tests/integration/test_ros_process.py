"""ROSProcessManager with the real ros2 CLI.

Uses ``good_proc.py`` from the ``launch_testing`` package, which ships with
``ros-<distro>-ros-base``. It prints its arguments and loops until interrupted.
"""

import os
import shutil
import subprocess
import time

import psutil
import pytest

pytestmark = pytest.mark.ros

ISSUE_1 = "#1: run() drops its arguments under shell=True; https://github.com/seantfish/pytest-ros/issues/1"


@pytest.fixture(scope="module", autouse=True)
def require_launch_testing():
    if shutil.which("ros2") is None:
        pytest.skip("ros2 CLI not on PATH")
    found = subprocess.run(["ros2", "pkg", "prefix", "launch_testing"], capture_output=True)
    if found.returncode != 0:
        pytest.skip("launch_testing package not installed")


def group_cmdlines(pgid):
    """Command lines of every live, non-zombie process in process group ``pgid``."""
    lines = []
    for p in psutil.process_iter(["cmdline", "status"]):
        try:
            if p.info["status"] != psutil.STATUS_ZOMBIE and os.getpgid(p.pid) == pgid:
                lines.append(p.info["cmdline"] or [])
        except (ProcessLookupError, psutil.NoSuchProcess):
            continue
    return lines


def wait_for_good_proc(pgid, timeout=15.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        for cmdline in group_cmdlines(pgid):
            # `ros2 run` executes the script by absolute path. Matching on the
            # path skips shell command lines that only mention the name.
            if any(arg.endswith("/good_proc.py") for arg in cmdline):
                return cmdline
        time.sleep(0.2)
    return None


@pytest.mark.xfail(reason=ISSUE_1, strict=True)
def test_run_starts_executable_with_arguments_and_stop_ends_it(ros_process_manager):
    proc = ros_process_manager.run("launch_testing", "good_proc.py", ["--flag", "two words"])
    try:
        cmdline = wait_for_good_proc(proc.pid)
        assert cmdline, "good_proc.py did not start"
        assert cmdline[-2:] == ["--flag", "two words"]
    finally:
        ros_process_manager.stop_process(proc)
    deadline = time.monotonic() + 10
    while group_cmdlines(proc.pid) and time.monotonic() < deadline:
        time.sleep(0.1)
    assert group_cmdlines(proc.pid) == []
