/*
    NOVASAT 2.0 - HW-201 (IR Obstacle) Validation Script
    Build checks: HW-201 functionality via Digital Input.
    
    Hardware:
    - ESP32 WROOM-32 / ESP32-CAM (Pin 13)
    
    Instructions:
    1. Upload this sketch.
    2. Open Serial Monitor (115200 baud).
    3. Place an object in front of the sensor to test detection.
*/

// --- CONFIGURATION ---
// HW-201 is Digital: LOW = Object Detected, HIGH = Clear
#define PIN_HW201 12  // Using Pin 12 (Digital Input)

void setup() {
  Serial.begin(115200);
  while(!Serial);    // time to get serial running
  
  Serial.println("\n[NOVASAT] HW-201 TEST START");

  // Initialize Pin
  pinMode(PIN_HW201, INPUT);

  Serial.println("HW-201 Pin Initialized (Pin 13).");
  Serial.println("Starting loop check...");
  Serial.println();
}

void loop() { 
  int val = digitalRead(PIN_HW201);
  
  Serial.print("Sensor State: ");
  if (val == LOW) {
      Serial.println("OBJECT DETECTED! (LOW)");
  } else {
      Serial.println("CLEAR (HIGH)");
  }
  
  delay(500);
}
