"""Handler registry for step implementations.

This module provides the HandlerRegistry class for registering and invoking
handler functions. It supports both sync and async handlers with automatic
detection.
"""

from __future__ import annotations

import asyncio
import inspect
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, TypeVar, Union

from .context import HandlerContext
from .result import Failure, Result, ResultType, Success, fail, from_exception, ok

T = TypeVar("T")

# Handler function type aliases
# Note: Using Union[Success, Failure, dict] since Result is a namespace class
SyncHandler = Callable[[HandlerContext, dict], Union[Success[dict], Failure, dict]]
AsyncHandler = Callable[[HandlerContext, dict], Awaitable[Union[Success[dict], Failure, dict]]]
Handler = Union[SyncHandler, AsyncHandler]


@dataclass
class HandlerInfo:
    """Information about a registered handler.

    Attributes:
        name: Step name this handler is registered for.
        func: The handler function.
        is_async: Whether the handler is async.
        description: Optional description of the handler.
        metadata: Additional metadata stored with the handler.
    """

    name: str
    func: Handler
    is_async: bool
    description: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


class HandlerRegistry:
    """Registry for step handler functions.

    Provides decorator-based registration and runtime lookup of handlers.
    Supports both sync and async handlers with automatic detection.

    Example:
        >>> registry = HandlerRegistry("my_workflow")
        >>>
        >>> @registry.handler("process_order")
        ... def process_order(ctx: HandlerContext, data: dict) -> Success[dict] | Failure:
        ...     return Result.ok({"processed": True, **data})
        >>>
        >>> @registry.handler("fetch_data")
        ... async def fetch_data(ctx: HandlerContext, data: dict) -> Success[dict] | Failure:
        ...     result = await some_async_call()
        ...     return Result.ok(result)
    """

    def __init__(self, name: str = "default") -> None:
        """Initialize the registry.

        Args:
            name: Name of this registry (for identification).
        """
        self.name = name
        self._handlers: dict[str, HandlerInfo] = {}
        self._fallback: Handler | None = None
        self._fallback_is_async: bool = False

    def handler(
        self,
        step_name: str,
        *,
        description: str | None = None,
        **metadata: Any,
    ) -> Callable[[Handler], Handler]:
        """Decorator to register a handler for a step.

        Args:
            step_name: The step identifier this handler implements.
            description: Optional description of the handler.
            **metadata: Additional metadata to store with the handler.

        Returns:
            Decorator function.

        Example:
            >>> @registry.handler("validate_order", description="Validates order")
            ... def validate_order(ctx: HandlerContext, data: dict) -> Success[dict] | Failure:
            ...     if not data.get("order_id"):
            ...         return Result.fail(ValueError("Missing order_id"))
            ...     return Result.ok(data)
        """

        def decorator(func: Handler) -> Handler:
            is_async = asyncio.iscoroutinefunction(func)

            self._handlers[step_name] = HandlerInfo(
                name=step_name,
                func=func,
                is_async=is_async,
                description=description,
                metadata=metadata,
            )

            return func

        return decorator

    def fallback(self, func: Handler) -> Handler:
        """Register a fallback handler for unregistered steps.

        The fallback handler is called when no specific handler is registered.

        Args:
            func: Fallback handler function.

        Returns:
            The decorated function.

        Example:
            >>> @registry.fallback
            ... def default_handler(ctx: HandlerContext, data: dict) -> Success[dict] | Failure:
            ...     ctx.logger.warning(f"No handler for: {ctx.step_name}")
            ...     return Result.ok(data)
        """
        self._fallback = func
        self._fallback_is_async = asyncio.iscoroutinefunction(func)
        return func

    def get(self, step_name: str) -> HandlerInfo | None:
        """Get handler info by step name.

        Args:
            step_name: The step name to look up.

        Returns:
            HandlerInfo if found, None otherwise.
        """
        return self._handlers.get(step_name)

    def has(self, step_name: str) -> bool:
        """Check if a handler is registered for a step.

        Args:
            step_name: The step name to check.

        Returns:
            True if a handler is registered.
        """
        return step_name in self._handlers

    def list_handlers(self) -> list[str]:
        """List all registered handler names.

        Returns:
            List of registered step names.
        """
        return list(self._handlers.keys())

    def invoke(
        self,
        step_name: str,
        ctx: HandlerContext,
        data: dict,
    ) -> Success[dict] | Failure:
        """Invoke a handler synchronously.

        Handles both sync handlers directly and async handlers via asyncio.run().
        Converts return values to Result type if needed.
        Catches exceptions and converts to Failure.

        Args:
            step_name: The step to invoke.
            ctx: Handler context.
            data: Input data dictionary.

        Returns:
            Result containing output data or failure info.
        """
        handler_info = self._handlers.get(step_name)

        if handler_info is None:
            if self._fallback:
                return self._invoke_func(
                    self._fallback, ctx, data, self._fallback_is_async
                )
            return fail(
                ValueError(f"No handler registered for step: {step_name}"),
                context={"step_name": step_name},
            )

        return self._invoke_func(handler_info.func, ctx, data, handler_info.is_async)

    async def invoke_async(
        self,
        step_name: str,
        ctx: HandlerContext,
        data: dict,
    ) -> Success[dict] | Failure:
        """Invoke a handler asynchronously.

        Handles both async handlers directly and sync handlers in executor.

        Args:
            step_name: The step to invoke.
            ctx: Handler context.
            data: Input data dictionary.

        Returns:
            Result containing output data or failure info.
        """
        handler_info = self._handlers.get(step_name)

        if handler_info is None:
            if self._fallback:
                return await self._invoke_func_async(
                    self._fallback, ctx, data, self._fallback_is_async
                )
            return fail(
                ValueError(f"No handler registered for step: {step_name}"),
                context={"step_name": step_name},
            )

        return await self._invoke_func_async(
            handler_info.func, ctx, data, handler_info.is_async
        )

    def _invoke_func(
        self,
        func: Handler,
        ctx: HandlerContext,
        data: dict,
        is_async: bool = False,
    ) -> Success[dict] | Failure:
        """Invoke a function and wrap result.

        Args:
            func: Handler function to invoke.
            ctx: Handler context.
            data: Input data.
            is_async: Whether the function is async.

        Returns:
            Normalized Result.
        """
        try:
            if is_async or asyncio.iscoroutinefunction(func):
                # Run async function in event loop
                try:
                    loop = asyncio.get_running_loop()
                    # Already in async context - create a new loop
                    import concurrent.futures

                    with concurrent.futures.ThreadPoolExecutor() as executor:
                        future = executor.submit(asyncio.run, func(ctx, data))
                        result = future.result()
                except RuntimeError:
                    # No running loop - safe to use asyncio.run
                    result = asyncio.run(func(ctx, data))
            else:
                result = func(ctx, data)

            return self._normalize_result(result)
        except Exception as e:
            ctx.log_step_error(e)
            return from_exception(e)

    async def _invoke_func_async(
        self,
        func: Handler,
        ctx: HandlerContext,
        data: dict,
        is_async: bool = False,
    ) -> Success[dict] | Failure:
        """Invoke a function asynchronously and wrap result.

        Args:
            func: Handler function to invoke.
            ctx: Handler context.
            data: Input data.
            is_async: Whether the function is async.

        Returns:
            Normalized Result.
        """
        try:
            if is_async or asyncio.iscoroutinefunction(func):
                result = await func(ctx, data)
            else:
                # Run sync function in executor to avoid blocking
                loop = asyncio.get_event_loop()
                result = await loop.run_in_executor(None, func, ctx, data)

            return self._normalize_result(result)
        except Exception as e:
            ctx.log_step_error(e)
            return from_exception(e)

    def _normalize_result(self, result: Any) -> Success[dict] | Failure:
        """Normalize handler return value to Result type.

        Args:
            result: Raw return value from handler.

        Returns:
            Normalized Result.
        """
        if isinstance(result, Success):
            return result
        elif isinstance(result, Failure):
            return result
        elif isinstance(result, dict):
            # Plain dict return - wrap in Success
            return ok(result)
        elif result is None:
            # None return - wrap empty dict
            return ok({})
        else:
            # Other return types - try to convert
            return ok({"value": result})


# Global default registry
default_registry = HandlerRegistry("default")


def step_handler(
    step_name: str,
    *,
    description: str | None = None,
    **metadata: Any,
) -> Callable[[Handler], Handler]:
    """Register a handler with the default registry.

    Convenience decorator for registering handlers without explicitly
    creating a registry.

    Args:
        step_name: The step identifier this handler implements.
        description: Optional description of the handler.
        **metadata: Additional metadata to store with the handler.

    Returns:
        Decorator function.

    Example:
        >>> @step_handler("process_order")
        ... def process_order(ctx: HandlerContext, data: dict) -> Success[dict] | Failure:
        ...     return Result.ok({"processed": True, **data})
    """
    return default_registry.handler(step_name, description=description, **metadata)


def get_default_registry() -> HandlerRegistry:
    """Get the default handler registry.

    Returns:
        The default HandlerRegistry instance.
    """
    return default_registry


__all__ = [
    "HandlerRegistry",
    "HandlerInfo",
    "Handler",
    "SyncHandler",
    "AsyncHandler",
    "step_handler",
    "default_registry",
    "get_default_registry",
]
