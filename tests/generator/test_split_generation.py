"""Tests for split code generation mode."""

import pytest

from durable_lambda.ast.nodes import (
    Duration,
    Edge,
    NodeOptions,
    StepNode,
    WaitNode,
    Workflow,
)
from durable_lambda.generator.codegen import CodeGenerator


class TestSplitModeGeneration:
    """Tests for split mode code generation."""

    @pytest.fixture
    def simple_workflow(self):
        """Create a simple workflow for testing."""
        return Workflow(
            name="test_workflow",
            description="A test workflow",
            nodes=[
                StepNode(
                    id="start",
                    label="Start Process",
                    is_terminal=False,
                ),
                StepNode(
                    id="process",
                    label="Process Data",
                    options=NodeOptions(retry=3),
                    is_terminal=False,
                ),
                StepNode(
                    id="end",
                    label="End Process",
                    is_terminal=True,
                ),
            ],
            edges=[
                Edge(source="start", target="process"),
                Edge(source="process", target="end"),
            ],
            entry_point="start",
        )

    @pytest.fixture
    def generator(self):
        """Create a CodeGenerator instance."""
        return CodeGenerator()

    def test_generate_split_mode_returns_tuple(self, generator, simple_workflow):
        """Test that split mode returns a tuple of two strings."""
        result = generator.generate(
            simple_workflow,
            handler_name="lambda_handler",
            mode="split",
        )

        assert isinstance(result, tuple)
        assert len(result) == 2
        assert isinstance(result[0], str)  # workflow.py
        assert isinstance(result[1], str)  # handlers.py

    def test_generate_scaffold_mode(self, generator, simple_workflow):
        """Test scaffold mode returns only workflow code."""
        result = generator.generate(
            simple_workflow,
            handler_name="lambda_handler",
            mode="scaffold",
        )

        assert isinstance(result, str)
        assert "workflow.py" not in result or "REGENERATION-SAFE" in result

    def test_generate_handlers_mode(self, generator, simple_workflow):
        """Test handlers mode returns only handlers code."""
        result = generator.generate(
            simple_workflow,
            handler_name="lambda_handler",
            mode="handlers",
        )

        assert isinstance(result, str)
        assert "USER-MAINTAINED FILE" in result

    def test_generate_single_mode_backward_compatible(self, generator, simple_workflow):
        """Test single mode is backward compatible."""
        result = generator.generate(
            simple_workflow,
            handler_name="lambda_handler",
            mode="single",
        )

        assert isinstance(result, str)
        # Should contain TODO placeholders (legacy behavior)
        assert "TODO:" in result

    def test_unknown_mode_raises_error(self, generator, simple_workflow):
        """Test that unknown mode raises ValueError."""
        with pytest.raises(ValueError, match="Unknown generation mode"):
            generator.generate(
                simple_workflow,
                handler_name="lambda_handler",
                mode="invalid_mode",
            )


class TestWorkflowScaffoldContent:
    """Tests for the content of generated workflow.py."""

    @pytest.fixture
    def workflow_with_retry(self):
        """Create a workflow with retry configuration."""
        return Workflow(
            name="retry_workflow",
            nodes=[
                StepNode(
                    id="retry_step",
                    label="Retry Step",
                    options=NodeOptions(retry=5),
                    is_terminal=True,
                ),
            ],
            edges=[],
            entry_point="retry_step",
        )

    @pytest.fixture
    def generator(self):
        """Create a CodeGenerator instance."""
        return CodeGenerator()

    def test_scaffold_contains_regeneration_warning(self, generator, workflow_with_retry):
        """Test scaffold contains regeneration warning."""
        workflow_code, _ = generator.generate(
            workflow_with_retry,
            mode="split",
        )

        assert "REGENERATION-SAFE" in workflow_code

    def test_scaffold_imports_runtime(self, generator, workflow_with_retry):
        """Test scaffold imports runtime components."""
        workflow_code, _ = generator.generate(
            workflow_with_retry,
            mode="split",
        )

        assert "from durable_lambda.runtime import" in workflow_code
        assert "HandlerContext" in workflow_code
        assert "HandlerRegistry" in workflow_code
        assert "Result" in workflow_code

    def test_scaffold_imports_handlers(self, generator, workflow_with_retry):
        """Test scaffold imports handlers registry."""
        workflow_code, _ = generator.generate(
            workflow_with_retry,
            mode="split",
        )

        assert "from .handlers import registry" in workflow_code

    def test_scaffold_has_verification_functions(self, generator, workflow_with_retry):
        """Test scaffold has verification functions."""
        workflow_code, _ = generator.generate(
            workflow_with_retry,
            mode="split",
        )

        assert "def verify_handlers()" in workflow_code
        assert "def list_missing_handlers()" in workflow_code

    def test_scaffold_step_wrappers_delegate_to_registry(self, generator, workflow_with_retry):
        """Test step wrappers delegate to registry."""
        workflow_code, _ = generator.generate(
            workflow_with_retry,
            mode="split",
        )

        # Should use handler_registry.invoke
        assert "handler_registry.invoke" in workflow_code

    def test_scaffold_includes_retry_decorator(self, generator, workflow_with_retry):
        """Test scaffold includes retry in decorator."""
        workflow_code, _ = generator.generate(
            workflow_with_retry,
            mode="split",
        )

        assert "@durable_step(retry_count=5)" in workflow_code

    def test_scaffold_no_todo_placeholders(self, generator, workflow_with_retry):
        """Test scaffold does not have TODO placeholders in step functions."""
        workflow_code, _ = generator.generate(
            workflow_with_retry,
            mode="split",
        )

        # The scaffold should delegate, not have TODOs
        # Note: It may have "Implement" in comments but not "TODO: Implement X logic"
        lines_with_todo = [
            line for line in workflow_code.split("\n")
            if "# TODO: Implement" in line and "logic" in line
        ]
        assert len(lines_with_todo) == 0


class TestHandlersTemplateContent:
    """Tests for the content of generated handlers.py."""

    @pytest.fixture
    def workflow_with_steps(self):
        """Create a workflow with multiple steps."""
        return Workflow(
            name="multi_step_workflow",
            nodes=[
                StepNode(id="step1", label="Step One", is_terminal=False),
                StepNode(id="step2", label="Step Two", options=NodeOptions(retry=2)),
                StepNode(id="error_handler", label="Error Handler", is_error_handler=True),
            ],
            edges=[
                Edge(source="step1", target="step2"),
            ],
            entry_point="step1",
        )

    @pytest.fixture
    def generator(self):
        """Create a CodeGenerator instance."""
        return CodeGenerator()

    def test_handlers_contains_preservation_warning(self, generator, workflow_with_steps):
        """Test handlers contains preservation warning."""
        _, handlers_code = generator.generate(
            workflow_with_steps,
            mode="split",
        )

        assert "USER-MAINTAINED FILE" in handlers_code

    def test_handlers_imports_runtime(self, generator, workflow_with_steps):
        """Test handlers imports runtime components."""
        _, handlers_code = generator.generate(
            workflow_with_steps,
            mode="split",
        )

        assert "from durable_lambda.runtime import" in handlers_code
        assert "HandlerContext" in handlers_code
        assert "HandlerRegistry" in handlers_code
        assert "Result" in handlers_code

    def test_handlers_creates_registry(self, generator, workflow_with_steps):
        """Test handlers creates registry."""
        _, handlers_code = generator.generate(
            workflow_with_steps,
            mode="split",
        )

        assert "registry = HandlerRegistry" in handlers_code

    def test_handlers_has_stubs_for_all_steps(self, generator, workflow_with_steps):
        """Test handlers has stubs for all steps."""
        _, handlers_code = generator.generate(
            workflow_with_steps,
            mode="split",
        )

        assert '@registry.handler("step1"' in handlers_code
        assert '@registry.handler("step2"' in handlers_code
        assert '@registry.handler("error_handler"' in handlers_code

    def test_handlers_has_todo_placeholders(self, generator, workflow_with_steps):
        """Test handlers has TODO placeholders."""
        _, handlers_code = generator.generate(
            workflow_with_steps,
            mode="split",
        )

        assert "# TODO:" in handlers_code

    def test_handlers_error_handler_documented(self, generator, workflow_with_steps):
        """Test error handlers are specially documented."""
        _, handlers_code = generator.generate(
            workflow_with_steps,
            mode="split",
        )

        assert "ERROR HANDLER" in handlers_code

    def test_handlers_has_async_example(self, generator, workflow_with_steps):
        """Test handlers has async handler example."""
        _, handlers_code = generator.generate(
            workflow_with_steps,
            mode="split",
        )

        assert "async def" in handlers_code or "async_example" in handlers_code

    def test_handlers_has_fallback_example(self, generator, workflow_with_steps):
        """Test handlers has fallback handler example."""
        _, handlers_code = generator.generate(
            workflow_with_steps,
            mode="split",
        )

        assert "@registry.fallback" in handlers_code


class TestCollectSteps:
    """Tests for the _collect_steps helper method."""

    @pytest.fixture
    def generator(self):
        """Create a CodeGenerator instance."""
        return CodeGenerator()

    def test_collect_steps_basic(self, generator):
        """Test collecting basic step information."""
        workflow = Workflow(
            name="test",
            nodes=[
                StepNode(id="my_step", label="My Step"),
            ],
            edges=[],
        )

        steps = generator._collect_steps(workflow)

        assert len(steps) == 1
        assert steps[0]["id"] == "my_step"
        assert steps[0]["label"] == "My Step"
        assert steps[0]["func_name"] == "my_step"

    def test_collect_steps_with_retry(self, generator):
        """Test collecting step with retry config."""
        workflow = Workflow(
            name="test",
            nodes=[
                StepNode(
                    id="retry_step",
                    label="Retry Step",
                    options=NodeOptions(retry=3),
                ),
            ],
            edges=[],
        )

        steps = generator._collect_steps(workflow)

        assert steps[0]["has_retry"] is True
        assert steps[0]["retry_count"] == 3
        assert steps[0]["metadata"]["retry"] == 3

    def test_collect_steps_error_handler(self, generator):
        """Test collecting error handler step."""
        workflow = Workflow(
            name="test",
            nodes=[
                StepNode(
                    id="handle_error",
                    label="Handle Error",
                    is_error_handler=True,
                ),
            ],
            edges=[],
        )

        steps = generator._collect_steps(workflow)

        assert steps[0]["is_error_handler"] is True

    def test_collect_steps_function_name_conversion(self, generator):
        """Test function name conversion."""
        workflow = Workflow(
            name="test",
            nodes=[
                StepNode(id="ProcessOrder", label="Process Order"),
                StepNode(id="validate-input", label="Validate Input"),
                StepNode(id="step with spaces", label="Step With Spaces"),
            ],
            edges=[],
        )

        steps = generator._collect_steps(workflow)

        assert steps[0]["func_name"] == "process_order"
        assert steps[1]["func_name"] == "validate_input"
        assert steps[2]["func_name"] == "step_with_spaces"


class TestGeneratedCodeValidity:
    """Tests that generated code is valid Python."""

    @pytest.fixture
    def complex_workflow(self):
        """Create a complex workflow for testing."""
        return Workflow(
            name="complex_workflow",
            description="A complex workflow with various features",
            nodes=[
                StepNode(id="start", label="Start", is_terminal=False),
                StepNode(
                    id="process",
                    label="Process Data",
                    options=NodeOptions(retry=3, backoff="exponential"),
                    is_terminal=False,
                ),
                WaitNode(id="wait", label="Wait", duration=Duration(30)),
                StepNode(id="end", label="End", is_terminal=True),
            ],
            edges=[
                Edge(source="start", target="process"),
                Edge(source="process", target="wait"),
                Edge(source="wait", target="end"),
            ],
            entry_point="start",
        )

    @pytest.fixture
    def generator(self):
        """Create a CodeGenerator instance."""
        return CodeGenerator()

    def test_workflow_code_compiles(self, generator, complex_workflow):
        """Test that workflow.py compiles."""
        workflow_code, _ = generator.generate(
            complex_workflow,
            mode="split",
        )

        # Should compile without syntax errors
        compile(workflow_code, "<workflow.py>", "exec")

    def test_handlers_code_compiles(self, generator, complex_workflow):
        """Test that handlers.py compiles."""
        _, handlers_code = generator.generate(
            complex_workflow,
            mode="split",
        )

        # Should compile without syntax errors
        compile(handlers_code, "<handlers.py>", "exec")

    def test_single_mode_code_compiles(self, generator, complex_workflow):
        """Test that single mode code compiles."""
        code = generator.generate(
            complex_workflow,
            mode="single",
        )

        # Should compile without syntax errors
        compile(code, "<single.py>", "exec")
