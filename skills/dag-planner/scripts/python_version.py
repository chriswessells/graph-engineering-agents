"""Check the interpreter before loading workflow code."""

import sys

MINIMUM_PYTHON = (3, 12)


def require_supported_python() -> None:
    """Exit with an interpreter selection hint when Python is too old."""
    if sys.version_info[:2] < MINIMUM_PYTHON:
        required_version = ".".join(map(str, MINIMUM_PYTHON))
        detected_version = ".".join(map(str, sys.version_info[:3]))
        raise SystemExit(
            f"Python {required_version}+ is required for workflow commands. "
            f"Detected Python {detected_version} at {sys.executable}. "
            "Update PATH or rerun this command using the full path to a supported Python executable."
        )
