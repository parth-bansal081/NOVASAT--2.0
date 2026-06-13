import socket
import csv
import time

# 1. Network Setup
UDP_IP = "0.0.0.0" # Listen on all available interfaces
UDP_PORT = 8080
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind((UDP_IP, UDP_PORT))

print(f"📡 Harvester Online. Listening on port {UDP_PORT}...")
print("Press Ctrl+C to stop recording.")

# 2. Open CSV file for recording
with open('sensor_training_data.csv', mode='w', newline='') as file:
    writer = csv.writer(file)
    # Header for your MPU6050 data
    writer.writerow(['timestamp', 'ax', 'ay', 'az', 'gx', 'gy', 'gz'])

    try:
        while True:
            data, addr = sock.recvfrom(1024)
            # Assuming your ESP sends: ax,ay,az,gx,gy,gz
            raw_payload = data.decode('utf-8').strip()
            values = raw_payload.split(',')
            
            # Add timestamp and write to CSV
            row = [time.time()] + values
            writer.writerow(row)
            print(f"Recorded: {row}")
            
    except KeyboardInterrupt:
        print("\n💾 Data saved to sensor_training_data.csv. Harvesting complete.")