import socket
import time
import json
import random

TARGET_IP = "127.0.0.1" # Localhost test
TARGET_PORT = 8080

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

print(f"[MARS SENSOR TESTER] Sending dynamic Swarm packets to {TARGET_IP}:{TARGET_PORT}...")

scenario = "NOMINAL"
ticks = 0
base_pressure = 1013.25

try:
    while True:
        # Trigger Storm Scenario
        if ticks > 10:
            scenario = "STORM"
            base_pressure -= 5.0 # Dropping 5hPa rapidly (massive drop)
            
        # Simulate Node 3 Dying (Integrity Drop)
        active_nodes = [0, 1, 2, 3] if ticks < 20 else [0, 1, 2]
        
        for node_id in active_nodes:
            # Simulate slight variations per node
            base_temp = -20.0 + (node_id * 5) # Mars is cold
            
            p_val = base_pressure + random.uniform(-0.5, 0.5)
            # Dust rises in storm
            dist_val = 400.0 if scenario == "NOMINAL" else random.uniform(2.0, 50.0) 
            # Moisture
            moist_val = 4095 if scenario == "NOMINAL" else random.uniform(2000, 3000)
            
            # Test JSON Format for Swarm (matching swarm_master.py output)
            packet = {
                'node_id': node_id,
                'hw': {
                    'telemetry': {
                        'ax': random.uniform(-0.1, 0.1),
                        'ay': random.uniform(-0.1, 0.1),
                        'az': 3.72 + random.uniform(-0.1, 0.1) # Martian gravity resting
                    },
                    'env': {
                        'temp': base_temp + random.uniform(-0.5, 0.5),
                        'pressure': p_val,
                        'dist': dist_val,
                        'flame': 4000 if scenario == "NOMINAL" else 300, # Dropping triggers safety alert
                        'voltage': 3.8 + random.uniform(-0.2, 0.4),
                        'humid': 45.0 + random.uniform(-5, 5)
                    }
                }
            }
            json_msg = json.dumps(packet)
            sock.sendto(json_msg.encode(), (TARGET_IP, TARGET_PORT))
            print(f"[TX] Node {node_id}: {json_msg}")
            time.sleep(0.5) # Send to next node in half sec
        
        ticks += 1
        
except KeyboardInterrupt:
    print("[TESTER] Stopped.")
