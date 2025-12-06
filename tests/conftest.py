"""Pytest configuration and fixtures."""

import json

import pytest

from durable_lambda.ast.nodes import (
    DecisionNode,
    Duration,
    Edge,
    NodeShape,
    NodeType,
    StepNode,
    WaitNode,
    Workflow,
)
from durable_lambda.generator.codegen import CodeGenerator
from durable_lambda.parsers.asl.parser import ASLParser
from durable_lambda.parsers.mermaid.parser import MermaidParser
from durable_lambda.parsers.yaml_dsl.parser import YAMLDSLParser


# Parser fixtures
@pytest.fixture
def mermaid_parser():
    """Return MermaidParser instance."""
    return MermaidParser()


@pytest.fixture
def yaml_parser():
    """Return YAMLDSLParser instance."""
    return YAMLDSLParser()


@pytest.fixture
def asl_parser():
    """Return ASLParser instance."""
    return ASLParser()


@pytest.fixture
def code_generator():
    """Return CodeGenerator instance."""
    return CodeGenerator()


# Sample workflow fixtures
@pytest.fixture
def simple_workflow():
    """Return simple two-step workflow."""
    nodes = [
        StepNode(
            id="start",
            label="Start",
            node_type=NodeType.STEP,
            shape=NodeShape.RECTANGLE,
        ),
        StepNode(
            id="end",
            label="End",
            node_type=NodeType.STEP,
            shape=NodeShape.RECTANGLE,
            is_terminal=True,
        ),
    ]
    edges = [Edge(source="start", target="end")]
    return Workflow(
        name="simple",
        nodes=nodes,
        edges=edges,
        entry_point="start",
        terminal_nodes=["end"],
    )


@pytest.fixture
def decision_workflow():
    """Return workflow with decision node."""
    nodes = [
        StepNode(
            id="start",
            label="Start",
            node_type=NodeType.STEP,
            shape=NodeShape.RECTANGLE,
        ),
        DecisionNode(
            id="check",
            label="Check",
            node_type=NodeType.DECISION,
            shape=NodeShape.DIAMOND,
            condition_field="status",
            branches={"yes": "approve", "no": "reject"},
        ),
        StepNode(
            id="approve",
            label="Approve",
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
    ]
    edges = [
        Edge(source="start", target="check"),
        Edge(source="check", target="approve", label="yes"),
        Edge(source="check", target="reject", label="no"),
    ]
    return Workflow(
        name="decision",
        nodes=nodes,
        edges=edges,
        entry_point="start",
        terminal_nodes=["approve", "reject"],
    )


@pytest.fixture
def wait_workflow():
    """Return workflow with wait node."""
    nodes = [
        StepNode(
            id="start",
            label="Start",
            node_type=NodeType.STEP,
            shape=NodeShape.RECTANGLE,
        ),
        WaitNode(
            id="wait",
            label="Wait",
            node_type=NodeType.WAIT,
            shape=NodeShape.STADIUM,
            duration=Duration.from_seconds(30),
        ),
        StepNode(
            id="end",
            label="End",
            node_type=NodeType.STEP,
            shape=NodeShape.RECTANGLE,
            is_terminal=True,
        ),
    ]
    edges = [
        Edge(source="start", target="wait"),
        Edge(source="wait", target="end"),
    ]
    return Workflow(
        name="wait",
        nodes=nodes,
        edges=edges,
        entry_point="start",
        terminal_nodes=["end"],
    )


# Sample input fixtures
@pytest.fixture
def sample_mermaid():
    """Return sample Mermaid flowchart."""
    return """flowchart TD
    Start[Receive Order]
    Validate{Is Valid?}
    Process[Process Order]
    Reject[Reject Order]
    End[Complete]
    Start --> Validate
    Validate -->|yes| Process
    Validate -->|no| Reject
    Process --> End
    Reject --> End
"""


@pytest.fixture
def sample_yaml():
    """Return sample YAML DSL."""
    return """
workflow:
  name: order-processing
  version: "1.0"
  description: Process incoming orders
steps:
  - id: receive
    type: step
    label: Receive Order
    next: validate
  - id: validate
    type: decision
    field: valid
    branches:
      "true": process
      "false": reject
  - id: process
    type: step
    label: Process Order
    next: complete
  - id: reject
    type: step
    label: Reject Order
    next: complete
  - id: complete
    type: step
    label: Complete
    terminal: true
"""


@pytest.fixture
def sample_asl():
    """Return sample AWS Step Functions ASL."""
    return json.dumps(
        {
            "StartAt": "Receive",
            "States": {
                "Receive": {
                    "Type": "Task",
                    "Resource": "arn:aws:lambda:us-east-1:123456789:function:receive",
                    "Next": "Validate",
                },
                "Validate": {
                    "Type": "Choice",
                    "Choices": [
                        {"Variable": "$.valid", "BooleanEquals": True, "Next": "Process"}
                    ],
                    "Default": "Reject",
                },
                "Process": {
                    "Type": "Task",
                    "Resource": "arn:aws:lambda:us-east-1:123456789:function:process",
                    "Next": "Complete",
                },
                "Reject": {
                    "Type": "Task",
                    "Resource": "arn:aws:lambda:us-east-1:123456789:function:reject",
                    "Next": "Complete",
                },
                "Complete": {"Type": "Succeed"},
            },
        }
    )
