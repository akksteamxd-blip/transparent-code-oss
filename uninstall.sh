#!/usr/bin/env bash
# Remove transparent-code-oss from Code - OSS, the user extension and pacman hook.
# The niri opacity rules stay commented out (re-enable them manually if desired).
set -euo pipefail

LIB_DIR="/usr/local/lib/transparent-code-oss"
CLI="/usr/local/bin/transparent-code-oss"
HOOK="/etc/pacman.d/hooks/transparent-code-oss.hook"
EXT_DIR="$HOME/.vscode-oss/extensions/transparent-code-oss-1.0.0"

if [[ -x "$CLI" ]]; then
  echo "==> Removing system patch"
  sudo "$CLI" uninstall
else
  echo "transparent-code-oss CLI not installed; skipping system patch removal"
fi

echo "==> Removing Settings UI extension"
rm -rf "$EXT_DIR"

echo "==> Removing pacman hook and system files"
sudo rm -f "$HOOK"
sudo rm -f "$CLI"
sudo rm -rf "$LIB_DIR"

echo
echo "Done. Restart Code - OSS. niri opacity rules were left disabled."
