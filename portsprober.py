#!/usr/bin/env python3
"""portsprober - Prometheus metrics for local port listening status.

A single-file Python script that generates Prometheus textfile collector
metrics for node-exporter, indicating whether specific ports on the local
node are in LISTEN state.

Requires: Python 3.11+ (no external dependencies)

Usage:
    python portsprober.py -c config/ports.toml              # output to stdout
    python portsprober.py -c config/ports.toml -o out.prom  # output to file
    python portsprober.py -c config/ports.toml -v           # verbose mode
    python portsprober.py -c config/ports.toml -t 2.0       # custom timeout

Metric format:
    node_listen{proto="tcp",port="22",err=""} 0       # Port is listening (OK)
    node_listen{proto="tcp",port="9100",err="refused"} 1  # Error
"""

from __future__ import annotations

import argparse
import errno
import os
import socket
import sys
import tempfile
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any


# =============================================================================
# Data Classes
# =============================================================================


@dataclass(frozen=True)
class CheckConfig:
    """Configuration for a single port check.

    Attributes:
        proto: Protocol to check. Currently only "tcp" is supported.
        port: Port number to check (1-65535).
    """

    proto: str
    port: int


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


# =============================================================================
# Configuration Loading (TOML)
# =============================================================================


class ConfigError(Exception):
    """Raised when configuration is invalid."""

    pass


def _validate_check(check: Any, index: int) -> CheckConfig:
    """Validate a single check definition and return a CheckConfig.

    Args:
        check: The raw check definition from TOML.
        index: The index of this check in the list (for error messages).

    Returns:
        A validated CheckConfig instance.

    Raises:
        ConfigError: If the check definition is invalid.
    """
    if not isinstance(check, dict):
        raise ConfigError(
            f"Check at index {index}: must be a mapping, got {type(check).__name__}"
        )

    # Validate proto
    if "proto" not in check:
        raise ConfigError(f"Check at index {index}: 'proto' is required")

    proto = check["proto"]
    if not isinstance(proto, str):
        raise ConfigError(
            f"Check at index {index}: 'proto' must be a string, got {type(proto).__name__}"
        )

    if proto != "tcp":
        raise ConfigError(
            f"Check at index {index}: 'proto' must be 'tcp' (lowercase), got '{proto}'"
        )

    # Validate port
    if "port" not in check:
        raise ConfigError(f"Check at index {index}: 'port' is required")

    port = check["port"]
    if not isinstance(port, int) or isinstance(port, bool):
        raise ConfigError(
            f"Check at index {index}: 'port' must be an integer, got {type(port).__name__}"
        )

    if not (1 <= port <= 65535):
        raise ConfigError(
            f"Check at index {index}: 'port' must be in range 1-65535, got {port}"
        )

    return CheckConfig(proto=proto, port=port)


def load_config(path: str | Path) -> list[CheckConfig]:
    """Load and validate configuration from a TOML file.

    The configuration file must have the following structure:

        [[check]]
        proto = "tcp"
        port = 22

        [[check]]
        proto = "tcp"
        port = 9100

    Args:
        path: Path to the TOML configuration file.

    Returns:
        A list of validated CheckConfig instances.

    Raises:
        ConfigError: If the configuration file is invalid or cannot be read.
        FileNotFoundError: If the configuration file does not exist.
    """
    path = Path(path)

    try:
        with path.open("rb") as f:
            data = tomllib.load(f)
    except FileNotFoundError:
        raise
    except OSError as e:
        raise ConfigError(f"Failed to read configuration file: {e}") from e
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"Failed to parse TOML: {e}") from e

    if not data:
        raise ConfigError("Configuration file is empty")

    if "check" not in data:
        raise ConfigError("Configuration must contain '[[check]]' entries")

    checks = data["check"]
    if not isinstance(checks, list):
        raise ConfigError(f"'check' must be an array of tables, got {type(checks).__name__}")

    if len(checks) == 0:
        raise ConfigError("'check' list cannot be empty")

    return [_validate_check(check, i) for i, check in enumerate(checks)]


# =============================================================================
# Port Checking Logic
# =============================================================================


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


# =============================================================================
# Prometheus Metrics Rendering
# =============================================================================


def escape_label_value(value: str) -> str:
    """Escape a string for use as a Prometheus label value.

    According to the Prometheus exposition format specification,
    label values must have the following characters escaped:
    - Backslash (\\) -> \\\\
    - Double quote (") -> \\"
    - Newline (\\n) -> \\n

    Args:
        value: The raw string to escape.

    Returns:
        The escaped string safe for use in a Prometheus label.
    """
    # Order matters: escape backslashes first to avoid double-escaping
    value = value.replace("\\", "\\\\")
    value = value.replace('"', '\\"')
    value = value.replace("\n", "\\n")
    return value


def render_metric_line(result: CheckResult) -> str:
    """Render a single check result as a Prometheus metric line.

    Format:
        node_listen{proto="<proto>",port="<port>",err="<err>"} <value>

    Where:
        - value is 0 if ok (port is listening)
        - value is 1 if not ok (error occurred)

    Args:
        result: The check result to render.

    Returns:
        A single line of Prometheus text exposition format.
    """
    proto = escape_label_value(result.proto)
    port = escape_label_value(str(result.port))
    err = escape_label_value(result.err)
    value = 0 if result.ok else 1

    return f'node_listen{{proto="{proto}",port="{port}",err="{err}"}} {value}'


def render_metrics(results: list[CheckResult]) -> str:
    """Render all check results as Prometheus metrics.

    Results are sorted by (proto, port) to ensure stable, deterministic
    output regardless of input order.

    Args:
        results: List of check results to render.

    Returns:
        Complete Prometheus text exposition format output with
        trailing newline.
    """
    if not results:
        return ""

    # Sort by proto, then by port for stable ordering
    sorted_results = sorted(results, key=lambda r: (r.proto, r.port))

    lines = [render_metric_line(result) for result in sorted_results]

    # Prometheus text format requires a trailing newline
    return "\n".join(lines) + "\n"


# =============================================================================
# CLI and Main Entry Point
# =============================================================================


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments.

    Args:
        argv: Command-line arguments. If None, uses sys.argv[1:].

    Returns:
        Parsed arguments namespace.
    """
    parser = argparse.ArgumentParser(
        prog="portsprober",
        description=(
            "Check if configured ports are listening on localhost and "
            "generate Prometheus metrics for node-exporter textfile collector."
        ),
    )

    parser.add_argument(
        "-c",
        "--config",
        type=str,
        default="config/ports.toml",
        help="Path to TOML configuration file (default: config/ports.toml)",
    )

    parser.add_argument(
        "-o",
        "--output",
        type=str,
        default=None,
        help=(
            "Path to output .prom file. If not specified, metrics are "
            "written to stdout. When specified, uses atomic write."
        ),
    )

    parser.add_argument(
        "-t",
        "--timeout",
        type=float,
        default=1.0,
        help="Connection timeout in seconds (default: 1.0)",
    )

    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable verbose logging to stderr",
    )

    return parser.parse_args(argv)


def log(message: str, verbose: bool) -> None:
    """Log a message to stderr if verbose mode is enabled.

    Args:
        message: The message to log.
        verbose: Whether verbose mode is enabled.
    """
    if verbose:
        print(message, file=sys.stderr)


def atomic_write(path: Path, content: str) -> None:
    """Write content to a file atomically.

    This writes to a temporary file in the same directory, then renames
    it to the final path. This ensures that readers never see partial
    content.

    Args:
        path: The final destination path.
        content: The content to write.

    Raises:
        OSError: If the write or rename fails.
    """
    # Create temp file in same directory to ensure atomic rename works
    # (rename across filesystems is not atomic)
    parent = path.parent
    parent.mkdir(parents=True, exist_ok=True)

    # Use a predictable but unique temp filename
    fd, tmp_path = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=parent,
    )

    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
        # Atomic rename
        os.rename(tmp_path, path)
    except Exception:
        # Clean up temp file on error
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def main(argv: list[str] | None = None) -> int:
    """Main entry point for the CLI.

    Args:
        argv: Command-line arguments. If None, uses sys.argv[1:].

    Returns:
        Exit code: 0 for success, non-zero for errors.
    """
    args = parse_args(argv)

    log(f"Loading configuration from: {args.config}", args.verbose)

    # Load and validate configuration
    try:
        configs = load_config(args.config)
    except FileNotFoundError:
        print(f"Error: Configuration file not found: {args.config}", file=sys.stderr)
        return 1
    except ConfigError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    log(f"Loaded {len(configs)} check(s)", args.verbose)

    # Run checks
    log(f"Running checks with timeout={args.timeout}s", args.verbose)
    results = run_checks(configs, args.timeout)

    # Count successes and failures for logging
    ok_count = sum(1 for r in results if r.ok)
    err_count = len(results) - ok_count
    log(f"Results: {ok_count} OK, {err_count} ERROR", args.verbose)

    # Render metrics
    output = render_metrics(results)

    # Write output
    if args.output is None:
        # Write to stdout
        sys.stdout.write(output)
    else:
        # Atomic write to file
        output_path = Path(args.output)
        log(f"Writing metrics to: {output_path}", args.verbose)
        try:
            atomic_write(output_path, output)
        except OSError as e:
            print(f"Error: Failed to write output file: {e}", file=sys.stderr)
            return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
