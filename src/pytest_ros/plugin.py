import pytest

from pytest_ros import RCLPY_AVAILABLE

if RCLPY_AVAILABLE:
    import rclpy

from .process import ROSProcessManager
from .monitor import EpisodeMonitor

RCLPY_MISSING_REASON = (
    "rclpy is not importable; source a ROS 2 environment "
    "(for example /opt/ros/<distro>/setup.bash) before running pytest"
)


@pytest.fixture(scope="session")
def ros_context():
    """Provide an active ROS context for the session, initializing it on first use.

    The test is skipped when ``rclpy`` cannot be imported. If a ROS context is
    already active (for example, the application or a conftest called
    ``rclpy.init()``), it is reused and left for its owner to shut down.
    Otherwise the fixture calls ``rclpy.init()`` and shuts the context down
    at the end of the session.
    """
    if not RCLPY_AVAILABLE:
        pytest.skip(RCLPY_MISSING_REASON)

    owned = not rclpy.ok()
    if owned:
        rclpy.init()
    yield
    if owned and rclpy.ok():
        rclpy.shutdown()


@pytest.fixture
def ros_process_manager():
    """Factory fixture to manage ROS launch processes."""
    manager = ROSProcessManager()
    yield manager
    manager.terminate_all()  # Ensure all ROS processes are terminated at the end of the session


@pytest.fixture
def ros_monitor(ros_context):
    """Fixture to provide an EpisodeMonitor instance for monitoring test conditions."""
    monitor = EpisodeMonitor(name="episode_monitor")
    yield monitor
    monitor.shutdown()
