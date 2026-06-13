import os
import sys
import time
import socket
import subprocess

# Configuration
MAIN_SCRIPT = "swarm_master.py"
PROJECT_DIR = os.path.abspath(os.path.dirname(__file__))
SWARM_PORT = 8080
BROADCAST_IP = "255.255.255.255" # Local network broadcast for nodes

class FlightWatchdog:
    """
    FDIR (Fault Detection, Isolation, and Recovery) Supervisor.
    Monitors the main flight software. If it hangs or crashes, 
    restarts it and broadcasts a recovery ping to the Swarm.
    """
    def __init__(self):
        self.process = None
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        
    def start_flight_software(self):
        print("[WATCHDOG] Launching Main Flight Software (main.py)...")
        script_path = os.path.join(PROJECT_DIR, MAIN_SCRIPT)
        
        # Launch independently
        self.process = subprocess.Popen(
            [sys.executable, script_path],
            cwd=PROJECT_DIR
        )
        print(f"[WATCHDOG] Process started with PID: {self.process.pid}")

    def broadcast_recovery(self):
        """Alerts the ESP Worker nodes that the Master has rebooted."""
        print("[WATCHDOG] Broadcasting REBOOT_RECOVERY to Swarm...")
        msg = b"CMD:REBOOT_RECOVERY"
        try:
            self.sock.sendto(msg, (BROADCAST_IP, SWARM_PORT))
        except Exception as e:
            print(f"[WATCHDOG] Failed to broadcast: {e}")

    def monitor_loop(self):
        self.start_flight_software()
        
        while True:
            time.sleep(5.0) # Check every 5 seconds
            
            # Check if process crashed or terminated
            if self.process.poll() is not None:
                print(f"!!! [FDIR FATAL] Flight Software crashed with code {self.process.returncode} !!!")
                
                # Recovery Protocol
                print("[FDIR RECOVERY] Initiating Master-Node Handover Sequence...")
                self.broadcast_recovery()
                time.sleep(1.0) # Give sockets a moment
                
                self.start_flight_software()
                continue

if __name__ == "__main__":
    print("========================================")
    print("  MARS CONSTELLATION FDIR WATCHDOG      ")
    print("========================================")
    wd = FlightWatchdog()
    try:
        wd.monitor_loop()
    except KeyboardInterrupt:
        print("\n[WATCHDOG] Shutting down supervisor.")
        if wd.process and wd.process.poll() is None:
            wd.process.terminate()
