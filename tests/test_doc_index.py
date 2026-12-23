from __future__ import annotations

from pathlib import Path

from agentphilosophy.commands import validate_target
from agentphilosophy.source import Report, validate_doc_index, validate_source

ROOT = Path(__file__).resolve().parents[1]


def test_every_long_lived_doc_is_reachable_from_the_index() -> None:
    report = validate_source(ROOT)
    assert not any("docs/README.md does not index" in error for error in report.errors)
    assert not any("README.md does not link docs/README.md" in error for error in report.errors)


def test_unindexed_doc_fails_validation(tmp_path: Path) -> None:
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "README.md").write_text("# Index\n", encoding="utf-8")
    (docs / "orphan.md").write_text("# Orphan\n", encoding="utf-8")

    report = Report()
    validate_doc_index(tmp_path, report)

    assert report.errors == ["docs/README.md does not index docs/orphan.md"]


def test_project_validation_rejects_unindexed_doc(tmp_path: Path) -> None:
    project = tmp_path / "project"
    docs = project / "docs"
    docs.mkdir(parents=True)
    (docs / "README.md").write_text("# Index\n", encoding="utf-8")
    (docs / "orphan.md").write_text("# Orphan\n", encoding="utf-8")
    (project / ".agentphilosophy.yaml").write_text(
        "project_name: demo\nproject_type: orchestrator\nmodules: []\n",
        encoding="utf-8",
    )

    report = validate_target(tmp_path / "source", project)

    assert "docs/README.md does not index docs/orphan.md" in report.errors


def test_readme_must_link_existing_doc_index(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text("# Project\n", encoding="utf-8")
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "README.md").write_text("# Index\n", encoding="utf-8")

    report = Report()
    validate_doc_index(tmp_path, report)

    assert report.errors == ["README.md does not link docs/README.md"]
