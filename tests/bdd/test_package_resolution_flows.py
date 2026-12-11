from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest
import yaml

from agentphilosophy.cli import main
from agentphilosophy.hashing import sha256_bytes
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
    """user Given reference 模式中央包（含技能和可执行脚本），When resolve，Then 投影为只读常规文件并保留执行位。"""
    registry = tmp_path / "registry"
    package(
        registry,
        "org/base",
        "1.0.0",
        exports=(
            "  - source: skills/base/SKILL.md\n"
            "    target: base/SKILL.md\n"
            "    kind: skill\n"
            "  - source: skills/base/scripts/run.sh\n"
            "    target: base/scripts/run.sh\n"
            "    kind: skill"
        ),
    )
    write(
        registry / "packages/org/base/1.0.0/skills/base/SKILL.md",
        "---\nname: base\ndescription: base skill\n---\n",
    )
    script = registry / "packages/org/base/1.0.0/skills/base/scripts/run.sh"
    write(script, "#!/usr/bin/env bash\necho ok\n")
    os.chmod(script, 0o755)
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
    assert projection.is_file()
    assert not projection.is_symlink()
    assert (projection.stat().st_mode & 0o222) == 0
    assert projection.read_text(encoding="utf-8").startswith("---\nname: base")
    projected_script = project / ".agents/skills/base/scripts/run.sh"
    assert projected_script.is_file()
    assert not projected_script.is_symlink()
    assert (projected_script.stat().st_mode & 0o222) == 0
    assert (projected_script.stat().st_mode & stat.S_IXUSR) != 0
    assert (project / ".agents/package-index.yaml").is_file()
    assert main(["--registry", str(registry), "check", str(project)]) == 0
    assert main(["--registry", str(registry), "resolve", str(project)]) == 0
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


def test_user_check_rejects_legacy_symlink_projection_and_resolve_upgrades_it(tmp_path: Path, capsys) -> None:
    """user Given 旧版软链接投影，When check 后再 resolve，Then check 报错且 resolve 无损升级为常规文件。"""
    registry = tmp_path / "registry"
    package(
        registry,
        "org/base",
        "1.0.0",
        exports="  - source: skills/base/SKILL.md\n    target: base/SKILL.md\n    kind: skill",
    )
    write(registry / "packages/org/base/1.0.0/skills/base/SKILL.md", "---\nname: base\ndescription: demo\n---\n")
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
    capsys.readouterr()

    # 模拟 v2.3.0 旧版文件级软链接投影与旧 resolverVersion
    projection = project / ".agents/skills/base/SKILL.md"
    cache_files = list((project / ".agents/package-cache").rglob("SKILL.md"))
    assert len(cache_files) == 1
    os.chmod(projection, 0o600)
    projection.unlink()
    projection.symlink_to(os.path.relpath(cache_files[0], projection.parent))
    index_path = project / ".agents/package-index.yaml"
    index = yaml.safe_load(index_path.read_text(encoding="utf-8"))
    index["resolverVersion"] = "0.1.0"
    index_path.write_text(yaml.safe_dump(index, sort_keys=False), encoding="utf-8")

    assert main(["--registry", str(registry), "check", str(project)]) == 1
    check_out = capsys.readouterr().out
    assert "symlink" in check_out.lower()
    assert "resolverVersion is stale" in check_out

    assert main(["--registry", str(registry), "resolve", str(project)]) == 0
    capsys.readouterr()
    assert projection.is_file()
    assert not projection.is_symlink()
    assert main(["--registry", str(registry), "check", str(project)]) == 0


def test_user_check_warns_and_strict_rejects_legacy_codex_skills_shadowing(tmp_path: Path, capsys) -> None:
    """user Given 已启用 packages 但残留 .codex/skills，When check，Then 普通告警、strict 拒绝。"""
    registry = tmp_path / "registry"
    package(
        registry,
        "org/base",
        "1.0.0",
        exports="  - source: skills/base/SKILL.md\n    target: base/SKILL.md\n    kind: skill",
    )
    write(registry / "packages/org/base/1.0.0/skills/base/SKILL.md", "---\nname: base\ndescription: demo\n---\n")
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
    write(
        project / ".gitignore",
        ".agents/package-cache/\n.agents/package-index.yaml\n.agents/package-transactions/\n"
        ".agents/skills/\n.agents/references/\n.agents/rules/\n",
    )
    write(project / ".codex/skills/base/SKILL.md", "---\nname: base\ndescription: stale legacy\n---\n")
    assert main(["--registry", str(registry), "resolve", str(project)]) == 0
    subprocess.run(["git", "init"], cwd=project, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=project, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=project, check=True, capture_output=True)
    subprocess.run(["git", "add", "."], cwd=project, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=project, check=True, capture_output=True)
    assert main(["--registry", str(registry), "resolve", str(project)]) == 0
    capsys.readouterr()

    assert main(["--registry", str(registry), "check", str(project), "--format", "json"]) == 0
    normal = json.loads(capsys.readouterr().out)
    assert normal["ok"] is True
    assert any(".codex/skills" in warning for warning in normal["warnings"])

    assert main(["--registry", str(registry), "check", str(project), "--strict", "--format", "json"]) == 1
    strict = json.loads(capsys.readouterr().out)
    assert strict["ok"] is False
    assert any(".codex/skills" in error for error in strict["errors"])


def test_user_can_prune_unchanged_legacy_codex_skills_and_preserve_unmanaged(tmp_path: Path, capsys) -> None:
    """user Given 残留托管与未托管 .codex/skills，When --prune-legacy-codex，Then 清理托管项并保留自有项。"""
    registry = tmp_path / "registry"
    package(
        registry,
        "org/base",
        "1.0.0",
        exports="  - source: skills/base/SKILL.md\n    target: base/SKILL.md\n    kind: skill",
    )
    write(registry / "packages/org/base/1.0.0/skills/base/SKILL.md", "---\nname: base\ndescription: central\n---\n")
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
    legacy_skill_bytes = b"---\nname: base\ndescription: legacy managed\n---\n"
    legacy_meta_bytes = b"interface:\n  display_name: Base\n"
    write(project / ".codex/skills/base/SKILL.md", legacy_skill_bytes.decode("utf-8"))
    write(project / ".codex/skills/base/agents/openai.yaml", legacy_meta_bytes.decode("utf-8"))
    write(project / ".codex/skills/user-owned/SKILL.md", "---\nname: user-owned\ndescription: custom\n---\n")
    write(project / ".codex/config.toml", "model = \"o3\"\n")
    write(
        project / ".agents/agentphilosophy-state.yaml",
        yaml.safe_dump(
            {
                "schema_version": 1,
                "files": [
                    {
                        "path": ".codex/skills/base/SKILL.md",
                        "module": "skill-base",
                        "last_written_hash": sha256_bytes(legacy_skill_bytes),
                    },
                    {
                        "path": ".codex/skills/base/agents/openai.yaml",
                        "module": "skill-base",
                        "last_written_hash": sha256_bytes(legacy_meta_bytes),
                    },
                    {
                        "path": "AGENTS.md",
                        "module": "doc-templates",
                        "last_written_hash": sha256_bytes(b"# AGENTS\n"),
                    },
                ],
            },
            sort_keys=False,
        ),
    )

    assert main(["--registry", str(registry), "resolve", str(project), "--prune-legacy-codex", "--dry-run"]) == 0
    dry_out = capsys.readouterr().out
    assert ".codex/skills/base/SKILL.md" in dry_out
    assert (project / ".codex/skills/base/SKILL.md").exists()

    assert main(["--registry", str(registry), "resolve", str(project), "--prune-legacy-codex"]) == 0
    apply_out = capsys.readouterr().out
    assert not (project / ".codex/skills/base").exists()
    assert (project / ".codex/skills/user-owned/SKILL.md").is_file()
    assert (project / ".codex/config.toml").is_file()
    assert "user-owned" in apply_out or ".codex/skills" in apply_out
    state = yaml.safe_load((project / ".agents/agentphilosophy-state.yaml").read_text(encoding="utf-8"))
    state_paths = {item["path"] for item in state["files"]}
    assert ".codex/skills/base/SKILL.md" not in state_paths
    assert ".codex/skills/base/agents/openai.yaml" not in state_paths
    assert "AGENTS.md" in state_paths
    assert main(["--registry", str(registry), "check", str(project)]) == 0


def test_user_prune_legacy_codex_refuses_manually_edited_managed_files(tmp_path: Path, capsys) -> None:
    """user Given 旧托管 .codex/skills 文件已被手改，When resolve --prune-legacy-codex，Then 拒绝删除且保留原内容。"""
    registry = tmp_path / "registry"
    package(
        registry,
        "org/base",
        "1.0.0",
        exports="  - source: skills/base/SKILL.md\n    target: base/SKILL.md\n    kind: skill",
    )
    write(registry / "packages/org/base/1.0.0/skills/base/SKILL.md", "---\nname: base\ndescription: central\n---\n")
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
    original_bytes = b"---\nname: base\ndescription: original\n---\n"
    write(project / ".codex/skills/base/SKILL.md", "# hand edited by user\n")
    write(project / ".codex/skills/other/SKILL.md", "---\nname: other\ndescription: unchanged\n---\n")
    write(
        project / ".agents/agentphilosophy-state.yaml",
        yaml.safe_dump(
            {
                "schema_version": 1,
                "files": [
                    {
                        "path": ".codex/skills/base/SKILL.md",
                        "module": "skill-base",
                        "last_written_hash": sha256_bytes(original_bytes),
                    },
                    {
                        "path": ".codex/skills/other/SKILL.md",
                        "module": "skill-other",
                        "last_written_hash": sha256_bytes(b"---\nname: other\ndescription: unchanged\n---\n"),
                    },
                ],
            },
            sort_keys=False,
        ),
    )

    assert main(["--registry", str(registry), "resolve", str(project), "--prune-legacy-codex"]) == 1
    out = capsys.readouterr().out
    assert "refuse to prune changed legacy file" in out
    assert (project / ".codex/skills/base/SKILL.md").read_text(encoding="utf-8") == "# hand edited by user\n"
    assert (project / ".codex/skills/other/SKILL.md").is_file()


@pytest.mark.skipif(shutil.which("codex") is None, reason="codex CLI not installed")
def test_user_reference_package_projection_is_discovered_by_codex_cli(tmp_path: Path) -> None:
    """user Given reference 模式 resolve 的项目，When Codex CLI 扫描，Then 从 .agents/skills 发现技能。"""
    registry = tmp_path / "registry"
    package(
        registry,
        "org/base",
        "1.0.0",
        exports="  - source: skills/base/SKILL.md\n    target: base/SKILL.md\n    kind: skill",
    )
    write(
        registry / "packages/org/base/1.0.0/skills/base/SKILL.md",
        "---\nname: base-host-check\ndescription: host discovery check\n---\n# Base\n",
    )
    project = tmp_path / "project"
    (project / ".git").mkdir(parents=True)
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

    proc = subprocess.Popen(
        ["codex", "app-server", "--stdio"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert proc.stdin is not None and proc.stdout is not None
        for req in (
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"clientInfo": {"name": "test", "version": "0.1"}},
            },
            {"jsonrpc": "2.0", "method": "initialized", "params": {}},
            {"jsonrpc": "2.0", "id": 2, "method": "skills/list", "params": {"cwds": [str(project.resolve())]}},
        ):
            proc.stdin.write(json.dumps(req) + "\n")
        proc.stdin.flush()
        response = None
        for _ in range(30):
            line = proc.stdout.readline()
            if not line:
                break
            message = json.loads(line)
            if message.get("id") == 2:
                response = message
                break
        assert response is not None
        entry = response["result"]["data"][0]
        assert entry["errors"] == []
        repo_skills = [skill for skill in entry["skills"] if skill.get("scope") == "repo"]
        assert [skill["name"] for skill in repo_skills] == ["base-host-check"]
        assert Path(repo_skills[0]["path"]).resolve() == (project / ".agents/skills/base/SKILL.md").resolve()
    finally:
        proc.terminate()
        proc.wait(timeout=5)

