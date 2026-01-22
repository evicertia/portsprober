"""Unit tests for Prometheus metrics rendering."""

import pytest

from src.checker import CheckResult
from src.metrics import escape_label_value, render_metric_line, render_metrics


class TestEscapeLabelValue:
    """Tests for escape_label_value function."""

    def test_no_escaping_needed(self):
        """Test string that needs no escaping."""
        assert escape_label_value("simple") == "simple"

    def test_escape_backslash(self):
        """Test escaping backslash."""
        assert escape_label_value("back\\slash") == "back\\\\slash"

    def test_escape_double_quote(self):
        """Test escaping double quotes."""
        assert escape_label_value('with"quote') == 'with\\"quote'

    def test_escape_newline(self):
        """Test escaping newline."""
        assert escape_label_value("line1\nline2") == "line1\\nline2"

    def test_escape_multiple_characters(self):
        """Test escaping multiple special characters."""
        assert escape_label_value('a\\b"c\nd') == 'a\\\\b\\"c\\nd'

    def test_empty_string(self):
        """Test empty string."""
        assert escape_label_value("") == ""

    def test_only_special_characters(self):
        """Test string with only special characters."""
        assert escape_label_value('\\"\\n') == '\\\\\\"\\\\n'

    def test_escape_order_matters(self):
        """Test that backslash is escaped first to avoid double-escaping."""
        # If we have \n (backslash-n, not newline), it should become \\n
        # not be confused with an actual newline
        input_str = "\\n"  # This is backslash followed by n
        expected = "\\\\n"  # Should become double-backslash followed by n
        assert escape_label_value(input_str) == expected


class TestRenderMetricLine:
    """Tests for render_metric_line function."""

    def test_ok_result(self):
        """Test rendering an OK result."""
        result = CheckResult(proto="tcp", port=22, ok=True, err="")

        line = render_metric_line(result)

        assert line == 'node_listen{proto="tcp",port="22",err=""} 0'

    def test_error_result(self):
        """Test rendering an error result."""
        result = CheckResult(proto="tcp", port=80, ok=False, err="refused")

        line = render_metric_line(result)

        assert line == 'node_listen{proto="tcp",port="80",err="refused"} 1'

    def test_timeout_error(self):
        """Test rendering a timeout error."""
        result = CheckResult(proto="tcp", port=443, ok=False, err="timeout")

        line = render_metric_line(result)

        assert line == 'node_listen{proto="tcp",port="443",err="timeout"} 1'

    def test_escaping_in_labels(self):
        """Test that label values are properly escaped."""
        # This is an edge case - error messages shouldn't normally contain
        # these characters, but we test the escaping anyway
        result = CheckResult(proto="tcp", port=22, ok=False, err='test"error')

        line = render_metric_line(result)

        assert line == 'node_listen{proto="tcp",port="22",err="test\\"error"} 1'


class TestRenderMetrics:
    """Tests for render_metrics function."""

    def test_empty_results(self):
        """Test rendering empty results list."""
        output = render_metrics([])

        assert output == ""

    def test_single_result(self):
        """Test rendering a single result."""
        results = [CheckResult(proto="tcp", port=22, ok=True, err="")]

        output = render_metrics(results)

        assert output == 'node_listen{proto="tcp",port="22",err=""} 0\n'

    def test_multiple_results(self):
        """Test rendering multiple results."""
        results = [
            CheckResult(proto="tcp", port=22, ok=True, err=""),
            CheckResult(proto="tcp", port=80, ok=False, err="refused"),
        ]

        output = render_metrics(results)

        expected = (
            'node_listen{proto="tcp",port="22",err=""} 0\n'
            'node_listen{proto="tcp",port="80",err="refused"} 1\n'
        )
        assert output == expected

    def test_stable_ordering_by_port(self):
        """Test that output is sorted by port."""
        results = [
            CheckResult(proto="tcp", port=443, ok=True, err=""),
            CheckResult(proto="tcp", port=22, ok=True, err=""),
            CheckResult(proto="tcp", port=80, ok=True, err=""),
        ]

        output = render_metrics(results)

        lines = output.strip().split("\n")
        assert len(lines) == 3
        assert 'port="22"' in lines[0]
        assert 'port="80"' in lines[1]
        assert 'port="443"' in lines[2]

    def test_stable_ordering_by_proto_then_port(self):
        """Test that output is sorted by proto first, then by port."""
        # Even though we only support tcp now, test the sorting logic
        results = [
            CheckResult(proto="tcp", port=443, ok=True, err=""),
            CheckResult(proto="tcp", port=22, ok=True, err=""),
        ]

        output = render_metrics(results)

        lines = output.strip().split("\n")
        assert 'port="22"' in lines[0]
        assert 'port="443"' in lines[1]

    def test_trailing_newline(self):
        """Test that output ends with a newline."""
        results = [CheckResult(proto="tcp", port=22, ok=True, err="")]

        output = render_metrics(results)

        assert output.endswith("\n")

    def test_no_duplicate_newlines(self):
        """Test that there are no duplicate newlines between metrics."""
        results = [
            CheckResult(proto="tcp", port=22, ok=True, err=""),
            CheckResult(proto="tcp", port=80, ok=True, err=""),
            CheckResult(proto="tcp", port=443, ok=True, err=""),
        ]

        output = render_metrics(results)

        assert "\n\n" not in output

    def test_deterministic_output(self):
        """Test that output is deterministic across multiple calls."""
        results = [
            CheckResult(proto="tcp", port=80, ok=True, err=""),
            CheckResult(proto="tcp", port=22, ok=True, err=""),
            CheckResult(proto="tcp", port=443, ok=True, err=""),
        ]

        output1 = render_metrics(results)
        output2 = render_metrics(results)
        output3 = render_metrics(results)

        assert output1 == output2 == output3
