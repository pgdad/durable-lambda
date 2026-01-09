"""End-to-end integration tests."""

import pytest

from durable_lambda.generator.codegen import CodeGenerator
from durable_lambda.parsers.asl.parser import ASLParser
from durable_lambda.parsers.mermaid.parser import MermaidParser
from durable_lambda.parsers.yaml_dsl.parser import YAMLDSLParser


class TestMermaidToCode:
    """Test Mermaid -> AST -> Code generation."""

    def test_simple_workflow(self):
        """Parse Mermaid and generate code."""
        mermaid = """flowchart TD
    Start[Receive Order]
    Process[Process Order]
    End[Complete]
    Start --> Process
    Process --> End
"""
        parser = MermaidParser()
        workflow = parser.parse(mermaid)

        generator = CodeGenerator()
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions

        # Verify generated code structure
        assert "@durable_step" in code
        assert "@durable_execution" in code
        assert "def " in code

        # Verify it's valid Python
        compile(code, "<string>", "exec")

    def test_workflow_with_decision(self):
        """Parse Mermaid with decision and generate code."""
        mermaid = """flowchart TD
    Start[Receive Order]
    Check{Valid?}
    Process[Process]
    Reject[Reject]
    Start --> Check
    Check -->|yes| Process
    Check -->|no| Reject
"""
        parser = MermaidParser()
        workflow = parser.parse(mermaid)

        generator = CodeGenerator()
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions

        assert "if" in code or "Check" in code or "valid" in code.lower()
        compile(code, "<string>", "exec")

    def test_workflow_with_wait(self):
        """Parse Mermaid with wait and generate code."""
        mermaid = """flowchart TD
    Start[Begin]
    Wait([wait:30s])
    End[Done]
    Start --> Wait
    Wait --> End
"""
        parser = MermaidParser()
        workflow = parser.parse(mermaid)

        generator = CodeGenerator()
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions

        assert "wait" in code.lower() or "Duration" in code
        compile(code, "<string>", "exec")

    def test_workflow_with_callback(self):
        """Parse Mermaid with callback and generate code."""
        mermaid = """flowchart TD
    Submit[Submit Request]
    Await((callback:approval timeout=10m))
    Process[Process]
    Submit --> Await
    Await --> Process
"""
        parser = MermaidParser()
        workflow = parser.parse(mermaid)

        generator = CodeGenerator()
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions

        assert "callback" in code.lower() or "approval" in code
        compile(code, "<string>", "exec")

    def test_workflow_with_retry(self):
        """Parse Mermaid with retry and generate code."""
        mermaid = """flowchart TD
    Start[Begin]
    Risky[Process retry=3 backoff=exp]
    End[Done]
    Start --> Risky
    Risky --> End
"""
        parser = MermaidParser()
        workflow = parser.parse(mermaid)

        generator = CodeGenerator()
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions

        assert "retry" in code.lower() or "3" in code
        compile(code, "<string>", "exec")


class TestYAMLToCode:
    """Test YAML -> AST -> Code generation."""

    def test_simple_workflow(self):
        """Parse YAML and generate code."""
        yaml_content = """
workflow:
  name: order-processing
  version: "1.0"
steps:
  - id: receive
    type: step
    label: Receive Order
    next: process
  - id: process
    type: step
    label: Process Order
    terminal: true
"""
        parser = YAMLDSLParser()
        workflow = parser.parse(yaml_content)

        generator = CodeGenerator()
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions

        assert "@durable_step" in code
        assert "@durable_execution" in code
        compile(code, "<string>", "exec")

    def test_workflow_with_decision(self):
        """Parse YAML with decision and generate code."""
        yaml_content = """
workflow:
  name: test
steps:
  - id: check
    type: decision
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
        parser = YAMLDSLParser()
        workflow = parser.parse(yaml_content)

        generator = CodeGenerator()
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions

        assert "status" in code or "approved" in code or "if" in code
        compile(code, "<string>", "exec")

    def test_workflow_with_wait(self):
        """Parse YAML with wait and generate code."""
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
        parser = YAMLDSLParser()
        workflow = parser.parse(yaml_content)

        generator = CodeGenerator()
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions

        assert "wait" in code.lower() or "Duration" in code
        compile(code, "<string>", "exec")

    def test_workflow_with_callback(self):
        """Parse YAML with callback and generate code."""
        yaml_content = """
workflow:
  name: test
steps:
  - id: await_approval
    type: callback
    name: approval
    timeout: 10m
    on_success: process
    on_timeout: timeout_handler
  - id: process
    type: step
    terminal: true
  - id: timeout_handler
    type: step
    terminal: true
"""
        parser = YAMLDSLParser()
        workflow = parser.parse(yaml_content)

        generator = CodeGenerator()
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions

        assert "callback" in code.lower() or "approval" in code
        compile(code, "<string>", "exec")

    def test_workflow_with_parallel(self):
        """Parse YAML with parallel execution and generate code."""
        yaml_content = """
workflow:
  name: test
steps:
  - id: parallel_checks
    type: parallel
    steps:
      - check1
      - check2
    join: all
    next: complete
  - id: check1
    type: step
  - id: check2
    type: step
  - id: complete
    type: step
    terminal: true
"""
        parser = YAMLDSLParser()
        workflow = parser.parse(yaml_content)

        generator = CodeGenerator()
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions

        assert "check1" in code.lower() or "check_1" in code.lower()
        compile(code, "<string>", "exec")

    def test_workflow_with_loop(self):
        """Parse YAML with loop and generate code."""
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
    next: complete
  - id: process_single
    type: step
  - id: complete
    type: step
    terminal: true
"""
        parser = YAMLDSLParser()
        workflow = parser.parse(yaml_content)

        generator = CodeGenerator()
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions

        assert "for" in code or "items" in code
        compile(code, "<string>", "exec")


class TestASLToCode:
    """Test ASL -> AST -> Code generation."""

    def test_simple_workflow(self):
        """Parse ASL and generate code."""
        import json

        asl = {
            "StartAt": "Task1",
            "States": {
                "Task1": {
                    "Type": "Task",
                    "Resource": "arn:aws:lambda:us-east-1:123456789:function:test",
                    "Next": "Task2",
                },
                "Task2": {
                    "Type": "Task",
                    "Resource": "arn:aws:lambda:us-east-1:123456789:function:test2",
                    "End": True,
                },
            },
        }

        parser = ASLParser()
        workflow = parser.parse(json.dumps(asl))

        generator = CodeGenerator()
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions

        assert "@durable_step" in code
        assert "@durable_execution" in code
        compile(code, "<string>", "exec")

    def test_workflow_with_choice(self):
        """Parse ASL with Choice state and generate code."""
        import json

        asl = {
            "StartAt": "Check",
            "States": {
                "Check": {
                    "Type": "Choice",
                    "Choices": [
                        {"Variable": "$.valid", "BooleanEquals": True, "Next": "Process"}
                    ],
                    "Default": "Reject",
                },
                "Process": {"Type": "Succeed"},
                "Reject": {"Type": "Fail"},
            },
        }

        parser = ASLParser()
        workflow = parser.parse(json.dumps(asl))

        generator = CodeGenerator()
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions

        compile(code, "<string>", "exec")

    def test_workflow_with_wait(self):
        """Parse ASL with Wait state and generate code."""
        import json

        asl = {
            "StartAt": "Wait",
            "States": {
                "Wait": {"Type": "Wait", "Seconds": 30, "Next": "Continue"},
                "Continue": {"Type": "Succeed"},
            },
        }

        parser = ASLParser()
        workflow = parser.parse(json.dumps(asl))

        generator = CodeGenerator()
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions

        assert "wait" in code.lower() or "30" in code
        compile(code, "<string>", "exec")

    def test_workflow_with_parallel(self):
        """Parse ASL with Parallel state and generate code."""
        import json

        asl = {
            "StartAt": "Parallel",
            "States": {
                "Parallel": {
                    "Type": "Parallel",
                    "Branches": [
                        {"StartAt": "Branch1", "States": {"Branch1": {"Type": "Succeed"}}},
                        {"StartAt": "Branch2", "States": {"Branch2": {"Type": "Succeed"}}},
                    ],
                    "End": True,
                }
            },
        }

        parser = ASLParser()
        workflow = parser.parse(json.dumps(asl))

        generator = CodeGenerator()
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions

        compile(code, "<string>", "exec")

    def test_workflow_with_map(self):
        """Parse ASL with Map state and generate code."""
        import json

        asl = {
            "StartAt": "Map",
            "States": {
                "Map": {
                    "Type": "Map",
                    "ItemsPath": "$.items",
                    "Iterator": {
                        "StartAt": "Process",
                        "States": {"Process": {"Type": "Succeed"}},
                    },
                    "End": True,
                }
            },
        }

        parser = ASLParser()
        workflow = parser.parse(json.dumps(asl))

        generator = CodeGenerator()
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions

        assert "items" in code or "for" in code
        compile(code, "<string>", "exec")

    def test_workflow_with_retry(self):
        """Parse ASL with Retry policy and generate code."""
        import json

        asl = {
            "StartAt": "Task",
            "States": {
                "Task": {
                    "Type": "Task",
                    "Resource": "arn:aws:lambda:...",
                    "Retry": [{"ErrorEquals": ["States.ALL"], "MaxAttempts": 3}],
                    "End": True,
                }
            },
        }

        parser = ASLParser()
        workflow = parser.parse(json.dumps(asl))

        generator = CodeGenerator()
        workflow_code, handlers_code = generator.generate(workflow)
        code = workflow_code  # For backward compatibility with assertions

        assert "retry" in code.lower() or "3" in code
        compile(code, "<string>", "exec")


class TestCrossFormatEquivalence:
    """Test that equivalent workflows in different formats produce same structure."""

    def test_simple_workflow_equivalence(self):
        """Verify same workflow structure from all formats."""
        # Mermaid version
        mermaid = """flowchart TD
    A[Step 1]
    B[Step 2]
    A --> B
"""
        # YAML version
        yaml_content = """
workflow:
  name: test
steps:
  - id: A
    type: step
    label: Step 1
    next: B
  - id: B
    type: step
    label: Step 2
    terminal: true
"""
        # ASL version
        import json

        asl = json.dumps(
            {
                "StartAt": "A",
                "States": {
                    "A": {"Type": "Task", "Resource": "...", "Next": "B"},
                    "B": {"Type": "Task", "Resource": "...", "End": True},
                },
            }
        )

        # Parse all formats
        mermaid_workflow = MermaidParser().parse(mermaid)
        yaml_workflow = YAMLDSLParser().parse(yaml_content)
        asl_workflow = ASLParser().parse(asl)

        # Verify node count matches
        assert len(mermaid_workflow.nodes) == 2
        assert len(yaml_workflow.nodes) == 2
        assert len(asl_workflow.nodes) == 2

        # Verify all generate valid code
        generator = CodeGenerator()

        workflow_code1, handlers_code1 = generator.generate(mermaid_workflow)
        workflow_code2, handlers_code2 = generator.generate(yaml_workflow)
        workflow_code3, handlers_code3 = generator.generate(asl_workflow)

        compile(workflow_code1, "<string>", "exec")
        compile(workflow_code2, "<string>", "exec")
        compile(workflow_code3, "<string>", "exec")
