#!/bin/bash
# ============================================================
#  NOVASAT 2.0 — Raspberry Pi Setup Script
#  Run this ONCE on the Pi after copying the project files.
#  Usage: bash install_pi.sh
# ============================================================

set -e  # Exit on any error

PI_PROJECT_DIR="/home/bansal/pi_flight_software"
SERVICE_NAME="novasat"
SERVICE_FILE="$PI_PROJECT_DIR/novasat.service"
LOG_FILE="/var/log/novasat.log"

echo "=============================================="
echo "  NOVASAT 2.0 — Pi Setup Script"
echo "=============================================="

# ── 1. System update ───────────────────────────────────────
echo ""
echo "[1/6] Updating package lists..."
sudo apt-get update -y

# ── 2. Install system dependencies ──────────────────────────
echo ""
echo "[2/6] Installing system dependencies..."
sudo apt-get install -y python3-pip python3-venv libatlas-base-dev libopencv-dev

# ── 3. Setup Virtual Environment & Install packages ─────────
echo ""
echo "[3/6] Setting up virtual environment and installing dependencies..."
python3 -m venv "$PI_PROJECT_DIR/venv"
"$PI_PROJECT_DIR/venv/bin/pip" install --upgrade pip
"$PI_PROJECT_DIR/venv/bin/pip" install -r "$PI_PROJECT_DIR/pi_requirements.txt"

# ── 4. Create log file with correct permissions ────────────
echo ""
echo "[4/6] Setting up log file at $LOG_FILE..."
sudo touch "$LOG_FILE"
sudo chown bansal:bansal "$LOG_FILE"

# ── 5. Register systemd service ────────────────────────────
echo ""
echo "[5/6] Installing systemd service..."
sudo cp "$SERVICE_FILE" /etc/systemd/system/${SERVICE_NAME}.service
sudo systemctl daemon-reload
sudo systemctl enable "$SERVICE_NAME"

# ── 6. Start service ───────────────────────────────────────
echo ""
echo "[6/6] Starting NOVASAT service now..."
sudo systemctl start "$SERVICE_NAME"

# ── Status check ───────────────────────────────────────────
echo ""
echo "=============================================="
echo "  Service Status:"
echo "=============================================="
sudo systemctl status "$SERVICE_NAME" --no-pager

echo ""
echo "=============================================="
echo "  Setup Complete! Useful commands:"
echo "  View live logs : sudo journalctl -u novasat -f"
echo "  Stop service   : sudo systemctl stop novasat"
echo "  Restart service: sudo systemctl restart novasat"
echo "  Disable on boot: sudo systemctl disable novasat"
echo "=============================================="
