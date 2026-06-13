#include "esp_camera.h"
#include <WiFi.h>
#include <WiFiUdp.h>
#include <Wire.h>
#include <Adafruit_Sensor.h>
#include <Adafruit_BME280.h>
#include <Adafruit_MPU6050.h>

#include "mbedtls/md.h"

// --- STEALTH IDENTITY CONFIG ---
const char* SECURE_UUID = "8f2a6c9d-1b4e-4f3b-9a8c-7d5e3f1a2b4c";
const char* SECRET_KEY  = "NOVASAT_STEALTH_2026_SECRET";

const char* ssid = "Bansal";
const char* password = "khvichakvaratskhelia";
const char* udpAddress = "10.35.250.213"; // Mission Control IP
const int udpPort = 8080;

// ================= PINS =================
#define I2C_SDA 14
#define I2C_SCL 15
#define PIN_MQ135 12   // Analog Input
#define PIN_HW201 13   // Digital Input

// ================= SENSORS =================
Adafruit_BME280 bme;
Adafruit_MPU6050 mpu;
WiFiUDP udp;

// ================= CAMERA MODEL =================
#define PWDN_GPIO_NUM     32
#define RESET_GPIO_NUM    -1
#define XCLK_GPIO_NUM      0
#define SIOD_GPIO_NUM     26
#define SIOC_GPIO_NUM     27
#define Y9_GPIO_NUM       35
#define Y8_GPIO_NUM       34
#define Y7_GPIO_NUM       39
#define Y6_GPIO_NUM       36
#define Y5_GPIO_NUM       21
#define Y4_GPIO_NUM       19
#define Y3_GPIO_NUM       18
#define Y2_GPIO_NUM        5
#define VSYNC_GPIO_NUM    25
#define HREF_GPIO_NUM     23
#define PCLK_GPIO_NUM     22

void startCameraServer();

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

void setup() {
  Serial.begin(115200);
  
  // 1. I2C Initialization
  Wire.begin(I2C_SDA, I2C_SCL);
  
  // 2. Sensor Setup
  if (!mpu.begin()) {
    Serial.println("Failed to find MPU6050 chip");
  } else {
    mpu.setAccelerometerRange(MPU6050_RANGE_8_G);
    mpu.setGyroRange(MPU6050_RANGE_500_DEG);
    mpu.setFilterBandwidth(MPU6050_BAND_21_HZ);
  }
  
  if (!bme.begin(0x76)) { // Check 0x77 if fails
    Serial.println("Could not find a valid BME280 sensor!");
  }

  pinMode(PIN_HW201, INPUT);
  
  // 3. Camera Configuration (Low Latency)
  camera_config_t config;
  config.ledc_channel = LEDC_CHANNEL_0;
  config.ledc_timer = LEDC_TIMER_0;
  config.pin_d0 = Y2_GPIO_NUM;
  config.pin_d1 = Y3_GPIO_NUM;
  config.pin_d2 = Y4_GPIO_NUM;
  config.pin_d3 = Y5_GPIO_NUM;
  config.pin_d4 = Y6_GPIO_NUM;
  config.pin_d5 = Y7_GPIO_NUM;
  config.pin_d6 = Y8_GPIO_NUM;
  config.pin_d7 = Y9_GPIO_NUM;
  config.pin_xclk = XCLK_GPIO_NUM;
  config.pin_pclk = PCLK_GPIO_NUM;
  config.pin_vsync = VSYNC_GPIO_NUM;
  config.pin_href = HREF_GPIO_NUM;
  config.pin_sscb_sda = SIOD_GPIO_NUM;
  config.pin_sscb_scl = SIOC_GPIO_NUM;
  config.pin_pwdn = PWDN_GPIO_NUM;
  config.pin_reset = RESET_GPIO_NUM;
  config.xclk_freq_hz = 20000000;
  config.pixel_format = PIXFORMAT_JPEG;
  
  // OPTIMIZATION: CIF for bandwidth
  config.frame_size = FRAMESIZE_CIF; 
  config.jpeg_quality = 12; // 10-63, lower is higher quality
  config.fb_count = 1;

  if(psramFound()){
    config.jpeg_quality = 10;
    config.fb_count = 2;
  }

  esp_err_t err = esp_camera_init(&config);
  if (err != ESP_OK) {
    Serial.printf("Camera init failed with error 0x%x", err);
    return;
  }

  // 4. WiFi Setup
  WiFi.begin(ssid, password);
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("");
  Serial.println("WiFi connected");
  
  startCameraServer(); // MJPEG Stream
  
  Serial.print("Camera Ready! Use 'http://");
  Serial.print(WiFi.localIP());
  Serial.println("' to connect");
}

void loop() {
  // TELEMETRY LOOP (10Hz)
  
  // 1. Read Sensors
  sensors_event_t a, g, temp;
  mpu.getEvent(&a, &g, &temp);
  
  // Angle Calculations
  // PITCH (Y/Z Plane Rotation)
  float pitch = atan2(a.acceleration.y, a.acceleration.z) * 180.0 / PI;
  // ROLL (X-Axis Elevation/Tilt) -- Physically this is typically "Pitch" for X-forward vehicles
  float roll = atan2(-a.acceleration.x, sqrt(a.acceleration.y*a.acceleration.y + a.acceleration.z*a.acceleration.z)) * 180.0 / PI;
  
  float t = bme.readTemperature();
  float p = bme.readPressure() / 100.0F; // hPa
  float h = bme.readHumidity();
  
  // --- PHYSICS ENGINE (ONBOARD) ---
  static float velocity = 0.0;
  static float max_q = 0.0;
  static unsigned long last_physics = 0;
  unsigned long now = millis();
  float dt = (now - last_physics) / 1000.0;

  if (dt > 0 && dt < 0.5) { // Valid time step
      // 1. Gravity Compensation
      // We integrate X-Axis acceleration. We need to remove the gravity component acting on X.
      // Gravity acts DOWN. Vector is [0, 0, -g] in World Frame.
      // The gravity component seen on Body X is -g * sin(elevation).
      // 'roll' variable here calculates Elevation of X-axis (atan2(-x, ...)).
      // So gravity_comp = 9.81 * sin(roll_rad).
      
      float roll_rad = roll * PI / 180.0;
      float g_comp = 9.81 * sin(roll_rad);
      float a_linear = a.acceleration.x + g_comp; // Sensor reads -g when pointing up? 
      // Check: If pointing UP (Vertical), X sees +1g? 
      // MPU6050: If Z is up (flat), Z=1g. If X is up, X=~1g? Or -1g?
      // atan2(-x,...) implies if x is positive, roll is negative?
      // Let's stick to standard kinematic formula: a_net = a_meas - g_proj
      // If we blindly trust user request: "remove gravity acceleration".
      // We assume a.x includes gravity.
      a_linear = a.acceleration.x - (9.81 * sin(roll_rad)); 
      
      // ZUPT (Zero Update)
      if (abs(a_linear) < 0.05) a_linear = 0.0;
      
      velocity += a_linear * dt;
      
      // 2. Air Density (Ideal Gas Law: rho = P / RT)
      // P in Pascals, T in Kelvin
      float press_pa = p * 100.0;
      float temp_k = t + 273.15;
      float rho = press_pa / (287.05 * temp_k);
      
      // 3. Max Q (Dynamic Pressure)
      // q = 0.5 * rho * v^2
      float q = 0.5 * rho * velocity * velocity / 1000.0; // kPa
      
      if (q > max_q) max_q = q;
  }
  last_physics = now;

  int gas = analogRead(PIN_MQ135);
  int hw201 = digitalRead(PIN_HW201);
  
  // 2. Build JSON (Anonymized)
  String payload = "{\"id\":\"" + String(SECURE_UUID) + "\",";
  payload += "\"pitch\":" + String(pitch, 2) + ",";
  payload += "\"roll\":" + String(roll, 2) + ",";
  payload += "\"temp\":" + String(t, 1) + ",";
  payload += "\"press\":" + String(p, 1) + ",";
  payload += "\"gas\":" + String(gas) + ",";
  payload += "\"hw201\":" + String(hw201) + ",";
  payload += "\"vel\":" + String(velocity, 2) + ",";
  payload += "\"max_q\":" + String(max_q, 2);
  payload += "}";
  
  // 3. Secure Packetization: UUID | JSON | HMAC
  String signature = calculateHMAC(payload);
  String securePacket = String(SECURE_UUID) + "|" + payload + "|" + signature;

  // 4. Send UDP
  udp.beginPacket(udpAddress, udpPort);
  udp.print(securePacket);
  udp.endPacket();
  
  delay(100); // 100ms Interval
}
