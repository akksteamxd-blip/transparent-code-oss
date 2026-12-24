#!/usr/bin/env python3
"""Apply / remove the transparent-code-oss patch in /usr/lib/code.

Run as root (the installed CLI wrapper does this automatically):
    transparent-code-oss apply
    transparent-code-oss uninstall
    transparent-code-oss status
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

CODE_DIR = Path("/usr/lib/code")
MAIN_JS = CODE_DIR / "out" / "main.js"
WB_DIR = CODE_DIR / "out" / "vs" / "code" / "electron-browser" / "workbench"
WB_HTML = WB_DIR / "workbench.html"
WB_MAIN_JS = CODE_DIR / "out" / "vs" / "workbench" / "workbench.desktop.main.js"
PACKAGE_JSON = CODE_DIR / "package.json"
PRODUCT_JSON = CODE_DIR / "product.json"

# Checksummed files that we modify (keys are relative to /usr/lib/code/out).
CHECKSUM_FILES = {
    "vs/workbench/workbench.desktop.main.js": WB_MAIN_JS,
    "vs/code/electron-browser/workbench/workbench.html": WB_HTML,
}

STATE_DIR = Path("/var/lib/transparent-code-oss")
BACKUP_DIR = STATE_DIR / "backup"
STATE_FILE = STATE_DIR / "state.json"

# Files copied next to workbench.html
ASSET_FILES = ("transparency.css", "transparency.js", "tco-main.js")

HTML_START = "<!-- transparent-code-oss:start -->"
HTML_END = "<!-- transparent-code-oss:end -->"
IMPORT_LINE = 'import "./vs/code/electron-browser/workbench/tco-main.js"; // transparent-code-oss\n'

ORIG_TRANSPARENT = "e?.transparent&&(c.transparent=!0,c.backgroundColor=void 0),"
PATCHED_TRANSPARENT = (
    ORIG_TRANSPARENT
    + '/* transparent-code-oss */c.transparent=!0,c.backgroundColor="#00000000",'
    + 'c.titleBarOverlay&&typeof c.titleBarOverlay=="object"&&'
    + '(c.titleBarOverlay={...c.titleBarOverlay,color:"#00000000"}),'
)

ORIG_ALLOW_TRANSPARENCY = (
    ("allowTransparency:w.enableImages", "allowTransparency:!0"),
    ("allowTransparency=e.enableImages", "allowTransparency=!0"),
)
PATCHED_ALLOW_TRANSPARENCY = ("allowTransparency:!0", "allowTransparency=!0")

# xterm.js paints its own opaque background canvas/WebGL surface using the
# theme background color. Even with allowTransparency=true, that hides the
# translucent terminal container underneath. Make the xterm theme background
# fully transparent so the CSS terminal layer (terminalOpacity) is visible.
ORIG_XTERM_THEME_BG = (
    "return{background:r?.toString(),foreground:n?.toString(),cursor:a?.toString()"
)
PATCHED_XTERM_THEME_BG = (
    'return{background:"#00000000",foreground:n?.toString(),cursor:a?.toString()'
)

CSS_LINK_TAG = '<link rel="stylesheet" href="../../../workbench/workbench.desktop.main.css">'
WORKBENCH_SCRIPT_TAG = '<script src="./workbench.js" type="module"></script>'


def repo_files_dir() -> Path:
    """Directory containing transparency.css/js/tco-main.js."""
    candidates = [
        Path(__file__).resolve().parent / "files",
        Path("/usr/local/lib/transparent-code-oss/files"),
    ]
    for c in candidates:
        if (c / "transparency.css").exists():
            return c
    raise SystemExit("transparent-code-oss: cannot find files/ (transparency.css etc.)")


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def checksum_b64(path: Path) -> str:
    """SHA-256 base64 without padding, matching VS Code's checksumService."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return base64.b64encode(h.digest()).decode("ascii").rstrip("=")


def patch_product_checksums(text: str) -> str:
    """Update product.json checksums for the files modified by this patch.

    Without this, Code - OSS shows "Your Code - OSS installation appears to be
    corrupt. Please reinstall." because its built-in integrity check compares
    the modified workbench files against product.json.
    """
    for key, path in CHECKSUM_FILES.items():
        digest = checksum_b64(path)
        pattern = re.compile(r'("' + re.escape(key) + r'"\s*:\s*")[^"]*(")')
        text, n = pattern.subn(lambda m: m.group(1) + digest + m.group(2), text, count=1)
        if n == 0:
            print(f"  warning: checksum key {key!r} not found in product.json")
    return text


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def write_text(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")


def package_version() -> str:
    try:
        return json.loads(read_text(PACKAGE_JSON)).get("version", "unknown")
    except Exception:
        return "unknown"


def backup_path(path: Path) -> Path:
    return BACKUP_DIR / path.name


def main_is_patched(text: str) -> bool:
    return IMPORT_LINE in text or PATCHED_TRANSPARENT in text


def html_is_patched(text: str) -> bool:
    return HTML_START in text


def wbjs_is_patched(text: str) -> bool:
    return all(p in text for p in PATCHED_ALLOW_TRANSPARENCY) and PATCHED_XTERM_THEME_BG in text


def backup_original(path: Path, refresh: bool = False) -> None:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    dst = backup_path(path)
    if not dst.exists():
        shutil.copy2(path, dst)
        print(f"  backed up {path} -> {dst}")
    elif refresh:
        # A fresh package update replaced the file, so this is a new upstream
        # version: refresh the backup. Do not overwrite it when only the patch
        # script itself was upgraded over an already-patched installation.
        shutil.copy2(path, dst)
        print(f"  refreshed backup {path} -> {dst}")


def strip_html_block(text: str) -> str:
    pattern = re.compile(
        r"\n?[ \t]*" + re.escape(HTML_START) + r".*?" + re.escape(HTML_END) + r"[ \t]*\n?",
        re.S,
    )
    return pattern.sub("\n", text)


def patch_html(text: str) -> str:
    text = strip_html_block(text)
    if CSS_LINK_TAG not in text:
        raise SystemExit("workbench.html: main CSS <link> not found; unsupported VS Code version")
    if WORKBENCH_SCRIPT_TAG not in text:
        raise SystemExit("workbench.html: workbench.js <script> not found; unsupported VS Code version")

    css_block = (
        f'\n\t\t{HTML_START}\n'
        f'\t\t<link rel="stylesheet" href="./transparency.css">\n'
        f'\t\t{HTML_END}'
    )
    text = text.replace(CSS_LINK_TAG, CSS_LINK_TAG + css_block, 1)

    script_block = (
        f'\t{HTML_START}\n'
        f'\t<script src="./transparency.js"></script>\n'
        f'\t{HTML_END}\n\t'
    )
    text = text.replace(WORKBENCH_SCRIPT_TAG, script_block + WORKBENCH_SCRIPT_TAG, 1)
    return text


def patch_main_js(text: str) -> str:
    # Remove any previous import line, then prepend a single static import so
    # tco-main.js registers its app listeners before windows are created.
    text = text.replace(IMPORT_LINE, "")
    if not text.startswith("import "):
        text = IMPORT_LINE + text
    else:
        text = IMPORT_LINE + text

    if PATCHED_TRANSPARENT in text:
        return text
    if ORIG_TRANSPARENT not in text:
        raise SystemExit(
            "out/main.js: window options snippet not found; unsupported Code - OSS version. "
            "Please report this so the patch can be updated."
        )
    return text.replace(ORIG_TRANSPARENT, PATCHED_TRANSPARENT, 1)


def patch_workbench_js(text: str) -> tuple[str, bool]:
    if wbjs_is_patched(text):
        return text, False
    changed = False
    for orig, replacement in ORIG_ALLOW_TRANSPARENCY:
        if orig in text:
            text = text.replace(orig, replacement, 1)
            changed = True
    if PATCHED_XTERM_THEME_BG not in text and ORIG_XTERM_THEME_BG in text:
        text = text.replace(ORIG_XTERM_THEME_BG, PATCHED_XTERM_THEME_BG, 1)
        changed = True
    return text, changed


def cmd_apply(_args: argparse.Namespace) -> int:
    if os.geteuid() != 0:
        print("transparent-code-oss: apply must be run as root", file=sys.stderr)
        return 1

    files_dir = repo_files_dir()
    for name in ASSET_FILES:
        src = files_dir / name
        if not src.exists():
            raise SystemExit(f"missing source file: {src}")

    for path in (MAIN_JS, WB_HTML, WB_MAIN_JS, PRODUCT_JSON, WB_DIR):
        if not path.exists():
            raise SystemExit(f"Code - OSS file not found: {path}")

    print(f"transparent-code-oss: applying patch to Code - OSS {package_version()}")

    # A fresh package install/update leaves main.js unpatched. Keep the
    # product.json backup in sync with the package version we are patching.
    fresh = not main_is_patched(read_text(MAIN_JS))
    if fresh or not backup_path(PRODUCT_JSON).exists():
        backup_original(PRODUCT_JSON, refresh=fresh)

    # --- main.js -----------------------------------------------------------
    main_text = read_text(MAIN_JS)
    if not main_is_patched(main_text):
        backup_original(MAIN_JS, refresh=fresh)
    new_main = patch_main_js(main_text)
    if new_main != main_text:
        write_text(MAIN_JS, new_main)
        print(f"  patched {MAIN_JS}")

    # --- workbench.html ----------------------------------------------------
    html_text = read_text(WB_HTML)
    if not html_is_patched(html_text):
        backup_original(WB_HTML, refresh=fresh)
    new_html = patch_html(html_text)
    if new_html != html_text:
        write_text(WB_HTML, new_html)
        print(f"  patched {WB_HTML}")

    # --- workbench.desktop.main.js (xterm allowTransparency) ----------------
    wbjs_text = read_text(WB_MAIN_JS)
    if not wbjs_is_patched(wbjs_text):
        backup_original(WB_MAIN_JS, refresh=fresh)
    new_wbjs, changed = patch_workbench_js(wbjs_text)
    if changed:
        write_text(WB_MAIN_JS, new_wbjs)
        print(f"  patched {WB_MAIN_JS} (xterm transparency)")
    elif not wbjs_is_patched(wbjs_text):
        print(
            "  warning: xterm transparency snippet not found; terminal text may "
            "still work, but terminal background could stay opaque"
        )

    # --- renderer / main-process assets -------------------------------------
    for name in ASSET_FILES:
        dst = WB_DIR / name
        shutil.copy2(files_dir / name, dst)
        os.chmod(dst, 0o644)
        print(f"  installed {dst}")

    # --- product.json checksums (avoid "installation appears to be corrupt") -
    product_text = read_text(PRODUCT_JSON)
    new_product = patch_product_checksums(product_text)
    if new_product != product_text:
        write_text(PRODUCT_JSON, new_product)
        print(f"  updated checksums in {PRODUCT_JSON}")

    # --- state --------------------------------------------------------------
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    state = {
        "applied_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "code_version": package_version(),
        "main_js_sha256": sha256_text(read_text(MAIN_JS)),
        "workbench_html_sha256": sha256_text(read_text(WB_HTML)),
        "workbench_main_js_sha256": sha256_text(read_text(WB_MAIN_JS)),
        "product_json_sha256": sha256_text(read_text(PRODUCT_JSON)),
    }
    write_text(STATE_FILE, json.dumps(state, indent=2) + "\n")
    print("transparent-code-oss: done. Restart Code - OSS to see the changes.")
    return 0


def cmd_uninstall(_args: argparse.Namespace) -> int:
    if os.geteuid() != 0:
        print("transparent-code-oss: uninstall must be run as root", file=sys.stderr)
        return 1

    print("transparent-code-oss: removing patch")
    for path in (MAIN_JS, WB_HTML, WB_MAIN_JS, PRODUCT_JSON):
        bak = backup_path(path)
        if bak.exists():
            shutil.copy2(bak, path)
            print(f"  restored {path}")
        elif path in (MAIN_JS, WB_HTML, WB_MAIN_JS):
            # Best-effort cleanup if no backup is available.
            text = read_text(path)
            if path == MAIN_JS:
                text = text.replace(IMPORT_LINE, "").replace(PATCHED_TRANSPARENT, ORIG_TRANSPARENT)
            elif path == WB_HTML:
                text = strip_html_block(text)
            elif path == WB_MAIN_JS:
                for orig, repl in ORIG_ALLOW_TRANSPARENCY:
                    text = text.replace(repl, orig)
            write_text(path, text)
            print(f"  cleaned {path} (no backup)")

    for name in ASSET_FILES:
        p = WB_DIR / name
        if p.exists():
            p.unlink()
            print(f"  removed {p}")

    if STATE_DIR.exists():
        shutil.rmtree(STATE_DIR)
        print(f"  removed {STATE_DIR}")
    print("transparent-code-oss: patch removed. Restart Code - OSS.")
    return 0


def cmd_status(_args: argparse.Namespace) -> int:
    print(f"Code - OSS version: {package_version()}")
    checks = [
        ("main.js", MAIN_JS, main_is_patched),
        ("workbench.html", WB_HTML, html_is_patched),
        ("workbench.desktop.main.js", WB_MAIN_JS, wbjs_is_patched),
    ]
    all_ok = True
    for label, path, checker in checks:
        try:
            ok = checker(read_text(path))
        except Exception as e:
            ok = False
            print(f"  {label}: ERROR {e}")
            all_ok = False
            continue
        print(f"  {label}: {'patched' if ok else 'NOT patched'}")
        all_ok = all_ok and ok
    assets_ok = all((WB_DIR / n).exists() for n in ASSET_FILES)
    print(f"  renderer assets: {'installed' if assets_ok else 'MISSING'}")
    try:
        product = json.loads(read_text(PRODUCT_JSON))
        checksums = product.get("checksums", {})
        checksums_ok = all(
            checksums.get(key) == checksum_b64(path)
            for key, path in CHECKSUM_FILES.items()
        )
    except Exception as e:
        checksums_ok = False
        print(f"  product.json checksums: ERROR {e}")
    else:
        print(f"  product.json checksums: {'ok' if checksums_ok else 'MISMATCH'}")
    all_ok = all_ok and checksums_ok
    print(f"  backup dir: {'present' if BACKUP_DIR.exists() else 'absent'} ({BACKUP_DIR})")
    if STATE_FILE.exists():
        try:
            print(f"  state: {json.loads(read_text(STATE_FILE))}")
        except Exception:
            pass
    return 0 if (all_ok and assets_ok and checksums_ok) else 2


def main() -> int:
    parser = argparse.ArgumentParser(prog="transparent-code-oss")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_apply = sub.add_parser("apply", help="apply / reapply the patch")
    p_apply.set_defaults(func=cmd_apply)
    p_uninstall = sub.add_parser("uninstall", help="remove the patch and restore originals")
    p_uninstall.set_defaults(func=cmd_uninstall)
    p_status = sub.add_parser("status", help="show patch status")
    p_status.set_defaults(func=cmd_status)
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
