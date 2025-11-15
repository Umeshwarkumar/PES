"""
Configuration File for Smart Camera System
===========================================
This file contains all configurable settings for the multi-threaded
smart camera application. Modify these values as needed.
"""

# ====================================================================
# ARDUINO CONFIGURATION
# ====================================================================

# Serial port for Arduino connection
# Windows: "COM3", "COM8", etc.
# macOS: "/dev/tty.usbmodem..."
# Linux: "/dev/ttyACM0" or "/dev/ttyUSB0"
ARDUINO_PORT = "COM9"

# Serial communication baud rate (must match Arduino sketch)
BAUD_RATE = 9600

# ====================================================================
# WEB PORTAL AUTHENTICATION
# ====================================================================

# Admin login credentials for web portal
ADMIN_USER = "admin"
ADMIN_PASS = "pass"

# Flask secret key for session management
SECRET_KEY = "smart_camera_honeypot_secret_key_2025"

# Flask server configuration
FLASK_HOST = "0.0.0.0"  # Listen on all interfaces
FLASK_PORT = 5000
FLASK_DEBUG = False

# ====================================================================
# AWS S3 CLOUD STORAGE CONFIGURATION
# ====================================================================

# AWS S3 credentials (replace with your actual credentials)
AWS_ACCESS_KEY_ID = "YOUR_AWS_ACCESS_KEY_ID"
AWS_SECRET_ACCESS_KEY = "YOUR_AWS_SECRET_ACCESS_KEY"
AWS_S3_BUCKET_NAME = "smart-camera-storage"

# AWS region
AWS_REGION = "us-east-1"

# Enable/disable S3 uploads (set to False for local-only storage)
ENABLE_S3_UPLOAD = False

# ====================================================================
# STORAGE FOLDER CONFIGURATION
# ====================================================================

# Directory for snapshot images (.jpg files)
CAPTURES_DIR = "Captured"

# Directory for video recordings (.avi files)
CLIPS_DIR = "Clips"

# Directory for web templates
TEMPLATES_DIR = "templates"

# ====================================================================
# HONEYTRAP CONFIGURATION
# ====================================================================

# List of honeytrap filenames that trigger security alerts
# These are decoy files that should never be accessed normally
HONEYTRAP_FILES = [
    "HONEYTRAP_CEO_Office_Cam.avi",
    "HONEYTRAP_Server_Room_Recording.avi",
    "HONEYTRAP_Confidential_Meeting.avi",
    "HONEYTRAP_Security_Footage.avi"
]

# Alert level for honeytrap access
HONEYTRAP_ALERT_LEVEL = "CRITICAL"

# ====================================================================
# AI MODEL CONFIGURATION
# ====================================================================

# Path to TensorFlow Lite model file
MODEL_PATH = "detect.tflite"

# Path to label map file
LABEL_PATH = "labelmap.txt"

# AI detection confidence threshold (0.0 to 1.0)
DETECTION_THRESHOLD = 0.5

# Target class for detection (e.g., "person")
TARGET_CLASS = "person"

# ====================================================================
# VIDEO RECORDING CONFIGURATION
# ====================================================================

# Video codec (XVID, MJPG, etc.)
VIDEO_CODEC = "XVID"

# Frames per second for video recording
VIDEO_FPS = 20.0

# ====================================================================
# CAMERA CONFIGURATION
# ====================================================================

# Camera device index (0 for default webcam)
CAMERA_INDEX = 0

# Video feed frame rate for web streaming (FPS)
WEB_STREAM_FPS = 20

# ====================================================================
# THREADING CONFIGURATION
# ====================================================================

# Queue sizes for inter-thread communication
CAPTURE_QUEUE_SIZE = 10
UPLOAD_QUEUE_SIZE = 50

# Worker thread processing interval (seconds)
WORKER_INTERVAL = 0.1

# ====================================================================
# LOGGING CONFIGURATION
# ====================================================================

# Enable console logging
ENABLE_LOGGING = True

# Log level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
LOG_LEVEL = "INFO"

# ====================================================================
# FEATURE FLAGS
# ====================================================================

# Enable motion detection logging
ENABLE_MOTION_LOG = True

# Enable honeytrap alert system
ENABLE_HONEYTRAP = True

# Enable file integrity checking (SHA-256 hashing)
ENABLE_FILE_HASHING = True

# Auto-create directories on startup
AUTO_CREATE_DIRS = True
