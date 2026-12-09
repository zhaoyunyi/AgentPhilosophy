from __future__ import annotations

from pathlib import Path

import yaml

from agentphilosophy.cli import main
from agentphilosophy.package_resolver import recover_project_transactions


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def package(registry: Path, package_id: str, version: str, *, dependencies: str = "", exports: str = "") -> None:
    root = registry / "packages" / package_id / version
    write(
        root / "package.yaml",
        f"""
id: {package_id}
version: {version}
schemaVersion: 1
dependencies:
{dependencies or "  []"}
exports:
{exports or "  []"}
""".strip()
        + "\n",
    )


def test_user_can_resolve_reference_package_into_read_only_projection(tmp_path: Path, capsys) -> None:
    registry = tmp_path / "registry"
    package(
        registry,
        "org/base",
        "1.0.0",
        exports="  - source: skills/base/SKILL.md\n    target: base/SKILL.md\n    kind: skill",
    )
    write(registry / "packages/org/base/1.0.0/skills/base/SKILL.md", "---\nname: base\n---\n")
    project = tmp_path / "project"
    write(
        project / ".agentphilosophy.yaml",
        """
schemaVersion: 1
packages:
  defaultMode: reference
  dependencies:
    - id: org/base
      range: ^1.0.0
""".strip()
        + "\n",
    )

    assert main(["--registry", str(registry), "resolve", str(project)]) == 0

    lock = yaml.safe_load((project / ".agentphilosophy.lock").read_text(encoding="utf-8"))
    assert lock["schemaVersion"] == 1
    assert lock["packages"][0]["id"] == "org/base"
    assert lock["packages"][0]["mode"] == "reference"
    projection = project / ".agents/skills/base/SKILL.md"
    assert projection.is_symlink()
    assert projection.read_text(encoding="utf-8").startswith("---\nname: base")
    assert (project / ".agents/package-index.yaml").is_file()
    assert main(["--registry", str(registry), "check", str(project)]) == 0
    assert "resolved" in capsys.readouterr().out


def test_user_can_project_central_references_and_rule_fragments_without_writing_spec(tmp_path: Path) -> None:
    registry = tmp_path / "registry"
    root = registry / "packages/org/rules/1.0.0"
    write(
        root / "package.yaml",
        """
id: org/rules
version: 1.0.0
schemaVersion: 1
dependencies: []
exports:
  - source: reference.md
    target: references/spec/ProgramSpec.md
    kind: reference
  - source: rule.md
    target: rules/program.md
    kind: rule
""".strip()
        + "\n",
    )
    write(root / "reference.md", "reference\n")
    write(root / "rule.md", "rule\n")
    project = tmp_path / "project"
    write(
        project / ".agentphilosophy.yaml",
        """
schemaVersion: 1
packages:
  dependencies:
    - id: org/rules
      range: ^1.0.0
""".strip()
        + "\n",
    )
    assert main(["--registry", str(registry), "resolve", str(project)]) == 0
    assert (project / ".agents/references/spec/ProgramSpec.md").read_text(encoding="utf-8") == "reference\n"
    assert (project / ".agents/rules/program.md").read_text(encoding="utf-8") == "rule\n"
    assert not (project / "spec/ProgramSpec.md").exists()


def test_user_can_vendor_dependency_closure_and_check_tampering(tmp_path: Path, capsys) -> None:
    registry = tmp_path / "registry"
    package(
        registry,
        "org/base",
        "1.0.0",
        exports="  - source: skills/base/SKILL.md\n    target: base/SKILL.md\n    kind: skill",
    )
    write(registry / "packages/org/base/1.0.0/skills/base/SKILL.md", "base\n")
    package(
        registry,
        "org/preset",
        "1.0.0",
        dependencies="  - id: org/base\n    range: ^1.0.0",
    )
    project = tmp_path / "project"
    write(
        project / ".agentphilosophy.yaml",
        """
schemaVersion: 1
packages:
  defaultMode: vendor
  dependencies:
    - id: org/preset
      range: ^1.0.0
""".strip()
        + "\n",
    )

    assert main(["--registry", str(registry), "resolve", str(project)]) == 0
    assert (project / "vendor/org/preset/1.0.0/package.yaml").is_file()
    assert (project / "vendor/org/base/1.0.0/package.yaml").is_file()

    write(project / "vendor/org/base/1.0.0/skills/base/SKILL.md", "tampered\n")
    assert main(["--registry", str(registry), "check", str(project)]) == 1
    assert "摘要不一致" in capsys.readouterr().out
    assert main(["--registry", str(registry), "resolve", str(project)]) == 1
    assert "摘要不一致" in capsys.readouterr().out


def test_user_can_preview_update_without_writing_lockfile(tmp_path: Path) -> None:
    registry = tmp_path / "registry"
    for version in ("1.0.0", "1.1.0"):
        package(
            registry,
            "org/base",
            version,
            exports="  - source: skills/base/SKILL.md\n    target: base/SKILL.md\n    kind: skill",
        )
        write(registry / f"packages/org/base/{version}/skills/base/SKILL.md", f"{version}\n")
    project = tmp_path / "project"
    write(
        project / ".agentphilosophy.yaml",
        """
schemaVersion: 1
packages:
  defaultMode: reference
  dependencies:
    - id: org/base
      range: ^1.0.0
""".strip()
        + "\n",
    )
    assert main(["--registry", str(registry), "resolve", str(project)]) == 0
    before = (project / ".agentphilosophy.lock").read_bytes()

    assert main(["--registry", str(registry), "resolve", "update", str(project), "--dry-run"]) == 0
    assert (project / ".agentphilosophy.lock").read_bytes() == before

    assert main(["--registry", str(registry), "resolve", "update", str(project)]) == 0
    lock = yaml.safe_load((project / ".agentphilosophy.lock").read_text(encoding="utf-8"))
    assert lock["packages"][0]["version"] == "1.1.0"


def test_user_can_add_local_skill_and_append_overlay_without_central_mutation(tmp_path: Path) -> None:
    registry = tmp_path / "registry"
    package(
        registry,
        "org/base",
        "1.0.0",
        exports="  - source: skills/base/SKILL.md\n    target: base/SKILL.md\n    kind: skill",
    )
    write(registry / "packages/org/base/1.0.0/skills/base/SKILL.md", "base rule\n")
    project = tmp_path / "project"
    write(
        project / ".agentphilosophy.yaml",
        """
schemaVersion: 1
generateGuides: true
packages:
  dependencies:
    - id: org/base
      range: ^1.0.0
local:
  - id: local/demo/own
    path: .agent-src/skills/own
extends:
  - base: org/base
    range: ^1.0.0
    path: .agent-src/overlays/base
    operations:
      - mode: append
        source: add.md
        target: base/SKILL.md
""".strip()
        + "\n",
    )
    write(project / ".agent-src/skills/own/SKILL.md", "own rule\n")
    write(project / ".agent-src/overlays/base/add.md", "local addition\n")

    assert main(["--registry", str(registry), "resolve", str(project)]) == 0
    assert (project / ".agents/skills/base/SKILL.md").read_text(encoding="utf-8") == "base rule\nlocal addition\n"
    assert (project / ".agents/skills/own/SKILL.md").read_text(encoding="utf-8") == "own rule\n"
    assert "resolver 生成" in (project / "AGENTS.md").read_text(encoding="utf-8")
    assert "resolver 生成" in (project / "CLAUDE.md").read_text(encoding="utf-8")


def test_user_strict_check_rejects_local_override_and_check_rebuild_requirement(tmp_path: Path, capsys) -> None:
    registry = tmp_path / "registry"
    package(
        registry,
        "org/base",
        "1.0.0",
        exports="  - source: skills/base/SKILL.md\n    target: base/SKILL.md\n    kind: skill",
    )
    write(registry / "packages/org/base/1.0.0/skills/base/SKILL.md", "base\n")
    project = tmp_path / "project"
    write(
        project / ".agentphilosophy.yaml",
        """
schemaVersion: 1
localOverrides:
  - .agent-src/override
packages:
  dependencies:
    - id: org/base
      range: ^1.0.0
""".strip()
        + "\n",
    )
    assert main(["--registry", str(registry), "resolve", str(project)]) == 0
    (project / ".agents/package-index.yaml").unlink()

    assert main(["--registry", str(registry), "check", str(project), "--strict"]) == 1
    assert "strict check rejects local override" in capsys.readouterr().out


def test_user_cannot_resolve_duplicate_export_targets(tmp_path: Path, capsys) -> None:
    registry = tmp_path / "registry"
    for package_id in ("org/one", "org/two"):
        package(
            registry,
            package_id,
            "1.0.0",
            exports="  - source: SKILL.md\n    target: shared/SKILL.md\n    kind: skill",
        )
        write(registry / f"packages/{package_id}/1.0.0/SKILL.md", package_id)
    project = tmp_path / "project"
    write(
        project / ".agentphilosophy.yaml",
        """
schemaVersion: 1
packages:
  dependencies:
    - id: org/one
      range: ^1.0.0
    - id: org/two
      range: ^1.0.0
""".strip()
        + "\n",
    )

    assert main(["--registry", str(registry), "resolve", str(project)]) == 1
    assert "export target conflict" in capsys.readouterr().out
    assert not (project / ".agentphilosophy.lock").exists()


def test_user_can_switch_reference_and_vendor_without_leaving_stale_source_dirs(tmp_path: Path) -> None:
    registry = tmp_path / "registry"
    package(
        registry,
        "org/base",
        "1.0.0",
        exports="  - source: SKILL.md\n    target: base/SKILL.md\n    kind: skill",
    )
    write(registry / "packages/org/base/1.0.0/SKILL.md", "base\n")
    project = tmp_path / "project"
    write(
        project / ".agentphilosophy.yaml",
        """
schemaVersion: 1
packages:
  defaultMode: reference
  dependencies:
    - id: org/base
      range: ^1.0.0
""".strip()
        + "\n",
    )
    assert main(["--registry", str(registry), "resolve", str(project)]) == 0
    assert (project / "vendor").is_dir()
    assert not any((project / "vendor").iterdir())

    config = (project / ".agentphilosophy.yaml").read_text(encoding="utf-8").replace(
        "defaultMode: reference", "defaultMode: vendor"
    )
    write(project / ".agentphilosophy.yaml", config)
    assert main(["--registry", str(registry), "resolve", str(project)]) == 0
    assert (project / "vendor/org/base/1.0.0/SKILL.md").is_file()
    assert not any((project / ".agents/package-cache").iterdir())


def test_user_can_recover_an_interrupted_package_transaction_before_next_resolve(tmp_path: Path) -> None:
    project = tmp_path / "project"
    write(project / ".agentphilosophy.lock", "new\n")
    transaction = project / ".agents/package-transactions/txn"
    write(transaction / "backup/0", "old\n")
    write(
        transaction / "journal.yaml",
        """
phase: installing
entries:
  - target: .agentphilosophy.lock
    staged: lockfile
    backup: backup/0
""".strip()
        + "\n",
    )

    report = recover_project_transactions(project)
    assert report.ok
    assert (project / ".agentphilosophy.lock").read_text(encoding="utf-8") == "old\n"
    assert not transaction.exists()


def test_user_can_explicitly_preview_updates_for_multiple_projects(tmp_path: Path, capsys) -> None:
    registry = tmp_path / "registry"
    for version in ("1.0.0", "1.1.0"):
        package(
            registry,
            "org/base",
            version,
            exports="  - source: SKILL.md\n    target: base/SKILL.md\n    kind: skill",
        )
        write(registry / f"packages/org/base/{version}/SKILL.md", version)
    projects = []
    before = []
    for name in ("one", "two"):
        project = tmp_path / name
        write(
            project / ".agentphilosophy.yaml",
            """
schemaVersion: 1
packages:
  dependencies:
    - id: org/base
      range: ^1.0.0
""".strip()
            + "\n",
        )
        assert main(["--registry", str(registry), "resolve", str(project)]) == 0
        projects.append(project)
        before.append((project / ".agentphilosophy.lock").read_bytes())
    capsys.readouterr()
    registry_file = tmp_path / "registry.yaml"
    write(
        registry_file,
        "schema_version: 1\nprojects:\n"
        + "".join(f"  - name: {project.name}\n    path: {project}\n" for project in projects),
    )

    assert main(
        [
            "--source",
            str(tmp_path),
            "--registry",
            str(registry),
            "batch-resolve",
            "--all",
            "--dry-run",
            "--format",
            "json",
        ]
    ) == 0
    result = yaml.safe_load(capsys.readouterr().out)
    assert result["ok"]
    assert [project.joinpath(".agentphilosophy.lock").read_bytes() for project in projects] == before

