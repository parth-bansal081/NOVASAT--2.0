import sys
import os
import subprocess
import time
import pyotp
import json
import socket
from datetime import datetime
from PyQt6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
                             QLabel, QLineEdit, QPushButton, QFrame, QSizePolicy, QGraphicsDropShadowEffect)
from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QThread, QPropertyAnimation, QEasingCurve
from PyQt6.QtGui import QColor, QPalette

# Futuristic Style Shared with main dashboard
BG_COLOR = "#0B0E14"
CYAN = "#00F2FF"
RED = "#FF0033"
GREEN = "#00FF41"
TEXT_MAIN = "#E5E7EB"

class USBWatcher(QThread):
    """
    Background thread to scan for a specific USB Hardware Token (Volume Serial Number).
    """
    token_detected = pyqtSignal(bool)

    def __init__(self, target_serial="A1B2-C3D4"):
        super().__init__()
        self.target_serial = target_serial.replace("-", "").upper()
        self.running = True

    def run(self):
        while self.running:
            try:
                # Command to get all Volume Serial Numbers on Windows
                cmd = 'powershell -Command "Get-CimInstance Win32_LogicalDisk | Select-Object VolumeSerialNumber"'
                output = subprocess.check_output(cmd, shell=True, stderr=subprocess.STDOUT).decode()
                
                # Check if our target serial exists in the output
                detected = self.target_serial in output.upper()
                self.token_detected.emit(detected)
            except Exception as e:
                print(f"[SECURITY] Hardware Token Scan Error: {e}")
                self.token_detected.emit(False)
            
            self.msleep(2000) # Check every 2 seconds

    def stop(self):
        self.running = False


class GroundStationAuth(QMainWindow):
    """
    Secure MFA Login for the NOVASAT Ground Station.
    Features:
    1. PyOTP (Google Authenticator)
    2. Physical Hardware Token (USB Serial Verification)
    3. Secure Handshake Signal
    """
    authenticated = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setWindowTitle("NOVASAT SECURE ACCESS")
        self.setFixedSize(400, 500)
        self.setStyleSheet(f"background-color: {BG_COLOR}; color: {TEXT_MAIN};")

        # Static Secret for Demo (In a real app, this would be encrypted in a vault)
        # Use pyotp.random_base32() to generate a new one if needed
        self.totp_secret = "JBSWY3DPEHPK3PXP" # Base32 Secret
        self.totp_engine = pyotp.TOTP(self.totp_secret)
        
        self.token_detected = False
        self.failed_attempts = 0
        self.is_locked = False

        self.init_ui()
        self.setup_mfa()

        # Start Hardware Watcher
        self.watcher = USBWatcher(target_serial="6CDE9611")
        self.watcher.token_detected.connect(self.update_hardware_status)
        self.watcher.start()

    def init_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(40, 40, 40, 40)
        layout.setSpacing(20)

        # 1. Header
        lbl_title = QLabel("MISSION CONTROL")
        lbl_title.setStyleSheet(f"color: {CYAN}; font-size: 24px; font-weight: bold; font-family: 'Orbitron', 'Consolas'; letter-spacing: 2px;")
        lbl_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(lbl_title)

        lbl_subtitle = QLabel("SECURE HANDSHAKE REQUIRED")
        lbl_subtitle.setStyleSheet(f"color: {TEXT_MAIN}; font-size: 10px; font-weight: bold;")
        lbl_subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(lbl_subtitle)

        # Spacer
        layout.addSpacing(20)

        # 2. Hardware Token Indicator
        self.hw_panel = QFrame()
        self.hw_panel.setStyleSheet(f"border: 1px solid #333; border-radius: 5px; background-color: rgba(255, 255, 255, 0.05);")
        hw_layout = QHBoxLayout(self.hw_panel)
        
        self.lbl_hw_icon = QLabel("🔒")
        self.lbl_hw_icon.setStyleSheet("font-size: 18px;")
        hw_layout.addWidget(self.lbl_hw_icon)

        self.lbl_hw_status = QLabel("WAITING FOR HARDWARE TOKEN...")
        self.lbl_hw_status.setStyleSheet("color: #777; font-size: 11px; font-weight: bold;")
        hw_layout.addWidget(self.lbl_hw_status, 1)

        layout.addWidget(self.hw_panel)

        # 3. TOTP Input
        layout.addSpacing(10)
        lbl_mfa = QLabel("MULTI-FACTOR AUTHENTICATION")
        lbl_mfa.setStyleSheet("color: #777; font-size: 10px; font-weight: bold;")
        layout.addWidget(lbl_mfa)

        self.txt_mfa = QLineEdit()
        self.txt_mfa.setPlaceholderText("Enter 6-Digit Code")
        self.txt_mfa.setMaxLength(6)
        self.txt_mfa.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.txt_mfa.setStyleSheet(f"""
            QLineEdit {{
                background-color: #111;
                border: 1px solid #333;
                border-radius: 4px;
                padding: 10px;
                font-size: 18px;
                font-family: 'Consolas';
                color: {CYAN};
            }}
            QLineEdit:focus {{
                border: 1px solid {CYAN};
            }}
        """)
        layout.addWidget(self.txt_mfa)

        # 4. Error Message
        self.lbl_error = QLabel("")
        self.lbl_error.setStyleSheet(f"color: {RED}; font-size: 10px; font-weight: bold;")
        self.lbl_error.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.lbl_error)

        # 5. Unlock Button
        self.btn_unlock = QPushButton("AUTHENTICATE")
        self.btn_unlock.setEnabled(False) # Disabled until USB detected
        self.btn_unlock.setStyleSheet(f"""
            QPushButton {{
                background-color: #1A1A1A;
                color: #555;
                border: 1px solid #333;
                border-radius: 4px;
                padding: 15px;
                font-weight: bold;
                font-size: 14px;
            }}
            QPushButton:enabled {{
                background-color: {CYAN};
                color: {BG_COLOR};
                border: none;
            }}
            QPushButton:hover {{
                background-color: #00D2FF;
            }}
        """)
        self.btn_unlock.clicked.connect(self.verify_mfa)
        layout.addWidget(self.btn_unlock)

        # 6. GLOW EFFECT ON HEADER
        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(20)
        shadow.setColor(QColor(CYAN))
        shadow.setOffset(0, 0)
        lbl_mfa.setGraphicsEffect(shadow)

        layout.addStretch()

        # 7. PULSING SCAN ANIMATION
        self.pulse_anim = QPropertyAnimation(self.lbl_hw_icon, b"windowOpacity")
        self.pulse_anim.setDuration(1000)
        self.pulse_anim.setStartValue(1.0)
        self.pulse_anim.setEndValue(0.4)
        self.pulse_anim.setLoopCount(-1)
        self.pulse_anim.start()

    def setup_mfa(self):
        """Prints the setup link for Google Authenticator."""
        print("="*60)
        print("  NOVASAT MFA SETUP SEQUENCE")
        print("="*60)
        otp_link = self.totp_engine.provisioning_uri(name="GroundControl", issuer_name="NOVASAT_2.0")
        print(f"1. Open Google Authenticator")
        print(f"2. Add a new account -> Enter a setup key")
        print(f"3. Name: NOVASAT 2.0")
        print(f"4. Key: {self.totp_secret}")
        print(f"OR Scan this Link (if your app supports it):")
        print(f"{otp_link}")
        print("="*60)

    def update_hardware_status(self, detected):
        self.token_detected = detected
        if detected:
            self.lbl_hw_status.setText("HARDWARE TOKEN IDENTIFIED")
            self.lbl_hw_status.setStyleSheet(f"color: {GREEN}; font-size: 11px; font-weight: bold;")
            self.lbl_hw_icon.setText("🔓")
            self.hw_panel.setStyleSheet(f"border: 1px solid {GREEN}; border-radius: 5px; background-color: rgba(0, 255, 65, 0.05);")
            self.btn_unlock.setEnabled(True)
        else:
            self.lbl_hw_status.setText("WAITING FOR HARDWARE TOKEN...")
            self.lbl_hw_status.setStyleSheet("color: #777; font-size: 11px; font-weight: bold;")
            self.lbl_hw_icon.setText("🔒")
            self.hw_panel.setStyleSheet(f"border: 1px solid #333; border-radius: 5px; background-color: rgba(255, 255, 255, 0.05);")
            self.btn_unlock.setEnabled(False)

    def verify_mfa(self):
        if self.is_locked:
            return

        code = self.txt_mfa.text().strip()
        if self.totp_engine.verify(code):
            self.lbl_error.setText("AUTHENTICATED. WELCOME COMMANDER.")
            self.lbl_error.setStyleSheet(f"color: {GREEN}; font-weight: bold;")
            self.log_security_event("SUCCESS", "MFA Verification Passed")
            QTimer.singleShot(1000, self.authenticated.emit)
        else:
            self.failed_attempts += 1
            remaining = 3 - self.failed_attempts
            
            if self.failed_attempts >= 3:
                self.trigger_lockdown()
            else:
                self.lbl_error.setText(f"INVALID CODE. {remaining} ATTEMPTS REMAINING.")
                self.lbl_error.setStyleSheet(f"color: {RED}; font-weight: bold;")
                self.txt_mfa.clear()
                self.log_security_event("FAILURE", f"MFA Attempt {self.failed_attempts} failed")

    def trigger_lockdown(self):
        """Emergency Security Lockdown Protocol."""
        self.is_locked = True
        self.lbl_error.setText("!!! SECURITY LOCKDOWN: SYSTEM FROZEN !!!")
        self.lbl_error.setStyleSheet(f"color: {RED}; font-size: 14px; font-weight: bold;")
        self.btn_unlock.setEnabled(False)
        self.txt_mfa.setEnabled(False)
        self.txt_mfa.setStyleSheet("background-color: #300; border: 2px solid #f00; color: #f00;")
        
        # 1. Audit Log
        self.log_security_event("CRITICAL", "Three consecutive MFA failures. Triggering remote lockdown.")
        
        # 2. Send UDP Lockdown Signal to Pi (Port 4211)
        lockdown_pkt = {
            "CMD": "LOCKDOWN_REMOTE",
            "status": "ACTIVE",
            "reason": "MFA_BRUTE_FORCE_PROTECTION",
            "timestamp": time.time()
        }
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.sendto(json.dumps(lockdown_pkt).encode(), ("127.0.0.1", 4211)) # Assuming Pi/Local for this demo
            sock.close()
            print("[SECURITY] Remote Lockdown Signal Dispatched to Pi.")
        except Exception as e:
            print(f"[ERROR] Failed to send lockdown signal: {e}")

    def log_security_event(self, level, message):
        """Appends security events to security_audit.log."""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        log_entry = f"[{timestamp}] [{level}] {message}\n"
        try:
            with open("security_audit.log", "a") as f:
                f.write(log_entry)
        except Exception as e:
            print(f"[ERROR] Logging failed: {e}")

    def closeEvent(self, event):
        self.watcher.stop()
        self.watcher.wait()
        super().closeEvent(event)
