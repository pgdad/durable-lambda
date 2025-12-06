"""YAML DSL parser.

This module parses the YAML DSL workflow format into the unified workflow AST.
"""

from __future__ import annotations

from typing import Any

import yaml
from jsonschema import ValidationError as JsonSchemaError
from jsonschema import validate

from durable_lambda.ast.nodes import (
    CallbackNode,
    DecisionNode,
    Edge,
    EdgeType,
    InvokeNode,
    LoopNode,
    NodeOptions,
    NodeShape,
    ParallelNode,
    StepNode,
    TransactionNode,
    WaitNode,
    Workflow,
    WorkflowNode,
)
from durable_lambda.parsers.base import BaseParser, ParseError, ValidationError
from durable_lambda.parsers.label_parser import parse_duration
from durable_lambda.parsers.yaml_dsl.schema import STEP_TYPE_REQUIREMENTS, WORKFLOW_SCHEMA


class YAMLDSLParser(BaseParser):
    """Parser for YAML DSL workflow definitions."""

    def parse(self, content: str) -> Workflow:
        """Parse YAML DSL content into a Workflow.

        Args:
            content: YAML workflow definition.

        Returns:
            Workflow object.

        Raises:
            ParseError: If the content cannot be parsed.
            ValidationError: If the content is invalid.
        """
        try:
            data = yaml.safe_load(content)
        except yaml.YAMLError as e:
            raise ParseError(f"Invalid YAML: {e}")

        if not isinstance(data, dict):
            raise ParseError("YAML content must be a mapping/object")

        # Validate against schema
        errors = self._validate_schema(data)
        if errors:
            raise ValidationError("Schema validation failed", errors=errors)

        # Validate step type requirements
        errors = self._validate_step_types(data)
        if errors:
            raise ValidationError("Step validation failed", errors=errors)

        return self._build_workflow(data)

    def _validate_schema(self, data: dict[str, Any]) -> list[str]:
        """Validate data against JSON schema."""
        errors = []
        try:
            validate(instance=data, schema=WORKFLOW_SCHEMA)
        except JsonSchemaError as e:
            errors.append(f"Schema error at {e.json_path}: {e.message}")
        return errors

    def _validate_step_types(self, data: dict[str, Any]) -> list[str]:
        """Validate that steps have required fields for their type."""
        errors = []
        for step in data.get("steps", []):
            step_type = step.get("type")
            step_id = step.get("id", "unknown")
            required = STEP_TYPE_REQUIREMENTS.get(step_type, [])
            for field in required:
                if field not in step:
                    errors.append(f"Step '{step_id}': type '{step_type}' requires field '{field}'")
        return errors

    def _build_workflow(self, data: dict[str, Any]) -> Workflow:
        """Build a Workflow from parsed YAML data."""
        workflow_data = data.get("workflow", {})

        workflow = Workflow(
            name=workflow_data.get("name", "workflow"),
            version=workflow_data.get("version"),
            description=workflow_data.get("description"),
        )

        # Parse all steps
        step_map: dict[str, WorkflowNode] = {}
        for step_data in data.get("steps", []):
            node = self._parse_step(step_data)
            workflow.add_node(node)
            step_map[node.id] = node

        # Build edges from step connections
        for step_data in data.get("steps", []):
            step_id = step_data["id"]
            node = step_map[step_id]

            # Handle 'next' field
            next_id = step_data.get("next")
            if next_id:
                workflow.add_edge(Edge(source=step_id, target=next_id))

            # Handle decision branches
            if step_data.get("type") == "decision":
                for condition, target in step_data.get("branches", {}).items():
                    workflow.add_edge(
                        Edge(source=step_id, target=target, label=condition)
                    )
                default = step_data.get("default")
                if default:
                    workflow.add_edge(
                        Edge(source=step_id, target=default, label="default")
                    )

            # Handle callback outcomes
            if step_data.get("type") == "callback":
                if step_data.get("on_success"):
                    workflow.add_edge(
                        Edge(source=step_id, target=step_data["on_success"], label="success")
                    )
                if step_data.get("on_timeout"):
                    workflow.add_edge(
                        Edge(source=step_id, target=step_data["on_timeout"], label="timeout")
                    )
                if step_data.get("on_reject"):
                    workflow.add_edge(
                        Edge(source=step_id, target=step_data["on_reject"], label="rejected")
                    )

            # Handle error handlers
            if step_data.get("on_error"):
                workflow.add_edge(
                    Edge(
                        source=step_id,
                        target=step_data["on_error"],
                        edge_type=EdgeType.DOTTED,
                        label="error",
                    )
                )
            for error_type, handler in step_data.get("on_error_types", {}).items():
                workflow.add_edge(
                    Edge(
                        source=step_id,
                        target=handler,
                        edge_type=EdgeType.DOTTED,
                        label=error_type,
                    )
                )

            # Handle parallel steps
            if step_data.get("type") == "parallel":
                # The parallel node connects to its internal steps
                # Internal steps don't have explicit edges in the workflow
                pass

            # Handle transaction rollback
            if step_data.get("type") == "transaction":
                if step_data.get("on_rollback"):
                    workflow.add_edge(
                        Edge(
                            source=step_id,
                            target=step_data["on_rollback"],
                            edge_type=EdgeType.DOTTED,
                            label="rollback",
                        )
                    )

        # Determine entry point and terminal nodes
        workflow.entry_point = workflow.find_entry_point()
        workflow.terminal_nodes = workflow.find_terminal_nodes()

        return workflow

    def _parse_step(self, step_data: dict[str, Any]) -> WorkflowNode:
        """Parse a step definition into a WorkflowNode."""
        step_type = step_data["type"]
        step_id = step_data["id"]
        label = step_data.get("label", step_id)
        is_terminal = step_data.get("terminal", False)
        next_node = step_data.get("next")
        on_error = step_data.get("on_error")
        on_error_types = step_data.get("on_error_types", {})

        if step_type == "step":
            options = NodeOptions()
            if "retry" in step_data:
                options.retry = step_data["retry"]
            if "backoff" in step_data:
                options.backoff = step_data["backoff"]
            if "timeout" in step_data:
                options.timeout = parse_duration(step_data["timeout"])

            return StepNode(
                id=step_id,
                label=label,
                shape=NodeShape.RECTANGLE,
                is_terminal=is_terminal,
                next_node=next_node,
                on_error=on_error,
                on_error_types=on_error_types,
                options=options,
            )

        elif step_type == "decision":
            return DecisionNode(
                id=step_id,
                label=label,
                shape=NodeShape.DIAMOND,
                is_terminal=is_terminal,
                condition_field=step_data.get("field"),
                branches=step_data.get("branches", {}),
                default=step_data.get("default"),
            )

        elif step_type == "wait":
            duration = parse_duration(step_data["duration"])
            return WaitNode(
                id=step_id,
                label=label,
                shape=NodeShape.STADIUM,
                is_terminal=is_terminal,
                next_node=next_node,
                duration=duration,
            )

        elif step_type == "callback":
            timeout = None
            heartbeat = None
            if "timeout" in step_data:
                timeout = parse_duration(step_data["timeout"])
            if "heartbeat" in step_data:
                heartbeat = parse_duration(step_data["heartbeat"])

            return CallbackNode(
                id=step_id,
                label=label,
                shape=NodeShape.CIRCLE,
                is_terminal=is_terminal,
                callback_name=step_data["name"],
                timeout=timeout,
                heartbeat=heartbeat,
                on_success=step_data.get("on_success"),
                on_timeout=step_data.get("on_timeout"),
                on_reject=step_data.get("on_reject"),
            )

        elif step_type == "parallel":
            return ParallelNode(
                id=step_id,
                label=label,
                is_terminal=is_terminal,
                next_node=next_node,
                parallel_steps=step_data.get("steps", []),
                join=step_data.get("join", "all"),
                on_error=on_error,
            )

        elif step_type == "loop":
            return LoopNode(
                id=step_id,
                label=label,
                shape=NodeShape.HEXAGON,
                is_terminal=is_terminal,
                next_node=next_node,
                loop_type="foreach",
                loop_over=step_data.get("over", ""),
                loop_var=step_data.get("as", "item"),
                body=step_data.get("body", []),
            )

        elif step_type == "invoke":
            return InvokeNode(
                id=step_id,
                label=label,
                shape=NodeShape.SUBROUTINE,
                is_terminal=is_terminal,
                next_node=next_node,
                handler=step_data["handler"],
            )

        elif step_type == "transaction":
            return TransactionNode(
                id=step_id,
                label=label,
                is_terminal=is_terminal,
                next_node=next_node,
                transaction_steps=step_data.get("steps", []),
                on_rollback=step_data.get("on_rollback"),
            )

        else:
            raise ParseError(f"Unknown step type: {step_type}")

    def validate(self, content: str) -> list[str]:
        """Validate YAML content without full parsing.

        Args:
            content: YAML workflow definition.

        Returns:
            List of validation error messages.
        """
        errors = []

        try:
            data = yaml.safe_load(content)
        except yaml.YAMLError as e:
            errors.append(f"Invalid YAML: {e}")
            return errors

        if not isinstance(data, dict):
            errors.append("YAML content must be a mapping/object")
            return errors

        # Check for required sections
        if "workflow" not in data:
            errors.append("Missing 'workflow' section")
        elif not isinstance(data["workflow"], dict):
            errors.append("'workflow' must be a mapping")
        elif "name" not in data["workflow"]:
            errors.append("Missing 'workflow.name'")

        if "steps" not in data:
            errors.append("Missing 'steps' section")
        elif not isinstance(data["steps"], list):
            errors.append("'steps' must be a list")
        elif not data["steps"]:
            errors.append("'steps' list cannot be empty")

        # Validate each step
        step_ids = set()
        for i, step in enumerate(data.get("steps", [])):
            if not isinstance(step, dict):
                errors.append(f"Step {i}: must be a mapping")
                continue

            if "id" not in step:
                errors.append(f"Step {i}: missing 'id'")
            else:
                step_id = step["id"]
                if step_id in step_ids:
                    errors.append(f"Step {i}: duplicate id '{step_id}'")
                step_ids.add(step_id)

            if "type" not in step:
                errors.append(f"Step {i}: missing 'type'")
            elif step["type"] not in STEP_TYPE_REQUIREMENTS:
                errors.append(f"Step {i}: unknown type '{step['type']}'")
            else:
                # Check required fields for type
                step_type = step["type"]
                step_id = step.get("id", f"step_{i}")
                for field in STEP_TYPE_REQUIREMENTS[step_type]:
                    if field not in step:
                        errors.append(
                            f"Step '{step_id}': type '{step_type}' requires field '{field}'"
                        )

        # Validate step references
        for step in data.get("steps", []):
            step_id = step.get("id", "unknown")

            # Check 'next' reference
            if "next" in step and step["next"] not in step_ids:
                errors.append(f"Step '{step_id}': 'next' references unknown step '{step['next']}'")

            # Check branch references
            for target in step.get("branches", {}).values():
                if target not in step_ids:
                    errors.append(
                        f"Step '{step_id}': branch references unknown step '{target}'"
                    )

            # Check error handler references
            if step.get("on_error") and step["on_error"] not in step_ids:
                errors.append(
                    f"Step '{step_id}': on_error references unknown step '{step['on_error']}'"
                )

        return errors
