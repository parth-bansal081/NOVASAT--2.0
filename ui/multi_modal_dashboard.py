import sys
import numpy as np
import socket
import json
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QLabel, QFrame, QTextEdit)
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QTimer
import pyqtgraph as pg
import math

# --- THEME CONSTANTS ---
BG_COLOR = "#0A0E17"
PANEL_BG = "#151A22"
ACCENT_CYAN = "#00F2FF"
CRIT_RED = "#FF3366"
WARN_ORANGE = "#FF9900"
TEXT_COLOR = "#E0E6ED"
GRID_COLOR = "#2A3545"

class UDPListener(QThread):
    event_received = pyqtSignal(str)
    
    def __init__(self, port=4211):
        super().__init__()
        self.port = port
        self.running = True
        
    def run(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind(("0.0.0.0", self.port))
        sock.settimeout(1.0)
        
        while self.running:
            try:
                data, addr = sock.recvfrom(1024)
                text = data.decode('utf-8')
                doc = json.loads(text)
                event = doc.get("Confirmed_Phenomenon", "NORMAL")
                self.event_received.emit(event)
            except socket.timeout:
                pass
            except Exception as e:
                pass

    def stop(self):
        self.running = False
        self.wait()

class MultiModalDashboard(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("NOVASAT 2.0 - Multi-Modal Swarm Command")
        self.resize(1100, 750)
        self.setStyleSheet(f"background-color: {BG_COLOR}; color: {TEXT_COLOR};")

        self.ai_nodes = np.zeros((4, 2))
        self.current_event = "NORMAL"

        self.init_ui()
        self.apply_formation("NORMAL")

        # UDP Receiver
        self.receiver = UDPListener()
        self.receiver.event_received.connect(self.handle_event)
        self.receiver.start()

    def init_ui(self):
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        main_layout = QHBoxLayout(main_widget)

        # ---------------------------------------------
        # LEFT PANEL: 2D PLOT WIDGET
        # ---------------------------------------------
        plot_container = QFrame()
        plot_container.setStyleSheet(f"background-color: {PANEL_BG}; border: 1px solid #333; border-radius: 8px;")
        plot_layout = QVBoxLayout(plot_container)
        
        lbl_plot = QLabel("AI SWARM TARGETS (10x10 GRID)")
        lbl_plot.setStyleSheet("font-family: 'Consolas'; font-weight: bold; font-size: 14px;")
        lbl_plot.setAlignment(Qt.AlignmentFlag.AlignCenter)
        plot_layout.addWidget(lbl_plot)

        # PyQtGraph Settings
        pg.setConfigOptions(antialias=True)
        self.plot_widget = pg.PlotWidget(background=PANEL_BG)
        self.plot_widget.showGrid(x=True, y=True, alpha=0.3)
        self.plot_widget.setXRange(-5, 5, padding=0)
        self.plot_widget.setYRange(-5, 5, padding=0)
        self.plot_widget.setAspectLocked(True)
        self.plot_widget.getAxis('left').setPen(GRID_COLOR)
        self.plot_widget.getAxis('bottom').setPen(GRID_COLOR)
        
        # AI Recommendation (Red Circles)
        self.scatter_ai = pg.ScatterPlotItem(
            size=22, 
            pen=pg.mkPen(color=CRIT_RED, width=3),
            brush=pg.mkBrush(255, 51, 102, 30),
            name="AI Recommended"
        )
        self.plot_widget.addItem(self.scatter_ai)
        plot_layout.addWidget(self.plot_widget)
        main_layout.addWidget(plot_container, stretch=3)

        # ---------------------------------------------
        # RIGHT PANEL: LOGS & STATUS
        # ---------------------------------------------
        log_container = QFrame()
        log_container.setStyleSheet(f"background-color: {PANEL_BG}; border: 1px solid #333; border-radius: 8px;")
        log_layout = QVBoxLayout(log_container)
        
        self.lbl_status = QLabel("SYSTEM STATUS: NOMINAL")
        self.lbl_status.setStyleSheet(f"color: {ACCENT_CYAN}; font-family: 'Consolas'; font-weight: bold; font-size: 16px;")
        self.lbl_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        log_layout.addWidget(self.lbl_status)
        
        log_layout.addSpacing(10)
        lbl_log = QLabel("MARS TACTICAL OPERATIONS LOG:")
        lbl_log.setStyleSheet("color: #888; font-family: 'Consolas'; font-size: 12px;")
        log_layout.addWidget(lbl_log)
        
        self.txt_log = QTextEdit()
        self.txt_log.setReadOnly(True)
        self.txt_log.setStyleSheet("background-color: #050505; color: #00FF41; font-family: 'Courier New'; font-size: 13px; border: 1px solid #222;")
        log_layout.addWidget(self.txt_log, stretch=1)
        
        main_layout.addWidget(log_container, stretch=1)
        self.log_msg("Command Center OS booted. Awaiting Multi-Modal links on Port 4211..")

    def log_msg(self, msg):
        self.txt_log.append(f"> {msg}")
        self.txt_log.ensureCursorVisible()

    # ---------------------------------------------
    # LOGIC METHODS
    # ---------------------------------------------
    def handle_event(self, event):
        if event == self.current_event:
            return # Ignore duplicates
            
        self.current_event = event
        self.apply_formation(event)

    def apply_formation(self, event):
        if event == "NOMINAL" or event == "NORMAL":
            self.ai_nodes = np.array([
                [-2.0,  2.0],
                [ 2.0,  2.0],
                [-2.0, -2.0],
                [ 2.0, -2.0]
            ])
            self.lbl_status.setText("SYSTEM STATUS: NOMINAL")
            self.lbl_status.setStyleSheet(f"color: {ACCENT_CYAN}; font-weight: bold; font-family: 'Consolas';")
            self.log_msg("Nominal environmental bounds. Resolving Grid Survey Mode.")
            
        elif event == "GLOBAL_DUST_STORM":
            self.ai_nodes = np.array([
                [-0.5,  0.5],
                [ 0.5,  0.5],
                [-0.5, -0.5],
                [ 0.5, -0.5]
            ])
            self.lbl_status.setText(f"EVENT: DUST STORM")
            self.lbl_status.setStyleSheet(f"color: {WARN_ORANGE}; font-weight: bold; font-family: 'Consolas';")
            self.log_msg("Dust Storm Detected (Haze + Pressure Drop). Entering Shield Mode.")
            
        elif event == "SOLAR_FLARE":
            self.ai_nodes = np.array([
                [-0.5,  0.5],
                [ 0.5,  0.5],
                [-0.5, -0.5],
                [ 0.5, -0.5]
            ])
            self.lbl_status.setText(f"EVENT: SOLAR FLARE")
            self.lbl_status.setStyleSheet(f"color: {WARN_ORANGE}; font-weight: bold; font-family: 'Consolas';")
            self.log_msg("Solar Flare Detected (Temp Spike + IMU Jitter). Entering Shield Mode.")

        elif event == "LANDING_ZONE" or event == "ICE_DEPOSIT":
            # Form a circle of radius 3
            radius = 3.0
            angles = np.linspace(0, 2 * np.pi, 4, endpoint=False)
            self.ai_nodes = np.column_stack((radius * np.cos(angles), radius * np.sin(angles)))
            
            self.lbl_status.setText(f"EVENT: {event}")
            self.lbl_status.setStyleSheet(f"color: {ACCENT_CYAN}; font-weight: bold; font-family: 'Consolas';")
            self.log_msg(f"{event.replace('_',' ')} Confirmed. Shifting to Circular Exploration Perimeter.")
            
        elif event == "METEOR_IMPACT":
            # Emergency Evasion: Flee to outer corners
            self.ai_nodes = np.array([
                [-4.5,  4.5],
                [ 4.5,  4.5],
                [-4.5, -4.5],
                [ 4.5, -4.5]
            ])
            self.lbl_status.setText(f"EVENT: METEOR IMPACT")
            self.lbl_status.setStyleSheet(f"color: {CRIT_RED}; font-weight: bold; font-family: 'Consolas';")
            self.log_msg("CRITICAL: Meteor Impact Detected (G-Force Spike + Flame). Evacuating to border coordinates.")
            
        self.update_plot()

    def update_plot(self):
        ax, ay = self.ai_nodes[:, 0], self.ai_nodes[:, 1]
        self.scatter_ai.setData(ax, ay)

    def closeEvent(self, event):
        self.receiver.stop()
        super().closeEvent(event)

def main():
    app = QApplication(sys.argv)
    window = MultiModalDashboard()
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
