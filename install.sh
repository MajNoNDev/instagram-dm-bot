#!/bin/bash
set -e

INSTALL_DIR="/opt/instagram_dm_bot"
SERVICE_NAME="instagram-dm-bot"
BOT_USER="igbot"
LOG_DIR="/var/log/instagram_dm_bot"
TMP_DIR="/tmp/igbot_media"

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'

info()    { echo -e "${GREEN}[✓]${NC} $1"; }
warn()    { echo -e "${YELLOW}[!]${NC} $1"; }
error()   { echo -e "${RED}[✗]${NC} $1"; exit 1; }
ask()     { echo -e "${YELLOW}[?]${NC} $1"; }

echo ""
echo "══════════════════════════════════════════════"
echo "   Instagram DM → Telegram Bot — Installer"
echo "══════════════════════════════════════════════"
echo ""

[[ $EUID -ne 0 ]] && error "This script must be run with sudo."

info "Checking Python..."
if ! command -v python3 &>/dev/null; then
    warn "Python 3 was not found. Installing it..."
    apt-get update -qq && apt-get install -y python3 python3-pip python3-venv
fi
PYTHON_VER=$(python3 --version | awk '{print $2}')
info "Python $PYTHON_VER found"

PYTHON_MINOR=$(python3 -c "import sys; print(sys.version_info.minor)")
PYTHON_MAJOR=$(python3 -c "import sys; print(sys.version_info.major)")
if [[ $PYTHON_MAJOR -lt 3 ]] || [[ $PYTHON_MINOR -lt 10 ]]; then
    error "Python 3.10 or newer is required. Current version: $PYTHON_VER"
fi

info "Installing system dependencies..."
apt-get update -qq
apt-get install -y ffmpeg curl git sqlite3 2>/dev/null || warn "Some dependencies could not be installed."

if ! id "$BOT_USER" &>/dev/null; then
    useradd -r -s /bin/false -d "$INSTALL_DIR" "$BOT_USER"
    info "User $BOT_USER created"
fi

info "Copying application files to $INSTALL_DIR..."
mkdir -p "$INSTALL_DIR"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
rsync -a --exclude='.git' --exclude='venv' --exclude='__pycache__' \
      --exclude='*.pyc' --exclude='.env' \
      "$SCRIPT_DIR/" "$INSTALL_DIR/" 2>/dev/null || \
cp -r "$SCRIPT_DIR/." "$INSTALL_DIR/"

info "Creating the Python virtual environment..."
cd "$INSTALL_DIR"
python3 -m venv venv
venv/bin/pip install --upgrade pip -q
info "Installing Python packages..."
venv/bin/pip install -r requirements.txt -q
info "Python packages installed"

mkdir -p "$LOG_DIR" "$TMP_DIR"
chown -R "$BOT_USER:$BOT_USER" "$LOG_DIR" "$TMP_DIR"

echo ""
echo "──────────────────────────────────────────────"
echo "  Please enter the following information:"
echo "──────────────────────────────────────────────"

ask "Instagram username:"
read -r IG_USERNAME

ask "Instagram password:"
read -rs IG_PASSWORD; echo ""

ask "Telegram bot token (from BotFather):"
read -r TG_TOKEN

ask "Admin Telegram ID (numeric):"
read -r ADMIN_ID

ask "Telegram bot username (without @):"
read -r BOT_USERNAME

ask "Message mode [polling/realtime] (default: polling):"
read -r DM_MODE
DM_MODE=${DM_MODE:-polling}

cat > "$INSTALL_DIR/.env" <<EOF
INSTAGRAM_USERNAME=$IG_USERNAME
INSTAGRAM_PASSWORD=$IG_PASSWORD
TELEGRAM_BOT_TOKEN=$TG_TOKEN
ADMIN_TELEGRAM_ID=$ADMIN_ID
TELEGRAM_BOT_USERNAME=$BOT_USERNAME
DM_MODE=$DM_MODE
POLL_INTERVAL=60
MAX_FILE_SIZE_MB=50
TMP_DIR=$TMP_DIR
LOG_FILE=$LOG_DIR/bot.log
LOG_LEVEL=INFO
CHECK_FOLLOWER=false
EOF

chmod 600 "$INSTALL_DIR/.env"
info ".env file created"

echo ""
info "Logging in to Instagram and saving the session..."
cd "$INSTALL_DIR"
if ! INSTAGRAM_USERNAME="$IG_USERNAME" INSTAGRAM_PASSWORD="$IG_PASSWORD" \
     venv/bin/python setup_instagram.py; then
    echo ""
    warn "Instagram login failed."
    warn "After fixing the problem, run this command:"
    warn "  cd $INSTALL_DIR && sudo -u $BOT_USER venv/bin/python setup_instagram.py"
    echo ""
fi

chown -R "$BOT_USER:$BOT_USER" "$INSTALL_DIR"
chmod 700 "$INSTALL_DIR"
[[ -f "$INSTALL_DIR/session.json" ]] && chmod 600 "$INSTALL_DIR/session.json"

info "Installing the systemd service..."
sed "s|/opt/instagram_dm_bot|$INSTALL_DIR|g; s|User=igbot|User=$BOT_USER|g" \
    "$INSTALL_DIR/systemd/instagram-dm-bot.service" \
    > "/etc/systemd/system/${SERVICE_NAME}.service"

systemctl daemon-reload
systemctl enable "$SERVICE_NAME"

echo ""
info "Starting the service..."
systemctl start "$SERVICE_NAME" || warn "The service did not start. Check the logs."

sleep 3
systemctl is-active --quiet "$SERVICE_NAME" && \
    info "The service is running ✓" || \
    warn "The service did not start. Run: journalctl -u $SERVICE_NAME -n 50"

echo ""
echo "══════════════════════════════════════════════"
echo "  Installation complete!"
echo "══════════════════════════════════════════════"
echo ""
echo "Useful commands:"
echo "  Status:   systemctl status $SERVICE_NAME"
echo "  Logs:     journalctl -u $SERVICE_NAME -f"
echo "  Restart: systemctl restart $SERVICE_NAME"
echo "  Stop:    systemctl stop $SERVICE_NAME"
echo ""
echo "If Instagram login fails:"
echo "  cd $INSTALL_DIR && sudo -u $BOT_USER venv/bin/python setup_instagram.py"
echo ""
