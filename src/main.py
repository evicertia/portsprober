"""CLI entrypoint for the port listener checker.

This module provides the command-line interface for running port checks
and generating Prometheus metrics for node-exporter's textfile collector.
"""

import argparse
import os
import sys
import tempfile
from pathlib import Path

from .checker import run_checks
from .config import ConfigError, load_config
from .metrics import render_metrics


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments.

    Args:
        argv: Command-line arguments. If None, uses sys.argv[1:].

    Returns:
        Parsed arguments namespace.
    """
    parser = argparse.ArgumentParser(
        prog="node-listen-exporter",
        description=(
            "Check if configured ports are listening on localhost and "
            "generate Prometheus metrics for node-exporter textfile collector."
        ),
    )

    parser.add_argument(
        "-c",
        "--config",
        type=str,
        default="config/ports.yml",
        help="Path to YAML configuration file (default: config/ports.yml)",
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
