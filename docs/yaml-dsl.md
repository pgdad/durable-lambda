# YAML DSL Guide

The YAML DSL provides a machine-readable, version-control-friendly format for defining durable workflows. It's ideal for CI/CD pipelines and programmatic workflow generation.

## Basic Structure

```yaml
workflow:
  name: my-workflow
  version: "1.0"
  description: Optional workflow description

steps:
  - id: step_id
    type: step_type
    # ... step-specific fields
```

## Workflow Metadata

```yaml
workflow:
  name: order-processing        # Required: workflow identifier
  version: "1.0"               # Optional: semantic version
  description: |               # Optional: multi-line description
    Process incoming orders through
    validation, payment, and fulfillment
```

## Step Types

### `step` - Durable Step Function

A checkpointed function that survives Lambda restarts.

```yaml
- id: process_order
  type: step
  label: Process Order           # Human-readable name (optional, defaults to id)
  next: validate_order           # Next step to execute
  terminal: false                # Is this an exit point? (default: false)
  retry: 3                       # Number of retries (optional)
  backoff: exponential           # Backoff strategy (optional)
  timeout: 30s                   # Step timeout (optional)
  on_error: error_handler        # Error handler step (optional)
  on_error_types:                # Typed error handlers (optional)
    ValueError: value_error_handler
    TimeoutError: timeout_handler
```

**Options:**

| Field | Type | Description |
|-------|------|-------------|
| `retry` | integer | Number of retry attempts |
| `backoff` | string | `exponential`, `linear`, or `fixed` |
| `timeout` | duration | Step timeout (e.g., `30s`, `5m`) |
| `on_error` | string | Step ID for general error handling |
| `on_error_types` | object | Map of error type to handler step ID |

**Generated code:**
```python
@durable_step(retry_count=3)
def process_order(step_context: StepContext, data: dict) -> dict:
    """Execute step: Process Order."""
    step_context.logger.info("Process Order")
    return data
```

### `decision` - Conditional Branch

Branch execution based on data values.

```yaml
- id: check_status
  type: decision
  label: Check Order Status
  field: status                  # Field to check in result
  branches:
    "approved": process_order    # status == "approved" -> process_order
    "rejected": reject_order     # status == "rejected" -> reject_order
    "pending": wait_approval     # status == "pending" -> wait_approval
  default: handle_unknown        # Default if no branch matches
```

**Generated code:**
```python
if result.get("status") == "approved":
    result = context.step(process_order(result))
elif result.get("status") == "rejected":
    result = context.step(reject_order(result))
elif result.get("status") == "pending":
    result = context.step(wait_approval(result))
else:
    result = context.step(handle_unknown(result))
```

### `wait` - Timed Wait

Pause execution without compute cost.

```yaml
- id: wait_processing
  type: wait
  duration: 30s                  # Required: wait duration
  next: next_step
```

**Duration formats:**
- `30s` - 30 seconds
- `5m` - 5 minutes
- `2h` - 2 hours
- `1d` - 1 day

**Generated code:**
```python
context.wait(Duration.from_seconds(30))
```

### `callback` - External Callback

Wait for external input (human approval, webhook, etc.).

```yaml
- id: await_approval
  type: callback
  name: manager_approval         # Required: callback identifier
  timeout: 24h                   # Maximum wait time (optional)
  heartbeat: 1h                  # Heartbeat interval (optional)
  on_success: fulfill_order      # Handler for successful callback
  on_timeout: escalate           # Handler for timeout
  on_reject: cancel_order        # Handler for rejection (optional)
```

**Generated code:**
```python
callback_config = CallbackConfig(
    timeout=Duration.from_hours(24),
    heartbeat_timeout=Duration.from_hours(1),
)
callback = context.create_callback("manager_approval", config=callback_config)

# Send callback_id to external system
# callback.callback_id contains the ID for external responses

try:
    callback_result = callback.result()

    if callback_result.get("approved", True):
        result = context.step(fulfill_order(result))
    else:
        result = context.step(cancel_order(result))

except TimeoutError:
    result = context.step(escalate(result))
```

### `parallel` - Concurrent Execution

Run multiple steps in parallel.

```yaml
- id: parallel_validation
  type: parallel
  steps:                         # List of step IDs to run concurrently
    - check_inventory
    - validate_payment
    - verify_address
  join: all                      # Wait strategy: all, any, n_of_m
  next: process_results
  on_error: handle_parallel_error
```

**Join strategies:**
- `all` - Wait for all steps to complete (default)
- `any` - Continue when any step completes
- `n_of_m` - Continue when N of M steps complete

**Generated code:**
```python
parallel_results = {}
parallel_results["check_inventory"] = context.step(check_inventory(result))
parallel_results["validate_payment"] = context.step(validate_payment(result))
parallel_results["verify_address"] = context.step(verify_address(result))
result = parallel_results
```

### `loop` - Iteration

Iterate over items or conditions.

```yaml
- id: process_items
  type: loop
  over: items                    # Field containing items to iterate
  as: item                       # Loop variable name (default: "item")
  body:                          # Steps to execute for each item
    - validate_item
    - process_single_item
  next: complete_batch
```

**Generated code:**
```python
for item in result.get("items", []):
    context.step(validate_item({"item": item}))
    context.step(process_single_item({"item": item}))
```

### `invoke` - Nested Workflow

Call another durable function.

```yaml
- id: process_suborder
  type: invoke
  handler: suborder_handler      # Required: handler function name
  next: continue_main
```

**Generated code:**
```python
result = suborder_handler(result, context)
```

### `transaction` - Transaction Block

Group steps with rollback support.

```yaml
- id: transfer_funds
  type: transaction
  steps:                         # Steps in transaction
    - debit_source
    - credit_destination
    - record_transfer
  on_rollback: rollback_transfer # Rollback handler
  next: confirm_transfer
```

**Generated code:**
```python
try:
    result = context.step(debit_source(result))
    result = context.step(credit_destination(result))
    result = context.step(record_transfer(result))
except Exception as e:
    context.step(rollback_transfer({"error": str(e), **result}))
    raise
```

## Error Handling

### General Error Handler

```yaml
- id: risky_operation
  type: step
  label: Risky Operation
  next: success_handler
  on_error: general_error_handler
```

### Typed Error Handlers

```yaml
- id: external_call
  type: step
  label: Call External API
  next: process_response
  on_error_types:
    ConnectionError: handle_network_error
    TimeoutError: handle_timeout
    ValueError: handle_invalid_response
  on_error: handle_unknown_error  # Fallback for other errors
```

## Complete Example: Order Fulfillment

```yaml
workflow:
  name: order-fulfillment
  version: "1.0"
  description: Complete order processing workflow

steps:
  # Entry point
  - id: start
    type: step
    label: Receive Order
    next: validate

  # Validation decision
  - id: validate
    type: decision
    label: Validate Order
    field: valid
    branches:
      "true": parallel_checks
      "false": reject

  # Parallel validation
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
    timeout: 30s

  # Results decision
  - id: check_results
    type: decision
    label: All Checks Passed?
    field: all_passed
    branches:
      "true": await_approval
      "false": cancel

  # Callback for approval
  - id: await_approval
    type: callback
    name: manager_approval
    timeout: 24h
    heartbeat: 1h
    on_success: fulfill
    on_timeout: escalate

  # Fulfillment
  - id: fulfill
    type: step
    label: Fulfill Order
    next: wait_shipping

  # Wait for processing
  - id: wait_shipping
    type: wait
    duration: 5s
    next: ship

  # Shipping
  - id: ship
    type: step
    label: Ship Order
    next: complete

  # Alternative paths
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

  # Terminal node
  - id: complete
    type: step
    label: Complete Order
    terminal: true
```

## Schema Reference

### Required Fields by Type

| Type | Required Fields |
|------|-----------------|
| `step` | `id`, `type` |
| `decision` | `id`, `type` |
| `wait` | `id`, `type`, `duration` |
| `callback` | `id`, `type`, `name` |
| `parallel` | `id`, `type`, `steps` |
| `loop` | `id`, `type`, `over` |
| `invoke` | `id`, `type`, `handler` |
| `transaction` | `id`, `type`, `steps` |

### Duration Format

```
<number><unit>

Units:
  s = seconds
  m = minutes
  h = hours
  d = days

Examples:
  30s  = 30 seconds
  5m   = 5 minutes
  2h   = 2 hours
  1d   = 1 day
```

## Tips

1. **Use descriptive IDs**: They become function names in generated code
2. **Add labels**: More readable than IDs in logs and documentation
3. **Version your workflows**: Track changes over time
4. **Validate before converting**: `durable-lambda validate workflow.yaml`
5. **Export to Mermaid**: Generate visual documentation with `durable-lambda export workflow.yaml --to mermaid`
