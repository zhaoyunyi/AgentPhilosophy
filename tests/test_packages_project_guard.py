from __future__ import annotations

from pathlib import Path

from agentphilosophy.cli import main


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def create_source(root: Path) -> None:
    write(
        root / "modules" / "doc-templates" / "module.yaml",
        """
name: doc-templates
description: Document templates
version: 1.0.0
project_types: [fullstack]
requires: []
conflicts: []
outputs:
  - id: agents
    type: rendered_file
    template: templates/AGENTS.md.j2
    target: AGENTS.md
    strategy: managed_replace
    on_existing_unmanaged: report_only
""".strip()
        + "\n",
    )
    write(
        root / "modules" / "doc-templates" / "templates" / "AGENTS.md.j2",
        "# {{ project_name }}\n",
    )
    write(
        root / "catalog.yaml",
        "schema_version: 1\ncontent_version: 0.2.0\nmodules:\n  - name: doc-templates\n",
    )


def create_packages_target(root: Path) -> None:
    write(
        root / ".agentphilosophy.yaml",
        """
project_name: Demo
project_type: fullstack
schemaVersion: 1
modules: []
packages:
  defaultMode: reference
  dependencies:
    - id: agentphilosophy/doc-templates
      range: ^1.0.0
vars:
  primary_tool: Codex CLI
""".strip()
        + "\n",
    )


def test_push_dry_run_refuses_packages_project(tmp_path: Path, capsys) -> None:
    source = tmp_path / "source"
    target = tmp_path / "target"
    create_source(source)
    create_packages_target(target)

    exit_code = main(["--source", str(source), "push", str(target), "--dry-run"])

    assert exit_code == 1
    output = capsys.readouterr().out
    assert "packages" in output
    assert "resolve" in output
    assert not (target / "AGENTS.md").exists()
    assert not (target / ".agents" / "agentphilosophy-state.yaml").exists()


def test_push_apply_refuses_packages_project_and_writes_nothing(tmp_path: Path) -> None:
    source = tmp_path / "source"
    target = tmp_path / "target"
    create_source(source)
    create_packages_target(target)

    assert main(["--source", str(source), "push", str(target), "--apply"]) == 1
    assert not (target / "AGENTS.md").exists()
    assert not (target / ".agents" / "agentphilosophy-state.yaml").exists()


def test_validate_refuses_packages_project(tmp_path: Path, capsys) -> None:
    source = tmp_path / "source"
    target = tmp_path / "target"
    create_source(source)
    create_packages_target(target)

    exit_code = main(["--source", str(source), "validate", str(target)])

    assert exit_code == 1
    output = capsys.readouterr().out
    assert "packages" in output
    assert "resolve" in output


def test_legacy_project_without_packages_key_remains_accepted(tmp_path: Path) -> None:
    source = tmp_path / "source"
    target = tmp_path / "target"
    create_source(source)
    write(
        target / ".agentphilosophy.yaml",
        """
project_name: Demo
project_type: fullstack
modules:
  - doc-templates
vars:
  primary_tool: Codex CLI
""".strip()
        + "\n",
    )

    assert main(["--source", str(source), "push", str(target), "--dry-run"]) == 0
