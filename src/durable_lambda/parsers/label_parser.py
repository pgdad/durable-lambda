"""Label parsing utilities for Mermaid node labels.

This module provides functions to parse the structured labels used in
Mermaid nodes to extract configuration like retry counts, timeouts,
callback names, etc.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from durable_lambda.ast.nodes import (
    CallbackConfig,
    Duration,
    LoopConfig,
    NodeOptions,
    WaitConfig,
)

# Regex patterns for parsing labels
STEP_PATTERN = re.compile(
    r"^(?P<name>.+?)(?:\s+(?P<opts>(?:\w+=\S+\s*)+))?$"
)

WAIT_PATTERN = re.compile(
    r"^wait:(?P<duration>\d+)(?P<unit>[smhd])$"
)

CALLBACK_PATTERN = re.compile(
    r"^callback:(?P<name>\w+)(?:\s+(?P<opts>(?:\w+=\S+\s*)+))?$"
)

LOOP_PATTERN = re.compile(
    r"^(?P<type>foreach|while|retry):(?P<value>.+)$"
)

INVOKE_PATTERN = re.compile(
    r"^invoke:(?P<handler>\w+)$"
)

DURATION_PATTERN = re.compile(
    r"^(?P<value>\d+)(?P<unit>[smhd])$"
)

OPTIONS_PATTERN = re.compile(
    r"(?P<key>\w+)=(?P<value>\S+)"
)


def parse_duration(duration_str: str) -> Duration:
    """Parse a duration string like '30s', '5m', '2h', '1d'.

    Args:
        duration_str: Duration string with unit suffix.

    Returns:
        Duration object.

    Raises:
        ValueError: If the duration string is invalid.
    """
    match = DURATION_PATTERN.match(duration_str.strip())
    if not match:
        raise ValueError(f"Invalid duration format: {duration_str}")

    value = int(match.group("value"))
    unit = match.group("unit")

    if unit == "s":
        return Duration.from_seconds(value)
    elif unit == "m":
        return Duration.from_minutes(value)
    elif unit == "h":
        return Duration.from_hours(value)
    elif unit == "d":
        return Duration.from_days(value)
    else:
        raise ValueError(f"Unknown duration unit: {unit}")


def _parse_options(opts_str: str | None) -> dict[str, str]:
    """Parse key=value option pairs from a string."""
    if not opts_str:
        return {}

    options = {}
    for match in OPTIONS_PATTERN.finditer(opts_str):
        options[match.group("key")] = match.group("value")
    return options


@dataclass
class StepLabelResult:
    """Result of parsing a step label."""

    name: str
    options: NodeOptions | None = None


def parse_step_label(label: str) -> StepLabelResult:
    """Parse a step node label like 'Process Order retry=3 timeout=30s'.

    Args:
        label: The label text from a step node.

    Returns:
        StepLabelResult with name and optional NodeOptions.
    """
    label = label.strip()
    match = STEP_PATTERN.match(label)
    if not match:
        return StepLabelResult(name=label)

    name = match.group("name").strip()
    opts_str = match.group("opts")

    if not opts_str:
        return StepLabelResult(name=name)

    opts = _parse_options(opts_str)

    options = NodeOptions()
    has_options = False

    if "retry" in opts:
        options.retry = int(opts["retry"])
        has_options = True

    if "backoff" in opts:
        backoff = opts["backoff"].lower()
        if backoff in ("exp", "exponential"):
            options.backoff = "exponential"
        elif backoff in ("lin", "linear"):
            options.backoff = "linear"
        elif backoff in ("fix", "fixed"):
            options.backoff = "fixed"
        else:
            options.backoff = backoff
        has_options = True

    if "timeout" in opts:
        options.timeout = parse_duration(opts["timeout"])
        has_options = True

    return StepLabelResult(name=name, options=options if has_options else None)


def parse_wait_label(label: str) -> WaitConfig:
    """Parse a wait node label like 'wait:30s'.

    Args:
        label: The label text from a wait node.

    Returns:
        WaitConfig with the duration.

    Raises:
        ValueError: If the label format is invalid.
    """
    label = label.strip()
    match = WAIT_PATTERN.match(label)
    if not match:
        raise ValueError(f"Invalid wait label format: {label}")

    value = int(match.group("duration"))
    unit = match.group("unit")

    if unit == "s":
        duration = Duration.from_seconds(value)
    elif unit == "m":
        duration = Duration.from_minutes(value)
    elif unit == "h":
        duration = Duration.from_hours(value)
    elif unit == "d":
        duration = Duration.from_days(value)
    else:
        raise ValueError(f"Unknown duration unit: {unit}")

    return WaitConfig(duration=duration)


def parse_callback_label(label: str) -> CallbackConfig:
    """Parse a callback node label like 'callback:approval timeout=10m heartbeat=60s'.

    Args:
        label: The label text from a callback node.

    Returns:
        CallbackConfig with name and optional timeout/heartbeat.

    Raises:
        ValueError: If the label format is invalid.
    """
    label = label.strip()
    match = CALLBACK_PATTERN.match(label)
    if not match:
        raise ValueError(f"Invalid callback label format: {label}")

    name = match.group("name")
    opts_str = match.group("opts")
    opts = _parse_options(opts_str)

    timeout = None
    heartbeat = None

    if "timeout" in opts:
        timeout = parse_duration(opts["timeout"])

    if "heartbeat" in opts:
        heartbeat = parse_duration(opts["heartbeat"])

    return CallbackConfig(name=name, timeout=timeout, heartbeat=heartbeat)


def parse_loop_label(label: str) -> LoopConfig:
    """Parse a loop node label like 'foreach:items' or 'while:has_more' or 'retry:3'.

    Args:
        label: The label text from a loop node.

    Returns:
        LoopConfig with loop type and value.

    Raises:
        ValueError: If the label format is invalid.
    """
    label = label.strip()
    match = LOOP_PATTERN.match(label)
    if not match:
        raise ValueError(f"Invalid loop label format: {label}")

    loop_type = match.group("type")
    value = match.group("value")

    return LoopConfig(loop_type=loop_type, value=value)


@dataclass
class InvokeLabelResult:
    """Result of parsing an invoke label."""

    handler: str


def parse_invoke_label(label: str) -> InvokeLabelResult:
    """Parse an invoke node label like 'invoke:other_handler'.

    Args:
        label: The label text from an invoke node.

    Returns:
        InvokeLabelResult with handler name.

    Raises:
        ValueError: If the label format is invalid.
    """
    label = label.strip()
    match = INVOKE_PATTERN.match(label)
    if not match:
        raise ValueError(f"Invalid invoke label format: {label}")

    return InvokeLabelResult(handler=match.group("handler"))


def detect_label_type(label: str) -> str:
    """Detect the type of label based on its content.

    Args:
        label: The label text to analyze.

    Returns:
        One of: 'wait', 'callback', 'loop', 'invoke', 'step'
    """
    label = label.strip()

    if WAIT_PATTERN.match(label):
        return "wait"
    if CALLBACK_PATTERN.match(label):
        return "callback"
    if LOOP_PATTERN.match(label):
        return "loop"
    if INVOKE_PATTERN.match(label):
        return "invoke"

    return "step"
