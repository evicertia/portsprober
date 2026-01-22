"""Unit tests for port checking logic."""

import errno
import socket
from unittest.mock import MagicMock, patch

import pytest

from src.checker import CheckResult, check_port, normalize_error, run_checks
from src.config import CheckConfig


class TestNormalizeError:
    """Tests for normalize_error function."""

    def test_connection_refused(self):
        """Test that ConnectionRefusedError maps to 'refused'."""
        exc = ConnectionRefusedError("Connection refused")
        assert normalize_error(exc) == "refused"

    def test_socket_timeout(self):
        """Test that socket.timeout maps to 'timeout'."""
        exc = socket.timeout("timed out")
        assert normalize_error(exc) == "timeout"

    def test_timeout_error(self):
        """Test that TimeoutError maps to 'timeout'."""
        exc = TimeoutError("timed out")
        assert normalize_error(exc) == "timeout"

    def test_network_unreachable(self):
        """Test that ENETUNREACH maps to 'unreachable'."""
        exc = OSError(errno.ENETUNREACH, "Network is unreachable")
        assert normalize_error(exc) == "unreachable"

    def test_host_unreachable(self):
        """Test that EHOSTUNREACH maps to 'unreachable'."""
        exc = OSError(errno.EHOSTUNREACH, "Host is unreachable")
        assert normalize_error(exc) == "unreachable"

    def test_oserror_connection_refused(self):
        """Test that OSError with ECONNREFUSED maps to 'refused'."""
        exc = OSError(errno.ECONNREFUSED, "Connection refused")
        assert normalize_error(exc) == "refused"

    def test_oserror_etimedout(self):
        """Test that OSError with ETIMEDOUT maps to 'timeout'."""
        exc = OSError(errno.ETIMEDOUT, "Connection timed out")
        assert normalize_error(exc) == "timeout"

    def test_oserror_other(self):
        """Test that other OSError maps to 'error'."""
        exc = OSError(errno.ENOENT, "No such file")
        assert normalize_error(exc) == "error"

    def test_generic_exception(self):
        """Test that generic exceptions map to 'error'."""
        exc = Exception("Something went wrong")
        assert normalize_error(exc) == "error"

    def test_value_error(self):
        """Test that ValueError maps to 'error'."""
        exc = ValueError("Invalid value")
        assert normalize_error(exc) == "error"


class TestCheckPort:
    """Tests for check_port function."""

    def test_unsupported_protocol(self):
        """Test that unsupported protocols return an error."""
        result = check_port("udp", 53, 1.0)

        assert result == CheckResult(
            proto="udp",
            port=53,
            ok=False,
            err="unsupported_proto",
        )

    @patch("src.checker.socket.create_connection")
    def test_successful_connection(self, mock_create_connection):
        """Test successful TCP connection."""
        mock_socket = MagicMock()
        mock_create_connection.return_value = mock_socket

        result = check_port("tcp", 22, 1.0)

        assert result == CheckResult(proto="tcp", port=22, ok=True, err="")
        mock_create_connection.assert_called_once_with(("127.0.0.1", 22), timeout=1.0)
        mock_socket.close.assert_called_once()

    @patch("src.checker.socket.create_connection")
    def test_connection_refused(self, mock_create_connection):
        """Test connection refused error."""
        mock_create_connection.side_effect = ConnectionRefusedError("refused")

        result = check_port("tcp", 12345, 1.0)

        assert result == CheckResult(proto="tcp", port=12345, ok=False, err="refused")

    @patch("src.checker.socket.create_connection")
    def test_connection_timeout(self, mock_create_connection):
        """Test connection timeout error."""
        mock_create_connection.side_effect = socket.timeout("timed out")

        result = check_port("tcp", 12345, 1.0)

        assert result == CheckResult(proto="tcp", port=12345, ok=False, err="timeout")

    @patch("src.checker.socket.create_connection")
    def test_timeout_passed_to_socket(self, mock_create_connection):
        """Test that timeout parameter is passed to socket."""
        mock_socket = MagicMock()
        mock_create_connection.return_value = mock_socket

        check_port("tcp", 22, 2.5)

        mock_create_connection.assert_called_once_with(("127.0.0.1", 22), timeout=2.5)


class TestRunChecks:
    """Tests for run_checks function."""

    @patch("src.checker.check_port")
    def test_run_multiple_checks(self, mock_check_port):
        """Test running checks for multiple configurations."""
        mock_check_port.side_effect = [
            CheckResult(proto="tcp", port=22, ok=True, err=""),
            CheckResult(proto="tcp", port=80, ok=False, err="refused"),
        ]

        configs = [
            CheckConfig(proto="tcp", port=22),
            CheckConfig(proto="tcp", port=80),
        ]

        results = run_checks(configs, timeout=1.0)

        assert len(results) == 2
        assert results[0] == CheckResult(proto="tcp", port=22, ok=True, err="")
        assert results[1] == CheckResult(proto="tcp", port=80, ok=False, err="refused")

    @patch("src.checker.check_port")
    def test_timeout_passed_to_all_checks(self, mock_check_port):
        """Test that timeout is passed to all checks."""
        mock_check_port.return_value = CheckResult(
            proto="tcp", port=22, ok=True, err=""
        )

        configs = [
            CheckConfig(proto="tcp", port=22),
            CheckConfig(proto="tcp", port=80),
        ]

        run_checks(configs, timeout=3.0)

        assert mock_check_port.call_count == 2
        for call in mock_check_port.call_args_list:
            assert call[0][2] == 3.0  # timeout argument

    def test_empty_configs(self):
        """Test running checks with empty configuration list."""
        results = run_checks([], timeout=1.0)

        assert results == []
