#!/usr/bin/env python3
"""
NOVASAT 2.0 - Flight Software Diagnostics
Run this script on the Raspberry Pi to test all critical systems
before a full launch of the flight software.
"""

import sys
import time
import socket
import threading
import subprocess
import json

def print_header(text):
    print(f"\n{'='*50}")
    print(f"[{text.upper()}]")
    print(f"{'='*50}")

def test_camera():
    print_header("Testing PiCamera (OpenCV)")
    try:
        import cv2
        print("[INFO] OpenCV Imported successfully: " + cv2.__version__)
        
        print("[TEST] Attempting to open video capture device 0...")
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            print("[FAIL] Could not open camera device 0. Check permissions or connection.")
            return False
            
        ret, frame = cap.read()
        if ret:
            print(f"[PASS] Successfully captured test frame. Shape: {frame.shape}")
        else:
            print("[FAIL] Camera opened but failed to capture a frame.")
            
        cap.release()
        return ret
    except ImportError:
        print("[FAIL] Python 'cv2' module not installed.")
        return False
    except Exception as e:
        print(f"[FAIL] Camera test exception: {e}")
        return False

def test_serial():
    print_header("Testing Serial Bridge (ESP32)")
    try:
        import serial
        print("[INFO] pyserial imported successfully")
        
        # Standard port as seen in swarm_master.py
        target_port = '/dev/ttyUSB0'
        print(f"[TEST] Attempting to open serial port {target_port} at 115200 baud...")
        
        try:
            ser = serial.Serial(target_port, 115200, timeout=2)
            print(f"[PASS] Successfully opened {target_port}")
            
            print("[TEST] Listening for data (2 seconds)...")
            start = time.time()
            data_received = False
            
            while time.time() - start < 2.0:
                if ser.in_waiting > 0:
                    line = ser.readline().decode('utf-8', errors='ignore').strip()
                    print(f"       -> Received: {line}")
                    data_received = True
                    break
                    
            if data_received:
                print("[PASS] Successfully read data from ESP32 master.")
            else:
                print("[WARN] Port opened, but no data received within timeout. ESP32 might not be sending.")
                
            ser.close()
            return True
            
        except serial.SerialException as e:
            print(f"[FAIL] Could not open serial port. Is the ESP32 connected to {target_port}?")
            print(f"       Error: {e}")
            return False
            
    except ImportError:
        print("[FAIL] Python 'pyserial' module not installed (try: pip install pyserial).")
        return False

def test_network():
    print_header("Testing Network & Telemetry UDP Sockets")
    
    laptop_ip = "10.55.155.213"
    target_port = 8080
    
    print(f"[TEST] Sending mock telemetry to Command Center IP: {laptop_ip}:{target_port}")
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    
    mock_payload = {
        "node_id": "Pi-Diag-01",
        "event": "DIAGNOSTIC_TEST",
        "timestamp": time.time(),
        "hw": {
            "env": {"pressure": 1000, "temp": 25.0},
            "kinematics": {"gforce": 1.0, "jitter": 0.0}
        }
    }
    
    try:
        packet = json.dumps(mock_payload).encode('utf-8')
        sock.sendto(packet, (laptop_ip, target_port))
        print("[PASS] Successfully sent UDP mock packet.")
        
        print(f"\n[NOTE] Please check the laptop/Command Center at {laptop_ip}")
        print(f"       to confirm if the packet arrived on port {target_port}.")
        return True
    except Exception as e:
        print(f"[FAIL] UDP networking failed: {e}")
        return False

def check_dependencies():
    print_header("Checking Dependencies")
    deps = ['cv2', 'serial', 'numpy']
    all_good = True
    
    for dep in deps:
        try:
            __import__(dep)
            print(f"[PASS] Dependency '{dep}' is installed.")
        except ImportError:
            print(f"[FAIL] Dependency '{dep}' is MISSING.")
            all_good = False
            
    return all_good

if __name__ == "__main__":
    print("\n" + "*"*50)
    print("   NOVASAT RASPBERRY PI SYSTEM DIAGNOSTICS   ")
    print("*"*50)
    
    deps_ok = check_dependencies()
    cam_ok = test_camera()
    serial_ok = test_serial()
    net_ok = test_network()
    
    print_header("DIAGNOSTIC SUMMARY")
    print(f"Dependencies : {'✅ PASS' if deps_ok else '❌ FAIL'}")
    print(f"Camera       : {'✅ PASS' if cam_ok else '❌ FAIL'}")
    print(f"Serial/ESP32 : {'✅ PASS' if serial_ok else '❌ FAIL'}")
    print(f"Network UDP  : {'✅ PASS' if net_ok else '❌ FAIL'}")
    
    print("\nIf any tests failed, please resolve them before launching watchdog.py or main.py.")
