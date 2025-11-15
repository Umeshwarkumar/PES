"""
Camera Loop - Main Camera Thread ("Honeypot")
==============================================
This module handles the camera, Arduino, and AI detection logic.
It runs in a separate thread and communicates via queues and shared variables.
"""

import cv2
import numpy
import tensorflow
import time
import datetime
import os
import platform
import queue

# Import configuration
import config

# ====================================================================
# MAIN CAMERA FUNCTION
# ====================================================================

def run_camera_logic(global_vars, frame_lock, serial_conn, job_queue):
    """
    Main camera thread function - The "Honeypot"
    
    Args:
        global_vars (dict): Shared variables between threads
        frame_lock (threading.Lock): Lock for thread-safe frame access
        serial_conn: Arduino serial connection object
        job_queue (queue.Queue): Queue to send work orders to worker thread
    """
    print("=" * 60)
    print("Camera thread initializing...")
    print("=" * 60)
    
    # ====================================================================
    # SETUP: CREATE DIRECTORIES
    # ====================================================================
    
    if config.AUTO_CREATE_DIRS:
        os.makedirs(config.CAPTURES_DIR, exist_ok=True)
        os.makedirs(config.CLIPS_DIR, exist_ok=True)
        print(f"Created directories: {config.CAPTURES_DIR}, {config.CLIPS_DIR}")
    
    # ====================================================================
    # SETUP: LOAD AI MODEL
    # ====================================================================
    
    print("Loading AI model...")
    try:
        interpreter = tensorflow.lite.Interpreter(model_path=config.MODEL_PATH)
        interpreter.allocate_tensors()
        print(f"AI model loaded: {config.MODEL_PATH}")
    except Exception as e:
        print(f"CRITICAL: Failed to load AI model: {e}")
        return
    
    try:
        with open(config.LABEL_PATH, "r") as f:
            labels = [line.strip() for line in f.readlines()]
        print(f"Labels loaded: {config.LABEL_PATH} ({len(labels)} classes)")
    except Exception as e:
        print(f"CRITICAL: Failed to load labels: {e}")
        return
    
    # Get model input/output details
    input_details = interpreter.get_input_details()
    output_details = interpreter.get_output_details()
    input_shape = input_details[0]['shape']
    print(f"Model input shape: {input_shape}")
    
    # ====================================================================
    # SETUP: INITIALIZE WEBCAM
    # ====================================================================
    
    print(f"Starting webcam (index {config.CAMERA_INDEX})...")
    cap = cv2.VideoCapture(config.CAMERA_INDEX)
    
    if not cap.isOpened():
        print("CRITICAL: Failed to open webcam")
        return
    
    # Get camera properties
    frame_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    frame_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    print(f"Webcam resolution: {frame_width}x{frame_height}")
    
    # Video writer settings
    fourcc = cv2.VideoWriter_fourcc(*config.VIDEO_CODEC)
    fps = config.VIDEO_FPS
    
    # ====================================================================
    # STATE VARIABLES
    # ====================================================================
    
    video_writer = None
    last_video_filename = None
    last_snapshot_filename = None
    current_threat_score = 0
    
    print("=" * 60)
    print("Camera loop started. System ready!")
    print("=" * 60)
    
    # ====================================================================
    # MAIN LOOP
    # ====================================================================
    
    while True:
        # Read frame from webcam
        ret, frame = cap.read()
        if not ret:
            print("ERROR: Failed to read frame from webcam")
            break
        
        # Initialize detection flags
        motion_detected = False
        person_detected_this_frame = False
        
        # ================================================================
        # READ ARDUINO DATA
        # ================================================================
        
        if serial_conn and serial_conn.in_waiting > 0:
            try:
                line = serial_conn.readline().decode('utf-8').strip()
                
                # Check for light status update
                if "LIGHT:" in line:
                    light_status = line.split("LIGHT:")[1].strip()
                    global_vars['light_status'] = light_status
                    print(f"Light status update: {light_status}")
                
                # Check for motion trigger with threat scoring
                if "MOTION" in line:
                    motion_detected = True
                    print(f"Motion detected: {line}")
                    
                    # Threat Scoring based on light condition
                    if "MOTION_NIGHT" in line:
                        current_threat_score = 10
                        print("THREAT SCORE: 10 (Night motion - HIGH RISK)")
                    elif "MOTION_DAY" in line:
                        current_threat_score = 1
                        print("THREAT SCORE: 1 (Day motion - Low risk)")
                    else:
                        # Generic MOTION trigger
                        current_threat_score = 5
                        print("THREAT SCORE: 5 (Motion detected)")
                        
            except Exception as e:
                print(f"Error reading from Arduino: {e}")
        
        # ================================================================
        # AI DETECTION LOGIC
        # ================================================================
        
        # Decide to run AI - Run if recording OR motion detected
        run_ai_check = global_vars['is_recording'] or motion_detected
        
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
            boxes = interpreter.get_tensor(output_details[0]['index'])[0]
            classes = interpreter.get_tensor(output_details[1]['index'])[0]
            scores = interpreter.get_tensor(output_details[2]['index'])[0]
            
            # Check for person detection
            for i in range(len(scores)):
                if scores[i] > config.DETECTION_THRESHOLD:
                    class_id = int(classes[i])
                    if class_id == 0 or (class_id < len(labels) and config.TARGET_CLASS in labels[class_id].lower()):
                        person_detected_this_frame = True
                        print(f"Person detected! Score: {scores[i]:.2f}")
                        break
        
        # ================================================================
        # MANAGE RECORDING STATE (4 CASES)
        # ================================================================
        
        # Case 1 (Start): Not recording and person detected - Start recording
        if not global_vars['is_recording'] and person_detected_this_frame:
            global_vars['is_recording'] = True
            
            # Send RECORDING command to Arduino
            if serial_conn:
                try:
                    serial_conn.write(("RECORDING" + '\n').encode())
                except Exception as e:
                    print(f"Error sending to Arduino: {e}")
            
            # Generate timestamp
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            
            # Save snapshot to CAPTURES_DIR
            last_snapshot_filename = f"{config.CAPTURES_DIR}/snapshot_{timestamp}.jpg"
            cv2.imwrite(last_snapshot_filename, frame)
            print(f"Snapshot saved: {last_snapshot_filename}")
            
            # Create video writer and save to CLIPS_DIR
            last_video_filename = f"{config.CLIPS_DIR}/video_{timestamp}.avi"
            video_writer = cv2.VideoWriter(
                last_video_filename, 
                fourcc, 
                fps, 
                (frame_width, frame_height)
            )
            print(f"Started recording: {last_video_filename}")
            print(f"Threat Score: {current_threat_score}")
        
        # Case 2 (Continue): Already recording and person still detected - Continue recording
        elif global_vars['is_recording'] and person_detected_this_frame:
            if video_writer:
                video_writer.write(frame)
        
        # Case 3 (Stop): Recording but person no longer detected - Stop and queue work
        elif global_vars['is_recording'] and not person_detected_this_frame:
            global_vars['is_recording'] = False
            
            # Release video writer
            if video_writer:
                video_writer.release()
                video_writer = None
            
            # Send IDLE command to Arduino
            if serial_conn:
                try:
                    serial_conn.write(("IDLE" + '\n').encode())
                except Exception as e:
                    print(f"Error sending to Arduino: {e}")
            
            print(f"Stopped recording: {last_video_filename}")
            
            # ============================================================
            # CREATE WORK ORDER FOR WORKER THREAD
            # ============================================================
            
            work_order = {
                'timestamp': datetime.datetime.now().strftime("%Y%m%d_%H%M%S"),
                'snapshot_file': last_snapshot_filename,
                'video_file': last_video_filename,
                'light_status': global_vars.get('light_status', 'Unknown'),
                'threat_score': current_threat_score
            }
            
            # Put work order on job queue for worker thread
            try:
                job_queue.put(work_order)
                print(f"Work order queued for processing: {work_order['timestamp']}")
            except Exception as e:
                print(f"Error queuing work order: {e}")
            
            # ============================================================
            # LOCAL AUTO-PLAYBACK (Optional)
            # ============================================================
            
            # Uncomment if you want local video playback
            # if platform.system() == "Windows":
            #     os.system(f'start {last_video_filename}')
            # elif platform.system() == "Darwin":
            #     os.system(f'open {last_video_filename}')
            # elif platform.system() == "Linux":
            #     os.system(f'xdg-open {last_video_filename}')
        
        # Case 4 (Idle): All other conditions - Do nothing
        else:
            pass
        
        # ================================================================
        # UPDATE DISPLAY FRAME (Thread-Safe)
        # ================================================================
        
        display_frame = frame.copy()
        
        # Add status text overlay
        status_text = "RECORDING" if global_vars['is_recording'] else "IDLE"
        color = (0, 0, 255) if global_vars['is_recording'] else (0, 255, 0)
        cv2.putText(
            display_frame, 
            status_text, 
            (10, 30), 
            cv2.FONT_HERSHEY_SIMPLEX, 
            1, 
            color, 
            2
        )
        
        # Add light status if available
        if global_vars.get('light_status', 'Unknown') != "Unknown":
            cv2.putText(
                display_frame, 
                f"Light: {global_vars['light_status']}", 
                (10, 70), 
                cv2.FONT_HERSHEY_SIMPLEX, 
                0.7, 
                (255, 255, 255), 
                2
            )
        
        # Add threat score if recording
        if global_vars['is_recording'] and current_threat_score > 0:
            threat_color = (0, 0, 255) if current_threat_score >= 8 else (0, 165, 255)
            cv2.putText(
                display_frame, 
                f"Threat: {current_threat_score}/10", 
                (10, 110), 
                cv2.FONT_HERSHEY_SIMPLEX, 
                0.7, 
                threat_color, 
                2
            )
        
        # Update global output frame (thread-safe)
        with frame_lock:
            global_vars['output_frame'] = display_frame.copy()
    
    # ====================================================================
    # CLEANUP
    # ====================================================================
    
    print("Camera loop shutting down...")
    
    cap.release()
    
    if video_writer is not None:
        video_writer.release()
    
    if serial_conn:
        try:
            serial_conn.write(("IDLE" + '\n').encode())
            serial_conn.close()
        except:
            pass
    
    print("Camera thread stopped")


# ====================================================================
# STANDALONE TESTING
# ====================================================================

if __name__ == '__main__':
    """
    Test the camera module standalone (without full threading)
    """
    print("=" * 60)
    print("Camera Module - Standalone Test")
    print("=" * 60)
    print("Note: This module is designed to run in a thread.")
    print("For full testing, run the main app.py file.")
    print("=" * 60)
