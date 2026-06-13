/*
    NOVASAT 2.0 - BME280 Validation Script
    Build checks: BME280 Sensor functionality via I2C.
    
    Hardware:
    - ESP32 WROOM-32
    - BME280 (I2C) -> SDA: 21, SCL: 22
    
    Instructions:
    1. Upload this sketch.
    2. Open Serial Monitor (115200 baud).
*/

#include <Wire.h>
#include <Adafruit_Sensor.h>
#include <Adafruit_BME280.h>

// --- CONFIGURATION ---
#define I2C_SDA 21
#define I2C_SCL 22
#define SEALEVELPRESSURE_HPA (1013.25)

Adafruit_BME280 bme; // I2C

void setup() {
  Serial.begin(115200);y
  while(!Serial);    // time to get serial running
  
  Serial.println("\n[NOVASAT] BME280 TEST START");

  // Initialize I2C
  Wire.begin(I2C_SDA, I2C_SCL);
  
  // --- I2C SCANNER ---
  Serial.println("Scanning I2C bus...");
  byte count = 0;
  for (byte i = 1; i < 127; i++) {
    Wire.beginTransmission(i);
    if (Wire.endTransmission() == 0) {
      Serial.print("Found I2C device at 0x");
      Serial.println(i, HEX);
      count++;
    }
  }
  if (count == 0) {
    Serial.println("No I2C devices found! CHECK WIRING.");
  } else {
    Serial.println("I2C Scan Complete.");
  }
  // -------------------

  // Initialize Sensor
  // Try 0x76 first (Common generic modules)
  bool status = bme.begin(0x76, &Wire);  
  if (!status) {
      Serial.println("Could not find BME280 at 0x76, trying 0x77...");
      status = bme.begin(0x77, &Wire);
  }

  if (!status) {
      Serial.println("Could not find a valid BME280 sensor, check wiring, address, sensor ID!");
      Serial.print("SensorID was: 0x"); Serial.println(bme.sensorID(),16);
      Serial.println("        ID of 0xFF probably means a bad address, a BMP 180 or BMP 085");
      Serial.println("        ID of 0x56-0x58 represents a BMP 280,");
      Serial.println("        ID of 0x60 represents a BME 280.");
      Serial.println("        ID of 0x61 represents a BME 680.");
      while (1) delay(10);
  }
  
  Serial.println("-- Default Test --");
  Serial.println("BME280 Found!");
  Serial.println();
}

void loop() { 
  printValues();
  delay(1000);
}

void printValues() {
  Serial.print("Temperature = ");
  Serial.print(bme.readTemperature());
  Serial.println(" *C");

  Serial.print("Pressure = ");
  Serial.print(bme.readPressure() / 100.0F);
  Serial.println(" hPa");

  Serial.print("Approx. Altitude = ");
  Serial.print(bme.readAltitude(SEALEVELPRESSURE_HPA));
  Serial.println(" m");

  Serial.print("Humidity = ");
  Serial.print(bme.readHumidity());
  Serial.println(" %");

  Serial.println();
}
