import time
import socket
import json
import random

def send_mock_telemetry():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    
    # Base packet structure matching what swarm_master.py forwards
    base_pkt = {
        "timestamp": time.time(),
        "integrity": 100.0,
        "nodes": {
            1: {"node_id": 1, "temp": 25.0, "humidity": 50.0, "pressure": 1013.25, "distance": 400.0, "accel_x": 0.0, "accel_y": 0.0, "accel_z": 9.8},
            2: {"node_id": 2, "temp": 25.0, "humidity": 50.0, "pressure": 1013.25, "accel_x": 0.0, "accel_y": 0.0, "accel_z": 9.8},
            3: {"node_id": 3, "accel_x": 0.0, "accel_y": 0.0, "accel_z": 9.8},
            4: {"node_id": 4, "accel_x": 0.0, "accel_y": 0.0, "accel_z": 9.8}
        }
    }
    
    def send_cycle(duration, node_mods=None):
        for _ in range(duration * 10):
            # ESP Simulate
            for i in range(1, 5):
                ax, ay, az = 0.0, 0.0, 9.8
                temp, hum, press, dist, flame = 25.0, 50.0, 1013.25, 400.0, 0
                
                if node_mods and i in node_mods:
                    mod = node_mods[i]
                    ax = mod.get("ax", ax)
                    ay = mod.get("ay", ay)
                    az = mod.get("az", az)
                    temp = mod.get("temp", temp)
                    hum = mod.get("humidity", hum)
                    press = mod.get("pressure", press)
                    dist = mod.get("distance", dist)
                    flame = mod.get("flame", flame)
                    
                kin = f"{i}, {ax}, {ay}, {az}, 0, 0, 0, 0, 0, 0, {temp}, -50"
                sock.sendto(kin.encode(), ("127.0.0.1", 4210))
                
                # Also inject via the JSON map (since UI handles both)
                if i in base_pkt["nodes"]:
                    base_pkt["nodes"][i]["accel_x"] = ax
                    base_pkt["nodes"][i]["accel_y"] = ay
                    base_pkt["nodes"][i]["accel_z"] = az
                    base_pkt["nodes"][i]["temp"] = temp
                    base_pkt["nodes"][i]["humidity"] = hum
                    base_pkt["nodes"][i]["pressure"] = press
                    base_pkt["nodes"][i]["distance"] = dist
                    base_pkt["nodes"][i]["flame"] = flame # Need to add this to UI actually, but kinematics parser grabs it

            # Specifically, the Pi UI relies on the 'env' dict for flame check. 
            # So send a manually constructed legacy hw packet for flame testing too if needed.
            if node_mods:
                for n, mod in node_mods.items():
                    if "flame" in mod:
                        pkt = json.dumps({
                            "node_id": n,
                            "hw": {
                                "kinematics": {"ax": mod.get("ax", 0.0), "ay": mod.get("ay", 0.0), "az": mod.get("az", 9.8)},
                                "env": {"flame": mod.get("flame", 0), "temp": mod.get("temp", 25.0), "humidity": mod.get("humidity", 50.0), 'pressure': mod.get('pressure', 1013), 'dist': mod.get('distance', 400)}
                            }
                        })
                        sock.sendto(pkt.encode(), ("127.0.0.1", 4210))

            pkt = json.dumps({"swarm_data": base_pkt["nodes"]}).encode()
            sock.sendto(pkt, ("127.0.0.1", 4210))
            time.sleep(0.1)

    print("--- 1. NORMAL OPERATIONS --- (5s)")
    send_cycle(5, {})
    
    print("--- 2. METEOR IMPACT --- (5s)")
    print("Node 2 experiences > 3G shock + Flame Spike")
    send_cycle(5, {2: {"az": 45.0, "flame": 100}})
    
    print("--- 3. SOLAR FLARE --- (5s)")
    print("Nodes 1 and 4 experience heat > 45C and moderate jitter > 3G")
    send_cycle(5, {1: {"temp": 50.0, "ax": 35.0}, 4: {"temp": 55.0, "ay": 32.0}})
    
    print("--- 4. ICE / WATER DEPOSIT --- (5s)")
    print("Node 1 detects Humidity > 65% (Vision mocked on backend)")
    send_cycle(5, {1: {"humidity": 80.0}, 2: {"humidity": 85.0}})
    
    print("--- 5. DUST STORM PROXIMITY --- (5s)")
    print("Nodes detect massive pressure drop (1.5 hPa)")
    send_cycle(5, {1: {"pressure": 990.0}, 2: {"pressure": 990.0}})

if __name__ == "__main__":
    send_mock_telemetry()
