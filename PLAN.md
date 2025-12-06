# Workflow to AWS Durable Lambda Converter

## Overview

A Python tool that converts workflow definitions into AWS Lambda Durable Function implementations. The tool supports multiple input formats and translates them into executable Python code using the `aws_durable_execution_sdk_python` SDK.

### Supported Input Formats

| Format | Extension | Use Case | Default |
|--------|-----------|----------|---------|
| **Mermaid** | `.mmd` | Visual diagrams, documentation | Yes |
| **YAML DSL** | `.yaml`, `.yml` | CI/CD automation, programmatic generation | No |
| **AWS Step Functions ASL** | `.asl.json` | Migration from existing AWS workflows | No |

## Architecture

```
┌─────────────────┐
│  Mermaid Input  │──────┐
│  (.mmd file)    │      │
└─────────────────┘      │
                         │     ┌─────────────────┐     ┌─────────────────┐
┌─────────────────┐      ├────▶│  Unified AST    │────▶│  Code Generator │
│  YAML DSL Input │──────┤     │  (Workflow IR)  │     │  (Python)       │
│  (.yaml file)   │      │     └─────────────────┘     └─────────────────┘
└─────────────────┘      │                                     │
                         │                                     ▼
┌─────────────────┐      │                           ┌─────────────────┐
│  ASL Input      │──────┘                           │  Lambda Output  │
│  (.asl.json)    │                                  │  (.py file)     │
└─────────────────┘                                  └─────────────────┘
```

### Format Selection

The tool auto-detects format by file extension, or can be explicitly specified:
```bash
durable-lambda convert workflow.mmd              # Auto-detect: Mermaid
durable-lambda convert workflow.yaml             # Auto-detect: YAML DSL
durable-lambda convert workflow.asl.json         # Auto-detect: ASL
durable-lambda convert workflow.txt --format mermaid  # Explicit format
```

## Mermaid Syntax Specification

This section defines the formal syntax for representing AWS Durable Lambda operations in Mermaid flowcharts.

### Node Shape Mapping

| Mermaid Shape | Syntax | SDK Operation | Description |
|---------------|--------|---------------|-------------|
| Rectangle | `id[label]` | `@durable_step` | Checkpointed step function |
| Diamond | `id{label}` | `if/else` | Conditional branching |
| Stadium | `id([label])` | `context.wait()` | Timed wait (no compute cost) |
| Circle | `id((label))` | `context.create_callback()` | Wait for external callback |
| Subroutine | `id[[label]]` | Nested workflow | Call another durable function |
| Hexagon | `id{{label}}` | Loop construct | Iteration pattern |

### Edge Types

| Edge Syntax | Meaning | Generated Code |
|-------------|---------|----------------|
| `A --> B` | Sequential execution | Next step in flow |
| `A -->\|label\| B` | Conditional branch | `if label:` condition |
| `A -.-> B` | Error/exception path | `except:` handler |
| `A -.->|ErrorType| B` | Typed error path | `except ErrorType:` |
| `A ==> B` | Retry path | Retry configuration |

### Label Syntax for Operations

#### Step Nodes `[label]`
```
[Label]                        # Basic step
[Label retry=3]                # With retry count
[Label retry=3 backoff=exp]    # With exponential backoff
[Label timeout=30s]            # With timeout
```

**Pattern:** `^(?P<name>[^:]+?)(?:\s+(?P<opts>(?:\w+=\S+\s*)+))?$`

#### Wait Nodes `([label])`
```
([wait:30s])                   # Wait 30 seconds
([wait:5m])                    # Wait 5 minutes
([wait:2h])                    # Wait 2 hours
([wait:1d])                    # Wait 1 day
```

**Pattern:** `^wait:(?P<duration>\d+)(?P<unit>[smhd])$`

**Duration Units:**
- `s` = seconds → `Duration.from_seconds(n)`
- `m` = minutes → `Duration.from_minutes(n)`
- `h` = hours → `Duration.from_hours(n)`
- `d` = days → `Duration.from_days(n)`

#### Callback Nodes `((label))`
```
((callback:name))                              # Basic callback
((callback:name timeout=5m))                   # With timeout
((callback:name timeout=10m heartbeat=60s))   # With heartbeat
```

**Pattern:** `^callback:(?P<name>\w+)(?:\s+(?P<opts>(?:\w+=\S+\s*)+))?$`

**Callback Options:**
- `timeout=<duration>` → `CallbackConfig(timeout=Duration.from_X(n))`
- `heartbeat=<duration>` → `CallbackConfig(heartbeat_timeout=Duration.from_X(n))`

#### Decision Nodes `{label}`
```
{Is Valid?}                    # Decision question
{Check Status}                 # Decision action
```

Edge labels define the conditions:
```mermaid
D{Is Valid?} -->|yes| A[Accept]
D -->|no| B[Reject]
```

Generates:
```python
if result.get("is_valid"):  # Inferred from "yes" label
    ...
else:
    ...
```

#### Subroutine Nodes `[[label]]`
```
[[Process Subworkflow]]        # Call nested workflow
[[invoke:other_handler]]       # Explicit handler name
```

#### Loop/Hexagon Nodes `{{label}}`
```
{{foreach:items}}              # Iterate over items
{{while:condition}}            # While loop
{{retry:3}}                    # Retry block
```

### Subgraph Patterns

#### Parallel Execution
```mermaid
subgraph parallel_tasks [parallel]
    A[Task 1]
    B[Task 2]
    C[Task 3]
end
```

Generates concurrent step execution (results collected):
```python
results = [
    context.step(task_1(data)),
    context.step(task_2(data)),
    context.step(task_3(data)),
]
```

#### Try/Catch Block
```mermaid
subgraph try_block [try]
    A[Risky Operation]
end
A -.->|error| E[Handle Error]
```

Generates:
```python
try:
    result = context.step(risky_operation(data))
except Exception as e:
    result = context.step(handle_error({"error": str(e), **data}))
```

#### Transaction Block
```mermaid
subgraph transaction [transaction]
    A[Step 1]
    B[Step 2]
    C[Step 3]
end
transaction -.->|rollback| R[Rollback Handler]
```

### Complete Syntax Reference Table

| Operation | Mermaid Syntax | Generated Python |
|-----------|----------------|------------------|
| Step | `A[Do Thing]` | `context.step(do_thing(data))` |
| Step + retry | `A[Do Thing retry=3]` | `@durable_step` with retry config |
| Timed wait | `W([wait:30s])` | `context.wait(Duration.from_seconds(30))` |
| Callback | `C((callback:approval))` | `cb = context.create_callback("approval", ...)` |
| Callback + timeout | `C((callback:x timeout=5m))` | `CallbackConfig(timeout=Duration.from_minutes(5))` |
| Decision | `D{Valid?}` | `if ...:` / `else:` |
| Condition true | `D -->\|yes\| A` | `if result.get("valid"):` |
| Condition false | `D -->\|no\| B` | `else:` |
| Error path | `A -.-> E` | `except Exception:` |
| Typed error | `A -.->|ValueError| E` | `except ValueError:` |
| Parallel | `subgraph x [parallel]` | Multiple concurrent `context.step()` |
| Try block | `subgraph x [try]` | `try:` block |
| Nested call | `S[[Sub Workflow]]` | Invoke nested durable function |
| Loop | `L{{foreach:items}}` | `for item in items:` |

### Edge Label Conditions

Edge labels on decision nodes map to Python conditions:

| Edge Label | Generated Condition |
|------------|---------------------|
| `yes`, `true`, `valid` | `if result.get("valid"):` or `if result:` |
| `no`, `false`, `invalid` | `else:` |
| `success`, `ok` | `if result.get("success"):` |
| `error`, `fail`, `failure` | `except:` or `else:` |
| `<field>=<value>` | `if result.get("field") == "value":` |
| `<field>` | `if result.get("field"):` |

### Reserved Node IDs

These node IDs have special meaning:

| ID | Meaning |
|----|---------|
| `Start`, `start`, `BEGIN` | Entry point (first step) |
| `End`, `end`, `END` | Terminal node (return) |
| `Error`, `error`, `ERROR` | Error handler |

---

## YAML DSL Specification

The YAML DSL provides a machine-readable, version-control-friendly format for defining durable workflows. It maps directly to the same internal AST as Mermaid.

### Basic Structure

```yaml
# workflow.yaml
workflow:
  name: order-processing
  version: "1.0"
  description: Process incoming orders

steps:
  - id: receive_order
    type: step
    label: Receive Order
    next: validate

  - id: validate
    type: decision
    label: Validate Order
    field: valid
    branches:
      "true": process_payment
      "false": reject

  - id: process_payment
    type: step
    label: Process Payment
    retry: 3
    backoff: exponential
    next: wait_shipping

  - id: wait_shipping
    type: wait
    duration: 5s
    next: ship

  - id: ship
    type: step
    label: Ship Order
    next: complete

  - id: reject
    type: step
    label: Reject Order
    next: complete

  - id: complete
    type: step
    label: Complete
    terminal: true
```

### Step Types

#### `step` - Durable Step Function
```yaml
- id: process_order
  type: step
  label: Process Order           # Human-readable name
  next: next_step_id             # Next step (optional if terminal)
  terminal: false                # Is this an exit point?
  retry: 3                       # Retry count (optional)
  backoff: exponential           # Backoff strategy: exponential, linear, fixed
  timeout: 30s                   # Step timeout (optional)
  on_error: error_handler_id     # Error handler step (optional)
```

#### `decision` - Conditional Branch
```yaml
- id: check_status
  type: decision
  label: Check Status
  field: status                  # Field to check in result
  branches:
    "approved": process          # field == "approved" → process
    "rejected": reject           # field == "rejected" → reject
    "pending": wait_approval     # field == "pending" → wait_approval
  default: error_handler         # Default branch if no match
```

#### `wait` - Timed Wait
```yaml
- id: wait_processing
  type: wait
  duration: 30s                  # Duration: Xs, Xm, Xh, Xd
  next: next_step
```

#### `callback` - External Callback
```yaml
- id: await_approval
  type: callback
  name: approval                 # Callback identifier
  timeout: 10m                   # Max wait time
  heartbeat: 60s                 # Heartbeat interval (optional)
  on_success: process_approved
  on_timeout: handle_timeout
  on_reject: handle_rejection    # Optional rejection handler
```

#### `parallel` - Concurrent Execution
```yaml
- id: parallel_checks
  type: parallel
  steps:
    - check_inventory
    - validate_payment
    - verify_address
  join: all                      # all, any, n_of_m
  next: process_results
  on_error: handle_parallel_error
```

#### `loop` - Iteration
```yaml
- id: process_items
  type: loop
  over: items                    # Field containing items
  as: item                       # Loop variable name
  body:
    - process_single_item
    - validate_item
  next: complete_batch
```

#### `invoke` - Nested Workflow
```yaml
- id: sub_workflow
  type: invoke
  handler: other_lambda_handler  # Handler function to invoke
  next: continue_main
```

### Error Handling

```yaml
steps:
  - id: risky_operation
    type: step
    label: Risky Operation
    next: success_path
    on_error: error_handler      # Catch all errors
    on_error_types:              # Catch specific errors
      ValueError: value_error_handler
      TimeoutError: timeout_handler

  - id: error_handler
    type: step
    label: Handle Error
    next: cleanup
```

### Transactions with Rollback

```yaml
steps:
  - id: transaction_block
    type: transaction
    steps:
      - debit_account
      - credit_account
      - record_transfer
    on_rollback: rollback_handler
    next: confirm_transaction
```

### Complete YAML Example

```yaml
workflow:
  name: order-fulfillment
  version: "1.0"

steps:
  - id: start
    type: step
    label: Receive Order
    next: validate

  - id: validate
    type: decision
    label: Validate Order
    field: valid
    branches:
      "true": parallel_checks
      "false": reject

  - id: parallel_checks
    type: parallel
    steps:
      - check_inventory
      - validate_payment
    join: all
    next: check_results
    on_error: handle_check_error

  - id: check_inventory
    type: step
    label: Check Inventory
    retry: 2

  - id: validate_payment
    type: step
    label: Validate Payment
    retry: 3
    backoff: exponential

  - id: check_results
    type: decision
    field: all_passed
    branches:
      "true": await_approval
      "false": cancel

  - id: await_approval
    type: callback
    name: manager_approval
    timeout: 24h
    heartbeat: 1h
    on_success: fulfill
    on_timeout: escalate

  - id: fulfill
    type: step
    label: Fulfill Order
    next: wait_shipping

  - id: wait_shipping
    type: wait
    duration: 30s
    next: ship

  - id: ship
    type: step
    label: Ship Order
    next: complete

  - id: reject
    type: step
    label: Reject Order
    next: complete

  - id: cancel
    type: step
    label: Cancel Order
    next: complete

  - id: escalate
    type: step
    label: Escalate to Manager
    next: complete

  - id: handle_check_error
    type: step
    label: Handle Check Error
    next: cancel

  - id: complete
    type: step
    label: Complete Order
    terminal: true
```

### YAML Schema Reference

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `workflow.name` | string | Yes | Workflow identifier |
| `workflow.version` | string | No | Semantic version |
| `workflow.description` | string | No | Human-readable description |
| `steps` | array | Yes | List of step definitions |
| `steps[].id` | string | Yes | Unique step identifier |
| `steps[].type` | enum | Yes | step, decision, wait, callback, parallel, loop, invoke, transaction |
| `steps[].label` | string | No | Human-readable label |
| `steps[].next` | string | No | Next step ID |
| `steps[].terminal` | bool | No | Is exit point (default: false) |
| `steps[].retry` | int | No | Retry count |
| `steps[].backoff` | enum | No | exponential, linear, fixed |
| `steps[].timeout` | duration | No | Step timeout |
| `steps[].on_error` | string | No | Error handler step ID |

---

## AWS Step Functions ASL Specification

The tool can import existing AWS Step Functions definitions in Amazon States Language (ASL) format for migration to Durable Lambda.

### Supported ASL States

| ASL State Type | Durable Lambda Mapping |
|----------------|------------------------|
| `Task` | `@durable_step` function |
| `Choice` | `if/elif/else` branching |
| `Wait` | `context.wait()` |
| `Parallel` | Parallel step execution |
| `Map` | Loop over items |
| `Pass` | Pass-through (may be optimized out) |
| `Succeed` | Return success |
| `Fail` | Raise exception |

### ASL Example Input

```json
{
  "Comment": "Order Processing Workflow",
  "StartAt": "ReceiveOrder",
  "States": {
    "ReceiveOrder": {
      "Type": "Task",
      "Resource": "arn:aws:lambda:us-east-1:123456789:function:receive",
      "Next": "ValidateOrder"
    },
    "ValidateOrder": {
      "Type": "Choice",
      "Choices": [
        {
          "Variable": "$.valid",
          "BooleanEquals": true,
          "Next": "ProcessPayment"
        }
      ],
      "Default": "RejectOrder"
    },
    "ProcessPayment": {
      "Type": "Task",
      "Resource": "arn:aws:lambda:us-east-1:123456789:function:payment",
      "Retry": [
        {
          "ErrorEquals": ["States.TaskFailed"],
          "MaxAttempts": 3,
          "BackoffRate": 2.0
        }
      ],
      "Next": "WaitForShipping"
    },
    "WaitForShipping": {
      "Type": "Wait",
      "Seconds": 5,
      "Next": "ShipOrder"
    },
    "ShipOrder": {
      "Type": "Task",
      "Resource": "arn:aws:lambda:us-east-1:123456789:function:ship",
      "Next": "Complete"
    },
    "RejectOrder": {
      "Type": "Task",
      "Resource": "arn:aws:lambda:us-east-1:123456789:function:reject",
      "Next": "Complete"
    },
    "Complete": {
      "Type": "Succeed"
    }
  }
}
```

### ASL Conversion Notes

**Supported Features:**
- Basic state transitions (`Next`)
- Choice states with comparison operators
- Wait states (seconds, timestamp)
- Retry policies with backoff
- Catch blocks for error handling
- Parallel state execution
- Map state for iteration
- Pass states (input/output processing)

**Limitations:**
- `Resource` ARNs are converted to function stubs (implementation required)
- `ResultPath`, `OutputPath`, `InputPath` are simplified
- Intrinsic functions require manual conversion
- Service integrations (SNS, SQS, etc.) become step stubs

### ASL Choice Operator Mapping

| ASL Operator | Generated Python |
|--------------|------------------|
| `BooleanEquals` | `== True/False` |
| `NumericEquals` | `== value` |
| `NumericGreaterThan` | `> value` |
| `NumericLessThan` | `< value` |
| `StringEquals` | `== "value"` |
| `StringMatches` | `re.match(pattern, value)` |
| `IsPresent` | `"field" in data` |
| `IsNull` | `data.get("field") is None` |
| `And` | `and` |
| `Or` | `or` |
| `Not` | `not` |

---

## Format Comparison

| Feature | Mermaid | YAML DSL | ASL |
|---------|---------|----------|-----|
| **Visual editing** | Excellent | Poor | Poor |
| **Version control** | Good | Excellent | Good |
| **CI/CD friendly** | Good | Excellent | Good |
| **Programmatic generation** | Fair | Excellent | Good |
| **Human readability** | Excellent | Good | Fair |
| **AWS ecosystem** | None | None | Native |
| **Migration from Step Functions** | Manual | Manual | Direct |
| **Tooling support** | Mermaid.js, VS Code | Any YAML editor | AWS Console |

### When to Use Each Format

- **Mermaid** (default): Documentation, visual design, team communication
- **YAML DSL**: CI/CD pipelines, infrastructure-as-code, programmatic generation
- **ASL**: Migrating existing Step Functions, AWS-native teams

---

## Legacy Mapping (Simple Reference)

| Mermaid Element | Durable Lambda Concept |
|-----------------|------------------------|
| Rectangle node `[text]` | `@durable_step` function |
| Diamond node `{text}` | Conditional branching |
| Stadium node `([text])` | Wait operation (`context.wait()`) |
| Circle node `((text))` | Callback wait (`context.create_callback()`) |
| Subgraph | Grouped steps / logical section |
| Arrow `-->` | Sequential execution |
| Arrow with label `--\|condition\|-->` | Conditional branch |
| Start node (first node) | Handler entry point |
| End node (terminal nodes) | Return statement |

## Example Transformations

### Example 1: Basic Order Workflow

#### Input (Mermaid):
```mermaid
flowchart TD
    Start[Receive Order]
    Validate{Validate Order}
    Start --> Validate
    Validate -->|valid| Process[Process Payment retry=3]
    Validate -->|invalid| Reject[Reject Order]
    Process --> Wait([wait:5s])
    Wait --> Ship[Ship Order]
    Ship --> End[Complete]
    Reject --> End
```

#### Output (Python):
```python
from aws_durable_execution_sdk_python.config import Duration
from aws_durable_execution_sdk_python.context import DurableContext, StepContext, durable_step
from aws_durable_execution_sdk_python.execution import durable_execution

@durable_step
def receive_order(step_context: StepContext, event: dict) -> dict:
    step_context.logger.info("Receiving order")
    # TODO: Implement receive_order logic
    return {"order": event}

@durable_step
def validate_order(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Validating order")
    # TODO: Implement validation logic
    # Return {"valid": True/False, ...}
    return {"valid": True, **data}

@durable_step(retry_count=3)  # retry=3 from node label
def process_payment(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Processing payment")
    # TODO: Implement process_payment logic
    return data

@durable_step
def ship_order(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Shipping order")
    # TODO: Implement ship_order logic
    return data

@durable_step
def reject_order(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Rejecting order")
    # TODO: Implement reject_order logic
    return {"status": "rejected", **data}

@durable_step
def complete(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Order complete")
    return {"status": "completed", **data}

@durable_execution
def lambda_handler(event: dict, context: DurableContext) -> dict:
    # Step: Receive Order
    order_data = context.step(receive_order(event))

    # Decision: Validate Order
    validation_result = context.step(validate_order(order_data))

    if validation_result.get("valid"):
        # Step: Process Payment (retry=3)
        payment_result = context.step(process_payment(validation_result))

        # Wait: 5 seconds
        context.wait(Duration.from_seconds(5))

        # Step: Ship Order
        ship_result = context.step(ship_order(payment_result))

        # Step: Complete
        result = context.step(complete(ship_result))
    else:
        # Step: Reject Order
        reject_result = context.step(reject_order(validation_result))

        # Step: Complete
        result = context.step(complete(reject_result))

    return {
        "statusCode": 200,
        "body": result
    }
```

### Example 2: Callback with External Approval

#### Input (Mermaid):
```mermaid
flowchart TD
    Start[Submit Request]
    Start --> Send[Send for Approval]
    Send --> Wait((callback:approval timeout=10m heartbeat=60s))
    Wait -->|approved| Process[Process Request]
    Wait -->|rejected| Deny[Deny Request]
    Wait -->|timeout| Timeout[Handle Timeout]
    Process --> End[Complete]
    Deny --> End
    Timeout --> End
```

#### Output (Python):
```python
from aws_durable_execution_sdk_python.config import Duration, CallbackConfig
from aws_durable_execution_sdk_python.context import DurableContext, StepContext, durable_step
from aws_durable_execution_sdk_python.execution import durable_execution

@durable_step
def submit_request(step_context: StepContext, event: dict) -> dict:
    step_context.logger.info("Submitting request")
    # TODO: Implement submit_request logic
    return event

@durable_step
def send_for_approval(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Sending for approval")
    # TODO: Send to external approval system with callback_id
    return data

@durable_step
def process_request(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Processing approved request")
    # TODO: Implement process_request logic
    return {"status": "approved", **data}

@durable_step
def deny_request(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Request denied")
    return {"status": "denied", **data}

@durable_step
def handle_timeout(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Approval timed out")
    return {"status": "timeout", **data}

@durable_step
def complete(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Request complete")
    return {"status": "completed", **data}

@durable_execution
def lambda_handler(event: dict, context: DurableContext) -> dict:
    # Step: Submit Request
    request_data = context.step(submit_request(event))

    # Step: Send for Approval
    send_result = context.step(send_for_approval(request_data))

    # Callback: Wait for external approval
    callback_config = CallbackConfig(
        timeout=Duration.from_minutes(10),
        heartbeat_timeout=Duration.from_seconds(60),
    )
    callback = context.create_callback(
        name="approval",
        config=callback_config,
    )

    # Send callback_id to external system
    send_to_external_system({
        "callback_id": callback.callback_id,
        "request": send_result,
    })

    try:
        approval_result = callback.result()

        if approval_result.get("approved"):
            # Step: Process Request
            process_result = context.step(process_request(approval_result))
            result = context.step(complete(process_result))
        else:
            # Step: Deny Request
            deny_result = context.step(deny_request(approval_result))
            result = context.step(complete(deny_result))

    except TimeoutError:
        # Step: Handle Timeout
        timeout_result = context.step(handle_timeout(send_result))
        result = context.step(complete(timeout_result))

    return {
        "statusCode": 200,
        "body": result
    }
```

### Example 3: Parallel Execution with Error Handling

#### Input (Mermaid):
```mermaid
flowchart TD
    Start[Initialize Order]
    Start --> Fork{Split Tasks}

    subgraph parallel_fulfillment [parallel]
        Inventory[Check Inventory]
        Payment[Validate Payment]
        Address[Verify Address]
    end

    Fork --> parallel_fulfillment
    parallel_fulfillment --> Join{All Complete?}

    Join -->|yes| Fulfill[Fulfill Order]
    Join -->|no| Cancel[Cancel Order]

    Fulfill --> Wait([wait:30s])
    Wait --> Ship[Ship Order]
    Ship --> End[Complete]

    Inventory -.->|error| InventoryErr[Handle Inventory Error]
    Payment -.->|error| PaymentErr[Handle Payment Error]

    Cancel --> End
    InventoryErr --> Cancel
    PaymentErr --> Cancel
```

#### Output (Python):
```python
from aws_durable_execution_sdk_python.config import Duration
from aws_durable_execution_sdk_python.context import DurableContext, StepContext, durable_step
from aws_durable_execution_sdk_python.execution import durable_execution

@durable_step
def initialize_order(step_context: StepContext, event: dict) -> dict:
    step_context.logger.info("Initializing order")
    return event

@durable_step
def check_inventory(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Checking inventory")
    # TODO: Implement inventory check
    return {"inventory_ok": True, **data}

@durable_step
def validate_payment(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Validating payment")
    # TODO: Implement payment validation
    return {"payment_ok": True, **data}

@durable_step
def verify_address(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Verifying address")
    # TODO: Implement address verification
    return {"address_ok": True, **data}

@durable_step
def handle_inventory_error(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Handling inventory error")
    return {"error": "inventory", **data}

@durable_step
def handle_payment_error(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Handling payment error")
    return {"error": "payment", **data}

@durable_step
def fulfill_order(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Fulfilling order")
    return data

@durable_step
def ship_order(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Shipping order")
    return data

@durable_step
def cancel_order(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Cancelling order")
    return {"status": "cancelled", **data}

@durable_step
def complete(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Order complete")
    return {"status": "completed", **data}

@durable_execution
def lambda_handler(event: dict, context: DurableContext) -> dict:
    # Step: Initialize Order
    order_data = context.step(initialize_order(event))

    # Parallel execution block
    all_success = True
    parallel_results = {}

    try:
        parallel_results["inventory"] = context.step(check_inventory(order_data))
    except Exception as e:
        context.step(handle_inventory_error({"error": str(e), **order_data}))
        all_success = False

    try:
        parallel_results["payment"] = context.step(validate_payment(order_data))
    except Exception as e:
        context.step(handle_payment_error({"error": str(e), **order_data}))
        all_success = False

    parallel_results["address"] = context.step(verify_address(order_data))

    # Decision: All Complete?
    if all_success:
        # Step: Fulfill Order
        fulfill_result = context.step(fulfill_order(parallel_results))

        # Wait: 30 seconds
        context.wait(Duration.from_seconds(30))

        # Step: Ship Order
        ship_result = context.step(ship_order(fulfill_result))

        # Step: Complete
        result = context.step(complete(ship_result))
    else:
        # Step: Cancel Order
        cancel_result = context.step(cancel_order(parallel_results))

        # Step: Complete
        result = context.step(complete(cancel_result))

    return {
        "statusCode": 200,
        "body": result
    }
```

---

## Implementation Plan

### Phase 1: Project Setup
1. Initialize Python project with pyproject.toml
2. Set up dependencies:
   - `lark` for Mermaid grammar parsing
   - `pyyaml` for YAML DSL parsing
   - `jinja2` for code generation templates
   - `click` for CLI framework
   - `networkx` for graph analysis
   - `pytest` for testing
3. Create directory structure:
   ```
   durable-lambda-converter/
   ├── src/
   │   └── durable_lambda/
   │       ├── __init__.py
   │       ├── parsers/
   │       │   ├── __init__.py
   │       │   ├── base.py              # Abstract base parser
   │       │   ├── mermaid/
   │       │   │   ├── __init__.py
   │       │   │   ├── lexer.py
   │       │   │   ├── grammar.py
   │       │   │   └── parser.py
   │       │   ├── yaml_dsl/
   │       │   │   ├── __init__.py
   │       │   │   ├── schema.py        # YAML schema validation
   │       │   │   └── parser.py
   │       │   ├── asl/
   │       │   │   ├── __init__.py
   │       │   │   ├── schema.py        # ASL schema validation
   │       │   │   └── parser.py
   │       │   └── label_parser.py      # Shared label parsing utilities
   │       ├── ast/
   │       │   ├── __init__.py
   │       │   ├── nodes.py             # Unified AST node definitions
   │       │   └── workflow.py          # Workflow IR (intermediate representation)
   │       ├── analyzer/
   │       │   ├── __init__.py
   │       │   ├── graph.py             # Graph building and analysis
   │       │   └── validator.py         # Workflow validation
   │       ├── generator/
   │       │   ├── __init__.py
   │       │   ├── codegen.py           # Python code generator
   │       │   └── templates/
   │       │       ├── module.py.jinja2
   │       │       ├── step_function.py.jinja2
   │       │       ├── handler.py.jinja2
   │       │       └── test_module.py.jinja2
   │       └── cli.py
   ├── tests/
   │   ├── parsers/
   │   │   ├── test_mermaid_parser.py
   │   │   ├── test_yaml_parser.py
   │   │   └── test_asl_parser.py
   │   ├── test_analyzer.py
   │   ├── test_generator.py
   │   └── fixtures/
   │       ├── mermaid/
   │       │   ├── simple_linear.mmd
   │       │   ├── decision_branch.mmd
   │       │   └── ...
   │       ├── yaml/
   │       │   ├── simple_linear.yaml
   │       │   ├── decision_branch.yaml
   │       │   └── ...
   │       ├── asl/
   │       │   ├── simple_linear.asl.json
   │       │   └── ...
   │       └── expected/
   │           ├── simple_linear.py
   │           └── ...
   ├── pyproject.toml
   └── README.md
   ```

### Phase 2: Mermaid Parser Implementation
1. **Lexer (lexer.py)**
   - Tokenize Mermaid flowchart syntax
   - Handle: `flowchart`, direction keywords, node IDs, shapes, arrows, labels, subgraphs

2. **Grammar Definition (grammar.py)**
   - Define grammar rules for:
     - Flowchart declaration: `flowchart TD|LR|BT|RL`
     - Node definitions with all shapes:
       - Rectangle: `id[text]`, `id[text opts]`
       - Diamond: `id{text}`
       - Stadium: `id([text])`
       - Circle: `id((text))`
       - Subroutine: `id[[text]]`
       - Hexagon: `id{{text}}`
     - Edge definitions:
       - Solid: `A --> B`, `A -->|label| B`
       - Dotted: `A -.-> B`, `A -.->|label| B`
       - Thick: `A ==> B`, `A ==>|label| B`
     - Subgraphs: `subgraph id [title] ... end`

3. **Label Parsers (label_parser.py)**
   - Parse step labels: `Name retry=3 backoff=exp timeout=30s`
   - Parse wait labels: `wait:30s`, `wait:5m`, `wait:2h`, `wait:1d`
   - Parse callback labels: `callback:name timeout=5m heartbeat=60s`
   - Parse loop labels: `foreach:items`, `while:condition`, `retry:3`
   - Parse invoke labels: `invoke:handler_name`

   ```python
   # Regex patterns for label parsing
   STEP_PATTERN = re.compile(
       r'^(?P<name>[^:]+?)(?:\s+(?P<opts>(?:\w+=\S+\s*)+))?$'
   )
   WAIT_PATTERN = re.compile(
       r'^wait:(?P<duration>\d+)(?P<unit>[smhd])$'
   )
   CALLBACK_PATTERN = re.compile(
       r'^callback:(?P<name>\w+)(?:\s+(?P<opts>(?:\w+=\S+\s*)+))?$'
   )
   LOOP_PATTERN = re.compile(
       r'^(?P<type>foreach|while|retry):(?P<value>.+)$'
   )
   INVOKE_PATTERN = re.compile(
       r'^invoke:(?P<handler>\w+)$'
   )
   ```

4. **AST Nodes (ast.py)**
   ```python
   @dataclass
   class NodeOptions:
       retry: int | None = None
       backoff: str | None = None  # "exp", "linear", "fixed"
       timeout: Duration | None = None

   @dataclass
   class WaitConfig:
       duration: Duration

   @dataclass
   class CallbackConfig:
       name: str
       timeout: Duration | None = None
       heartbeat: Duration | None = None

   @dataclass
   class LoopConfig:
       loop_type: str  # "foreach", "while", "retry"
       value: str

   @dataclass
   class FlowchartNode:
       id: str
       label: str
       shape: NodeShape  # RECTANGLE, DIAMOND, STADIUM, CIRCLE, etc.
       options: NodeOptions | WaitConfig | CallbackConfig | LoopConfig | None

   @dataclass
   class Edge:
       source: str
       target: str
       label: str | None
       edge_type: EdgeType  # SOLID, DOTTED, THICK

   @dataclass
   class Subgraph:
       id: str
       title: str  # "parallel", "try", "transaction", or custom
       nodes: list[FlowchartNode]
       edges: list[Edge]

   @dataclass
   class Flowchart:
       direction: str  # TD, LR, BT, RL
       nodes: list[FlowchartNode]
       edges: list[Edge]
       subgraphs: list[Subgraph]
   ```

### Phase 3: Graph Analysis
1. **Build directed graph from AST**
   - Use NetworkX for graph representation
   - Identify entry points (nodes with no incoming edges, or reserved IDs: Start, BEGIN)
   - Identify terminal nodes (nodes with no outgoing edges, or reserved IDs: End, END)
   - Detect cycles and validate DAG structure (or handle loops with hexagon nodes)

2. **Classify nodes by shape and label**
   ```python
   class NodeType(Enum):
       STEP = "step"              # Rectangle [label]
       DECISION = "decision"      # Diamond {label}
       WAIT = "wait"              # Stadium ([wait:Xs])
       CALLBACK = "callback"      # Circle ((callback:name))
       INVOKE = "invoke"          # Subroutine [[invoke:handler]]
       LOOP = "loop"              # Hexagon {{foreach:items}}
       ENTRY = "entry"            # First node / Start
       EXIT = "exit"              # Terminal node / End
   ```

3. **Classify edges by type**
   ```python
   class EdgeType(Enum):
       SEQUENTIAL = "sequential"  # --> normal flow
       CONDITIONAL = "conditional" # -->|label| branching
       ERROR = "error"            # -.-> exception path
       TYPED_ERROR = "typed_error" # -.->|ErrorType| specific exception
       RETRY = "retry"            # ==> retry connection
   ```

4. **Analyze subgraphs**
   - Identify subgraph types from title: `parallel`, `try`, `transaction`
   - Build nested execution contexts
   - Validate subgraph entry/exit points

5. **Trace execution paths**
   - Build execution tree from graph using DFS/BFS
   - Handle branching (if/else from diamonds)
   - Handle merging (multiple paths converging to same node)
   - Handle parallel blocks (collect all results before continuing)
   - Handle error paths (try/except blocks)

### Phase 4: Code Generator
1. **Step Function Generator**
   - Generate `@durable_step` decorated functions from rectangle nodes
   - Create function names from node IDs (snake_case conversion)
   - Parse options from labels (retry, backoff, timeout)
   - Generate stub implementations with logger calls and TODO comments

   ```python
   def generate_step_function(node: FlowchartNode) -> str:
       func_name = to_snake_case(node.id)
       decorator_opts = ""
       if node.options and node.options.retry:
           decorator_opts = f"(retry_count={node.options.retry})"

       return f'''
   @durable_step{decorator_opts}
   def {func_name}(step_context: StepContext, data: dict) -> dict:
       step_context.logger.info("{node.label}")
       # TODO: Implement {func_name} logic
       return data
   '''
   ```

2. **Handler Generator**
   - Generate `@durable_execution` decorated handler
   - Traverse execution paths and generate appropriate code:

   | Node Type | Generated Code |
   |-----------|----------------|
   | Step | `result = context.step(func_name(data))` |
   | Wait | `context.wait(Duration.from_X(n))` |
   | Callback | `callback = context.create_callback(...)` + `callback.result()` |
   | Decision | `if result.get("field"):` / `else:` |
   | Loop (foreach) | `for item in data.get("items"):` |
   | Loop (while) | `while condition:` |
   | Invoke | `result = invoke_handler(data)` |

3. **Edge Label → Condition Mapping**
   ```python
   CONDITION_MAP = {
       # Truthy conditions
       "yes": 'result.get("valid")',
       "true": 'result.get("valid")',
       "valid": 'result.get("valid")',
       "success": 'result.get("success")',
       "ok": 'result.get("ok")',
       "approved": 'result.get("approved")',
       "confirmed": 'result.get("confirmed")',

       # Falsy conditions (else branch)
       "no": None,  # else
       "false": None,
       "invalid": None,
       "rejected": None,
       "denied": None,

       # Error conditions
       "error": "except Exception",
       "timeout": "except TimeoutError",
       "failure": "except Exception",
   }

   def edge_label_to_condition(label: str) -> str:
       if label in CONDITION_MAP:
           return CONDITION_MAP[label]
       if "=" in label:
           field, value = label.split("=", 1)
           return f'result.get("{field}") == "{value}"'
       return f'result.get("{label}")'
   ```

4. **Subgraph Code Generation**
   ```python
   def generate_subgraph_code(subgraph: Subgraph) -> str:
       if subgraph.title == "parallel":
           return generate_parallel_block(subgraph)
       elif subgraph.title == "try":
           return generate_try_block(subgraph)
       elif subgraph.title == "transaction":
           return generate_transaction_block(subgraph)
       else:
           return generate_sequential_block(subgraph)
   ```

5. **Template System (Jinja2)**
   - `step_function.py.jinja2` - Individual step function template
   - `handler.py.jinja2` - Main handler function template
   - `module.py.jinja2` - Complete module with imports
   - `test_module.py.jinja2` - Pytest test stubs

   ```jinja2
   {# module.py.jinja2 #}
   from aws_durable_execution_sdk_python.config import Duration{% if has_callbacks %}, CallbackConfig{% endif %}
   from aws_durable_execution_sdk_python.context import DurableContext, StepContext, durable_step
   from aws_durable_execution_sdk_python.execution import durable_execution

   {% for step in steps %}
   {{ step.code }}
   {% endfor %}

   @durable_execution
   def {{ handler_name }}(event: dict, context: DurableContext) -> dict:
   {{ handler_body | indent(4) }}
   ```

### Phase 5: YAML DSL Parser Implementation

1. **Schema Definition (schema.py)**
   ```python
   from dataclasses import dataclass
   from typing import Literal
   import yaml

   STEP_TYPES = Literal["step", "decision", "wait", "callback", "parallel", "loop", "invoke", "transaction"]

   @dataclass
   class YAMLSchema:
       """JSON Schema-like validation for YAML DSL"""
       workflow_schema = {
           "type": "object",
           "required": ["workflow", "steps"],
           "properties": {
               "workflow": {
                   "type": "object",
                   "required": ["name"],
                   "properties": {
                       "name": {"type": "string"},
                       "version": {"type": "string"},
                       "description": {"type": "string"}
                   }
               },
               "steps": {
                   "type": "array",
                   "items": {"$ref": "#/definitions/step"}
               }
           }
       }
   ```

2. **YAML Parser (parser.py)**
   ```python
   class YAMLDSLParser(BaseParser):
       def parse(self, content: str) -> Workflow:
           data = yaml.safe_load(content)
           self._validate_schema(data)
           return self._build_workflow(data)

       def _build_workflow(self, data: dict) -> Workflow:
           workflow = Workflow(
               name=data["workflow"]["name"],
               version=data["workflow"].get("version"),
           )
           for step_data in data["steps"]:
               node = self._parse_step(step_data)
               workflow.add_node(node)
           return workflow

       def _parse_step(self, step_data: dict) -> WorkflowNode:
           step_type = step_data["type"]
           if step_type == "step":
               return self._parse_step_node(step_data)
           elif step_type == "decision":
               return self._parse_decision_node(step_data)
           elif step_type == "wait":
               return self._parse_wait_node(step_data)
           elif step_type == "callback":
               return self._parse_callback_node(step_data)
           # ... etc
   ```

### Phase 6: ASL Parser Implementation

1. **ASL Schema (schema.py)**
   - Validate against AWS Step Functions JSON schema
   - Support subset of ASL features relevant to Durable Lambda

2. **ASL Parser (parser.py)**
   ```python
   class ASLParser(BaseParser):
       def parse(self, content: str) -> Workflow:
           data = json.loads(content)
           self._validate_asl(data)
           return self._build_workflow(data)

       def _build_workflow(self, data: dict) -> Workflow:
           workflow = Workflow(
               name=data.get("Comment", "imported_workflow"),
               start_at=data["StartAt"],
           )
           for state_name, state_def in data["States"].items():
               node = self._convert_state(state_name, state_def)
               workflow.add_node(node)
           return workflow

       def _convert_state(self, name: str, state: dict) -> WorkflowNode:
           state_type = state["Type"]
           if state_type == "Task":
               return self._convert_task(name, state)
           elif state_type == "Choice":
               return self._convert_choice(name, state)
           elif state_type == "Wait":
               return self._convert_wait(name, state)
           elif state_type == "Parallel":
               return self._convert_parallel(name, state)
           elif state_type == "Map":
               return self._convert_map(name, state)
           elif state_type == "Pass":
               return self._convert_pass(name, state)
           elif state_type in ("Succeed", "Fail"):
               return self._convert_terminal(name, state)

       def _convert_choice(self, name: str, state: dict) -> DecisionNode:
           """Convert ASL Choice state to DecisionNode"""
           branches = {}
           for choice in state.get("Choices", []):
               condition = self._parse_choice_condition(choice)
               branches[condition] = choice["Next"]
           return DecisionNode(
               id=name,
               branches=branches,
               default=state.get("Default")
           )

       def _parse_choice_condition(self, choice: dict) -> str:
           """Convert ASL choice operators to Python conditions"""
           variable = choice.get("Variable", "").replace("$.", "")
           if "BooleanEquals" in choice:
               return f'{variable}=={choice["BooleanEquals"]}'
           elif "NumericEquals" in choice:
               return f'{variable}=={choice["NumericEquals"]}'
           elif "StringEquals" in choice:
               return f'{variable}=="{choice["StringEquals"]}"'
           # ... handle other operators
   ```

### Phase 7: CLI Tool
1. **Command-line interface**
   ```bash
   # Convert workflows (auto-detect format by extension)
   durable-lambda convert workflow.mmd -o output.py
   durable-lambda convert workflow.yaml -o output.py
   durable-lambda convert workflow.asl.json -o output.py

   # Explicit format specification
   durable-lambda convert workflow.txt --format mermaid -o output.py
   durable-lambda convert workflow.json --format asl -o output.py

   # Validate without generating
   durable-lambda validate workflow.mmd
   durable-lambda validate workflow.yaml --strict

   # Convert between formats (optional)
   durable-lambda export workflow.mmd --to yaml -o workflow.yaml
   durable-lambda export workflow.yaml --to mermaid -o workflow.mmd

   # Visualize (render diagram)
   durable-lambda visualize workflow.yaml -o diagram.svg
   ```

2. **CLI Options**
   ```
   Usage: durable-lambda convert [OPTIONS] INPUT_FILE

   Convert workflow definition to AWS Durable Lambda Python code.

   Options:
     -o, --output PATH          Output file path [default: stdout]
     -f, --format FORMAT        Input format: mermaid, yaml, asl [default: auto]
     --handler-name TEXT        Custom handler function name [default: lambda_handler]
     --module-name TEXT         Generated module name
     --include-tests            Generate pytest test stubs
     --include-sam              Generate AWS SAM template
     --dry-run                  Show what would be generated without writing
     -v, --verbose              Verbose output
     --help                     Show this message and exit
   ```

3. **Format Detection**
   ```python
   def detect_format(filepath: Path) -> str:
       """Auto-detect input format from file extension"""
       suffix = filepath.suffix.lower()
       if suffix == ".mmd":
           return "mermaid"
       elif suffix in (".yaml", ".yml"):
           return "yaml"
       elif suffix == ".json" or filepath.name.endswith(".asl.json"):
           return "asl"
       else:
           raise ValueError(f"Cannot detect format for {filepath}")
   ```

### Phase 8: Comprehensive Testing

This phase covers all testing requirements including unit tests, integration tests, and AWS deployment tests. All tests should verify correct handling of every Durable Lambda SDK feature.

---

## Comprehensive Test Plan

### Test Categories Overview

| Category | Purpose | Count |
|----------|---------|-------|
| **Parser Unit Tests** | Verify correct parsing of all input formats | 45+ |
| **AST/IR Unit Tests** | Verify unified workflow representation | 20+ |
| **Generator Unit Tests** | Verify correct Python code generation | 35+ |
| **Integration Tests** | End-to-end workflow conversion | 25+ |
| **Cross-Format Equivalence** | Same workflow produces same output | 10+ |
| **AWS Deployment Tests** | Generated code works on real Lambda | 15+ |
| **CLI Tests** | Command-line interface behavior | 10+ |

---

### 1. Mermaid Parser Unit Tests

#### 1.1 Node Shape Parsing Tests

```python
# tests/parsers/test_mermaid_parser.py

class TestMermaidNodeShapes:
    """Test parsing of all 6 Mermaid node shapes"""

    def test_parse_rectangle_node(self):
        """Rectangle [label] → Step node"""
        mermaid = "flowchart TD\n    A[Process Order]"
        ast = MermaidParser().parse(mermaid)
        assert ast.nodes[0].id == "A"
        assert ast.nodes[0].label == "Process Order"
        assert ast.nodes[0].shape == NodeShape.RECTANGLE

    def test_parse_rectangle_with_options(self):
        """Rectangle with retry/timeout options"""
        mermaid = "flowchart TD\n    A[Process Order retry=3 timeout=30s]"
        ast = MermaidParser().parse(mermaid)
        assert ast.nodes[0].options.retry == 3
        assert ast.nodes[0].options.timeout == Duration.from_seconds(30)

    def test_parse_rectangle_with_backoff(self):
        """Rectangle with backoff strategy"""
        mermaid = "flowchart TD\n    A[Process retry=5 backoff=exp]"
        ast = MermaidParser().parse(mermaid)
        assert ast.nodes[0].options.backoff == "exponential"

    def test_parse_diamond_node(self):
        """Diamond {label} → Decision node"""
        mermaid = "flowchart TD\n    D{Is Valid?}"
        ast = MermaidParser().parse(mermaid)
        assert ast.nodes[0].shape == NodeShape.DIAMOND
        assert ast.nodes[0].label == "Is Valid?"

    def test_parse_stadium_node_wait(self):
        """Stadium ([wait:Xs]) → Wait operation"""
        mermaid = "flowchart TD\n    W([wait:30s])"
        ast = MermaidParser().parse(mermaid)
        assert ast.nodes[0].shape == NodeShape.STADIUM
        assert ast.nodes[0].options.duration == Duration.from_seconds(30)

    def test_parse_stadium_wait_minutes(self):
        """Stadium with minutes duration"""
        mermaid = "flowchart TD\n    W([wait:5m])"
        ast = MermaidParser().parse(mermaid)
        assert ast.nodes[0].options.duration == Duration.from_minutes(5)

    def test_parse_stadium_wait_hours(self):
        """Stadium with hours duration"""
        mermaid = "flowchart TD\n    W([wait:2h])"
        ast = MermaidParser().parse(mermaid)
        assert ast.nodes[0].options.duration == Duration.from_hours(2)

    def test_parse_stadium_wait_days(self):
        """Stadium with days duration"""
        mermaid = "flowchart TD\n    W([wait:1d])"
        ast = MermaidParser().parse(mermaid)
        assert ast.nodes[0].options.duration == Duration.from_days(1)

    def test_parse_circle_node_callback(self):
        """Circle ((callback:name)) → Callback operation"""
        mermaid = "flowchart TD\n    C((callback:approval))"
        ast = MermaidParser().parse(mermaid)
        assert ast.nodes[0].shape == NodeShape.CIRCLE
        assert ast.nodes[0].options.name == "approval"

    def test_parse_circle_callback_with_timeout(self):
        """Callback with timeout configuration"""
        mermaid = "flowchart TD\n    C((callback:approval timeout=10m))"
        ast = MermaidParser().parse(mermaid)
        assert ast.nodes[0].options.timeout == Duration.from_minutes(10)

    def test_parse_circle_callback_with_heartbeat(self):
        """Callback with heartbeat configuration"""
        mermaid = "flowchart TD\n    C((callback:approval timeout=10m heartbeat=60s))"
        ast = MermaidParser().parse(mermaid)
        assert ast.nodes[0].options.heartbeat == Duration.from_seconds(60)

    def test_parse_subroutine_node(self):
        """Subroutine [[label]] → Nested workflow invocation"""
        mermaid = "flowchart TD\n    S[[Process Subworkflow]]"
        ast = MermaidParser().parse(mermaid)
        assert ast.nodes[0].shape == NodeShape.SUBROUTINE

    def test_parse_subroutine_invoke(self):
        """Subroutine with explicit handler name"""
        mermaid = "flowchart TD\n    S[[invoke:other_handler]]"
        ast = MermaidParser().parse(mermaid)
        assert ast.nodes[0].options.handler == "other_handler"

    def test_parse_hexagon_foreach(self):
        """Hexagon {{foreach:items}} → Loop construct"""
        mermaid = "flowchart TD\n    L{{foreach:items}}"
        ast = MermaidParser().parse(mermaid)
        assert ast.nodes[0].shape == NodeShape.HEXAGON
        assert ast.nodes[0].options.loop_type == "foreach"
        assert ast.nodes[0].options.value == "items"

    def test_parse_hexagon_while(self):
        """Hexagon with while loop"""
        mermaid = "flowchart TD\n    L{{while:has_more}}"
        ast = MermaidParser().parse(mermaid)
        assert ast.nodes[0].options.loop_type == "while"

    def test_parse_hexagon_retry(self):
        """Hexagon with retry block"""
        mermaid = "flowchart TD\n    L{{retry:3}}"
        ast = MermaidParser().parse(mermaid)
        assert ast.nodes[0].options.loop_type == "retry"
        assert ast.nodes[0].options.value == "3"
```

#### 1.2 Edge Type Parsing Tests

```python
class TestMermaidEdges:
    """Test parsing of all edge types and labels"""

    def test_parse_solid_edge(self):
        """Solid arrow --> → Sequential execution"""
        mermaid = "flowchart TD\n    A[Step1] --> B[Step2]"
        ast = MermaidParser().parse(mermaid)
        assert ast.edges[0].edge_type == EdgeType.SOLID
        assert ast.edges[0].source == "A"
        assert ast.edges[0].target == "B"

    def test_parse_solid_edge_with_label(self):
        """Solid arrow with label → Conditional branch"""
        mermaid = "flowchart TD\n    A{Check} -->|yes| B[Accept]"
        ast = MermaidParser().parse(mermaid)
        assert ast.edges[0].label == "yes"

    def test_parse_dotted_edge(self):
        """Dotted arrow -.-> → Error/exception path"""
        mermaid = "flowchart TD\n    A[Risky] -.-> E[Handle Error]"
        ast = MermaidParser().parse(mermaid)
        assert ast.edges[0].edge_type == EdgeType.DOTTED

    def test_parse_dotted_edge_with_error_type(self):
        """Dotted arrow with error type label"""
        mermaid = "flowchart TD\n    A[Risky] -.->|ValueError| E[Handle]"
        ast = MermaidParser().parse(mermaid)
        assert ast.edges[0].label == "ValueError"

    def test_parse_thick_edge(self):
        """Thick arrow ==> → Retry path"""
        mermaid = "flowchart TD\n    A[Step] ==> A"
        ast = MermaidParser().parse(mermaid)
        assert ast.edges[0].edge_type == EdgeType.THICK

    def test_parse_multiple_edges_same_source(self):
        """Multiple edges from decision node"""
        mermaid = """flowchart TD
            D{Valid?} -->|yes| A[Accept]
            D -->|no| R[Reject]
        """
        ast = MermaidParser().parse(mermaid)
        assert len(ast.edges) == 2
        assert {e.label for e in ast.edges} == {"yes", "no"}

    def test_parse_edge_label_field_value(self):
        """Edge label with field=value format"""
        mermaid = "flowchart TD\n    D{Check} -->|status=approved| A[Proceed]"
        ast = MermaidParser().parse(mermaid)
        assert ast.edges[0].label == "status=approved"

    def test_parse_edge_to_callback_outcomes(self):
        """Callback node with multiple outcome edges"""
        mermaid = """flowchart TD
            C((callback:approval)) -->|approved| A[Process]
            C -->|rejected| R[Deny]
            C -->|timeout| T[Timeout]
        """
        ast = MermaidParser().parse(mermaid)
        assert len(ast.edges) == 3
```

#### 1.3 Subgraph Parsing Tests

```python
class TestMermaidSubgraphs:
    """Test parsing of subgraphs for parallel, try, transaction blocks"""

    def test_parse_parallel_subgraph(self):
        """Parallel subgraph → Concurrent execution"""
        mermaid = """flowchart TD
            subgraph parallel_tasks [parallel]
                A[Task 1]
                B[Task 2]
                C[Task 3]
            end
        """
        ast = MermaidParser().parse(mermaid)
        assert len(ast.subgraphs) == 1
        assert ast.subgraphs[0].title == "parallel"
        assert len(ast.subgraphs[0].nodes) == 3

    def test_parse_try_subgraph(self):
        """Try subgraph → Exception handling block"""
        mermaid = """flowchart TD
            subgraph try_block [try]
                A[Risky Operation]
            end
            A -.->|error| E[Handle Error]
        """
        ast = MermaidParser().parse(mermaid)
        assert ast.subgraphs[0].title == "try"

    def test_parse_transaction_subgraph(self):
        """Transaction subgraph → Atomic operations with rollback"""
        mermaid = """flowchart TD
            subgraph tx [transaction]
                A[Debit]
                B[Credit]
            end
            tx -.->|rollback| R[Rollback Handler]
        """
        ast = MermaidParser().parse(mermaid)
        assert ast.subgraphs[0].title == "transaction"

    def test_parse_nested_subgraphs(self):
        """Nested subgraphs (parallel inside try)"""
        mermaid = """flowchart TD
            subgraph outer_try [try]
                subgraph inner_parallel [parallel]
                    A[Task 1]
                    B[Task 2]
                end
            end
        """
        ast = MermaidParser().parse(mermaid)
        assert len(ast.subgraphs) >= 1

    def test_parse_subgraph_connections(self):
        """Edges connecting to/from subgraphs"""
        mermaid = """flowchart TD
            Start[Init] --> parallel_block
            subgraph parallel_block [parallel]
                A[Task 1]
                B[Task 2]
            end
            parallel_block --> End[Complete]
        """
        ast = MermaidParser().parse(mermaid)
        # Verify edges connect to subgraph
        subgraph_edges = [e for e in ast.edges if "parallel_block" in (e.source, e.target)]
        assert len(subgraph_edges) == 2
```

#### 1.4 Reserved Node ID Tests

```python
class TestMermaidReservedNodes:
    """Test handling of reserved node IDs"""

    def test_parse_start_node(self):
        """Start node recognized as entry point"""
        mermaid = "flowchart TD\n    Start[Begin] --> A[Step1]"
        ast = MermaidParser().parse(mermaid)
        assert ast.entry_point == "Start"

    def test_parse_end_node(self):
        """End node recognized as terminal"""
        mermaid = "flowchart TD\n    A[Step1] --> End[Complete]"
        ast = MermaidParser().parse(mermaid)
        assert "End" in ast.terminal_nodes

    def test_parse_error_node(self):
        """Error node recognized as error handler"""
        mermaid = "flowchart TD\n    A[Step] -.-> Error[Handle Error]"
        ast = MermaidParser().parse(mermaid)
        assert ast.nodes[-1].is_error_handler

    def test_parse_begin_end_variants(self):
        """Alternative reserved IDs: BEGIN, END"""
        mermaid = "flowchart TD\n    BEGIN[Start] --> A --> END[Done]"
        ast = MermaidParser().parse(mermaid)
        assert ast.entry_point == "BEGIN"
        assert "END" in ast.terminal_nodes
```

#### 1.5 Label Parser Unit Tests

```python
class TestLabelParser:
    """Test label parsing utilities"""

    def test_parse_step_label_simple(self):
        """Simple step label"""
        result = parse_step_label("Process Order")
        assert result.name == "Process Order"
        assert result.options is None

    def test_parse_step_label_with_retry(self):
        """Step label with retry count"""
        result = parse_step_label("Process Order retry=3")
        assert result.name == "Process Order"
        assert result.options.retry == 3

    def test_parse_step_label_full_options(self):
        """Step label with all options"""
        result = parse_step_label("Process retry=3 backoff=exp timeout=30s")
        assert result.options.retry == 3
        assert result.options.backoff == "exponential"
        assert result.options.timeout == Duration.from_seconds(30)

    def test_parse_wait_label_seconds(self):
        """Wait label with seconds"""
        result = parse_wait_label("wait:30s")
        assert result.duration == Duration.from_seconds(30)

    def test_parse_wait_label_minutes(self):
        """Wait label with minutes"""
        result = parse_wait_label("wait:5m")
        assert result.duration == Duration.from_minutes(5)

    def test_parse_wait_label_hours(self):
        """Wait label with hours"""
        result = parse_wait_label("wait:2h")
        assert result.duration == Duration.from_hours(2)

    def test_parse_wait_label_days(self):
        """Wait label with days"""
        result = parse_wait_label("wait:1d")
        assert result.duration == Duration.from_days(1)

    def test_parse_callback_label_simple(self):
        """Simple callback label"""
        result = parse_callback_label("callback:approval")
        assert result.name == "approval"

    def test_parse_callback_label_with_timeout(self):
        """Callback label with timeout"""
        result = parse_callback_label("callback:approval timeout=10m")
        assert result.name == "approval"
        assert result.timeout == Duration.from_minutes(10)

    def test_parse_callback_label_full(self):
        """Callback label with all options"""
        result = parse_callback_label("callback:approval timeout=10m heartbeat=60s")
        assert result.name == "approval"
        assert result.timeout == Duration.from_minutes(10)
        assert result.heartbeat == Duration.from_seconds(60)

    def test_parse_loop_label_foreach(self):
        """Foreach loop label"""
        result = parse_loop_label("foreach:items")
        assert result.loop_type == "foreach"
        assert result.value == "items"

    def test_parse_loop_label_while(self):
        """While loop label"""
        result = parse_loop_label("while:has_more")
        assert result.loop_type == "while"
        assert result.value == "has_more"

    def test_parse_loop_label_retry(self):
        """Retry loop label"""
        result = parse_loop_label("retry:3")
        assert result.loop_type == "retry"
        assert result.value == "3"

    def test_parse_invoke_label(self):
        """Invoke handler label"""
        result = parse_invoke_label("invoke:other_handler")
        assert result.handler == "other_handler"
```

---

### 2. YAML DSL Parser Unit Tests

```python
# tests/parsers/test_yaml_parser.py

class TestYAMLDSLParser:
    """Test YAML DSL parsing"""

    def test_parse_workflow_metadata(self):
        """Parse workflow name, version, description"""
        yaml_content = """
        workflow:
          name: order-processing
          version: "1.0"
          description: Process incoming orders
        steps: []
        """
        workflow = YAMLDSLParser().parse(yaml_content)
        assert workflow.name == "order-processing"
        assert workflow.version == "1.0"
        assert workflow.description == "Process incoming orders"

    def test_parse_step_type_step(self):
        """Parse basic step type"""
        yaml_content = """
        workflow:
          name: test
        steps:
          - id: process
            type: step
            label: Process Order
            next: complete
        """
        workflow = YAMLDSLParser().parse(yaml_content)
        assert workflow.nodes[0].type == NodeType.STEP
        assert workflow.nodes[0].label == "Process Order"

    def test_parse_step_with_retry(self):
        """Parse step with retry configuration"""
        yaml_content = """
        workflow:
          name: test
        steps:
          - id: process
            type: step
            label: Process
            retry: 3
            backoff: exponential
        """
        workflow = YAMLDSLParser().parse(yaml_content)
        assert workflow.nodes[0].options.retry == 3
        assert workflow.nodes[0].options.backoff == "exponential"

    def test_parse_step_with_timeout(self):
        """Parse step with timeout"""
        yaml_content = """
        workflow:
          name: test
        steps:
          - id: process
            type: step
            timeout: 30s
        """
        workflow = YAMLDSLParser().parse(yaml_content)
        assert workflow.nodes[0].options.timeout == Duration.from_seconds(30)

    def test_parse_step_terminal(self):
        """Parse terminal step"""
        yaml_content = """
        workflow:
          name: test
        steps:
          - id: complete
            type: step
            label: Complete
            terminal: true
        """
        workflow = YAMLDSLParser().parse(yaml_content)
        assert workflow.nodes[0].is_terminal

    def test_parse_decision_type(self):
        """Parse decision step with branches"""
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
        """
        workflow = YAMLDSLParser().parse(yaml_content)
        assert workflow.nodes[0].type == NodeType.DECISION
        assert workflow.nodes[0].field == "status"
        assert workflow.nodes[0].branches["approved"] == "process"
        assert workflow.nodes[0].default == "error"

    def test_parse_wait_type(self):
        """Parse wait step"""
        yaml_content = """
        workflow:
          name: test
        steps:
          - id: pause
            type: wait
            duration: 5m
            next: continue
        """
        workflow = YAMLDSLParser().parse(yaml_content)
        assert workflow.nodes[0].type == NodeType.WAIT
        assert workflow.nodes[0].duration == Duration.from_minutes(5)

    def test_parse_callback_type(self):
        """Parse callback step"""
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
        """
        workflow = YAMLDSLParser().parse(yaml_content)
        assert workflow.nodes[0].type == NodeType.CALLBACK
        assert workflow.nodes[0].callback_name == "approval"
        assert workflow.nodes[0].timeout == Duration.from_minutes(10)
        assert workflow.nodes[0].heartbeat == Duration.from_seconds(60)

    def test_parse_callback_with_reject_handler(self):
        """Parse callback with rejection handler"""
        yaml_content = """
        workflow:
          name: test
        steps:
          - id: await_approval
            type: callback
            name: approval
            on_success: process
            on_reject: handle_rejection
        """
        workflow = YAMLDSLParser().parse(yaml_content)
        assert workflow.nodes[0].on_reject == "handle_rejection"

    def test_parse_parallel_type(self):
        """Parse parallel execution step"""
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
        """
        workflow = YAMLDSLParser().parse(yaml_content)
        assert workflow.nodes[0].type == NodeType.PARALLEL
        assert len(workflow.nodes[0].parallel_steps) == 3
        assert workflow.nodes[0].join == "all"

    def test_parse_parallel_join_any(self):
        """Parse parallel with 'any' join strategy"""
        yaml_content = """
        workflow:
          name: test
        steps:
          - id: parallel
            type: parallel
            steps: [a, b, c]
            join: any
        """
        workflow = YAMLDSLParser().parse(yaml_content)
        assert workflow.nodes[0].join == "any"

    def test_parse_loop_type_foreach(self):
        """Parse foreach loop"""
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
        """
        workflow = YAMLDSLParser().parse(yaml_content)
        assert workflow.nodes[0].type == NodeType.LOOP
        assert workflow.nodes[0].loop_over == "items"
        assert workflow.nodes[0].loop_var == "item"

    def test_parse_invoke_type(self):
        """Parse nested workflow invocation"""
        yaml_content = """
        workflow:
          name: test
        steps:
          - id: sub_workflow
            type: invoke
            handler: other_lambda_handler
            next: continue
        """
        workflow = YAMLDSLParser().parse(yaml_content)
        assert workflow.nodes[0].type == NodeType.INVOKE
        assert workflow.nodes[0].handler == "other_lambda_handler"

    def test_parse_transaction_type(self):
        """Parse transaction block with rollback"""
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
        """
        workflow = YAMLDSLParser().parse(yaml_content)
        assert workflow.nodes[0].type == NodeType.TRANSACTION
        assert workflow.nodes[0].on_rollback == "rollback_handler"

    def test_parse_error_handling(self):
        """Parse step with error handlers"""
        yaml_content = """
        workflow:
          name: test
        steps:
          - id: risky
            type: step
            label: Risky Operation
            on_error: generic_handler
            on_error_types:
              ValueError: value_error_handler
              TimeoutError: timeout_handler
        """
        workflow = YAMLDSLParser().parse(yaml_content)
        assert workflow.nodes[0].on_error == "generic_handler"
        assert workflow.nodes[0].on_error_types["ValueError"] == "value_error_handler"

    def test_parse_invalid_yaml_missing_workflow(self):
        """Reject YAML without workflow section"""
        yaml_content = """
        steps:
          - id: step1
            type: step
        """
        with pytest.raises(ValidationError):
            YAMLDSLParser().parse(yaml_content)

    def test_parse_invalid_yaml_missing_step_id(self):
        """Reject step without ID"""
        yaml_content = """
        workflow:
          name: test
        steps:
          - type: step
            label: Missing ID
        """
        with pytest.raises(ValidationError):
            YAMLDSLParser().parse(yaml_content)

    def test_parse_invalid_yaml_unknown_step_type(self):
        """Reject unknown step type"""
        yaml_content = """
        workflow:
          name: test
        steps:
          - id: step1
            type: unknown_type
        """
        with pytest.raises(ValidationError):
            YAMLDSLParser().parse(yaml_content)
```

---

### 3. ASL Parser Unit Tests

```python
# tests/parsers/test_asl_parser.py

class TestASLParser:
    """Test AWS Step Functions ASL parsing"""

    def test_parse_task_state(self):
        """Parse Task state → Step"""
        asl = {
            "StartAt": "Task1",
            "States": {
                "Task1": {
                    "Type": "Task",
                    "Resource": "arn:aws:lambda:us-east-1:123456789:function:test",
                    "End": True
                }
            }
        }
        workflow = ASLParser().parse(json.dumps(asl))
        assert workflow.start_at == "Task1"
        assert workflow.nodes[0].type == NodeType.STEP

    def test_parse_task_state_with_retry(self):
        """Parse Task state with retry policy"""
        asl = {
            "StartAt": "Task1",
            "States": {
                "Task1": {
                    "Type": "Task",
                    "Resource": "arn:aws:lambda:...",
                    "Retry": [{
                        "ErrorEquals": ["States.TaskFailed"],
                        "MaxAttempts": 3,
                        "BackoffRate": 2.0
                    }],
                    "End": True
                }
            }
        }
        workflow = ASLParser().parse(json.dumps(asl))
        assert workflow.nodes[0].options.retry == 3
        assert workflow.nodes[0].options.backoff == "exponential"

    def test_parse_task_state_with_catch(self):
        """Parse Task state with Catch block"""
        asl = {
            "StartAt": "Task1",
            "States": {
                "Task1": {
                    "Type": "Task",
                    "Resource": "arn:aws:lambda:...",
                    "Catch": [{
                        "ErrorEquals": ["States.ALL"],
                        "Next": "ErrorHandler"
                    }],
                    "Next": "Success"
                },
                "ErrorHandler": {"Type": "Fail"},
                "Success": {"Type": "Succeed"}
            }
        }
        workflow = ASLParser().parse(json.dumps(asl))
        assert workflow.nodes[0].on_error == "ErrorHandler"

    def test_parse_choice_state(self):
        """Parse Choice state → Decision"""
        asl = {
            "StartAt": "Choice1",
            "States": {
                "Choice1": {
                    "Type": "Choice",
                    "Choices": [
                        {"Variable": "$.valid", "BooleanEquals": True, "Next": "Accept"}
                    ],
                    "Default": "Reject"
                },
                "Accept": {"Type": "Succeed"},
                "Reject": {"Type": "Fail"}
            }
        }
        workflow = ASLParser().parse(json.dumps(asl))
        assert workflow.nodes[0].type == NodeType.DECISION

    def test_parse_choice_numeric_comparison(self):
        """Parse Choice with numeric comparisons"""
        asl = {
            "StartAt": "Choice1",
            "States": {
                "Choice1": {
                    "Type": "Choice",
                    "Choices": [
                        {"Variable": "$.amount", "NumericGreaterThan": 100, "Next": "HighValue"},
                        {"Variable": "$.amount", "NumericLessThanEquals": 100, "Next": "LowValue"}
                    ],
                    "Default": "Unknown"
                },
                "HighValue": {"Type": "Succeed"},
                "LowValue": {"Type": "Succeed"},
                "Unknown": {"Type": "Fail"}
            }
        }
        workflow = ASLParser().parse(json.dumps(asl))
        # Verify conditions are properly converted

    def test_parse_choice_string_comparison(self):
        """Parse Choice with string comparisons"""
        asl = {
            "StartAt": "Choice1",
            "States": {
                "Choice1": {
                    "Type": "Choice",
                    "Choices": [
                        {"Variable": "$.status", "StringEquals": "approved", "Next": "Process"}
                    ],
                    "Default": "Reject"
                },
                "Process": {"Type": "Succeed"},
                "Reject": {"Type": "Fail"}
            }
        }
        workflow = ASLParser().parse(json.dumps(asl))
        assert "status" in str(workflow.nodes[0].branches)

    def test_parse_choice_and_or_not(self):
        """Parse Choice with And/Or/Not operators"""
        asl = {
            "StartAt": "Choice1",
            "States": {
                "Choice1": {
                    "Type": "Choice",
                    "Choices": [{
                        "And": [
                            {"Variable": "$.valid", "BooleanEquals": True},
                            {"Variable": "$.amount", "NumericGreaterThan": 0}
                        ],
                        "Next": "Process"
                    }],
                    "Default": "Reject"
                },
                "Process": {"Type": "Succeed"},
                "Reject": {"Type": "Fail"}
            }
        }
        workflow = ASLParser().parse(json.dumps(asl))

    def test_parse_wait_state_seconds(self):
        """Parse Wait state with Seconds"""
        asl = {
            "StartAt": "Wait1",
            "States": {
                "Wait1": {
                    "Type": "Wait",
                    "Seconds": 30,
                    "Next": "Continue"
                },
                "Continue": {"Type": "Succeed"}
            }
        }
        workflow = ASLParser().parse(json.dumps(asl))
        assert workflow.nodes[0].type == NodeType.WAIT
        assert workflow.nodes[0].duration == Duration.from_seconds(30)

    def test_parse_wait_state_timestamp(self):
        """Parse Wait state with Timestamp"""
        asl = {
            "StartAt": "Wait1",
            "States": {
                "Wait1": {
                    "Type": "Wait",
                    "Timestamp": "2025-01-01T00:00:00Z",
                    "Next": "Continue"
                },
                "Continue": {"Type": "Succeed"}
            }
        }
        workflow = ASLParser().parse(json.dumps(asl))
        # Timestamp waits converted to appropriate handling

    def test_parse_parallel_state(self):
        """Parse Parallel state → Parallel execution"""
        asl = {
            "StartAt": "Parallel1",
            "States": {
                "Parallel1": {
                    "Type": "Parallel",
                    "Branches": [
                        {"StartAt": "Branch1", "States": {"Branch1": {"Type": "Succeed"}}},
                        {"StartAt": "Branch2", "States": {"Branch2": {"Type": "Succeed"}}}
                    ],
                    "End": True
                }
            }
        }
        workflow = ASLParser().parse(json.dumps(asl))
        assert workflow.nodes[0].type == NodeType.PARALLEL
        assert len(workflow.nodes[0].branches) == 2

    def test_parse_map_state(self):
        """Parse Map state → Loop"""
        asl = {
            "StartAt": "Map1",
            "States": {
                "Map1": {
                    "Type": "Map",
                    "ItemsPath": "$.items",
                    "Iterator": {
                        "StartAt": "ProcessItem",
                        "States": {"ProcessItem": {"Type": "Succeed"}}
                    },
                    "End": True
                }
            }
        }
        workflow = ASLParser().parse(json.dumps(asl))
        assert workflow.nodes[0].type == NodeType.LOOP
        assert workflow.nodes[0].loop_over == "items"

    def test_parse_pass_state(self):
        """Parse Pass state → Pass-through"""
        asl = {
            "StartAt": "Pass1",
            "States": {
                "Pass1": {
                    "Type": "Pass",
                    "Result": {"processed": True},
                    "Next": "Continue"
                },
                "Continue": {"Type": "Succeed"}
            }
        }
        workflow = ASLParser().parse(json.dumps(asl))
        # Pass states may be optimized out or kept

    def test_parse_succeed_state(self):
        """Parse Succeed state → Terminal"""
        asl = {
            "StartAt": "Success",
            "States": {
                "Success": {"Type": "Succeed"}
            }
        }
        workflow = ASLParser().parse(json.dumps(asl))
        assert workflow.nodes[0].is_terminal
        assert workflow.nodes[0].is_success

    def test_parse_fail_state(self):
        """Parse Fail state → Exception"""
        asl = {
            "StartAt": "Fail",
            "States": {
                "Fail": {
                    "Type": "Fail",
                    "Error": "ValidationError",
                    "Cause": "Invalid input"
                }
            }
        }
        workflow = ASLParser().parse(json.dumps(asl))
        assert workflow.nodes[0].is_terminal
        assert workflow.nodes[0].is_failure
        assert workflow.nodes[0].error == "ValidationError"
```

---

### 4. Code Generator Unit Tests

```python
# tests/test_generator.py

class TestCodeGeneratorSteps:
    """Test generation of step functions"""

    def test_generate_simple_step(self):
        """Generate basic @durable_step function"""
        node = StepNode(id="process_order", label="Process Order")
        code = CodeGenerator().generate_step_function(node)
        assert "@durable_step" in code
        assert "def process_order(" in code
        assert "StepContext" in code
        assert "Process Order" in code  # Logger message

    def test_generate_step_with_retry(self):
        """Generate step with retry_count decorator argument"""
        node = StepNode(id="process", label="Process", options=NodeOptions(retry=3))
        code = CodeGenerator().generate_step_function(node)
        assert "@durable_step(retry_count=3)" in code

    def test_generate_step_with_backoff(self):
        """Generate step with backoff configuration"""
        node = StepNode(
            id="process",
            label="Process",
            options=NodeOptions(retry=5, backoff="exponential")
        )
        code = CodeGenerator().generate_step_function(node)
        assert "retry_count=5" in code
        # Backoff configuration in decorator or comments

    def test_generate_step_with_timeout(self):
        """Generate step with timeout configuration"""
        node = StepNode(
            id="process",
            label="Process",
            options=NodeOptions(timeout=Duration.from_seconds(30))
        )
        code = CodeGenerator().generate_step_function(node)
        # Timeout handling in generated code

    def test_generate_step_snake_case_conversion(self):
        """Convert node ID to valid Python function name"""
        node = StepNode(id="ProcessOrder", label="Process Order")
        code = CodeGenerator().generate_step_function(node)
        assert "def process_order(" in code

    def test_generate_step_reserved_word_handling(self):
        """Handle Python reserved words in function names"""
        node = StepNode(id="import", label="Import Data")
        code = CodeGenerator().generate_step_function(node)
        assert "def import_(" in code or "def import_data(" in code


class TestCodeGeneratorHandler:
    """Test generation of handler function"""

    def test_generate_handler_imports(self):
        """Generate correct imports"""
        workflow = Workflow(nodes=[StepNode(id="step1", label="Step 1")])
        code = CodeGenerator().generate(workflow)
        assert "from aws_durable_execution_sdk_python" in code
        assert "Duration" in code
        assert "DurableContext" in code
        assert "StepContext" in code
        assert "durable_step" in code
        assert "durable_execution" in code

    def test_generate_handler_with_callbacks_imports(self):
        """Generate CallbackConfig import when callbacks present"""
        workflow = Workflow(nodes=[
            CallbackNode(id="wait", name="approval")
        ])
        code = CodeGenerator().generate(workflow)
        assert "CallbackConfig" in code

    def test_generate_handler_decorator(self):
        """Generate @durable_execution decorator"""
        workflow = Workflow(nodes=[])
        code = CodeGenerator().generate(workflow)
        assert "@durable_execution" in code

    def test_generate_handler_signature(self):
        """Generate correct handler signature"""
        workflow = Workflow(nodes=[])
        code = CodeGenerator().generate(workflow)
        assert "def lambda_handler(event: dict, context: DurableContext)" in code

    def test_generate_custom_handler_name(self):
        """Generate custom handler name"""
        workflow = Workflow(nodes=[])
        code = CodeGenerator().generate(workflow, handler_name="my_handler")
        assert "def my_handler(event: dict, context: DurableContext)" in code


class TestCodeGeneratorWait:
    """Test generation of wait operations"""

    def test_generate_wait_seconds(self):
        """Generate context.wait() with seconds"""
        node = WaitNode(id="pause", duration=Duration.from_seconds(30))
        code = CodeGenerator().generate_wait_code(node)
        assert "context.wait(Duration.from_seconds(30))" in code

    def test_generate_wait_minutes(self):
        """Generate context.wait() with minutes"""
        node = WaitNode(id="pause", duration=Duration.from_minutes(5))
        code = CodeGenerator().generate_wait_code(node)
        assert "context.wait(Duration.from_minutes(5))" in code

    def test_generate_wait_hours(self):
        """Generate context.wait() with hours"""
        node = WaitNode(id="pause", duration=Duration.from_hours(2))
        code = CodeGenerator().generate_wait_code(node)
        assert "context.wait(Duration.from_hours(2))" in code

    def test_generate_wait_days(self):
        """Generate context.wait() with days"""
        node = WaitNode(id="pause", duration=Duration.from_days(1))
        code = CodeGenerator().generate_wait_code(node)
        assert "context.wait(Duration.from_days(1))" in code


class TestCodeGeneratorCallback:
    """Test generation of callback operations"""

    def test_generate_callback_basic(self):
        """Generate basic callback creation"""
        node = CallbackNode(id="wait", name="approval")
        code = CodeGenerator().generate_callback_code(node)
        assert "context.create_callback" in code
        assert '"approval"' in code

    def test_generate_callback_with_timeout(self):
        """Generate callback with timeout config"""
        node = CallbackNode(
            id="wait",
            name="approval",
            timeout=Duration.from_minutes(10)
        )
        code = CodeGenerator().generate_callback_code(node)
        assert "CallbackConfig" in code
        assert "timeout=Duration.from_minutes(10)" in code

    def test_generate_callback_with_heartbeat(self):
        """Generate callback with heartbeat config"""
        node = CallbackNode(
            id="wait",
            name="approval",
            timeout=Duration.from_minutes(10),
            heartbeat=Duration.from_seconds(60)
        )
        code = CodeGenerator().generate_callback_code(node)
        assert "heartbeat_timeout=Duration.from_seconds(60)" in code

    def test_generate_callback_result_handling(self):
        """Generate callback result retrieval"""
        node = CallbackNode(id="wait", name="approval")
        code = CodeGenerator().generate_callback_code(node)
        assert "callback.result()" in code or ".result()" in code

    def test_generate_callback_timeout_handling(self):
        """Generate callback timeout exception handling"""
        node = CallbackNode(
            id="wait",
            name="approval",
            timeout=Duration.from_minutes(10),
            on_timeout="handle_timeout"
        )
        code = CodeGenerator().generate_callback_code(node)
        assert "except TimeoutError" in code or "TimeoutError" in code


class TestCodeGeneratorDecision:
    """Test generation of conditional branching"""

    def test_generate_decision_if_else(self):
        """Generate if/else from decision node"""
        node = DecisionNode(
            id="check",
            label="Is Valid?",
            branches={"yes": "accept", "no": "reject"}
        )
        code = CodeGenerator().generate_decision_code(node)
        assert "if " in code
        assert "else:" in code

    def test_generate_decision_multi_branch(self):
        """Generate if/elif/else from multi-branch decision"""
        node = DecisionNode(
            id="check",
            label="Check Status",
            field="status",
            branches={
                "approved": "process",
                "rejected": "reject",
                "pending": "wait"
            },
            default="error"
        )
        code = CodeGenerator().generate_decision_code(node)
        assert "elif " in code

    def test_generate_edge_label_yes(self):
        """Generate condition from 'yes' edge label"""
        condition = CodeGenerator().edge_label_to_condition("yes")
        assert "valid" in condition or "True" in condition

    def test_generate_edge_label_no(self):
        """Generate else from 'no' edge label"""
        condition = CodeGenerator().edge_label_to_condition("no")
        assert condition is None or condition == "else"

    def test_generate_edge_label_field_value(self):
        """Generate condition from field=value edge label"""
        condition = CodeGenerator().edge_label_to_condition("status=approved")
        assert 'result.get("status") == "approved"' in condition

    def test_generate_edge_label_field_only(self):
        """Generate condition from field-only edge label"""
        condition = CodeGenerator().edge_label_to_condition("valid")
        assert 'result.get("valid")' in condition


class TestCodeGeneratorParallel:
    """Test generation of parallel execution blocks"""

    def test_generate_parallel_block(self):
        """Generate parallel step execution"""
        subgraph = Subgraph(
            id="parallel_tasks",
            title="parallel",
            nodes=[
                StepNode(id="task1", label="Task 1"),
                StepNode(id="task2", label="Task 2"),
                StepNode(id="task3", label="Task 3"),
            ]
        )
        code = CodeGenerator().generate_parallel_block(subgraph)
        assert "context.step(task1(" in code
        assert "context.step(task2(" in code
        assert "context.step(task3(" in code

    def test_generate_parallel_result_collection(self):
        """Generate collection of parallel results"""
        subgraph = Subgraph(id="parallel", title="parallel", nodes=[...])
        code = CodeGenerator().generate_parallel_block(subgraph)
        # Results should be collected into a list or dict


class TestCodeGeneratorErrorHandling:
    """Test generation of error handling code"""

    def test_generate_try_block(self):
        """Generate try/except from try subgraph"""
        subgraph = Subgraph(
            id="try_block",
            title="try",
            nodes=[StepNode(id="risky", label="Risky Operation")]
        )
        code = CodeGenerator().generate_try_block(subgraph)
        assert "try:" in code

    def test_generate_except_generic(self):
        """Generate generic except clause"""
        node = StepNode(id="risky", label="Risky", on_error="handler")
        code = CodeGenerator().generate_error_handling(node)
        assert "except Exception" in code

    def test_generate_except_typed(self):
        """Generate typed except clause"""
        node = StepNode(
            id="risky",
            label="Risky",
            on_error_types={"ValueError": "value_handler"}
        )
        code = CodeGenerator().generate_error_handling(node)
        assert "except ValueError" in code

    def test_generate_transaction_rollback(self):
        """Generate transaction with rollback handler"""
        subgraph = Subgraph(
            id="tx",
            title="transaction",
            nodes=[...],
            on_rollback="rollback_handler"
        )
        code = CodeGenerator().generate_transaction_block(subgraph)
        # Verify rollback logic is generated


class TestCodeGeneratorLoop:
    """Test generation of loop constructs"""

    def test_generate_foreach_loop(self):
        """Generate for loop from foreach node"""
        node = LoopNode(
            id="process_items",
            loop_type="foreach",
            value="items"
        )
        code = CodeGenerator().generate_loop_code(node)
        assert "for item in" in code
        assert "items" in code

    def test_generate_while_loop(self):
        """Generate while loop from while node"""
        node = LoopNode(
            id="process",
            loop_type="while",
            value="has_more"
        )
        code = CodeGenerator().generate_loop_code(node)
        assert "while " in code

    def test_generate_retry_loop(self):
        """Generate retry loop from retry node"""
        node = LoopNode(id="retry_block", loop_type="retry", value="3")
        code = CodeGenerator().generate_loop_code(node)
        # Verify retry logic with count


class TestCodeGeneratorInvoke:
    """Test generation of nested workflow invocation"""

    def test_generate_invoke_handler(self):
        """Generate invocation of nested handler"""
        node = InvokeNode(id="sub", handler="other_handler")
        code = CodeGenerator().generate_invoke_code(node)
        assert "other_handler(" in code
```

---

### 5. Cross-Format Equivalence Tests

```python
# tests/test_cross_format.py

class TestCrossFormatEquivalence:
    """Verify same workflow produces identical output across formats"""

    @pytest.fixture
    def simple_linear_mermaid(self):
        return """
        flowchart TD
            Start[Receive] --> Process[Process] --> End[Complete]
        """

    @pytest.fixture
    def simple_linear_yaml(self):
        return """
        workflow:
          name: simple-linear
        steps:
          - id: start
            type: step
            label: Receive
            next: process
          - id: process
            type: step
            label: Process
            next: end
          - id: end
            type: step
            label: Complete
            terminal: true
        """

    @pytest.fixture
    def simple_linear_asl(self):
        return json.dumps({
            "StartAt": "Start",
            "States": {
                "Start": {"Type": "Task", "Resource": "...", "Next": "Process"},
                "Process": {"Type": "Task", "Resource": "...", "Next": "End"},
                "End": {"Type": "Succeed"}
            }
        })

    def test_simple_linear_equivalence(
        self, simple_linear_mermaid, simple_linear_yaml, simple_linear_asl
    ):
        """Simple linear workflow produces same output from all formats"""
        mermaid_code = convert(simple_linear_mermaid, format="mermaid")
        yaml_code = convert(simple_linear_yaml, format="yaml")
        asl_code = convert(simple_linear_asl, format="asl")

        # Normalize code (remove whitespace differences, comments)
        assert normalize(mermaid_code) == normalize(yaml_code)
        assert normalize(yaml_code) == normalize(asl_code)

    def test_decision_branch_equivalence(self):
        """Decision branching produces same output"""
        mermaid = """
        flowchart TD
            Check{Valid?} -->|yes| Accept[Accept]
            Check -->|no| Reject[Reject]
        """
        yaml = """
        workflow:
          name: decision
        steps:
          - id: check
            type: decision
            field: valid
            branches:
              "true": accept
              "false": reject
          - id: accept
            type: step
            label: Accept
            terminal: true
          - id: reject
            type: step
            label: Reject
            terminal: true
        """
        assert normalize(convert(mermaid)) == normalize(convert(yaml, format="yaml"))

    def test_wait_pattern_equivalence(self):
        """Wait pattern produces same output"""
        mermaid = "flowchart TD\n    A[Step] --> W([wait:30s]) --> B[Next]"
        yaml = """
        workflow:
          name: wait
        steps:
          - id: a
            type: step
            next: w
          - id: w
            type: wait
            duration: 30s
            next: b
          - id: b
            type: step
            terminal: true
        """
        # Compare generated wait code

    def test_callback_pattern_equivalence(self):
        """Callback pattern produces same output"""
        mermaid = """
        flowchart TD
            S[Send] --> C((callback:approval timeout=10m))
            C -->|approved| P[Process]
            C -->|rejected| R[Reject]
        """
        yaml = """
        workflow:
          name: callback
        steps:
          - id: s
            type: step
            next: c
          - id: c
            type: callback
            name: approval
            timeout: 10m
            on_success: p
            on_reject: r
          - id: p
            type: step
            terminal: true
          - id: r
            type: step
            terminal: true
        """

    def test_parallel_pattern_equivalence(self):
        """Parallel pattern produces same output"""
        mermaid = """
        flowchart TD
            subgraph parallel [parallel]
                A[Task1]
                B[Task2]
            end
            parallel --> Done[Complete]
        """
        yaml = """
        workflow:
          name: parallel
        steps:
          - id: parallel
            type: parallel
            steps: [a, b]
            join: all
            next: done
          - id: a
            type: step
            label: Task1
          - id: b
            type: step
            label: Task2
          - id: done
            type: step
            terminal: true
        """
```

---

### 6. Integration Tests

```python
# tests/test_integration.py

class TestEndToEndConversion:
    """End-to-end conversion tests"""

    def test_convert_mermaid_file(self, tmp_path):
        """Convert Mermaid file to Python"""
        input_file = tmp_path / "workflow.mmd"
        input_file.write_text("""
        flowchart TD
            Start[Begin] --> Process[Process] --> End[Done]
        """)

        output_file = tmp_path / "workflow.py"
        result = convert_file(input_file, output_file)

        assert output_file.exists()
        assert "@durable_execution" in output_file.read_text()

    def test_convert_yaml_file(self, tmp_path):
        """Convert YAML file to Python"""
        input_file = tmp_path / "workflow.yaml"
        input_file.write_text("""
        workflow:
          name: test
        steps:
          - id: start
            type: step
            terminal: true
        """)

        output_file = tmp_path / "workflow.py"
        result = convert_file(input_file, output_file)

        assert output_file.exists()

    def test_convert_asl_file(self, tmp_path):
        """Convert ASL file to Python"""
        input_file = tmp_path / "workflow.asl.json"
        input_file.write_text(json.dumps({
            "StartAt": "Start",
            "States": {"Start": {"Type": "Succeed"}}
        }))

        output_file = tmp_path / "workflow.py"
        result = convert_file(input_file, output_file)

        assert output_file.exists()


class TestGeneratedCodeValidity:
    """Verify generated code is valid Python"""

    def test_generated_code_parses(self):
        """Generated code can be parsed by ast module"""
        workflow = create_complex_workflow()
        code = CodeGenerator().generate(workflow)

        # Should not raise SyntaxError
        ast.parse(code)

    def test_generated_code_compiles(self):
        """Generated code can be compiled"""
        workflow = create_complex_workflow()
        code = CodeGenerator().generate(workflow)

        # Should not raise exception
        compile(code, "<generated>", "exec")

    def test_generated_code_imports(self, tmp_path):
        """Generated code can be imported (mocked SDK)"""
        workflow = create_complex_workflow()
        code = CodeGenerator().generate(workflow)

        # Write to temp file
        module_file = tmp_path / "generated_workflow.py"
        module_file.write_text(code)

        # Mock the SDK imports and try to import
        with mock_durable_sdk():
            import_module_from_path(module_file)

    def test_generated_code_structure(self):
        """Generated code has expected structure"""
        workflow = Workflow(nodes=[
            StepNode(id="a", label="A"),
            StepNode(id="b", label="B"),
        ])
        code = CodeGenerator().generate(workflow)

        # Verify structure
        assert code.index("@durable_step") < code.index("@durable_execution")
        assert "def lambda_handler" in code
        assert "return" in code


class TestComplexWorkflowConversion:
    """Test conversion of complex real-world workflows"""

    def test_order_processing_workflow(self):
        """Complete order processing workflow"""
        mermaid = """
        flowchart TD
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
        code = convert(mermaid, format="mermaid")

        # Verify all steps present
        assert "receive_order" in code
        assert "validate_order" in code or "validate" in code
        assert "process_payment" in code
        assert "ship_order" in code
        assert "reject_order" in code

        # Verify retry configuration
        assert "retry_count=3" in code

        # Verify wait
        assert "Duration.from_seconds(5)" in code

        # Verify decision logic
        assert "if " in code

    def test_callback_approval_workflow(self):
        """Workflow with external callback approval"""
        mermaid = """
        flowchart TD
            Start[Submit]
            Start --> Send[Send for Approval]
            Send --> Wait((callback:approval timeout=10m heartbeat=60s))
            Wait -->|approved| Process[Process]
            Wait -->|rejected| Deny[Deny]
            Wait -->|timeout| Timeout[Timeout Handler]
            Process --> End[Complete]
            Deny --> End
            Timeout --> End
        """
        code = convert(mermaid, format="mermaid")

        # Verify callback creation
        assert "create_callback" in code
        assert '"approval"' in code
        assert "Duration.from_minutes(10)" in code
        assert "Duration.from_seconds(60)" in code

        # Verify timeout handling
        assert "TimeoutError" in code

    def test_parallel_with_error_handling(self):
        """Workflow with parallel execution and error handling"""
        mermaid = """
        flowchart TD
            Init[Initialize]
            Init --> Fork
            subgraph parallel [parallel]
                A[Task 1]
                B[Task 2]
            end
            Fork --> parallel
            parallel --> Join{All OK?}
            Join -->|yes| Done[Complete]
            Join -->|no| Fail[Handle Failure]
            A -.->|error| ErrA[Handle A Error]
            B -.->|error| ErrB[Handle B Error]
            ErrA --> Fail
            ErrB --> Fail
            Done --> End
            Fail --> End
        """
        code = convert(mermaid, format="mermaid")

        # Verify parallel execution
        assert "task_1" in code or "task1" in code
        assert "task_2" in code or "task2" in code

        # Verify error handling
        assert "except " in code or "try:" in code
```

---

### 7. AWS Deployment Tests

These tests require actual AWS deployment. Run with `--run-aws` flag.

```python
# tests/test_aws_deployment.py

import boto3
import pytest

# Configuration for AWS testing
AWS_PROFILE = "adfs"
AWS_REGION = "us-east-2"

@pytest.fixture(scope="module")
def aws_session():
    """Create boto3 session with adfs profile"""
    return boto3.Session(profile_name=AWS_PROFILE, region_name=AWS_REGION)

@pytest.fixture(scope="module")
def lambda_client(aws_session):
    """Get Lambda client"""
    return aws_session.client("lambda")

@pytest.mark.aws
class TestAWSDeployment:
    """Test generated code deploys and runs on AWS Lambda"""

    def test_simple_workflow_deployment(self, lambda_client, tmp_path):
        """Deploy simple workflow and verify execution"""
        # Generate code
        mermaid = """
        flowchart TD
            Start[Process Input] --> End[Return Result]
        """
        code = convert(mermaid, format="mermaid")

        # Package and deploy
        function_name = f"test-durable-{uuid.uuid4().hex[:8]}"
        deploy_lambda(lambda_client, function_name, code, tmp_path)

        try:
            # Invoke function
            response = lambda_client.invoke(
                FunctionName=function_name,
                Payload=json.dumps({"test": "data"})
            )
            result = json.loads(response["Payload"].read())

            assert response["StatusCode"] == 200
            assert result["statusCode"] == 200

        finally:
            # Cleanup
            lambda_client.delete_function(FunctionName=function_name)

    def test_wait_operation_deployment(self, lambda_client, tmp_path):
        """Deploy workflow with wait and verify pause"""
        mermaid = """
        flowchart TD
            A[Start] --> W([wait:2s]) --> B[End]
        """
        code = convert(mermaid, format="mermaid")

        function_name = f"test-wait-{uuid.uuid4().hex[:8]}"
        deploy_lambda(lambda_client, function_name, code, tmp_path)

        try:
            start_time = time.time()
            response = lambda_client.invoke(
                FunctionName=function_name,
                Payload=json.dumps({})
            )
            elapsed = time.time() - start_time

            # Should take at least 2 seconds due to wait
            assert elapsed >= 2.0
            assert response["StatusCode"] == 200

        finally:
            lambda_client.delete_function(FunctionName=function_name)

    def test_callback_operation_deployment(self, lambda_client, tmp_path):
        """Deploy workflow with callback and test callback mechanism"""
        mermaid = """
        flowchart TD
            S[Start] --> C((callback:test_callback timeout=30s))
            C -->|success| E[End]
            C -->|timeout| T[Timeout]
        """
        code = convert(mermaid, format="mermaid")

        function_name = f"test-callback-{uuid.uuid4().hex[:8]}"
        deploy_lambda(lambda_client, function_name, code, tmp_path)

        try:
            # Start execution asynchronously
            response = lambda_client.invoke(
                FunctionName=function_name,
                InvocationType="Event",  # Async
                Payload=json.dumps({})
            )

            # Get callback ID and send callback response
            # (This tests the full callback flow)
            # Note: Requires additional setup for callback endpoint

        finally:
            lambda_client.delete_function(FunctionName=function_name)

    def test_retry_configuration_deployment(self, lambda_client, tmp_path):
        """Deploy workflow with retry and verify retry behavior"""
        mermaid = """
        flowchart TD
            A[Failing Step retry=3] --> B[Success]
        """
        code = convert(mermaid, format="mermaid")

        function_name = f"test-retry-{uuid.uuid4().hex[:8]}"
        # Modify generated step to fail first 2 times
        code = inject_failure_logic(code, fail_count=2)

        deploy_lambda(lambda_client, function_name, code, tmp_path)

        try:
            response = lambda_client.invoke(
                FunctionName=function_name,
                Payload=json.dumps({})
            )
            result = json.loads(response["Payload"].read())

            # Should succeed after retries
            assert result["statusCode"] == 200
            # Verify retries occurred (check logs or result)

        finally:
            lambda_client.delete_function(FunctionName=function_name)

    def test_decision_branch_deployment(self, lambda_client, tmp_path):
        """Deploy workflow with decision and test both branches"""
        mermaid = """
        flowchart TD
            Check{Is Valid?} -->|yes| Accept[Accept]
            Check -->|no| Reject[Reject]
        """
        code = convert(mermaid, format="mermaid")

        function_name = f"test-decision-{uuid.uuid4().hex[:8]}"
        deploy_lambda(lambda_client, function_name, code, tmp_path)

        try:
            # Test "yes" branch
            response = lambda_client.invoke(
                FunctionName=function_name,
                Payload=json.dumps({"valid": True})
            )
            result = json.loads(response["Payload"].read())
            assert "accept" in str(result).lower()

            # Test "no" branch
            response = lambda_client.invoke(
                FunctionName=function_name,
                Payload=json.dumps({"valid": False})
            )
            result = json.loads(response["Payload"].read())
            assert "reject" in str(result).lower()

        finally:
            lambda_client.delete_function(FunctionName=function_name)

    def test_parallel_execution_deployment(self, lambda_client, tmp_path):
        """Deploy workflow with parallel execution"""
        mermaid = """
        flowchart TD
            subgraph parallel [parallel]
                A[Task A]
                B[Task B]
            end
            parallel --> Done[Complete]
        """
        code = convert(mermaid, format="mermaid")

        function_name = f"test-parallel-{uuid.uuid4().hex[:8]}"
        deploy_lambda(lambda_client, function_name, code, tmp_path)

        try:
            response = lambda_client.invoke(
                FunctionName=function_name,
                Payload=json.dumps({})
            )
            result = json.loads(response["Payload"].read())

            # Verify both parallel tasks completed
            assert response["StatusCode"] == 200

        finally:
            lambda_client.delete_function(FunctionName=function_name)

    def test_error_handling_deployment(self, lambda_client, tmp_path):
        """Deploy workflow with error handling"""
        mermaid = """
        flowchart TD
            subgraph try_block [try]
                A[Risky Operation]
            end
            A -.->|error| E[Handle Error]
            A --> S[Success]
        """
        code = convert(mermaid, format="mermaid")
        code = inject_failure_logic(code, step="risky_operation", always_fail=True)

        function_name = f"test-error-{uuid.uuid4().hex[:8]}"
        deploy_lambda(lambda_client, function_name, code, tmp_path)

        try:
            response = lambda_client.invoke(
                FunctionName=function_name,
                Payload=json.dumps({})
            )
            result = json.loads(response["Payload"].read())

            # Should hit error handler, not fail completely
            assert response["StatusCode"] == 200
            assert "error" in str(result).lower()

        finally:
            lambda_client.delete_function(FunctionName=function_name)

    def test_durable_execution_replay(self, lambda_client, tmp_path):
        """Test durable execution survives Lambda timeout/restart"""
        mermaid = """
        flowchart TD
            A[Step 1] --> W([wait:5s]) --> B[Step 2] --> C[Step 3]
        """
        code = convert(mermaid, format="mermaid")

        function_name = f"test-replay-{uuid.uuid4().hex[:8]}"
        # Deploy with 3 second timeout (less than total execution)
        deploy_lambda(
            lambda_client,
            function_name,
            code,
            tmp_path,
            timeout=3
        )

        try:
            # Execute - should timeout but durable execution continues
            response = lambda_client.invoke(
                FunctionName=function_name,
                Payload=json.dumps({})
            )

            # Wait for completion via durable execution replay
            time.sleep(10)

            # Verify final state (check DynamoDB or CloudWatch)
            # Durable execution should have completed all steps

        finally:
            lambda_client.delete_function(FunctionName=function_name)


def deploy_lambda(lambda_client, function_name, code, tmp_path, timeout=30):
    """Helper to package and deploy Lambda function"""
    import zipfile

    # Create deployment package
    zip_path = tmp_path / "deployment.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("lambda_function.py", code)
        # Add SDK dependency (would be a layer in production)

    # Create function
    with open(zip_path, "rb") as f:
        lambda_client.create_function(
            FunctionName=function_name,
            Runtime="python3.11",
            Handler="lambda_function.lambda_handler",
            Role="arn:aws:iam::ACCOUNT:role/lambda-execution-role",
            Code={"ZipFile": f.read()},
            Timeout=timeout,
            # Add durable execution layer
        )

    # Wait for function to be active
    waiter = lambda_client.get_waiter("function_active")
    waiter.wait(FunctionName=function_name)
```

---

### 8. CLI Tests

```python
# tests/test_cli.py

from click.testing import CliRunner
from durable_lambda.cli import main

class TestCLI:
    """Test command-line interface"""

    @pytest.fixture
    def runner(self):
        return CliRunner()

    def test_convert_mermaid_stdout(self, runner, tmp_path):
        """Convert Mermaid file to stdout"""
        input_file = tmp_path / "workflow.mmd"
        input_file.write_text("flowchart TD\n    A[Step] --> B[Done]")

        result = runner.invoke(main, ["convert", str(input_file)])

        assert result.exit_code == 0
        assert "@durable_execution" in result.output

    def test_convert_mermaid_to_file(self, runner, tmp_path):
        """Convert Mermaid file to output file"""
        input_file = tmp_path / "workflow.mmd"
        input_file.write_text("flowchart TD\n    A[Step]")
        output_file = tmp_path / "output.py"

        result = runner.invoke(
            main,
            ["convert", str(input_file), "-o", str(output_file)]
        )

        assert result.exit_code == 0
        assert output_file.exists()

    def test_convert_yaml_auto_detect(self, runner, tmp_path):
        """Auto-detect YAML format from extension"""
        input_file = tmp_path / "workflow.yaml"
        input_file.write_text("workflow:\n  name: test\nsteps: []")

        result = runner.invoke(main, ["convert", str(input_file)])

        assert result.exit_code == 0

    def test_convert_explicit_format(self, runner, tmp_path):
        """Explicitly specify input format"""
        input_file = tmp_path / "workflow.txt"
        input_file.write_text("flowchart TD\n    A[Step]")

        result = runner.invoke(
            main,
            ["convert", str(input_file), "--format", "mermaid"]
        )

        assert result.exit_code == 0

    def test_convert_custom_handler_name(self, runner, tmp_path):
        """Use custom handler function name"""
        input_file = tmp_path / "workflow.mmd"
        input_file.write_text("flowchart TD\n    A[Step]")

        result = runner.invoke(
            main,
            ["convert", str(input_file), "--handler-name", "my_handler"]
        )

        assert result.exit_code == 0
        assert "def my_handler(" in result.output

    def test_validate_command(self, runner, tmp_path):
        """Validate workflow without generating"""
        input_file = tmp_path / "workflow.mmd"
        input_file.write_text("flowchart TD\n    A[Step] --> B[Done]")

        result = runner.invoke(main, ["validate", str(input_file)])

        assert result.exit_code == 0
        assert "valid" in result.output.lower()

    def test_validate_invalid_workflow(self, runner, tmp_path):
        """Validate catches invalid workflow"""
        input_file = tmp_path / "workflow.mmd"
        input_file.write_text("flowchart TD\n    invalid syntax [[[")

        result = runner.invoke(main, ["validate", str(input_file)])

        assert result.exit_code != 0
        assert "error" in result.output.lower()

    def test_dry_run(self, runner, tmp_path):
        """Dry run shows output without writing"""
        input_file = tmp_path / "workflow.mmd"
        input_file.write_text("flowchart TD\n    A[Step]")
        output_file = tmp_path / "output.py"

        result = runner.invoke(
            main,
            ["convert", str(input_file), "-o", str(output_file), "--dry-run"]
        )

        assert result.exit_code == 0
        assert not output_file.exists()
        assert "@durable_execution" in result.output

    def test_verbose_output(self, runner, tmp_path):
        """Verbose mode shows additional info"""
        input_file = tmp_path / "workflow.mmd"
        input_file.write_text("flowchart TD\n    A[Step] --> B[Done]")

        result = runner.invoke(
            main,
            ["convert", str(input_file), "--verbose"]
        )

        assert result.exit_code == 0
        # Verbose output includes parsing info
        assert "parsing" in result.output.lower() or "nodes" in result.output.lower()

    def test_include_tests_flag(self, runner, tmp_path):
        """Generate test stubs with --include-tests"""
        input_file = tmp_path / "workflow.mmd"
        input_file.write_text("flowchart TD\n    A[Step]")
        output_dir = tmp_path / "output"
        output_dir.mkdir()

        result = runner.invoke(
            main,
            ["convert", str(input_file), "-o", str(output_dir / "workflow.py"), "--include-tests"]
        )

        assert result.exit_code == 0
        # Test file should be generated
        assert (output_dir / "test_workflow.py").exists() or "pytest" in result.output

    def test_file_not_found(self, runner):
        """Error when input file doesn't exist"""
        result = runner.invoke(main, ["convert", "nonexistent.mmd"])

        assert result.exit_code != 0
        assert "not found" in result.output.lower() or "error" in result.output.lower()

    def test_unknown_format(self, runner, tmp_path):
        """Error on unknown file format"""
        input_file = tmp_path / "workflow.xyz"
        input_file.write_text("some content")

        result = runner.invoke(main, ["convert", str(input_file)])

        assert result.exit_code != 0
        assert "format" in result.output.lower()
```

---

### 9. Test Fixtures

#### 9.1 Mermaid Fixtures

```
tests/fixtures/mermaid/
├── simple_linear.mmd           # A --> B --> C
├── single_decision.mmd         # A --> D{?} -->|yes| B -->|no| C
├── multi_decision.mmd          # Decision with 3+ branches
├── wait_seconds.mmd            # ([wait:30s])
├── wait_minutes.mmd            # ([wait:5m])
├── wait_hours.mmd              # ([wait:2h])
├── callback_basic.mmd          # ((callback:name))
├── callback_timeout.mmd        # ((callback:name timeout=10m))
├── callback_heartbeat.mmd      # ((callback:name timeout=10m heartbeat=60s))
├── callback_outcomes.mmd       # Callback with approved/rejected/timeout edges
├── step_retry.mmd              # [Step retry=3]
├── step_backoff.mmd            # [Step retry=3 backoff=exp]
├── step_timeout.mmd            # [Step timeout=30s]
├── parallel_basic.mmd          # subgraph parallel [...] end
├── parallel_nested.mmd         # Parallel inside try
├── try_catch.mmd               # subgraph try [...] end + -.-> error
├── try_typed_error.mmd         # -.->|ValueError| handler
├── transaction.mmd             # subgraph transaction [...] end
├── loop_foreach.mmd            # {{foreach:items}}
├── loop_while.mmd              # {{while:condition}}
├── loop_retry.mmd              # {{retry:3}}
├── invoke_nested.mmd           # [[invoke:handler]]
├── complex_order.mmd           # Full order processing workflow
├── complex_approval.mmd        # Full approval workflow with callback
└── complex_parallel_error.mmd  # Parallel with error handling
```

#### 9.2 YAML Fixtures

```
tests/fixtures/yaml/
├── simple_linear.yaml
├── single_decision.yaml
├── multi_decision.yaml
├── wait_all_durations.yaml
├── callback_basic.yaml
├── callback_full_config.yaml
├── step_retry_backoff.yaml
├── parallel_basic.yaml
├── parallel_join_any.yaml
├── loop_foreach.yaml
├── loop_while.yaml
├── transaction_rollback.yaml
├── error_handling_typed.yaml
├── invoke_nested.yaml
├── complex_order.yaml
└── complex_approval.yaml
```

#### 9.3 ASL Fixtures

```
tests/fixtures/asl/
├── simple_linear.asl.json
├── choice_boolean.asl.json
├── choice_numeric.asl.json
├── choice_string.asl.json
├── choice_compound.asl.json      # And/Or/Not
├── wait_seconds.asl.json
├── wait_timestamp.asl.json
├── task_retry.asl.json
├── task_catch.asl.json
├── parallel_basic.asl.json
├── parallel_branches.asl.json
├── map_basic.asl.json
├── pass_state.asl.json
├── succeed_fail.asl.json
└── complex_workflow.asl.json
```

#### 9.4 Expected Output Fixtures

```
tests/fixtures/expected/
├── simple_linear.py
├── single_decision.py
├── wait_pattern.py
├── callback_pattern.py
├── callback_full.py
├── step_retry.py
├── parallel_block.py
├── try_catch.py
├── transaction.py
├── loop_foreach.py
├── complex_order.py
└── complex_approval.py
```

---

### Test Coverage Requirements

| Component | Minimum Coverage |
|-----------|------------------|
| Mermaid Parser | 95% |
| YAML Parser | 95% |
| ASL Parser | 90% |
| Code Generator | 95% |
| CLI | 90% |
| Graph Analyzer | 90% |
| Label Parser | 100% |
| **Overall** | **92%** |

### Running Tests

```bash
# Run all unit tests
pytest tests/ -v

# Run with coverage
pytest tests/ --cov=durable_lambda --cov-report=html

# Run only parser tests
pytest tests/parsers/ -v

# Run only generator tests
pytest tests/test_generator.py -v

# Run AWS deployment tests (requires credentials)
AWS_PROFILE=adfs AWS_REGION=us-east-2 pytest tests/test_aws_deployment.py -v --run-aws

# Run cross-format equivalence tests
pytest tests/test_cross_format.py -v

# Run CLI tests
pytest tests/test_cli.py -v
```

---

## Technical Considerations

### Determinism Requirement
AWS Durable Lambda requires deterministic code for replay. The generator must:
- Not generate random values in steps
- Use `context.step()` for any non-deterministic operations
- Document this constraint for users

### Node Naming Conventions
- Node IDs become Python function names
- Must convert to valid Python identifiers
- Handle conflicts with reserved words

### Error Handling
- Invalid Mermaid syntax → Clear error messages with line numbers
- Unsupported features → Warnings with workarounds
- Cyclic graphs → Warn user (may need loop constructs)

### Edge Cases
- Multiple entry points → Generate multiple handlers or error
- Orphan nodes → Warn and exclude
- Self-referencing edges → Handle as loops

---

## Dependencies

```toml
[project]
name = "durable-lambda-converter"
version = "0.1.0"
description = "Convert workflow definitions to AWS Durable Lambda Python code"
requires-python = ">=3.10"
dependencies = [
    "lark>=1.1.0",           # Mermaid grammar parsing
    "pyyaml>=6.0.0",         # YAML DSL parsing
    "jsonschema>=4.0.0",     # Schema validation for YAML/ASL
    "jinja2>=3.1.0",         # Code generation templates
    "click>=8.0.0",          # CLI framework
    "networkx>=3.0",         # Graph analysis
    "rich>=13.0.0",          # CLI output formatting
]

[project.optional-dependencies]
dev = [
    "pytest>=7.0.0",
    "pytest-cov>=4.0.0",
    "black>=23.0.0",
    "ruff>=0.1.0",
    "mypy>=1.0.0",
]

[project.scripts]
durable-lambda = "durable_lambda.cli:main"
```

---

## Future Enhancements

1. **Two-way sync**: Generate Mermaid from existing durable lambda code
2. **AWS SAM/CDK integration**: Generate deployment templates
3. **Step implementation hints**: Parse comments in Mermaid for step logic
4. **Visualization**: Real-time preview of generated workflow
5. **IDE plugin**: VS Code extension for live conversion
6. **Validation against deployed lambdas**: Compare generated code with deployed functions

---

## References

- [AWS Lambda Durable Functions Documentation](https://docs.aws.amazon.com/lambda/latest/dg/durable-functions.html)
- [Mermaid Flowchart Syntax](https://docs.mermaidchart.com/mermaid-oss/syntax/flowchart.html)
- [AWS Durable Execution SDK (Python)](https://docs.aws.amazon.com/lambda/latest/dg/durable-getting-started.html)
