"""Mermaid flowchart grammar definition for Lark parser."""

MERMAID_GRAMMAR = r'''
start: flowchart_decl statement*

flowchart_decl: ("flowchart" | "graph") direction NEWLINE*

direction: "TD" | "TB" | "BT" | "LR" | "RL"

statement: node_def
         | edge_def
         | subgraph_def
         | NEWLINE
         | COMMENT

// Node definitions with different shapes
node_def: NODE_ID node_shape NEWLINE*

node_shape: rectangle_shape
          | diamond_shape
          | stadium_shape
          | circle_shape
          | subroutine_shape
          | hexagon_shape

rectangle_shape: "[" label "]"
diamond_shape: "{" label "}"
stadium_shape: "([" label "])"
circle_shape: "((" label "))"
subroutine_shape: "[[" label "]]"
hexagon_shape: "{{" label "}}"

label: /[^\]\)\}\|]+/

// Edge definitions
edge_def: NODE_ID edge NODE_ID NEWLINE*
        | NODE_ID node_shape edge NODE_ID NEWLINE*
        | NODE_ID node_shape edge NODE_ID node_shape NEWLINE*
        | NODE_ID edge NODE_ID node_shape NEWLINE*

edge: solid_edge
    | dotted_edge
    | thick_edge

solid_edge: "-->" edge_label?
          | "--->" edge_label?

dotted_edge: "-.->" edge_label?
           | "-.->|" edge_label_text "|"

thick_edge: "==>" edge_label?
          | "===>" edge_label?

edge_label: "|" edge_label_text "|"
edge_label_text: /[^\|]+/

// Subgraph definitions
subgraph_def: "subgraph" SUBGRAPH_ID subgraph_title? NEWLINE+ subgraph_body "end" NEWLINE*

subgraph_title: "[" /[^\]]+/ "]"

subgraph_body: (statement)*

// Terminals
NODE_ID: /[a-zA-Z_][a-zA-Z0-9_]*/
SUBGRAPH_ID: /[a-zA-Z_][a-zA-Z0-9_]*/

COMMENT: /%%[^\n]*/
NEWLINE: /[\r\n]+/

%import common.WS_INLINE
%ignore WS_INLINE
%ignore COMMENT
'''

# Simplified grammar that's more lenient
MERMAID_GRAMMAR_SIMPLE = r'''
start: flowchart_decl line*

flowchart_decl: FLOWCHART_KEYWORD DIRECTION NEWLINE*

line: node_stmt NEWLINE*
    | edge_stmt NEWLINE*
    | subgraph_start NEWLINE*
    | subgraph_end NEWLINE*
    | NEWLINE
    | COMMENT

node_stmt: NODE_ID shape

shape: "[" LABEL "]"           -> rectangle
     | "{" LABEL "}"           -> diamond
     | "([" LABEL "])"         -> stadium
     | "((" LABEL "))"         -> circle
     | "[[" LABEL "]]"         -> subroutine
     | "{{" LABEL "}}"         -> hexagon

edge_stmt: NODE_ID shape? ARROW edge_label? NODE_ID shape?

ARROW: /-->|-.->|==>|--->/

edge_label: "|" EDGE_TEXT "|"

subgraph_start: "subgraph" SUBGRAPH_ID subgraph_title?
subgraph_title: "[" SUBGRAPH_TITLE "]"
subgraph_end: "end"

FLOWCHART_KEYWORD: "flowchart" | "graph"
DIRECTION: "TD" | "TB" | "BT" | "LR" | "RL"
NODE_ID: /[a-zA-Z_][a-zA-Z0-9_]*/
SUBGRAPH_ID: /[a-zA-Z_][a-zA-Z0-9_]*/
SUBGRAPH_TITLE: /[^\]]+/
LABEL: /[^\]\)\}]+/
EDGE_TEXT: /[^\|]+/

COMMENT: /%%[^\n]*/
NEWLINE: /[\r\n]+/

%import common.WS_INLINE
%ignore WS_INLINE
%ignore COMMENT
'''
