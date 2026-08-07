
import os
import csv
import base64
import traceback
from datetime import datetime

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

# Import our custom face recognition utilities
from src.face_utils import recognize_face, save_face_image, encode_face, count_faces, check_existing_face, delete_face_image

# Import liveness detection (anti-spoofing)
from src.liveness import check_liveness

# ─────────────────────────────────────────────
# CONFIGURATION
# ─────────────────────────────────────────────
# Where we store registered user face images
KNOWN_FACES_DIR = os.path.join("data", "known_people")
# Where we store temporary unknown face images during login
UNKNOWN_FACES_DIR = os.path.join("data", "unknown_people")
# Path to the attendance log CSV file
ATTENDANCE_LOG = os.path.join("data", "attendance_log.csv")

# Ensure required directories exist on startup
os.makedirs(KNOWN_FACES_DIR, exist_ok=True)
os.makedirs(UNKNOWN_FACES_DIR, exist_ok=True)

# ─────────────────────────────────────────────
# FASTAPI APP INITIALIZATION
# ─────────────────────────────────────────────
# Create the FastAPI application instance
# - title: shown in the auto-generated docs at /docs
# - description: explains what this API does
app = FastAPI(
    title="Face Attendance System",
    description="A face recognition-based attendance system using the ageitgey/face_recognition library."
)


# ─────────────────────────────────────────────
# PYDANTIC MODELS (Request/Response schemas)
# ─────────────────────────────────────────────
# Pydantic models define the expected shape of request bodies.
# FastAPI uses these for automatic validation and documentation.

class LoginRequest(BaseModel):

    image_data: str  # Base64-encoded JPEG image from the webcam


class RegisterRequest(BaseModel):
    """
    Example JSON:
    {
        "image_data": "/9j/4AAQSkZJRg...",
        "username": "alice",
        "force": false
    }
    """
    image_data: str       # Base64-encoded JPEG image from the webcam
    username: str          # The name to register this face under
    force: bool = False    # If True, overwrite an existing registration


# ─────────────────────────────────────────────
# HELPER FUNCTIONS
# ─────────────────────────────────────────────

def log_attendance(name: str):
    # Get the current timestamp in a readable format
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # Check if the CSV file exists — if not, we need to write the header row first
    file_exists = os.path.exists(ATTENDANCE_LOG)

    # Open in append mode ('a') so we don't overwrite previous entries
    with open(ATTENDANCE_LOG, mode='a', newline='') as f:
        writer = csv.writer(f)

        # Write header row only if the file is brand new
        if not file_exists:
            writer.writerow(["name", "timestamp"])

        # Append the attendance record
        writer.writerow([name, timestamp])


def decode_base64_image(base64_string: str) -> bytes:
    """
    Decode a base64-encoded image string back into raw bytes.

    Why base64?
    The browser captures a webcam frame as a data URL like:
        "data:image/jpeg;base64,/9j/4AAQSkZJRg..."
    We need to strip the prefix and decode the base64 part to get
    the actual JPEG bytes that we can save or process.

    Args:
        base64_string: The base64 string, possibly with a data URL prefix.

    Returns:
        Raw image bytes (JPEG format).
    """
    # Strip the data URL prefix if present
    # "data:image/jpeg;base64,/9j/4AA..." → "/9j/4AA..."
    if "," in base64_string:
        base64_string = base64_string.split(",")[1]

    # Decode from base64 → raw bytes
    return base64.b64decode(base64_string)


# ─────────────────────────────────────────────
# API ROUTES
# ─────────────────────────────────────────────

@app.get("/")
async def serve_index():

    return FileResponse(os.path.join("static", "index.html"))


@app.post("/api/login")
async def login(request: LoginRequest):
    try:
        # Step 1-2: Decode the base64 image data into raw bytes
        image_bytes = decode_base64_image(request.image_data)

        # Step 3: Save as a temporary file in the unknown_people directory
        temp_path = os.path.join(UNKNOWN_FACES_DIR, "_temp_login.jpg")
        with open(temp_path, "wb") as f:
            f.write(image_bytes)

        # Step 3.5: EDGE CASE — Check for multiple faces in the frame
        # If more than one face is detected, we can't determine which
        # person is trying to log in, so we reject the attempt.
        face_count = count_faces(temp_path)
        if face_count > 1:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            return {
                "recognized": False,
                "multiple_faces": True,
                "name": None,
                "message": f"Multiple faces detected ({face_count})! Please ensure only one person is in frame."
            }

        # Step 3.6: LIVENESS CHECK — Is this a real face or a photo/screen?
        # Runs two anti-spoofing CNN models to detect presentation attacks.
        liveness = check_liveness(temp_path)
        if not liveness["is_real"]:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            return {
                "recognized": False,
                "multiple_faces": False,
                "spoof_detected": True,
                "name": None,
                "liveness_score": liveness["score"],
                "message": f"Spoof detected! This doesn't appear to be a live face. (Score: {liveness['score']:.2f})"
            }

        # Step 4: Run face recognition — compare against all known faces
        matched_name = recognize_face(temp_path, KNOWN_FACES_DIR)

        # Step 5: Clean up the temporary file
        if os.path.exists(temp_path):
            os.remove(temp_path)

        # Step 6: Return the result
        if matched_name:
            log_attendance(matched_name)
            return {
                "recognized": True,
                "multiple_faces": False,
                "name": matched_name,
                "message": f"Welcome, {matched_name}!"
            }
        else:
            return {
                "recognized": False,
                "multiple_faces": False,
                "name": None,
                "message": "Unknown user! Please register new user or try again."
            }

    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Login error: {str(e)}")


@app.post("/api/register")
async def register(request: RegisterRequest):
    try:
        # Step 1: Validate username
        username = request.username.strip()
        if not username:
            raise HTTPException(status_code=400, detail="Username cannot be empty.")

        # Step 2: Decode the base64 image
        image_bytes = decode_base64_image(request.image_data)

        # Step 3: Save to a temporary file first so we can verify a face exists
        temp_path = os.path.join(UNKNOWN_FACES_DIR, "_temp_register.jpg")
        with open(temp_path, "wb") as f:
            f.write(image_bytes)

        # Step 3.5: EDGE CASE — Check for multiple faces
        face_count = count_faces(temp_path)
        if face_count > 1:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            return {
                "success": False,
                "multiple_faces": True,
                "message": f"Multiple faces detected ({face_count})! Please ensure only one person is in frame."
            }

        # Step 3.6: LIVENESS CHECK — Is this a real face or a photo/screen?
        liveness = check_liveness(temp_path)
        if not liveness["is_real"]:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            return {
                "success": False,
                "multiple_faces": False,
                "spoof_detected": True,
                "liveness_score": liveness["score"],
                "message": f"Spoof detected! This doesn't appear to be a live face. (Score: {liveness['score']:.2f})"
            }

        # Step 4: Verify that a face is actually detectable in the image
        encoding = encode_face(temp_path)

        if encoding is None:
            os.remove(temp_path)
            return {
                "success": False,
                "multiple_faces": False,
                "already_exists": False,
                "message": "No face detected in the image. Please try again with a clearer photo."
            }

        # Step 4.5: EDGE CASE — Check if this face is already registered
        # Skip this check if force=True (user chose to update their name)
        if not request.force:
            existing_name = check_existing_face(temp_path, KNOWN_FACES_DIR)
            if existing_name:
                if os.path.exists(temp_path):
                    os.remove(temp_path)
                return {
                    "success": False,
                    "multiple_faces": False,
                    "already_exists": True,
                    "existing_name": existing_name,
                    "message": f"This face is already registered as '{existing_name}'."
                }

        # Step 5: If force=True and there's an existing registration, delete old image
        if request.force:
            # Check who this face was previously registered as and delete their image
            existing_name = check_existing_face(temp_path, KNOWN_FACES_DIR)
            if existing_name:
                delete_face_image(existing_name, KNOWN_FACES_DIR)

        # Step 6: Save the image permanently as <username>.jpg
        save_path = save_face_image(username, image_bytes, KNOWN_FACES_DIR)

        # Clean up the temporary file
        if os.path.exists(temp_path):
            os.remove(temp_path)

        return {
            "success": True,
            "multiple_faces": False,
            "already_exists": False,
            "message": f"User '{username}' was registered successfully!"
        }

    except HTTPException:
        raise
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Registration error: {str(e)}")


@app.get("/api/attendance")
async def get_attendance():
    records = []

    # Only try to read if the file exists (it won't exist until the first login)
    if os.path.exists(ATTENDANCE_LOG):
        with open(ATTENDANCE_LOG, mode='r') as f:
            # csv.DictReader uses the first row as column headers
            # So each subsequent row becomes a dict like {"name": "alice", "timestamp": "..."}
            reader = csv.DictReader(f)
            for row in reader:
                records.append(row)

    return {"records": records}


# ─────────────────────────────────────────────
# STATIC FILES (CSS, JS, images)
# ─────────────────────────────────────────────
# Mount the static directory AFTER defining API routes
# so that /api/* routes take priority over static file lookups.
#
# This means:
#   /css/style.css   → serves static/css/style.css
#   /js/app.js       → serves static/js/app.js
app.mount("/", StaticFiles(directory="static"), name="static")
