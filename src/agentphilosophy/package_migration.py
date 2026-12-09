"""把旧 modules 项目接入包依赖清单，保留原有真值供人工复核。"""

from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Any

from .errors import Report, SyncError
from .package_resolver import PackageRegistry, _project_is_clean, _project_revision
from .project import load_preset, load_project_config
from .state import load_state, state_file_map
from .yamlio import write_yaml


def _slug(value: str) -> str:
    result = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return result or "project"


def _managed_paths(project: Path, source_root: Path) -> set[str]:
    try:
        return set(state_file_map(load_state(project, source_root)))
    except SyncError:
        return set()


def _copy_local_skills(
    project: Path,
    source_root: Path,
    project_slug: str,
    report: Report,
    *,
    write_local: bool,
    reserved_names: set[str],
) -> list[dict[str, str]]:
    managed = _managed_paths(project, source_root)
    source_dir = project / "skills"
    if not source_dir.is_dir():
        return []
    local: list[dict[str, str]] = []
    destination_root = project / ".agent-src" / "skills"
    for skill_dir in sorted(path for path in source_dir.iterdir() if path.is_dir() and not path.is_symlink()):
        if skill_dir.name in reserved_names:
            report.warn(f"local skill matches a central export; keep central package only: {skill_dir.name}")
            continue
        files = [path for path in skill_dir.rglob("*") if path.is_file() and not path.is_symlink()]
        if not files:
            continue
        if files and all(path.relative_to(project).as_posix() in managed for path in files):
            continue
        destination = destination_root / skill_dir.name
        if destination.exists():
            report.warn(f"local skill destination already exists: {destination.relative_to(project)}")
            local.append(
                {"id": f"local/{project_slug}/{skill_dir.name}", "path": destination.relative_to(project).as_posix()}
            )
            continue
        if write_local:
            shutil.copytree(skill_dir, destination)
        local.append(
            {"id": f"local/{project_slug}/{skill_dir.name}", "path": destination.relative_to(project).as_posix()}
        )
        report.info(f"{'copied' if write_local else 'planned'} local skill candidate: {skill_dir.name}")
    return local


def migrate_packages(
    source_root: Path,
    project: Path,
    registry_root: Path,
    *,
    mode: str = "reference",
    write_config: bool = False,
    dry_run: bool = False,
) -> Report:
    report = Report()
    try:
        if write_config and ((project / ".git").exists() or (project / ".jj").exists()):
            revision = _project_revision(project)
            if revision == "none" or not _project_is_clean(project):
                raise SyncError("写入迁移配置前必须使用干净且不可变的项目 revision")
        if mode not in {"reference", "vendor"}:
            raise SyncError(f"unsupported migration mode: {mode}")
        config = load_project_config(project)
        if "packages" in config:
            raise SyncError("project already contains packages; use resolve to manage it")
        registry = PackageRegistry(registry_root)
        reserved_names = {
            export.target.split("/", 1)[0]
            for versions in registry._packages.values()
            for manifest in versions.values()
            for export in manifest.exports
            if export.kind == "skill" and export.target
        }
        preset = str(config.get("preset") or "")
        dependency: dict[str, Any]
        preset_modules = load_preset(source_root, preset).get("modules") if preset else None
        use_preset = bool(preset and list(config.get("modules") or []) == list(preset_modules or []))
        if use_preset:
            package_id = f"agentphilosophy/preset/{preset}"
            manifest = registry.select(package_id, "*")
            dependency = {"id": package_id, "range": f"^{manifest.version_text}"}
        else:
            dependencies = []
            for module_name in config.get("modules") or []:
                package_id = f"agentphilosophy/{module_name}"
                manifest = registry.select(package_id, "*")
                dependencies.append({"id": package_id, "range": f"^{manifest.version_text}"})
            report.warn("project module selection differs from preset; generated dependency list will be used")

        project_slug = _slug(str(config.get("project_name") or project.name))
        local = _copy_local_skills(
            project,
            source_root,
            project_slug,
            report,
            write_local=write_config and not dry_run,
            reserved_names=reserved_names,
        )
        guides_enabled = not ((project / "AGENTS.md").exists() or (project / "CLAUDE.md").exists())
        if not guides_enabled:
            report.warn("existing AGENTS.md/CLAUDE.md preserved; generated root guide remains disabled")
        package_config: dict[str, Any] = {
            "schemaVersion": 1,
            "packages": {
                "defaultMode": mode,
            "dependencies": [dependency] if use_preset else dependencies,
            },
            "local": local,
            "generateGuides": guides_enabled,
        }
        proposal = project / ".agents/migration/proposed.packages.agentphilosophy.yaml"
        if dry_run:
            report.info("dry-run: migration proposal and project files unchanged")
        else:
            write_yaml(proposal, {**config, **package_config})
            report.info(f"wrote package migration proposal: {proposal}")
        if write_config and not dry_run:
            updated = {**config, **package_config}
            updated["modules"] = []
            write_yaml(project / ".agentphilosophy.yaml", updated)
            ignore_path = project / ".gitignore"
            ignore_lines = []
            if ignore_path.exists():
                ignore_lines = ignore_path.read_text(encoding="utf-8").splitlines()
            for entry in (
                ".agents/package-cache/",
                ".agents/package-index.yaml",
                ".agents/package-transactions/",
                ".agents/skills/",
                ".agents/references/",
                ".agents/rules/",
            ):
                if entry not in ignore_lines:
                    ignore_lines.append(entry)
            write_yaml_marker = "\n".join(ignore_lines).rstrip() + "\n"
            ignore_path.write_text(write_yaml_marker, encoding="utf-8")
            report.info(f"enabled package resolver in: {project / '.agentphilosophy.yaml'}")
        else:
            report.info("dry migration: existing project config unchanged")
    except (OSError, SyncError) as exc:
        report.error(str(exc))
    return report


def migrate_package_projects(
    source_root: Path,
    projects: list[Path],
    registry_root: Path,
    *,
    mode: str = "reference",
    write_config: bool = False,
    dry_run: bool = False,
) -> Report:
    report = Report()
    for project in projects:
        child = migrate_packages(
            source_root,
            project,
            registry_root,
            mode=mode,
            write_config=write_config,
            dry_run=dry_run,
        )
        for message in child.errors:
            if "already contains packages" in message:
                report.info(f"{project}: package resolver already enabled")
            else:
                report.error(f"{project}: {message}")
        for message in child.warnings:
            report.warn(f"{project}: {message}")
        for message in child.infos:
            report.info(f"{project}: {message}")
    return report

