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

### Phase 8: Testing

1. **Unit tests for Mermaid parser**
   - Test node shape parsing (all 6 shapes)
   - Test edge type parsing (solid, dotted, thick)
   - Test edge label parsing
   - Test subgraph parsing with titles
   - Test label option parsing (retry, timeout, etc.)

   ```python
   def test_parse_wait_label():
       assert parse_wait_label("wait:30s") == WaitConfig(Duration.from_seconds(30))
       assert parse_wait_label("wait:5m") == WaitConfig(Duration.from_minutes(5))
       assert parse_wait_label("wait:2h") == WaitConfig(Duration.from_hours(2))

   def test_parse_callback_label():
       result = parse_callback_label("callback:approval timeout=5m heartbeat=60s")
       assert result.name == "approval"
       assert result.timeout == Duration.from_minutes(5)
       assert result.heartbeat == Duration.from_seconds(60)
   ```

2. **Unit tests for YAML DSL parser**
   ```python
   def test_parse_yaml_step():
       yaml_content = """
       workflow:
         name: test
       steps:
         - id: step1
           type: step
           label: Test Step
           retry: 3
       """
       workflow = YAMLDSLParser().parse(yaml_content)
       assert workflow.nodes[0].id == "step1"
       assert workflow.nodes[0].retry == 3

   def test_parse_yaml_decision():
       yaml_content = """
       workflow:
         name: test
       steps:
         - id: check
           type: decision
           field: status
           branches:
             "approved": next_step
             "rejected": error_step
       """
       workflow = YAMLDSLParser().parse(yaml_content)
       assert len(workflow.nodes[0].branches) == 2
   ```

3. **Unit tests for ASL parser**
   ```python
   def test_parse_asl_task():
       asl_content = json.dumps({
           "StartAt": "Task1",
           "States": {
               "Task1": {
                   "Type": "Task",
                   "Resource": "arn:aws:lambda:...",
                   "End": True
               }
           }
       })
       workflow = ASLParser().parse(asl_content)
       assert workflow.start_at == "Task1"
       assert workflow.nodes[0].type == NodeType.STEP

   def test_parse_asl_choice():
       asl_content = json.dumps({
           "StartAt": "Choice1",
           "States": {
               "Choice1": {
                   "Type": "Choice",
                   "Choices": [
                       {"Variable": "$.valid", "BooleanEquals": True, "Next": "Success"}
                   ],
                   "Default": "Fail"
               },
               "Success": {"Type": "Succeed"},
               "Fail": {"Type": "Fail"}
           }
       })
       workflow = ASLParser().parse(asl_content)
       assert workflow.nodes[0].type == NodeType.DECISION
   ```

4. **Unit tests for generator**
   - Test step function generation with options
   - Test conditional generation from decision nodes
   - Test wait code generation
   - Test callback code generation
   - Test parallel block generation
   - Test try/except block generation
   - Test edge label to condition mapping

5. **Cross-format equivalence tests**
   ```python
   def test_mermaid_yaml_equivalence():
       """Same workflow in both formats should produce identical output"""
       mermaid_workflow = MermaidParser().parse(MERMAID_FIXTURE)
       yaml_workflow = YAMLDSLParser().parse(YAML_FIXTURE)

       mermaid_output = CodeGenerator().generate(mermaid_workflow)
       yaml_output = CodeGenerator().generate(yaml_workflow)

       # Normalize and compare
       assert normalize_code(mermaid_output) == normalize_code(yaml_output)
   ```

6. **Integration tests**
   - End-to-end conversion tests for all formats
   - Validate generated code is syntactically correct (ast.parse)
   - Validate generated code imports successfully
   - Validate generated code structure matches expected patterns

7. **Test fixtures structure**
   ```
   fixtures/
   ├── mermaid/
   │   ├── simple_linear.mmd
   │   ├── single_decision.mmd
   │   ├── wait_pattern.mmd
   │   ├── callback_pattern.mmd
   │   ├── parallel_block.mmd
   │   └── complex_workflow.mmd
   ├── yaml/
   │   ├── simple_linear.yaml
   │   ├── single_decision.yaml
   │   ├── wait_pattern.yaml
   │   ├── callback_pattern.yaml
   │   ├── parallel_block.yaml
   │   └── complex_workflow.yaml
   ├── asl/
   │   ├── simple_linear.asl.json
   │   ├── single_decision.asl.json
   │   ├── wait_pattern.asl.json
   │   └── parallel_block.asl.json
   └── expected/
       ├── simple_linear.py
       ├── single_decision.py
       ├── wait_pattern.py
       ├── callback_pattern.py
       ├── parallel_block.py
       └── complex_workflow.py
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
