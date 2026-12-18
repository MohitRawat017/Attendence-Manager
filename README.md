# 🎯 Face Attendance System

A web-based attendance system that uses **face recognition** + **liveness detection** to identify and log users. Built with [FastAPI](https://fastapi.tiangolo.com/), [ageitgey/face_recognition](https://github.com/ageitgey/face_recognition), and [Silent-Face-Anti-Spoofing](https://github.com/minivision-ai/Silent-Face-Anti-Spoofing).

---

## ✨ Features

| Feature | Description |
|---|---|
| 🔍 **Face Recognition** | 128-dim encoding comparison to identify registered users |
| 🛡️ **Liveness Detection** | Anti-spoofing CNN rejects photos, screens, and printed faces |
| 👥 **Multiple Face Guard** | Rejects login/register if more than one face is in frame |
| 🔄 **Duplicate Registration Guard** | Detects if a face is already registered; offers name update |
| 📋 **Attendance Log** | CSV log of every successful login with timestamps |

---

## 📸 How It Works

### Login Flow
```
Webcam → count_faces() → check_liveness() → recognize_face() → Log attendance
              │                  │                   │
           2+ faces?         FakeFace?           Unknown?
            ⚠ warn            🛡 block            ✕ deny
```

### Register Flow
```
Webcam → count_faces() → check_liveness() → check_existing_face() → save_face_image()
              │                  │                    │
           2+ faces?         FakeFace?           Already exists?
            ⚠ warn            🛡 block            ⚠ offer rename
```

---

## 🛠️ Setup Guide

### Prerequisites
- **Python 3.12+**
- **NVIDIA GPU** (optional but recommended — falls back to CPU automatically)
- **Webcam** (built-in or USB)
- **Visual Studio Build Tools** (for dlib on Windows) — [Download](https://visualstudio.microsoft.com/visual-cpp-build-tools/)
- **uv** package manager — [Install](https://docs.astral.sh/uv/)

---

### Step 1: Clone the repo and the anti-spoofing library

```bash
git clone https://github.com/MohitRawat017/Attendence-Manager.git Attendence-Manager
cd Attendence-Manager

# Clone the liveness detection library (required; it is git-ignored)
git clone --depth 1 https://github.com/minivision-ai/Silent-Face-Anti-Spoofing.git silent_face_anti_spoofing

# Recover files (the repo has large model files that may need a manual checkout)
git -C silent_face_anti_spoofing checkout HEAD -- .

# Create the missing __init__.py files (the repo doesn't ship them)
# Windows (cmd):
echo. > silent_face_anti_spoofing\src\__init__.py
echo. > silent_face_anti_spoofing\src\data_io\__init__.py
echo. > silent_face_anti_spoofing\src\model_lib\__init__.py
# macOS / Linux:
# touch silent_face_anti_spoofing/src/__init__.py silent_face_anti_spoofing/src/data_io/__init__.py silent_face_anti_spoofing/src/model_lib/__init__.py
```

> The anti-spoofing repo and its pretrained model weights are **not included** in
> this repository. The app cannot run liveness checks without them.

---

### Step 2: Create a virtual environment

```bash
python -m venv .venv
.venv\Scripts\activate       # Windows
# source .venv/bin/activate  # macOS/Linux
```

Or with uv:
```bash
uv venv
```

---

### Step 3: Install dlib (Windows — must be done FIRST)

Download the correct `.whl` for your Python version from:  
👉 https://github.com/z-mahmud22/Dlib_Windows_Python3.x

```bash
uv pip install C:/path/to/your/downloaded_dlib_file.whl
uv pip install face_recognition
```

---

### Step 4: Install PyTorch (GPU)

```bash
# CUDA 12.6 (NVIDIA driver 520+):
uv pip install torch torchvision --index-url https://download.pytorch.org/whl/cu126

# CPU-only (slower but works without a GPU):
# uv pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
```

---

### Step 5: Install remaining dependencies

```bash
uv pip install -r requirements.txt
```

---

### Step 6: Run

```bash
uv run main.py
# or: python main.py
```

Open **http://localhost:5000** in your browser.

---

## 🚀 Usage

### Register a New User
1. Open http://localhost:5000
2. Position your face clearly in front of the webcam (one face only)
3. Click **"Register New User"**
4. Verify your photo in the preview, type your name, click **"Accept"**

### Login (Mark Attendance)
1. Position your face in front of the webcam
2. Click **"Login"**
3. ✅ Recognized → "Welcome, \<name\>!" — attendance is logged
4. ✕ Unknown → "Unknown user, please register"
5. 🛡 Spoof → "Spoof detected!" — login blocked

### View Attendance Log
- Click **"View Attendance Log"** on the main page
- Raw JSON: **http://localhost:5000/api/attendance**
- CSV file: `data/attendance_log.csv`

---

## 📁 Project Structure

```
Attendence-Manager/
├── main.py                          # Entry point — starts FastAPI server
├── requirements.txt                 # Python dependencies
│
├── src/
│   ├── __init__.py
│   ├── app.py                       # FastAPI routes (login, register, attendance)
│   ├── face_utils.py                # Face encoding & recognition helpers
│   └── liveness.py                  # Anti-spoofing wrapper (Silent-Face-Anti-Spoofing)
│
├── silent_face_anti_spoofing/       # Cloned 3rd-party anti-spoofing library
│   ├── src/                         # MiniFASNet model code
│   └── resources/
│       ├── anti_spoof_models/       # Pretrained .pth weights
│       └── detection_model/         # RetinaFace face detector (.caffemodel)
│
├── static/
│   ├── index.html                   # Frontend UI
│   ├── css/style.css                # Dark theme + glassmorphism
│   └── js/app.js                    # Webcam capture, API calls, modals
│
├── data/
│   ├── known_people/                # Registered face images (created on startup; not committed)
│   ├── unknown_people/              # Temp login snapshots (created on startup; not committed)
│   └── attendance_log.csv           # Login records (name, timestamp; tracked sample)
│
└── flow.md                          # Detailed code walkthrough & reading guide
```

---

## 🔧 API Reference

| Method | Endpoint | Request Body | Response |
|--------|----------|-------------|----------|
| `GET` | `/` | — | Serves web UI |
| `POST` | `/api/login` | `{ "image_data": "<base64>" }` | `{ recognized, multiple_faces, spoof_detected, name, message }` |
| `POST` | `/api/register` | `{ "image_data": "<base64>", "username": "...", "force": false }` | `{ success, multiple_faces, spoof_detected, already_exists, message }` |
| `GET` | `/api/attendance` | — | `{ "records": [{ "name", "timestamp" }, ...] }` |

> `force: true` on `/api/register` overwrites an existing registration (used for name updates).

---

## ⚠️ Limitations

- **Third-party setup required:** liveness detection needs the cloned Silent-Face-Anti-Spoofing repo, its model weights, and its missing `__init__.py` files (Step 1).
- **No automated tests:** the repository has no test suite; verification is manual in the browser.
- **Local single-user app:** there is no authentication, no database, and no multi-user isolation. Registered faces are stored as plain JPEG files under `data/known_people/`, and attendance is an append-only CSV.
- **Platform notes:** the setup steps are written for Windows (`dlib` wheel, PowerShell activation). Steps 2-5 work on macOS/Linux with the printed alternatives.
- **No license file** is present in this repository.

---

## ⚠️ Troubleshooting

| Problem | Solution |
|---------|----------|
| `ModuleNotFoundError: face_recognition` | Install dlib first (Step 3), then `uv pip install face_recognition` |
| `No module named 'src.anti_spoof_predict'` | The repo's `__init__.py` files are missing — run the `echo.` commands in Step 1 |
| `Can't open "./resources/detection_model/deploy.prototxt"` | Same as above — `__init__.py` files missing, OR `silent_face_anti_spoofing/` wasn't cloned |
| Camera not working | Check browser permissions — allow camera access |
| "No face detected" on register | Ensure good lighting and face is clearly visible |
| Server won't start | Check port 5000 is free, or change it in `main.py` |
| Liveness check very slow first time | Normal — PyTorch loads the model on first call (~2-3s). Subsequent calls are ~50ms |
| Spoof false positive (real face flagged) | Try better lighting, look directly at camera, ensure face fills the frame |

---

## 📚 Key Concepts

| Concept | Where to read | What it means |
|---|---|---|
| **Face encoding** | `face_utils.py: encode_face()` | 128 floats that uniquely describe a face |
| **Face distance** | `face_utils.py: recognize_face()` | Euclidean distance between two encodings; < 0.6 = match |
| **Base64 images** | `app.py: decode_base64_image()` | How browsers send binary image data over JSON |
| **Liveness detection** | `liveness.py: check_liveness()` | Two MiniFASNet CNNs vote on real vs fake face |
| **Anti-spoofing** | `silent_face_anti_spoofing/src/` | Multi-scale MiniFASNet + RetinaFace face detector |
| **WebRTC** | `app.js: initWebcam()` | `getUserMedia()` API to access the webcam |

> 📖 For a detailed code walkthrough, reading order, and flow diagrams — see **[flow.md](flow.md)**