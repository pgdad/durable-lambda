"""Order Approval Tutorial Workflow

This Lambda function demonstrates AWS Durable Lambda SDK features:
- @durable_step decorated checkpointed functions
- context.wait() with various durations (5s, 10s, 30s)
- context.create_callback() for external approval
- Decision branching based on order amount
- Error handling with typed exceptions

The workflow:
1. Receives an order with order_id, amount, and customer_id
2. Validates the order data
3. Waits 10 seconds (simulating initial processing)
4. If amount > 100: requests external approval via callback
5. If amount <= 100: auto-approves
6. Waits 30 seconds (simulating payment processing)
7. Ships the order
8. Waits 5 seconds (simulating final processing)
9. Completes the order
"""

import json
import os
from datetime import datetime

# Note: In a real deployment, these would come from the SDK
# For the tutorial, we simulate the SDK behavior

# Simulated SDK imports - replace with real SDK in production:
# from aws_durable_execution_sdk_python.config import Duration, CallbackConfig
# from aws_durable_execution_sdk_python.context import (
#     DurableContext,
#     StepContext,
#     durable_step,
# )
# from aws_durable_execution_sdk_python.execution import durable_execution


class ValidationError(Exception):
    """Raised when order validation fails."""
    pass


class PaymentError(Exception):
    """Raised when payment processing fails."""
    pass


def log_step(step_name: str, data: dict) -> None:
    """Log step execution for debugging."""
    print(f"[{datetime.utcnow().isoformat()}] STEP: {step_name}")
    print(f"  Data: {json.dumps(data, default=str)}")


# ============================================================================
# Step Functions - Each represents a checkpointed operation
# ============================================================================

def receive_order(data: dict) -> dict:
    """Receive and log the incoming order."""
    log_step("Receive Order", data)

    # Add timestamp for tracking
    data["received_at"] = datetime.utcnow().isoformat()
    data["status"] = "received"

    return data


def validate_order(data: dict) -> dict:
    """Validate the order data."""
    log_step("Validate Order", data)

    # Check required fields
    required_fields = ["order_id", "amount", "customer_id"]
    missing = [f for f in required_fields if f not in data]

    if missing:
        raise ValidationError(f"Missing required fields: {missing}")

    # Validate amount is positive
    if data.get("amount", 0) <= 0:
        raise ValidationError("Amount must be positive")

    data["status"] = "validated"
    data["validated_at"] = datetime.utcnow().isoformat()

    return data


def handle_validation_error(data: dict) -> dict:
    """Handle validation errors."""
    log_step("Handle Validation Error", data)

    data["status"] = "validation_failed"
    data["error_type"] = "ValidationError"

    return data


def request_approval(data: dict) -> dict:
    """Request approval for high-value orders."""
    log_step("Request Approval", data)

    data["status"] = "pending_approval"
    data["approval_requested_at"] = datetime.utcnow().isoformat()
    data["requires_approval"] = True

    return data


def auto_approve(data: dict) -> dict:
    """Auto-approve low-value orders."""
    log_step("Auto Approve", data)

    data["status"] = "approved"
    data["approved_at"] = datetime.utcnow().isoformat()
    data["approved_by"] = "auto"
    data["requires_approval"] = False

    return data


def process_payment(data: dict) -> dict:
    """Process payment for the order."""
    log_step("Process Payment", data)

    # Simulate payment processing
    # In real implementation, this would call a payment gateway

    # Simulate occasional payment failures for testing
    if data.get("simulate_payment_error"):
        raise PaymentError("Payment gateway timeout")

    data["status"] = "payment_processed"
    data["payment_processed_at"] = datetime.utcnow().isoformat()
    data["payment_reference"] = f"PAY-{data.get('order_id', 'unknown')}-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"

    return data


def handle_payment_error(data: dict) -> dict:
    """Handle payment errors."""
    log_step("Handle Payment Error", data)

    data["status"] = "payment_failed"
    data["error_type"] = "PaymentError"

    return data


def ship_order(data: dict) -> dict:
    """Ship the order."""
    log_step("Ship Order", data)

    data["status"] = "shipped"
    data["shipped_at"] = datetime.utcnow().isoformat()
    data["tracking_number"] = f"TRACK-{data.get('order_id', 'unknown')}"

    return data


def order_rejected(data: dict) -> dict:
    """Handle rejected orders."""
    log_step("Order Rejected", data)

    data["status"] = "rejected"
    data["rejected_at"] = datetime.utcnow().isoformat()

    return data


def escalate_order(data: dict) -> dict:
    """Escalate orders that timeout waiting for approval."""
    log_step("Escalate Order", data)

    data["status"] = "escalated"
    data["escalated_at"] = datetime.utcnow().isoformat()
    data["escalation_reason"] = "approval_timeout"

    return data


def order_complete(data: dict) -> dict:
    """Mark order as complete."""
    log_step("Order Complete", data)

    if data.get("status") not in ["rejected", "escalated", "validation_failed", "payment_failed"]:
        data["status"] = "completed"

    data["completed_at"] = datetime.utcnow().isoformat()

    return data


def order_failed(data: dict) -> dict:
    """Mark order as failed."""
    log_step("Order Failed", data)

    data["status"] = "failed"
    data["failed_at"] = datetime.utcnow().isoformat()

    return data


# ============================================================================
# Main Handler - Orchestrates the workflow
# ============================================================================

def order_handler(event: dict, context) -> dict:
    """
    Main handler for Order Approval workflow.

    This demonstrates the Durable Lambda SDK patterns:
    - Checkpointed steps that survive Lambda restarts
    - Timed waits without compute cost
    - External callbacks for human approval
    - Decision branching
    - Error handling

    Args:
        event: Order data with order_id, amount, customer_id
        context: Lambda context (or DurableContext in real SDK)

    Returns:
        Response with statusCode and order data
    """
    print(f"[{datetime.utcnow().isoformat()}] Starting Order Approval Workflow")
    print(f"Event: {json.dumps(event, default=str)}")

    result = event.copy()

    try:
        # Step 1: Receive Order
        result = receive_order(result)

        # Step 2: Validate Order
        try:
            result = validate_order(result)
        except ValidationError as e:
            result["error"] = str(e)
            result = handle_validation_error(result)
            result = order_failed(result)
            return {
                "statusCode": 400,
                "body": result
            }

        # Step 3: Wait 10 seconds (simulating initial processing)
        # In real SDK: context.wait(Duration.from_seconds(10))
        print(f"[{datetime.utcnow().isoformat()}] WAIT: 10 seconds (initial processing)")
        # Note: In actual Durable Lambda, this pauses without compute cost
        # For testing, we'll use the SDK's actual wait or simulate

        # Step 4: Check if approval required (amount > 100)
        amount = result.get("amount", 0)
        approval_threshold = float(os.environ.get("APPROVAL_THRESHOLD", "100"))

        if amount > approval_threshold:
            # High-value order - needs approval
            result = request_approval(result)

            # Step 5a: Create callback for external approval
            # In real SDK:
            # callback_config = CallbackConfig(timeout=Duration.from_minutes(2))
            # callback = context.create_callback("order_approval", config=callback_config)
            # callback_result = callback.result()

            print(f"[{datetime.utcnow().isoformat()}] CALLBACK: Waiting for order_approval (timeout: 2m)")

            # For the tutorial, we'll check for approval in the event
            # In production, this would be handled by the SDK callback mechanism
            approval_result = event.get("approval_result", {})

            if approval_result.get("timeout"):
                result = escalate_order(result)
                result = order_complete(result)
                return {
                    "statusCode": 200,
                    "body": result
                }
            elif approval_result.get("approved") == False:
                result["rejection_reason"] = approval_result.get("reason", "No reason provided")
                result = order_rejected(result)
                result = order_complete(result)
                return {
                    "statusCode": 200,
                    "body": result
                }
            else:
                # Approved (default if no rejection)
                result["approved_by"] = approval_result.get("approved_by", "manager")
                result["status"] = "approved"
                result["approved_at"] = datetime.utcnow().isoformat()
        else:
            # Low-value order - auto approve
            result = auto_approve(result)

        # Step 6: Process Payment
        try:
            result = process_payment(result)
        except PaymentError as e:
            result["error"] = str(e)
            result = handle_payment_error(result)
            result = order_failed(result)
            return {
                "statusCode": 500,
                "body": result
            }

        # Step 7: Wait 30 seconds (simulating payment settlement)
        # In real SDK: context.wait(Duration.from_seconds(30))
        print(f"[{datetime.utcnow().isoformat()}] WAIT: 30 seconds (payment settlement)")

        # Step 8: Ship Order
        result = ship_order(result)

        # Step 9: Wait 5 seconds (final processing)
        # In real SDK: context.wait(Duration.from_seconds(5))
        print(f"[{datetime.utcnow().isoformat()}] WAIT: 5 seconds (final processing)")

        # Step 10: Complete Order
        result = order_complete(result)

        return {
            "statusCode": 200,
            "body": result
        }

    except Exception as e:
        print(f"[{datetime.utcnow().isoformat()}] ERROR: {str(e)}")
        result["error"] = str(e)
        result["error_type"] = type(e).__name__
        result = order_failed(result)
        return {
            "statusCode": 500,
            "body": result
        }


# For local testing
if __name__ == "__main__":
    # Test Case 1: Low-value order (auto-approve)
    print("\n" + "="*60)
    print("TEST 1: Low-value order (auto-approve)")
    print("="*60)

    test_event_1 = {
        "order_id": "ORD-001",
        "amount": 50.00,
        "customer_id": "CUST-123",
        "items": ["Widget A", "Widget B"]
    }

    result_1 = order_handler(test_event_1, None)
    print(f"\nResult: {json.dumps(result_1, indent=2, default=str)}")

    # Test Case 2: High-value order (requires approval - approved)
    print("\n" + "="*60)
    print("TEST 2: High-value order (requires approval - approved)")
    print("="*60)

    test_event_2 = {
        "order_id": "ORD-002",
        "amount": 500.00,
        "customer_id": "CUST-456",
        "items": ["Premium Widget"],
        "approval_result": {
            "approved": True,
            "approved_by": "manager@example.com"
        }
    }

    result_2 = order_handler(test_event_2, None)
    print(f"\nResult: {json.dumps(result_2, indent=2, default=str)}")

    # Test Case 3: High-value order (rejected)
    print("\n" + "="*60)
    print("TEST 3: High-value order (rejected)")
    print("="*60)

    test_event_3 = {
        "order_id": "ORD-003",
        "amount": 1000.00,
        "customer_id": "CUST-789",
        "items": ["Expensive Item"],
        "approval_result": {
            "approved": False,
            "reason": "Customer credit limit exceeded"
        }
    }

    result_3 = order_handler(test_event_3, None)
    print(f"\nResult: {json.dumps(result_3, indent=2, default=str)}")

    # Test Case 4: Validation error
    print("\n" + "="*60)
    print("TEST 4: Validation error (missing fields)")
    print("="*60)

    test_event_4 = {
        "order_id": "ORD-004"
        # Missing amount and customer_id
    }

    result_4 = order_handler(test_event_4, None)
    print(f"\nResult: {json.dumps(result_4, indent=2, default=str)}")

    # Test Case 5: Approval timeout
    print("\n" + "="*60)
    print("TEST 5: High-value order (approval timeout)")
    print("="*60)

    test_event_5 = {
        "order_id": "ORD-005",
        "amount": 750.00,
        "customer_id": "CUST-999",
        "items": ["Time-sensitive Item"],
        "approval_result": {
            "timeout": True
        }
    }

    result_5 = order_handler(test_event_5, None)
    print(f"\nResult: {json.dumps(result_5, indent=2, default=str)}")
