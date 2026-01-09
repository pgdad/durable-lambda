"""Command-line interface for the Durable Lambda Converter."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import TextIO

import click
from rich.console import Console
from rich.syntax import Syntax

from durable_lambda.generator.codegen import CodeGenerator
from durable_lambda.parsers.asl.parser import ASLParser
from durable_lambda.parsers.base import ParseError, ValidationError
from durable_lambda.parsers.mermaid.parser import MermaidParser
from durable_lambda.parsers.yaml_dsl.parser import YAMLDSLParser

console = Console()
error_console = Console(stderr=True)


def detect_format(filepath: Path) -> str:
    """Auto-detect input format from file extension.

    Args:
        filepath: Path to the input file.

    Returns:
        Format string: 'mermaid', 'yaml', or 'asl'.

    Raises:
        ValueError: If format cannot be detected.
    """
    suffix = filepath.suffix.lower()
    name = filepath.name.lower()

    if suffix == ".mmd":
        return "mermaid"
    elif suffix in (".yaml", ".yml"):
        return "yaml"
    elif name.endswith(".asl.json") or suffix == ".json":
        return "asl"
    else:
        raise ValueError(
            f"Cannot detect format for '{filepath}'. "
            "Use --format to specify: mermaid, yaml, or asl"
        )


def get_parser(format_name: str):
    """Get the appropriate parser for a format.

    Args:
        format_name: Format string: 'mermaid', 'yaml', or 'asl'.

    Returns:
        Parser instance.

    Raises:
        ValueError: If format is unknown.
    """
    if format_name == "mermaid":
        return MermaidParser()
    elif format_name == "yaml":
        return YAMLDSLParser()
    elif format_name == "asl":
        return ASLParser()
    else:
        raise ValueError(f"Unknown format: {format_name}")


@click.group()
@click.version_option(version="0.1.0", prog_name="durable-lambda")
def main() -> None:
    """Durable Lambda Converter - Convert workflow definitions to AWS Durable Lambda Python code.

    Supports three input formats:
    - Mermaid flowcharts (.mmd)
    - YAML DSL (.yaml, .yml)
    - AWS Step Functions ASL (.asl.json)
    """
    pass


@main.command()
@click.argument("input_file", type=click.Path(exists=True, path_type=Path))
@click.option(
    "-o",
    "--output",
    type=click.Path(path_type=Path),
    help="Output file/directory path. For --mode=split, this is a directory.",
)
@click.option(
    "-f",
    "--format",
    "input_format",
    type=click.Choice(["mermaid", "yaml", "asl"]),
    help="Input format. Auto-detected from extension if not specified.",
)
@click.option(
    "--handler-name",
    default="lambda_handler",
    help="Name for the generated handler function.",
)
@click.option(
    "--module-name",
    help="Module name for the generated code docstring.",
)
@click.option(
    "--mode",
    type=click.Choice(["single", "split"]),
    default="single",
    help="Generation mode: 'single' for legacy, 'split' for workflow.py + handlers.py",
)
@click.option(
    "--force-handlers",
    is_flag=True,
    help="Force regeneration of handlers.py even if it exists (WARNING: overwrites user code!)",
)
@click.option(
    "--include-tests",
    is_flag=True,
    help="Generate pytest test stubs alongside the code.",
)
@click.option(
    "--dry-run",
    is_flag=True,
    help="Show what would be generated without writing files.",
)
@click.option(
    "-v",
    "--verbose",
    is_flag=True,
    help="Show verbose output including parsing details.",
)
def convert(
    input_file: Path,
    output: Path | None,
    input_format: str | None,
    handler_name: str,
    module_name: str | None,
    mode: str,
    force_handlers: bool,
    include_tests: bool,
    dry_run: bool,
    verbose: bool,
) -> None:
    """Convert a workflow definition to AWS Durable Lambda Python code.

    INPUT_FILE: Path to the workflow definition file.

    With --mode=split, generates two files in a directory:
      - workflow.py: Regeneration-safe scaffold
      - handlers.py: User implementations (preserved on regeneration)

    Examples:
        durable-lambda convert workflow.mmd -o handler.py
        durable-lambda convert workflow.yaml --handler-name my_handler
        durable-lambda convert workflow.asl.json --dry-run
        durable-lambda convert workflow.mmd -o ./my_workflow --mode split
    """
    try:
        # Detect format
        if input_format:
            format_name = input_format
        else:
            format_name = detect_format(input_file)

        if verbose:
            console.print(f"[blue]Input format:[/] {format_name}")
            console.print(f"[blue]Input file:[/] {input_file}")
            console.print(f"[blue]Generation mode:[/] {mode}")

        # Read input
        content = input_file.read_text()

        if verbose:
            console.print(f"[blue]File size:[/] {len(content)} bytes")

        # Parse
        parser = get_parser(format_name)
        workflow = parser.parse(content)

        if verbose:
            console.print(f"[blue]Workflow name:[/] {workflow.name}")
            console.print(f"[blue]Nodes:[/] {len(workflow.nodes)}")
            console.print(f"[blue]Edges:[/] {len(workflow.edges)}")
            console.print(f"[blue]Entry point:[/] {workflow.entry_point}")
            console.print(f"[blue]Terminal nodes:[/] {workflow.terminal_nodes}")

        # Generate code
        generator = CodeGenerator()

        if mode == "split":
            # Split mode - generate workflow.py and handlers.py
            result = generator.generate(
                workflow,
                handler_name=handler_name,
                module_name=module_name,
                mode="split",
                source_file=str(input_file),
            )
            workflow_code, handlers_code = result

            if verbose:
                console.print(f"[blue]Workflow code:[/] {len(workflow_code)} characters")
                console.print(f"[blue]Handlers code:[/] {len(handlers_code)} characters")

            # Output
            if dry_run:
                console.print("\n[yellow]--- workflow.py (dry run) ---[/]\n")
                syntax = Syntax(workflow_code, "python", theme="monokai", line_numbers=True)
                console.print(syntax)
                console.print("\n[yellow]--- handlers.py (dry run) ---[/]\n")
                syntax = Syntax(handlers_code, "python", theme="monokai", line_numbers=True)
                console.print(syntax)
            elif output:
                # Output is a directory for split mode
                output_dir = output
                output_dir.mkdir(parents=True, exist_ok=True)

                # Create __init__.py if it doesn't exist
                init_file = output_dir / "__init__.py"
                if not init_file.exists():
                    init_file.write_text(f'"""Generated workflow package: {workflow.name}."""\n')
                    console.print(f"[green]Created:[/] {init_file}")

                # Always write workflow.py (regeneration-safe)
                workflow_file = output_dir / "workflow.py"
                workflow_file.write_text(workflow_code)
                console.print(f"[green]Generated:[/] {workflow_file}")

                # Only write handlers.py if missing or --force-handlers
                handlers_file = output_dir / "handlers.py"
                if not handlers_file.exists():
                    handlers_file.write_text(handlers_code)
                    console.print(f"[green]Generated:[/] {handlers_file}")
                elif force_handlers:
                    handlers_file.write_text(handlers_code)
                    console.print(f"[yellow]Overwritten:[/] {handlers_file} (--force-handlers)")
                else:
                    console.print(
                        f"[yellow]Skipped:[/] {handlers_file} exists "
                        "(use --force-handlers to overwrite)"
                    )

                # Generate tests if requested
                if include_tests:
                    test_file = output_dir / "test_workflow.py"
                    test_code = _generate_test_stubs(workflow, handler_name, "workflow")
                    test_file.write_text(test_code)
                    console.print(f"[green]Generated tests:[/] {test_file}")
            else:
                # No output specified - print workflow.py to stdout
                console.print("[yellow]Note: Use -o to specify output directory for split mode[/]")
                print(workflow_code)

        else:
            # Single file mode (legacy)
            code = generator.generate(
                workflow,
                handler_name=handler_name,
                module_name=module_name,
                mode="single",
            )

            if verbose:
                console.print(f"[blue]Generated code:[/] {len(code)} characters")

            # Output
            if dry_run:
                console.print("\n[yellow]--- Generated Code (dry run) ---[/]\n")
                syntax = Syntax(code, "python", theme="monokai", line_numbers=True)
                console.print(syntax)
            elif output:
                output.write_text(code)
                console.print(f"[green]Generated:[/] {output}")

                # Generate tests if requested
                if include_tests:
                    test_file = output.parent / f"test_{output.name}"
                    test_code = _generate_test_stubs(workflow, handler_name, output.stem)
                    test_file.write_text(test_code)
                    console.print(f"[green]Generated tests:[/] {test_file}")
            else:
                # Print to stdout
                print(code)

    except ValueError as e:
        error_console.print(f"[red]Error:[/] {e}")
        sys.exit(1)
    except ParseError as e:
        error_console.print(f"[red]Parse error:[/] {e}")
        sys.exit(1)
    except ValidationError as e:
        error_console.print(f"[red]Validation error:[/] {e.message}")
        for err in e.errors:
            error_console.print(f"  - {err}")
        sys.exit(1)
    except Exception as e:
        error_console.print(f"[red]Unexpected error:[/] {e}")
        if verbose:
            import traceback
            error_console.print(traceback.format_exc())
        sys.exit(1)


@main.command()
@click.argument("input_file", type=click.Path(exists=True, path_type=Path))
@click.option(
    "-f",
    "--format",
    "input_format",
    type=click.Choice(["mermaid", "yaml", "asl"]),
    help="Input format. Auto-detected from extension if not specified.",
)
@click.option(
    "--strict",
    is_flag=True,
    help="Enable strict validation mode.",
)
def validate(
    input_file: Path,
    input_format: str | None,
    strict: bool,
) -> None:
    """Validate a workflow definition without generating code.

    INPUT_FILE: Path to the workflow definition file.

    Examples:
        durable-lambda validate workflow.mmd
        durable-lambda validate workflow.yaml --strict
    """
    try:
        # Detect format
        if input_format:
            format_name = input_format
        else:
            format_name = detect_format(input_file)

        console.print(f"[blue]Validating:[/] {input_file}")
        console.print(f"[blue]Format:[/] {format_name}")

        # Read input
        content = input_file.read_text()

        # Validate
        parser = get_parser(format_name)
        errors = parser.validate(content)

        if errors:
            error_console.print(f"[red]Validation failed with {len(errors)} error(s):[/]")
            for err in errors:
                error_console.print(f"  - {err}")
            sys.exit(1)
        else:
            # Also try full parse for additional validation
            try:
                workflow = parser.parse(content)
                console.print(f"[green]Validation passed![/]")
                console.print(f"  Nodes: {len(workflow.nodes)}")
                console.print(f"  Edges: {len(workflow.edges)}")
                console.print(f"  Entry point: {workflow.entry_point}")
            except (ParseError, ValidationError) as e:
                error_console.print(f"[red]Parse error:[/] {e}")
                sys.exit(1)

    except ValueError as e:
        error_console.print(f"[red]Error:[/] {e}")
        sys.exit(1)


@main.command()
@click.argument("input_file", type=click.Path(exists=True, path_type=Path))
@click.option(
    "-o",
    "--output",
    type=click.Path(path_type=Path),
    required=True,
    help="Output file path.",
)
@click.option(
    "--to",
    "to_format",
    type=click.Choice(["mermaid", "yaml"]),
    required=True,
    help="Target format to export to.",
)
def export(
    input_file: Path,
    output: Path,
    to_format: str,
) -> None:
    """Export a workflow to a different format.

    INPUT_FILE: Path to the workflow definition file.

    Examples:
        durable-lambda export workflow.yaml --to mermaid -o workflow.mmd
        durable-lambda export workflow.mmd --to yaml -o workflow.yaml
    """
    try:
        # Detect input format
        input_format = detect_format(input_file)
        console.print(f"[blue]Input:[/] {input_file} ({input_format})")
        console.print(f"[blue]Output:[/] {output} ({to_format})")

        # Read and parse input
        content = input_file.read_text()
        parser = get_parser(input_format)
        workflow = parser.parse(content)

        # Export to target format
        if to_format == "mermaid":
            exported = _export_to_mermaid(workflow)
        elif to_format == "yaml":
            exported = _export_to_yaml(workflow)
        else:
            raise ValueError(f"Export to {to_format} not yet implemented")

        output.write_text(exported)
        console.print(f"[green]Exported:[/] {output}")

    except ValueError as e:
        error_console.print(f"[red]Error:[/] {e}")
        sys.exit(1)
    except (ParseError, ValidationError) as e:
        error_console.print(f"[red]Error:[/] {e}")
        sys.exit(1)


def _generate_test_stubs(workflow, handler_name: str, module_name: str) -> str:
    """Generate pytest test stubs for a workflow."""
    lines = [
        '"""Tests for generated workflow."""',
        "",
        "import pytest",
        "",
        f"# Import the generated module",
        f"# from {module_name} import {handler_name}",
        "",
        "",
        f"class Test{handler_name.title().replace('_', '')}:",
        f'    """Tests for {handler_name} workflow."""',
        "",
        "    def test_basic_execution(self):",
        '        """Test basic workflow execution."""',
        "        # TODO: Implement test",
        "        pass",
        "",
    ]

    # Add test for each step
    for node in workflow.nodes:
        test_name = f"test_{node.id.lower()}"
        lines.extend([
            f"    def {test_name}(self):",
            f'        """Test {node.id} step."""',
            "        # TODO: Implement test",
            "        pass",
            "",
        ])

    return "\n".join(lines)


def _export_to_mermaid(workflow) -> str:
    """Export workflow to Mermaid format."""
    lines = ["flowchart TD"]

    # Export nodes
    for node in workflow.nodes:
        if hasattr(node, "shape"):
            shape = node.shape
            from durable_lambda.ast.nodes import NodeShape
            if shape == NodeShape.RECTANGLE:
                lines.append(f"    {node.id}[{node.label}]")
            elif shape == NodeShape.DIAMOND:
                lines.append(f"    {node.id}{{{node.label}}}")
            elif shape == NodeShape.STADIUM:
                lines.append(f"    {node.id}([{node.label}])")
            elif shape == NodeShape.CIRCLE:
                lines.append(f"    {node.id}(({node.label}))")
            elif shape == NodeShape.SUBROUTINE:
                lines.append(f"    {node.id}[[{node.label}]]")
            elif shape == NodeShape.HEXAGON:
                lines.append(f"    {node.id}{{{{{node.label}}}}}")
            else:
                lines.append(f"    {node.id}[{node.label}]")
        else:
            lines.append(f"    {node.id}[{node.label}]")

    lines.append("")

    # Export edges
    from durable_lambda.ast.nodes import EdgeType
    for edge in workflow.edges:
        if edge.edge_type == EdgeType.DOTTED:
            arrow = "-.->"
        elif edge.edge_type == EdgeType.THICK:
            arrow = "==>"
        else:
            arrow = "-->"

        if edge.label:
            lines.append(f"    {edge.source} {arrow}|{edge.label}| {edge.target}")
        else:
            lines.append(f"    {edge.source} {arrow} {edge.target}")

    return "\n".join(lines)


def _export_to_yaml(workflow) -> str:
    """Export workflow to YAML DSL format."""
    import yaml

    data = {
        "workflow": {
            "name": workflow.name,
        },
        "steps": [],
    }

    if workflow.version:
        data["workflow"]["version"] = workflow.version
    if workflow.description:
        data["workflow"]["description"] = workflow.description

    from durable_lambda.ast.nodes import (
        CallbackNode,
        DecisionNode,
        InvokeNode,
        LoopNode,
        ParallelNode,
        StepNode,
        TransactionNode,
        WaitNode,
    )

    for node in workflow.nodes:
        step: dict = {"id": node.id}

        if isinstance(node, StepNode):
            step["type"] = "step"
            step["label"] = node.label
            if node.options:
                if node.options.retry:
                    step["retry"] = node.options.retry
                if node.options.backoff:
                    step["backoff"] = node.options.backoff
                if node.options.timeout:
                    step["timeout"] = _duration_to_string(node.options.timeout)
            if node.is_terminal:
                step["terminal"] = True
            elif node.next_node:
                step["next"] = node.next_node

        elif isinstance(node, DecisionNode):
            step["type"] = "decision"
            step["label"] = node.label
            if node.field:
                step["field"] = node.field
            if node.branches:
                step["branches"] = node.branches
            if node.default:
                step["default"] = node.default

        elif isinstance(node, WaitNode):
            step["type"] = "wait"
            step["duration"] = _duration_to_string(node.duration)
            if node.next_node:
                step["next"] = node.next_node

        elif isinstance(node, CallbackNode):
            step["type"] = "callback"
            step["name"] = node.callback_name
            if node.timeout:
                step["timeout"] = _duration_to_string(node.timeout)
            if node.heartbeat:
                step["heartbeat"] = _duration_to_string(node.heartbeat)
            if node.on_success:
                step["on_success"] = node.on_success
            if node.on_timeout:
                step["on_timeout"] = node.on_timeout
            if node.on_reject:
                step["on_reject"] = node.on_reject

        elif isinstance(node, ParallelNode):
            step["type"] = "parallel"
            step["steps"] = node.parallel_steps
            step["join"] = node.join
            if node.next_node:
                step["next"] = node.next_node

        elif isinstance(node, LoopNode):
            step["type"] = "loop"
            step["over"] = node.loop_over
            if node.loop_var != "item":
                step["as"] = node.loop_var
            if node.body:
                step["body"] = node.body
            if node.next_node:
                step["next"] = node.next_node

        elif isinstance(node, InvokeNode):
            step["type"] = "invoke"
            step["handler"] = node.handler
            if node.next_node:
                step["next"] = node.next_node

        elif isinstance(node, TransactionNode):
            step["type"] = "transaction"
            step["steps"] = node.transaction_steps
            if node.on_rollback:
                step["on_rollback"] = node.on_rollback
            if node.next_node:
                step["next"] = node.next_node

        else:
            step["type"] = "step"
            step["label"] = node.label

        data["steps"].append(step)

    return yaml.dump(data, default_flow_style=False, sort_keys=False)


def _duration_to_string(duration) -> str:
    """Convert Duration to string format."""
    seconds = duration.seconds
    if seconds % 86400 == 0 and seconds >= 86400:
        return f"{seconds // 86400}d"
    elif seconds % 3600 == 0 and seconds >= 3600:
        return f"{seconds // 3600}h"
    elif seconds % 60 == 0 and seconds >= 60:
        return f"{seconds // 60}m"
    else:
        return f"{seconds}s"


if __name__ == "__main__":
    main()
