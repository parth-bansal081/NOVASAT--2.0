/*
    NOVASAT 2.0 - SENSOR VALIDATION SCRIPT
    Use this script to verify connections for individual sensors.
    
    1. Uncomment your board type below.
    2. Upload to ESP32.
    3. Open Serial Monitor @ 115200 baud.
*/

// ================= BOARD SELECTION =================
// #define BOARD_ESP32_DEV // Default ESP32 (38 Pin)
#define BOARD_ESP32_CAM // AI-Thinker ESP32-CAM

// ================= LIBRARIES =================
#include <Wire.h>
#include <Adafruit_Sensor.h>
#include <Adafruit_BME280.h>
#include <Adafruit_MPU6050.h>

// ================= PIN DEFINITIONS =================
#ifdef BOARD_ESP32_CAM
  // ESP32-CAM Pinout
  #define I2C_SDA 14
  #define I2C_SCL 15
  #define PIN_HW201 13   // IR/Obstacle
  // For HC-SR04 on CAM, we are limited. 
  // WARNING: GPIO 12 is MQ135. GPIO 4 is Flash. GPIO 2 is LED.
  // We'll assume temporarly using 12/2 for testing if needed, or mapped to available pins.
  // Standard testing pins from your setup:
  #define PIN_TRIG 12    // CAUTION: Reuse of MQ135 Pin for testing
  #define PIN_ECHO 2     // CAUTION: Onboard LED Pin
#else
  // ESP32 Dev Module Pinout
  #define I2C_SDA 21
  #define I2C_SCL 22
  #define PIN_HW201 35   // Example Input
  #define PIN_TRIG 26
  #define PIN_ECHO 27
#endif

// ================= OBJECTS =================
Adafruit_BME280 bme;
Adafruit_MPU6050 mpu;

void setup() {
  Serial.begin(115200);
  while (!Serial) delay(10);
  
  Serial.println("\n\n=============================================");
  Serial.println("   NOVASAT 2.0 // SENSOR VALIDATION SYSTEM   ");
  Serial.println("=============================================");
  
  // 1. PIN MODES
  pinMode(PIN_HW201, INPUT);
  pinMode(PIN_TRIG, OUTPUT);
  pinMode(PIN_ECHO, INPUT_PULLUP); // Use Pullup for stability
  
  // 2. I2C SCANNING
  Wire.begin(I2C_SDA, I2C_SCL);
  scanI2C();
  
  // 3. SENSOR INITIALIZATION
  // --- BME280 ---
  bool bme_status = bme.begin(0x76); // Try 0x76 first
  if (!bme_status) {
      bme_status = bme.begin(0x77); // Try 0x77
  }
  Serial.print("BME280 Status: ");
  Serial.println(bme_status ? "ONLINE" : "OFFLINE (Check Wiring/Addr)");
  
  // --- MPU6050 ---
  bool mpu_status = mpu.begin();
  Serial.print("MPU6050 Status: ");
  Serial.println(mpu_status ? "ONLINE" : "OFFLINE (Check Wiring/Addr)");
  
  // Configure MPU for basic reading if online
  if(mpu_status){
    mpu.setAccelerometerRange(MPU6050_RANGE_8_G);
    mpu.setGyroRange(MPU6050_RANGE_500_DEG);
    mpu.setFilterBandwidth(MPU6050_BAND_21_HZ);
  }
  
  Serial.println("=============================================");
  Serial.println("Starting Sensor Loop (1Hz)...");
  delay(2000);
}

void loop() {
  Serial.println("\n--- SENSOR REPORT ---");
  
  // 1. HW-201 (Infrared/Obstacle)
  int hw201_val = digitalRead(PIN_HW201);
  Serial.print("[HW-201] Obstacle: ");
  Serial.println(hw201_val == LOW ? "DETECTED (LOW)" : "CLEAR (HIGH)");
  
  // 2. HC-SR04 (Ultrasonic)
  long duration;
  float distanceCm;
  
  // Clear Trigger
  digitalWrite(PIN_TRIG, LOW);
  delayMicroseconds(2);
  // Trigger Pulse
  digitalWrite(PIN_TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);
  
  // Read Echo
  duration = pulseIn(PIN_ECHO, HIGH, 30000); // 30ms timeout (~5m)
  
  if (duration == 0) {
      Serial.println("[HC-SR04] Distance: TIMEOUT / NO ECHO");
  } else {
      distanceCm = duration * 0.034 / 2;
      Serial.print("[HC-SR04] Distance: ");
      Serial.print(distanceCm);
      Serial.println(" cm");
  }
  
  // 3. BME280
  Serial.print("[BME280] ");
  if (bme.begin(0x76) || bme.begin(0x77)) { // Re-check or just read
      Serial.print("T: "); Serial.print(bme.readTemperature()); Serial.print(" C | ");
      Serial.print("P: "); Serial.print(bme.readPressure() / 100.0F); Serial.print(" hPa | ");
      Serial.print("H: "); Serial.print(bme.readHumidity()); Serial.println(" %");
  } else {
      Serial.println("ERROR");
  }
  
  // 4. MPU6050
  Serial.print("[MPU6050] ");
  if (mpu.begin()) {
      sensors_event_t a, g, temp;
      mpu.getEvent(&a, &g, &temp);
      
      Serial.print("Acc (X,Y,Z): ");
      Serial.print(a.acceleration.x); Serial.print(", ");
      Serial.print(a.acceleration.y); Serial.print(", ");
      Serial.print(a.acceleration.z); Serial.print(" | ");
      
      Serial.print("Gyro (X,Y,Z): ");
      Serial.print(g.gyro.x); Serial.print(", ");
      Serial.print(g.gyro.y); Serial.print(", ");
      Serial.print(g.gyro.z); Serial.println("");
  } else {
       Serial.println("ERROR");
  }
  
  delay(1000);
}

void scanI2C() {
  byte error, address;
  int nDevices = 0;
  Serial.println("Scanning I2C Bus...");
  for(address = 1; address < 127; address++ ) {
    Wire.beginTransmission(address);
    error = Wire.endTransmission();
    if (error == 0) {
      Serial.print("I2C device found at address 0x");
      if (address < 16) Serial.print("0");
      Serial.print(address, HEX);
      Serial.println("  !");
      nDevices++;
    }
  }
  if (nDevices == 0) Serial.println("No I2C devices found\n");
  else Serial.println("I2C Scan Complete.\n");
}
