"""Tests for label parser utilities."""

import pytest

from durable_lambda.ast.nodes import Duration
from durable_lambda.parsers.label_parser import (
    detect_label_type,
    parse_callback_label,
    parse_duration,
    parse_invoke_label,
    parse_loop_label,
    parse_step_label,
    parse_wait_label,
)


class TestParseDuration:
    """Tests for parse_duration function."""

    def test_parse_seconds(self):
        """Parse seconds duration."""
        result = parse_duration("30s")
        assert result == Duration.from_seconds(30)

    def test_parse_minutes(self):
        """Parse minutes duration."""
        result = parse_duration("5m")
        assert result == Duration.from_minutes(5)

    def test_parse_hours(self):
        """Parse hours duration."""
        result = parse_duration("2h")
        assert result == Duration.from_hours(2)

    def test_parse_days(self):
        """Parse days duration."""
        result = parse_duration("1d")
        assert result == Duration.from_days(1)

    def test_invalid_format(self):
        """Reject invalid duration format."""
        with pytest.raises(ValueError):
            parse_duration("invalid")

    def test_missing_unit(self):
        """Reject duration without unit."""
        with pytest.raises(ValueError):
            parse_duration("30")


class TestParseStepLabel:
    """Tests for parse_step_label function."""

    def test_simple_label(self):
        """Parse simple step label."""
        result = parse_step_label("Process Order")
        assert result.name == "Process Order"
        assert result.options is None

    def test_label_with_retry(self):
        """Parse label with retry count."""
        result = parse_step_label("Process Order retry=3")
        assert result.name == "Process Order"
        assert result.options is not None
        assert result.options.retry == 3

    def test_label_with_backoff_exponential(self):
        """Parse label with exponential backoff."""
        result = parse_step_label("Process retry=3 backoff=exp")
        assert result.options.backoff == "exponential"

    def test_label_with_backoff_linear(self):
        """Parse label with linear backoff."""
        result = parse_step_label("Process retry=3 backoff=lin")
        assert result.options.backoff == "linear"

    def test_label_with_timeout(self):
        """Parse label with timeout."""
        result = parse_step_label("Process timeout=30s")
        assert result.options.timeout == Duration.from_seconds(30)

    def test_label_with_all_options(self):
        """Parse label with all options."""
        result = parse_step_label("Process retry=5 backoff=exp timeout=1m")
        assert result.name == "Process"
        assert result.options.retry == 5
        assert result.options.backoff == "exponential"
        assert result.options.timeout == Duration.from_minutes(1)


class TestParseWaitLabel:
    """Tests for parse_wait_label function."""

    def test_wait_seconds(self):
        """Parse wait label with seconds."""
        result = parse_wait_label("wait:30s")
        assert result.duration == Duration.from_seconds(30)

    def test_wait_minutes(self):
        """Parse wait label with minutes."""
        result = parse_wait_label("wait:5m")
        assert result.duration == Duration.from_minutes(5)

    def test_wait_hours(self):
        """Parse wait label with hours."""
        result = parse_wait_label("wait:2h")
        assert result.duration == Duration.from_hours(2)

    def test_wait_days(self):
        """Parse wait label with days."""
        result = parse_wait_label("wait:1d")
        assert result.duration == Duration.from_days(1)

    def test_invalid_format(self):
        """Reject invalid wait label format."""
        with pytest.raises(ValueError):
            parse_wait_label("invalid")

    def test_missing_prefix(self):
        """Reject wait label without prefix."""
        with pytest.raises(ValueError):
            parse_wait_label("30s")


class TestParseCallbackLabel:
    """Tests for parse_callback_label function."""

    def test_simple_callback(self):
        """Parse simple callback label."""
        result = parse_callback_label("callback:approval")
        assert result.name == "approval"
        assert result.timeout is None
        assert result.heartbeat is None

    def test_callback_with_timeout(self):
        """Parse callback label with timeout."""
        result = parse_callback_label("callback:approval timeout=10m")
        assert result.name == "approval"
        assert result.timeout == Duration.from_minutes(10)

    def test_callback_with_heartbeat(self):
        """Parse callback label with heartbeat."""
        result = parse_callback_label("callback:approval heartbeat=60s")
        assert result.name == "approval"
        assert result.heartbeat == Duration.from_seconds(60)

    def test_callback_with_all_options(self):
        """Parse callback label with all options."""
        result = parse_callback_label("callback:approval timeout=10m heartbeat=60s")
        assert result.name == "approval"
        assert result.timeout == Duration.from_minutes(10)
        assert result.heartbeat == Duration.from_seconds(60)

    def test_invalid_format(self):
        """Reject invalid callback label format."""
        with pytest.raises(ValueError):
            parse_callback_label("invalid")


class TestParseLoopLabel:
    """Tests for parse_loop_label function."""

    def test_foreach_loop(self):
        """Parse foreach loop label."""
        result = parse_loop_label("foreach:items")
        assert result.loop_type == "foreach"
        assert result.value == "items"

    def test_while_loop(self):
        """Parse while loop label."""
        result = parse_loop_label("while:has_more")
        assert result.loop_type == "while"
        assert result.value == "has_more"

    def test_retry_loop(self):
        """Parse retry loop label."""
        result = parse_loop_label("retry:3")
        assert result.loop_type == "retry"
        assert result.value == "3"

    def test_invalid_format(self):
        """Reject invalid loop label format."""
        with pytest.raises(ValueError):
            parse_loop_label("invalid")


class TestParseInvokeLabel:
    """Tests for parse_invoke_label function."""

    def test_invoke_handler(self):
        """Parse invoke label."""
        result = parse_invoke_label("invoke:other_handler")
        assert result.handler == "other_handler"

    def test_invalid_format(self):
        """Reject invalid invoke label format."""
        with pytest.raises(ValueError):
            parse_invoke_label("invalid")


class TestDetectLabelType:
    """Tests for detect_label_type function."""

    def test_detect_wait(self):
        """Detect wait label type."""
        assert detect_label_type("wait:30s") == "wait"

    def test_detect_callback(self):
        """Detect callback label type."""
        assert detect_label_type("callback:approval") == "callback"

    def test_detect_loop(self):
        """Detect loop label type."""
        assert detect_label_type("foreach:items") == "loop"
        assert detect_label_type("while:condition") == "loop"
        assert detect_label_type("retry:3") == "loop"

    def test_detect_invoke(self):
        """Detect invoke label type."""
        assert detect_label_type("invoke:handler") == "invoke"

    def test_detect_step(self):
        """Detect step label type (default)."""
        assert detect_label_type("Process Order") == "step"
        assert detect_label_type("Process Order retry=3") == "step"
