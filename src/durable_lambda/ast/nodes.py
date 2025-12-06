"""AST node definitions for unified workflow representation.

This module defines the intermediate representation (IR) used by all parsers
and the code generator. All input formats (Mermaid, YAML DSL, ASL) are
converted to this common representation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class NodeType(Enum):
    """Type of workflow node."""

    STEP = "step"
    DECISION = "decision"
    WAIT = "wait"
    CALLBACK = "callback"
    PARALLEL = "parallel"
    LOOP = "loop"
    INVOKE = "invoke"
    TRANSACTION = "transaction"
    ENTRY = "entry"
    EXIT = "exit"


class NodeShape(Enum):
    """Mermaid node shapes mapped to operations."""

    RECTANGLE = "rectangle"  # [label] -> Step
    DIAMOND = "diamond"  # {label} -> Decision
    STADIUM = "stadium"  # ([label]) -> Wait
    CIRCLE = "circle"  # ((label)) -> Callback
    SUBROUTINE = "subroutine"  # [[label]] -> Invoke
    HEXAGON = "hexagon"  # {{label}} -> Loop


class EdgeType(Enum):
    """Type of edge between nodes."""

    SOLID = "solid"  # --> Sequential
    DOTTED = "dotted"  # -.-> Error path
    THICK = "thick"  # ==> Retry path


@dataclass
class Duration:
    """Represents a time duration."""

    seconds: int

    @property
    def total_seconds(self) -> int:
        """Return total seconds (alias for seconds attribute)."""
        return self.seconds

    @classmethod
    def from_seconds(cls, n: int) -> Duration:
        return cls(seconds=n)

    @classmethod
    def from_minutes(cls, n: int) -> Duration:
        return cls(seconds=n * 60)

    @classmethod
    def from_hours(cls, n: int) -> Duration:
        return cls(seconds=n * 3600)

    @classmethod
    def from_days(cls, n: int) -> Duration:
        return cls(seconds=n * 86400)

    def to_code(self) -> str:
        """Generate Duration code for the SDK."""
        if self.seconds % 86400 == 0 and self.seconds >= 86400:
            return f"Duration.from_days({self.seconds // 86400})"
        elif self.seconds % 3600 == 0 and self.seconds >= 3600:
            return f"Duration.from_hours({self.seconds // 3600})"
        elif self.seconds % 60 == 0 and self.seconds >= 60:
            return f"Duration.from_minutes({self.seconds // 60})"
        else:
            return f"Duration.from_seconds({self.seconds})"

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Duration):
            return self.seconds == other.seconds
        return False

    def __hash__(self) -> int:
        return hash(self.seconds)


@dataclass
class NodeOptions:
    """Options for step nodes."""

    retry: int | None = None
    backoff: str | None = None  # "exponential", "linear", "fixed"
    timeout: Duration | None = None


@dataclass
class WaitConfig:
    """Configuration for wait nodes."""

    duration: Duration


@dataclass
class CallbackConfig:
    """Configuration for callback nodes."""

    name: str
    timeout: Duration | None = None
    heartbeat: Duration | None = None


@dataclass
class LoopConfig:
    """Configuration for loop nodes."""

    loop_type: str  # "foreach", "while", "retry"
    value: str  # The iterable field, condition, or retry count


@dataclass
class WorkflowNode:
    """Base class for all workflow nodes."""

    id: str
    label: str
    node_type: NodeType | None = None
    shape: NodeShape | None = None
    is_terminal: bool = False
    is_error_handler: bool = False
    next_node: str | None = None
    on_error: str | None = None
    on_error_types: dict[str, str] = field(default_factory=dict)


@dataclass
class StepNode(WorkflowNode):
    """A checkpointed step function."""

    options: NodeOptions = field(default_factory=NodeOptions)

    def __post_init__(self) -> None:
        self.node_type = NodeType.STEP
        if self.shape is None:
            self.shape = NodeShape.RECTANGLE


@dataclass
class DecisionNode(WorkflowNode):
    """A conditional branch point."""

    condition_field: str | None = None  # Field to check in result
    branches: dict[str, str] = field(default_factory=dict)  # condition -> next_node_id
    default: str | None = None  # Default branch if no match

    def __post_init__(self) -> None:
        self.node_type = NodeType.DECISION
        if self.shape is None:
            self.shape = NodeShape.DIAMOND

    @property
    def field(self) -> str | None:
        """Alias for condition_field for backwards compatibility."""
        return self.condition_field

    @field.setter
    def field(self, value: str | None) -> None:
        """Set condition_field."""
        self.condition_field = value


@dataclass
class WaitNode(WorkflowNode):
    """A timed wait operation."""

    duration: Duration = field(default_factory=lambda: Duration.from_seconds(0))

    def __post_init__(self) -> None:
        self.node_type = NodeType.WAIT
        if self.shape is None:
            self.shape = NodeShape.STADIUM


@dataclass
class CallbackNode(WorkflowNode):
    """Wait for external callback."""

    callback_name: str = ""
    timeout: Duration | None = None
    heartbeat: Duration | None = None
    on_success: str | None = None
    on_timeout: str | None = None
    on_reject: str | None = None

    def __post_init__(self) -> None:
        self.node_type = NodeType.CALLBACK
        if self.shape is None:
            self.shape = NodeShape.CIRCLE


@dataclass
class ParallelNode(WorkflowNode):
    """Parallel execution of multiple steps."""

    parallel_steps: list[str] = field(default_factory=list)  # List of step IDs to run in parallel
    join: str = "all"  # "all", "any", "n_of_m"

    def __post_init__(self) -> None:
        self.node_type = NodeType.PARALLEL


@dataclass
class LoopNode(WorkflowNode):
    """Loop construct (foreach, while, retry)."""

    loop_type: str = "foreach"  # "foreach", "while", "retry"
    loop_over: str = ""  # Field containing items (for foreach)
    loop_var: str = "item"  # Loop variable name
    condition: str = ""  # Condition (for while)
    body: list[str] = field(default_factory=list)  # Step IDs in loop body
    max_iterations: int | None = None  # For retry loops

    def __post_init__(self) -> None:
        self.node_type = NodeType.LOOP
        if self.shape is None:
            self.shape = NodeShape.HEXAGON


@dataclass
class InvokeNode(WorkflowNode):
    """Invoke a nested workflow/handler."""

    handler: str = ""  # Handler function to invoke

    def __post_init__(self) -> None:
        self.node_type = NodeType.INVOKE
        if self.shape is None:
            self.shape = NodeShape.SUBROUTINE


@dataclass
class TransactionNode(WorkflowNode):
    """Transaction block with rollback support."""

    transaction_steps: list[str] = field(default_factory=list)
    on_rollback: str | None = None

    def __post_init__(self) -> None:
        self.node_type = NodeType.TRANSACTION


@dataclass
class Edge:
    """Connection between two nodes."""

    source: str
    target: str
    label: str | None = None
    edge_type: EdgeType = EdgeType.SOLID


@dataclass
class Subgraph:
    """A group of nodes (parallel, try, transaction)."""

    id: str
    title: str  # "parallel", "try", "transaction", or custom
    nodes: list[WorkflowNode] = field(default_factory=list)
    edges: list[Edge] = field(default_factory=list)
    on_rollback: str | None = None  # For transaction subgraphs


@dataclass
class Workflow:
    """Complete workflow definition."""

    name: str = "workflow"
    version: str | None = None
    description: str | None = None
    nodes: list[WorkflowNode] = field(default_factory=list)
    edges: list[Edge] = field(default_factory=list)
    subgraphs: list[Subgraph] = field(default_factory=list)
    entry_point: str | None = None
    terminal_nodes: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def add_node(self, node: WorkflowNode) -> None:
        """Add a node to the workflow."""
        self.nodes.append(node)

    def add_edge(self, edge: Edge) -> None:
        """Add an edge to the workflow."""
        self.edges.append(edge)

    def get_node(self, node_id: str) -> WorkflowNode | None:
        """Get a node by ID."""
        for node in self.nodes:
            if node.id == node_id:
                return node
        return None

    def get_outgoing_edges(self, node_id: str) -> list[Edge]:
        """Get all edges starting from a node."""
        return [e for e in self.edges if e.source == node_id]

    def get_incoming_edges(self, node_id: str) -> list[Edge]:
        """Get all edges ending at a node."""
        return [e for e in self.edges if e.target == node_id]

    def find_entry_point(self) -> str | None:
        """Find the entry point node."""
        if self.entry_point:
            return self.entry_point

        # Look for reserved names
        reserved_entry = {"start", "Start", "START", "begin", "Begin", "BEGIN"}
        for node in self.nodes:
            if node.id in reserved_entry:
                return node.id

        # Find node with no incoming edges
        nodes_with_incoming = {e.target for e in self.edges}
        for node in self.nodes:
            if node.id not in nodes_with_incoming:
                return node.id

        return self.nodes[0].id if self.nodes else None

    def find_terminal_nodes(self) -> list[str]:
        """Find all terminal nodes."""
        if self.terminal_nodes:
            return self.terminal_nodes

        # Look for reserved names
        reserved_exit = {"end", "End", "END", "done", "Done", "DONE", "complete", "Complete"}
        terminals = []

        for node in self.nodes:
            if node.id in reserved_exit or node.is_terminal:
                terminals.append(node.id)

        # Find nodes with no outgoing edges
        if not terminals:
            nodes_with_outgoing = {e.source for e in self.edges}
            for node in self.nodes:
                if node.id not in nodes_with_outgoing:
                    terminals.append(node.id)

        return terminals
