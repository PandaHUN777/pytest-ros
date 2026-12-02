import os
import sys
from pathlib import Path

import pytest
from sensor_msgs.msg import Image
from turtlesim.msg import Pose

TURTLE_CAMERA = Path(__file__).with_name("turtle_camera.py")


@pytest.fixture
def camera_topic():
    """Image topic that the turtle camera publishes on."""
    return "/camera/image_raw"


@pytest.fixture
def env_bringup(camera_topic, ros_process_manager, ros_monitor, monkeypatch):
    """Start turtlesim and the turtle camera, and wait until both publish.

    Yields once a pose and a camera frame have been received. Both processes
    are stopped when the test finishes.
    """
    # turtlesim is a Qt application. Without a display, render offscreen.
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")

    ros_monitor.register_topic_condition("turtlesim_ready", "/turtle1/pose", Pose)
    ros_monitor.register_topic_condition("camera_ready", camera_topic, Image)
    ros_monitor.register_status("environment_ready", ["turtlesim_ready", "camera_ready"])
    ros_monitor.set_timeout(20.0)

    # The camera is a plain script, not a ROS package, so it is started with
    # runner() instead of run(). It is still tracked and cleaned up the same way.
    camera_cmd = [sys.executable, str(TURTLE_CAMERA), "--ros-args", "-p", f"image_topic:={camera_topic}"]

    with ros_process_manager.run("turtlesim", "turtlesim_node"), ros_process_manager.runner(camera_cmd):
        assert ros_monitor.wait_for_status("environment_ready"), (
            "turtlesim or the turtle camera did not start publishing within 20 s"
        )
        yield
