from pathlib import Path

import pytest
import yaml

from agentphilosophy.cli import main
from agentphilosophy.yamlio import read_yaml

SOURCE = Path(__file__).resolve().parents[2]
MODULE_NAME = "skill-verify-agentphilosophy-sync"
SKILL_NAME = "verify-agentphilosophy-sync"


def test_user_installs_verify_agentphilosophy_sync_into_both_skill_directories(
    tmp_path: Path, validate_skill_contract
) -> None:
    """user Given 已接入空项目，When 追加验证同步 CLI 的模块并应用，Then 两个技能目录都有 control-sync 和功能地图。"""
    target = tmp_path / "project"
    assert main(["--source", str(SOURCE), "init", str(target), "--preset", "orchestrator"]) == 0
    config_path = target / ".agentphilosophy.yaml"
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    config["modules"] = [MODULE_NAME]
    config_path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8")

    assert main(["--source", str(SOURCE), "validate", str(target)]) == 0
    assert main(["--source", str(SOURCE), "push", str(target), "--dry-run"]) == 0
    assert main(["--source", str(SOURCE), "push", str(target), "--apply"]) == 0

    repo_skill = target / "skills" / SKILL_NAME
    host_skill = target / ".agents/skills" / SKILL_NAME
    expected_files = {
        "SKILL.md",
        "control-sync",
        "agents/openai.yaml",
        "features/README.md",
        "features/init-project.md",
        "features/preview-push.md",
        "features/apply-push.md",
        "features/protect-unmanaged.md",
        "features/migrate-write-config.md",
    }
    for folder in (repo_skill, host_skill):
        validate_skill_contract(folder, SKILL_NAME)
        files = {path.relative_to(folder).as_posix() for path in folder.rglob("*") if path.is_file()}
        assert expected_files <= files
        helper = folder / "control-sync"
        assert helper.is_file()
        assert helper.stat().st_mode & 0o111
        skill_text = (folder / "SKILL.md").read_text(encoding="utf-8")
        assert "control-sync launch" in skill_text
        assert "doctor: ok" in skill_text
        openai = yaml.safe_load((folder / "agents/openai.yaml").read_text(encoding="utf-8"))
        assert openai["policy"]["allow_implicit_invocation"] is True
        assert f"${SKILL_NAME}" in openai["interface"]["default_prompt"]
    repo_files = {p.relative_to(repo_skill): p.read_bytes() for p in repo_skill.rglob("*") if p.is_file()}
    host_files = {p.relative_to(host_skill): p.read_bytes() for p in host_skill.rglob("*") if p.is_file()}
    assert repo_files == host_files


@pytest.mark.parametrize("preset", ["orchestrator", "fullstack", "frontend", "mobile-sdk"])
def test_user_does_not_get_verify_agentphilosophy_sync_from_default_presets(tmp_path: Path, preset: str) -> None:
    """user Given 新项目默认 preset，When 初始化，Then 不会自动装上只服务于中央源 CLI 验证的技能。"""
    target = tmp_path / preset
    assert main(["--source", str(SOURCE), "init", str(target), "--preset", preset]) == 0
    config = yaml.safe_load((target / ".agentphilosophy.yaml").read_text(encoding="utf-8"))
    assert MODULE_NAME not in config["modules"]
    assert main(["--source", str(SOURCE), "push", str(target), "--apply"]) == 0
    assert not (target / "skills" / SKILL_NAME).exists()
    assert not (target / ".agents/skills" / SKILL_NAME).exists()


def test_user_keeps_central_source_verify_skill_on_the_orchestrator_checkout() -> None:
    """user Given AgentPhilosophy 中央源，When 查看本仓配置与模块，Then 已选择验证同步 CLI 的技能。"""
    module = read_yaml(SOURCE / "modules" / MODULE_NAME / "module.yaml")
    assert module["name"] == MODULE_NAME
    assert module["version"] == "1.0.0"
    assert module["provides"] == [f"skill:{SKILL_NAME}"]
    catalog = read_yaml(SOURCE / "catalog.yaml")
    assert MODULE_NAME in {item["name"] for item in catalog["modules"]}
    root_config = read_yaml(SOURCE / ".agentphilosophy.yaml")
    assert MODULE_NAME in root_config["modules"]
    published = read_yaml(
        SOURCE / "packages" / "agentphilosophy" / MODULE_NAME / "1.0.0" / "package.yaml"
    )
    assert published["id"] == f"agentphilosophy/{MODULE_NAME}"
    assert published["version"] == "1.0.0"
    index = read_yaml(SOURCE / "registry-index.yaml")
    assert any(
        item["id"] == f"agentphilosophy/{MODULE_NAME}" and item["version"] == "1.0.0"
        for item in index["packages"]
    )
