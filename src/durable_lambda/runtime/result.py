"""Result types for handler return values.

This module provides Success and Failure types for explicit error handling
in workflow handlers. Handlers can return Result objects or raise exceptions -
both patterns are supported.
"""

from __future__ import annotations

import traceback
from dataclasses import dataclass, field
from typing import Any, Callable, Generic, TypeVar, Union

T = TypeVar("T")


@dataclass(frozen=True)
class Success(Generic[T]):
    """Successful result containing a value.

    Attributes:
        value: The success value.

    Example:
        >>> result = Success(value={"processed": True})
        >>> result.is_success
        True
        >>> result.value
        {'processed': True}
    """

    value: T

    @property
    def is_success(self) -> bool:
        """Return True for Success results."""
        return True

    @property
    def is_failure(self) -> bool:
        """Return False for Success results."""
        return False

    def unwrap(self) -> T:
        """Get the success value.

        Returns:
            The contained value.
        """
        return self.value

    def unwrap_or(self, default: T) -> T:
        """Get the success value or a default.

        Args:
            default: Default value (ignored for Success).

        Returns:
            The contained value.
        """
        return self.value


@dataclass(frozen=True)
class Failure:
    """Failed result containing error information.

    Attributes:
        error: The exception that caused the failure.
        error_type: Name of the exception class.
        message: String representation of the error.
        traceback_str: Formatted traceback string (optional).
        context: Additional context data (optional).

    Example:
        >>> result = Failure(
        ...     error=ValueError("Invalid input"),
        ...     error_type="ValueError",
        ...     message="Invalid input"
        ... )
        >>> result.is_failure
        True
    """

    error: Exception
    error_type: str
    message: str
    traceback_str: str | None = None
    context: dict[str, Any] = field(default_factory=dict)

    @property
    def is_success(self) -> bool:
        """Return False for Failure results."""
        return False

    @property
    def is_failure(self) -> bool:
        """Return True for Failure results."""
        return True

    def unwrap(self) -> Any:
        """Raise the contained error.

        Raises:
            The contained exception.
        """
        raise self.error

    def unwrap_or(self, default: T) -> T:
        """Get a default value for failures.

        Args:
            default: Default value to return.

        Returns:
            The default value.
        """
        return default


# Note: Result class is defined at the bottom of the file
# to provide factory methods like Result.ok(), Result.fail(), etc.


def ok(value: T) -> Success[T]:
    """Create a successful result.

    Args:
        value: The success value.

    Returns:
        A Success containing the value.

    Example:
        >>> result = ok({"status": "complete"})
        >>> result.is_success
        True
    """
    return Success(value=value)


def fail(
    error: Exception | str,
    context: dict[str, Any] | None = None,
    include_traceback: bool = True,
) -> Failure:
    """Create a failure result from an exception or message.

    Args:
        error: Exception instance or error message string.
        context: Additional context data.
        include_traceback: Whether to include traceback string.

    Returns:
        A Failure containing error information.

    Example:
        >>> result = fail(ValueError("Invalid data"))
        >>> result.is_failure
        True
        >>> result.error_type
        'ValueError'
    """
    if isinstance(error, str):
        error = RuntimeError(error)

    tb_str = None
    if include_traceback:
        try:
            tb_str = traceback.format_exc()
            # Don't include "NoneType: None" traceback
            if tb_str.strip() == "NoneType: None":
                tb_str = None
        except Exception:
            tb_str = None

    return Failure(
        error=error,
        error_type=type(error).__name__,
        message=str(error),
        traceback_str=tb_str,
        context=context or {},
    )


def from_exception(
    exc: Exception,
    context: dict[str, Any] | None = None,
) -> Failure:
    """Convert a caught exception to a Failure result.

    This is useful in except blocks to convert exceptions to Result types.

    Args:
        exc: The caught exception.
        context: Additional context data.

    Returns:
        A Failure containing the exception details.

    Example:
        >>> try:
        ...     raise ValueError("test error")
        ... except ValueError as e:
        ...     result = from_exception(e)
        >>> result.error_type
        'ValueError'
    """
    return fail(exc, context=context, include_traceback=True)


def try_call(
    func: Callable[..., T],
    *args: Any,
    **kwargs: Any,
) -> Result[T]:
    """Execute a function and wrap the result or exception.

    Calls the function and returns Success on success or Failure on exception.

    Args:
        func: Function to call.
        *args: Positional arguments for the function.
        **kwargs: Keyword arguments for the function.

    Returns:
        Success containing return value, or Failure containing exception.

    Example:
        >>> def divide(a, b):
        ...     return a / b
        >>> result = try_call(divide, 10, 2)
        >>> result.is_success
        True
        >>> result.value
        5.0
        >>> result = try_call(divide, 10, 0)
        >>> result.is_failure
        True
    """
    try:
        return ok(func(*args, **kwargs))
    except Exception as e:
        return from_exception(e)


class Result:
    """Namespace for Result factory methods.

    Provides convenient access to factory functions:
    - Result.ok(value) -> Success
    - Result.fail(error) -> Failure
    - Result.from_exception(exc) -> Failure
    - Result.try_call(func, *args, **kwargs) -> Success | Failure

    Note: This is a convenience namespace. The actual Result type is
    Union[Success[T], Failure] defined as ResultType below.
    """

    ok = staticmethod(ok)
    fail = staticmethod(fail)
    from_exception = staticmethod(from_exception)
    try_call = staticmethod(try_call)


# Type alias for static type checking
ResultType = Union[Success[T], Failure]


__all__ = [
    "Result",
    "ResultType",
    "Success",
    "Failure",
    "ok",
    "fail",
    "from_exception",
    "try_call",
]
