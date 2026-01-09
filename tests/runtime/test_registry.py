"""Tests for the HandlerRegistry class."""

import asyncio
import pytest
from unittest.mock import Mock

from durable_lambda.runtime.context import HandlerContext
from durable_lambda.runtime.registry import (
    HandlerInfo,
    HandlerRegistry,
    step_handler,
    default_registry,
    get_default_registry,
)
from durable_lambda.runtime.result import Success, Failure, ok, fail


class TestHandlerRegistry:
    """Tests for the HandlerRegistry class."""

    def test_create_registry(self):
        """Test creating a registry."""
        registry = HandlerRegistry("test_workflow")
        assert registry.name == "test_workflow"
        assert registry.list_handlers() == []

    def test_register_handler(self):
        """Test registering a handler."""
        registry = HandlerRegistry()

        @registry.handler("process_order")
        def process_order(ctx: HandlerContext, data: dict):
            return ok(data)

        assert registry.has("process_order")
        assert "process_order" in registry.list_handlers()

    def test_register_handler_with_description(self):
        """Test registering a handler with description."""
        registry = HandlerRegistry()

        @registry.handler("validate", description="Validates input data")
        def validate(ctx: HandlerContext, data: dict):
            return ok(data)

        info = registry.get("validate")
        assert info is not None
        assert info.description == "Validates input data"

    def test_register_handler_with_metadata(self):
        """Test registering a handler with metadata."""
        registry = HandlerRegistry()

        @registry.handler("step1", priority=1, category="processing")
        def step1(ctx: HandlerContext, data: dict):
            return ok(data)

        info = registry.get("step1")
        assert info is not None
        assert info.metadata == {"priority": 1, "category": "processing"}

    def test_get_handler(self):
        """Test getting handler info."""
        registry = HandlerRegistry()

        @registry.handler("my_step")
        def my_step(ctx: HandlerContext, data: dict):
            return ok(data)

        info = registry.get("my_step")
        assert info is not None
        assert isinstance(info, HandlerInfo)
        assert info.name == "my_step"
        assert info.func is my_step
        assert info.is_async is False

    def test_get_nonexistent_handler(self):
        """Test getting nonexistent handler returns None."""
        registry = HandlerRegistry()
        assert registry.get("nonexistent") is None

    def test_has_handler(self):
        """Test has method."""
        registry = HandlerRegistry()

        @registry.handler("exists")
        def exists(ctx, data):
            return ok(data)

        assert registry.has("exists") is True
        assert registry.has("missing") is False


class TestSyncHandlerInvocation:
    """Tests for invoking sync handlers."""

    def test_invoke_sync_handler_returning_result(self):
        """Test invoking sync handler that returns Result."""
        registry = HandlerRegistry()

        @registry.handler("process")
        def process(ctx: HandlerContext, data: dict):
            return ok({"processed": True, **data})

        ctx = HandlerContext.create("process", "Process")
        result = registry.invoke("process", ctx, {"input": "value"})

        assert isinstance(result, Success)
        assert result.value == {"processed": True, "input": "value"}

    def test_invoke_sync_handler_returning_dict(self):
        """Test invoking sync handler that returns plain dict."""
        registry = HandlerRegistry()

        @registry.handler("process")
        def process(ctx: HandlerContext, data: dict):
            return {"output": "result", **data}

        ctx = HandlerContext.create("process", "Process")
        result = registry.invoke("process", ctx, {"input": "value"})

        # Plain dict should be wrapped in Success
        assert isinstance(result, Success)
        assert result.value == {"output": "result", "input": "value"}

    def test_invoke_sync_handler_returning_failure(self):
        """Test invoking sync handler that returns Failure."""
        registry = HandlerRegistry()

        @registry.handler("validate")
        def validate(ctx: HandlerContext, data: dict):
            if not data.get("required"):
                return fail(ValueError("Missing required field"))
            return ok(data)

        ctx = HandlerContext.create("validate", "Validate")
        result = registry.invoke("validate", ctx, {})

        assert isinstance(result, Failure)
        assert result.error_type == "ValueError"

    def test_invoke_sync_handler_that_raises(self):
        """Test invoking sync handler that raises exception."""
        registry = HandlerRegistry()

        @registry.handler("failing")
        def failing(ctx: HandlerContext, data: dict):
            raise RuntimeError("Something went wrong")

        ctx = HandlerContext.create("failing", "Failing")
        result = registry.invoke("failing", ctx, {})

        assert isinstance(result, Failure)
        assert result.error_type == "RuntimeError"
        assert "Something went wrong" in result.message

    def test_invoke_sync_handler_returning_none(self):
        """Test invoking sync handler that returns None."""
        registry = HandlerRegistry()

        @registry.handler("void")
        def void(ctx: HandlerContext, data: dict):
            # Do something but don't return
            pass

        ctx = HandlerContext.create("void", "Void")
        result = registry.invoke("void", ctx, {"input": "value"})

        # None should be wrapped as empty dict
        assert isinstance(result, Success)
        assert result.value == {}


class TestAsyncHandlerInvocation:
    """Tests for invoking async handlers."""

    def test_detect_async_handler(self):
        """Test that async handlers are detected."""
        registry = HandlerRegistry()

        @registry.handler("async_step")
        async def async_step(ctx: HandlerContext, data: dict):
            return ok(data)

        info = registry.get("async_step")
        assert info is not None
        assert info.is_async is True

    def test_invoke_async_handler_from_sync(self):
        """Test invoking async handler from sync context."""
        registry = HandlerRegistry()

        @registry.handler("async_process")
        async def async_process(ctx: HandlerContext, data: dict):
            # Simulate async work
            await asyncio.sleep(0.01)
            return ok({"async_result": True, **data})

        ctx = HandlerContext.create("async_process", "Async Process")
        result = registry.invoke("async_process", ctx, {"input": "value"})

        assert isinstance(result, Success)
        assert result.value == {"async_result": True, "input": "value"}

    @pytest.mark.asyncio
    async def test_invoke_async_handler_async(self):
        """Test invoking async handler from async context."""
        registry = HandlerRegistry()

        @registry.handler("async_step")
        async def async_step(ctx: HandlerContext, data: dict):
            await asyncio.sleep(0.01)
            return ok({"async": True, **data})

        ctx = HandlerContext.create("async_step", "Async Step")
        result = await registry.invoke_async("async_step", ctx, {"key": "value"})

        assert isinstance(result, Success)
        assert result.value == {"async": True, "key": "value"}

    @pytest.mark.asyncio
    async def test_invoke_sync_handler_from_async(self):
        """Test invoking sync handler from async context."""
        registry = HandlerRegistry()

        @registry.handler("sync_step")
        def sync_step(ctx: HandlerContext, data: dict):
            return ok({"sync": True, **data})

        ctx = HandlerContext.create("sync_step", "Sync Step")
        result = await registry.invoke_async("sync_step", ctx, {"input": "data"})

        assert isinstance(result, Success)
        assert result.value == {"sync": True, "input": "data"}


class TestMissingHandler:
    """Tests for missing handler behavior."""

    def test_invoke_missing_handler(self):
        """Test invoking handler that doesn't exist."""
        registry = HandlerRegistry()

        ctx = HandlerContext.create("missing", "Missing")
        result = registry.invoke("missing", ctx, {})

        assert isinstance(result, Failure)
        assert "No handler registered" in result.message
        assert result.context == {"step_name": "missing"}


class TestFallbackHandler:
    """Tests for fallback handler."""

    def test_register_fallback(self):
        """Test registering a fallback handler."""
        registry = HandlerRegistry()

        @registry.fallback
        def fallback(ctx: HandlerContext, data: dict):
            return ok({"fallback": True, **data})

        ctx = HandlerContext.create("unknown", "Unknown")
        result = registry.invoke("unknown", ctx, {"input": "value"})

        assert isinstance(result, Success)
        assert result.value == {"fallback": True, "input": "value"}

    def test_fallback_not_called_when_handler_exists(self):
        """Test fallback is not called when handler exists."""
        registry = HandlerRegistry()

        @registry.fallback
        def fallback(ctx: HandlerContext, data: dict):
            return ok({"fallback": True})

        @registry.handler("specific")
        def specific(ctx: HandlerContext, data: dict):
            return ok({"specific": True})

        ctx = HandlerContext.create("specific", "Specific")
        result = registry.invoke("specific", ctx, {})

        assert isinstance(result, Success)
        assert result.value == {"specific": True}
        assert "fallback" not in result.value

    def test_async_fallback(self):
        """Test async fallback handler."""
        registry = HandlerRegistry()

        @registry.fallback
        async def async_fallback(ctx: HandlerContext, data: dict):
            await asyncio.sleep(0.01)
            return ok({"async_fallback": True})

        ctx = HandlerContext.create("unknown", "Unknown")
        result = registry.invoke("unknown", ctx, {})

        assert isinstance(result, Success)
        assert result.value == {"async_fallback": True}


class TestDefaultRegistry:
    """Tests for the default registry and step_handler decorator."""

    def test_default_registry_exists(self):
        """Test default registry exists."""
        assert default_registry is not None
        assert isinstance(default_registry, HandlerRegistry)

    def test_get_default_registry(self):
        """Test get_default_registry returns the default registry."""
        assert get_default_registry() is default_registry

    def test_step_handler_decorator(self):
        """Test step_handler decorator uses default registry."""
        # Clear any existing handlers
        default_registry._handlers.clear()

        @step_handler("test_step")
        def test_step(ctx: HandlerContext, data: dict):
            return ok({"from_default": True})

        assert default_registry.has("test_step")

        ctx = HandlerContext.create("test_step", "Test Step")
        result = default_registry.invoke("test_step", ctx, {})

        assert isinstance(result, Success)
        assert result.value == {"from_default": True}

        # Clean up
        default_registry._handlers.clear()


class TestHandlerInfo:
    """Tests for HandlerInfo dataclass."""

    def test_handler_info_creation(self):
        """Test creating HandlerInfo."""

        def my_func(ctx, data):
            return ok(data)

        info = HandlerInfo(
            name="my_handler",
            func=my_func,
            is_async=False,
            description="My handler",
            metadata={"key": "value"},
        )

        assert info.name == "my_handler"
        assert info.func is my_func
        assert info.is_async is False
        assert info.description == "My handler"
        assert info.metadata == {"key": "value"}

    def test_handler_info_defaults(self):
        """Test HandlerInfo default values."""

        def my_func(ctx, data):
            return ok(data)

        info = HandlerInfo(
            name="simple",
            func=my_func,
            is_async=False,
        )

        assert info.description is None
        assert info.metadata == {}


class TestErrorHandling:
    """Tests for error handling in handlers."""

    def test_handler_exception_converted_to_failure(self):
        """Test that exceptions are converted to Failure."""
        registry = HandlerRegistry()

        @registry.handler("error_prone")
        def error_prone(ctx: HandlerContext, data: dict):
            raise ValueError("Invalid data")

        ctx = HandlerContext.create("error_prone", "Error Prone")
        result = registry.invoke("error_prone", ctx, {})

        assert isinstance(result, Failure)
        assert result.error_type == "ValueError"
        assert result.message == "Invalid data"

    def test_typed_exception_preserved(self):
        """Test that exception type is preserved."""
        registry = HandlerRegistry()

        class CustomError(Exception):
            pass

        @registry.handler("custom_error")
        def custom_error(ctx: HandlerContext, data: dict):
            raise CustomError("Custom error occurred")

        ctx = HandlerContext.create("custom_error", "Custom Error")
        result = registry.invoke("custom_error", ctx, {})

        assert isinstance(result, Failure)
        assert result.error_type == "CustomError"
        assert isinstance(result.error, CustomError)

    @pytest.mark.asyncio
    async def test_async_handler_exception(self):
        """Test that async handler exceptions are caught."""
        registry = HandlerRegistry()

        @registry.handler("async_error")
        async def async_error(ctx: HandlerContext, data: dict):
            await asyncio.sleep(0.01)
            raise RuntimeError("Async error")

        ctx = HandlerContext.create("async_error", "Async Error")
        result = await registry.invoke_async("async_error", ctx, {})

        assert isinstance(result, Failure)
        assert result.error_type == "RuntimeError"
        assert "Async error" in result.message
