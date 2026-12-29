#!/bin/bash

set -e
SERVICE="instagram-dm-bot"
INSTALL_DIR="/opt/instagram_dm_bot"
BOT_USER="igbot"

[[ $EUID -ne 0 ]] && { echo "sudo is required."; exit 1; }

echo "⚠️  Are you sure you want to remove the bot? [y/N]"
read -r ans
[[ "$ans" != "y" && "$ans" != "Y" ]] && { echo "Cancelled."; exit 0; }

systemctl stop "$SERVICE" 2>/dev/null || true
systemctl disable "$SERVICE" 2>/dev/null || true
rm -f "/etc/systemd/system/${SERVICE}.service"
systemctl daemon-reload

rm -rf "$INSTALL_DIR"
rm -rf "/var/log/instagram_dm_bot"
rm -rf "/tmp/igbot_media"
userdel "$BOT_USER" 2>/dev/null || true

echo "✅ The bot was removed successfully."
