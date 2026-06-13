import socket
import json
import time
import hmac
import hashlib

# --- STEALTH IDENTITY CONFIG ---
SECURE_UUID = "8f2a6c9d-1b4e-4f3b-9a8c-7d5e3f1a2b4c"
SECRET_KEY  = "NOVASAT_STEALTH_2026_SECRET"

def sign_packet(payload_dict):
    payload_str = json.dumps(payload_dict)
    signature = hmac.new(SECRET_KEY.encode(), payload_str.encode(), hashlib.sha256).hexdigest()
    return f"{SECURE_UUID}|{payload_str}|{signature}"

def test_sender():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    dest = ("127.0.0.1", 4210)
    
    print(f"[*] Sending Secure Packet to {dest}...")
    
    payload = {
        "id": "e4d3c2b1-a0b9-4f8e-bd7c-6d5e4f3a2b1c", # Master UUID
        "phenomenon": "NONE",
        "status": "NOMINAL",
        "telemetry": {"temp": 22.5, "pressure": 1013.2},
        "timestamp": time.time()
    }
    
    packet = sign_packet(payload)
    sock.sendto(packet.encode(), dest)
    print("[+] Packet Sent.")

    # Test Rejection
    print("[*] Sending Malicious/Unsigned Packet...")
    bad_packet = f"{SECURE_UUID}|{json.dumps(payload)}|INVALID_SIG"
    sock.sendto(bad_packet.encode(), dest)
    print("[+] Bad Packet Sent (Should be rejected in UI logs).")

if __name__ == "__main__":
    test_sender()
