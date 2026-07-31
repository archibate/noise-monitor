#!/usr/bin/env bash
# Install `noise` into ~/.local/bin and start the collector as a user service.
set -euo pipefail

cd "$(dirname "$(readlink -f "$0")")"

uv tool install --force --editable .

mkdir -p ~/.config/systemd/user
install -m 644 systemd/noise-monitor.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now noise-monitor.service

echo
systemctl --user --no-pager status noise-monitor.service || true
echo
echo "installed: $(command -v noise)"
