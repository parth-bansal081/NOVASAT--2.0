/*
    NOVASAT Swarm - ESP32 Worker Node (ESP-NOW)
    Role: Read sensors and beam data to Master via ESP-NOW.
*/

#include <esp_now.h>
#include <WiFi.h>
#include <Wire.h>
#include <Adafruit_Sensor.h>
#include <Adafruit_BME280.h>
#include <MPU6050_tockn.h>
#include "mbedtls/md.h"

// --- STEALTH IDENTITY CONFIG ---
const char* SECURE_UUID = "8f2a6c9d-1b4e-4f3b-9a8c-7d5e3f1a2b4c";
const char* SECRET_KEY  = "NOVASAT_STEALTH_2026_SECRET";

// --- NODE ID ---
const int NODE_ID = 1; // Change for each node (1, 2, 3)

// Master Node MAC Address (Placeholder, update to actual Pi/ESP Master MAC)
uint8_t masterAddress[] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};

typedef struct struct_message {
    char uuid[40]; // SECURE_UUID
    float temp;
    float hum;
    float press;
    float roll;
    float pitch;
    float yaw;
    float voltage;
    byte signature[32]; // HMAC-SHA256
} struct_message;

struct_message myData;
esp_now_peer_info_t peerInfo;

Adafruit_BME280 bme; 
MPU6050 mpu6050(Wire);

void OnDataSent(const uint8_t *mac_addr, esp_now_send_status_t status) {
  // Silent logs for stealth
}

// --- SECURE SIGNING ---
void calculateHMAC(struct_message *msg, byte* result) {
    mbedtls_md_context_t ctx;
    mbedtls_md_type_t md_type = MBEDTLS_MD_SHA256;

    mbedtls_md_init(&ctx);
    mbedtls_md_setup(&ctx, mbedtls_md_info_from_type(md_type), 1);
    mbedtls_md_hmac_starts(&ctx, (const unsigned char *)SECRET_KEY, strlen(SECRET_KEY));
    // Hash everything except the signature itself
    mbedtls_md_hmac_update(&ctx, (const unsigned char *)msg, sizeof(struct_message) - 32);
    mbedtls_md_hmac_finish(&ctx, result);
    mbedtls_md_free(&ctx);
}

void setup() {
  Serial.begin(115200);
  Wire.begin();
  
  // WiFi Station Mode (Required for ESP-NOW)
  WiFi.mode(WIFI_STA);

  if (esp_now_init() != ESP_OK) {
    Serial.println("Error initializing ESP-NOW");
    return;
  }

  esp_now_register_send_cb(OnDataSent);
  
  // Register peer
  memcpy(peerInfo.peer_addr, masterAddress, 6);
  peerInfo.channel = 0;  
  peerInfo.encrypt = false;
  
  if (esp_now_add_peer(&peerInfo) != ESP_OK){
    Serial.println("Failed to add peer");
    return;
  }

  mpu6050.begin();
  mpu6050.calcGyroOffsets(true);
  bme.begin(0x76);
}

void loop() {
  mpu6050.update();
  
  strcpy(myData.uuid, SECURE_UUID);
  myData.temp = bme.readTemperature();
  myData.hum = bme.readHumidity();
  myData.press = bme.readPressure();
  myData.roll = mpu6050.getAngleX();
  myData.pitch = mpu6050.getAngleY();
  myData.yaw = mpu6050.getAngleZ();
  myData.voltage = (analogRead(36) / 4095.0) * 3.3 * 2.0;

  // Sign the struct
  calculateHMAC(&myData, myData.signature);

  // Send message via ESP-NOW
  esp_err_t result = esp_now_send(masterAddress, (uint8_t *) &myData, sizeof(myData));
   
  delay(100); // 10Hz
}
