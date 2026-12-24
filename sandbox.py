"""Resource limits and disposable-process execution for evidence parsers.

Linux production workers additionally use the container seccomp profile, dropped
capabilities, read-only root filesystem and disabled networking. Windows local
development uses a spawned disposable process; it is not a substitute for the
Linux production sandbox.
"""
import multiprocessing
import os
import signal
import threading
import time

try:
    import resource
except ImportError:  # Windows development hosts
    resource = None


class ParserTimeoutError(TimeoutError):
    """Raised when an evidence parser exceeds its wall-clock budget."""


def _positive_env(name, default):
    try:
        value = int(os.environ.get(name, str(default)))
    except (TypeError, ValueError):
        raise RuntimeError(f"{name} must be a positive integer")
    if value < 1:
        raise RuntimeError(f"{name} must be a positive integer")
    return value


def apply_worker_limits():
    """Apply hard OS limits before the worker starts accepting parser jobs."""
    if resource is None:
        raise RuntimeError("OS resource limits are unavailable; use the hardened Linux worker container")
    limits = (
        ("TRACEDF_WORKER_CPU_SECONDS", resource.RLIMIT_CPU, 300),
        ("TRACEDF_WORKER_MEMORY_BYTES", resource.RLIMIT_AS, 768 * 1024 * 1024),
        ("TRACEDF_WORKER_FILE_BYTES", resource.RLIMIT_FSIZE, 64 * 1024 * 1024),
        ("TRACEDF_WORKER_OPEN_FILES", resource.RLIMIT_NOFILE, 64),
    )
    applied = {}
    for env_name, limit_id, default in limits:
        value = _positive_env(env_name, default)
        hard = resource.getrlimit(limit_id)[1]
        if hard != resource.RLIM_INFINITY:
            value = min(value, hard)
        resource.setrlimit(limit_id, (value, value))
        applied[env_name] = value
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    return applied


def run_with_timeout(callable_, *args, timeout_seconds=None, **kwargs):
    """Run with a hard deadline; Windows uses a disposable process."""
    timeout = timeout_seconds or _positive_env("TRACEDF_PARSER_TIMEOUT_SECONDS", 120)
    if os.name == "nt":
        return run_in_parser_process(callable_, *args, timeout_seconds=timeout, **kwargs)
    if threading.current_thread() is not threading.main_thread() or not hasattr(signal, "SIGALRM"):
        raise RuntimeError("parser timeout enforcement requires the isolated worker main thread")

    previous_handler = signal.getsignal(signal.SIGALRM)

    def expired(_signum, _frame):
        raise ParserTimeoutError(f"parser exceeded the {timeout}-second time limit")

    previous_alarm = signal.alarm(0)
    signal.signal(signal.SIGALRM, expired)
    signal.alarm(timeout)
    try:
        return callable_(*args, **kwargs)
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous_handler)
        if previous_alarm:
            signal.alarm(previous_alarm)


def _parser_child(send_conn, payload):
    """Spawn-safe child entry point; payload uses cloudpickle for local callables."""
    try:
        import cloudpickle
        callable_, args, kwargs = cloudpickle.loads(payload)
        result = callable_(*args, **kwargs)
        send_conn.send((True, result))
    except BaseException as exc:
        try:
            send_conn.send((False, (type(exc).__name__, str(exc)[:1000])))
        except Exception:
            pass
    finally:
        send_conn.close()


def run_in_parser_process(callable_, *args, timeout_seconds=None, **kwargs):
    """Execute one parser in a disposable process with a parent-enforced deadline."""
    import cloudpickle

    timeout = timeout_seconds or _positive_env("TRACEDF_PARSER_TIMEOUT_SECONDS", 120)
    method = "fork" if os.name == "posix" and "fork" in multiprocessing.get_all_start_methods() else "spawn"
    context = multiprocessing.get_context(method)
    receive_conn, send_conn = context.Pipe(duplex=False)
    payload = cloudpickle.dumps((callable_, args, kwargs))
    process = context.Process(target=_parser_child, args=(send_conn, payload), daemon=True)
    deadline = time.monotonic() + timeout
    process.start()
    send_conn.close()
    try:
        if not receive_conn.poll(timeout):
            raise ParserTimeoutError(f"parser process exceeded the {timeout}-second hard deadline")
        try:
            ok, result = receive_conn.recv()
        except EOFError as exc:
            raise RuntimeError(
                f"parser process exited without a complete result (exit code {process.exitcode})"
            ) from exc
        process.join(max(0.0, deadline - time.monotonic()))
        if process.is_alive():
            raise ParserTimeoutError(f"parser process exceeded the {timeout}-second hard deadline")
        if not ok:
            error_name, message = result
            raise RuntimeError(f"isolated parser failed ({error_name}): {message}")
        return result
    finally:
        receive_conn.close()
        if process.is_alive():
            process.terminate()
            process.join(2)
        if process.is_alive() and hasattr(process, "kill"):
            process.kill()
            process.join()
        if process.pid is not None:
            process.close()
