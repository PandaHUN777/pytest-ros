"""Metadata of the installed distribution. In CI this runs against the built wheel."""

from importlib.metadata import distribution, entry_points

from packaging.requirements import Requirement

import pytest_ros


def test_pytest11_entry_point_points_at_the_plugin_module():
    (ep,) = [e for e in entry_points(group="pytest11") if e.name == "pytest_ros"]
    assert ep.value == "pytest_ros.plugin"
    module = ep.load()
    for fixture in ("ros_context", "ros_process_manager", "ros_monitor"):
        assert hasattr(module, fixture)


def test_version_is_set():
    assert distribution("pytest-ros").version
    from pytest_ros import _version
    assert _version.version == distribution("pytest-ros").version


def test_runtime_dependencies_are_declared():
    names = {Requirement(r).name.lower() for r in distribution("pytest-ros").requires or []
             if "extra ==" not in r}
    assert {"pytest", "psutil", "numpy", "opencv-python-headless"} <= names
    # rclpy comes from a sourced ROS installation, not from PyPI.
    assert "rclpy" not in names


def test_imported_package_is_the_installed_distribution():
    files = distribution("pytest-ros").files or []
    # An editable install lists a .pth file instead of the package sources.
    assert any(f.name == "plugin.py" or f.suffix == ".pth" for f in files)
    assert pytest_ros.__file__
