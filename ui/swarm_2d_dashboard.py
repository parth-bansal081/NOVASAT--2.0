import sys
import numpy as np
import time
import socket
import json
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QPushButton, QLabel, QFrame)
from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QThread, pyqtSlot
import pyqtgraph as pg

# --- THEME CONSTANTS ---
BG_COLOR = "#0A0E17"
PANEL_BG = "#151A22"
ACCENT_CYAN = "#00F2FF"
CRIT_RED = "#FF3366"
WARN_ORANGE = "#FF9900"
TEXT_COLOR = "#E0E6ED"
GRID_COLOR = "#2A3545"

class NavTelemetryReceiver(QThread):
    packet_received = pyqtSignal(int, float, float) # Node, ax, ay

    def __init__(self, port=4210):
        super().__init__()
        self.port = port
        self.running = True
        self.sock = None

    def run(self):
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.sock.bind(("0.0.0.0", self.port))
            self.sock.setblocking(False)
        except Exception:
            return

        while self.running:
            try:
                data, _ = self.sock.recvfrom(2048)
                if data:
                    text = data.decode('utf-8', errors='ignore').strip()
                    
                    # 1. Handle Secure Format: UUID|JSON|HMAC
                    if "|" in text:
                        parts = text.split("|")
                        if len(parts) == 3:
                            payload_json = parts[1]
                            try:
                                parsed = json.loads(payload_json)
                                nid = parsed.get("node_id", parsed.get("id", 0))
                                
                                # Process Kinematics (ax, ay)
                                kinematics = parsed.get('kinematics', parsed.get('hw', {}).get('kinematics', {}))
                                ax = kinematics.get('ax', parsed.get('ax', 0.0))
                                ay = kinematics.get('ay', parsed.get('ay', 0.0))
                                
                                # Standardize Node ID for Master (1)
                                if nid == "e4d3c2b1-a0b9-4f8e-bd7c-6d5e4f3a2b1c" or nid == "PiMaster-01":
                                    nid = 1
                                elif isinstance(nid, str) and not nid.isdigit():
                                    nid = 0 # Fallback
                                else:
                                    nid = int(nid)
                                    
                                self.packet_received.emit(nid, ax, ay)
                            except: pass
                        continue

                    # 2. Handle Raw JSON
                    if text.startswith('{'):
                        try:
                            parsed = json.loads(text)
                            nid = parsed.get("node_id", 0)
                            ax = parsed.get("ax", 0.0)
                            ay = parsed.get("ay", 0.0)
                            self.packet_received.emit(int(nid), float(ax), float(ay))
                        except: pass
                        continue

                    # 3. Legacy CSV fallback
                    parts = text.split(',')
                    if len(parts) >= 4:
                        nid = int(parts[0])
                        ax = float(parts[1])
                        ay = float(parts[2])
                        self.packet_received.emit(nid, ax, ay)
            except BlockingIOError:
                pass
            except Exception:
                pass
            self.msleep(20)

    def stop(self):
        self.running = False
        if self.sock: self.sock.close()
        self.wait()

class NodeTracker:
    """Inertial Navigation Map Logic handling specific 10x10 bounds."""
    def __init__(self, initial_x=0.0, initial_y=0.0):
        self.initial_x = initial_x
        self.initial_y = initial_y
        self.current_x = initial_x
        self.current_y = initial_y
        self.last_time = time.time()
        
    def integrate_position(self, ax, ay):
        now = time.time()
        dt = min(now - self.last_time, 0.5)
        self.last_time = now
        
        # Core Formula: Position = 1/2 * Accel * (Time)^2
        dx = 0.5 * ax * (dt**2)
        dy = 0.5 * ay * (dt**2)
        
        # Scale for visual mapping (Gravity vectors to logical graph units)
        SCALE_FACTOR = 50.0 
        
        self.current_x += (dx * SCALE_FACTOR)
        self.current_y += (dy * SCALE_FACTOR)
        
        # Clamping: Limit grid to 10x10 (-5 to 5 bounds)
        self.current_x = max(-5.0, min(5.0, self.current_x))
        self.current_y = max(-5.0, min(5.0, self.current_y))


class Swarm2DDashboard(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("NOVASAT 2.0 - 2D Swarm Topology")
        self.resize(1000, 700)
        self.setStyleSheet(f"background-color: {BG_COLOR}; color: {TEXT_COLOR};")

        # --- DATA STRUCTURES ---
        # Physical Nodes (Simulated initial scattered positions)
        self.raw_physical_nodes = {
            0: NodeTracker(-2.0,  3.0),
            1: NodeTracker( 1.5,  2.5),
            2: NodeTracker( 3.0, -1.0),
            3: NodeTracker(-1.0, -2.5)
        }
        
        # We apply calibration offset to raw nodes to get display nodes
        self.calibration_offset_x = 0.0
        self.calibration_offset_y = 0.0
        
        # AI Recommended Nodes
        self.ai_nodes = np.zeros((4, 2))
        self.current_event = "NORMAL"

        self.init_ui()
        self.update_ai_formation("NORMAL")
        
        # Network integration
        self.udp_receiver = NavTelemetryReceiver(port=4210)
        self.udp_receiver.packet_received.connect(self.process_hardware_telemetry)
        self.udp_receiver.start()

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
        
        lbl_plot = QLabel("2D XY COORDINATE PLANE (10x10)")
        lbl_plot.setStyleSheet("font-family: 'Consolas'; font-weight: bold; font-size: 14px;")
        lbl_plot.setAlignment(Qt.AlignmentFlag.AlignCenter)
        plot_layout.addWidget(lbl_plot)

        # PyQtGraph Settings
        pg.setConfigOptions(antialias=True)
        self.plot_widget = pg.PlotWidget(background=PANEL_BG)
        self.plot_widget.showGrid(x=True, y=True, alpha=0.3)
        
        # Set Grid Math (-5 to 5 creates a 10x10 unit grid)
        self.plot_widget.setXRange(-5, 5, padding=0)
        self.plot_widget.setYRange(-5, 5, padding=0)
        self.plot_widget.setAspectLocked(True) # Force square aspect ratio
        
        # Hide standard axes for cleaner UI, rely on the visual grid
        self.plot_widget.getAxis('left').setPen(GRID_COLOR)
        self.plot_widget.getAxis('bottom').setPen(GRID_COLOR)
        
        # Physical Nodes (White / Green dots)
        self.scatter_physical = pg.ScatterPlotItem(
            size=14, 
            pen=pg.mkPen(None),
            name="Physical"
        )
        
        # AI Recommendation (Red Circles)
        self.scatter_ai = pg.ScatterPlotItem(
            size=22, 
            pen=pg.mkPen(color=CRIT_RED, width=3), # Red Outline
            brush=pg.mkBrush(255, 51, 102, 30),    # Transparent Red fill
            name="AI Recommended"
        )
        
        self.plot_widget.addItem(self.scatter_ai)
        self.plot_widget.addItem(self.scatter_physical)
        
        plot_layout.addWidget(self.plot_widget)
        main_layout.addWidget(plot_container, stretch=3)

        # ---------------------------------------------
        # RIGHT PANEL: CONTROLS
        # ---------------------------------------------
        control_container = QFrame()
        control_container.setStyleSheet(f"background-color: {PANEL_BG}; border: 1px solid #333; border-radius: 8px;")
        control_layout = QVBoxLayout(control_container)
        
        lbl_controls = QLabel("SWARM CONTROL INTERFACE")
        lbl_controls.setStyleSheet(f"color: {ACCENT_CYAN}; font-family: 'Consolas'; font-weight: bold; font-size: 16px;")
        lbl_controls.setAlignment(Qt.AlignmentFlag.AlignCenter)
        control_layout.addWidget(lbl_controls)
        
        # --- EVENT SIMULATION BUTTONS ---
        control_layout.addSpacing(20)
        lbl_events = QLabel("SIMULATE AI EVENTS:")
        lbl_events.setStyleSheet("color: #888; font-family: 'Consolas'; font-size: 12px;")
        control_layout.addWidget(lbl_events)
        
        self.btn_normal = QPushButton("NORMAL (Even Grid)")
        self.btn_normal.setStyleSheet(self._btn_style("#333", "white"))
        self.btn_normal.clicked.connect(lambda: self.update_ai_formation("NORMAL"))
        
        self.btn_dust = QPushButton("DUST STORM (Cluster)")
        self.btn_dust.setStyleSheet(self._btn_style(WARN_ORANGE, "black"))
        self.btn_dust.clicked.connect(lambda: self.update_ai_formation("DUST_STORM"))
        
        self.btn_ice = QPushButton("ICE DEPOSIT (Mapping Line)")
        self.btn_ice.setStyleSheet(self._btn_style(ACCENT_CYAN, "black"))
        self.btn_ice.clicked.connect(lambda: self.update_ai_formation("ICE_DEPOSIT"))
        
        control_layout.addWidget(self.btn_normal)
        control_layout.addWidget(self.btn_dust)
        control_layout.addWidget(self.btn_ice)
        
        # --- CALIBRATION ---
        control_layout.addSpacing(30)
        lbl_cal = QLabel("HARDWARE CALIBRATION:")
        lbl_cal.setStyleSheet("color: #888; font-family: 'Consolas'; font-size: 12px;")
        control_layout.addWidget(lbl_cal)
        
        self.btn_zero = QPushButton("ZERO / CALIBRATE NODES")
        self.btn_zero.setStyleSheet(self._btn_style("#00FF41", "black"))
        self.btn_zero.clicked.connect(self.calibrate_physical)
        control_layout.addWidget(self.btn_zero)
        
        # Legend Context Text
        control_layout.addSpacing(40)
        self.lbl_status = QLabel("STATUS: NORMAL\n\nLEGEND:\n[White Dots] = Physical Hardware\n[Red Circles] = AI Recommendations")
        self.lbl_status.setStyleSheet("font-family: 'Consolas'; font-size: 13px; color: #BBB;")
        self.lbl_status.setWordWrap(True)
        control_layout.addWidget(self.lbl_status)
        
        control_layout.addStretch()
        main_layout.addWidget(control_container, stretch=1)

    def _btn_style(self, bg, color):
        return f"background-color: {bg}; color: {color}; font-weight: bold; padding: 12px; border-radius: 4px; font-family: 'Consolas';"

    # ---------------------------------------------
    # LOGIC METHODS
    # ---------------------------------------------
    def update_ai_formation(self, event):
        """
        Calculates and applies the target (x,y) coordinates for the AI Red Circles
        based on the detected event topology requirements.
        """
        self.current_event = event
        
        if event == "NORMAL":
            # 2x2 Even Walker-Delta Style Grid spanning roughly -2 to 2
            self.ai_nodes = np.array([
                [-2.0,  2.0],
                [ 2.0,  2.0],
                [-2.0, -2.0],
                [ 2.0, -2.0]
            ])
            self.lbl_status.setText("STATUS: NORMAL\n\nAI enforcing spaced grid for maximum communication coverage.")
            
        elif event == "DUST_STORM":
            # Clustered together in the center (tight radius around 0,0)
            self.ai_nodes = np.array([
                [-0.5,  0.5],
                [ 0.5,  0.5],
                [-0.5, -0.5],
                [ 0.5, -0.5]
            ])
            self.lbl_status.setText(f"STATUS: <font color='{WARN_ORANGE}'>DUST STORM DETECTED</font>\n\nAI shrinking perimeter. Contracting swarm to center for hazard protection.")
            
        elif event == "ICE_DEPOSIT":
            # Linear mapping formation across the X axis
            self.ai_nodes = np.array([
                [-3.0, 0.0],
                [-1.0, 0.0],
                [ 1.0, 0.0],
                [ 3.0, 0.0]
            ])
            self.lbl_status.setText(f"STATUS: <font color='{ACCENT_CYAN}'>ICE DEPOSIT DETECTED</font>\n\nAI aligning nodes linearly to perform surface-level scanning pass.")
            
        self.update_plot()

    @pyqtSlot(int, float, float)
    def process_hardware_telemetry(self, node_id, ax, ay):
        """2. Visual Update: Handles raw UDP packets computing integration positions."""
        if node_id in self.raw_physical_nodes:
            self.raw_physical_nodes[node_id].integrate_position(ax, ay)
        else:
            # Dynamically attach new nodes bounding around origin
            self.raw_physical_nodes[node_id] = NodeTracker(0.0, 0.0)
            self.raw_physical_nodes[node_id].integrate_position(ax, ay)
            
        self.update_plot()

    def calibrate_physical(self):
        """
        Zeroes the physical hardware visually by calculating the centroid 
        of all current hardware positions and setting that offset so the 
        group centers squarely visually at (0, 0).
        """
        pts = np.array([[n.current_x, n.current_y] for n in self.raw_physical_nodes.values()])
        if len(pts) > 0:
            centroid = np.mean(pts, axis=0) # [mean_x, mean_y]
            self.calibration_offset_x = centroid[0]
            self.calibration_offset_y = centroid[1]
            print(f"[CALIBRATE] Center zeroed to offset: {centroid}")
            self.update_plot()

    def update_plot(self):
        px, py, p_brushes = [], [], []
        
        # Active AI coordinate map
        ai_map = []
        for i in range(len(self.ai_nodes)):
            ai_map.append( (self.ai_nodes[i][0], self.ai_nodes[i][1]) )

        for n_idx, tracker in self.raw_physical_nodes.items():
            # Apply calibration constraints
            disp_x = tracker.current_x - self.calibration_offset_x
            disp_y = tracker.current_y - self.calibration_offset_y
            
            # Snap-To-Grid Drift Compensation Distance Calc
            is_locked = False
            for target_x, target_y in ai_map:
                dist = np.sqrt( (disp_x - target_x)**2 + (disp_y - target_y)**2 )
                if dist < 0.5:
                    is_locked = True
                    break
                    
            if is_locked:
                p_brushes.append(pg.mkBrush(0, 255, 65, 255)) # Glowing Neon Green "In Position"
            else:
                p_brushes.append(pg.mkBrush(255, 255, 255, 255)) # Solid White Drifting
                
            px.append(disp_x)
            py.append(disp_y)
        
        ax, ay = self.ai_nodes[:, 0], self.ai_nodes[:, 1]
        
        self.scatter_physical.setData(x=px, y=py, brush=p_brushes)
        self.scatter_ai.setData(x=ax, y=ay)

    def closeEvent(self, event):
        self.udp_receiver.stop()
        super().closeEvent(event)

def main():
    app = QApplication(sys.argv)
    window = Swarm2DDashboard()
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
