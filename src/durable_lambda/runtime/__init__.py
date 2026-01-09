"""Runtime support for Durable Lambda handlers.

This module provides the runtime infrastructure for handler registration
and execution. It is used by both generated workflow scaffolds and user
handler implementations.

Key components:
- Result: Success/Failure types for explicit error handling
- HandlerContext: Context passed to all handlers
- HandlerRegistry: Decorator-based handler registration

Example usage in handlers.py:

    from durable_lambda.runtime import (
        HandlerContext,
        HandlerRegistry,
        Result,
        step_handler,
    )

    registry = HandlerRegistry("my_workflow")

    @registry.handler("process_order")
    def process_order(ctx: HandlerContext, data: dict) -> Result[dict]:
        ctx.logger.info(f"Processing order: {data.get('order_id')}")

        if not data.get("order_id"):
            return Result.fail(ValueError("Missing order_id"))

        return Result.ok({"processed": True, **data})

    @registry.handler("fetch_data")
    async def fetch_data(ctx: HandlerContext, data: dict) -> Result[dict]:
        # Async handlers are automatically detected
        import aiohttp
        async with aiohttp.ClientSession() as session:
            async with session.get(data["url"]) as resp:
                result = await resp.json()
        return Result.ok({"data": result, **data})
"""

from .context import DefaultLogger, HandlerContext, LoggerProtocol
from .registry import (
    AsyncHandler,
    Handler,
    HandlerInfo,
    HandlerRegistry,
    SyncHandler,
    default_registry,
    get_default_registry,
    step_handler,
)
from .result import Failure, Result, ResultType, Success, fail, from_exception, ok, try_call

__all__ = [
    # Result types
    "Result",
    "ResultType",
    "Success",
    "Failure",
    # Result factory functions
    "ok",
    "fail",
    "from_exception",
    "try_call",
    # Context
    "HandlerContext",
    "LoggerProtocol",
    "DefaultLogger",
    # Registry
    "HandlerRegistry",
    "HandlerInfo",
    "Handler",
    "SyncHandler",
    "AsyncHandler",
    "step_handler",
    "default_registry",
    "get_default_registry",
]
