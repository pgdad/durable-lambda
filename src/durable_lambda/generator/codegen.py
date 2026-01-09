"""Code generator for AWS Durable Lambda Python code.

This module generates Python code using the aws_durable_execution_sdk_python SDK
from the unified workflow AST.

Supports two generation modes:
- single: Legacy single-file output (default)
- split: Two-file output (workflow.py + handlers.py) for regeneration-safe code
"""

from __future__ import annotations

import json
import keyword
import re
from datetime import datetime
from typing import Any

from jinja2 import Environment, PackageLoader, select_autoescape

from durable_lambda.ast.nodes import (
    CallbackNode,
    DecisionNode,
    Edge,
    EdgeType,
    InvokeNode,
    LoopNode,
    NodeType,
    ParallelNode,
    StepNode,
    Subgraph,
    TransactionNode,
    WaitNode,
    Workflow,
    WorkflowNode,
)


# Condition mapping for edge labels
TRUTHY_LABELS = {"yes", "true", "valid", "success", "ok", "approved", "confirmed", "pass"}
FALSY_LABELS = {"no", "false", "invalid", "rejected", "denied", "fail", "failure"}
ERROR_LABELS = {"error", "timeout", "exception"}


class CodeGenerator:
    """Generator for AWS Durable Lambda Python code."""

    def __init__(self) -> None:
        self._indent = "    "
        try:
            self.env = Environment(
                loader=PackageLoader("durable_lambda.generator", "templates"),
                autoescape=select_autoescape(),
            )
        except Exception:
            # Templates not available, use inline generation
            self.env = None

    def generate(
        self,
        workflow: Workflow,
        handler_name: str = "lambda_handler",
        module_name: str | None = None,
        mode: str = "single",
        source_file: str | None = None,
    ) -> str | tuple[str, str]:
        """Generate Python code from a Workflow.

        Args:
            workflow: The workflow to generate code from.
            handler_name: Name of the handler function.
            module_name: Optional module docstring name.
            mode: Generation mode:
                - "single": Legacy single-file output (default)
                - "split": Returns (workflow.py, handlers.py) tuple
                - "scaffold": Only workflow.py content
                - "handlers": Only handlers.py content
            source_file: Optional source file path for documentation.

        Returns:
            Generated Python code (string for single/scaffold/handlers mode,
            tuple of (workflow_code, handlers_code) for split mode).

        Raises:
            ValueError: If an unknown mode is specified.
        """
        if mode == "single":
            return self._generate_single_file(workflow, handler_name, module_name)
        elif mode == "split":
            workflow_code = self._generate_workflow_scaffold(
                workflow, handler_name, module_name, source_file
            )
            handlers_code = self._generate_handlers_template(workflow, module_name)
            return (workflow_code, handlers_code)
        elif mode == "scaffold":
            return self._generate_workflow_scaffold(
                workflow, handler_name, module_name, source_file
            )
        elif mode == "handlers":
            return self._generate_handlers_template(workflow, module_name)
        else:
            raise ValueError(f"Unknown generation mode: {mode}")

    def _generate_single_file(
        self,
        workflow: Workflow,
        handler_name: str,
        module_name: str | None,
    ) -> str:
        """Generate legacy single-file output.

        This preserves the original generate() behavior for backward compatibility.
        """
        lines: list[str] = []

        # Module docstring
        doc_name = module_name or workflow.name
        lines.append(f'"""Generated Durable Lambda workflow: {doc_name}')
        if workflow.description:
            lines.append(f"\n{workflow.description}")
        lines.append('"""')
        lines.append("")

        # Imports
        lines.extend(self._generate_imports(workflow))
        lines.append("")

        # Step functions
        step_functions = self._generate_step_functions(workflow)
        lines.extend(step_functions)

        # Handler function
        handler = self._generate_handler(workflow, handler_name)
        lines.extend(handler)

        return "\n".join(lines)

    def _generate_workflow_scaffold(
        self,
        workflow: Workflow,
        handler_name: str,
        module_name: str | None,
        source_file: str | None = None,
    ) -> str:
        """Generate the workflow.py scaffold file.

        This generates a regeneration-safe scaffold that delegates to handlers.
        """
        if self.env is None:
            raise RuntimeError(
                "Jinja2 templates not available. Install jinja2 or use mode='single'."
            )

        template = self.env.get_template("workflow.py.j2")

        # Collect step information
        steps = self._collect_steps(workflow)

        # Check feature usage
        has_callbacks = any(isinstance(n, CallbackNode) for n in workflow.nodes)
        has_waits = any(isinstance(n, WaitNode) for n in workflow.nodes)
        has_durations = has_waits or has_callbacks

        # Generate execution flow
        execution_flow = self._generate_execution_flow_for_template(workflow, handler_name)

        return template.render(
            workflow=workflow,
            handler_name=handler_name,
            module_name=module_name or workflow.name,
            steps=steps,
            has_callbacks=has_callbacks,
            has_waits=has_waits,
            has_durations=has_durations,
            execution_flow=execution_flow,
            generated_timestamp=datetime.now().isoformat(),
            source_file=source_file,
        )

    def _generate_handlers_template(
        self,
        workflow: Workflow,
        module_name: str | None,
    ) -> str:
        """Generate the handlers.py template file.

        This generates stubs for all steps that users will implement.
        """
        if self.env is None:
            raise RuntimeError(
                "Jinja2 templates not available. Install jinja2 or use mode='single'."
            )

        template = self.env.get_template("handlers.py.j2")

        # Collect step information for stubs
        steps = self._collect_steps(workflow)

        return template.render(
            workflow=workflow,
            module_name=module_name or workflow.name,
            steps=steps,
            generated_timestamp=datetime.now().isoformat(),
        )

    def _collect_steps(self, workflow: Workflow) -> list[dict[str, Any]]:
        """Collect step information for template rendering.

        Returns:
            List of step dictionaries with id, func_name, label, etc.
        """
        steps = []
        for node in workflow.nodes:
            if isinstance(node, StepNode):
                has_retry = bool(node.options and node.options.retry)
                retry_count = node.options.retry if node.options and node.options.retry else 0

                # Build metadata dict
                metadata: dict[str, Any] = {}
                if node.options:
                    if node.options.retry:
                        metadata["retry"] = node.options.retry
                    if node.options.backoff:
                        metadata["backoff"] = node.options.backoff
                    if node.options.timeout:
                        metadata["timeout"] = node.options.timeout.total_seconds

                steps.append({
                    "id": node.id,
                    "func_name": self._to_function_name(node.id),
                    "label": node.label or node.id,
                    "has_retry": has_retry,
                    "retry_count": retry_count,
                    "is_error_handler": node.is_error_handler,
                    "metadata": metadata,
                })
        return steps

    def _generate_execution_flow_for_template(
        self,
        workflow: Workflow,
        handler_name: str,
    ) -> str:
        """Generate execution flow code for template injection.

        This generates the main execution flow that goes inside the handler function.
        """
        # Find entry point
        entry_point = workflow.entry_point or workflow.find_entry_point()
        if not entry_point:
            return f'{self._indent}# No entry point found in workflow\n{self._indent}pass'

        # Generate execution flow
        lines: list[str] = []
        visited: set[str] = set()
        result_var = "result"
        lines.append(f"{result_var} = event")
        lines.append("")

        # Process nodes in flow order
        self._generate_node_code(
            workflow, entry_point, lines, visited, result_var, indent_level=0
        )

        # Indent all lines for insertion into template
        indented_lines = [f"{self._indent}{line}" for line in lines]
        return "\n".join(indented_lines)

    def _generate_imports(self, workflow: Workflow) -> list[str]:
        """Generate import statements."""
        lines = []

        # Check what features are used
        has_callbacks = any(isinstance(n, CallbackNode) for n in workflow.nodes)
        has_waits = any(isinstance(n, WaitNode) for n in workflow.nodes)
        has_durations = has_waits or has_callbacks

        # Duration import
        duration_import = "Duration" if has_durations else ""
        callback_import = ", CallbackConfig" if has_callbacks else ""

        if duration_import or callback_import:
            config_imports = f"{duration_import}{callback_import}".strip(", ")
            lines.append(
                f"from aws_durable_execution_sdk_python.config import {config_imports}"
            )

        # Context imports
        lines.append(
            "from aws_durable_execution_sdk_python.context import ("
        )
        lines.append("    DurableContext,")
        lines.append("    StepContext,")
        lines.append("    durable_step,")
        lines.append(")")
        lines.append(
            "from aws_durable_execution_sdk_python.execution import durable_execution"
        )

        return lines

    def _generate_step_functions(self, workflow: Workflow) -> list[str]:
        """Generate @durable_step decorated functions."""
        lines: list[str] = []

        # Generate a function for each step node
        for node in workflow.nodes:
            if isinstance(node, StepNode):
                lines.extend(self._generate_step_function(node))
                lines.append("")
            elif isinstance(node, DecisionNode):
                # Decision nodes don't need a separate function
                pass
            elif isinstance(node, WaitNode):
                # Wait nodes don't need a separate function
                pass
            elif isinstance(node, CallbackNode):
                # Callback pre/post processing steps
                pass
            elif isinstance(node, InvokeNode):
                # Invoke nodes call other handlers
                pass
            elif isinstance(node, LoopNode):
                # Loop body steps are generated separately
                pass

        return lines

    def _generate_step_function(self, node: StepNode) -> list[str]:
        """Generate a single @durable_step function."""
        lines: list[str] = []

        func_name = self._to_function_name(node.id)
        label = node.label or node.id

        # Decorator
        decorator_args = []
        if node.options:
            if node.options.retry:
                decorator_args.append(f"retry_count={node.options.retry}")
            # Note: backoff and timeout might need different handling in actual SDK

        if decorator_args:
            lines.append(f"@durable_step({', '.join(decorator_args)})")
        else:
            lines.append("@durable_step")

        # Function signature
        lines.append(f"def {func_name}(step_context: StepContext, data: dict) -> dict:")

        # Function body
        lines.append(f'{self._indent}"""Execute step: {label}."""')
        lines.append(f'{self._indent}step_context.logger.info("{label}")')
        lines.append(f"{self._indent}# TODO: Implement {func_name} logic")
        lines.append(f"{self._indent}return data")

        return lines

    def _generate_handler(self, workflow: Workflow, handler_name: str) -> list[str]:
        """Generate the @durable_execution handler function."""
        lines: list[str] = []

        lines.append("")
        lines.append("@durable_execution")
        lines.append(f"def {handler_name}(event: dict, context: DurableContext) -> dict:")
        lines.append(f'{self._indent}"""Main handler for {workflow.name} workflow."""')

        # Find entry point
        entry_point = workflow.entry_point or workflow.find_entry_point()
        if not entry_point:
            lines.append(f'{self._indent}# No entry point found')
            lines.append(f'{self._indent}return {{"statusCode": 200, "body": event}}')
            return lines

        # Generate execution flow
        body_lines = self._generate_execution_flow(workflow, entry_point)
        lines.extend([self._indent + line for line in body_lines])

        return lines

    def _generate_execution_flow(
        self, workflow: Workflow, start_node_id: str
    ) -> list[str]:
        """Generate the execution flow from a starting node."""
        lines: list[str] = []
        visited: set[str] = set()

        # Track the current result variable
        result_var = "result"
        lines.append(f"{result_var} = event")
        lines.append("")

        # Process nodes in flow order
        self._generate_node_code(
            workflow, start_node_id, lines, visited, result_var, indent_level=0
        )

        # Return statement
        lines.append("")
        lines.append("return {")
        lines.append(f'{self._indent}"statusCode": 200,')
        lines.append(f'{self._indent}"body": {result_var}')
        lines.append("}")

        return lines

    def _generate_node_code(
        self,
        workflow: Workflow,
        node_id: str,
        lines: list[str],
        visited: set[str],
        result_var: str,
        indent_level: int,
    ) -> None:
        """Generate code for a single node and its successors."""
        if node_id in visited:
            return
        visited.add(node_id)

        node = workflow.get_node(node_id)
        if not node:
            return

        indent = self._indent * indent_level

        # Add comment for the node
        lines.append(f"{indent}# {node.node_type.value.title()}: {node.label or node.id}")

        if isinstance(node, StepNode):
            self._generate_step_call(workflow, node, lines, visited, result_var, indent_level)
        elif isinstance(node, DecisionNode):
            self._generate_decision(workflow, node, lines, visited, result_var, indent_level)
        elif isinstance(node, WaitNode):
            self._generate_wait_call(workflow, node, lines, visited, result_var, indent_level)
        elif isinstance(node, CallbackNode):
            self._generate_callback_call(workflow, node, lines, visited, result_var, indent_level)
        elif isinstance(node, ParallelNode):
            self._generate_parallel_block(workflow, node, lines, visited, result_var, indent_level)
        elif isinstance(node, LoopNode):
            self._generate_loop(workflow, node, lines, visited, result_var, indent_level)
        elif isinstance(node, InvokeNode):
            self._generate_invoke_call(workflow, node, lines, visited, result_var, indent_level)
        elif isinstance(node, TransactionNode):
            self._generate_transaction_block(workflow, node, lines, visited, result_var, indent_level)

    def _generate_step_call(
        self,
        workflow: Workflow,
        node: StepNode,
        lines: list[str],
        visited: set[str],
        result_var: str,
        indent_level: int,
    ) -> None:
        """Generate a context.step() call."""
        indent = self._indent * indent_level
        func_name = self._to_function_name(node.id)

        # Check for error handling
        error_edges = [
            e for e in workflow.get_outgoing_edges(node.id)
            if e.edge_type == EdgeType.DOTTED
        ]

        if error_edges or node.on_error or node.on_error_types:
            # Generate try/except block
            lines.append(f"{indent}try:")
            lines.append(f"{indent}{self._indent}{result_var} = context.step({func_name}({result_var}))")

            # Generate except clauses
            if node.on_error_types:
                for error_type, handler_id in node.on_error_types.items():
                    lines.append(f"{indent}except {error_type} as e:")
                    handler_func = self._to_function_name(handler_id)
                    lines.append(f'{indent}{self._indent}{result_var} = context.step({handler_func}({{"error": str(e), **{result_var}}}))')
            elif node.on_error:
                lines.append(f"{indent}except Exception as e:")
                handler_func = self._to_function_name(node.on_error)
                lines.append(f'{indent}{self._indent}{result_var} = context.step({handler_func}({{"error": str(e), **{result_var}}}))')
            else:
                # Use error edges
                for edge in error_edges:
                    error_type = edge.label if edge.label and edge.label not in ERROR_LABELS else "Exception"
                    lines.append(f"{indent}except {error_type} as e:")
                    handler_func = self._to_function_name(edge.target)
                    lines.append(f'{indent}{self._indent}{result_var} = context.step({handler_func}({{"error": str(e), **{result_var}}}))')
        else:
            lines.append(f"{indent}{result_var} = context.step({func_name}({result_var}))")

        # Continue to next node
        if not node.is_terminal:
            next_edges = [
                e for e in workflow.get_outgoing_edges(node.id)
                if e.edge_type != EdgeType.DOTTED
            ]
            for edge in next_edges:
                if edge.target not in visited:
                    lines.append("")
                    self._generate_node_code(
                        workflow, edge.target, lines, visited, result_var, indent_level
                    )

    def _generate_decision(
        self,
        workflow: Workflow,
        node: DecisionNode,
        lines: list[str],
        visited: set[str],
        result_var: str,
        indent_level: int,
    ) -> None:
        """Generate if/elif/else from a decision node."""
        indent = self._indent * indent_level
        outgoing = workflow.get_outgoing_edges(node.id)

        if not outgoing:
            return

        # Separate truthy, falsy, and default branches
        truthy_edges = []
        falsy_edges = []
        default_edge = None

        for edge in outgoing:
            label = (edge.label or "").lower()
            if label in TRUTHY_LABELS or (node.branches and edge.label in node.branches):
                truthy_edges.append(edge)
            elif label in FALSY_LABELS:
                falsy_edges.append(edge)
            elif label == "default" or edge.target == node.default:
                default_edge = edge
            else:
                truthy_edges.append(edge)

        # Generate conditions
        first = True
        for edge in truthy_edges:
            condition = self._edge_label_to_condition(edge.label, node.field, result_var)
            keyword_if = "if" if first else "elif"
            lines.append(f"{indent}{keyword_if} {condition}:")
            first = False

            # Generate branch code
            branch_lines: list[str] = []
            branch_visited = visited.copy()
            self._generate_node_code(
                workflow, edge.target, branch_lines, branch_visited, result_var, indent_level + 1
            )
            if branch_lines:
                lines.extend(branch_lines)
            else:
                lines.append(f"{indent}{self._indent}pass")

        # Generate else clause
        else_target = default_edge.target if default_edge else (falsy_edges[0].target if falsy_edges else None)
        if else_target:
            lines.append(f"{indent}else:")
            branch_lines = []
            branch_visited = visited.copy()
            self._generate_node_code(
                workflow, else_target, branch_lines, branch_visited, result_var, indent_level + 1
            )
            if branch_lines:
                lines.extend(branch_lines)
            else:
                lines.append(f"{indent}{self._indent}pass")

    def _generate_wait_call(
        self,
        workflow: Workflow,
        node: WaitNode,
        lines: list[str],
        visited: set[str],
        result_var: str,
        indent_level: int,
    ) -> None:
        """Generate a context.wait() call."""
        indent = self._indent * indent_level

        duration_code = node.duration.to_code()
        lines.append(f"{indent}context.wait({duration_code})")

        # Continue to next node
        if not node.is_terminal:
            next_edges = workflow.get_outgoing_edges(node.id)
            for edge in next_edges:
                if edge.target not in visited:
                    lines.append("")
                    self._generate_node_code(
                        workflow, edge.target, lines, visited, result_var, indent_level
                    )

    def _generate_callback_call(
        self,
        workflow: Workflow,
        node: CallbackNode,
        lines: list[str],
        visited: set[str],
        result_var: str,
        indent_level: int,
    ) -> None:
        """Generate callback creation and waiting."""
        indent = self._indent * indent_level

        # Build callback config
        config_parts = []
        if node.timeout:
            config_parts.append(f"timeout={node.timeout.to_code()}")
        if node.heartbeat:
            config_parts.append(f"heartbeat_timeout={node.heartbeat.to_code()}")

        if config_parts:
            lines.append(f"{indent}callback_config = CallbackConfig(")
            for part in config_parts:
                lines.append(f"{indent}{self._indent}{part},")
            lines.append(f"{indent})")
            lines.append(
                f'{indent}callback = context.create_callback("{node.callback_name}", config=callback_config)'
            )
        else:
            lines.append(
                f'{indent}callback = context.create_callback("{node.callback_name}")'
            )

        lines.append("")
        lines.append(f"{indent}# Send callback_id to external system")
        lines.append(f"{indent}# callback.callback_id contains the ID for external responses")
        lines.append("")

        # Get callback result with timeout handling
        outgoing = workflow.get_outgoing_edges(node.id)
        timeout_edge = None
        success_edges = []
        reject_edge = None

        for edge in outgoing:
            label = (edge.label or "").lower()
            if label == "timeout":
                timeout_edge = edge
            elif label == "rejected" or label == "reject":
                reject_edge = edge
            else:
                success_edges.append(edge)

        if timeout_edge or node.on_timeout:
            lines.append(f"{indent}try:")
            lines.append(f"{indent}{self._indent}callback_result = callback.result()")
            lines.append("")

            # Handle success case
            if success_edges:
                # Check for approval vs rejection
                if reject_edge or node.on_reject:
                    lines.append(f'{indent}{self._indent}if callback_result.get("approved", True):')
                    for edge in success_edges:
                        if edge.target not in visited:
                            branch_lines: list[str] = []
                            self._generate_node_code(
                                workflow, edge.target, branch_lines, set(visited), result_var, indent_level + 2
                            )
                            lines.extend(branch_lines)
                    lines.append(f"{indent}{self._indent}else:")
                    reject_target = reject_edge.target if reject_edge else node.on_reject
                    if reject_target:
                        branch_lines = []
                        self._generate_node_code(
                            workflow, reject_target, branch_lines, set(visited), result_var, indent_level + 2
                        )
                        lines.extend(branch_lines)
                else:
                    for edge in success_edges:
                        if edge.target not in visited:
                            branch_lines = []
                            self._generate_node_code(
                                workflow, edge.target, branch_lines, visited, result_var, indent_level + 1
                            )
                            lines.extend(branch_lines)

            lines.append("")
            lines.append(f"{indent}except TimeoutError:")
            timeout_target = timeout_edge.target if timeout_edge else node.on_timeout
            if timeout_target:
                branch_lines = []
                self._generate_node_code(
                    workflow, timeout_target, branch_lines, set(visited), result_var, indent_level + 1
                )
                lines.extend(branch_lines)
            else:
                lines.append(f"{indent}{self._indent}pass")
        else:
            lines.append(f"{indent}callback_result = callback.result()")
            lines.append(f"{indent}{result_var} = callback_result")

            # Continue to next node
            for edge in success_edges:
                if edge.target not in visited:
                    lines.append("")
                    self._generate_node_code(
                        workflow, edge.target, lines, visited, result_var, indent_level
                    )

    def _generate_parallel_block(
        self,
        workflow: Workflow,
        node: ParallelNode,
        lines: list[str],
        visited: set[str],
        result_var: str,
        indent_level: int,
    ) -> None:
        """Generate parallel execution code."""
        indent = self._indent * indent_level

        lines.append(f"{indent}# Parallel execution")
        lines.append(f"{indent}parallel_results = {{}}")
        lines.append("")

        for step_id in node.parallel_steps:
            func_name = self._to_function_name(step_id)
            step_node = workflow.get_node(step_id)
            if step_node and isinstance(step_node, StepNode):
                lines.append(f'{indent}parallel_results["{step_id}"] = context.step({func_name}({result_var}))')

        lines.append("")
        lines.append(f"{indent}{result_var} = parallel_results")

        # Continue to next node
        if not node.is_terminal:
            next_edges = workflow.get_outgoing_edges(node.id)
            for edge in next_edges:
                if edge.target not in visited:
                    lines.append("")
                    self._generate_node_code(
                        workflow, edge.target, lines, visited, result_var, indent_level
                    )

    def _generate_loop(
        self,
        workflow: Workflow,
        node: LoopNode,
        lines: list[str],
        visited: set[str],
        result_var: str,
        indent_level: int,
    ) -> None:
        """Generate loop code."""
        indent = self._indent * indent_level

        if node.loop_type == "foreach":
            lines.append(f'{indent}for {node.loop_var} in {result_var}.get("{node.loop_over}", []):')
            if node.body:
                lines.append(f"{indent}{self._indent}# Process each item")
                for step_id in node.body:
                    func_name = self._to_function_name(step_id)
                    lines.append(f"{indent}{self._indent}context.step({func_name}({{{node.loop_var!r}: {node.loop_var}}}))")
            else:
                lines.append(f"{indent}{self._indent}# Process each item")
                lines.append(f"{indent}{self._indent}pass  # TODO: Implement loop body")
        elif node.loop_type == "while":
            lines.append(f'{indent}while {result_var}.get("{node.condition}"):')
            if node.body:
                lines.append(f"{indent}{self._indent}# Loop body")
                for step_id in node.body:
                    func_name = self._to_function_name(step_id)
                    lines.append(f"{indent}{self._indent}{result_var} = context.step({func_name}({result_var}))")
            else:
                lines.append(f"{indent}{self._indent}# Loop body")
                lines.append(f"{indent}{self._indent}pass  # TODO: Implement loop body")
        elif node.loop_type == "retry":
            max_iter = node.max_iterations or 3
            lines.append(f"{indent}for _retry in range({max_iter}):")
            lines.append(f"{indent}{self._indent}try:")
            if node.body:
                for step_id in node.body:
                    func_name = self._to_function_name(step_id)
                    lines.append(f"{indent}{self._indent}{self._indent}{result_var} = context.step({func_name}({result_var}))")
            else:
                lines.append(f"{indent}{self._indent}{self._indent}# TODO: Implement retry body")
                lines.append(f"{indent}{self._indent}{self._indent}pass")
            lines.append(f"{indent}{self._indent}{self._indent}break")
            lines.append(f"{indent}{self._indent}except Exception:")
            lines.append(f"{indent}{self._indent}{self._indent}if _retry == {max_iter - 1}:")
            lines.append(f"{indent}{self._indent}{self._indent}{self._indent}raise")

        # Continue to next node
        if not node.is_terminal:
            next_edges = workflow.get_outgoing_edges(node.id)
            for edge in next_edges:
                if edge.target not in visited:
                    lines.append("")
                    self._generate_node_code(
                        workflow, edge.target, lines, visited, result_var, indent_level
                    )

    def _generate_invoke_call(
        self,
        workflow: Workflow,
        node: InvokeNode,
        lines: list[str],
        visited: set[str],
        result_var: str,
        indent_level: int,
    ) -> None:
        """Generate nested handler invocation."""
        indent = self._indent * indent_level

        handler_name = self._to_function_name(node.handler)
        lines.append(f"{indent}# Invoke nested workflow: {node.handler}")
        lines.append(f"{indent}{result_var} = {handler_name}({result_var}, context)")

        # Continue to next node
        if not node.is_terminal:
            next_edges = workflow.get_outgoing_edges(node.id)
            for edge in next_edges:
                if edge.target not in visited:
                    lines.append("")
                    self._generate_node_code(
                        workflow, edge.target, lines, visited, result_var, indent_level
                    )

    def _generate_transaction_block(
        self,
        workflow: Workflow,
        node: TransactionNode,
        lines: list[str],
        visited: set[str],
        result_var: str,
        indent_level: int,
    ) -> None:
        """Generate transaction block with rollback."""
        indent = self._indent * indent_level

        lines.append(f"{indent}# Transaction block")
        lines.append(f"{indent}try:")

        for step_id in node.transaction_steps:
            func_name = self._to_function_name(step_id)
            lines.append(f"{indent}{self._indent}{result_var} = context.step({func_name}({result_var}))")

        if node.on_rollback:
            lines.append(f"{indent}except Exception as e:")
            rollback_func = self._to_function_name(node.on_rollback)
            lines.append(f'{indent}{self._indent}context.step({rollback_func}({{"error": str(e), **{result_var}}}))')
            lines.append(f"{indent}{self._indent}raise")

        # Continue to next node
        if not node.is_terminal:
            next_edges = workflow.get_outgoing_edges(node.id)
            for edge in next_edges:
                if edge.target not in visited:
                    lines.append("")
                    self._generate_node_code(
                        workflow, edge.target, lines, visited, result_var, indent_level
                    )

    def _to_function_name(self, name: str) -> str:
        """Convert a name to a valid Python function name."""
        # Replace spaces and hyphens with underscores
        result = re.sub(r"[\s\-]+", "_", name)
        # Insert underscore before uppercase letters (camelCase to snake_case)
        result = re.sub(r"([a-z])([A-Z])", r"\1_\2", result)
        # Convert to lowercase
        result = result.lower()
        # Remove invalid characters
        result = re.sub(r"[^a-z0-9_]", "", result)
        # Ensure doesn't start with a number
        if result and result[0].isdigit():
            result = "_" + result
        # Handle Python keywords
        if keyword.iskeyword(result):
            result = result + "_"
        return result or "unnamed"

    def _edge_label_to_condition(
        self, label: str | None, field: str | None, result_var: str
    ) -> str:
        """Convert an edge label to a Python condition."""
        if not label:
            return "True"

        label_lower = label.lower()

        # Truthy conditions
        if label_lower in TRUTHY_LABELS:
            check_field = field or "valid"
            return f'{result_var}.get("{check_field}")'

        # Check for field=value format
        if "=" in label:
            parts = label.split("=", 1)
            if len(parts) == 2:
                field_name, value = parts
                # Try to parse as boolean or number
                if value.lower() in ("true", "false"):
                    return f'{result_var}.get("{field_name}") == {value.capitalize()}'
                try:
                    num_val = int(value)
                    return f'{result_var}.get("{field_name}") == {num_val}'
                except ValueError:
                    try:
                        num_val = float(value)
                        return f'{result_var}.get("{field_name}") == {num_val}'
                    except ValueError:
                        return f'{result_var}.get("{field_name}") == "{value}"'

        # Comparison operators
        if ">" in label or "<" in label:
            return f"{result_var}.get('{label}')"

        # Field check
        return f'{result_var}.get("{label}")'

    def generate_step_function(self, node: StepNode) -> str:
        """Generate code for a single step function."""
        lines = self._generate_step_function(node)
        return "\n".join(lines)

    def generate_wait_code(self, node: WaitNode) -> str:
        """Generate code for a wait operation."""
        return f"context.wait({node.duration.to_code()})"

    def generate_callback_code(self, node: CallbackNode) -> str:
        """Generate code for a callback operation."""
        lines: list[str] = []
        self._generate_callback_call(
            Workflow(), node, lines, set(), "result", 0
        )
        return "\n".join(lines)

    def generate_decision_code(self, node: DecisionNode) -> str:
        """Generate code for a decision operation."""
        lines: list[str] = []
        # Simple if/else structure
        if node.branches:
            first = True
            for condition, target in node.branches.items():
                keyword_if = "if" if first else "elif"
                cond = self._edge_label_to_condition(condition, node.field, "result")
                lines.append(f"{keyword_if} {cond}:")
                lines.append(f"    # -> {target}")
                first = False
            if node.default:
                lines.append("else:")
                lines.append(f"    # -> {node.default}")
        return "\n".join(lines)

    def generate_parallel_block(self, subgraph: Subgraph) -> str:
        """Generate code for a parallel execution block."""
        lines: list[str] = []
        lines.append("# Parallel execution")
        lines.append("parallel_results = {}")
        for node in subgraph.nodes:
            if isinstance(node, StepNode):
                func_name = self._to_function_name(node.id)
                lines.append(f'parallel_results["{node.id}"] = context.step({func_name}(data))')
        return "\n".join(lines)

    def generate_try_block(self, subgraph: Subgraph) -> str:
        """Generate code for a try/except block."""
        lines: list[str] = []
        lines.append("try:")
        for node in subgraph.nodes:
            if isinstance(node, StepNode):
                func_name = self._to_function_name(node.id)
                lines.append(f"    result = context.step({func_name}(result))")
        return "\n".join(lines)

    def generate_transaction_block(self, subgraph: Subgraph) -> str:
        """Generate code for a transaction block."""
        lines: list[str] = []
        lines.append("# Transaction block")
        lines.append("try:")
        for node in subgraph.nodes:
            if isinstance(node, StepNode):
                func_name = self._to_function_name(node.id)
                lines.append(f"    result = context.step({func_name}(result))")
        if subgraph.on_rollback:
            lines.append("except Exception as e:")
            rollback_func = self._to_function_name(subgraph.on_rollback)
            lines.append(f'    context.step({rollback_func}({{"error": str(e), **result}}))')
            lines.append("    raise")
        return "\n".join(lines)

    def generate_loop_code(self, node: LoopNode) -> str:
        """Generate code for a loop construct."""
        lines: list[str] = []
        if node.loop_type == "foreach":
            lines.append(f'for {node.loop_var} in data.get("{node.loop_over}", []):')
            lines.append("    # Process item")
        elif node.loop_type == "while":
            lines.append(f'while data.get("{node.condition}"):')
            lines.append("    # Loop body")
        elif node.loop_type == "retry":
            max_iter = node.max_iterations or 3
            lines.append(f"for _retry in range({max_iter}):")
            lines.append("    try:")
            lines.append("        # Retry body")
            lines.append("        break")
            lines.append("    except Exception:")
            lines.append(f"        if _retry == {max_iter - 1}:")
            lines.append("            raise")
        return "\n".join(lines)

    def generate_invoke_code(self, node: InvokeNode) -> str:
        """Generate code for nested handler invocation."""
        handler_name = self._to_function_name(node.handler)
        return f"result = {handler_name}(result, context)"

    def edge_label_to_condition(self, label: str) -> str | None:
        """Convert an edge label to a Python condition (public API)."""
        label_lower = label.lower()
        if label_lower in FALSY_LABELS:
            return None  # Represents else branch
        return self._edge_label_to_condition(label, None, "result")
