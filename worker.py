"""
Worker Thread - Background Processing
======================================
This module handles background tasks like file hashing and S3 uploads.
It runs in a separate thread to avoid blocking the camera loop.
"""

import queue
import hashlib
import os
import time
from datetime import datetime

# Import configuration
import config

# ====================================================================
# S3 CLIENT INITIALIZATION
# ====================================================================

# Initialize S3 client (only if S3 upload is enabled)
if config.ENABLE_S3_UPLOAD:
    try:
        import boto3
        from botocore.exceptions import ClientError
        
        s3_client = boto3.client(
            's3',
            aws_access_key_id=config.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=config.AWS_SECRET_ACCESS_KEY,
            region_name=config.AWS_REGION
        )
        print("S3 client initialized successfully")
    except Exception as e:
        print(f"Warning: Failed to initialize S3 client: {e}")
        print("S3 uploads will be disabled")
        config.ENABLE_S3_UPLOAD = False
        s3_client = None
else:
    s3_client = None
    print("S3 uploads disabled in config")

# ====================================================================
# HELPER FUNCTIONS
# ====================================================================

def get_file_hash(filepath):
    """
    Calculate SHA-256 hash of a file for integrity verification.
    
    Args:
        filepath (str): Path to the file to hash
        
    Returns:
        str: Hexadecimal SHA-256 hash of the file, or None if error
    """
    if not config.ENABLE_FILE_HASHING:
        return None
    
    try:
        # Create SHA-256 hash object
        sha256_hash = hashlib.sha256()
        
        # Read file in chunks to handle large files efficiently
        with open(filepath, "rb") as f:
            # Read in 4KB chunks
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        
        # Return hexadecimal representation
        file_hash = sha256_hash.hexdigest()
        print(f"File hash calculated: {os.path.basename(filepath)} -> {file_hash[:16]}...")
        return file_hash
        
    except Exception as e:
        print(f"Error calculating hash for {filepath}: {e}")
        return None


def upload_to_s3(filepath):
    """
    Upload a file to AWS S3 bucket.
    
    Args:
        filepath (str): Path to the file to upload
        
    Returns:
        bool: True if upload successful, False otherwise
    """
    if not config.ENABLE_S3_UPLOAD or s3_client is None:
        print(f"S3 upload skipped (disabled): {os.path.basename(filepath)}")
        return False
    
    try:
        # Extract filename from path
        filename = os.path.basename(filepath)
        
        # Create S3 key (path in bucket)
        # Organize by date: YYYY/MM/DD/filename
        now = datetime.now()
        s3_key = f"{now.year}/{now.month:02d}/{now.day:02d}/{filename}"
        
        # Upload file
        print(f"Uploading to S3: {filename} -> s3://{config.AWS_S3_BUCKET_NAME}/{s3_key}")
        
        s3_client.upload_file(
            filepath,
            config.AWS_S3_BUCKET_NAME,
            s3_key,
            ExtraArgs={'ContentType': 'video/x-msvideo' if filepath.endswith('.avi') else 'image/jpeg'}
        )
        
        print(f"Upload successful: {filename}")
        return True
        
    except ClientError as e:
        print(f"S3 upload error for {filepath}: {e}")
        return False
    except Exception as e:
        print(f"Unexpected error during S3 upload for {filepath}: {e}")
        return False


# ====================================================================
# MAIN WORKER FUNCTION
# ====================================================================

def run_worker_logic(work_queue, log_queue):
    """
    Main worker thread function.
    Processes jobs from work_queue, performs file hashing and S3 upload,
    then sends results to log_queue.
    
    Args:
        work_queue (queue.Queue): Queue to receive work jobs from camera thread
        log_queue (queue.Queue): Queue to send completed log entries to web thread
    """
    print("Worker thread started")
    print(f"File hashing: {'Enabled' if config.ENABLE_FILE_HASHING else 'Disabled'}")
    print(f"S3 uploads: {'Enabled' if config.ENABLE_S3_UPLOAD else 'Disabled'}")
    
    while True:
        try:
            # Wait for a job from the work queue (blocking)
            job = work_queue.get(timeout=1)
            
            if job is None:
                # None is a signal to shutdown
                print("Worker thread received shutdown signal")
                work_queue.task_done()
                break
            
            # Extract job data
            timestamp = job.get('timestamp')
            snapshot_file = job.get('snapshot_file')
            video_file = job.get('video_file')
            light_status = job.get('light_status', 'Unknown')
            
            print(f"Worker processing job: {timestamp}")
            
            # ============================================================
            # STEP 1: Calculate file hash for video file
            # ============================================================
            
            file_hash = None
            if video_file and os.path.exists(video_file):
                file_hash = get_file_hash(video_file)
            else:
                print(f"Warning: Video file not found: {video_file}")
            
            # ============================================================
            # STEP 2: Upload video file to S3
            # ============================================================
            
            upload_success = False
            if video_file and os.path.exists(video_file):
                upload_success = upload_to_s3(video_file)
            
            # Optionally upload snapshot to S3 as well
            if snapshot_file and os.path.exists(snapshot_file) and config.ENABLE_S3_UPLOAD:
                upload_to_s3(snapshot_file)
            
            # ============================================================
            # STEP 3: Create final log entry with all data
            # ============================================================
            
            log_entry = {
                'timestamp': timestamp,
                'snapshot_file': snapshot_file,
                'video_file': video_file,
                'light_status': light_status,
                'file_hash': file_hash,
                'uploaded_to_s3': upload_success,
                'processed_at': datetime.now().strftime("%Y%m%d_%H%M%S")
            }
            
            # ============================================================
            # STEP 4: Send log entry to log queue
            # ============================================================
            
            log_queue.put(log_entry)
            print(f"Job completed and logged: {timestamp}")
            
            # ============================================================
            # STEP 5: Mark task as done
            # ============================================================
            
            work_queue.task_done()
            
        except queue.Empty:
            # No jobs available, continue waiting
            time.sleep(config.WORKER_INTERVAL)
            continue
            
        except Exception as e:
            print(f"Error in worker thread: {e}")
            # Mark task as done even if there was an error
            try:
                work_queue.task_done()
            except:
                pass
            continue
    
    print("Worker thread stopped")


# ====================================================================
# UTILITY FUNCTIONS
# ====================================================================

def create_test_job(timestamp=None):
    """
    Create a test job for debugging purposes.
    
    Args:
        timestamp (str): Optional timestamp, defaults to current time
        
    Returns:
        dict: A sample job dictionary
    """
    if timestamp is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    return {
        'timestamp': timestamp,
        'snapshot_file': f"{config.CAPTURES_DIR}/snapshot_{timestamp}.jpg",
        'video_file': f"{config.CLIPS_DIR}/video_{timestamp}.avi",
        'light_status': 'DAY'
    }


# ====================================================================
# STANDALONE TESTING
# ====================================================================

if __name__ == '__main__':
    """
    Test the worker module standalone
    """
    print("=" * 60)
    print("Worker Module - Standalone Test")
    print("=" * 60)
    
    # Create test queues
    test_work_queue = queue.Queue()
    test_log_queue = queue.Queue()
    
    # Create a test job
    test_job = create_test_job()
    print(f"Test job created: {test_job}")
    
    # Add to work queue
    test_work_queue.put(test_job)
    
    # Note: This will run indefinitely. In production, it runs in a thread.
    # For testing, you would call run_worker_logic in a thread or with a timeout.
    print("\nTo test, run this in the full application with all threads.")
    print("=" * 60)
