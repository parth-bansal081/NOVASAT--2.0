import socket
import time

# To test the new pipeline, listen on 4210 for the JSON aggregation packet
LISTEN_IP = "0.0.0.0"
LISTEN_PORT = 4210

def main():
    print(f"--- GROUND STATION UDP DIAGNOSTIC TOOL ---")
    print(f"Listening for Swarm JSON Packets on UDP {LISTEN_PORT}...")
    
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    
    # Enable address reuse to not conflict with the dashboard if it's running
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    
    try:
        sock.bind((LISTEN_IP, LISTEN_PORT))
    except Exception as e:
        print(f"CRITICAL ERROR: Could not bind to port {LISTEN_PORT}.")
        print(f"Reason: {e}")
        print("Make sure no other program (like the dashboard) is already using this port.")
        return

    sock.setblocking(False)
    
    packet_count = 0
    last_print = time.time()
    
    try:
        while True:
            try:
                data, addr = sock.recvfrom(2048)
                packet_count += 1
                
                # Print every second to avoid flooding the terminal
                if time.time() - last_print > 1.0:
                    text = data.decode('utf-8', errors='ignore').strip()
                    print(f"[{time.strftime('%H:%M:%S')}] Received {packet_count} packets. Latest from {addr}: {text[:100]}...")
                    packet_count = 0
                    last_print = time.time()
                    
            except BlockingIOError:
                pass # No data
            except Exception as e:
                print(f"Read error: {e}")
                
            time.sleep(0.01)
            
    except KeyboardInterrupt:
        print("\nDiagnostic complete. Shutting down.")
        sock.close()

if __name__ == "__main__":
    main()
