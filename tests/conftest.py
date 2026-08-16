"""Shared fixtures for graph-engineering-agents tests."""

import json
from pathlib import Path

import pytest


@pytest.fixture
def project_root(tmp_path):
    """Create a minimal project directory structure for testing."""
    dirs = [
        ".state/waves/1",
        ".state/waves/2",
        ".state/iterations",
        ".state/escalations",
        "specs",
        "design",
        "src",
        "tests",
        "docs/reviews",
    ]
    for d in dirs:
        (tmp_path / d).mkdir(parents=True, exist_ok=True)
    return tmp_path


@pytest.fixture
def sample_dag():
    """A valid DAG JSON structure for testing."""
    return {
        "version": 1,
        "status": "approved",
        "created_at": "2026-08-14T10:00:00Z",
        "approved_at": "2026-08-14T11:00:00Z",
        "waves": [
            {
                "id": "wave-1",
                "status": "pending",
                "designs": ["design-mvp", "design-feature-001"],
                "depends_on": [],
                "initiation_file": ".state/waves/1/initiation.md",
                "parallelizable": True,
            },
            {
                "id": "wave-2",
                "status": "pending",
                "designs": ["design-feature-002"],
                "depends_on": ["wave-1"],
                "initiation_file": ".state/waves/2/initiation.md",
                "parallelizable": True,
            },
        ],
        "provenance": {
            "specs_approved": ["mvp", "feature-001", "feature-002"],
            "designs_approved": [
                "design-mvp",
                "design-feature-001",
                "design-feature-002",
            ],
            "dag_review_iterations": 2,
        },
    }


@pytest.fixture
def sample_provenance():
    """A valid provenance JSON structure for testing."""
    return {
        "project": "test-project",
        "completed_at": "2026-08-14T15:00:00Z",
        "acceptance_criteria": [
            {
                "id": "AC-1",
                "spec": "specs/mvp.md",
                "design": "design/design-mvp.md",
                "implementation": {
                    "wave": "wave-1",
                    "files": ["src/auth/login.ts"],
                    "commit": "abc123",
                },
                "tests": {
                    "files": ["tests/auth/login.test.ts"],
                    "result": "pass",
                    "coverage": "97%",
                },
                "reviews": {
                    "pe_approved": "docs/reviews/wave-1-pe-final.md",
                    "arch_approved": "docs/reviews/wave-1-arch-final.md",
                },
                "status": "satisfied",
            }
        ],
        "total_waves": 1,
        "total_review_iterations": 3,
        "lessons_indexed": True,
        "knowledge_updated": True,
    }


@pytest.fixture
def sample_wave_status():
    """A sample wave status JSON structure."""
    return {
        "wave": 1,
        "status": "pending",
        "started_at": None,
        "completed_at": None,
        "iterations": 0,
        "designs": ["design-mvp", "design-feature-001"],
        "blockers": [],
    }


@pytest.fixture
def repo_root():
    """Return the actual repository root path."""
    return Path(__file__).parent.parent
