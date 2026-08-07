/**
 * app.js — Frontend Logic for Face Attendance System
 * ====================================================
 * This file handles ALL the frontend interactivity:
 * 
 * 1. WEBCAM ACCESS — Uses the WebRTC API (navigator.mediaDevices.getUserMedia)
 *    to access the user's camera and display the live feed.
 * 
 * 2. SNAPSHOT CAPTURE — When Login or Register is clicked, we grab a single
 *    frame from the <video> element by drawing it onto a hidden <canvas>,
 *    then converting it to a base64-encoded JPEG string.
 * 
 * 3. API COMMUNICATION — Sends the base64 image to the FastAPI backend
 *    via fetch() POST requests to /api/login or /api/register.
 * 
 * 4. MODAL MANAGEMENT — Shows/hides the various modal dialogs based on
 *    the server's response (welcome, unknown, register, success).
 * 
 * Flow (matching the flowchart):
 *   ┌─────────┐
 *   │ Webcam  │──► [Login] ──► POST /api/login ──► { recognized? }
 *   │  Feed   │                                      ├─ yes: "Welcome, <name>"
 *   │         │                                      └─ no:  "Unknown user!"
 *   │         │──► [Register] ──► Show register modal
 *   │         │                   ├─ [Accept] ──► POST /api/register ──► "Success!"
 *   └─────────┘                   └─ [Try Again] ──► back to webcam
 */


// ─────────────────────────────────────────────
// GLOBAL VARIABLES
// ─────────────────────────────────────────────
// We store the current captured frame data here so it's accessible
// across different functions (capture → register → submit).
let currentSnapshotData = null;


// ─────────────────────────────────────────────
// 1. WEBCAM INITIALIZATION
// ─────────────────────────────────────────────

/**
 * Initialize the webcam by requesting camera access from the browser.
 * 
 * How WebRTC camera access works:
 * 1. We call navigator.mediaDevices.getUserMedia({ video: true })
 * 2. The browser prompts the user: "Allow this site to use your camera?"
 * 3. If allowed, we get a MediaStream object containing the video feed
 * 4. We attach this stream to the <video> element's srcObject property
 * 5. The video element starts displaying the live camera feed
 * 
 * The camera resolution is set to 640x480 to balance quality and performance.
 * Higher resolutions would give better face recognition but slower processing.
 */
async function initWebcam() {
    const video = document.getElementById('webcam');
    const overlay = document.getElementById('webcam-overlay');

    try {
        // Request camera access with specific constraints
        // "video: { ... }" specifies the desired resolution
        // "audio: false" because we don't need microphone access
        const stream = await navigator.mediaDevices.getUserMedia({
            video: {
                width: { ideal: 640 },   // Preferred width in pixels
                height: { ideal: 480 },  // Preferred height in pixels
                facingMode: 'user'        // 'user' = front camera, 'environment' = back camera
            },
            audio: false
        });

        // Attach the camera stream to the video element
        // Once set, the <video autoplay> element starts showing the feed
        video.srcObject = stream;

        // Wait for the video to actually start playing before hiding the overlay
        video.onloadedmetadata = () => {
            overlay.style.display = 'none';  // Hide "Initializing camera..." message
        };

    } catch (error) {
        // Camera access was denied or the device has no camera
        console.error('Webcam error:', error);
        overlay.innerHTML = `
            <p style="color: var(--red-primary);">⚠ Camera access denied</p>
            <p style="font-size: 0.85rem;">Please allow camera access and refresh the page.</p>
        `;
    }
}


// ─────────────────────────────────────────────
// 2. SNAPSHOT CAPTURE
// ─────────────────────────────────────────────

/**
 * Capture a single frame from the live webcam feed and convert it to base64.
 * 
 * How this works:
 * 1. We have a hidden <canvas> element in the HTML.
 * 2. We set the canvas dimensions to match the video.
 * 3. We use canvas.getContext('2d').drawImage(video, ...) to "paint" the
 *    current video frame onto the canvas.
 * 4. We call canvas.toDataURL('image/jpeg') which converts the canvas
 *    pixels into a base64-encoded JPEG string.
 * 
 * Why JPEG and not PNG?
 * - JPEG is lossy but much smaller file size (important for network transfer)
 * - The quality parameter (0.92) gives us 92% quality, which is plenty
 *   for face recognition while keeping the data compact
 * 
 * The result looks like: "data:image/jpeg;base64,/9j/4AAQSkZJRg..."
 * We send this entire string to the backend, which strips the prefix
 * and decodes the base64 part back into raw JPEG bytes.
 * 
 * @returns {string|null} Base64 data URL of the captured frame, or null if failed
 */
function captureSnapshot() {
    const video = document.getElementById('webcam');
    const canvas = document.getElementById('snapshot-canvas');

    // Safety check: make sure the video is actually playing
    if (!video.srcObject || video.readyState < 2) {
        alert('Camera is not ready. Please wait for the camera to initialize.');
        return null;
    }

    // Set canvas dimensions to match the actual video feed
    // video.videoWidth/Height give us the real stream resolution
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;

    // Draw the current video frame onto the canvas
    // getContext('2d') gives us the Canvas 2D drawing API
    const ctx = canvas.getContext('2d');
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

    // Convert the canvas content to a base64-encoded JPEG string
    // Quality of 0.92 (92%) provides a good balance of quality and file size
    const dataUrl = canvas.toDataURL('image/jpeg', 0.92);

    return dataUrl;
}


// ─────────────────────────────────────────────
// 3. LOGIN FLOW
// ─────────────────────────────────────────────

/**
 * Handle the "Login" button click.
 * 
 * This implements the left branch of the flowchart:
 * [Webcam] → [Login clicked] → capture frame → send to /api/login
 *   → if recognized: show "Welcome, <username>" modal
 *   → if not recognized: show "Unknown user!" modal
 * 
 * The backend does the heavy lifting:
 * 1. Decodes the base64 image
 * 2. Saves it as a temp file
 * 3. Encodes the face using face_recognition
 * 4. Compares against all known faces in data/known_people/
 * 5. Returns { recognized: true/false, name, message }
 */
async function handleLogin() {
    // Step 1: Capture the current webcam frame
    const snapshot = captureSnapshot();
    if (!snapshot) return;  // Camera not ready

    // Step 2: Show the processing spinner modal
    showModal('modal-processing');

    try {
        // Step 3: Send the captured image to the backend
        const response = await fetch('/api/login', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ image_data: snapshot })
        });

        // Step 4: Parse the JSON response
        const data = await response.json();

        // Step 5: Hide the processing spinner
        closeModal('modal-processing');

        // Step 5.5: EDGE CASE — Multiple faces detected
        // If the backend detected more than one face, show a warning modal
        // instead of the login result. The user needs to ensure only one
        // person is in frame for reliable face recognition.
        if (data.multiple_faces) {
            document.getElementById('multiple-faces-message').textContent = data.message;
            showModal('modal-multiple-faces');
            return;
        }

        // Step 5.6: LIVENESS CHECK — Spoof detected
        // If the anti-spoofing model detected a fake face (photo, screen, mask)
        if (data.spoof_detected) {
            document.getElementById('spoof-message').textContent = data.message;
            showModal('modal-spoof-detected');
            return;
        }

        // Step 6: Show the appropriate result modal
        const iconEl = document.getElementById('login-result-icon');
        const messageEl = document.getElementById('login-result-message');

        if (data.recognized) {
            // ✅ Face was recognized — show welcome message
            iconEl.className = 'modal-icon success-icon';
            iconEl.textContent = '✓';
            messageEl.textContent = data.message;
        } else {
            // ❌ Face not recognized — show unknown user message
            iconEl.className = 'modal-icon error-icon';
            iconEl.textContent = '✕';
            messageEl.textContent = data.message;
        }

        showModal('modal-login-result');

    } catch (error) {
        // Network error or server crash
        closeModal('modal-processing');
        console.error('Login error:', error);
        alert('An error occurred during login. Check the console for details.');
    }
}


// ─────────────────────────────────────────────
// 4. REGISTRATION FLOW
// ─────────────────────────────────────────────

/**
 * Handle the "Register New User" button click.
 * 
 * This implements the right branch of the flowchart:
 * [Webcam] → [Register clicked] → capture frame → show registration modal
 *   → User enters username
 *   → [Accept] → send to /api/register → "Registered successfully!"
 *   → [Try Again] → go back to webcam feed
 * 
 * At this stage, we only capture the snapshot and show the modal.
 * The actual registration API call happens in submitRegistration().
 */
function handleRegister() {
    // Step 1: Capture the current webcam frame
    const snapshot = captureSnapshot();
    if (!snapshot) return;  // Camera not ready

    // Step 2: Store the snapshot data globally so submitRegistration() can access it
    currentSnapshotData = snapshot;

    // Step 3: Display the captured snapshot in the registration modal
    // This lets the user see what photo will be saved for their profile
    document.getElementById('register-snapshot').src = snapshot;

    // Step 4: Clear any previously entered username
    document.getElementById('register-username').value = '';

    // Step 5: Show the registration modal with the snapshot and input field
    showModal('modal-register');
}


/**
 * Submit the registration to the backend.
 * 
 * Called when the user clicks "Accept" in the registration modal.
 * Sends both the captured face image and the entered username to /api/register.
 * 
 * The backend will:
 * 1. Decode the base64 image
 * 2. Verify a face is detectable (reject if no face found)
 * 3. Save the image as data/known_people/<username>.jpg
 * 4. Return success or failure
 */
async function submitRegistration() {
    // Step 1: Get the username from the input field
    const username = document.getElementById('register-username').value.trim();

    // Step 2: Validate — username can't be empty
    if (!username) {
        alert('Please enter a username.');
        return;
    }

    // Step 3: Make sure we have a captured snapshot
    if (!currentSnapshotData) {
        alert('No snapshot captured. Please try again.');
        return;
    }

    // Step 4: Close the register modal and show processing spinner
    closeModal('modal-register');
    showModal('modal-processing');

    try {
        // Step 5: Send the image + username to the backend
        const response = await fetch('/api/register', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                image_data: currentSnapshotData,
                username: username
            })
        });

        // Step 6: Parse the response
        const data = await response.json();

        // Step 7: Hide the processing spinner
        closeModal('modal-processing');

        // Step 7.5: EDGE CASE — Multiple faces detected
        if (data.multiple_faces) {
            document.getElementById('multiple-faces-message').textContent = data.message;
            showModal('modal-multiple-faces');
            currentSnapshotData = null;
            return;
        }

        // Step 7.6: LIVENESS CHECK — Spoof detected
        if (data.spoof_detected) {
            document.getElementById('spoof-message').textContent = data.message;
            showModal('modal-spoof-detected');
            currentSnapshotData = null;
            return;
        }

        // Step 7.7: EDGE CASE — Face already registered under different name
        // Show the "already exists" modal so the user can choose to update their name
        if (data.already_exists) {
            document.getElementById('already-exists-message').textContent = data.message;
            document.getElementById('update-username').value = '';
            // We keep currentSnapshotData alive so submitNameUpdate() can reuse it
            showModal('modal-already-exists');
            return;
        }

        if (data.success) {
            // ✅ Registration successful — show success modal
            document.getElementById('register-success-message').textContent = data.message;
            showModal('modal-register-success');
        } else {
            // ❌ Registration failed (no face detected, etc.)
            const iconEl = document.getElementById('login-result-icon');
            const messageEl = document.getElementById('login-result-message');
            iconEl.className = 'modal-icon error-icon';
            iconEl.textContent = '✕';
            messageEl.textContent = data.message;
            showModal('modal-login-result');
        }

    } catch (error) {
        closeModal('modal-processing');
        console.error('Registration error:', error);
        alert('An error occurred during registration. Check the console for details.');
    }

    // Step 8: Clear the stored snapshot data
    currentSnapshotData = null;
}


/**
 * Handle the "Update Name" button in the already-exists modal.
 * 
 * This is called when the user's face is already registered and they
 * want to change their name. We send the same image again with
 * force=true, which tells the backend to:
 * 1. Delete the old registration image
 * 2. Save the new one under the new name
 */
async function submitNameUpdate() {
    // Step 1: Get the new username from the update input field
    const newUsername = document.getElementById('update-username').value.trim();

    if (!newUsername) {
        alert('Please enter a new name.');
        return;
    }

    // Step 2: Make sure we still have the snapshot data from the original attempt
    if (!currentSnapshotData) {
        alert('Snapshot data lost. Please try registering again.');
        closeModal('modal-already-exists');
        return;
    }

    // Step 3: Close the already-exists modal and show processing
    closeModal('modal-already-exists');
    showModal('modal-processing');

    try {
        // Step 4: Send the registration request with force=true
        // force=true tells the backend to delete the old registration
        // and save this face under the new name
        const response = await fetch('/api/register', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                image_data: currentSnapshotData,
                username: newUsername,
                force: true  // ← This flag allows overwriting existing registrations
            })
        });

        const data = await response.json();
        closeModal('modal-processing');

        if (data.success) {
            // ✅ Name updated successfully
            document.getElementById('register-success-message').textContent = data.message;
            showModal('modal-register-success');
        } else {
            // ❌ Something went wrong
            const iconEl = document.getElementById('login-result-icon');
            const messageEl = document.getElementById('login-result-message');
            iconEl.className = 'modal-icon error-icon';
            iconEl.textContent = '✕';
            messageEl.textContent = data.message;
            showModal('modal-login-result');
        }

    } catch (error) {
        closeModal('modal-processing');
        console.error('Name update error:', error);
        alert('An error occurred while updating the name.');
    }

    // Step 5: Clear the stored snapshot
    currentSnapshotData = null;
}


/**
 * Handle the "Try Again" button in the registration modal.
 * 
 * Simply closes the registration modal, returning the user to the
 * main webcam view so they can take a better photo.
 */
function tryAgainRegister() {
    closeModal('modal-register');
    currentSnapshotData = null;
}


// ─────────────────────────────────────────────
// 5. ATTENDANCE LOG
// ─────────────────────────────────────────────

/**
 * Load and display the attendance log from the backend.
 * 
 * Calls GET /api/attendance which returns:
 * { records: [ { name: "alice", timestamp: "2026-02-24 20:15:30" }, ... ] }
 * 
 * We then populate the HTML table with these records.
 */
async function loadAttendance() {
    const logDiv = document.getElementById('attendance-log');
    const tbody = document.getElementById('attendance-body');

    try {
        // Fetch attendance data from the backend
        const response = await fetch('/api/attendance');
        const data = await response.json();

        // Clear any existing table rows
        tbody.innerHTML = '';

        if (data.records.length === 0) {
            // No records yet — show a friendly empty state message
            tbody.innerHTML = `
                <tr>
                    <td colspan="2" class="attendance-empty">
                        No attendance records yet. Login to start tracking!
                    </td>
                </tr>
            `;
        } else {
            // Populate the table with attendance records
            // We iterate in reverse so the most recent record appears at the top
            data.records.reverse().forEach(record => {
                const row = document.createElement('tr');
                row.innerHTML = `
                    <td>${escapeHtml(record.name)}</td>
                    <td>${escapeHtml(record.timestamp)}</td>
                `;
                tbody.appendChild(row);
            });
        }

        // Toggle the table visibility (show if hidden, hide if shown)
        logDiv.style.display = logDiv.style.display === 'none' ? 'block' : 'none';

    } catch (error) {
        console.error('Error loading attendance:', error);
        alert('Failed to load attendance log.');
    }
}


// ─────────────────────────────────────────────
// 6. MODAL MANAGEMENT
// ─────────────────────────────────────────────

/**
 * Show a modal dialog by its element ID.
 * 
 * We simply change display from 'none' to 'flex'.
 * The CSS animations (.modal-overlay fadeIn, .modal-card slideUp)
 * handle the smooth appearance automatically.
 * 
 * @param {string} modalId - The HTML id of the modal overlay element
 */
function showModal(modalId) {
    document.getElementById(modalId).style.display = 'flex';
}


/**
 * Close/hide a modal dialog by its element ID.
 * 
 * @param {string} modalId - The HTML id of the modal overlay element
 */
function closeModal(modalId) {
    document.getElementById(modalId).style.display = 'none';
}


// ─────────────────────────────────────────────
// 7. UTILITY FUNCTIONS
// ─────────────────────────────────────────────

/**
 * Escape HTML special characters to prevent XSS (Cross-Site Scripting).
 * 
 * Why is this important?
 * If a user registers with the name "<script>alert('hacked')</script>",
 * and we insert that directly into the HTML with innerHTML, the browser
 * would execute that script. By escaping special characters, we ensure
 * the browser treats the input as plain text, not HTML.
 * 
 * @param {string} text - Raw text that might contain HTML characters
 * @returns {string} Escaped text safe for insertion into HTML
 */
function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;  // textContent auto-escapes special characters
    return div.innerHTML;     // innerHTML returns the escaped version
}


// ─────────────────────────────────────────────
// 8. INITIALIZATION
// ─────────────────────────────────────────────

/**
 * Start the webcam when the page loads.
 * 
 * We use DOMContentLoaded instead of window.onload because:
 * - DOMContentLoaded fires as soon as the HTML is parsed (faster)
 * - window.onload waits for ALL resources (images, CSS, etc.) to load
 * Since we don't need any resources to be loaded before starting the
 * webcam, DOMContentLoaded is the better choice.
 */
document.addEventListener('DOMContentLoaded', () => {
    initWebcam();
});
