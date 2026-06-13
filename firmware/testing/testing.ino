#include <WiFi.h>
#include <WiFiUdp.h>
#include <Wire.h>
#include <Adafruit_Sensor.h>
#include <Adafruit_BME280.h>
#include <Adafruit_MPU6050.h>

// --- MISSION CONFIG ---
const char* ssid = "Bansal";
const char* password = "9816204470";
const char* pi_ip = "10.23.69.78"; // Your Pi's IP
const int udp_port = 4210;
const int NODE_ID = 1; // Unique ID for each Satellite

// --- PIN MAPPING ---
#define SDA_PIN 21
#define SCL_PIN 22
#define FLAME_PIN 35
#define TRIG_PIN 26
#define ECHO_PIN 27

Adafruit_BME280 bme;
Adafruit_MPU6050 mpu;
WiFiUDP udp;

void setup() {
  Serial.begin(115200);
  Wire.begin(SDA_PIN, SCL_PIN);
  
  // Initialize Sensors
  if (!bme.begin(0x76, &Wire)) Serial.println("BME280 Fail");
  if (!mpu.begin()) Serial.println("MPU6050 Fail");
  
  pinMode(TRIG_PIN, OUTPUT);
  pinMode(ECHO_PIN, INPUT);
  pinMode(FLAME_PIN, INPUT);

  WiFi.begin(ssid, password);
  while (WiFi.status() != WL_CONNECTED) delay(500);
  Serial.println("Satellite Node Online");
}

void loop() {
  // 1. Get HC-SR04 Distance (SONAR)
  digitalWrite(TRIG_PIN, LOW); delayMicroseconds(2);
  digitalWrite(TRIG_PIN, HIGH); delayMicroseconds(10);
  digitalWrite(TRIG_PIN, LOW);
  float distance = pulseIn(ECHO_PIN, HIGH) * 0.034 / 2;

  // 2. Get BME280 (Atmospherics)
  float temp = bme.readTemperature();
  float pres = bme.readPressure() / 100.0F;

  // 3. Get MPU6050 (Orientation)
  sensors_event_t a, g, temp_mpu;
  mpu.getEvent(&a, &g, &temp_mpu);

  // 4. Get Flame Sensor (Analog)
  int flame = analogRead(FLAME_PIN);

  // 5. Construct Telemetry Packet (CSV)
  // Format: ID, Temp, Pres, Dist, Flame, AccelX, AccelY, AccelZ
  String packet = String(NODE_ID) + "," + String(temp) + "," + String(pres) + "," + 
                  String(distance) + "," + String(flame) + "," + 
                  String(a.acceleration.x) + "," + String(a.acceleration.y) + "," + String(a.acceleration.z);

  udp.beginPacket(pi_ip, udp_port);
  udp.print(packet);
  udp.endPacket();

  delay(200); // 5Hz Update Rate
}
