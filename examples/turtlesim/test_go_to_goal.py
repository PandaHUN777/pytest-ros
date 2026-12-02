import logging
import math
import sys
from pathlib import Path

import pytest
from turtlesim.msg import Pose

from pytest_ros.video_recorder import VideoRecorder

GO_TO_GOAL = Path(__file__).with_name("go_to_goal.py")
GOAL_TOLERANCE = 0.1  # meters

logger = logging.getLogger(__name__)


@pytest.mark.parametrize(
    "goal",
    [
        pytest.param((8.0, 8.0), id="upper_right"),
        pytest.param((2.0, 3.0), id="lower_left"),
    ],
)
def test_turtle_reaches_goal(goal, env_bringup, camera_topic, ros_process_manager, ros_monitor, tmp_path):
    goal_x, goal_y = goal

    ros_monitor.register_topic_condition(
        "at_goal",
        "/turtle1/pose",
        Pose,
        value_check=lambda pose: math.hypot(pose.x - goal_x, pose.y - goal_y) < GOAL_TOLERANCE,
    )
    ros_monitor.register_status("success", ["at_goal"])
    ros_monitor.add_condition_to_status("complete", "success")

    controller_cmd = [
        sys.executable, str(GO_TO_GOAL),
        "--ros-args", "-p", f"goal_x:={float(goal_x)}", "-p", f"goal_y:={float(goal_y)}",
    ]
    video = tmp_path / "go_to_goal.mp4"

    with VideoRecorder(ros_monitor.node, camera_topic, str(video), fps=10):
        with ros_process_manager.runner(controller_cmd):
            ros_monitor.set_timeout(30.0)
            assert ros_monitor.wait_for_status("success"), (
                f"turtle did not reach ({goal_x}, {goal_y}) within 30 s"
            )

    logger.info("Recorded %s", video)
    assert video.stat().st_size > 0
