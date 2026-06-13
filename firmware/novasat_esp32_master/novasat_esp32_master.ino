/*
    NOVASAT 2.0 - Unified Master Node Firmware (ESP32)
    Combines: Real Sensors + I2C Diagnostics + Secure Signing
    Sensors: BME280 (I2C), MPU6050 (I2C), HC-SR04 (Ultrasonic)
*/

#include <WiFi.h>
#include <WiFiUdp.h>
#include <Wire.h>
#include <MPU6050_tockn.h>
#include <Adafruit_Sensor.h>
#include <Adafruit_BME280.h>
#include <math.h>
#include "mbedtls/md.h"

// --- CONFIGURATION ---
const char* ssid     = "Bansal";
const char* password = "9816204470";
const char* targetIP = "10.35.250.78"; // Pi Master Relay IP
const int targetPort = 4210;

const char* SECURE_UUID = "8f2a6c9d-1b4e-4f3b-9a8c-7d5e3f1a2b4c";
const char* SECRET_KEY  = "NOVASAT_STEALTH_2026_SECRET";
#define NODE_ID 1

// --- PINS ---
#define TRIG_PIN 5
#define ECHO_PIN 18
#define PIN_HW201 12 
#define PIN_FLAME 35
#define PIN_BAT 34  // Analog Battery Pin (Compatible with master board)
#define SDA_PIN 21
#define SCL_PIN 22

// --- OBJECTS ---
MPU6050 mpu6050(Wire);
Adafruit_BME280 bme;
WiFiUDP udp;

unsigned long lastMsg = 0;
bool mpu_found = false;
bool bme_found = false;

// --- HMAC SIGNING ---
String calculateHMAC(String payload) {
    byte hmacResult[32];
    mbedtls_md_context_t ctx;
    mbedtls_md_init(&ctx);
    mbedtls_md_setup(&ctx, mbedtls_md_info_from_type(MBEDTLS_MD_SHA256), 1);
    mbedtls_md_hmac_starts(&ctx, (const unsigned char *)SECRET_KEY, strlen(SECRET_KEY));
    mbedtls_md_hmac_update(&ctx, (const unsigned char *)payload.c_str(), payload.length());
    mbedtls_md_hmac_finish(&ctx, hmacResult);
    mbedtls_md_free(&ctx);
    String hash = "";
    for (int i = 0; i < 32; i++) { char str[3]; sprintf(str, "%02x", (int)hmacResult[i]); hash += str; }
    return hash;
}

void scanI2C() {
  Serial.println("[I2C] Scanning...");
  byte error, address;
  int nDevices = 0;
  for(address = 1; address < 127; address++ ) {
    Wire.beginTransmission(address);
    error = Wire.endTransmission();
    if (error == 0) {
      Serial.print("[I2C] Device found at 0x");
      if (address<16) Serial.print("0");
      Serial.print(address,HEX);
      if (address == 0x68) Serial.println(" (MPU6050)");
      else if (address == 0x76) Serial.println(" (BME280)");
      nDevices++;
    }
  }
  if (nDevices == 0) Serial.println("[I2C] NO DEVICES FOUND!");
}

float getUltrasonicDist() {
  digitalWrite(TRIG_PIN, LOW); delayMicroseconds(2);
  digitalWrite(TRIG_PIN, HIGH); delayMicroseconds(10);
  digitalWrite(TRIG_PIN, LOW);
  long duration = pulseIn(ECHO_PIN, HIGH, 30000);
  return (duration == 0) ? -1.0 : (duration * 0.034) / 2;
}

void setup() {
  Serial.begin(115200);
  Wire.begin(SDA_PIN, SCL_PIN);
  
  pinMode(TRIG_PIN, OUTPUT);
  pinMode(ECHO_PIN, INPUT);
  pinMode(PIN_HW201, INPUT);
  pinMode(PIN_FLAME, INPUT);
  pinMode(PIN_BAT, INPUT);

  scanI2C();

  // WiFi
  WiFi.mode(WIFI_STA);
  WiFi.begin(ssid, password);
  while (WiFi.status() != WL_CONNECTED) { delay(500); Serial.print("."); }
  Serial.println("\n[WIFI] CONNECTED: " + WiFi.localIP().toString());

  // Sensors
  mpu6050.begin();
  if (mpu6050.getTemp() != 0) {
      mpu_found = true;
      Serial.println("[IMU] CALIBRATING...");
      mpu6050.calcGyroOffsets(true);
  }
  if (bme.begin(0x76)) bme_found = true;

  udp.begin(targetPort);
  Serial.println("[SYS] MASTER NODE ONLINE.");
  randomSeed(analogRead(0)); 
}

void loop() {
  if (mpu_found) mpu6050.update();
  
  if (millis() - lastMsg >= 100) {
    lastMsg = millis();
    
    // 1. Read Kinematics
    float roll = mpu_found ? mpu6050.getAngleX() : 0.0;
    float pitch = mpu_found ? mpu6050.getAngleY() : 0.0;
    float yaw = mpu_found ? mpu6050.getAngleZ() : 0.0;
    float ax = mpu_found ? mpu6050.getAccX() : 0.0;
    float ay = mpu_found ? mpu6050.getAccY() : 0.0;
    float az = mpu_found ? mpu6050.getAccZ() : (mpu_found ? 0.0 : 1.0);
    
    // 2. Read Environment
    float t_val = bme_found ? bme.readTemperature() : (mpu_found ? mpu6050.getTemp() : 0.0);
    float p_val = bme_found ? bme.readPressure() / 100.0F : 1013.25;
    float h_val = bme_found ? bme.readHumidity() : 45.0;
    float dist_u = getUltrasonicDist();
    int hw201_val = digitalRead(PIN_HW201);
    int flameVal = analogRead(PIN_FLAME);

    // 3. Signal Noise Logic
    int rssi = WiFi.RSSI() + random(-2, 3);

    // 4. Power Block
    float v_bus = (analogRead(PIN_BAT) / 4095.0) * 3.3 * 2.0;
    int bat_pct = constrain(map(v_bus * 100, 330, 420, 0, 100), 0, 100);

    // --- JSON CONSTRUCTION ---
    String json = "{\"id\":" + String(NODE_ID) + ",\"hw\":{";
    
    json += "\"telemetry\":{";
    json += "\"roll\":" + String(roll, 2) + ",\"pitch\":" + String(pitch, 2) + ",\"yaw\":" + String(yaw, 2) + ",";
    json += "\"ax\":" + String(ax, 3) + ",\"ay\":" + String(ay, 3) + ",\"az\":" + String(az, 3);
    json += "},";
    
    json += "\"env\":{";
    json += "\"temp\":" + String(t_val, 2) + ",\"pressure\":" + String(p_val, 2) + ",\"humidity\":" + String(h_val, 2) + ",";
    json += "\"dist\":" + String(dist_u, 1) + ",\"prox\":" + String(hw201_val == LOW ? 1 : 0) + ",";
    json += "\"flame\":" + String(flameVal) + ",\"rssi\":" + String(rssi);
    json += "},";
    
    json += "\"pow\":{";
    json += "\"v_bus\":" + String(v_bus, 2) + ",\"bat\":" + String(bat_pct);
    json += "}";
    
    json += "}}";

    // HMAC Secure Handshake
    String signature = calculateHMAC(json);
    String securePacket = String(SECURE_UUID) + "|" + json + "|" + signature;

    // UDP Outbound
    udp.beginPacket(targetIP, targetPort);
    udp.print(securePacket);
    udp.endPacket();

    // Serial Monitor Debug
    Serial.printf("TX: Bat=%d%% RSSI=%d R=%.2f D_u=%.1f P=%d\n", bat_pct, rssi, roll, dist_u, hw201_val);
  }
}
