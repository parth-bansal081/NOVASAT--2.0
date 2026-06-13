import sys
import numpy as np
import time
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QPushButton, QLabel, QFrame, QTextEdit)
from PyQt6.QtCore import Qt, QTimer
import pyqtgraph as pg

# --- THEME CONSTANTS ---
BG_COLOR = "#0A0E17"
PANEL_BG = "#151A22"
ACCENT_CYAN = "#00F2FF"
CRIT_RED = "#FF3366"
WARN_ORANGE = "#FF9900"
TEXT_COLOR = "#E0E6ED"
GRID_COLOR = "#2A3545"

class NodeState:
    def __init__(self, id):
        self.id = id
        self.last_heartbeat = time.time()
        self.is_alive = True
        self.x = 0.0
        self.y = 0.0
        self.target_x = 0.0
        self.target_y = 0.0

class GNCFlowerDashboard(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("NOVASAT 2.0 - Astrodynamics & GNC")
        self.resize(1100, 750)
        self.setStyleSheet(f"background-color: {BG_COLOR}; color: {TEXT_COLOR};")

        # Master Node Simulation State Trackers
        self.nodes = {
            1: NodeState(1),
            2: NodeState(2),
            3: NodeState(3),
            4: NodeState(4)
        }
        
        # 1. Heartbeat Monitor
        self.status_map = {1: "STATUS_ONLINE", 2: "STATUS_ONLINE", 3: "STATUS_ONLINE", 4: "STATUS_ONLINE"}
        
        self.current_mode = "MAPPING SWARM" # MAPPING SWARM or FLOWER
        self.alert_active = False

        self.init_ui()
        self.update_formation()

        # Engine Timers
        self.heartbeat_sim_timer = QTimer()
        self.heartbeat_sim_timer.timeout.connect(self.simulate_heartbeats)
        self.heartbeat_sim_timer.start(500) # Simulating active network packets 2Hz
        
        self.gnc_evaluator = QTimer()
        self.gnc_evaluator.timeout.connect(self.eval_health_and_render)
        self.gnc_evaluator.start(100) # Evaluates health logic 10Hz
        
        # Flash Timer
        self.flash_timer = QTimer()
        self.flash_timer.timeout.connect(self.toggle_flash)
        self.flash_state = False

    def init_ui(self):
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        main_layout = QHBoxLayout(main_widget)

        # ---------------------------------------------
        # LEFT PANEL: POLAR PLOT WIDGET
        # ---------------------------------------------
        plot_container = QFrame()
        plot_container.setStyleSheet(f"background-color: {PANEL_BG}; border: 1px solid #333; border-radius: 8px;")
        plot_layout = QVBoxLayout(plot_container)
        
        self.lbl_plot = QLabel("SWARM GNC TRACKER (XY / POLAR MAPPING)")
        self.lbl_plot.setStyleSheet(f"color: {ACCENT_CYAN}; font-family: 'Consolas'; font-weight: bold; font-size: 14px;")
        self.lbl_plot.setAlignment(Qt.AlignmentFlag.AlignCenter)
        plot_layout.addWidget(self.lbl_plot)

        # Alert Banner
        self.lbl_alert = QLabel("CONSTELLATION RE-BALANCING")
        self.lbl_alert.setStyleSheet(f"background-color: {CRIT_RED}; color: white; font-family: 'Consolas'; font-weight: bold; font-size: 14px; padding: 4px; border-radius: 4px;")
        self.lbl_alert.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_alert.setVisible(False)
        plot_layout.addWidget(self.lbl_alert)

        # PyQtGraph Settings
        pg.setConfigOptions(antialias=True)
        self.plot_widget = pg.PlotWidget(background=PANEL_BG)
        self.plot_widget.showGrid(x=True, y=True, alpha=0.3)
        self.plot_widget.setXRange(-5, 5, padding=0)
        self.plot_widget.setYRange(-5, 5, padding=0)
        self.plot_widget.setAspectLocked(True)
        self.plot_widget.getAxis('left').setPen(GRID_COLOR)
        self.plot_widget.getAxis('bottom').setPen(GRID_COLOR)
        
        # Alive Scatter
        self.scatter_alive = pg.ScatterPlotItem(
            size=22, 
            pen=pg.mkPen(color=ACCENT_CYAN, width=2),
            brush=pg.mkBrush(0, 242, 255, 40),
            name="Active"
        )
        
        # Dead Scatter
        self.scatter_dead = pg.ScatterPlotItem(
            size=28, 
            pen=pg.mkPen(color=CRIT_RED, width=3),
            brush=pg.mkBrush(255, 0, 0, 150),
            symbol='x',
            name="Decommissioned"
        )
        
        # AI Red Prediction Dots
        self.scatter_ai = pg.ScatterPlotItem(
            size=18, 
            pen=pg.mkPen(color=WARN_ORANGE, width=2, style=Qt.PenStyle.DashLine),
            brush=pg.mkBrush(255, 100, 0, 80),
            name="AI Target"
        )
        
        self.plot_widget.addItem(self.scatter_ai)
        self.plot_widget.addItem(self.scatter_dead)
        self.plot_widget.addItem(self.scatter_alive)
        
        # We will hold reference to Arrows individually
        self.z_vectors = []
        
        plot_layout.addWidget(self.plot_widget)
        main_layout.addWidget(plot_container, stretch=3)

        # ---------------------------------------------
        # RIGHT PANEL: CONTROLS
        # ---------------------------------------------
        control_container = QFrame()
        control_container.setStyleSheet(f"background-color: {PANEL_BG}; border: 1px solid #333; border-radius: 8px;")
        control_layout = QVBoxLayout(control_container)
        
        lbl_controls = QLabel("ASTRODYNAMICS COMMAND")
        lbl_controls.setStyleSheet(f"color: {ACCENT_CYAN}; font-family: 'Consolas'; font-weight: bold; font-size: 16px;")
        lbl_controls.setAlignment(Qt.AlignmentFlag.AlignCenter)
        control_layout.addWidget(lbl_controls)
        
        # --- MODE TOGGLE ---
        control_layout.addSpacing(20)
        lbl_mode = QLabel("FORMATION KINEMATICS:")
        lbl_mode.setStyleSheet("color: #888; font-family: 'Consolas'; font-size: 12px;")
        control_layout.addWidget(lbl_mode)
        
        self.btn_survey = QPushButton("MAPPING SWARM (Grid)")
        self.btn_survey.setStyleSheet(self._btn_style("#333", "white"))
        self.btn_survey.clicked.connect(lambda: self.set_mode("MAPPING SWARM"))
        
        self.btn_flower = QPushButton("FLOWER MAPPING (Polar)")
        self.btn_flower.setStyleSheet(self._btn_style(ACCENT_CYAN, "black"))
        self.btn_flower.clicked.connect(lambda: self.set_mode("FLOWER"))
        
        control_layout.addWidget(self.btn_survey)
        control_layout.addWidget(self.btn_flower)
        
        # --- CHAOS COMMANDS ---
        control_layout.addSpacing(30)
        lbl_fault = QLabel("AUTONOMOUS FAULT RECOVERY:")
        lbl_fault.setStyleSheet("color: #888; font-family: 'Consolas'; font-size: 12px;")
        control_layout.addWidget(lbl_fault)
        
        self.btn_kill = QPushButton("SIMULATE: KILL NODE 2")
        self.btn_kill.setStyleSheet(self._btn_style(CRIT_RED, "white"))
        self.btn_kill.clicked.connect(self.simulate_kill_node)
        control_layout.addWidget(self.btn_kill)

        self.btn_reset = QPushButton("RESET ALL LIFELINES")
        self.btn_reset.setStyleSheet(self._btn_style("#00FF41", "black"))
        self.btn_reset.clicked.connect(self.reset_nodes)
        control_layout.addWidget(self.btn_reset)
        
        # --- ANOMALY LOG ---
        control_layout.addSpacing(20)
        lbl_log = QLabel("ANOMALY LOG:")
        lbl_log.setStyleSheet(f"color: {WARN_ORANGE}; font-family: 'Consolas'; font-size: 12px; font-weight: bold;")
        control_layout.addWidget(lbl_log)
        
        self.txt_log = QTextEdit()
        self.txt_log.setReadOnly(True)
        self.txt_log.setStyleSheet(f"background-color: #050505; color: {TEXT_COLOR}; font-family: 'Courier New'; font-size: 12px; border: 1px solid #333;")
        control_layout.addWidget(self.txt_log, stretch=1)
        self.log_msg("SYSTEM INITIALIZED. NOMINAL.")
        
        main_layout.addWidget(control_container, stretch=1)

    def _btn_style(self, bg, color):
        return f"background-color: {bg}; color: {color}; font-weight: bold; padding: 12px; border-radius: 4px; font-family: 'Consolas';"

    def log_msg(self, msg):
        self.txt_log.append(f"> {msg}")
        self.txt_log.ensureCursorVisible()

    # ---------------------------------------------
    # GNC LOGIC METHODS
    # ---------------------------------------------
    def set_mode(self, mode):
        self.current_mode = mode
        self.update_formation()

    def simulate_heartbeats(self):
        """Simulate healthy nodes broadcasting ping packets"""
        for node in self.nodes.values():
            if node.is_alive:
                node.last_heartbeat = time.time()

    def simulate_kill_node(self):
        """Intentionally breaks node 2 by destroying its internal alive flag 
           and backdating its heartbeat to trigger the 5s fault system."""
        if 2 in self.nodes and self.nodes[2].is_alive:
            self.nodes[2].is_alive = False
            self.nodes[2].last_heartbeat = time.time() - 10.0 # Force timeout
            print("[CRITICAL] Node 2 Terminated. Awaiting 5s timeout...")

    def reset_nodes(self):
        for node in self.nodes.values():
            node.is_alive = True
            node.last_heartbeat = time.time()
            self.status_map[node.id] = "STATUS_ONLINE"
        self.lbl_alert.setVisible(False)
        self.flash_timer.stop()
        self.log_msg("LIFELINES RESET. ALL NODES ONLINE.")
        self.update_formation()

    def eval_health_and_render(self):
        """Runs 10Hz checking for DEAD nodes exceeding 3 seconds."""
        rebalance_needed = False
        current_time = time.time()

        for node_id, node in self.nodes.items():
            if node.is_alive and (current_time - node.last_heartbeat > 3.0):
                node.is_alive = False
                self.status_map[node_id] = "STATUS_OFFLINE"
                msg = f"CRITICAL: NODE [{node_id}] LOST. INITIATING AUTONOMOUS RE-PHASING."
                print(f"[FAULT] {msg}")
                self.log_msg(f"<font color='{CRIT_RED}'>{msg}</font>")
                rebalance_needed = True

        if rebalance_needed:
            self.trigger_rebalance_alert()
            self.update_formation() # Run Astrodynamics Re-Phasing Math
            
        self.interpolate_nodes() # Smooth Lerp (1.5s = 15 frames at 10Hz)
        self.render_plot() # Execute visual refresh

    def interpolate_nodes(self):
        # 10 Hz = 0.1s. To get 1.5s smoothing, factor is 0.1 / 1.5 = ~0.067 per frame
        for node in self.nodes.values():
            # Only interpolate alive nodes, dead ones freeze
            if node.is_alive:
                node.x += (node.target_x - node.x) * 0.067
                node.y += (node.target_y - node.y) * 0.067

    def calculate_target_positions(self, active_nodes_list):
        num_active = len(active_nodes_list)
        positions = []
        
        if num_active == 4:
            # Targets: corners of a 4x4 square centered at 0,0 (-2 to 2)
            positions = [
                [-2.0,  2.0],
                [ 2.0,  2.0],
                [-2.0, -2.0],
                [ 2.0, -2.0]
            ]
        elif num_active == 3:
            # Equilateral triangle with radius 3 units
            # Point 1 at (0, 3) 
            # Point 2 at (3 * cos(210 deg), 3 * sin(210 deg))
            # Point 3 at (3 * cos(330 deg), 3 * sin(330 deg))
            positions = [
                [0.0, 3.0],
                [3.0 * np.cos(np.radians(210)), 3.0 * np.sin(np.radians(210))],
                [3.0 * np.cos(np.radians(330)), 3.0 * np.sin(np.radians(330))]
            ]
        elif num_active == 2:
            # Opposite sides of the center (180 deg apart, radius 3)
            positions = [
                [-3.0, 0.0],
                [ 3.0, 0.0]
            ]
        elif num_active == 1:
            positions = [[0.0, 0.0]]
            
        return positions

    def trigger_rebalance_alert(self):
        """Flashes the red alert banner"""
        self.alert_active = True
        self.flash_timer.start(500)
        self.lbl_alert.setVisible(True)
        # Turn off after 5 seconds to simulate stabilization completion
        QTimer.singleShot(5000, self.stop_alert)

    def toggle_flash(self):
        self.flash_state = not self.flash_state
        if self.flash_state:
            self.lbl_alert.setStyleSheet(f"background-color: {CRIT_RED}; color: white; border-radius: 4px; font-weight: bold; font-family: 'Consolas'; font-size: 14px; padding: 4px;")
        else:
            self.lbl_alert.setStyleSheet(f"background-color: #550000; color: #888; border-radius: 4px; font-weight: bold; font-family: 'Consolas'; font-size: 14px; padding: 4px;")

    def stop_alert(self):
        self.flash_timer.stop()
        self.lbl_alert.setVisible(False)
        self.alert_active = False

    def update_formation(self):
        """
        Calculates Target X/Y coordinates based on Astrodynamic rules.
        """
        active_nodes = [n for n in self.nodes.values() if n.is_alive]
        num_active = len(active_nodes)
        
        # Dead nodes stay where they are (they drift/float dead in space)
        
        if self.current_mode == "MAPPING SWARM":
            # Generic Grid Map Math
            self.lbl_plot.setText("SWARM GNC TRACKER: [MAPPING SWARM]")
            
            # Use geometric target math
            positions = self.calculate_target_positions(active_nodes)
            
            for i, node in enumerate(active_nodes):
                if i < len(positions):
                    node.target_x = positions[i][0]
                    node.target_y = positions[i][1]
                    
        elif self.current_mode == "FLOWER":
            # Polar Math: Distributed evenly across 360 degrees (2pi radians)
            self.lbl_plot.setText("SWARM GNC TRACKER: [FLOWER MAPPING]")
            if num_active > 0:
                angle_step = (2 * np.pi) / num_active
                radius = 3.0
                
                for i, node in enumerate(active_nodes):
                    # Astrodynamic Phase shifting
                    theta = i * angle_step
                    # Offset rotate by 45 deg or so for aesthetics, not critical
                    theta += np.pi / 4.0 
                    
                    node.target_x = radius * np.cos(theta)
                    node.target_y = radius * np.sin(theta)

    def render_plot(self):
        # 1. Clear old arrows
        for arrow in self.z_vectors:
            self.plot_widget.removeItem(arrow)
        self.z_vectors.clear()

        # 2. Separate node states
        ax, ay = [], []
        dx, dy = [], []
        tx, ty = [], [] # Targets

        for node in self.nodes.values():
            if node.is_alive:
                ax.append(node.x)
                ay.append(node.y)
                tx.append(node.target_x)
                ty.append(node.target_y)
                
                # Render Z-Vector Nadir Arrow (pointing inward to 0,0)
                if self.current_mode == "FLOWER":
                    # Calc angle toward 0,0
                    angle_deg = np.degrees(np.arctan2(-node.y, -node.x))
                elif self.current_mode == "MAPPING SWARM":
                    # Lock vectors at 90° Nadir (facing grid plane directly down visual mapped to up on screen polar view, 90 in polar generally)
                    angle_deg = 90.0
                else:
                    angle_deg = 90.0
                    
                arrow = pg.ArrowItem(
                    pos=(node.x, node.y), 
                    angle=angle_deg,          # ArrowItem rotates CCW, standard polar angle applies
                    headLen=20, 
                    tailLen=30, 
                    tailWidth=2, 
                    pen=pg.mkPen(color=ACCENT_CYAN, width=2), 
                    brush=pg.mkBrush(ACCENT_CYAN)
                )
                self.plot_widget.addItem(arrow)
                self.z_vectors.append(arrow)
            else:
                dx.append(node.x)
                dy.append(node.y)

        # 3. Update Plots
        if tx: self.scatter_ai.setData(tx, ty)
        else: self.scatter_ai.clear()
        
        if ax: self.scatter_alive.setData(ax, ay)
        else: self.scatter_alive.clear()
        
        if dx: self.scatter_dead.setData(dx, dy)
        else: self.scatter_dead.clear()

def main():
    app = QApplication(sys.argv)
    window = GNCFlowerDashboard()
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
