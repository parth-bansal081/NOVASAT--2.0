import socket
import json
import time
import hmac
import hashlib

# Configuration - Matches constellation_command_center.py and swarm_master.py
SECRET_KEY = "NOVASAT_STEALTH_2026_SECRET"
SECURE_UUID = "8f2a6c9d-1b4e-4f3b-9a8c-7d5e3f1a2b4c"
MASTER_UUID = "e4d3c2b1-a0b9-4f8e-bd7c-6d5e4f3a2b1c"
LOCAL_IP = "127.0.0.1"
DASHBOARD_PORT = 4210

def sign_packet(payload_dict):
    payload_str = json.dumps(payload_dict)
    signature = hmac.new(SECRET_KEY.encode(), payload_str.encode(), hashlib.sha256).hexdigest()
    return f"{SECURE_UUID}|{payload_str}|{signature}"

def send_security_alarm(attacker_ip="192.168.1.50", target_uuid="7f9b5a2c-8d4e-4f3b-ac8d-7d5e3f1a2b4c"):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    
    alert_payload = {
        "id": MASTER_UUID,
        "event": "SECURITY_ALARM",
        "phenomenon": "PHENO: SECURITY_BREACH",
        "status": "CRITICAL_QUARANTINE",
        "attacker_ip": attacker_ip,
        "target_uuid": target_uuid,
        "timestamp": time.time()
    }
    
    packet = sign_packet(alert_payload)
    print(f"Sending SECURITY_ALARM: {alert_payload}")
    sock.sendto(packet.encode(), (LOCAL_IP, DASHBOARD_PORT))
    sock.close()

if __name__ == "__main__":
    print("Security Alert Layer Test Probe")
    send_security_alarm()
    print("Packet sent to port 4210.")
