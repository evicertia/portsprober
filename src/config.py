"""Configuration loading and validation for port checks.

This module handles loading the YAML configuration file and validating
that all check definitions meet the required schema.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class CheckConfig:
    """Configuration for a single port check.

    Attributes:
        proto: Protocol to check. Currently only "tcp" is supported.
        port: Port number to check (1-65535).
    """

    proto: str
    port: int


class ConfigError(Exception):
    """Raised when configuration is invalid."""

    pass


def _validate_check(check: Any, index: int) -> CheckConfig:
    """Validate a single check definition and return a CheckConfig.

    Args:
        check: The raw check definition from YAML.
        index: The index of this check in the list (for error messages).

    Returns:
        A validated CheckConfig instance.

    Raises:
        ConfigError: If the check definition is invalid.
    """
    if not isinstance(check, dict):
        raise ConfigError(f"Check at index {index}: must be a mapping, got {type(check).__name__}")

    # Validate proto
    if "proto" not in check:
        raise ConfigError(f"Check at index {index}: 'proto' is required")

    proto = check["proto"]
    if not isinstance(proto, str):
        raise ConfigError(f"Check at index {index}: 'proto' must be a string, got {type(proto).__name__}")

    if proto != "tcp":
        raise ConfigError(
            f"Check at index {index}: 'proto' must be 'tcp' (lowercase), got '{proto}'"
        )

    # Validate port
    if "port" not in check:
        raise ConfigError(f"Check at index {index}: 'port' is required")

    port = check["port"]
    if not isinstance(port, int) or isinstance(port, bool):
        raise ConfigError(f"Check at index {index}: 'port' must be an integer, got {type(port).__name__}")

    if not (1 <= port <= 65535):
        raise ConfigError(f"Check at index {index}: 'port' must be in range 1-65535, got {port}")

    return CheckConfig(proto=proto, port=port)


def load_config(path: str | Path) -> list[CheckConfig]:
    """Load and validate configuration from a YAML file.

    The configuration file must have the following structure:

        checks:
          - proto: tcp
            port: 22
          - proto: tcp
            port: 9100

    Args:
        path: Path to the YAML configuration file.

    Returns:
        A list of validated CheckConfig instances.

    Raises:
        ConfigError: If the configuration file is invalid or cannot be read.
        FileNotFoundError: If the configuration file does not exist.
    """
    path = Path(path)

    try:
        content = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise
    except OSError as e:
        raise ConfigError(f"Failed to read configuration file: {e}") from e

    try:
        data = yaml.safe_load(content)
    except yaml.YAMLError as e:
        raise ConfigError(f"Failed to parse YAML: {e}") from e

    if data is None:
        raise ConfigError("Configuration file is empty")

    if not isinstance(data, dict):
        raise ConfigError(f"Configuration must be a mapping, got {type(data).__name__}")

    if "checks" not in data:
        raise ConfigError("Configuration must contain 'checks' key")

    checks = data["checks"]
    if not isinstance(checks, list):
        raise ConfigError(f"'checks' must be a list, got {type(checks).__name__}")

    if len(checks) == 0:
        raise ConfigError("'checks' list cannot be empty")

    return [_validate_check(check, i) for i, check in enumerate(checks)]
