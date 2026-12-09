from __future__ import annotations

import subprocess
from pathlib import Path

import yaml

from agentphilosophy.cli import main
from agentphilosophy.cloud_loader import CloudPrincipal, load_project


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def package(registry: Path, *, visibility: str = "public", projects: list[str] | None = None) -> None:
    root = registry / "packages/org/base/1.0.0"
    projects_yaml = (
        "projects: []"
        if projects is None
        else "projects: " + yaml.safe_dump(projects, default_flow_style=True).strip()
    )
    write(
        root / "package.yaml",
        f"""
id: org/base
version: 1.0.0
schemaVersion: 1
visibility: {visibility}
{projects_yaml if projects is not None else "projects: []"}
dependencies: []
exports:
  - source: SKILL.md
    target: base/SKILL.md
    kind: skill
""".strip()
        + "\n",
    )
    write(root / "SKILL.md", "base\n")


def project(root: Path) -> None:
    write(
        root / ".agentphilosophy.yaml",
        """
schemaVersion: 1
packages:
  dependencies:
    - id: org/base
      range: ^1.0.0
""".strip()
        + "\n",
    )


def test_user_cloud_loader_fails_closed_for_permission_boundary(tmp_path: Path) -> None:
    registry = tmp_path / "registry"
    package(registry, visibility="project", projects=["allowed-project"])
    target = tmp_path / "project"
    project(target)
    assert main(["--registry", str(registry), "resolve", str(target)]) == 0

    result = load_project(target, registry, CloudPrincipal("other-project"))
    assert not result.accepted
    assert not result.rules
    assert any(item.category == "permission" for item in result.diagnostics)


def test_user_cloud_loader_rebuilds_missing_index_without_writing_project(tmp_path: Path) -> None:
    registry = tmp_path / "registry"
    package(registry)
    target = tmp_path / "project"
    project(target)
    write(target / ".gitignore", ".agents/package-cache/\n.agents/package-index.yaml\n.agents/skills/\n")
    assert main(["--registry", str(registry), "resolve", str(target)]) == 0
    index = target / ".agents/package-index.yaml"
    index.unlink()
    subprocess.run(["git", "init", "-q"], cwd=target, check=True)
    subprocess.run(
        ["git", "add", ".agentphilosophy.yaml", ".gitignore", ".agentphilosophy.lock"],
        cwd=target,
        check=True,
    )
    subprocess.run(
        ["git", "-c", "user.email=test@example.com", "-c", "user.name=test", "commit", "-qm", "init"],
        cwd=target,
        check=True,
    )

    result = load_project(target, registry, CloudPrincipal("project"))
    assert result.accepted
    assert result.rebuilt_index
    assert not index.exists()
    assert result.rules["skills/base/SKILL.md"] == b"base\n"


def test_user_cloud_loader_requires_clean_immutable_revision(tmp_path: Path) -> None:
    registry = tmp_path / "registry"
    package(registry)
    target = tmp_path / "project"
    project(target)
    assert main(["--registry", str(registry), "resolve", str(target)]) == 0
    subprocess.run(["git", "init", "-q"], cwd=target, check=True)
    subprocess.run(["git", "add", ".agentphilosophy.yaml", ".agentphilosophy.lock"], cwd=target, check=True)
    subprocess.run(
        ["git", "-c", "user.email=test@example.com", "-c", "user.name=test", "commit", "-qm", "init"],
        cwd=target,
        check=True,
    )
    write(target / ".agentphilosophy.yaml", (target / ".agentphilosophy.yaml").read_text(encoding="utf-8") + "\n")

    result = load_project(target, registry, CloudPrincipal("project"))
    assert not result.accepted
    assert any(item.category == "revision" for item in result.diagnostics)
