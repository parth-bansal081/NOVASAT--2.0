import socket
import time

PORT = 4210
print(f"--- NOVASAT UDP PROBE ---")
print(f"Listening on port {PORT} for any packets...")

# Create socket
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
try:
    sock.bind(('0.0.0.0', PORT))
except Exception as e:
    print(f"ERROR: Could not bind to port {PORT}. Is another dashboard running? {e}")
    exit()

sock.settimeout(10.0)

try:
    while True:
        try:
            data, addr = sock.recvfrom(2048)
            print(f"[{time.strftime('%H:%M:%S')}] RECEIVED {len(data)} bytes from {addr[0]}")
            print(f"CONTENT: {data.decode('utf-8', errors='ignore')[:100]}...")
        except socket.timeout:
            print("[...] Waiting for data (10s timeout)... check Windows Firewall!")
except KeyboardInterrupt:
    print("\nProbe stopped.")
finally:
    sock.close()
