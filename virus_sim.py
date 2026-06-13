import socket
import json
import time
import random

# SECURITY STRESS TEST UTILITY
# Purpose: Validates the Ground Station's ability to detect and quarantine 
# unauthenticated UDP floods. This script simulates an attacker attempting 
# to bypass the HMAC signature requirement.

TARGET_IP = "127.0.0.1" # Change to the Raspberry Pi's IP for remote testing
TARGET_PORT = 4210
PACKET_COUNT = 5000     # High-speed flood
DELAY = 0.001          # 1ms delay between bursts

def simulate_unauthorized_flood():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    print(f"[*] INITIATING SECURITY STRESS TEST on {TARGET_IP}:{TARGET_PORT}")
    print("[!] WARNING: This script sends packets WITHOUT HMAC signatures to test quarantine logic.")
    
    try:
        for i in range(PACKET_COUNT):
            # Mock telemetry data without the required security 'signature' field
            payload = {
                "node_id": "STORM-ATTACKER",
                "status": "MALICIOUS_OVERRIDE",
                "telemetry": {
                    "temp": random.uniform(80.0, 150.0),
                    "pressure": 0.0,
                    "dist": 10.0
                },
                "timestamp": time.time(),
                "note": "SECURITY_STRESS_TEST_PACKET"
            }
            
            message = json.dumps(payload).encode('utf-8')
            sock.sendto(message, (TARGET_IP, TARGET_PORT))
            
            if i % 500 == 0:
                print(f"[+] Sent {i} packets... Current status: QUEUED")
            
            time.sleep(DELAY)
            
    except Exception as e:
        print(f"[!] Stress test interrupted: {e}")
    finally:
        sock.close()
        print("\n[*] STRESS TEST COMPLETE.")
        print("[*] Dashboard behavior check:")
        print("    1. Packet should be rejected by HMAC validator.")
        print("    2. IP should be flagged for quarantine if rate limit is exceeded.")
        print("    3. No malicious data should appear in 'Node Status' or 'Threat Analysis'.")

if __name__ == "__main__":
    simulate_unauthorized_flood()
