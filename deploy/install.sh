#!/usr/bin/env bash
# ติดตั้งบอทเป็น systemd service บน Ubuntu/Debian
# ใช้หลังจากคัดลอกไฟล์โปรเจกต์ไปที่ /opt/yt-notifier แล้ว
#   sudo bash deploy/install.sh

set -euo pipefail

APP_DIR="${APP_DIR:-/opt/yt-notifier}"
SERVICE_NAME="${SERVICE_NAME:-yt-notifier}"
RUN_USER="${RUN_USER:-ytbot}"

if [ "$(id -u)" -ne 0 ]; then
  echo "ต้องรันด้วย sudo: sudo bash deploy/install.sh"
  exit 1
fi

if [ ! -f "$APP_DIR/bot.py" ]; then
  echo "ไม่พบ $APP_DIR/bot.py — คัดลอกไฟล์โปรเจกต์ไปที่ $APP_DIR ก่อน"
  exit 1
fi

echo "==> ติดตั้งแพ็กเกจที่จำเป็น"
apt-get update
apt-get install -y python3 python3-venv python3-pip ca-certificates

echo "==> สร้างผู้ใช้ระบบ $RUN_USER"
if ! id -u "$RUN_USER" >/dev/null 2>&1; then
  useradd --system --home "$APP_DIR" --shell /usr/sbin/nologin "$RUN_USER"
fi

chown -R "$RUN_USER:$RUN_USER" "$APP_DIR"

echo "==> สร้าง virtual environment"
if [ ! -x "$APP_DIR/.venv/bin/python" ]; then
  sudo -u "$RUN_USER" python3 -m venv "$APP_DIR/.venv"
fi
sudo -u "$RUN_USER" "$APP_DIR/.venv/bin/pip" install --upgrade pip
sudo -u "$RUN_USER" "$APP_DIR/.venv/bin/pip" install -r "$APP_DIR/requirements.txt"

if [ ! -f "$APP_DIR/.env" ]; then
  cp "$APP_DIR/.env.example" "$APP_DIR/.env"
  chown "$RUN_USER:$RUN_USER" "$APP_DIR/.env"
  echo "!! สร้าง .env ให้แล้ว — ใส่ DISCORD_TOKEN ด้วย: sudo -u $RUN_USER nano $APP_DIR/.env"
fi
chmod 600 "$APP_DIR/.env" || true

echo "==> ติดตั้ง systemd service"
sed "s|/opt/yt-notifier|$APP_DIR|g; s|User=ytbot|User=$RUN_USER|g; s|Group=ytbot|Group=$RUN_USER|g" \
  "$APP_DIR/deploy/yt-notifier.service" > "/etc/systemd/system/$SERVICE_NAME.service"

systemctl daemon-reload
systemctl enable "$SERVICE_NAME"

if grep -q '^DISCORD_TOKEN=.\+' "$APP_DIR/.env"; then
  systemctl restart "$SERVICE_NAME"
  sleep 3
  systemctl --no-pager --lines=15 status "$SERVICE_NAME" || true
  echo
  echo "ดู log แบบสด: journalctl -u $SERVICE_NAME -f"
else
  echo
  echo "ยังไม่ได้ใส่ DISCORD_TOKEN — ใส่ให้เสร็จแล้วรัน:"
  echo "  sudo systemctl restart $SERVICE_NAME"
fi

echo
echo "เสร็จสิ้น | คำสั่งที่ใช้บ่อย:"
echo "  sudo systemctl status  $SERVICE_NAME"
echo "  sudo systemctl restart $SERVICE_NAME"
echo "  sudo systemctl stop    $SERVICE_NAME"
echo "  journalctl -u $SERVICE_NAME -f"
