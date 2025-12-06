# Example Workflows

This directory contains example workflow definitions demonstrating all AWS Durable Lambda SDK features.

## Files

### Core Examples

| File | Description | Features Demonstrated |
|------|-------------|----------------------|
| `order-processing.mmd` | Complete order processing | Steps, decisions, waits, callbacks, parallel, errors |
| `order-processing.yaml` | Same workflow in YAML | YAML DSL syntax |
| `order-processing.asl.json` | Same workflow in ASL | ASL migration |

### Feature-Specific Examples

| File | Description | Features Demonstrated |
|------|-------------|----------------------|
| `payment-retry.mmd` | Payment with retries | Retry config, exponential backoff, typed errors |
| `human-approval.mmd` | Multi-level approval | Callbacks, timeout, heartbeat, multiple outcomes |
| `batch-processing.mmd` | Batch with transactions | Foreach loops, transactions, rollback |
| `scheduled-task.mmd` | Scheduled recurring task | Timed waits (30s, 5m, 1h, 1d) |
| `nested-workflows.mmd` | Nested handler calls | Invoking nested workflows |
| `while-loop.mmd` | Polling/pagination | While loops, condition checking |
| `while-loop.yaml` | Same in YAML | While loop in YAML DSL |
| `retry-loop.mmd` | Retry with backoff | Retry loops, max attempts, backoff waits |
| `retry-loop.yaml` | Same in YAML | Retry loop in YAML DSL |
| `error-handling.mmd` | Comprehensive errors | All error patterns: typed, general, recovery |
| `error-handling.yaml` | Same in YAML | Error handling in YAML DSL |
| `try-catch-blocks.mmd` | Try/catch subgraphs | Nested try blocks, multiple catch handlers |
| `saga-pattern.mmd` | Saga/distributed tx | Compensating actions, rollback chain |
| `saga-pattern.yaml` | Same in YAML | Saga pattern in YAML DSL |

### Generated Python Code

The `generated/` directory contains Python code generated from the examples:

```
generated/
├── order_processing.py
├── payment_retry.py
├── human_approval.py
├── batch_processing.py
├── scheduled_task.py
├── nested_workflows.py
├── while_loop.py
├── retry_loop.py
├── error_handling.py
├── try_catch_blocks.py
└── saga_pattern.py
```

## Usage

### Convert to Python

```bash
# Mermaid
durable-lambda convert order-processing.mmd -o order_handler.py

# YAML
durable-lambda convert order-processing.yaml -o order_handler.py

# ASL
durable-lambda convert order-processing.asl.json -o order_handler.py
```

### Validate

```bash
durable-lambda validate order-processing.mmd
durable-lambda validate order-processing.yaml
durable-lambda validate order-processing.asl.json
```

### Preview (Dry Run)

```bash
durable-lambda convert order-processing.mmd --dry-run
```

### Convert Between Formats

```bash
# YAML to Mermaid
durable-lambda export order-processing.yaml --to mermaid -o order-processing-exported.mmd

# Mermaid to YAML
durable-lambda export order-processing.mmd --to yaml -o order-processing-exported.yaml
```

## SDK Features Coverage

### 1. Durable Steps (`@durable_step`)

Every workflow contains step nodes. See all examples.

```mermaid
A[Process Order]
B[Process Order retry=3]
C[Process Order retry=3 backoff=exp]
D[Process Order timeout=30s]
```

**Examples:** All

### 2. Timed Waits (`context.wait()`)

See: `scheduled-task.mmd`, `order-processing.mmd`, `while-loop.mmd`, `retry-loop.mmd`

```mermaid
W1([wait:30s])
W2([wait:5m])
W3([wait:1h])
W4([wait:1d])
```

### 3. Callbacks (`context.create_callback()`)

See: `human-approval.mmd`, `order-processing.mmd`

```mermaid
C1((callback:approval))
C2((callback:approval timeout=10m))
C3((callback:approval timeout=24h heartbeat=1h))
```

### 4. Decisions (if/else)

See: All examples

```mermaid
D{Is Valid?} -->|yes| A[Accept]
D -->|no| B[Reject]
```

### 5. Parallel Execution

See: `order-processing.mmd`, `batch-processing.mmd`

```mermaid
subgraph parallel [parallel]
    A[Task 1]
    B[Task 2]
end
```

### 6. Foreach Loops

See: `batch-processing.mmd`

```mermaid
L{{foreach:items}}
```

### 7. While Loops

See: `while-loop.mmd`, `while-loop.yaml`

```mermaid
L{{while:has_more_data}}
```

### 8. Retry Loops

See: `retry-loop.mmd`, `retry-loop.yaml`

```mermaid
L{{retry:5}}
```

### 9. Error Handling (General)

See: `payment-retry.mmd`, `order-processing.mmd`, `error-handling.mmd`

```mermaid
A[Risky] -.-> E[Handle Error]
```

### 10. Error Handling (Typed)

See: `error-handling.mmd`, `error-handling.yaml`, `retry-loop.mmd`

```mermaid
A[Call] -.->|TimeoutError| T[Handle Timeout]
A -.->|ValueError| V[Handle Value Error]
A -.->|ConnectionError| C[Handle Connection]
```

### 11. Try/Catch Blocks

See: `try-catch-blocks.mmd`

```mermaid
subgraph try_block [try]
    A[Step A]
    B[Step B]
end
try_block -.->|error| E[Handler]
```

### 12. Transactions with Rollback

See: `batch-processing.mmd`, `saga-pattern.mmd`

```mermaid
subgraph transaction [transaction]
    A[Step 1]
    B[Step 2]
end
transaction -.->|rollback| R[Rollback]
```

### 13. Saga Pattern (Compensation)

See: `saga-pattern.mmd`, `saga-pattern.yaml`

```mermaid
A[Create Order] -.->|error| CompA[Delete Order]
B[Reserve] -.->|error| CompB[Release]
CompB --> CompA
```

### 14. Nested Workflows

See: `nested-workflows.mmd`

```mermaid
S[[invoke:other_handler]]
T[[Process Subworkflow]]
```

### 15. Retry with Backoff

See: `payment-retry.mmd`, `retry-loop.mmd`, `order-processing.mmd`

```mermaid
A[Process retry=3 backoff=exp]
B[Call retry=5 backoff=linear]
C[Submit retry=2 timeout=30s]
```

## Feature Matrix

| Feature | Mermaid | YAML | ASL | Example File |
|---------|:-------:|:----:|:---:|--------------|
| Basic Steps | ✓ | ✓ | ✓ | All |
| Retry | ✓ | ✓ | ✓ | `payment-retry.mmd` |
| Backoff | ✓ | ✓ | ✓ | `payment-retry.mmd` |
| Timeout | ✓ | ✓ | ✓ | `retry-loop.mmd` |
| Timed Wait | ✓ | ✓ | ✓ | `scheduled-task.mmd` |
| Callback | ✓ | ✓ | - | `human-approval.mmd` |
| Callback Timeout | ✓ | ✓ | - | `human-approval.mmd` |
| Callback Heartbeat | ✓ | ✓ | - | `human-approval.mmd` |
| Decision | ✓ | ✓ | ✓ | All |
| Parallel | ✓ | ✓ | ✓ | `order-processing.mmd` |
| Foreach Loop | ✓ | ✓ | ✓ | `batch-processing.mmd` |
| While Loop | ✓ | ✓ | - | `while-loop.mmd` |
| Retry Loop | ✓ | ✓ | - | `retry-loop.mmd` |
| General Error | ✓ | ✓ | ✓ | `error-handling.mmd` |
| Typed Error | ✓ | ✓ | ✓ | `error-handling.mmd` |
| Try/Catch Block | ✓ | - | - | `try-catch-blocks.mmd` |
| Transaction | ✓ | ✓ | - | `batch-processing.mmd` |
| Saga/Compensation | ✓ | ✓ | - | `saga-pattern.mmd` |
| Nested Workflow | ✓ | ✓ | ✓ | `nested-workflows.mmd` |
