"""AWS Step Functions ASL parser.

This module parses Amazon States Language (ASL) JSON definitions
into the unified workflow AST for migration to Durable Lambda.
"""

from __future__ import annotations

import json
from typing import Any

from durable_lambda.ast.nodes import (
    CallbackNode,
    DecisionNode,
    Duration,
    Edge,
    EdgeType,
    InvokeNode,
    LoopNode,
    NodeOptions,
    NodeShape,
    ParallelNode,
    StepNode,
    Subgraph,
    WaitNode,
    Workflow,
    WorkflowNode,
)
from durable_lambda.parsers.base import BaseParser, ParseError, ValidationError


class ASLParser(BaseParser):
    """Parser for AWS Step Functions ASL definitions."""

    def parse(self, content: str) -> Workflow:
        """Parse ASL JSON content into a Workflow.

        Args:
            content: ASL JSON definition.

        Returns:
            Workflow object.

        Raises:
            ParseError: If the content cannot be parsed.
            ValidationError: If the content is invalid.
        """
        try:
            data = json.loads(content)
        except json.JSONDecodeError as e:
            raise ParseError(f"Invalid JSON: {e}")

        if not isinstance(data, dict):
            raise ParseError("ASL content must be a JSON object")

        # Validate basic structure
        errors = self._validate_structure(data)
        if errors:
            raise ValidationError("ASL validation failed", errors=errors)

        return self._build_workflow(data)

    def _validate_structure(self, data: dict[str, Any]) -> list[str]:
        """Validate basic ASL structure."""
        errors = []

        if "StartAt" not in data:
            errors.append("Missing 'StartAt' field")

        if "States" not in data:
            errors.append("Missing 'States' field")
        elif not isinstance(data["States"], dict):
            errors.append("'States' must be an object")
        elif not data["States"]:
            errors.append("'States' cannot be empty")

        # Validate StartAt references a valid state
        if "StartAt" in data and "States" in data:
            if data["StartAt"] not in data["States"]:
                errors.append(f"StartAt '{data['StartAt']}' not found in States")

        # Validate each state
        for state_name, state_def in data.get("States", {}).items():
            if not isinstance(state_def, dict):
                errors.append(f"State '{state_name}': must be an object")
                continue

            if "Type" not in state_def:
                errors.append(f"State '{state_name}': missing 'Type'")
            elif state_def["Type"] not in [
                "Task",
                "Choice",
                "Wait",
                "Parallel",
                "Map",
                "Pass",
                "Succeed",
                "Fail",
            ]:
                errors.append(f"State '{state_name}': unknown Type '{state_def['Type']}'")

            # Check for terminal or next state
            state_type = state_def.get("Type")
            is_terminal = state_def.get("End", False)
            has_next = "Next" in state_def
            is_choice = state_type == "Choice"
            is_terminal_type = state_type in ("Succeed", "Fail")

            if not is_terminal and not has_next and not is_choice and not is_terminal_type:
                errors.append(f"State '{state_name}': must have 'End', 'Next', or be Choice/Succeed/Fail")

            # Validate Next references
            if has_next and state_def["Next"] not in data.get("States", {}):
                errors.append(
                    f"State '{state_name}': Next '{state_def['Next']}' not found in States"
                )

        return errors

    def _build_workflow(self, data: dict[str, Any]) -> Workflow:
        """Build a Workflow from parsed ASL data."""
        workflow = Workflow(
            name=data.get("Comment", "imported_workflow"),
            metadata={"source": "asl"},
        )

        # Track state mappings
        state_map: dict[str, WorkflowNode] = {}

        # First pass: create all nodes
        for state_name, state_def in data.get("States", {}).items():
            node = self._convert_state(state_name, state_def)
            workflow.add_node(node)
            state_map[state_name] = node

        # Second pass: create edges
        for state_name, state_def in data.get("States", {}).items():
            state_type = state_def.get("Type")

            # Handle Next transition
            if "Next" in state_def:
                workflow.add_edge(Edge(source=state_name, target=state_def["Next"]))

            # Handle Choice branches
            if state_type == "Choice":
                for i, choice in enumerate(state_def.get("Choices", [])):
                    if "Next" in choice:
                        condition = self._format_choice_condition(choice)
                        workflow.add_edge(
                            Edge(source=state_name, target=choice["Next"], label=condition)
                        )
                if "Default" in state_def:
                    workflow.add_edge(
                        Edge(source=state_name, target=state_def["Default"], label="default")
                    )

            # Handle Catch blocks
            for catch in state_def.get("Catch", []):
                if "Next" in catch:
                    error_types = catch.get("ErrorEquals", ["States.ALL"])
                    label = ",".join(error_types)
                    workflow.add_edge(
                        Edge(
                            source=state_name,
                            target=catch["Next"],
                            edge_type=EdgeType.DOTTED,
                            label=label,
                        )
                    )

            # Handle Parallel branches
            if state_type == "Parallel":
                for i, branch in enumerate(state_def.get("Branches", [])):
                    # Create subgraph for each branch
                    subgraph_id = f"{state_name}_branch_{i}"
                    branch_workflow = self._build_workflow(branch)
                    subgraph = Subgraph(
                        id=subgraph_id,
                        title=f"branch_{i}",
                        nodes=branch_workflow.nodes,
                        edges=branch_workflow.edges,
                    )
                    workflow.subgraphs.append(subgraph)

            # Handle Map iterator
            if state_type == "Map":
                iterator = state_def.get("Iterator", {})
                if iterator:
                    iterator_workflow = self._build_workflow(iterator)
                    subgraph = Subgraph(
                        id=f"{state_name}_iterator",
                        title="iterator",
                        nodes=iterator_workflow.nodes,
                        edges=iterator_workflow.edges,
                    )
                    workflow.subgraphs.append(subgraph)

        # Set entry point
        workflow.entry_point = data.get("StartAt")

        # Find terminal nodes
        workflow.terminal_nodes = [
            node.id
            for node in workflow.nodes
            if node.is_terminal or isinstance(node, (StepNode,)) and not node.next_node
        ]

        return workflow

    def _convert_state(self, state_name: str, state_def: dict[str, Any]) -> WorkflowNode:
        """Convert an ASL state to a WorkflowNode."""
        state_type = state_def.get("Type")
        is_terminal = state_def.get("End", False) or state_type in ("Succeed", "Fail")
        next_state = state_def.get("Next")

        if state_type == "Task":
            return self._convert_task(state_name, state_def, is_terminal, next_state)
        elif state_type == "Choice":
            return self._convert_choice(state_name, state_def)
        elif state_type == "Wait":
            return self._convert_wait(state_name, state_def, is_terminal, next_state)
        elif state_type == "Parallel":
            return self._convert_parallel(state_name, state_def, is_terminal, next_state)
        elif state_type == "Map":
            return self._convert_map(state_name, state_def, is_terminal, next_state)
        elif state_type == "Pass":
            return self._convert_pass(state_name, state_def, is_terminal, next_state)
        elif state_type == "Succeed":
            return self._convert_succeed(state_name, state_def)
        elif state_type == "Fail":
            return self._convert_fail(state_name, state_def)
        else:
            # Unknown type - convert to step
            return StepNode(
                id=state_name,
                label=state_name,
                is_terminal=is_terminal,
                next_node=next_state,
            )

    def _convert_task(
        self,
        state_name: str,
        state_def: dict[str, Any],
        is_terminal: bool,
        next_state: str | None,
    ) -> StepNode:
        """Convert ASL Task state to StepNode."""
        # Extract retry configuration
        options = NodeOptions()
        for retry in state_def.get("Retry", []):
            if "MaxAttempts" in retry:
                options.retry = retry["MaxAttempts"]
            if retry.get("BackoffRate", 1.0) > 1.0:
                options.backoff = "exponential"

        # Extract timeout
        if "TimeoutSeconds" in state_def:
            options.timeout = Duration.from_seconds(state_def["TimeoutSeconds"])

        # Extract error handlers
        on_error = None
        on_error_types: dict[str, str] = {}
        for catch in state_def.get("Catch", []):
            if "Next" in catch:
                error_types = catch.get("ErrorEquals", [])
                if "States.ALL" in error_types or not error_types:
                    on_error = catch["Next"]
                else:
                    for error_type in error_types:
                        on_error_types[error_type] = catch["Next"]

        # Extract function name from Resource ARN
        resource = state_def.get("Resource", "")
        label = state_name
        if resource.startswith("arn:aws:lambda:"):
            # Extract function name from ARN
            parts = resource.split(":")
            if len(parts) >= 7:
                label = parts[-1].replace("function:", "")

        return StepNode(
            id=state_name,
            label=label,
            shape=NodeShape.RECTANGLE,
            is_terminal=is_terminal,
            next_node=next_state,
            on_error=on_error,
            on_error_types=on_error_types,
            options=options,
        )

    def _convert_choice(
        self, state_name: str, state_def: dict[str, Any]
    ) -> DecisionNode:
        """Convert ASL Choice state to DecisionNode."""
        branches: dict[str, str] = {}

        for choice in state_def.get("Choices", []):
            if "Next" in choice:
                condition = self._format_choice_condition(choice)
                branches[condition] = choice["Next"]

        return DecisionNode(
            id=state_name,
            label=state_name,
            shape=NodeShape.DIAMOND,
            branches=branches,
            default=state_def.get("Default"),
        )

    def _format_choice_condition(self, choice: dict[str, Any]) -> str:
        """Format a Choice condition as a readable string."""
        variable = choice.get("Variable", "").replace("$.", "")

        # Boolean comparisons
        if "BooleanEquals" in choice:
            return f"{variable}=={choice['BooleanEquals']}"

        # Numeric comparisons
        if "NumericEquals" in choice:
            return f"{variable}=={choice['NumericEquals']}"
        if "NumericGreaterThan" in choice:
            return f"{variable}>{choice['NumericGreaterThan']}"
        if "NumericGreaterThanEquals" in choice:
            return f"{variable}>={choice['NumericGreaterThanEquals']}"
        if "NumericLessThan" in choice:
            return f"{variable}<{choice['NumericLessThan']}"
        if "NumericLessThanEquals" in choice:
            return f"{variable}<={choice['NumericLessThanEquals']}"

        # String comparisons
        if "StringEquals" in choice:
            return f'{variable}=="{choice["StringEquals"]}"'
        if "StringMatches" in choice:
            return f'{variable}~"{choice["StringMatches"]}"'

        # Presence checks
        if "IsPresent" in choice:
            return f"{variable}_present=={choice['IsPresent']}"
        if "IsNull" in choice:
            return f"{variable}_null=={choice['IsNull']}"

        # Compound conditions
        if "And" in choice:
            conditions = [self._format_choice_condition(c) for c in choice["And"]]
            return " and ".join(conditions)
        if "Or" in choice:
            conditions = [self._format_choice_condition(c) for c in choice["Or"]]
            return " or ".join(conditions)
        if "Not" in choice:
            return f"not ({self._format_choice_condition(choice['Not'])})"

        return "unknown_condition"

    def _convert_wait(
        self,
        state_name: str,
        state_def: dict[str, Any],
        is_terminal: bool,
        next_state: str | None,
    ) -> WaitNode:
        """Convert ASL Wait state to WaitNode."""
        duration = Duration.from_seconds(0)

        if "Seconds" in state_def:
            duration = Duration.from_seconds(state_def["Seconds"])
        elif "SecondsPath" in state_def:
            # Dynamic wait - use placeholder
            duration = Duration.from_seconds(0)
        elif "Timestamp" in state_def:
            # Absolute timestamp - not directly supported
            duration = Duration.from_seconds(0)
        elif "TimestampPath" in state_def:
            # Dynamic timestamp - not directly supported
            duration = Duration.from_seconds(0)

        return WaitNode(
            id=state_name,
            label=state_name,
            shape=NodeShape.STADIUM,
            is_terminal=is_terminal,
            next_node=next_state,
            duration=duration,
        )

    def _convert_parallel(
        self,
        state_name: str,
        state_def: dict[str, Any],
        is_terminal: bool,
        next_state: str | None,
    ) -> ParallelNode:
        """Convert ASL Parallel state to ParallelNode."""
        # Extract branch start states
        branch_starts = []
        for i, branch in enumerate(state_def.get("Branches", [])):
            start = branch.get("StartAt")
            if start:
                branch_starts.append(f"{state_name}_branch_{i}_{start}")

        return ParallelNode(
            id=state_name,
            label=state_name,
            is_terminal=is_terminal,
            next_node=next_state,
            parallel_steps=branch_starts,
            join="all",
        )

    def _convert_map(
        self,
        state_name: str,
        state_def: dict[str, Any],
        is_terminal: bool,
        next_state: str | None,
    ) -> LoopNode:
        """Convert ASL Map state to LoopNode."""
        items_path = state_def.get("ItemsPath", "$.items").replace("$.", "")

        return LoopNode(
            id=state_name,
            label=state_name,
            shape=NodeShape.HEXAGON,
            is_terminal=is_terminal,
            next_node=next_state,
            loop_type="foreach",
            loop_over=items_path,
            loop_var="item",
        )

    def _convert_pass(
        self,
        state_name: str,
        state_def: dict[str, Any],
        is_terminal: bool,
        next_state: str | None,
    ) -> StepNode:
        """Convert ASL Pass state to StepNode (may be optimized out later)."""
        return StepNode(
            id=state_name,
            label=f"Pass: {state_name}",
            shape=NodeShape.RECTANGLE,
            is_terminal=is_terminal,
            next_node=next_state,
        )

    def _convert_succeed(
        self, state_name: str, state_def: dict[str, Any]
    ) -> StepNode:
        """Convert ASL Succeed state to terminal StepNode."""
        return StepNode(
            id=state_name,
            label="Success",
            shape=NodeShape.RECTANGLE,
            is_terminal=True,
        )

    def _convert_fail(
        self, state_name: str, state_def: dict[str, Any]
    ) -> StepNode:
        """Convert ASL Fail state to terminal StepNode."""
        error = state_def.get("Error", "Error")
        cause = state_def.get("Cause", "")
        label = f"Fail: {error}"
        if cause:
            label += f" ({cause})"

        return StepNode(
            id=state_name,
            label=label,
            shape=NodeShape.RECTANGLE,
            is_terminal=True,
            is_error_handler=True,
        )

    def validate(self, content: str) -> list[str]:
        """Validate ASL content without full parsing.

        Args:
            content: ASL JSON definition.

        Returns:
            List of validation error messages.
        """
        errors = []

        try:
            data = json.loads(content)
        except json.JSONDecodeError as e:
            errors.append(f"Invalid JSON: {e}")
            return errors

        if not isinstance(data, dict):
            errors.append("ASL content must be a JSON object")
            return errors

        return self._validate_structure(data)
