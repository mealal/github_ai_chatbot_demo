"""JavaScript/TypeScript code parser using Tree-sitter."""

import tree_sitter_javascript as tsjavascript
from tree_sitter import Language, Parser, Node

from app.parsers.base import ParseResult, ParsedNode


class JavaScriptParser:
    """Parser for JavaScript/TypeScript code using Tree-sitter."""

    def __init__(self) -> None:
        """Initialize the JavaScript parser."""
        self._language = Language(tsjavascript.language())
        self._parser = Parser(self._language)

    def parse(self, code: str) -> ParseResult:
        """Parse JavaScript code and extract nodes.

        Args:
            code: JavaScript source code.

        Returns:
            ParseResult with extracted nodes.
        """
        tree = self._parser.parse(code.encode("utf-8"))
        root = tree.root_node

        nodes: list[ParsedNode] = []
        imports: list[str] = []

        self._walk_tree(root, code, nodes, imports)

        return ParseResult(
            nodes=nodes,
            imports=imports,
            language="javascript",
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
        # Import statements
        if node.type == "import_statement":
            import_text = code[node.start_byte:node.end_byte]
            imports.append(import_text)

        # Function declarations
        elif node.type == "function_declaration":
            parsed_node = self._parse_function(node, code)
            nodes.append(parsed_node)

        # Arrow functions assigned to variables
        elif node.type == "lexical_declaration" or node.type == "variable_declaration":
            for child in node.children:
                if child.type == "variable_declarator":
                    value_node = child.child_by_field_name("value")
                    if value_node and value_node.type == "arrow_function":
                        name_node = child.child_by_field_name("name")
                        name = code[name_node.start_byte:name_node.end_byte] if name_node else None
                        parsed_node = self._parse_arrow_function(value_node, code, name)
                        nodes.append(parsed_node)

        # Class declarations
        elif node.type == "class_declaration":
            parsed_node = self._parse_class(node, code)
            nodes.append(parsed_node)

            # Parse methods within the class
            class_name = parsed_node.name
            for child in node.children:
                if child.type == "class_body":
                    for body_child in child.children:
                        if body_child.type == "method_definition":
                            method_node = self._parse_method(body_child, code, class_name)
                            if parsed_node.children is None:
                                parsed_node.children = []
                            parsed_node.children.append(method_node)

        # Export statements
        elif node.type == "export_statement":
            for child in node.children:
                self._walk_tree(child, code, nodes, imports, parent_class)

        # Continue walking for other node types
        for child in node.children:
            if child.type not in (
                "function_declaration",
                "class_declaration",
                "import_statement",
                "export_statement",
            ):
                self._walk_tree(child, code, nodes, imports, parent_class)

    def _parse_function(self, node: Node, code: str) -> ParsedNode:
        """Parse a function declaration node.

        Args:
            node: Function declaration node.
            code: Source code.

        Returns:
            ParsedNode for the function.
        """
        name_node = node.child_by_field_name("name")
        name = code[name_node.start_byte:name_node.end_byte] if name_node else None

        params_node = node.child_by_field_name("parameters")
        params = code[params_node.start_byte:params_node.end_byte] if params_node else "()"

        signature = f"function {name}{params}"

        # Get JSDoc comment
        docstring = self._extract_jsdoc(node, code)

        return ParsedNode(
            node_type="function",
            name=name,
            start_line=node.start_point[0] + 1,
            end_line=node.end_point[0] + 1,
            start_byte=node.start_byte,
            end_byte=node.end_byte,
            docstring=docstring,
            signature=signature,
        )

    def _parse_arrow_function(
        self,
        node: Node,
        code: str,
        name: str | None,
    ) -> ParsedNode:
        """Parse an arrow function node.

        Args:
            node: Arrow function node.
            code: Source code.
            name: Variable name the function is assigned to.

        Returns:
            ParsedNode for the function.
        """
        params_node = node.child_by_field_name("parameters")
        if params_node:
            params = code[params_node.start_byte:params_node.end_byte]
        else:
            # Single parameter without parentheses
            param_node = node.child_by_field_name("parameter")
            params = f"({code[param_node.start_byte:param_node.end_byte]})" if param_node else "()"

        signature = f"const {name} = {params} =>"

        return ParsedNode(
            node_type="function",
            name=name,
            start_line=node.start_point[0] + 1,
            end_line=node.end_point[0] + 1,
            start_byte=node.start_byte,
            end_byte=node.end_byte,
            signature=signature,
        )

    def _parse_class(self, node: Node, code: str) -> ParsedNode:
        """Parse a class declaration node.

        Args:
            node: Class declaration node.
            code: Source code.

        Returns:
            ParsedNode for the class.
        """
        name_node = node.child_by_field_name("name")
        name = code[name_node.start_byte:name_node.end_byte] if name_node else None

        # Check for extends clause
        extends = ""
        for child in node.children:
            if child.type == "class_heritage":
                extends = f" {code[child.start_byte:child.end_byte]}"
                break

        signature = f"class {name}{extends}"

        docstring = self._extract_jsdoc(node, code)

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

    def _parse_method(
        self,
        node: Node,
        code: str,
        parent_class: str | None,
    ) -> ParsedNode:
        """Parse a method definition node.

        Args:
            node: Method definition node.
            code: Source code.
            parent_class: Parent class name.

        Returns:
            ParsedNode for the method.
        """
        name_node = node.child_by_field_name("name")
        name = code[name_node.start_byte:name_node.end_byte] if name_node else None

        params_node = node.child_by_field_name("parameters")
        params = code[params_node.start_byte:params_node.end_byte] if params_node else "()"

        # Check for async/static modifiers
        modifiers = ""
        for child in node.children:
            if child.type in ("static", "async"):
                modifiers += code[child.start_byte:child.end_byte] + " "

        signature = f"{modifiers}{name}{params}"

        docstring = self._extract_jsdoc(node, code)

        return ParsedNode(
            node_type="method",
            name=name,
            start_line=node.start_point[0] + 1,
            end_line=node.end_point[0] + 1,
            start_byte=node.start_byte,
            end_byte=node.end_byte,
            docstring=docstring,
            signature=signature,
        )

    def _extract_jsdoc(self, node: Node, code: str) -> str | None:
        """Extract JSDoc comment before a node.

        Args:
            node: Node to find JSDoc for.
            code: Source code.

        Returns:
            JSDoc content if found, None otherwise.
        """
        # Look for comment node immediately before this node
        if node.prev_sibling and node.prev_sibling.type == "comment":
            comment = code[node.prev_sibling.start_byte:node.prev_sibling.end_byte]
            if comment.startswith("/**"):
                # Clean up JSDoc
                lines = comment.split("\n")
                cleaned = []
                for line in lines:
                    line = line.strip().lstrip("/*").rstrip("*/").strip()
                    if line.startswith("*"):
                        line = line[1:].strip()
                    if line:
                        cleaned.append(line)
                return "\n".join(cleaned)
        return None
