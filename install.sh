#!/usr/bin/env bash
# Install transparent-code-oss: system patch, settings UI extension, niri fix,
# and a pacman hook that reapplies the patch after Code - OSS updates.
set -euo pipefail

if [[ $EUID -eq 0 ]]; then
  echo "Run install.sh as your normal user (it uses sudo for system files)." >&2
  exit 1
fi

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LIB_DIR="/usr/local/lib/transparent-code-oss"
CLI="/usr/local/bin/transparent-code-oss"
HOOK="/etc/pacman.d/hooks/transparent-code-oss.hook"
EXT_ID="transparent-code-oss"
EXT_VERSION="1.0.0"
EXT_DIR="$HOME/.vscode-oss/extensions/${EXT_ID}-${EXT_VERSION}"
NIRI_RULES="$HOME/.config/niri/cfg/rules.kdl"

if [[ ! -d /usr/lib/code ]]; then
  echo "Code - OSS not found at /usr/lib/code (is the 'code' package installed?)" >&2
  exit 1
fi

echo "==> Installing system patch files into $LIB_DIR"
sudo install -d "$LIB_DIR"
sudo rm -rf "$LIB_DIR/files"
sudo cp -a "$REPO_DIR/files" "$LIB_DIR/files"
sudo install -m 755 "$REPO_DIR/patch.py" "$LIB_DIR/patch.py"
sudo install -m 755 "$REPO_DIR/transparent-code-oss" "$CLI"

echo "==> Applying patch to /usr/lib/code"
sudo "$CLI" apply

echo "==> Installing Settings UI extension"
rm -rf "$EXT_DIR"
mkdir -p "$EXT_DIR"
cp "$REPO_DIR/extension/package.json" "$REPO_DIR/extension/extension.js" "$EXT_DIR/"

echo "==> Installing pacman hook for automatic reapply after updates"
sudo tee "$HOOK" >/dev/null <<'EOF'
[Trigger]
Type = Package
Operation = Install
Operation = Upgrade
Target = code

[Action]
Description = Reapplying transparent-code-oss patch...
When = PostTransaction
Exec = /usr/local/bin/transparent-code-oss apply
EOF
echo "    $HOOK"

echo "==> Disabling niri whole-window opacity for Code - OSS (blur is kept)"
python3 "$REPO_DIR/niri_disable_opacity.py" "$NIRI_RULES"

echo
echo "Done. Restart Code - OSS (close all windows and start it again)."
echo "Open Settings and search for 'transparentCodeOss' to tune opacity."
echo "Status: $CLI status"
