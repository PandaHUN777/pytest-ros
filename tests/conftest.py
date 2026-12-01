"""Shared configuration for the pytest-ros test suite.

The installed pytest-ros plugin is loaded through its ``pytest11`` entry point.

Tests marked ``ros`` are skipped when ``rclpy`` cannot be imported.
"""

import pytest

from pytest_ros import RCLPY_AVAILABLE

pytest_plugins = ["pytester"]


def pytest_collection_modifyitems(config, items):
    if RCLPY_AVAILABLE:
        return
    skip = pytest.mark.skip(reason="rclpy is not importable; source a ROS 2 environment")
    for item in items:
        if item.get_closest_marker("ros"):
            item.add_marker(skip)
