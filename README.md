# Durable Lambda Converter

A Python tool that converts workflow definitions into AWS Lambda Durable Function implementations. Supports **Mermaid flowcharts**, **YAML DSL**, and **AWS Step Functions ASL** as input formats.

## Features

- Convert visual Mermaid flowcharts to executable Python code
- YAML DSL for programmatic workflow definition
- Migrate existing AWS Step Functions to Durable Lambda
- Full support for all Durable Lambda SDK features:
  - `@durable_step` decorated checkpointed functions
  - `context.wait()` for timed waits
  - `context.create_callback()` for external callbacks
  - Retry with exponential/linear/fixed backoff
  - Parallel execution
  - Loop constructs (foreach, while, retry)
  - Error handling with typed exceptions
  - Nested workflow invocation
  - Transactions with rollback

## Installation

```bash
# Clone the repository
git clone https://github.com/your-org/mermaid-flow-durable-lambda.git
cd mermaid-flow-durable-lambda

# Create virtual environment
python -m venv .venv
source .venv/bin/activate  # Linux/Mac
# or: .venv\Scripts\activate  # Windows

# Install dependencies
pip install -e ".[dev]"
```

## Quick Start

### 1. Create a Mermaid Workflow

Create `workflow.mmd`:

```mermaid
flowchart TD
    Start[Receive Order] --> Validate{Valid?}
    Validate -->|yes| Process[Process Payment retry=3]
    Validate -->|no| Reject[Reject Order]
    Process --> Wait([wait:5s])
    Wait --> Ship[Ship Order]
    Ship --> End[Complete]
    Reject --> End
```

### 2. Convert to Python

```bash
durable-lambda convert workflow.mmd -o handler.py
```

### 3. Generated Code

```python
"""Generated Durable Lambda workflow: workflow"""

from aws_durable_execution_sdk_python.context import (
    DurableContext,
    StepContext,
    durable_step,
)
from aws_durable_execution_sdk_python.execution import durable_execution
from aws_durable_execution_sdk_python.config import Duration


@durable_step(retry_count=3)
def process_payment(step_context: StepContext, data: dict) -> dict:
    """Execute step: Process Payment."""
    step_context.logger.info("Process Payment")
    # TODO: Implement process_payment logic
    return data


@durable_step
def receive_order(step_context: StepContext, data: dict) -> dict:
    """Execute step: Receive Order."""
    step_context.logger.info("Receive Order")
    # TODO: Implement receive_order logic
    return data


# ... more step functions ...


@durable_execution
def lambda_handler(event: dict, context: DurableContext) -> dict:
    """Main handler for workflow workflow."""
    result = event

    # Step: Receive Order
    result = context.step(receive_order(result))

    # Decision: Valid?
    if result.get("valid"):
        # Step: Process Payment
        result = context.step(process_payment(result))

        # Wait: wait:5s
        context.wait(Duration.from_seconds(5))

        # Step: Ship Order
        result = context.step(ship_order(result))
    else:
        # Step: Reject Order
        result = context.step(reject_order(result))

    # Step: Complete
    result = context.step(complete(result))

    return {
        "statusCode": 200,
        "body": result
    }
```

## Input Formats

| Format | Extension | Use Case |
|--------|-----------|----------|
| Mermaid | `.mmd` | Visual diagrams, documentation |
| YAML DSL | `.yaml`, `.yml` | CI/CD automation, programmatic generation |
| ASL | `.asl.json` | Migration from AWS Step Functions |

## CLI Commands

### Convert

Convert a workflow definition to Python code:

```bash
# Basic conversion
durable-lambda convert workflow.mmd -o handler.py

# With custom handler name
durable-lambda convert workflow.yaml --handler-name my_workflow -o handler.py

# Dry run (preview without writing)
durable-lambda convert workflow.mmd --dry-run

# Verbose output
durable-lambda convert workflow.mmd -o handler.py -v
```

### Validate

Validate a workflow definition without generating code:

```bash
durable-lambda validate workflow.mmd
durable-lambda validate workflow.yaml --strict
```

### Export

Convert between workflow formats:

```bash
durable-lambda export workflow.yaml --to mermaid -o workflow.mmd
durable-lambda export workflow.mmd --to yaml -o workflow.yaml
```

## Documentation

- [Mermaid Format Guide](docs/mermaid-format.md) - Visual workflow definition
- [YAML DSL Guide](docs/yaml-dsl.md) - Programmatic workflow definition
- [ASL Migration Guide](docs/asl-migration.md) - Migrate from Step Functions
- [SDK Features Guide](docs/sdk-features.md) - All supported Durable Lambda features

## Running Tests

```bash
# Run all tests
pytest tests/ -v

# Run specific test file
pytest tests/parsers/test_mermaid_parser.py -v

# Run with coverage
pytest tests/ --cov=src/durable_lambda --cov-report=html
```

## Project Structure

```
mermaid-flow-durable-lambda/
├── src/durable_lambda/
│   ├── ast/
│   │   └── nodes.py           # Unified AST definitions
│   ├── parsers/
│   │   ├── mermaid/           # Mermaid parser
│   │   ├── yaml_dsl/          # YAML DSL parser
│   │   └── asl/               # AWS ASL parser
│   ├── generator/
│   │   └── codegen.py         # Python code generator
│   └── cli.py                 # Command-line interface
├── tests/
│   ├── parsers/               # Parser unit tests
│   ├── generator/             # Generator unit tests
│   ├── cli/                   # CLI tests
│   └── integration/           # End-to-end tests
├── docs/                      # Documentation
├── examples/                  # Example workflows
└── pyproject.toml
```

## License

MIT
