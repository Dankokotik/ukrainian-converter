#!/bin/sh
# Installs or updates the bot on Ubuntu 24.04. Usage: sudo sh install-server.sh
set -eu

APP=/opt/ukrainian-converter
SOURCE=$(cd "$(dirname "$0")" && pwd)

if [ "$(id -u)" -ne 0 ]; then
  echo "Run it like this: sudo sh $0"
  exit 1
fi

echo "1/4 Installing programs. This can take a few minutes."
export DEBIAN_FRONTEND=noninteractive
apt-get -o DPkg::Lock::Timeout=300 update -q
apt-get -o DPkg::Lock::Timeout=300 install -y -q ffmpeg python3-venv

# Small servers have only 1 GB of memory, so add a swap file.
if [ -z "$(swapon --noheadings --show)" ]; then
  fallocate -l 2G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile >/dev/null
  swapon /swapfile
  grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

echo "2/4 Copying the bot."
id converter >/dev/null 2>&1 || useradd --system --create-home --home-dir "$APP" converter
rm -rf "$APP/bot"
cp -r "$SOURCE/bot" "$SOURCE/requirements.txt" "$APP/"

if [ ! -s "$APP/.env" ]; then
  printf 'Paste the token from @BotFather and press Enter (it stays hidden): '
  stty -echo
  trap 'stty echo' EXIT
  IFS= read -r token
  stty echo
  echo
  # Keep one valid token: it is easy to paste twice into a hidden field.
  token=$(printf '%s' "$token" | grep -oE '[0-9]{8,}:[A-Za-z0-9_-]{35}' | head -n 1 || true)
  if [ -z "$token" ]; then
    echo "This does not look like a token. Copy it from @BotFather and run the script again."
    exit 1
  fi
  (umask 077; printf 'BOT_TOKEN=%s\n' "$token" > "$APP/.env")
fi
chown -R converter:converter "$APP"

echo "3/4 Installing libraries."
[ -d "$APP/.venv" ] || runuser -u converter -- python3 -m venv "$APP/.venv"
runuser -u converter -- "$APP/.venv/bin/pip" install -q -U -r "$APP/requirements.txt"

echo "4/4 Starting the bot."
# A daily restart updates yt-dlp, because sites change often.
cat > /etc/systemd/system/ukrainian-converter.service <<EOF
[Unit]
Description=Ukrainian Converter Telegram bot
After=network-online.target
Wants=network-online.target

[Service]
User=converter
WorkingDirectory=$APP
ExecStartPre=-$APP/.venv/bin/pip install -q -U -r requirements.txt
ExecStart=$APP/.venv/bin/python -m bot
Restart=always
RestartSec=10
RuntimeMaxSec=1d
TimeoutStartSec=300
PrivateTmp=true
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable -q ukrainian-converter
systemctl restart ukrainian-converter
sleep 8
if systemctl is-active -q ukrainian-converter; then
  echo "Done! The bot is running. Send it a message in Telegram."
else
  echo "The bot did not start. Latest log messages:"
  journalctl -u ukrainian-converter -n 20 --no-pager
  exit 1
fi
