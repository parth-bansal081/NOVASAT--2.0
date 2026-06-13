import socket
import time
import math

TARGET_IP = "127.0.0.1"
TARGET_PORT = 4210

def hil_simulation():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    print(f"Streaming HIL CSV Data to {TARGET_IP}:{TARGET_PORT}...")
    
    try:
        t = 0
        while True:
            # Generate simulated accelerometer data (1g Z-axis baseline, oscillating pitch)
            x_g = math.sin(t) * 0.5  # +/- 0.5g on X (Pitching)
            y_g = math.cos(t) * 0.5  # +/- 0.5g on Y (Rolling)
            z_g = 1.0                # Const 1g
            
            # Format: NODE_ID, X, Y, Z
            csv_str = f"2, {x_g:.3f}, {y_g:.3f}, {z_g:.3f}"
            sock.sendto(csv_str.encode('utf-8'), (TARGET_IP, TARGET_PORT))
            
            # print(f"Sent: {csv_str}")
            t += 0.1
            time.sleep(0.05) # 20 Hz
            
    except KeyboardInterrupt:
        print("\nStreaming Stopped.")

if __name__ == "__main__":
    hil_simulation()
