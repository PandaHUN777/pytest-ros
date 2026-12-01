"""Stand-in for the ``ros2`` command-line tool.

Tests install this script as an executable named ``ros2`` at the front of
``PATH``. It records the arguments it received and then behaves according to
``FAKE_ROS2_MODE``:

- ``exit`` (default): exit immediately.
- ``sleep``: sleep until killed, with default signal handling.
- ``trap-term``: on SIGTERM, record ``term`` and exit 0.
- ``ignore-term``: on SIGTERM, record ``term`` and keep running.
- ``spawn-child``: start a sleeping child in the same process group.
- ``escape``: start a sleeping child in a new session, outside the group.

Environment variables used:

- ``FAKE_ROS2_RECORD``: file to append ``json.dumps(argv[1:])`` to.
- ``FAKE_ROS2_EVENTS``: file to append signal events to.
- ``FAKE_ROS2_READY``: file written as JSON ``{"pid": ..., "child": ...}``
  once signal handlers and children are set up.
"""

import json
import os
import signal
import subprocess
import sys
import time


def append(env_name, line):
    path = os.environ.get(env_name)
    if path:
        with open(path, "a") as f:
            f.write(line + "\n")


def main():
    append("FAKE_ROS2_RECORD", json.dumps(sys.argv[1:]))
    mode = os.environ.get("FAKE_ROS2_MODE", "exit")
    if mode == "exit":
        return 0

    child = None
    if mode == "trap-term":
        def on_term(signum, frame):
            append("FAKE_ROS2_EVENTS", "term")
            sys.exit(0)
        signal.signal(signal.SIGTERM, on_term)
    elif mode == "ignore-term":
        signal.signal(signal.SIGTERM, lambda signum, frame: append("FAKE_ROS2_EVENTS", "term"))
    elif mode in ("spawn-child", "escape"):
        child = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(120)"],
            start_new_session=(mode == "escape"),
        ).pid
    elif mode != "sleep":
        print(f"fake ros2: unknown FAKE_ROS2_MODE {mode!r}", file=sys.stderr)
        return 2

    ready = os.environ.get("FAKE_ROS2_READY")
    if ready:
        tmp = ready + ".tmp"
        with open(tmp, "w") as f:
            json.dump({"pid": os.getpid(), "child": child}, f)
        os.replace(tmp, ready)

    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        time.sleep(0.05)
    return 0


if __name__ == "__main__":
    sys.exit(main())
