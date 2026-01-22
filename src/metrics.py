"""Prometheus metrics rendering.

This module handles rendering check results as Prometheus text exposition
format metrics, suitable for node-exporter's textfile collector.
"""

from .checker import CheckResult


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
