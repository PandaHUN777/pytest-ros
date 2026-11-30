# Agent instructions

## Public-facing content

`README.md`, docstrings, and anything else published to PyPI or GitHub are read by users with their own setups. Write them for a typical ROS 2 user, not for the maintainer's machine.

- Use standard tooling in user instructions: `python3 -m venv` and `pip`. Don't use `uv`, `pyenv`, distrobox, or other personal tools unless the project itself requires them.
- Don't include details from the maintainer's environment (OS, paths, shell setup, local tool preferences).
- Agent or editor rules about the local environment (for example "use uv") apply to commands you run while working, not to documentation you write.
