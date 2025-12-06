"""Base parser interface."""

from abc import ABC, abstractmethod

from durable_lambda.ast.nodes import Workflow


class BaseParser(ABC):
    """Abstract base class for workflow parsers."""

    @abstractmethod
    def parse(self, content: str) -> Workflow:
        """Parse content and return a Workflow object.

        Args:
            content: The raw content to parse.

        Returns:
            A Workflow object representing the parsed content.

        Raises:
            ParseError: If the content cannot be parsed.
        """
        pass

    @abstractmethod
    def validate(self, content: str) -> list[str]:
        """Validate content without full parsing.

        Args:
            content: The raw content to validate.

        Returns:
            A list of validation error messages (empty if valid).
        """
        pass


class ParseError(Exception):
    """Error during parsing."""

    def __init__(self, message: str, line: int | None = None, column: int | None = None):
        self.message = message
        self.line = line
        self.column = column
        location = ""
        if line is not None:
            location = f" at line {line}"
            if column is not None:
                location += f", column {column}"
        super().__init__(f"{message}{location}")


class ValidationError(Exception):
    """Validation error in workflow definition."""

    def __init__(self, message: str, errors: list[str] | None = None):
        self.message = message
        self.errors = errors or []
        super().__init__(message)
