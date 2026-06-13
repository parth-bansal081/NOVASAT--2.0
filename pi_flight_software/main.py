import serial
import time
import json
import os
import csv
from datetime import datetime
import threading
import subprocess

# --- CONFIGURATION ---
SERIAL_PORT = '/dev/ttyUSB0' # Standard for USB-to-Serial
BAUD_RATE = 115200
DATA_DIR = 'data'
IMAGE_DIR = 'images'
LOG_FILE = os.path.join(DATA_DIR, 'telemetry.csv')

# --- SETUP DIRECTORIES ---
os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(IMAGE_DIR, exist_ok=True)

# --- GLOBAL STATE ---
latest_telemetry = {}

def init_csv():
    if not os.path.exists(LOG_FILE):
        with open(LOG_FILE, 'w', newline='') as f:
            writer = csv.writer(f)
            # Match JSON keys from ESP32
            header = ['timestamp', 'roll', 'pitch', 'yaw', 'ax', 'ay', 'az', 
                      'temp', 'press', 'alt', 'hum', 'flame', 'hw201', 
                      'bat', 'vel', 'max_q']
            writer.writerow(header)

def log_telemetry(data):
    try:
        with open(LOG_FILE, 'a', newline='') as f:
            writer = csv.writer(f)
            row = [datetime.now().isoformat()]
            row.append(data.get('roll', 0))
            row.append(data.get('pitch', 0))
            row.append(data.get('yaw', 0))
            row.append(data.get('ax', 0))
            row.append(data.get('ay', 0))
            row.append(data.get('az', 0))
            row.append(data.get('temp', 0))
            row.append(data.get('press', 0))
            row.append(data.get('alt', 0))
            row.append(data.get('hum', 0))
            row.append(data.get('flame', 0))
            row.append(data.get('hw201', 0))
            row.append(data.get('bat', 0))
            row.append(data.get('vel', 0))
            row.append(data.get('max_q', 0))
            writer.writerow(row)
    except Exception as e:
        print(f"Error logging CSV: {e}")

def camera_loop():
    """Captures images every 5 seconds using libcamera-still (Pi Camera Module 3/2 on Bullseye+)"""
    while True:
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = os.path.join(IMAGE_DIR, f"img_{timestamp}.jpg")
            
            # Use libcamera-still command for modern Pi OS
            # -n: no preview, -o: output, -t 1: timeout 1ms (instant)
            # --width 1920 --height 1080: optional resolution
            cmd = ["libcamera-still", "-n", "-t", "500", "-o", filename, "--width", "1920", "--height", "1080"]
            
            # Start timer
            start_time = time.time()
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            
            print(f"[CAMERA] Captured {filename}")
            
            # Sleep remainder of 5 seconds
            elapsed = time.time() - start_time
            if elapsed < 5:
                time.sleep(5 - elapsed)
                
        except Exception as e:
            print(f"[CAMERA] Error (libcamera-still might not be installed?): {e}")
            # Fallback for older Pi OS or OpenCV
            try: 
                 # Try using traditional 'raspistill' if libcamera fails
                 cmd = ["raspistill", "-n", "-t", "500", "-o", filename, "-w", "1920", "-h", "1080"]
                 subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                 time.sleep(5)
            except:
                print("[CAMERA] Backup capture failed. Please install libcamera-apps or raspistill.")
                time.sleep(10)

def main():
    print("--- NOVASAT 2.0 PI FLIGHT SOFTWARE ---")
    init_csv()
    
    # Start Camera Thread
    cam_thread = threading.Thread(target=camera_loop, daemon=True)
    cam_thread.start()
    
    # Serial Loop
    ser = None
    while True:
        try:
            if ser is None:
                print(f"Connecting to ESP32 at {SERIAL_PORT}...")
                ser = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=1)
                print("Connected!")
                
            if ser.in_waiting > 0:
                line = ser.readline().decode('utf-8', errors='ignore').strip()
                if line.startswith('{') and line.endswith('}'):
                    try:
                        data = json.loads(line)
                        log_telemetry(data)
                        print(f"[TELEM] Alt: {data.get('alt',0)}m | Vel: {data.get('vel',0)}m/s")
                    except json.JSONDecodeError:
                        pass # Partial line
        except serial.SerialException:
            print("Serial Disconnected! Retrying...")
            if ser:
                ser.close()
            ser = None
            time.sleep(2)
        except KeyboardInterrupt:
            print("Stopping...")
            break

if __name__ == "__main__":
    main()
