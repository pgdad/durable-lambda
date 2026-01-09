"""Tests for Python code generator."""

import pytest

from durable_lambda.ast.nodes import (
    CallbackConfig,
    CallbackNode,
    DecisionNode,
    Duration,
    Edge,
    EdgeType,
    InvokeNode,
    LoopConfig,
    LoopNode,
    NodeOptions,
    NodeShape,
    NodeType,
    ParallelNode,
    StepNode,
    Subgraph,
    TransactionNode,
    WaitConfig,
    WaitNode,
    Workflow,
)
from durable_lambda.generator.codegen import CodeGenerator


class TestCodeGeneratorBasic:
    """Test basic code generation functionality."""

    @pytest.fixture
    def generator(self):
        return CodeGenerator()

    def test_generate_empty_workflow(self, generator):
        """Generate code for empty workflow."""
        workflow = Workflow(name="empty", nodes=[], edges=[])
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions
        assert "import" in code
        assert "durable_lambda" in code or "aws_durable" in code

    def test_generate_single_step(self, generator):
        """Generate code for single step workflow."""
        nodes = [
            StepNode(
                id="process",
                label="Process Order",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
                is_terminal=True,
            )
        ]
        workflow = Workflow(name="simple", nodes=nodes, edges=[], entry_point="process")
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions
        assert "def process" in code or "def process_order" in code
        assert "@durable_step" in code

    def test_generate_step_with_retry(self, generator):
        """Generate step with retry configuration."""
        nodes = [
            StepNode(
                id="risky",
                label="Risky Operation",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
                options=NodeOptions(retry=3, backoff="exponential"),
                is_terminal=True,
            )
        ]
        workflow = Workflow(name="retry_test", nodes=nodes, edges=[], entry_point="risky")
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions
        assert "retry" in code.lower() or "retry_count" in code.lower()
        assert "3" in code

    def test_generate_step_with_timeout(self, generator):
        """Generate step with timeout configuration."""
        nodes = [
            StepNode(
                id="timed",
                label="Timed Operation",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
                options=NodeOptions(timeout=Duration.from_seconds(30)),
                is_terminal=True,
            )
        ]
        workflow = Workflow(name="timeout_test", nodes=nodes, edges=[], entry_point="timed")
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions
        assert "timeout" in code.lower() or "30" in code


class TestCodeGeneratorDecision:
    """Test decision node code generation."""

    @pytest.fixture
    def generator(self):
        return CodeGenerator()

    def test_generate_decision_node(self, generator):
        """Generate decision with branches."""
        nodes = [
            DecisionNode(
                id="check",
                label="Check Status",
                node_type=NodeType.DECISION,
                shape=NodeShape.DIAMOND,
                condition_field="status",
                branches={"approved": "process", "rejected": "reject"},
                default="error",
            ),
            StepNode(
                id="process",
                label="Process",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
                is_terminal=True,
            ),
            StepNode(
                id="reject",
                label="Reject",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
                is_terminal=True,
            ),
            StepNode(
                id="error",
                label="Error",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
                is_terminal=True,
            ),
        ]
        edges = [
            Edge(source="check", target="process", label="approved"),
            Edge(source="check", target="reject", label="rejected"),
        ]
        workflow = Workflow(
            name="decision_test", nodes=nodes, edges=edges, entry_point="check"
        )
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions
        assert "if" in code or "match" in code
        assert "status" in code or "approved" in code or "rejected" in code


class TestCodeGeneratorWait:
    """Test wait node code generation."""

    @pytest.fixture
    def generator(self):
        return CodeGenerator()

    def test_generate_wait_seconds(self, generator):
        """Generate wait with seconds duration."""
        nodes = [
            WaitNode(
                id="pause",
                label="Wait",
                node_type=NodeType.WAIT,
                shape=NodeShape.STADIUM,
                duration=Duration.from_seconds(30),
            ),
            StepNode(
                id="continue",
                label="Continue",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
                is_terminal=True,
            ),
        ]
        edges = [Edge(source="pause", target="continue")]
        workflow = Workflow(
            name="wait_test", nodes=nodes, edges=edges, entry_point="pause"
        )
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions
        assert "wait" in code.lower()
        assert "Duration" in code or "30" in code

    def test_generate_wait_minutes(self, generator):
        """Generate wait with minutes duration."""
        nodes = [
            WaitNode(
                id="pause",
                label="Wait",
                node_type=NodeType.WAIT,
                shape=NodeShape.STADIUM,
                duration=Duration.from_minutes(5),
            ),
            StepNode(
                id="continue",
                label="Continue",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
                is_terminal=True,
            ),
        ]
        edges = [Edge(source="pause", target="continue")]
        workflow = Workflow(
            name="wait_test", nodes=nodes, edges=edges, entry_point="pause"
        )
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions
        assert "wait" in code.lower()
        assert "Duration" in code or "5" in code or "300" in code


class TestCodeGeneratorCallback:
    """Test callback node code generation."""

    @pytest.fixture
    def generator(self):
        return CodeGenerator()

    def test_generate_callback(self, generator):
        """Generate callback node."""
        nodes = [
            CallbackNode(
                id="await_approval",
                label="Await Approval",
                node_type=NodeType.CALLBACK,
                shape=NodeShape.CIRCLE,
                callback_name="approval",
                timeout=Duration.from_minutes(10),
            ),
            StepNode(
                id="process",
                label="Process",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
                is_terminal=True,
            ),
        ]
        edges = [Edge(source="await_approval", target="process")]
        workflow = Workflow(
            name="callback_test", nodes=nodes, edges=edges, entry_point="await_approval"
        )
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions
        assert "callback" in code.lower() or "create_callback" in code
        assert "approval" in code

    def test_generate_callback_with_heartbeat(self, generator):
        """Generate callback with heartbeat configuration."""
        nodes = [
            CallbackNode(
                id="await_approval",
                label="Await Approval",
                node_type=NodeType.CALLBACK,
                shape=NodeShape.CIRCLE,
                callback_name="approval",
                timeout=Duration.from_minutes(10),
                heartbeat=Duration.from_seconds(60),
            ),
            StepNode(
                id="process",
                label="Process",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
                is_terminal=True,
            ),
        ]
        edges = [Edge(source="await_approval", target="process")]
        workflow = Workflow(
            name="callback_test", nodes=nodes, edges=edges, entry_point="await_approval"
        )
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions
        assert "heartbeat" in code.lower() or "60" in code


class TestCodeGeneratorParallel:
    """Test parallel node code generation."""

    @pytest.fixture
    def generator(self):
        return CodeGenerator()

    def test_generate_parallel(self, generator):
        """Generate parallel execution."""
        nodes = [
            ParallelNode(
                id="parallel_tasks",
                label="Parallel Tasks",
                node_type=NodeType.PARALLEL,
                shape=NodeShape.RECTANGLE,
                parallel_steps=["task1", "task2", "task3"],
                join="all",
            ),
            StepNode(
                id="task1",
                label="Task 1",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
            ),
            StepNode(
                id="task2",
                label="Task 2",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
            ),
            StepNode(
                id="task3",
                label="Task 3",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
            ),
            StepNode(
                id="done",
                label="Done",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
                is_terminal=True,
            ),
        ]
        edges = [Edge(source="parallel_tasks", target="done")]
        workflow = Workflow(
            name="parallel_test", nodes=nodes, edges=edges, entry_point="parallel_tasks"
        )
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions
        # Should generate parallel execution code
        assert "task1" in code.lower() or "task_1" in code.lower()


class TestCodeGeneratorLoop:
    """Test loop node code generation."""

    @pytest.fixture
    def generator(self):
        return CodeGenerator()

    def test_generate_foreach_loop(self, generator):
        """Generate foreach loop."""
        nodes = [
            LoopNode(
                id="process_items",
                label="Process Items",
                node_type=NodeType.LOOP,
                shape=NodeShape.HEXAGON,
                loop_type="foreach",
                loop_over="items",
                loop_var="item",
                body=["process_single"],
            ),
            StepNode(
                id="process_single",
                label="Process Single",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
            ),
            StepNode(
                id="done",
                label="Done",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
                is_terminal=True,
            ),
        ]
        edges = [Edge(source="process_items", target="done")]
        workflow = Workflow(
            name="loop_test", nodes=nodes, edges=edges, entry_point="process_items"
        )
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions
        assert "for" in code or "items" in code

    def test_generate_while_loop(self, generator):
        """Generate while loop."""
        nodes = [
            LoopNode(
                id="retry_loop",
                label="Retry Loop",
                node_type=NodeType.LOOP,
                shape=NodeShape.HEXAGON,
                loop_type="while",
                condition="has_more",
                body=["process"],
            ),
            StepNode(
                id="process",
                label="Process",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
            ),
            StepNode(
                id="done",
                label="Done",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
                is_terminal=True,
            ),
        ]
        edges = [Edge(source="retry_loop", target="done")]
        workflow = Workflow(
            name="while_test", nodes=nodes, edges=edges, entry_point="retry_loop"
        )
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions
        assert "while" in code or "has_more" in code


class TestCodeGeneratorInvoke:
    """Test invoke node code generation."""

    @pytest.fixture
    def generator(self):
        return CodeGenerator()

    def test_generate_invoke(self, generator):
        """Generate nested workflow invocation."""
        nodes = [
            InvokeNode(
                id="sub_workflow",
                label="Sub Workflow",
                node_type=NodeType.INVOKE,
                shape=NodeShape.SUBROUTINE,
                handler="other_handler",
            ),
            StepNode(
                id="continue",
                label="Continue",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
                is_terminal=True,
            ),
        ]
        edges = [Edge(source="sub_workflow", target="continue")]
        workflow = Workflow(
            name="invoke_test", nodes=nodes, edges=edges, entry_point="sub_workflow"
        )
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions
        assert "other_handler" in code


class TestCodeGeneratorTransaction:
    """Test transaction node code generation."""

    @pytest.fixture
    def generator(self):
        return CodeGenerator()

    def test_generate_transaction(self, generator):
        """Generate transaction block with rollback."""
        nodes = [
            TransactionNode(
                id="transfer",
                label="Transfer",
                node_type=NodeType.TRANSACTION,
                shape=NodeShape.RECTANGLE,
                transaction_steps=["debit", "credit"],
                on_rollback="rollback_handler",
            ),
            StepNode(
                id="debit",
                label="Debit",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
            ),
            StepNode(
                id="credit",
                label="Credit",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
            ),
            StepNode(
                id="rollback_handler",
                label="Rollback",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
            ),
            StepNode(
                id="done",
                label="Done",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
                is_terminal=True,
            ),
        ]
        edges = [Edge(source="transfer", target="done")]
        workflow = Workflow(
            name="tx_test", nodes=nodes, edges=edges, entry_point="transfer"
        )
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions
        assert "debit" in code.lower()
        assert "credit" in code.lower()


class TestCodeGeneratorEdges:
    """Test edge handling in code generation."""

    @pytest.fixture
    def generator(self):
        return CodeGenerator()

    def test_generate_error_edge(self, generator):
        """Generate error handling from dotted edge."""
        nodes = [
            StepNode(
                id="risky",
                label="Risky",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
                on_error="handle_error",
            ),
            StepNode(
                id="handle_error",
                label="Handle Error",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
                is_error_handler=True,
                is_terminal=True,
            ),
            StepNode(
                id="success",
                label="Success",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
                is_terminal=True,
            ),
        ]
        edges = [
            Edge(source="risky", target="success"),
            Edge(source="risky", target="handle_error", edge_type=EdgeType.DOTTED),
        ]
        workflow = Workflow(
            name="error_test", nodes=nodes, edges=edges, entry_point="risky"
        )
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions
        assert "try" in code or "except" in code or "error" in code.lower()


class TestCodeGeneratorCompleteWorkflow:
    """Test complete workflow code generation."""

    @pytest.fixture
    def generator(self):
        return CodeGenerator()

    def test_generate_order_processing_workflow(self, generator):
        """Generate complete order processing workflow."""
        nodes = [
            StepNode(
                id="receive",
                label="Receive Order",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
            ),
            DecisionNode(
                id="validate",
                label="Validate",
                node_type=NodeType.DECISION,
                shape=NodeShape.DIAMOND,
                condition_field="valid",
                branches={"true": "process", "false": "reject"},
            ),
            StepNode(
                id="process",
                label="Process Payment",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
                options=NodeOptions(retry=3),
            ),
            StepNode(
                id="reject",
                label="Reject Order",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
                is_terminal=True,
            ),
            WaitNode(
                id="wait",
                label="Wait",
                node_type=NodeType.WAIT,
                shape=NodeShape.STADIUM,
                duration=Duration.from_seconds(5),
            ),
            StepNode(
                id="ship",
                label="Ship Order",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
            ),
            StepNode(
                id="complete",
                label="Complete",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
                is_terminal=True,
            ),
        ]
        edges = [
            Edge(source="receive", target="validate"),
            Edge(source="validate", target="process", label="valid"),
            Edge(source="validate", target="reject", label="invalid"),
            Edge(source="process", target="wait"),
            Edge(source="wait", target="ship"),
            Edge(source="ship", target="complete"),
        ]
        workflow = Workflow(
            name="order_processing",
            nodes=nodes,
            edges=edges,
            entry_point="receive",
            terminal_nodes=["complete", "reject"],
        )
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions

        # Check imports
        assert "from aws_durable" in code or "durable" in code

        # Check decorators
        assert "@durable_step" in code
        assert "@durable_execution" in code

        # Check function definitions
        assert "def " in code

        # Check it's valid Python (basic syntax check)
        compile(code, "<string>", "exec")

    def test_generated_code_is_valid_python(self, generator):
        """Ensure generated code is syntactically valid Python."""
        nodes = [
            StepNode(
                id="step1",
                label="Step 1",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
            ),
            StepNode(
                id="step2",
                label="Step 2",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
                is_terminal=True,
            ),
        ]
        edges = [Edge(source="step1", target="step2")]
        workflow = Workflow(
            name="syntax_test", nodes=nodes, edges=edges, entry_point="step1"
        )
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions

        # This will raise SyntaxError if code is invalid
        compile(code, "<string>", "exec")
