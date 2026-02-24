"""
face_utils.py — Face Recognition Utility Module
=================================================
This module wraps the `face_recognition` library (https://github.com/ageitgey/face_recognition)
to provide simple helper functions for our attendance system.

How face_recognition works under the hood:
1. It uses dlib's HOG-based face detector to locate faces in an image.
2. Each detected face is passed through a deep neural network that outputs
   a 128-dimensional "encoding" (a vector of 128 numbers).
3. Two faces are considered the same person if the Euclidean distance
   between their encodings is below a threshold (default: 0.6).

Our approach:
- REGISTER: Save the user's webcam photo as `data/known_people/<username>.jpg`
- LOGIN:    Load all known images → encode them → compare against the unknown
            face captured from the webcam → return the best match.
"""

import os
import cv2
import face_recognition
import numpy as np


def encode_face(image_path: str) -> np.ndarray | None:
    # Step 1: Load with OpenCV — this creates a dlib-compatible numpy array
    # cv2.imread reads as BGR by default with shape (H, W, 3), dtype uint8
    image_bgr = cv2.imread(image_path)

    if image_bgr is None:
        print(f"[face_utils] ERROR: Could not read image at {image_path}")
        return None

    # Step 2: Convert BGR → RGB
    # OpenCV uses BGR channel order, but face_recognition expects RGB
    # Without this conversion, face detection still works but color-dependent
    # features would be wrong
    image_rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)

    print(f"[face_utils] Image loaded: shape={image_rgb.shape}, dtype={image_rgb.dtype}")

    # Step 3: Detect faces and compute their 128-dim encodings
    encodings = face_recognition.face_encodings(image_rgb)

    if len(encodings) > 0:
        return encodings[0]
    else:
        return None


def get_all_known_faces(known_dir: str) -> tuple[list[np.ndarray], list[str]]:
    known_encodings = []
    known_names = []

    # Guard: if the directory doesn't exist yet, return empty lists
    if not os.path.exists(known_dir):
        return known_encodings, known_names

    # Iterate over each file in the known_people directory
    for filename in os.listdir(known_dir):
        # Only process image files (jpg, jpeg, png)
        if not filename.lower().endswith(('.jpg', '.jpeg', '.png')):
            continue

        # Extract the username from the filename: "alice.jpg" → "alice"
        name = os.path.splitext(filename)[0]

        # Build full path and compute encoding
        filepath = os.path.join(known_dir, filename)
        encoding = encode_face(filepath)

        if encoding is not None:
            known_encodings.append(encoding)
            known_names.append(name)
        # If encoding is None, the image had no detectable face — skip it

    return known_encodings, known_names


def recognize_face(unknown_image_path: str, known_dir: str) -> str | None:

    # Step 1: Encode the unknown face
    unknown_encoding = encode_face(unknown_image_path)

    if unknown_encoding is None:
        # No face detected in the webcam capture — can't do recognition
        return None

    # Step 2: Load all known faces from the directory
    known_encodings, known_names = get_all_known_faces(known_dir)

    if len(known_encodings) == 0:
        # No registered users yet — nothing to compare against
        return None

    # Step 3: Compare the unknown face against every known face
    # compare_faces returns a list of booleans: [True, False, True, ...]
    # Each boolean tells us whether the unknown face matches that known face
    matches = face_recognition.compare_faces(known_encodings, unknown_encoding)

    # Step 4: Calculate the face distance for each known face
    # face_distance returns a numpy array of distances (lower = more similar)
    # Example: [0.35, 0.72, 0.41] — the first known face is the most similar
    face_distances = face_recognition.face_distance(known_encodings, unknown_encoding)

    # Step 5: Find the best match among those that passed the threshold
    if True in matches:
        # np.argmin returns the INDEX of the smallest distance
        # We only consider faces that matched (True in the matches list)
        # But argmin across all gives us the closest face overall
        best_match_index = np.argmin(face_distances)

        # Double-check: only return the name if that face also passed compare_faces
        if matches[best_match_index]:
            return known_names[best_match_index]

    # No match found — this is an unknown person
    return None


def count_faces(image_path: str) -> int:
    # Load the image with OpenCV (dlib-compatible array)
    image_bgr = cv2.imread(image_path)
    if image_bgr is None:
        return 0

    image_rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)

    # face_locations returns list of (top, right, bottom, left) tuples
    # One tuple per face found in the image
    locations = face_recognition.face_locations(image_rgb)
    print(f"[face_utils] Detected {len(locations)} face(s) in image")
    return len(locations)


def check_existing_face(image_path: str, known_dir: str) -> str | None:
    return recognize_face(image_path, known_dir)


def delete_face_image(name: str, known_dir: str) -> bool:
    filepath = os.path.join(known_dir, f"{name}.jpg")
    if os.path.exists(filepath):
        os.remove(filepath)
        print(f"[face_utils] Deleted old face image: {filepath}")
        return True
    return False


def save_face_image(name: str, image_data: bytes, known_dir: str) -> str:
    # Ensure the directory exists (create it if this is the first registration)
    os.makedirs(known_dir, exist_ok=True)

    # Build the save path: e.g., "data/known_people/alice.jpg"
    filepath = os.path.join(known_dir, f"{name}.jpg")

    # Write the raw JPEG bytes to disk
    with open(filepath, "wb") as f:
        f.write(image_data)

    return filepath
