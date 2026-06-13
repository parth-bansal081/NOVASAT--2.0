"""
NOVASAT 2.0 - Raspberry Pi Computer Vision Node
Integrates OpenCV PiCam detection and acts as the HIL event layer.
"""
import cv2
import numpy as np
import socket
import json
import time
import threading

# --- CONFIGURATION ---
LAPTOP_IP = "10.55.155.213" 
TARGET_PORT = 4210          
NODE_ID = "PiCam-01"

# Camera Settings
CAP_WIDTH = 640
CAP_HEIGHT = 480

def classify_surface(frame):
    """
    Standardized Martian Phenomenon Detection.
    """
    # 1. DUST STORM: Red channel dominance + Contrast
    b, g, r = cv2.split(frame)
    r_mean, g_mean, b_mean = np.mean(r), np.mean(g), np.mean(b)
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    contrast = np.std(gray)
    
    if r_mean > 1.4 * g_mean and r_mean > 1.4 * b_mean and contrast < 60:
        return "ANOMALY: DUST STORM INBOUND"
        
    # 2. ICE/WATER: High brightness/low saturation
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    mask_ice = cv2.bitwise_and(cv2.inRange(hsv[:,:,2], 200, 255), cv2.inRange(hsv[:,:,1], 0, 60))
    if np.sum(mask_ice > 0) > 800:
        return "ANOMALY: WATER ICE DETECTED"
        
    # 3. CRATERS: HoughCircles
    blurred = cv2.medianBlur(gray, 7)
    circles = cv2.HoughCircles(blurred, cv2.HOUGH_GRADIENT, 1.2, 100, param1=50, param2=35, minRadius=20, maxRadius=300)
    if circles is not None:
        return "ANOMALY: GEOLOGICAL FORMATION (CRATER)"
        
    return "NOMINAL_SURFACE"

def cv_thread_logic():
    print("--- MARS PICAM DETECTOR ONLINE ---")
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("[ERROR] Cannot open camera. Check PiCam connection.")
        return
        
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAP_WIDTH)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAP_HEIGHT)
    
    # ROI Boundaries (Center 50%)
    roi_x_start = int(CAP_WIDTH * 0.25)
    roi_x_end = int(CAP_WIDTH * 0.75)
    roi_y_start = int(CAP_HEIGHT * 0.25)
    roi_y_end = int(CAP_HEIGHT * 0.75)
    
    last_tx_time = 0.0
    
    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                time.sleep(0.1)
                continue
            
            # Global Requirement: Mirror frame
            frame = cv2.flip(frame, 1)
                
            roi = frame[roi_y_start:roi_y_end, roi_x_start:roi_x_end]
            event = classify_surface(roi)
                
            # --- UDP TRANSMISSION (Simulate the Pi being Node 3) ---
            # Throttle to 1 Hz
            current_time = time.time()
            if current_time - last_tx_time >= 1.0:
                # We can broadcast OpenCV payload as JSON to the same port natively
                payload = {
                    "node_id": NODE_ID,
                    "type": "CV_EVENT",
                    "detected_event": event
                }
                
                try:
                    sock.sendto(json.dumps(payload).encode('utf-8'), (LAPTOP_IP, TARGET_PORT))
                    print(f"[{time.strftime('%H:%M:%S')}] Pushed CV Event: {event}")
                except Exception as e:
                    print(f"[ERROR] UDP TX Failed: {e}")
                    
                last_tx_time = current_time
    except KeyboardInterrupt:
        pass
    finally:
        cap.release()
        sock.close()

if __name__ == "__main__":
    cv_thread = threading.Thread(target=cv_thread_logic)
    cv_thread.daemon = True
    cv_thread.start()
    
    # Keep main alive
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("Pi Node Shutting Down...")
