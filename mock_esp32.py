import socket
import time
import json
import hmac
import hashlib

# --- CONFIG ---
TARGET_IP = "127.0.0.1"
TARGET_PORT = 4210
SECRET_KEY = "NOVASAT_STEALTH_2026_SECRET"

# Swarm Routing Table
SWARM = [
    {"uuid": "8f2a6c9d-1b4e-4f3b-9a8c-7d5e3f1a2b4c", "id": 1, "name": "MASTER ESP32"},
    {"uuid": "7f9b5a2c-8d4e-4f3b-ac8d-7d5e3f1a2b4c", "id": 2, "name": "WORKER 1"},
    {"uuid": "3b8d1b6a-0b3b-4b1a-9c1a-1a2b3c4d5e6f", "id": 3, "name": "WORKER 2"},
    {"uuid": "a9c1e2b3-d4f5-4a6b-8c7d-9e0f1a2b3c4d", "id": 4, "name": "WORKER 3"}
]

def create_secure_packet(node_config, cycle_count):
    node_id = node_config["id"]
    uuid = node_config["uuid"]
    
    # Simulate dynamic movement
    yaw = (45.0 + cycle_count) % 360
    pitch = 5.0 * (cycle_count % 10 - 5) / 5.0
    roll = 2.0 * (cycle_count % 8 - 4) / 4.0
    
    payload = {
        "node_id": node_id,
        "hw": {
            "telemetry": {
                "roll": roll,
                "pitch": pitch,
                "yaw": yaw
            },
            "kinematics": {
                "ax": 0.0, "ay": 0.0, "az": 9.81
            },
            "gyro": {
                "x": 0.0, "y": 0.0, "z": 0.0
            },
            "env": {
                "temp": 24.5 + (node_id * 0.5),
                "press": 1013.2,
                "hum": 40 + node_id,
                "dist": 150.0 - (cycle_count % 100),
                "prox": 1 if (cycle_count % 20 > 5) else 0,
                "flame": 1,
                "mpu_temp": 26.0,
                "rssi": -40 - node_id
            },
            "pow": {
                "v_bus": 4.15 - (node_id * 0.01),
                "bat": 90 + node_id
            }
        },
        "status": "ACTIVE",
        "phenomenon": "NONE",
        "ts": time.time()
    }
    
    payload_json = json.dumps(payload, separators=(',', ':'))
    signature = hmac.new(SECRET_KEY.encode(), payload_json.encode(), hashlib.sha256).hexdigest()
    
    return f"{uuid}|{payload_json}|{signature}"

def main():
    print(f"--- NOVASAT SWARM MOCK TELEMETRY ---")
    print(f"Target: {TARGET_IP}:{TARGET_PORT}")
    
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    cycle = 0
    
    try:
        while True:
            for node in SWARM:
                packet = create_secure_packet(node, cycle)
                sock.sendto(packet.encode('utf-8'), (TARGET_IP, TARGET_PORT))
                
            if cycle % 10 == 0:
                print(f"[{time.strftime('%H:%M:%S')}] PUSHED SWARM UPDATE (Cycle {cycle})")
            
            cycle += 1
            time.sleep(0.5) 
            
    except KeyboardInterrupt:
        print("\nSimulation stopped.")
        sock.close()

if __name__ == "__main__":
    main()
