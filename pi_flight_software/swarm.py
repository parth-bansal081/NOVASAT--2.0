"""
Mars Constellation: Swarm Coordinator (Raspberry Pi)
Level 2: Coordination
Role: Listens for ESP32 UDP CSV packets, aggregates them, and relays JSON to Ground Station every 100ms.
"""

import socket
import json
import time
import threading

# --- CONFIGURATION (Level 2 -> Level 3) ---
LISTEN_IP = "0.0.0.0"       # Listen on all Pi interfaces
LISTEN_PORT = 4210          # Port ESP32 sends to
TARGET_IP = "10.55.155.213" # Ground Station (Laptop) IP
TARGET_PORT = 4210          # Port Ground Station GUI listens on

swarm_data = {}
detected_phenomenon = "NONE" # Mocked for now, can be updated by PiCam
data_lock = threading.Lock()

def send_udp(sock, ip, port, data):
    try:
        packet = json.dumps(data).encode('utf-8')
        sock.sendto(packet, (ip, port))
    except Exception as e:
        pass # Silently drop on fail to maintain 100ms loop speed

def uplink_loop():
    send_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    while True:
        with data_lock:
            if swarm_data:
                payload = {
                    "swarm_data": swarm_data,
                    "detected_phenomenon": detected_phenomenon
                }
                send_udp(send_sock, TARGET_IP, TARGET_PORT, payload)
        time.sleep(0.1)  # 100ms uplink interval

def main():
    print(f"--- MARS CONSTELLATION: SWARM COORDINATOR ---")
    print(f"Listening for ESP32 Node Telemetry on UDP {LISTEN_PORT}...")
    print(f"Relaying Aggregated JSON to {TARGET_IP}:{TARGET_PORT} every 100ms...")
    
    # 1. Start 100ms Uplink Thread
    uplink_thread = threading.Thread(target=uplink_loop, daemon=True)
    uplink_thread.start()
    
    # 2. Setup UDP Receiver for ESP32
    recv_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    recv_sock.bind((LISTEN_IP, LISTEN_PORT))
    
    try:
        while True:
            data, addr = recv_sock.recvfrom(1024)
            line = data.decode('utf-8').strip()
            
            # Format: NODE_ID, ACCEL_X, ACCEL_Y, ACCEL_Z, TEMP, HUMIDITY, DISTANCE
            if line:
                try:
                    parts = line.split(',')
                    if len(parts) >= 7:
                        node_id = int(parts[0])
                        
                        # Pack into node packet
                        with data_lock:
                            swarm_data[node_id] = {
                                'accel_x': float(parts[1]),
                                'accel_y': float(parts[2]),
                                'accel_z': float(parts[3]),
                                'temp': float(parts[4]),
                                'humidity': float(parts[5]),
                                'distance': float(parts[6])
                            }
                            
                except ValueError:
                    pass
                except Exception as e:
                    print(f"[ERROR] Parsing Packet '{line}': {e}")
                    
    except KeyboardInterrupt:
        print("\nSwarm Coordinator Shutting Down.")
        recv_sock.close()

if __name__ == "__main__":
    main()
