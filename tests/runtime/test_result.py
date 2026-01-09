"""Tests for the Result type."""

import pytest

from durable_lambda.runtime.result import (
    Failure,
    Result,
    Success,
    fail,
    from_exception,
    ok,
    try_call,
)


class TestSuccess:
    """Tests for the Success result type."""

    def test_create_success(self):
        """Test creating a Success result."""
        result = Success(value={"key": "value"})
        assert result.value == {"key": "value"}
        assert result.is_success is True
        assert result.is_failure is False

    def test_success_unwrap(self):
        """Test unwrapping a Success result."""
        result = Success(value=42)
        assert result.unwrap() == 42

    def test_success_unwrap_or(self):
        """Test unwrap_or returns value for Success."""
        result = Success(value="hello")
        assert result.unwrap_or("default") == "hello"

    def test_success_is_frozen(self):
        """Test that Success is immutable."""
        result = Success(value={"key": "value"})
        with pytest.raises(AttributeError):
            result.value = {"other": "value"}


class TestFailure:
    """Tests for the Failure result type."""

    def test_create_failure(self):
        """Test creating a Failure result."""
        error = ValueError("test error")
        result = Failure(
            error=error,
            error_type="ValueError",
            message="test error",
        )
        assert result.error is error
        assert result.error_type == "ValueError"
        assert result.message == "test error"
        assert result.is_success is False
        assert result.is_failure is True

    def test_failure_unwrap_raises(self):
        """Test unwrapping a Failure raises the error."""
        error = ValueError("test error")
        result = Failure(
            error=error,
            error_type="ValueError",
            message="test error",
        )
        with pytest.raises(ValueError, match="test error"):
            result.unwrap()

    def test_failure_unwrap_or(self):
        """Test unwrap_or returns default for Failure."""
        error = ValueError("test error")
        result = Failure(
            error=error,
            error_type="ValueError",
            message="test error",
        )
        assert result.unwrap_or("default") == "default"

    def test_failure_with_context(self):
        """Test Failure with context data."""
        error = ValueError("test error")
        result = Failure(
            error=error,
            error_type="ValueError",
            message="test error",
            context={"step": "validate"},
        )
        assert result.context == {"step": "validate"}

    def test_failure_with_traceback(self):
        """Test Failure with traceback string."""
        error = ValueError("test error")
        result = Failure(
            error=error,
            error_type="ValueError",
            message="test error",
            traceback_str="Traceback...",
        )
        assert result.traceback_str == "Traceback..."


class TestOkFactory:
    """Tests for the ok factory function."""

    def test_ok_creates_success(self):
        """Test ok creates a Success."""
        result = ok({"data": "value"})
        assert isinstance(result, Success)
        assert result.value == {"data": "value"}

    def test_ok_with_none(self):
        """Test ok with None value."""
        result = ok(None)
        assert isinstance(result, Success)
        assert result.value is None

    def test_ok_with_various_types(self):
        """Test ok with different value types."""
        assert ok(42).value == 42
        assert ok("string").value == "string"
        assert ok([1, 2, 3]).value == [1, 2, 3]


class TestFailFactory:
    """Tests for the fail factory function."""

    def test_fail_from_exception(self):
        """Test fail with an exception."""
        error = ValueError("test error")
        result = fail(error)
        assert isinstance(result, Failure)
        assert result.error is error
        assert result.error_type == "ValueError"
        assert result.message == "test error"

    def test_fail_from_string(self):
        """Test fail with a string message."""
        result = fail("Something went wrong")
        assert isinstance(result, Failure)
        assert isinstance(result.error, RuntimeError)
        assert result.error_type == "RuntimeError"
        assert result.message == "Something went wrong"

    def test_fail_with_context(self):
        """Test fail with context data."""
        result = fail(ValueError("error"), context={"step": "process"})
        assert result.context == {"step": "process"}

    def test_fail_without_traceback(self):
        """Test fail without traceback."""
        result = fail(ValueError("error"), include_traceback=False)
        assert result.traceback_str is None


class TestFromException:
    """Tests for the from_exception factory function."""

    def test_from_exception_basic(self):
        """Test converting an exception to Failure."""
        try:
            raise ValueError("test error")
        except ValueError as e:
            result = from_exception(e)

        assert isinstance(result, Failure)
        assert result.error_type == "ValueError"
        assert result.message == "test error"

    def test_from_exception_with_context(self):
        """Test from_exception with context."""
        error = TypeError("type error")
        result = from_exception(error, context={"input": "bad"})
        assert result.context == {"input": "bad"}


class TestTryCall:
    """Tests for the try_call function."""

    def test_try_call_success(self):
        """Test try_call with successful function."""

        def add(a, b):
            return a + b

        result = try_call(add, 2, 3)
        assert isinstance(result, Success)
        assert result.value == 5

    def test_try_call_failure(self):
        """Test try_call with failing function."""

        def divide(a, b):
            return a / b

        result = try_call(divide, 10, 0)
        assert isinstance(result, Failure)
        assert result.error_type == "ZeroDivisionError"

    def test_try_call_with_kwargs(self):
        """Test try_call with keyword arguments."""

        def greet(name, greeting="Hello"):
            return f"{greeting}, {name}!"

        result = try_call(greet, "World", greeting="Hi")
        assert result.value == "Hi, World!"


class TestResultTypeChecking:
    """Tests for Result type checking."""

    def test_isinstance_success(self):
        """Test isinstance with Success."""
        result = ok(42)
        assert isinstance(result, Success)
        # Success is not Failure
        assert not isinstance(result, Failure)

    def test_isinstance_failure(self):
        """Test isinstance with Failure."""
        result = fail(ValueError("error"))
        assert isinstance(result, Failure)
        # Failure is not Success
        assert not isinstance(result, Success)

    def test_result_is_success_property(self):
        """Test is_success property."""
        success = ok(42)
        failure = fail("error")

        assert success.is_success is True
        assert success.is_failure is False
        assert failure.is_success is False
        assert failure.is_failure is True


class TestResultConvenienceMethods:
    """Tests for Result convenience methods."""

    def test_result_ok_method(self):
        """Test Result.ok convenience method."""
        result = Result.ok({"data": "value"})
        assert isinstance(result, Success)
        assert result.value == {"data": "value"}

    def test_result_fail_method(self):
        """Test Result.fail convenience method."""
        result = Result.fail(ValueError("error"))
        assert isinstance(result, Failure)
        assert result.error_type == "ValueError"

    def test_result_from_exception_method(self):
        """Test Result.from_exception convenience method."""
        error = TypeError("type error")
        result = Result.from_exception(error)
        assert isinstance(result, Failure)
        assert result.error_type == "TypeError"

    def test_result_try_call_method(self):
        """Test Result.try_call convenience method."""
        result = Result.try_call(lambda x: x * 2, 5)
        assert isinstance(result, Success)
        assert result.value == 10
