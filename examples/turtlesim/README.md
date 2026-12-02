# turtlesim go-to-goal example

This example tests a controller that drives the turtlesim turtle to a goal position, and records the run to an MP4 file.

| File | Role |
| --- | --- |
| `go_to_goal.py` | Code under test. A proportional controller that publishes `/turtle1/cmd_vel` until the turtle is at the goal. |
| `turtle_camera.py` | Camera wrapper. turtlesim has no image topic, so this node renders the turtle's pose and path into a `sensor_msgs/Image` on `/camera/image_raw`. |
| `conftest.py` | `env_bringup` fixture. Starts turtlesim and the camera and waits until both publish. |
| `test_go_to_goal.py` | Starts the controller for each goal, waits until the turtle is within 0.1 m of it, and records the camera topic. |

## Requirements

- ROS 2 with `turtlesim`, for example `sudo apt install ros-<distro>-turtlesim`.
- `pytest-ros`, installed as described in the [main README](../../README.md#installation).

## Running

From a shell with ROS sourced:

```bash
source /opt/ros/<distro>/setup.bash
pytest examples/turtlesim
```

The turtlesim window opens if a display is available. Without one, the fixture sets `QT_QPA_PLATFORM=offscreen` so turtlesim still runs.

Each test logs the path of its video, which is in the test's `tmp_path` directory. pytest keeps the directories of the last three runs.

## How the test works

1. `env_bringup` registers a topic condition for `/turtle1/pose` and one for the camera topic, combines them in an `environment_ready` status, and starts both processes. It fails the setup if they do not publish within 20 seconds.
2. The test registers an `at_goal` condition whose `value_check` compares each pose with the goal, and adds its `success` status to `complete` so the wait ends as soon as the turtle arrives.
3. It starts a `VideoRecorder` on `ros_monitor.node`, then starts the controller, and waits up to 30 seconds for `success`.
4. Leaving the `with` blocks stops the controller and closes the video. The fixture then stops turtlesim and the camera.

`turtle_camera.py` and `go_to_goal.py` are plain scripts, not ROS packages, so they are started with `ros_process_manager.runner([sys.executable, script, ...])` instead of `run()`. They are tracked and stopped the same way. In your own project, nodes from a built package would use `ros_process_manager.run(package, executable)` or `launch(package, launch_file)`.
