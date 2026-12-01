# pytest-ros test suite

## Layout

- `unit/`: runs without ROS. Uses the in-memory rclpy fakes in `support/fake_ros.py` and a fake `ros2` executable (`support/fake_ros2.py`) placed first on `PATH`. The process tests use real POSIX process groups and signals, so they need Linux.
- `integration/`: needs a sourced ROS 2 environment (Jazzy or newer) with `std_msgs`, `std_srvs`, `sensor_msgs`, and `launch_testing`, all included in `ros-<distro>-ros-base`. These tests carry the `ros` marker and are skipped when `rclpy` cannot be imported.
- `support/`: shared fakes, not tests.

## Running

Without ROS:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e . pytest-cov "coverage>=7.10"
pytest --cov
```

With ROS, from a shell where ROS is sourced:

```bash
source /opt/ros/<distro>/setup.bash
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
pip install -e . pytest-cov "coverage>=7.10"
pytest --cov            # everything
pytest -m ros           # integration tests only
pytest -m "not ros"     # unit tests only
```

The suite disables the installed plugin with `-p no:pytest_ros` (set in `pyproject.toml`), because its autouse `ros_context` fixture breaks every test when `rclpy` is missing (issue #6). `tests/conftest.py` registers the plugin again when `rclpy` is available.

## Known defects

Tests marked `xfail` reproduce open issues. Each reason names the issue. `xfail_strict` is enabled, so a test that starts passing after a fix fails as `XPASS(strict)`, and its marker must then be removed. To see how each one currently fails, run `pytest --runxfail`.

| Issue | Area | Tests |
| --- | --- | --- |
| #1 | Commands run through a shell | `unit/test_process_args.py`, `integration/test_ros_process.py` |
| #2 | Cleanup sends `SIGKILL` at once and never reaps | `unit/test_process_cleanup.py` |
| #3 | `wait_for_status()` timeout handling | `unit/test_monitor_timeout.py` |
| #4 | Status definitions are not validated | `unit/test_monitor_status.py` |
| #5 | Executor busy-spins | `unit/test_monitor_timeout.py` |
| #6 | Plugin assumes `rclpy`, owns every context | `unit/test_plugin.py` |
| #8 | Image decoder ignores `step` and `is_bigendian` | `unit/test_video_decode.py` |
| #9 | Recorder resource ownership | `unit/test_video_recorder.py` |
| none yet | `video_recorder` cannot be imported without ROS | `unit/test_plugin.py` |

## Coverage

Coverage settings live in `pyproject.toml`. Branch coverage is enabled, and the pytest subprocesses started by `unit/test_plugin.py` are measured too.

Initial baseline (statements and branches combined):

| Environment | Result | `__init__` | `monitor` | `plugin` | `process` | `video_recorder` | Total |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Python 3.12, no ROS | 85 passed, 3 skipped, 32 xfailed | 100% | 92% | 96% | 97% | 100% | 95% |
| ROS 2 Jazzy (`ros:jazzy-ros-base`) | 91 passed, 33 xfailed | 100% | 94% | 96% | 97% | 100% | 96% |

These numbers include lines run only by xfail tests. Treat them as a floor for future changes, not as proof that the covered code is correct.
