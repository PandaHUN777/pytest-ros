import cv2
import logging
import numpy as np
import threading

from pytest_ros import RCLPY_AVAILABLE
if RCLPY_AVAILABLE:
    import rclpy
    from rclpy.node import Node
    from sensor_msgs.msg import Image

logger = logging.getLogger(__name__)

class VideoRecorder:
    """
    This utility enables direct recording of ROS image topics to MP4 files for assessment purposes.
    It is not intended for logging but rather for quick visual verification of test runs.
    
    Subscribes to a ROS image topic and writes frames to an MP4 file.

    Usage::
        recorder = VideoRecorder(node, CAMERA_TOPIC, "/tmp/sim_logs/run.mp4")
        recorder.start()
        # ... run test ...
        recorder.stop()   # flushes and closes the file
    """

    def __init__(
            self, 
            node, 
            topic: str, 
            output_path: str, 
            fps: int = 12
        ):
        if type(node) is str:
            rclpy.init()
            node = rclpy.create_node(node)
        self._node = node
        self._output_path = output_path
        self._fps = fps
        self._writer: cv2.VideoWriter | None = None
        self._lock = threading.Lock()
        self._sub = None
        self._topic = topic

    def start(self) -> None:
        self._sub = self._node.create_subscription(
            Image,
            self._topic,
            self._on_image,
            10,
        )
        logger.info(f"[VIDEO] Recording {self._topic} → {self._output_path}")

    def stop(self) -> None:
        if self._sub is not None:
            self._node.destroy_subscription(self._sub)
            self._sub = None
        with self._lock:
            if self._writer is not None:
                self._writer.release()
                self._writer = None
                logger.info(f"[VIDEO] Saved {self._output_path}")

    def _on_image(self, msg: Image) -> None:
        """Convert a sensor_msgs/Image to BGR and append to the video file."""
        try:
            frame = self._decode(msg)
        except Exception as exc:
            logger.warning(f"[VIDEO] Frame decode error: {exc}")
            return

        with self._lock:
            if self._writer is None:
                h, w = frame.shape[:2]
                fourcc = cv2.VideoWriter_fourcc(*"mp4v")
                self._writer = cv2.VideoWriter(
                    self._output_path, fourcc, self._fps, (w, h)
                )
            self._writer.write(frame)

    @staticmethod
    def _decode(msg: Image) -> np.ndarray:
        """Return a BGR uint8 ndarray from a sensor_msgs/Image."""
        enc = msg.encoding.lower()
        if enc in ("rgb8", "bgr8"):
            bytes_per_pixel = 3
        elif enc == "rgba8":
            bytes_per_pixel = 4
        elif enc == "mono8":
            bytes_per_pixel = 1
        elif enc in ("16uc1", "mono16"):
            bytes_per_pixel = 2
        else:
            raise ValueError(f"Unsupported encoding: {msg.encoding}")

        height, width, step = msg.height, msg.width, msg.step
        if height <= 0 or width <= 0:
            raise ValueError(f"Image dimensions must be positive: {width}x{height}")
        row_bytes = width * bytes_per_pixel
        if step < row_bytes:
            raise ValueError(f"Image step {step} is smaller than the pixel row ({row_bytes} bytes)")
        data = np.frombuffer(msg.data, dtype=np.uint8)
        expected_size = height * step
        if data.size != expected_size:
            raise ValueError(f"Image buffer size is {data.size} bytes, expected {expected_size}")

        rows = data.reshape(height, step)[:, :row_bytes]
        if enc in ("16uc1", "mono16"):
            dtype = ">u2" if msg.is_bigendian else "<u2"
            gray = rows.view(dtype).reshape(height, width)
            return cv2.cvtColor((gray >> 8).astype(np.uint8), cv2.COLOR_GRAY2BGR)
        frame = rows.reshape(height, width, bytes_per_pixel)
        if enc == "rgb8":
            return cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
        if enc == "rgba8":
            return cv2.cvtColor(frame, cv2.COLOR_RGBA2BGR)
        if enc == "mono8":
            return cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)
        return frame
