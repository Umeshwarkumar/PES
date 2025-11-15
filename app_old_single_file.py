# Smart Camera Project - Flask Web Server + OpenCV/Arduino
# Single file implementation with threading

import cv2
import numpy
import tensorflow
import serial
import time
import datetime
import os
import platform
import threading
from flask import Flask, render_template_string, Response, redirect, url_for, request, session, jsonify

# ====================================================================
# GLOBAL CONFIGURATION
# ====================================================================

arduino_port = "COM8"  # Change as needed

# ====================================================================
# THREAD-SAFE GLOBAL VARIABLES
# ====================================================================

# Thread lock for frame sharing
frame_lock = threading.Lock()

# Shared data between threads
output_frame = None
is_recording = False
light_status = "Unknown"
motion_log = []
ser = None

# ====================================================================
# FLASK APP SETUP
# ====================================================================

app = Flask(__name__)
app.secret_key = "smart_camera_secret_key_2025"  # For session management

# ====================================================================
# HTML TEMPLATES (Embedded)
# ====================================================================

LOGIN_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>Smart Camera - Login</title>
    <style>
        body {
            font-family: Arial, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            display: flex;
            justify-content: center;
            align-items: center;
            height: 100vh;
            margin: 0;
        }
        .login-box {
            background: white;
            padding: 40px;
            border-radius: 10px;
            box-shadow: 0 10px 25px rgba(0,0,0,0.2);
            width: 300px;
        }
        h2 {
            text-align: center;
            color: #333;
            margin-bottom: 30px;
        }
        input {
            width: 100%;
            padding: 12px;
            margin: 10px 0;
            border: 1px solid #ddd;
            border-radius: 5px;
            box-sizing: border-box;
        }
        button {
            width: 100%;
            padding: 12px;
            background: #667eea;
            color: white;
            border: none;
            border-radius: 5px;
            cursor: pointer;
            font-size: 16px;
            margin-top: 10px;
        }
        button:hover {
            background: #5568d3;
        }
        .error {
            color: red;
            text-align: center;
            margin-top: 10px;
        }
    </style>
</head>
<body>
    <div class="login-box">
        <h2>🎥 Smart Camera Login</h2>
        <form method="POST">
            <input type="text" name="username" placeholder="Username" required>
            <input type="password" name="password" placeholder="Password" required>
            <button type="submit">Login</button>
        </form>
        {% if error %}
        <p class="error">{{ error }}</p>
        {% endif %}
    </div>
</body>
</html>
"""

DASHBOARD_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>Smart Camera - Dashboard</title>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background: #f5f5f5;
        }
        .navbar {
            background: #2c3e50;
            color: white;
            padding: 15px 30px;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }
        .navbar h1 {
            font-size: 24px;
        }
        .navbar a {
            color: white;
            text-decoration: none;
            margin-left: 20px;
            padding: 8px 15px;
            border-radius: 5px;
            transition: background 0.3s;
        }
        .navbar a:hover {
            background: #34495e;
        }
        .container {
            max-width: 1200px;
            margin: 30px auto;
            padding: 0 20px;
        }
        .status-bar {
            background: white;
            padding: 20px;
            border-radius: 10px;
            box-shadow: 0 2px 5px rgba(0,0,0,0.1);
            margin-bottom: 30px;
            display: flex;
            justify-content: space-around;
            align-items: center;
        }
        .status-item {
            text-align: center;
        }
        .status-label {
            font-size: 14px;
            color: #7f8c8d;
            margin-bottom: 5px;
        }
        .status-value {
            font-size: 20px;
            font-weight: bold;
            color: #2c3e50;
        }
        .recording-indicator {
            width: 20px;
            height: 20px;
            border-radius: 50%;
            display: inline-block;
            margin-left: 10px;
            background: #95a5a6;
        }
        .recording-indicator.active {
            background: #e74c3c;
            animation: pulse 1.5s infinite;
        }
        @keyframes pulse {
            0%, 100% { opacity: 1; }
            50% { opacity: 0.5; }
        }
        .video-container {
            background: white;
            padding: 20px;
            border-radius: 10px;
            box-shadow: 0 2px 5px rgba(0,0,0,0.1);
        }
        .video-container h2 {
            margin-bottom: 15px;
            color: #2c3e50;
        }
        .video-container img {
            width: 100%;
            border-radius: 8px;
            background: #000;
        }
    </style>
</head>
<body>
    <div class="navbar">
        <h1>🎥 Smart Camera Dashboard</h1>
        <div>
            <a href="/">Dashboard</a>
            <a href="/logs">Motion Logs</a>
            <a href="/videos">Videos</a>
            <a href="/logout">Logout</a>
        </div>
    </div>
    
    <div class="container">
        <div class="status-bar">
            <div class="status-item">
                <div class="status-label">Recording Status</div>
                <div class="status-value">
                    <span id="recording-status">IDLE</span>
                    <span class="recording-indicator" id="recording-light"></span>
                </div>
            </div>
            <div class="status-item">
                <div class="status-label">Light Condition</div>
                <div class="status-value" id="light-status">Unknown</div>
            </div>
            <div class="status-item">
                <div class="status-label">System</div>
                <div class="status-value" style="color: #27ae60;">Online</div>
            </div>
        </div>
        
        <div class="video-container">
            <h2>📹 Live Footage</h2>
            <img src="/video_feed" alt="Live Camera Feed">
        </div>
    </div>
    
    <script>
        // Update status every 2 seconds
        setInterval(function() {
            fetch('/status')
                .then(response => response.json())
                .then(data => {
                    // Update recording status
                    const recordingStatus = document.getElementById('recording-status');
                    const recordingLight = document.getElementById('recording-light');
                    
                    if (data.is_recording) {
                        recordingStatus.textContent = 'RECORDING';
                        recordingStatus.style.color = '#e74c3c';
                        recordingLight.classList.add('active');
                    } else {
                        recordingStatus.textContent = 'IDLE';
                        recordingStatus.style.color = '#27ae60';
                        recordingLight.classList.remove('active');
                    }
                    
                    // Update light status
                    document.getElementById('light-status').textContent = data.light_status;
                });
        }, 2000);
    </script>
</body>
</html>
"""

LOGS_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>Smart Camera - Motion Logs</title>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background: #f5f5f5;
        }
        .navbar {
            background: #2c3e50;
            color: white;
            padding: 15px 30px;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }
        .navbar h1 {
            font-size: 24px;
        }
        .navbar a {
            color: white;
            text-decoration: none;
            margin-left: 20px;
            padding: 8px 15px;
            border-radius: 5px;
            transition: background 0.3s;
        }
        .navbar a:hover {
            background: #34495e;
        }
        .container {
            max-width: 1200px;
            margin: 30px auto;
            padding: 0 20px;
        }
        .logs-container {
            background: white;
            padding: 20px;
            border-radius: 10px;
            box-shadow: 0 2px 5px rgba(0,0,0,0.1);
        }
        h2 {
            margin-bottom: 20px;
            color: #2c3e50;
        }
        table {
            width: 100%;
            border-collapse: collapse;
        }
        th, td {
            padding: 12px;
            text-align: left;
            border-bottom: 1px solid #ddd;
        }
        th {
            background: #34495e;
            color: white;
        }
        tr:hover {
            background: #f5f5f5;
        }
        .snapshot-thumb {
            width: 150px;
            height: auto;
            border-radius: 5px;
            cursor: pointer;
            transition: transform 0.2s;
        }
        .snapshot-thumb:hover {
            transform: scale(1.1);
        }
        .no-logs {
            text-align: center;
            padding: 40px;
            color: #7f8c8d;
        }
    </style>
</head>
<body>
    <div class="navbar">
        <h1>🎥 Smart Camera - Motion Logs</h1>
        <div>
            <a href="/">Dashboard</a>
            <a href="/logs">Motion Logs</a>
            <a href="/videos">Videos</a>
            <a href="/logout">Logout</a>
        </div>
    </div>
    
    <div class="container">
        <div class="logs-container">
            <h2>📋 Motion Detection Log</h2>
            {% if logs %}
            <table>
                <thead>
                    <tr>
                        <th>#</th>
                        <th>Timestamp</th>
                        <th>Snapshot</th>
                    </tr>
                </thead>
                <tbody>
                    {% for log in logs %}
                    <tr>
                        <td>{{ loop.index }}</td>
                        <td>{{ log.timestamp }}</td>
                        <td>
                            <a href="/{{ log.snapshot_file }}" target="_blank">
                                <img src="/{{ log.snapshot_file }}" class="snapshot-thumb" alt="Snapshot">
                            </a>
                        </td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>
            {% else %}
            <div class="no-logs">
                <p>No motion events recorded yet.</p>
            </div>
            {% endif %}
        </div>
    </div>
</body>
</html>
"""

VIDEOS_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>Smart Camera - Videos</title>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background: #f5f5f5;
        }
        .navbar {
            background: #2c3e50;
            color: white;
            padding: 15px 30px;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }
        .navbar h1 {
            font-size: 24px;
        }
        .navbar a {
            color: white;
            text-decoration: none;
            margin-left: 20px;
            padding: 8px 15px;
            border-radius: 5px;
            transition: background 0.3s;
        }
        .navbar a:hover {
            background: #34495e;
        }
        .container {
            max-width: 1200px;
            margin: 30px auto;
            padding: 0 20px;
        }
        .videos-container {
            background: white;
            padding: 20px;
            border-radius: 10px;
            box-shadow: 0 2px 5px rgba(0,0,0,0.1);
        }
        h2 {
            margin-bottom: 20px;
            color: #2c3e50;
        }
        .video-list {
            list-style: none;
        }
        .video-item {
            padding: 15px;
            border-bottom: 1px solid #ddd;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }
        .video-item:hover {
            background: #f5f5f5;
        }
        .video-name {
            font-size: 16px;
            color: #2c3e50;
        }
        .download-btn {
            background: #3498db;
            color: white;
            padding: 8px 20px;
            border-radius: 5px;
            text-decoration: none;
            transition: background 0.3s;
        }
        .download-btn:hover {
            background: #2980b9;
        }
        .no-videos {
            text-align: center;
            padding: 40px;
            color: #7f8c8d;
        }
    </style>
</head>
<body>
    <div class="navbar">
        <h1>🎥 Smart Camera - Recorded Videos</h1>
        <div>
            <a href="/">Dashboard</a>
            <a href="/logs">Motion Logs</a>
            <a href="/videos">Videos</a>
            <a href="/logout">Logout</a>
        </div>
    </div>
    
    <div class="container">
        <div class="videos-container">
            <h2>🎬 Recorded Videos</h2>
            {% if videos %}
            <ul class="video-list">
                {% for video in videos %}
                <li class="video-item">
                    <span class="video-name">📹 {{ video }}</span>
                    <a href="/static/{{ video }}" download class="download-btn">Download</a>
                </li>
                {% endfor %}
            </ul>
            {% else %}
            <div class="no-videos">
                <p>No recorded videos yet.</p>
            </div>
            {% endif %}
        </div>
    </div>
</body>
</html>
"""

# ====================================================================
# FLASK ROUTES
# ====================================================================

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        # Hardcoded credentials
        if username == 'admin' and password == 'pass':
            session['user'] = username
            return redirect(url_for('dashboard'))
        else:
            return render_template_string(LOGIN_HTML, error="Invalid credentials")
    
    return render_template_string(LOGIN_HTML)

@app.route('/logout')
def logout():
    session.pop('user', None)
    return redirect(url_for('login'))

@app.route('/')
def dashboard():
    # Protected route
    if 'user' not in session:
        return redirect(url_for('login'))
    
    return render_template_string(DASHBOARD_HTML)

@app.route('/video_feed')
def video_feed():
    """Video streaming route"""
    def generate():
        global output_frame, frame_lock
        
        while True:
            # Acquire lock and get frame
            with frame_lock:
                if output_frame is None:
                    continue
                
                # Encode frame as JPEG
                (flag, encoded_image) = cv2.imencode(".jpg", output_frame)
                
                if not flag:
                    continue
            
            # Yield frame in multipart format
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + 
                   bytearray(encoded_image) + b'\r\n')
            
            time.sleep(0.05)  # ~20 FPS
    
    return Response(generate(), mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/status')
def status():
    """API endpoint for status updates"""
    global is_recording, light_status
    
    return jsonify({
        'is_recording': is_recording,
        'light_status': light_status
    })

@app.route('/logs')
def logs():
    """Motion logs page"""
    if 'user' not in session:
        return redirect(url_for('login'))
    
    global motion_log
    return render_template_string(LOGS_HTML, logs=motion_log)

@app.route('/videos')
def videos():
    """Videos page"""
    if 'user' not in session:
        return redirect(url_for('login'))
    
    # Get all video files from static folder
    video_files = []
    if os.path.exists('static'):
        video_files = [f for f in os.listdir('static') if f.startswith('video_') and f.endswith('.avi')]
        video_files.sort(reverse=True)  # Most recent first
    
    return render_template_string(VIDEOS_HTML, videos=video_files)

# ====================================================================
# CAMERA/ARDUINO LOGIC (Main Thread)
# ====================================================================

def run_camera_loop():
    """Main camera and Arduino processing loop"""
    global output_frame, frame_lock, is_recording, light_status, motion_log, ser
    
    print("Initializing camera system...")
    
    # Create static folder
    os.makedirs("static", exist_ok=True)
    
    # Load AI Model
    print("Loading AI model...")
    interpreter = tensorflow.lite.Interpreter(model_path="detect.tflite")
    interpreter.allocate_tensors()
    
    with open("labelmap.txt", "r") as f:
        labels = [line.strip() for line in f.readlines()]
    
    input_details = interpreter.get_input_details()
    output_details = interpreter.get_output_details()
    input_shape = input_details[0]['shape']
    
    # Connect to Arduino
    print(f"Connecting to Arduino on {arduino_port}...")
    try:
        ser = serial.Serial(arduino_port, 9600, timeout=1)
        time.sleep(2)
        ser.write(("IDLE" + '\n').encode())
        print(f"Connected to Arduino on {arduino_port}")
    except Exception as e:
        print(f"Failed to connect to Arduino: {e}")
        print("Continuing without Arduino...")
        ser = None
    
    # Initialize Webcam
    print("Starting webcam...")
    cap = cv2.VideoCapture(0)
    
    # Video writer settings
    fourcc = cv2.VideoWriter_fourcc(*'XVID')
    fps = 20.0
    frame_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    frame_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    
    # State variables
    video_writer = None
    last_video_filename = None
    
    print("Camera loop started. System ready!")
    
    while True:
        # Read frame from webcam
        ret, frame = cap.read()
        if not ret:
            print("Failed to read frame from webcam")
            break
        
        # Initialize detection flags
        motion_detected = False
        person_detected_this_frame = False
        
        # Read trigger from Arduino
        if ser and ser.in_waiting > 0:
            line = ser.readline().decode('utf-8').strip()
            
            # Check for light status
            if "LIGHT:" in line:
                light_status = line.split("LIGHT:")[1].strip()
                print(f"Light status: {light_status}")
            
            # Check for motion trigger
            if "MOTION" in line:
                motion_detected = True
                print(f"Smart-Trigger detected: {line}")
        
        # Decide to run AI
        run_ai_check = is_recording or motion_detected
        
        # Run AI model if check passes
        if run_ai_check:
            # Prepare frame for TFLite model
            resized_frame = cv2.resize(frame, (input_shape[2], input_shape[1]))
            
            # Normalize input data
            if input_details[0]['dtype'] == numpy.uint8:
                input_data = numpy.expand_dims(resized_frame, axis=0).astype(numpy.uint8)
            else:
                input_data = numpy.expand_dims(resized_frame, axis=0).astype(numpy.float32)
                input_data = (input_data - 127.5) / 127.5
            
            # Run inference
            interpreter.set_tensor(input_details[0]['index'], input_data)
            interpreter.invoke()
            
            # Get detection results
            boxes = interpreter.get_tensor(output_details[0]['index'])[0]
            classes = interpreter.get_tensor(output_details[1]['index'])[0]
            scores = interpreter.get_tensor(output_details[2]['index'])[0]
            
            # Check for person detection
            for i in range(len(scores)):
                if scores[i] > 0.5:
                    class_id = int(classes[i])
                    if class_id == 0 or (class_id < len(labels) and 'person' in labels[class_id].lower()):
                        person_detected_this_frame = True
                        print(f"Person detected! Score: {scores[i]:.2f}")
                        break
        
        # ================================================================
        # MANAGE RECORDING STATE (4 CASES)
        # ================================================================
        
        # Case 1 (Start): Not recording and person detected
        if not is_recording and person_detected_this_frame:
            is_recording = True
            if ser:
                ser.write(("RECORDING" + '\n').encode())
            
            # Save snapshot
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            snapshot_filename = f"static/snapshot_{timestamp}.jpg"
            cv2.imwrite(snapshot_filename, frame)
            print(f"Snapshot saved: {snapshot_filename}")
            
            # Add to motion log
            motion_log.append({
                "timestamp": timestamp,
                "snapshot_file": snapshot_filename
            })
            
            # Create video writer
            last_video_filename = f"static/video_{timestamp}.avi"
            video_writer = cv2.VideoWriter(last_video_filename, fourcc, fps, (frame_width, frame_height))
            print(f"Started recording: {last_video_filename}")
        
        # Case 2 (Continue): Already recording and person still detected
        elif is_recording and person_detected_this_frame:
            video_writer.write(frame)
        
        # Case 3 (Stop): Recording but person no longer detected
        elif is_recording and not person_detected_this_frame:
            is_recording = False
            video_writer.release()
            if ser:
                ser.write(("IDLE" + '\n').encode())
            print(f"Stopped recording: {last_video_filename}")
        
        # Case 4 (Idle): Do nothing
        else:
            pass
        
        # ================================================================
        # UPDATE DISPLAY FRAME
        # ================================================================
        
        display_frame = frame.copy()
        
        # Add status text
        status_text = "RECORDING" if is_recording else "IDLE"
        color = (0, 0, 255) if is_recording else (0, 255, 0)
        cv2.putText(display_frame, status_text, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 1, color, 2)
        
        # Add light status if available
        if light_status != "Unknown":
            cv2.putText(display_frame, f"Light: {light_status}", (10, 70), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        
        # Copy frame to global output_frame (thread-safe)
        with frame_lock:
            output_frame = display_frame.copy()
    
    # Cleanup
    cap.release()
    if video_writer is not None:
        video_writer.release()
    if ser:
        ser.write(("IDLE" + '\n').encode())
        ser.close()
    print("Camera loop ended.")

# ====================================================================
# MAIN ENTRY POINT
# ====================================================================

if __name__ == '__main__':
    print("=" * 60)
    print("SMART CAMERA SYSTEM - Starting...")
    print("=" * 60)
    
    # Start Flask server in background thread
    flask_thread = threading.Thread(target=lambda: app.run(host='0.0.0.0', port=5000, debug=False, use_reloader=False))
    flask_thread.daemon = True
    flask_thread.start()
    
    print("Flask web server started on http://localhost:5000")
    print("Login credentials: username='admin', password='pass'")
    print("=" * 60)
    
    # Small delay to let Flask start
    time.sleep(2)
    
    # Run camera loop in main thread
    try:
        run_camera_loop()
    except KeyboardInterrupt:
        print("\nShutting down system...")
    except Exception as e:
        print(f"Error in camera loop: {e}")
