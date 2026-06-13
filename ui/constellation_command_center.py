import sys
import socket
import math
import time
import random
import os
# Force OpenCV FFMPEG backend to timeout gracefully if stream hangs, preventing UI lockup
os.environ["OPENCV_FFMPEG_READ_TIMEOUT"] = "2000"
from PyQt6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
                             QLabel, QFrame, QProgressBar, QTextEdit,
                             QSlider, QPushButton, QCheckBox, QScrollArea, QSizePolicy, QComboBox)
from PyQt6.QtGui import QFont, QColor, QImage, QPixmap, QPainter, QBrush, QTextCursor
from PyQt6.QtCore import Qt, QTimer, pyqtSlot, QThread, pyqtSignal, pyqtProperty, QPropertyAnimation

# Backend mechanics required to stay intact
from core.mars_science import MarsScience, StormTracker
from core.swarm_intelligence import SwarmIntelligenceNode, HealthMonitor
from core.signal_latency import SignalLatencyManager
from core.swarm_kinematics import SwarmTelemetryReceiver, KinematicState
from ui.hardware_window import NodeMonitoringWindow, VoiceEngine
from ui.hil_widget import HILSimulationWidget
from ui.constellation_visualizer import ConstellationVisualizer
from pi_flight_software.sensor_fusion_ai import SensorFusionAI
import json

# --- FUTURISTIC THEME CONSTANTS ---
BG_COLOR = "#0B0E14" # Deep Space Dark
PANEL_BG = "rgba(10, 15, 25, 200)" # Glass HUD
PANEL_BORDER = "#00F2FF" # Neon Cyan Border
TEXT_MAIN = "#E5E7EB"
TEXT_MUTED = "#6B7280"
CYAN = "#00F2FF"
GREEN = "#00FF41"
ORANGE = "#FF9900"
RED = "#FF0033"
CRIT_RED = "#FF0000"
MAGENTA = "#FF00FF"
WARN_ORANGE = "#FF8C00"
ORANGE = "#FF4500"
PI_IP = "10.35.250.213" # The Raspberry Pi Master IP
LAPTOP_IP = "127.0.0.1" # Local IP for dashboard feedback loop

class SecurityAlertLayer(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        self.setVisible(False)
        self._opacity = 0.0
        self.attacker_ip = "UNKNOWN"
        self.target_uuid = "UNKNOWN"
        
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        self.alert_label = QLabel("!!! SECURITY BREACH DETECTED !!!\nSECTOR ALPHA COMPROMISED")
        self.alert_label.setStyleSheet("color: white; font-size: 32px; font-weight: bold; background: transparent; font-family: 'Orbitron';")
        self.alert_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.alert_label)
        
        self.info_label = QLabel("UNAUTHORIZED UDP FLOOD DETECTED - HMAC VALIDATION FAILED")
        self.info_label.setStyleSheet("color: #ffaaaa; font-size: 16px; background: transparent; font-family: 'Consolas';")
        self.info_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.info_label)
        
        layout.addSpacing(30)
        
        self.btn_purge = QPushButton("INITIATE NODE PURGE")
        self.btn_purge.setFixedSize(250, 60)
        self.btn_purge.setStyleSheet("""
            QPushButton {
                background-color: #aa0000;
                color: white;
                font-family: 'Orbitron';
                font-size: 14px;
                font-weight: bold;
                border: 2px solid white;
                border-radius: 5px;
            }
            QPushButton:hover {
                background-color: #ff0000;
            }
        """)
        layout.addWidget(self.btn_purge, 0, Qt.AlignmentFlag.AlignCenter)
        
        # Animation
        self.anim = QPropertyAnimation(self, b"opacity")
        self.anim.setDuration(800)
        self.anim.setStartValue(0.2)
        self.anim.setEndValue(0.7)
        self.anim.setLoopCount(-1)
        self.anim.setKeyValueAt(0.5, 0.7)
        self.anim.setKeyValueAt(0, 0.2)
        self.anim.setKeyValueAt(1, 0.2)
        
    @pyqtProperty(float)
    def opacity(self):
        return self._opacity
        
    @opacity.setter
    def opacity(self, value):
        self._opacity = value
        self.update()
        
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor(255, 0, 0, int(self._opacity * 255))
        painter.fillRect(self.rect(), QBrush(color))
        
    def trigger(self, attacker_info="", target_uuid="UNKNOWN"):
        self.attacker_ip = attacker_info
        self.target_uuid = target_uuid
        if attacker_info:
            self.info_label.setText(f"ATTACK SOURCE: {attacker_info}\nHMAC VALIDATION FAILED - BLACKLISTING ACTIVE")
        else:
            self.info_label.setText("UNAUTHORIZED ACCESS DETECTED - HMAC VALIDATION FAILED")
        
        self.raise_() # Ensure it's on top of all other widgets (especially over black camera screen)
        self.setVisible(True)
        self.anim.start()
        
    def dismiss(self):
        self.anim.stop()
        self.setVisible(False)

class FuturisticPanel(QFrame):
    """A standard glass-morphism HUD container."""
    def __init__(self, title="", color=CYAN, compact=False):
        super().__init__()
        self.setStyleSheet(f"""
            QFrame {{
                background-color: {PANEL_BG};
                border: 1px solid {color};
                border-radius: 6px;
            }}
        """)
        self.layout = QVBoxLayout(self)
        if compact:
            self.layout.setContentsMargins(1, 1, 1, 1)
            self.layout.setSpacing(0)
        else:
            self.layout.setContentsMargins(15, 15, 15, 15)
            self.layout.setSpacing(10)
        
        if title:
            lbl_title = QLabel(title.upper())
            lbl_title.setStyleSheet(f"color: {color}; font-family: 'Orbitron', 'Consolas'; font-size: 14px; font-weight: bold; border: none; letter-spacing: 2px;")
            lbl_title.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
            self.layout.addWidget(lbl_title)
            
            # Sub-line
            line = QFrame()
            line.setFixedHeight(1)
            line.setStyleSheet(f"background-color: {color}; opacity: 0.5; border: none;")
            line.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
            self.layout.addWidget(line)

    def addWidget(self, widget, stretch=0):
        self.layout.addWidget(widget, stretch=stretch)

    def addLayout(self, layout, stretch=0):
        self.layout.addLayout(layout, stretch=stretch)
        
    def addStretch(self):
        self.layout.addStretch()


class DataRow(QWidget):
    """Custom key-value row for high-density telemetry data."""
    def __init__(self, key, init_val="--", color=CYAN):
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        self.lbl_key = QLabel(key)
        self.lbl_key.setStyleSheet(f"color: {TEXT_MUTED}; font-family: 'Consolas'; font-size: 12px; border: none;")
        
        self.lbl_val = QLabel(init_val)
        self.lbl_val.setStyleSheet(f"color: {color}; font-family: 'Consolas'; font-size: 13px; font-weight: bold; border: none;")
        self.lbl_val.setAlignment(Qt.AlignmentFlag.AlignRight)
        
        layout.addWidget(self.lbl_key)
        layout.addWidget(self.lbl_val)

    def set_value(self, text, color=None):
        self.lbl_val.setText(text)
        if color:
            self.lbl_val.setStyleSheet(f"color: {color}; font-family: 'Consolas'; font-size: 13px; font-weight: bold; border: none;")


class ConstellationCommandCenter(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("NOVASAT GROUND COMMAND - SWARM INTELLIGENCE")
        self.resize(1600, 900)
        self.setStyleSheet(f"background-color: {BG_COLOR};")
        
        # Backend State
        self.selected_node_id = 1
        self.node_cache = {}
        self.kinematic_states = {0: KinematicState(0), 1: KinematicState(1), 2: KinematicState(2), 3: KinematicState(3)}
        
        self.emergency_mode_active = False
        
        self.storm_tracker = StormTracker(window_seconds=10.0, drop_threshold_pct=5.0)
        self.intelligence_node = SwarmIntelligenceNode()
        self.latency_mgr = SignalLatencyManager(delay_seconds=5.0)
        self.last_packet_time = 0.0
        self.latest_frame = None 
        
        # Mission Control Voice Engine
        self.voice = VoiceEngine()
        self.voice.start()
        
        # Native UDP Link
        self.udp_receiver = SwarmTelemetryReceiver(port=4210)
        self.udp_receiver.packet_received.connect(self.update_node)
        self.udp_receiver.start()
        

        # UI Setup
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(15, 15, 15, 15)
        main_layout.setSpacing(15)

        # AI Fusion and Detection
        self.sensor_ai = SensorFusionAI(node_id="MASTER")
        self.visual_interference_active = False
        self.last_voice_alert = 0
        self.current_env = {}
        self.current_kinematics = {}
        
        # Performance Throttling State
        self.last_phenomenon = ""
        self.last_phenomenon_time = 0.0
        self.detection_cooldown = 5.0 # Seconds between redundant alerts
        self.last_telem_ui_update = 0.0
        
        # Batch Logging System
        self.log_queue = []
        self.log_timer = QTimer(self)
        self.log_timer.timeout.connect(self._flush_logs)
        self.log_timer.start(500) # Flush every 500ms

        # Security Alert Overlay (Top Level)
        self.security_overlay = SecurityAlertLayer(self)
        self.security_overlay.btn_purge.clicked.connect(self.purge_compromised_node)

        # ---------------------------------------------------------
        # COLUMN 1: LEFT SIDEBAR (Health & Node Telemetry)
        # ---------------------------------------------------------
        col1 = QVBoxLayout()
        col1.setSpacing(15)
        
        # System Health Overview
        self.health_panel = FuturisticPanel("SWARM INTEGRITY", GREEN)
        self.lbl_integrity = QLabel("0%")
        self.lbl_integrity.setStyleSheet(f"color: {RED}; font-size: 32px; font-weight: bold; border: none; font-family: 'Orbitron', 'Consolas';")
        self.lbl_integrity.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.health_panel.addWidget(self.lbl_integrity)
        
        self.row_active_nodes = DataRow("NODE STATUS", "A:0 D:0 M:4", RED)
        self.health_panel.addWidget(self.row_active_nodes)
        
        self.row_avg_batt = DataRow("FLEET AVERAGE POWER", "100 V", GREEN)
        self.health_panel.addWidget(self.row_avg_batt)
        
        col1.addWidget(self.health_panel)
        
        # Dynamic Node Telemetry Panel
        self.telemetry_panel = FuturisticPanel("LIVE TELEMETRY (NODE 0)", CYAN)
        
        self.tel_pitch = DataRow("PITCH ATTITUDE", "0.0°", CYAN)
        self.telemetry_panel.addWidget(self.tel_pitch)
        
        self.tel_roll = DataRow("ROLL ATTITUDE", "0.0°", CYAN)
        self.telemetry_panel.addWidget(self.tel_roll)
        
        self.tel_solar = DataRow("SOLAR ORIENT", "0.0°", ORANGE)
        self.telemetry_panel.addWidget(self.tel_solar)
        
        self.tel_temp = DataRow("EXTERNAL TEMP", "-- °C", CYAN)
        self.telemetry_panel.addWidget(self.tel_temp)
        
        self.tel_press = DataRow("ATM PRESSURE", "-- hPa", CYAN)
        self.telemetry_panel.addWidget(self.tel_press)
        
        self.tel_humid = DataRow("SURFACE HUMIDITY", "-- %", CYAN)
        self.telemetry_panel.addWidget(self.tel_humid)
        
        self.tel_dust = DataRow("DUST DENSITY", "-- mg/m³", CYAN)
        self.telemetry_panel.addWidget(self.tel_dust)
        
        self.tel_prox = DataRow("PROXIMITY ALERT", "CLEAR", GREEN)
        self.telemetry_panel.addWidget(self.tel_prox)
        
        self.tel_flame = DataRow("THERMAL/FLAME", "NOMINAL", GREEN)
        self.telemetry_panel.addWidget(self.tel_flame)
        
        self.tel_batt = DataRow("BATTERY VOLTAGE", "-- V", GREEN)
        self.telemetry_panel.addWidget(self.tel_batt)
        
        self.telemetry_panel.addStretch()
        col1.addWidget(self.telemetry_panel, stretch=1)
        
        # Controls / Physics Configuration
        self.ctrl_panel = FuturisticPanel("TACTICAL OVERRIDES", ORANGE)
        
        self.lbl_alt = QLabel("ORBIT TARGET: 500 km")
        self.lbl_alt.setStyleSheet(f"color: {TEXT_MAIN}; font-size: 11px; border:none;")
        self.slider_alt = QSlider(Qt.Orientation.Horizontal)
        self.slider_alt.setRange(200, 2000)
        self.slider_alt.setValue(500)
        self.ctrl_panel.addWidget(self.lbl_alt)
        self.ctrl_panel.addWidget(self.slider_alt)
        
        self.lbl_inc = QLabel("INCLINATION: 55°")
        self.lbl_inc.setStyleSheet(f"color: {TEXT_MAIN}; font-size: 11px; border:none;")
        self.slider_inc = QSlider(Qt.Orientation.Horizontal)
        self.slider_inc.setRange(0, 180)
        self.slider_inc.setValue(55)
        self.ctrl_panel.addWidget(self.lbl_inc)
        self.ctrl_panel.addWidget(self.slider_inc)

        self.chk_dtn = QCheckBox("DEEP SPACE COMM DELAY (5s)")
        self.chk_dtn.setStyleSheet(f"color: {ORANGE}; font-weight: bold; border:none;")
        self.chk_dtn.stateChanged.connect(self.on_dtn_toggled)
        self.ctrl_panel.addWidget(self.chk_dtn)
        
        self.lbl_formation = QLabel("FORMATION CONTROL:")
        self.lbl_formation.setStyleSheet(f"color: {MAGENTA}; font-size: 11px; font-weight: bold; border:none;")
        self.cmb_formation = QComboBox()
        self.cmb_formation.addItems([
            "COMMUNICATION_SWARM", 
            "SURVEILLANCE_SWARM", 
            "MAPPING_SWARM", 
            "NAVIGATION_SWARM",
            "RESEARCH_SWARM",
            "POWER_MANAGEMENT_SWARM",
            "EMERGENCY_RECOVERY_SWARM",
            "AI_CONTROL_SWARM"
        ])
        self.cmb_formation.setStyleSheet(f"background-color: {BG_COLOR}; color: {MAGENTA}; border: 1px solid {MAGENTA}; padding: 3px;")
        self.cmb_formation.currentTextChanged.connect(self.on_formation_changed)
        self.ctrl_panel.addWidget(self.lbl_formation)
        self.ctrl_panel.addWidget(self.cmb_formation)
        
        self.chk_healing = QCheckBox("AUTONOMOUS SELF-HEALING (AI)")
        self.chk_healing.setStyleSheet(f"color: {GREEN}; font-weight: bold; border:none;")
        self.chk_healing.setChecked(True)
        self.ctrl_panel.addWidget(self.chk_healing)
        
        self.btn_calibrate = QPushButton("CALIBRATE (ZERO MESH DRIFT)")
        self.btn_calibrate.setStyleSheet(f"background-color: {BG_COLOR}; color: {CYAN}; border: 1px solid {CYAN}; border-radius: 4px; padding: 5px; font-weight: bold;")
        self.btn_calibrate.clicked.connect(self.calibrate_kinematics)
        self.ctrl_panel.addWidget(self.btn_calibrate)
        
        self.btn_emergency = QPushButton("TRIGGER EMERGENCY RECOVERY")
        self.btn_emergency.setStyleSheet(f"background-color: {RED}; color: white; border: 1px solid {WARN_ORANGE}; border-radius: 4px; padding: 5px; font-weight: bold;")
        self.btn_emergency.setCheckable(True)
        self.btn_emergency.clicked.connect(self.toggle_emergency)
        self.ctrl_panel.addWidget(self.btn_emergency)
        
        col1.addWidget(self.ctrl_panel)
        main_layout.addLayout(col1, stretch=2)

        # ---------------------------------------------------------
        # COLUMN 2: CENTER CAVAS (Dual Maps)
        # ---------------------------------------------------------
        col2 = QVBoxLayout()
        col2.setSpacing(15)
        
        # GRID 1: AI PREFERRED
        self.ai_panel = FuturisticPanel("GRID 1: AI TOPOLOGY PREDICTION", MAGENTA, compact=True)
        self.swarm_viz_ai = ConstellationVisualizer(is_ai=True)
        self.ai_panel.addWidget(self.swarm_viz_ai, stretch=1)
        
        # Match Progress Bar
        match_layout = QHBoxLayout()
        self.lbl_match_pct = QLabel("FORMATION CONVERGENCE:")
        self.lbl_match_pct.setStyleSheet(f"color: {MAGENTA}; font-family: 'Orbitron'; font-weight: bold; border:none;")
        self.match_bar = QProgressBar()
        self.match_bar.setRange(0, 100)
        self.match_bar.setValue(100)
        self.match_percentage = 100.0
        self.match_bar.setTextVisible(False)
        self.match_bar.setStyleSheet(f"""
            QProgressBar {{ border: 1px solid {MAGENTA}; border-radius: 4px; background-color: #050505; max-height: 8px; }} 
            QProgressBar::chunk {{ background-color: {MAGENTA}; border-radius: 2px; }}
        """)
        match_layout.addWidget(self.lbl_match_pct)
        match_layout.addWidget(self.match_bar, stretch=1)
        self.ai_panel.addLayout(match_layout)
        col2.addWidget(self.ai_panel, stretch=1)

        # GRID 2: REALITY OVERLAY
        self.actual_panel = FuturisticPanel("GRID 2: ACTUAL SATELLITE TELEMETRY", CYAN, compact=True)
        self.swarm_viz_actual = ConstellationVisualizer(is_ai=False)
        self.actual_panel.addWidget(self.swarm_viz_actual, stretch=1)
        
        self.hil_widget = HILSimulationWidget()
        self.hil_widget.setFixedHeight(80) # Compress HIL widget to fit space efficiently
        self.actual_panel.addWidget(self.hil_widget)
        
        col2.addWidget(self.actual_panel, stretch=1)
        main_layout.addLayout(col2, stretch=5)

        # ---------------------------------------------------------
        # COLUMN 3: RIGHT PANEL (AI Alerts, Comms, Logs)
        # ---------------------------------------------------------
        col3 = QVBoxLayout()
        col3.setSpacing(15)
        
        # Global Event Overlay
        self.event_panel = FuturisticPanel("AI THREAT ANALYSIS", RED)
        self.lbl_threat = QLabel("NOMINAL")
        self.lbl_threat.setStyleSheet(f"color: {GREEN}; font-size: 20px; font-weight: bold; border: none; font-family: 'Orbitron';")
        self.lbl_threat.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_threat.setWordWrap(True)
        self.event_panel.addWidget(self.lbl_threat)
        
        self.event_panel.addWidget(QLabel("")) # Spacing
        self.lbl_picam_feed = QLabel()
        self.lbl_picam_feed.setText("PICAM SUBSYSTEM: DISABLED")
        self.lbl_picam_feed.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_picam_feed.setStyleSheet(f"background-color: {BG_COLOR}; color: {TEXT_MUTED}; font-family: 'Orbitron'; font-size: 14px; border: 1px solid #333; min-height: 150px;")
        self.lbl_picam_feed.setWordWrap(True)
        self.event_panel.addWidget(self.lbl_picam_feed)
        
        col3.addWidget(self.event_panel)

        # AI Confidence / Networking
        self.network_panel = FuturisticPanel("NETWORK THROUGHPUT", CYAN)
        self.row_uplink = DataRow("UPLINK RATE", "0.0 Mbps", CYAN)
        self.network_panel.addWidget(self.row_uplink)
        self.row_downlink = DataRow("DOWNLINK RATE", "0.0 Mbps", CYAN)
        self.network_panel.addWidget(self.row_downlink)
        self.row_latency = DataRow("SIGNAL LATENCY", "0 ms", RED)
        self.network_panel.addWidget(self.row_latency)
        
        self.network_panel.addWidget(QLabel("")) # Spacer
        lbl_conf = QLabel("AI PREDICTION CONFIDENCE")
        lbl_conf.setStyleSheet(f"color: {TEXT_MUTED}; font-family: 'Consolas'; border:none; font-size:10px;")
        self.network_panel.addWidget(lbl_conf)
        self.conf_bar = QProgressBar()
        self.conf_bar.setValue(98)
        self.conf_bar.setTextVisible(False)
        self.conf_bar.setStyleSheet(f"QProgressBar {{ border: none; background-color: #050505; max-height: 4px; }} QProgressBar::chunk {{ background-color: {CYAN}; }}")
        self.network_panel.addWidget(self.conf_bar)
        
        col3.addWidget(self.network_panel)

        # Logs
        self.log_panel = FuturisticPanel("SYSTEM DIAGNOSTIC LOGS", TEXT_MUTED)
        self.txt_log = QTextEdit()
        self.txt_log.setReadOnly(True)
        self.txt_log.setStyleSheet(f"background-color: {BG_COLOR}; color: {CYAN}; font-family: 'Consolas'; font-size: 11px; border: none;")
        self.log_panel.addWidget(self.txt_log)
        col3.addWidget(self.log_panel, stretch=1)
        
        main_layout.addLayout(col3, stretch=2)

        self.log_msg("SYSTEM INITIALIZATION COMPLETE.")
        self.log_msg("AWAITING ORBITAL TELEMETRY LINKS...")

        # Signals
        self.slider_alt.valueChanged.connect(self.on_altitude_changed)
        self.slider_inc.valueChanged.connect(self.on_inclination_changed)

        # Simulation Tick (Heartbeat)
        self.sim_timer = QTimer(self)
        self.sim_timer.timeout.connect(self._global_tick)
        self.sim_timer.start(1000)

    def log_msg(self, msg):
        """Adds message to queue for batched UI update."""
        ts = time.strftime('%H:%M:%S')
        self.log_queue.append(f"[{ts}] {msg}")

    def _flush_logs(self):
        """Batched log update to prevent UI thread saturation."""
        if not self.log_queue:
            return
        
        # Merge all queued logs
        batch = "\n".join(self.log_queue)
        self.log_queue = []
        
        self.txt_log.append(batch)
        self.txt_log.ensureCursorVisible()
        
        # Log Capping
        max_lines = 300
        doc = self.txt_log.document()
        if doc.blockCount() > max_lines:
            cursor = self.txt_log.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.Start)
            for _ in range(doc.blockCount() - max_lines):
                cursor.select(QTextCursor.SelectionType.LineUnderCursor)
                cursor.removeSelectedText()
                cursor.deleteChar()

    # --- SIMULATION SLOTS ---
    def on_altitude_changed(self, val):
        self.lbl_alt.setText(f"ORBIT TARGET: {val} km")
        self.swarm_viz_actual.set_altitude(val)
        self.swarm_viz_ai.set_altitude(val)
        
    def toggle_emergency(self, checked):
        self.emergency_mode_active = checked
        if checked:
            self.log_msg("CRITICAL: EMERGENCY RECOVERY INITIATED. CHAIN SYSTEM ACTIVE.")
        else:
            self.log_msg("EMERGENCY RECOVERY ABORTED. RETURNING TO NOMINAL FORMATION.")
        
    def on_inclination_changed(self, val):
        self.lbl_inc.setText(f"INCLINATION: {val}°")
        self.swarm_viz_actual.set_inclination(val)
        self.swarm_viz_ai.set_inclination(val)

    def on_dtn_toggled(self, state):
        mode = "ON" if state else "OFF"
        self.log_msg(f"DTN Simulation Mode toggled {mode}.")
        self.latency_mgr.toggle_latency(bool(state))

    @pyqtSlot(int, dict)
    def update_node(self, node_id, packet):
        queued_packet = self.latency_mgr.push_packet(packet)
        if queued_packet is not None:
            self._process_packet(queued_packet)
            
    def _clear_evasion(self):
        self.swarm_viz_actual.clear_evasion()
        self.swarm_viz_ai.clear_evasion()
        self.log_msg("EVASION COMPLETE. RETURNING TO NOMINAL FORMATION.")
        
    def on_formation_changed(self, mode_str):
        self.swarm_viz_ai.set_mode(mode_str)
        self.swarm_viz_actual.set_mode(mode_str)
        
    def recalculate_geometry(self):
        """Forces the swarm into highly dense Mapping Mode to cover lost nodes."""
        if not getattr(self, '_recalc_logged', False):
            self.log_msg("CRITICAL: NODE LOST. INITIATING AUTONOMOUS RE-PHASING.")
            self._recalc_logged = True
            
        # Overwrite user combo index directly to force Math UI to follow AI
        index = self.cmb_formation.findText("MAPPING_SWARM")
        if index >= 0:
            self.cmb_formation.setCurrentIndex(index)

    def _process_packet(self, packet):
        # Allow pure event packets from AI Fusion
        event = packet.get('event')
        phenomenon = packet.get('phenomenon', packet.get('detected_phenomenon'))
        status = packet.get('status', 'ONLINE')
        node_id = packet.get('node_id', -1)

        # Handle LOST LINK status
        if status == "LOST LINK":
            # self.handle_picam_error() # Local camera is now independent
            self.log_msg(f"WARNING: PiMaster reports VISION LOST LINK (Network).")

        if event or phenomenon:
            display_phenom = event if event else phenomenon
            if display_phenom and display_phenom != "NONE":
                # Strip ANOMALY: prefix for cleaner UI
                clean_phenom = str(display_phenom).replace("ANOMALY: ", "").replace("PHENO: ", "").replace("PHENO:", "")
                self.lbl_threat.setText(f"AI: {clean_phenom}")
                self.lbl_threat.setStyleSheet(f"color: white; background-color: {RED}; font-size: 16px; font-weight: bold; border-radius: 4px; padding: 5px;")
                self.log_msg(f"AI DISCOVERY: {clean_phenom}")
                
                # Voice Integration Sync
                if "ANOMALY" in str(display_phenom):
                    self.voice.speak("Confirmed anomaly in sector alpha. Analyzing geological impact.")
                    # Visual Flash Effect
                    self._flash_threat_label()
                           # Security Alarm Trigger - Unified Throttling
                if display_phenom == "SECURITY_ALARM":
                    attacker = packet.get("attacker_ip", "UNKNOWN")
                    target_uuid = packet.get("target_uuid", "UNKNOWN")
                    # Only trigger overlay if not already visible
                    if not self.security_overlay.isVisible():
                        self.security_overlay.trigger(attacker, target_uuid)
                    self._handle_discovery("SECURITY_ALARM")
                
                # Discovery Triggers - Unified Throttling
                if "PHENO:" in str(display_phenom) or "ANOMALY:" in str(display_phenom):
                    self._handle_discovery(display_phenom)
            
                if display_phenom == "METEOR_IMPACT" or "PHENO: METEOR" in str(display_phenom):
                    t_node = 0 
                    tx, ty = 5.0, 5.0
                    if t_node in self.kinematic_states:
                        k = self.kinematic_states[t_node]
                        tx, ty = 5.0 + k.x, 5.0 + k.y
                    self.swarm_viz_actual.trigger_evasion(tx, ty)
                    self.swarm_viz_ai.trigger_evasion(tx, ty)
                    QTimer.singleShot(7000, self._clear_evasion)
            
            # If it's a pure event packet, we might be done. 
            # But the PiMaster packet contains telemetry too.
            if event and not packet.get('telemetry'):
                return 

        # Handle unified PiMaster telemetry
        telemetry = packet.get('telemetry')
        kinematics = packet.get('kinematics')
        
        if node_id == "PiMaster-01" and telemetry:
            self.last_packet_time = time.time()
            # Map aggregated telemetry as if it's the primary node display for now
            hw = {
                'node_id': 1, # Map PiMaster to Node 1 (Master)
                'env': telemetry,
                'kinematics': kinematics if kinematics else {}
            }
            self._process_node_hardware(1, hw)
            return

        swarm_data = packet.get('swarm_data')
        if swarm_data is not None:
            # We got the new unified packet
            self.last_packet_time = time.time()
            if phenomenon and phenomenon != "NONE":
                self.lbl_threat.setText(f"AI: {phenomenon}")
                self.lbl_threat.setStyleSheet(f"color: white; background-color: {RED}; font-size: 16px; font-weight: bold; border-radius: 4px; padding: 5px;")
            
            for str_nid, node_info in swarm_data.items():
                nid = int(str_nid)
                # Reconstruct legacy packet format for generic processor
                hw = {
                    'node_id': nid,
                    'kinematics': {
                        'ax': node_info.get('accel_x', 0.0),
                        'ay': node_info.get('accel_y', 0.0),
                        'az': node_info.get('accel_z', 0.0)
                    },
                    'env': {
                        'temp': node_info.get('temp', 0.0),
                        'humidity': node_info.get('humidity', 0.0),
                        'dist': node_info.get('distance', 400.0)
                    }
                }
                self._process_node_hardware(nid, hw)
                
            # 4. Self-Healing Trigger
            active_nodes = [int(k) for k in swarm_data.keys()]
            if len(active_nodes) < 4 and self.chk_healing.isChecked():
                self.recalculate_geometry()
            return
            
        # Standard legacy hardware telemetry packet processing follows
        hw = packet.get('hw', packet) # Fallback to base packet if 'hw' is missing
        node_id = packet.get('node_id', hw.get('node_id', -1))
        
        if node_id == -1: return # Ignore malformed packets directly
        
        self.last_packet_time = time.time()
        self._process_node_hardware(node_id, hw)
        
    def _process_node_hardware(self, node_id, hw):
        # Throttle Expensive UI Updates
        now = time.time()
        update_ui = (now - self.last_telem_ui_update) > 0.2 # 5Hz limit
        
        up = 45.2 + random.uniform(-1, 1)
        down = 112.4 + random.uniform(-2, 2)
        lat = 12 + int(random.uniform(-2, 5))
        
        if update_ui:
            self.row_uplink.set_value(f"{up:.1f} Mbps", CYAN)
            self.row_downlink.set_value(f"{down:.1f} Mbps", CYAN)
            self.row_latency.set_value(f"{lat} ms", GREEN)

        # Integration mapping
        kinematics = hw.get('kinematics', {})
        ax = kinematics.get('ax', 0.0)
        ay = kinematics.get('ay', 0.0)
        
        # Dynamically register nodes
        if node_id not in self.kinematic_states:
            self.kinematic_states[node_id] = KinematicState(node_id)
            
        self.kinematic_states[node_id].integrate(ax, ay)
        
        # Kinetic Anomaly Detection
        az = kinematics.get('az', 9.8)
        if abs(az) > 15.0:
            hw['kinetic_anomaly'] = True
            self.lbl_picam_feed.setText(f"[PHYSICAL IMPACT ALERT]\nNODE {node_id} KINETIC SHOCK (Z={az:.2f}g)")
            self.log_msg(f"CRITICAL: Kinetic anomaly on Node {node_id}.")
        
        self.node_cache[node_id] = hw
        
        # Update Telemetry Sidebar if Node is selected
        if node_id == self.selected_node_id and update_ui:
            env = hw.get('env', {})
            t = env.get('temp', 0)
            p = env.get('pressure', env.get('press', 1013.25)) # Sync with firmware keys
            h = env.get('humidity', 0.0)
            dist = env.get('dist', env.get('distance', 400.0))
            dust = MarsScience.calculate_dust_density(dist)
            
            # Power Sync
            pow_data = hw.get('pow', {})
            v = pow_data.get('v_bus', pow_data.get('v_bat', env.get('voltage', env.get('batt', 0))))
            
            # Kinematics Sync
            pitch = kinematics.get('pitch', 0.0)
            roll = kinematics.get('roll', 0.0)
            
            dust = MarsScience.calculate_dust_density(dist)
            
            # New Sensors: Prox & Flame
            prox = env.get('prox', 1) # 0 = DETECTED
            flame = env.get('flame', 1) # 0 = DETECTED
            
            # Update UI
            self.tel_pitch.set_value(f"{pitch:.1f}°")
            self.tel_roll.set_value(f"{roll:.1f}°")
            self.tel_temp.set_value(f"{t:.1f} °C", RED if t > 50 else CYAN)
            self.tel_press.set_value(f"{p:.1f} hPa", WARN_ORANGE if p < 800 else CYAN)
            self.tel_humid.set_value(f"{h:.1f} %", CYAN)
            self.tel_dust.set_value(f"{dust:.2f} mg/m³", ORANGE if dust > 15 else CYAN)
            
            self.tel_prox.set_value("!!! DETECTED !!!" if prox == 0 else "CLEAR", RED if prox == 0 else GREEN)
            self.tel_flame.set_value("!!! FLAME !!!" if flame == 0 else "NOMINAL", RED if flame == 0 else GREEN)

            self.tel_batt.set_value(f"{v:.2f} V", RED if v < 3.5 else GREEN)
            self.last_telem_ui_update = now
            
        # Store for AI Fusion
        self.current_env = hw.get('env', {})
        self.current_kinematics = hw.get('kinematics', {})



    def _clear_visual_interference(self):
        self.visual_interference_active = False

    def purge_compromised_node(self):
        """Sends purge command to Pi and clears UI overlay."""
        attacker_ip = self.security_overlay.attacker_ip
        self.log_msg(f"INITIATING PURGE FOR {attacker_ip}...")
        
        # Send to Pi on Port 4211
        cmd = {
            "CMD": "PURGE_LOCK",
            "target_ip": attacker_ip,
            "target_uuid": self.security_overlay.target_uuid,
            "timestamp": time.time()
        }
        
        try:
            purge_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            # Send to PI_IP on Port 4211
            purge_sock.sendto(json.dumps(cmd).encode(), (PI_IP, 4211))
            purge_sock.close()
        except Exception as e:
            self.log_msg(f"PURGE ERROR: {e}")
            
        self.security_overlay.dismiss()
        self.voice.speak("Node purged. Compromised sector isolated.")
        self.log_msg(f"SUCCESS: {attacker_ip} BLACKLISTED PERMANENTLY.")

    def resizeEvent(self, event):
        """Ensure security overlay scales with window."""
        super().resizeEvent(event)
        self.security_overlay.resize(self.size())

    @pyqtSlot()
    def handle_picam_error(self):
        """Called if the background camera worker fails."""
        self.lbl_picam_feed.setText("LOCAL PICAM ERROR: SIGNAL LOST")
        self.lbl_picam_feed.setStyleSheet("background-color: black; color: red; font-size: 18px; border: 2px solid red;")

    def _handle_discovery(self, phenomenon):
        """Unified throttling and event handling for all AI discoveries."""
        now = time.time()
        if phenomenon == self.last_phenomenon and (now - self.last_phenomenon_time) < self.detection_cooldown:
            return

        # Update State
        self.last_phenomenon = phenomenon
        self.last_phenomenon_time = now
        
        clean_p = str(phenomenon).replace("ANOMALY: ", "").replace("PHENO: ", "")
        
        # UI Update (Always update text but throttle expensive FX)
        self.lbl_threat.setText(f"AI: {clean_p}")
        self.lbl_threat.setStyleSheet(f"color: white; background-color: {RED}; font-size: 16px; font-weight: bold; border-radius: 4px; padding: 5px;")
        
        self.log_msg(f"PHENOMENON DETECTED: {clean_p}")
        self._flash_threat_label()

        # Audio & Logic Mapping
        if "SECURITY_ALARM" in phenomenon:
            self.voice.speak("Breach in Sector Alpha.")
        elif "METEOR_IMPACT" in phenomenon:
            self.voice.speak("Meteor impact detected.")
        elif "SOLAR_FLARE" in phenomenon:
            self.voice.speak("Solar flare alert. Hardware protection active.")
        elif "WATER ICE" in phenomenon:
            self.voice.speak("Water ice signature confirmed in Sector Alpha.")
        elif "DUST STORM" in phenomenon:
            self.voice.speak("Global dust storm inbound. engaging filters.")
            self.visual_interference_active = True
            QTimer.singleShot(10000, self._clear_visual_interference)
        elif "CRATER" in phenomenon:
            self.voice.speak("Geological formation identified. Potential landing zone.")

    def _flash_threat_label(self):
        """Creates a high-intensity red flash for anomalies."""
        self.lbl_threat.setStyleSheet(f"color: white; background-color: {CRIT_RED}; font-size: 18px; font-weight: bold; border: 2px solid white; border-radius: 4px; padding: 5px;")
        QTimer.singleShot(500, lambda: self.lbl_threat.setStyleSheet(f"color: white; background-color: {RED}; font-size: 16px; font-weight: bold; border-radius: 4px; padding: 5px;"))
        QTimer.singleShot(1000, lambda: self.lbl_threat.setStyleSheet(f"color: white; background-color: {CRIT_RED}; font-size: 18px; font-weight: bold; border: 2px solid white; border-radius: 4px; padding: 5px;"))
        QTimer.singleShot(1500, lambda: self.lbl_threat.setStyleSheet(f"color: white; background-color: {RED}; font-size: 16px; font-weight: bold; border-radius: 4px; padding: 5px;"))

    def _clear_visual_interference(self):
        self.visual_interference_active = False # Reset flag

    def _global_tick(self):
        matured = self.latency_mgr.poll_packets()
        for pkt in matured:
            self._process_packet(pkt)
            
        current_time = time.time()
        
        # COMMS BLACKOUT WATCHDOG LOGIC
        if current_time - self.last_packet_time > 2.0:
            # TRIGGER COMMS_BLACKOUT EVENT
            self.lbl_integrity.setText("0%")
            self.lbl_integrity.setStyleSheet(f"color: {RED}; font-size: 32px; font-weight: bold; font-family: 'Orbitron'; border: none;")
            self.row_latency.set_value("999 ms", RED)
            self.row_uplink.set_value("0.0 Mbps", RED)
            self.row_downlink.set_value("0.0 Mbps", RED)
            self.row_active_nodes.set_value("0 / 4", RED)
            
            # ZERO OUT CACHED NODE TELEMETRY SO LIVE OVERVIEW FLUSHES TO ZERO
            self.tel_pitch.set_value("0.0°", RED)
            self.tel_roll.set_value("0.0°", RED)
            self.tel_temp.set_value("0.0 °C", RED)
            self.tel_press.set_value("0.0 hPa", RED)
            self.tel_dust.set_value("0.0 mg/m³", RED)
            
            # Grey out visual nodes
            self.swarm_viz_actual.set_node_states({})
            # (In constellation_visualizer.py, empty dict draws them faintly or greyed)
            
            if not getattr(self, '_total_loss_logged', False):
                self.log_msg("CRITICAL: COMMS_BLACKOUT EVENT (Timeout > 2s).")
                self._total_loss_logged = True
            return
            
        # Global Health Processing \ Integrity check (> 3s without UDP packet)
        node_states = {} # nid -> 'ACTIVE', 'DAMAGED', 'MISSING'
        
        # Base fleet is 1 Master (ID: 1) and 3 Workers (IDs: 2, 3, 4)
        expected_nodes = [1, 2, 3, 4]

        # Initialize all as missing
        for en in expected_nodes:
            node_states[en] = 'MISSING'

        for nid, state in self.kinematic_states.items():
            if nid not in expected_nodes: continue

            time_since_last = current_time - state.last_update_time
            if time_since_last > 2.0:
                if state.is_alive:
                    state.is_alive = False
                    self.log_msg(f"[FAULT] NODE {nid} LOST TELEMETRY (Timeout > 2s).")
                    self.handle_node_ghost(nid)
                node_states[nid] = 'GHOST'
            else:
                # Check for damage markers
                hw_cache = self.node_cache.get(nid, {})
                kinetic_anomaly = hw_cache.get('kinetic_anomaly', False)
                if kinetic_anomaly:
                    node_states[nid] = 'DAMAGED'
                else:
                    node_states[nid] = 'ACTIVE'
                
        active_count = sum(1 for v in node_states.values() if v == 'ACTIVE')
        damaged_count = sum(1 for v in node_states.values() if v == 'DAMAGED')
        missing_count = sum(1 for v in node_states.values() if v == 'MISSING')
                
        # Integrity Calculation
        self._total_loss_logged = False
        if active_count == 0 and damaged_count == 0:
            pass # Handled by COMMS BLACKOUT
        else:
            # Full point for active, half point for damaged
            integrity_score = ((active_count * 1.0) + (damaged_count * 0.5)) / len(expected_nodes) * 100.0
            self.lbl_integrity.setText(f"{integrity_score:.0f}%")
            self.lbl_integrity.setStyleSheet(f"color: {GREEN if integrity_score >= 90 else ORANGE if integrity_score > 50 else RED}; font-size: 32px; font-weight: bold; font-family: 'Orbitron'; border: none;")
            
            status_text = f"A:{active_count} D:{damaged_count} M:{missing_count}"
            self.row_active_nodes.set_value(status_text, GREEN if active_count == len(expected_nodes) else (ORANGE if damaged_count > 0 else RED))

        # Average Battery
        tot_batt = 0
        for nid, data in self.node_cache.items():
            v = data.get('env', {}).get('voltage', 0)
            if v > 0:
                pct = min(100, max(0, ((v - 3.0) / 1.2) * 100))
                tot_batt += pct
                
            self.storm_tracker.push_reading(nid, data.get('env', {}).get('pressure', 1010.0))
            
        if self.node_cache:
            avg_batt = tot_batt / len(self.node_cache)
            self.row_avg_batt.set_value(f"{avg_batt:.0f}%", RED if avg_batt < 20 else GREEN)
        
        # Check Dust Accummulation First
        high_dust = False
        for nid, data in self.node_cache.items():
            dust = data.get('env', {}).get('dust_density', data.get('dust_reflection', 0.0))
            if dust > 50:
                high_dust = True
                break
        
        # Data Fusion AI Alert (Fuses Swarm Telemetry)
        is_storm, threat_lvl, trigger_node, is_prox, phenomenon_type = self.intelligence_node.evaluate_threat(
            self.node_cache, 
            self.storm_tracker, 
            None # Camera feed removed
        )
        
        if high_dust:
            self.lbl_threat.setText("CAUTION: DUST ACCUMULATION")
            self.lbl_threat.setStyleSheet(f"color: black; background-color: {ORANGE}; font-size: 14px; font-weight: bold; border-radius: 4px; padding: 5px;")
        elif phenomenon_type:
            # UNIFIED THROTTLED ALERT SYSTEM
            self._handle_discovery(phenomenon_type)
        elif is_prox:
            self.lbl_threat.setText("PROXIMITY WARNING\nCOLLISION RISK HIGH")
            self.lbl_threat.setStyleSheet(f"color: black; background-color: {ORANGE}; font-size: 16px; font-weight: bold; border-radius: 4px; padding: 5px;")
        else:
            self.lbl_threat.setText("NOMINAL")
            self.lbl_threat.setStyleSheet(f"color: {GREEN}; font-size: 20px; font-weight: bold; border: none; font-family: 'Orbitron';")

        # Map AI Processing
        self.swarm_viz_actual.set_node_states(node_states)
        self.swarm_viz_actual.update_actual_nodes(self.kinematic_states)
        
        # Evaluate Swarm Formation Control Logic
        ai_recommended_mode = self.cmb_formation.currentText()
        if self.intelligence_node.active_alert:
            ai_recommended_mode = "STORM_CHASER"
            
        if self.emergency_mode_active:
            ai_recommended_mode = "EMERGENCY_RECOVERY"
            
        self.swarm_viz_ai.set_mode(ai_recommended_mode)
        self.swarm_viz_ai.set_anomaly(self.intelligence_node.anomaly_center)
        self.swarm_viz_actual.set_mode(ai_recommended_mode)
        
        # Match Score
        active_and_damaged = [nid for nid, state in node_states.items() if state in ['ACTIVE', 'DAMAGED']]
        actual_pts = self.swarm_viz_actual.get_actual_positions(active_and_damaged)
        self.swarm_viz_ai.set_node_states(node_states)
        ai_pts = self.swarm_viz_ai.generate_ai_formation(ai_recommended_mode)
        
        # No longer using 2D draw_link_lines.
        # The 3D OpenGL visually handles linking inside update_scene automatically based on node states!
        pass
        
        match_score = 100.0
        if actual_pts and ai_pts:
            total_dist = sum(min(math.dist(p1, p2) for p2 in ai_pts) for p1 in actual_pts)
            avg_dist = total_dist / max(1, len(actual_pts))
            distance_penalty = (avg_dist / 2500.0) * 100.0
            match_score = max(0.0, 100.0 - distance_penalty) * (min(4, len(active_and_damaged)) / 4.0)
        else:
            match_score = 0.0
            
        # Smooth
        if abs(self.match_percentage - match_score) > 2.0:
            self.match_percentage += 2.0 if self.match_percentage < match_score else -2.0
        else:
            self.match_percentage = match_score
            
        self.match_bar.setValue(int(self.match_percentage))
        perc_val = f"{self.match_percentage:.1f}%"
        self.lbl_match_pct.setText(f"FORMATION CONVERGENCE: {perc_val}")
        
        if self.match_percentage > 80:
             bar_color = GREEN
        elif self.match_percentage > 50:
             bar_color = ORANGE
        else:
             bar_color = RED
        self.match_bar.setStyleSheet(f"QProgressBar {{ border: 1px solid {bar_color}; border-radius: 4px; background-color: #050505; max-height: 8px; }} QProgressBar::chunk {{ background-color: {bar_color}; border-radius: 2px; }}")

        # Artificial simulated fluctuations for "Network Throughput"
        conf_swing = 100 if self.match_percentage > 90 else int(self.match_percentage)
        self.conf_bar.setValue(conf_swing)
    def handle_node_ghost(self, node_id, state="GHOST"):
        """Triggered when a node times out (> 2s). Initiates swarm reorganization."""
        active_nodes = [nid for nid, state in self.swarm_viz_actual.node_states.items() if state == 'ACTIVE']
        
        # Trigger "Reorganizing Swarm" Alert
        self.lbl_threat.setText("!!! REORGANIZING SWARM !!!")
        self.lbl_threat.setStyleSheet(f"color: white; background-color: {CRIT_RED}; font-size: 20px; font-weight: bold; border-radius: 4px; padding: 10px; border: 2px solid white;")
        self._flash_threat_label()
        
        # Determine Transformation Logic
        if len(active_nodes) == 3:
            # Shift from Square to Triangle
            self.log_msg(f"NODE {node_id} GONE. SHIFTING TO TRIANGLE PATTERN DELTA.")
            self.voice.speak(f"Loss of signal on Node {node_id}. Reorganizing constellation to Triangle Pattern Delta.")
            
            # Transition to Triangle formation (NAVIGATION_SWARM uses fixed equilateral)
            index = self.cmb_formation.findText("NAVIGATION_SWARM")
            if index >= 0:
                self.cmb_formation.setCurrentIndex(index)
        else:
            self.log_msg(f"NODE {node_id} GONE. MAINTAINING CURRENT AUTONOMY.")
            self.voice.speak(f"Warning. Node {node_id} connection terminated.")

    def calibrate_kinematics(self):
        """Zeroes all mesh values to (0,0) by evaluating current accelerometers."""
        for state in self.kinematic_states.values():
            state.calibrate()
        self.log_msg("ASTRODYNAMICS CENTER CALIBRATED TO (0,0,0).")

    def closeEvent(self, event):
        self.udp_receiver.stop()
        super().closeEvent(event)
