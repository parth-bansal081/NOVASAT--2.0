/*
    NOVASAT 2.0 - Flight Controller Firmware (ESP32)
    Target: ESP32-WROOM-32
    Role: Sensor Interface, Physics Engine, Power Management
    
    Sensors:
      - BME280 (I2C: SDA=21, SCL=22) -> Temp, Pressure, Humidity, Alt
      - MPU6050 (I2C: SDA=21, SCL=22) -> Roll, Pitch, Yaw, Accel
      - Flame Sensor (Analog: GPIO35) -> Fire Detection
      - HW-201 (Digital: GPIO12) -> IR Obstacle / Proximity
      - Battery Voltage (Analog: GPIO36) -> Power Monitoring
      
    Communication:
      - Serial (115200): Sends JSON to Raspberry Pi (USB)
      - UDP (Port 8080): Sends JSON to Ground Station (Legacy/Redundant)
*/

#include <WiFi.h>
#include <esp_now.h>
#include <WiFiUdp.h>
#include <Wire.h>
#include <Adafruit_Sensor.h>
#include <Adafruit_BME280.h>
#include <MPU6050_tockn.h>
#include "mbedtls/md.h"

// --- STEALTH IDENTITY CONFIG ---
const char* SECURE_UUID = "8f2a6c9d-1b4e-4f3b-9a8c-7d5e3f1a2b4c";
const char* SECRET_KEY  = "NOVASAT_STEALTH_2026_SECRET";

// --- WIFI CONFIGURATION (Optional/Redundant if using Serial to Pi) ---
const char* ssid     = "Bansal";
const char* password = "9816204470";
const char* targetIP = "10.35.250.213"; // Ground Station IP
const int targetPort = 8080;

// --- PIN DEFINITIONS ---
#define I2C_SDA 21
#define I2C_SCL 22

#define PIN_FLAME 35
#define PIN_HW201 12 
#define PIN_BAT 36 

// --- OBJECTS ---
Adafruit_BME280 bme; 
MPU6050 mpu6050(Wire);
WiFiUDP udp;

// --- ESP-NOW STRUCT ---
typedef struct struct_message {
    int id; // 1, 2
    float temp;
    float hum;
    float press;
    float roll;
    float pitch;
    float yaw;
    float voltage;
} struct_message;

struct_message incomingData;

// Callback when data is received from ESP-NOW worker nodes
// --- SECURE SIGNING ---
String calculateHMAC(String payload) {
    byte hmacResult[32];
    mbedtls_md_context_t ctx;
    mbedtls_md_type_t md_type = MBEDTLS_MD_SHA256;

    mbedtls_md_init(&ctx);
    mbedtls_md_setup(&ctx, mbedtls_md_info_from_type(md_type), 1);
    mbedtls_md_hmac_starts(&ctx, (const unsigned char *)SECRET_KEY, strlen(SECRET_KEY));
    mbedtls_md_hmac_update(&ctx, (const unsigned char *)payload.c_str(), payload.length());
    mbedtls_md_hmac_finish(&ctx, hmacResult);
    mbedtls_md_free(&ctx);

    String hash = "";
    for (int i = 0; i < 32; i++) {
        char str[3];
        sprintf(str, "%02x", (int)hmacResult[i]);
        hash += str;
    }
    return hash;
}

void OnDataRecv(const uint8_t * mac, const uint8_t *incomingDataBuf, int len) {
    memcpy(&incomingData, incomingDataBuf, sizeof(incomingData));
    
    // Anonymized JSON construction
    String json = "{\"id\":\"" + String(SECURE_UUID) + "\",\"hw\":{";
    json += "\"telemetry\":{";
    json += "\"roll\":" + String(incomingData.roll, 2) + ",";
    json += "\"pitch\":" + String(incomingData.pitch, 2) + ",";
    json += "\"yaw\":" + String(incomingData.yaw, 2) + ",";
    json += "\"ax\":0,\"ay\":0,\"az\":0"; // Workers might not send raw Accel to save bandwidth
    json += "},\"env\":{";
    json += "\"temp\":" + String(incomingData.temp, 1) + ",";
    json += "\"pressure\":" + String(incomingData.press, 1) + ",";
    json += "\"humid\":" + String(incomingData.hum, 1) + ",";
    json += "\"voltage\":" + String(incomingData.voltage, 2) + ",";
    json += "\"dist\":400,\"flame\":0"; // Mock sensors for workers
    json += "}}}";
    
    // Secure Relay: UUID | JSON | HMAC
    String signature = calculateHMAC(json);
    String securePacket = String(SECURE_UUID) + "|" + json + "|" + signature;
    Serial.println(securePacket);
}

// --- VARIABLES ---
long lastMsg = 0;
float seaLevelPressure = 1013.25;

void setup() {
  Serial.begin(115200); // Connection to Pi
  
  // 1. Initialize I2C
  Wire.begin(I2C_SDA, I2C_SCL);
  
  // 2. Connect WiFi (Required for ESP-NOW)
  WiFi.mode(WIFI_STA);
  WiFi.begin(ssid, password);
  // We don't block for WiFi to allow Serial-only operation if WiFi fails
  // But we try for a bit
  long wifiStart = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - wifiStart < 5000) {
    delay(500);
  }

  // Initialize ESP-NOW
  if (esp_now_init() == ESP_OK) {
      esp_now_register_recv_cb(esp_now_recv_cb_t(OnDataRecv));
  }
  
  // 3. Initialize Sensors
  
  // MPU6050
  mpu6050.begin();
  mpu6050.calcGyroOffsets(true);
  
  // BME280
  bool bmeStatus = bme.begin(0x76, &Wire);
  if (!bmeStatus) {
      bmeStatus = bme.begin(0x77, &Wire);
  }
  
  // Pins
  pinMode(PIN_FLAME, INPUT);
  pinMode(PIN_HW201, INPUT);
  pinMode(PIN_BAT, INPUT);

  // 4. Start UDP
  udp.begin(targetPort);
}

void loop() {
  mpu6050.update();

  if (millis() - lastMsg > 100) { // 10 Hz Update Rate
    
    // --- READ SENSORS ---
    
    // 1. MPU6050
    float roll  = mpu6050.getAngleX(); // Calibration might need swap depending on mounting
    float pitch = mpu6050.getAngleY();
    float yaw   = mpu6050.getAngleZ();
    float ax    = mpu6050.getAccX();
    float ay    = mpu6050.getAccY();
    float az    = mpu6050.getAccZ();

    // 2. BME280
    float tempB = bme.readTemperature();
    float press = bme.readPressure() / 100.0F; // hPa
    float hum   = bme.readHumidity();
    float alt   = bme.readAltitude(seaLevelPressure);

    // 3. Analog/Digital Sensors
    int flameVal = analogRead(PIN_FLAME);
    int hw201Val = digitalRead(PIN_HW201);
    
    // 4. Battery Monitoring
    float batRaw = analogRead(PIN_BAT);
    float batVoltage = (batRaw / 4095.0) * 3.3 * 2.0; // Assuming 1:1 divider (R1=R2), Multiply by 2. Adjust calibration as needed.

    // --- PHYSICS ENGINE (ONBOARD) ---
    static float velocity = 0.0;
    static float max_q = 0.0;
    static unsigned long last_physics = 0;
    unsigned long now = millis();
    float dt = (now - last_physics) / 1000.0;
    
    if (dt > 0.5) dt = 0.0; // Startup spike prevention
    
    if (dt > 0) {
        // Gravity Compensation
        float ax_ms2 = ax * 3.72;
        float pitch_rad = pitch * PI / 180.0;
        float g_comp = 3.72 * sin(pitch_rad);
        float a_linear = ax_ms2 - g_comp;
        
        // ZUPT
        if (abs(a_linear) < 0.05) a_linear = 0.0;
        
        velocity += a_linear * dt;
        
        // Max Q
        float press_pa = press * 100.0; 
        float temp_k = tempB + 273.15;
        if (temp_k > 0) {
            float rho = press_pa / (287.05 * temp_k);
            float q = 0.5 * rho * velocity * velocity / 1000.0; // kPa
            if (q > max_q) max_q = q;
        }
    }
    last_physics = now;

    // --- FORMAT PACKET (SECURE JSON) ---
    String payload = "{\"id\":\"" + String(SECURE_UUID) + "\",\"hw\":{";
    
    // Telemetry Block
    payload += "\"telemetry\":{";
    payload += "\"roll\":" + String(roll, 2) + ",";
    payload += "\"pitch\":" + String(pitch, 2) + ",";
    payload += "\"yaw\":" + String(yaw, 2) + ",";
    payload += "\"ax\":" + String(ax, 2) + ",";
    payload += "\"ay\":" + String(ay, 2) + ",";
    payload += "\"az\":" + String(az, 2) + ",";
    payload += "\"vel\":" + String(velocity, 2) + ",";
    payload += "\"max_q\":" + String(max_q, 2);
    payload += "},";
    
    // Env Block
    payload += "\"env\":{";
    payload += "\"temp\":" + String(tempB, 1) + ",";
    payload += "\"pressure\":" + String(press, 1) + ",";
    payload += "\"alt\":" + String(alt, 1) + ",";
    payload += "\"humid\":" + String(hum, 1) + ",";
    payload += "\"flame\":" + String(flameVal) + ",";
    payload += "\"dist\":" + String(hw201Val == 0 ? 10 : 400) + ","; 
    payload += "\"voltage\":" + String(batVoltage, 2);
    payload += "}}}";

    // Encrypted Heartbeat/Signature
    String signature = calculateHMAC(payload);
    String securePacket = String(SECURE_UUID) + "|" + payload + "|" + signature;

    // --- SEND SERIAL (To Pi) ---
    Serial.println(securePacket);

    // --- SEND UDP (To Ground) ---
    if (WiFi.status() == WL_CONNECTED) {
        udp.beginPacket(targetIP, targetPort);
        udp.print(securePacket);
        udp.endPacket();
    }

    lastMsg = millis();
  }
}
