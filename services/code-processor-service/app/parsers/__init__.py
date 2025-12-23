"""Code parsers for different programming languages."""

from app.parsers.base import ParsedNode, ParseResult, Parser
from app.parsers.python_parser import PythonParser
from app.parsers.javascript_parser import JavaScriptParser
from app.parsers.cpp_parser import CppParser


# Parser registry
_parsers: dict[str, Parser] = {}


def register_parser(language: str, parser: Parser) -> None:
    """Register a parser for a language."""
    _parsers[language] = parser


def get_parser(language: str) -> Parser | None:
    """Get parser for a language."""
    return _parsers.get(language)


# Register default parsers
register_parser("python", PythonParser())
register_parser("javascript", JavaScriptParser())
register_parser("typescript", JavaScriptParser())  # TypeScript uses JS parser
register_parser("cpp", CppParser())
register_parser("c", CppParser())  # C uses C++ parser


__all__ = [
    "ParsedNode",
    "ParseResult",
    "Parser",
    "get_parser",
    "register_parser",
]
