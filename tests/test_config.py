"""Unit tests for configuration loading and validation."""

import pytest

from src.config import CheckConfig, ConfigError, load_config


class TestLoadConfig:
    """Tests for load_config function."""

    def test_valid_config(self, tmp_path):
        """Test loading a valid configuration file."""
        config_file = tmp_path / "ports.yml"
        config_file.write_text(
            """
checks:
  - proto: tcp
    port: 22
  - proto: tcp
    port: 9100
"""
        )

        configs = load_config(config_file)

        assert len(configs) == 2
        assert configs[0] == CheckConfig(proto="tcp", port=22)
        assert configs[1] == CheckConfig(proto="tcp", port=9100)

    def test_valid_config_single_check(self, tmp_path):
        """Test loading a configuration with a single check."""
        config_file = tmp_path / "ports.yml"
        config_file.write_text(
            """
checks:
  - proto: tcp
    port: 443
"""
        )

        configs = load_config(config_file)

        assert len(configs) == 1
        assert configs[0] == CheckConfig(proto="tcp", port=443)

    def test_valid_port_boundary_min(self, tmp_path):
        """Test minimum valid port number (1)."""
        config_file = tmp_path / "ports.yml"
        config_file.write_text(
            """
checks:
  - proto: tcp
    port: 1
"""
        )

        configs = load_config(config_file)

        assert configs[0].port == 1

    def test_valid_port_boundary_max(self, tmp_path):
        """Test maximum valid port number (65535)."""
        config_file = tmp_path / "ports.yml"
        config_file.write_text(
            """
checks:
  - proto: tcp
    port: 65535
"""
        )

        configs = load_config(config_file)

        assert configs[0].port == 65535

    def test_file_not_found(self, tmp_path):
        """Test error when configuration file does not exist."""
        config_file = tmp_path / "nonexistent.yml"

        with pytest.raises(FileNotFoundError):
            load_config(config_file)

    def test_empty_file(self, tmp_path):
        """Test error when configuration file is empty."""
        config_file = tmp_path / "ports.yml"
        config_file.write_text("")

        with pytest.raises(ConfigError, match="Configuration file is empty"):
            load_config(config_file)

    def test_missing_checks_key(self, tmp_path):
        """Test error when 'checks' key is missing."""
        config_file = tmp_path / "ports.yml"
        config_file.write_text(
            """
ports:
  - proto: tcp
    port: 22
"""
        )

        with pytest.raises(ConfigError, match="must contain 'checks' key"):
            load_config(config_file)

    def test_checks_not_a_list(self, tmp_path):
        """Test error when 'checks' is not a list."""
        config_file = tmp_path / "ports.yml"
        config_file.write_text(
            """
checks:
  proto: tcp
  port: 22
"""
        )

        with pytest.raises(ConfigError, match="'checks' must be a list"):
            load_config(config_file)

    def test_empty_checks_list(self, tmp_path):
        """Test error when 'checks' list is empty."""
        config_file = tmp_path / "ports.yml"
        config_file.write_text(
            """
checks: []
"""
        )

        with pytest.raises(ConfigError, match="'checks' list cannot be empty"):
            load_config(config_file)

    def test_missing_proto(self, tmp_path):
        """Test error when 'proto' is missing."""
        config_file = tmp_path / "ports.yml"
        config_file.write_text(
            """
checks:
  - port: 22
"""
        )

        with pytest.raises(ConfigError, match="'proto' is required"):
            load_config(config_file)

    def test_missing_port(self, tmp_path):
        """Test error when 'port' is missing."""
        config_file = tmp_path / "ports.yml"
        config_file.write_text(
            """
checks:
  - proto: tcp
"""
        )

        with pytest.raises(ConfigError, match="'port' is required"):
            load_config(config_file)

    def test_invalid_proto_uppercase(self, tmp_path):
        """Test error when 'proto' is uppercase."""
        config_file = tmp_path / "ports.yml"
        config_file.write_text(
            """
checks:
  - proto: TCP
    port: 22
"""
        )

        with pytest.raises(ConfigError, match="'proto' must be 'tcp'"):
            load_config(config_file)

    def test_invalid_proto_udp(self, tmp_path):
        """Test error when 'proto' is 'udp' (not yet supported)."""
        config_file = tmp_path / "ports.yml"
        config_file.write_text(
            """
checks:
  - proto: udp
    port: 53
"""
        )

        with pytest.raises(ConfigError, match="'proto' must be 'tcp'"):
            load_config(config_file)

    def test_invalid_proto_type(self, tmp_path):
        """Test error when 'proto' is not a string."""
        config_file = tmp_path / "ports.yml"
        config_file.write_text(
            """
checks:
  - proto: 123
    port: 22
"""
        )

        with pytest.raises(ConfigError, match="'proto' must be a string"):
            load_config(config_file)

    def test_port_not_integer(self, tmp_path):
        """Test error when 'port' is not an integer."""
        config_file = tmp_path / "ports.yml"
        config_file.write_text(
            """
checks:
  - proto: tcp
    port: "22"
"""
        )

        with pytest.raises(ConfigError, match="'port' must be an integer"):
            load_config(config_file)

    def test_port_too_low(self, tmp_path):
        """Test error when 'port' is less than 1."""
        config_file = tmp_path / "ports.yml"
        config_file.write_text(
            """
checks:
  - proto: tcp
    port: 0
"""
        )

        with pytest.raises(ConfigError, match="'port' must be in range 1-65535"):
            load_config(config_file)

    def test_port_too_high(self, tmp_path):
        """Test error when 'port' is greater than 65535."""
        config_file = tmp_path / "ports.yml"
        config_file.write_text(
            """
checks:
  - proto: tcp
    port: 65536
"""
        )

        with pytest.raises(ConfigError, match="'port' must be in range 1-65535"):
            load_config(config_file)

    def test_port_negative(self, tmp_path):
        """Test error when 'port' is negative."""
        config_file = tmp_path / "ports.yml"
        config_file.write_text(
            """
checks:
  - proto: tcp
    port: -1
"""
        )

        with pytest.raises(ConfigError, match="'port' must be in range 1-65535"):
            load_config(config_file)

    def test_check_not_a_mapping(self, tmp_path):
        """Test error when a check is not a mapping."""
        config_file = tmp_path / "ports.yml"
        config_file.write_text(
            """
checks:
  - "tcp:22"
"""
        )

        with pytest.raises(ConfigError, match="must be a mapping"):
            load_config(config_file)

    def test_invalid_yaml(self, tmp_path):
        """Test error when YAML is malformed."""
        config_file = tmp_path / "ports.yml"
        config_file.write_text(
            """
checks:
  - proto: tcp
    port: 22
  invalid yaml here
"""
        )

        with pytest.raises(ConfigError, match="Failed to parse YAML"):
            load_config(config_file)

    def test_error_index_in_message(self, tmp_path):
        """Test that error messages include the check index."""
        config_file = tmp_path / "ports.yml"
        config_file.write_text(
            """
checks:
  - proto: tcp
    port: 22
  - proto: tcp
    port: 80
  - proto: tcp
"""
        )

        with pytest.raises(ConfigError, match="index 2"):
            load_config(config_file)
