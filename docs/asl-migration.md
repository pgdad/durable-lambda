# ASL Migration Guide

This guide covers migrating AWS Step Functions (defined in Amazon States Language) to AWS Durable Lambda.

## Overview

AWS Step Functions use Amazon States Language (ASL) - a JSON-based language for defining state machines. This tool converts ASL definitions to Durable Lambda Python code, enabling migration from Step Functions to Lambda-native durable execution.

## Supported ASL State Types

| ASL State Type | Durable Lambda Equivalent |
|----------------|---------------------------|
| `Task` | `@durable_step` function |
| `Choice` | Decision/if-else branching |
| `Wait` | `context.wait()` |
| `Parallel` | Parallel step execution |
| `Map` | Loop construct (foreach) |
| `Pass` | Pass-through step |
| `Succeed` | Terminal success node |
| `Fail` | Terminal error node |

## Basic Usage

```bash
# Convert ASL to Python
durable-lambda convert workflow.asl.json -o handler.py

# Validate ASL first
durable-lambda validate workflow.asl.json
```

## State Type Mappings

### Task State

ASL Task states map to `@durable_step` decorated functions.

**ASL:**
```json
{
  "ProcessOrder": {
    "Type": "Task",
    "Resource": "arn:aws:lambda:us-east-1:123456789:function:process-order",
    "Next": "ValidatePayment",
    "Retry": [
      {
        "ErrorEquals": ["States.ALL"],
        "MaxAttempts": 3,
        "BackoffRate": 2.0
      }
    ],
    "Catch": [
      {
        "ErrorEquals": ["PaymentError"],
        "Next": "HandlePaymentError"
      }
    ],
    "TimeoutSeconds": 30
  }
}
```

**Generated Python:**
```python
@durable_step(retry_count=3)
def process_order(step_context: StepContext, data: dict) -> dict:
    """Execute step: process-order."""
    step_context.logger.info("process-order")
    # TODO: Implement process_order logic
    return data

# In handler:
try:
    result = context.step(process_order(result))
except PaymentError as e:
    result = context.step(handle_payment_error({"error": str(e), **result}))
```

### Choice State

ASL Choice states map to decision nodes with if/elif/else branching.

**ASL:**
```json
{
  "CheckOrderStatus": {
    "Type": "Choice",
    "Choices": [
      {
        "Variable": "$.status",
        "StringEquals": "approved",
        "Next": "ProcessOrder"
      },
      {
        "Variable": "$.status",
        "StringEquals": "rejected",
        "Next": "RejectOrder"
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

**Generated Python:**
```python
if result.get("status") == "approved":
    result = context.step(process_order(result))
elif result.get("status") == "rejected":
    result = context.step(reject_order(result))
elif result.get("amount") > 1000:
    result = context.step(require_approval(result))
else:
    result = context.step(handle_unknown(result))
```

**Supported Choice Operators:**

| ASL Operator | Python Condition |
|--------------|------------------|
| `StringEquals` | `== "value"` |
| `StringMatches` | Pattern matching |
| `NumericEquals` | `== number` |
| `NumericGreaterThan` | `> number` |
| `NumericGreaterThanEquals` | `>= number` |
| `NumericLessThan` | `< number` |
| `NumericLessThanEquals` | `<= number` |
| `BooleanEquals` | `== True/False` |
| `IsPresent` | Field presence check |
| `IsNull` | Null check |
| `And` | Compound AND |
| `Or` | Compound OR |
| `Not` | Negation |

### Wait State

ASL Wait states map to `context.wait()` calls.

**ASL:**
```json
{
  "WaitForProcessing": {
    "Type": "Wait",
    "Seconds": 30,
    "Next": "CheckStatus"
  }
}
```

**Generated Python:**
```python
context.wait(Duration.from_seconds(30))
```

**Wait Types:**

| ASL Property | Support |
|--------------|---------|
| `Seconds` | Full support |
| `SecondsPath` | Converted to 0 (dynamic) |
| `Timestamp` | Converted to 0 (not directly supported) |
| `TimestampPath` | Converted to 0 (not directly supported) |

### Parallel State

ASL Parallel states create concurrent step execution.

**ASL:**
```json
{
  "ValidateOrder": {
    "Type": "Parallel",
    "Branches": [
      {
        "StartAt": "CheckInventory",
        "States": {
          "CheckInventory": {
            "Type": "Task",
            "Resource": "arn:aws:lambda:...:check-inventory",
            "End": true
          }
        }
      },
      {
        "StartAt": "ValidatePayment",
        "States": {
          "ValidatePayment": {
            "Type": "Task",
            "Resource": "arn:aws:lambda:...:validate-payment",
            "End": true
          }
        }
      }
    ],
    "Next": "ProcessOrder"
  }
}
```

**Generated Python:**
```python
parallel_results = {}
parallel_results["ValidateOrder_branch_0_CheckInventory"] = context.step(check_inventory(result))
parallel_results["ValidateOrder_branch_1_ValidatePayment"] = context.step(validate_payment(result))
result = parallel_results
```

### Map State

ASL Map states convert to foreach loops.

**ASL:**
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
          "Resource": "arn:aws:lambda:...:process-item",
          "End": true
        }
      }
    },
    "Next": "Complete"
  }
}
```

**Generated Python:**
```python
for item in result.get("items", []):
    # Process each item
    context.step(process_item({"item": item}))
```

### Pass State

Pass states become simple step functions that pass data through.

**ASL:**
```json
{
  "PrepareData": {
    "Type": "Pass",
    "Result": {"processed": true},
    "ResultPath": "$.metadata",
    "Next": "ProcessOrder"
  }
}
```

**Generated Python:**
```python
@durable_step
def prepare_data(step_context: StepContext, data: dict) -> dict:
    """Execute step: Pass: PrepareData."""
    step_context.logger.info("Pass: PrepareData")
    return data
```

### Succeed State

Terminal success states.

**ASL:**
```json
{
  "OrderComplete": {
    "Type": "Succeed"
  }
}
```

**Generated Python:**
```python
@durable_step
def order_complete(step_context: StepContext, data: dict) -> dict:
    """Execute step: Success."""
    step_context.logger.info("Success")
    return data
```

### Fail State

Terminal error states.

**ASL:**
```json
{
  "OrderFailed": {
    "Type": "Fail",
    "Error": "OrderProcessingError",
    "Cause": "Order validation failed"
  }
}
```

**Generated Python:**
```python
@durable_step
def order_failed(step_context: StepContext, data: dict) -> dict:
    """Execute step: Fail: OrderProcessingError (Order validation failed)."""
    step_context.logger.info("Fail: OrderProcessingError (Order validation failed)")
    return data
```

## Error Handling Migration

### Retry Configuration

ASL Retry arrays convert to `@durable_step` retry options.

**ASL:**
```json
{
  "Retry": [
    {
      "ErrorEquals": ["States.Timeout", "Lambda.ServiceException"],
      "IntervalSeconds": 1,
      "MaxAttempts": 3,
      "BackoffRate": 2.0
    }
  ]
}
```

**Generated:**
- `retry_count=3` on `@durable_step` decorator
- `backoff="exponential"` when `BackoffRate > 1.0`

### Catch Configuration

ASL Catch blocks convert to try/except with error routing.

**ASL:**
```json
{
  "Catch": [
    {
      "ErrorEquals": ["PaymentError"],
      "Next": "HandlePaymentError"
    },
    {
      "ErrorEquals": ["States.ALL"],
      "Next": "HandleAllErrors"
    }
  ]
}
```

**Generated Python:**
```python
try:
    result = context.step(process_payment(result))
except PaymentError as e:
    result = context.step(handle_payment_error({"error": str(e), **result}))
except Exception as e:
    result = context.step(handle_all_errors({"error": str(e), **result}))
```

## Complete Migration Example

**ASL Input (`order-workflow.asl.json`):**
```json
{
  "Comment": "Order Processing Workflow",
  "StartAt": "ReceiveOrder",
  "States": {
    "ReceiveOrder": {
      "Type": "Task",
      "Resource": "arn:aws:lambda:us-east-1:123456789:function:receive-order",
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
      "Resource": "arn:aws:lambda:us-east-1:123456789:function:process-payment",
      "Retry": [
        {
          "ErrorEquals": ["States.ALL"],
          "MaxAttempts": 3,
          "BackoffRate": 2.0
        }
      ],
      "Catch": [
        {
          "ErrorEquals": ["PaymentError"],
          "Next": "HandlePaymentError"
        }
      ],
      "Next": "WaitForConfirmation"
    },
    "WaitForConfirmation": {
      "Type": "Wait",
      "Seconds": 5,
      "Next": "ShipOrder"
    },
    "ShipOrder": {
      "Type": "Task",
      "Resource": "arn:aws:lambda:us-east-1:123456789:function:ship-order",
      "Next": "OrderComplete"
    },
    "RejectOrder": {
      "Type": "Task",
      "Resource": "arn:aws:lambda:us-east-1:123456789:function:reject-order",
      "Next": "OrderComplete"
    },
    "HandlePaymentError": {
      "Type": "Task",
      "Resource": "arn:aws:lambda:us-east-1:123456789:function:handle-payment-error",
      "Next": "RejectOrder"
    },
    "OrderComplete": {
      "Type": "Succeed"
    }
  }
}
```

**Convert:**
```bash
durable-lambda convert order-workflow.asl.json -o handler.py
```

**Generated Python:**
```python
"""Generated Durable Lambda workflow: Order Processing Workflow"""

from aws_durable_execution_sdk_python.config import Duration
from aws_durable_execution_sdk_python.context import (
    DurableContext,
    StepContext,
    durable_step,
)
from aws_durable_execution_sdk_python.execution import durable_execution


@durable_step
def receive_order(step_context: StepContext, data: dict) -> dict:
    """Execute step: receive-order."""
    step_context.logger.info("receive-order")
    return data


@durable_step(retry_count=3)
def process_payment(step_context: StepContext, data: dict) -> dict:
    """Execute step: process-payment."""
    step_context.logger.info("process-payment")
    return data


@durable_step
def ship_order(step_context: StepContext, data: dict) -> dict:
    """Execute step: ship-order."""
    step_context.logger.info("ship-order")
    return data


@durable_step
def reject_order(step_context: StepContext, data: dict) -> dict:
    """Execute step: reject-order."""
    step_context.logger.info("reject-order")
    return data


@durable_step
def handle_payment_error(step_context: StepContext, data: dict) -> dict:
    """Execute step: handle-payment-error."""
    step_context.logger.info("handle-payment-error")
    return data


@durable_step
def order_complete(step_context: StepContext, data: dict) -> dict:
    """Execute step: Success."""
    step_context.logger.info("Success")
    return data


@durable_execution
def lambda_handler(event: dict, context: DurableContext) -> dict:
    """Main handler for Order Processing Workflow workflow."""
    result = event

    # Step: receive-order
    result = context.step(receive_order(result))

    # Decision: ValidateOrder
    if result.get("valid") == True:
        # Step: process-payment
        try:
            result = context.step(process_payment(result))
        except PaymentError as e:
            result = context.step(handle_payment_error({"error": str(e), **result}))
            result = context.step(reject_order(result))

        # Wait: WaitForConfirmation
        context.wait(Duration.from_seconds(5))

        # Step: ship-order
        result = context.step(ship_order(result))
    else:
        # Step: reject-order
        result = context.step(reject_order(result))

    # Step: Success
    result = context.step(order_complete(result))

    return {
        "statusCode": 200,
        "body": result
    }
```

## Migration Checklist

1. **Export ASL**: Get your Step Functions definition as JSON
2. **Validate**: `durable-lambda validate workflow.asl.json`
3. **Convert**: `durable-lambda convert workflow.asl.json -o handler.py`
4. **Review**: Check generated code for TODO comments
5. **Implement**: Fill in business logic in step functions
6. **Test**: Add unit tests for step functions
7. **Deploy**: Deploy to AWS Lambda

## Limitations

| ASL Feature | Status |
|-------------|--------|
| Task with Lambda ARN | Supported (extracts function name) |
| Task with Activity ARN | Partial (needs manual implementation) |
| Dynamic waits (SecondsPath) | Requires manual adjustment |
| Absolute timestamps | Not directly supported |
| InputPath/OutputPath/ResultPath | Not preserved (manual adjustment) |
| Intrinsic functions | Not supported |
| JSONata expressions | Not supported |

## Tips

1. **Review generated code**: ASL semantics may differ from Durable Lambda
2. **Test thoroughly**: Especially error handling and retry behavior
3. **Manual adjustments**: Some ASL features need manual implementation
4. **Export to YAML**: `durable-lambda export workflow.asl.json --to yaml` for easier editing
