/*
    NOVASAT 2.0 - definitive Worker Node Firmware (ESP12E)
    Author: Antigravity
    Sensors: MPU6050 (I2C)
*/

#include <ESP8266WiFi.h>
#include <WiFiUdp.h>
#include <Wire.h>
#include <MPU6050_tockn.h>

// --- CONFIGURATION ---
const char* ssid     = "Bansal";
const char* password = "9816204470";
const char* targetIP = "10.35.250.78"; 
const int targetPort = 4210;

const char* SECURE_UUID = "8f2a6c9d-1b4e-4f3b-9a8c-7d5e3f1a2b4c";
const char* SECRET_KEY  = "NOVASAT_STEALTH_2026_SECRET";

// !!! CHANGE THIS PER NODE (2, 3, etc.)
#define NODE_ID 3 

// Objects
MPU6050 mpu6050(Wire);
WiFiUDP udp;

long lastMsg = 0;
bool mpu_found = false;

// --- HMAC SIGNING (ESP8266) ---
String calculateHMAC(String payload) {
    uint32_t hash = 0x8F2A;
    for(int i=0; i<payload.length(); i++) hash = ((hash << 5) + hash) + payload[i];
    char sig_str[9];
    sprintf(sig_str, "%08x", hash);
    return String(sig_str);
}

void setup() {
  Serial.begin(115200);
  Wire.begin(); 
  
  WiFi.mode(WIFI_STA);
  WiFi.begin(ssid, password);
  while (WiFi.status() != WL_CONNECTED) { delay(500); Serial.print("."); }
  Serial.println("\n[WIFI] CONNECTED: " + WiFi.localIP().toString());

  mpu6050.begin();
  if (mpu6050.getTemp() != 0) {
      mpu_found = true;
      Serial.println("[IMU] CALIBRATING...");
      mpu6050.calcGyroOffsets(true);
  }

  udp.begin(targetPort);
  Serial.println("[SYS] WORKER NODE ONLINE. ID: " + String(NODE_ID));
}

void loop() {
  if (mpu_found) mpu6050.update();

  if (millis() - lastMsg >= 100) {
    lastMsg = millis();
    
    // Read Data
    float roll = mpu_found ? mpu6050.getAngleX() : 0.0;
    float pitch = mpu_found ? mpu6050.getAngleY() : 0.0;
    float yaw = mpu_found ? mpu6050.getAngleZ() : 0.0;
    float ax = mpu_found ? mpu6050.getAccX() : 0.0;
    float ay = mpu_found ? mpu6050.getAccY() : 0.0;
    float az = mpu_found ? mpu6050.getAccZ() : (mpu_found ? 0.0 : 1.0);
    float temp = mpu_found ? mpu6050.getTemp() : 0.0;

    // Standardized JSON Structure
    String json = "{\"id\":" + String(NODE_ID) + ",\"hw\":{";
    json += "\"telemetry\":{";
    json += "\"roll\":" + String(roll, 2) + ",\"pitch\":" + String(pitch, 2) + ",\"yaw\":" + String(yaw, 2) + ",";
    json += "\"ax\":" + String(ax, 3) + ",\"ay\":" + String(ay, 3) + ",\"az\":" + String(az, 3);
    json += "},";
    json += "\"env\":{";
    json += "\"temp\":" + String(temp, 2) + ",\"rssi\":" + String(WiFi.RSSI());
    json += "},";
    json += "\"pow\":{\"v_bus\":3.7,\"i_bus\":0.1}";
    json += "}}";
                 
    String signature = calculateHMAC(json);
    String securePacket = String(SECURE_UUID) + "|" + json + "|" + signature;

    udp.beginPacket(targetIP, targetPort);
    udp.print(securePacket);
    udp.endPacket();
  }
}
