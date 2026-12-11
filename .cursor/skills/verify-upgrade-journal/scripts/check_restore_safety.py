#!/usr/bin/env python3
"""Check restore() refuses to overwrite a post-upgrade edit of a journaled file.

Covers src/agentphilosophy/upgrade_journal.py restore() preflight, the same
guard rollback() uses after an applied journal.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]


def main() -> int:
    sys.path.insert(0, str(ROOT / "src"))
    from agentphilosophy.errors import SyncError
    from agentphilosophy.fileio import write_bytes_atomic
    from agentphilosophy.upgrade_journal import encode_snapshot, restore

    with tempfile.TemporaryDirectory() as raw:
        project = Path(raw)
        path = project / "AGENTS.md"
        user = project / "user.txt"
        before = b"before\n"
        after = b"after\n"
        edit = b"post-upgrade edit\n"
        write_bytes_atomic(path, after)
        write_bytes_atomic(user, b"user work\n")
        entries = [
            {
                "path": "AGENTS.md",
                "before": encode_snapshot(before, 0o644),
                "after": encode_snapshot(after, 0o644),
            }
        ]
        path.write_bytes(edit)
        try:
            restore(project, entries, partial=False)
        except SyncError as exc:
            message = str(exc)
            if "后续修改" not in message or "AGENTS.md" not in message:
                print(f"unexpected error: {exc}", file=sys.stderr)
                return 1
            if path.read_bytes() != edit:
                print("restore overwrote the later edit", file=sys.stderr)
                return 1
            if user.read_bytes() != b"user work\n":
                print("restore touched user.txt", file=sys.stderr)
                return 1
            print("blocked: later edit kept; user.txt unchanged")
            return 0
        print("restore did not block a post-upgrade edit", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
