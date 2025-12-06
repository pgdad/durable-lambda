# Mermaid Format Guide

This guide covers how to define AWS Durable Lambda workflows using Mermaid flowchart syntax.

## Basic Structure

Every Mermaid workflow must start with a flowchart declaration:

```mermaid
flowchart TD
    %% Your workflow nodes and edges here
```

Supported directions:
- `TD` / `TB` - Top to Bottom (most common)
- `LR` - Left to Right
- `BT` - Bottom to Top
- `RL` - Right to Left

## Node Shapes

Each Mermaid shape maps to a specific Durable Lambda operation:

### Rectangle `[label]` - Step Function

Basic checkpointed step that can survive Lambda restarts.

```mermaid
flowchart TD
    A[Process Order]
```

**Generated code:**
```python
@durable_step
def process_order(step_context: StepContext, data: dict) -> dict:
    """Execute step: Process Order."""
    step_context.logger.info("Process Order")
    # TODO: Implement process_order logic
    return data
```

**With options:**
```mermaid
flowchart TD
    A[Process Order retry=3]
    B[Validate retry=3 backoff=exp]
    C[Submit timeout=30s]
```

| Option | Description | Example |
|--------|-------------|---------|
| `retry=N` | Number of retries | `retry=3` |
| `backoff=TYPE` | Backoff strategy | `backoff=exp`, `backoff=linear`, `backoff=fixed` |
| `timeout=DURATION` | Step timeout | `timeout=30s`, `timeout=5m` |

### Diamond `{label}` - Decision/Branch

Conditional branching based on result data.

```mermaid
flowchart TD
    D{Is Valid?} -->|yes| A[Accept]
    D -->|no| B[Reject]
```

**Generated code:**
```python
if result.get("valid"):
    result = context.step(accept(result))
else:
    result = context.step(reject(result))
```

### Stadium `([label])` - Timed Wait

Pause execution for a duration without compute cost.

```mermaid
flowchart TD
    W([wait:30s])
    X([wait:5m])
    Y([wait:2h])
    Z([wait:1d])
```

**Duration units:**
- `s` - seconds
- `m` - minutes
- `h` - hours
- `d` - days

**Generated code:**
```python
context.wait(Duration.from_seconds(30))
context.wait(Duration.from_minutes(5))
context.wait(Duration.from_hours(2))
context.wait(Duration.from_days(1))
```

### Circle `((label))` - Callback

Wait for external callback (human approval, webhook, etc.).

```mermaid
flowchart TD
    C((callback:approval))
    D((callback:payment timeout=10m))
    E((callback:review timeout=24h heartbeat=1h))
```

**Callback options:**
- `timeout=DURATION` - Maximum wait time
- `heartbeat=DURATION` - Heartbeat interval for long-running callbacks

**Generated code:**
```python
# Basic callback
callback = context.create_callback("approval")

# With timeout
callback_config = CallbackConfig(
    timeout=Duration.from_minutes(10),
)
callback = context.create_callback("payment", config=callback_config)

# With timeout and heartbeat
callback_config = CallbackConfig(
    timeout=Duration.from_hours(24),
    heartbeat_timeout=Duration.from_hours(1),
)
callback = context.create_callback("review", config=callback_config)
```

### Subroutine `[[label]]` - Invoke Nested Workflow

Call another durable function.

```mermaid
flowchart TD
    S[[Process Subworkflow]]
    T[[invoke:payment_handler]]
```

**Generated code:**
```python
result = process_subworkflow(result, context)
result = payment_handler(result, context)
```

### Hexagon `{{label}}` - Loop Construct

Iteration patterns (foreach, while, retry).

```mermaid
flowchart TD
    A{{foreach:items}}
    B{{while:has_more}}
    C{{retry:3}}
```

**Generated code:**
```python
# foreach
for item in result.get("items", []):
    context.step(process_item({"item": item}))

# while
while result.get("has_more"):
    result = context.step(process_batch(result))

# retry
for _retry in range(3):
    try:
        result = context.step(risky_operation(result))
        break
    except Exception:
        if _retry == 2:
            raise
```

## Edge Types

### Solid Arrow `-->` - Sequential Flow

Normal execution path.

```mermaid
flowchart TD
    A[Step 1] --> B[Step 2]
    B --> C[Step 3]
```

### Labeled Edge `-->|label|` - Conditional Branch

Edge with condition label.

```mermaid
flowchart TD
    D{Decision} -->|yes| A[Accept]
    D -->|no| B[Reject]
```

**Recognized labels:**
| Label | Meaning |
|-------|---------|
| `yes`, `true`, `valid`, `success`, `ok`, `approved`, `confirmed`, `pass` | Truthy condition |
| `no`, `false`, `invalid`, `rejected`, `denied`, `fail`, `failure` | Falsy condition |
| `error`, `timeout`, `exception` | Error handling |
| `field=value` | Field equality check |
| `default` | Default/else branch |

### Dotted Arrow `-.->` - Error Path

Exception handling path.

```mermaid
flowchart TD
    A[Risky Operation] -.-> E[Handle Error]
```

**Generated code:**
```python
try:
    result = context.step(risky_operation(result))
except Exception as e:
    result = context.step(handle_error({"error": str(e), **result}))
```

### Typed Error Path `-.->|ErrorType|`

Catch specific exception types.

```mermaid
flowchart TD
    A[Process] -.->|ValueError| V[Handle Value Error]
    A -.->|TimeoutError| T[Handle Timeout]
```

**Generated code:**
```python
try:
    result = context.step(process(result))
except ValueError as e:
    result = context.step(handle_value_error({"error": str(e), **result}))
except TimeoutError as e:
    result = context.step(handle_timeout({"error": str(e), **result}))
```

### Thick Arrow `==>` - Retry Path

Indicates retry configuration.

```mermaid
flowchart TD
    A[Submit] ==> A
```

## Subgraphs

### Parallel Execution

```mermaid
flowchart TD
    Start[Begin] --> parallel_tasks

    subgraph parallel_tasks [parallel]
        A[Task 1]
        B[Task 2]
        C[Task 3]
    end

    parallel_tasks --> End[Complete]
```

**Generated code:**
```python
parallel_results = {}
parallel_results["task_1"] = context.step(task_1(result))
parallel_results["task_2"] = context.step(task_2(result))
parallel_results["task_3"] = context.step(task_3(result))
result = parallel_results
```

### Try/Catch Block

```mermaid
flowchart TD
    subgraph try_block [try]
        A[Risky Step 1]
        B[Risky Step 2]
    end

    try_block -.->|error| E[Error Handler]
```

**Generated code:**
```python
try:
    result = context.step(risky_step_1(result))
    result = context.step(risky_step_2(result))
except Exception as e:
    result = context.step(error_handler({"error": str(e), **result}))
```

### Transaction Block

```mermaid
flowchart TD
    subgraph transaction [transaction]
        A[Debit Account]
        B[Credit Account]
        C[Record Transfer]
    end

    transaction -.->|rollback| R[Rollback Handler]
```

**Generated code:**
```python
try:
    result = context.step(debit_account(result))
    result = context.step(credit_account(result))
    result = context.step(record_transfer(result))
except Exception as e:
    context.step(rollback_handler({"error": str(e), **result}))
    raise
```

## Reserved Node IDs

These IDs have special meaning:

| ID | Meaning |
|----|---------|
| `Start`, `start`, `BEGIN`, `Begin` | Entry point (workflow starts here) |
| `End`, `end`, `END`, `Done`, `done`, `Complete` | Terminal node (workflow ends here) |
| `Error`, `error`, `ERROR` | Error handler node |

## Complete Example: Order Processing

```mermaid
flowchart TD
    Start[Receive Order] --> Validate{Valid?}

    Validate -->|yes| CheckInventory
    Validate -->|no| Reject[Reject Order]

    subgraph parallel [parallel]
        CheckInventory[Check Inventory]
        ValidatePayment[Validate Payment retry=3]
    end

    parallel --> Decision{All Passed?}
    parallel -.->|error| HandleError[Handle Error]

    Decision -->|yes| Approval((callback:manager_approval timeout=24h))
    Decision -->|no| Cancel[Cancel Order]

    Approval -->|approved| Fulfill[Fulfill Order]
    Approval -->|timeout| Escalate[Escalate to Manager]
    Approval -->|rejected| Cancel

    Fulfill --> Wait([wait:5s])
    Wait --> Ship[Ship Order]
    Ship --> End[Complete]

    Reject --> End
    Cancel --> End
    Escalate --> End
    HandleError --> Cancel
```

This workflow:
1. Receives an order and validates it
2. Runs inventory check and payment validation in parallel
3. If either fails, handles the error
4. Waits for manager approval via callback (24h timeout)
5. Based on approval: fulfills, escalates, or cancels
6. Ships the order after a brief wait
7. Completes

## Tips

1. **Use meaningful node IDs**: IDs become function names in generated code
2. **Keep labels concise**: They appear in logs and documentation
3. **Use subgraphs for grouping**: Parallel, try, and transaction blocks
4. **Add comments**: Use `%%` for comments that won't affect parsing
5. **Validate before converting**: `durable-lambda validate workflow.mmd`
