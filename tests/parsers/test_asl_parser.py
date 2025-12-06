"""Tests for AWS Step Functions ASL parser."""

import json

import pytest

from durable_lambda.ast.nodes import (
    DecisionNode,
    Duration,
    LoopNode,
    NodeType,
    ParallelNode,
    StepNode,
    WaitNode,
)
from durable_lambda.parsers.asl.parser import ASLParser
from durable_lambda.parsers.base import ParseError, ValidationError


class TestASLParser:
    """Test AWS Step Functions ASL parsing."""

    @pytest.fixture
    def parser(self):
        return ASLParser()

    def test_parse_task_state(self, parser):
        """Parse Task state -> Step."""
        asl = {
            "StartAt": "Task1",
            "States": {
                "Task1": {
                    "Type": "Task",
                    "Resource": "arn:aws:lambda:us-east-1:123456789:function:test",
                    "End": True,
                }
            },
        }
        workflow = parser.parse(json.dumps(asl))
        assert workflow.entry_point == "Task1"
        assert len(workflow.nodes) == 1
        node = workflow.nodes[0]
        assert isinstance(node, StepNode)
        assert node.is_terminal

    def test_parse_task_state_with_retry(self, parser):
        """Parse Task state with retry policy."""
        asl = {
            "StartAt": "Task1",
            "States": {
                "Task1": {
                    "Type": "Task",
                    "Resource": "arn:aws:lambda:...",
                    "Retry": [
                        {
                            "ErrorEquals": ["States.TaskFailed"],
                            "MaxAttempts": 3,
                            "BackoffRate": 2.0,
                        }
                    ],
                    "End": True,
                }
            },
        }
        workflow = parser.parse(json.dumps(asl))
        node = workflow.nodes[0]
        assert isinstance(node, StepNode)
        assert node.options.retry == 3
        assert node.options.backoff == "exponential"

    def test_parse_task_state_with_catch(self, parser):
        """Parse Task state with Catch block."""
        asl = {
            "StartAt": "Task1",
            "States": {
                "Task1": {
                    "Type": "Task",
                    "Resource": "arn:aws:lambda:...",
                    "Catch": [{"ErrorEquals": ["States.ALL"], "Next": "ErrorHandler"}],
                    "Next": "Success",
                },
                "ErrorHandler": {"Type": "Fail"},
                "Success": {"Type": "Succeed"},
            },
        }
        workflow = parser.parse(json.dumps(asl))
        task_node = workflow.get_node("Task1")
        assert isinstance(task_node, StepNode)
        assert task_node.on_error == "ErrorHandler"

    def test_parse_choice_state(self, parser):
        """Parse Choice state -> Decision."""
        asl = {
            "StartAt": "Choice1",
            "States": {
                "Choice1": {
                    "Type": "Choice",
                    "Choices": [
                        {"Variable": "$.valid", "BooleanEquals": True, "Next": "Accept"}
                    ],
                    "Default": "Reject",
                },
                "Accept": {"Type": "Succeed"},
                "Reject": {"Type": "Fail"},
            },
        }
        workflow = parser.parse(json.dumps(asl))
        choice_node = workflow.get_node("Choice1")
        assert isinstance(choice_node, DecisionNode)
        assert choice_node.default == "Reject"

    def test_parse_choice_numeric_comparison(self, parser):
        """Parse Choice with numeric comparisons."""
        asl = {
            "StartAt": "Choice1",
            "States": {
                "Choice1": {
                    "Type": "Choice",
                    "Choices": [
                        {"Variable": "$.amount", "NumericGreaterThan": 100, "Next": "HighValue"},
                    ],
                    "Default": "LowValue",
                },
                "HighValue": {"Type": "Succeed"},
                "LowValue": {"Type": "Succeed"},
            },
        }
        workflow = parser.parse(json.dumps(asl))
        choice_node = workflow.get_node("Choice1")
        assert isinstance(choice_node, DecisionNode)
        # Check that branch condition includes "amount>100"
        assert any("amount" in str(b) for b in choice_node.branches.keys())

    def test_parse_choice_string_comparison(self, parser):
        """Parse Choice with string comparisons."""
        asl = {
            "StartAt": "Choice1",
            "States": {
                "Choice1": {
                    "Type": "Choice",
                    "Choices": [
                        {"Variable": "$.status", "StringEquals": "approved", "Next": "Process"}
                    ],
                    "Default": "Reject",
                },
                "Process": {"Type": "Succeed"},
                "Reject": {"Type": "Fail"},
            },
        }
        workflow = parser.parse(json.dumps(asl))
        choice_node = workflow.get_node("Choice1")
        assert isinstance(choice_node, DecisionNode)
        assert any("status" in str(b) for b in choice_node.branches.keys())

    def test_parse_wait_state_seconds(self, parser):
        """Parse Wait state with Seconds."""
        asl = {
            "StartAt": "Wait1",
            "States": {
                "Wait1": {"Type": "Wait", "Seconds": 30, "Next": "Continue"},
                "Continue": {"Type": "Succeed"},
            },
        }
        workflow = parser.parse(json.dumps(asl))
        wait_node = workflow.get_node("Wait1")
        assert isinstance(wait_node, WaitNode)
        assert wait_node.duration == Duration.from_seconds(30)

    def test_parse_parallel_state(self, parser):
        """Parse Parallel state -> Parallel execution."""
        asl = {
            "StartAt": "Parallel1",
            "States": {
                "Parallel1": {
                    "Type": "Parallel",
                    "Branches": [
                        {"StartAt": "Branch1", "States": {"Branch1": {"Type": "Succeed"}}},
                        {"StartAt": "Branch2", "States": {"Branch2": {"Type": "Succeed"}}},
                    ],
                    "End": True,
                }
            },
        }
        workflow = parser.parse(json.dumps(asl))
        parallel_node = workflow.get_node("Parallel1")
        assert isinstance(parallel_node, ParallelNode)
        assert len(workflow.subgraphs) == 2

    def test_parse_map_state(self, parser):
        """Parse Map state -> Loop."""
        asl = {
            "StartAt": "Map1",
            "States": {
                "Map1": {
                    "Type": "Map",
                    "ItemsPath": "$.items",
                    "Iterator": {
                        "StartAt": "ProcessItem",
                        "States": {"ProcessItem": {"Type": "Succeed"}},
                    },
                    "End": True,
                }
            },
        }
        workflow = parser.parse(json.dumps(asl))
        map_node = workflow.get_node("Map1")
        assert isinstance(map_node, LoopNode)
        assert map_node.loop_type == "foreach"
        assert map_node.loop_over == "items"

    def test_parse_pass_state(self, parser):
        """Parse Pass state -> Step (pass-through)."""
        asl = {
            "StartAt": "Pass1",
            "States": {
                "Pass1": {
                    "Type": "Pass",
                    "Result": {"processed": True},
                    "Next": "Continue",
                },
                "Continue": {"Type": "Succeed"},
            },
        }
        workflow = parser.parse(json.dumps(asl))
        pass_node = workflow.get_node("Pass1")
        assert isinstance(pass_node, StepNode)

    def test_parse_succeed_state(self, parser):
        """Parse Succeed state -> Terminal."""
        asl = {"StartAt": "Success", "States": {"Success": {"Type": "Succeed"}}}
        workflow = parser.parse(json.dumps(asl))
        node = workflow.get_node("Success")
        assert isinstance(node, StepNode)
        assert node.is_terminal

    def test_parse_fail_state(self, parser):
        """Parse Fail state -> Exception."""
        asl = {
            "StartAt": "Fail",
            "States": {
                "Fail": {"Type": "Fail", "Error": "ValidationError", "Cause": "Invalid input"}
            },
        }
        workflow = parser.parse(json.dumps(asl))
        node = workflow.get_node("Fail")
        assert isinstance(node, StepNode)
        assert node.is_terminal
        assert node.is_error_handler


class TestASLValidation:
    """Test ASL validation."""

    @pytest.fixture
    def parser(self):
        return ASLParser()

    def test_validate_valid_asl(self, parser):
        """Valid ASL passes validation."""
        asl = {
            "StartAt": "Task1",
            "States": {"Task1": {"Type": "Task", "Resource": "...", "End": True}},
        }
        errors = parser.validate(json.dumps(asl))
        assert errors == []

    def test_validate_missing_start_at(self, parser):
        """Missing StartAt fails validation."""
        asl = {"States": {"Task1": {"Type": "Task", "End": True}}}
        errors = parser.validate(json.dumps(asl))
        assert any("StartAt" in e for e in errors)

    def test_validate_missing_states(self, parser):
        """Missing States fails validation."""
        asl = {"StartAt": "Task1"}
        errors = parser.validate(json.dumps(asl))
        assert any("States" in e for e in errors)

    def test_validate_invalid_start_at_reference(self, parser):
        """Invalid StartAt reference fails validation."""
        asl = {
            "StartAt": "NonExistent",
            "States": {"Task1": {"Type": "Task", "End": True}},
        }
        errors = parser.validate(json.dumps(asl))
        assert any("NonExistent" in e for e in errors)

    def test_validate_invalid_next_reference(self, parser):
        """Invalid Next reference fails validation."""
        asl = {
            "StartAt": "Task1",
            "States": {"Task1": {"Type": "Task", "Next": "NonExistent"}},
        }
        errors = parser.validate(json.dumps(asl))
        assert any("NonExistent" in e for e in errors)

    def test_validate_missing_type(self, parser):
        """State without Type fails validation."""
        asl = {
            "StartAt": "Task1",
            "States": {"Task1": {"Resource": "...", "End": True}},
        }
        errors = parser.validate(json.dumps(asl))
        assert any("Type" in e for e in errors)

    def test_parse_invalid_json_raises(self, parser):
        """Parse raises error on invalid JSON."""
        with pytest.raises(ParseError):
            parser.parse("invalid json {")

    def test_parse_validation_error_raises(self, parser):
        """Parse raises ValidationError on invalid structure."""
        asl = {"StartAt": "NonExistent", "States": {}}
        with pytest.raises(ValidationError):
            parser.parse(json.dumps(asl))
