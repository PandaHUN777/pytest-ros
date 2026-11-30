"""Shared configuration for the pytest-ros test suite.

The suite disables the installed pytest-ros plugin (``-p no:pytest_ros`` in
``pyproject.toml``) because its autouse ``ros_context`` fixture raises
``NameError`` in every test when ``rclpy`` is missing (issue #6). The plugin is
registered here only when ``rclpy`` can be imported, so the ROS integration
tests under ``tests/integration`` can use its fixtures.

Tests marked ``ros`` are skipped when ``rclpy`` cannot be imported.
"""

import pytest

from pytest_ros import RCLPY_AVAILABLE

pytest_plugins = ["pytester"]
if RCLPY_AVAILABLE:
    pytest_plugins.append("pytest_ros.plugin")


def pytest_collection_modifyitems(config, items):
    if RCLPY_AVAILABLE:
        return
    skip = pytest.mark.skip(reason="rclpy is not importable; source a ROS 2 environment")
    for item in items:
        if item.get_closest_marker("ros"):
            item.add_marker(skip)
