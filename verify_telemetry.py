import socket
import json
import time
import pprint

# --- CONFIG ---
LISTEN_IP = "0.0.0.0"
LISTEN_PORT = 4210

def verify_telemetry():
    print(f"--- NOVASAT TELEMETRY AUDIT TOOL ---")
    print(f"Listening for packets on {LISTEN_IP}:{LISTEN_PORT}...")
    
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((LISTEN_IP, LISTEN_PORT))
    
    try:
        while True:
            data, addr = sock.recvfrom(4096)
            raw_msg = data.decode('utf-8', errors='ignore')
            
            print(f"\n[{time.strftime('%H:%M:%S')}] Received packet from {addr[0]}")
            
            # 1. Handle Secure Protocol (UUID|JSON|HMAC)
            if "|" in raw_msg:
                parts = raw_msg.split("|")
                if len(parts) == 3:
                    uuid, payload, sig = parts
                    print(f" [SECURE] UUID: {uuid}")
                    try:
                        parsed = json.loads(payload)
                    except:
                        print(" [ERROR] Failed to parse JSON from secure payload")
                        continue
                else:
                    print(" [ERROR] Invalid secure packet format")
                    continue
            else:
                # 2. Handle standard JSON
                try:
                    parsed = json.loads(raw_msg)
                except:
                    print(f" [ERROR] Non-JSON data received: {raw_msg[:50]}...")
                    continue
            
            # --- DATA AUDIT ---
            hw = parsed.get('hw', {})
            telem = hw.get('telemetry', {})
            env = hw.get('env', {})
            
            required_fields = {
                "Orientation": ["roll", "pitch", "yaw"],
                "Environment": ["temp", "press", "hum"],
                "Critical Sensors": ["dist", "prox", "flame"]
            }
            
            print(" [SUMMARY]")
            for group, fields in required_fields.items():
                status = "✅" 
                missing = []
                for f in fields:
                    # Check in telem then env
                    if f not in telem and f not in env:
                        status = "❌"
                        missing.append(f)
                
                print(f"   {status} {group}: {', '.join(fields)} " + (f"(Missing: {missing})" if missing else ""))

            # Pretty print full object for deep audit
            # pprint.pprint(parsed)
            
            # Quick values display
            print(f" [DATA] R:{telem.get('roll')} P:{telem.get('pitch')} Y:{telem.get('yaw')} | DIST:{env.get('dist')} PROX:{env.get('prox')} FLAME:{env.get('flame')}")

    except KeyboardInterrupt:
        print("\nAudit tool stopped.")
        sock.close()

if __name__ == "__main__":
    verify_telemetry()
