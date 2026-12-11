"""云端只读包加载器。

它不写项目目录、不升级依赖，只按项目 revision、Lockfile 和中央 registry
冻结重建规则视图。任意完整性或权限错误都会拒绝整套规则注入。
"""

from __future__ import annotations

import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .errors import SyncError
from .hashing import sha256_file
from .package_resolver import (
    PACKAGE_SCHEMA_VERSION,
    PackageRegistry,
    _load_lock,
    _prepare_sources,
    _project_is_clean,
    _project_revision,
    _render_projection,
    _resolve_packages,
    package_config,
)
from .yamlio import read_yaml


@dataclass(frozen=True)
class CloudPrincipal:
    project_id: str
    organization: str | None = None


@dataclass
class CloudDiagnostic:
    package_id: str | None
    category: str
    message: str

    def as_dict(self) -> dict[str, Any]:
        return {"package": self.package_id, "category": self.category, "message": self.message}


@dataclass
class CloudLoadResult:
    accepted: bool
    revision: str
    rules: dict[str, bytes] = field(default_factory=dict)
    diagnostics: list[CloudDiagnostic] = field(default_factory=list)
    rebuilt_index: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "accepted": self.accepted,
            "revision": self.revision,
            "rebuiltIndex": self.rebuilt_index,
            "rules": sorted(self.rules),
            "diagnostics": [item.as_dict() for item in self.diagnostics],
        }


def _permission_allowed(manifest, principal: CloudPrincipal) -> bool:
    if manifest.visibility == "public":
        return True
    if manifest.visibility == "project":
        return principal.project_id in manifest.projects
    if manifest.visibility == "organization":
        return bool(principal.organization and principal.organization in manifest.projects)
    return False


def load_project(
    project: Path,
    registry_root: Path,
    principal: CloudPrincipal,
    *,
    expected_revision: str | None = None,
) -> CloudLoadResult:
    diagnostics: list[CloudDiagnostic] = []
    project = project.expanduser().resolve()
    revision = _project_revision(project)
    if revision == "none" or not _project_is_clean(project):
        diagnostics.append(CloudDiagnostic(None, "revision", "云端加载要求干净且不可变的项目 revision"))
    if expected_revision and revision != expected_revision:
        diagnostics.append(
            CloudDiagnostic(None, "revision", f"项目 revision 不匹配: {revision} != {expected_revision}")
        )

    try:
        config = package_config(project)
        if config.get("localOverride") or config.get("localOverrides"):
            diagnostics.append(CloudDiagnostic(None, "override", "云端拒绝包含 local override 的项目"))
        registry = PackageRegistry(registry_root)
        lock = _load_lock(project)
        if int(lock.get("schemaVersion", 0)) != PACKAGE_SCHEMA_VERSION:
            diagnostics.append(CloudDiagnostic(None, "integrity", "Lockfile schemaVersion 不兼容"))

        lock_entries = {
            str(item.get("id")): item
            for item in lock.get("packages") or []
            if isinstance(item, dict) and item.get("id")
        }
        for package_id, entry in sorted(lock_entries.items()):
            version = str(entry.get("version") or "")
            try:
                manifest = registry.select(package_id, f"={version}", preferred=version)
            except SyncError as exc:
                diagnostics.append(CloudDiagnostic(package_id, "integrity", str(exc)))
                continue
            if str(entry.get("digest")) != manifest.digest:
                diagnostics.append(CloudDiagnostic(package_id, "integrity", "Lockfile 与中央制品摘要不一致"))
            if not _permission_allowed(manifest, principal):
                diagnostics.append(CloudDiagnostic(package_id, "permission", "包超出当前项目或组织的可见范围"))

        if diagnostics:
            return CloudLoadResult(False, revision, diagnostics=diagnostics)

        resolved = _resolve_packages(project, registry, update=False)
        with tempfile.TemporaryDirectory(prefix="agentphilosophy-cloud-load-") as temporary:
            stage = Path(temporary)
            sources = _prepare_sources(resolved, registry, stage)
            _, file_hashes = _render_projection(resolved, sources, stage, read_only=False)
            index_path = project / ".agents/package-index.yaml"
            rebuilt_index = not index_path.is_file()
            if index_path.is_file():
                try:
                    index = read_yaml(index_path)
                    rebuilt_index = (
                        index.get("projection") != file_hashes
                        or index.get("manifestDigest") != sha256_file(project / ".agentphilosophy.yaml")
                    )
                except SyncError:
                    rebuilt_index = True
            rules: dict[str, bytes] = {}
            for root_name in ("skills", "references", "rules"):
                root = stage / root_name
                rules.update(
                    {
                        f"{root_name}/{path.relative_to(root).as_posix()}": path.read_bytes()
                        for path in root.rglob("*")
                        if path.is_file()
                    }
                )
            return CloudLoadResult(True, revision, rules=rules, rebuilt_index=rebuilt_index)
    except (OSError, SyncError) as exc:
        diagnostics.append(CloudDiagnostic(None, "integrity", str(exc)))
        return CloudLoadResult(False, revision, diagnostics=diagnostics)

