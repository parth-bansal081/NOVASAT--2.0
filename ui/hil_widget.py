from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QPushButton, QHBoxLayout, QLabel)
from PyQt6.QtCore import pyqtSignal, QThread, Qt
from PyQt6.QtGui import QVector3D
import pyqtgraph.opengl as gl
import socket
import math

class HILReceiver(QThread):
    """
    Listens on UDP 4210 for incoming hardware orientation data.
    Expected format: "NODE_ID, X, Y, Z"
    """
    data_received = pyqtSignal(int, float, float, float)
    
    def __init__(self, port=4210):
        super().__init__()
        self.port = port
        self.running = True
        self.sock = None
        
    def feed_data(self, node_id, x, y, z):
        """Push-based entry point — called from main.py bridge with parsed accel data."""
        try:
            self.data_received.emit(int(node_id), float(x), float(y), float(z))
        except Exception:
            pass

    def run(self):
        # NOTE: Socket bind removed — SwarmTelemetryReceiver owns port 4210.
        # Accel data is pushed here via feed_data() from the main.py bridge.
        print(f"[HIL] Digital Twin active — data fed via bridge (no UDP bind)")
        while self.running:
            self.msleep(100)
            
    def stop(self):
        self.running = False
        self.wait()

class HILSimulationWidget(QWidget):
    """
    3D Widget that connects to the HILReceiver to spin a GLBoxItem 
    based on raw X, Y, Z accelerometer data and kinematic math.
    """
    def __init__(self):
        super().__init__()
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        
        # UI Header
        header_layout = QHBoxLayout()
        self.lbl_title = QLabel("HIL DIGITAL TWIN (UDP 4210)")
        self.lbl_title.setStyleSheet("color: #00FF41; font-weight: bold; font-family: 'Consolas';")
        
        self.btn_reset = QPushButton("RESET ORIENTATION")
        self.btn_reset.setStyleSheet("background-color: #333; color: white; padding: 5px; border-radius: 3px;")
        self.btn_reset.clicked.connect(self.calibrate)
        
        header_layout.addWidget(self.lbl_title)
        header_layout.addStretch()
        header_layout.addWidget(self.btn_reset)
        self.layout.addLayout(header_layout)
        
        # 3D View
        self.view = gl.GLViewWidget()
        self.view.setBackgroundColor('#0A0E17')
        self.view.setCameraPosition(distance=15, elevation=30, azimuth=45)
        self.layout.addWidget(self.view, stretch=1)
        
        # Model (Simple Satellite Box)
        # Size roughly 4x4x2 units
        self.box = gl.GLBoxItem(size=QVector3D(4, 4, 2), color=(0, 242, 255, 100))
        # Center the box (GLBoxItem coordinates originate at 0,0,0 corner by default)
        self.box.translate(-2, -2, -1)
        self.view.addItem(self.box)
        
        # Grid/Axes
        self.view.addItem(gl.GLGridItem())
        self.view.addItem(gl.GLAxisItem())
        
        # Calibration State
        self.offset_x = 0.0
        self.offset_y = 0.0
        self.offset_z = 0.0
        
        self.latest_raw_x = 0.0
        self.latest_raw_y = 0.0
        self.latest_raw_z = 1.0 # default flat
        
        # Receiver Connection
        self.target_node_id = 1
        self.receiver = HILReceiver()
        self.receiver.data_received.connect(self.update_kinematics)
        self.receiver.start()

    def calibrate(self):
        """
        Zero-Offsets the current resting position so it appears flat.
        Because gravity is a 1g vector pointing straight down when flat,
        we offset Z by (latest_z - 1.0).
        """
        self.offset_x = self.latest_raw_x
        self.offset_y = self.latest_raw_y
        self.offset_z = self.latest_raw_z - 1.0
        print(f"[HIL] Calibrated: offsets({self.offset_x:.2f}, {self.offset_y:.2f}, {self.offset_z:.2f})")
        
        # Force a visual update
        self.update_kinematics(0, self.latest_raw_x, self.latest_raw_y, self.latest_raw_z)

    def update_kinematics(self, node_id, raw_x, raw_y, raw_z):
        """
        Math engine mapping X, Y, Z to Roll / Pitch using atan2.
        """
        if node_id != self.target_node_id:
            return
            
        # Store for calibration
        self.latest_raw_x = raw_x
        self.latest_raw_y = raw_y
        self.latest_raw_z = raw_z
        
        # 1. Apply Zero-Offset
        x = raw_x - self.offset_x
        y = raw_y - self.offset_y
        z = raw_z - self.offset_z
        
        # Prevent devide-by-zero math explosion just in case
        if z == 0 and y == 0:
            z = 0.001
            
        # 2. Kinematics Mathematical Conversion
        # Roll = atan2(Y, Z) * 180 / PI
        roll = math.atan2(y, z) * (180.0 / math.pi)
        
        # Pitch = atan2(-X, sqrt(Y^2 + Z^2)) * 180 / PI
        pitch = math.atan2(-x, math.sqrt(y*y + z*z)) * (180.0 / math.pi)
        
        # 3. Apply to 3D object
        # NOTE: Reset transform and rely on box centering before calling rotate sequence
        self.box.resetTransform()
        self.box.translate(-2, -2, -1) # Restore center translation
        
        # Depending on the visual orientation, pitch/roll axes might be X/Y in pyqtgraph
        # X-axis rotation is pitch typically. Y-axis rotation is roll.
        self.box.rotate(roll, 1, 0, 0)
        self.box.rotate(pitch, 0, 1, 0)
        
    def closeEvent(self, event):
        self.receiver.stop()
        super().closeEvent(event)
