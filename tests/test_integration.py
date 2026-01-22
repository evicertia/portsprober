"""Integration tests for the port listener checker.

These tests verify end-to-end functionality including:
- Actual TCP connections to ephemeral servers
- Atomic file writing
- CLI execution
"""

import socket
import socketserver
import sys
import threading
from io import StringIO
from pathlib import Path

import pytest

from src.checker import check_port, run_checks
from src.config import CheckConfig, load_config
from src.main import atomic_write, main
from src.metrics import render_metrics


class EphemeralTCPServer:
    """A simple TCP server for testing that listens on a random port."""

    def __init__(self):
        self.server = None
        self.thread = None
        self.port = None

    def start(self):
        """Start the server on a random available port."""
        # Use port 0 to let the OS assign a free port
        self.server = socketserver.TCPServer(("127.0.0.1", 0), socketserver.BaseRequestHandler)
        self.port = self.server.server_address[1]

        # Run server in a background thread
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.daemon = True
        self.thread.start()

    def stop(self):
        """Stop the server."""
        if self.server:
            self.server.shutdown()
            self.server.server_close()
        if self.thread:
            self.thread.join(timeout=1.0)


@pytest.fixture
def tcp_server():
    """Fixture that provides an ephemeral TCP server."""
    server = EphemeralTCPServer()
    server.start()
    yield server
    server.stop()


def find_unused_port():
    """Find a port that is very likely to be unused.

    We bind to port 0, get the assigned port, then close the socket.
    There's a small race condition but it's acceptable for testing.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    return port


class TestTCPServerCheck:
    """Tests using actual TCP connections."""

    def test_listening_port_returns_ok(self, tcp_server):
        """Test that a listening port returns OK."""
        result = check_port("tcp", tcp_server.port, timeout=1.0)

        assert result.ok is True
        assert result.err == ""
        assert result.port == tcp_server.port
        assert result.proto == "tcp"

    def test_closed_port_returns_refused(self):
        """Test that a closed port returns 'refused' error."""
        unused_port = find_unused_port()

        result = check_port("tcp", unused_port, timeout=1.0)

        assert result.ok is False
        assert result.err == "refused"
        assert result.port == unused_port


class TestAtomicWrite:
    """Tests for atomic file writing."""

    def test_atomic_write_creates_file(self, tmp_path):
        """Test that atomic_write creates the output file."""
        output_path = tmp_path / "output.prom"
        content = 'node_listen{proto="tcp",port="22",err=""} 0\n'

        atomic_write(output_path, content)

        assert output_path.exists()
        assert output_path.read_text() == content

    def test_atomic_write_no_partial_content(self, tmp_path):
        """Test that atomic_write doesn't leave partial content."""
        output_path = tmp_path / "output.prom"
        content = 'node_listen{proto="tcp",port="22",err=""} 0\n'

        atomic_write(output_path, content)

        # File should contain complete content
        assert output_path.read_text() == content

    def test_atomic_write_creates_parent_directories(self, tmp_path):
        """Test that atomic_write creates parent directories if needed."""
        output_path = tmp_path / "subdir" / "nested" / "output.prom"
        content = "test content"

        atomic_write(output_path, content)

        assert output_path.exists()
        assert output_path.read_text() == content

    def test_atomic_write_replaces_existing_file(self, tmp_path):
        """Test that atomic_write replaces an existing file."""
        output_path = tmp_path / "output.prom"
        output_path.write_text("old content")

        new_content = "new content"
        atomic_write(output_path, new_content)

        assert output_path.read_text() == new_content

    def test_no_temp_files_left_on_success(self, tmp_path):
        """Test that no temporary files are left after successful write."""
        output_path = tmp_path / "output.prom"
        content = "test content"

        atomic_write(output_path, content)

        # Only the output file should exist
        files = list(tmp_path.iterdir())
        assert len(files) == 1
        assert files[0] == output_path


class TestEndToEnd:
    """End-to-end integration tests."""

    def test_full_workflow_with_listening_port(self, tcp_server, tmp_path):
        """Test the full workflow: config -> check -> metrics."""
        # Create config file
        config_file = tmp_path / "ports.yml"
        config_file.write_text(
            f"""
checks:
  - proto: tcp
    port: {tcp_server.port}
"""
        )

        # Load config
        configs = load_config(config_file)
        assert len(configs) == 1

        # Run checks
        results = run_checks(configs, timeout=1.0)
        assert len(results) == 1
        assert results[0].ok is True

        # Render metrics
        output = render_metrics(results)
        assert f'port="{tcp_server.port}"' in output
        assert 'err=""' in output
        assert "} 0" in output

    def test_full_workflow_with_closed_port(self, tmp_path):
        """Test the full workflow with a closed port."""
        unused_port = find_unused_port()

        # Create config file
        config_file = tmp_path / "ports.yml"
        config_file.write_text(
            f"""
checks:
  - proto: tcp
    port: {unused_port}
"""
        )

        # Load config
        configs = load_config(config_file)

        # Run checks
        results = run_checks(configs, timeout=1.0)
        assert len(results) == 1
        assert results[0].ok is False
        assert results[0].err == "refused"

        # Render metrics
        output = render_metrics(results)
        assert f'port="{unused_port}"' in output
        assert 'err="refused"' in output
        assert "} 1" in output


class TestCLI:
    """Tests for CLI execution."""

    def test_cli_stdout_output(self, tcp_server, tmp_path, capsys):
        """Test CLI writes to stdout when no --output specified."""
        config_file = tmp_path / "ports.yml"
        config_file.write_text(
            f"""
checks:
  - proto: tcp
    port: {tcp_server.port}
"""
        )

        exit_code = main(["--config", str(config_file)])

        assert exit_code == 0
        captured = capsys.readouterr()
        assert f'port="{tcp_server.port}"' in captured.out
        assert 'err=""' in captured.out

    def test_cli_file_output(self, tcp_server, tmp_path):
        """Test CLI writes to file when --output specified."""
        config_file = tmp_path / "ports.yml"
        output_file = tmp_path / "output.prom"
        config_file.write_text(
            f"""
checks:
  - proto: tcp
    port: {tcp_server.port}
"""
        )

        exit_code = main(
            ["--config", str(config_file), "--output", str(output_file)]
        )

        assert exit_code == 0
        assert output_file.exists()
        content = output_file.read_text()
        assert f'port="{tcp_server.port}"' in content

    def test_cli_missing_config_file(self, tmp_path, capsys):
        """Test CLI returns error when config file is missing."""
        exit_code = main(["--config", str(tmp_path / "nonexistent.yml")])

        assert exit_code == 1
        captured = capsys.readouterr()
        assert "not found" in captured.err.lower()

    def test_cli_invalid_config(self, tmp_path, capsys):
        """Test CLI returns error when config is invalid."""
        config_file = tmp_path / "ports.yml"
        config_file.write_text(
            """
checks:
  - proto: invalid
    port: 22
"""
        )

        exit_code = main(["--config", str(config_file)])

        assert exit_code == 1
        captured = capsys.readouterr()
        assert "error" in captured.err.lower()

    def test_cli_verbose_mode(self, tcp_server, tmp_path, capsys):
        """Test CLI verbose mode logs to stderr."""
        config_file = tmp_path / "ports.yml"
        config_file.write_text(
            f"""
checks:
  - proto: tcp
    port: {tcp_server.port}
"""
        )

        exit_code = main(["--config", str(config_file), "--verbose"])

        assert exit_code == 0
        captured = capsys.readouterr()
        assert "Loading configuration" in captured.err
        assert "Running checks" in captured.err

    def test_cli_custom_timeout(self, tcp_server, tmp_path, capsys):
        """Test CLI accepts custom timeout."""
        config_file = tmp_path / "ports.yml"
        config_file.write_text(
            f"""
checks:
  - proto: tcp
    port: {tcp_server.port}
"""
        )

        exit_code = main(
            ["--config", str(config_file), "--timeout", "2.5", "--verbose"]
        )

        assert exit_code == 0
        captured = capsys.readouterr()
        assert "timeout=2.5s" in captured.err
