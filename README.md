# 🎯 Face Attendance System

A web-based attendance system that uses **face recognition** to identify and log users. Built with [FastAPI](https://fastapi.tiangolo.com/) and the [ageitgey/face_recognition](https://github.com/ageitgey/face_recognition) library.

---

## 📸 How It Works

1. **Register** — Capture your face via webcam and enter a username. Your photo is saved to `data/known_people/<username>.jpg`.
2. **Login** — Capture your face via webcam. The system compares it against all registered faces using 128-dimensional face encodings.
3. **Attendance Log** — Each successful login is recorded in `data/attendance_log.csv` with a timestamp.

### Recognition Flow
```
Webcam Frame → face_recognition.face_encodings() → 128-dim vector
                                                        ↓
                        face_recognition.compare_faces(known_faces, unknown_face)
                                                        ↓
                                               Match found? → Log attendance
                                               No match?   → "Unknown user"
```

---

## 🛠️ Setup Guide (Step-by-Step)

### Prerequisites
- **Python 3.12+**
- **pip** or **uv** (package manager)
- **Webcam** (built-in or USB)
- **Visual Studio Build Tools** (for dlib on Windows) — [Download](https://visualstudio.microsoft.com/visual-cpp-build-tools/)

### Step 1: Clone and Navigate
```bash
cd "d:/vs code/Attendance_Manager"
```

### Step 2: Create Virtual Environment (if not already done)
```bash
python -m venv .venv
.venv\Scripts\activate       # Windows
# source .venv/bin/activate  # macOS/Linux
```

### Step 3: Install dlib (Windows — must be done FIRST)
Download the correct `.whl` file for your Python version from:  
👉 https://github.com/z-mahmud22/Dlib_Windows_Python3.x

Then install it:
```bash
pip install C:/path/to/your/downloaded_dlib_file.whl
```

### Step 4: Install face_recognition
```bash
pip install face_recognition
```

### Step 5: Install Remaining Dependencies
```bash
pip install -r requirements.txt
```

This installs: `fastapi`, `uvicorn`, `opencv-python`, `Pillow`, `numpy`, `python-multipart`

### Step 6: Run the Application
```bash
python main.py
```
The server starts at **http://localhost:5000**

---

## 🚀 Usage

### Register a New User
1. Open **http://localhost:5000** in your browser
2. Position your face in front of the webcam
3. Click **"Register New User"**
4. Verify your photo looks good in the preview
5. Type your name and click **"Accept"**
6. Your face image is saved to `data/known_people/<name>.jpg`

### Login (Mark Attendance)
1. Position your face in front of the webcam
2. Click **"Login"**
3. If recognized → "Welcome, \<name\>!" and attendance is logged
4. If not recognized → "Unknown user!" prompt

### View Attendance Log
- Click **"View Attendance Log"** on the main page
- Or visit **http://localhost:5000/api/attendance** for raw JSON
- CSV file is at `data/attendance_log.csv`

---

## 📁 Project Structure

```
Attendance_Manager/
├── main.py                  # Entry point — starts the FastAPI server
├── requirements.txt         # Python dependencies
├── src/
│   ├── __init__.py          # Package init
│   ├── app.py               # FastAPI routes (login, register, attendance)
│   └── face_utils.py        # Face encoding & recognition helpers
├── static/
│   ├── index.html           # Frontend UI
│   ├── css/style.css        # Styling (dark theme + glassmorphism)
│   └── js/app.js            # Webcam capture & API calls
└── data/
    ├── known_people/        # Registered face images (<name>.jpg)
    ├── unknown_people/      # Temp directory for login snapshots
    └── attendance_log.csv   # Login records (name, timestamp)
```

---

## 🔧 API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET`  | `/` | Serves the web UI |
| `POST` | `/api/login` | Send `{ "image_data": "<base64>" }` — returns recognition result |
| `POST` | `/api/register` | Send `{ "image_data": "<base64>", "username": "..." }` — registers face |
| `GET`  | `/api/attendance` | Returns `{ "records": [...] }` of all attendance entries |

---

## ⚠️ Troubleshooting

| Problem | Solution |
|---------|----------|
| `ModuleNotFoundError: face_recognition` | Install dlib first (Step 3), then `pip install face_recognition` |
| Camera not working | Check browser permissions — allow camera access |
| "No face detected" on register | Ensure good lighting and face is clearly visible |
| Server won't start | Make sure port 5000 is free, or change the port in `main.py` |
| Import error for `src.app` | Make sure `src/__init__.py` exists |

---

## 📚 Key Concepts (for learning)

- **face_recognition library** — Wraps dlib's deep learning face detection + encoding
- **128-dim face encoding** — Each face is represented as a vector of 128 numbers. Similar faces have small Euclidean distance between their vectors
- **compare_faces()** — Returns True if distance < 0.6 (configurable tolerance)
- **FastAPI** — Modern async Python web framework with automatic API docs at `/docs`
- **WebRTC** — Browser API for accessing the webcam (`navigator.mediaDevices.getUserMedia`)
- **Base64 encoding** — Binary image data encoded as a text string for JSON transport

# Attendence-Manager