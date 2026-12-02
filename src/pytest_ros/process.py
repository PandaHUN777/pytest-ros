import shlex
import signal
import subprocess
import time
import uuid
import os
import psutil

DEFAULT_GRACE_PERIOD = 5.0
_POLL_INTERVAL = 0.05


class ManagedProcess(subprocess.Popen):
    """A ``Popen`` whose context manager stops the process instead of waiting for it.

    Leaving ``with proc:`` calls ``manager.stop_process(proc)``, which sends
    ``SIGTERM`` to the process group, escalates to ``SIGKILL`` after the grace
    period, and reaps the process.
    """
    _manager = None

    def __exit__(self, exc_type, value, traceback):
        try:
            if self._manager is not None:
                self._manager.stop_process(self)
        finally:
            super().__exit__(exc_type, value, traceback)


def _signal_group(pgid, sig):
    try:
        os.killpg(pgid, sig)
    except (ProcessLookupError, PermissionError):
        pass


def _pgid(pid):
    try:
        return os.getpgid(pid)
    except (ProcessLookupError, PermissionError):
        return None


def _group_alive(pgid):
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


class MultiProcessManager:
    """
    A utility class to manage multiple processes in a pytest session,
    ensuring that all processes are properly terminated at the end of the session.

    ``grace_period`` is how many seconds cleanup waits after ``SIGTERM``
    before it sends ``SIGKILL``.
    """
    def __init__(self, tag="PYTEST_MULTIPROC_ID", grace_period=DEFAULT_GRACE_PERIOD):
        self.tag = tag
        self.session_id = str(uuid.uuid4())
        self.grace_period = grace_period
        self.processes = []

    def runner(self, cmd):
        """Start ``cmd`` (a sequence of arguments) without a shell, in its own process group."""
        if isinstance(cmd, (str, bytes)):
            raise TypeError("cmd must be a sequence of arguments, not a string")
        cmd = [os.fspath(arg) for arg in cmd]
        # Inject the tag into the environment
        env = os.environ.copy()
        env[self.tag] = self.session_id
        # start_new_session calls setsid() in the child, so the process
        # leads its own process group and its pgid equals its pid.
        proc = ManagedProcess(
            cmd,
            env=env,
            start_new_session=True,
            shell=False,
        )
        proc._manager = self
        self.processes.append(proc)
        return proc

    def stop_process(self, proc, grace_period=None):
        """Stop a process group: SIGTERM, wait up to ``grace_period`` seconds, then SIGKILL.

        The direct child is reaped and removed from tracking. Calling this on a
        process that already exited, or calling it twice, is safe.
        """
        self._stop([proc], [], grace_period)

    def terminate_all(self, grace_period=None):
        """Stop every tracked process group and every process tagged with this session ID."""
        self._stop(list(self.processes), self._tagged_processes(), grace_period)

    def _tagged_processes(self):
        own = os.getpid()
        found = []
        for p in psutil.process_iter(['environ']):
            try:
                env = p.info.get('environ')
                if p.pid != own and env and env.get(self.tag) == self.session_id:
                    found.append(p)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return found

    def _stop(self, procs, tagged, grace_period):
        if grace_period is None:
            grace_period = self.grace_period
        # Only signal groups whose leader has not been reaped yet. Until it is
        # reaped, its pid (and so the pgid) cannot be reused by another process.
        groups = [p.pid for p in procs if p.returncode is None]
        # killpg() already reaches tagged processes inside those groups, so
        # signalling them individually as well would deliver every signal twice.
        tagged = [p for p in tagged if _pgid(p.pid) not in groups]

        def send(sig):
            for pgid in groups:
                _signal_group(pgid, sig)
            for p in tagged:
                try:
                    p.send_signal(sig)
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass

        def alive():
            for p in procs:
                p.poll()
            for p in tagged:
                try:
                    if p.is_running() and p.status() != psutil.STATUS_ZOMBIE:
                        return True
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass
            return any(p.returncode is None for p in procs) or any(_group_alive(g) for g in groups)

        send(signal.SIGTERM)
        deadline = time.monotonic() + grace_period
        while alive() and time.monotonic() < deadline:
            time.sleep(_POLL_INTERVAL)
        if alive():
            send(signal.SIGKILL)
        for p in procs:
            p.wait()
            if p in self.processes:
                self.processes.remove(p)
class ROSProcessManager(MultiProcessManager):
    """
    A specialized context manager for managing ROS processes, ensuring that all ROS nodes
    launched during the pytest session are properly terminated at the end of the session.
    
    Manages ROS 2 launch files.

    Example:
        .. code-block:: python

            with orch.launch(package_name='my_package', launch_file='my_launch.py', arguments=['arg1:=value1']):
                ...  # Run tests that depend on the launched ROS nodes

    Leaving the ``with`` block stops the launch (see ``stop_process``).
    """
    def __init__(self, grace_period=DEFAULT_GRACE_PERIOD):
        super().__init__(tag="ROS_SESSION_ID", grace_period=grace_period)

    def launch(self, package_name, launch_file, arguments=None):
        """
        Launches a ROS 2 launch file.
        
        Returns a context manager that can be used to manage the lifecycle of the launched processes.

        Example: orch.launch(arguments=['arg1:=value1', 'arg2:=value2'])
        """
        cmd = ["ros2", "launch", package_name, launch_file]
        if arguments:
            cmd.extend(arguments)

        print(f"Launching ROS with command: {shlex.join(cmd)}")
        
        return self.runner(cmd)
    

    def run(self, package_name, run_process, arguments=None):
        """        
        Returns a context manager that can be used to manage the lifecycle of the run process.

        Example: orch.run(package_name='my_package', run_process='my_run.py', arguments=['arg1:=value1', 'arg2:=value2'])
        """
        cmd = ["ros2", "run", package_name, run_process]
        if arguments:
            cmd.extend(arguments)
        
        return self.runner(cmd)
    