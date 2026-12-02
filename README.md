# pytest-ros

[![CI](https://github.com/seantfish/pytest-ros/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/seantfish/pytest-ros/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/pytest-ros)](https://pypi.org/project/pytest-ros/)
[![Python](https://img.shields.io/python/required-version-toml?tomlFilePath=https%3A%2F%2Fraw.githubusercontent.com%2Fseantfish%2Fpytest-ros%2Fmain%2Fpyproject.toml)](https://github.com/seantfish/pytest-ros/blob/main/pyproject.toml)
[![ROS 2](https://img.shields.io/badge/ROS%202%20CI-Jazzy-22314E)](https://docs.ros.org/en/jazzy/)
[![License](https://img.shields.io/pypi/l/pytest-ros)](https://pypi.org/project/pytest-ros/)

A pytest plugin for integration testing of ROS 2 systems.

## Compatibility

- **Python:** 3.11 or newer, and it must be the interpreter your ROS 2 `rclpy` was built for.
- **ROS:** ROS 2 distributions with Python 3.11+ `rclpy`, such as Jazzy (Python 3.12). CI tests Jazzy. Humble (Python 3.10) is no longer supported.
- **OS:** Linux. Process management uses POSIX process groups (`os.setsid`, `os.killpg`), so Windows is not supported.

## Dependencies

Provided by your ROS 2 installation, not by PyPI:

- `rclpy`: used by the fixtures and the monitor.
- `sensor_msgs`: used by `VideoRecorder`.
- Any message, service, or launch packages your tests use.

These are not listed in the package metadata, because `pip` cannot install them. Install them with your ROS distribution (for example `sudo apt install ros-<distro>-ros-base`). Source ROS before running tests that request `ros_context` or `ros_monitor`. Without a sourced ROS environment the plugin still loads and tests that do not use ROS fixtures run normally. Tests that request `ros_context` or `ros_monitor` are skipped with a message saying `rclpy` is not importable.

Development extra: `pip install pytest-ros[dev]` adds `hatch`, `black`, and `pytest-cov`.

## Installation

Source ROS, plus your workspace overlay if tests use your own packages:

```bash
source /opt/ros/<distro>/setup.bash
source /path/to/ros_ws/install/setup.bash   # optional overlay
```

Then install into the ROS Python, as is common for ROS packages from PyPI:

```bash
pip install --break-system-packages pytest-ros
pytest
```

Or install into a virtual environment, keeping it separate from apt-installed packages. `--system-site-packages` keeps the ROS-installed `rclpy` importable:

```bash
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
pip install pytest-ros
pytest
```

The plugin loads automatically. Run pytest from a shell with ROS sourced when your tests use the ROS fixtures. ROS is initialized only when a test requests `ros_context` or `ros_monitor`.

Recent `opencv-python-headless` releases require NumPy 2, while ROS distributions on Ubuntu ship NumPy 1 through apt, so `pip` installs NumPy 2 alongside the ROS copy. If a ROS package you use, such as `cv_bridge`, needs NumPy 1, add a constraint and `pip` will pick a compatible OpenCV release:

```bash
pip install pytest-ros "numpy<2"
```

## Fixtures

| Fixture | Scope | Provides | Teardown |
| --- | --- | --- | --- |
| `ros_context` | session | Calls `rclpy.init()` on first use, or reuses a context that is already active | `rclpy.shutdown()` only if the fixture initialized the context and it is still active |
| `ros_process_manager` | function | `ROSProcessManager` with `run()` and `launch()` | `terminate_all()` |
| `ros_monitor` | function, uses `ros_context` | `EpisodeMonitor` whose node is already spinning in a background thread | `shutdown()` destroys the node |

```python
import rclpy


def test_context_is_active(ros_context):
    assert rclpy.ok()
```

## Processes

`ros_process_manager.run(package, executable, arguments=None)` runs `ros2 run ...`. `ros_process_manager.launch(package, launch_file, arguments=None)` runs `ros2 launch ...`. Both return immediately with a `subprocess.Popen` handle. They do not wait for nodes to be ready, so use a monitor condition for that.

```python
with ros_process_manager.launch("my_bringup", "system.launch.py", ["use_sim_time:=false"]) as proc:
    ...  # test body
```

Leaving the `with` block stops the process, also when the test body raises. You can call `ros_process_manager.stop_process(proc)` directly instead.

- Each command runs in its own process group without a shell, so arguments are passed as-is and shell syntax (pipes, redirects, `$VAR`) is not interpreted.
- `stop_process()` sends `SIGTERM` to the whole process group so nodes can shut down cleanly. If the group is still running after the grace period (5 seconds by default, set with `ROSProcessManager(grace_period=...)` or `stop_process(proc, grace_period=...)`), it sends `SIGKILL`. It then reaps the process and stops tracking it. Calling it again, or on a process that already exited, does nothing.
- Fixture teardown calls `terminate_all()`. It stops every process group the manager started, plus any process whose environment carries the manager's `ROS_SESSION_ID`, which catches children that left the group. It uses the same `SIGTERM`, grace period, `SIGKILL` sequence and leaves `processes` empty. Processes that `psutil` cannot inspect are skipped.

## Monitor

The monitor tracks named **conditions**. Each one is `None` (pending), `True`, or `False`. **Statuses** combine conditions with `trigger="ALL"` or `"ANY"`. A status can also be used as a condition of another status.

- `register_topic_condition(name, topic, msg_type, value_check=None)`: the condition becomes `True` on any message, or takes the result of `value_check(msg)`. It is re-evaluated on every message.
- `register_service_condition(name, service, srv_type, srv_req, value_check=None, period=1.0, start_on_status=None, timeout=None, timeout_is_fatal=False)`: a background thread calls the service every `period` seconds until `value_check(response)` passes, and then the condition becomes `True`. `srv_req` may be a request object or a callable that returns one. `start_on_status` delays polling until that status is true. If `timeout` passes first, the condition becomes `False`. With `timeout_is_fatal=True`, that also triggers the episode `timeout` status.
- `register_condition(name)` and `set_condition(name, value)`: a manual condition that your test sets to `True`, `False`, or `None`. `set_condition()` raises `KeyError` for an unknown name and `ValueError` for statuses, topic or service conditions, or non-boolean values.
- `register_status(name, conditions, trigger="ALL")`, `add_condition_to_status(status, condition)`, `get_status(name)`. The trigger must be `"ALL"` or `"ANY"`, and every condition must already be registered, otherwise `ValueError` is raised. A status can only reference statuses registered before it, and `add_condition_to_status()` raises `ValueError` if the change would create a cycle.
- `mark_complete()`: sets the `complete` status, which ends any `wait_for_status()` call.

All monitor methods are thread-safe. Topic callbacks, service polling threads, and the test thread can update and read conditions at the same time.

Built-in statuses:

- `timeout`: true once the episode timeout set by `set_timeout()` expires, or a fatal service timeout occurs.
- `complete`: true when `timeout` is true or `mark_complete()` was called. Add your own conditions to it to end a wait early, for example on success or on a failure condition.

`wait_for_status(name)` polls until the status is true (returns `True`), or until `complete` becomes true or the timeout elapses (returns `False`). **Call `set_timeout(seconds)` before `wait_for_status()`.** The fixture creates the monitor without a timeout, and waiting without one raises `TypeError`. `set_timeout()` also restarts the episode clock. The episode timeout fires within 0.1 s (`EpisodeMonitor.SPIN_TIMEOUT_SEC`) after it expires, or later if a callback is still running at that moment. Once the episode timeout fires, the monitor stops processing callbacks, so use a new test (and a new monitor) for further checks.

Service example, using the `demo_nodes_cpp` add-two-ints server:

```python
from example_interfaces.srv import AddTwoInts


def test_add_two_ints(ros_process_manager, ros_monitor):
    server = ros_process_manager.run("demo_nodes_cpp", "add_two_ints_server")
    try:
        ros_monitor.register_service_condition(
            "sum_ok",
            "/add_two_ints",
            AddTwoInts,
            AddTwoInts.Request(a=2, b=3),
            value_check=lambda response: response.sum == 5,
            timeout=10.0,
        )
        ros_monitor.register_status("success", ["sum_ok"])
        ros_monitor.set_timeout(15.0)

        assert ros_monitor.wait_for_status("success")
    finally:
        ros_process_manager.stop_process(server)
```

## End-to-end example

This example needs the `demo_nodes_cpp` and `std_msgs` ROS packages. Save it as `test_talker.py` and run `pytest test_talker.py` from a ROS-sourced shell.

```python
from std_msgs.msg import String


def test_demo_talker(ros_process_manager, ros_monitor):
    talker = ros_process_manager.run("demo_nodes_cpp", "talker")
    try:
        ros_monitor.register_topic_condition(
            "hello",
            "/chatter",
            String,
            value_check=lambda msg: msg.data.startswith("Hello World"),
        )
        ros_monitor.register_status("success", ["hello"], trigger="ALL")
        ros_monitor.add_condition_to_status("complete", "success")
        ros_monitor.set_timeout(10.0)

        assert ros_monitor.wait_for_status("success")
    finally:
        ros_process_manager.stop_process(talker)
```

## VideoRecorder

`VideoRecorder` writes a `sensor_msgs/Image` topic to an MP4 file.

Pass it a node that is already spinning, such as `ros_monitor.node`. The recorder never spins, destroys, or shuts down that node or its ROS context. Passing a node name instead of a node raises `TypeError`. The output directory must already exist; `start()` raises `VideoWriterError` if it does not.

```python
from pytest_ros.video_recorder import VideoRecorder


def test_camera(ros_monitor, tmp_path):
    recorder = VideoRecorder(ros_monitor.node, "/camera/image_raw", str(tmp_path / "camera.mp4"))
    recorder.start()
    try:
        ...  # exercise the system and assert
    finally:
        recorder.stop()  # unsubscribes and closes the file
```

The recorder can also be used as a context manager: `with VideoRecorder(...):` calls `start()` on entry and `stop()` on exit. If the body raises, an error from `stop()` is logged and added as a note to the body's exception instead of replacing it.

The file is created when the first frame arrives, so no file is created if no frame is received. If the writer cannot be opened at that point (for example, the `mp4v` codec is unavailable), or writing a frame fails, the error is logged, later frames are ignored, and `stop()` raises `VideoWriterError`. The first frame sets the video size; later frames with a different size are dropped with a warning and counted in `recorder.dropped_frames`.

Each recorder records once. Calling `start()` a second time, or after `stop()`, raises `RuntimeError`. `start()` and `stop()` can be called from different threads; a `stop()` that overlaps `start()` waits for it and then removes the subscription. `stop()` always tries both to unsubscribe and to close the file. If one step fails it raises that error; if several things failed (including a writer error from recording) it raises them together in an `ExceptionGroup`. Calling `stop()` again does nothing.

## Development

See [`tests/README.md`](https://github.com/seantfish/pytest-ros/blob/main/tests/README.md) for running the test suite, the ROS integration tests, and coverage.
