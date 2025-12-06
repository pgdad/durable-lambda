# Mermaid Flowchart to AWS Durable Lambda Converter

## Overview

A Python tool that parses Mermaid flowchart diagrams and generates AWS Lambda Durable Function implementations. The tool translates visual workflow definitions into executable Python code using the `aws_durable_execution_sdk_python` SDK.

## Architecture

```
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│  Mermaid Input  │────▶│  Parser/AST     │────▶│  Code Generator │
│  (.mmd file)    │     │  (flowchart)    │     │  (Python)       │
└─────────────────┘     └─────────────────┘     └─────────────────┘
                                                        │
                                                        ▼
                                              ┌─────────────────┐
                                              │  Lambda Output  │
                                              │  (.py file)     │
                                              └─────────────────┘
```

## Mermaid Syntax Specification

This section defines the formal syntax for representing AWS Durable Lambda operations in Mermaid flowcharts.

### Node Shape Mapping

| Mermaid Shape | Syntax | SDK Operation | Description |
|---------------|--------|---------------|-------------|
| Rectangle | `id[label]` | `@durable_step` | Checkpointed step function |
| Diamond | `id{label}` | `if/else` | Conditional branching |
| Stadium | `id([label])` | `context.wait()` | Timed wait (no compute cost) |
| Circle | `id((label))` | `context.create_callback()` | Wait for external callback |
| Subroutine | `id[[label]]` | Nested workflow | Call another durable function |
| Hexagon | `id{{label}}` | Loop construct | Iteration pattern |

### Edge Types

| Edge Syntax | Meaning | Generated Code |
|-------------|---------|----------------|
| `A --> B` | Sequential execution | Next step in flow |
| `A -->\|label\| B` | Conditional branch | `if label:` condition |
| `A -.-> B` | Error/exception path | `except:` handler |
| `A -.->|ErrorType| B` | Typed error path | `except ErrorType:` |
| `A ==> B` | Retry path | Retry configuration |

### Label Syntax for Operations

#### Step Nodes `[label]`
```
[Label]                        # Basic step
[Label retry=3]                # With retry count
[Label retry=3 backoff=exp]    # With exponential backoff
[Label timeout=30s]            # With timeout
```

**Pattern:** `^(?P<name>[^:]+?)(?:\s+(?P<opts>(?:\w+=\S+\s*)+))?$`

#### Wait Nodes `([label])`
```
([wait:30s])                   # Wait 30 seconds
([wait:5m])                    # Wait 5 minutes
([wait:2h])                    # Wait 2 hours
([wait:1d])                    # Wait 1 day
```

**Pattern:** `^wait:(?P<duration>\d+)(?P<unit>[smhd])$`

**Duration Units:**
- `s` = seconds → `Duration.from_seconds(n)`
- `m` = minutes → `Duration.from_minutes(n)`
- `h` = hours → `Duration.from_hours(n)`
- `d` = days → `Duration.from_days(n)`

#### Callback Nodes `((label))`
```
((callback:name))                              # Basic callback
((callback:name timeout=5m))                   # With timeout
((callback:name timeout=10m heartbeat=60s))   # With heartbeat
```

**Pattern:** `^callback:(?P<name>\w+)(?:\s+(?P<opts>(?:\w+=\S+\s*)+))?$`

**Callback Options:**
- `timeout=<duration>` → `CallbackConfig(timeout=Duration.from_X(n))`
- `heartbeat=<duration>` → `CallbackConfig(heartbeat_timeout=Duration.from_X(n))`

#### Decision Nodes `{label}`
```
{Is Valid?}                    # Decision question
{Check Status}                 # Decision action
```

Edge labels define the conditions:
```mermaid
D{Is Valid?} -->|yes| A[Accept]
D -->|no| B[Reject]
```

Generates:
```python
if result.get("is_valid"):  # Inferred from "yes" label
    ...
else:
    ...
```

#### Subroutine Nodes `[[label]]`
```
[[Process Subworkflow]]        # Call nested workflow
[[invoke:other_handler]]       # Explicit handler name
```

#### Loop/Hexagon Nodes `{{label}}`
```
{{foreach:items}}              # Iterate over items
{{while:condition}}            # While loop
{{retry:3}}                    # Retry block
```

### Subgraph Patterns

#### Parallel Execution
```mermaid
subgraph parallel_tasks [parallel]
    A[Task 1]
    B[Task 2]
    C[Task 3]
end
```

Generates concurrent step execution (results collected):
```python
results = [
    context.step(task_1(data)),
    context.step(task_2(data)),
    context.step(task_3(data)),
]
```

#### Try/Catch Block
```mermaid
subgraph try_block [try]
    A[Risky Operation]
end
A -.->|error| E[Handle Error]
```

Generates:
```python
try:
    result = context.step(risky_operation(data))
except Exception as e:
    result = context.step(handle_error({"error": str(e), **data}))
```

#### Transaction Block
```mermaid
subgraph transaction [transaction]
    A[Step 1]
    B[Step 2]
    C[Step 3]
end
transaction -.->|rollback| R[Rollback Handler]
```

### Complete Syntax Reference Table

| Operation | Mermaid Syntax | Generated Python |
|-----------|----------------|------------------|
| Step | `A[Do Thing]` | `context.step(do_thing(data))` |
| Step + retry | `A[Do Thing retry=3]` | `@durable_step` with retry config |
| Timed wait | `W([wait:30s])` | `context.wait(Duration.from_seconds(30))` |
| Callback | `C((callback:approval))` | `cb = context.create_callback("approval", ...)` |
| Callback + timeout | `C((callback:x timeout=5m))` | `CallbackConfig(timeout=Duration.from_minutes(5))` |
| Decision | `D{Valid?}` | `if ...:` / `else:` |
| Condition true | `D -->\|yes\| A` | `if result.get("valid"):` |
| Condition false | `D -->\|no\| B` | `else:` |
| Error path | `A -.-> E` | `except Exception:` |
| Typed error | `A -.->|ValueError| E` | `except ValueError:` |
| Parallel | `subgraph x [parallel]` | Multiple concurrent `context.step()` |
| Try block | `subgraph x [try]` | `try:` block |
| Nested call | `S[[Sub Workflow]]` | Invoke nested durable function |
| Loop | `L{{foreach:items}}` | `for item in items:` |

### Edge Label Conditions

Edge labels on decision nodes map to Python conditions:

| Edge Label | Generated Condition |
|------------|---------------------|
| `yes`, `true`, `valid` | `if result.get("valid"):` or `if result:` |
| `no`, `false`, `invalid` | `else:` |
| `success`, `ok` | `if result.get("success"):` |
| `error`, `fail`, `failure` | `except:` or `else:` |
| `<field>=<value>` | `if result.get("field") == "value":` |
| `<field>` | `if result.get("field"):` |

### Reserved Node IDs

These node IDs have special meaning:

| ID | Meaning |
|----|---------|
| `Start`, `start`, `BEGIN` | Entry point (first step) |
| `End`, `end`, `END` | Terminal node (return) |
| `Error`, `error`, `ERROR` | Error handler |

---

## Legacy Mapping (Simple Reference)

| Mermaid Element | Durable Lambda Concept |
|-----------------|------------------------|
| Rectangle node `[text]` | `@durable_step` function |
| Diamond node `{text}` | Conditional branching |
| Stadium node `([text])` | Wait operation (`context.wait()`) |
| Circle node `((text))` | Callback wait (`context.create_callback()`) |
| Subgraph | Grouped steps / logical section |
| Arrow `-->` | Sequential execution |
| Arrow with label `--\|condition\|-->` | Conditional branch |
| Start node (first node) | Handler entry point |
| End node (terminal nodes) | Return statement |

## Example Transformations

### Example 1: Basic Order Workflow

#### Input (Mermaid):
```mermaid
flowchart TD
    Start[Receive Order]
    Validate{Validate Order}
    Start --> Validate
    Validate -->|valid| Process[Process Payment retry=3]
    Validate -->|invalid| Reject[Reject Order]
    Process --> Wait([wait:5s])
    Wait --> Ship[Ship Order]
    Ship --> End[Complete]
    Reject --> End
```

#### Output (Python):
```python
from aws_durable_execution_sdk_python.config import Duration
from aws_durable_execution_sdk_python.context import DurableContext, StepContext, durable_step
from aws_durable_execution_sdk_python.execution import durable_execution

@durable_step
def receive_order(step_context: StepContext, event: dict) -> dict:
    step_context.logger.info("Receiving order")
    # TODO: Implement receive_order logic
    return {"order": event}

@durable_step
def validate_order(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Validating order")
    # TODO: Implement validation logic
    # Return {"valid": True/False, ...}
    return {"valid": True, **data}

@durable_step(retry_count=3)  # retry=3 from node label
def process_payment(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Processing payment")
    # TODO: Implement process_payment logic
    return data

@durable_step
def ship_order(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Shipping order")
    # TODO: Implement ship_order logic
    return data

@durable_step
def reject_order(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Rejecting order")
    # TODO: Implement reject_order logic
    return {"status": "rejected", **data}

@durable_step
def complete(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Order complete")
    return {"status": "completed", **data}

@durable_execution
def lambda_handler(event: dict, context: DurableContext) -> dict:
    # Step: Receive Order
    order_data = context.step(receive_order(event))

    # Decision: Validate Order
    validation_result = context.step(validate_order(order_data))

    if validation_result.get("valid"):
        # Step: Process Payment (retry=3)
        payment_result = context.step(process_payment(validation_result))

        # Wait: 5 seconds
        context.wait(Duration.from_seconds(5))

        # Step: Ship Order
        ship_result = context.step(ship_order(payment_result))

        # Step: Complete
        result = context.step(complete(ship_result))
    else:
        # Step: Reject Order
        reject_result = context.step(reject_order(validation_result))

        # Step: Complete
        result = context.step(complete(reject_result))

    return {
        "statusCode": 200,
        "body": result
    }
```

### Example 2: Callback with External Approval

#### Input (Mermaid):
```mermaid
flowchart TD
    Start[Submit Request]
    Start --> Send[Send for Approval]
    Send --> Wait((callback:approval timeout=10m heartbeat=60s))
    Wait -->|approved| Process[Process Request]
    Wait -->|rejected| Deny[Deny Request]
    Wait -->|timeout| Timeout[Handle Timeout]
    Process --> End[Complete]
    Deny --> End
    Timeout --> End
```

#### Output (Python):
```python
from aws_durable_execution_sdk_python.config import Duration, CallbackConfig
from aws_durable_execution_sdk_python.context import DurableContext, StepContext, durable_step
from aws_durable_execution_sdk_python.execution import durable_execution

@durable_step
def submit_request(step_context: StepContext, event: dict) -> dict:
    step_context.logger.info("Submitting request")
    # TODO: Implement submit_request logic
    return event

@durable_step
def send_for_approval(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Sending for approval")
    # TODO: Send to external approval system with callback_id
    return data

@durable_step
def process_request(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Processing approved request")
    # TODO: Implement process_request logic
    return {"status": "approved", **data}

@durable_step
def deny_request(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Request denied")
    return {"status": "denied", **data}

@durable_step
def handle_timeout(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Approval timed out")
    return {"status": "timeout", **data}

@durable_step
def complete(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Request complete")
    return {"status": "completed", **data}

@durable_execution
def lambda_handler(event: dict, context: DurableContext) -> dict:
    # Step: Submit Request
    request_data = context.step(submit_request(event))

    # Step: Send for Approval
    send_result = context.step(send_for_approval(request_data))

    # Callback: Wait for external approval
    callback_config = CallbackConfig(
        timeout=Duration.from_minutes(10),
        heartbeat_timeout=Duration.from_seconds(60),
    )
    callback = context.create_callback(
        name="approval",
        config=callback_config,
    )

    # Send callback_id to external system
    send_to_external_system({
        "callback_id": callback.callback_id,
        "request": send_result,
    })

    try:
        approval_result = callback.result()

        if approval_result.get("approved"):
            # Step: Process Request
            process_result = context.step(process_request(approval_result))
            result = context.step(complete(process_result))
        else:
            # Step: Deny Request
            deny_result = context.step(deny_request(approval_result))
            result = context.step(complete(deny_result))

    except TimeoutError:
        # Step: Handle Timeout
        timeout_result = context.step(handle_timeout(send_result))
        result = context.step(complete(timeout_result))

    return {
        "statusCode": 200,
        "body": result
    }
```

### Example 3: Parallel Execution with Error Handling

#### Input (Mermaid):
```mermaid
flowchart TD
    Start[Initialize Order]
    Start --> Fork{Split Tasks}

    subgraph parallel_fulfillment [parallel]
        Inventory[Check Inventory]
        Payment[Validate Payment]
        Address[Verify Address]
    end

    Fork --> parallel_fulfillment
    parallel_fulfillment --> Join{All Complete?}

    Join -->|yes| Fulfill[Fulfill Order]
    Join -->|no| Cancel[Cancel Order]

    Fulfill --> Wait([wait:30s])
    Wait --> Ship[Ship Order]
    Ship --> End[Complete]

    Inventory -.->|error| InventoryErr[Handle Inventory Error]
    Payment -.->|error| PaymentErr[Handle Payment Error]

    Cancel --> End
    InventoryErr --> Cancel
    PaymentErr --> Cancel
```

#### Output (Python):
```python
from aws_durable_execution_sdk_python.config import Duration
from aws_durable_execution_sdk_python.context import DurableContext, StepContext, durable_step
from aws_durable_execution_sdk_python.execution import durable_execution

@durable_step
def initialize_order(step_context: StepContext, event: dict) -> dict:
    step_context.logger.info("Initializing order")
    return event

@durable_step
def check_inventory(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Checking inventory")
    # TODO: Implement inventory check
    return {"inventory_ok": True, **data}

@durable_step
def validate_payment(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Validating payment")
    # TODO: Implement payment validation
    return {"payment_ok": True, **data}

@durable_step
def verify_address(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Verifying address")
    # TODO: Implement address verification
    return {"address_ok": True, **data}

@durable_step
def handle_inventory_error(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Handling inventory error")
    return {"error": "inventory", **data}

@durable_step
def handle_payment_error(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Handling payment error")
    return {"error": "payment", **data}

@durable_step
def fulfill_order(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Fulfilling order")
    return data

@durable_step
def ship_order(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Shipping order")
    return data

@durable_step
def cancel_order(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Cancelling order")
    return {"status": "cancelled", **data}

@durable_step
def complete(step_context: StepContext, data: dict) -> dict:
    step_context.logger.info("Order complete")
    return {"status": "completed", **data}

@durable_execution
def lambda_handler(event: dict, context: DurableContext) -> dict:
    # Step: Initialize Order
    order_data = context.step(initialize_order(event))

    # Parallel execution block
    all_success = True
    parallel_results = {}

    try:
        parallel_results["inventory"] = context.step(check_inventory(order_data))
    except Exception as e:
        context.step(handle_inventory_error({"error": str(e), **order_data}))
        all_success = False

    try:
        parallel_results["payment"] = context.step(validate_payment(order_data))
    except Exception as e:
        context.step(handle_payment_error({"error": str(e), **order_data}))
        all_success = False

    parallel_results["address"] = context.step(verify_address(order_data))

    # Decision: All Complete?
    if all_success:
        # Step: Fulfill Order
        fulfill_result = context.step(fulfill_order(parallel_results))

        # Wait: 30 seconds
        context.wait(Duration.from_seconds(30))

        # Step: Ship Order
        ship_result = context.step(ship_order(fulfill_result))

        # Step: Complete
        result = context.step(complete(ship_result))
    else:
        # Step: Cancel Order
        cancel_result = context.step(cancel_order(parallel_results))

        # Step: Complete
        result = context.step(complete(cancel_result))

    return {
        "statusCode": 200,
        "body": result
    }
```

---

## Implementation Plan

### Phase 1: Project Setup
1. Initialize Python project with pyproject.toml
2. Set up dependencies:
   - `lark` or `pyparsing` for grammar parsing (or custom regex-based parser)
   - `jinja2` for code generation templates
   - `pytest` for testing
3. Create directory structure:
   ```
   mermaid-flow-durable-lambda/
   ├── src/
   │   └── mermaid_durable/
   │       ├── __init__.py
   │       ├── parser/
   │       │   ├── __init__.py
   │       │   ├── lexer.py
   │       │   ├── grammar.py
   │       │   └── ast.py
   │       ├── generator/
   │       │   ├── __init__.py
   │       │   ├── codegen.py
   │       │   └── templates/
   │       │       └── lambda_template.py.jinja2
   │       └── cli.py
   ├── tests/
   │   ├── test_parser.py
   │   ├── test_generator.py
   │   └── fixtures/
   │       └── sample_flowcharts/
   ├── pyproject.toml
   └── README.md
   ```

### Phase 2: Mermaid Parser Implementation
1. **Lexer (lexer.py)**
   - Tokenize Mermaid flowchart syntax
   - Handle: `flowchart`, direction keywords, node IDs, shapes, arrows, labels, subgraphs

2. **Grammar Definition (grammar.py)**
   - Define grammar rules for:
     - Flowchart declaration: `flowchart TD|LR|BT|RL`
     - Node definitions with all shapes:
       - Rectangle: `id[text]`, `id[text opts]`
       - Diamond: `id{text}`
       - Stadium: `id([text])`
       - Circle: `id((text))`
       - Subroutine: `id[[text]]`
       - Hexagon: `id{{text}}`
     - Edge definitions:
       - Solid: `A --> B`, `A -->|label| B`
       - Dotted: `A -.-> B`, `A -.->|label| B`
       - Thick: `A ==> B`, `A ==>|label| B`
     - Subgraphs: `subgraph id [title] ... end`

3. **Label Parsers (label_parser.py)**
   - Parse step labels: `Name retry=3 backoff=exp timeout=30s`
   - Parse wait labels: `wait:30s`, `wait:5m`, `wait:2h`, `wait:1d`
   - Parse callback labels: `callback:name timeout=5m heartbeat=60s`
   - Parse loop labels: `foreach:items`, `while:condition`, `retry:3`
   - Parse invoke labels: `invoke:handler_name`

   ```python
   # Regex patterns for label parsing
   STEP_PATTERN = re.compile(
       r'^(?P<name>[^:]+?)(?:\s+(?P<opts>(?:\w+=\S+\s*)+))?$'
   )
   WAIT_PATTERN = re.compile(
       r'^wait:(?P<duration>\d+)(?P<unit>[smhd])$'
   )
   CALLBACK_PATTERN = re.compile(
       r'^callback:(?P<name>\w+)(?:\s+(?P<opts>(?:\w+=\S+\s*)+))?$'
   )
   LOOP_PATTERN = re.compile(
       r'^(?P<type>foreach|while|retry):(?P<value>.+)$'
   )
   INVOKE_PATTERN = re.compile(
       r'^invoke:(?P<handler>\w+)$'
   )
   ```

4. **AST Nodes (ast.py)**
   ```python
   @dataclass
   class NodeOptions:
       retry: int | None = None
       backoff: str | None = None  # "exp", "linear", "fixed"
       timeout: Duration | None = None

   @dataclass
   class WaitConfig:
       duration: Duration

   @dataclass
   class CallbackConfig:
       name: str
       timeout: Duration | None = None
       heartbeat: Duration | None = None

   @dataclass
   class LoopConfig:
       loop_type: str  # "foreach", "while", "retry"
       value: str

   @dataclass
   class FlowchartNode:
       id: str
       label: str
       shape: NodeShape  # RECTANGLE, DIAMOND, STADIUM, CIRCLE, etc.
       options: NodeOptions | WaitConfig | CallbackConfig | LoopConfig | None

   @dataclass
   class Edge:
       source: str
       target: str
       label: str | None
       edge_type: EdgeType  # SOLID, DOTTED, THICK

   @dataclass
   class Subgraph:
       id: str
       title: str  # "parallel", "try", "transaction", or custom
       nodes: list[FlowchartNode]
       edges: list[Edge]

   @dataclass
   class Flowchart:
       direction: str  # TD, LR, BT, RL
       nodes: list[FlowchartNode]
       edges: list[Edge]
       subgraphs: list[Subgraph]
   ```

### Phase 3: Graph Analysis
1. **Build directed graph from AST**
   - Use NetworkX for graph representation
   - Identify entry points (nodes with no incoming edges, or reserved IDs: Start, BEGIN)
   - Identify terminal nodes (nodes with no outgoing edges, or reserved IDs: End, END)
   - Detect cycles and validate DAG structure (or handle loops with hexagon nodes)

2. **Classify nodes by shape and label**
   ```python
   class NodeType(Enum):
       STEP = "step"              # Rectangle [label]
       DECISION = "decision"      # Diamond {label}
       WAIT = "wait"              # Stadium ([wait:Xs])
       CALLBACK = "callback"      # Circle ((callback:name))
       INVOKE = "invoke"          # Subroutine [[invoke:handler]]
       LOOP = "loop"              # Hexagon {{foreach:items}}
       ENTRY = "entry"            # First node / Start
       EXIT = "exit"              # Terminal node / End
   ```

3. **Classify edges by type**
   ```python
   class EdgeType(Enum):
       SEQUENTIAL = "sequential"  # --> normal flow
       CONDITIONAL = "conditional" # -->|label| branching
       ERROR = "error"            # -.-> exception path
       TYPED_ERROR = "typed_error" # -.->|ErrorType| specific exception
       RETRY = "retry"            # ==> retry connection
   ```

4. **Analyze subgraphs**
   - Identify subgraph types from title: `parallel`, `try`, `transaction`
   - Build nested execution contexts
   - Validate subgraph entry/exit points

5. **Trace execution paths**
   - Build execution tree from graph using DFS/BFS
   - Handle branching (if/else from diamonds)
   - Handle merging (multiple paths converging to same node)
   - Handle parallel blocks (collect all results before continuing)
   - Handle error paths (try/except blocks)

### Phase 4: Code Generator
1. **Step Function Generator**
   - Generate `@durable_step` decorated functions from rectangle nodes
   - Create function names from node IDs (snake_case conversion)
   - Parse options from labels (retry, backoff, timeout)
   - Generate stub implementations with logger calls and TODO comments

   ```python
   def generate_step_function(node: FlowchartNode) -> str:
       func_name = to_snake_case(node.id)
       decorator_opts = ""
       if node.options and node.options.retry:
           decorator_opts = f"(retry_count={node.options.retry})"

       return f'''
   @durable_step{decorator_opts}
   def {func_name}(step_context: StepContext, data: dict) -> dict:
       step_context.logger.info("{node.label}")
       # TODO: Implement {func_name} logic
       return data
   '''
   ```

2. **Handler Generator**
   - Generate `@durable_execution` decorated handler
   - Traverse execution paths and generate appropriate code:

   | Node Type | Generated Code |
   |-----------|----------------|
   | Step | `result = context.step(func_name(data))` |
   | Wait | `context.wait(Duration.from_X(n))` |
   | Callback | `callback = context.create_callback(...)` + `callback.result()` |
   | Decision | `if result.get("field"):` / `else:` |
   | Loop (foreach) | `for item in data.get("items"):` |
   | Loop (while) | `while condition:` |
   | Invoke | `result = invoke_handler(data)` |

3. **Edge Label → Condition Mapping**
   ```python
   CONDITION_MAP = {
       # Truthy conditions
       "yes": 'result.get("valid")',
       "true": 'result.get("valid")',
       "valid": 'result.get("valid")',
       "success": 'result.get("success")',
       "ok": 'result.get("ok")',
       "approved": 'result.get("approved")',
       "confirmed": 'result.get("confirmed")',

       # Falsy conditions (else branch)
       "no": None,  # else
       "false": None,
       "invalid": None,
       "rejected": None,
       "denied": None,

       # Error conditions
       "error": "except Exception",
       "timeout": "except TimeoutError",
       "failure": "except Exception",
   }

   def edge_label_to_condition(label: str) -> str:
       if label in CONDITION_MAP:
           return CONDITION_MAP[label]
       if "=" in label:
           field, value = label.split("=", 1)
           return f'result.get("{field}") == "{value}"'
       return f'result.get("{label}")'
   ```

4. **Subgraph Code Generation**
   ```python
   def generate_subgraph_code(subgraph: Subgraph) -> str:
       if subgraph.title == "parallel":
           return generate_parallel_block(subgraph)
       elif subgraph.title == "try":
           return generate_try_block(subgraph)
       elif subgraph.title == "transaction":
           return generate_transaction_block(subgraph)
       else:
           return generate_sequential_block(subgraph)
   ```

5. **Template System (Jinja2)**
   - `step_function.py.jinja2` - Individual step function template
   - `handler.py.jinja2` - Main handler function template
   - `module.py.jinja2` - Complete module with imports
   - `test_module.py.jinja2` - Pytest test stubs

   ```jinja2
   {# module.py.jinja2 #}
   from aws_durable_execution_sdk_python.config import Duration{% if has_callbacks %}, CallbackConfig{% endif %}
   from aws_durable_execution_sdk_python.context import DurableContext, StepContext, durable_step
   from aws_durable_execution_sdk_python.execution import durable_execution

   {% for step in steps %}
   {{ step.code }}
   {% endfor %}

   @durable_execution
   def {{ handler_name }}(event: dict, context: DurableContext) -> dict:
   {{ handler_body | indent(4) }}
   ```

### Phase 5: CLI Tool
1. **Command-line interface**
   ```bash
   mermaid-durable convert input.mmd -o output.py
   mermaid-durable validate input.mmd
   mermaid-durable visualize input.mmd  # optional: render diagram
   ```

2. **Options**
   - `--output, -o`: Output file path
   - `--handler-name`: Custom handler function name
   - `--module-name`: Generated module name
   - `--include-tests`: Generate pytest test stubs

### Phase 6: Testing
1. **Unit tests for parser**
   - Test node shape parsing (all 6 shapes)
   - Test edge type parsing (solid, dotted, thick)
   - Test edge label parsing
   - Test subgraph parsing with titles
   - Test label option parsing (retry, timeout, etc.)

   ```python
   def test_parse_wait_label():
       assert parse_wait_label("wait:30s") == WaitConfig(Duration.from_seconds(30))
       assert parse_wait_label("wait:5m") == WaitConfig(Duration.from_minutes(5))
       assert parse_wait_label("wait:2h") == WaitConfig(Duration.from_hours(2))

   def test_parse_callback_label():
       result = parse_callback_label("callback:approval timeout=5m heartbeat=60s")
       assert result.name == "approval"
       assert result.timeout == Duration.from_minutes(5)
       assert result.heartbeat == Duration.from_seconds(60)

   def test_parse_step_options():
       result = parse_step_label("Process Order retry=3 backoff=exp")
       assert result.name == "Process Order"
       assert result.retry == 3
       assert result.backoff == "exp"
   ```

2. **Unit tests for generator**
   - Test step function generation with options
   - Test conditional generation from decision nodes
   - Test wait code generation
   - Test callback code generation
   - Test parallel block generation
   - Test try/except block generation
   - Test edge label to condition mapping

   ```python
   def test_generate_wait_code():
       node = FlowchartNode(id="W", label="wait:30s", shape=STADIUM)
       code = generate_wait_code(node)
       assert code == "context.wait(Duration.from_seconds(30))"

   def test_generate_callback_code():
       node = FlowchartNode(
           id="C",
           label="callback:approval timeout=5m",
           shape=CIRCLE
       )
       code = generate_callback_code(node)
       assert "context.create_callback" in code
       assert "Duration.from_minutes(5)" in code
   ```

3. **Integration tests**
   - End-to-end conversion tests
   - Validate generated code is syntactically correct (ast.parse)
   - Validate generated code imports successfully
   - Validate generated code structure matches expected patterns

4. **Sample flowcharts (fixtures/)**
   ```
   fixtures/
   ├── simple_linear.mmd          # A --> B --> C
   ├── single_decision.mmd        # A --> {B} -->|yes| C -->|no| D
   ├── multiple_decisions.mmd     # Nested if/else
   ├── wait_pattern.mmd           # With ([wait:Xs]) nodes
   ├── callback_pattern.mmd       # With ((callback:name)) nodes
   ├── parallel_block.mmd         # subgraph [parallel]
   ├── try_catch_block.mmd        # With -.-> error edges
   ├── loop_pattern.mmd           # With {{foreach:items}} nodes
   ├── complex_workflow.mmd       # Combines multiple patterns
   └── expected/                  # Expected Python output
       ├── simple_linear.py
       ├── single_decision.py
       └── ...
   ```

---

## Technical Considerations

### Determinism Requirement
AWS Durable Lambda requires deterministic code for replay. The generator must:
- Not generate random values in steps
- Use `context.step()` for any non-deterministic operations
- Document this constraint for users

### Node Naming Conventions
- Node IDs become Python function names
- Must convert to valid Python identifiers
- Handle conflicts with reserved words

### Error Handling
- Invalid Mermaid syntax → Clear error messages with line numbers
- Unsupported features → Warnings with workarounds
- Cyclic graphs → Warn user (may need loop constructs)

### Edge Cases
- Multiple entry points → Generate multiple handlers or error
- Orphan nodes → Warn and exclude
- Self-referencing edges → Handle as loops

---

## Dependencies

```toml
[project]
dependencies = [
    "lark>=1.1.0",      # Grammar parsing
    "jinja2>=3.1.0",    # Code generation templates
    "click>=8.0.0",     # CLI framework
    "networkx>=3.0",    # Graph analysis
]

[project.optional-dependencies]
dev = [
    "pytest>=7.0.0",
    "pytest-cov>=4.0.0",
    "black>=23.0.0",
    "ruff>=0.1.0",
]
```

---

## Future Enhancements

1. **Two-way sync**: Generate Mermaid from existing durable lambda code
2. **AWS SAM/CDK integration**: Generate deployment templates
3. **Step implementation hints**: Parse comments in Mermaid for step logic
4. **Visualization**: Real-time preview of generated workflow
5. **IDE plugin**: VS Code extension for live conversion
6. **Validation against deployed lambdas**: Compare generated code with deployed functions

---

## References

- [AWS Lambda Durable Functions Documentation](https://docs.aws.amazon.com/lambda/latest/dg/durable-functions.html)
- [Mermaid Flowchart Syntax](https://docs.mermaidchart.com/mermaid-oss/syntax/flowchart.html)
- [AWS Durable Execution SDK (Python)](https://docs.aws.amazon.com/lambda/latest/dg/durable-getting-started.html)
