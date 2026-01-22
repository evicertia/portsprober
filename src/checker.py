"""Port checking logic for TCP connections.

This module provides functionality to check whether specific ports are
listening on the local host by attempting TCP connections.
"""

import errno
import socket
from dataclasses import dataclass

from .config import CheckConfig


@dataclass(frozen=True)
class CheckResult:
    """Result of a port check.

    Attributes:
        proto: Protocol that was checked.
        port: Port number that was checked.
        ok: True if the port is listening, False otherwise.
        err: Empty string if ok, otherwise a normalized error string.
    """

    proto: str
    port: int
    ok: bool
    err: str


def normalize_error(exc: Exception) -> str:
    """Normalize an exception to a stable, short error string.

    This function maps various socket/OS exceptions to consistent,
    stable strings suitable for use as Prometheus label values.

    Args:
        exc: The exception that occurred during the check.

    Returns:
        A normalized error string:
        - "refused" for connection refused errors
        - "timeout" for timeout errors
        - "unreachable" for network unreachable errors
        - "error" for other/unknown errors
    """
    if isinstance(exc, ConnectionRefusedError):
        return "refused"

    if isinstance(exc, (socket.timeout, TimeoutError)):
        return "timeout"

    if isinstance(exc, OSError):
        # Map specific errno values to error strings
        if exc.errno == errno.ENETUNREACH:
            return "unreachable"
        if exc.errno == errno.EHOSTUNREACH:
            return "unreachable"
        if exc.errno == errno.ECONNREFUSED:
            return "refused"
        if exc.errno == errno.ETIMEDOUT:
            return "timeout"
        # For other OSError types, return generic error
        return "error"

    # Fallback for unexpected exception types
    return "error"


def check_port(proto: str, port: int, timeout: float) -> CheckResult:
    """Check if a port is listening on localhost.

    For TCP, this attempts to establish a connection to 127.0.0.1:port.
    A successful connection indicates the port is listening.

    Args:
        proto: Protocol to check. Currently only "tcp" is supported.
        port: Port number to check (1-65535).
        timeout: Connection timeout in seconds.

    Returns:
        A CheckResult indicating whether the port is listening.

    Note:
        This is a connection-based check, which is a practical proxy for
        determining if a port is in LISTEN state. It does not directly
        query the kernel's socket state.
    """
    if proto != "tcp":
        return CheckResult(
            proto=proto,
            port=port,
            ok=False,
            err="unsupported_proto",
        )

    try:
        # Attempt to connect to the port on localhost
        sock = socket.create_connection(("127.0.0.1", port), timeout=timeout)
        sock.close()
        return CheckResult(proto=proto, port=port, ok=True, err="")
    except Exception as exc:
        return CheckResult(
            proto=proto,
            port=port,
            ok=False,
            err=normalize_error(exc),
        )


def run_checks(configs: list[CheckConfig], timeout: float) -> list[CheckResult]:
    """Run port checks for all configurations.

    Args:
        configs: List of port check configurations.
        timeout: Connection timeout in seconds for each check.

    Returns:
        A list of CheckResult instances, one for each configuration.
    """
    return [check_port(config.proto, config.port, timeout) for config in configs]
