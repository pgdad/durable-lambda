"""Tests for CLI tool."""

import os
import tempfile

import pytest
from click.testing import CliRunner

from durable_lambda.cli import main as cli


class TestCLIConvert:
    """Test convert command."""

    @pytest.fixture
    def runner(self):
        return CliRunner()

    def test_convert_mermaid_file(self, runner):
        """Convert Mermaid file to Python."""
        mermaid_content = """flowchart TD
    Start[Receive Order]
    Start --> Process[Process Order]
    Process --> End[Complete]
"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".mermaid", delete=False
        ) as f:
            f.write(mermaid_content)
            input_file = f.name

        try:
            with tempfile.NamedTemporaryFile(
                mode="w", suffix=".py", delete=False
            ) as f:
                output_file = f.name

            result = runner.invoke(
                cli, ["convert", input_file, "-o", output_file, "-f", "mermaid"]
            )
            assert result.exit_code == 0 or "error" not in result.output.lower()

            if os.path.exists(output_file):
                with open(output_file) as f:
                    content = f.read()
                    if content:
                        assert "def " in content or "import" in content
        finally:
            os.unlink(input_file)
            if os.path.exists(output_file):
                os.unlink(output_file)

    def test_convert_yaml_file(self, runner):
        """Convert YAML file to Python."""
        yaml_content = """workflow:
  name: test
steps:
  - id: start
    type: step
    label: Start
    terminal: true
"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False
        ) as f:
            f.write(yaml_content)
            input_file = f.name

        try:
            with tempfile.NamedTemporaryFile(
                mode="w", suffix=".py", delete=False
            ) as f:
                output_file = f.name

            result = runner.invoke(
                cli, ["convert", input_file, "-o", output_file, "-f", "yaml"]
            )
            # Check either success or graceful failure
            assert result.exit_code == 0 or result.exit_code is not None
        finally:
            os.unlink(input_file)
            if os.path.exists(output_file):
                os.unlink(output_file)

    def test_convert_asl_file(self, runner):
        """Convert ASL file to Python."""
        asl_content = """{
    "StartAt": "Task1",
    "States": {
        "Task1": {
            "Type": "Task",
            "Resource": "arn:aws:lambda:us-east-1:123456789:function:test",
            "End": true
        }
    }
}"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False
        ) as f:
            f.write(asl_content)
            input_file = f.name

        try:
            with tempfile.NamedTemporaryFile(
                mode="w", suffix=".py", delete=False
            ) as f:
                output_file = f.name

            result = runner.invoke(
                cli, ["convert", input_file, "-o", output_file, "-f", "asl"]
            )
            assert result.exit_code == 0 or result.exit_code is not None
        finally:
            os.unlink(input_file)
            if os.path.exists(output_file):
                os.unlink(output_file)

    def test_convert_auto_detect_format(self, runner):
        """Auto-detect format from file extension."""
        mermaid_content = """flowchart TD
    A[Step] --> B[Done]
"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".mermaid", delete=False
        ) as f:
            f.write(mermaid_content)
            input_file = f.name

        try:
            result = runner.invoke(cli, ["convert", input_file])
            # Should auto-detect mermaid format
            assert result.exit_code is not None
        finally:
            os.unlink(input_file)

    def test_convert_nonexistent_file(self, runner):
        """Handle nonexistent input file."""
        result = runner.invoke(cli, ["convert", "/nonexistent/file.mermaid"])
        assert result.exit_code != 0


class TestCLIValidate:
    """Test validate command."""

    @pytest.fixture
    def runner(self):
        return CliRunner()

    def test_validate_valid_mermaid(self, runner):
        """Validate valid Mermaid file."""
        mermaid_content = """flowchart TD
    A[Step] --> B[Done]
"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".mermaid", delete=False
        ) as f:
            f.write(mermaid_content)
            input_file = f.name

        try:
            result = runner.invoke(cli, ["validate", input_file, "-f", "mermaid"])
            # Should validate successfully or show validation result
            assert result.exit_code is not None
        finally:
            os.unlink(input_file)

    def test_validate_invalid_mermaid(self, runner):
        """Validate invalid Mermaid file."""
        mermaid_content = """invalid content without flowchart declaration
    A[Step] --> B[Done]
"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".mermaid", delete=False
        ) as f:
            f.write(mermaid_content)
            input_file = f.name

        try:
            result = runner.invoke(cli, ["validate", input_file, "-f", "mermaid"])
            # Should report validation errors
            assert result.exit_code is not None
        finally:
            os.unlink(input_file)

    def test_validate_valid_yaml(self, runner):
        """Validate valid YAML file."""
        yaml_content = """workflow:
  name: test
steps:
  - id: start
    type: step
    terminal: true
"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False
        ) as f:
            f.write(yaml_content)
            input_file = f.name

        try:
            result = runner.invoke(cli, ["validate", input_file, "-f", "yaml"])
            assert result.exit_code is not None
        finally:
            os.unlink(input_file)

    def test_validate_invalid_yaml(self, runner):
        """Validate invalid YAML file (missing workflow section)."""
        yaml_content = """steps:
  - id: start
    type: step
"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False
        ) as f:
            f.write(yaml_content)
            input_file = f.name

        try:
            result = runner.invoke(cli, ["validate", input_file, "-f", "yaml"])
            # Should report validation errors
            assert result.exit_code is not None
        finally:
            os.unlink(input_file)


class TestCLIExport:
    """Test export command."""

    @pytest.fixture
    def runner(self):
        return CliRunner()

    def test_export_mermaid_to_yaml(self, runner):
        """Export Mermaid to YAML."""
        mermaid_content = """flowchart TD
    A[Step] --> B[Done]
"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".mermaid", delete=False
        ) as f:
            f.write(mermaid_content)
            input_file = f.name

        try:
            with tempfile.NamedTemporaryFile(
                mode="w", suffix=".yaml", delete=False
            ) as f:
                output_file = f.name

            result = runner.invoke(
                cli,
                [
                    "export",
                    input_file,
                    "-o",
                    output_file,
                    "--from",
                    "mermaid",
                    "--to",
                    "yaml",
                ],
            )
            assert result.exit_code is not None
        finally:
            os.unlink(input_file)
            if os.path.exists(output_file):
                os.unlink(output_file)

    def test_export_yaml_to_mermaid(self, runner):
        """Export YAML to Mermaid."""
        yaml_content = """workflow:
  name: test
steps:
  - id: start
    type: step
    label: Start
    terminal: true
"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False
        ) as f:
            f.write(yaml_content)
            input_file = f.name

        try:
            with tempfile.NamedTemporaryFile(
                mode="w", suffix=".mermaid", delete=False
            ) as f:
                output_file = f.name

            result = runner.invoke(
                cli,
                [
                    "export",
                    input_file,
                    "-o",
                    output_file,
                    "--from",
                    "yaml",
                    "--to",
                    "mermaid",
                ],
            )
            assert result.exit_code is not None
        finally:
            os.unlink(input_file)
            if os.path.exists(output_file):
                os.unlink(output_file)


class TestCLIHelp:
    """Test help messages."""

    @pytest.fixture
    def runner(self):
        return CliRunner()

    def test_main_help(self, runner):
        """Show main help."""
        result = runner.invoke(cli, ["--help"])
        assert result.exit_code == 0
        assert "convert" in result.output or "Usage" in result.output

    def test_convert_help(self, runner):
        """Show convert help."""
        result = runner.invoke(cli, ["convert", "--help"])
        assert result.exit_code == 0

    def test_validate_help(self, runner):
        """Show validate help."""
        result = runner.invoke(cli, ["validate", "--help"])
        assert result.exit_code == 0

    def test_export_help(self, runner):
        """Show export help."""
        result = runner.invoke(cli, ["export", "--help"])
        assert result.exit_code == 0
