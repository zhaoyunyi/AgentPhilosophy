"""把既有 modules/presets 构建为版本化中央包注册源。"""

from __future__ import annotations

import io
import os
import shutil
import tarfile
import tempfile
from pathlib import Path
from typing import Any

from .errors import Report, SyncError
from .fileio import write_bytes_atomic
from .package_resolver import PACKAGE_SCHEMA_VERSION, directory_tree_hash
from .project import DEFAULT_PATHS, DEFAULT_SKILL_TARGETS, build_render_context, load_preset
from .rendering import render_outputs, render_template
from .source import Module, load_modules, resolve_module_source
from .yamlio import read_yaml, write_yaml

CENTRAL_NAMESPACE = "agentphilosophy"


def _floor_range(version: str) -> str:
    major = version.partition(".")[0]
    if major == "0":
        return f"^{version}"
    return f"^{major}.0.0"


def _catalog_version(source_root: Path) -> str:
    data = read_yaml(source_root / "catalog.yaml")
    value = str(data.get("content_version") or "0.0.0")
    if value == "0.0.0":
        raise SyncError("catalog.yaml missing content_version")
    return value


def _normalize_target(target: str) -> tuple[str, str] | None:
    target = target.replace("\\", "/")
    for prefix in (".agents/skills/", "skills/"):
        if target.startswith(prefix):
            return target[len(prefix) :], "skill"
    if target.startswith(".agents/skills"):
        return target.removeprefix(".agents/skills/") or target.removeprefix(".agents/skills"), "skill"
    if target.startswith("spec/"):
        return f"references/spec/{target.removeprefix('spec/')}", "reference"
    if target.startswith("aphilosophy/"):
        return f"references/aphilosophy/{target.removeprefix('aphilosophy/')}", "reference"
    if target in {"AGENTS.md", "CLAUDE.md"} or target.startswith("release-notes/"):
        return None
    return target, "reference"


def _package_config(module: Module, modules: dict[str, Module]) -> dict[str, Any]:
    dependencies = []
    for required in module.data.get("requires") or []:
        required_module = modules.get(str(required))
        dependencies.append(
            {
                "id": f"{CENTRAL_NAMESPACE}/{required}",
                "range": _floor_range(required_module.version) if required_module else "*",
            }
        )
    return {
        "id": f"{CENTRAL_NAMESPACE}/{module.name}",
        "version": module.version,
        "schemaVersion": PACKAGE_SCHEMA_VERSION,
        "kind": "package",
        "visibility": "public",
        "dependencies": dependencies,
        "exports": [],
    }


def _render_config(module: Module) -> dict[str, Any]:
    return {
        "project_name": "AgentPhilosophy central package",
        "project_type": "orchestrator",
        "description": str(module.data.get("description") or ""),
        "paths": {**DEFAULT_PATHS, "spec_dir": "spec", "philosophy_dir": "aphilosophy"},
        "skill_targets": {**DEFAULT_SKILL_TARGETS},
        "modules": [module.name],
        "vars": module.data.get("default_vars") or {},
    }


def _build_module_package(source_root: Path, module: Module, modules: dict[str, Module], destination: Path) -> None:
    package_data = _package_config(module, modules)
    destination.mkdir(parents=True, exist_ok=True)
    config = _render_config(module)
    rendered = render_outputs(source_root, destination, config, [module])
    exports: dict[str, dict[str, Any]] = {}
    for output in rendered:
        normalized = _normalize_target(output.rel_path)
        if normalized is None:
            continue
        target, kind = normalized
        previous = exports.get(target)
        if previous:
            previous_source = destination / str(previous["source"])
            if previous_source.read_bytes() != output.content:
                raise SyncError(f"central package export collision: {module.name}:{target}")
            continue
        asset = Path("generated") / target
        asset_path = destination / asset
        asset_path.parent.mkdir(parents=True, exist_ok=True)
        write_bytes_atomic(asset_path, output.content)
        if output.executable:
            os.chmod(asset_path, 0o755)
        exports[target] = {"source": asset.as_posix(), "target": target, "kind": kind}

    context = build_render_context(config, [module])
    for output in module.outputs:
        if str(output.get("type") or "") != "fragment":
            continue
        template = resolve_module_source(module, str(output.get("template") or ""))
        content = render_template(template, context).encode("utf-8")
        target = f"rules/{module.name}/{output.get('id')}.md"
        asset = Path("generated") / target
        asset_path = destination / asset
        asset_path.parent.mkdir(parents=True, exist_ok=True)
        write_bytes_atomic(asset_path, content)
        exports[target] = {"source": asset.as_posix(), "target": target, "kind": "rule"}

    package_data["exports"] = [exports[key] for key in sorted(exports)]
    write_yaml(destination / "package.yaml", package_data)


def _build_preset_package(source_root: Path, preset_name: str, modules: dict[str, Module], destination: Path) -> None:
    preset = load_preset(source_root, preset_name)
    dependencies = []
    for module_name in preset.get("modules") or []:
        module = modules.get(str(module_name))
        if module is None:
            raise SyncError(f"preset {preset_name} references missing module: {module_name}")
        dependencies.append({"id": f"{CENTRAL_NAMESPACE}/{module.name}", "range": _floor_range(module.version)})
    package_data = {
        "id": f"{CENTRAL_NAMESPACE}/preset/{preset_name}",
        "version": _catalog_version(source_root),
        "schemaVersion": PACKAGE_SCHEMA_VERSION,
        "kind": "meta",
        "visibility": "public",
        "dependencies": dependencies,
        "exports": [],
    }
    destination.mkdir(parents=True, exist_ok=True)
    write_yaml(destination / "package.yaml", package_data)


def _package_destination(output_root: Path, package_id: str, version: str) -> Path:
    return output_root / "packages" / package_id / version


def build_registry(source_root: Path, output_root: Path) -> Report:
    report = Report()
    try:
        source_root = source_root.expanduser().resolve()
        output_root = output_root.expanduser().resolve()
        modules = load_modules(source_root)
        for module in modules.values():
            destination = _package_destination(output_root, f"{CENTRAL_NAMESPACE}/{module.name}", module.version)
            if destination.exists():
                existing = directory_tree_hash(destination)
                with tempfile.TemporaryDirectory(prefix="agentphilosophy-package-") as temporary:
                    candidate = Path(temporary) / "package"
                    _build_module_package(source_root, module, modules, candidate)
                    if directory_tree_hash(candidate) != existing:
                        raise SyncError(f"已发布包不可覆写: {CENTRAL_NAMESPACE}/{module.name}@{module.version}")
                report.info(f"unchanged: {CENTRAL_NAMESPACE}/{module.name}@{module.version}")
            else:
                destination.parent.mkdir(parents=True, exist_ok=True)
                _build_module_package(source_root, module, modules, destination)
                report.info(f"built: {CENTRAL_NAMESPACE}/{module.name}@{module.version}")

        for preset_path in sorted((source_root / "presets").glob("*.yaml")):
            preset_name = preset_path.stem
            version = _catalog_version(source_root)
            destination = _package_destination(output_root, f"{CENTRAL_NAMESPACE}/preset/{preset_name}", version)
            if destination.exists():
                existing = directory_tree_hash(destination)
                with tempfile.TemporaryDirectory(prefix="agentphilosophy-preset-") as temporary:
                    candidate = Path(temporary) / "package"
                    _build_preset_package(source_root, preset_name, modules, candidate)
                    if directory_tree_hash(candidate) != existing:
                        raise SyncError(f"已发布包不可覆写: {CENTRAL_NAMESPACE}/preset/{preset_name}@{version}")
            else:
                destination.parent.mkdir(parents=True, exist_ok=True)
                _build_preset_package(source_root, preset_name, modules, destination)
                report.info(f"built: {CENTRAL_NAMESPACE}/preset/{preset_name}@{version}")
        write_yaml(
            output_root / "registry-index.yaml",
            {"schemaVersion": 1, "packages": _package_entries(output_root), "proof": None},
        )
    except (OSError, SyncError) as exc:
        report.error(str(exc))
    return report


def _package_entries(registry_root: Path) -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []
    packages_root = registry_root / "packages"
    for manifest_path in sorted(packages_root.rglob("package.yaml")):
        data = read_yaml(manifest_path)
        package_root = manifest_path.parent
        package_id = str(data.get("id") or "")
        version = str(data.get("version") or "")
        entries.append(
            {
                "id": package_id,
                "version": version,
                "kind": str(data.get("kind") or "package"),
                "treeDigest": directory_tree_hash(package_root),
                "artifact": f"artifacts/{package_id}/{version}.tar.gz",
                "visibility": str(data.get("visibility") or "public"),
            }
        )
    return entries


def publish_registry(source_root: Path, output_root: Path) -> Report:
    report = Report()
    try:
        with tempfile.TemporaryDirectory(prefix="agentphilosophy-registry-") as temporary:
            candidate_root = Path(temporary) / "registry"
            build_report = build_registry(source_root, candidate_root)
            report.extend(build_report)
            if not build_report.ok:
                return report
            output_root = output_root.expanduser().resolve()
            for candidate in sorted((candidate_root / "packages").rglob("package.yaml")):
                relative = candidate.parent.relative_to(candidate_root)
                destination = output_root / relative
                if destination.exists():
                    if directory_tree_hash(destination) != directory_tree_hash(candidate.parent):
                        raise SyncError(f"已发布包不可覆写: {relative}")
                    continue
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copytree(candidate.parent, destination)

            artifacts_root = output_root / "artifacts"
            entries = _package_entries(output_root)
            for entry in entries:
                package_root = output_root / "packages" / entry["id"] / entry["version"]
                artifact = artifacts_root / entry["id"] / f"{entry['version']}.tar.gz"
                if artifact.exists():
                    continue
                artifact.parent.mkdir(parents=True, exist_ok=True)
                data = io.BytesIO()
                with tarfile.open(fileobj=data, mode="w:gz") as archive:
                    archive.add(package_root, arcname=f"{entry['id']}/{entry['version']}")
                write_bytes_atomic(artifact, data.getvalue())
            write_yaml(output_root / "registry-index.yaml", {"schemaVersion": 1, "packages": entries, "proof": None})
            report.info(f"published registry: {output_root}")
    except (OSError, SyncError, tarfile.TarError) as exc:
        report.error(str(exc))
    return report


def promote_local_package(
    project: Path,
    local_id: str,
    package_id: str,
    version: str,
    output_root: Path,
) -> Report:
    """显式把一个 local 包发布为中央包；不建立新旧 ID 的别名。"""

    report = Report()
    try:
        if local_id.startswith("local/") is False:
            raise SyncError(f"local package id required: {local_id}")
        if package_id.startswith("local/") or "/" not in package_id:
            raise SyncError(f"central package id required: {package_id}")
        config = read_yaml(project / ".agentphilosophy.yaml")
        entries = config.get("local") or []
        entry = next((item for item in entries if isinstance(item, dict) and item.get("id") == local_id), None)
        if entry is None:
            raise SyncError(f"local package not found in project manifest: {local_id}")
        source = (project / str(entry.get("path") or "")).resolve()
        if not source.is_dir() or source.is_symlink():
            raise SyncError(f"local package source is not a regular directory: {source}")
        destination = _package_destination(output_root.expanduser().resolve(), package_id, version)
        with tempfile.TemporaryDirectory(prefix="agentphilosophy-promote-") as temporary:
            candidate = Path(temporary) / "package"
            candidate.mkdir(parents=True)
            exports = []
            for path in sorted(source.rglob("*"), key=lambda item: item.relative_to(source).as_posix()):
                if not path.is_file() or path.is_symlink():
                    continue
                relative = path.relative_to(source).as_posix()
                target = Path("generated") / relative
                destination_file = candidate / target
                destination_file.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, destination_file)
                if path.stat().st_mode & 0o111:
                    os.chmod(destination_file, 0o755)
                exports.append({"source": target.as_posix(), "target": relative, "kind": "skill"})
            write_yaml(
                candidate / "package.yaml",
                {
                    "id": package_id,
                    "version": version,
                    "schemaVersion": PACKAGE_SCHEMA_VERSION,
                    "kind": "package",
                    "visibility": "public",
                    "dependencies": [],
                    "exports": exports,
                },
            )
            if destination.exists():
                if directory_tree_hash(destination) != directory_tree_hash(candidate):
                    raise SyncError(f"已发布包不可覆写: {package_id}@{version}")
            else:
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copytree(candidate, destination)
        write_yaml(
            output_root / "registry-index.yaml",
            {"schemaVersion": 1, "packages": _package_entries(output_root), "proof": None},
        )
        report.info(f"promoted {local_id} -> {package_id}@{version}")
    except (OSError, SyncError) as exc:
        report.error(str(exc))
    return report
