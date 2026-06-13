import socket
import json
import time

LAPTOP_IP = "127.0.0.1"
LAPTOP_PORT = 4210

def send_packet(packet):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    # Wrap in legacy format for simplicity in test
    raw = json.dumps(packet)
    sock.sendto(raw.encode(), (LAPTOP_IP, LAPTOP_PORT))
    sock.close()

if __name__ == "__main__":
    print("Testing Security Alert (Unauthorized Probing)...")
    alert_packet = {
        "node_id": 1,
        "phenomenon": "PHENO: UNAUTHORIZED_PROBING_ATTEMPT",
        "hw": {
            "telemetry": {"roll": 0, "pitch": 0, "yaw": 0},
            "env": {"temp": 25, "pressure": 1013, "humid": 40}
        }
    }
    send_packet(alert_packet)
    print("Alert packet sent.")
    
    time.sleep(2)
    
    print("Testing Normal Data Flow...")
    normal_packet = {
        "node_id": 1,
        "hw": {
            "telemetry": {"roll": 10, "pitch": -5, "yaw": 180},
            "env": {"temp": 26, "pressure": 1012, "humid": 41}
        }
    }
    send_packet(normal_packet)
    print("Normal packet sent.")
