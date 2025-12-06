"""Mermaid flowchart parser.

This module parses Mermaid flowchart syntax into the unified workflow AST.
It uses a combination of regex patterns for robustness and maintainability.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from durable_lambda.ast.nodes import (
    CallbackNode,
    DecisionNode,
    Edge,
    EdgeType,
    InvokeNode,
    LoopNode,
    NodeShape,
    StepNode,
    Subgraph,
    WaitNode,
    Workflow,
    WorkflowNode,
)
from durable_lambda.parsers.base import BaseParser, ParseError
from durable_lambda.parsers.label_parser import (
    detect_label_type,
    parse_callback_label,
    parse_invoke_label,
    parse_loop_label,
    parse_step_label,
    parse_wait_label,
)


# Regex patterns for parsing
FLOWCHART_DECL = re.compile(r"^\s*(?:flowchart|graph)\s+(TD|TB|BT|LR|RL)\s*$", re.IGNORECASE)

# Node shape patterns - order matters (longer patterns first)
NODE_PATTERNS = [
    # Hexagon {{label}}
    (re.compile(r"^([a-zA-Z_][a-zA-Z0-9_]*)\s*\{\{(.+?)\}\}\s*$"), NodeShape.HEXAGON),
    # Subroutine [[label]]
    (re.compile(r"^([a-zA-Z_][a-zA-Z0-9_]*)\s*\[\[(.+?)\]\]\s*$"), NodeShape.SUBROUTINE),
    # Circle ((label))
    (re.compile(r"^([a-zA-Z_][a-zA-Z0-9_]*)\s*\(\((.+?)\)\)\s*$"), NodeShape.CIRCLE),
    # Stadium ([label])
    (re.compile(r"^([a-zA-Z_][a-zA-Z0-9_]*)\s*\(\[(.+?)\]\)\s*$"), NodeShape.STADIUM),
    # Diamond {label}
    (re.compile(r"^([a-zA-Z_][a-zA-Z0-9_]*)\s*\{(.+?)\}\s*$"), NodeShape.DIAMOND),
    # Rectangle [label]
    (re.compile(r"^([a-zA-Z_][a-zA-Z0-9_]*)\s*\[(.+?)\]\s*$"), NodeShape.RECTANGLE),
]

# Edge patterns with optional labels
EDGE_PATTERNS = [
    # Dotted with label: -.->|label|
    (re.compile(r"^\s*-\.+->\s*\|([^\|]+)\|\s*$"), EdgeType.DOTTED),
    # Dotted without label: -.->
    (re.compile(r"^\s*-\.+->\s*$"), EdgeType.DOTTED),
    # Thick with label: ==>|label|
    (re.compile(r"^\s*=+>\s*\|([^\|]+)\|\s*$"), EdgeType.THICK),
    # Thick without label: ==>
    (re.compile(r"^\s*=+>\s*$"), EdgeType.THICK),
    # Solid with label: -->|label|
    (re.compile(r"^\s*-+>\s*\|([^\|]+)\|\s*$"), EdgeType.SOLID),
    # Solid without label: -->
    (re.compile(r"^\s*-+>\s*$"), EdgeType.SOLID),
]

# Subgraph patterns
SUBGRAPH_START = re.compile(
    r"^\s*subgraph\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*(?:\[(.+?)\])?\s*$", re.IGNORECASE
)
SUBGRAPH_END = re.compile(r"^\s*end\s*$", re.IGNORECASE)

# Comment pattern
COMMENT = re.compile(r"^\s*%%.*$")

# Reserved node IDs
RESERVED_ENTRY = {"start", "Start", "START", "begin", "Begin", "BEGIN"}
RESERVED_EXIT = {"end", "End", "END", "done", "Done", "DONE", "complete", "Complete"}
RESERVED_ERROR = {"error", "Error", "ERROR"}


@dataclass
class ParsedNode:
    """Intermediate representation of a parsed node."""

    id: str
    label: str
    shape: NodeShape


@dataclass
class ParsedEdge:
    """Intermediate representation of a parsed edge."""

    source: str
    target: str
    label: str | None
    edge_type: EdgeType
    source_node: ParsedNode | None = None
    target_node: ParsedNode | None = None


@dataclass
class ParsedSubgraph:
    """Intermediate representation of a parsed subgraph."""

    id: str
    title: str | None
    nodes: list[ParsedNode] = field(default_factory=list)
    edges: list[ParsedEdge] = field(default_factory=list)


class MermaidParser(BaseParser):
    """Parser for Mermaid flowchart syntax."""

    def __init__(self) -> None:
        self.direction = "TD"
        self.nodes: dict[str, ParsedNode] = {}
        self.edges: list[ParsedEdge] = []
        self.subgraphs: list[ParsedSubgraph] = []
        self.current_subgraph: ParsedSubgraph | None = None
        self.line_number = 0

    def parse(self, content: str) -> Workflow:
        """Parse Mermaid flowchart content into a Workflow.

        Args:
            content: Mermaid flowchart text.

        Returns:
            Workflow object.

        Raises:
            ParseError: If the content cannot be parsed.
        """
        # Reset state
        self.direction = "TD"
        self.nodes = {}
        self.edges = []
        self.subgraphs = []
        self.current_subgraph = None
        self.line_number = 0

        lines = content.strip().split("\n")
        if not lines:
            raise ParseError("Empty content")

        # Parse flowchart declaration
        found_decl = False
        for i, line in enumerate(lines):
            self.line_number = i + 1
            line = line.strip()

            if not line or COMMENT.match(line):
                continue

            match = FLOWCHART_DECL.match(line)
            if match:
                self.direction = match.group(1).upper()
                found_decl = True
                lines = lines[i + 1 :]
                break

        if not found_decl:
            raise ParseError("Missing flowchart declaration (e.g., 'flowchart TD')", line=1)

        # Parse remaining lines
        for i, line in enumerate(lines):
            self.line_number = i + 1
            self._parse_line(line)

        # Convert to Workflow
        return self._build_workflow()

    def _parse_line(self, line: str) -> None:
        """Parse a single line of Mermaid syntax."""
        line = line.strip()

        if not line or COMMENT.match(line):
            return

        # Check for subgraph start
        match = SUBGRAPH_START.match(line)
        if match:
            subgraph_id = match.group(1)
            title = match.group(2)
            self.current_subgraph = ParsedSubgraph(id=subgraph_id, title=title)
            self.subgraphs.append(self.current_subgraph)
            return

        # Check for subgraph end
        if SUBGRAPH_END.match(line):
            self.current_subgraph = None
            return

        # Try to parse as edge (includes inline node definitions)
        if self._try_parse_edge(line):
            return

        # Try to parse as standalone node
        if self._try_parse_node(line):
            return

        # Unknown line format - ignore silently (Mermaid is lenient)

    def _try_parse_node(self, line: str) -> bool:
        """Try to parse line as a node definition."""
        for pattern, shape in NODE_PATTERNS:
            match = pattern.match(line)
            if match:
                node_id = match.group(1)
                label = match.group(2).strip()
                node = ParsedNode(id=node_id, label=label, shape=shape)
                self.nodes[node_id] = node
                if self.current_subgraph:
                    self.current_subgraph.nodes.append(node)
                return True
        return False

    def _try_parse_edge(self, line: str) -> bool:
        """Try to parse line as an edge definition."""
        # Split line by edge patterns
        for edge_pattern, edge_type in EDGE_PATTERNS:
            # Find edge in line
            parts = self._split_by_edge(line, edge_pattern, edge_type)
            if parts:
                source_str, edge_label, target_str, e_type = parts
                edge = self._create_edge(source_str, target_str, edge_label, e_type)
                if edge:
                    self.edges.append(edge)
                    if self.current_subgraph:
                        self.current_subgraph.edges.append(edge)
                    return True
        return False

    def _split_by_edge(
        self, line: str, pattern: re.Pattern, edge_type: EdgeType
    ) -> tuple[str, str | None, str, EdgeType] | None:
        """Split a line by an edge pattern."""
        # Common edge separators
        separators = [
            (r"\s*-\.+->\s*\|([^\|]+)\|\s*", EdgeType.DOTTED),
            (r"\s*-\.+->\s*", EdgeType.DOTTED),
            (r"\s*=+>\s*\|([^\|]+)\|\s*", EdgeType.THICK),
            (r"\s*=+>\s*", EdgeType.THICK),
            (r"\s*-+>\s*\|([^\|]+)\|\s*", EdgeType.SOLID),
            (r"\s*-+>\s*", EdgeType.SOLID),
        ]

        for sep_pattern, e_type in separators:
            sep_re = re.compile(sep_pattern)
            match = sep_re.search(line)
            if match:
                source_str = line[: match.start()].strip()
                target_str = line[match.end() :].strip()
                edge_label = match.group(1) if match.lastindex else None
                if source_str and target_str:
                    return (source_str, edge_label, target_str, e_type)

        return None

    def _create_edge(
        self, source_str: str, target_str: str, label: str | None, edge_type: EdgeType
    ) -> ParsedEdge | None:
        """Create an edge from source and target strings."""
        # Parse source (may include node definition)
        source_node = self._parse_node_from_string(source_str)
        source_id = source_node.id if source_node else self._extract_node_id(source_str)

        # Parse target (may include node definition)
        target_node = self._parse_node_from_string(target_str)
        target_id = target_node.id if target_node else self._extract_node_id(target_str)

        if not source_id or not target_id:
            return None

        return ParsedEdge(
            source=source_id,
            target=target_id,
            label=label.strip() if label else None,
            edge_type=edge_type,
            source_node=source_node,
            target_node=target_node,
        )

    def _parse_node_from_string(self, s: str) -> ParsedNode | None:
        """Parse a node definition from a string."""
        s = s.strip()
        for pattern, shape in NODE_PATTERNS:
            match = pattern.match(s)
            if match:
                node_id = match.group(1)
                label = match.group(2).strip()
                node = ParsedNode(id=node_id, label=label, shape=shape)
                self.nodes[node_id] = node
                if self.current_subgraph:
                    self.current_subgraph.nodes.append(node)
                return node
        return None

    def _extract_node_id(self, s: str) -> str | None:
        """Extract just the node ID from a string."""
        s = s.strip()
        # Try to match just an ID
        match = re.match(r"^([a-zA-Z_][a-zA-Z0-9_]*)", s)
        return match.group(1) if match else None

    def _build_workflow(self) -> Workflow:
        """Build a Workflow from parsed data."""
        workflow = Workflow()
        workflow.metadata["direction"] = self.direction

        # Convert parsed nodes to workflow nodes
        for node_id, parsed_node in self.nodes.items():
            workflow_node = self._convert_node(parsed_node)
            workflow.add_node(workflow_node)

        # Convert parsed edges
        for parsed_edge in self.edges:
            edge = Edge(
                source=parsed_edge.source,
                target=parsed_edge.target,
                label=parsed_edge.label,
                edge_type=parsed_edge.edge_type,
            )
            workflow.add_edge(edge)

        # Convert subgraphs
        for parsed_subgraph in self.subgraphs:
            subgraph = Subgraph(
                id=parsed_subgraph.id,
                title=parsed_subgraph.title or "",
                nodes=[self._convert_node(n) for n in parsed_subgraph.nodes],
                edges=[
                    Edge(
                        source=e.source,
                        target=e.target,
                        label=e.label,
                        edge_type=e.edge_type,
                    )
                    for e in parsed_subgraph.edges
                ],
            )
            workflow.subgraphs.append(subgraph)

        # Determine entry point and terminal nodes
        workflow.entry_point = workflow.find_entry_point()
        workflow.terminal_nodes = workflow.find_terminal_nodes()

        # Mark error handler nodes
        for node in workflow.nodes:
            if node.id in RESERVED_ERROR:
                node.is_error_handler = True

        return workflow

    def _convert_node(self, parsed_node: ParsedNode) -> WorkflowNode:
        """Convert a ParsedNode to the appropriate WorkflowNode type."""
        node_id = parsed_node.id
        label = parsed_node.label
        shape = parsed_node.shape

        # Determine node type based on shape and label
        if shape == NodeShape.DIAMOND:
            return DecisionNode(
                id=node_id,
                label=label,
                shape=shape,
                is_terminal=node_id in RESERVED_EXIT,
                is_error_handler=node_id in RESERVED_ERROR,
            )

        elif shape == NodeShape.STADIUM:
            # Wait node
            label_type = detect_label_type(label)
            if label_type == "wait":
                wait_config = parse_wait_label(label)
                return WaitNode(
                    id=node_id,
                    label=label,
                    shape=shape,
                    duration=wait_config.duration,
                    is_terminal=node_id in RESERVED_EXIT,
                )
            else:
                # Stadium shape but not a wait label - treat as step
                return StepNode(
                    id=node_id,
                    label=label,
                    shape=shape,
                    is_terminal=node_id in RESERVED_EXIT,
                )

        elif shape == NodeShape.CIRCLE:
            # Callback node
            label_type = detect_label_type(label)
            if label_type == "callback":
                callback_config = parse_callback_label(label)
                return CallbackNode(
                    id=node_id,
                    label=label,
                    shape=shape,
                    callback_name=callback_config.name,
                    timeout=callback_config.timeout,
                    heartbeat=callback_config.heartbeat,
                    is_terminal=node_id in RESERVED_EXIT,
                )
            else:
                # Circle shape but not a callback label
                return StepNode(
                    id=node_id,
                    label=label,
                    shape=shape,
                    is_terminal=node_id in RESERVED_EXIT,
                )

        elif shape == NodeShape.SUBROUTINE:
            # Invoke node
            label_type = detect_label_type(label)
            if label_type == "invoke":
                invoke_result = parse_invoke_label(label)
                return InvokeNode(
                    id=node_id,
                    label=label,
                    shape=shape,
                    handler=invoke_result.handler,
                    is_terminal=node_id in RESERVED_EXIT,
                )
            else:
                # Subroutine shape but not an invoke label - use label as handler
                return InvokeNode(
                    id=node_id,
                    label=label,
                    shape=shape,
                    handler=self._to_snake_case(label),
                    is_terminal=node_id in RESERVED_EXIT,
                )

        elif shape == NodeShape.HEXAGON:
            # Loop node
            label_type = detect_label_type(label)
            if label_type == "loop":
                loop_config = parse_loop_label(label)
                return LoopNode(
                    id=node_id,
                    label=label,
                    shape=shape,
                    loop_type=loop_config.loop_type,
                    loop_over=loop_config.value if loop_config.loop_type == "foreach" else "",
                    condition=loop_config.value if loop_config.loop_type == "while" else "",
                    max_iterations=(
                        int(loop_config.value) if loop_config.loop_type == "retry" else None
                    ),
                    is_terminal=node_id in RESERVED_EXIT,
                )
            else:
                return LoopNode(
                    id=node_id,
                    label=label,
                    shape=shape,
                    loop_type="foreach",
                    loop_over=label,
                    is_terminal=node_id in RESERVED_EXIT,
                )

        else:
            # Rectangle (default) - Step node
            step_result = parse_step_label(label)
            return StepNode(
                id=node_id,
                label=step_result.name,
                shape=shape,
                options=step_result.options if step_result.options else None,
                is_terminal=node_id in RESERVED_EXIT,
                is_error_handler=node_id in RESERVED_ERROR,
            )

    def _to_snake_case(self, s: str) -> str:
        """Convert a string to snake_case."""
        # Replace spaces and hyphens with underscores
        s = re.sub(r"[\s\-]+", "_", s)
        # Insert underscore before uppercase letters
        s = re.sub(r"([a-z])([A-Z])", r"\1_\2", s)
        # Convert to lowercase
        return s.lower()

    def validate(self, content: str) -> list[str]:
        """Validate Mermaid content without full parsing.

        Args:
            content: Mermaid flowchart text.

        Returns:
            List of validation error messages.
        """
        errors = []

        lines = content.strip().split("\n")
        if not lines:
            errors.append("Empty content")
            return errors

        # Check for flowchart declaration
        found_decl = False
        for line in lines:
            line = line.strip()
            if not line or COMMENT.match(line):
                continue
            if FLOWCHART_DECL.match(line):
                found_decl = True
                break
            else:
                errors.append(f"Expected flowchart declaration, found: {line}")
                break

        if not found_decl:
            errors.append("Missing flowchart declaration (e.g., 'flowchart TD')")

        # Check for unclosed subgraphs
        subgraph_depth = 0
        for i, line in enumerate(lines):
            line = line.strip()
            if SUBGRAPH_START.match(line):
                subgraph_depth += 1
            elif SUBGRAPH_END.match(line):
                subgraph_depth -= 1
                if subgraph_depth < 0:
                    errors.append(f"Line {i + 1}: Unexpected 'end' without matching subgraph")

        if subgraph_depth > 0:
            errors.append(f"Unclosed subgraph(s): {subgraph_depth} 'end' statement(s) missing")

        return errors
