#!/bin/sh
# Встановлює або оновлює бота на Ubuntu 24.04. Запуск: sudo sh install-server.sh
set -eu

APP=/opt/ukrainian-converter
SOURCE=$(cd "$(dirname "$0")" && pwd)

if [ "$(id -u)" -ne 0 ]; then
  echo "Запустіть так: sudo sh $0"
  exit 1
fi

echo "1/4 Встановлюю програми. Це може тривати кілька хвилин."
export DEBIAN_FRONTEND=noninteractive
apt-get -o DPkg::Lock::Timeout=300 update -q
apt-get -o DPkg::Lock::Timeout=300 install -y -q ffmpeg python3-venv

# На сервері лише 1 ГБ пам'яті, тож додаємо файл підкачки.
if [ -z "$(swapon --noheadings --show)" ]; then
  fallocate -l 2G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile >/dev/null
  swapon /swapfile
  grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

echo "2/4 Копіюю бота."
id converter >/dev/null 2>&1 || useradd --system --create-home --home-dir "$APP" converter
rm -rf "$APP/bot"
cp -r "$SOURCE/bot" "$SOURCE/requirements.txt" "$APP/"

if [ ! -s "$APP/.env" ]; then
  printf 'Вставте токен від @BotFather і натисніть Enter (на екрані він не з'"'"'явиться): '
  stty -echo
  trap 'stty echo' EXIT
  IFS= read -r token
  stty echo
  echo
  # Відкидаємо зайве: приховане поле легко заповнити двічі.
  token=$(printf '%s' "$token" | grep -oE '[0-9]{8,}:[A-Za-z0-9_-]{35}' | head -n 1 || true)
  if [ -z "$token" ]; then
    echo "Це не схоже на токен. Скопіюйте його в @BotFather і запустіть скрипт ще раз."
    exit 1
  fi
  (umask 077; printf 'BOT_TOKEN=%s\n' "$token" > "$APP/.env")
fi
chown -R converter:converter "$APP"

echo "3/4 Встановлюю бібліотеки."
[ -d "$APP/.venv" ] || runuser -u converter -- python3 -m venv "$APP/.venv"
runuser -u converter -- "$APP/.venv/bin/pip" install -q -U -r "$APP/requirements.txt"

echo "4/4 Запускаю бота."
# Щоденний перезапуск оновлює yt-dlp: сайти часто змінюються.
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
  echo "Готово! Бот працює. Напишіть йому в Telegram."
else
  echo "Бот не запустився. Останні повідомлення:"
  journalctl -u ukrainian-converter -n 20 --no-pager
  exit 1
fi
