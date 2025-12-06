"""Tests for YAML DSL parser."""

import pytest

from durable_lambda.ast.nodes import (
    CallbackNode,
    DecisionNode,
    Duration,
    InvokeNode,
    LoopNode,
    NodeType,
    ParallelNode,
    StepNode,
    TransactionNode,
    WaitNode,
)
from durable_lambda.parsers.base import ParseError, ValidationError
from durable_lambda.parsers.yaml_dsl.parser import YAMLDSLParser


class TestYAMLDSLParser:
    """Test YAML DSL parsing."""

    @pytest.fixture
    def parser(self):
        return YAMLDSLParser()

    def test_parse_workflow_metadata(self, parser):
        """Parse workflow name, version, description."""
        yaml_content = """
workflow:
  name: order-processing
  version: "1.0"
  description: Process incoming orders
steps:
  - id: start
    type: step
    label: Start
    terminal: true
"""
        workflow = parser.parse(yaml_content)
        assert workflow.name == "order-processing"
        assert workflow.version == "1.0"
        assert workflow.description == "Process incoming orders"

    def test_parse_step_type_step(self, parser):
        """Parse basic step type."""
        yaml_content = """
workflow:
  name: test
steps:
  - id: process
    type: step
    label: Process Order
    terminal: true
"""
        workflow = parser.parse(yaml_content)
        assert len(workflow.nodes) == 1
        node = workflow.nodes[0]
        assert isinstance(node, StepNode)
        assert node.id == "process"
        assert node.label == "Process Order"

    def test_parse_step_with_retry(self, parser):
        """Parse step with retry configuration."""
        yaml_content = """
workflow:
  name: test
steps:
  - id: process
    type: step
    label: Process
    retry: 3
    backoff: exponential
    terminal: true
"""
        workflow = parser.parse(yaml_content)
        node = workflow.nodes[0]
        assert isinstance(node, StepNode)
        assert node.options.retry == 3
        assert node.options.backoff == "exponential"

    def test_parse_step_with_timeout(self, parser):
        """Parse step with timeout."""
        yaml_content = """
workflow:
  name: test
steps:
  - id: process
    type: step
    timeout: 30s
    terminal: true
"""
        workflow = parser.parse(yaml_content)
        node = workflow.nodes[0]
        assert isinstance(node, StepNode)
        assert node.options.timeout == Duration.from_seconds(30)

    def test_parse_step_terminal(self, parser):
        """Parse terminal step."""
        yaml_content = """
workflow:
  name: test
steps:
  - id: complete
    type: step
    label: Complete
    terminal: true
"""
        workflow = parser.parse(yaml_content)
        node = workflow.nodes[0]
        assert node.is_terminal

    def test_parse_decision_type(self, parser):
        """Parse decision step with branches."""
        yaml_content = """
workflow:
  name: test
steps:
  - id: check
    type: decision
    label: Check Status
    field: status
    branches:
      "approved": process
      "rejected": reject
    default: error
  - id: process
    type: step
    terminal: true
  - id: reject
    type: step
    terminal: true
  - id: error
    type: step
    terminal: true
"""
        workflow = parser.parse(yaml_content)
        decision = workflow.get_node("check")
        assert isinstance(decision, DecisionNode)
        assert decision.field == "status"
        assert decision.branches["approved"] == "process"
        assert decision.branches["rejected"] == "reject"
        assert decision.default == "error"

    def test_parse_wait_type(self, parser):
        """Parse wait step."""
        yaml_content = """
workflow:
  name: test
steps:
  - id: pause
    type: wait
    duration: 5m
    next: continue
  - id: continue
    type: step
    terminal: true
"""
        workflow = parser.parse(yaml_content)
        wait_node = workflow.get_node("pause")
        assert isinstance(wait_node, WaitNode)
        assert wait_node.duration == Duration.from_minutes(5)

    def test_parse_callback_type(self, parser):
        """Parse callback step."""
        yaml_content = """
workflow:
  name: test
steps:
  - id: await_approval
    type: callback
    name: approval
    timeout: 10m
    heartbeat: 60s
    on_success: process
    on_timeout: handle_timeout
  - id: process
    type: step
    terminal: true
  - id: handle_timeout
    type: step
    terminal: true
"""
        workflow = parser.parse(yaml_content)
        callback = workflow.get_node("await_approval")
        assert isinstance(callback, CallbackNode)
        assert callback.callback_name == "approval"
        assert callback.timeout == Duration.from_minutes(10)
        assert callback.heartbeat == Duration.from_seconds(60)
        assert callback.on_success == "process"
        assert callback.on_timeout == "handle_timeout"

    def test_parse_parallel_type(self, parser):
        """Parse parallel execution step."""
        yaml_content = """
workflow:
  name: test
steps:
  - id: parallel_checks
    type: parallel
    steps:
      - check_inventory
      - validate_payment
      - verify_address
    join: all
    next: process
  - id: check_inventory
    type: step
  - id: validate_payment
    type: step
  - id: verify_address
    type: step
  - id: process
    type: step
    terminal: true
"""
        workflow = parser.parse(yaml_content)
        parallel = workflow.get_node("parallel_checks")
        assert isinstance(parallel, ParallelNode)
        assert len(parallel.parallel_steps) == 3
        assert parallel.join == "all"

    def test_parse_loop_type_foreach(self, parser):
        """Parse foreach loop."""
        yaml_content = """
workflow:
  name: test
steps:
  - id: process_items
    type: loop
    over: items
    as: item
    body:
      - process_single
      - validate_item
    next: complete
  - id: process_single
    type: step
  - id: validate_item
    type: step
  - id: complete
    type: step
    terminal: true
"""
        workflow = parser.parse(yaml_content)
        loop = workflow.get_node("process_items")
        assert isinstance(loop, LoopNode)
        assert loop.loop_over == "items"
        assert loop.loop_var == "item"
        assert len(loop.body) == 2

    def test_parse_invoke_type(self, parser):
        """Parse nested workflow invocation."""
        yaml_content = """
workflow:
  name: test
steps:
  - id: sub_workflow
    type: invoke
    handler: other_lambda_handler
    next: continue
  - id: continue
    type: step
    terminal: true
"""
        workflow = parser.parse(yaml_content)
        invoke = workflow.get_node("sub_workflow")
        assert isinstance(invoke, InvokeNode)
        assert invoke.handler == "other_lambda_handler"

    def test_parse_transaction_type(self, parser):
        """Parse transaction block with rollback."""
        yaml_content = """
workflow:
  name: test
steps:
  - id: transfer
    type: transaction
    steps:
      - debit_account
      - credit_account
    on_rollback: rollback_handler
    next: confirm
  - id: debit_account
    type: step
  - id: credit_account
    type: step
  - id: rollback_handler
    type: step
  - id: confirm
    type: step
    terminal: true
"""
        workflow = parser.parse(yaml_content)
        tx = workflow.get_node("transfer")
        assert isinstance(tx, TransactionNode)
        assert len(tx.transaction_steps) == 2
        assert tx.on_rollback == "rollback_handler"


class TestYAMLDSLValidation:
    """Test YAML DSL validation."""

    @pytest.fixture
    def parser(self):
        return YAMLDSLParser()

    def test_validate_valid_workflow(self, parser):
        """Valid workflow passes validation."""
        yaml_content = """
workflow:
  name: test
steps:
  - id: start
    type: step
    terminal: true
"""
        errors = parser.validate(yaml_content)
        assert errors == []

    def test_validate_missing_workflow(self, parser):
        """Missing workflow section fails validation."""
        yaml_content = """
steps:
  - id: start
    type: step
"""
        errors = parser.validate(yaml_content)
        assert any("workflow" in e.lower() for e in errors)

    def test_validate_missing_step_id(self, parser):
        """Step without ID fails validation."""
        yaml_content = """
workflow:
  name: test
steps:
  - type: step
    label: Missing ID
"""
        errors = parser.validate(yaml_content)
        assert any("id" in e.lower() for e in errors)

    def test_validate_unknown_step_type(self, parser):
        """Unknown step type fails validation."""
        yaml_content = """
workflow:
  name: test
steps:
  - id: step1
    type: unknown_type
"""
        errors = parser.validate(yaml_content)
        assert any("type" in e.lower() or "unknown" in e.lower() for e in errors)

    def test_validate_missing_required_field(self, parser):
        """Missing required field fails validation."""
        yaml_content = """
workflow:
  name: test
steps:
  - id: wait_step
    type: wait
"""
        errors = parser.validate(yaml_content)
        assert any("duration" in e.lower() for e in errors)

    def test_validate_invalid_next_reference(self, parser):
        """Invalid next reference fails validation."""
        yaml_content = """
workflow:
  name: test
steps:
  - id: start
    type: step
    next: nonexistent
"""
        errors = parser.validate(yaml_content)
        assert any("nonexistent" in e.lower() or "reference" in e.lower() for e in errors)

    def test_parse_invalid_yaml_raises(self, parser):
        """Parse raises error on invalid YAML."""
        yaml_content = "invalid: yaml: content:"
        with pytest.raises(ParseError):
            parser.parse(yaml_content)

    def test_parse_validation_error_raises(self, parser):
        """Parse raises ValidationError on invalid structure."""
        yaml_content = """
steps:
  - id: start
    type: step
"""
        with pytest.raises(ValidationError):
            parser.parse(yaml_content)
