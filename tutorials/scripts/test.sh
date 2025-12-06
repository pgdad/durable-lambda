#!/bin/bash
# Test Durable Lambda Tutorial
#
# Usage: ./test.sh [stack-name]
#
# Runs test cases against deployed Lambda functions

set -e

STACK_NAME="${1:-durable-lambda-tutorial}"
AWS_REGION="${AWS_REGION:-us-east-2}"
AWS_PROFILE="${AWS_PROFILE:-adfs}"

echo "========================================"
echo "Durable Lambda Tutorial Tests"
echo "========================================"
echo "Stack Name: $STACK_NAME"
echo "Region: $AWS_REGION"
echo "Profile: $AWS_PROFILE"
echo ""

# Get function name
ORDER_FUNCTION=$(aws cloudformation describe-stacks \
    --stack-name "$STACK_NAME" \
    --region "$AWS_REGION" \
    --profile "$AWS_PROFILE" \
    --query "Stacks[0].Outputs[?OutputKey=='OrderWorkflowFunctionName'].OutputValue" \
    --output text)

CALLBACK_FUNCTION=$(aws cloudformation describe-stacks \
    --stack-name "$STACK_NAME" \
    --region "$AWS_REGION" \
    --profile "$AWS_PROFILE" \
    --query "Stacks[0].Outputs[?OutputKey=='ApprovalCallbackFunctionName'].OutputValue" \
    --output text)

API_ENDPOINT=$(aws cloudformation describe-stacks \
    --stack-name "$STACK_NAME" \
    --region "$AWS_REGION" \
    --profile "$AWS_PROFILE" \
    --query "Stacks[0].Outputs[?OutputKey=='ApprovalApiEndpoint'].OutputValue" \
    --output text)

echo "Order Function: $ORDER_FUNCTION"
echo "Callback Function: $CALLBACK_FUNCTION"
echo "API Endpoint: $API_ENDPOINT"
echo ""

run_test() {
    local test_name="$1"
    local payload="$2"

    echo "----------------------------------------"
    echo "TEST: $test_name"
    echo "----------------------------------------"
    echo "Payload: $payload"
    echo ""

    aws lambda invoke \
        --function-name "$ORDER_FUNCTION" \
        --payload "$payload" \
        --region "$AWS_REGION" \
        --profile "$AWS_PROFILE" \
        --cli-binary-format raw-in-base64-out \
        /tmp/response.json \
        --query "StatusCode" \
        --output text

    echo "Response:"
    cat /tmp/response.json | python3 -m json.tool 2>/dev/null || cat /tmp/response.json
    echo ""
    echo ""
}

# Test 1: Low-value order (auto-approve)
# Demonstrates: context.wait(10s), auto-approve path, context.wait(30s), context.wait(5s)
run_test "Low-value order (auto-approve, demonstrates all wait durations)" \
    '{"order_id":"ORD-TEST-001","amount":50,"customer_id":"CUST-123","items":["Widget A"]}'

# Test 2: High-value order - Approved
# Demonstrates: callback mechanism, approval flow
run_test "High-value order (manual approval required - approved)" \
    '{"order_id":"ORD-TEST-002","amount":500,"customer_id":"CUST-456","items":["Premium Widget"],"approval_result":{"approved":true,"approved_by":"manager@example.com"}}'

# Test 3: High-value order - Rejected
# Demonstrates: callback rejection path
run_test "High-value order (manual approval required - rejected)" \
    '{"order_id":"ORD-TEST-003","amount":1000,"customer_id":"CUST-789","items":["Expensive Item"],"approval_result":{"approved":false,"reason":"Customer credit limit exceeded"}}'

# Test 4: Validation error
# Demonstrates: error handling
run_test "Validation error (missing required fields)" \
    '{"order_id":"ORD-TEST-004"}'

# Test 5: Approval timeout
# Demonstrates: callback timeout handling
run_test "High-value order (approval timeout - escalation)" \
    '{"order_id":"ORD-TEST-005","amount":750,"customer_id":"CUST-999","items":["Time-sensitive Item"],"approval_result":{"timeout":true}}'

# Test 6: Callback Lambda directly
echo "----------------------------------------"
echo "TEST: Approval Callback Lambda (direct)"
echo "----------------------------------------"

aws lambda invoke \
    --function-name "$CALLBACK_FUNCTION" \
    --payload '{"order_id":"ORD-CALLBACK-001","callback_id":"CB-001","action":"approve","approved_by":"test@example.com"}' \
    --region "$AWS_REGION" \
    --profile "$AWS_PROFILE" \
    --cli-binary-format raw-in-base64-out \
    /tmp/callback_response.json \
    --query "StatusCode" \
    --output text

echo "Response:"
cat /tmp/callback_response.json | python3 -m json.tool 2>/dev/null || cat /tmp/callback_response.json
echo ""
echo ""

# Test 7: API Gateway endpoint
echo "----------------------------------------"
echo "TEST: Approval API (HTTP endpoint)"
echo "----------------------------------------"

if [ -n "$API_ENDPOINT" ]; then
    echo "Calling: $API_ENDPOINT"
    curl -s -X POST "$API_ENDPOINT" \
        -H "Content-Type: application/json" \
        -d '{"order_id":"ORD-API-001","action":"approve","approved_by":"api_user"}' \
        | python3 -m json.tool 2>/dev/null || echo "(Failed to parse response)"
    echo ""
else
    echo "API endpoint not available"
fi

echo ""
echo "========================================"
echo "Tests Complete!"
echo "========================================"
echo ""
echo "Check CloudWatch Logs for detailed execution:"
echo "  aws logs tail /aws/lambda/$ORDER_FUNCTION --follow --region $AWS_REGION --profile $AWS_PROFILE"
echo ""
