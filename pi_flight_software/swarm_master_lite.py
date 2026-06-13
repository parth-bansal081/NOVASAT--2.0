"""
NOVASAT Swarm - Raspberry Pi Master Node (WIRELESS LITE MODE)
Role: Listen for UDP telemetry from ESP32 via WiFi (Port 4210) 
bypassing the need for a physical USB cable.
"""

import socket
import json
import time
import hmac
import hashlib

# --- STEALTH IDENTITY CONFIG ---
SECURE_UUID = "8f2a6c9d-1b4e-4f3b-9a8c-7d5e3f1a2b4c"
SECRET_KEY  = "NOVASAT_STEALTH_2026_SECRET"
MASTER_UUID = "e4d3c2b1-a0b9-4f8e-bd7c-6d5e4f3a2b1c"

# Configuration
LISTEN_PORT = 4210
LAPTOP_IP = "10.35.250.213" # Laptop Dashboard IP
LAPTOP_PORT = 4210           # Dashboard Port (usually same)

def sign_packet(payload_dict):
    payload_str = json.dumps(payload_dict)
    signature = hmac.new(SECRET_KEY.encode(), payload_str.encode(), hashlib.sha256).hexdigest()
    return f"{MASTER_UUID}|{payload_str}|{signature}"

def calculate_rf_quality(rssi_dbm):
    """
    Converts RSSI (dBm) to a percentage (0-100%).
    Standard WiFi Mapping: -100dBm (0%) to -40dBm (100%)
    """
    try:
        rssi = float(rssi_dbm)
        if rssi >= -40: return 100
        if rssi <= -100: return 0
        return int((rssi + 100) * (100 / 60))
    except:
        return 0

def send_to_laptop(sock, data):
    try:
        # Calculate RF quality if rssi is present (Dive into hw/env)
        hw = data.get('hw', {})
        env = hw.get('env', data.get('env', {})) # Fallback to legacy
        rssi = env.get('rssi')
        
        if rssi is not None:
            data['rf_quality'] = calculate_rf_quality(rssi)
        
        # Re-sign the packet for the dashboard
        secure_packet = sign_packet(data)
        sock.sendto(secure_packet.encode('utf-8'), (LAPTOP_IP, LAPTOP_PORT))
        print(f"[RELAY] Sent to {LAPTOP_IP} (RSSI: {data.get('rf_quality', 'N/A')}%)")
    except Exception as e:
        print(f"UDP Relay Error: {e}")

def main():
    print("--- NOVASAT WIRELESS LITE: UDP RELAY ONLY ---")
    print(f"Listening for ESP32 on WiFi port {LISTEN_PORT}...")
    
    # Listener socket (ESP32 -> Pi)
    listener = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    listener.bind(('0.0.0.0', LISTEN_PORT))
    
    # Sender socket (Pi -> Laptop)
    sender = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    
    while True:
        try:
            data, addr = listener.recvfrom(2048)
            raw_text = data.decode('utf-8', errors='ignore').strip()
            
            # Expected format: UUID|JSON|HMAC
            if "|" in raw_text:
                parts = raw_text.split("|")
                if len(parts) == 3:
                    uuid_header, payload_json, signature = parts
                    
                    try:
                        packet = json.loads(payload_json)
                        print(f"[WIFI] Recv from {addr[0]} (Node: {uuid_header})")
                        
                        # Add relay metadata & forward to laptop
                        packet['relayed_by'] = MASTER_UUID
                        packet['ip'] = addr[0]
                        send_to_laptop(sender, packet)
                        
                    except Exception as e:
                        print(f"Processing Error: {e}")
            else:
                # Raw JSON fallback
                try:
                    packet = json.loads(raw_text)
                    packet['ip'] = addr[0]
                    send_to_laptop(sender, packet)
                except:
                    pass
                    
        except KeyboardInterrupt:
            break
        except Exception as e:
            print(f"Listener Error: {e}")
            time.sleep(1)

if __name__ == "__main__":
    main()
