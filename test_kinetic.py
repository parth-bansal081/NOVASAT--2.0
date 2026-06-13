import socket
import json
import time

TARGET_IP = "127.0.0.1"
TARGET_PORT = 8080

def send_anomaly():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    
    # Normal Node 2 Packet
    normal = {
        "node_id": 2,
        "hw": {
            "telemetry": {
                "roll": 10.5,
                "pitch": 22.0,
                "yaw": 5.0
            },
            "accel": {
                "x": 0.0,
                "y": 0.0,
                "z": 1.0 # 1g Normal
            },
            "env": {
                "temp": 24.5,
                "voltage": 4.1
            }
        }
    }
    
    # Send Normal
    print("Sending Normal Orientation (Roll: 10.5, Pitch: 22.0)...")
    sock.sendto(json.dumps(normal).encode('utf-8'), (TARGET_IP, TARGET_PORT))
    time.sleep(2)
    
    # Anomaly Node 2 Packet
    impact = {
        "node_id": 2,
        "hw": {
            "telemetry": {
                "roll": 45.0,
                "pitch": -80.0,
                "yaw": 12.0
            },
            "accel": {
                "x": 0.0,
                "y": 0.0,
                "z": 3.5 # 3.5g Impact
            },
            "env": {
                "temp": 24.5,
                "voltage": 4.1
            }
        }
    }
    
    # Send Impact
    print("Sending KINETIC IMPACT > 2.0g...")
    sock.sendto(json.dumps(impact).encode('utf-8'), (TARGET_IP, TARGET_PORT))
    print("Impact Sent. Check command center UI!")
    
if __name__ == "__main__":
    send_anomaly()
