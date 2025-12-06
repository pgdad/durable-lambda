# Example Workflows

This directory contains example workflow definitions demonstrating various Durable Lambda SDK features.

## Files

| File | Description | Features Demonstrated |
|------|-------------|----------------------|
| `order-processing.mmd` | Complete order processing | Steps, decisions, waits, callbacks, parallel, errors |
| `order-processing.yaml` | Same workflow in YAML | YAML DSL syntax |
| `order-processing.asl.json` | Same workflow in ASL | ASL migration |
| `payment-retry.mmd` | Payment with retries | Retry config, backoff, typed errors |
| `human-approval.mmd` | Multi-level approval | Callbacks, timeout, heartbeat |
| `batch-processing.mmd` | Batch with transactions | Loops, transactions, rollback |
| `scheduled-task.mmd` | Scheduled recurring task | Timed waits (5m, 1h, 1d) |
| `nested-workflows.mmd` | Nested handler calls | Invoking nested workflows |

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

### Durable Steps (`@durable_step`)

See all examples - every workflow contains step nodes.

```mermaid
A[Process Order]
B[Process Order retry=3]
C[Process Order retry=3 backoff=exp]
D[Process Order timeout=30s]
```

### Timed Waits (`context.wait()`)

See: `scheduled-task.mmd`, `order-processing.mmd`

```mermaid
W1([wait:30s])
W2([wait:5m])
W3([wait:1h])
W4([wait:1d])
```

### Callbacks (`context.create_callback()`)

See: `human-approval.mmd`, `order-processing.mmd`

```mermaid
C1((callback:approval))
C2((callback:approval timeout=10m))
C3((callback:approval timeout=24h heartbeat=1h))
```

### Decisions (if/else)

See: all examples

```mermaid
D{Is Valid?} -->|yes| A[Accept]
D -->|no| B[Reject]
```

### Parallel Execution

See: `order-processing.mmd`, `batch-processing.mmd`

```mermaid
subgraph parallel [parallel]
    A[Task 1]
    B[Task 2]
end
```

### Loops

See: `batch-processing.mmd`

```mermaid
L{{foreach:items}}
```

### Error Handling

See: `payment-retry.mmd`, `order-processing.mmd`

```mermaid
A[Risky] -.-> E[Handle Error]
B[Call] -.->|TimeoutError| T[Handle Timeout]
```

### Transactions

See: `batch-processing.mmd`

```mermaid
subgraph transaction [transaction]
    A[Step 1]
    B[Step 2]
end
transaction -.->|rollback| R[Rollback]
```

### Nested Workflows

See: `nested-workflows.mmd`

```mermaid
S[[invoke:other_handler]]
```
