"""Tests for Mermaid flowchart parser."""

import pytest

from durable_lambda.ast.nodes import (
    CallbackNode,
    DecisionNode,
    Duration,
    EdgeType,
    InvokeNode,
    LoopNode,
    NodeShape,
    StepNode,
    WaitNode,
)
from durable_lambda.parsers.base import ParseError
from durable_lambda.parsers.mermaid.parser import MermaidParser


class TestMermaidNodeShapes:
    """Test parsing of all 6 Mermaid node shapes."""

    @pytest.fixture
    def parser(self):
        return MermaidParser()

    def test_parse_rectangle_node(self, parser):
        """Rectangle [label] -> Step node."""
        mermaid = "flowchart TD\n    A[Process Order]"
        workflow = parser.parse(mermaid)
        assert len(workflow.nodes) == 1
        node = workflow.nodes[0]
        assert node.id == "A"
        assert node.label == "Process Order"
        assert node.shape == NodeShape.RECTANGLE
        assert isinstance(node, StepNode)

    def test_parse_rectangle_with_retry(self, parser):
        """Rectangle with retry option."""
        mermaid = "flowchart TD\n    A[Process Order retry=3]"
        workflow = parser.parse(mermaid)
        node = workflow.nodes[0]
        assert isinstance(node, StepNode)
        assert node.options is not None
        assert node.options.retry == 3

    def test_parse_rectangle_with_timeout(self, parser):
        """Rectangle with timeout option."""
        mermaid = "flowchart TD\n    A[Process Order timeout=30s]"
        workflow = parser.parse(mermaid)
        node = workflow.nodes[0]
        assert isinstance(node, StepNode)
        assert node.options is not None
        assert node.options.timeout == Duration.from_seconds(30)

    def test_parse_diamond_node(self, parser):
        """Diamond {label} -> Decision node."""
        mermaid = "flowchart TD\n    D{Is Valid?}"
        workflow = parser.parse(mermaid)
        node = workflow.nodes[0]
        assert node.id == "D"
        assert node.label == "Is Valid?"
        assert node.shape == NodeShape.DIAMOND
        assert isinstance(node, DecisionNode)

    def test_parse_stadium_node_wait(self, parser):
        """Stadium ([wait:Xs]) -> Wait node."""
        mermaid = "flowchart TD\n    W([wait:30s])"
        workflow = parser.parse(mermaid)
        node = workflow.nodes[0]
        assert node.id == "W"
        assert node.shape == NodeShape.STADIUM
        assert isinstance(node, WaitNode)
        assert node.duration == Duration.from_seconds(30)

    def test_parse_stadium_wait_minutes(self, parser):
        """Stadium with minutes duration."""
        mermaid = "flowchart TD\n    W([wait:5m])"
        workflow = parser.parse(mermaid)
        node = workflow.nodes[0]
        assert isinstance(node, WaitNode)
        assert node.duration == Duration.from_minutes(5)

    def test_parse_stadium_wait_hours(self, parser):
        """Stadium with hours duration."""
        mermaid = "flowchart TD\n    W([wait:2h])"
        workflow = parser.parse(mermaid)
        node = workflow.nodes[0]
        assert isinstance(node, WaitNode)
        assert node.duration == Duration.from_hours(2)

    def test_parse_stadium_wait_days(self, parser):
        """Stadium with days duration."""
        mermaid = "flowchart TD\n    W([wait:1d])"
        workflow = parser.parse(mermaid)
        node = workflow.nodes[0]
        assert isinstance(node, WaitNode)
        assert node.duration == Duration.from_days(1)

    def test_parse_circle_node_callback(self, parser):
        """Circle ((callback:name)) -> Callback node."""
        mermaid = "flowchart TD\n    C((callback:approval))"
        workflow = parser.parse(mermaid)
        node = workflow.nodes[0]
        assert node.id == "C"
        assert node.shape == NodeShape.CIRCLE
        assert isinstance(node, CallbackNode)
        assert node.callback_name == "approval"

    def test_parse_circle_callback_with_timeout(self, parser):
        """Callback with timeout configuration."""
        mermaid = "flowchart TD\n    C((callback:approval timeout=10m))"
        workflow = parser.parse(mermaid)
        node = workflow.nodes[0]
        assert isinstance(node, CallbackNode)
        assert node.timeout == Duration.from_minutes(10)

    def test_parse_circle_callback_with_heartbeat(self, parser):
        """Callback with heartbeat configuration."""
        mermaid = "flowchart TD\n    C((callback:approval timeout=10m heartbeat=60s))"
        workflow = parser.parse(mermaid)
        node = workflow.nodes[0]
        assert isinstance(node, CallbackNode)
        assert node.timeout == Duration.from_minutes(10)
        assert node.heartbeat == Duration.from_seconds(60)

    def test_parse_subroutine_node(self, parser):
        """Subroutine [[label]] -> Invoke node."""
        mermaid = "flowchart TD\n    S[[Process Subworkflow]]"
        workflow = parser.parse(mermaid)
        node = workflow.nodes[0]
        assert node.id == "S"
        assert node.shape == NodeShape.SUBROUTINE
        assert isinstance(node, InvokeNode)

    def test_parse_subroutine_invoke(self, parser):
        """Subroutine with explicit handler name."""
        mermaid = "flowchart TD\n    S[[invoke:other_handler]]"
        workflow = parser.parse(mermaid)
        node = workflow.nodes[0]
        assert isinstance(node, InvokeNode)
        assert node.handler == "other_handler"

    def test_parse_hexagon_foreach(self, parser):
        """Hexagon {{foreach:items}} -> Loop node."""
        mermaid = "flowchart TD\n    L{{foreach:items}}"
        workflow = parser.parse(mermaid)
        node = workflow.nodes[0]
        assert node.id == "L"
        assert node.shape == NodeShape.HEXAGON
        assert isinstance(node, LoopNode)
        assert node.loop_type == "foreach"
        assert node.loop_over == "items"

    def test_parse_hexagon_while(self, parser):
        """Hexagon with while loop."""
        mermaid = "flowchart TD\n    L{{while:has_more}}"
        workflow = parser.parse(mermaid)
        node = workflow.nodes[0]
        assert isinstance(node, LoopNode)
        assert node.loop_type == "while"

    def test_parse_hexagon_retry(self, parser):
        """Hexagon with retry block."""
        mermaid = "flowchart TD\n    L{{retry:3}}"
        workflow = parser.parse(mermaid)
        node = workflow.nodes[0]
        assert isinstance(node, LoopNode)
        assert node.loop_type == "retry"
        assert node.max_iterations == 3


class TestMermaidEdges:
    """Test parsing of all edge types and labels."""

    @pytest.fixture
    def parser(self):
        return MermaidParser()

    def test_parse_solid_edge(self, parser):
        """Solid arrow --> -> Sequential execution."""
        mermaid = "flowchart TD\n    A[Step1] --> B[Step2]"
        workflow = parser.parse(mermaid)
        assert len(workflow.edges) == 1
        edge = workflow.edges[0]
        assert edge.edge_type == EdgeType.SOLID
        assert edge.source == "A"
        assert edge.target == "B"
        assert edge.label is None

    def test_parse_solid_edge_with_label(self, parser):
        """Solid arrow with label -> Conditional branch."""
        mermaid = "flowchart TD\n    A{Check} -->|yes| B[Accept]"
        workflow = parser.parse(mermaid)
        edge = workflow.edges[0]
        assert edge.label == "yes"

    def test_parse_dotted_edge(self, parser):
        """Dotted arrow -.-> -> Error/exception path."""
        mermaid = "flowchart TD\n    A[Risky] -.-> E[Handle Error]"
        workflow = parser.parse(mermaid)
        edge = workflow.edges[0]
        assert edge.edge_type == EdgeType.DOTTED

    def test_parse_dotted_edge_with_error_type(self, parser):
        """Dotted arrow with error type label."""
        mermaid = "flowchart TD\n    A[Risky] -.->|ValueError| E[Handle]"
        workflow = parser.parse(mermaid)
        edge = workflow.edges[0]
        assert edge.edge_type == EdgeType.DOTTED
        assert edge.label == "ValueError"

    def test_parse_thick_edge(self, parser):
        """Thick arrow ==> -> Retry path."""
        mermaid = "flowchart TD\n    A[Step] ==> A"
        workflow = parser.parse(mermaid)
        edge = workflow.edges[0]
        assert edge.edge_type == EdgeType.THICK

    def test_parse_multiple_edges_same_source(self, parser):
        """Multiple edges from decision node."""
        mermaid = """flowchart TD
            D{Valid?} -->|yes| A[Accept]
            D -->|no| R[Reject]
        """
        workflow = parser.parse(mermaid)
        assert len(workflow.edges) == 2
        labels = {e.label for e in workflow.edges}
        assert labels == {"yes", "no"}


class TestMermaidSubgraphs:
    """Test parsing of subgraphs."""

    @pytest.fixture
    def parser(self):
        return MermaidParser()

    def test_parse_parallel_subgraph(self, parser):
        """Parallel subgraph -> Concurrent execution."""
        mermaid = """flowchart TD
            subgraph parallel_tasks [parallel]
                A[Task 1]
                B[Task 2]
                C[Task 3]
            end
        """
        workflow = parser.parse(mermaid)
        assert len(workflow.subgraphs) == 1
        assert workflow.subgraphs[0].title == "parallel"
        assert len(workflow.subgraphs[0].nodes) == 3

    def test_parse_try_subgraph(self, parser):
        """Try subgraph -> Exception handling block."""
        mermaid = """flowchart TD
            subgraph try_block [try]
                A[Risky Operation]
            end
        """
        workflow = parser.parse(mermaid)
        assert workflow.subgraphs[0].title == "try"

    def test_parse_transaction_subgraph(self, parser):
        """Transaction subgraph."""
        mermaid = """flowchart TD
            subgraph tx [transaction]
                A[Debit]
                B[Credit]
            end
        """
        workflow = parser.parse(mermaid)
        assert workflow.subgraphs[0].title == "transaction"


class TestMermaidReservedNodes:
    """Test handling of reserved node IDs."""

    @pytest.fixture
    def parser(self):
        return MermaidParser()

    def test_parse_start_node(self, parser):
        """Start node recognized as entry point."""
        mermaid = "flowchart TD\n    Start[Begin] --> A[Step1]"
        workflow = parser.parse(mermaid)
        assert workflow.entry_point == "Start"

    def test_parse_end_node(self, parser):
        """End node recognized as terminal."""
        mermaid = "flowchart TD\n    A[Step1] --> End[Complete]"
        workflow = parser.parse(mermaid)
        assert "End" in workflow.terminal_nodes

    def test_parse_begin_end_variants(self, parser):
        """Alternative reserved IDs: BEGIN, END."""
        mermaid = """flowchart TD
    BEGIN[Start] --> A[Step]
    A --> END[Done]
"""
        workflow = parser.parse(mermaid)
        assert workflow.entry_point == "BEGIN"
        assert "END" in workflow.terminal_nodes


class TestMermaidValidation:
    """Test validation functionality."""

    @pytest.fixture
    def parser(self):
        return MermaidParser()

    def test_validate_valid_flowchart(self, parser):
        """Valid flowchart passes validation."""
        mermaid = "flowchart TD\n    A[Step] --> B[Done]"
        errors = parser.validate(mermaid)
        assert errors == []

    def test_validate_missing_declaration(self, parser):
        """Missing flowchart declaration fails validation."""
        mermaid = "A[Step] --> B[Done]"
        errors = parser.validate(mermaid)
        assert len(errors) > 0

    def test_validate_unclosed_subgraph(self, parser):
        """Unclosed subgraph fails validation."""
        mermaid = """flowchart TD
            subgraph test [test]
                A[Step]
        """
        errors = parser.validate(mermaid)
        assert any("unclosed" in e.lower() or "end" in e.lower() for e in errors)

    def test_parse_missing_declaration_raises(self, parser):
        """Parse raises error on missing declaration."""
        mermaid = "A[Step] --> B[Done]"
        with pytest.raises(ParseError):
            parser.parse(mermaid)


class TestMermaidComplexWorkflows:
    """Test parsing complex workflow patterns."""

    @pytest.fixture
    def parser(self):
        return MermaidParser()

    def test_order_processing_workflow(self, parser):
        """Parse complete order processing workflow."""
        mermaid = """flowchart TD
            Start[Receive Order]
            Validate{Validate Order}
            Start --> Validate
            Validate -->|valid| Process[Process Payment retry=3]
            Validate -->|invalid| Reject[Reject Order]
            Process --> Wait([wait:5s])
            Wait --> Ship[Ship Order]
            Ship --> End[Complete]
            Reject --> End
        """
        workflow = parser.parse(mermaid)

        # Check nodes
        assert len(workflow.nodes) >= 6
        node_ids = {n.id for n in workflow.nodes}
        assert "Start" in node_ids
        assert "Validate" in node_ids
        assert "Process" in node_ids
        assert "Wait" in node_ids
        assert "Ship" in node_ids

        # Check edges
        assert len(workflow.edges) >= 6

        # Check entry and exit points
        assert workflow.entry_point == "Start"
        assert "End" in workflow.terminal_nodes

    def test_callback_workflow(self, parser):
        """Parse workflow with callback."""
        mermaid = """flowchart TD
            Start[Submit]
            Send[Send for Approval]
            Wait((callback:approval timeout=10m))
            Start --> Send
            Send --> Wait
            Wait -->|approved| Process[Process]
            Wait -->|rejected| Deny[Deny]
        """
        workflow = parser.parse(mermaid)

        # Find callback node
        callback_nodes = [n for n in workflow.nodes if isinstance(n, CallbackNode)]
        assert len(callback_nodes) == 1
        callback = callback_nodes[0]
        assert callback.callback_name == "approval"
        assert callback.timeout == Duration.from_minutes(10)
