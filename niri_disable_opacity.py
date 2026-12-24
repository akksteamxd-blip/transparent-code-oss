#!/usr/bin/env python3
"""Disable niri's whole-window opacity rules for Code - OSS.

transparent-code-oss makes only backgrounds translucent inside the app.
niri's `opacity` rule would make text translucent too, so the matching
window-rule blocks are commented out. The global blur window-rule is kept.

Usage:
    niri_disable_opacity.py [path/to/rules.kdl]
"""
from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

DEFAULT_RULES = Path.home() / ".config" / "niri" / "cfg" / "rules.kdl"
BACKUP_SUFFIX = ".bak-transparent-code-oss"


def is_commented(line: str) -> bool:
    return line.lstrip().startswith("//")


def match_code_rule(block_lines: list[str]) -> bool:
    text = "\n".join(block_lines)
    if not re.search(r"(?m)^\s*opacity\s+", text):
        return False
    # Match app-id="code-oss", app-id="code", app-id=r#"^code$"#, etc.
    for m in re.finditer(r'match\s+app-id\s*=\s*(?:r#")?["\']?([^"\'\n]+)', text):
        value = m.group(1)
        if re.search(r"code-oss|\^?code\$?$", value):
            return True
    return False


def comment_block(lines: list[str], start: int, end: int) -> None:
    for i in range(start, end + 1):
        line = lines[i]
        if not line.strip() or is_commented(line):
            continue
        indent = line[: len(line) - len(line.lstrip())]
        lines[i] = indent + "// " + line.lstrip()


def disable_opacity(path: Path) -> int:
    if not path.exists():
        print(f"niri config not found: {path} (skipped)")
        return 0
    original = path.read_text(encoding="utf-8")
    lines = original.splitlines(keepends=True)
    changed = 0
    i = 0
    while i < len(lines):
        stripped = lines[i].strip()
        if stripped.startswith("window-rule") and "{" in stripped and not is_commented(lines[i]):
            depth = 0
            j = i
            while j < len(lines):
                code = lines[j].split("//", 1)[0]
                depth += code.count("{") - code.count("}")
                if depth <= 0:
                    break
                j += 1
            block = lines[i : j + 1]
            if match_code_rule(block):
                comment_block(lines, i, j)
                changed += 1
                print(f"disabled niri opacity window-rule at lines {i + 1}-{j + 1}")
            i = j + 1
        else:
            i += 1

    if changed == 0:
        print(f"no Code - OSS opacity rules found in {path} (already disabled or not present)")
        return 0

    backup = path.with_name(path.name + BACKUP_SUFFIX)
    if not backup.exists():
        shutil.copy2(path, backup)
        print(f"backup saved: {backup}")

    path.write_text("".join(lines), encoding="utf-8")
    print(f"updated {path}; niri should reload the config automatically")
    return changed


def main() -> int:
    path = Path(sys.argv[1]).expanduser() if len(sys.argv) > 1 else DEFAULT_RULES
    disable_opacity(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
