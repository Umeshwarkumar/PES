"""
Smart Camera System - Main Orchestrator
========================================
This is the main entry point for the multi-threaded smart camera system.
It initializes all shared resources and starts the three threads:
1. Camera Thread (Honeypot) - Handles OpenCV, Arduino, AI detection
2. Worker Thread - Handles file hashing, S3 uploads
3. Flask Thread (Dashboard) - Handles web interface
"""

import threading
import queue
import serial
import time
import os

# Import configuration
import config

# Import thread functions
from camera_loop import run_camera_logic
from worker import run_worker_logic
from web_portal import create_flask_app, run_flask_server

# ====================================================================
# GLOBAL SHARED DATA
# ====================================================================

# Thread-safe lock for frame access
frame_lock = threading.Lock()

# Inter-thread communication queues
work_queue = queue.Queue(maxsize=config.CAPTURE_QUEUE_SIZE)  # Camera -> Worker
log_queue = queue.Queue(maxsize=config.UPLOAD_QUEUE_SIZE)    # Worker -> Web Portal

# Shared logs (thread-safe lists)
motion_log = []           # All motion detection events
failed_login_log = []     # Failed login attempts
honeytrap_log = []        # Honeytrap access attempts

# Shared global variables
global_vars = {
    'output_frame': None,
    'is_recording': False,
    'light_status': 'Unknown'
}

# Arduino serial connection
ser = None

# ====================================================================
# MAIN PROGRAM
# ====================================================================

if __name__ == '__main__':
    print("=" * 70)
    print(" " * 15 + "SMART CAMERA SYSTEM - STARTING")
    print("=" * 70)
    print()
    
    # ================================================================
    # STEP 1: CREATE DIRECTORIES
    # ================================================================
    
    print("Step 1: Creating directories...")
    
    if config.AUTO_CREATE_DIRS:
        os.makedirs(config.CAPTURES_DIR, exist_ok=True)
        print(f"  ✓ Created: {config.CAPTURES_DIR}")
        
        os.makedirs(config.CLIPS_DIR, exist_ok=True)
        print(f"  ✓ Created: {config.CLIPS_DIR}")
        
        os.makedirs(config.TEMPLATES_DIR, exist_ok=True)
        print(f"  ✓ Created: {config.TEMPLATES_DIR}")
    
    print()
    
    # ================================================================
    # STEP 2: CREATE HONEYTRAP FILES
    # ================================================================
    
    print("Step 2: Creating honeytrap files...")
    
    if config.ENABLE_HONEYTRAP:
        for honeytrap_file in config.HONEYTRAP_FILES:
            honeytrap_path = os.path.join(config.CLIPS_DIR, honeytrap_file)
            
            # Create empty decoy file if it doesn't exist
            if not os.path.exists(honeytrap_path):
                try:
                    with open(honeytrap_path, 'w') as f:
                        f.write("# HONEYTRAP DECOY FILE - DO NOT DELETE\n")
                        f.write(f"# This file is monitored for security purposes.\n")
                        f.write(f"# Created: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
                    print(f"  🍯 Created honeytrap: {honeytrap_file}")
                except Exception as e:
                    print(f"  ✗ Error creating {honeytrap_file}: {e}")
            else:
                print(f"  ✓ Honeytrap exists: {honeytrap_file}")
    else:
        print("  ⊘ Honeytrap disabled in config")
    
    print()
    
    # ================================================================
    # STEP 3: CONNECT TO ARDUINO
    # ================================================================
    
    print("Step 3: Connecting to Arduino...")
    
    try:
        ser = serial.Serial(config.ARDUINO_PORT, config.BAUD_RATE, timeout=1)
        time.sleep(2)  # Wait for Arduino to initialize
        
        # Send initial IDLE command
        ser.write(("IDLE\n").encode())
        
        print(f"  ✓ Connected to Arduino on {config.ARDUINO_PORT} at {config.BAUD_RATE} baud")
        
    except Exception as e:
        print(f"  ✗ Failed to connect to Arduino: {e}")
        print(f"  ⚠ Continuing without Arduino (camera-only mode)")
        ser = None
    
    print()
    
    # ================================================================
    # STEP 4: CREATE FLASK APP
    # ================================================================
    
    print("Step 4: Creating Flask web application...")
    
    flask_app = create_flask_app(
        lock=frame_lock,
        g_vars=global_vars,
        l_queue=log_queue,
        m_log=motion_log,
        f_log=failed_login_log,
        h_log=honeytrap_log
    )
    
    print(f"  ✓ Flask app created")
    print(f"  ℹ Web portal URL: http://localhost:{config.FLASK_PORT}")
    print(f"  ℹ Login: {config.ADMIN_USER} / {config.ADMIN_PASS}")
    
    print()
    
    # ================================================================
    # STEP 5: START FLASK THREAD (Daemon)
    # ================================================================
    
    print("Step 5: Starting Flask web server thread...")
    
    flask_thread = threading.Thread(
        target=run_flask_server,
        args=(flask_app,),
        name="FlaskThread",
        daemon=True
    )
    
    flask_thread.start()
    print(f"  ✓ Flask thread started (Thread ID: {flask_thread.ident})")
    
    print()
    
    # ================================================================
    # STEP 6: START WORKER THREAD (Daemon)
    # ================================================================
    
    print("Step 6: Starting worker thread...")
    
    worker_thread = threading.Thread(
        target=run_worker_logic,
        args=(work_queue, log_queue),
        name="WorkerThread",
        daemon=True
    )
    
    worker_thread.start()
    print(f"  ✓ Worker thread started (Thread ID: {worker_thread.ident})")
    
    print()
    
    # ================================================================
    # STEP 7: START CAMERA THREAD (Main Thread)
    # ================================================================
    
    print("Step 7: Starting camera loop in main thread...")
    print()
    print("=" * 70)
    print(" " * 20 + "SYSTEM READY")
    print("=" * 70)
    print()
    print("📹 Camera: Running")
    print("🔧 Worker: Running")
    print("🌐 Web Portal: Running")
    print()
    print(f"👉 Open your browser: http://localhost:{config.FLASK_PORT}")
    print("👉 Press Ctrl+C to stop")
    print()
    print("=" * 70)
    print()
    
    # Small delay to let Flask start
    time.sleep(2)
    
    # Run camera loop in main thread (blocking)
    try:
        run_camera_logic(
            global_vars=global_vars,
            frame_lock=frame_lock,
            serial_conn=ser,
            job_queue=work_queue
        )
    except KeyboardInterrupt:
        print()
        print("=" * 70)
        print(" " * 20 + "SHUTTING DOWN")
        print("=" * 70)
        print()
        print("Stopping camera loop...")
        
        # Send shutdown signals to queues
        work_queue.put(None)
        
        print("Closing Arduino connection...")
        if ser:
            try:
                ser.write(("IDLE\n").encode())
                ser.close()
            except:
                pass
        
        print("System stopped.")
        print()
        
    except Exception as e:
        print()
        print("=" * 70)
        print(" " * 25 + "ERROR")
        print("=" * 70)
        print(f"Critical error in camera loop: {e}")
        print()
        
        # Cleanup
        if ser:
            try:
                ser.close()
            except:
                pass
