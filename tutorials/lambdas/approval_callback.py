"""Approval Callback Lambda

This Lambda simulates an external approval system that responds to callback requests.
In a real scenario, this would be triggered by:
- A human approver clicking a link in an email
- An API call from an approval UI
- An automated approval system

This Lambda demonstrates how to respond to Durable Lambda callbacks.

Environment Variables:
- WORKFLOW_LAMBDA_ARN: ARN of the order workflow Lambda to callback
- AUTO_APPROVE_THRESHOLD: Amount below which orders are auto-approved (default: 500)
"""

import json
import os
import random
import boto3
from datetime import datetime


def approval_callback_handler(event: dict, context) -> dict:
    """
    Handle approval callback requests.

    This can be invoked in two modes:
    1. API Gateway mode: Receives HTTP request with approval decision
    2. Direct invocation mode: Receives approval request directly

    Event structure (API Gateway):
    {
        "body": "{\"order_id\": \"...\", \"action\": \"approve|reject\", \"reason\": \"...\"}"
    }

    Event structure (Direct):
    {
        "order_id": "...",
        "callback_id": "...",
        "action": "approve|reject|auto",
        "reason": "...",
        "approved_by": "..."
    }
    """
    print(f"[{datetime.utcnow().isoformat()}] Approval Callback Handler invoked")
    print(f"Event: {json.dumps(event, default=str)}")

    # Parse event - handle both API Gateway and direct invocation
    if "body" in event:
        # API Gateway invocation
        try:
            body = json.loads(event["body"]) if isinstance(event["body"], str) else event["body"]
        except json.JSONDecodeError:
            return {
                "statusCode": 400,
                "body": json.dumps({"error": "Invalid JSON in request body"})
            }
    else:
        # Direct invocation
        body = event

    order_id = body.get("order_id")
    callback_id = body.get("callback_id")
    action = body.get("action", "auto")
    reason = body.get("reason", "")
    approved_by = body.get("approved_by", "approval_system")
    amount = body.get("amount", 0)

    if not order_id:
        return {
            "statusCode": 400,
            "body": json.dumps({"error": "order_id is required"})
        }

    # Determine approval decision
    if action == "auto":
        # Auto-decision based on amount
        auto_threshold = float(os.environ.get("AUTO_APPROVE_THRESHOLD", "500"))
        if amount <= auto_threshold:
            action = "approve"
            reason = f"Auto-approved: amount ${amount} is below threshold ${auto_threshold}"
            approved_by = "auto_approval_system"
        else:
            # Simulate random decision for demo purposes
            # In production, this would wait for human input
            action = random.choice(["approve", "reject"])
            if action == "approve":
                reason = "Approved by manager review"
                approved_by = "manager@example.com"
            else:
                reason = "Rejected: requires additional documentation"
                approved_by = "manager@example.com"

    # Build callback response
    callback_response = {
        "order_id": order_id,
        "callback_id": callback_id,
        "approved": action == "approve",
        "reason": reason,
        "approved_by": approved_by,
        "decided_at": datetime.utcnow().isoformat()
    }

    print(f"[{datetime.utcnow().isoformat()}] Callback response: {json.dumps(callback_response)}")

    # In a real Durable Lambda setup, we would call the SDK to complete the callback:
    # from aws_durable_execution_sdk_python import complete_callback
    # complete_callback(callback_id, callback_response)

    # For the tutorial, we'll return the response and optionally invoke the workflow
    workflow_arn = os.environ.get("WORKFLOW_LAMBDA_ARN")
    if workflow_arn and callback_id:
        try:
            lambda_client = boto3.client("lambda", region_name=os.environ.get("AWS_REGION", "us-east-2"))

            # In production with real SDK, you'd use the callback mechanism
            # Here we demonstrate the pattern by invoking the workflow
            print(f"[{datetime.utcnow().isoformat()}] Would complete callback {callback_id}")

        except Exception as e:
            print(f"[{datetime.utcnow().isoformat()}] Error: {str(e)}")

    return {
        "statusCode": 200,
        "headers": {
            "Content-Type": "application/json"
        },
        "body": json.dumps({
            "message": f"Order {order_id} has been {'approved' if callback_response['approved'] else 'rejected'}",
            "callback_response": callback_response
        })
    }


def simulate_approval_decision(order_id: str, amount: float) -> dict:
    """
    Simulate an approval decision for testing.

    This function demonstrates what a real approval workflow might do:
    - Check business rules
    - Apply auto-approval thresholds
    - Route to appropriate approver
    """
    auto_threshold = float(os.environ.get("AUTO_APPROVE_THRESHOLD", "500"))

    if amount <= auto_threshold:
        return {
            "approved": True,
            "reason": f"Auto-approved: amount ${amount} is within auto-approval limit",
            "approved_by": "auto_system"
        }

    # For amounts between threshold and 2x threshold, require manager approval
    if amount <= auto_threshold * 2:
        # Simulate manager decision (in real world, this would wait for input)
        return {
            "approved": True,
            "reason": "Approved by manager",
            "approved_by": "manager@example.com"
        }

    # For very high amounts, require VP approval
    return {
        "approved": random.choice([True, False]),
        "reason": "VP review required for high-value orders",
        "approved_by": "vp@example.com"
    }


# For local testing
if __name__ == "__main__":
    print("\n" + "="*60)
    print("TEST 1: Auto-approve (low amount)")
    print("="*60)

    test_event_1 = {
        "order_id": "ORD-001",
        "callback_id": "CB-001",
        "action": "auto",
        "amount": 50.00
    }

    result_1 = approval_callback_handler(test_event_1, None)
    print(f"\nResult: {json.dumps(json.loads(result_1['body']), indent=2)}")

    print("\n" + "="*60)
    print("TEST 2: Manual approve")
    print("="*60)

    test_event_2 = {
        "order_id": "ORD-002",
        "callback_id": "CB-002",
        "action": "approve",
        "reason": "Manager approved after review",
        "approved_by": "john.manager@example.com"
    }

    result_2 = approval_callback_handler(test_event_2, None)
    print(f"\nResult: {json.dumps(json.loads(result_2['body']), indent=2)}")

    print("\n" + "="*60)
    print("TEST 3: Manual reject")
    print("="*60)

    test_event_3 = {
        "order_id": "ORD-003",
        "callback_id": "CB-003",
        "action": "reject",
        "reason": "Customer has outstanding balance"
    }

    result_3 = approval_callback_handler(test_event_3, None)
    print(f"\nResult: {json.dumps(json.loads(result_3['body']), indent=2)}")

    print("\n" + "="*60)
    print("TEST 4: API Gateway format")
    print("="*60)

    test_event_4 = {
        "body": json.dumps({
            "order_id": "ORD-004",
            "action": "approve",
            "approved_by": "api_user"
        })
    }

    result_4 = approval_callback_handler(test_event_4, None)
    print(f"\nResult: {json.dumps(json.loads(result_4['body']), indent=2)}")
