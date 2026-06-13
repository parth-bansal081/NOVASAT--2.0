/*
    NOVASAT 2.0 - HC-SR04 Validation Script
    Build checks: HC-SR04 Ultrasonic Sensor functionality.
    
    Hardware:
    - ESP32 WROOM-32
    - HC-SR04 -> TRIG: 26, ECHO: 27
    
    Instructions:
    1. Upload this sketch.
    2. Open Serial Monitor (115200 baud).
*/

// --- CONFIGURATION ---
#define TRIG_PIN 26
#define ECHO_PIN 27

void setup() {
  Serial.begin(115200);
  while(!Serial);    // time to get serial running
  
  Serial.println("\n[NOVASAT] HC-SR04 TEST START");

  // Initialize Pins
  pinMode(TRIG_PIN, OUTPUT);
  pinMode(ECHO_PIN, INPUT);

  Serial.println("HC-SR04 Pins Initialized.");
  Serial.println("Starting measurement loop...");
  Serial.println();
}

void loop() { 
  printDistance();
  delay(1000);
}

void printDistance() {
  // Clear Trigger
  digitalWrite(TRIG_PIN, LOW);
  delayMicroseconds(2);
  
  // Trigger Pulse
  digitalWrite(TRIG_PIN, HIGH);
  delayMicroseconds(10);
  digitalWrite(TRIG_PIN, LOW);
  
  // Read Echo
  long duration = pulseIn(ECHO_PIN, HIGH, 30000); // 30ms timeout (~5m)
  
  if (duration == 0) {
    Serial.println("Distance: TIMEOUT (No Echo)");
  } else {
    // Calculate distance in cm
    // Speed of sound = 343 m/s = 0.0343 cm/us
    // Distance = (Duration * Speed) / 2
    float distanceCm = duration * 0.0343 / 2;
    
    Serial.print("Distance = ");
    Serial.print(distanceCm);
    Serial.println(" cm");
  }
}
