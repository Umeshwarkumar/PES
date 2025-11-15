"""
Web Portal - Flask Web Server Thread
=====================================
This module handles all web routes and HTTP responses.
It runs in a separate thread and communicates via shared variables and queues.
"""

from flask import Flask, render_template, Response, redirect, url_for, request, session, jsonify, flash, g, send_from_directory
import os
import datetime
import time
import cv2

# Import configuration
import config

# ====================================================================
# FLASK APP FACTORY
# ====================================================================

def create_flask_app(lock, g_vars, l_queue, m_log, f_log, h_log):
    """
    Factory function to create Flask app with access to shared resources.
    
    Args:
        lock (threading.Lock): Lock for thread-safe access to shared data
        g_vars (dict): Global shared variables (output_frame, is_recording, light_status)
        l_queue (queue.Queue): Log queue to receive processed job logs from worker
        m_log (list): Motion log - list of all detection events
        f_log (list): Failed login attempts log
        h_log (list): Honeytrap access attempts log
        
    Returns:
        Flask: Configured Flask application
    """
    
    app = Flask(__name__, template_folder=config.TEMPLATES_DIR)
    app.secret_key = config.SECRET_KEY
    
    # Store references to shared resources
    app.frame_lock = lock
    app.global_vars = g_vars
    app.log_queue = l_queue
    app.motion_log = m_log
    app.failed_log = f_log
    app.honeytrap_log = h_log
    
    print("Flask app created with shared resources")
    
    # ====================================================================
    # BEFORE REQUEST - Process Log Queue
    # ====================================================================
    
    @app.before_request
    def process_log_queue():
        """Process new logs from worker thread before each request"""
        try:
            # Process up to 10 logs per request to avoid blocking
            for _ in range(10):
                if not app.log_queue.empty():
                    log_entry = app.log_queue.get_nowait()
                    app.motion_log.append(log_entry)
                    print(f"New log entry added to motion_log: {log_entry['timestamp']}")
                else:
                    break
        except Exception as e:
            print(f"Error processing log queue: {e}")
    
    # ====================================================================
    # AUTHENTICATION ROUTES
    # ====================================================================
    
    @app.route('/login', methods=['GET', 'POST'])
    def login():
        """Login page"""
        if request.method == 'POST':
            username = request.form.get('username')
            password = request.form.get('password')
            
            # Check credentials
            if username == config.ADMIN_USER and password == config.ADMIN_PASS:
                session['user'] = username
                flash('Login successful!', 'success')
                return redirect(url_for('dashboard'))
            else:
                # Log failed login attempt
                failed_attempt = {
                    'timestamp': datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    'username': username,
                    'ip_address': request.remote_addr,
                    'user_agent': request.user_agent.string
                }
                app.failed_log.append(failed_attempt)
                print(f"Failed login attempt: {username} from {request.remote_addr}")
                
                flash('Invalid credentials', 'error')
                return render_template('login.html', error="Invalid username or password")
        
        return render_template('login.html')
    
    @app.route('/logout')
    def logout():
        """Logout route"""
        session.pop('user', None)
        flash('Logged out successfully', 'info')
        return redirect(url_for('login'))
    
    # ====================================================================
    # MAIN DASHBOARD
    # ====================================================================
    
    @app.route('/')
    def dashboard():
        """Main dashboard - Protected route"""
        if 'user' not in session:
            return redirect(url_for('login'))
        
        return render_template('dashboard.html')
    
    # ====================================================================
    # VIDEO STREAMING
    # ====================================================================
    
    @app.route('/video_feed')
    def video_feed():
        """Video streaming route - MJPEG stream"""
        def generate():
            """Generator function for video frames"""
            while True:
                # Acquire lock and get frame
                with app.frame_lock:
                    output_frame = app.global_vars.get('output_frame')
                    
                    if output_frame is None:
                        time.sleep(0.05)
                        continue
                    
                    # Encode frame as JPEG
                    (flag, encoded_image) = cv2.imencode(".jpg", output_frame)
                    
                    if not flag:
                        continue
                
                # Yield frame in multipart format
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + 
                       bytearray(encoded_image) + b'\r\n')
                
                time.sleep(1.0 / config.WEB_STREAM_FPS)
        
        return Response(generate(), mimetype='multipart/x-mixed-replace; boundary=frame')
    
    # ====================================================================
    # STATUS API
    # ====================================================================
    
    @app.route('/status')
    def status():
        """API endpoint for real-time status updates"""
        return jsonify({
            'is_recording': app.global_vars.get('is_recording', False),
            'light_status': app.global_vars.get('light_status', 'Unknown'),
            'motion_events': len(app.motion_log),
            'failed_logins': len(app.failed_log),
            'honeytrap_alerts': len(app.honeytrap_log)
        })
    
    # ====================================================================
    # STATIC FILE SERVING
    # ====================================================================
    
    @app.route('/Clips/<filename>')
    def serve_clip(filename):
        """Serve video files from Clips directory"""
        if 'user' not in session:
            return redirect(url_for('login'))
        
        return send_from_directory(config.CLIPS_DIR, filename)
    
    @app.route('/Captured/<filename>')
    def serve_capture(filename):
        """Serve snapshot images from Captured directory"""
        if 'user' not in session:
            return redirect(url_for('login'))
        
        return send_from_directory(config.CAPTURES_DIR, filename)
    
    # ====================================================================
    # MOTION LOGS PAGE
    # ====================================================================
    
    @app.route('/logs')
    def logs():
        """Motion detection logs page"""
        if 'user' not in session:
            return redirect(url_for('login'))
        
        # Sort logs by timestamp (most recent first)
        sorted_logs = sorted(app.motion_log, key=lambda x: x.get('timestamp', ''), reverse=True)
        
        return render_template('logs.html', logs=sorted_logs)
    
    # ====================================================================
    # VIDEOS PAGE (with Honeytrap files)
    # ====================================================================
    
    @app.route('/videos')
    def videos():
        """Videos page - Shows real videos and honeytrap files"""
        if 'user' not in session:
            return redirect(url_for('login'))
        
        # Get real video files from Clips directory
        real_videos = []
        if os.path.exists(config.CLIPS_DIR):
            all_files = os.listdir(config.CLIPS_DIR)
            real_videos = [f for f in all_files if f.startswith('video_') and f.endswith('.avi')]
            real_videos.sort(reverse=True)  # Most recent first
        
        # Get honeytrap files (these are decoys, not real files)
        honeytrap_files = config.HONEYTRAP_FILES if config.ENABLE_HONEYTRAP else []
        
        return render_template('videos.html', 
                             real_videos=real_videos, 
                             honeytrap_files=honeytrap_files)
    
    # ====================================================================
    # FILE DELETION (HONEYTRAP)
    # ====================================================================
    
    @app.route('/delete_file', methods=['POST'])
    def delete_file():
        """
        Delete file route - THIS IS A HONEYTRAP!
        Detects malicious attempts to delete honeytrap files.
        """
        if 'user' not in session:
            return redirect(url_for('login'))
        
        filename = request.form.get('filename')
        
        if not filename:
            flash('No filename provided', 'error')
            return redirect(url_for('videos'))
        
        # ============================================================
        # HONEYTRAP DETECTION
        # ============================================================
        
        if "HONEYTRAP_" in filename:
            # CRITICAL: Someone tried to delete a honeytrap file!
            alert = {
                'timestamp': datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                'filename': filename,
                'user': session.get('user', 'Unknown'),
                'ip_address': request.remote_addr,
                'user_agent': request.user_agent.string,
                'alert_level': config.HONEYTRAP_ALERT_LEVEL
            }
            
            app.honeytrap_log.append(alert)
            
            print("=" * 60)
            print("🚨 HONEYTRAP TRIGGERED! 🚨")
            print(f"User: {session.get('user')}")
            print(f"Attempted to delete: {filename}")
            print(f"IP: {request.remote_addr}")
            print("=" * 60)
            
            # Flash critical error message
            flash(f'CRITICAL ERROR: Access to {filename} is restricted. This incident has been logged.', 'error')
            
            # DO NOT DELETE THE FILE (it's a decoy anyway)
            return redirect(url_for('videos'))
        
        # ============================================================
        # NORMAL FILE DELETION
        # ============================================================
        
        # Delete real video file from Clips directory
        filepath = os.path.join(config.CLIPS_DIR, filename)
        
        if os.path.exists(filepath):
            try:
                os.remove(filepath)
                flash(f'File {filename} deleted successfully', 'success')
                print(f"File deleted: {filename}")
            except Exception as e:
                flash(f'Error deleting file: {str(e)}', 'error')
                print(f"Error deleting {filename}: {e}")
        else:
            flash('File not found', 'error')
        
        return redirect(url_for('videos'))
    
    # ====================================================================
    # FAILED LOGINS PAGE
    # ====================================================================
    
    @app.route('/failed_logins')
    def failed_logins():
        """Failed login attempts page"""
        if 'user' not in session:
            return redirect(url_for('login'))
        
        # Sort by timestamp (most recent first)
        sorted_failed = sorted(app.failed_log, key=lambda x: x.get('timestamp', ''), reverse=True)
        
        return render_template('failed_logs.html', failed_logs=sorted_failed)
    
    # ====================================================================
    # HONEYTRAP ALERTS PAGE
    # ====================================================================
    
    @app.route('/honeytrap_alerts')
    def honeytrap_alerts():
        """Honeytrap access attempts page"""
        if 'user' not in session:
            return redirect(url_for('login'))
        
        # Sort by timestamp (most recent first)
        sorted_alerts = sorted(app.honeytrap_log, key=lambda x: x.get('timestamp', ''), reverse=True)
        
        return render_template('honeytrap_alerts.html', alerts=sorted_alerts)
    
    # ====================================================================
    # ERROR HANDLERS
    # ====================================================================
    
    @app.errorhandler(404)
    def page_not_found(e):
        """404 error handler"""
        return render_template('404.html'), 404
    
    @app.errorhandler(500)
    def internal_error(e):
        """500 error handler"""
        return render_template('500.html'), 500
    
    # ====================================================================
    # RETURN CONFIGURED APP
    # ====================================================================
    
    return app


# ====================================================================
# RUN FLASK SERVER
# ====================================================================

def run_flask_server(app):
    """
    Run Flask server - to be called in a thread
    
    Args:
        app: Flask application instance
    """
    print("=" * 60)
    print("Flask web server starting...")
    print(f"URL: http://{config.FLASK_HOST}:{config.FLASK_PORT}")
    print(f"Login: {config.ADMIN_USER} / {config.ADMIN_PASS}")
    print("=" * 60)
    
    app.run(
        host=config.FLASK_HOST,
        port=config.FLASK_PORT,
        debug=config.FLASK_DEBUG,
        use_reloader=False,
        threaded=True
    )


# ====================================================================
# STANDALONE TESTING
# ====================================================================

if __name__ == '__main__':
    """
    Test the web portal module standalone
    """
    import threading
    import queue
    
    print("=" * 60)
    print("Web Portal Module - Standalone Test")
    print("=" * 60)
    
    # Create test shared resources
    test_lock = threading.Lock()
    test_vars = {
        'output_frame': None,
        'is_recording': False,
        'light_status': 'Unknown'
    }
    test_log_queue = queue.Queue()
    test_motion_log = []
    test_failed_log = []
    test_honeytrap_log = []
    
    # Create Flask app
    test_app = create_flask_app(
        test_lock,
        test_vars,
        test_log_queue,
        test_motion_log,
        test_failed_log,
        test_honeytrap_log
    )
    
    # Run server
    run_flask_server(test_app)
