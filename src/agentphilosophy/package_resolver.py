"""项目包依赖解析、物化和严格漂移检查。

该模块与旧的 module/push 流程并行工作。只有项目清单声明 ``packages`` 时，
才会进入这里的包解析流程；旧项目不会因为升级 CLI 而自动改变生效目录。
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import uuid
from collections.abc import Iterable
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .errors import Report, SyncError
from .fileio import write_bytes_atomic
from .hashing import sha256_file
from .paths import resolve_inside
from .yamlio import read_yaml, write_yaml

PACKAGE_SCHEMA_VERSION = 1
SUPPORTED_SCHEMA_VERSIONS = frozenset({PACKAGE_SCHEMA_VERSION})
RESOLVER_VERSION = "0.2.0"
PACKAGE_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9._-]*(?:/[a-z0-9][a-z0-9._-]*)+$")
SEMVER_PATTERN = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
LOCKFILE_NAME = ".agentphilosophy.lock"
INDEX_REL_PATH = ".agents/package-index.yaml"
PROJECTION_REL_PATH = ".agents/skills"
CACHE_REL_PATH = ".agents/package-cache"
VENDOR_REL_PATH = "vendor"
TRANSACTION_REL_PATH = ".agents/package-transactions"
LEGACY_CODEX_SKILLS_REL_PATH = ".codex/skills"
LEGACY_STATE_REL_PATH = ".agents/agentphilosophy-state.yaml"


@dataclass(frozen=True, order=True)
class Version:
    major: int
    minor: int
    patch: int

    @classmethod
    def parse(cls, value: str) -> Version:
        match = SEMVER_PATTERN.fullmatch(value.strip().lstrip("v"))
        if not match:
            raise SyncError(f"invalid package version: {value}")
        return cls(*(int(part) for part in match.groups()))

    def __str__(self) -> str:
        return f"{self.major}.{self.minor}.{self.patch}"


def _version_bound_for_caret(version: Version) -> Version:
    if version.major:
        return Version(version.major + 1, 0, 0)
    if version.minor:
        return Version(0, version.minor + 1, 0)
    return Version(0, 0, version.patch + 1)


def version_satisfies(version_text: str, expression: str) -> bool:
    """支持精确版本、``^``、``~``、比较运算和 ``||`` 组合。"""

    version = Version.parse(version_text)
    expression = (expression or "*").strip()
    if expression in {"", "*", "latest"}:
        return True
    for alternative in expression.split("||"):
        tokens = [token for token in re.split(r"[ ,]+", alternative.strip()) if token]
        if not tokens:
            continue
        if _version_satisfies_tokens(version, tokens):
            return True
    return False


def _version_satisfies_tokens(version: Version, tokens: list[str]) -> bool:
    for token in tokens:
        if token.startswith("^"):
            lower = Version.parse(token[1:])
            if not (version >= lower and version < _version_bound_for_caret(lower)):
                return False
            continue
        if token.startswith("~"):
            lower = Version.parse(token[1:])
            upper = Version(lower.major, lower.minor + 1, 0)
            if not (version >= lower and version < upper):
                return False
            continue
        operator = "="
        value = token
        for candidate in (">=", "<=", ">", "<", "="):
            if token.startswith(candidate):
                operator = candidate
                value = token[len(candidate) :]
                break
        target = Version.parse(value)
        if operator == "=" and version != target:
            return False
        if operator == ">=" and version < target:
            return False
        if operator == "<=" and version > target:
            return False
        if operator == ">" and version <= target:
            return False
        if operator == "<" and version >= target:
            return False
    return True


def _safe_relative(value: str, *, label: str) -> str:
    path = Path(value)
    if not value or path.is_absolute() or ".." in path.parts or path.as_posix() != value:
        raise SyncError(f"{label} must be a relative path without parent traversal: {value}")
    return value


def directory_tree_hash(root: Path, *, follow_symlinks: bool = False) -> str:
    """计算与归档格式无关的规范化目录树摘要。"""

    digest = hashlib.sha256()
    if not root.exists():
        return "sha256:" + digest.hexdigest()
    if root.is_symlink() or not root.is_dir():
        raise SyncError(f"package tree must be a directory: {root}")
    paths: list[Path] = []
    for path in root.rglob("*"):
        relative = path.relative_to(root)
        if any(part in {".DS_Store", "__pycache__", ".git", ".jj"} for part in relative.parts):
            continue
        if path.is_symlink() and (not follow_symlinks or not path.resolve(strict=False).is_file()):
            raise SyncError(f"package tree contains unsupported symlink: {relative}")
        if path.is_file():
            paths.append(path)
        elif not path.is_dir():
            raise SyncError(f"package tree contains unsupported entry: {relative}")
    for path in sorted(paths, key=lambda item: item.relative_to(root).as_posix()):
        relative = path.relative_to(root).as_posix().encode("utf-8")
        digest.update(relative)
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return "sha256:" + digest.hexdigest()


def _rmtree_path(path: Path) -> None:
    """安全删除含只读投影文件的目录或单文件。"""

    def _onexc(func: Any, target_path: str, _exc: BaseException) -> None:
        target = Path(target_path)
        with suppress(OSError):
            os.chmod(target.parent, 0o700)
        with suppress(OSError):
            os.chmod(target, 0o700 if target.is_dir() else 0o600)
        func(target_path)

    if path.is_symlink() or path.is_file():
        if not path.is_symlink():
            with suppress(OSError):
                os.chmod(path, 0o600)
        path.unlink(missing_ok=True)
        return
    if path.exists():
        shutil.rmtree(path, onexc=_onexc)


def _copy_tree(source: Path, destination: Path) -> None:
    if destination.exists():
        _rmtree_path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    for path in sorted(source.rglob("*"), key=lambda item: item.relative_to(source).as_posix()):
        relative = path.relative_to(source)
        if any(part in {".DS_Store", "__pycache__", ".git", ".jj"} for part in relative.parts):
            continue
        target = destination / relative
        if path.is_symlink():
            raise SyncError(f"package tree contains unsupported symlink: {relative}")
        if path.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        elif path.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
            if path.stat().st_mode & 0o111:
                os.chmod(target, 0o755)


@dataclass(frozen=True)
class Dependency:
    package_id: str
    version_range: str


@dataclass(frozen=True)
class Export:
    source: str
    target: str
    kind: str = "skill"


@dataclass(frozen=True)
class PackageManifest:
    package_id: str
    version: Version
    schema_version: int
    root: Path
    dependencies: tuple[Dependency, ...] = ()
    exports: tuple[Export, ...] = ()
    visibility: str = "public"
    projects: tuple[str, ...] = ()

    @property
    def version_text(self) -> str:
        return str(self.version)

    @property
    def digest(self) -> str:
        return directory_tree_hash(self.root)


def _read_package_manifest(root: Path) -> PackageManifest:
    manifest_path = root / "package.yaml"
    data = read_yaml(manifest_path)
    package_id = str(data.get("id") or "")
    if not PACKAGE_ID_PATTERN.fullmatch(package_id):
        raise SyncError(f"invalid package id in {manifest_path}: {package_id}")
    version = Version.parse(str(data.get("version") or ""))
    schema_version = int(data.get("schemaVersion", data.get("schema_version", 0)))
    if schema_version != PACKAGE_SCHEMA_VERSION:
        raise SyncError(f"unsupported package schemaVersion in {manifest_path}: {schema_version}")
    dependencies: list[Dependency] = []
    raw_dependencies = data.get("dependencies") or []
    if not isinstance(raw_dependencies, list):
        raise SyncError(f"package dependencies must be a list: {manifest_path}")
    for raw in raw_dependencies:
        if not isinstance(raw, dict):
            raise SyncError(f"package dependency must be a mapping: {manifest_path}")
        dependency_id = str(raw.get("id") or "")
        if not PACKAGE_ID_PATTERN.fullmatch(dependency_id):
            raise SyncError(f"invalid dependency id in {manifest_path}: {dependency_id}")
        dependencies.append(Dependency(dependency_id, str(raw.get("range") or "*")))

    exports: list[Export] = []
    raw_exports = data.get("exports") or []
    if not isinstance(raw_exports, list):
        raise SyncError(f"package exports must be a list: {manifest_path}")
    seen_targets: set[str] = set()
    for raw in raw_exports:
        if not isinstance(raw, dict):
            raise SyncError(f"package export must be a mapping: {manifest_path}")
        source = _safe_relative(str(raw.get("source") or ""), label=f"export source in {manifest_path}")
        target = _safe_relative(str(raw.get("target") or ""), label=f"export target in {manifest_path}")
        if target in seen_targets:
            raise SyncError(f"duplicate export target in {manifest_path}: {target}")
        seen_targets.add(target)
        exports.append(Export(source, target, str(raw.get("kind") or "skill")))
    visibility = str(data.get("visibility") or "public")
    if visibility not in {"public", "organization", "project"}:
        raise SyncError(f"unsupported package visibility in {manifest_path}: {visibility}")
    projects = data.get("projects") or []
    if not isinstance(projects, list) or any(not isinstance(item, str) for item in projects):
        raise SyncError(f"package projects must be a list of strings: {manifest_path}")
    return PackageManifest(
        package_id,
        version,
        schema_version,
        root,
        tuple(dependencies),
        tuple(exports),
        visibility,
        tuple(projects),
    )


class PackageRegistry:
    def __init__(self, root: Path):
        self.root = root.expanduser().resolve()
        package_root = self.root / "packages" if (self.root / "packages").is_dir() else self.root
        if not package_root.is_dir():
            raise SyncError(f"package registry not found: {self.root}")
        self._packages: dict[str, dict[str, PackageManifest]] = {}
        manifests = sorted(package_root.rglob("package.yaml"))
        if not manifests:
            raise SyncError(f"package registry contains no package.yaml: {package_root}")
        for manifest_path in manifests:
            if manifest_path.is_symlink():
                raise SyncError(f"package registry contains symlink: {manifest_path}")
            manifest = _read_package_manifest(manifest_path.parent)
            versions = self._packages.setdefault(manifest.package_id, {})
            if manifest.version_text in versions:
                raise SyncError(f"duplicate package version: {manifest.package_id}@{manifest.version_text}")
            versions[manifest.version_text] = manifest
        index_path = self.root / "registry-index.yaml"
        if index_path.is_file():
            self._validate_index(index_path)

    def _validate_index(self, index_path: Path) -> None:
        index = read_yaml(index_path)
        if int(index.get("schemaVersion", 0)) != 1:
            raise SyncError(f"unsupported registry index schemaVersion: {index_path}")
        indexed: dict[tuple[str, str], dict[str, Any]] = {}
        for raw in index.get("packages") or []:
            if not isinstance(raw, dict) or not raw.get("id") or not raw.get("version"):
                raise SyncError(f"invalid registry index entry: {index_path}")
            key = (str(raw["id"]), str(raw["version"]))
            if key in indexed:
                raise SyncError(f"duplicate registry index entry: {key[0]}@{key[1]}")
            indexed[key] = raw
        actual = {
            (manifest.package_id, manifest.version_text): manifest
            for versions in self._packages.values()
            for manifest in versions.values()
        }
        if set(indexed) != set(actual):
            raise SyncError("registry index does not match package artifacts")
        for key, raw in indexed.items():
            if str(raw.get("treeDigest")) != actual[key].digest:
                raise SyncError(f"registry index digest mismatch: {key[0]}@{key[1]}")

    def versions(self, package_id: str) -> list[PackageManifest]:
        return sorted(self._packages.get(package_id, {}).values(), key=lambda item: item.version)

    def select(self, package_id: str, version_range: str, *, preferred: str | None = None) -> PackageManifest:
        versions = self.versions(package_id)
        if not versions:
            raise SyncError(f"package not found: {package_id}")
        if preferred:
            for manifest in versions:
                if manifest.version_text == preferred:
                    if not version_satisfies(preferred, version_range):
                        raise SyncError(
                            f"locked package version is outside range: {package_id}@{preferred} {version_range}"
                        )
                    return manifest
            raise SyncError(f"locked package version not found: {package_id}@{preferred}")
        candidates = [item for item in versions if version_satisfies(item.version_text, version_range)]
        if not candidates:
            raise SyncError(f"no package version satisfies range: {package_id} {version_range}")
        return candidates[-1]


@dataclass
class ResolvedPackage:
    manifest: PackageManifest
    mode: str
    parent: str | None = None


@dataclass
class ResolvedProject:
    project: Path
    config: dict[str, Any]
    packages: dict[str, ResolvedPackage]
    local_exports: dict[str, tuple[Path, str]] = field(default_factory=dict)
    overlay_ops: list[dict[str, Any]] = field(default_factory=list)


def package_config(project: Path) -> dict[str, Any]:
    config_path = project / ".agentphilosophy.yaml"
    if not config_path.is_file():
        raise SyncError(f"project config not found: {config_path}")
    config = read_yaml(config_path)
    if "packages" not in config:
        raise SyncError("project package resolver is not enabled: missing packages")
    schema_version = int(config.get("schemaVersion", config.get("schema_version", 0)))
    if schema_version != PACKAGE_SCHEMA_VERSION:
        raise SyncError(f"unsupported project schemaVersion: {schema_version}")
    return config


def _package_settings(config: dict[str, Any]) -> tuple[str, list[dict[str, Any]], dict[str, str]]:
    packages = config.get("packages") or {}
    if not isinstance(packages, dict):
        raise SyncError("project packages must be a mapping")
    default_mode = str(packages.get("defaultMode", "reference"))
    if default_mode not in {"reference", "vendor"}:
        raise SyncError(f"unsupported default package mode: {default_mode}")
    dependencies = packages.get("dependencies") or []
    if not isinstance(dependencies, list):
        raise SyncError("project package dependencies must be a list")
    overrides = packages.get("overrides", packages.get("modes", {})) or {}
    if not isinstance(overrides, dict):
        raise SyncError("project package mode overrides must be a mapping")
    normalized: dict[str, str] = {}
    for package_id, mode in overrides.items():
        value = str(mode)
        if value not in {"reference", "vendor"}:
            raise SyncError(f"unsupported package mode override: {package_id}={value}")
        normalized[str(package_id)] = value
    return default_mode, dependencies, normalized


def _select_dependency(raw: Any) -> Dependency:
    if not isinstance(raw, dict):
        raise SyncError("project package dependency must be a mapping")
    package_id = str(raw.get("id") or "")
    if not PACKAGE_ID_PATTERN.fullmatch(package_id):
        raise SyncError(f"invalid project package id: {package_id}")
    return Dependency(package_id, str(raw.get("range") or "*"))


def _resolve_packages(
    project: Path,
    registry: PackageRegistry,
    *,
    update: bool,
    update_packages: set[str] | None = None,
) -> ResolvedProject:
    config = package_config(project)
    default_mode, raw_dependencies, mode_overrides = _package_settings(config)
    lock_path = project / LOCKFILE_NAME
    locked: dict[str, dict[str, Any]] = {}
    if lock_path.exists():
        lock = read_yaml(lock_path)
        lock_schema = int(lock.get("schemaVersion", lock.get("schema_version", 0)))
        if lock_schema != PACKAGE_SCHEMA_VERSION:
            raise SyncError(f"unsupported Lockfile schemaVersion: {lock_schema}")
        for raw in lock.get("packages") or []:
            if not isinstance(raw, dict) or not raw.get("id"):
                raise SyncError(f"invalid Lockfile package entry: {lock_path}")
            locked[str(raw["id"])] = raw

    resolved: dict[str, ResolvedPackage] = {}
    visiting: set[str] = set()

    def resolve_one(dependency: Dependency, *, inherited_mode: str | None = None, parent: str | None = None) -> None:
        if dependency.package_id in visiting:
            raise SyncError(f"package dependency cycle detected: {dependency.package_id}")
        requested_mode = mode_overrides.get(dependency.package_id, inherited_mode or default_mode)
        if dependency.package_id in resolved:
            existing = resolved[dependency.package_id]
            if not version_satisfies(existing.manifest.version_text, dependency.version_range):
                raise SyncError(
                    f"package version cannot converge: {dependency.package_id}@{existing.manifest.version_text} "
                    f"does not satisfy {dependency.version_range}"
                )
            if existing.mode != requested_mode and dependency.package_id in mode_overrides:
                raise SyncError(f"package mode conflict: {dependency.package_id}")
            return
        visiting.add(dependency.package_id)
        preferred = None
        locked_entry = locked.get(dependency.package_id)
        should_update = update and (not update_packages or dependency.package_id in update_packages)
        if locked_entry and not should_update:
            preferred = str(locked_entry.get("version") or "")
        manifest = registry.select(dependency.package_id, dependency.version_range, preferred=preferred)
        if locked_entry and not should_update and str(locked_entry.get("digest") or "") != manifest.digest:
            raise SyncError(f"central package digest changed: {dependency.package_id}@{manifest.version_text}")
        resolved[dependency.package_id] = ResolvedPackage(manifest, requested_mode, parent)
        for child in manifest.dependencies:
            resolve_one(child, inherited_mode=requested_mode, parent=dependency.package_id)
        visiting.remove(dependency.package_id)

    for raw in raw_dependencies:
        dependency = _select_dependency(raw)
        explicit_mode = raw.get("mode") if isinstance(raw, dict) else None
        if explicit_mode:
            mode_overrides.setdefault(dependency.package_id, str(explicit_mode))
        resolve_one(dependency)

    local_exports: dict[str, tuple[Path, str]] = {}
    local_entries = config.get("local") or []
    if not isinstance(local_entries, list):
        raise SyncError("project local packages must be a list")
    for raw in local_entries:
        if not isinstance(raw, dict):
            raise SyncError("project local package must be a mapping")
        local_id = str(raw.get("id") or "")
        if not local_id.startswith("local/") or not PACKAGE_ID_PATTERN.fullmatch(local_id.removeprefix("local/")):
            raise SyncError(f"invalid local package id: {local_id}")
        relative = _safe_relative(str(raw.get("path") or ""), label=f"local package path: {local_id}")
        root = resolve_inside(project, relative, label=f"local package path: {local_id}", reject_symlinks=True)
        if not root.is_dir():
            raise SyncError(f"local package directory not found: {root}")
        package_name = local_id.rsplit("/", 1)[-1]
        for path in sorted(root.rglob("*"), key=lambda item: item.relative_to(root).as_posix()):
            if path.is_dir():
                continue
            rel = path.relative_to(root).as_posix()
            if rel == "package.yaml":
                continue
            target = f"{package_name}/{rel}"
            if target in local_exports:
                raise SyncError(f"duplicate local export target: {target}")
            local_exports[target] = (path, local_id)

    overlay_ops: list[dict[str, Any]] = []
    extends = config.get("extends") or []
    if not isinstance(extends, list):
        raise SyncError("project extends must be a list")
    for raw in extends:
        if not isinstance(raw, dict):
            raise SyncError("project extends entry must be a mapping")
        base_id = str(raw.get("base") or "")
        if base_id not in resolved:
            raise SyncError(f"overlay base package is not resolved: {base_id}")
        base = resolved[base_id].manifest
        if not version_satisfies(base.version_text, str(raw.get("range") or "*")):
            raise SyncError(f"overlay base package is outside compatible range: {base_id}@{base.version_text}")
        overlay_path = resolve_inside(
            project,
            str(raw.get("path") or ""),
            label=f"overlay path: {base_id}",
            reject_symlinks=True,
        )
        operations = raw.get("operations") or []
        if not isinstance(operations, list):
            raise SyncError(f"overlay operations must be a list: {base_id}")
        for operation in operations:
            if not isinstance(operation, dict):
                raise SyncError(f"overlay operation must be a mapping: {base_id}")
            mode = str(operation.get("mode") or "")
            if mode not in {"append", "replace", "merge"}:
                raise SyncError(f"unsupported overlay mode: {mode}")
            target = _safe_relative(str(operation.get("target") or ""), label=f"overlay target: {base_id}")
            source = _safe_relative(str(operation.get("source") or ""), label=f"overlay source: {base_id}")
            source_path = resolve_inside(overlay_path, source, label=f"overlay source: {base_id}", reject_symlinks=True)
            if not source_path.is_file():
                raise SyncError(f"overlay source missing: {source_path}")
            if not any(export.target == target for export in base.exports):
                raise SyncError(f"overlay target missing: {base_id}:{target}")
            overlay_ops.append({"base": base_id, "mode": mode, "target": target, "source": source_path})

    targets: dict[str, str] = {}
    for item in resolved.values():
        for export in item.manifest.exports:
            previous = targets.get(export.target)
            if previous and previous != item.manifest.package_id:
                raise SyncError(f"export target conflict: {export.target} ({previous}, {item.manifest.package_id})")
            targets[export.target] = item.manifest.package_id
    for target in local_exports:
        if target in targets:
            raise SyncError(f"export target conflict: {target} ({targets[target]}, local)")
        targets[target] = "local"
    return ResolvedProject(project, config, resolved, local_exports, overlay_ops)


def _lock_data(resolved: ResolvedProject) -> dict[str, Any]:
    entries = []
    for package_id in sorted(resolved.packages):
        item = resolved.packages[package_id]
        entries.append(
            {
                "id": item.manifest.package_id,
                "version": item.manifest.version_text,
                "mode": item.mode,
                "digest": item.manifest.digest,
                "dependencies": [dependency.package_id for dependency in item.manifest.dependencies],
            }
        )
    return {"schemaVersion": PACKAGE_SCHEMA_VERSION, "packages": entries, "proof": None}


def _project_revision(project: Path) -> str:
    for command, prefix in (
        (["jj", "log", "-r", "@", "--no-graph", "-T", "commit_id"], "jj:"),
        (["git", "rev-parse", "HEAD"], "git:"),
    ):
        try:
            result = subprocess.run(command, cwd=project, check=False, capture_output=True, text=True, timeout=3)
        except (FileNotFoundError, subprocess.TimeoutExpired):
            continue
        if result.returncode == 0 and result.stdout.strip():
            if command[0] == "jj":
                empty = subprocess.run(
                    ["jj", "log", "-r", "@", "--no-graph", "-T", "empty"],
                    cwd=project,
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=3,
                )
                if empty.returncode == 0 and empty.stdout.strip() == "true":
                    parent = subprocess.run(
                        ["jj", "log", "-r", "@-", "--no-graph", "-T", "commit_id"],
                        cwd=project,
                        check=False,
                        capture_output=True,
                        text=True,
                        timeout=3,
                    )
                    if parent.returncode == 0 and parent.stdout.strip():
                        return prefix + parent.stdout.strip()
            return prefix + result.stdout.strip()
    return "none"


def _project_is_clean(project: Path) -> bool:
    for command in (
        ["jj", "status"],
        ["git", "status", "--porcelain", "--untracked-files=no"],
    ):
        try:
            result = subprocess.run(command, cwd=project, check=False, capture_output=True, text=True, timeout=3)
        except (FileNotFoundError, subprocess.TimeoutExpired):
            continue
        if result.returncode == 0:
            if command[0] == "jj":
                return "The working copy has no changes." in result.stdout
            return not result.stdout.strip()
    return False


def _local_fingerprint(resolved: ResolvedProject) -> dict[str, str]:
    values: dict[str, str] = {}
    for target, (path, local_id) in sorted(resolved.local_exports.items()):
        values[f"local:{local_id}:{target}"] = sha256_file(path)
    for operation in resolved.overlay_ops:
        values[f"overlay:{operation['base']}:{operation['target']}"] = sha256_file(operation["source"])
    return values


def _prepare_sources(resolved: ResolvedProject, registry: PackageRegistry, stage: Path) -> dict[str, Path]:
    sources: dict[str, Path] = {}
    cache = stage / "cache"
    vendor = stage / "vendor"
    cache.mkdir(parents=True, exist_ok=True)
    vendor.mkdir(parents=True, exist_ok=True)
    for package_id, item in resolved.packages.items():
        source_root = stage / "registry" / package_id / item.manifest.version_text
        _copy_tree(item.manifest.root, source_root)
        if item.mode == "vendor":
            destination = vendor / package_id / item.manifest.version_text
            _copy_tree(source_root, destination)
            sources[package_id] = destination
        else:
            destination = cache / package_id / item.manifest.version_text / item.manifest.digest.removeprefix("sha256:")
            _copy_tree(source_root, destination)
            sources[package_id] = destination
    return sources


def _render_projection(
    resolved: ResolvedProject,
    sources: dict[str, Path],
    stage: Path,
    *,
    read_only: bool = True,
) -> tuple[Path, dict[str, str]]:
    projection = stage / "skills"
    projection.mkdir(parents=True, exist_ok=True)
    (stage / "references").mkdir(parents=True, exist_ok=True)
    (stage / "rules").mkdir(parents=True, exist_ok=True)
    file_hashes: dict[str, str] = {}
    output_bytes: dict[str, bytes] = {}
    output_executable: dict[str, bool] = {}

    def output_key(target: str, kind: str = "skill") -> tuple[str, str]:
        root = {"reference": "references", "rule": "rules"}.get(kind, "skills")
        prefix = root + "/"
        relative = target.removeprefix(prefix) if target.startswith(prefix) else target
        return root, relative

    for package_id, item in resolved.packages.items():
        root = sources[package_id]
        for export in item.manifest.exports:
            source = root / export.source
            if not source.is_file():
                raise SyncError(f"package export source missing: {package_id}:{export.source}")
            root_name, relative = output_key(export.target, export.kind)
            key = f"{root_name}/{relative}"
            if key in output_bytes:
                raise SyncError(f"export target conflict: {key}")
            output_bytes[key] = source.read_bytes()
            output_executable[key] = bool(source.stat().st_mode & 0o111)
    for target, (source, _) in resolved.local_exports.items():
        key = f"skills/{target}"
        if key in output_bytes:
            raise SyncError(f"export target conflict: {key}")
        output_bytes[key] = source.read_bytes()
        output_executable[key] = bool(source.stat().st_mode & 0o111)

    for operation in resolved.overlay_ops:
        target = operation["target"]
        source_bytes = operation["source"].read_bytes()
        key = f"skills/{target}"
        if target.startswith(("references/", "rules/")):
            key = target
        if key not in output_bytes:
            raise SyncError(f"overlay target missing during projection: {target}")
        if operation["mode"] == "append":
            separator = b"" if output_bytes[key].endswith(b"\n") else b"\n"
            output_bytes[key] += separator + source_bytes
        elif operation["mode"] == "replace":
            output_bytes[key] = source_bytes
        else:
            try:
                base_value = yaml.safe_load(output_bytes[key].decode("utf-8"))
                overlay_value = yaml.safe_load(source_bytes.decode("utf-8"))
            except (UnicodeDecodeError, yaml.YAMLError) as exc:
                raise SyncError(f"structured merge requires YAML/JSON objects: {target}") from exc
            if not isinstance(base_value, dict) or not isinstance(overlay_value, dict):
                raise SyncError(f"structured merge requires YAML/JSON objects: {target}")
            base_value.update(overlay_value)
            output_bytes[key] = yaml.safe_dump(base_value, allow_unicode=True, sort_keys=False).encode("utf-8")

    for key, content in sorted(output_bytes.items()):
        root_name, target = key.split("/", 1)
        destination = stage / root_name / target
        destination.parent.mkdir(parents=True, exist_ok=True)
        write_bytes_atomic(destination, content)
        if read_only:
            os.chmod(destination, 0o555 if output_executable.get(key) else 0o444)
        elif output_executable.get(key):
            os.chmod(destination, 0o755)
        file_hashes[key] = "sha256:" + hashlib.sha256(content).hexdigest()
    return projection, file_hashes


def _guides(config: dict[str, Any]) -> bool:
    return bool(config.get("generateGuides", config.get("packageRootGuides", False)))


def _guide_content(project: Path) -> str:
    return (
        "# Agent 规则入口\n\n"
        "本文件由 AgentPhilosophy resolver 生成。运行态规则缺失或过期时，先执行：\n\n"
        "```bash\nagentphilosophy-sync resolve .\n```\n\n"
        "项目依赖和本地规则源是唯一真值；不要直接编辑派生目录。\n"
    )


def _stage_index(
    resolved: ResolvedProject, lock_data: dict[str, Any], file_hashes: dict[str, str], stage: Path
) -> Path:
    lock_bytes = yaml_bytes(lock_data)
    index = {
        "schemaVersion": PACKAGE_SCHEMA_VERSION,
        "resolverVersion": RESOLVER_VERSION,
        "projectRevision": _project_revision(resolved.project),
        "manifestDigest": sha256_file(resolved.project / ".agentphilosophy.yaml"),
        "lockfileDigest": "sha256:" + hashlib.sha256(lock_bytes).hexdigest(),
        "localSources": _local_fingerprint(resolved),
        "projection": file_hashes,
        "proof": None,
    }
    path = stage / "index.yaml"
    write_yaml(path, index)
    return path


def yaml_bytes(data: dict[str, Any]) -> bytes:
    import yaml

    return yaml.safe_dump(data, allow_unicode=True, sort_keys=False).encode("utf-8")


def _staged_targets(project: Path, stage: Path, resolved: ResolvedProject, index_path: Path) -> list[tuple[Path, Path]]:
    targets = [
        (project / LOCKFILE_NAME, stage / "lockfile"),
        (project / VENDOR_REL_PATH, stage / "vendor"),
        (project / CACHE_REL_PATH, stage / "cache"),
        (project / PROJECTION_REL_PATH, stage / "skills"),
        (project / ".agents/references", stage / "references"),
        (project / ".agents/rules", stage / "rules"),
        (project / INDEX_REL_PATH, index_path),
    ]
    if _guides(resolved.config):
        agents_guide = stage / "AGENTS.md"
        claude_guide = stage / "CLAUDE.md"
        content = _guide_content(project)
        agents_guide.write_text(content, encoding="utf-8")
        claude_guide.write_text(content, encoding="utf-8")
        targets.extend([(project / "AGENTS.md", agents_guide), (project / "CLAUDE.md", claude_guide)])
    return targets


def _atomic_install(project: Path, targets: list[tuple[Path, Path]], transaction: Path) -> None:
    backup = transaction / "backup"
    backup.mkdir(parents=True, exist_ok=True)
    journal_path = transaction / "journal.yaml"
    journal_entries = [
        {
            "target": target.relative_to(project).as_posix(),
            "staged": staged.relative_to(transaction).as_posix(),
            "backup": (Path("backup") / str(index)).as_posix(),
        }
        for index, (target, staged) in enumerate(targets)
    ]
    write_yaml(journal_path, {"phase": "prepared", "entries": journal_entries})
    moved: list[tuple[Path, Path]] = []
    try:
        for index, (target, staged) in enumerate(targets):
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists() or target.is_symlink():
                old = backup / str(index)
                old.parent.mkdir(parents=True, exist_ok=True)
                os.replace(target, old)
                moved.append((target, old))
            if staged.exists():
                os.replace(staged, target)
            write_yaml(journal_path, {"phase": "installing", "entries": journal_entries, "completed": index + 1})
        for _, old in moved:
            _rmtree_path(old)
        write_yaml(journal_path, {"phase": "committed", "entries": journal_entries})
    except Exception:
        for target, _ in targets:
            if target.exists() or target.is_symlink():
                _rmtree_path(target)
        for target, old in reversed(moved):
            if old.exists() or old.is_symlink():
                os.replace(old, target)
        write_yaml(journal_path, {"phase": "rolled_back", "entries": journal_entries})
        raise


def recover_project_transactions(project: Path) -> Report:
    report = Report()
    root = project / TRANSACTION_REL_PATH
    if not root.is_dir():
        return report
    for transaction in sorted(path for path in root.iterdir() if path.is_dir()):
        journal_path = transaction / "journal.yaml"
        if not journal_path.is_file():
            _rmtree_path(transaction)
            continue
        try:
            journal = read_yaml(journal_path)
            phase = str(journal.get("phase") or "")
            if phase in {"committed", "rolled_back"}:
                _rmtree_path(transaction)
                continue
            has_backup = any(
                (transaction / str(entry.get("backup") or "")).exists()
                for entry in journal.get("entries") or []
            )
            if phase == "prepared" and not has_backup:
                _rmtree_path(transaction)
                continue
            for entry in reversed(journal.get("entries") or []):
                target = project / str(entry.get("target") or "")
                backup = transaction / str(entry.get("backup") or "")
                if not backup.exists() and phase == "prepared":
                    continue
                if target.exists() or target.is_symlink():
                    _rmtree_path(target)
                if backup.exists() or backup.is_symlink():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    os.replace(backup, target)
            _rmtree_path(transaction)
            report.warn(f"recovered interrupted package transaction: {transaction.name}")
        except (OSError, SyncError) as exc:
            report.error(f"cannot recover package transaction {transaction.name}: {exc}")
    if root.exists() and not any(root.iterdir()):
        root.rmdir()
    return report


def _guard_existing_projection(project: Path) -> None:
    index_path = project / INDEX_REL_PATH
    if not index_path.is_file():
        return
    index = read_yaml(index_path)
    expected = index.get("projection")
    if not isinstance(expected, dict):
        raise SyncError("derived index projection fingerprint is invalid")
    actual: dict[str, str] = {}
    for root_name, relative_root in (
        ("skills", PROJECTION_REL_PATH),
        ("references", ".agents/references"),
        ("rules", ".agents/rules"),
    ):
        projection = project / relative_root
        if not projection.exists():
            continue
        actual.update(
            {
                f"{root_name}/{path.relative_to(projection).as_posix()}": sha256_file(path)
                for path in projection.rglob("*")
                if path.is_file()
            }
        )
    if actual != expected:
        raise SyncError("derived projection was changed manually; run check to inspect drift")


def _guard_existing_sources(project: Path) -> None:
    lock_path = project / LOCKFILE_NAME
    if not lock_path.is_file():
        return
    lock = _load_lock(project)
    for raw in lock.get("packages") or []:
        if not isinstance(raw, dict):
            continue
        package_id = str(raw.get("id") or "")
        version = str(raw.get("version") or "")
        digest = str(raw.get("digest") or "")
        if str(raw.get("mode")) == "vendor":
            source = project / VENDOR_REL_PATH / package_id / version
        else:
            source = project / CACHE_REL_PATH / package_id / version / digest.removeprefix("sha256:")
        if source.is_dir() and directory_tree_hash(source) != digest:
            raise SyncError(f"package snapshot changed since Lockfile: {package_id}（摘要不一致）")


def _guard_existing_guides(project: Path, config: dict[str, Any]) -> None:
    if not _guides(config):
        return
    expected = _guide_content(project)
    for relative in ("AGENTS.md", "CLAUDE.md"):
        path = project / relative
        if path.is_file() and path.read_text(encoding="utf-8") != expected:
            raise SyncError(f"generated root guide was changed manually: {relative}")


def _legacy_codex_skill_paths(project: Path) -> list[Path]:
    legacy_root = project / LEGACY_CODEX_SKILLS_REL_PATH
    if legacy_root.is_symlink() or not legacy_root.is_dir():
        return []
    return sorted(
        path
        for path in legacy_root.rglob("SKILL.md")
        if path.is_file() or path.is_symlink()
    )


def _remove_empty_dirs_inside(root: Path) -> None:
    if root.is_symlink() or not root.is_dir():
        return
    dirs = sorted(
        (path for path in root.rglob("*") if path.is_dir() and not path.is_symlink()),
        key=lambda item: len(item.parts),
        reverse=True,
    )
    for directory in dirs:
        with suppress(OSError):
            directory.rmdir()
    with suppress(OSError):
        root.rmdir()


def _prune_legacy_codex_skills(project: Path, *, dry_run: bool) -> Report:
    """安全清理旧 modules/push 遗留在 .codex/skills/ 下的未手改托管文件。"""

    report = Report()
    state_path = project / LEGACY_STATE_REL_PATH
    legacy_root = project / LEGACY_CODEX_SKILLS_REL_PATH
    state: dict[str, Any] = {}
    candidates: list[dict[str, Any]] = []
    if state_path.is_file():
        state = read_yaml(state_path)
        for record in state.get("files") or []:
            if isinstance(record, dict) and str(record.get("path") or "").startswith(
                f"{LEGACY_CODEX_SKILLS_REL_PATH}/"
            ):
                candidates.append(record)

    # 先全量校验，任何手改或异常路径都在删除前整体拒绝。
    for record in candidates:
        rel_path = str(record.get("path") or "")
        target = resolve_inside(project, rel_path, label="legacy managed file")
        if target.exists() or target.is_symlink():
            if target.is_symlink() or not target.is_file():
                raise SyncError(f"refuse to prune legacy path that is not a regular file: {rel_path}")
            if sha256_file(target) != record.get("last_written_hash"):
                raise SyncError(f"refuse to prune changed legacy file: {rel_path}")

    candidate_paths = {str(record.get("path") or "") for record in candidates}
    if dry_run:
        for record in sorted(candidates, key=lambda item: str(item.get("path") or "")):
            rel_path = str(record.get("path") or "")
            target = resolve_inside(project, rel_path, label="legacy managed file")
            if target.exists():
                report.info(f"dry-run: would prune legacy file {rel_path}")
            else:
                report.info(f"dry-run: would remove missing legacy state record {rel_path}")
        if not candidates:
            report.info("no managed legacy .codex/skills files to prune")
        for skill_md in _legacy_codex_skill_paths(project):
            rel = skill_md.relative_to(project).as_posix()
            if rel not in candidate_paths:
                report.warn(
                    f"unmanaged legacy skill preserved in .codex/skills: {rel} "
                    "(may duplicate or shadow .agents/skills in Codex CLI)"
                )
        return report

    removed: set[str] = set()
    for record in sorted(
        candidates,
        key=lambda item: (-len(Path(str(item.get("path") or "")).parts), str(item.get("path") or "")),
    ):
        rel_path = str(record.get("path") or "")
        target = resolve_inside(project, rel_path, label="legacy managed file")
        if target.exists():
            _rmtree_path(target)
            report.info(f"pruned legacy {rel_path}")
        else:
            report.info(f"removed missing legacy state record: {rel_path}")
        removed.add(rel_path)

    if legacy_root.is_dir() and not legacy_root.is_symlink():
        _remove_empty_dirs_inside(legacy_root)

    if removed and state_path.is_file():
        state["files"] = [
            record
            for record in state.get("files") or []
            if not (isinstance(record, dict) and str(record.get("path") or "") in removed)
        ]
        write_yaml(state_path, state)
    elif not candidates:
        report.info("no managed legacy .codex/skills files to prune")

    for skill_md in _legacy_codex_skill_paths(project):
        rel = skill_md.relative_to(project).as_posix()
        report.warn(
            f"unmanaged legacy skill preserved in .codex/skills: {rel} "
            "(may duplicate or shadow .agents/skills in Codex CLI)"
        )
    return report


def resolve_project(
    project: Path,
    registry_root: Path,
    *,
    update: bool = False,
    update_packages: Iterable[str] = (),
    dry_run: bool = False,
    prune_legacy_codex: bool = False,
) -> Report:
    report = Report()
    try:
        recovery = recover_project_transactions(project)
        report.extend(recovery)
        if recovery.errors:
            return report
        registry = PackageRegistry(registry_root)
        resolved = _resolve_packages(project, registry, update=update, update_packages=set(update_packages))
        _guard_existing_sources(project)
        _guard_existing_projection(project)
        _guard_existing_guides(project, resolved.config)
        requested = set(update_packages)
        if update and requested:
            missing = requested - set(resolved.packages)
            if missing:
                raise SyncError(f"update package is not in dependency graph: {', '.join(sorted(missing))}")
        transaction_root = project / TRANSACTION_REL_PATH
        transaction_root.mkdir(parents=True, exist_ok=True)
        transaction = transaction_root / uuid.uuid4().hex
        transaction.mkdir(parents=True)
        try:
            sources = _prepare_sources(resolved, registry, transaction)
            _, file_hashes = _render_projection(resolved, sources, transaction)
            lock_data = _lock_data(resolved)
            write_yaml(transaction / "lockfile", lock_data)
            index_path = _stage_index(resolved, lock_data, file_hashes, transaction)
            targets = _staged_targets(project, transaction, resolved, index_path)
            resolved_names = ", ".join(
                f"{item.manifest.package_id}@{item.manifest.version_text}" for item in resolved.packages.values()
            )
            report.info("resolved " + resolved_names)
            if update:
                report.info("updated dependency graph")
            if dry_run:
                report.info("dry-run: no project files changed")
            else:
                _atomic_install(project, targets, transaction)
        finally:
            if transaction.exists():
                _rmtree_path(transaction)
            if transaction_root.exists() and not any(transaction_root.iterdir()):
                transaction_root.rmdir()
        if prune_legacy_codex:
            prune_report = _prune_legacy_codex_skills(project, dry_run=dry_run)
            report.extend(prune_report)
            if not dry_run and prune_report.ok:
                index_path = project / INDEX_REL_PATH
                if index_path.is_file():
                    index = read_yaml(index_path)
                    current_revision = _project_revision(project)
                    if index.get("projectRevision") != current_revision:
                        index["projectRevision"] = current_revision
                        write_yaml(index_path, index)
    except (OSError, SyncError) as exc:
        report.error(str(exc))
    return report


def _load_lock(project: Path) -> dict[str, Any]:
    lock_path = project / LOCKFILE_NAME
    if not lock_path.is_file():
        raise SyncError(f"Lockfile not found: {lock_path}")
    lock = read_yaml(lock_path)
    if int(lock.get("schemaVersion", lock.get("schema_version", 0))) != PACKAGE_SCHEMA_VERSION:
        raise SyncError(f"unsupported Lockfile schemaVersion: {lock_path}")
    return lock


def check_project(project: Path, registry_root: Path, *, strict: bool = False) -> Report:
    report = Report()
    try:
        config = package_config(project)
        if strict and (config.get("localOverride") or config.get("localOverrides")):
            report.error("strict check rejects local override")
            return report
        if strict and (_project_revision(project) == "none" or not _project_is_clean(project)):
            report.error("strict check requires a clean immutable project revision")
            return report
        lock = _load_lock(project)
        registry = PackageRegistry(registry_root)
        resolved = _resolve_packages(project, registry, update=False)
        locked_by_id = {str(item.get("id")): item for item in lock.get("packages") or [] if isinstance(item, dict)}
        resolved_ids = set(resolved.packages)
        for extra_id in sorted(set(locked_by_id) - resolved_ids):
            report.error(f"Lockfile contains undeclared package: {extra_id}")
        for package_id, item in resolved.packages.items():
            locked = locked_by_id.get(package_id)
            if not locked:
                report.error(f"Lockfile missing package: {package_id}")
                continue
            if str(locked.get("digest")) != item.manifest.digest:
                report.error(f"package digest mismatch: {package_id}")
            if item.mode != str(locked.get("mode")):
                report.error(f"package mode mismatch: {package_id}")
            source = project / VENDOR_REL_PATH / package_id / item.manifest.version_text
            if item.mode == "reference":
                source = (
                    project
                    / CACHE_REL_PATH
                    / package_id
                    / item.manifest.version_text
                    / item.manifest.digest.removeprefix("sha256:")
                )
            if not source.is_dir():
                report.error(f"package source missing: {package_id}")
            elif directory_tree_hash(source) != item.manifest.digest:
                report.error(f"package digest mismatch: {package_id}（摘要不一致）")

        stage = Path(tempfile.mkdtemp(prefix="agentphilosophy-check-"))
        try:
            sources = {
                package_id: (
                    project / VENDOR_REL_PATH / package_id / item.manifest.version_text
                    if item.mode == "vendor"
                    else (
                        project
                        / CACHE_REL_PATH
                        / package_id
                        / item.manifest.version_text
                        / item.manifest.digest.removeprefix("sha256:")
                    )
                )
                for package_id, item in resolved.packages.items()
            }
            _, file_hashes = _render_projection(resolved, sources, stage, read_only=False)
            projection_exists = any(
                (project / relative_root).is_dir()
                for relative_root in (PROJECTION_REL_PATH, ".agents/references", ".agents/rules")
            )
            if not projection_exists:
                report.error(f"derived projection missing: {PROJECTION_REL_PATH}")
            for root_name, relative_root in (
                ("skills", PROJECTION_REL_PATH),
                ("references", ".agents/references"),
                ("rules", ".agents/rules"),
            ):
                actual_projection = project / relative_root
                expected_projection = stage / root_name
                if not actual_projection.exists():
                    continue
                if actual_projection.is_symlink() or any(path.is_symlink() for path in actual_projection.rglob("*")):
                    report.error(
                        f"derived projection contains symlinks incompatible with Codex CLI: {relative_root} "
                        "(run resolve to materialize regular files)"
                    )
                    continue
                if directory_tree_hash(actual_projection) != directory_tree_hash(expected_projection):
                    report.error(f"derived projection drifted: {relative_root}")
            legacy_codex_skills = _legacy_codex_skill_paths(project)
            if legacy_codex_skills:
                message = (
                    f"legacy .codex/skills contains {len(legacy_codex_skills)} skill(s) that duplicate or shadow "
                    ".agents/skills in Codex CLI (run resolve --prune-legacy-codex or remove legacy .codex/skills)"
                )
                if strict:
                    report.error(message)
                else:
                    report.warn(message)
            index_path = project / INDEX_REL_PATH
            if not index_path.is_file():
                report.error(f"derived index missing: {INDEX_REL_PATH}")
            else:
                index = read_yaml(index_path)
                expected_lock_digest = "sha256:" + hashlib.sha256(yaml_bytes(lock)).hexdigest()
                if index.get("schemaVersion") != PACKAGE_SCHEMA_VERSION:
                    report.error("derived index schemaVersion is incompatible")
                if index.get("resolverVersion") != RESOLVER_VERSION:
                    report.error("derived index resolverVersion is stale")
                if index.get("projectRevision") != _project_revision(project):
                    report.error("derived index project revision is stale")
                if index.get("manifestDigest") != sha256_file(project / ".agentphilosophy.yaml"):
                    report.error("derived index project manifest fingerprint is stale")
                if index.get("lockfileDigest") != expected_lock_digest:
                    report.error("derived index lockfile fingerprint is stale")
                if index.get("projection") != file_hashes:
                    report.error("derived index projection fingerprint is stale")
                if index.get("localSources") != _local_fingerprint(resolved):
                    report.error("derived index local source fingerprint is stale")
        finally:
            _rmtree_path(stage)
        if report.ok:
            report.info(f"checked: {project}")
    except (OSError, SyncError) as exc:
        report.error(str(exc))
    return report


def outdated_projects(projects: Iterable[Path], registry_root: Path) -> Report:
    report = Report()
    try:
        registry = PackageRegistry(registry_root)
    except (OSError, SyncError) as exc:
        report.error(str(exc))
        return report
    for project in projects:
        try:
            config = package_config(project)
            lock = _load_lock(project)
            locked = {
                str(item.get("id")): str(item.get("version"))
                for item in lock.get("packages") or []
                if isinstance(item, dict)
            }
            _, dependencies, _ = _package_settings(config)
            ranges: dict[str, list[str]] = {}
            for item in dependencies:
                dependency = _select_dependency(item)
                ranges.setdefault(dependency.package_id, []).append(dependency.version_range)
            for package_id, current in locked.items():
                try:
                    manifest = registry.select(package_id, f"={current}", preferred=current)
                except SyncError:
                    continue
                for dependency in manifest.dependencies:
                    ranges.setdefault(dependency.package_id, []).append(dependency.version_range)
            for package_id, current in locked.items():
                candidates = [
                    candidate
                    for candidate in registry.versions(package_id)
                    if all(
                        version_satisfies(candidate.version_text, expression)
                        for expression in ranges.get(package_id, ["*"])
                    )
                ]
                if not candidates:
                    report.error(f"{project}: no compatible update candidate for {package_id}")
                    continue
                latest = candidates[-1]
                if Version.parse(latest.version_text) > Version.parse(current):
                    report.info(f"{project}: {package_id} {current} -> {latest.version_text}")
        except (OSError, SyncError) as exc:
            report.error(f"{project}: {exc}")
    return report


def batch_resolve_projects(
    projects: Iterable[Path],
    registry_root: Path,
    *,
    update_packages: Iterable[str] = (),
    dry_run: bool = False,
) -> Report:
    """按项目分别执行原子 resolve；单项目失败不会留下半次写入。"""

    report = Report()
    for project in projects:
        child = resolve_project(
            project,
            registry_root,
            update=True,
            update_packages=update_packages,
            dry_run=dry_run,
        )
        for message in child.errors:
            report.error(f"{project}: {message}")
        for message in child.warnings:
            report.warn(f"{project}: {message}")
        for message in child.infos:
            report.info(f"{project}: {message}")
    return report

