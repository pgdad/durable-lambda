"""JSON Schema for YAML DSL validation."""

WORKFLOW_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "Durable Lambda Workflow DSL",
    "type": "object",
    "required": ["workflow", "steps"],
    "properties": {
        "workflow": {
            "type": "object",
            "required": ["name"],
            "properties": {
                "name": {"type": "string", "pattern": "^[a-zA-Z][a-zA-Z0-9_-]*$"},
                "version": {"type": "string"},
                "description": {"type": "string"},
            },
        },
        "steps": {
            "type": "array",
            "items": {"$ref": "#/definitions/step"},
            "minItems": 1,
        },
    },
    "definitions": {
        "step": {
            "type": "object",
            "required": ["id", "type"],
            "properties": {
                "id": {"type": "string", "pattern": "^[a-zA-Z_][a-zA-Z0-9_]*$"},
                "type": {
                    "type": "string",
                    "enum": [
                        "step",
                        "decision",
                        "wait",
                        "callback",
                        "parallel",
                        "loop",
                        "invoke",
                        "transaction",
                    ],
                },
                "label": {"type": "string"},
                "next": {"type": "string"},
                "terminal": {"type": "boolean"},
                # Step-specific
                "retry": {"type": "integer", "minimum": 0},
                "backoff": {"type": "string", "enum": ["exponential", "linear", "fixed"]},
                "timeout": {"type": "string", "pattern": "^\\d+[smhd]$"},
                "on_error": {"type": "string"},
                "on_error_types": {
                    "type": "object",
                    "additionalProperties": {"type": "string"},
                },
                # Decision-specific
                "field": {"type": "string"},
                "branches": {
                    "type": "object",
                    "additionalProperties": {"type": "string"},
                },
                "default": {"type": "string"},
                # Wait-specific
                "duration": {"type": "string", "pattern": "^\\d+[smhd]$"},
                # Callback-specific
                "name": {"type": "string"},
                "heartbeat": {"type": "string", "pattern": "^\\d+[smhd]$"},
                "on_success": {"type": "string"},
                "on_timeout": {"type": "string"},
                "on_reject": {"type": "string"},
                # Parallel-specific
                "steps": {
                    "type": "array",
                    "items": {"type": "string"},
                },
                "join": {"type": "string", "enum": ["all", "any", "n_of_m"]},
                # Loop-specific
                "over": {"type": "string"},
                "as": {"type": "string"},
                "body": {
                    "type": "array",
                    "items": {"type": "string"},
                },
                # Invoke-specific
                "handler": {"type": "string"},
                # Transaction-specific
                "on_rollback": {"type": "string"},
            },
        },
    },
}

# Step type requirements
STEP_TYPE_REQUIREMENTS = {
    "step": [],
    "decision": ["field", "branches"],
    "wait": ["duration"],
    "callback": ["name"],
    "parallel": ["steps"],
    "loop": ["over"],
    "invoke": ["handler"],
    "transaction": ["steps"],
}
