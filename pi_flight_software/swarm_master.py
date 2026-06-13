#!/usr/bin/env python3
"""
NOVASAT Swarm - Raspberry Pi Master Node
Role: Sub-master to aggregate Swarm Node data and relay to Command Center.
"""

import serial
import time
import json
import socket
import threading
import subprocess
import hmac
import hashlib
try:
    import cv2
    from sensor_fusion_ai import SensorFusionAI
    HAS_VISION = True
except ImportError:
    print("[WARN] OpenCV not found. AI Vision features disabled.")
    HAS_VISION = False

# Cleaned up redundant imports

# --- STEALTH IDENTITY CONFIG ---
SECURE_UUID = "8f2a6c9d-1b4e-4f3b-9a8c-7d5e3f1a2b4c"
SECRET_KEY  = "NOVASAT_STEALTH_2026_SECRET"

# Dedicated UUID for Master (Self-Anonymization)
MASTER_UUID = "e4d3c2b1-a0b9-4f8e-bd7c-6d5e4f3a2b1c"

# Updated System-Wide ID Routing
UUID_ROUTING_TABLE = {
    "e4d3c2b1-a0b9-4f8e-bd7c-6d5e4f3a2b1c": "PI_MASTER_NODE",
    "8f2a6c9d-1b4e-4f3b-9a8c-7d5e3f1a2b4c": "ESP32_MASTER_NODE",
    "7f9b5a2c-8d4e-4f3b-ac8d-7d5e3f1a2b4c": "WORKER_NODE_1",
    "3b8d1b6a-0b3b-4b1a-9c1a-1a2b3c4d5e6f": "WORKER_NODE_2",
    "a9c1e2b3-d4f5-4a6b-8c7d-9e0f1a2b3c4d": "WORKER_NODE_3",
    "d8e7f6a5-b4c3-4d2e-a1f0-9b8a7c6d5e4f": "WORKER_NODE_4"
}


# Configuration
SERIAL_PORT = '/dev/ttyUSB0' 
BAUD_RATE = 115200
LAPTOP_IP = "10.35.250.213" # Laptop Dashboard IP
LAPTOP_PORT = 4210           # Dashboard Port
ESP32_CAM_IP = "192.168.1.101" # TODO: Update with actual ESP32-CAM IP
QUARANTINE_THRESHOLD = 5

# Security Tracking
failed_signatures = {} # {ip: count}
quarantined_ips = set()
quarantined_nodes = [] # UUID Blacklist
unauthorized_packet_rates = {} # {ip: (count, start_time)}

# --- DSP & SIGNAL PROCESSING ---
class MovingAverageFilter:
    def __init__(self, window_size=5):
        self.window_size = window_size
        self.history = {} # {node_id: {field: deque}}
    
    def smooth(self, node_id, field, value):
        from collections import deque
        if node_id not in self.history:
            self.history[node_id] = {}
        if field not in self.history[node_id]:
            self.history[node_id][field] = deque(maxlen=self.window_size)
        
        self.history[node_id][field].append(value)
        return sum(self.history[node_id][field]) / len(self.history[node_id][field])

imu_filter = MovingAverageFilter(window_size=5)

def calculate_rf_quality(rssi):
    """Normalizes RSSI (dBm) to 0-100% Quality metric."""
    if rssi <= -100: return 0
    if rssi >= -50: return 100
    return int(2 * (rssi + 100))

def custom_32bit_hash(payload):
    """Matches the 0x8F2A djb2-variant used in worker firmware."""
    h = 0x8F2A
    for char in payload:
        h = ((h << 5) + h) + ord(char)
        h &= 0xFFFFFFFF
    return f"{h:08x}"

def verify_signature(packet_str, signature):
    try:
        # 1. Try Custom 32-bit Hash (Worker Format)
        if custom_32bit_hash(packet_str) == signature.lower():
            return True

        # 2. Try Standard HMAC-SHA256 (Master Format)
        key_bytes = SECRET_KEY.encode('utf-8')
        data_bytes = packet_str.encode('utf-8')
        expected_sig = hmac.new(key_bytes, data_bytes, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected_sig, signature.lower())
    except Exception:
        return False

def sign_packet(payload_dict, forced_uuid=None):
    # CRITICAL: Use separators=(',', ':') to match Arduino/ESP32 manual JSON formatting (no spaces)
    payload_str = json.dumps(payload_dict, separators=(',', ':'))
    signature = hmac.new(SECRET_KEY.encode('utf-8'), payload_str.encode('utf-8'), hashlib.sha256).hexdigest()
    header_uuid = forced_uuid if forced_uuid else payload_dict.get("id", SECURE_UUID)
    return f"{header_uuid}|{payload_str}|{signature}"

def send_udp(sock, ip, port, data, forced_uuid=None, strip_master_meta=True):
    try:
        # Traffic Normalization: 
        if strip_master_meta:
            data.pop("role", None)
            data.pop("node_type", None)

        # Secure Packetization: Header UUID | JSON | HMAC
        secure_packet = sign_packet(data, forced_uuid)
        sock.sendto(secure_packet.encode('utf-8'), (ip, port))
    except Exception as e:
        print(f"UDP Send Error: {e}")

def main():
    print("--- MARS CONSTELLATION: SWARM MASTER (MJPEG ROUTE) ---")
    
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    
    # AI Vision: Optional initialization
    sensor_ai = None
    if HAS_VISION:
        sensor_ai = SensorFusionAI(node_id=MASTER_UUID)
    
    # State tracking
    shared_data = {
        "latest_env": {},
        "latest_kin": {},
        "vision_status": "LINK ONLINE"
    }

    def security_guard(ip, part_valid, uuid_trusted, incoming_uuid=None):
        """Processes security state and handles quarantine logic."""
        now = time.time()
        
        if not part_valid or not uuid_trusted:
            # Rate Detection: > 10 packets / second
            rate_data = unauthorized_packet_rates.get(ip, [0, now])
            if now - rate_data[1] < 1.0:
                rate_data[0] += 1
            else:
                rate_data = [1, now]
            unauthorized_packet_rates[ip] = rate_data
            
            if rate_data[0] > 5:
                print(f"!!! CRITICAL: SECURITY_BREACH DETECTED from {ip} (>5 pkts/s)")
                alert_payload = {
                    "id": MASTER_UUID,
                    "phenomenon": "PHENO: SECURITY_BREACH",
                    "security_status": "BREACH",
                    "target_uuid": incoming_uuid if incoming_uuid else "UNKNOWN",
                    "timestamp": now
                }
                send_udp(sock, LAPTOP_IP, LAPTOP_PORT, alert_payload, forced_uuid=MASTER_UUID)

            failed_signatures[ip] = failed_signatures.get(ip, 0) + 1
            if failed_signatures[ip] >= QUARANTINE_THRESHOLD:
                if ip not in quarantined_ips:
                    quarantined_ips.add(ip)
                    print(f"!!! SECURITY BREACH: IP {ip} QUARANTINED after {QUARANTINE_THRESHOLD} failures.")
                    
                    # MANDATORY SECURITY ALARM
                    alert_payload = {
                        "id": MASTER_UUID,
                        "event": "SECURITY_ALARM",
                        "phenomenon": "PHENO: SECURITY_BREACH",
                        "status": "CRITICAL_QUARANTINE",
                        "attacker_ip": ip,
                        "target_uuid": incoming_uuid if incoming_uuid else "UNKNOWN", # Capture the node uuid
                        "reason": f"EXCEEDED_{QUARANTINE_THRESHOLD}_SIGNATURE_FAILURES",
                        "timestamp": now
                    }
                    send_udp(sock, LAPTOP_IP, LAPTOP_PORT, alert_payload, forced_uuid=MASTER_UUID)
            return False
        
        # Reset on success
        failed_signatures[ip] = 0
        return True

    def ai_vision_loop():
        # Rerouted: Use local webcam (0) instead of MJPEG stream
        print("[VISION] Initializing Local Webcam Capture...")
        cap = cv2.VideoCapture(0)
        
        # Performance setting for 30 FPS
        cap.set(cv2.CAP_PROP_FPS, 30)
        
        while True:
            start_time = time.time()
            ret, frame = cap.read()
            
            if not ret:
                shared_data["vision_status"] = "LOST LINK"
                print("[VISION] Local Camera Read Error.")
                # Try to reconnect or wait
                cap.release()
                time.sleep(2)
                cap = cv2.VideoCapture(0)
                cap.set(cv2.CAP_PROP_FPS, 30)
                continue
            
            # Global Requirement: Mirror frame for demo purposes
            frame = cv2.flip(frame, 1)
            
            shared_data["vision_status"] = "LINK ONLINE"
            frame = cv2.resize(frame, (640, 480))
            
            # 1. Process AI Fusion
            phenomenon = sensor_ai.process(frame, shared_data["latest_env"], shared_data["latest_kin"])
            
            # 2. Prepare Unified JSON Payload
            payload = {
                "id": MASTER_UUID,
                "phenomenon": phenomenon if phenomenon else "NONE",
                "status": shared_data["vision_status"],
                "telemetry": shared_data["latest_env"],
                "kinematics": shared_data["latest_kin"],
                "timestamp": time.time()
            }
            
            # 3. Broadcast to Port 4210
            send_udp(sock, LAPTOP_IP, LAPTOP_PORT, payload, forced_uuid=MASTER_UUID)
            
            # 4. Optional: Forward visual feed for 'PICAM VISUAL FEED' on port 5000
            _, img_encoded = cv2.imencode('.jpg', frame, [int(cv2.IMWRITE_JPEG_QUALITY), 60])
            sock.sendto(img_encoded.tobytes(), (LAPTOP_IP, 5000))
                
            # 5. Maintain ~30 FPS (approx 33ms per frame total)
            elapsed = time.time() - start_time
            sleep_time = max(0.001, (1.0/30.0) - elapsed)
            time.sleep(sleep_time)

    def node_udp_listener():
        """Listens for inbound telemetry from nodes via UDP."""
        print(f"[SECURITY] Listening for Nodes on port {LAPTOP_PORT}...")
        listener = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        listener.bind(('', LAPTOP_PORT)) # Listen for any sender on port 4210
        
        while True:
            try:
                data, addr = listener.recvfrom(1024)
                ip = addr[0]
                
                if ip in quarantined_ips:
                    continue # Silent drop
                
                line = data.decode('utf-8', errors='ignore').strip()
                if "|" in line:
                    parts = line.split("|")
                    if len(parts) == 3:
                        uuid_header, payload_json, signature = parts
                        
                        # Blacklist Check
                        if uuid_header in quarantined_nodes:
                            continue
                        
                        is_trusted = uuid_header in UUID_ROUTING_TABLE
                        is_valid_sig = verify_signature(payload_json, signature) if is_trusted else False
                        
                        if security_guard(ip, is_valid_sig, is_trusted, uuid_header):
                            try:
                                packet = json.loads(payload_json)
                                
                                # 1. Signal Normalization
                                if 'env' in packet.get('hw', {}):
                                    rssi = packet['hw']['env'].get('rssi', -99)
                                    packet['rf_quality'] = calculate_rf_quality(rssi)
                                
                                # 2. IMU Anti-Jitter (Smoothing)
                                if 'telemetry' in packet.get('hw', {}):
                                    telem = packet['hw']['telemetry']
                                    node_id = packet.get('id', 'UNK')
                                    telem['roll'] = imu_filter.smooth(node_id, 'roll', telem.get('roll', 0))
                                    telem['pitch'] = imu_filter.smooth(node_id, 'pitch', telem.get('pitch', 0))
                                    telem['yaw'] = imu_filter.smooth(node_id, 'yaw', telem.get('yaw', 0))

                                # 3. Relay to Dashboard
                                print(f"[UDP] RELAY: {UUID_ROUTING_TABLE.get(uuid_header, 'UNK')} -> {LAPTOP_IP}")
                                send_udp(sock, LAPTOP_IP, LAPTOP_PORT, packet, forced_uuid=uuid_header)
                            except Exception as e:
                                print(f"Relay Error: {e}")
            except Exception as e:
                print(f"UDP Receiver Error: {e}")

    def command_listener():
        """Listens for PURGE_CONFIRM from Dashboard on port 4211."""
        cmd_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        cmd_sock.bind(('', 4211))
        print("[SECURITY] Command Listener Active on Port 4211")
        
        while True:
            try:
                data, addr = cmd_sock.recvfrom(1024)
                if addr[0] != LAPTOP_IP:
                    continue
                
                cmd_data = json.loads(data.decode())
                if cmd_data.get("CMD") == "PURGE_LOCK": # Match the dashboard's command
                    target_uuid = cmd_data.get("target_uuid")
                    if target_uuid and target_uuid not in quarantined_nodes:
                        quarantined_nodes.append(target_uuid)
                        print(f"[SECURITY] MANUAL PURGE: UUID {target_uuid} BLACKLISTED PERMANENTLY.")
                
                elif cmd_data.get("CMD") == "LOCKDOWN_REMOTE":
                    print("!!! CRITICAL: EMERGENCY LOCKDOWN SIGNAL RECEIVED FROM GROUND STATION !!!")
                    print("[SECURITY] DISABLING ALL REMOTE UPLINK COMMANDING.")
                    # In a real flight system, this would set a global lockdown flag
                    with open("lockdown.state", "w") as f:
                        f.write("LOCKED")
                
                elif cmd_data.get("CMD") == "RESET_QUARANTINE":
                    print("[SECURITY] MANUAL RESET: CLEARING ALL QUARANTINED IPS.")
                    quarantined_ips.clear()
                    quarantined_nodes.clear()
                    failed_signatures.clear()
                    unauthorized_packet_rates.clear()
                    alert_payload = {
                        "id": MASTER_UUID,
                        "event": "SECURITY_RESET",
                        "status": "NOMINAL",
                        "timestamp": time.time()
                    }
                    send_udp(sock, LAPTOP_IP, LAPTOP_PORT, alert_payload, forced_uuid=MASTER_UUID)
            except Exception as e:
                print(f"Command Error: {e}")

    def serial_bridge_loop():
        """Optional: Listens for telemetry via USB/Serial bridge."""
        ser = None
        while True:
            try:
                if ser is None:
                    # Silent attempt to avoid log spam if nothing is plugged in
                    ser = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=0.1)
                    print(f"[BRIDGE] Connected to Hardware Bridge at {SERIAL_PORT}")
                
                if ser.in_waiting > 0:
                    line = ser.readline().decode('utf-8', errors='ignore').strip()
                    if "|" in line:
                        parts = line.split("|")
                        if len(parts) == 3:
                            uuid_header, payload_json, signature = parts
                            is_trusted = uuid_header in UUID_ROUTING_TABLE
                            is_valid_sig = verify_signature(payload_json, signature) if is_trusted else False

                            if security_guard('SERIAL_BUS', is_valid_sig, is_trusted):
                                try:
                                    packet = json.loads(payload_json)
                                    shared_data["latest_env"] = packet['hw'].get('env', {})
                                    shared_data["latest_kin"] = packet['hw'].get('kinematics', {})
                                    
                                    if 'env' in packet.get('hw', {}):
                                        rssi = packet['hw']['env'].get('rssi', -99)
                                        packet['rf_quality'] = calculate_rf_quality(rssi)
                                    
                                    if 'telemetry' in packet.get('hw', {}):
                                        telem = packet['hw']['telemetry']
                                        node_id = packet.get('id', 'UNK')
                                        telem['roll'] = imu_filter.smooth(node_id, 'roll', telem.get('roll', 0))
                                        telem['pitch'] = imu_filter.smooth(node_id, 'pitch', telem.get('pitch', 0))
                                        telem['yaw'] = imu_filter.smooth(node_id, 'yaw', telem.get('yaw', 0))

                                    print(f"[BRIDGE] RELAY: {UUID_ROUTING_TABLE.get(uuid_header, 'UNK')} -> {LAPTOP_IP}")
                                    send_udp(sock, LAPTOP_IP, LAPTOP_PORT, packet, forced_uuid=uuid_header)
                                except Exception: pass
            except Exception:
                if ser: ser.close()
                ser = None
                time.sleep(5) # Long retry to keep logs clean

    # Start all operational threads
    threads = [
        threading.Thread(target=node_udp_listener, daemon=True),
        threading.Thread(target=command_listener, daemon=True),
        threading.Thread(target=serial_bridge_loop, daemon=True)
    ]
    
    if HAS_VISION:
        threads.append(threading.Thread(target=ai_vision_loop, daemon=True))
    
    for t in threads:
        t.start()
        
    print("[SYSTEM] Swarm Master Multi-Link Operational.")
    print(f"[SYSTEM] Monitoring Wireless Nodes on port {LAPTOP_PORT}")
    print(f"[SYSTEM] Relaying to Dashboard at {LAPTOP_IP}:{LAPTOP_PORT}")

    # Keep main thread alive
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n[SYSTEM] Shutting down.")

if __name__ == "__main__":
    main()
