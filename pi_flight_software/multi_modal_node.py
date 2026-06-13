"""
NOVASAT 2.0 - Multi-Modal Pi Node
Integrates OpenCV PiCam detection and Hardware Telemetry to confirm Phenomena.
"""
import cv2
import numpy as np
import socket
import json
import time
import threading

# --- CONFIGURATION ---
LAPTOP_IP = "10.55.155.213" 
TARGET_PORT = 4211        # Sending logical events to dashboard  
LISTEN_PORT = 4210        # Listening for ESP Nodes

# Global Hardware State per Node
hw_state = {}

def udp_listener_thread():
    """Listens for rapid Fire telemetry from ESPs"""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("0.0.0.0", LISTEN_PORT))
    
    while True:
        try:
            data, addr = sock.recvfrom(1024)
            text = data.decode('utf-8').strip()
            parts = [p.strip() for p in text.split(',')]
            
            # Format: NODE_ID, Pressure, Humidity, Temp, Jitter, G-Force, Distance, Flame
            if len(parts) >= 8:
                node_id = int(parts[0])
                hw_state[node_id] = {
                    "pressure": float(parts[1]),
                    "humidity": float(parts[2]),
                    "temp": float(parts[3]),
                    "jitter": float(parts[4]),
                    "gforce": float(parts[5]),
                    "distance": float(parts[6]),
                    "flame": int(parts[7])
                }
        except Exception as e:
            pass

def classify_visual(frame):
    """Refined Anomaly Detection for Craters, Ice, and Dust."""
    # 1. DUST STORM: Red channel dominance + Contrast
    b, g, r = cv2.split(frame)
    r_mean, g_mean, b_mean = np.mean(r), np.mean(g), np.mean(b)
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    contrast = np.std(gray)
    
    if r_mean > 1.4 * g_mean and r_mean > 1.4 * b_mean and contrast < 60:
        return "HAZE" # Keep internal label for further fusion, or standardized here
        
    # 2. ICE/WATER: High brightness/low saturation
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    mask_ice = cv2.bitwise_and(cv2.inRange(hsv[:,:,2], 200, 255), cv2.inRange(hsv[:,:,1], 0, 60))
    if np.sum(mask_ice > 0) > 800:
        return "ICE"
        
    # 3. CRATERS: HoughCircles
    blurred = cv2.medianBlur(gray, 7)
    circles = cv2.HoughCircles(blurred, cv2.HOUGH_GRADIENT, 1.2, 100, param1=50, param2=35, minRadius=20, maxRadius=300)
    if circles is not None:
        return "CIRCULAR"
        
    return "NOMINAL"

def confirm_phenomenon(visual, hw):
    """
    If (PiCam == Haze) AND (BME280 == Pressure Drop), trigger 'GLOBAL_DUST_STORM'.
    If (PiCam == Circular) AND (HC-SR04 == Sharp depth change), trigger 'LANDING_ZONE'.
    If (MPU6050 == >3g vibration) AND (Flame == High Analog), trigger 'METEOR_IMPACT'.
    If (BME280 == Temp Spike) AND (MPU6050 == High Jitter), trigger 'SOLAR_FLARE'.
    """
    press_drop = hw.get("pressure", 1000) < 600  # Martian baseline approx
    sharp_depth = hw.get("distance", -1) > 0 and hw.get("distance", -1) < 20 # Near sudden drop
    high_g = hw.get("gforce", 0) > 3.0
    high_flame = hw.get("flame", 4095) < 1000 # Closer to 0 is brighter on analog flame typically
    temp_spike = hw.get("temp", 0) > 40.0
    high_jitter = hw.get("jitter", 0) > 2.0

    if visual == "HAZE" and press_drop:
        return "ANOMALY: DUST STORM INBOUND"
    if visual == "CIRCULAR" and sharp_depth:
        return "ANOMALY: GEOLOGICAL FORMATION (CRATER)"
    if visual == "ICE":
        return "ANOMALY: WATER ICE DETECTED"
    if high_g and high_flame:
        return "METEOR_IMPACT"
    if temp_spike and high_jitter:
        return "SOLAR_FLARE"
        
    return "NOMINAL"

def cv_logic_loop():
    print("--- MULTI-MODAL PIPELINE ONLINE ---")
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("[ERROR] Camera failed.")
        return
        
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    
    last_tx = 0
    current_phenomenon = "NORMAL"

    while True:
        start_time = time.time()
        ret, frame = cap.read()
        if not ret: continue
        
        # Mirror frame
        frame = cv2.flip(frame, 1)
        
        # Determine Visual
        visual_state = classify_visual(frame)

        # Grab Master Node (1) for full sensor payload
        master_hw = hw_state.get(1, {})
        
        # Confirm Phenomenon
        detected = confirm_phenomenon(visual_state, master_hw)
        
        # State Debouncing
        if detected != "NOMINAL":
            current_phenomenon = detected
        else:
            # We decay back to normal optionally, or stay in event.
            pass 

        # Transmit 1Hz Rate
        if time.time() - last_tx >= 1.0:
            payload = {
                "Confirmed_Phenomenon": current_phenomenon
            }
            try:
                sock.sendto(json.dumps(payload).encode('utf-8'), (LAPTOP_IP, TARGET_PORT))
                print(f"[{time.strftime('%H:%M:%S')}] Broadcast: {current_phenomenon} (Vis: {visual_state})")
            except Exception as e:
                pass
            
            # Reset event flag to allow for new discoveries
            current_phenomenon = "NORMAL"
            last_tx = time.time()
            
        # 30 FPS Cap logic
        elapsed = time.time() - start_time
        time.sleep(max(0.001, (1.0/30.0) - elapsed))
            
if __name__ == "__main__":
    t = threading.Thread(target=udp_listener_thread)
    t.daemon = True
    t.start()
    
    cv_logic_loop()
