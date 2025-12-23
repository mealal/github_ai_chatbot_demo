"""Python code parser using Tree-sitter."""

from typing import Any

import tree_sitter_python as tspython
from tree_sitter import Language, Parser, Node

from app.parsers.base import ParseResult, ParsedNode


class PythonParser:
    """Parser for Python code using Tree-sitter."""

    def __init__(self) -> None:
        """Initialize the Python parser."""
        self._language = Language(tspython.language())
        self._parser = Parser(self._language)

    def parse(self, code: str) -> ParseResult:
        """Parse Python code and extract nodes.

        Args:
            code: Python source code.

        Returns:
            ParseResult with extracted nodes.
        """
        tree = self._parser.parse(code.encode("utf-8"))
        root = tree.root_node

        nodes: list[ParsedNode] = []
        imports: list[str] = []

        # Walk the tree and extract relevant nodes
        self._walk_tree(root, code, nodes, imports)

        return ParseResult(
            nodes=nodes,
            imports=imports,
            language="python",
        )

    def _walk_tree(
        self,
        node: Node,
        code: str,
        nodes: list[ParsedNode],
        imports: list[str],
        parent_class: str | None = None,
    ) -> None:
        """Recursively walk the tree and extract nodes.

        Args:
            node: Current tree node.
            code: Source code.
            nodes: List to append parsed nodes.
            imports: List to append import statements.
            parent_class: Parent class name for methods.
        """
        if node.type == "import_statement":
            import_text = code[node.start_byte:node.end_byte]
            imports.append(import_text)

        elif node.type == "import_from_statement":
            import_text = code[node.start_byte:node.end_byte]
            imports.append(import_text)

        elif node.type == "function_definition":
            parsed_node = self._parse_function(node, code, parent_class)
            nodes.append(parsed_node)

        elif node.type == "class_definition":
            parsed_node = self._parse_class(node, code)
            nodes.append(parsed_node)

            # Parse methods within the class
            class_name = parsed_node.name
            for child in node.children:
                if child.type == "block":
                    for block_child in child.children:
                        if block_child.type == "function_definition":
                            method_node = self._parse_function(block_child, code, class_name)
                            if parsed_node.children is None:
                                parsed_node.children = []
                            parsed_node.children.append(method_node)

        # Continue walking for other node types
        for child in node.children:
            if child.type not in ("function_definition", "class_definition"):
                self._walk_tree(child, code, nodes, imports, parent_class)

    def _parse_function(
        self,
        node: Node,
        code: str,
        parent_class: str | None = None,
    ) -> ParsedNode:
        """Parse a function definition node.

        Args:
            node: Function definition node.
            code: Source code.
            parent_class: Parent class name if this is a method.

        Returns:
            ParsedNode for the function.
        """
        # Get function name
        name_node = node.child_by_field_name("name")
        name = code[name_node.start_byte:name_node.end_byte] if name_node else None

        # Get parameters for signature
        params_node = node.child_by_field_name("parameters")
        params = code[params_node.start_byte:params_node.end_byte] if params_node else "()"

        # Get return type annotation
        return_type_node = node.child_by_field_name("return_type")
        return_type = ""
        if return_type_node:
            return_type = f" -> {code[return_type_node.start_byte:return_type_node.end_byte]}"

        signature = f"def {name}{params}{return_type}"

        # Get docstring
        docstring = self._extract_docstring(node, code)

        node_type = "method" if parent_class else "function"

        return ParsedNode(
            node_type=node_type,
            name=name,
            start_line=node.start_point[0] + 1,
            end_line=node.end_point[0] + 1,
            start_byte=node.start_byte,
            end_byte=node.end_byte,
            docstring=docstring,
            signature=signature,
        )

    def _parse_class(self, node: Node, code: str) -> ParsedNode:
        """Parse a class definition node.

        Args:
            node: Class definition node.
            code: Source code.

        Returns:
            ParsedNode for the class.
        """
        # Get class name
        name_node = node.child_by_field_name("name")
        name = code[name_node.start_byte:name_node.end_byte] if name_node else None

        # Get base classes
        superclasses_node = node.child_by_field_name("superclasses")
        bases = ""
        if superclasses_node:
            bases = code[superclasses_node.start_byte:superclasses_node.end_byte]

        signature = f"class {name}{bases}" if bases else f"class {name}"

        # Get docstring
        docstring = self._extract_docstring(node, code)

        return ParsedNode(
            node_type="class",
            name=name,
            start_line=node.start_point[0] + 1,
            end_line=node.end_point[0] + 1,
            start_byte=node.start_byte,
            end_byte=node.end_byte,
            docstring=docstring,
            signature=signature,
            children=[],
        )

    def _extract_docstring(self, node: Node, code: str) -> str | None:
        """Extract docstring from a function or class node.

        Args:
            node: Function or class node.
            code: Source code.

        Returns:
            Docstring if found, None otherwise.
        """
        # Look for string as first statement in body
        for child in node.children:
            if child.type == "block":
                for block_child in child.children:
                    if block_child.type == "expression_statement":
                        for expr_child in block_child.children:
                            if expr_child.type == "string":
                                docstring = code[expr_child.start_byte:expr_child.end_byte]
                                # Clean up the docstring
                                docstring = docstring.strip('"""').strip("'''").strip()
                                return docstring
                    # Only check first statement
                    break
        return None
