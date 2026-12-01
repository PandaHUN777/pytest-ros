"""VideoRecorder recording a real sensor_msgs/Image topic."""

import time

import cv2
import numpy as np
import pytest

pytestmark = pytest.mark.ros

rclpy = pytest.importorskip("rclpy")
sensor_msgs = pytest.importorskip("sensor_msgs.msg")

from pytest_ros.video_recorder import VideoRecorder  # noqa: E402


def make_image(value, height=48, width=64):
    msg = sensor_msgs.Image()
    msg.height, msg.width, msg.encoding, msg.step = height, width, "rgb8", width * 3
    msg.data = np.full((height, width, 3), value, dtype=np.uint8).tobytes()
    return msg


def test_records_published_frames(ros_monitor, tmp_path):
    out = tmp_path / "camera.mp4"
    recorder = VideoRecorder(ros_monitor.node, "/pytest_ros/image", str(out), fps=10)
    recorder.start()
    publisher_node = rclpy.create_node("pytest_ros_camera")
    publisher = publisher_node.create_publisher(sensor_msgs.Image, "/pytest_ros/image", 10)
    try:
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline and not out.exists():
            publisher.publish(make_image(200))
            time.sleep(0.1)
        for _ in range(5):
            publisher.publish(make_image(200))
            time.sleep(0.1)
    finally:
        recorder.stop()
        publisher_node.destroy_node()

    cap = cv2.VideoCapture(str(out))
    ok, frame = cap.read()
    cap.release()
    assert ok
    assert frame.shape == (48, 64, 3)
    assert abs(float(frame.mean()) - 200) < 10
