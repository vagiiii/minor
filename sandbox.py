"""OS resource and wall-clock limits for the isolated TRACE-DF worker.

These limits are defense in depth; the worker must also run in the hardened,
network-disabled container defined in compose.yaml. This module intentionally
does not claim a syscall/seccomp sandbox.
"""
import os
import signal
import threading
import multiprocessing

try:
    import resource
except ImportError:  # pragma: no cover - Windows development hosts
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
        raise RuntimeError("OS resource limits are unavailable; isolated worker startup refused")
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
    """Run one parser call with a SIGALRM wall-clock deadline (Linux worker)."""
    timeout = timeout_seconds or _positive_env("TRACEDF_PARSER_TIMEOUT_SECONDS", 120)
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


def _parser_child(send_conn, callable_, args, kwargs):
    try:
        send_conn.send((True, callable_(*args, **kwargs)))
    except BaseException as exc:
        send_conn.send((False, (type(exc).__name__, str(exc)[:1000])))
    finally:
        send_conn.close()


def run_in_parser_process(callable_, *args, timeout_seconds=None, **kwargs):
    """Execute a parser in a disposable forked process with a hard parent deadline.

    Drain the result pipe before joining: large parser results can exceed the OS
    pipe buffer, so joining first can deadlock a child blocked in send().
    """
    import time

    if os.name != "posix" or "fork" not in multiprocessing.get_all_start_methods():
        raise RuntimeError("per-parser process isolation requires the Linux worker runtime")
    timeout = timeout_seconds or _positive_env("TRACEDF_PARSER_TIMEOUT_SECONDS", 120)
    context = multiprocessing.get_context("fork")
    receive_conn, send_conn = context.Pipe(duplex=False)
    process = context.Process(target=_parser_child, args=(send_conn, callable_, args, kwargs), daemon=True)
    deadline = time.monotonic() + timeout
    process.start()
    send_conn.close()
    try:
        if not receive_conn.poll(timeout):
            raise ParserTimeoutError(f"parser process exceeded the {timeout}-second hard deadline")
        try:
            ok, payload = receive_conn.recv()
        except EOFError as exc:
            raise RuntimeError(f"parser process exited without a complete result (exit code {process.exitcode})") from exc
        remaining = max(0.0, deadline - time.monotonic())
        process.join(remaining)
        if process.is_alive():
            raise ParserTimeoutError(f"parser process exceeded the {timeout}-second hard deadline")
        if not ok:
            error_name, message = payload
            raise RuntimeError(f"isolated parser failed ({error_name}): {message}")
        return payload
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
