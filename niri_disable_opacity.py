#!/usr/bin/env python3
"""Disable niri's whole-window opacity rules for Code - OSS.

transparent-code-oss makes only backgrounds translucent inside the app.
niri's `opacity` rule would make the entire window (including text)
translucent, so the matching window-rule blocks are commented out. The
global blur window-rule is kept.

The niri config actually used by the running session may live in a
non-default directory (for example when NIRI_CONFIG is set by the session
launcher). This helper therefore detects the active config, follows its
`include` directives, and disables matching rules in all included files.

Usage:
    niri_disable_opacity.py [config-or-rules.kdl ...]
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

BACKUP_SUFFIX = ".bak-transparent-code-oss"
INCLUDE_RE = re.compile(
    r'^\s*include(?:\s+optional\s*=\s*(?:true|false))?\s+"([^"]+)"', re.MULTILINE
)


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
                print(f"disabled niri opacity window-rule at {path}:{i + 1}-{j + 1}")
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
    print(f"updated {path}")
    return changed


def config_from_environment() -> Path | None:
    val = os.environ.get("NIRI_CONFIG")
    if val:
        return Path(val).expanduser()
    return None


def config_from_running_niri() -> Path | None:
    proc = Path("/proc")
    if not proc.is_dir():
        return None
    for entry in proc.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            comm = (entry / "comm").read_text(encoding="utf-8", errors="ignore").strip()
            if comm != "niri":
                continue
            env = (entry / "environ").read_bytes().decode("utf-8", errors="ignore")
            for item in env.split("\0"):
                if item.startswith("NIRI_CONFIG="):
                    value = item.split("=", 1)[1]
                    if value:
                        return Path(value).expanduser()
        except (OSError, PermissionError):
            continue
    return None


def discover_configs(explicit: list[str]) -> list[Path]:
    if explicit:
        return [Path(p).expanduser() for p in explicit]
    found = config_from_environment() or config_from_running_niri()
    if found:
        return [found]
    candidates = [
        Path.home() / ".config" / "niri" / "config.kdl",
        Path.home() / ".config" / "niri-end4" / "config.kdl",
    ]
    existing = [p for p in candidates if p.exists()]
    if existing:
        return existing
    # Fall back to scanning config dirs for a rules.kdl.
    fallback = []
    for cfg_dir in (Path.home() / ".config" / "niri", Path.home() / ".config" / "niri-end4"):
        rules = cfg_dir / "cfg" / "rules.kdl"
        if rules.exists():
            fallback.append(rules)
    return fallback


def collect_files(start: Path, seen: set[Path], out: list[Path]) -> None:
    """Collect a config file and all files it includes (recursively)."""
    try:
        resolved = start.resolve()
    except OSError:
        return
    if resolved in seen or not resolved.is_file():
        return
    seen.add(resolved)
    out.append(resolved)
    try:
        text = resolved.read_text(encoding="utf-8")
    except OSError:
        return
    for m in INCLUDE_RE.finditer(text):
        inc = m.group(1)
        if inc.startswith("~"):
            inc_path = Path(inc).expanduser()
        else:
            inc_path = resolved.parent / inc
        collect_files(inc_path, seen, out)


def reload_niri() -> None:
    niri = shutil.which("niri")
    if not niri:
        return
    try:
        r = subprocess.run(
            [niri, "msg", "action", "load-config-file"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
        if r.returncode == 0:
            print("niri config reloaded")
        else:
            print("niri reload requested but niri did not accept it (is the session running?)")
    except (OSError, subprocess.SubprocessError):
        pass


def main() -> int:
    explicit = sys.argv[1:]
    roots = discover_configs(explicit)
    if not roots:
        print("no niri config found (skipped)")
        return 0
    seen: set[Path] = set()
    files: list[Path] = []
    for root in roots:
        collect_files(root, seen, files)
    print(f"active niri config: {roots[0]}")
    changed = 0
    for f in files:
        changed += disable_opacity(f)
    if changed:
        reload_niri()
    return 0


if __name__ == "__main__":
    sys.exit(main())
