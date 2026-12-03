#!/usr/bin/env python3
"""Updated-date guard (app gh-#539): a PR that changes an entry already on the
base branch must move that entry's meta.json `updated` date forward, so the
station shelf's "Updated" badge never depends on someone remembering.

Rule, per entries/<kind-folder>/<slug>/ directory the PR touches:
  - new entry (no meta.json at base) or deleted entry: nothing to check;
  - otherwise the head meta.json must carry `updated`, it must differ from the
    base's `updated`, and it must not be before the base's `updated` (or
    `added` when the base had none). validate.py separately checks it's a real
    date on or after `added`;
  - except a second edit the same day: when --today is given and the base's
    `updated` is already today or yesterday (CI runs on UTC, the author types
    their local date), keeping it passes.
The script reads no clock itself: CI passes --today. A small fix that should
not badge the entry skips this step with the `catalog:small-fix` label.

Usage: tools/updated_guard.py --base <git-ref> [--today YYYY-MM-DD] <changed-paths-file>
Exit 0 when every touched entry passes; 1 with one FAIL line per entry.
"""
from __future__ import annotations

import argparse
import datetime
import json
import subprocess
import sys
from pathlib import Path


def meta_path(kind_folder: str, slug: str) -> str:
    return f"entries/{kind_folder}/{slug}/{slug}.meta.json"


def read_at(ref: str, path: str) -> dict | None:
    result = subprocess.run(["git", "show", f"{ref}:{path}"], capture_output=True, text=True)
    if result.returncode != 0:
        return None
    return json.loads(result.stdout)


def touched_entries(changed: list[str]) -> list[tuple[str, str]]:
    found = set()
    for path in changed:
        parts = path.split("/")
        if len(parts) >= 4 and parts[0] == "entries":
            found.add((parts[1], parts[2]))
    return sorted(found)


def check(base: str, changed: list[str], root: Path, today: datetime.date | None = None) -> list[str]:
    failures = []
    recent = {} if today is None else {today.isoformat(), (today - datetime.timedelta(days=1)).isoformat()}
    for kind_folder, slug in touched_entries(changed):
        path = meta_path(kind_folder, slug)
        before = read_at(base, path)
        head_file = root / path
        if before is None or not head_file.is_file():
            continue
        after = json.loads(head_file.read_text(encoding="utf-8"))
        old_updated = before.get("updated")
        floor = old_updated or before.get("added", "")
        new_updated = after.get("updated")
        if not isinstance(new_updated, str):
            failures.append(f"FAIL: {path}: this PR changes an existing entry, so set 'updated' to today's date (YYYY-MM-DD)")
        elif new_updated == old_updated and old_updated in recent:
            continue
        elif new_updated == old_updated:
            failures.append(f"FAIL: {path}: 'updated' is still '{old_updated}' — move it to today's date for this change")
        elif new_updated < floor:
            failures.append(f"FAIL: {path}: 'updated' '{new_updated}' goes backwards (was '{floor}')")
    return failures


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True)
    parser.add_argument("--root", default=".")
    parser.add_argument("--today", type=datetime.date.fromisoformat)
    parser.add_argument("changed_paths")
    args = parser.parse_args()
    changed = [line.strip() for line in Path(args.changed_paths).read_text().splitlines() if line.strip()]
    failures = check(args.base, changed, Path(args.root), args.today)
    for line in failures:
        print(line)
    if failures:
        return 1
    print("updated guard: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
