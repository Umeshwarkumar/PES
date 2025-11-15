# Python Brain - Import Statements

import cv2
import numpy
import tensorflow
import serial
import time
import datetime
import os
import platform

# ====================================================================
# CONFIGURATION
# ====================================================================

# Arduino configuration - Change COM port as needed
# Windows: "COM8", "COM3", etc.
# macOS: "/dev/tty.usbmodem..."
# Linux: "/dev/ttyACM0" or "/dev/ttyUSB0"
arduino_port = "COM8"

# ====================================================================
# LOAD AI MODEL
# ====================================================================

# Load TensorFlow Lite model for person detection
try:
    interpreter = tensorflow.lite.Interpreter(model_path="detect.tflite")
    interpreter.allocate_tensors()
except Exception as e:
    print(f"Error: Failed to load 'detect.tflite'. Make sure the file is in the same folder.")
    print(e)
    exit()

# Load label map for object detection
try:
    with open("labelmap.txt", "r") as f:
        labels = [line.strip() for line in f.readlines()]
except Exception as e:
    print(f"Error: Failed to load 'labelmap.txt'. Make sure the file is in the same folder.")
    print(e)
    exit()

# Get model input and output details
input_details = interpreter.get_input_details()
output_details = interpreter.get_output_details()
input_shape = input_details[0]['shape']

# ====================================================================
# CONNECT TO ARDUINO
# ====================================================================

# Helper function to send commands to Arduino
def send_to_arduino(command):
    if ser: # Check if serial connection exists
        try:
            ser.write((command + '\n').encode())
            print(f"Sent to Arduino: {command}")
        except Exception as e:
            print(f"Error sending to Arduino: {e}")
    else:
        print(f"Not connected to Arduino. Can't send: {command}")

# Connect to Arduino serial port
ser = None # Initialize serial as None
try:
    ser = serial.Serial(arduino_port, 9600, timeout=1)
    time.sleep(2)  # Wait for Arduino to initialize
    send_to_arduino("IDLE")  # Send initial IDLE command
    print(f"Connected to Arduino on {arduino_port}")
except Exception as e:
    print(f"Failed to connect to Arduino on {arduino_port}.")
    print(e)
    print("Program will exit as Arduino connection is required.")
    exit()

# ====================================================================
# INITIALIZE WEBCAM & VIDEO
# ====================================================================

# Start webcam capture
cap = cv2.VideoCapture(0)
if not cap.isOpened():
    print("Error: Could not open webcam.")
    exit()

# Video writer settings
fourcc = cv2.VideoWriter_fourcc(*'XVID')
fps = 20.0
frame_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
frame_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

# ====================================================================
# STATE VARIABLES
# ====================================================================

# Recording state variables
is_recording = False
video_writer = None
last_video_filename = None
light_status = "Unknown" # Store day/night status

# ====================================================================
# MAIN LOOP
# ====================================================================

print("Starting main loop. Press 'q' in the video window to quit.")

while True:
    # Read frame from webcam
    ret, frame = cap.read()
    if not ret:
        print("Failed to read frame from webcam")
        break
    
    # Initialize detection flags for this loop
    motion_detected = False
    person_detected_this_frame = False
    
    # Read all available messages from Arduino
    while ser and ser.in_waiting > 0:
        try:
            line = ser.readline().decode('utf-8').strip()
            
            # Check for LIGHT status
            if "LIGHT:" in line:
                if "LIGHT:Day" in line:
                    light_status = "Day"
                elif "LIGHT:Night" in line:
                    light_status = "Night"
                
            # Separately, check for the MOTION trigger
            elif "MOTION" in line:
                motion_detected = True
                print(f"Smart-Trigger detected: {line}")
                    
        except Exception as e:
            print(f"Error reading from Arduino: {e}")
    
    # Decide to run AI - Run if recording OR motion detected
    run_ai_check = (is_recording == True) or (motion_detected == True)
    
    # Run AI model if check passes
    if run_ai_check:
        # Prepare frame for TFLite model
        resized_frame = cv2.resize(frame, (input_shape[2], input_shape[1])) 
        
        # Normalize input data based on model requirements
        if input_details[0]['dtype'] == numpy.uint8:
            input_data = numpy.expand_dims(resized_frame, axis=0).astype(numpy.uint8)
        else:
            input_data = numpy.expand_dims(resized_frame, axis=0).astype(numpy.float32)
            input_data = (input_data - 127.5) / 127.5  # Normalize to [-1, 1]
        
        # Run inference
        interpreter.set_tensor(input_details[0]['index'], input_data)
        interpreter.invoke()
        
        # Get detection results
        classes = interpreter.get_tensor(output_details[1]['index'])[0]
        scores = interpreter.get_tensor(output_details[2]['index'])[0]
        
        # Check for person detection (class index 0 is typically 'person' in COCO)
        for i in range(len(scores)):
            if scores[i] > 0.5:
                class_id = int(classes[i])
                if class_id == 0:
                    person_detected_this_frame = True
                    print(f"Person detected! Score: {scores[i]:.2f}")
                    break
    
    # ====================================================================
    # MANAGE RECORDING STATE (4 CASES)
    # ====================================================================
    
    # Case 1 (Start): Not recording and person detected - Start recording
    if not is_recording and person_detected_this_frame:
        is_recording = True
        send_to_arduino("RECORDING")
        
        # Save snapshot as .jpg
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        snapshot_filename = f"snapshot_{timestamp}.jpg"
        cv2.imwrite(snapshot_filename, frame)
        print(f"Snapshot saved: {snapshot_filename}")
        
        # Create video writer and store filename
        last_video_filename = f"video_{timestamp}.avi"
        video_writer = cv2.VideoWriter(last_video_filename, fourcc, fps, (frame_width, frame_height))
        video_writer.write(frame) # Write the first frame
        print(f"Started recording: {last_video_filename}")
    
    # Case 2 (Continue): Already recording and person still detected - Continue recording
    elif is_recording and person_detected_this_frame:
        video_writer.write(frame)
        print("Recording frame...")
    
    # Case 3 (Stop & Play): Recording but person no longer detected - Stop and play video
    elif is_recording and not person_detected_this_frame:
        is_recording = False
        video_writer.release()
        video_writer = None # Set writer to None
        send_to_arduino("IDLE")
        print(f"Stopped recording: {last_video_filename}")
        
        # Auto-play the video file based on platform
        try:
            if platform.system() == "Windows":
                os.system(f'start {last_video_filename}')
            elif platform.system() == "Darwin":  # macOS
                os.system(f'open {last_video_filename}')
            elif platform.system() == "Linux":
                os.system(f'xdg-open {last_video_filename}')
            print(f"Playing video: {last_video_filename}")
        except Exception as e:
            print(f"Error auto-playing video: {e}")
    
    # Case 4 (Idle/Ignore): All other conditions
    elif not is_recording:
        if run_ai_check and not person_detected_this_frame:
            print("Motion was not a person. Ignoring.")
        else:
            pass # Idle state - no motion detected, do nothing.
    
    # ====================================================================
    # DISPLAY
    # ====================================================================
    
    # Show webcam feed in window
    display_frame = frame.copy()
    
    # Add status text to frame
    status_text = "RECORDING" if is_recording else "IDLE"
    color = (0, 0, 255) if is_recording else (0, 255, 0)
    cv2.putText(display_frame, status_text, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 1, color, 2)
    
    # Add Day/Night status text to frame (top-right corner)
    light_text = f"Mode: {light_status}"
    light_color = (255, 255, 0) # Cyan color
    # Calculate text width to right-align it
    text_size = cv2.getTextSize(light_text, cv2.FONT_HERSHEY_SIMPLEX, 1, 2)[0]
    text_x = frame_width - text_size[0] - 10 # 10px padding from edge
    cv2.putText(display_frame, light_text, (text_x, 30), cv2.FONT_HERSHEY_SIMPLEX, 1, light_color, 2)
    
    cv2.imshow('AuraNet Security - Press "q" to quit', display_frame)
    
    # ====================================================================
    # CLEANUP
    # ====================================================================
    
    # Check for 'q' key to quit
    if cv2.waitKey(1) & 0xFF == ord('q'):
        print("Quitting...")
        break

# Release all resources
cap.release()
if video_writer is not None:
    video_writer.release()
cv2.destroyAllWindows()
send_to_arduino("IDLE")  # Send final IDLE command
if ser:
    ser.close()
print("Program ended.")