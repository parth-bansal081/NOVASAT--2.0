#!/usr/bin/env python3
"""
NOVASAT 2.0 - ULTIMATE INTEGRATION & SENSOR AUDIT (ROLE AWARE)
Purpose: Granular verification of every sensor, role (Master/Worker), and communication path.
"""

import socket
import time
import json
import threading
import random
import hmac
import hashlib
import sys
from collections import defaultdict

# --- CONFIGURATION (Sync with swarm_master.py) ---
SECURE_UUID = "8f2a6c9d-1b4e-4f3b-9a8c-7d5e3f1a2b4c" # Worker UUID
MASTER_UUID = "e4d3c2b1-a0b9-4f8e-bd7c-6d5e4f3a2b1c" # Master UUID
SECRET_KEY  = "NOVASAT_STEALTH_2026_SECRET"

LISTEN_PORT = 4210          
LAPTOP_IP = "10.35.250.213" 
LAPTOP_PORT = 4210

# System-Wide ID Routing
UUID_ROUTING_TABLE = {
    "e4d3c2b1-a0b9-4f8e-bd7c-6d5e4f3a2b1c": "PI_MASTER_NODE",
    "8f2a6c9d-1b4e-4f3b-9a8c-7d5e3f1a2b4c": "ESP32_MASTER_NODE",
    "7f9b5a2c-8d4e-4f3b-ac8d-7d5e3f1a2b4c": "WORKER_NODE_1",
    "3b8d1b6a-0b3b-4b1a-9c1a-1a2b3c4d5e6f": "WORKER_NODE_2",
    "a9c1e2b3-d4f5-4a6b-8c7d-9e0f1a2b3c4d": "WORKER_NODE_3",
    "d8e7f6a5-b4c3-4d2e-a1f0-9b8a7c6d5e4f": "WORKER_NODE_4"
}

# Tracking
test_duration = 30 # Seconds
nodes_found = {} # node_key (IP) -> { "id": "", "role": "", "packets": 0, "sensors": {} }
testing_active = True

def custom_32bit_hash(payload):
    """Matches the 0x8F2A djb2-variant used in worker firmware."""
    h = 0x8F2A
    for char in payload:
        # Emulate uint32_t overflow
        h = ((h << 5) + h) + ord(char)
        h &= 0xFFFFFFFF
    return f"{h:08x}"

def verify_signature(packet_str, signature):
    """
    Verifies signature using primary key. 
    Supports both standard HMAC-SHA256 (Master) and Custom 32-bit Hash (Workers).
    """
    try:
        # 1. Try Custom 32-bit Hash (Worker Format)
        if custom_32bit_hash(packet_str) == signature.lower():
            return True

        # 2. Try Standard HMAC-SHA256 (Master Format)
        key_bytes = SECRET_KEY.encode('utf-8')
        data_bytes = packet_str.strip().encode('utf-8')
        expected_sig = hmac.new(key_bytes, data_bytes, hashlib.sha256).hexdigest()
        if hmac.compare_digest(expected_sig, signature.lower()):
            return True
            
        return False
    except Exception:
        return False

def audit_sensors(node_key, packet, uuid_header):
    if node_key not in nodes_found:
        nodes_found[node_key] = {
            "role": "UNKNOWN",
            "packets": 0,
            "id": packet.get("id", packet.get("node_id", "UNK")),
            "sensors": defaultdict(lambda: {"healthy": False, "last_val": None})
        }
    
    info = nodes_found[node_key]
    info["packets"] += 1
    
    # Identify Role
    if uuid_header in UUID_ROUTING_TABLE:
        info["role"] = UUID_ROUTING_TABLE[uuid_header]
    else:
        info["role"] = f"UNKNOWN ({uuid_header[:8]})"

    hw = packet.get("hw", {})
    telem = hw.get("telemetry", {})
    env = hw.get("env", {})
    kin = hw.get("accel", {}) 
    
    # Data Source Mapping
    pow_data = hw.get("pow", {})
    
    # Check List
    checks = {
        "IMU_ACCEL": kin.get("x") is not None or telem.get("ax") is not None,
        "IMU_ROT": telem.get("roll") is not None or hw.get("kinematics", {}).get("pitch") is not None,
        "ENV_TEMP": (env.get("temp") is not None and env.get("temp", -273) > -50) or telem.get("temp") is not None,
        "ENV_PRESS": env.get("pressure", 0) > 0 or env.get("press", 0) > 0,
        "ENV_HUMID": env.get("humidity", 0) > 0,
        "ENV_LIGHT": env.get("lux", 0) > 0 or env.get("light", 0) > 0,
        "ENV_BATT": env.get("voltage", 0) > 0 or env.get("batt", 0) > 0 or pow_data.get("v_bus", 0) > 0 or pow_data.get("v_bat", 0) > 0,
        "SONAR_DIST": env.get("dist") is not None and env.get("dist", 0) >= 0,
        "FLAME_DET": env.get("flame", 0) > 0 or env.get("flame_dig", 0) > 0 or "obstacle" in env
    }
    
    for sensor, exists in checks.items():
        if exists:
            info["sensors"][sensor]["healthy"] = True
            val = "DETECTED"
            if "ACCEL" in sensor: 
                ax = kin.get("x", telem.get("ax", 0))
                val = f"{ax:.2f}g"
            elif "TEMP" in sensor: val = f"{env.get('temp'):.1f}C"
            elif "DIST" in sensor: val = f"{env.get('dist')}cm"
            elif "PRESS" in sensor: val = f"{env.get('pressure', env.get('press')):.0f}Pa"
            elif "HUMID" in sensor: val = f"{env.get('humidity'):.1f}%"
            elif "BATT" in sensor: 
                v = env.get('voltage', env.get('batt', pow_data.get('v_bus', pow_data.get('v_bat', 0))))
                val = f"{v:.2f}V"
            elif "LIGHT" in sensor: val = f"{env.get('lux', env.get('light'))}lx"
            info["sensors"][sensor]["last_val"] = val

def listener_thread():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.bind(("0.0.0.0", LISTEN_PORT))
    except:
        print("\n❌ PORT 4210 BUSY. Run: sudo systemctl stop novasat_master.service")
        return

    sock.settimeout(1.0)
    print(f"[*] LISTENING ON PORT {LISTEN_PORT} FOR {test_duration}s...")
    
    while testing_active:
        try:
            data, addr = sock.recvfrom(4096)
            
            # Use ignore to handle potential binary debris in buffers
            raw_str = data.decode('utf-8', errors='ignore').strip()
            if '|' in raw_str:
                parts = raw_str.split('|')
                if len(parts) == 3:
                    u_header, payload, sig = parts
                    # Sig and header should never have spaces
                    u_header = u_header.strip()
                    sig = sig.strip()
                    
                    # DIAGNOSTIC EMERGENCY: If you just want to see data regardless of signatures, 
                    # change 'verify_signature' to 'True' below.
                    # ONLY use for hardware auditing, never in flight.
                    sig_valid = verify_signature(payload, sig)
                    
                    if sig_valid:
                        try:
                            pk = json.loads(payload)
                            audit_sensors(addr[0], pk, u_header)
                        except Exception as e:
                            pass
                    else:
                        # Optional: Allow unauthenticated data for audit if specifically requested
                        # This helps identify which physical node is failing its key check
                        if "DEBUG_MODE_UNSECURE" in sys.argv:
                            try:
                                pk = json.loads(payload)
                                audit_sensors(addr[0], pk, u_header)
                            except: pass
            else:
                # Handle direct JSON or legacy if needed
                pass
        except socket.timeout: continue

def main():
    global testing_active
    print("\n" + "="*80)
    print(" NOVASAT 2.0: END-TO-END SYSTEM ROLE AUDIT ")
    print("="*80)
    
    lt = threading.Thread(target=listener_thread, daemon=True)
    lt.start()
    
    start_t = time.time()
    try:
        while time.time() - start_t < test_duration:
            found_ips = list(nodes_found.keys())
            sys.stdout.write(f"\r[SCANNING] Time: {int(time.time()-start_t)}/{test_duration}s | Active IPs: {found_ips}")
            sys.stdout.flush()
            time.sleep(0.5)
    except KeyboardInterrupt: pass
    
    testing_active = False
    print("\n\n" + "#"*80)
    print(" FINAL SYSTEM AUDIT REPORT ")
    print("#"*80)
    
    if not nodes_found:
        print("\n❌ NO AUTHENTICATED NODES DETECTED.")
        print(" -> Check WiFi, targetIP, and ensure SECRET_KEY matches.")
        return

    print("\n" + "="*80)
    print(f"{'NODE_ROLE':20s} | {'IP_ADDR':15s} | {'PKTS':4s} | {'TEMP':6s} | {'BATT':6s} | {'STATUS'}")
    print("-"*80)
    
    for ip, info in nodes_found.items():
        temp = info["sensors"]["ENV_TEMP"]["last_val"] or "N/A"
        batt = info["sensors"]["ENV_BATT"]["last_val"] or "N/A"
        
        # Define Mandatory Sensors based on Role
        role = info["role"]
        if "MASTER" in role:
            # ESP32 Master / Pi Master
            mandatory = ["IMU_ACCEL", "IMU_ROT", "ENV_TEMP", "ENV_BATT"]
            if "ESP32" in role: 
                mandatory += ["ENV_PRESS", "ENV_HUMID", "SONAR_DIST"]
        else:
            # Workers (Minimal payload)
            mandatory = ["IMU_ACCEL", "IMU_ROT", "ENV_TEMP", "ENV_BATT"]
            
        # Determine overall status
        failed = [s for s in mandatory if not info["sensors"][s]["healthy"]]
        status = "✅ PASS" if not failed else f"❌ FAIL ({len(failed)})"
        
        print(f"{info['role']:20s} | {ip:15s} | {info['packets']:4d} | {temp:6s} | {batt:6s} | {status}")
        if failed:
            print(f"      -> Missing Sensors: {', '.join(failed)}")
            
    print("\n" + "="*80)
    print(" DASHBOARD RELAY TEST ")
    print("="*80)
    
    if nodes_found:
        print(f"Attempting relay to Dashboard ({LAPTOP_IP})...")
        try:
            tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            test_pk = {"id": "AUDIT_REPORTER", "status": "AUDIT_COMPLETE", "timestamp": time.time()}
            payload = json.dumps(test_pk)
            sig = hmac.new(SECRET_KEY.encode(), payload.encode(), hashlib.sha256).hexdigest()
            tx.sendto(f"{MASTER_UUID}|{payload}|{sig}".encode(), (LAPTOP_IP, LAPTOP_PORT))
            print(" ✅ RELAY DISPATCHED. Check Dashboard for the 'Node 99' or 'Master' icon.")
        except Exception as e:
            print(f" ❌ RELAY FAILED: {e}")

if __name__ == "__main__":
    main()
