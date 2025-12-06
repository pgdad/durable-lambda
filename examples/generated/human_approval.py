"""Generated Durable Lambda workflow: workflow
"""

from aws_durable_execution_sdk_python.config import Duration, CallbackConfig
from aws_durable_execution_sdk_python.context import (
    DurableContext,
    StepContext,
    durable_step,
)
from aws_durable_execution_sdk_python.execution import durable_execution

@durable_step
def start(step_context: StepContext, data: dict) -> dict:
    """Execute step: Submit Request."""
    step_context.logger.info("Submit Request")
    # TODO: Implement start logic
    return data

@durable_step
def prepare(step_context: StepContext, data: dict) -> dict:
    """Execute step: Prepare Review Package."""
    step_context.logger.info("Prepare Review Package")
    # TODO: Implement prepare logic
    return data

@durable_step
def rejected(step_context: StepContext, data: dict) -> dict:
    """Execute step: Request Rejected."""
    step_context.logger.info("Request Rejected")
    # TODO: Implement rejected logic
    return data

@durable_step
def escalate(step_context: StepContext, data: dict) -> dict:
    """Execute step: Escalate to Director."""
    step_context.logger.info("Escalate to Director")
    # TODO: Implement escalate logic
    return data

@durable_step
def approved(step_context: StepContext, data: dict) -> dict:
    """Execute step: Request Approved."""
    step_context.logger.info("Request Approved")
    # TODO: Implement approved logic
    return data

@durable_step
def auto_reject(step_context: StepContext, data: dict) -> dict:
    """Execute step: Auto-Reject."""
    step_context.logger.info("Auto-Reject")
    # TODO: Implement auto_reject logic
    return data

@durable_step
def execute(step_context: StepContext, data: dict) -> dict:
    """Execute step: Execute Request."""
    step_context.logger.info("Execute Request")
    # TODO: Implement execute logic
    return data

@durable_step
def notify(step_context: StepContext, data: dict) -> dict:
    """Execute step: Notify Requester."""
    step_context.logger.info("Notify Requester")
    # TODO: Implement notify logic
    return data

@durable_step
def end(step_context: StepContext, data: dict) -> dict:
    """Execute step: Complete."""
    step_context.logger.info("Complete")
    # TODO: Implement end logic
    return data

@durable_step
def notify_reject(step_context: StepContext, data: dict) -> dict:
    """Execute step: Notify Rejection."""
    step_context.logger.info("Notify Rejection")
    # TODO: Implement notify_reject logic
    return data


@durable_execution
def lambda_handler(event: dict, context: DurableContext) -> dict:
    """Main handler for workflow workflow."""
    result = event
    
    # Step: Submit Request
    result = context.step(start(result))
    
    # Step: Prepare Review Package
    result = context.step(prepare(result))
    
    # Callback: callback:manager_review timeout=48h heartbeat=4h
    callback_config = CallbackConfig(
        timeout=Duration.from_days(2),
        heartbeat_timeout=Duration.from_hours(4),
    )
    callback = context.create_callback("manager_review", config=callback_config)
    
    # Send callback_id to external system
    # callback.callback_id contains the ID for external responses
    
    try:
        callback_result = callback.result()
    
        if callback_result.get("approved", True):
            # Decision: Needs VP Approval?
            if result.get("valid"):
                # Callback: callback:vp_approval timeout=24h
                callback_config = CallbackConfig(
                    timeout=Duration.from_days(1),
                )
                callback = context.create_callback("vp_approval", config=callback_config)
    
                # Send callback_id to external system
                # callback.callback_id contains the ID for external responses
    
                try:
                    callback_result = callback.result()
    
                    if callback_result.get("approved", True):
                        # Step: Request Approved
                        result = context.step(approved(result))
    
                        # Step: Execute Request
                        result = context.step(execute(result))
    
                        # Step: Notify Requester
                        result = context.step(notify(result))
    
                        # Step: Complete
                        result = context.step(end(result))
                    else:
                        # Step: Request Rejected
                        result = context.step(rejected(result))
    
                        # Step: Notify Rejection
                        result = context.step(notify_reject(result))
    
                        # Step: Complete
                        result = context.step(end(result))
    
                except TimeoutError:
                    # Step: Auto-Reject
                    result = context.step(auto_reject(result))
    
                    # Step: Notify Rejection
                    result = context.step(notify_reject(result))
    
                    # Step: Complete
                    result = context.step(end(result))
            else:
                # Step: Request Approved
                result = context.step(approved(result))
    
                # Step: Execute Request
                result = context.step(execute(result))
    
                # Step: Notify Requester
                result = context.step(notify(result))
    
                # Step: Complete
                result = context.step(end(result))
        else:
            # Step: Request Rejected
            result = context.step(rejected(result))
    
            # Step: Notify Rejection
            result = context.step(notify_reject(result))
    
            # Step: Complete
            result = context.step(end(result))
    
    except TimeoutError:
        # Step: Escalate to Director
        result = context.step(escalate(result))
    
        # Callback: callback:director_review timeout=12h
        callback_config = CallbackConfig(
            timeout=Duration.from_hours(12),
        )
        callback = context.create_callback("director_review", config=callback_config)
    
        # Send callback_id to external system
        # callback.callback_id contains the ID for external responses
    
        try:
            callback_result = callback.result()
    
            if callback_result.get("approved", True):
                # Step: Request Approved
                result = context.step(approved(result))
    
                # Step: Execute Request
                result = context.step(execute(result))
    
                # Step: Notify Requester
                result = context.step(notify(result))
    
                # Step: Complete
                result = context.step(end(result))
            else:
                # Step: Request Rejected
                result = context.step(rejected(result))
    
                # Step: Notify Rejection
                result = context.step(notify_reject(result))
    
                # Step: Complete
                result = context.step(end(result))
    
        except TimeoutError:
            # Step: Auto-Reject
            result = context.step(auto_reject(result))
    
            # Step: Notify Rejection
            result = context.step(notify_reject(result))
    
            # Step: Complete
            result = context.step(end(result))
    
    return {
        "statusCode": 200,
        "body": result
    }