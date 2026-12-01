"""VideoRecorder subscription and file output with a fake node (issue #9)."""

from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from support.fake_ros import FakeImage, FakeNode, FakeRclpy, import_video_recorder

recorder_module = import_video_recorder()
VideoRecorder = recorder_module.VideoRecorder

ISSUE_9 = "#9: recorder resource ownership and writer validation; https://github.com/seantfish/pytest-ros/issues/9"


@pytest.fixture(autouse=True)
def fake_image_type(monkeypatch):
    monkeypatch.setattr(recorder_module, "Image", FakeImage, raising=False)


@pytest.fixture
def fake_rclpy(monkeypatch):
    rclpy = FakeRclpy()
    monkeypatch.setattr(recorder_module, "rclpy", rclpy, raising=False)
    return rclpy


def frame_msg(value, height=48, width=64):
    data = np.full((height, width, 3), value, dtype=np.uint8).tobytes()
    return SimpleNamespace(encoding="bgr8", height=height, width=width,
                           step=width * 3, is_bigendian=0, data=data)


def read_frames(path):
    cap = cv2.VideoCapture(str(path))
    frames = []
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                return frames
            frames.append(frame)
    finally:
        cap.release()


def test_start_subscribes_to_the_image_topic(tmp_path):
    node = FakeNode("caller")
    recorder = VideoRecorder(node, "/camera/image_raw", str(tmp_path / "out.mp4"))
    recorder.start()
    (sub,) = node.subscriptions
    assert (sub.msg_type, sub.topic) == (FakeImage, "/camera/image_raw")
    recorder.stop()
    assert node.subscriptions == []


def test_frames_are_written_to_mp4(tmp_path):
    node = FakeNode("caller")
    out = tmp_path / "out.mp4"
    recorder = VideoRecorder(node, "/camera", str(out), fps=10)
    recorder.start()
    for value in (0, 128, 255, 128, 0):
        node.subscriptions[0].callback(frame_msg(value))
    recorder.stop()

    frames = read_frames(out)
    assert len(frames) == 5
    assert frames[0].shape == (48, 64, 3)
    assert frames[2].mean() > 200 > frames[0].mean() + 150


def test_no_file_without_frames(tmp_path):
    out = tmp_path / "out.mp4"
    recorder = VideoRecorder(FakeNode("caller"), "/camera", str(out))
    recorder.start()
    recorder.stop()
    assert not out.exists()


def test_undecodable_frames_are_skipped(tmp_path):
    node = FakeNode("caller")
    out = tmp_path / "out.mp4"
    recorder = VideoRecorder(node, "/camera", str(out))
    recorder.start()
    bad = frame_msg(0)
    bad.encoding = "bayer_rggb8"
    node.subscriptions[0].callback(bad)
    node.subscriptions[0].callback(frame_msg(100))
    recorder.stop()
    assert len(read_frames(out)) == 1


def test_stop_does_not_destroy_a_caller_node(tmp_path):
    node = FakeNode("caller")
    recorder = VideoRecorder(node, "/camera", str(tmp_path / "out.mp4"))
    recorder.start()
    recorder.stop()
    assert not node.destroyed


def test_stop_twice_is_safe(tmp_path):
    node = FakeNode("caller")
    recorder = VideoRecorder(node, "/camera", str(tmp_path / "out.mp4"))
    recorder.start()
    node.subscriptions[0].callback(frame_msg(0))
    recorder.stop()
    recorder.stop()


def test_node_name_creates_a_node_when_ros_is_not_initialized(tmp_path, fake_rclpy):
    recorder = VideoRecorder("recorder", "/camera", str(tmp_path / "out.mp4"))
    assert fake_rclpy.events == ["init"]
    assert recorder._node.name == "recorder"


# Open defects from issue #9.

@pytest.mark.xfail(reason=ISSUE_9, strict=True)
def test_node_name_with_existing_ros_context(tmp_path, fake_rclpy):
    fake_rclpy.init()
    recorder = VideoRecorder("recorder", "/camera", str(tmp_path / "out.mp4"))
    recorder.start()
    recorder.stop()
    assert fake_rclpy.ok(), "the recorder shut down a context it did not create"


@pytest.mark.xfail(reason=ISSUE_9, strict=True)
def test_stop_releases_recorder_owned_node_and_context(tmp_path, fake_rclpy):
    recorder = VideoRecorder("recorder", "/camera", str(tmp_path / "out.mp4"))
    node = recorder._node
    recorder.start()
    recorder.stop()
    assert node.destroyed
    assert not fake_rclpy.ok()


@pytest.mark.xfail(reason=ISSUE_9, strict=True)
def test_writer_failure_raises(tmp_path):
    node = FakeNode("caller")
    recorder = VideoRecorder(node, "/camera", str(tmp_path / "missing_dir" / "out.mp4"))
    with pytest.raises(Exception):
        recorder.start()
        node.subscriptions[0].callback(frame_msg(0))
    recorder.stop()
