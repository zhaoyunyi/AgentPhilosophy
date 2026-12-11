#!/usr/bin/env python3
"""从 cursor/plugins 的 pstack 目录刷新 AgentPhilosophy 托管快照。"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SRC = Path.home() / ".grok/installed-plugins/plugins-git-pstack-87940968/pstack"
LOCKED_REVISION = "43fc4fd50d73f4f32cca95cf8563a4c7b24b80c9"
MODULE_ROOT = ROOT / "modules" / "skill-pstack"
MODULE_FILES = MODULE_ROOT / "files"
CODEX_OVERLAY = MODULE_ROOT / "overlays" / "codex.md"
CODEX_POINTER = (
    "\nAgentPhilosophy hosts: read `../../docs/harness/codex.md` once per session, "
    "then follow this skill.\n"
)


def should_skip(relative: str) -> bool:
    if relative == "plugin.json" or relative.endswith("/plugin.json"):
        return True
    if any(part.startswith(".") for part in Path(relative).parts):
        return True
    prefixes = (
        "automations/",
        "assets/",
        "docs/guide/images/",
        "skills/statechart/scripts/test/",
    )
    return any(relative.startswith(prefix) for prefix in prefixes)


def git_revision(path: Path) -> str:
    result = subprocess.run(
        ["git", "-C", str(path), "rev-parse", "HEAD"],
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "git rev-parse failed")
    return result.stdout.strip()


def copy_tree(source: Path, destination: Path) -> list[Path]:
    if destination.exists():
        shutil.rmtree(destination)
    copied: list[Path] = []
    for path in source.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(source).as_posix()
        if should_skip(relative):
            continue
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        copied.append(target)
    return copied


def write_openai_yaml(skill_dir: Path) -> None:
    text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    metadata = yaml.safe_load(text.split("---", 2)[1])
    description = str(metadata.get("description", "")).strip()
    short = description.split(". ", 1)[0].rstrip(".")
    if len(short) > 180:
        short = short[:177].rstrip() + "..."
    payload = {
        "interface": {
            "display_name": skill_dir.name,
            "short_description": short,
        },
        "policy": {"allow_implicit_invocation": False},
    }
    if skill_dir.name == "poteto-mode":
        payload["interface"]["default_prompt"] = "使用 $poteto-mode 按该风格完成当前任务。"
    agents = skill_dir / "agents"
    agents.mkdir(parents=True, exist_ok=True)
    (agents / "openai.yaml").write_text(
        yaml.safe_dump(payload, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )


def patch_poteto_mode(skill_dir: Path) -> None:
    path = skill_dir / "SKILL.md"
    text = path.read_text(encoding="utf-8")
    text = text.replace(
        "Use for poteto, /poteto-mode, or requests to work in this style.",
        "Use for poteto, /poteto-mode, $poteto-mode, or requests to work in this style.",
    )
    if "docs/harness/codex.md" not in text:
        prefix, frontmatter, body = text.split("---", 2)
        text = f"{prefix}---{frontmatter}---{CODEX_POINTER}{body.lstrip('\n')}\n"
        if not text.endswith("\n"):
            text += "\n"
    path.write_text(text, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SRC)
    parser.add_argument("--revision", default=LOCKED_REVISION)
    parser.add_argument("--destination", type=Path, default=MODULE_FILES)
    args = parser.parse_args()
    source = args.source.resolve()
    if not (source / "skills" / "poteto-mode" / "SKILL.md").is_file():
        parser.error(f"pstack skills not found under {source}")
    revision = git_revision(source.parent if (source.parent / ".git").exists() else source)
    if revision != args.revision:
        parser.error(f"source revision {revision} does not match locked {args.revision}")
    copied = copy_tree(source, args.destination)
    harness_dir = args.destination / "docs" / "harness"
    harness_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(CODEX_OVERLAY, harness_dir / "codex.md")
    skill_dirs = sorted(path.parent for path in (args.destination / "skills").glob("*/SKILL.md"))
    for skill_dir in skill_dirs:
        write_openai_yaml(skill_dir)
    patch_poteto_mode(args.destination / "skills" / "poteto-mode")
    print(f"copied {len(copied)} upstream files into {args.destination}")
    print(f"skills {len(skill_dirs)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
