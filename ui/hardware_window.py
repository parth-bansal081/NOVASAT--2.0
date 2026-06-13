from utils.environment import EnvironmentManager
import os
import math
import time
import numpy as np
import cv2
import re
import urllib.request
import json
import threading
import serial
import hmac
import hashlib
import queue
from pi_flight_software.sensor_fusion_ai import SensorFusionAI

# --- STEALTH IDENTITY CONFIG ---
SECURE_UUID = "8f2a6c9d-1b4e-4f3b-9a8c-7d5e3f1a2b4c"
SECRET_KEY  = "NOVASAT_STEALTH_2026_SECRET"

# Master UUID from Pi 
MASTER_UUID = "e4d3c2b1-a0b9-4f8e-bd7c-6d5e4f3a2b1c"

# Force software rendering for Driver Safety
os.environ["QT_QUICK_BACKEND"] = "software"
os.environ["QSG_RHI_BACKEND"] = "software"

from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
                             QLabel, QFrame, QPushButton, QProgressBar, QGridLayout,
                             QPlainTextEdit, QStatusBar, QDockWidget, QLineEdit, QFormLayout,
                             QGroupBox, QStackedWidget, QSizePolicy, QDialog, QSpinBox, 
                             QGraphicsDropShadowEffect, QGraphicsEllipseItem, QListWidget, QListWidgetItem, QDial, QSlider, QMessageBox, QGraphicsOpacityEffect) # Added QGraphicsOpacityEffect
from PyQt6.QtCore import Qt, pyqtSignal, QTimer, QPointF, QThread, pyqtSlot, QPropertyAnimation, QSequentialAnimationGroup, QRect
from PyQt6.QtGui import QFont, QColor, QPainter, QPen, QBrush, QAction, QImage, QPixmap, QRadialGradient, QPainterPath, QLinearGradient
from datetime import datetime
import socket
import pyqtgraph as pg
import pyqtgraph.opengl as gl
from .custom_model import CustomSatModel # Import Custom Model
import collections
from utils.dsp import KalmanFilter, calculate_rf_quality
import csv
import json
from utils.weather import WeatherService
from .auth_window import USBWatcher # Session Security Link

# --- DATA FIREWALL ---
HARDWARE_ACTIVE = False # Strict Mock Data Filter


class MissionLogger:
    def __init__(self):
        self.mode = "PREFLIGHT"
        self.file = None
        self.writer = None
        self.start_time = time.time()
        self.counter = 0
        
        # Directories
        self.dirs = {
            "PREFLIGHT": "data/preflight",
            "ACTIVE": "data/active_mission"
        }
        for d in self.dirs.values():
            os.makedirs(d, exist_ok=True)
            
    def start_preflight(self):
        self.close()
        self.mode = "PREFLIGHT"
        ts = time.strftime("%Y%m%d_%H%M%S")
        path = f"{self.dirs['PREFLIGHT']}/preflight_calib_{ts}.csv"
        self.file = open(path, 'w', newline='')
        self.writer = csv.writer(self.file)
        # Header (Noise Focus)
        self.writer.writerow(['timestamp', 'temp', 'acc_noise', 'gps_locked'])
        print(f"[LOGGER] PREFLIGHT LOG STARTED: {path}")
        
    def start_active(self, weather_summary):
        self.close()
        self.mode = "ACTIVE"
        ts = time.strftime("%Y%m%d_%H%M%S")
        path = f"{self.dirs['ACTIVE']}/active_flight_{ts}.csv"
        self.file = open(path, 'w', newline='')
        self.writer = csv.writer(self.file)
        
        # Metadata Header
        self.writer.writerow(['# ACTIVE MISSION LOG'])
        self.writer.writerow([f"# WEATHER BASELINE: {weather_summary}"])
        self.writer.writerow(['timestamp', 'met', 'g_force', 'velocity', 'pitch', 'pressure', 'fail_prob', 'delta_pitch', 'waste_factor'])
        print(f"[LOGGER] ACTIVE FLIGHT LOG STARTED: {path}")

    def log(self, packet, met=0, prob=0, delta_pitch=0.0, waste=0.0):
        if not self.file: return
        
        self.counter += 1
        ts = packet.get('timestamp', time.time())
        
        if self.mode == "PREFLIGHT":
            # 5Hz (Every 10th packet of 50Hz)
            if self.counter % 10 == 0:
                temp = packet.get('temp', 0)
                # Noise Estimate (from Accel Mag)
                acc = packet.get('accel', {'x':0, 'y':0, 'z':0})
                noise = math.sqrt(acc['x']**2 + acc['y']**2 + acc['z']**2)
                gps = 1 if packet.get('lat', 0) != 0 else 0
                self.writer.writerow([f"{ts:.3f}", f"{temp:.1f}", f"{noise:.3f}", gps])
                
        elif self.mode == "ACTIVE":
            # 50Hz (Every packet)
            # G-Force (MARTIAN GRAVITY = 3.72)
            acc = packet.get('accel', {'x':0, 'y':0, 'z':0})
            g = math.sqrt(acc['x']**2 + acc['y']**2 + acc['z']**2) / 3.72
            
            # Extract Fused/Sim Data via 'telemetry' key if available, else raw
            telem = packet.get('telemetry', {}) # Usually injected by HW Manager logic
            vel = packet.get('vel', 0) # Often top level if flattened, or in telem
            if 'vel' in telem: vel = telem['vel']
            
            p = -packet.get('pitch', 0)
            press = packet.get('pressure', 0) 
            
            self.writer.writerow([f"{ts:.3f}", f"{met:.1f}", f"{g:.2f}", f"{vel:.1f}", f"{p:.1f}", f"{press:.0f}", f"{prob:.1f}", f"{delta_pitch:.2f}", f"{waste:.1f}"])

    def close(self):
        if self.file:
            self.file.close()
            self.file = None

# --- HIGH-FIDELITY WIDGETS ---

class CircularGauge(QWidget):
    def __init__(self, label="PARAM", unit="", min_val=0, max_val=100, color="#00F2FF"):
        super().__init__()
        self.label = label
        self.unit = unit
        self.min_val = min_val
        self.max_val = max_val
        self.color = QColor(color)
        self.value = min_val
        self.setFixedSize(100, 100)
        
    def set_value(self, val):
        self.value = max(self.min_val, min(self.max_val, val))
        self.update()
        
    def paintEvent(self, event):
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            
            # Background Circle
            pen = QPen(QColor(40, 40, 40), 6)
            painter.setPen(pen)
            painter.drawArc(10, 10, 80, 80, -30 * 16, 240 * 16)
            
            # Active Arc
            span = int(((self.value - self.min_val) / (self.max_val - self.min_val)) * 240)
            pen.setColor(self.color)
            painter.setPen(pen)
            painter.drawArc(10, 10, 80, 80, (210 - span) * 16, span * 16)
            
            # Text
            painter.setPen(QColor(255, 255, 255))
            painter.setFont(QFont("Consolas", 12, QFont.Weight.Bold))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, f"{self.value:.1f}\n{self.unit}")
            
            painter.setFont(QFont("Orbitron", 8))
            painter.setPen(QColor(self.color))
            painter.drawText(QRect(0, 80, 100, 20), Qt.AlignmentFlag.AlignCenter, str(self.label))
        finally:
            painter.end()

class BatteryWidget(QWidget):
    def __init__(self, color="#00FF41"):
        super().__init__()
        self.percentage = 0
        self.color = QColor(color)
        self.setFixedSize(40, 25)
        
        # Pulsing Animation
        self.opacity = 1.0
        self.anim = QPropertyAnimation(self, b"windowOpacity")
        self.anim.setDuration(1000)
        self.anim.setStartValue(1.0)
        self.anim.setEndValue(0.4)
        self.anim.setLoopCount(-1)
        self.anim.setKeyValueAt(0.5, 0.4)
        
    def set_level(self, voltage):
        # 3.0V (0%) to 4.2V (100%) mapping
        self.percentage = int(max(0, min(100, ((voltage - 3.0) / 1.2) * 100)))
        if self.percentage < 20: 
            self.color = QColor("#FF0033") # Red
            if not self.anim.state() == QPropertyAnimation.State.Running: self.anim.start()
        else: 
            self.color = QColor("#00FF41") # Green
            self.anim.stop()
            self.setWindowOpacity(1.0)
        self.update()
        
    def paintEvent(self, event):
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            
            # Shell
            painter.setPen(QPen(QColor(100, 100, 100), 2))
            painter.drawRect(2, 4, 32, 16)
            painter.drawRect(34, 8, 3, 8) # Tip
            
            # Fill
            fill_w = int(self.percentage * 28 / 100)
            painter.fillRect(4, 6, fill_w, 12, QBrush(self.color))
        finally:
            painter.end()

class RadarPulseEffect(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.radius = 10
        self.opacity = 0.5
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._animate)
        self.timer.start(50)
        self.setVisible(True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def _animate(self):
        self.radius += 2
        self.opacity -= 0.02
        if self.radius > 60:
            self.radius = 20
            self.opacity = 0.5
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            color = QColor(0, 242, 255, int(self.opacity * 255))
            painter.setPen(QPen(color, 2))
            painter.drawEllipse(self.rect().center(), self.radius, self.radius)
        finally:
            painter.end()

# --- WORKER THREAD ---
# --- WORKER THREADS ---

class VoiceEngine(QThread):
    """
    Asynchronous Mission-Control TTS Engine.
    Uses the ElevenLabs Python SDK (v1+) with a message queue so that
    multiple alerts are serialised and never overlap.
    """
    ELEVEN_API_KEY = "8a1fd7c9416787946c803addbbd4e5c70bfa236b26df26f0dceafd6992d29536"
    VOICE_ID       = "JBFqnCBsd6RMkjVDRZzb"  # Adam – Mission Control
    MODEL_ID       = "eleven_multilingual_v2"

    def __init__(self):
        super().__init__()
        self.msg_queue = queue.Queue()
        self.running   = True
        self._client   = None   # Lazy-init inside thread

    def speak(self, text: str):
        """Queue a message for async playback – never blocks the GUI."""
        self.msg_queue.put(text)

    def run(self):
        print("[VOICE] ElevenLabs Voice Engine active.")
        try:
            from elevenlabs.client import ElevenLabs
            from elevenlabs.play   import play as el_play
            self._client = ElevenLabs(api_key=self.ELEVEN_API_KEY)
            print("[VOICE] ElevenLabs SDK loaded successfully.")
        except ImportError:
            print("[VOICE] 'elevenlabs' package not found. Install: pip install elevenlabs")
            return
        except Exception as e:
            print(f"[VOICE] SDK init error: {e}")
            return

        while self.running:
            try:
                try:
                    msg = self.msg_queue.get(timeout=0.2)
                except queue.Empty:
                    continue

                print(f"[VOICE] Speaking: {msg}")
                audio = self._client.text_to_speech.convert(
                    text=msg,
                    voice_id=self.VOICE_ID,
                    model_id=self.MODEL_ID
                )
                el_play(audio)

            except Exception as e:
                print(f"[VOICE] Playback error: {e}")


class HardwareListenerThread(QThread):
    packet_received = pyqtSignal(dict)
    connection_status = pyqtSignal(bool)
    error_occurred = pyqtSignal(str) # NEW
    
    def __init__(self):
        super().__init__()
        self.running = True
        self.last_packet_time = 0
        self.connected = False
        self.sock = None # Initialize
        
    def feed_packet(self, raw_str, ip="0.0.0.0"):
        """Called externally by main.py bridge — no socket bind needed here."""
        self.process_datagram(raw_str, ip)

    def run(self):
        # NOTE: Socket bind removed — SwarmTelemetryReceiver owns port 4210.
        # Data is pushed to us via feed_packet() from main.py.
        print("[UDP] HardwareListenerThread: passthrough mode (data fed via bridge)")
        while self.running:
            if time.time() - self.last_packet_time > 3.0:
                if self.connected:
                    self.connected = False
                    self.connection_status.emit(False)
            self.msleep(100)
    
    def stop(self):
        self.running = False
        try:
            if self.sock: self.sock.close()
        except:
             pass
        self.wait()
    
    def process_datagram(self, raw_data, ip=None):
        if not raw_data:
            return
        
        try:
            # Support for Signed Protocol: UUID|JSON|HMAC
            if "|" in raw_data:
                parts = raw_data.split("|")
                if len(parts) == 3:
                    uuid_header, payload_json, signature = parts
                    
                    # Strict UUID Routing Table
                    routing = {
                        "e4d3c2b1-a0b9-4f8e-bd7c-6d5e4f3a2b1c": 1, # MASTER_UUID
                        "8f2a6c9d-1b4e-4f3b-9a8c-7d5e3f1a2b4c": 1, # SECURE_UUID (ESP32 Master)
                        "7f9b5a2c-8d4e-4f3b-ac8d-7d5e3f1a2b4c": 2, # Worker 1
                        "3b8d1b6a-0b3b-4b1a-9c1a-1a2b3c4d5e6f": 3, # Worker 2
                        "a9c1e2b3-d4f5-4a6b-8c7d-9e0f1a2b3c4d": 4  # Worker 3
                    }
                    
                    if uuid_header in routing:
                        raw_data = payload_json
                        # Store targeted ID for consistent override
                        self._force_id = routing[uuid_header]
                    else:
                        print(f"[UDP] REJECTED: Unknown UUID {uuid_header}")
                        return

            # 1. JSON Parsing
            if raw_data.strip().startswith('{'):
                flat_data = json.loads(raw_data)
                
                # New: Unified Master Packet Mapping (Nested 'hw' block)
                node_id = flat_data.get('id', flat_data.get('node_id', 0))
                
                # Apply forced routing if UUID-based, else attempt numeric resolution
                if hasattr(self, '_force_id'):
                    node_id = self._force_id
                    delattr(self, '_force_id') # Consume for this packet
                elif node_id == "PiMaster-01" or (isinstance(node_id, str) and node_id in ["e4d3c2b1-a0b9-4f8e-bd7c-6d5e4f3a2b1c", "8f2a6c9d-1b4e-4f3b-9a8c-7d5e3f1a2b4c"]):
                    node_id = 1 
                      
                hw_block = flat_data.get('hw', {})
                telem_source = hw_block.get('telemetry', {})
                kin_source = hw_block.get('kinematics', {})
                env_source = hw_block.get('env', {})
                pow_source = hw_block.get('pow', {})
                
                # Kinematic Fallback for Visualizer (Calculate Roll/Pitch from Gravity if missing)
                ax = kin_source.get('ax', telem_source.get('ax', 0.0))
                ay = kin_source.get('ay', telem_source.get('ay', 0.0))
                az = kin_source.get('az', telem_source.get('az', 1.0))
                
                roll = telem_source.get('r', telem_source.get('roll', telem_source.get('roll_deg')))
                pitch = telem_source.get('p', telem_source.get('pitch', telem_source.get('pitch_deg')))
                yaw = telem_source.get('y', telem_source.get('yaw', telem_source.get('yaw_deg', 0.0)))
                
                if roll is None or pitch is None:
                    # aerospace Euler derivation
                    if az == 0: az = 0.001
                    roll = math.degrees(math.atan2(ay, az))
                    pitch = math.degrees(math.atan2(-ax, math.sqrt(ay*ay + az*az)))
                
                # Standardized Mapping
                packet = {
                    'node_id': node_id,
                    'hw': {
                        'telemetry': {
                            'roll': roll,
                            'pitch': pitch,
                            'yaw': yaw,
                            'status': flat_data.get('status', 'ACTIVE'),
                            'time': time.time()
                        },
                        'gyro': {
                            'x': telem_source.get('gx', 0.0),
                            'y': telem_source.get('gy', 0.0),
                            'z': telem_source.get('gz', 0.0)
                        },
                        'accel': {
                            'x': ax, 'y': ay, 'z': az
                        },
                        'env': {
                            'mpu_temp': env_source.get('mpu_temp', env_source.get('temp', 0.0)),
                            'pressure': env_source.get('pressure', env_source.get('press', 1013.25)),
                            'humidity': env_source.get('humidity', env_source.get('hum', 0.0)),
                            'dist': env_source.get('dist', env_source.get('distance', 400)),
                            'prox': env_source.get('prox', 1), # HW-201
                            'flame': env_source.get('flame', 1), # Flame Sensor (Digital)
                            'rssi': env_source.get('rssi', -99)
                        },
                        'pow': {
                            'v_bus': pow_source.get('v_bus', env_source.get('voltage', 0.0)),
                            'i_bus': pow_source.get('i_bus', 0.0),
                            'p_bus': pow_source.get('p_bus', 0.0)
                        }
                    },
                    'relayed_by': flat_data.get('relayed_by', ''),
                    'rf_quality': calculate_rf_quality(env_source.get('rssi', -99))
                }
                
                # Relay to Main UI
                self.packet_received.emit(packet)
                self.last_packet_time = time.time()
                
                if not self.connected:
                    self.connected = True
                    self.connection_status.emit(True)
                return
                 
            # 2. Strict CSV Parsing (16 Fields - Updated Protocol)
            # Protocol: ROLL,PITCH,YAW,AX,AY,AZ, TEMP_B, PRESS, ALT, HUM, GAS, FLAME, DIST, VOLT, VEL, Q, MAX_Q
            # Note: Removed MPU Temp (Index 6) to avoid confusion. BME Temp is now Index 6.
            parts = [float(x) for x in raw_data.split(',') if x.strip()]
           
            if len(parts) >= 14: # Minimum length check (up to VOLT)
                # Correct Data Mapping
                packet = {
                    'hw': {
                        'telemetry': {
                            'roll': -parts[0],
                            'pitch': -parts[1],
                            'yaw': parts[2],
                            'status': 'ACTIVE',
                            'time': time.time()
                        },
                        'accel': {'x': parts[3], 'y': parts[4], 'z': parts[5]},
                        'env': {
                            'temp': parts[6], # BME Temp (Index 6)
                            'pressure': parts[7], # Pressure (Index 7)
                            'alt': parts[8],      # Altitude (Index 8) - ADDED
                            'humid': parts[9],    # Humidity (Index 9)
                            'gas': parts[10],     # MQ135 (Index 10)
                            'flame': parts[11],   # Flame (Index 11)
                            'dist': parts[12],    # Distance (Index 12)
                            'moisture': 0,        # Undefined in CSV
                            'voltage': parts[13]  # Voltage (Index 13)
                        }
                    },
                    'source': 'UDP_CSV',
                    'ip': ip,
                    'prox': {
                        'front': parts[12],
                        'left': 200, # Default Clear
                        'right': 200
                    }
                }
               
                # Physics Overrides from Firmware (if present)
                # Index 14=VEL, 15=Q, 16=MAX_Q, 17=FLAME_DIG
                if len(parts) >= 17:
                    packet['hw']['physics'] = {
                        'vel': parts[14],
                        'q': parts[15],
                        'max_q': parts[16]
                    }    
                    
                if len(parts) >= 18:
                    packet['hw']['env']['flame_dig'] = parts[17]
                    
                if len(parts) >= 19:
                    # HW-201 (Index 18). 0 = DETECTED -> Distance 10cm. 1 = CLEAR -> Distance 200cm.
                    hw201_val = parts[18]
                    dist_left = 10 if hw201_val == '0' else 200
                    if 'prox' not in packet: packet['prox'] = {}
                    packet['prox']['left'] = dist_left
                
                # MPU Temp (Index 19) - Backup
                if len(parts) >= 20:
                    try:
                        packet['hw']['env']['mpu_temp'] = float(parts[19])
                    except:
                        packet['hw']['env']['mpu_temp'] = float('nan')
                        
                self.packet_received.emit(packet)
                self.last_packet_time = time.time()
               
                if not self.connected:
                    self.connected = True
                    self.connection_status.emit(True)
            else:
                print(f"[UDP_DEBUG] Partial Packet: {len(parts)} fields. Raw: {raw_data[:50]}")
                
        except Exception as e:
            print(f"[UDP_ERROR] Parse Exception: {e}")
            import traceback
            traceback.print_exc()
            pass

class SerialListenerThread(QThread):
    """
    Robust Serial Listener for Hardware-in-the-Loop (HIL)
    Auto-reconnects and handles disconnections gracefully.
    """
    packet_received = pyqtSignal(dict)
    connection_status = pyqtSignal(bool)
    
    def __init__(self, port='COM9', baud=115200):
        super().__init__()
        self.port = port
        self.baud = baud
        self.running = True
        self.connected = False
        
    def run(self):
        print(f"[SERIAL] STARTING THREAD ON {self.port}...")
        while self.running:
            try:
                # Context Manager ensures close on exit
                with serial.Serial(self.port, self.baud, timeout=1) as ser:
                    print(f"[SERIAL] CONNECTED TO {self.port}")
                    self.connection_status.emit(True)
                    self.connected = True
                    
                    while self.running:
                        try:
                            # Read line (blocking with timeout)
                            line = ser.readline()
                            if line:
                                raw = line.decode('utf-8', errors='ignore').strip()
                                if raw: self.process_line(raw)
                        except serial.SerialException:
                            print("[SERIAL] DISCONNECTED via Exception")
                            break # Break inner loop, trigger reconnect outer loop
                            
            except serial.SerialException:
                # Port not found or busy
                if self.connected: 
                    print(f"[SERIAL] LOST CONNECTION TO {self.port}")
                    self.connection_status.emit(False)
                    self.connected = False
                self.sleep(2) # Wait before retry
            except Exception as e:
                print(f"[SERIAL] UNEXPECTED ERROR: {e}")
                self.sleep(2)
                
    def process_line(self, raw_data):
        # Reuse logic? Or simple JSON parse
        try:
            if raw_data.startswith('{'):
                packet = json.loads(raw_data)
                self.packet_received.emit(packet)
            else:
                # CSV logic if needed, but Serial is usually JSON now
                pass
        except:
             pass

    def stop(self):
        self.running = False
        self.wait()

class TelemetryWorker(QThread):
    """
    Unified Telemetry Receiver (UDP + Serial).
    Handles ESP32-CAM data streams with automatic failover.
    """
    data_received = pyqtSignal(dict)
    connection_status = pyqtSignal(bool)
    
    def __init__(self, serial_port='COM9', baud_rate=115200, udp_port=8080):
        super().__init__()
        self.serial_port = serial_port
        self.baud_rate = baud_rate
        self.udp_port = udp_port
        self.running = True
        self.serial_conn = None
        self.udp_sock = None
        
    def run(self):
        print(f"[Worker] Starting Telemetry Receiver (UDP:{self.udp_port} / Serial:{self.serial_port})...")
        
        # 1. Setup UDP (Non-Blocking)
        try:
            self.udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.udp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.udp_sock.bind(("0.0.0.0", self.udp_port))
            self.udp_sock.setblocking(False)
            print(f"[Worker] UDP Listener Active on {self.udp_port}")
        except Exception as e:
            print(f"[Worker] UDP Bind Fail: {e}")
            self.udp_sock = None # Disable UDP if bind failed
            
        # 2. Main Loop
        while self.running:
            got_data = False
            
            # --- A. SERIAL HANDLING ---
            if self.serial_conn is None:
                try:
                    self.serial_conn = serial.Serial(self.serial_port, self.baud_rate, timeout=0.1)
                    print(f"[Worker] Serial Opened: {self.serial_port}")
                    self.connection_status.emit(True)
                except serial.SerialException:
                    pass # Retry next loop
            else:
                try:
                    if self.serial_conn.in_waiting > 0:
                        line = self.serial_conn.readline().decode('utf-8', errors='ignore').strip()
                        if line:
                             self._process_data(line, "SERIAL")
                             got_data = True
                except Exception as e:
                    print(f"[Worker] Serial Error: {e}")
                    self.serial_conn = None
                    self.connection_status.emit(False)

            # --- B. UDP HANDLING ---
            if self.udp_sock:
                try:
                    data, addr = self.udp_sock.recvfrom(4096)
                    if data:
                        text = data.decode('utf-8', errors='ignore').strip()
                        self._process_data(text, "UDP")
                        got_data = True
                except BlockingIOError:
                    pass
                except Exception as e:
                    print(f"[Worker] UDP Error: {e}")
            
            # Sleep to prevent CPU hogging
            self.msleep(10) # 100Hz max poll rate
            
            # Emit status if Idle? (Optional, skipping to avoid spam)
            
    def _process_data(self, raw_str, source):
        """Securely process incoming telemetry from UDP/Serial."""
        # Split Secure Format: UUID|JSON|HMAC
        if "|" in raw_str:
            parts = raw_str.split("|")
            if len(parts) == 3:
                header_uuid, payload_json, signature = parts
                
                # Verify Identity & Integrity
                expected_sig = hmac.new(SECRET_KEY.encode(), payload_json.encode(), hashlib.sha256).hexdigest()
                if hmac.compare_digest(expected_sig, signature):
                    try:
                        packet = json.loads(payload_json)
                        self.process_secure_packet(packet, source)
                        return
                    except Exception as e:
                        print(f"[Worker] Secure JSON Parse Error: {e}")
                else:
                    print("[SECURE] REJECTED: Invalid HMAC Signature")
            return

        # Legacy fallback (JSON)
        if raw_str.startswith('{'):
            try:
                packet = json.loads(raw_str)
                self.process_secure_packet(packet, source)
                return
            except json.JSONDecodeError:
                pass 
        
        # Legacy fallback (CSV)
        try:
            parts = [float(x) for x in raw_str.split(',') if x.strip()]
            if len(parts) >= 3:
                # Basic Packet
                packet = {
                    "node_id": int(parts[0]),
                    "ax": parts[1],
                    "ay": parts[2],
                    "az": parts[3] if len(parts) > 3 else 0,
                    "timestamp": time.time()
                }
                self.process_secure_packet(packet, source)
        except:
            pass

    def process_secure_packet(self, packet, source):
        # Auto-inject source tag if missing
        if 'source' not in packet: packet['source'] = source
        
        # Role Anonymity: Map UUIDs back to UI node slots
        raw_id = packet.get("id", packet.get("node_id", 0))
        if raw_id == MASTER_UUID:
            packet['node_id'] = 1
        elif raw_id == SECURE_UUID:
            packet['node_id'] = 1 # Default slot
        
        # Signal to UI
        self.packet_received.emit(packet)

    def process_raw_legacy(self, parts, source):
        # Fallback for very simple CSV packets
        pkt = {
            'roll': parts[0], 'pitch': parts[1], 'yaw': parts[2],
            'source': source
        }
        if len(parts) >= 6:
             pkt['accel'] = {'x':parts[3], 'y':parts[4], 'z':parts[5]}
             
        self.packet_received.emit(pkt) # Use unified emitter

    def _update_ui(self):
        pass
            
    def stop(self):
        self.running = False
        if self.serial_conn: self.serial_conn.close()
        if self.udp_sock: self.udp_sock.close()
        self.wait()

# --- STYLESHEETS ---
# High-Tech "Aero-Glass" HUD Aesthetic
STYLE_LAUNCH = """
QMainWindow { background: #0A0A0F; }
QDialog { background-color: rgba(10, 10, 15, 240); color: #00F2FF; font-family: 'Orbitron', 'JetBrains Mono', 'Consolas'; border: 1px solid #00F2FF; }
QLabel { color: #00F2FF; font-family: 'Orbitron', 'JetBrains Mono', 'Consolas'; }
QLineEdit { background-color: rgba(13, 17, 23, 100); color: #00F2FF; border: 1px solid #00F2FF; padding: 4px; font-family: 'Orbitron', 'Consolas'; }
QSpinBox { background-color: rgba(13, 17, 23, 100); color: #00F2FF; border: 1px solid #00F2FF; padding: 4px; font-family: 'Orbitron', 'Consolas'; }
QPushButton { background-color: rgba(0, 50, 50, 150); color: #00F2FF; border: 1px solid #00F2FF; padding: 5px; font-family: 'Orbitron', 'Consolas'; }
QPushButton:hover { background-color: rgba(0, 100, 100, 200); border: 1px solid #BC00FF; color: #BC00FF; }
QPushButton:disabled { color: #555; border-color: #555; }
QGroupBox { border: 1px solid #00F2FF; margin-top: 10px; font-family: 'Orbitron', 'Consolas'; background-color: rgba(10, 10, 15, 50); }
QGroupBox::title { color: #BC00FF; subcontrol-origin: margin; left: 10px; }
QFrame { border: none; }
"""

STYLE_DEPLOYED = """
QMainWindow { background: #0A0A0F; }
QLabel { color: #00F2FF; font-family: 'Orbitron', 'JetBrains Mono', 'Consolas'; }
QPushButton { background-color: rgba(0, 50, 50, 150); color: #00F2FF; border: 1px solid #00F2FF; padding: 5px; font-family: 'Orbitron', 'Consolas'; }
QPushButton:hover { background-color: rgba(0, 100, 100, 200); border: 1px solid #BC00FF; color: #BC00FF; }
QGroupBox { border: 1px solid #00F2FF; margin-top: 10px; font-family: 'Orbitron', 'Consolas'; background-color: rgba(10, 10, 15, 50); }
QGroupBox::title { color: #BC00FF; subcontrol-origin: margin; left: 10px; }
QFrame { border: none; }
"""

# --- CUSTOM WIDGETS ---


class SensorDial(QWidget):
    def __init__(self, title, unit, min_val, max_val):
        super().__init__()
        self.title = title
        self.unit = unit
        self.value = 0
        self.min_val = min_val
        self.max_val = max_val
        self.is_active = False
        self.setFixedSize(120, 120)

    def set_value(self, val):
        self.value = val
        self.update()

    def set_active(self, active):
        if self.is_active != active:
            self.is_active = active
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        # Colors
        bg_color = QColor("#111")
        fg_color = QColor("#ffaa00") if not self.is_active else QColor("#00ffff") 
        if self.is_active:
             bg_color = QColor("#050505")
        
        text_color = fg_color
        
        # Background
        painter.setBrush(QBrush(bg_color))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(10, 10, 100, 100)
        
        # Dial Arc
        painter.setPen(QPen(QColor("#333"), 6))
        painter.drawArc(15, 15, 90, 90, 0, 360 * 16) # Track

        # Value Arc
        painter.setPen(QPen(fg_color, 6))
        span = 270 * 16
        start = 225 * 16
        
        range_val = self.max_val - self.min_val
        if range_val == 0: range_val = 1
        pct = (self.value - self.min_val) / range_val
        pct = max(0, min(1, pct))
        
        val_span = int(-span * pct)
        painter.drawArc(15, 15, 90, 90, start, val_span)
        
        # Text
        painter.setPen(text_color)
        painter.setFont(QFont("Consolas", 12, QFont.Weight.Bold))
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, f"{self.value:.1f}\n{self.unit}")
        
        painter.setFont(QFont("Arial", 8))
        painter.drawText(10, 85, 100, 20, Qt.AlignmentFlag.AlignCenter, self.title)

class RadarWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(200, 200)
        self.dist_f = 200
        self.dist_l = 200
        self.dist_r = 200
        
    def update_dists(self, f, l, r):
        self.dist_f = f
        self.dist_l = l
        self.dist_r = r
        self.update()
        
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        # Background: Radar Circle
        rect = self.rect()
        c = rect.center()
        r = 90
        
        painter.setPen(QPen(QColor("#004400"), 2))
        painter.setBrush(QBrush(QColor("#001100")))
        painter.drawEllipse(c, r, r)
        
        # Grid Rings
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor("#004400"), 1))
        painter.drawEllipse(c, 60, 60)
        painter.drawEllipse(c, 30, 30)
        
        # Sectors (Front, Left, Right)
        # Front: 45 to 135 deg (Up in Qt is -90? No, drawPie uses 16th of degree, starts at 3 o'clock counter-clockwise)
        # 3 o'clock = 0. 12 o'clock = 90. 
        # Front Sector: 60 to 120 (Top) -> 90 +/- 30
        # Left Sector: 120 to 180 (Top Left)
        # Right Sector: 0 to 60 (Top Right)
        
        def draw_sector(start_angle, dist):
            # Distance mapping: < 20cm = Critical (Full Fill Red), < 50cm = Warn (Yellow), > 50 = Green Outline
            # Visual: Fill slice based on proximity?
            # Or just color the slice?
            # Distance 200 -> r=90. Distance 0 -> r=0.
            # Let's verify: User wants "Sector should glow Red if < 20cm".
            
            color = QColor("#00ff00")
            alpha = 50
            if dist < 20: 
                color = QColor("#ff0000")
                alpha = 200 # Bright
            elif dist < 50:
                color = QColor("#ffaa00")
                alpha = 150
            
            painter.setPen(QPen(color, 2))
            painter.setBrush(QBrush(QColor(color.red(), color.green(), color.blue(), alpha)))
            
            # Qt angles: 0 is 3 o'clock. Positive is CCW.
            # Top is 90.
            # Front: 75 to 105 (30 deg width)
            # Left: 105 to 165 
            # Right: 15 to 75
            
            painter.drawPie(rect.adjusted(10,10,-10,-10), start_angle * 16, 60 * 16)
            
            # Text
            painter.setPen(QColor("white"))
            # painter.drawText(...) # Simplified for now
            
        # Left (120-180? No, 90+30=120 to 180) -> Actual screen left is 180.
        # Let's define standard logic:
        # Front: 60 to 120 (60 deg span centered on 90)
        # Left: 120 to 180 (60 deg span)
        # Right: 0 to 60 (60 deg span)
        
        draw_sector(120, self.dist_l) # Left
        draw_sector(60, self.dist_f) # Front
        draw_sector(0, self.dist_r)  # Right


class MissionTracker(pg.PlotWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setBackground('#0A0A0F')
        self.showGrid(x=True, y=True, alpha=0.3)
        self.setLabel('left', 'Altitude (km)', color='#00F2FF')
        self.setLabel('bottom', 'Velocity (m/s)', color='#00F2FF')
        
        # Safety Clamping for Axes (Prevent 10^173 scaling)
        self.setLimits(xMin=0, yMin=0) # Logic clamp, though Limits applies to view not data.
        # We will filter data in update_telemetry to be sure.
        
        # Mode: ASCENT (Alt vs Vel) or ORBIT (Map)
        self.mode = "ASCENT"
        
        # 1. Ascent Mode Items (Alt vs Vel)
        self.ascent_curve = self.plot(pen=pg.mkPen('#00F2FF', width=3), antialias=True) # Anti-aliased Smooth Curve
        # Target Point - Initialize EMPTY, will update dynamically from config
        self.target_mark = self.plot([], [], pen=None, symbol='+', symbolBrush='#BC00FF', symbolSize=15)
        self.target_vel = 7800  # m/s (default, updated from config)
        self.target_alt = 200   # km (default, updated from config)
        
        # Enable autorange for proper scaling
        self.enableAutoRange()

        # 2. Orbit Mode Items (Hidden initially) - MOVED FROM SET_TARGETS
        self.earth_wireframe = QGraphicsEllipseItem(-50, -50, 100, 100)
        self.earth_wireframe.setPen(pg.mkPen('#0044FF', width=2))
        self.earth_wireframe.setVisible(False)
        self.addItem(self.earth_wireframe)
        
        self.orbit_anim_dot = self.plot(pen=None, symbol='o', symbolBrush='#FF0000', symbolSize=12)
        self.orbit_anim_dot.setVisible(False)
        self.orbit_trail = self.plot(pen=pg.mkPen('#FFFF00', width=1, style=Qt.PenStyle.DotLine))
        self.orbit_trail.setVisible(False)
        
        # Data Buffers - MOVED FROM SET_TARGETS
        self.vel_data = [] # X-Axis
        self.alt_data = [] # Y-Axis
        self.orbit_angle = 0.0
        
        # Orbit Animation Timer
        self.anim_timer = QTimer()
        self.anim_timer.timeout.connect(self._update_orbit_anim)
        self.anim_timer.start(50)

        # Trajectory Forecast Line
        self.curve_forecast = None
    
    def set_targets(self, target_alt_km, target_vel_ms):
        """Update target values from mission config (zero-constant principle)."""
        self.target_alt = target_alt_km
        self.target_vel = target_vel_ms
        
        # Buffers already initialized in __init__


    def update_telemetry(self, vel, alt, is_orbit):
        if self.mode == "ASCENT":
            if is_orbit or alt >= 200.0:
                self.set_mode("ORBIT")
                return

            # Safety Sanity Check (Math Explosion Protection)
            # If we get huge values (e.g. > 100,000 km or m/s), clamp them or ignore
            if not math.isfinite(vel) or not math.isfinite(alt):
                return # Ignore NaN/Inf
            
            if vel > 50000 or alt > 50000:
                # Likely physics explosion, ignore point
                return

            self.vel_data.append(vel)
            self.alt_data.append(alt)
            
            # Keep history manageable
            if len(self.vel_data) > 500:
                self.vel_data.pop(0)
                self.alt_data.pop(0)
                
            self.ascent_curve.setData(self.vel_data, self.alt_data)
            
            # Show target marker when approaching target (above 50% altitude)
            if alt > self.target_alt * 0.5:
                self.target_mark.setData([self.target_vel], [self.target_alt])
            else:
                self.target_mark.setData([], [])  # Hide until closer
            
            # Force view to include all data points
            if len(self.vel_data) > 1:
                max_vel = max(self.vel_data) * 1.1 + 100  # 10% margin
                max_alt = max(self.alt_data) * 1.1 + 10   # 10% margin
                self.setXRange(0, max(max_vel, 1000))
                self.setYRange(0, max(max_alt, 20))
            
    def _update_orbit_anim(self):
        if self.mode == "ORBIT":
            self.orbit_angle += 0.05
            r = 80 # Orbit Radius
            x = r * math.cos(self.orbit_angle)
            y = r * math.sin(self.orbit_angle)
            
            self.orbit_anim_dot.setData([x], [y])
            
            # Trail logic
            trail_x = [r * math.cos(self.orbit_angle - i*0.05) for i in range(20)]
            trail_y = [r * math.sin(self.orbit_angle - i*0.05) for i in range(20)]
            self.orbit_trail.setData(trail_x, trail_y)

    def update_plot(self, velocity, alt, pitch_deg):
        # ... existing ...
        # Update Main Trace
        self.ascent_curve.setData(self.vel_data, self.alt_data)
        
        # Red Dot logic ...
        # (Assuming existing logic)
        
        # NEW: Trajectory Forecast (+10s)
        # Using current velocity vector
        if len(self.vel_data) > 0:
             curr_x = self.vel_data[-1]
             curr_y = self.alt_data[-1]
             
             # Need vx, vy. We have v_total (vel) and pitch?
             # Approximate from last 2 points or use physics state if available?
             # gui.py doesn't easily access physics state directly here unless we store it.
             # We have 'vel' (scalar) and 'pitch' (angle).
             # Let's use scalar vel * pitch.
             v_curr = velocity
             # Pitch is not in cache? It is in 'gui' labels but maybe not list. 
             # We need to grab it from current state.
             # Assume current pitch from physics or HUD.
             pitch_rad = math.radians(pitch_deg)
             
             vx = v_curr * math.cos(pitch_rad)
             vy = v_curr * math.sin(pitch_rad)
             
             # WIND DRIFT CORRECTION
             # u_wind = -speed * sin(dir)  (West-East Zonal)
             # Add to horizontal velocity
             if self.weather_data:
                 wd = self.weather_data
                 # dir 0=N, 90=E. sin(90)=1 -> u=-s (East Wind pushes West). Correct.
                 wind_u = -wd['wind_speed'] * math.sin(math.radians(wd['wind_dir']))
                 
                 # Apply Wind Drift (Ground Track Deflection)
                 vx += wind_u
             
             # Forecast 10s
             fx = [curr_x, curr_x + vx*10.0]
             fy = [curr_y, curr_y + vy*10.0]
             
             if not hasattr(self, 'curve_forecast') or self.curve_forecast is None:
                  self.curve_forecast = self.plot(pen=pg.mkPen('c', style=Qt.PenStyle.DashLine, width=2))
             
             self.curve_forecast.setData(fx, fy)


class CubeVisualizer(gl.GLViewWidget):
    def __init__(self):
        super().__init__()
        self.setCameraPosition(distance=4)
        self.setBackgroundColor('#0A0A0F')
        
        # Cube Geometry - Wireframe Mode
        self.verts = np.array([
            [1, 1, 1], [1, 1, -1], [1, -1, 1], [1, -1, -1],
            [-1, 1, 1], [-1, 1, -1], [-1, -1, 1], [-1, -1, -1]
        ])
        self.faces = np.array([
            [0, 1, 2], [1, 2, 3], # top
            [4, 5, 6], [5, 6, 7], # bottom
            [0, 1, 4], [1, 4, 5], # front
            [2, 3, 6], [3, 6, 7], # back
            [0, 2, 4], [2, 4, 6], # left
            [1, 3, 5], [3, 5, 7]  # right
        ])
        
        # Initial Colors
        # CRITICAL FIX: drawFaces=False prevents 'NoneType' error in faceNormals computation
        # We must store geometry to re-apply it during color updates
        # computeNormals=False: Wireframe doesn't need shading normals, prevents calling faceNormals()
        self.cube_mesh = gl.GLMeshItem(vertexes=self.verts, faces=self.faces, drawFaces=False, drawEdges=True, edgeColors=(0, 1, 1, 1), computeNormals=False)
        self.cube_mesh.setGLOptions('additive') # Glow effect imitation
        self.addItem(self.cube_mesh)
        
        # Glowing Green Axes Logic - Thick Lines
        self.ax_x = gl.GLLinePlotItem(pos=np.array([[0,0,0], [3,0,0]]), color=(0, 1, 0, 1), width=5)
        self.ax_x.setGLOptions('additive')
        self.addItem(self.ax_x)
        self.ax_y = gl.GLLinePlotItem(pos=np.array([[0,0,0], [0,3,0]]), color=(0, 1, 0, 1), width=5)
        self.ax_y.setGLOptions('additive')
        self.addItem(self.ax_y)
        self.ax_z = gl.GLLinePlotItem(pos=np.array([[0,0,0], [0,0,3]]), color=(0, 1, 0, 1), width=5)
        self.ax_z.setGLOptions('additive')
        self.addItem(self.ax_z)
        
        # Thrust Flame (Cone)
        self.flame = None
        self.setup_flame()
        
        self.roll = 0.0
        
        self.roll = 0.0
        self.pitch = 0.0
        self.yaw = 0.0

    def set_rotation(self, r, p, y):
        """Direct rotation setter for Kinetic Handshake."""
        self.roll = r
        self.pitch = p
        self.yaw = y
        self.update_mesh()
        self.repaint() # FORCE REPAINT (Hard-Wire)

    def update_mesh(self):
        """Apply rotation to mesh."""
        self.cube_mesh.resetTransform()
        self.cube_mesh.rotate(self.roll, 1, 0, 0)
        self.cube_mesh.rotate(self.pitch, 0, 1, 0)
        self.cube_mesh.rotate(self.yaw, 0, 0, 1)
        
        # Rotate Axes
        self.ax_x.resetTransform()
        self.ax_x.rotate(self.roll, 1, 0, 0)
        self.ax_x.rotate(self.pitch, 0, 1, 0)
        self.ax_x.rotate(self.yaw, 0, 0, 1)

        self.ax_y.resetTransform()
        self.ax_y.rotate(self.roll, 1, 0, 0)
        self.ax_y.rotate(self.pitch, 0, 1, 0)
        self.ax_y.rotate(self.yaw, 0, 0, 1)

        self.ax_z.resetTransform()
        self.ax_z.rotate(self.roll, 1, 0, 0)
        self.ax_z.rotate(self.pitch, 0, 1, 0)
        self.ax_z.rotate(self.yaw, 0, 0, 1)

    def setup_flame(self):
        # Simple Pyramid/Cone for Flame
        # pointing down (-Z)
        verts = np.array([
            [0, 0, -2], # Tip
            [0.5, 0.5, 0], [0.5, -0.5, 0], [-0.5, -0.5, 0], [-0.5, 0.5, 0], # Base
            [0, 0, 0] # Internal Center
        ])
        faces = np.array([
            [0, 1, 2], [0, 2, 3], [0, 3, 4], [0, 4, 1], # Sides
            [1, 2, 5], [2, 3, 5], [3, 4, 5], [4, 1, 5]  # Base Caps
        ])
        colors = np.array([[1, 0.5, 0, 0.8] for _ in range(8)]) # Orange/Yellow transparent
        
        self.flame_mesh = gl.GLMeshItem(vertexes=verts, faces=faces, faceColors=colors, smooth=False, shader='balloon')
        self.flame_mesh.setGLOptions('additive')
        self.flame_mesh.translate(0, 0, -1.5) # Position below cube
        self.flame_mesh.setVisible(False)
        self.addItem(self.flame_mesh)

    def set_thrust(self, pct):
        """Update flame scale based on thrust percentage (0-100)."""
        if pct > 0:
            self.flame_mesh.setVisible(True)
            # Scale length (Z) and width (X, Y)
            s = pct / 100.0
            self.flame_mesh.resetTransform()
            self.flame_mesh.scale(0.5 + s, 0.5 + s, 1.0 + s*2) 
            self.flame_mesh.translate(0, 0, -1.5 - s)
        else:
            self.flame_mesh.setVisible(False)

    def set_gray(self, is_gray):
        """Sets the visualizer to Gray (Offline) or Cyan/Color (Online)."""
        try:
            # REQUESTED: Dim Gray (0.5, 0.5, 0.5) for Offline
            color = (0.5, 0.5, 0.5, 1) if is_gray else (0, 1, 1, 1) # Gray vs Cyan
            
            # Use setMeshData(edgeColors=...) but RE-SUPPLY GEOMETRY
            self.cube_mesh.setMeshData(vertexes=self.verts, faces=self.faces, drawFaces=False, drawEdges=True, edgeColors=color, computeNormals=False)
            
            # Axes Dimming
            ax_c = (0.3, 0.3, 0.3, 1) if is_gray else (0, 1, 0, 1)
            self.ax_x.setData(color=ax_c)
            self.ax_y.setData(color=ax_c)
            self.ax_z.setData(color=ax_c)
            
            self.update()
        except Exception as e:
            print(f"[VISUALIZER] ERROR in set_gray: {e}")

    def update_orientation(self, p, y, r):
        # Backward compatibility wrapper
        self.set_rotation(r, p, y)

class GeospatialHUD(QWidget):
    mission_event = pyqtSignal(str) # Voice Alert Signal
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(400, 200)
        self.setStyleSheet("background-color: transparent; border: 2px solid #004444;")
        
        # Load Map Texture
        self.map_img = None
        map_path = os.path.join(os.path.dirname(__file__), "world_map.png")
        if os.path.exists("C:/Users/Micro_Soft/.gemini/antigravity/brain/0373db60-a0da-4b8b-b90d-1e61ec6d7e7a/world_map_1769147164334.png"):
             map_path = "C:/Users/Micro_Soft/.gemini/antigravity/brain/0373db60-a0da-4b8b-b90d-1e61ec6d7e7a/world_map_1769147164334.png"
        
        if os.path.exists(map_path):
            self.map_img = QPixmap(map_path)
            
        # State
        self.path_actual = [] # list of (lon, lat, timestamp)
        self.curr_lon, self.curr_lat = 0, 0
        self.compass_rot = 0
        
        # Pulse State
        self.pulse_alpha = 255
        self.pulse_dir = -8
        self.pulse_size = 5 # Kinetic Pulse: 5-8px
        
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._update_hud)
        self.timer.start(50)
        
    def _update_hud(self):
        # Update Rotations/Pulsing
        self.compass_rot = (self.compass_rot + 3) % 360
        self.pulse_alpha += self.pulse_dir
        if self.pulse_alpha < 50: self.pulse_dir = 8
        if self.pulse_alpha > 250: self.pulse_dir = -8
        
        # Kinetic Pulse size: scale between 5px and 8px
        self.pulse_size = 5 + (abs(self.pulse_alpha - 150) / 100) * 3
        
        # Limit trail to last 50 points for performance and fading effect
        if len(self.path_actual) > 50:
            self.path_actual = self.path_actual[-50:]
        
        self.update()

    def update_position(self, lon, lat):
        self.curr_lon, self.curr_lat = lon, lat
        self.path_actual.append((lon, lat, time.time()))
            
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        # 1. Base Map
        if self.map_img:
            painter.drawPixmap(self.rect(), self.map_img)
        
        w, h = self.width(), self.height()
        def to_screen(lon, lat):
            # Normalization: x = (long + 180) * (map_width / 360)
            # Coordinate System: West (-180) -> Left (0), East (+180) -> Right (Width)
            # Normalization: y = (90 - lat) * (map_height / 180)
            x = (lon + 180) * (w / 360)
            y = (90 - lat) * (h / 180)
            return QPointF(x, y)
            
        # 2. Fading Neon Trail (last 50 points)
        if len(self.path_actual) > 1:
            for i in range(len(self.path_actual) - 1):
                p1 = to_screen(self.path_actual[i][0], self.path_actual[i][1])
                p2 = to_screen(self.path_actual[i+1][0], self.path_actual[i+1][1])
                
                # Fading effect: older points are more transparent
                alpha = int(255 * (i / len(self.path_actual)))
                pen = QPen(QColor(0, 255, 255, alpha), 2)
                painter.setPen(pen)
                painter.drawLine(p1, p2)
            
        # 3. Target Reticle & Compass at Current Position
        pt = to_screen(self.curr_lon, self.curr_lat)
        
        # Digital Compass Ring
        painter.save()
        painter.translate(pt)
        painter.rotate(self.compass_rot)
        painter.setPen(QPen(QColor(0, 255, 255, 100), 1))
        painter.drawEllipse(-15, -15, 30, 30)
        # Ticks
        for i in range(0, 360, 45):
            painter.rotate(45)
            painter.drawLine(12, 0, 15, 0)
        painter.restore()
        
        # Targeting Reticle
        painter.setPen(QPen(QColor(0, 255, 255, 150), 1))
        painter.drawLine(int(pt.x()) - 20, int(pt.y()), int(pt.x()) - 5, int(pt.y()))
        painter.drawLine(int(pt.x()) + 5, int(pt.y()), int(pt.x()) + 20, int(pt.y()))
        painter.drawLine(int(pt.x()), int(pt.y()) - 20, int(pt.x()), int(pt.y()) - 5)
        painter.drawLine(int(pt.x()), int(pt.y()) + 5, int(pt.x()), int(pt.y()) + 15)
        
        # 4. Red Pulse Dot (Kinetic scaling 5px to 8px)
        s = self.pulse_size
        radial = QRadialGradient(pt, s + 5)
        radial.setColorAt(0, QColor(255, 0, 0, self.pulse_alpha))
        radial.setColorAt(1, QColor(255, 0, 0, 0))
        painter.setBrush(QBrush(radial))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(pt, s + 5, s + 5)
        
        # Inner Core
        painter.setBrush(QBrush(QColor("#ff0000")))
        painter.drawEllipse(pt, s/2, s/2)
            

        # DIALOG REMOVED: Blocking call in paintEvent causes infinite loop and crash.
        # Moved logic to a dedicated Button or Init method if needed.

    def update_data(self, packet):
        # Update Logic
        hw = packet['hw']
        telem = hw['telemetry']
        status = packet['status']
        
        # 1. Update Config/Engine
        thrust = telem.get('thrust', 0)
        fuel = telem.get('fuel', 100)
        thrust_pct = (thrust / 100000.0) * 100.0
        self.lbl_thrust.setText(f"THRUST: {thrust_pct:.0f} %")
        self.fuel_bar.setValue(int(fuel))
        
        # 2. Update Graph
        alt = telem.get('alt', 0) / 1000.0
        vel = telem.get('vel', 0)
        is_orbit = (status == "NOMINAL_ORBIT") or (alt >= 200.0)
        self.tracker.update_telemetry(vel, alt, is_orbit)
        
        # Emit Altitude for Variance Check
        self.ai_altitude_signal.emit(alt)
        
        # 3. Update Sequence
        status_map = {
             "PRE_LAUNCH": 0, "CALIBRATING": 1, "READY": 2, 
             "COUNTDOWN": 3, "IGNTION": 3, "ASCENT": 4, 
             "MAX_Q": 5, "MECO": 6, "ORBIT_INSERTION": 7, "NOMINAL_ORBIT": 7
        }
        curr_idx = status_map.get(status, -1)
        if curr_idx >= 0:
             self.lst_sequence.setCurrentRow(curr_idx)
             
        # 4. Update Logs
        if 'ai' in packet:
             ai_status, ai_rpt = packet['ai']
             log_content = f"[{ai_status}] {time.strftime('%H:%M:%S')}\\n{ai_rpt}"
             self.txt_ai_log.setPlainText(log_content)

    def set_config(self, res):
        self.lbl_boost.setText(f"BOOST: +{res['boost']:.1f} m/s")
        self.lbl_config_summary.setText(f"Loaded: {res['mass']}kg | {res['alt']}km")
        self.btn_initiate_launch.setEnabled(True)
        self.btn_initiate_launch.setText("INITIATE LAUNCH")

    def start_countdown(self):
        self.btn_initiate_launch.setEnabled(False)
        self.spin_timer.setEnabled(False)
        self.count_val = self.spin_timer.value()
        self.timer_obj.start(1000)
        self._countdown_tick()

    def _countdown_tick(self):
        if self.count_val > 0:
            self.lbl_countdown.setText(f"T - {self.count_val}")
            
            # Voice Triggers
            if self.count_val == 10:
                self.mission_event.emit("T-minus 10 seconds.")
            elif self.count_val == 6:
                self.mission_event.emit("Guidance is Internal.")
            elif self.count_val == 3:
                self.mission_event.emit("Ignition sequence start.")
                
            self.count_val -= 1
        else:
            self.timer_obj.stop()
            self.lbl_countdown.setText("LIFTOFF")
            self.mission_event.emit("Liftoff! We have a liftoff.")
            # Trigger Physics & Handshake
            self.trigger_physics_launch()

    def trigger_physics_launch(self):
        self.lbl_countdown.setStyleSheet("color: #00ff00; border: none;")
        self.btn_initiate_launch.setText("LAUNCH EXECUTED")
        
        # 1. Start Internal Physics
        # TODO: Connect to actual logic if needed, for now we just show graph
        
        # 2. Handshake: Start Hardware Timer
        print("[AI MIRROR] SENDING MET START SIGNAL >> HARDWARE")
        self.start_met_signal.emit()


class NodeMonitoringWindow(QMainWindow):
    hw_update_signal = pyqtSignal(dict)
    node_state_changed = pyqtSignal(int, str) # node_id, new_state
    
    def __init__(self):
        super().__init__()
        self.setWindowTitle("NODE MONITORING WINDOW // TELEMETRY LINK")
        self.resize(1200, 800)
        
        # --- STYLESHEETS FOR NEW DESIGN ---
        self.setStyleSheet("""
            QMainWindow { background-color: #0A0A0F; }
            QLabel { font-family: 'Orbitron', 'Consolas'; color: #00F2FF; }
            QPushButton { font-family: 'Orbitron', 'Consolas'; font-weight: bold; border-radius: 5px; }
            QFrame { border: none; }
            QGroupBox { border: 1px solid #00F2FF; margin-top: 10px; }
            QGroupBox::title { color: #00F2FF; subcontrol-origin: margin; left: 10px; padding: 0 3px 0 3px; }
        """)

        # UDP Thread
        self.thread_udp = HardwareListenerThread()
        self.thread_udp.packet_received.connect(self.on_udp_packet)
        self.thread_udp.connection_status.connect(self.update_connection_status)
        self.thread_udp.error_occurred.connect(self.on_udp_error) # Alert User of Port Conflict
        # Serial Thread
        self.thread_serial = SerialListenerThread()
        self.thread_serial.packet_received.connect(self.on_udp_packet) # Reuse packet logic
        self.thread_serial.connection_status.connect(self.update_serial_status)

        
        # Internal Signal Connections
        self.hw_update_signal.connect(self._update_ui_safe)
        
        # --- DATA FIREWALL ---
        from core.telemetry_state import PhysicalData
        self.physical_data = PhysicalData()
        
        # State
        self.met_running = False
        self.met_start_time = 0
        self.mission_log = []
        self.hw_link_established = False

        # AI Fusion and Detection
        self.sensor_ai = SensorFusionAI(node_id="SECONDARY")
        self.visual_interference_active = False
        self.current_env = {}
        self.current_kinematics = {}
        
        # Logging State
        self.log_queue = []
        self.log_current_msg = ""
        self.tmr_typewriter = QTimer(self)
        self.tmr_typewriter.timeout.connect(self._typewriter_tick)
        
        # Timers
        self.tmr_met = QTimer(self)
        self.tmr_met.timeout.connect(self.update_met)
        
        # Watchdog
        self.last_packet_time = 0
        self.tmr_watchdog = QTimer(self)
        self.tmr_watchdog.timeout.connect(self.check_watchdog)
        # self.tmr_watchdog.start(500) # MOVED TO END
        
        # Baseline
        self.baseline_yaw = 0.0
        
        # Start Coordinates (Default to KSC or config)
        self.start_lon = -80.604
        self.start_lat = 28.608
        self.load_session_recovery() # Load persisted location
        
        # Mission Config State
        self.active_mission_config = {}

        # --- DSP & HARVESTER STATE ---
        # OPTIMIZED FOR PRECISION CONTROL (High Responsiveness)
        # Q=0.1 (Trust Physics/movement), R=5.0 (Filtered Sensor Noise to stop jitter)
        self.kf_pitch = KalmanFilter(process_noise=0.1, measurement_noise=5.0)
        self.kf_roll = KalmanFilter(process_noise=0.1, measurement_noise=5.0)
        self.kf_yaw = KalmanFilter(process_noise=0.1, measurement_noise=5.0)
        
        from utils.dsp import ComplementaryFilter
        self.cf_pitch = ComplementaryFilter(alpha=0.98)
        self.cf_roll = ComplementaryFilter(alpha=0.98)
        self.signal_buffer = collections.deque(maxlen=10) # For Stability StdDev
        self.is_recording = False
        self.record_file = None
        self.record_writer = None
        
        # --- PERSISTENCE ---
        self.base_offsets = {'pitch': 0.0, 'roll': 0.0, 'yaw': 0.0}
        self.load_calibration()
    
        # --- SECURITY & QUARANTINE STATE ---
        self.ip_to_node_map = {} # Tracks {ip: node_id} of active nodes
        self.is_breach_active = False
        
        # Full-Screen Warning Label (Hidden)
        self.lbl_security_flash = QLabel(self)
        self.lbl_security_flash.setGeometry(self.rect())
        self.lbl_security_flash.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_security_flash.setText("CRITICAL SECURITY BREACH\nUNAUTHORIZED ACCESS DETECTED")
        self.lbl_security_flash.setStyleSheet("""
            background-color: rgba(255, 0, 0, 150);
            color: white;
            font-size: 64px;
            font-weight: bold;
            border: 20px solid #FF0000;
        """)
        self.lbl_security_flash.hide()
        
        # Opacity Effect for Flashing
        self.alert_opacity = QGraphicsOpacityEffect()
        self.lbl_security_flash.setGraphicsEffect(self.alert_opacity)
        
        # Animation: Flash Red Warning
        self.anim_security = QPropertyAnimation(self.alert_opacity, b"opacity")
        self.anim_security.setDuration(500)
        self.anim_security.setStartValue(0.1)
        self.anim_security.setEndValue(1.0)
        self.anim_security.setLoopCount(-1) # Loop forever while active
    
        # --- LOGGING SYSTEM ---
        self.logger = MissionLogger()
        self.last_delta_pitch = 0.0
        self.last_waste_factor = 0.0
        
        self.last_waste_factor = 0.0
        
        # --- INERTIAL NAVIGATION STATE ---
        self.vel_x = 0.0
        self.vel_y = 0.0
        self.vel_z = 0.0
        self.last_imu_time = 0.0
        self.stationary_counter = 0
        
        # --- ALTIMETER STATE ---
        self.alt_offset = None # For Relative Altitude Taring
        self.launch_pressure = None # For Barometric Altitude Formula
        
        # --- EMERGENCY OVERLAY ---
        self.overlay_active = False
        self.current_breach_uuid = None
        self.overlay_frame = QFrame(self)
        self.overlay_frame.setGeometry(self.rect())
        self.overlay_frame.setStyleSheet("background-color: rgba(255, 0, 0, 150);")
        self.overlay_frame.hide()
        
        overlay_layout = QVBoxLayout(self.overlay_frame)
        overlay_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        self.lbl_breach_text = QLabel("SECURITY BREACH")
        self.lbl_breach_text.setStyleSheet("color: white; font-size: 80px; font-weight: bold; background: transparent;")
        overlay_layout.addWidget(self.lbl_breach_text)
        
        self.btn_purge = QPushButton("PURGE COMPROMISED NODE")
        self.btn_purge.setFixedSize(400, 80)
        self.btn_purge.setStyleSheet("""
            QPushButton {
                background-color: #AA0000;
                color: white;
                font-size: 24px;
                border: 3px solid white;
                border-radius: 10px;
            }
            QPushButton:hover {
                background-color: #FF0000;
            }
        """)
        self.btn_purge.clicked.connect(self.confirm_quarantine)
        overlay_layout.addWidget(self.btn_purge)
        
        # Pulsing Animation for Text
        self.pulse_opacity = QGraphicsOpacityEffect()
        self.lbl_breach_text.setGraphicsEffect(self.pulse_opacity)
        self.pulse_anim = QPropertyAnimation(self.pulse_opacity, b"opacity")
        self.pulse_anim.setDuration(800)
        self.pulse_anim.setStartValue(0.2)
        self.pulse_anim.setEndValue(1.0)
        self.pulse_anim.setLoopCount(-1)
        
        # --- 6. SECURITY BREACH OVERLAY ---
        self.overlay_frame = QFrame(self)
        self.overlay_frame.setGeometry(self.rect())
        self.overlay_frame.setStyleSheet("background-color: rgba(100, 0, 0, 100); border: 4px solid #ff0000;")
        self.overlay_frame.hide()
        
        overlay_layout = QVBoxLayout(self.overlay_frame)
        self.lbl_breach_title = QLabel("CRITICAL SECURITY BREACH")
        self.lbl_breach_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_breach_title.setStyleSheet("color: white; font-size: 40px; font-weight: bold; border: none;")
        overlay_layout.addWidget(self.lbl_breach_title)
        
        self.btn_purge = QPushButton("PURGE BREACHED NODE")
        self.btn_purge.setFixedSize(400, 80)
        self.btn_purge.setStyleSheet("""
            QPushButton {
                background-color: #ff0000;
                color: white;
                font-size: 24px;
                font-weight: bold;
                border: 2px solid white;
                border-radius: 10px;
            }
            QPushButton:hover {
                background-color: #aa0000;
            }
        """)
        self.btn_purge.clicked.connect(self.purge_breached_node)
        overlay_layout.addWidget(self.btn_purge, 0, Qt.AlignmentFlag.AlignCenter)
        
        self.physics = None
        
        # --- VOICE ENGINE (TTS) ---
        self.voice = VoiceEngine()
        self.voice.start()
        
        # Initial status
        QTimer.singleShot(2000, lambda: self.voice.speak("Swarm monitoring system initialized. Stealth identity layer active."))
        
        # --- MISSION STATE ---
        self.mode = "LAUNCH" # Default Mode
        self.is_session_locked = False
        
        # --- SESSION WATCHER (USB KEY PRESENCE) ---
        self.session_watcher = USBWatcher(target_serial="6CDE9611") # Matches Auth
        self.session_watcher.token_detected.connect(self.handle_session_lock)
        self.session_watcher.start()
        
        # --- SESSION LOCK OVERLAY ---
        self.session_lock_overlay = QFrame(self)
        self.session_lock_overlay.setGeometry(self.rect())
        self.session_lock_overlay.setStyleSheet("background-color: rgba(0, 0, 0, 220); border: 5px solid #ff0000;")
        self.session_lock_overlay.hide()
        
        lock_layout = QVBoxLayout(self.session_lock_overlay)
        lbl_lock_title = QLabel("SYSTEM LOCKED // SECURITY PROTOCOL ALPHA")
        lbl_lock_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_lock_title.setStyleSheet("color: #ff0000; font-size: 40px; font-weight: bold; border: none; background: transparent;")
        lock_layout.addWidget(lbl_lock_title)
        
        lbl_lock_msg = QLabel("COMMAND KEY REMOVED. INSERT HARDWARE TOKEN TO RESTORE UPLINK.")
        lbl_lock_msg.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_lock_msg.setStyleSheet("color: white; font-size: 18px; border: none; background: transparent;")
        lock_layout.addWidget(lbl_lock_msg)
        
        # === NEW UI LAYOUT IMPLEMENTATION ===

        # === NEW UI LAYOUT IMPLEMENTATION ===
        
        # Main Container
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(10)

        # --- 1. HEADER SECTION ---
        header_frame = QFrame()
        header_frame.setStyleSheet("background-color: transparent; border-bottom: 2px solid #333;")
        header_layout = QHBoxLayout(header_frame)
        header_layout.setContentsMargins(0, 0, 0, 10)
        
        # ... Header Content ...
        
        # Title Block
        title_layout = QVBoxLayout()
        title_main = QLabel("Satellite Control Interface")
        title_main.setStyleSheet("font-size: 28px; font-weight: bold; color: white;")
        self.lbl_status_global = QLabel("NovaSat Ground Station")
        self.lbl_status_global.setStyleSheet("font-size: 14px; color: #aaa;")
        title_layout.addWidget(title_main)
        title_layout.addWidget(self.lbl_status_global)
        
        header_layout.addLayout(title_layout)
        header_layout.addStretch()

        # --- STEALTH MODE TOGGLE ---
        self.stealth_mode_active = False
        self.btn_stealth = QPushButton("ACTIVATE STEALTH IDENTITY")
        self.btn_stealth.setFixedSize(250, 45)
        self.btn_stealth.setCheckable(True)
        self.btn_stealth.setStyleSheet("""
            QPushButton { 
                background-color: #1A1A1A; 
                color: #888; 
                border: 1px solid #444; 
                font-weight: bold; 
                border-radius: 5px;
            }
            QPushButton:checked { 
                background-color: #330000; 
                color: #FF3366; 
                border: 2px solid #FF3366;
            }
        """)
        self.btn_stealth.clicked.connect(self.toggle_stealth_mode)
        header_layout.addWidget(self.btn_stealth)
        header_layout.addSpacing(15)

        # Status Light (Persistent)
        self.status_light = QLabel("STATUS: OFFLINE")
        self.status_light.setFixedSize(200, 45)
        self.status_light.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_light.setStyleSheet("background-color: #333; color: #aaa; border: 1px solid #555; font-weight: bold; border-radius: 5px;")
        header_layout.addWidget(self.status_light)
        header_layout.addSpacing(10)
        
        # Header Buttons
        self.btn_mode_launch = QPushButton("LAUNCH SEQUENCE")
        self.btn_mode_launch.setFixedSize(220, 45)
        self.btn_mode_launch.setStyleSheet("background-color: #C0A040; color: black; font-size: 14px; border: none;") # Gold/Yellow
        self.btn_mode_launch.clicked.connect(lambda: self.set_mode("LAUNCH")) # Keep dummy connection
        
        self.btn_mode_dep = QPushButton("DEPLOYED OPS")
        self.btn_mode_dep.setFixedSize(220, 45)
        self.btn_mode_dep.setStyleSheet("background-color: #1A2A40; color: #00F2FF; border: 1px solid #00F2FF; font-size: 14px;") # Dark Blue
        self.btn_mode_dep.clicked.connect(lambda: self.set_mode("DEPLOYED")) # Keep dummy connection
        
        header_layout.addWidget(self.btn_mode_launch)
        header_layout.addSpacing(10)
        header_layout.addWidget(self.btn_mode_dep)
        
        main_layout.addWidget(header_frame)
        
        # --- STACKED WIDGET (Launch vs Deployed) ---
        self.stack = QStackedWidget()
        main_layout.addWidget(self.stack)
        
        # === PAGE 1: LAUNCH DASHBOARD (Existing) ===
        page_launch = QWidget()
        content_layout = QHBoxLayout(page_launch) # Bind to page_launch
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(20)
        
        # Move Layout Construction Here...
        
        # === LEFT PANEL: HARDWARE SYSTEMS ===
        left_panel = QFrame()
        left_panel.setObjectName("left_panel_widget") # Required for dynamic panel init
        left_panel.setStyleSheet(".QFrame { border: 2px solid #00F2FF; border-radius: 15px; background-color: #0d1117; }")
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(15, 15, 15, 15)
        left_layout.setSpacing(8)
        
        # Header for Left Panel
        hw_header = QLabel("HARDWARE SYSTEMS // REAL TIME")
        hw_header.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hw_header.setFixedHeight(40)
        hw_header.setStyleSheet("background-color: #66ffcc; color: black; font-size: 18px; font-weight: bold; border-radius: 5px;") # Mint/Cyan
        # Header Row w/ REC Button
        header_row = QHBoxLayout()
        header_row.addWidget(hw_header)
        
        self.btn_rec = QPushButton("REC")
        self.btn_rec.setCheckable(True)
        self.btn_rec.setFixedSize(60, 40)
        self.btn_rec.setStyleSheet("background-color: #330000; color: #ff0000; border: 1px solid #ff0000; border-radius: 5px; font-weight: bold;")
        self.btn_rec.clicked.connect(self.toggle_recording)
        header_row.addWidget(self.btn_rec)
        
        # -- Section: SWARM NODE MATRIX (Replaces old Single-Rocket Nav & Flight Data) --
        
        # We need a grid of 3 Node Status Cards
        self.node_cards_layout = QHBoxLayout()
        self.node_cards_layout.setSpacing(10)
        
        self.node_ui_elements = {} # Dictionary to hold refs to update later
        
        def create_node_card(node_idx):
            card = QFrame()
            card.setStyleSheet("background-color: #0d1117; border: 1px solid #444; border-radius: 8px;")
            card_l = QVBoxLayout(card)
            card_l.setContentsMargins(10, 10, 10, 10)
            
            # Header
            display_name = f"Node {node_idx}"
            header = QLabel(display_name)
            header.setAlignment(Qt.AlignmentFlag.AlignCenter)
            bg_color = "#FF003C" if node_idx == 1 else "#333" # Red for Master
            header.setStyleSheet(f"color: white; font-size: 16px; font-weight: bold; background-color: {bg_color}; padding: 4px; border-radius: 4px;")
            card_l.addWidget(header)
            
            # Icon (Hexagon)
            icon_container = QFrame()
            icon_container.setFixedSize(60, 60)
            icon_l = QVBoxLayout(icon_container)
            icon_l.setContentsMargins(0,0,0,0)
            
            radar = RadarPulseEffect(icon_container)
            radar.setGeometry(0, 0, 60, 60)
            
            lbl_icon = QLabel("⬢") # Unicode Hexagon
            lbl_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl_icon.setStyleSheet("font-size: 28px; color: #00F2FF; background: transparent;")
            icon_l.addWidget(lbl_icon)
            card_l.addWidget(icon_container, 0, Qt.AlignmentFlag.AlignCenter)
            
            # Data Sub-Layout
            data_grid = QGridLayout()
            data_grid.setSpacing(5)
            
            # Role & Status
            lbl_role = QLabel("ROLE: MASTER" if node_idx == 1 else "ROLE: WORKER")
            lbl_role.setStyleSheet("color: #aaa; font-size: 10px; font-weight: bold;")
            data_grid.addWidget(lbl_role, 0, 0)

            lbl_status = QLabel("OFFLINE")
            lbl_status.setStyleSheet("color: #777; font-size: 11px; font-weight: bold;")
            data_grid.addWidget(lbl_status, 0, 1)
            
            # Battery Widget
            batt_widget = BatteryWidget()
            data_grid.addWidget(batt_widget, 0, 2)
            
            card_l.addLayout(data_grid)
            
            # Gauges for Pitch/Temp (Compact)
            gauge_row = QHBoxLayout()
            gauge_pitch = CircularGauge("PITCH", "°", -90, 90, "#00F2FF")
            gauge_temp = CircularGauge("TEMP", "°C", 0, 50, "#FFA500")
            gauge_row.addWidget(gauge_pitch)
            gauge_row.addWidget(gauge_temp)
            card_l.addLayout(gauge_row)
            
            lbl_hdg = QLabel("HEADING: ---")
            lbl_hdg.setStyleSheet("color: #aaa; font-size: 12px;")
            card_l.addWidget(lbl_hdg)
            
            lbl_rssi = QLabel("RSSI: ---")
            lbl_rssi.setStyleSheet("color: #aaa; font-size: 12px;")
            card_l.addWidget(lbl_rssi)

            # Anomaly Overlay (Hidden by default)
            lbl_anomaly = QLabel("SIGNAL ANOMALY DETECTED")
            lbl_anomaly.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl_anomaly.setStyleSheet("background-color: rgba(255, 120, 0, 0.8); color: white; font-weight: bold; font-size: 12px; border-radius: 5px;")
            lbl_anomaly.setVisible(False)
            lbl_anomaly.setFixedHeight(30)
            card_l.addWidget(lbl_anomaly)
            
            # Signal Quality Bar
            sig_bar = QProgressBar()
            sig_bar.setFixedHeight(6)
            sig_bar.setRange(0, 100)
            sig_bar.setTextVisible(False)
            sig_bar.setStyleSheet("""
                QProgressBar { background-color: #222; border: none; border-radius: 3px; }
                QProgressBar::chunk { background-color: #00ff41; border-radius: 3px; }
            """)
            card_l.addWidget(sig_bar)
            
            self.node_ui_elements[node_idx] = {
                'frame': card,
                'header': header,
                'icon': lbl_icon,
                'role': lbl_role,
                'status': lbl_status,
                'hdg': lbl_hdg,
                'rssi': lbl_rssi,
                'gauge_pitch': gauge_pitch,
                'gauge_temp': gauge_temp,
                'batt': batt_widget,
                'anomaly': lbl_anomaly,
                'sig_bar': sig_bar,
                'last_seen': 0
            }
            return card
            
        self.node_cards_layout.addWidget(create_node_card(1))
        self.node_cards_layout.addWidget(create_node_card(2))
        self.node_cards_layout.addWidget(create_node_card(3))
        self.node_cards_layout.addWidget(create_node_card(4))
        
        left_layout.addLayout(self.node_cards_layout)
        left_layout.addSpacing(15)
        
        # Setup LOS Timer
        self.tmr_los = QTimer(self)
        self.tmr_los.timeout.connect(self.check_node_los)
        self.tmr_los.start(1000)

        # Anomaly Flashing Timer
        self.tmr_anomaly = QTimer(self)
        self.tmr_anomaly.timeout.connect(self.toggle_anomaly_flash)
        self.anomaly_flash_state = False
        self.active_anomaly_nodes = set()

        # No Dyn Row needed for Swarm. Just pass left_layout

        
        # -- Section: Hardware Status Row (Temp/Cam/RF) --
        hw_stat_row = QHBoxLayout()
        
        # Helper to make status boxes
        # Helper to make status boxes (Tripled Size)
        def make_stat_box(prefix, var_name):
            f = QFrame()
            f.setStyleSheet("background-color: #2D3E42; border: 1px solid #555; border-radius: 3px;")
            l = QHBoxLayout(f)
            l.setContentsMargins(10,5,10,5)
            # Title
            lbl_title = QLabel(f"{prefix} :")
            lbl_title.setStyleSheet("color: #aaa; font-size: 18px; font-weight: bold;") # Tripled
            l.addWidget(lbl_title)
            # Value
            val = QLabel("---")
            val.setStyleSheet("color: white; font-size: 24px; font-weight: bold;") # Tripled
            l.addWidget(val)
            return f, val
            
        b_temp, self.lbl_temp = make_stat_box("TEMP", "lbl_temp")
        b_cam, self.lbl_cam_status = make_stat_box("CAM", "lbl_cam_status") # Re-using var name
        b_rf, self.lbl_rf_signal = make_stat_box("RF", "lbl_rf_signal")
        
        hw_stat_row.addWidget(b_temp)
        hw_stat_row.addWidget(b_cam)
        hw_stat_row.addWidget(b_rf)
        
        left_layout.addLayout(hw_stat_row)
        
        
        # -- Section: Magnetometer (REMOVED) --
        # mag_grp = QFrame() ... REMOVED

        
        self.lbl_mag_x = QLabel("X : ---")
        self.lbl_mag_y = QLabel("Y : ---")
        self.lbl_mag_z = QLabel("Z : ---")

        
        # -- Section: Internal Env --
        env_grp = QFrame()
        env_grp.setStyleSheet("border: 1px solid #334455; border-radius: 5px;")
        env_layout = QVBoxLayout(env_grp)
        env_layout.setContentsMargins(5,5,5,5)
        env_layout.addWidget(QLabel("PAYLOAD ENV"))
        
        env_vals = QHBoxLayout() # Nested HBox
        env_vals.setContentsMargins(20, 5, 20, 5) 
        
        self.lbl_int_press = QLabel("PRESSURE : ---")
        self.lbl_int_humid = QLabel("HUMID : ---")
        self.lbl_int_press.setStyleSheet("color: white; font-size: 16px;")
        self.lbl_int_humid.setStyleSheet("color: white; font-size: 16px;")
        
        env_vals.addWidget(self.lbl_int_press)
        env_vals.addStretch()
        env_vals.addWidget(self.lbl_int_humid)
        
        env_layout.addLayout(env_vals)
        
        left_layout.addWidget(env_grp)
        
        # -- Section: Battery Bus --
        bat_grp = QFrame()
        bat_grp.setStyleSheet("border: 1px solid #334455; border-radius: 5px;")
        bat_layout = QVBoxLayout(bat_grp)
        bat_layout.setContentsMargins(5,5,5,5)
        bat_layout.addWidget(QLabel("BATTERY BUS"))
        
        bat_vals = QHBoxLayout()
        self.lbl_volt = QLabel("V_BUS : ---") # Mapped to existing
        self.lbl_amp = QLabel("I_BUS : ---")  # Mapped to existing
        self.lbl_cap = QLabel("BATTERY : ---") # Mapped to existing 'lbl_cap'
        for l in [self.lbl_volt, self.lbl_amp, self.lbl_cap]:
            l.setStyleSheet("color: white;")
            bat_vals.addWidget(l)
        bat_layout.addLayout(bat_vals)
        left_layout.addWidget(bat_grp)
        
        # -- Section: Environmental Intelligence --
        # Handled dynamically by init_environment_panel() to allow refresh logic
        pass
        # left_layout.addStretch() # REMOVED to fix spacing above Env Panel
        
        content_layout.addWidget(left_panel, stretch=1)
        
        # === RIGHT PANEL: VISUALIZER ===
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)

        # Hardware Sync & Stability Header
        sync_layout = QHBoxLayout()
        self.lbl_hw_sync = QLabel()
        self.lbl_hw_sync.setFixedSize(14, 14)
        self.lbl_hw_sync.setStyleSheet("background-color: #333; border: 2px solid #555; border-radius: 7px;")
        sync_layout.addWidget(self.lbl_hw_sync)
        sync_layout.addWidget(QLabel("HW SYNC"))
        sync_layout.addStretch()
        
        # Signal Stability Bar
        self.bar_stability = QProgressBar()
        self.bar_stability.setFixedWidth(50)
        self.bar_stability.setFixedHeight(5)
        self.bar_stability.setTextVisible(False)
        self.bar_stability.setStyleSheet("QProgressBar { background: #333; border: none; } QProgressBar::chunk { background-color: #00ff00; }")
        self.bar_stability.setRange(0, 100)
        self.bar_stability.setValue(100)
        sync_layout.addWidget(self.bar_stability)
        
        right_layout.addLayout(sync_layout)
        right_layout.addSpacing(10)
        
        # Top Label (MET)
        self.lbl_met = QLabel("MET : T+ ---")
        self.lbl_met.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_met.setFixedHeight(45)
        self.lbl_met.setStyleSheet("background-color: #66FFCC; color: black; font-size: 20px; font-weight: bold; border-radius: 5px;")
        right_layout.addWidget(self.lbl_met)
        
        right_layout.addSpacing(20)
        
        # Visualizer Label
        right_layout.addWidget(QLabel("3D LIVE VISUALIZER"))
        
        # 3D Visualizer Frame (Container for the GL Widget)
        # We reuse self.attitude_visualizer
        vis_container = QFrame()
        vis_container.setStyleSheet("border: 1px solid #777; border-radius: 20px;")
        vis_layout = QVBoxLayout(vis_container)
        vis_layout.setContentsMargins(1, 1, 1, 1) # Thin border
        
        # Custom Model Visualizer
        self.attitude_visualizer = CustomSatModel()
        # Make background match the container/UI
        self.attitude_visualizer.setBackgroundColor('#0A0A0F') 
        vis_layout.addWidget(self.attitude_visualizer)
        
        right_layout.addWidget(vis_container, stretch=1)
        
        right_layout.addSpacing(20)
        
        # Footer Button/Label
        lbl_profile = QLabel("PROFILE LOADED")
        lbl_profile.setFixedHeight(60)
        lbl_profile.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_profile.setStyleSheet("background-color: #3F1A1A; color: white; font-size: 24px; font-weight: bold; border-radius: 10px; border: 1px solid #550000;")
        right_layout.addWidget(lbl_profile)
        
        content_layout.addWidget(right_panel, stretch=1)
        
        # Finish Page 1
        self.stack.addWidget(page_launch)
        
        # === PAGE 2: DEPLOYED OPS (Sensor Dashboard) ===
        page_deployed = QWidget()
        page_deployed.setObjectName("page_deployed")
        # Main Grid: 2 Rows, 3 Columns
        # Row 0: ADCS (Wireframe) | Camera Panel | Power System
        # Row 1: Environmental    | Comms        | Safety
        
        dep_layout = QGridLayout(page_deployed)
        dep_layout.setContentsMargins(20, 20, 20, 20)
        dep_layout.setSpacing(15)
        
        # --- TITLE STYLE ---
        title_style = "font-size: 14px; font-weight: bold; color: #66ccff; border: none; background: transparent; padding-bottom: 5px;"
        group_style = "QGroupBox { background-color: #0d1117; border: 1px solid #333; border-radius: 8px; margin-top: 20px; } QGroupBox::title { subcontrol-origin: margin; left: 15px; padding: 0 5px 0 5px; }"
        
        # --- 1. ADCS PANEL (Top Left) ---
        pnl_adcs = QGroupBox("ADCS//ATTITUDE CONTROL")
        pnl_adcs.setStyleSheet(group_style + "QGroupBox { border: 1px solid #00F2FF; } QGroupBox::title { color: #00F2FF; }")
        l_adcs = QVBoxLayout(pnl_adcs)
        
        # 3D Wireframe (New Instance for this page)
        self.vis_adcs = CustomSatModel()
        self.vis_adcs.setBackgroundColor('#080a10') # Slightly lighter than #050505
        l_adcs.addWidget(self.vis_adcs, stretch=1)
        
        # Data Labels - Horizontal Row
        l_adcs_data = QHBoxLayout()
        self.lbl_adcs_pitch = QLabel("PITCH: 0.0")
        self.lbl_adcs_roll = QLabel("ROLL: 0.0") 
        self.lbl_adcs_rate = QLabel("RATE: 0.0 DEG/S")
        
        for l in [self.lbl_adcs_pitch, self.lbl_adcs_roll, self.lbl_adcs_rate]:
            l.setStyleSheet("color: #00dd00; font-family: Consolas; font-size: 11px; font-weight: bold;")
            l.setAlignment(Qt.AlignmentFlag.AlignCenter)
            l_adcs_data.addWidget(l)
            
        l_adcs.addLayout(l_adcs_data)
        dep_layout.addWidget(pnl_adcs, 0, 0)
        
        # --- 2. CAMERA PANEL (Top Center) ---
        pnl_cam = QGroupBox("CAMERA PANEL 📷")
        pnl_cam.setStyleSheet(group_style + "QGroupBox { border: 1px solid #444; } QGroupBox::title { color: #66ccff; }")
        l_cam = QVBoxLayout(pnl_cam)
        
        self.lbl_cam_feed = QLabel("NO SIGNAL")
        self.lbl_cam_feed.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_cam_feed.setStyleSheet("background-color: #050505; color: #333; border: 1px solid #222; border-radius: 5px; font-family: 'Courier New'; font-size: 16px; letter-spacing: 2px;")
        self.lbl_cam_feed.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        l_cam.addWidget(self.lbl_cam_feed)
        
        dep_layout.addWidget(pnl_cam, 0, 1)

        # --- 3. POWER SYSTEM (Top Right) ---
        pnl_eps = QGroupBox("POWER SYSTEM")
        pnl_eps.setStyleSheet(group_style + "QGroupBox { border: 1px solid #444; } QGroupBox::title { color: #66ccff; }")
        l_eps = QVBoxLayout(pnl_eps)
        l_eps.setContentsMargins(15, 25, 15, 15)

        # Battery Bar Container
        # Custom Gradient Bar: 76%
        # We can simulate the gradient look with a Chunk style or just a simple style for now.
        # User Image has a distinct "Blue -> Purple" gradient.
        # We'll use a QProgressBar with a linear-gradient stylesheet.
        
        bar_container = QFrame()
        bar_container.setStyleSheet("background: #111; border: 1px solid #333; border-radius: 4px;")
        bar_l = QVBoxLayout(bar_container)
        bar_l.setContentsMargins(2,2,2,2)
        
        self.bar_batt = QProgressBar()
        self.bar_batt.setRange(0, 100)
        self.bar_batt.setValue(76)
        self.bar_batt.setTextVisible(True)
        self.bar_batt.setFormat("%p%")
        self.bar_batt.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.bar_batt.setFixedHeight(25)
        # Gradient: Blue (#66ccff) to Purple (#aa66cc)
        self.bar_batt.setStyleSheet("""
            QProgressBar {
                background-color: transparent;
                border: none;
                color: white;
                font-weight: bold;
            }
            QProgressBar::chunk {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #66ccff, stop:1 #aa66cc);
                border-radius: 2px;
            }
        """)
        bar_l.addWidget(self.bar_batt)
        l_eps.addWidget(bar_container)
        
        lbl_batt_txt = QLabel("BATTERY LEVEL")
        lbl_batt_txt.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_batt_txt.setStyleSheet("color: #777; font-size: 10px; font-weight: bold; margin-top: 2px;")
        l_eps.addWidget(lbl_batt_txt)
        
        l_eps.addSpacing(15)
        
        # Grid for Values: Voltage | Current | Solar
        # 28.4 V | 2.1 A | SOLAR SOURCE
        g_eps = QGridLayout()
        g_eps.setContentsMargins(0,0,0,0)
        g_eps.setSpacing(5)

        def make_eps_box(val, label):
             f = QFrame()
             f.setStyleSheet("background: #0a0a10; border: 1px solid #333; border-radius: 4px;")
             l = QVBoxLayout(f)
             l.setContentsMargins(0,10,0,10)
             l.setSpacing(2)
             v = QLabel(val)
             v.setAlignment(Qt.AlignmentFlag.AlignCenter)
             v.setStyleSheet("color: white; font-weight: bold; font-size: 14px;")
             t = QLabel(label)
             t.setAlignment(Qt.AlignmentFlag.AlignCenter)
             t.setStyleSheet("color: #777; font-size: 10px; font-weight: bold;")
             l.addWidget(v)
             l.addWidget(t)
             return f, v
        
        box_v, self.lbl_eps_volt = make_eps_box("28.4 V", "VOLTAGE")
        box_c, self.lbl_eps_curr = make_eps_box("2.1 A", "CURRENT")
        box_s, self.lbl_eps_src = make_eps_box("SOLAR", "SOURCE")
        
        g_eps.addWidget(box_v, 0, 0)
        g_eps.addWidget(box_c, 0, 1)
        g_eps.addWidget(box_s, 0, 2)
        
        l_eps.addLayout(g_eps)
        l_eps.addStretch() # Push to top
        
        dep_layout.addWidget(pnl_eps, 0, 2)
        
        # --- 4. ENVIRONMENTAL CONTROL (Bottom Left) ---
        pnl_env = QGroupBox("ENVIRONMENTAL CONTROL")
        pnl_env.setStyleSheet(group_style + "QGroupBox { border: 1px solid #444; } QGroupBox::title { color: #66ccff; }")
        l_env = QVBoxLayout(pnl_env)
        l_env.setContentsMargins(20, 30, 20, 20)
        
        # List of Values
        form_env = QGridLayout()
        form_env.setHorizontalSpacing(30)
        form_env.setVerticalSpacing(10)
        
        lbl_t_tag = QLabel("TEMP:")
        lbl_p_tag = QLabel("PRESS:")
        lbl_h_tag = QLabel("HUMID:")
        
        self.lbl_env_temp = QLabel("24.0C")
        self.lbl_env_press = QLabel("1013hPa")
        self.lbl_env_humid = QLabel("45%")
        
        for l in [lbl_t_tag, lbl_p_tag, lbl_h_tag]:
            l.setStyleSheet("color: #888; font-weight: bold; font-size: 14px;")
            l.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            
        for l in [self.lbl_env_temp, self.lbl_env_press, self.lbl_env_humid]:
            l.setStyleSheet("color: white; font-weight: bold; font-size: 14px;")
            l.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            
        form_env.addWidget(lbl_t_tag, 0, 0)
        form_env.addWidget(self.lbl_env_temp, 0, 1)
        form_env.addWidget(lbl_p_tag, 1, 0)
        form_env.addWidget(self.lbl_env_press, 1, 1)
        form_env.addWidget(lbl_h_tag, 2, 0)
        form_env.addWidget(self.lbl_env_humid, 2, 1)
        
        l_env.addLayout(form_env)
        l_env.addStretch()
        
        # Button: AIR QUALITY : GOOD (Green Gradient)
        self.btn_air_qual = QPushButton("AIR QUALITY : GOOD")
        self.btn_air_qual.setFixedHeight(40)
        self.btn_air_qual.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #66cc66, stop:1 #44aa44);
                color: black;
                font-weight: bold;
                border-radius: 5px;
                border: none;
                font-size: 13px;
            }
        """)
        l_env.addWidget(self.btn_air_qual)
        
        dep_layout.addWidget(pnl_env, 1, 0)
        
        # --- 5. COMMS // GROUND LINK (Bottom Center) ---
        pnl_comms = QGroupBox("COMMS//GROUND LINK")
        pnl_comms.setStyleSheet(group_style + "QGroupBox { border: 1px solid #444; } QGroupBox::title { color: #66ccff; }")
        l_comms = QVBoxLayout(pnl_comms)
        l_comms.setContentsMargins(20, 30, 20, 20)
        
        l_comms.addWidget(QLabel("SIGNAL INTEGRITY (RSSI)"))
        
        # RSSI Bar (Purple Gradient)
        self.bar_rssi = QProgressBar()
        self.bar_rssi.setRange(0, 100) 
        self.bar_rssi.setValue(100)
        self.bar_rssi.setFormat("100%")
        self.bar_rssi.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.bar_rssi.setFixedHeight(25)
        self.bar_rssi.setStyleSheet("""
            QProgressBar {
                background-color: #111;
                border: none;
                color: white;
                font-weight: bold;
                border-radius: 4px;
            }
            QProgressBar::chunk {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #6644aa, stop:1 #9966ff);
                border-radius: 4px;
            }
        """)
        l_comms.addWidget(self.bar_rssi)
        
        l_comms.addSpacing(10)
        
        self.lbl_rssi_val = QLabel("-42 dBm")
        self.lbl_rssi_val.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_rssi_val.setStyleSheet("color: white; font-size: 16px; font-weight: bold;")
        l_comms.addWidget(self.lbl_rssi_val)
        
        self.lbl_comms_status = QLabel("LINK NOMINAL")
        self.lbl_comms_status.setStyleSheet("color: #9966ff; font-weight: bold; font-size: 12px; margin-top: 5px;")
        self.lbl_comms_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        l_comms.addWidget(self.lbl_comms_status)
        
        l_comms.addStretch()
        
        dep_layout.addWidget(pnl_comms, 1, 1)

        # --- 6. ORBITAL SAFETY // PROXIMITY (Bottom Right) ---
        pnl_safe = QGroupBox("ORBITAL SAFETY//PROXIMITY")
        pnl_safe.setStyleSheet(group_style + "QGroupBox { border: 1px solid #444; } QGroupBox::title { color: #66ccff; }")
        l_safe = QVBoxLayout(pnl_safe)
        l_safe.setContentsMargins(15, 25, 15, 15)

        # Radar Widget
        self.radar_widget = RadarWidget()
        # Scale it down slightly if needed to fit
        self.radar_widget.setFixedSize(140, 140)
        
        # Center the radar
        l_radar_cont = QHBoxLayout()
        l_radar_cont.addStretch()
        l_radar_cont.addWidget(self.radar_widget)
        l_radar_cont.addStretch()
        l_safe.addLayout(l_radar_cont)
        
        l_safe.addStretch()
        
        # Button: PATH CLEAR (Olive/Green Gradient)
        self.lbl_coll_warn = QLabel("PATH CLEAR")
        self.lbl_coll_warn.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_coll_warn.setFixedHeight(40)
        self.lbl_coll_warn.setStyleSheet("""
            QLabel {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #779944, stop:1 #557733);
                color: #ddffdd;
                font-weight: bold;
                border-radius: 5px;
                border: none;
                font-size: 14px;
                letter-spacing: 1px;
            }
        """)
        l_safe.addWidget(self.lbl_coll_warn)
        
        dep_layout.addWidget(pnl_safe, 1, 2)
        
        # Set Row Stretches to be equal
        dep_layout.setRowStretch(0, 1)
        dep_layout.setRowStretch(1, 1)
        
        self.stack.addWidget(page_deployed)

        
        # main_layout.addLayout(content_layout) # REPLACED BY STACK
        
        # === END OF NEW LAYOUT ===
        
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        
        self.log("[SYSTEM] HARDWARE MIRROR INITIALIZED.")
        
        # Enforce Offline State (No Ghost Data on Startup)
        self.set_offline_state()
        
        # Start Location Fetcher
        self.fetch_device_location()

        # Initialize Environment Panel
        self.init_environment_panel()
        self.start_weather_service() # Fetch weather data on startup
        
        # --- START BACKGROUND THREADS ---
        # Start only after UI is fully built to prevent AttributeErrors
        self.thread_udp.start()
        self.thread_serial.start()
        self.tmr_watchdog.start(500)
        self.tmr_typewriter.start(100) # Start Typewriter

        # Camera Logic Removed to prevent lag

    def log(self, message):
        """Buffers messages for the typewriter effect."""
        self.log_queue.append(str(message))

    def _typewriter_tick(self):
        """Processes the log queue and updates StatusBar."""
        if self.log_queue:
             msg = self.log_queue.pop(0)
             self.status_bar.showMessage(msg, 5000)
             # Also print to terminal for debug
             print(f"[GUI] {msg}")

    def fetch_device_location(self):
        """Fetches Real Device IP Location in bg thread."""
        def run():
            try:
                self.log("[NAV] ACQUIRING DEVICE LOCATION...")
                with urllib.request.urlopen("https://ipinfo.io/json", timeout=3) as url:
                    data = json.loads(url.read().decode())
                    loc = data.get('loc', '0,0').split(',')
                    lat = float(loc[0])
                    lon = float(loc[1])
                    city = data.get('city', 'Unknown')
                    
                    # Schedule UI Update on Main Thread via Signal?
                    # Since we are simple, we can use QMetaObject.invokeMethod or a new signal.
                    # Creating a signal on the fly is tricky.
                    # Best practice: Use the existing update_ui_safe or a new signal.
                    # But defining signal outside class is hard now.
                    # We can use QTimer.singleShot(0, lambda: ...) to run on main thread?
                    # No, lambda in thread runs in thread.
                    # We need a proper signal.
                    
                    self.hw_update_signal.emit({'cmd': 'LOCATION_UPDATE', 'lat': lat, 'lon': lon, 'city': city})
                    
            except Exception as e:
                print(f"Location Error: {e}")
                
        threading.Thread(target=run, daemon=True).start()

    def set_mode(self, mode):
        """Switches Dashboard Mode (LAUNCH vs. DEPLOYED)."""
        if self.mode == mode: return
        
        self.mode = mode
        self.log(f"[SYSTEM] SWITCHING MODE TO: {mode}")
        
        if mode == "LAUNCH":
            self.stack.setCurrentIndex(0)
            # Highlight Launch, Dim Deployed
            self.btn_mode_launch.setStyleSheet("background-color: #C0A040; color: black; font-size: 14px; border: 2px solid white;")
            self.btn_mode_dep.setStyleSheet("background-color: #1A2A40; color: #00F2FF; border: 1px solid #00F2FF; font-size: 14px;")
            
        elif mode == "DEPLOYED":
            self.stack.setCurrentIndex(1)
            # Highlight Deployed, Dim Launch
            self.btn_mode_launch.setStyleSheet("background-color: #1A2A40; color: #C0A040; border: 1px solid #C0A040; font-size: 14px;")
            self.btn_mode_dep.setStyleSheet("background-color: #00aaaa; color: white; border: 2px solid white; font-size: 14px;")

    def start_met_timer(self):
        """Called by Handshake Signal from AI Mirror or Launch Button"""
        if self.met_running:
            return # Prevent reset
            
        self.met_start_time = time.time()
        self.met_running = True
        self.tmr_met.start(100)
        self.log("[SYNC] MISSION ELAPSED TIME (MET) STARTED.")
        self.status_light.setText("MISSION ACTIVE")
        self.status_light.setStyleSheet("background-color: #00ff00; color: black;")

    def update_met(self):
        if not self.met_running or self.met_start_time is None:
             self.lbl_met.setText("MET: T+ 00:00:00")
             return
             
        elapsed = time.time() - self.met_start_time
        # fmt = 00:00:00
        m, s = divmod(int(elapsed), 60)
        h, m = divmod(m, 60)
        self.lbl_met.setText(f"MET: T+ {h:02}:{m:02}:{s:02}")
        
    def on_hw_update(self, data):
        """Handle internal async updates (Location, etc)."""
        cmd = data.get('cmd')
        if cmd == 'LOCATION_UPDATE':
            lat = data.get('lat', 0.0)
            lon = data.get('lon', 0.0)
            city = data.get('city', 'Unknown')
            
            self.lbl_gps_lat.setText(f"LAT: {lat:.4f}")
            self.lbl_gps_lon.setText(f"LON: {lon:.4f}")
            self.log(f"[NAV] DEVICE LOCKED: {city} ({lat:.4f}, {lon:.4f})")


    def closeEvent(self, event):
        """Proper shutdown of all hardware listeners."""
        self.thread_udp.stop()
        self.thread_serial.stop()
        super().closeEvent(event)

    def on_udp_packet(self, packet):
        """
        Handles incoming telemetry packets with DSP Pipeline.
        1. Kalman Filtering (Denoise)
        2. Drift Nullification (Stationary Lock)
        3. Updates UI via _update_ui_safe
        """
        self.last_packet_time = time.time()
        
        # --- 1. Extract Raw Data ---
        # Handle Nested Packet Structure
        if 'hw' in packet and 'telemetry' in packet['hw']:
            telem = packet['hw']['telemetry']
            # Cache for AI Fusion
            self.current_env = packet['hw'].get('env', {})
            self.current_kinematics = packet['hw'].get('kinematics', {})
            
            r_raw = telem.get('roll', 0.0)
            p_raw = telem.get('pitch', 0.0)
            y_raw = telem.get('yaw', 0.0)
        else:
            return # Malformed packet protection
            
        # --- 2. DSP: ATTITUDE SMOOTHING (Complementary Filter) ---
        acc = packet['hw'].get('accel', {})
        ax, ay, az = acc.get('x', 0.0), acc.get('y', 0.0), acc.get('z', 1.0)
        
        accel_data = (ax, ay, az)
        gyro_data = (packet['hw'].get('gyro', {}).get('x', 0), 
                     packet['hw'].get('gyro', {}).get('y', 0), 
                     packet['hw'].get('gyro', {}).get('z', 0))
        
        # Smooth Pitch/Roll for 3D Sync (Requires dt)
        now = time.time()
        if not hasattr(self, '_last_cf_time'):
            self._last_cf_time = now
        dt = now - self._last_cf_time
        self._last_cf_time = now
        # Clamp dt to avoid instabilities after signal gaps
        if dt <= 0 or dt > 0.2: dt = 0.05
        
        p_smoothed = self.cf_pitch.update(p_raw, gyro_data[0], dt) 
        r_smoothed = self.cf_roll.update(r_raw, gyro_data[1], dt)
        y_smoothed = self.kf_yaw.update(y_raw) # Use KF for yaw (heading stability)
        
        # --- 3. Drift Nullification ---
        if not hasattr(self, '_last_raw_yaw'):
            self._last_raw_yaw = y_smoothed
            self._stable_yaw = y_smoothed
            
        diff = y_smoothed - self._last_raw_yaw
        if abs(diff) > 0.05:
            self._stable_yaw += diff
        self._last_raw_yaw = y_smoothed
        
        # Apply Corrections
        y_corr = (self._stable_yaw - self.baseline_yaw)
        r_corr = r_smoothed - self.base_offsets['roll']
        p_corr = p_smoothed - self.base_offsets['pitch']

        # --- 4. Inject CLEAN Data for UI ---
        packet['hw']['telemetry']['roll'] = r_corr
        packet['hw']['telemetry']['pitch'] = p_corr
        packet['hw']['telemetry']['yaw'] = y_corr % 360
        
        # --- 5. Delegate to UI Updater ---
        self._update_ui_safe(packet)
        
        # --- 6. Data Harvester (Background) ---
        if self.is_recording and self.record_writer:
             try:
                 acc = packet['hw'].get('accel', {})
                 row = [
                     time.time(),
                     r_raw, p_raw, y_raw, # Log RAW for debugging
                     acc.get('x', 0), acc.get('y', 0), acc.get('z', 0)
                 ]
                 self.record_writer.writerow(row)
             except:
                 pass


    def update_connection_status(self, connected):
        """Updates the Hardware Sync Indicator."""
        if connected:
            self.lbl_hw_sync.setStyleSheet("background-color: #00ff00; border: 2px solid #00ff00; border-radius: 7px; box-shadow: 0 0 10px #00ff00;")
            self.hw_link_established = True
            
            # Reset Visualizers to Active Color
            self.attitude_visualizer.set_gray(False)
            if hasattr(self, 'vis_adcs'):
                self.vis_adcs.set_gray(False)
            
            # Hide Warning
            self.status_bar.clearMessage()
            self.status_bar.setStyleSheet("background-color: #222; color: #00ff00;")
            
            self.status_light.setText("HARDWARE LINK: ONLINE")
            self.status_light.setStyleSheet("background-color: #00ff00; color: black; padding: 15px; font-weight: bold; font-size: 16px;")
        else:
             self._on_telemetry_timeout()
             
    def update_serial_status(self, connected):
        global HARDWARE_ACTIVE
        if connected:
             HARDWARE_ACTIVE = True
             self.lbl_hw_sync.setText("SERIAL LINK ACTIVE")
             self.lbl_hw_sync.setStyleSheet("background-color: #00ff00; border: 2px solid #BC00FF; color: black; font-weight: bold;")
             self.hw_link_established = True
             
             # Reset Visualizers
             self.attitude_visualizer.set_gray(False)
             if hasattr(self, 'vis_adcs'):
                 self.vis_adcs.set_gray(False)
          
    def check_watchdog(self):
        # 1. Global Link Timeout
        if time.time() - self.last_packet_time > 5.0:
            if self.hw_link_established:
                self.global_emergency_reset()
        
        # 2. Individual Node timeouts (Heartbeat Logic: 2s threshold)
        now = time.time()
        for idx, ui in self.node_ui_elements.items():
            current_status = ui['status'].text()
            if "ONLINE" in current_status or "ACTIVE" in current_status:
                if now - ui.get('last_seen', 0) > 2.0:
                    ui['status'].setText("STATUS: GHOST")
                    ui['status'].setStyleSheet("color: #FF00FF; font-size: 11px; font-weight: bold; text-shadow: 0 0 5px #FF00FF;")
                    ui['frame'].setStyleSheet("background-color: #1a0a1a; border: 1px solid #FF00FF; border-radius: 8px;")
                    self.log(f"[WATCHDOG] Node {idx} transitioned to GHOST (Heartbeat Lost).")
                    self.node_state_changed.emit(idx, "GHOST")
                 
    def start_weather_service(self):
        """Helper to trigger weather fetch after mainloop starts."""
        self.fetch_environment_data()
                 
    def set_offline_state(self):
        """Forces the UI into the 'NO SIGNAL' / Disconnected state."""
        global HARDWARE_ACTIVE
        HARDWARE_ACTIVE = False
        self.hw_link_established = False
        
        # 1. Visual State: RED SYNC Bar (Solid Red)
        self.lbl_hw_sync.setStyleSheet("background-color: #ff0000; border: 2px solid #ff0000; border-radius: 7px;")
        self.status_bar.showMessage("⚠️ SIGNAL LOST - CHECK DATA LINK", 0)
        
        # Telemetry Text -> NO SIGNAL / ---
        for label_name, text in [
            ('lbl_alt', "ALTITUDE (km): ---"),
            ('lbl_vel', "VELOCITY: ---"),
            ('lbl_gps_lat', "LAT: ---"),
            ('lbl_gps_lon', "LON: ---"),
            ('lbl_gps_head', "HDG: ---"),
            ('lbl_pitch', "PITCH: ---"),
            ('lbl_roll', "ROLL: ---"),
            ('lbl_mag_x', "X: --"),
            ('lbl_mag_y', "Y: --"),
            ('lbl_mag_z', "Z: --"),
            ('lbl_g_force', "G-FORCE: --")
        ]:
            if hasattr(self, label_name):
                getattr(self, label_name).setText(text)
        
        # 3. 3D Wireframe -> Gray (Searching)
        if hasattr(self, 'attitude_visualizer'):
            self.attitude_visualizer.set_gray(True)
        if hasattr(self, 'vis_adcs'):
            self.vis_adcs.set_gray(True)
        
        # 4. Clear Buffers & Gauges
        if hasattr(self, 'bar_g_force'):
            self.bar_g_force.setValue(0)
        
        # DSP Reset
        if hasattr(self, 'signal_buffer'):
            self.signal_buffer.clear()
        if hasattr(self, 'bar_stability'):
            self.bar_stability.setValue(0)
            self.bar_stability.setStyleSheet("QProgressBar { background: #333; border: none; }")
        
        # 5. Disable Controls (Safety Lock)
        # 5. Disable Controls (Safety Lock)
        self.btn_rec.setEnabled(False)

    def global_emergency_reset(self):
         """Executes Hard Reset: Visual Disconnect & Safety Lock."""
         # 1. Logging (Once)
         self.log_event("[CRITICAL] SIGNAL LOST. EMERGENCY RESET.")
         
         # 2. Enforce Offline State
         self.set_offline_state()
         
         # Save State for Recovery
         self.save_session_recovery()

    def load_session_recovery(self):
        try:
            if os.path.exists("session_recovery.json"):
                with open("session_recovery.json", "r") as f:
                    data = json.load(f)
                    self.start_lat = data.get("lat", self.start_lat)
                    self.start_lon = data.get("lon", self.start_lon)
                    # Skip UI update to prevent ghost data on startup
                    self.log(f"[SYSTEM] SESSION RECOVERED: {self.start_lat}, {self.start_lon}")
        except Exception as e:
            print(f"[SYSTEM] RECOVERY LOMATCH_FAILED_SKIP: {e}")

    def save_session_recovery(self):
        try:
            data = {"lat": self.start_lat, "lon": self.start_lon}
            with open("session_recovery.json", "w") as f:
                json.dump(data, f)
            print("[SYSTEM] SESSION SAVED.")
        except Exception as e:
            print(f"[SYSTEM] RECOVERY SAVE FAILED: {e}")

    def update_delta(self, ai_alt):
        # Called by Main to compare
        
        # PRIORITY GUARD: If Hardware is Active, AI cannot write to Dashboard
        if self.hw_link_established:
            return
            
        # Since we don't have real alt yet (no BMP280 in packet), we use dummy 0 or sensor value.
        hw_alt = 0 # Placeholder until BMP280 parsed
        diff = abs(ai_alt - hw_alt)
        self.lbl_delta.setText(f"TRAJECTORY VARIANCE: {diff:.3f} km")
        if diff > 10:
             self.lbl_delta.setStyleSheet("color: red; border: 1px solid red;")
        else:
             self.lbl_delta.setStyleSheet("color: #00ff00; border: 1px solid #00ff00;")

    def trigger_rezero(self):
        """Resets the visualizer baseline to current attitude & Persists."""
        if hasattr(self, 'current_rpy'):
             r, p, y = self.current_rpy
             
             # Store Offsets relative to RAW reading (which is r, p + existing offset)
             # Actually, simpler: Current Display = Raw - Offset.
             # We want Current Display to be 0.
             # So New_Offset = Raw.
             # Raw = Current Display + Old_Offset.
             
             self.base_offsets['roll'] += r
             self.base_offsets['pitch'] += p
             # Yaw is handled specially by baseline_yaw in legacy code, but let's unify or keep separate.
             # Legacy uses self.baseline_yaw for Yaw. I will respect that for Yaw, 
             # but user specifically asked for "RE-ZERO SENSOR" persistence.
             # I'll save self.baseline_yaw too if possible, but it depends on 'stable_yaw'.
             # Let's stick to valid Roll/Pitch offsets for now as they are absolute.
             
             self.save_calibration()
             
             self.log("[SYSTEM] SENSOR RE-ZEROED & SAVED.")
             self.status_bar.showMessage("CALIBRATION SAVED", 3000)

    def load_calibration(self):
        try:
            with open('sensor_config.json', 'r') as f:
                self.base_offsets = json.load(f)
            self.log("[SYSTEM] CALIBRATION LOADED.")
        except:
            pass # defaults 0

    def save_calibration(self):
        try:
            with open('sensor_config.json', 'w') as f:
                json.dump(self.base_offsets, f)
        except Exception as e:
            print(f"Save Calib Error: {e}")

    def toggle_recording(self):
        if self.btn_rec.isChecked():
            self.is_recording = True
            try:
                self.record_file = open('data/training_raw.csv', 'w', newline='')
                self.record_writer = csv.writer(self.record_file)
                self.record_writer.writerow(['timestamp', 'roll', 'pitch', 'yaw', 'ax', 'ay', 'az'])
                self.log("[REC] TRAINING DATA STARTED.")
            except Exception as e:
                self.log(f"[ERR] REC FAILED: {e}")
                self.btn_rec.setChecked(False)
        else:
            self.is_recording = False
            if self.record_file:
                self.record_file.close()
                self.record_file = None
            self.log("[REC] CAPTURE SAVED.")

    def toggle_stealth_mode(self):
        """Switches the UI between Normal and Stealth (UUID) view."""
        self.stealth_mode_active = self.btn_stealth.isChecked()
        mode_str = "ACTIVE" if self.stealth_mode_active else "DEACTIVATED"
        self.log(f"[SECURITY] STEALTH IDENTITY {mode_str}.")
        
        # Trigger immediate refresh of labels
        for node_idx, ui in self.node_ui_elements.items():
            if self.stealth_mode_active:
                # Stealth View
                ui['role'].setVisible(False) # Hide 'Role' column equivalent
                ui['header'].setText(f"0x{SECURE_UUID[:8].upper()}...") # Mask with common UUID prefix
                ui['header'].setStyleSheet("color: white; font-size: 14px; font-weight: bold; background-color: #00FF41; padding: 4px; border-radius: 4px;") # All Neon Green
                ui['icon'].setStyleSheet("font-size: 28px; color: #888;") # Grey Hexagon
            else:
                # Normal View
                ui['role'].setVisible(True)
                name = f"Node {node_idx}"
                ui['header'].setText(name)
                bg = "#FF003C" if node_idx == 1 else "#333"
                ui['header'].setStyleSheet(f"color: white; font-size: 16px; font-weight: bold; background-color: {bg}; padding: 4px; border-radius: 4px;")
                ui['icon'].setStyleSheet("font-size: 28px; color: #00F2FF;") # Cyan Hexagon

    def toggle_anomaly_flash(self):
        """Toggles the visibility and color of anomaly overlays."""
        self.anomaly_flash_state = not self.anomaly_flash_state
        for node_idx in list(self.active_anomaly_nodes):
            if node_idx in self.node_ui_elements:
                ui = self.node_ui_elements[node_idx]
                ui['anomaly'].setVisible(True)
                if self.anomaly_flash_state:
                    ui['frame'].setStyleSheet("background-color: #FF7800; border: 3px solid white; border-radius: 8px;")
                else:
                    ui['frame'].setStyleSheet("background-color: #0d1117; border: 3px solid #FF7800; border-radius: 8px;")

    def trigger_anomaly_alert(self, node_idx=1):
        """Starts the anomaly flashing sequence."""
        self.active_anomaly_nodes.add(node_idx)
        if not self.tmr_anomaly.isActive():
            self.tmr_anomaly.start(400) # Fast flash
        # Auto-reset after 10 seconds
        QTimer.singleShot(10000, lambda: self.reset_anomaly_alert(node_idx))

    def reset_anomaly_alert(self, node_idx):
        """Stops the anomaly flash and hides overlay."""
        if node_idx in self.active_anomaly_nodes:
            self.active_anomaly_nodes.remove(node_idx)
        
        if not self.active_anomaly_nodes:
            self.tmr_anomaly.stop()
        
        if node_idx in self.node_ui_elements:
            ui = self.node_ui_elements[node_idx]
            ui['anomaly'].setVisible(False)
            # Revert to normal border
            if self.stealth_mode_active:
                ui['frame'].setStyleSheet("background-color: #0d1117; border: 1px solid #00FF41; border-radius: 8px;")
            else:
                ui['frame'].setStyleSheet("background-color: #0d1117; border: 1px solid #00F2FF; border-radius: 8px;")

    # --- DEAD CODE REMOVED ---
    

    def _reset_timeout_flag(self):
        """Reset timeout flag when data resumes."""
        self._timeout_logged = False

    # SETUP LOGIC MOVED TO FLIGHTCONTROLWINDOW


    # --- SIMULATION CONTROL REMOVED ---



    def add_glow(self, widget, color="#ffaa00", blur=20):
        eff = QGraphicsDropShadowEffect()
        eff.setBlurRadius(blur)
        eff.setColor(QColor(color))
        eff.setOffset(0, 0)
        widget.setGraphicsEffect(eff)

    def remove_glow(self, widget):
        widget.setGraphicsEffect(None)

    def log(self, message):
        # 0. Anti-Spam Filter
        # If message is identical to the last one, ignore it
        if hasattr(self, '_last_log_msg') and self._last_log_msg == message:
            return
            
        self._last_log_msg = message
        timestamp = time.strftime("[%H:%M:%S] ")
        full_msg = timestamp + str(message)
        
        # 1. Add to Queue
        self.log_queue.append(full_msg)
        if len(self.log_queue) > 50:
            self.log_queue.pop(0) # Keep buffer small
        
        # 2. Trigger Typewriter
        if not self.tmr_typewriter.isActive():
            self.tmr_typewriter.start(20) # Fast typewriter

    # Legacy Log Logic Removed

            # Or assume the user is happy with the text appearing via typewriter.
            # Let's skip the actual text-editing cursor for now to avoid bugs, 
            # unless I use a dedicated cursor label next to the text edit.
            pass

    def _check_heartbeat(self):
        # 3 seconds timeout for Heartbeat
        if time.time() - self.last_data_ts > 3.0:
            # Flashing Red
            if int(time.time() * 4) % 2 == 0: 
                 self.lbl_hw_sync.setStyleSheet("background-color: #ff0000; border: 2px solid #ff0000; border-radius: 7px;")
            else:
                 self.lbl_hw_sync.setStyleSheet("background-color: #330000; border: 2px solid #550000; border-radius: 7px;")
        else:
             # Green/Active
             self.lbl_hw_sync.setStyleSheet("background-color: #00ff00; border: 2px solid #00ff00; border-radius: 7px;")

    def get_vocal_node_name(self, node_id, raw_uuid=None):
        """Returns a name optimized for Mission Control TTS based on stealth mode."""
        
        # Phonetic mapping for stealth
        phonetics = {
            '0': 'Zero', '1': 'One', '2': 'Two', '3': 'Three', '4': 'Four',
            '5': 'Five', '6': 'Six', '7': 'Seven', '8': 'Eight', '9': 'Niner',
            'a': 'Alpha', 'b': 'Bravo', 'c': 'Charlie', 'd': 'Delta', 'e': 'Echo', 'f': 'Foxtrot'
        }
        
        if self.stealth_mode_active:
            # Use last 4 digits of UUID or ID
            target = str(raw_uuid) if raw_uuid else str(node_id)
            suffix = target[-4:] if len(target) >= 4 else target
            
            vocal_id = " ".join([phonetics.get(c.lower(), c) for c in suffix])
            return f"Satellite {vocal_id}"
        else:
            # Friendly names
            if node_id == 1 or node_id == "PiMaster-01" or node_id == MASTER_UUID:
                return "Master Node"
            elif node_id == 2:
                return "Rover One"
            elif node_id == 3:
                return "Rover Two"
            elif node_id == 4:
                return "Rover Three"
            return f"Node {node_id}"

    def update_ui(self, packet):
        """Thread-safe wrapper for HardwareManager callback."""
        self.hw_update_signal.emit(packet)

    def update_graphs(self, packet):
        # Placeholder for future graph logic
        pass

    def update_map(self, packet):
        # Placeholder for future map logic
        if hasattr(self, 'tac_map'):
             # self.tac_map.update_position(...)
             pass

    def update_max_q(self, q_val):
        """DEPRECATED: Called by AI Window Bridge. Swarm does not use Max-Q."""
        pass

    @pyqtSlot(str)
    def on_mission_event(self, event_str):
        """Handle Bridge Signals from AI Window"""
        if "T-minus 10" in event_str:
            # IGNITION SEQUENCE: SWITCH TO ACTIVE LOGGING
            # Fetch Weather Baseline (from self env state)
            temp = self.lbl_temp.text()
            summary = f"TEMP_LOG={temp}"
            self.logger.start_active(summary)
            self.log("[LOG] SWITCHED TO ACTIVE FLIGHT RECORDER (50Hz)")
            
    @pyqtSlot(float, float)
    def update_gnc_delta(self, pitch_delta, waste):
        """Receive GNC stats from AI for logging"""
        self.last_delta_pitch = pitch_delta
        self.last_waste_factor = waste

    def purge_breached_node(self):
        """Sends a UDP kill-signal to the Pi and blacks out the breached satellite icon."""
        if not self.current_breach_uuid:
            return
            
        self.log(f"[SECURITY] PURGING NODE {self.current_breach_uuid}...")
        
        # 1. Send UDP Kill-Signal to Pi (Port 4211)
        kill_pkt = {
            "CMD": "PURGE_LOCK",
            "target_uuid": self.current_breach_uuid,
            "ts": time.time()
        }
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.sendto(json.dumps(kill_pkt).encode(), ("127.0.0.1", 4211)) # Assuming Pi/Local
            sock.close()
        except Exception as e:
            self.log(f"[ERROR] Failed to send purge command: {e}")

        # 2. Black out Hexagon
        # Try to find node ID associated with UUID or index
        try:
            nid = int(self.current_breach_uuid)
            if nid in self.node_ui_elements:
                card = self.node_ui_elements[nid]
                card['icon'].setStyleSheet("font-size: 28px; color: #000000;")
                card['status'].setText("STATUS: PURGED")
                card['status'].setStyleSheet("color: #444; font-weight: bold;")
        except:
            pass

        # 3. Reset Overlay
        self.overlay_active = False
        self.overlay_frame.hide()
        self.pulse_anim.stop()
        self.lbl_security_flash.hide()
        
    def recursive_merge(self, update, state):
        """
        Recursively merges 'update' dict into 'state' dict.
        Used to persist data when partial packets arrive.
        """
        for k, v in update.items():
            if isinstance(v, collections.abc.Mapping):
                state[k] = self.recursive_merge(v, state.get(k, {}))
            else:
                state[k] = v
        return state

    def resizeEvent(self, event):
        """Keep security flash labels and overlays full-screen on resize."""
        super().resizeEvent(event)
        if hasattr(self, 'lbl_security_flash'):
            self.lbl_security_flash.setGeometry(self.rect())
        if hasattr(self, 'overlay_frame'):
            self.overlay_frame.setGeometry(self.rect())
        if hasattr(self, 'session_lock_overlay'):
            self.session_lock_overlay.setGeometry(self.rect())

    def _update_ui_safe(self, packet):
        """Refactored UI Update Logic (Clean & Direct Mapping)"""
        if self.is_session_locked:
            return # Block updates while locked
        
        # 0. Per-Node Data Persistence (Anti-Flicker)
        # Each node's cache is isolated so node 2 data doesn't bleed into node 3.
        node_id_for_cache = packet.get('node_id', packet.get('id', 0))
        if not hasattr(self, 'node_packet_cache'):
            self.node_packet_cache = {}
        if node_id_for_cache not in self.node_packet_cache:
            self.node_packet_cache[node_id_for_cache] = {}
            
        # Merge new data into THIS node's cache only
        self.recursive_merge(packet, self.node_packet_cache[node_id_for_cache])
        
        # Use THIS NODE's cached data for rendering
        render_data = self.node_packet_cache[node_id_for_cache]
        
        # Keep backward compat for any code that reads self.cached_packet
        self.cached_packet = render_data
        
        # --- 0a. SECURITY EVENT HANDLING ---
        phenom = packet.get('phenomenon', "")
        status = packet.get('status', "")
        source_ip = packet.get('ip', "")
        sec_status = packet.get('security_status', "")
        
        # 1. Handle Security Breach Visuals (Overlay)
        if phenom == "PHENO: SECURITY_BREACH" or sec_status == "BREACH":
            if not self.overlay_active:
                self.overlay_active = True
                self.overlay_frame.setGeometry(self.rect()) # Ensure full screen resize
                self.overlay_frame.show()
                self.overlay_frame.raise_()
                self.pulse_anim.start()
                self.current_breach_uuid = packet.get("node_id", packet.get("id", "Unknown"))
                self.log(f"!!! EMERGENCY: CRITICAL SECURITY BREACH (Node: {self.current_breach_uuid})")
                self.voice.speak(f"Warning. Security breach detected on Node {self.current_breach_uuid}. Initiating autonomous quarantine.")
        
        # 2. Handle Quarantine Confirmations
        if status.startswith("QUARANTINED_"):
            q_ip = status.replace("QUARANTINED_", "")
            # Find node ID mapped to this IP
            for ip, nid in list(self.ip_to_node_map.items()):
                if ip == q_ip:
                    self.log(f"[SECURITY] ISOLATING BREACHED NODE {nid} ({ip})")
                    if nid in self.node_ui_elements:
                        card = self.node_ui_elements[nid]
                        card['status'].setText("STATUS: VOID")
                        card['status'].setStyleSheet("color: #FF0000; font-weight: bold;")
                        # Remove from grid
                        self.node_cards_layout.removeWidget(card['frame'])
                        card['frame'].hide()
        
        # 3. Stop Breach Flash if user nominalized or mission reset (Manual trigger for now)
        if status == "MISSION_NOMINAL":
            self.is_breach_active = False
            self.overlay_active = False
            self.anim_security.stop()
            self.pulse_anim.stop()
            self.lbl_security_flash.hide()
            self.overlay_frame.hide()

        if phenom and phenom != "NONE" and phenom != "PHENO: SECURITY_BREACH":
            if not hasattr(self, 'last_voice_phenom') or self.last_voice_phenom != phenom:
                node_id = packet.get('node_id', packet.get('id', 0))
                uuid_label = packet.get('id', 'Unknown Node')
                name = self.get_vocal_node_name(node_id, uuid_label)
                self.voice.speak(f"{name} reports {phenom} detection in the swarm grid.")
                self.last_voice_phenom = phenom

        # --- ACTUAL UI UPDATE LOGIC (Restored from nesting error) ---
        self.last_data_ts = time.time()
        self.last_packet_time = self.last_data_ts
        
        # Extract Data Blocks from CACHE
        hw = render_data.get('hw', {})
        telem = hw.get('telemetry', {})
        pow_data = hw.get('pow', {})

        # Environment Data Extraction (Aggressive Fallback)
        env = hw.get('env', {})
        mpu_temp = env.get('mpu_temp', env.get('temp', 0.0))
        press = env.get('pressure', env.get('press', 0.0))
        humid = env.get('humidity', env.get('hum', 0.0))
        
        # --- STANDARDIZED DATA ACCESS (Post-process_datagram) ---
        roll = telem.get('roll', 0.0)
        pitch = telem.get('pitch', 0.0)
        yaw = telem.get('yaw', 0.0)
        
        acc = hw.get('accel', {})
        ax, ay, az = acc.get('x', 0.0), acc.get('y', 0.0), acc.get('z', 1.0)

        # RSSI & RF Quality Calculation
        rssi = env.get('rssi', -99)
        rf_quality = packet.get('rf_quality', 0)
        
        # Display Mapping
        temp_str = f"{mpu_temp:.1f} °C" if mpu_temp > -50 else "---"
        press_str = f"{press:.1f} hPa" if press > 0 else "---"
        humid_str = f"{humid:.1f} %" if humid > 0 else "---"

        # 0. Global IDs & Target Slots
        node_id = packet.get('node_id', packet.get('id', 0))
        relay_id = packet.get('relayed_by', '')
        
        # Consistent Master Node ID is 1
        is_node_1 = (node_id == 1 or node_id == MASTER_UUID or 
                     relay_id == MASTER_UUID or node_id == SECURE_UUID)

        if is_node_1:
            if hasattr(self, 'lbl_temp'): self.lbl_temp.setText(temp_str)
            if hasattr(self, 'lbl_int_press'): self.lbl_int_press.setText(press_str)
            if hasattr(self, 'lbl_int_humid'): self.lbl_int_humid.setText(humid_str)
        
        target_slots = set()
        try:
            nid_val = int(node_id)
            if 1 <= nid_val <= 4: 
                target_slots.add(nid_val)
        except: 
            if is_node_1: target_slots.add(1)

        # Diagnostic Log removed
        
        # 1. Update 3D Visualizer (Master Node Sync)
        if hasattr(self, 'attitude_visualizer') and is_node_1:
             # Use the Smoothed & Corrected values from on_udp_packet
             self.attitude_visualizer.set_rotation(roll, pitch, yaw)
             
             if hasattr(self, 'vis_adcs'):
                 self.vis_adcs.set_rotation(roll, pitch, yaw)
                 self.lbl_adcs_pitch.setText(f"PITCH: {pitch:.1f}")
                 self.lbl_adcs_roll.setText(f"ROLL: {roll:.1f}")
                 gyro = hw.get('gyro', {})
                 self.lbl_adcs_rate.setText(f"ωZ: {gyro.get('z', 0.0):.1f} deg/s")

        # --- 2. UPDATE SWARM NODE MATRIX ---
        for node_idx in target_slots:
            if node_idx in self.node_ui_elements:
                 card = self.node_ui_elements[node_idx]
                 
                 # RF Quality Mapping to Signal Bar
                 rf_val = rf_quality if rf_quality > 0 else (100 + rssi if rssi < 0 else 0)
                 card['sig_bar'].setValue(int(rf_val))
                 if rf_val > 70:
                     col = "#00ff41" # Green
                 elif rf_val > 40:
                     col = "#ffcc00" # Yellow
                 else:
                     col = "#ff3300" # Red
                 card['sig_bar'].setStyleSheet(f"QProgressBar::chunk {{ background-color: {col}; }}")

                 if source_ip and node_id != 0:
                     is_new_node = source_ip not in getattr(self, '_seen_ips', set())
                     if is_new_node:
                         if not hasattr(self, '_seen_ips'): self._seen_ips = set()
                         self._seen_ips.add(source_ip)
                         name = self.get_vocal_node_name(node_idx)
                         self.voice.speak(f"New satellite identified. Stealth handshake complete.")
                     self.ip_to_node_map[source_ip] = node_idx
                     
                 card_ui = self.node_ui_elements[node_idx]
                 card_ui['last_seen'] = time.time()
                 
                 # Extract metrics for this node
                 node_yaw = telem.get('yaw', telem.get('y', yaw))
                 node_rssi = env.get('rssi', rssi)
                 
                 # New: Extract Prox and Flame for Sector Display
                 node_prox = env.get('prox', 1) 
                 node_flame = env.get('flame', 1)
                 node_dist = env.get('dist', 400)

                 # Update Radar if this is the Master Node
                 if is_node_1 and hasattr(self, 'radar_widget'):
                     # Distance mapping: 
                     # Front (dist) 
                     # Left (prox -> 10 if 0 else 200)
                     # Right (placeholder or fallback)
                     dist_l = 10 if node_prox == 0 else 200
                     self.radar_widget.update_dists(node_dist, dist_l, 200)
                     
                     # Heat/Flame Alert
                     if node_flame == 0:
                         self.lbl_coll_warn.setText("!!! CRITICAL FLAME ALERT !!!")
                         self.lbl_coll_warn.setStyleSheet("background-color: #ff0000; color: white; font-weight: bold; border-radius: 5px;")
                     else:
                         self.lbl_coll_warn.setText("PATH CLEAR")
                         self.lbl_coll_warn.setStyleSheet("background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #779944, stop:1 #557733); color: #ddffdd; font-weight: bold; border-radius: 5px;")
                 
                 # Update Card UI
                 card_ui['status'].setText("STATUS: ONLINE")
                 card_ui['status'].setStyleSheet("color: #00ff00; font-size: 11px; font-weight: bold;")
                 
                 # Expanded MPU Section (Heading, Orientation, Accel)
                 hdg_text = (f"HEAD: {node_yaw:.1f}°\n"
                             f"ATT: P:{pitch:.1f} R:{roll:.1f}\n"
                             f"ACC: {ax:.2f}, {ay:.2f}, {az:.2f}")
                 card_ui['hdg'].setText(hdg_text)
                 card_ui['hdg'].setStyleSheet("color: #00F2FF; font-size: 10px; font-family: 'Consolas';")
                 
                 card_ui['rssi'].setText(f"RSSI: {node_rssi} dBm")
                 
                 # Middle Cards Sync (CAM and RF)
                 if node_idx == 1:
                     if hasattr(self, 'lbl_cam_status'): 
                         self.lbl_cam_status.setText("OFFLINE")
                         self.lbl_cam_status.setStyleSheet("color: #FF3366; font-weight: bold;")
                     if hasattr(self, 'lbl_rf_signal'):
                         self.lbl_rf_signal.setText(f"{rf_quality}%")
                         color = "#00FF41" if rf_quality > 50 else "#FFA500" if rf_quality > 20 else "#FF3366"
                         self.lbl_rf_signal.setStyleSheet(f"color: {color}; font-weight: bold;")
                 
                 if self.stealth_mode_active:
                     card_ui['frame'].setStyleSheet("background-color: #0d1117; border: 1px solid #00FF41; border-radius: 8px;")
                     card_ui['header'].setStyleSheet("background-color: #00FF41; color: black; font-weight: bold; border-radius: 4px;")
                     if rf_quality < 30:
                         card_ui['icon'].setStyleSheet("font-size: 28px; color: #FF3366;")
                     else:
                         card_ui['icon'].setStyleSheet("font-size: 28px; color: #888;")
                 else:
                     card_ui['frame'].setStyleSheet("background-color: #0d1117; border: 1px solid #00F2FF; border-radius: 8px;")
                     bg = "#FF003C" if is_node_1 else "#333"
                     card_ui['header'].setStyleSheet(f"background-color: {bg}; color: white; font-weight: bold; border-radius: 4px;")
                     card_ui['icon'].setStyleSheet("font-size: 28px; color: #00F2FF;")
                 
                 # RF Quality Warning (TTS)
                 if rf_quality < 20 and not getattr(self, '_rssi_warn_active', False):
                     self._rssi_warn_active = True
                     name = self.get_vocal_node_name(node_id)
                     self.voice.speak(f"Alert. Critical signal degradation on satellite {name}.")
                 elif rf_quality > 30:
                     self._rssi_warn_active = False

        # Node matrix update complete.
        # Removing redundant middle panel calls to prevent flickering.
        
        # Update Comms & Power Panel - MASTER ONLY
        if is_node_1:
            if hasattr(self, 'lbl_rssi_val'):
                self.lbl_rssi_val.setText(f"{rssi} dBm")
                self.bar_rssi.setValue(rf_quality)
                if rf_quality < 30:
                    self.lbl_comms_status.setText("SIGNAL CRITICAL")
                    self.lbl_comms_status.setStyleSheet("color: #ff0000; font-weight: bold; font-size: 12px;")
                else:
                    self.lbl_comms_status.setText("LINK NOMINAL")
                    self.lbl_comms_status.setStyleSheet("color: #9966ff; font-weight: bold; font-size: 12px;")

            # Update Power Panel
            v_bus = pow_data.get('v_bus', 28.4)
            i_bus = pow_data.get('i_bus', 2.1)
            if hasattr(self, 'lbl_volt'): self.lbl_volt.setText(f"V_BUS: {v_bus:.1f}V")
            if hasattr(self, 'lbl_amp'): self.lbl_amp.setText(f"I_BUS: {i_bus:.1f}A")
            if hasattr(self, 'lbl_cap'): self.lbl_cap.setText(f"BATTERY: {int((v_bus/32.0)*100)}%")


        # --- 5. ORBITAL SAFETY (PROXIMITY) ---
        prox = env.get('dist', 200) # Using 'dist' as front proximity for now
        if hasattr(self, 'radar_widget'):
            # Simulate side sensors if not present, use master 'dist' for front
            self.radar_widget.update_dists(prox, 200, 200)
            if prox < 30:
                self.lbl_coll_warn.setText("COLLISION WARNING")
                self.lbl_coll_warn.setStyleSheet("background-color: #330000; color: #ff0000; font-weight: bold; border-radius: 5px; padding: 5px;")
            else:
                self.lbl_coll_warn.setText("PATH CLEAR")
                self.lbl_coll_warn.setStyleSheet("background-color: #003300; color: #00ff00; font-weight: bold; border-radius: 5px; padding: 5px;")

        # --- 6. EXTRAS (MET, Status) ---
        t = telem.get('time', 0)
        met_str = f"MET: T+ {int(t//60):02}:{int(t%60):02}" if self.met_running else "MET: T+ 00:00"
        if hasattr(self, 'lbl_met'): self.lbl_met.setText(met_str)
        
        # P0 Calibration on first valid pressure
        if self.physics and self.physics.p0 is None and press > 80000:
             self.physics.set_liftoff_pressure(press)
             self.log(f"[NAV] P0 CAPTURED: {press:.2f} Pa")
        
        if self.mode == "DEPLOYED":
            self.update_deployed_ui(render_data)

    def confirm_quarantine(self):
        """Send manual confirmation to Pi and hide overlay."""
        try:
            target_ip = "10.35.250.78"
            target_port = 4211
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            msg = json.dumps({"CMD": "PURGE_CONFIRM", "target_uuid": self.current_breach_uuid, "timestamp": time.time()})
            sock.sendto(msg.encode(), (target_ip, target_port))
            sock.close()
            
            self.log(f"[SECURITY] PURGE CONFIRMED FOR UUID: {self.current_breach_uuid}. SYSTEM CLEANING...")
            self.voice.speak("Purge confirmation dispatched. Node isolated. Swarm self-healing complete. All nodes re-phased.")
            self.overlay_active = False
            self.overlay_frame.hide()
            self.pulse_anim.stop()
            self.current_breach_uuid = None
        except Exception as e:
            self.log(f"[ERROR] PURGE FAILED: {e}")

    def check_node_los(self):
        """Timer callback to check if any Node has lost signal for > 5 seconds."""
        now = time.time()
        for node_id, card_ui in self.node_ui_elements.items():
            if now - card_ui['last_seen'] > 5.0 and card_ui['last_seen'] > 0:
                card_ui['status'].setText("STATUS: LOS (AMBER)")
                card_ui['status'].setStyleSheet("color: #aa7700; font-size: 11px; font-weight: bold;")
                card_ui['frame'].setStyleSheet("background-color: #332200; border: 1px solid #ffaa00; border-radius: 8px;")
            elif card_ui['last_seen'] == 0:
                pass

    def handle_session_lock(self, detected):
        """Reacts to real-time USB key removal/insertion."""
        if not detected and not self.is_session_locked:
            self.is_session_locked = True
            print("[SECURITY] COMMAND KEY REMOVED! LOCKING SESSION.")
            self.redact_ui(active=True)
            self.session_lock_overlay.show()
            self.session_lock_overlay.raise_()
            self.voice.speak("Security Protocol Alpha. Command key removed. Ground station locked.")
            
        elif detected and self.is_session_locked:
            self.is_session_locked = False
            print("[SECURITY] COMMAND KEY RESTORED. UNLOCKING SESSION.")
            self.redact_ui(active=False)
            self.session_lock_overlay.hide()
            self.voice.speak("Security Protocol Alpha deactivated. Session restored.")

    def redact_ui(self, active=True):
        """Masks sensitive telemetry with [REDACTED]."""
        mask = "[REDACTED]"
        
        # Collect all sensitive labels
        labels = []
        target_names = [
            'lbl_temp', 'lbl_cam_status', 'lbl_rf_signal',
            'lbl_int_press', 'lbl_int_humid', 'lbl_volt',
            'lbl_amp', 'lbl_cap', 'lbl_adcs_pitch',
            'lbl_adcs_roll', 'lbl_adcs_rate', 'lbl_eps_volt',
            'lbl_eps_curr', 'lbl_env_temp', 'lbl_env_press',
            'lbl_env_humid', 'lbl_rssi_val'
        ]
        for name in target_names:
            if hasattr(self, name):
                labels.append(getattr(self, name))
        
        if active:
            for lbl in labels:
                if hasattr(lbl, 'setText'): lbl.setText(mask)
            for nid, card in self.node_ui_elements.items():
                card['hdg'].setText(f"HEADING: {mask}")
                card['rssi'].setText(f"RSSI: {mask}")

    def closeEvent(self, event):
        """Handle proper shutdown/cleanup of threads."""
        if hasattr(self, 'session_watcher'):
            self.session_watcher.stop()
            self.session_watcher.wait()
        try:
            self.thread_udp.running = False
            self.thread_udp.wait()
            self.thread_serial.running = False
            self.thread_serial.wait()
            self.voice.running = False
            self.voice.wait()
        except:
            pass
        super().closeEvent(event)

    def update_deployed_ui(self, packet):
        """Updates the 5-panel Deployed Ops Dashboard."""
        hw = packet.get('hw', {})
        env = hw.get('env', {})
        telem = hw.get('telemetry', {})
        pow_data = hw.get('pow', {})
        
        # 1. ADCS Update (Sync with Filtered data)
        pitch = telem.get('pitch', 0.0)
        roll = telem.get('roll', 0.0)
        yaw = telem.get('yaw', 0.0)
        
        f_pitch = self.kf_pitch.update(pitch)
        f_roll = self.kf_roll.update(roll)
        f_yaw = self.kf_yaw.update(yaw)
        
        if hasattr(self, 'vis_adcs'):
            self.vis_adcs.set_rotation(f_roll, f_pitch, f_yaw)
            self.lbl_adcs_roll.setText(f"ROLL: {f_roll:.1f}°")
            self.lbl_adcs_pitch.setText(f"PITCH: {f_pitch:.1f}°")
            gyro = hw.get('gyro', {})
            self.lbl_adcs_rate.setText(f"ωZ: {gyro.get('z', 0.0):.1f} deg/s")

        # 2. POWER SYSTEM (EPS)
        v_bus = pow_data.get('v_bus', 28.4)
        i_bus = pow_data.get('i_bus', 2.1)
        
        if hasattr(self, 'lbl_eps_volt'):
            self.lbl_eps_volt.setText(f"{v_bus:.1f} V")
            self.lbl_eps_curr.setText(f"{i_bus:.1f} A")
            
        if hasattr(self, 'bar_batt'):
            # Priority 1: Direct 'bat' percentage (0-100)
            # Priority 2: Voltage derived percentage
            bat_val = pow_data.get('bat', 0)
            if bat_val == 0:
                v = pow_data.get('voltage', 0)
                if v > 0:
                    bat_val = min(100, max(0, ((v - 3.0) / 1.2) * 100))
            
            self.bar_batt.setValue(int(bat_val))
            if bat_val < 20:
                self.bar_batt.setStyleSheet("QProgressBar::chunk { background-color: #ff3300; }")
            else:
                self.bar_batt.setStyleSheet("QProgressBar::chunk { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #66ccff, stop:1 #aa66cc); }")

        # 3. ENVIRONMENTAL CONTROL
        mpu_temp = env.get('mpu_temp', 24.0)
        press = env.get('pressure', 1013)
        humid = env.get('humidity', 45)
        
        if hasattr(self, 'lbl_env_temp'):
            self.lbl_env_temp.setText(f"{mpu_temp:.1f}C")
            self.lbl_env_press.setText(f"{press:.0f}hPa")
            self.lbl_env_humid.setText(f"{humid:.0f}%")

        # 4. COMMS (RSSI)
        rssi = env.get('rssi', -99)
        rf_quality = packet.get('rf_quality', 0)
        if hasattr(self, 'lbl_rssi_val'):
            self.lbl_rssi_val.setText(f"{rssi} dBm")
            self.bar_rssi.setValue(rf_quality)
            if rf_quality < 30:
                self.lbl_comms_status.setText("CRITICAL LINK")
                self.lbl_comms_status.setStyleSheet("color: #ff3366; font-weight: bold;")
            else:
                self.lbl_comms_status.setText("LINK NOMINAL")
                self.lbl_comms_status.setStyleSheet("color: #9966ff; font-weight: bold;")
            
            # Signal Anomaly Voice Alert (RSSI < -65 dBm)
            if rssi < -65 and not getattr(self, '_rssi_anomaly_active', False):
                self._rssi_anomaly_active = True
                node_id = packet.get('node_id', packet.get('id', 0))
                name = self.get_vocal_node_name(node_id)
                self.voice.speak(f"Warning: Node {name} signal degradation detected.")
            elif rssi > -60:
                self._rssi_anomaly_active = False

        # 5. ORBITAL SAFETY (Radar Update)
        dist = env.get('dist', 200)
        if hasattr(self, 'radar_widget'):
            self.radar_widget.update_dists(dist, 200, 200)
            if dist < 30:
                self.lbl_coll_warn.setText("COLLISION WARNING")
                self.lbl_coll_warn.setStyleSheet("background-color: #330000; color: #ff3366; font-weight: bold; border-radius: 5px;")
            else:
                self.lbl_coll_warn.setStyleSheet("background-color: #003300; color: #00ff00; font-weight: bold; border-radius: 5px;")

    def log_event(self, message):
        """Helper for strict compliance logging."""
        self.log(message)

    def on_udp_error(self, error_msg):
        """Displays Critical Error for UDP Binding Failures."""
        QMessageBox.critical(self, "Hardware Link Error", 
                             f"FAILED TO BIND UDP PORT 8080.\n\nError: {error_msg}\n\n"
                             "Possible Causes:\n"
                             "1. Another instance of this app is running.\n"
                             "2. 'verify_hardware_udp.py' is still running.\n"
                             "3. Another application is using Port 8080.\n\n"
                             "SOLUTION: Close conflicting apps and restart.")


    def _on_telemetry_timeout(self):
        """Called when no telemetry is received for 0.5 seconds."""
        # Hard Requirement: SIGNAL LOST Warning & FREEZE (No Mock Data)
        self.lbl_hw_sync.setStyleSheet("background-color: #ff0000; border: 2px solid #ff0000; border-radius: 7px; box-shadow: 0 0 10px #ff0000;")
        self.status_bar.showMessage("⚠️ SIGNAL LOST - CHECK DATA LINK", 0) 
        self.status_bar.setStyleSheet("background-color: #ff0000; color: white; font-weight: bold;")
        
        self.status_light.setText("SIGNAL LOST")
        self.status_light.setStyleSheet("background-color: #ff0000; color: white; padding: 15px; font-weight: bold; font-size: 16px;")
        
        # Stop Cube Logic (Hard-Link)
        # We don't have a direct 'stop' on cube visualizer, but we stop updating it.
        # Ideally we might dim it or reset it? Requirement says "stop all cube movement".
        # Since updates are event-driven, checking the flag in update_ui is enough, or just not calling update.
        
        self.hw_link_established = False # Reset for next handshake
        
        # Freeze Physics Loop to prevent dead-reckoning/mock data
        if hasattr(self, 'simulation_timer') and self.simulation_timer.isActive():
            self.simulation_timer.stop()

    # Calibration Command REMOVED (No TX capability in Mirror)

    def init_environment_panel(self):
        """Builds the Environment & Analytics Panel."""
        # Find the parent layout to add this (center layout usually has the graph)
        # Actually existing code puts left/center/right.
        # Let's add it to the LEFT panel for visibility, below G-Force?
        # Or maybe overlay on Center?
        # User request: "Create a new ENVIRONMENT panel".
        # Let's put it in the LEFT column, at the bottom.
        
        # Access the Left Layout
        left_panel_widget = self.findChild(QFrame, "left_panel_widget")
        if left_panel_widget:
            left_layout = left_panel_widget.layout()
        else:
            print("[ERROR] Could not find 'left_panel_widget'. Environment panel might not be added.")
            return
        
        grp_env = QGroupBox("ENVIRONMENTAL INTELLIGENCE")
        grp_env.setStyleSheet("QGroupBox { border: 1px solid #00aaaa; margin-top: 10px; font-weight: bold; color: #00aaaa; } "
                              "QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top center; padding: 0 5px; }")
        env_layout = QGridLayout(grp_env)
        
        # Labels
        self.lbl_env_temp = QLabel("TEMP: -- °C")
        self.lbl_env_wind = QLabel("WIND: -- m/s")
        self.lbl_env_press = QLabel("BARO: -- hPa")
        
        style = "color: white; font-family: Consolas; font-size: 14px;"
        self.lbl_env_temp.setStyleSheet(style)
        self.lbl_env_wind.setStyleSheet(style)
        self.lbl_env_press.setStyleSheet(style)
        
        env_layout.addWidget(self.lbl_env_temp, 0, 0)
        env_layout.addWidget(self.lbl_env_wind, 0, 1)
        env_layout.addWidget(self.lbl_env_press, 1, 0, 1, 2)
        
        # Probability Score
        self.bar_prob = QProgressBar()
        self.bar_prob.setRange(0, 100)
        self.bar_prob.setValue(0)
        self.bar_prob.setTextVisible(True)
        self.bar_prob.setFormat("LAUNCH PROBABILITY: %p%")
        self.bar_prob.setStyleSheet("""
            QProgressBar {
                border: 1px solid #00aaaa;
                border-radius: 5px;
                text-align: center;
                color: white;
                background-color: #222;
                height: 20px;
            }
            QProgressBar::chunk {
                background-color: #00aa00;
            }
        """)
        env_layout.addWidget(self.bar_prob, 2, 0, 1, 2)
        
        # Map Removed
        
        left_layout.addWidget(grp_env)
        
        # Init Weather State
        self.weather_data = None #(temp, press, wind)
        
        # 5-Minute Auto-Refresh Timer
        self.weather_timer = QTimer(self)
        self.weather_timer.timeout.connect(self.fetch_environment_data)
        self.weather_timer.start(300000) # 300,000 ms = 5 minutes
        
    def fetch_environment_data(self):
        """Asynchronous fetch of weather data."""
        # Use Thread or just call direct? WeatherService is synchronous in urllib but fast.
        # To avoid UI hang, we should perform this in a simple QThread or startup short delay.
        # For simplicity in this codebase, we'll do it on startup ONCE.
        
        # Get location from Hardware Logic (or default Launch Site)
        lat = self.start_lat if self.start_lat != 0 else 28.5
        lon = self.start_lon if self.start_lon != 0 else -80.6
        
        self.log(f"[ENV] FETCHING WEATHER FOR: {lat}, {lon}...")
        self.weather_data = WeatherService.fetch_weather(lat, lon)
        
        wd = self.weather_data
        is_est = " [EST]" if wd.get('is_estimated') else ""
        
        self.lbl_env_temp.setText(f"TEMP: {wd['temp']:.1f}°C{is_est}")
        self.lbl_env_wind.setText(f"WIND: {wd['wind_speed']:.1f} m/s{is_est}")
        self.lbl_env_press.setText(f"BARO: {wd['pressure']:.0f} hPa{is_est}")
        
        self.log(f"[ENV] DATA ACQUIRED. T={wd['temp']}C P={wd['pressure']}hPa W={wd['wind_speed']}m/s")
        
        self.calculate_launch_probability()

    def calculate_launch_probability(self):
        """Calculates Score based on Weather Rules."""
        if not self.weather_data: return
        
        score = 100
        wd = self.weather_data
        
        # 1. Wind Checks
        wind = wd['wind_speed']
        if wind > 10.0:
            score -= 20 # Strict Penalty (-20%)
            self.log_event("[RISK] HIGH WINDS DETECTED")
        elif wind > 5.0:
            score -= (wind - 5.0) * 2 # Moderate penalty
            
        # 2. Temp Checks (0-35C safe for battery)
        temp = wd['temp']
        if temp < 0:
            score -= abs(temp) * 5
        elif temp > 35:
            score -= 10 # Battery Thermal Risk (-10%)
            
        # 3. Pressure (Storm check < 990)
        if wd['pressure'] < 990:
             score -= 20
             self.log_event("[RISK] LOW PRESSURE SYSTEM DETECTED")
             
        score = int(max(0, min(100, score)))
        self.bar_prob.setValue(score)
        
        # Color Code
        if score > 80:
             c = "#00ff00"
        elif score > 50:
             c = "#FFA500"
        else:
             c = "#ff0000"
             
        self.bar_prob.setStyleSheet(f"""
            QProgressBar {{
                border: 1px solid {c};
                border-radius: 5px;
                text-align: center;
                color: white;
                background-color: #222;
                height: 20px;
            }}
            QProgressBar::chunk {{
                background-color: {c};
            }}
        """)

    def update_analytics(self, velocity, alt):
        """Placeholder for future Swarm Analytics."""
        pass

    def generate_mission_report(self, duration, altitude, max_q):
        """Generates a text-based Mission Analytics Report."""
        report_path = "Mission_Analytics_Report.txt"
        with open(report_path, "w") as f:
            f.write("=== NOVASAT 2.0 MISSION ANALYTICS REPORT ===\n")
            f.write(f"Timestamp: {time.ctime()}\n")
            f.write("-" * 40 + "\n")
            f.write(f"MISSION STATUS:   ORBIT ACHIEVED\n")
            f.write(f"MISSION TIME:     {int(duration)} seconds\n")
            f.write(f"FINAL ALTITUDE:   {altitude:.2f} km\n")
            f.write(f"MAX-Q REACHED:    {max_q:.0f} Pa\n")
            f.write("-" * 40 + "\n")
            f.write("TRAJECTORY:       NOMINAL (Gravity Turn)\n")
            f.write("PROPULSION:       Burnout within limits.\n")
            f.write("-" * 40 + "\n")
            f.write("[END OF REPORT]")
        
        self.log(f"REPORT GENERATED: {report_path}")

class EIWindow(QWidget):
    """
    Environmental Intelligence Window.
    Displays Site Info, Weather, and Fuel Analytics.
    """
    def __init__(self, lat, lon):
        super().__init__()
        self.setWindowTitle("NOVASAT 2.0 - ENVIRONMENTAL INTELLIGENCE")
        self.resize(800, 600)
        self.setStyleSheet("background-color: #050505; color: #00ff00; font-family: Consolas;")
        
        self.env_mgr = EnvironmentManager()
        self.lat = lat
        self.lon = lon
        
        # Layouts
        main_layout = QVBoxLayout()
        header_layout = QHBoxLayout()
        content_layout = QGridLayout()
        
        # 1. Site Recognition
        site_name = self.env_mgr.get_location_name(lat, lon)
        self.lbl_site = QLabel(f"LAUNCH SITE DETECTED:\n{site_name}")
        self.lbl_site.setStyleSheet("font-size: 16px; font-weight: bold; color: #00ffff; border: 1px solid #00aaaa; padding: 10px;")
        self.lbl_site.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header_layout.addWidget(self.lbl_site)
        
        # 2. Weather Status
        self.weather_panel = QFrame()
        self.weather_panel.setFrameShape(QFrame.Shape.Box)
        w_layout = QVBoxLayout()
        self.lbl_conditions = QLabel("FETCHING DATA...")
        self.lbl_conditions.setStyleSheet("font-size: 14px;")
        
        self.lbl_status = QLabel("STATUS: CHECKING")
        self.lbl_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_status.setStyleSheet("font-size: 20px; font-weight: bold; background-color: #222; padding: 5px;")
        
        w_layout.addWidget(QLabel("METEOROLOGICAL CONDITIONS"))
        w_layout.addWidget(self.lbl_conditions)
        w_layout.addWidget(self.lbl_status)
        self.weather_panel.setLayout(w_layout)
        
        # 3. Temp Graph
        self.plot_temp = pg.PlotWidget(title="6-HOUR TEMP TREND")
        self.plot_temp.setBackground('#111')
        self.plot_temp.showGrid(x=True, y=True)
        
        
        # 4. Fuel Budget Graph
        self.lbl_fuel = QLabel("PROPELLANT BREAKDOWN")
        self.plot_fuel = pg.PlotWidget()
        self.plot_fuel.setBackground('#111')
        self.plot_fuel.setTitle("Fuel Mass (kg)")
        
        # Add to Layout
        content_layout.addWidget(self.weather_panel, 0, 0)
        content_layout.addWidget(self.plot_temp, 0, 1)
        content_layout.addWidget(self.lbl_fuel, 1, 0)
        content_layout.addWidget(self.plot_fuel, 1, 1)
        
        main_layout.addLayout(header_layout)
        main_layout.addLayout(content_layout)
        self.setLayout(main_layout)
        
        # Trigger Data Fetch
        QTimer.singleShot(500, self.update_data) # Async fetch
        
    def update_data(self):
        # Weather
        w_data = self.env_mgr.get_weather_data(self.lat, self.lon)
        
        details = f"TEMP: {w_data['temp_f']:.1f} F | WIND: {w_data['wind_knots']:.1f} kt"
        self.lbl_conditions.setText(details)
        
        # Status Logic: Wind > 30kt or Temp < 5C (41F)
        temp_c = (w_data['temp_f'] - 32) * 5/9
        if w_data['wind_knots'] > 30.0:
            status_msg = f"⛔ NO-GO: WIND ({w_data['wind_knots']:.1f} kt)"
            color = "#ff0000"
        elif temp_c < 5.0:
            status_msg = f"⛔ NO-GO: THERMAL ({temp_c:.1f} C)"
            color = "#ff0000"
        else:
            status_msg = "✅ GO: WEATHER NOMINAL"
            color = "#00ff00"
            
        self.lbl_status.setText(status_msg)
        self.lbl_status.setStyleSheet(f"background-color: {color}; color: black; font-weight: bold; font-size: 20px; border: 2px solid white; padding: 5px;")
            
        # Graph
        if 'forecast_trend' in w_data:
            self.plot_temp.plot(w_data['forecast_trend'], pen=pg.mkPen('c', width=2), symbol='o')
        
        # Fuel Bar Chart
        # Simulate Breakdown
        budget = self.env_mgr.calculate_fuel_budget(8000.0, 5000.0) 
        # Create arbitrary breakdown for visual
        ascent = 3000
        circ = 500
        reserves = 500
        
        x = [1, 2, 3]
        height = [ascent, circ, reserves]
        bg = pg.BarGraphItem(x=x, height=height, width=0.6, brush='b')
        self.plot_fuel.clear()
        self.plot_fuel.addItem(bg)
        # Custom ticks would require cleaner axis setup, skipping for brevity but basic bars are there.
