#!/bin/bash
# Deploy Durable Lambda Tutorial to AWS
#
# Usage: ./deploy.sh [stack-name]
#
# Prerequisites:
# - AWS CLI configured with appropriate credentials
# - Python 3.11+ installed
# - zip command available

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TUTORIAL_DIR="$(dirname "$SCRIPT_DIR")"
STACK_NAME="${1:-durable-lambda-tutorial}"
AWS_REGION="${AWS_REGION:-us-east-2}"
AWS_PROFILE="${AWS_PROFILE:-adfs}"

echo "========================================"
echo "Durable Lambda Tutorial Deployment"
echo "========================================"
echo "Stack Name: $STACK_NAME"
echo "Region: $AWS_REGION"
echo "Profile: $AWS_PROFILE"
echo ""

# Create temporary directory for packaging
TEMP_DIR=$(mktemp -d)
trap "rm -rf $TEMP_DIR" EXIT

echo "1. Packaging Lambda functions..."

# Package Order Workflow Lambda
echo "   - Packaging order_workflow.py"
cp "$TUTORIAL_DIR/lambdas/order_workflow.py" "$TEMP_DIR/"
cd "$TEMP_DIR"
zip -q order_workflow.zip order_workflow.py

# Package Approval Callback Lambda
echo "   - Packaging approval_callback.py"
cp "$TUTORIAL_DIR/lambdas/approval_callback.py" "$TEMP_DIR/"
zip -q approval_callback.zip approval_callback.py

echo "   Done."
echo ""

echo "2. Creating/Updating CloudFormation stack..."

# Check if stack exists
if aws cloudformation describe-stacks --stack-name "$STACK_NAME" --region "$AWS_REGION" --profile "$AWS_PROFILE" &>/dev/null; then
    echo "   Stack exists, updating..."
    ACTION="update-stack"
else
    echo "   Creating new stack..."
    ACTION="create-stack"
fi

# Deploy CloudFormation stack
aws cloudformation $ACTION \
    --stack-name "$STACK_NAME" \
    --template-body "file://$TUTORIAL_DIR/cloudformation.yaml" \
    --capabilities CAPABILITY_NAMED_IAM \
    --region "$AWS_REGION" \
    --profile "$AWS_PROFILE" \
    --parameters ParameterKey=ApprovalThreshold,ParameterValue=100 \
    2>&1 || true

echo "   Waiting for stack operation to complete..."
aws cloudformation wait stack-$([[ "$ACTION" == "create-stack" ]] && echo "create" || echo "update")-complete \
    --stack-name "$STACK_NAME" \
    --region "$AWS_REGION" \
    --profile "$AWS_PROFILE" \
    2>&1 || echo "   (Stack may already be up to date)"

echo "   Done."
echo ""

echo "3. Uploading Lambda code..."

# Get function names from stack outputs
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

echo "   - Updating $ORDER_FUNCTION"
aws lambda update-function-code \
    --function-name "$ORDER_FUNCTION" \
    --zip-file "fileb://$TEMP_DIR/order_workflow.zip" \
    --region "$AWS_REGION" \
    --profile "$AWS_PROFILE" \
    --query "FunctionArn" \
    --output text

echo "   - Updating $CALLBACK_FUNCTION"
aws lambda update-function-code \
    --function-name "$CALLBACK_FUNCTION" \
    --zip-file "fileb://$TEMP_DIR/approval_callback.zip" \
    --region "$AWS_REGION" \
    --profile "$AWS_PROFILE" \
    --query "FunctionArn" \
    --output text

echo "   Done."
echo ""

echo "4. Getting deployment outputs..."

API_ENDPOINT=$(aws cloudformation describe-stacks \
    --stack-name "$STACK_NAME" \
    --region "$AWS_REGION" \
    --profile "$AWS_PROFILE" \
    --query "Stacks[0].Outputs[?OutputKey=='ApprovalApiEndpoint'].OutputValue" \
    --output text)

ORDER_ARN=$(aws cloudformation describe-stacks \
    --stack-name "$STACK_NAME" \
    --region "$AWS_REGION" \
    --profile "$AWS_PROFILE" \
    --query "Stacks[0].Outputs[?OutputKey=='OrderWorkflowFunctionArn'].OutputValue" \
    --output text)

CALLBACK_ARN=$(aws cloudformation describe-stacks \
    --stack-name "$STACK_NAME" \
    --region "$AWS_REGION" \
    --profile "$AWS_PROFILE" \
    --query "Stacks[0].Outputs[?OutputKey=='ApprovalCallbackFunctionArn'].OutputValue" \
    --output text)

echo ""
echo "========================================"
echo "Deployment Complete!"
echo "========================================"
echo ""
echo "Resources:"
echo "  Order Workflow Lambda: $ORDER_ARN"
echo "  Approval Callback Lambda: $CALLBACK_ARN"
echo "  Approval API Endpoint: $API_ENDPOINT"
echo ""
echo "Test Commands:"
echo ""
echo "# Test 1: Low-value order (auto-approve)"
echo "aws lambda invoke --function-name $ORDER_FUNCTION \\"
echo "    --payload '{\"order_id\":\"ORD-001\",\"amount\":50,\"customer_id\":\"CUST-123\"}' \\"
echo "    --region $AWS_REGION --profile $AWS_PROFILE \\"
echo "    --cli-binary-format raw-in-base64-out response.json && cat response.json"
echo ""
echo "# Test 2: High-value order (requires approval - pre-approved)"
echo "aws lambda invoke --function-name $ORDER_FUNCTION \\"
echo "    --payload '{\"order_id\":\"ORD-002\",\"amount\":500,\"customer_id\":\"CUST-456\",\"approval_result\":{\"approved\":true}}' \\"
echo "    --region $AWS_REGION --profile $AWS_PROFILE \\"
echo "    --cli-binary-format raw-in-base64-out response.json && cat response.json"
echo ""
echo "# Test 3: High-value order (rejected)"
echo "aws lambda invoke --function-name $ORDER_FUNCTION \\"
echo "    --payload '{\"order_id\":\"ORD-003\",\"amount\":1000,\"customer_id\":\"CUST-789\",\"approval_result\":{\"approved\":false,\"reason\":\"Budget exceeded\"}}' \\"
echo "    --region $AWS_REGION --profile $AWS_PROFILE \\"
echo "    --cli-binary-format raw-in-base64-out response.json && cat response.json"
echo ""
echo "# Test approval callback API"
echo "curl -X POST $API_ENDPOINT \\"
echo "    -H 'Content-Type: application/json' \\"
echo "    -d '{\"order_id\":\"ORD-005\",\"action\":\"approve\"}'"
echo ""
