import sys
import OpenGL
# Disable strict error checking to prevent driver-level OpenGL crashes on Windows
OpenGL.ERROR_CHECKING = False
OpenGL.ERROR_LOGGING = False
from PyQt6.QtWidgets import QApplication
from hardware.manager import HardwareManager
from ui.hardware_window import NodeMonitoringWindow
from ui.constellation_command_center import ConstellationCommandCenter
import time

def main():
    print("Initializing Mars Constellation Systems...")
    hw_mgr = HardwareManager()
    
    app = QApplication(sys.argv)
    app.setStyle("Fusion")

    from ui.auth_window import GroundStationAuth
    auth_win = GroundStationAuth()
    
    # Persistent references to prevent GC
    windows = {"hw": None, "cmd": None}

    def start_dashboard():
        print("MFA Verified. Initializing Constellation Dashboards...")
        
        # 1. Hardware Interface
        windows["hw"] = NodeMonitoringWindow()
        windows["hw"].show()
        
        # 2. Constellation Command Center
        windows["cmd"] = ConstellationCommandCenter()
        windows["cmd"].show()
        
        # 3. Unified Data Bridge
        def bridge_swarm(node_id, packet):
            import json
            try:
                raw_json = json.dumps(packet)
                ip = packet.get("ip", "0.0.0.0")
                windows["hw"].thread_udp.feed_packet(raw_json, ip)
            except Exception as e:
                print(f"[BRIDGE] HW feed error: {e}")
            
            try:
                hw = packet.get('hw', packet)
                accel = hw.get('kinematics', hw.get('accel', {}))
                ax = accel.get('ax', 0.0)
                ay = accel.get('ay', 0.0)
                az = accel.get('az', 1.0)
                windows["cmd"].hil_widget.receiver.feed_data(node_id, ax, ay, az)
            except Exception as e:
                print(f"[BRIDGE] HIL feed error: {e}")
            
            hw_mgr.inject_telemetry(packet)

        windows["cmd"].udp_receiver.packet_received.connect(bridge_swarm)
        # Handle Node Reorganization on GHOST state
        windows["hw"].node_state_changed.connect(windows["cmd"].handle_node_ghost)
        
        auth_win.close()
        print("Constellation Online. Handshake Complete.")

    auth_win.authenticated.connect(start_dashboard)
    auth_win.show()
    
    try:
        exit_code = app.exec()
    finally:
        print("Shutting down...")
        hw_mgr.stop()
        sys.exit(exit_code)


if __name__ == "__main__":
    main()
