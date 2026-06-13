import socket
import json
import time
import hmac
import hashlib
from PyQt6.QtCore import pyqtSignal, QThread

# --- STEALTH IDENTITY CONFIG ---
SECURE_UUID = "8f2a6c9d-1b4e-4f3b-9a8c-7d5e3f1a2b4c"
SECRET_KEY  = "NOVASAT_STEALTH_2026_SECRET"

# Master UUID from Pi 
MASTER_UUID = "e4d3c2b1-a0b9-4f8e-bd7c-6d5e4f3a2b1c"

class SwarmTelemetryReceiver(QThread):
    """
    Dedicated PyQt thread for receiving and parsing High-Speed UDP telemetry natively
    without blocking the UI. Listens broadly on Port 4210 for ESP and Pi strings.
    """
    packet_received = pyqtSignal(int, dict)

    def __init__(self, port=4210):
        super().__init__()
        self.port = port
        self.running = True
        self.sock = None

    def run(self):
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.sock.bind(("0.0.0.0", self.port))
            self.sock.setblocking(False)
            print(f"[UDP] Astrodynamics Receiver Online: Port {self.port}")
        except Exception as e:
            print(f"[UDP] Failed to bind: {e}")
            return

        while self.running:
            try:
                data, addr = self.sock.recvfrom(2048)
                if data:
                    text = data.decode('utf-8', errors='ignore').strip()
                    
                    # Split Secure Format: UUID|JSON|HMAC
                    if "|" in text:
                        parts = text.split("|")
                        if len(parts) == 3:
                            header_uuid, payload_json, signature = parts
                            
                            # Verify Identity & Integrity
                            expected_sig = hmac.new(SECRET_KEY.encode(), payload_json.encode(), hashlib.sha256).hexdigest()
                            if hmac.compare_digest(expected_sig, signature):
                                try:
                                    parsed = json.loads(payload_json)
                                    # Inject source IP for bridge use
                                    parsed['ip'] = addr[0]
                                    
                                    # Map UUIDs / IDs → UI node slots (1-4 for workers, 0 for master)
                                    raw_id = parsed.get("id", parsed.get("node_id", 0))
                                    
                                    if raw_id == MASTER_UUID:
                                        node_slot = 1   # Pi Master → slot 1
                                    elif raw_id == SECURE_UUID:
                                        node_slot = 1   # Generic worker → slot 1
                                    elif isinstance(raw_id, int) and 0 <= raw_id <= 99:
                                        node_slot = raw_id  # Direct numeric node ID
                                    else:
                                        # Try to derive from string prefix
                                        try:
                                            node_slot = int(str(raw_id).split('-')[0])
                                        except Exception:
                                            node_slot = 1
                                    
                                    parsed['node_id'] = node_slot  # Normalise for downstream
                                    self.packet_received.emit(node_slot, parsed)
                                except Exception as e:
                                    pass # Parse collision
                            else:
                                print("[SECURE] REJECTED: Invalid HMAC Signature")
                        continue
                    
                    # Legacy fallback (Optional - could be disabled for strict stealth)
                    if text.startswith('{'):
                         try:
                            parsed = json.loads(text)
                            # Inject source IP for bridge use
                            parsed['ip'] = addr[0]
                            
                            # Standardized Node ID extraction
                            nid = parsed.get("node_id", parsed.get("id", parsed.get("nid", 0)))
                            if isinstance(nid, str) and nid.isdigit():
                                nid = int(nid)
                            elif not isinstance(nid, int):
                                nid = 0 # Fallback
                                
                            parsed['node_id'] = nid
                            self.packet_received.emit(nid, parsed)
                         except:
                            pass

            except BlockingIOError:
                pass
            except json.JSONDecodeError:
                pass # Corrupt Pi packet
            except Exception as e:
                pass # General parse collision ignored

            self.msleep(10) # 100Hz max to save CPU

    def stop(self):
        self.running = False
        if self.sock:
             self.sock.close()
        self.wait()


class KinematicState:
    """Mathematical object tracking double integration for a single Swarm Node."""
    def __init__(self, node_id):
        self.node_id = node_id
        
        # Grid Mapped Postions
        self.x = 0.0
        self.y = 0.0
        
        # Intermediate Math logic
        self.vx = 0.0
        self.vy = 0.0
        
        # Raw Data Tracking
        self.last_ax = 0.0
        self.last_ay = 0.0
        self.last_update_time = 0.0
        
        # System status
        self.is_alive = False
        
        # Zero Offset (Calibration)
        self.offset_ax = 0.0
        self.offset_ay = 0.0

    def calibrate(self):
        """Zeroes out the current physical lean of the sensor."""
        self.offset_ax = self.last_ax
        self.offset_ay = self.last_ay
        self.x = 0.0
        self.y = 0.0
        self.vx = 0.0
        self.vy = 0.0

    def integrate(self, ax_raw, ay_raw):
        """Double Integration with Low-Pass Filter Alpha tracking"""
        self.is_alive = True
        
        now = time.time()
        if self.last_update_time == 0.0:
            dt = 0.0
        else:
            dt = min(now - self.last_update_time, 0.5) # Cap delta T heavily 
            
        self.last_update_time = now
        
        # 1. Low Pass Filter (Alpha = 0.2 i.e heavy smoothing of jitter)
        alpha = 0.2
        ax_filtered = (alpha * ax_raw) + ((1 - alpha) * self.last_ax)
        ay_filtered = (alpha * ay_raw) + ((1 - alpha) * self.last_ay)
        
        self.last_ax = ax_filtered
        self.last_ay = ay_filtered
        
        # 2. Subtract offset mapping & apply deadzone
        deadzone = 0.1 # Minimum G force to move map to avoid drift
        ax_net = ax_filtered - self.offset_ax
        ay_net = ay_filtered - self.offset_ay
        
        if abs(ax_net) < deadzone: ax_net = 0.0
        if abs(ay_net) < deadzone: ay_net = 0.0
        
        # 3. Simple Integration Kinematics
        # Velocity = Velocity + (Acceleration * time)
        self.vx += ax_net * dt
        self.vy += ay_net * dt
        
        # Artificial dampening (Friction) so it doesn't float infinitely forever
        self.vx *= 0.95
        self.vy *= 0.95
        
        # Pos = Pos + (Velocity * time * Multiplier[Map Scale])
        MAP_SCALE = 5.0 
        self.x += self.vx * dt * MAP_SCALE
        self.y += self.vy * dt * MAP_SCALE
        
        # Cap mapping inside the 10x10 pyqtgraph (-5 to 5 grid logic)
        self.x = max(-5.0, min(5.0, self.x))
        self.y = max(-5.0, min(5.0, self.y))
