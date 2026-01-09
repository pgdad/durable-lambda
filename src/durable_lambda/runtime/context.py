"""Handler context for workflow step execution.

This module provides the HandlerContext class that is passed to all handler
functions, providing access to logging, metadata, and execution information.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class LoggerProtocol(Protocol):
    """Protocol for logger interface.

    Any object with these methods can be used as a logger.
    """

    def info(self, msg: str, *args: Any, **kwargs: Any) -> None:
        """Log info message."""
        ...

    def warning(self, msg: str, *args: Any, **kwargs: Any) -> None:
        """Log warning message."""
        ...

    def error(self, msg: str, *args: Any, **kwargs: Any) -> None:
        """Log error message."""
        ...

    def debug(self, msg: str, *args: Any, **kwargs: Any) -> None:
        """Log debug message."""
        ...


class DefaultLogger:
    """Default logger implementation using Python's logging module."""

    def __init__(self, name: str = "durable_lambda.handler") -> None:
        self._logger = logging.getLogger(name)

    def info(self, msg: str, *args: Any, **kwargs: Any) -> None:
        """Log info message."""
        self._logger.info(msg, *args, **kwargs)

    def warning(self, msg: str, *args: Any, **kwargs: Any) -> None:
        """Log warning message."""
        self._logger.warning(msg, *args, **kwargs)

    def error(self, msg: str, *args: Any, **kwargs: Any) -> None:
        """Log error message."""
        self._logger.error(msg, *args, **kwargs)

    def debug(self, msg: str, *args: Any, **kwargs: Any) -> None:
        """Log debug message."""
        self._logger.debug(msg, *args, **kwargs)


@dataclass
class HandlerContext:
    """Context provided to handler functions.

    Provides access to logging, step metadata, and execution information.
    Handler functions receive this as their first argument.

    Attributes:
        step_name: The unique identifier of this step.
        step_label: Human-readable label for the step.
        logger: Logger instance for this step.
        metadata: Additional metadata from workflow definition.
        workflow_name: Name of the parent workflow.
        execution_id: Unique execution identifier (if available).
        attempt: Current retry attempt number (1-based).
        max_retries: Maximum retry attempts configured.

    Example:
        >>> def my_handler(ctx: HandlerContext, data: dict) -> Result:
        ...     ctx.logger.info(f"Processing step: {ctx.step_label}")
        ...     retry_config = ctx.get_metadata("retry", 0)
        ...     return Result.ok(data)
    """

    step_name: str
    step_label: str
    logger: LoggerProtocol = field(default_factory=lambda: DefaultLogger())
    metadata: dict[str, Any] = field(default_factory=dict)
    workflow_name: str = ""
    execution_id: str | None = None
    attempt: int = 1
    max_retries: int = 0

    # Internal reference to SDK context (optional)
    _sdk_context: Any = field(default=None, repr=False)

    @classmethod
    def from_step_context(
        cls,
        step_context: Any,
        step_name: str,
        step_label: str,
        metadata: dict[str, Any] | None = None,
        workflow_name: str = "",
    ) -> HandlerContext:
        """Create HandlerContext from SDK's StepContext.

        Args:
            step_context: StepContext from AWS Durable Execution SDK.
            step_name: Unique step identifier.
            step_label: Human-readable step label.
            metadata: Optional step metadata.
            workflow_name: Name of the parent workflow.

        Returns:
            A new HandlerContext instance.
        """
        # Get logger from SDK context if available
        logger: LoggerProtocol
        if hasattr(step_context, "logger") and step_context.logger is not None:
            logger = step_context.logger
        else:
            logger = DefaultLogger(f"durable_lambda.handler.{step_name}")

        return cls(
            step_name=step_name,
            step_label=step_label,
            logger=logger,
            metadata=metadata or {},
            workflow_name=workflow_name,
            _sdk_context=step_context,
        )

    @classmethod
    def create(
        cls,
        step_name: str,
        step_label: str | None = None,
        metadata: dict[str, Any] | None = None,
        workflow_name: str = "",
        execution_id: str | None = None,
    ) -> HandlerContext:
        """Create a HandlerContext for testing or standalone use.

        Args:
            step_name: Unique step identifier.
            step_label: Human-readable label (defaults to step_name).
            metadata: Optional step metadata.
            workflow_name: Name of the parent workflow.
            execution_id: Optional execution identifier.

        Returns:
            A new HandlerContext instance.
        """
        return cls(
            step_name=step_name,
            step_label=step_label or step_name,
            logger=DefaultLogger(f"durable_lambda.handler.{step_name}"),
            metadata=metadata or {},
            workflow_name=workflow_name,
            execution_id=execution_id,
        )

    def log_step_start(self) -> None:
        """Log the start of step execution."""
        self.logger.info(f"Starting step: {self.step_label} ({self.step_name})")
        if self.attempt > 1:
            self.logger.info(f"Retry attempt {self.attempt}/{self.max_retries}")

    def log_step_complete(self, result: Any = None) -> None:
        """Log successful step completion.

        Args:
            result: Optional result to log (not logged by default).
        """
        self.logger.info(f"Completed step: {self.step_label}")

    def log_step_error(self, error: Exception) -> None:
        """Log step error.

        Args:
            error: The exception that occurred.
        """
        self.logger.error(
            f"Error in step {self.step_label}: {type(error).__name__}: {error}"
        )

    def get_metadata(self, key: str, default: Any = None) -> Any:
        """Get metadata value with optional default.

        Args:
            key: Metadata key to retrieve.
            default: Default value if key not found.

        Returns:
            The metadata value or default.
        """
        return self.metadata.get(key, default)

    def with_attempt(self, attempt: int) -> HandlerContext:
        """Create a new context with updated attempt number.

        Args:
            attempt: New attempt number.

        Returns:
            New HandlerContext with updated attempt.
        """
        return HandlerContext(
            step_name=self.step_name,
            step_label=self.step_label,
            logger=self.logger,
            metadata=self.metadata,
            workflow_name=self.workflow_name,
            execution_id=self.execution_id,
            attempt=attempt,
            max_retries=self.max_retries,
            _sdk_context=self._sdk_context,
        )


__all__ = [
    "HandlerContext",
    "LoggerProtocol",
    "DefaultLogger",
]
