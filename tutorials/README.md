# Durable Lambda Tutorial: Order Approval Workflow

This tutorial demonstrates AWS Durable Lambda SDK features through a practical order approval workflow.

## Features Demonstrated

| Feature | Description | Duration/Config |
|---------|-------------|-----------------|
| `context.wait()` | Timed wait (initial processing) | 10 seconds |
| `context.wait()` | Timed wait (payment settlement) | 30 seconds |
| `context.wait()` | Timed wait (final processing) | 5 seconds |
| `context.create_callback()` | External approval callback | 2 minute timeout |
| `@durable_step` | Checkpointed step functions | With retry=2 |
| Decision branching | Amount-based routing | Threshold: $100 |
| Error handling | Typed exceptions | ValidationError, PaymentError |

## Workflow Diagram

```mermaid
flowchart TD
    Start[Receive Order] --> Validate[Validate Order]
    Validate -.->|ValidationError| HandleValidation[Handle Validation Error]
    HandleValidation --> Failed[Order Failed]
    Failed --> End[Complete]

    Validate --> InitialWait([wait:10s])
    InitialWait --> CheckAmount{Amount > $100?}

    CheckAmount -->|yes| RequestApproval[Request Approval]
    CheckAmount -->|no| AutoApprove[Auto Approve]

    RequestApproval --> WaitApproval((callback:order_approval timeout=2m))

    WaitApproval -->|approved| ProcessPayment[Process Payment retry=2]
    WaitApproval -->|rejected| Rejected[Order Rejected]
    WaitApproval -->|timeout| Escalate[Escalate Order]

    AutoApprove --> ProcessPayment

    ProcessPayment -.->|PaymentError| HandlePayment[Handle Payment Error]
    HandlePayment --> Failed

    ProcessPayment --> PaymentWait([wait:30s])
    PaymentWait --> Ship[Ship Order]
    Ship --> FinalWait([wait:5s])
    FinalWait --> Success[Order Complete]
    Success --> End

    Rejected --> End
    Escalate --> End
```

## Prerequisites

- AWS CLI configured with credentials
- Python 3.11+
- AWS account with Lambda permissions

## Quick Start

### 1. Deploy

```bash
cd tutorials
AWS_PROFILE=adfs AWS_REGION=us-east-2 ./scripts/deploy.sh
```

### 2. Test

```bash
AWS_PROFILE=adfs AWS_REGION=us-east-2 ./scripts/test.sh
```

### 3. Cleanup

```bash
AWS_PROFILE=adfs AWS_REGION=us-east-2 ./scripts/cleanup.sh
```

## Test Cases

### Test 1: Low-Value Order (Auto-Approve)

Orders under $100 are automatically approved.

```bash
aws lambda invoke --function-name durable-lambda-tutorial-order-workflow \
    --payload '{"order_id":"ORD-001","amount":50,"customer_id":"CUST-123"}' \
    --region us-east-2 --profile adfs \
    --cli-binary-format raw-in-base64-out response.json && cat response.json
```

**Flow:** Receive → Validate → Wait(10s) → Auto Approve → Process Payment → Wait(30s) → Ship → Wait(5s) → Complete

### Test 2: High-Value Order (Approved)

Orders over $100 require manual approval.

```bash
aws lambda invoke --function-name durable-lambda-tutorial-order-workflow \
    --payload '{"order_id":"ORD-002","amount":500,"customer_id":"CUST-456","approval_result":{"approved":true,"approved_by":"manager@example.com"}}' \
    --region us-east-2 --profile adfs \
    --cli-binary-format raw-in-base64-out response.json && cat response.json
```

**Flow:** Receive → Validate → Wait(10s) → Request Approval → Callback(approved) → Process Payment → Wait(30s) → Ship → Wait(5s) → Complete

### Test 3: High-Value Order (Rejected)

```bash
aws lambda invoke --function-name durable-lambda-tutorial-order-workflow \
    --payload '{"order_id":"ORD-003","amount":1000,"customer_id":"CUST-789","approval_result":{"approved":false,"reason":"Budget exceeded"}}' \
    --region us-east-2 --profile adfs \
    --cli-binary-format raw-in-base64-out response.json && cat response.json
```

**Flow:** Receive → Validate → Wait(10s) → Request Approval → Callback(rejected) → Order Rejected → Complete

### Test 4: Validation Error

```bash
aws lambda invoke --function-name durable-lambda-tutorial-order-workflow \
    --payload '{"order_id":"ORD-004"}' \
    --region us-east-2 --profile adfs \
    --cli-binary-format raw-in-base64-out response.json && cat response.json
```

**Flow:** Receive → Validate(error) → Handle Validation Error → Order Failed → Complete

### Test 5: Approval Timeout

```bash
aws lambda invoke --function-name durable-lambda-tutorial-order-workflow \
    --payload '{"order_id":"ORD-005","amount":750,"customer_id":"CUST-999","approval_result":{"timeout":true}}' \
    --region us-east-2 --profile adfs \
    --cli-binary-format raw-in-base64-out response.json && cat response.json
```

**Flow:** Receive → Validate → Wait(10s) → Request Approval → Callback(timeout) → Escalate Order → Complete

### Test 6: Approval Callback API

```bash
curl -X POST https://YOUR_API_ID.execute-api.us-east-2.amazonaws.com/approve \
    -H 'Content-Type: application/json' \
    -d '{"order_id":"ORD-006","action":"approve","approved_by":"api_user"}'
```

## Files

```
tutorials/
├── README.md                           # This file
├── order-approval-workflow.mmd         # Mermaid workflow definition
├── cloudformation.yaml                 # AWS resources template
├── lambdas/
│   ├── order_workflow.py              # Main workflow Lambda
│   └── approval_callback.py           # Callback handler Lambda
└── scripts/
    ├── deploy.sh                       # Deploy to AWS
    ├── test.sh                         # Run tests
    └── cleanup.sh                      # Delete resources
```

## SDK Features in Detail

### Timed Waits (`context.wait()`)

The workflow uses three different wait durations:

```python
# Initial processing wait (10 seconds)
context.wait(Duration.from_seconds(10))

# Payment settlement wait (30 seconds)
context.wait(Duration.from_seconds(30))

# Final processing wait (5 seconds)
context.wait(Duration.from_seconds(5))
```

In real Durable Lambda, these waits pause execution without consuming compute resources.

### Callbacks (`context.create_callback()`)

The approval callback demonstrates external integration:

```python
callback_config = CallbackConfig(
    timeout=Duration.from_minutes(2),
)
callback = context.create_callback("order_approval", config=callback_config)

# Send callback_id to external system for approval
# callback.callback_id contains the unique ID

# Wait for external response
try:
    callback_result = callback.result()
    if callback_result.get("approved"):
        # Continue with approved flow
        pass
    else:
        # Handle rejection
        pass
except TimeoutError:
    # Handle timeout (escalate)
    pass
```

### Decision Branching

Amount-based routing:

```python
amount = result.get("amount", 0)
approval_threshold = float(os.environ.get("APPROVAL_THRESHOLD", "100"))

if amount > approval_threshold:
    # High-value order - needs approval
    result = request_approval(result)
else:
    # Low-value order - auto approve
    result = auto_approve(result)
```

### Error Handling

Typed exception handling:

```python
try:
    result = validate_order(result)
except ValidationError as e:
    result = handle_validation_error(result)
    return {"statusCode": 400, "body": result}

try:
    result = process_payment(result)
except PaymentError as e:
    result = handle_payment_error(result)
    return {"statusCode": 500, "body": result}
```

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         API Gateway                              │
│                    (Approval Endpoint)                          │
└──────────────────────────┬──────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────────┐
│              Approval Callback Lambda                           │
│         (durable-lambda-tutorial-approval-callback)             │
│                                                                 │
│   • Receives approval/rejection decisions                       │
│   • Could trigger workflow continuation via SDK                 │
└─────────────────────────────────────────────────────────────────┘


┌─────────────────────────────────────────────────────────────────┐
│               Order Workflow Lambda                             │
│          (durable-lambda-tutorial-order-workflow)               │
│                                                                 │
│   ┌──────────┐   ┌──────────┐   ┌────────────┐   ┌─────────┐  │
│   │ Receive  │──▶│ Validate │──▶│ Wait (10s) │──▶│Decision │  │
│   │  Order   │   │  Order   │   │            │   │ Amount  │  │
│   └──────────┘   └──────────┘   └────────────┘   └────┬────┘  │
│                        │                              │       │
│                        ▼                              ▼       │
│                  ┌──────────┐                  ┌───────────┐  │
│                  │ Handle   │     >$100        │ Request   │  │
│                  │ Error    │◀────────────────▶│ Approval  │  │
│                  └──────────┘     ≤$100        └─────┬─────┘  │
│                                     │                │        │
│                              ┌──────┴──────┐  ┌──────┴──────┐ │
│                              │Auto Approve │  │ Callback    │ │
│                              └──────┬──────┘  │ (2m timeout)│ │
│                                     │         └──────┬──────┘ │
│                                     │                │        │
│                              ┌──────┴────────────────┴──────┐ │
│                              │      Process Payment         │ │
│                              │      (retry=2)               │ │
│                              └──────────────┬───────────────┘ │
│                                             │                 │
│                              ┌──────────────┴───────────────┐ │
│                              │      Wait (30s)              │ │
│                              └──────────────┬───────────────┘ │
│                                             │                 │
│                              ┌──────────────┴───────────────┐ │
│                              │      Ship Order              │ │
│                              └──────────────┬───────────────┘ │
│                                             │                 │
│                              ┌──────────────┴───────────────┐ │
│                              │      Wait (5s)               │ │
│                              └──────────────┬───────────────┘ │
│                                             │                 │
│                              ┌──────────────┴───────────────┐ │
│                              │      Complete                │ │
│                              └──────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
```

## CloudWatch Logs

View execution logs:

```bash
aws logs tail /aws/lambda/durable-lambda-tutorial-order-workflow \
    --follow --region us-east-2 --profile adfs
```

## Cost Considerations

- Lambda execution time (per invocation)
- API Gateway requests (per callback)
- CloudWatch Logs storage

For testing, costs are minimal. Clean up resources after testing.
