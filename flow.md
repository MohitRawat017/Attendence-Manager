# Face Attendance System — Code Flow Guide

A reading map for understanding how the system works end-to-end.

---

## 🗂️ Project Structure

```
Attendance_Manager/ 
├── main.py                   ← Entry point (starts the server)
├── requirements.txt          ← All dependencies
│
├── src/
│   ├── app.py                ← FastAPI backend (all API logic)
│   ├── face_utils.py         ← Face recognition helpers (pure functions)
│   └── liveness.py           ← Anti-spoofing wrapper (detects fake faces)
│
├── silent_face_anti_spoofing/ ← Cloned anti-spoofing library (3rd party)
│   ├── src/                  ← Their model code (MiniFASNet, RetinaFace, etc.)
│   └── resources/            ← Pretrained models (.pth + .caffemodel)
│
├── static/
│   ├── index.html            ← The single HTML page (UI structure)
│   ├── css/style.css         ← All visual styling
│   └── js/app.js             ← Frontend logic (webcam, API calls, modals)
│
└── data/
    ├── known_people/         ← Registered face images (alice.jpg, bob.jpg...)
    ├── unknown_people/       ← Temp files used during login/register
    └── attendance_log.csv    ← Login timestamps
```

---

## 📖 Recommended Reading Order

### Step 1 — Start with `main.py`
**Why:** It's 5 lines — just starts the server. Gets you oriented.

```
main.py → runs uvicorn → loads src/app.py → serves everything
```

---

### Step 2 — Read `src/face_utils.py` (top-to-bottom)

This is the **brain** of the system. Read the module docstring first, then each function in order:

| Function | What it does | Read it to understand... |
|---|---|---|
| `encode_face()` | Loads an image → 128-number vector | How a face becomes math |
| `count_faces()` | Counts faces in an image | Guard for multiple people in frame |
| `get_all_known_faces()` | Loads all registered users | How known faces are loaded at login time |
| `recognize_face()` | Compares unknown face to all known | The core matching algorithm |
| `check_existing_face()` | Detects duplicate registrations | Re-registration guard |
| `delete_face_image()` | Deletes an old registration | Used when updating a name |
| `save_face_image()` | Saves registration to disk | Simple file write |

> 💡 **Key concept:** A face is never stored as a face. It's stored as a list of **128 numbers** (the "encoding"). Two faces match if the distance between their encodings is < 0.6.

---

### Step 3 — Read `src/liveness.py`

This is the **anti-spoofing wrapper**. It bridges our app with the cloned Silent-Face-Anti-Spoofing library.

| Function | What it does | Read it to understand... |
|---|---|---|
| `_ensure_loaded()` | Lazily loads the anti-spoofing models | Why we delay model loading |
| `check_liveness()` | Runs 2 CNN models to detect fake faces | How a photo/screen is distinguished from a real face |

> 💡 **Key concept:** Two MiniFASNet models at different scales vote on whether a face is real or fake. Their softmax outputs are averaged. Label 1 = real, labels 0/2 = fake.

---

### Step 4 — Read `src/app.py` (section by section)

The file is organized into clear sections — read in this order:

1. **Lines 1–55** — Module docstring + config (`KNOWN_FACES_DIR`, `ATTENDANCE_LOG`, etc.)
2. **Lines 56–95** — Pydantic models (`LoginRequest`, `RegisterRequest`) → defines what JSON the frontend sends
3. **Lines 96–155** — Helper functions (`log_attendance`, `decode_base64_image`)
4. **Lines 156–230** — `POST /api/login` endpoint — includes multi-face check, **liveness check**, then recognition
5. **Lines 231–340** — `POST /api/register` endpoint — includes multi-face check, **liveness check**, then registration
6. **Lines 341–end** — `GET /api/attendance` + static file serving

---

### Step 5 — Read `static/index.html`

Skim it — it's mostly structure. Focus on:
- The **modal IDs** (e.g., `modal-login-result`, `modal-already-exists`) — these are what JS shows/hides
- The **button `onclick` handlers** — they tell you which JS functions get called

---

### Step 5 — Read `static/js/app.js` (section by section)

| Section | Function(s) | What to understand |
|---|---|---|
| Webcam | `initWebcam()` | How the browser asks for camera access |
| Snapshot | `captureSnapshot()` | Canvas trick to freeze a video frame |
| Login | `handleLogin()` | Full login flow from click → API → modal |
| Register | `handleRegister()` → `submitRegistration()` | Two-step register flow |
| Name update | `submitNameUpdate()` | Edge case: re-register with new name |
| Attendance | `loadAttendance()` | Simple fetch + table population |
| Modals | `showModal()`, `closeModal()` | Just display:flex / display:none |

> 💡 **Key concept:** `captureSnapshot()` draws the live video to a hidden `<canvas>`, then calls `.toDataURL('image/jpeg')` to get a base64 string. That string is what gets sent to the backend.

---

## 🔄 Full System Flow

### Login Flow
```
[User clicks Login]
        │
        ▼
captureSnapshot()          ← Grabs frame from <video>, converts to base64
        │
        ▼
POST /api/login            ← Sends { image_data: "base64..." }
        │
        ▼
decode_base64_image()      ← base64 string → raw JPEG bytes
        │
        ▼
Save to _temp_login.jpg    ← face_recognition needs a file path
        │
        ▼
count_faces()              ← Are there 0, 1, or 2+ faces?
   ├─ 0 → "No face detected"
   ├─ 2+ → "Multiple faces!" ⚠
   └─ 1 → continue ▼
        │
        ▼
check_liveness()           ← Is this a real face or a photo/screen?
   └─ FakeFace → "Spoof detected!" 🛡 (score shown)
        │
        ▼  (real face)
recognize_face()
   ├─ encode_face()         ← Load temp image → 128-number vector
   ├─ get_all_known_faces() ← Load all registered users' encodings
   ├─ compare_faces()       ← Boolean list: [True, False, True...]
   └─ face_distance()       ← Pick closest True match
        │
        ├─ Match found → log_attendance() → "Welcome, alice!" ✓
        └─ No match    → "Unknown user!" ✗
```

### Register Flow
```
[User clicks Register]
        │
        ▼
captureSnapshot()          ← Same as login
        │
        ▼
Show modal-register        ← User sees their photo + name input
        │
        ▼
[User types name, clicks Accept]
        │
        ▼
POST /api/register          ← Sends { image_data, username, force: false }
        │
        ▼
count_faces()              ← Multi-face guard (same as login)
        │
        ▼
check_liveness()           ← Anti-spoofing guard (same as login)
   └─ FakeFace → "Spoof detected!" 🛡
        │
        ▼  (real face)
encode_face()              ← Can we detect a face at all?
   └─ None → "No face detected, try again"
        │
        ▼
check_existing_face()      ← Is this face already registered?
   └─ Yes → { already_exists: true, existing_name: "alice" }
            → Show modal-already-exists ⚠
            → User enters new name → POST with force: true
            → delete_face_image("alice") then save new
        │
        ▼  (new user, or force=true)
save_face_image()          ← Write JPEG to data/known_people/<name>.jpg
        │
        ▼
"Registered successfully!" ✓
```

---

## 🔑 Key Concepts to Understand

| Concept | Where to read | What it means |
|---|---|---|
| **Face encoding** | `face_utils.py: encode_face()` | 128 floats that uniquely describe a face |
| **Face distance** | `face_utils.py: recognize_face()` | Euclidean distance between two encodings; < 0.6 = match |
| **Base64 images** | `app.py: decode_base64_image()` | How browsers send binary image data over JSON |
| **Glassmorphism** | `style.css: .modal-card` | `backdrop-filter: blur()` + semi-transparent bg |
| **WebRTC** | `app.js: initWebcam()` | `getUserMedia()` API to access the webcam |
| **Pydantic models** | `app.py: LoginRequest` | FastAPI uses these to auto-validate incoming JSON |
| **numpy/dlib compat** | `face_utils.py: encode_face()` docstring | Why we use `cv2.imread()` instead of PIL |
| **Anti-spoofing** | `liveness.py: check_liveness()` | How MiniFASNet detects photos/screens |

---

## ⚠️ Important Notes

1. **`cv2.imread()` is required** — dlib 19.24 is incompatible with numpy 2.x. OpenCV's arrays bypass this issue. See the docstring in `encode_face()`.

2. **numpy was downgraded** — The venv uses `numpy==1.26.4` (not 2.x) because `dlib 19.24` was compiled against numpy 1.x.

3. **`force=True` deletes old data** — When updating a name, the old `.jpg` file is permanently deleted. There's no undo.

4. **Attendance is append-only** — `attendance_log.csv` only grows. The same person can appear multiple times (each login is a new row).

5. **Liveness detection uses PyTorch** — The anti-spoofing model requires `torch` and `torchvision`. It uses GPU (CUDA) if available, otherwise CPU. First inference is slower (~2s) due to model loading; subsequent calls are ~50ms.

6. **`silent_face_anti_spoofing/` is a cloned repo** — Don't modify files inside it. All integration goes through `src/liveness.py` as a thin wrapper.
