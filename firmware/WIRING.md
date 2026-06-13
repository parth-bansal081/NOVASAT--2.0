# Hardware Wiring Guide (ESP-12E + MPU6050)

## Components
1.  **ESP8266 NodeMCU V3 (ESP-12E)**
2.  **MPU6050** (Gyro + Accelerometer)
3.  **Jumper Wires** (Female-to-Female or Breadboard)

## Wiring Diagram

| MPU6050 Pin | ESP8266 Pin | Notes |
| :--- | :--- | :--- |
| **VCC** | **3V3** (or 3.3V) | Do NOT connect to 5V (Vin) |
| **GND** | **GND** | Common Ground |
| **SCL** | **D1** (GPIO 5) | I2C Clock |
| **SDA** | **D2** (GPIO 4) | I2C Data |
| XDA | (Not Connected) | |
| XCL | (Not Connected) | |
| AD0 | (Not Connected) | I2C Address Select (Default 0x68) |
| INT | (Not Connected) | Interrupt |

## Setup Instructions

1.  **Install Arduino IDE**: Download from arduino.cc.
2.  **Install ESP8266 Board**: 
    -   Preferences -> Additional Board URLs: `http://arduino.esp8266.com/stable/package_esp8266com_index.json`
    -   Board Manager -> Search `esp8266` -> Install.
3.  **Install Library**:
    -   Sketch -> Include Library -> Manage Libraries.
    -   Search `MPU6050_tockn`.
    -   Install the one by **tockn**.
4.  **Configure Sketch**:
    -   Open `novasat_esp12e.ino`.
    -   UPDATE `ssid` and `password` with your WiFi credentials.
    -   UPDATE `targetIP` with your PC's IP Address (Run `ipconfig` in CMD to find it).
5.  **Upload**:
    -   Select Board: "NodeMCU 1.0 (ESP-12E Module)".
    -   Select Port (COMx).
    -   Click Upload.

## Verification
Open **Serial Monitor** (115200 baud). You should see:
```text
[NOVASAT] SYSTEM STARTUP
[WIFI] CONNECTED
IP: 192.168.1.XXX
[IMU] Ready.
```
Once you see this, run the NOVASAT `main.py` on your PC.
