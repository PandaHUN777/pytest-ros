"""VideoRecorder subscription and file output with a fake node (issue #9)."""

import threading
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from support.fake_ros import FakeImage, FakeNode, import_video_recorder

recorder_module = import_video_recorder()
VideoRecorder = recorder_module.VideoRecorder



@pytest.fixture(autouse=True)
def fake_image_type(monkeypatch):
    monkeypatch.setattr(recorder_module, "Image", FakeImage, raising=False)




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
    assert node.subscriptions == []
    assert not node.destroyed
def test_node_name_is_rejected(tmp_path):
    with pytest.raises(TypeError, match="spinning rclpy node"):
        VideoRecorder("recorder", "/camera", str(tmp_path / "out.mp4"))
def test_start_twice_raises(tmp_path):
    node = FakeNode("caller")
    recorder = VideoRecorder(node, "/camera", str(tmp_path / "out.mp4"))
    recorder.start()
    with pytest.raises(RuntimeError, match="only be called once"):
        recorder.start()
    assert len(node.subscriptions) == 1
    recorder.stop()
def test_start_after_stop_raises(tmp_path):
    node = FakeNode("caller")
    recorder = VideoRecorder(node, "/camera", str(tmp_path / "out.mp4"))
    recorder.start()
    recorder.stop()
    with pytest.raises(RuntimeError, match="only be called once"):
        recorder.start()
    assert node.subscriptions == []
def test_stop_without_start_is_safe(tmp_path):
    node = FakeNode("caller")
    recorder = VideoRecorder(node, "/camera", str(tmp_path / "out.mp4"))
    recorder.stop()
    assert not node.destroyed
    with pytest.raises(RuntimeError, match="only be called once"):
        recorder.start()
    assert node.subscriptions == []
def test_frames_after_stop_are_ignored(tmp_path):
    node = FakeNode("caller")
    out = tmp_path / "out.mp4"
    recorder = VideoRecorder(node, "/camera", str(out))
    recorder.start()
    callback = node.subscriptions[0].callback
    callback(frame_msg(0))
    recorder.stop()
    callback(frame_msg(0))  # a callback already queued by the executor
    assert recorder._writer is None
    assert len(read_frames(out)) == 1
def test_context_manager_records_and_stops(tmp_path):
    node = FakeNode("caller")
    out = tmp_path / "out.mp4"
    with VideoRecorder(node, "/camera", str(out)):
        node.subscriptions[0].callback(frame_msg(0))
    assert node.subscriptions == []
    assert not node.destroyed
    assert len(read_frames(out)) == 1
def test_context_manager_stops_when_the_body_raises(tmp_path):
    node = FakeNode("caller")
    with pytest.raises(ValueError):
        with VideoRecorder(node, "/camera", str(tmp_path / "out.mp4")):
            raise ValueError("test failed")
    assert node.subscriptions == []
def test_missing_output_directory_raises_on_start(tmp_path):
    node = FakeNode("caller")
    recorder = VideoRecorder(node, "/camera", str(tmp_path / "missing_dir" / "out.mp4"))
    with pytest.raises(recorder_module.VideoWriterError, match="does not exist"):
        recorder.start()
    assert node.subscriptions == []
def test_writer_open_failure_is_raised_by_stop(tmp_path, monkeypatch, caplog):
    class ClosedWriter:
        released = False
        def __init__(self, *args):
            pass
        def isOpened(self):
            return False
        def release(self):
            ClosedWriter.released = True
        def write(self, frame):
            raise AssertionError("write() called on an unopened writer")
    monkeypatch.setattr(recorder_module.cv2, "VideoWriter", ClosedWriter)
    node = FakeNode("caller")
    recorder = VideoRecorder(node, "/camera", str(tmp_path / "out.mp4"))
    recorder.start()
    with caplog.at_level("ERROR"):
        node.subscriptions[0].callback(frame_msg(0))
    assert "Could not open video writer" in caplog.text
    assert isinstance(recorder.error, recorder_module.VideoWriterError)
    assert ClosedWriter.released
    node.subscriptions[0].callback(frame_msg(0))  # ignored, no retry
    with pytest.raises(recorder_module.VideoWriterError, match="Could not open"):
        recorder.stop()
    assert node.subscriptions == []
    recorder.stop()  # terminal: does not raise again
def test_frames_with_a_different_size_are_dropped(tmp_path, caplog):
    node = FakeNode("caller")
    out = tmp_path / "out.mp4"
    recorder = VideoRecorder(node, "/camera", str(out))
    recorder.start()
    callback = node.subscriptions[0].callback
    callback(frame_msg(0))
    with caplog.at_level("WARNING"):
        callback(frame_msg(0, height=24, width=32))
    callback(frame_msg(0))
    recorder.stop()
    assert recorder.dropped_frames == 1
    assert "Dropping 32x24 frame" in caplog.text
    frames = read_frames(out)
    assert len(frames) == 2
    assert all(f.shape == (48, 64, 3) for f in frames)
def test_unsubscribe_failure_still_closes_the_file(tmp_path):
    class StuckNode(FakeNode):
        def destroy_subscription(self, sub):
            raise RuntimeError("unsubscribe failed")
    node = StuckNode("caller")
    out = tmp_path / "out.mp4"
    recorder = VideoRecorder(node, "/camera", str(out))
    recorder.start()
    node.subscriptions[0].callback(frame_msg(0))
    with pytest.raises(RuntimeError, match="unsubscribe failed"):
        recorder.stop()
    assert recorder._writer is None
    assert len(read_frames(out)) == 1
    recorder.stop()  # terminal: no second unsubscribe attempt
class PausedSubscribeNode(FakeNode):
    """Blocks in create_subscription() until ``release`` is set."""
    def __init__(self, name):
        super().__init__(name)
        self.entered = threading.Event()
        self.release = threading.Event()
    def create_subscription(self, *args):
        self.entered.set()
        assert self.release.wait(5), "test never released create_subscription()"
        return super().create_subscription(*args)
def run_in_thread(fn, errors):
    def target():
        try:
            fn()
        except Exception as exc:
            errors.append(exc)
    thread = threading.Thread(target=target)
    thread.start()
    return thread
def test_stop_during_start_waits_and_removes_the_subscription(tmp_path):
    node = PausedSubscribeNode("caller")
    recorder = VideoRecorder(node, "/camera", str(tmp_path / "out.mp4"))
    errors = []
    starter = run_in_thread(recorder.start, errors)
    assert node.entered.wait(5)
    stopper = run_in_thread(recorder.stop, errors)
    stopper.join(0.1)
    assert stopper.is_alive(), "stop() ran while start() was creating the subscription"
    node.release.set()
    starter.join(5)
    stopper.join(5)
    assert not starter.is_alive() and not stopper.is_alive()
    assert errors == []
    assert node.subscriptions == [], "the subscription was orphaned"
    assert not node.destroyed
def test_concurrent_starts_create_one_subscription(tmp_path):
    node = PausedSubscribeNode("caller")
    recorder = VideoRecorder(node, "/camera", str(tmp_path / "out.mp4"))
    errors = []
    first = run_in_thread(recorder.start, errors)
    assert node.entered.wait(5)
    second = run_in_thread(recorder.start, errors)
    second.join(0.1)
    assert second.is_alive(), "the second start() did not wait for the first"
    node.release.set()
    first.join(5)
    second.join(5)
    assert len(errors) == 1 and "only be called once" in str(errors[0])
    assert len(node.subscriptions) == 1
    recorder.stop()
    assert node.subscriptions == []
def test_writer_constructor_exception_is_deferred_to_stop(tmp_path, monkeypatch):
    def broken_writer(*args):
        raise cv2.error("backend crashed")
    monkeypatch.setattr(recorder_module.cv2, "VideoWriter", broken_writer)
    node = FakeNode("caller")
    recorder = VideoRecorder(node, "/camera", str(tmp_path / "out.mp4"))
    recorder.start()
    node.subscriptions[0].callback(frame_msg(0))  # must not raise into the executor
    node.subscriptions[0].callback(frame_msg(0))
    with pytest.raises(recorder_module.VideoWriterError, match="Could not open") as info:
        recorder.stop()
    assert isinstance(info.value.__cause__, cv2.error)
    assert node.subscriptions == []
def test_write_exception_is_deferred_and_the_writer_closed(tmp_path, monkeypatch):
    class FailingWriter:
        released = False
        writes = 0
        def __init__(self, *args):
            pass
        def isOpened(self):
            return True
        def write(self, frame):
            FailingWriter.writes += 1
            raise cv2.error("disk full")
        def release(self):
            FailingWriter.released = True
    monkeypatch.setattr(recorder_module.cv2, "VideoWriter", FailingWriter)
    node = FakeNode("caller")
    recorder = VideoRecorder(node, "/camera", str(tmp_path / "out.mp4"))
    recorder.start()
    node.subscriptions[0].callback(frame_msg(0))
    node.subscriptions[0].callback(frame_msg(0))  # ignored after the error
    assert FailingWriter.writes == 1
    with pytest.raises(recorder_module.VideoWriterError, match="Could not write"):
        recorder.stop()
    assert FailingWriter.released
def test_context_manager_keeps_the_body_exception(tmp_path, caplog):
    class StuckNode(FakeNode):
        def destroy_subscription(self, sub):
            raise RuntimeError("unsubscribe failed")
    node = StuckNode("caller")
    out = tmp_path / "out.mp4"
    with caplog.at_level("ERROR"):
        with pytest.raises(ValueError, match="test failed") as info:
            with VideoRecorder(node, "/camera", str(out)):
                node.subscriptions[0].callback(frame_msg(0))
                raise ValueError("test failed")
    assert "unsubscribe failed" in caplog.text
    assert any("unsubscribe failed" in note for note in info.value.__notes__)
    assert len(read_frames(out)) == 1, "the file was not closed"
def test_context_manager_raises_cleanup_error_without_body_exception(tmp_path):
    class StuckNode(FakeNode):
        def destroy_subscription(self, sub):
            raise RuntimeError("unsubscribe failed")
    with pytest.raises(RuntimeError, match="unsubscribe failed"):
        with VideoRecorder(StuckNode("caller"), "/camera", str(tmp_path / "out.mp4")):
            pass
class ReleaseFailsWriter:
    """A writer whose release() raises; ``opened`` controls isOpened()."""
    opened = True
    def __init__(self, *args):
        pass
    def isOpened(self):
        return self.opened
    def write(self, frame):
        pass
    def release(self):
        raise cv2.error("release failed")
def test_failing_release_of_unopened_writer_stays_out_of_the_callback(tmp_path, monkeypatch):
    class Unopened(ReleaseFailsWriter):
        opened = False
    monkeypatch.setattr(recorder_module.cv2, "VideoWriter", Unopened)
    node = FakeNode("caller")
    recorder = VideoRecorder(node, "/camera", str(tmp_path / "out.mp4"))
    recorder.start()
    node.subscriptions[0].callback(frame_msg(0))  # must not raise into the executor
    with pytest.raises(recorder_module.VideoWriterError, match="Could not open") as info:
        recorder.stop()
    assert any("release failed" in note for note in info.value.__notes__)
def test_failing_release_in_stop_is_raised_and_writer_detached(tmp_path, monkeypatch):
    monkeypatch.setattr(recorder_module.cv2, "VideoWriter", ReleaseFailsWriter)
    node = FakeNode("caller")
    recorder = VideoRecorder(node, "/camera", str(tmp_path / "out.mp4"))
    recorder.start()
    callback = node.subscriptions[0].callback
    callback(frame_msg(0))
    with pytest.raises(recorder_module.VideoWriterError, match="Could not close") as info:
        recorder.stop()
    assert isinstance(info.value.__cause__, cv2.error)
    assert recorder._writer is None
    assert node.subscriptions == [], "unsubscribe was skipped"
    callback(frame_msg(0))  # late frame: ignored, no new writer
    assert recorder._writer is None
    recorder.stop()
def test_all_stop_failures_are_raised_together(tmp_path, monkeypatch):
    class FailingWriter(ReleaseFailsWriter):
        def write(self, frame):
            raise cv2.error("disk full")
    class StuckNode(FakeNode):
        def destroy_subscription(self, sub):
            raise RuntimeError("unsubscribe failed")
    monkeypatch.setattr(recorder_module.cv2, "VideoWriter", FailingWriter)
    node = StuckNode("caller")
    recorder = VideoRecorder(node, "/camera", str(tmp_path / "out.mp4"))
    recorder.start()
    node.subscriptions[0].callback(frame_msg(0))
    with pytest.raises(ExceptionGroup) as info:
        recorder.stop()
    messages = [str(e) for e in info.value.exceptions]
    assert len(messages) == 3
    assert "Could not write" in messages[0]
    assert messages[1] == "unsubscribe failed"
    assert "Could not close" in messages[2]
    recorder.stop()
