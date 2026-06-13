import socket
import json
import time
import hmac
import hashlib
import random

# --- STEALTH IDENTITY CONFIG (Must match Dashboards) ---
SECURE_UUID = "8f2a6c9d-1b4e-4f3b-9a8c-7d5e3f1a2b4c"
MASTER_UUID = "e4d3c2b1-a0b9-4f8e-bd7c-6d5e4f3a2b1c"
SECRET_KEY  = "NOVASAT_STEALTH_2026_SECRET"

TARGET_IP = "127.0.0.1"
TARGET_PORT = 4210

def sign_packet(payload_dict):
    payload_str = json.dumps(payload_dict)
    signature = hmac.new(SECRET_KEY.encode(), payload_str.encode(), hashlib.sha256).hexdigest()
    return f"{SECURE_UUID}|{payload_str}|{signature}"

def main():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    print(f"--- NOVASAT MISSION SIMULATOR V2 ---")
    print(f"Streaming secure telemetry to {TARGET_IP}:{TARGET_PORT}")
    
    nodes = [2, 3, 4, 5] # Workers (Shifted to avoid Master ID 1 collision)
    
    try:
        t = 0
        while True:
            # 1. Send Worker Telemetry
            for nid in nodes:
                # Oscillating physics for the 3D grid
                ax = random.uniform(-0.5, 0.5)
                ay = random.uniform(-0.5, 0.5)
                az = 9.8 + random.uniform(-0.2, 0.2)
                
                payload = {
                    "node_id": nid,
                    "kinematics": {
                        "ax": ax,
                        "ay": ay,
                        "az": az,
                        "roll": random.uniform(-10, 10),
                        "pitch": random.uniform(-10, 10),
                        "yaw": (t * 5) % 360
                    },
                    "env": {
                        "temp": 22.0 + random.uniform(-2, 2),
                        "humidity": 45.0 + random.uniform(-5, 5),
                        "pressure": 1013.25 + random.uniform(-1, 1),
                        "dist": 400.0 - (t % 100)
                    },
                    "timestamp": time.time()
                }
                
                secure_packet = sign_packet(payload)
                sock.sendto(secure_packet.encode('utf-8'), (TARGET_IP, TARGET_PORT))
                
            # 2. Send Master Telemetry (Slot 0)
            master_payload = {
                "id": MASTER_UUID,
                "phenomenon": "NONE",
                "status": "LINK NOMINAL",
                "telemetry": {
                    "temp": 24.5,
                    "roll": 0.0,
                    "pitch": 0.0,
                    "yaw": 180.0
                },
                "kinematics": {"ax": 0.0, "ay": 0.0, "az": 9.8},
                "timestamp": time.time()
            }
            master_packet = sign_packet(master_payload)
            sock.sendto(master_packet.encode('utf-8'), (TARGET_IP, TARGET_PORT))
            
            # 3. Print status
            if t % 5 == 0:
                print(f"[{time.strftime('%H:%M:%S')}] Broadcasted swarm status for {len(nodes)+1} nodes.")
                
            t += 1
            time.sleep(0.5) # 2 Hz
            
    except KeyboardInterrupt:
        print("\nSimulation Terminated.")
        sock.close()

if __name__ == "__main__":
    main()
