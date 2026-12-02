"""Publish a top-down camera view of turtlesim as a sensor_msgs/Image topic.

turtlesim draws into a Qt window and has no image topic. This node stands in
for a camera: it subscribes to the turtle's pose and renders the arena, the
path so far, and the turtle into an image at a fixed rate.

Parameters:
    image_topic (str): Topic to publish on. Default ``/camera/image_raw``.
    pose_topic (str): Pose topic to follow. Default ``/turtle1/pose``.
    rate (float): Frames per second. Default 10.0.

Nothing is published until the first pose arrives, so a received frame also
shows that turtlesim is running.
"""

from collections import deque
import math

import cv2
import numpy as np
import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from sensor_msgs.msg import Image
from turtlesim.msg import Pose

# turtlesim's arena is a square from 0 to about 11.09 m on each axis.
WORLD_SIZE = 11.088889
IMAGE_SIZE = 500  # pixels per side, the same as the turtlesim window

# BGR colors close to turtlesim's defaults.
BACKGROUND = (255, 86, 69)
TRAIL = (255, 184, 179)
TURTLE = (80, 200, 80)
HEADING = (255, 255, 255)


def to_pixel(x, y, size=IMAGE_SIZE):
    """Convert turtlesim coordinates (origin bottom left) to image pixels (origin top left)."""
    scale = size / WORLD_SIZE
    return int(round(x * scale)), int(round(size - y * scale))


def render_frame(pose, trail, size=IMAGE_SIZE):
    """Draw the arena, the trail of earlier positions, and the turtle as a BGR image."""
    frame = np.full((size, size, 3), BACKGROUND, dtype=np.uint8)
    if len(trail) > 1:
        points = np.array(trail, dtype=np.int32).reshape(-1, 1, 2)
        cv2.polylines(frame, [points], isClosed=False, color=TRAIL, thickness=2)
    center = to_pixel(pose.x, pose.y, size)
    radius = max(4, size // 40)
    cv2.circle(frame, center, radius, TURTLE, thickness=-1)
    nose = (
        int(round(center[0] + 2 * radius * math.cos(pose.theta))),
        int(round(center[1] - 2 * radius * math.sin(pose.theta))),
    )
    cv2.line(frame, center, nose, HEADING, thickness=2)
    return frame


class TurtleCamera(Node):
    def __init__(self):
        super().__init__("turtle_camera")
        image_topic = self.declare_parameter("image_topic", "/camera/image_raw").value
        pose_topic = self.declare_parameter("pose_topic", "/turtle1/pose").value
        rate = self.declare_parameter("rate", 10.0).value

        self._pose = None
        self._trail = deque(maxlen=5000)
        self._publisher = self.create_publisher(Image, image_topic, 10)
        self.create_subscription(Pose, pose_topic, self._on_pose, 10)
        self.create_timer(1.0 / rate, self._publish_frame)

    def _on_pose(self, pose):
        self._pose = pose
        point = to_pixel(pose.x, pose.y)
        if not self._trail or self._trail[-1] != point:
            self._trail.append(point)

    def _publish_frame(self):
        if self._pose is None:
            return
        frame = render_frame(self._pose, self._trail)
        msg = Image()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = "turtle_camera"
        msg.height, msg.width = frame.shape[:2]
        msg.encoding = "bgr8"
        msg.is_bigendian = 0
        msg.step = msg.width * 3
        msg.data = frame.tobytes()
        self._publisher.publish(msg)


def main():
    rclpy.init()
    node = TurtleCamera()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
