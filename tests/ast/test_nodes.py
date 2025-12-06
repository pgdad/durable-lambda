"""Tests for AST node definitions."""

import pytest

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
    NodeType,
    ParallelNode,
    StepNode,
    Subgraph,
    TransactionNode,
    WaitNode,
    Workflow,
)


class TestDuration:
    """Test Duration class."""

    def test_from_seconds(self):
        """Create duration from seconds."""
        d = Duration.from_seconds(30)
        assert d.total_seconds == 30

    def test_from_minutes(self):
        """Create duration from minutes."""
        d = Duration.from_minutes(5)
        assert d.total_seconds == 300

    def test_from_hours(self):
        """Create duration from hours."""
        d = Duration.from_hours(2)
        assert d.total_seconds == 7200

    def test_from_days(self):
        """Create duration from days."""
        d = Duration.from_days(1)
        assert d.total_seconds == 86400

    def test_to_code_seconds(self):
        """Generate code for seconds duration."""
        d = Duration.from_seconds(30)
        code = d.to_code()
        assert "Duration" in code
        assert "30" in code or "seconds" in code.lower()

    def test_to_code_minutes(self):
        """Generate code for minutes duration."""
        d = Duration.from_minutes(5)
        code = d.to_code()
        assert "Duration" in code

    def test_equality(self):
        """Test duration equality."""
        d1 = Duration.from_seconds(60)
        d2 = Duration.from_minutes(1)
        assert d1 == d2

    def test_string_representation(self):
        """Test string representation."""
        d = Duration.from_seconds(30)
        s = str(d)
        assert "30" in s or "second" in s.lower()


class TestNodeOptions:
    """Test NodeOptions class."""

    def test_default_options(self):
        """Default options have no values."""
        opts = NodeOptions()
        assert opts.retry is None
        assert opts.backoff is None
        assert opts.timeout is None

    def test_retry_option(self):
        """Create options with retry."""
        opts = NodeOptions(retry=3)
        assert opts.retry == 3

    def test_backoff_option(self):
        """Create options with backoff."""
        opts = NodeOptions(retry=3, backoff="exponential")
        assert opts.backoff == "exponential"

    def test_timeout_option(self):
        """Create options with timeout."""
        opts = NodeOptions(timeout=Duration.from_seconds(30))
        assert opts.timeout.total_seconds == 30


class TestStepNode:
    """Test StepNode class."""

    def test_create_step_node(self):
        """Create basic step node."""
        node = StepNode(
            id="process",
            label="Process Order",
            node_type=NodeType.STEP,
            shape=NodeShape.RECTANGLE,
        )
        assert node.id == "process"
        assert node.label == "Process Order"
        assert node.node_type == NodeType.STEP
        assert node.shape == NodeShape.RECTANGLE

    def test_step_node_with_options(self):
        """Create step node with options."""
        node = StepNode(
            id="process",
            label="Process Order",
            node_type=NodeType.STEP,
            shape=NodeShape.RECTANGLE,
            options=NodeOptions(retry=3, timeout=Duration.from_seconds(30)),
        )
        assert node.options.retry == 3
        assert node.options.timeout.total_seconds == 30

    def test_terminal_step_node(self):
        """Create terminal step node."""
        node = StepNode(
            id="end",
            label="End",
            node_type=NodeType.STEP,
            shape=NodeShape.RECTANGLE,
            is_terminal=True,
        )
        assert node.is_terminal

    def test_error_handler_node(self):
        """Create error handler step node."""
        node = StepNode(
            id="handle_error",
            label="Handle Error",
            node_type=NodeType.STEP,
            shape=NodeShape.RECTANGLE,
            is_error_handler=True,
        )
        assert node.is_error_handler


class TestDecisionNode:
    """Test DecisionNode class."""

    def test_create_decision_node(self):
        """Create decision node with branches."""
        node = DecisionNode(
            id="check",
            label="Is Valid?",
            node_type=NodeType.DECISION,
            shape=NodeShape.DIAMOND,
            condition_field="status",
            branches={"approved": "process", "rejected": "reject"},
            default="error",
        )
        assert node.id == "check"
        assert node.field == "status"
        assert node.branches["approved"] == "process"
        assert node.branches["rejected"] == "reject"
        assert node.default == "error"

    def test_decision_node_without_default(self):
        """Create decision node without default branch."""
        node = DecisionNode(
            id="check",
            label="Check",
            node_type=NodeType.DECISION,
            shape=NodeShape.DIAMOND,
            branches={"yes": "proceed", "no": "stop"},
        )
        assert node.default is None


class TestWaitNode:
    """Test WaitNode class."""

    def test_create_wait_node(self):
        """Create wait node with duration."""
        node = WaitNode(
            id="pause",
            label="Wait",
            node_type=NodeType.WAIT,
            shape=NodeShape.STADIUM,
            duration=Duration.from_seconds(30),
        )
        assert node.id == "pause"
        assert node.duration.total_seconds == 30

    def test_wait_node_minutes(self):
        """Create wait node with minutes."""
        node = WaitNode(
            id="pause",
            label="Wait",
            node_type=NodeType.WAIT,
            shape=NodeShape.STADIUM,
            duration=Duration.from_minutes(5),
        )
        assert node.duration.total_seconds == 300


class TestCallbackNode:
    """Test CallbackNode class."""

    def test_create_callback_node(self):
        """Create callback node."""
        node = CallbackNode(
            id="await",
            label="Await Approval",
            node_type=NodeType.CALLBACK,
            shape=NodeShape.CIRCLE,
            callback_name="approval",
        )
        assert node.id == "await"
        assert node.callback_name == "approval"

    def test_callback_node_with_timeout(self):
        """Create callback node with timeout."""
        node = CallbackNode(
            id="await",
            label="Await",
            node_type=NodeType.CALLBACK,
            shape=NodeShape.CIRCLE,
            callback_name="approval",
            timeout=Duration.from_minutes(10),
        )
        assert node.timeout.total_seconds == 600

    def test_callback_node_with_heartbeat(self):
        """Create callback node with heartbeat."""
        node = CallbackNode(
            id="await",
            label="Await",
            node_type=NodeType.CALLBACK,
            shape=NodeShape.CIRCLE,
            callback_name="approval",
            timeout=Duration.from_minutes(10),
            heartbeat=Duration.from_seconds(60),
        )
        assert node.heartbeat.total_seconds == 60

    def test_callback_node_with_handlers(self):
        """Create callback node with success/timeout handlers."""
        node = CallbackNode(
            id="await",
            label="Await",
            node_type=NodeType.CALLBACK,
            shape=NodeShape.CIRCLE,
            callback_name="approval",
            on_success="process",
            on_timeout="handle_timeout",
        )
        assert node.on_success == "process"
        assert node.on_timeout == "handle_timeout"


class TestParallelNode:
    """Test ParallelNode class."""

    def test_create_parallel_node(self):
        """Create parallel execution node."""
        node = ParallelNode(
            id="parallel",
            label="Parallel Tasks",
            node_type=NodeType.PARALLEL,
            shape=NodeShape.RECTANGLE,
            parallel_steps=["task1", "task2", "task3"],
        )
        assert node.id == "parallel"
        assert len(node.parallel_steps) == 3
        assert "task1" in node.parallel_steps

    def test_parallel_node_with_join(self):
        """Create parallel node with join strategy."""
        node = ParallelNode(
            id="parallel",
            label="Parallel",
            node_type=NodeType.PARALLEL,
            shape=NodeShape.RECTANGLE,
            parallel_steps=["task1", "task2"],
            join="all",
        )
        assert node.join == "all"


class TestLoopNode:
    """Test LoopNode class."""

    def test_create_foreach_loop(self):
        """Create foreach loop node."""
        node = LoopNode(
            id="loop",
            label="Process Items",
            node_type=NodeType.LOOP,
            shape=NodeShape.HEXAGON,
            loop_type="foreach",
            loop_over="items",
            loop_var="item",
            body=["process"],
        )
        assert node.loop_type == "foreach"
        assert node.loop_over == "items"
        assert node.loop_var == "item"
        assert "process" in node.body

    def test_create_while_loop(self):
        """Create while loop node."""
        node = LoopNode(
            id="loop",
            label="Retry",
            node_type=NodeType.LOOP,
            shape=NodeShape.HEXAGON,
            loop_type="while",
            condition="has_more",
            body=["step"],
        )
        assert node.loop_type == "while"
        assert node.condition == "has_more"

    def test_create_retry_loop(self):
        """Create retry loop node."""
        node = LoopNode(
            id="loop",
            label="Retry",
            node_type=NodeType.LOOP,
            shape=NodeShape.HEXAGON,
            loop_type="retry",
            max_iterations=3,
            body=["step"],
        )
        assert node.loop_type == "retry"
        assert node.max_iterations == 3


class TestInvokeNode:
    """Test InvokeNode class."""

    def test_create_invoke_node(self):
        """Create invoke node."""
        node = InvokeNode(
            id="sub",
            label="Sub Workflow",
            node_type=NodeType.INVOKE,
            shape=NodeShape.SUBROUTINE,
            handler="other_handler",
        )
        assert node.id == "sub"
        assert node.handler == "other_handler"


class TestTransactionNode:
    """Test TransactionNode class."""

    def test_create_transaction_node(self):
        """Create transaction node."""
        node = TransactionNode(
            id="tx",
            label="Transfer",
            node_type=NodeType.TRANSACTION,
            shape=NodeShape.RECTANGLE,
            transaction_steps=["debit", "credit"],
        )
        assert node.id == "tx"
        assert len(node.transaction_steps) == 2

    def test_transaction_node_with_rollback(self):
        """Create transaction node with rollback handler."""
        node = TransactionNode(
            id="tx",
            label="Transfer",
            node_type=NodeType.TRANSACTION,
            shape=NodeShape.RECTANGLE,
            transaction_steps=["debit", "credit"],
            on_rollback="rollback_handler",
        )
        assert node.on_rollback == "rollback_handler"


class TestEdge:
    """Test Edge class."""

    def test_create_solid_edge(self):
        """Create solid edge."""
        edge = Edge(source="A", target="B")
        assert edge.source == "A"
        assert edge.target == "B"
        assert edge.edge_type == EdgeType.SOLID

    def test_create_dotted_edge(self):
        """Create dotted edge (error path)."""
        edge = Edge(source="A", target="B", edge_type=EdgeType.DOTTED)
        assert edge.edge_type == EdgeType.DOTTED

    def test_create_thick_edge(self):
        """Create thick edge (retry path)."""
        edge = Edge(source="A", target="A", edge_type=EdgeType.THICK)
        assert edge.edge_type == EdgeType.THICK

    def test_edge_with_label(self):
        """Create edge with label."""
        edge = Edge(source="A", target="B", label="yes")
        assert edge.label == "yes"


class TestSubgraph:
    """Test Subgraph class."""

    def test_create_subgraph(self):
        """Create subgraph."""
        nodes = [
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
        ]
        subgraph = Subgraph(id="parallel", title="parallel", nodes=nodes)
        assert subgraph.id == "parallel"
        assert subgraph.title == "parallel"
        assert len(subgraph.nodes) == 2


class TestWorkflow:
    """Test Workflow container class."""

    def test_create_workflow(self):
        """Create workflow with nodes and edges."""
        nodes = [
            StepNode(
                id="A",
                label="Step A",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
            ),
            StepNode(
                id="B",
                label="Step B",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
                is_terminal=True,
            ),
        ]
        edges = [Edge(source="A", target="B")]
        workflow = Workflow(name="test", nodes=nodes, edges=edges, entry_point="A")
        assert workflow.name == "test"
        assert len(workflow.nodes) == 2
        assert len(workflow.edges) == 1
        assert workflow.entry_point == "A"

    def test_get_node(self):
        """Get node by ID."""
        nodes = [
            StepNode(
                id="A",
                label="Step A",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
            ),
        ]
        workflow = Workflow(name="test", nodes=nodes, edges=[])
        node = workflow.get_node("A")
        assert node.id == "A"

    def test_get_nonexistent_node(self):
        """Get nonexistent node returns None."""
        workflow = Workflow(name="test", nodes=[], edges=[])
        node = workflow.get_node("nonexistent")
        assert node is None

    def test_workflow_with_terminal_nodes(self):
        """Workflow tracks terminal nodes."""
        nodes = [
            StepNode(
                id="A",
                label="Start",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
            ),
            StepNode(
                id="End",
                label="End",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
                is_terminal=True,
            ),
        ]
        workflow = Workflow(
            name="test", nodes=nodes, edges=[], terminal_nodes=["End"]
        )
        assert "End" in workflow.terminal_nodes

    def test_workflow_with_subgraphs(self):
        """Workflow with subgraphs."""
        nodes = [
            StepNode(
                id="A",
                label="Step",
                node_type=NodeType.STEP,
                shape=NodeShape.RECTANGLE,
            ),
        ]
        subgraph = Subgraph(id="sg", title="parallel", nodes=[])
        workflow = Workflow(name="test", nodes=nodes, edges=[], subgraphs=[subgraph])
        assert len(workflow.subgraphs) == 1

    def test_workflow_with_metadata(self):
        """Workflow with version and description."""
        workflow = Workflow(
            name="order-processing",
            nodes=[],
            edges=[],
            version="1.0",
            description="Process orders",
        )
        assert workflow.version == "1.0"
        assert workflow.description == "Process orders"
