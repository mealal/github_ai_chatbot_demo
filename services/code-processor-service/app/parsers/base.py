"""Base classes and types for code parsers."""

from dataclasses import dataclass
from typing import Protocol


@dataclass
class ParsedNode:
    """Represents a parsed code node."""

    node_type: str  # function, class, method, etc.
    name: str | None
    start_line: int
    end_line: int
    start_byte: int
    end_byte: int
    docstring: str | None = None
    signature: str | None = None
    children: list["ParsedNode"] | None = None


@dataclass
class ParseResult:
    """Result of parsing a code file."""

    nodes: list[ParsedNode]
    imports: list[str]
    language: str


class Parser(Protocol):
    """Protocol for code parsers."""

    def parse(self, code: str) -> ParseResult:
        """Parse code and extract nodes."""
        ...
