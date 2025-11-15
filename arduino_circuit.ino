// Arduino Motion Detection Sketch with LED Control

// Pin Definitions
const int GREEN_LED_PIN = 8;  // Green LED for IDLE mode
const int RED_LED_PIN = 9;    // Red LED for RECORDING mode
const int TRIG_PIN = 10;      // Ultrasonic sensor trigger pin
const int ECHO_PIN = 11;      // Ultrasonic sensor echo pin

// Global Variables
long duration;      // Echo pulse duration in microseconds
float distance;     // Calculated distance in centimeters
String command;     // Incoming serial command

void setup() {
  // Initialize serial communication at 9600 baud
  Serial.begin(9600);
  
  // Configure all pin modes
  pinMode(GREEN_LED_PIN, OUTPUT);
  pinMode(RED_LED_PIN, OUTPUT);
  pinMode(TRIG_PIN, OUTPUT);
  pinMode(ECHO_PIN, INPUT);
  
  // Set default state: Green LED ON, Red LED OFF
  digitalWrite(GREEN_LED_PIN, HIGH);
  digitalWrite(RED_LED_PIN, LOW);
}

void loop() {
  // Trigger ultrasonic sensor measurement
  digitalWrite(TRIG_PIN, LOW);
  delayMicroseconds(2);
  digitalWrite(TRIG_PIN, HIGH);
  delayMicroseconds(10);
  digitalWrite(TRIG_PIN, LOW);
  
  // Measure echo pulse and calculate distance
  duration = pulseIn(ECHO_PIN, HIGH);
  distance = (duration / 2) / 29.1;
  
  // Send MOTION alert if distance is less than 100cm
  if (distance < 100) {
    Serial.println("MOTION");
  }
  
  // Check for incoming serial commands
  if (Serial.available() > 0) {
    command = Serial.readStringUntil('\n');
    command.trim();
    
    // Handle RECORDING command: Red LED ON, Green LED OFF
    if (command == "RECORDING") {
      digitalWrite(RED_LED_PIN, HIGH);
      digitalWrite(GREEN_LED_PIN, LOW);
    }
    // Handle IDLE command: Green LED ON, Red LED OFF
    else if (command == "IDLE") {
      digitalWrite(GREEN_LED_PIN, HIGH);
      digitalWrite(RED_LED_PIN, LOW);
    }
  }
  
  // Delay 200ms before next loop iteration
  delay(200);
}
