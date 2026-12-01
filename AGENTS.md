# Agent instructions

## Public-facing content

`README.md`, docstrings, and anything else published to PyPI or GitHub are read by users with their own setups. Write them for a typical ROS 2 user, not for the maintainer's machine.

- Use standard tooling in user instructions: `python3 -m venv` and `pip`. Don't use `uv`, `pyenv`, distrobox, or other personal tools unless the project itself requires them.
- Don't include details from the maintainer's environment (OS, paths, shell setup, local tool preferences).
- Agent or editor rules about the local environment (for example "use uv") apply to commands you run while working, not to documentation you write.

## Architecture

Keep monitoring functionality decoupled from the `pytest` runner and other subsystems so it can be used standalone or extracted later:

- Core monitoring modules must not depend on `pytest` (e.g., no `pytest.fail()`, `pytest.skip()`, or fixture/marker assumptions). Signal outcomes via return values, exceptions, or logging.
- Keep `pytest` integration (fixtures, markers, hooks, test reporting) isolated in the plugin layer.
- Avoid tight coupling between monitoring, process management, and recording; pass explicit interfaces (such as an `rclpy` node) rather than importing across modules.
