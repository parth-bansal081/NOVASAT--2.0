import cv2
import numpy as np
import socket
import json
import time

# --- CONFIGURATION ---
TARGET_IP = "10.55.155.213"  # <--- HIL Localhost Desktop
TARGET_PORT = 4210           # HIL Simulation Port (as per dashboard config)
STREAM_PORT = 5000           # Dashboard Video stream
NODE_ID = "PiCam-01"

# Camera Settings
CAP_WIDTH = 640
CAP_HEIGHT = 480

def classify_surface(roi):
    """Refined Anomaly Detection for Craters, Ice, and Dust."""
    # 1. DUST STORM: Red channel dominance + Contrast
    b, g, r = cv2.split(roi)
    r_mean, g_mean, b_mean = np.mean(r), np.mean(g), np.mean(b)
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    contrast = np.std(gray)
    
    if r_mean > 1.4 * g_mean and r_mean > 1.4 * b_mean and contrast < 60:
        return "ANOMALY: DUST STORM INBOUND"
        
    # 2. ICE/WATER: High brightness/low saturation
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    mask_ice = cv2.bitwise_and(cv2.inRange(hsv[:,:,2], 200, 255), cv2.inRange(hsv[:,:,1], 0, 60))
    if np.sum(mask_ice > 0) > 800:
        return "ANOMALY: WATER ICE DETECTED"
        
    # 3. CRATERS: HoughCircles
    blurred = cv2.medianBlur(gray, 7)
    circles = cv2.HoughCircles(blurred, cv2.HOUGH_GRADIENT, 1.2, 100, param1=50, param2=35, minRadius=20, maxRadius=300)
    if circles is not None:
        return "ANOMALY: GEOLOGICAL FORMATION (CRATER)"
        
    return "NOMINAL_SURFACE"

def main():
    print("--- MARS PICAM DETECTOR ---")
    
    # 1. Initialize UDP Socket
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    print(f"[UDP] Broadcasting to {TARGET_IP}:{TARGET_PORT}")
    
    # 2. Initialize Camera
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("[ERROR] Cannot open camera. Check PiCam connection.")
        return
        
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAP_WIDTH)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAP_HEIGHT)
    cap.set(cv2.CAP_PROP_FPS, 30)
    
    # ROI Boundaries (Center 50%)
    roi_x_start = int(CAP_WIDTH * 0.25)
    roi_x_end = int(CAP_WIDTH * 0.75)
    roi_y_start = int(CAP_HEIGHT * 0.25)
    roi_y_end = int(CAP_HEIGHT * 0.75)
    
    # 3. Setup UDP Video Stream via FFMPEG backend
    stream_url = f"udp://{TARGET_IP}:{STREAM_PORT}"
    print(f"[STREAM] Initializing FFMPEG UDP Video Broadcast to {stream_url}")
    # Using H264 codec for UDP stream
    udp_out = cv2.VideoWriter(stream_url, cv2.CAP_FFMPEG, cv2.VideoWriter_fourcc(*'H264'), 15, (CAP_WIDTH, CAP_HEIGHT))
    
    last_tx_time = 0.0
    
    print("[SYSTEM] Camera active. Starting planetary analysis...")
    
    try:
        while True:
            start_time = time.time()
            ret, frame = cap.read()
            if not ret:
                time.sleep(0.1)
                continue
            
            # Mirror frame
            frame = cv2.flip(frame, 1)
                
            # --- VISION PROCESSING ---
            # 1. Extract Center 50% ROI
            roi = frame[roi_y_start:roi_y_end, roi_x_start:roi_x_end]
            
            # 2. Standardized Classification
            event = classify_surface(roi)
            
            # --- VISUAL DEBUGGING (Headless Safe) ---
            # Draw ROI box
            cv2.rectangle(frame, (roi_x_start, roi_y_start), (roi_x_end, roi_y_end), (0, 255, 0), 2)
            cv2.putText(frame, f"EVENT: {event}", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 255), 2)
            
            # Broadcast frame to Ground Station over UDP
            if udp_out.isOpened():
                udp_out.write(frame)
                
            # --- UDP TRANSMISSION ---
            # Throttle to 1 Hz
            current_time = time.time()
            if current_time - last_tx_time >= 1.0:
                payload = {
                    "node_id": NODE_ID,
                    "target_ip": TARGET_IP, # For command center routing validation
                    "detected_event": event,
                    "avg_hsv": {
                        "h": float(avg_hsv[0]),
                        "s": float(avg_hsv[1]),
                        "v": float(avg_hsv[2])
                    },
                    "timestamp": current_time
                }
                
                try:
                    sock.sendto(json.dumps(payload).encode('utf-8'), (TARGET_IP, TARGET_PORT))
                    print(f"[{time.strftime('%H:%M:%S')}] Transmitted: {event}")
                except Exception as e:
                    print(f"[ERROR] UDP TX Failed: {e}")
                    
                last_tx_time = current_time

            # 30 FPS Cap
            elapsed = time.time() - start_time
            sleep_time = max(0.001, (1.0/30.0) - elapsed)
            time.sleep(sleep_time)

    except KeyboardInterrupt:
        print("\n[SYSTEM] Terminating...")
    finally:
        cap.release()
        if 'udp_out' in locals():
            udp_out.release()
        cv2.destroyAllWindows()
        sock.close()

if __name__ == "__main__":
    main()
