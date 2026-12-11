from __future__ import annotations

from pathlib import Path

from agentphilosophy.rendering import render_outputs
from agentphilosophy.source import load_modules
from agentphilosophy.yamlio import read_yaml

ROOT = Path(__file__).resolve().parents[1]
MODULE_NAME = "skill-pstack"
MODULE_ROOT = ROOT / "modules" / MODULE_NAME
FILES_ROOT = MODULE_ROOT / "files"
SKILLS_ROOT = FILES_ROOT / "skills"
UPSTREAM_REVISION = "43fc4fd50d73f4f32cca95cf8563a4c7b24b80c9"
ENTRY_SKILL = "poteto-mode"


def _skill_dirs() -> list[Path]:
    return sorted(path.parent for path in SKILLS_ROOT.glob("*/SKILL.md"))


def test_pstack_skills_pass_skill_contract_validation(validate_skill_contract) -> None:
    """user Given 中央源分发 pstack，When 检查每个技能合同，Then 名称、描述和显式调用策略都有效。"""
    dirs = _skill_dirs()
    assert len(dirs) == 59
    for skill_dir in dirs:
        validate_skill_contract(skill_dir, skill_dir.name)
        text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
        assert "TODO" not in text
        openai = read_yaml(skill_dir / "agents" / "openai.yaml")
        assert openai["policy"]["allow_implicit_invocation"] is False

    entry = (SKILLS_ROOT / ENTRY_SKILL / "SKILL.md").read_text(encoding="utf-8")
    assert "$poteto-mode" in entry
    assert "docs/harness/codex.md" in entry
    assert (FILES_ROOT / "docs" / "harness" / "codex.md").is_file()
    assert (FILES_ROOT / "LICENSE").is_file()
    assert not list(FILES_ROOT.rglob("plugin.json"))
    assert not (FILES_ROOT / ".cursor-plugin").exists()
    assert not (SKILLS_ROOT / "statechart" / "scripts" / "test").exists()


def test_pstack_module_is_available_in_all_default_presets() -> None:
    module = read_yaml(MODULE_ROOT / "module.yaml")
    assert module["name"] == MODULE_NAME
    assert module["version"] == "1.0.0"
    assert module["upstream"]["repository"] == "https://github.com/cursor/plugins"
    assert module["upstream"]["revision"] == UPSTREAM_REVISION
    assert "pstack/LICENSE" in module["upstream"]["tracked_paths"]
    assert f"skill:{ENTRY_SKILL}" in module["provides"]
    assert len(module["provides"]) == 59
    assert len(module["outputs"]) == 2

    catalog = read_yaml(ROOT / "catalog.yaml")
    assert MODULE_NAME in {item["name"] for item in catalog["modules"]}

    root_config = read_yaml(ROOT / ".agentphilosophy.yaml")
    assert MODULE_NAME in root_config["modules"]
    for preset_name in ("orchestrator", "fullstack", "frontend", "mobile-sdk"):
        preset = read_yaml(ROOT / "presets" / f"{preset_name}.yaml")
        assert MODULE_NAME in preset["modules"]


def test_user_gets_pstack_skills_under_namespace_without_overwriting_matt(tmp_path: Path) -> None:
    """user Given 启用 skill-pstack，When 同步，Then 技能落在 pstack 命名空间。"""
    module = load_modules(ROOT)[MODULE_NAME]
    config = {"project_name": "Demo", "project_type": "fullstack", "modules": [MODULE_NAME]}
    outputs = render_outputs(ROOT, tmp_path, config, [module])
    rels = {item.rel_path for item in outputs}

    assert "skills/pstack/skills/poteto-mode/SKILL.md" in rels
    assert ".agents/skills/pstack/skills/poteto-mode/SKILL.md" in rels
    assert "skills/pstack/skills/tdd/SKILL.md" in rels
    assert "skills/pstack/skills/teach/SKILL.md" in rels
    assert "skills/tdd/SKILL.md" not in rels
    assert "skills/teach/SKILL.md" not in rels
    assert "skills/poteto-mode/SKILL.md" not in rels
    assert not any(path.endswith("plugin.json") for path in rels)
    assert not any("statechart/scripts/test/" in path for path in rels)
    assert "skills/pstack/docs/harness/codex.md" in rels
    assert "skills/pstack/LICENSE" in rels
