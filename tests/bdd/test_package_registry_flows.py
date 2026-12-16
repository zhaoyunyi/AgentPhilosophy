from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from agentphilosophy.cli import main


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def seed_source(root: Path, base_version: str = "1.0.0") -> None:
    write(
        root / "catalog.yaml",
        "schema_version: 1\ncontent_version: 1.2.3\nmodules: []\n",
    )
    write(
        root / "modules" / "base" / "module.yaml",
        """
name: base
description: Base skill
version: 1.0.0
requires: []
outputs:
  - id: skill
    type: rendered_file
    template: templates/SKILL.md.j2
    target: "{{ skill_targets.codex_project }}/base/SKILL.md"
""".strip().replace("version: 1.0.0", f"version: {base_version}")
        + "\n",
    )
    write(
        root / "modules/base/templates/SKILL.md.j2",
        "---\nname: base\n---\n\n{{ project_name }}\n",
    )
    write(
        root / "modules/feature/module.yaml",
        """
name: feature
description: Feature skill
version: 2.0.0
requires: [base]
outputs:
  - id: skill
    type: rendered_file
    template: templates/SKILL.md.j2
    target: "{{ skill_targets.codex_project }}/feature/SKILL.md"
""".strip()
        + "\n",
    )
    write(root / "modules/feature/templates/SKILL.md.j2", "feature\n")
    write(root / "presets" / "full.yaml", "name: full\nmodules: [base, feature]\n")


def test_user_can_build_central_registry_from_modules_and_presets(tmp_path: Path) -> None:
    source = tmp_path / "source"
    registry = tmp_path / "registry"
    seed_source(source)

    assert main(["package-registry", "build", str(source), "--output", str(registry)]) == 0

    base_manifest = yaml.safe_load(
        (registry / "packages/agentphilosophy/base/1.0.0/package.yaml").read_text(encoding="utf-8")
    )
    assert base_manifest["id"] == "agentphilosophy/base"
    assert base_manifest["schemaVersion"] == 1
    assert base_manifest["exports"][0]["target"] == "base/SKILL.md"
    feature_manifest = yaml.safe_load(
        (registry / "packages/agentphilosophy/feature/2.0.0/package.yaml").read_text(encoding="utf-8")
    )
    assert feature_manifest["dependencies"] == [{"id": "agentphilosophy/base", "range": "^1.0.0"}]
    preset_manifest = yaml.safe_load(
        (registry / "packages/agentphilosophy/preset/full/1.2.3/package.yaml").read_text(encoding="utf-8")
    )
    assert preset_manifest["kind"] == "meta"
    assert {item["id"] for item in preset_manifest["dependencies"]} == {
        "agentphilosophy/base",
        "agentphilosophy/feature",
    }


def test_user_cannot_overwrite_published_package_version(tmp_path: Path, capsys) -> None:
    source = tmp_path / "source"
    registry = tmp_path / "registry"
    seed_source(source)

    assert main(["package-registry", "build", str(source), "--output", str(registry)]) == 0
    write(source / "modules/base/templates/SKILL.md.j2", "changed\n")
    assert main(["package-registry", "publish", str(source), "--output", str(registry)]) == 1
    assert "不可覆写" in capsys.readouterr().out


def test_user_can_publish_registry_index_with_immutable_tree_digests(tmp_path: Path) -> None:
    source = tmp_path / "source"
    publish = tmp_path / "publish"
    seed_source(source)

    assert main(["package-registry", "publish", str(source), "--output", str(publish)]) == 0
    index = yaml.safe_load((publish / "registry-index.yaml").read_text(encoding="utf-8"))
    assert index["schemaVersion"] == 1
    assert index["packages"]
    assert all(item["treeDigest"].startswith("sha256:") for item in index["packages"])
    assert (publish / "artifacts").is_dir()


def test_user_can_generate_package_migration_proposal_without_overwriting_existing_config(tmp_path: Path) -> None:
    source = tmp_path / "source"
    registry = tmp_path / "registry"
    project = tmp_path / "project"
    seed_source(source)
    write(
        project / ".agentphilosophy.yaml",
        "project_name: Demo\npreset: full\nmodules: [base, feature]\n",
    )
    write(project / "skills/custom/SKILL.md", "custom\n")
    assert main(["package-registry", "build", str(source), "--output", str(registry)]) == 0

    assert main(
        [
            "--source",
            str(source),
            "--registry",
            str(registry),
            "migrate-packages",
            str(project),
        ]
    ) == 0
    assert (project / ".agents/migration/proposed.packages.agentphilosophy.yaml").is_file()
    assert "packages:" not in (project / ".agentphilosophy.yaml").read_text(encoding="utf-8")

    assert main(
        [
            "--source",
            str(source),
            "--registry",
            str(registry),
            "migrate-packages",
            str(project),
            "--write-config",
            "--mode",
            "vendor",
        ]
    ) == 0
    assert main(["--registry", str(registry), "resolve", str(project)]) == 0
    assert (project / ".agents/skills/base/SKILL.md").is_file()
    assert (project / ".agents/skills/custom/SKILL.md").is_file()


def test_user_must_explicitly_promote_local_package_without_aliasing_old_id(tmp_path: Path) -> None:
    project = tmp_path / "project"
    registry = tmp_path / "registry"
    write(
        project / ".agentphilosophy.yaml",
        """
schemaVersion: 1
packages: {dependencies: []}
local:
  - id: local/demo/skill
    path: .agent-src/skills/skill
""".strip()
        + "\n",
    )
    write(project / ".agent-src/skills/skill/SKILL.md", "local\n")

    assert (
        main(
            [
                "package-registry",
                "promote-local",
                str(project),
                "local/demo/skill",
                "--package-id",
                "org/skill",
                "--version",
                "1.0.0",
                "--output",
                str(registry),
            ]
        )
        == 0
    )
    assert (registry / "packages/org/skill/1.0.0/package.yaml").is_file()
    assert "local/demo/skill" not in (registry / "registry-index.yaml").read_text(encoding="utf-8")



@pytest.mark.parametrize(("version", "expected"), [("1.3.2", "^1.0.0"), ("0.3.2", "^0.3.2")])
def test_user_sees_compatible_dependency_ranges(tmp_path: Path, version: str, expected: str) -> None:
    """Given 稳定或 0.x 依赖版本，When 构建包，Then 用户看到不随补丁漂移的兼容范围。"""
    source = tmp_path / "source"
    registry = tmp_path / "registry"
    seed_source(source, version)

    assert main(["package-registry", "build", str(source), "--output", str(registry)]) == 0

    feature_manifest = yaml.safe_load(
        (registry / "packages/agentphilosophy/feature/2.0.0/package.yaml").read_text(encoding="utf-8")
    )
    assert feature_manifest["dependencies"] == [{"id": "agentphilosophy/base", "range": expected}]
    preset_manifest = yaml.safe_load(
        (registry / "packages/agentphilosophy/preset/full/1.2.3/package.yaml").read_text(encoding="utf-8")
    )
    ranges = {item["id"]: item["range"] for item in preset_manifest["dependencies"]}
    assert ranges == {"agentphilosophy/base": expected, "agentphilosophy/feature": "^2.0.0"}


@pytest.mark.parametrize("version", ["1.0.1", "1.1.0"])
def test_user_can_rebuild_registry_after_compatible_dependency_bump(tmp_path: Path, version: str) -> None:
    """Given 已发布 registry，When 依赖同主版本升级，Then 只新增该依赖版本。"""
    source = tmp_path / "source"
    registry = tmp_path / "registry"
    seed_source(source)

    assert main(["package-registry", "build", str(source), "--output", str(registry)]) == 0
    index = registry / "registry-index.yaml"
    before = yaml.safe_load(index.read_text(encoding="utf-8"))["packages"]
    seed_source(source, version)

    assert main(["package-registry", "build", str(source), "--output", str(registry)]) == 0
    after = yaml.safe_load(index.read_text(encoding="utf-8"))["packages"]
    assert all(item in after for item in before)
    added = [item for item in after if item not in before]
    assert [(item["id"], item["version"]) for item in added] == [("agentphilosophy/base", version)]


def test_user_must_bump_dependents_after_dependency_major_bump(tmp_path: Path, capsys) -> None:
    """Given 已发布 registry，When 依赖跨主版本升级且依赖方不升版，Then 构建拒绝覆写依赖方。"""
    source = tmp_path / "source"
    registry = tmp_path / "registry"
    seed_source(source)

    assert main(["package-registry", "build", str(source), "--output", str(registry)]) == 0
    seed_source(source, "2.0.0")

    assert main(["package-registry", "build", str(source), "--output", str(registry)]) == 1
    assert "不可覆写" in capsys.readouterr().out
