# Durable Lambda Converter

A Python tool that converts workflow definitions into AWS Lambda Durable Function implementations. Supports **Mermaid flowcharts**, **YAML DSL**, and **AWS Step Functions ASL** as input formats.

## Features

- Convert visual Mermaid flowcharts to executable Python code
- YAML DSL for programmatic workflow definition
- Migrate existing AWS Step Functions to Durable Lambda
- **Regeneration-safe split mode**: Separate workflow scaffold from user code
  - Regenerate workflow structure without losing business logic
  - Decorator-based handler registration
  - Both sync and async handlers supported
  - Return-based (Result) and exception-based error handling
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

## Split Mode (Regeneration-Safe)

Split mode generates two files, allowing you to regenerate the workflow scaffold without losing your business logic:

```bash
durable-lambda convert workflow.mmd -o ./my_workflow --mode split
```

This creates:
```
my_workflow/
├── __init__.py      # Package marker
├── workflow.py      # Generated scaffold (safe to regenerate)
└── handlers.py      # Your implementations (preserved)
```

### workflow.py (Generated)

Contains the workflow orchestration - step wrappers that delegate to your handlers:

```python
@durable_step(retry_count=3)
def process_payment(step_context: StepContext, data: dict) -> dict:
    """Execute step: Process Payment - delegates to handlers.py"""
    ctx = HandlerContext.from_step_context(step_context, ...)
    result = handler_registry.invoke("process_payment", ctx, data)
    # ... result handling
```

### handlers.py (Your Code)

Contains your business logic using decorator-based registration:

```python
from durable_lambda.runtime import HandlerContext, HandlerRegistry, Result

registry = HandlerRegistry("my_workflow")

@registry.handler("process_payment")
def process_payment(ctx: HandlerContext, data: dict) -> Result[dict]:
    """Process the payment."""
    ctx.logger.info(f"Processing payment for order {data.get('order_id')}")

    # Your business logic here
    payment_result = payment_service.charge(data["amount"])

    if payment_result.success:
        return Result.ok({"payment_id": payment_result.id, **data})
    else:
        return Result.fail(PaymentError(payment_result.error))

# Async handlers are also supported
@registry.handler("fetch_inventory")
async def fetch_inventory(ctx: HandlerContext, data: dict) -> Result[dict]:
    async with aiohttp.ClientSession() as session:
        async with session.get(INVENTORY_URL) as resp:
            inventory = await resp.json()
    return Result.ok({"inventory": inventory, **data})
```

### Regeneration Workflow

```bash
# Initial generation
durable-lambda convert workflow.mmd -o ./my_workflow --mode split

# Implement handlers in handlers.py...

# Workflow changed? Regenerate safely:
durable-lambda convert workflow.mmd -o ./my_workflow --mode split
# Output: "Skipped: handlers.py exists (use --force-handlers to overwrite)"

# Force regenerate handlers (WARNING: loses your code!)
durable-lambda convert workflow.mmd -o ./my_workflow --mode split --force-handlers
```

### Error Handling Patterns

Both return-based and exception-based patterns are supported:

```python
@registry.handler("validate_order")
def validate_order(ctx: HandlerContext, data: dict) -> Result[dict]:
    # Return-based error handling
    if not data.get("order_id"):
        return Result.fail(ValueError("Missing order_id"))

    # Or raise exceptions (auto-converted to Failure)
    if data.get("amount", 0) <= 0:
        raise ValueError("Invalid amount")

    # Plain dict return (auto-wrapped in Result.ok)
    return {"validated": True, **data}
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
# Basic conversion (single file)
durable-lambda convert workflow.mmd -o handler.py

# Split mode (workflow.py + handlers.py)
durable-lambda convert workflow.mmd -o ./my_workflow --mode split

# Regenerate workflow only (preserves handlers.py)
durable-lambda convert workflow.mmd -o ./my_workflow --mode split

# Force regenerate handlers.py
durable-lambda convert workflow.mmd -o ./my_workflow --mode split --force-handlers

# With custom handler name
durable-lambda convert workflow.yaml --handler-name my_workflow -o handler.py

# Dry run (preview without writing)
durable-lambda convert workflow.mmd --dry-run

# Verbose output
durable-lambda convert workflow.mmd -o handler.py -v
```

**Options:**
| Option | Description |
|--------|-------------|
| `-o, --output` | Output file (single mode) or directory (split mode) |
| `-f, --format` | Input format: `mermaid`, `yaml`, `asl` (auto-detected) |
| `--handler-name` | Name for the generated handler function |
| `--mode` | Generation mode: `single` (default) or `split` |
| `--force-handlers` | Overwrite handlers.py in split mode |
| `--dry-run` | Preview without writing files |
| `-v, --verbose` | Show detailed output |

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
durable-lambda/
├── src/durable_lambda/
│   ├── ast/
│   │   └── nodes.py           # Unified AST definitions
│   ├── parsers/
│   │   ├── mermaid/           # Mermaid parser
│   │   ├── yaml_dsl/          # YAML DSL parser
│   │   └── asl/               # AWS ASL parser
│   ├── generator/
│   │   ├── codegen.py         # Python code generator
│   │   └── templates/         # Jinja2 templates for split mode
│   ├── runtime/               # Handler runtime support
│   │   ├── result.py          # Result type (Success/Failure)
│   │   ├── context.py         # HandlerContext class
│   │   └── registry.py        # Handler registration
│   └── cli.py                 # Command-line interface
├── tests/
│   ├── parsers/               # Parser unit tests
│   ├── generator/             # Generator unit tests
│   ├── runtime/               # Runtime module tests
│   ├── cli/                   # CLI tests
│   └── integration/           # End-to-end tests
├── docs/                      # Documentation
├── examples/                  # Example workflows
└── pyproject.toml
```

## License

MIT
