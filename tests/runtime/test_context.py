"""Tests for the HandlerContext class."""

import pytest
from unittest.mock import Mock, MagicMock

from durable_lambda.runtime.context import (
    DefaultLogger,
    HandlerContext,
    LoggerProtocol,
)


class TestDefaultLogger:
    """Tests for the DefaultLogger class."""

    def test_create_default_logger(self):
        """Test creating a default logger."""
        logger = DefaultLogger("test.logger")
        assert logger is not None

    def test_default_logger_implements_protocol(self):
        """Test DefaultLogger implements LoggerProtocol."""
        logger = DefaultLogger()
        assert isinstance(logger, LoggerProtocol)

    def test_logger_methods_exist(self):
        """Test logger has required methods."""
        logger = DefaultLogger()
        assert hasattr(logger, "info")
        assert hasattr(logger, "warning")
        assert hasattr(logger, "error")
        assert hasattr(logger, "debug")


class TestHandlerContext:
    """Tests for the HandlerContext class."""

    def test_create_handler_context(self):
        """Test creating a basic HandlerContext."""
        ctx = HandlerContext(
            step_name="process_order",
            step_label="Process Order",
        )
        assert ctx.step_name == "process_order"
        assert ctx.step_label == "Process Order"
        assert ctx.workflow_name == ""
        assert ctx.attempt == 1
        assert ctx.max_retries == 0

    def test_context_with_metadata(self):
        """Test context with metadata."""
        ctx = HandlerContext(
            step_name="validate",
            step_label="Validate Input",
            metadata={"retry": 3, "timeout": 30},
        )
        assert ctx.metadata == {"retry": 3, "timeout": 30}

    def test_get_metadata(self):
        """Test get_metadata method."""
        ctx = HandlerContext(
            step_name="test",
            step_label="Test",
            metadata={"key1": "value1", "key2": 42},
        )
        assert ctx.get_metadata("key1") == "value1"
        assert ctx.get_metadata("key2") == 42
        assert ctx.get_metadata("missing") is None
        assert ctx.get_metadata("missing", "default") == "default"

    def test_context_with_workflow_info(self):
        """Test context with workflow information."""
        ctx = HandlerContext(
            step_name="step1",
            step_label="Step One",
            workflow_name="my_workflow",
            execution_id="exec-123",
        )
        assert ctx.workflow_name == "my_workflow"
        assert ctx.execution_id == "exec-123"

    def test_context_with_retry_info(self):
        """Test context with retry information."""
        ctx = HandlerContext(
            step_name="retry_step",
            step_label="Retry Step",
            attempt=2,
            max_retries=5,
        )
        assert ctx.attempt == 2
        assert ctx.max_retries == 5


class TestHandlerContextFactory:
    """Tests for HandlerContext factory methods."""

    def test_create_method(self):
        """Test HandlerContext.create factory method."""
        ctx = HandlerContext.create(
            step_name="my_step",
            step_label="My Step",
            metadata={"key": "value"},
            workflow_name="test_workflow",
            execution_id="exec-456",
        )
        assert ctx.step_name == "my_step"
        assert ctx.step_label == "My Step"
        assert ctx.metadata == {"key": "value"}
        assert ctx.workflow_name == "test_workflow"
        assert ctx.execution_id == "exec-456"

    def test_create_with_defaults(self):
        """Test create with default values."""
        ctx = HandlerContext.create(step_name="simple_step")
        assert ctx.step_name == "simple_step"
        assert ctx.step_label == "simple_step"  # Defaults to step_name
        assert ctx.metadata == {}
        assert ctx.workflow_name == ""
        assert ctx.execution_id is None

    def test_from_step_context(self):
        """Test creating context from SDK's StepContext."""
        # Mock the SDK's StepContext
        mock_step_context = Mock()
        mock_step_context.logger = Mock()
        mock_step_context.logger.info = Mock()

        ctx = HandlerContext.from_step_context(
            mock_step_context,
            step_name="sdk_step",
            step_label="SDK Step",
            metadata={"sdk": True},
            workflow_name="sdk_workflow",
        )

        assert ctx.step_name == "sdk_step"
        assert ctx.step_label == "SDK Step"
        assert ctx.metadata == {"sdk": True}
        assert ctx.workflow_name == "sdk_workflow"
        assert ctx.logger is mock_step_context.logger
        assert ctx._sdk_context is mock_step_context

    def test_from_step_context_without_logger(self):
        """Test creating context when SDK context has no logger."""
        mock_step_context = Mock()
        mock_step_context.logger = None

        ctx = HandlerContext.from_step_context(
            mock_step_context,
            step_name="no_logger_step",
            step_label="No Logger Step",
        )

        # Should use DefaultLogger
        assert isinstance(ctx.logger, DefaultLogger)


class TestHandlerContextLogging:
    """Tests for HandlerContext logging methods."""

    def test_log_step_start(self):
        """Test log_step_start method."""
        mock_logger = Mock()
        ctx = HandlerContext(
            step_name="test_step",
            step_label="Test Step",
            logger=mock_logger,
        )

        ctx.log_step_start()

        mock_logger.info.assert_called_once()
        call_args = mock_logger.info.call_args[0][0]
        assert "Test Step" in call_args
        assert "test_step" in call_args

    def test_log_step_start_with_retry(self):
        """Test log_step_start shows retry info."""
        mock_logger = Mock()
        ctx = HandlerContext(
            step_name="retry_step",
            step_label="Retry Step",
            logger=mock_logger,
            attempt=2,
            max_retries=3,
        )

        ctx.log_step_start()

        # Should be called twice: once for step start, once for retry info
        assert mock_logger.info.call_count == 2

    def test_log_step_complete(self):
        """Test log_step_complete method."""
        mock_logger = Mock()
        ctx = HandlerContext(
            step_name="test_step",
            step_label="Test Step",
            logger=mock_logger,
        )

        ctx.log_step_complete()

        mock_logger.info.assert_called_once()
        call_args = mock_logger.info.call_args[0][0]
        assert "Test Step" in call_args

    def test_log_step_error(self):
        """Test log_step_error method."""
        mock_logger = Mock()
        ctx = HandlerContext(
            step_name="test_step",
            step_label="Test Step",
            logger=mock_logger,
        )

        error = ValueError("Something went wrong")
        ctx.log_step_error(error)

        mock_logger.error.assert_called_once()
        call_args = mock_logger.error.call_args[0][0]
        assert "Test Step" in call_args
        assert "ValueError" in call_args
        assert "Something went wrong" in call_args


class TestHandlerContextWithAttempt:
    """Tests for with_attempt method."""

    def test_with_attempt(self):
        """Test creating new context with different attempt."""
        original = HandlerContext(
            step_name="step1",
            step_label="Step 1",
            metadata={"key": "value"},
            workflow_name="workflow",
            execution_id="exec-1",
            attempt=1,
            max_retries=3,
        )

        updated = original.with_attempt(2)

        # New context should have updated attempt
        assert updated.attempt == 2

        # Other fields should be preserved
        assert updated.step_name == "step1"
        assert updated.step_label == "Step 1"
        assert updated.metadata == {"key": "value"}
        assert updated.workflow_name == "workflow"
        assert updated.max_retries == 3

        # Original should be unchanged
        assert original.attempt == 1
