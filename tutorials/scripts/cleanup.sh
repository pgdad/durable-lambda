#!/bin/bash
# Cleanup Durable Lambda Tutorial resources
#
# Usage: ./cleanup.sh [stack-name]

set -e

STACK_NAME="${1:-durable-lambda-tutorial}"
AWS_REGION="${AWS_REGION:-us-east-2}"
AWS_PROFILE="${AWS_PROFILE:-adfs}"

echo "========================================"
echo "Durable Lambda Tutorial Cleanup"
echo "========================================"
echo "Stack Name: $STACK_NAME"
echo "Region: $AWS_REGION"
echo "Profile: $AWS_PROFILE"
echo ""

read -p "Are you sure you want to delete all tutorial resources? (y/N) " -n 1 -r
echo ""

if [[ ! $REPLY =~ ^[Yy]$ ]]; then
    echo "Cancelled."
    exit 0
fi

echo "Deleting CloudFormation stack..."

aws cloudformation delete-stack \
    --stack-name "$STACK_NAME" \
    --region "$AWS_REGION" \
    --profile "$AWS_PROFILE"

echo "Waiting for stack deletion to complete..."

aws cloudformation wait stack-delete-complete \
    --stack-name "$STACK_NAME" \
    --region "$AWS_REGION" \
    --profile "$AWS_PROFILE"

echo ""
echo "========================================"
echo "Cleanup Complete!"
echo "========================================"
echo ""
echo "All tutorial resources have been deleted."
