# AWS Durable Lambda SDK Features Guide

This guide covers all AWS Durable Lambda SDK features supported by the converter, with examples in all input formats.

## Table of Contents

1. [Durable Steps](#durable-steps)
2. [Timed Waits](#timed-waits)
3. [Callbacks](#callbacks)
4. [Retry Configuration](#retry-configuration)
5. [Error Handling](#error-handling)
6. [Decision/Branching](#decisionbranching)
7. [Parallel Execution](#parallel-execution)
8. [Loop Constructs](#loop-constructs)
9. [Nested Workflows](#nested-workflows)
10. [Transactions](#transactions)

---

## Durable Steps

The `@durable_step` decorator creates checkpointed functions that survive Lambda restarts.

### Generated Code

```python
from aws_durable_execution_sdk_python.context import (
    DurableContext,
    StepContext,
    durable_step,
)

@durable_step
def process_order(step_context: StepContext, data: dict) -> dict:
    """Execute step: Process Order."""
    step_context.logger.info("Process Order")
    # Your business logic here
    return data
```

### Mermaid Format

```mermaid
flowchart TD
    A[Process Order]
```

### YAML DSL Format

```yaml
steps:
  - id: process_order
    type: step
    label: Process Order
    next: next_step
```

### ASL Format

```json
{
  "ProcessOrder": {
    "Type": "Task",
    "Resource": "arn:aws:lambda:region:account:function:process-order",
    "Next": "NextStep"
  }
}
```

---

## Timed Waits

The `context.wait()` function pauses execution without compute cost.

### Generated Code

```python
from aws_durable_execution_sdk_python.config import Duration

# Wait 30 seconds
context.wait(Duration.from_seconds(30))

# Wait 5 minutes
context.wait(Duration.from_minutes(5))

# Wait 2 hours
context.wait(Duration.from_hours(2))

# Wait 1 day
context.wait(Duration.from_days(1))
```

### Duration Units

| Unit | Method | Example |
|------|--------|---------|
| Seconds | `Duration.from_seconds(n)` | `Duration.from_seconds(30)` |
| Minutes | `Duration.from_minutes(n)` | `Duration.from_minutes(5)` |
| Hours | `Duration.from_hours(n)` | `Duration.from_hours(2)` |
| Days | `Duration.from_days(n)` | `Duration.from_days(1)` |

### Mermaid Format

```mermaid
flowchart TD
    W1([wait:30s])
    W2([wait:5m])
    W3([wait:2h])
    W4([wait:1d])
```

### YAML DSL Format

```yaml
steps:
  - id: wait_30s
    type: wait
    duration: 30s
    next: next_step

  - id: wait_5m
    type: wait
    duration: 5m
    next: next_step

  - id: wait_2h
    type: wait
    duration: 2h
    next: next_step

  - id: wait_1d
    type: wait
    duration: 1d
    next: next_step
```

### ASL Format

```json
{
  "Wait30Seconds": {
    "Type": "Wait",
    "Seconds": 30,
    "Next": "NextStep"
  }
}
```

---

## Callbacks

The `context.create_callback()` function creates a callback for external input.

### Generated Code

```python
from aws_durable_execution_sdk_python.config import Duration, CallbackConfig

# Basic callback
callback = context.create_callback("approval")
callback_result = callback.result()

# Callback with timeout
callback_config = CallbackConfig(
    timeout=Duration.from_minutes(10),
)
callback = context.create_callback("payment", config=callback_config)

# Callback with timeout and heartbeat
callback_config = CallbackConfig(
    timeout=Duration.from_hours(24),
    heartbeat_timeout=Duration.from_hours(1),
)
callback = context.create_callback("review", config=callback_config)

# Handle callback result with timeout
try:
    callback_result = callback.result()
    if callback_result.get("approved", True):
        # Handle approval
        pass
    else:
        # Handle rejection
        pass
except TimeoutError:
    # Handle timeout
    pass
```

### Callback Config Options

| Option | Description |
|--------|-------------|
| `timeout` | Maximum time to wait for callback |
| `heartbeat_timeout` | Interval for heartbeat signals |

### Mermaid Format

```mermaid
flowchart TD
    %% Basic callback
    C1((callback:approval))

    %% Callback with timeout
    C2((callback:payment timeout=10m))

    %% Callback with timeout and heartbeat
    C3((callback:review timeout=24h heartbeat=1h))

    %% Callback with outcome edges
    C4((callback:manager_approval timeout=24h))
    C4 -->|approved| Process[Process Order]
    C4 -->|rejected| Cancel[Cancel Order]
    C4 -->|timeout| Escalate[Escalate]
```

### YAML DSL Format

```yaml
steps:
  # Basic callback
  - id: await_approval
    type: callback
    name: approval
    on_success: next_step

  # Callback with timeout
  - id: await_payment
    type: callback
    name: payment
    timeout: 10m
    on_success: process_payment
    on_timeout: handle_timeout

  # Callback with all options
  - id: await_review
    type: callback
    name: manager_approval
    timeout: 24h
    heartbeat: 1h
    on_success: fulfill_order
    on_timeout: escalate
    on_reject: cancel_order
```

### ASL Format

Callbacks are not directly supported in ASL. Use Task states with activity ARNs for similar functionality.

---

## Retry Configuration

Configure automatic retries with backoff strategies.

### Generated Code

```python
@durable_step(retry_count=3)
def process_with_retry(step_context: StepContext, data: dict) -> dict:
    """Step with retry configuration."""
    return data
```

### Backoff Strategies

| Strategy | Description |
|----------|-------------|
| `exponential` | Doubles delay each retry (2s, 4s, 8s...) |
| `linear` | Constant delay between retries |
| `fixed` | Fixed delay between retries |

### Mermaid Format

```mermaid
flowchart TD
    %% Basic retry
    A[Process Order retry=3]

    %% Retry with exponential backoff
    B[Validate Payment retry=3 backoff=exp]

    %% Retry with linear backoff
    C[Send Email retry=5 backoff=linear]

    %% Retry with timeout
    D[Call API retry=3 timeout=30s]

    %% Combined options
    E[External Call retry=3 backoff=exp timeout=60s]
```

### YAML DSL Format

```yaml
steps:
  # Basic retry
  - id: process_order
    type: step
    label: Process Order
    retry: 3
    next: next_step

  # Retry with exponential backoff
  - id: validate_payment
    type: step
    label: Validate Payment
    retry: 3
    backoff: exponential
    next: next_step

  # Retry with timeout
  - id: call_api
    type: step
    label: Call API
    retry: 3
    timeout: 30s
    next: next_step
```

### ASL Format

```json
{
  "ProcessOrder": {
    "Type": "Task",
    "Resource": "arn:aws:lambda:...",
    "Retry": [
      {
        "ErrorEquals": ["States.ALL"],
        "MaxAttempts": 3,
        "BackoffRate": 2.0
      }
    ],
    "Next": "NextStep"
  }
}
```

---

## Error Handling

Handle errors with try/except blocks and typed exception handling.

### Generated Code

```python
# General error handling
try:
    result = context.step(risky_operation(result))
except Exception as e:
    result = context.step(handle_error({"error": str(e), **result}))

# Typed error handling
try:
    result = context.step(external_call(result))
except ValueError as e:
    result = context.step(handle_value_error({"error": str(e), **result}))
except TimeoutError as e:
    result = context.step(handle_timeout({"error": str(e), **result}))
except Exception as e:
    result = context.step(handle_unknown_error({"error": str(e), **result}))
```

### Mermaid Format

```mermaid
flowchart TD
    %% General error handling
    A[Risky Operation] -.-> E[Handle Error]
    A --> B[Success Path]

    %% Typed error handling
    C[External Call] -.->|ValueError| V[Handle Value Error]
    C -.->|TimeoutError| T[Handle Timeout]
    C --> D[Continue]
```

### YAML DSL Format

```yaml
steps:
  # General error handling
  - id: risky_operation
    type: step
    label: Risky Operation
    next: success_path
    on_error: handle_error

  # Typed error handling
  - id: external_call
    type: step
    label: External Call
    next: continue
    on_error_types:
      ValueError: handle_value_error
      TimeoutError: handle_timeout
    on_error: handle_unknown_error

  - id: handle_error
    type: step
    label: Handle Error
    next: cleanup

  - id: handle_value_error
    type: step
    label: Handle Value Error
    next: retry_or_fail

  - id: handle_timeout
    type: step
    label: Handle Timeout
    next: notify_admin
```

### ASL Format

```json
{
  "RiskyOperation": {
    "Type": "Task",
    "Resource": "arn:aws:lambda:...",
    "Catch": [
      {
        "ErrorEquals": ["ValueError"],
        "Next": "HandleValueError"
      },
      {
        "ErrorEquals": ["TimeoutError"],
        "Next": "HandleTimeout"
      },
      {
        "ErrorEquals": ["States.ALL"],
        "Next": "HandleAllErrors"
      }
    ],
    "Next": "SuccessPath"
  }
}
```

---

## Decision/Branching

Conditional execution based on data values.

### Generated Code

```python
# Simple boolean check
if result.get("valid"):
    result = context.step(accept(result))
else:
    result = context.step(reject(result))

# Field value check
if result.get("status") == "approved":
    result = context.step(process(result))
elif result.get("status") == "pending":
    result = context.step(wait_approval(result))
else:
    result = context.step(handle_unknown(result))

# Numeric comparison
if result.get("amount") > 1000:
    result = context.step(require_approval(result))
else:
    result = context.step(auto_approve(result))
```

### Mermaid Format

```mermaid
flowchart TD
    %% Simple boolean
    D1{Is Valid?} -->|yes| A1[Accept]
    D1 -->|no| R1[Reject]

    %% Status check with edge labels
    D2{Check Status} -->|approved| P2[Process]
    D2 -->|pending| W2[Wait]
    D2 -->|default| H2[Handle Unknown]

    %% Using field=value syntax
    D3{Order Type} -->|type=standard| S3[Standard Flow]
    D3 -->|type=express| E3[Express Flow]
```

### YAML DSL Format

```yaml
steps:
  # Simple boolean decision
  - id: check_valid
    type: decision
    label: Is Valid?
    field: valid
    branches:
      "true": accept
      "false": reject

  # Multi-branch decision
  - id: check_status
    type: decision
    label: Check Status
    field: status
    branches:
      "approved": process
      "pending": wait_approval
      "rejected": notify_rejection
    default: handle_unknown

  # Numeric-style condition (simulated)
  - id: check_amount
    type: decision
    label: Amount Over Limit?
    field: requires_approval
    branches:
      "true": manual_approval
      "false": auto_approve
```

### ASL Format

```json
{
  "CheckStatus": {
    "Type": "Choice",
    "Choices": [
      {
        "Variable": "$.status",
        "StringEquals": "approved",
        "Next": "Process"
      },
      {
        "Variable": "$.status",
        "StringEquals": "pending",
        "Next": "WaitApproval"
      },
      {
        "Variable": "$.amount",
        "NumericGreaterThan": 1000,
        "Next": "RequireApproval"
      }
    ],
    "Default": "HandleUnknown"
  }
}
```

---

## Parallel Execution

Run multiple steps concurrently.

### Generated Code

```python
# Parallel execution
parallel_results = {}
parallel_results["check_inventory"] = context.step(check_inventory(result))
parallel_results["validate_payment"] = context.step(validate_payment(result))
parallel_results["verify_address"] = context.step(verify_address(result))
result = parallel_results
```

### Mermaid Format

```mermaid
flowchart TD
    Start[Begin] --> parallel

    subgraph parallel [parallel]
        A[Check Inventory]
        B[Validate Payment]
        C[Verify Address]
    end

    parallel --> End[Complete]
```

### YAML DSL Format

```yaml
steps:
  - id: start
    type: step
    label: Begin
    next: parallel_validation

  - id: parallel_validation
    type: parallel
    steps:
      - check_inventory
      - validate_payment
      - verify_address
    join: all
    next: complete
    on_error: handle_parallel_error

  - id: check_inventory
    type: step
    label: Check Inventory

  - id: validate_payment
    type: step
    label: Validate Payment

  - id: verify_address
    type: step
    label: Verify Address

  - id: complete
    type: step
    label: Complete
    terminal: true
```

### ASL Format

```json
{
  "ParallelValidation": {
    "Type": "Parallel",
    "Branches": [
      {
        "StartAt": "CheckInventory",
        "States": {
          "CheckInventory": {
            "Type": "Task",
            "Resource": "...",
            "End": true
          }
        }
      },
      {
        "StartAt": "ValidatePayment",
        "States": {
          "ValidatePayment": {
            "Type": "Task",
            "Resource": "...",
            "End": true
          }
        }
      }
    ],
    "Next": "Complete"
  }
}
```

---

## Loop Constructs

Iterate over items or conditions.

### Generated Code

```python
# foreach loop
for item in result.get("items", []):
    context.step(process_item({"item": item}))

# while loop
while result.get("has_more"):
    result = context.step(fetch_batch(result))

# retry loop
for _retry in range(3):
    try:
        result = context.step(flaky_operation(result))
        break
    except Exception:
        if _retry == 2:
            raise
```

### Mermaid Format

```mermaid
flowchart TD
    %% Foreach loop
    L1{{foreach:items}}

    %% While loop
    L2{{while:has_more}}

    %% Retry loop
    L3{{retry:3}}
```

### YAML DSL Format

```yaml
steps:
  # Foreach loop
  - id: process_items
    type: loop
    over: items
    as: item
    body:
      - validate_item
      - process_single_item
    next: complete_batch

  # Helper steps for loop body
  - id: validate_item
    type: step
    label: Validate Item

  - id: process_single_item
    type: step
    label: Process Item
```

### ASL Format

```json
{
  "ProcessItems": {
    "Type": "Map",
    "ItemsPath": "$.items",
    "Iterator": {
      "StartAt": "ProcessItem",
      "States": {
        "ProcessItem": {
          "Type": "Task",
          "Resource": "...",
          "End": true
        }
      }
    },
    "Next": "Complete"
  }
}
```

---

## Nested Workflows

Call another durable function.

### Generated Code

```python
# Invoke nested workflow
result = sub_workflow_handler(result, context)
```

### Mermaid Format

```mermaid
flowchart TD
    A[Start] --> S[[Sub Workflow]]
    S --> B[Continue]

    %% Explicit handler name
    C[Process] --> D[[invoke:payment_handler]]
    D --> E[Complete]
```

### YAML DSL Format

```yaml
steps:
  - id: main_step
    type: step
    label: Main Processing
    next: sub_workflow

  - id: sub_workflow
    type: invoke
    handler: payment_handler
    next: continue_main

  - id: continue_main
    type: step
    label: Continue Main Flow
    terminal: true
```

### ASL Format

Nested workflows in ASL use Task states with Step Functions ARNs.

---

## Transactions

Group steps with rollback support.

### Generated Code

```python
# Transaction with rollback
try:
    result = context.step(debit_account(result))
    result = context.step(credit_account(result))
    result = context.step(record_transfer(result))
except Exception as e:
    context.step(rollback_transfer({"error": str(e), **result}))
    raise
```

### Mermaid Format

```mermaid
flowchart TD
    Start[Begin] --> transaction

    subgraph transaction [transaction]
        A[Debit Account]
        B[Credit Account]
        C[Record Transfer]
    end

    transaction --> Success[Complete]
    transaction -.->|rollback| R[Rollback Transfer]
```

### YAML DSL Format

```yaml
steps:
  - id: transfer_funds
    type: transaction
    steps:
      - debit_account
      - credit_account
      - record_transfer
    on_rollback: rollback_transfer
    next: confirm_transfer

  - id: debit_account
    type: step
    label: Debit Account

  - id: credit_account
    type: step
    label: Credit Account

  - id: record_transfer
    type: step
    label: Record Transfer

  - id: rollback_transfer
    type: step
    label: Rollback Transfer

  - id: confirm_transfer
    type: step
    label: Confirm Transfer
    terminal: true
```

### ASL Format

Transactions are not directly supported in ASL. Use Catch blocks for error handling.

---

## Feature Comparison

| Feature | Mermaid | YAML DSL | ASL |
|---------|---------|----------|-----|
| Steps | Rectangle `[label]` | `type: step` | `Type: Task` |
| Wait | Stadium `([wait:Xs])` | `type: wait` | `Type: Wait` |
| Callback | Circle `((callback:x))` | `type: callback` | Activity ARN |
| Decision | Diamond `{label}` | `type: decision` | `Type: Choice` |
| Parallel | Subgraph `[parallel]` | `type: parallel` | `Type: Parallel` |
| Loop | Hexagon `{{foreach:x}}` | `type: loop` | `Type: Map` |
| Retry | `retry=3` option | `retry: 3` | `Retry` array |
| Error | Dotted edge `-.->` | `on_error` | `Catch` array |
| Transaction | Subgraph `[transaction]` | `type: transaction` | Not supported |
| Nested | Subroutine `[[label]]` | `type: invoke` | Task with ARN |
