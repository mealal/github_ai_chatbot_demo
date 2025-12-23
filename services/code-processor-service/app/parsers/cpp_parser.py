"""C/C++ code parser using Tree-sitter."""

import tree_sitter_cpp as tscpp
from tree_sitter import Language, Parser, Node

from app.parsers.base import ParseResult, ParsedNode


class CppParser:
    """Parser for C/C++ code using Tree-sitter."""

    def __init__(self) -> None:
        """Initialize the C++ parser."""
        self._language = Language(tscpp.language())
        self._parser = Parser(self._language)

    def parse(self, code: str) -> ParseResult:
        """Parse C/C++ code and extract nodes.

        Args:
            code: C/C++ source code.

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
            language="cpp",
        )

    def _walk_tree(
        self,
        node: Node,
        code: str,
        nodes: list[ParsedNode],
        imports: list[str],
        namespace: str | None = None,
        class_name: str | None = None,
    ) -> None:
        """Recursively walk the tree and extract nodes.

        Args:
            node: Current tree node.
            code: Source code.
            nodes: List to append parsed nodes.
            imports: List to append include statements.
            namespace: Current namespace.
            class_name: Parent class name for methods.
        """
        # Include statements
        if node.type == "preproc_include":
            include_text = code[node.start_byte:node.end_byte]
            imports.append(include_text)

        # Namespace definitions
        elif node.type == "namespace_definition":
            ns_name = None
            for child in node.children:
                if child.type == "namespace_identifier":
                    ns_name = code[child.start_byte:child.end_byte]
                    break
            # Process namespace body
            for child in node.children:
                if child.type == "declaration_list":
                    for decl in child.children:
                        self._walk_tree(decl, code, nodes, imports, ns_name, class_name)

        # Function definitions
        elif node.type == "function_definition":
            parsed_node = self._parse_function(node, code, namespace)
            nodes.append(parsed_node)

        # Class/struct definitions
        elif node.type in ("class_specifier", "struct_specifier"):
            parsed_node = self._parse_class(node, code, namespace)
            if parsed_node:
                nodes.append(parsed_node)

        # Template declarations
        elif node.type == "template_declaration":
            for child in node.children:
                self._walk_tree(child, code, nodes, imports, namespace, class_name)

        # Continue walking
        else:
            for child in node.children:
                self._walk_tree(child, code, nodes, imports, namespace, class_name)

    def _parse_function(
        self,
        node: Node,
        code: str,
        namespace: str | None = None,
    ) -> ParsedNode:
        """Parse a function definition node.

        Args:
            node: Function definition node.
            code: Source code.
            namespace: Current namespace.

        Returns:
            ParsedNode for the function.
        """
        # Get function declarator
        declarator = node.child_by_field_name("declarator")
        name = None
        params = "()"

        if declarator:
            # Get function name
            func_declarator = self._find_child_by_type(declarator, "function_declarator")
            if func_declarator:
                name_node = func_declarator.child_by_field_name("declarator")
                if name_node:
                    name = code[name_node.start_byte:name_node.end_byte]
                    # Handle qualified names
                    if "::" in name:
                        name = name.split("::")[-1]

                params_node = func_declarator.child_by_field_name("parameters")
                if params_node:
                    params = code[params_node.start_byte:params_node.end_byte]

        # Get return type
        type_node = node.child_by_field_name("type")
        return_type = code[type_node.start_byte:type_node.end_byte] if type_node else "void"

        # Build signature
        prefix = f"{namespace}::" if namespace else ""
        signature = f"{return_type} {prefix}{name}{params}"

        # Get doxygen comment
        docstring = self._extract_doxygen(node, code)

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

    def _parse_class(
        self,
        node: Node,
        code: str,
        namespace: str | None = None,
    ) -> ParsedNode | None:
        """Parse a class/struct definition node.

        Args:
            node: Class specifier node.
            code: Source code.
            namespace: Current namespace.

        Returns:
            ParsedNode for the class, or None if anonymous.
        """
        # Get class name
        name_node = node.child_by_field_name("name")
        if not name_node:
            return None  # Anonymous class

        name = code[name_node.start_byte:name_node.end_byte]

        # Get base classes
        bases = []
        for child in node.children:
            if child.type == "base_class_clause":
                bases.append(code[child.start_byte:child.end_byte])

        class_type = "struct" if node.type == "struct_specifier" else "class"
        prefix = f"{namespace}::" if namespace else ""
        base_str = f" {' '.join(bases)}" if bases else ""
        signature = f"{class_type} {prefix}{name}{base_str}"

        docstring = self._extract_doxygen(node, code)

        parsed_node = ParsedNode(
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

        # Parse methods within class body
        body = node.child_by_field_name("body")
        if body:
            for child in body.children:
                if child.type == "function_definition":
                    method = self._parse_method(child, code, name)
                    parsed_node.children.append(method)
                elif child.type == "declaration":
                    # Check for inline method declarations
                    pass

        return parsed_node

    def _parse_method(
        self,
        node: Node,
        code: str,
        class_name: str,
    ) -> ParsedNode:
        """Parse a method definition within a class.

        Args:
            node: Function definition node.
            code: Source code.
            class_name: Parent class name.

        Returns:
            ParsedNode for the method.
        """
        parsed = self._parse_function(node, code)
        parsed.node_type = "method"
        return parsed

    def _find_child_by_type(self, node: Node, type_name: str) -> Node | None:
        """Find first child with given type.

        Args:
            node: Parent node.
            type_name: Type to find.

        Returns:
            Child node or None.
        """
        if node.type == type_name:
            return node
        for child in node.children:
            result = self._find_child_by_type(child, type_name)
            if result:
                return result
        return None

    def _extract_doxygen(self, node: Node, code: str) -> str | None:
        """Extract Doxygen comment before a node.

        Args:
            node: Node to find Doxygen for.
            code: Source code.

        Returns:
            Doxygen content if found, None otherwise.
        """
        if node.prev_sibling and node.prev_sibling.type == "comment":
            comment = code[node.prev_sibling.start_byte:node.prev_sibling.end_byte]
            if comment.startswith("/**") or comment.startswith("///"):
                # Clean up Doxygen
                lines = comment.split("\n")
                cleaned = []
                for line in lines:
                    line = line.strip().lstrip("/*").rstrip("*/").lstrip("/").strip()
                    if line.startswith("*"):
                        line = line[1:].strip()
                    if line:
                        cleaned.append(line)
                return "\n".join(cleaned)
        return None
