"""Drive turtlesim's turtle to a goal position. This is the code under test.

A proportional controller: turn toward the goal, drive forward once roughly
facing it, and stop within ``tolerance`` of the goal.

Parameters:
    goal_x, goal_y (float): Goal position in turtlesim coordinates. Default 8.0, 8.0.
    tolerance (float): Distance in meters at which the turtle stops. Default 0.05.

Example:
    python3 go_to_goal.py --ros-args -p goal_x:=2.0 -p goal_y:=3.0
"""

import math

import rclpy
from geometry_msgs.msg import Twist
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from turtlesim.msg import Pose

MAX_LINEAR_SPEED = 2.0  # m/s
LINEAR_GAIN = 1.5
ANGULAR_GAIN = 4.0
# Drive forward only when the heading error is below this, in radians.
HEADING_TOLERANCE = 0.5


class GoToGoal(Node):
    def __init__(self):
        super().__init__("go_to_goal")
        self.goal_x = self.declare_parameter("goal_x", 8.0).value
        self.goal_y = self.declare_parameter("goal_y", 8.0).value
        self.tolerance = self.declare_parameter("tolerance", 0.05).value

        self._cmd_vel = self.create_publisher(Twist, "/turtle1/cmd_vel", 10)
        self.create_subscription(Pose, "/turtle1/pose", self._on_pose, 10)
        self.get_logger().info(f"Driving to ({self.goal_x}, {self.goal_y})")

    def _on_pose(self, pose):
        dx = self.goal_x - pose.x
        dy = self.goal_y - pose.y
        distance = math.hypot(dx, dy)

        cmd = Twist()  # all zeros: stop
        if distance > self.tolerance:
            heading_error = math.atan2(dy, dx) - pose.theta
            heading_error = math.atan2(math.sin(heading_error), math.cos(heading_error))
            cmd.angular.z = ANGULAR_GAIN * heading_error
            if abs(heading_error) < HEADING_TOLERANCE:
                cmd.linear.x = min(LINEAR_GAIN * distance, MAX_LINEAR_SPEED)
        self._cmd_vel.publish(cmd)


def main():
    rclpy.init()
    node = GoToGoal()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
