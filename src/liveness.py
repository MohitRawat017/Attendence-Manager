# -*- coding: utf-8 -*-
"""
liveness.py — Wrapper for Silent-Face-Anti-Spoofing
====================================================
This module provides a clean interface to the Silent-Face-Anti-Spoofing
library for liveness detection in the Face Attendance System.

It determines whether a face in an image is REAL (a live person in front
of the camera) or FAKE (a photo, screen, or mask being held up).

How it works:
  1. A face detector (RetinaFace) locates the face bounding box
  2. Multi-scale patches are cropped from the image
  3. Two MiniFASNet models (different scales) classify real vs fake
  4. Their predictions are fused (averaged) for the final result

Usage:
    from src.liveness import check_liveness

    result = check_liveness("path/to/image.jpg")
    if result["is_real"]:
        print("Live face detected!")
    else:
        print("Spoofing attempt detected!")

Dependencies:
    - torch (with CUDA support, falls back to CPU)
    - opencv-python (already installed for face_recognition)
    - The cloned Silent-Face-Anti-Spoofing repo at ./silent_face_anti_spoofing/
"""

import os
import sys
import cv2
import numpy as np
import logging

logger = logging.getLogger(__name__)


# ════════════════════════════════════════════════════════════════════════════
# PATH SETUP
# ════════════════════════════════════════════════════════════════════════════
# The Silent-Face-Anti-Spoofing repo uses internal imports like:
#   from src.anti_spoof_predict import AntiSpoofPredict
#   from src.model_lib.MiniFASNet import MiniFASNetV1
#
# ⚠ NAMESPACE COLLISION:
# Our project ALSO has a directory called `src/` (where this very file lives).
# Python caches packages in sys.modules by name — once app.py does
# `from src.liveness import check_liveness`, Python caches our `src` as THE
# `src` package. When the anti-spoofing repo later tries
# `from src.anti_spoof_predict import ...`, Python looks inside OUR src/
# (not the repo's) and fails with ModuleNotFoundError.
#
# SOLUTION: In _ensure_loaded(), we temporarily swap sys.modules['src']
# to point at the repo's src/ during import, then restore our src/ after.
# See the detailed comments inside _ensure_loaded() for the full story.

# Resolve the absolute path to the cloned repo
_REPO_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "silent_face_anti_spoofing"
)

# The pretrained anti-spoofing models (.pth files)
_MODEL_DIR = os.path.join(_REPO_DIR, "resources", "anti_spoof_models")

# NOTE: We intentionally do NOT add _REPO_DIR to sys.path here at module
# load time, because it would NOT fix the collision (our src is already
# cached). Instead, we manipulate sys.path + sys.modules inside
# _ensure_loaded() where we have full control over the import order.
#
# ADDITIONAL FIX: The cloned repo was missing __init__.py files in its
# src/, src/data_io/, and src/model_lib/ directories. Without these,
# Python doesn't recognize them as importable packages. We created empty
# __init__.py files in all three directories to fix this. This was the
# second half of the import fix — the sys.modules swap alone wasn't enough.


# ════════════════════════════════════════════════════════════════════════════
# LAZY IMPORTS
# ════════════════════════════════════════════════════════════════════════════
# We import the anti-spoofing classes lazily (at first use) because:
#   1. They pull in torch, which is slow to import (~2s)
#   2. If the repo isn't cloned yet, the import would crash at startup
#   3. We need careful control over sys.modules (see namespace collision above)
#
# These globals are populated by _ensure_loaded().

_predictor = None           # AntiSpoofPredict instance
_image_cropper = None       # CropImage instance
_parse_model_name = None    # parse_model_name function from the repo's src.utility
_loaded = False


def _ensure_loaded():
    """
    Lazily initialize the anti-spoofing predictor and image cropper.
    Called once on the first check_liveness() call.

    This function solves the src/ namespace collision between our project
    and the cloned anti-spoofing repo. See the inline comments for details.
    """
    global _predictor, _image_cropper, _parse_model_name, _loaded

    if _loaded:
        return

    # ─── STEP 1: Save our project's `src` module entries ───────────────
    # Python stores every imported package/module in sys.modules as a flat
    # dict keyed by the full dotted name. For example, after app.py runs
    # `from src.liveness import check_liveness`, sys.modules contains:
    #   'src'            → <module 'src' from 'D:/.../Attendance_Manager/src/__init__.py'>
    #   'src.liveness'   → <module 'src.liveness' from 'D:/.../src/liveness.py'>
    #   'src.face_utils' → <module 'src.face_utils' from 'D:/.../src/face_utils.py'>
    #
    # We need to temporarily remove these so that `from src.anti_spoof_predict`
    # resolves to the REPO's src/ instead of ours.
    saved_src_modules = {}
    for key in list(sys.modules.keys()):
        if key == 'src' or key.startswith('src.'):
            saved_src_modules[key] = sys.modules.pop(key)

    # ─── STEP 2: Add the repo root to sys.path temporarily ────────────
    # Now that 'src' is gone from sys.modules, Python will do a fresh
    # import when we ask for `from src.anti_spoof_predict`. By putting
    # the repo root first on sys.path, Python finds the repo's src/
    # directory and imports from there.
    sys.path.insert(0, _REPO_DIR)

    try:
        # ─── STEP 3: Import everything we need from the repo ──────────
        # These imports trigger the repo's internal import chain:
        #   src.anti_spoof_predict → src.model_lib.MiniFASNet → torch
        #   src.generate_patches   → src.data_io.transform
        #   src.utility            → (standalone)
        # All of them register under 'src.*' keys in sys.modules.
        from src.anti_spoof_predict import AntiSpoofPredict
        from src.generate_patches import CropImage
        from src.utility import parse_model_name

        # ─── STEP 4: Create instances and save function references ─────
        # device_id=0 → uses GPU if CUDA is available.
        # AntiSpoofPredict internally calls torch.cuda.is_available()
        # and falls back to CPU if no GPU is found.
        #
        # RELATIVE PATH FIX: The Detection class (parent of AntiSpoofPredict)
        # loads its face detector from hardcoded relative paths:
        #   "./resources/detection_model/deploy.prototxt"
        #   "./resources/detection_model/Widerface-RetinaFace.caffemodel"
        # These paths assume CWD is the repo root. Since our app runs from
        # the project root (d:\vs code\Attendance_Manager\), not the repo
        # root, the paths don't resolve. Fix: temporarily chdir into the
        # repo root during initialization, then restore the original CWD.
        original_cwd = os.getcwd()
        os.chdir(_REPO_DIR)
        try:
            _predictor = AntiSpoofPredict(device_id=0)
        finally:
            os.chdir(original_cwd)

        _image_cropper = CropImage()
        _parse_model_name = parse_model_name
        _loaded = True

        logger.info("✅ Liveness detection model loaded successfully")
        logger.info(f"   Model dir: {_MODEL_DIR}")

    except Exception as e:
        logger.error(f"❌ Failed to load liveness detection: {e}")
        raise RuntimeError(
            "Could not initialize liveness detection. "
            f"Make sure the Silent-Face-Anti-Spoofing repo is cloned at: {_REPO_DIR}"
        ) from e

    finally:
        # ─── STEP 5: Remove repo from sys.path ────────────────────────
        if _REPO_DIR in sys.path:
            sys.path.remove(_REPO_DIR)

        # ─── STEP 6: Restore our project's `src` package ──────────────
        # Critical subtlety: we OVERWRITE sys.modules['src'] back to our
        # project's src package, but we DO NOT delete the repo's submodule
        # entries (like 'src.anti_spoof_predict', 'src.model_lib.MiniFASNet').
        #
        # Why keep them? PyTorch uses pickle to deserialize model weights.
        # Pickle needs to find the model class by its full module path
        # (e.g., 'src.model_lib.MiniFASNet.MiniFASNetV2'). If we removed
        # these entries, torch.load() would fail later during inference.
        #
        # Why is this safe? Python's sys.modules is a FLAT dict — it looks
        # up modules by their EXACT dotted key, NOT by traversing the parent
        # package. So sys.modules['src'] can point to our project's src/
        # while sys.modules['src.model_lib.MiniFASNet'] still points to
        # the repo's model class. They don't interfere with each other.
        if 'src' in saved_src_modules:
            sys.modules['src'] = saved_src_modules['src']
        # Restore our project's submodules (src.liveness, src.face_utils, etc.)
        for key, mod in saved_src_modules.items():
            if key != 'src':
                sys.modules[key] = mod


# ════════════════════════════════════════════════════════════════════════════
# PUBLIC API
# ════════════════════════════════════════════════════════════════════════════

def check_liveness(image_path: str) -> dict:
    """
    Check whether a face in the given image is REAL or FAKE.

    This runs two anti-spoofing models at different scales and fuses
    their predictions for a more robust result.

    Args:
        image_path: Path to a JPEG/PNG image file containing a face.

    Returns:
        dict with keys:
            - is_real (bool): True if the face appears to be a live person
            - score (float): Confidence score (0.0 - 1.0).
                             Higher = more confident in the prediction.
            - label (str): "RealFace" or "FakeFace"

    Raises:
        RuntimeError: If the anti-spoofing library isn't properly set up.
        FileNotFoundError: If the image file doesn't exist.
    """
    # Step 0: Validate input
    if not os.path.exists(image_path):
        raise FileNotFoundError(f"Image not found: {image_path}")

    # Step 1: Load the model (lazy — only on first call)
    _ensure_loaded()

    # Step 2: Read the image
    image = cv2.imread(image_path)
    if image is None:
        raise ValueError(f"Could not read image: {image_path}")

    # Step 3: Detect the face bounding box using RetinaFace
    image_bbox = _predictor.get_bbox(image)

    # Step 4: Run each model and accumulate predictions
    # The repo ships 2 models at different scales (e.g., 2.7_80x80, org_1_80x60).
    # We sum their softmax outputs for an ensemble prediction.
    prediction = np.zeros((1, 3))   # 3 classes: [fake_type_1, real, fake_type_2]

    for model_name in os.listdir(_MODEL_DIR):
        # Skip non-model files
        if not model_name.endswith(".pth"):
            continue

        # Parse the model filename to get input dimensions and scale
        # Example filename: "2.7_80x80_MiniFASNetV2.pth"
        #   → h_input=80, w_input=80, model_type="MiniFASNetV2", scale=2.7
        #
        # NOTE: We use _parse_model_name (saved during _ensure_loaded) instead
        # of `from src.utility import parse_model_name` — because at this point
        # sys.modules['src'] points back to OUR project's src/, not the repo's.
        # Trying to import from src.utility here would fail with the same
        # namespace collision we fixed in _ensure_loaded.
        h_input, w_input, model_type, scale = _parse_model_name(model_name)

        # Crop the face region at the appropriate scale
        param = {
            "org_img": image,
            "bbox": image_bbox,
            "scale": scale,
            "out_w": w_input,
            "out_h": h_input,
            "crop": True,
        }
        if scale is None:
            param["crop"] = False

        img = _image_cropper.crop(**param)

        # Run inference and add to the ensemble prediction
        prediction += _predictor.predict(
            img,
            os.path.join(_MODEL_DIR, model_name)
        )

    # Step 5: Interpret the result
    # label=1 means REAL, label=0 or label=2 means FAKE
    # The score is the average prediction (divided by number of models, which is 2)
    label = np.argmax(prediction)
    score = float(prediction[0][label] / 2)  # Average over 2 models

    is_real = (label == 1)

    result = {
        "is_real": is_real,
        "score": round(score, 4),
        "label": "RealFace" if is_real else "FakeFace",
    }

    logger.info(
        f"Liveness check: {result['label']} "
        f"(score={result['score']:.4f})"
    )

    return result
