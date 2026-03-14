"""
app.py — SafeGuard AI: Main Flask Web Application
Routes: /, /login, /dashboard, /video_feed, /admin, /register,
        /api/status, /api/stop_siren, /api/check_duplicate_face,
        /api/scan_ppe_once, /upload_video
"""

import os
import time
import threading
import json
import base64
from datetime import datetime
from flask import (Flask, render_template, request, redirect,
                   url_for, session, jsonify, Response, flash)
from werkzeug.utils import secure_filename

import config
import database as db
# Heavy imports moved to lazy evaluation below
# from detection   import PPEDetector
# from tracker     import PPETracker
import face_auth
# ... etc
import face_auth
from face_auth   import recognize_face, register_face, decode_base64_frame, check_face_duplicate
from email_alert import send_alert
from sound_alert import trigger_siren, stop_siren, is_siren_active

# ─── App Setup ───────────────────────────────────────────────────────────────
app = Flask(__name__)
app.secret_key = config.SECRET_KEY

# Handle Vercel's read-only filesystem (only /tmp is writable)
UPLOAD_FOLDER = config.UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(config.SNAPSHOT_DIR, exist_ok=True)
os.makedirs(config.WORKER_FACES_DIR, exist_ok=True)

ALLOWED_VIDEO_EXTENSIONS = {"mp4", "avi", "mov", "mkv", "webm"}

# ─── Global State ────────────────────────────────────────────────────────────
IS_VERCEL = os.environ.get("VERCEL") == "1"

detector  = None
tracker   = None
camera    = None
camera_lock = threading.Lock()

# Shared detection state (updated by camera thread, read by routes)
_state = {
    "active"        : False,
    "missing_ppe"   : [],
    "worker_name"   : "Unknown",
    "worker_id"     : None,
    "siren_active"  : False,
    "last_alert_ts" : 0,
    "alert_cooldown": config.EMAIL_COOLDOWN_S,
    "gear_status"   : {"helmet": True, "gloves": True, "vest": True},
    "login_scan_result": None,
    "is_mock"       : IS_VERCEL
}
_state_lock = threading.Lock()


def get_detector():
    global detector
    if detector is None:
        try:
            from detection import PPEDetector
            detector = PPEDetector()
        except Exception as e:
            print(f"[app] Error loading detector: {e}")
            if IS_VERCEL:
                print("[app] Falling back to Mock detector on Vercel")
                class MockDetector:
                    def detect(self, frame): return frame, []
                    def get_missing_ppe(self, dets): return {"missing": [], "found": []}
                    def get_gear_status(self, dets): return {"helmet":True, "gloves":True, "vest":True}
                    def detect_video(self, path, sample_every=15):
                        return {"missing_ppe": [], "frames_analysed": 0, "details": []}
                detector = MockDetector()
    return detector


def get_tracker():
    global tracker
    if tracker is None:
        if IS_VERCEL:
            class MockTracker:
                def update(self, detections, frame): return []
            tracker = MockTracker()
        else:
            from tracker import PPETracker
            tracker = PPETracker()
    return tracker


def get_camera():
    if IS_VERCEL:
        return None
    global camera
    if camera is None or not camera.isOpened():
        import cv2
        try:
            camera = cv2.VideoCapture(0)
            camera.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
            camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        except Exception as e:
            print(f"[app] Error opening camera: {e}")
            return None
    return camera


def release_camera():
    global camera
    if camera and camera.isOpened():
        camera.release()
        camera = None


def _allowed_video(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_VIDEO_EXTENSIONS


# ─── PPE Scan on Login (background) ─────────────────────────────────────────

def scan_ppe_on_login(worker_id, worker_name):
    """
    Called immediately after worker logs in.
    Captures a frame from the live camera, runs PPE detection,
    logs a violation if gear is missing, and stores the result in _state.
    """
    if IS_VERCEL:
        print(f"[app] Skipping server-side login scan on Vercel for {worker_name}")
        return
    
    time.sleep(1.5)   # brief delay so camera is ready
    det = get_detector()

    with camera_lock:
        cap = get_camera()
        if cap is None:
            print(f"[app] Camera not available for login scan ({worker_name})")
            return
        ret, frame = cap.read()

    if not ret or frame is None:
        print("[app] Could not read camera frame for login PPE scan.")
        return

    _, detections = det.detect(frame)
    res = det.get_missing_ppe(detections)
    missing     = res["missing"]
    gear_status = det.get_gear_status(detections)

    # Build human-readable summary (specific to missing gears)
    if missing:
        summary = "Missing: " + ", ".join(missing)
    else:
        summary = "All Gears Proper"

    print(f"[app] Login PPE scan for {worker_name}: {summary}")

    with _state_lock:
        _state["gear_status"]       = gear_status
        _state["missing_ppe"]       = missing
        _state["login_scan_result"] = {
            "missing_ppe": missing,
            "gear_status": gear_status,
            "summary"    : summary,
        }

    # Log to DB (always — even if compliant, so admin sees the scan)
    snap_dir  = config.SNAPSHOT_DIR
    os.makedirs(snap_dir, exist_ok=True)
    snap_file = os.path.join(snap_dir, f"login_{worker_id}_{int(time.time())}.jpg")
    cv2.imwrite(snap_file, frame)

    import cv2
    if missing:
        def _send_bg(wname, miss, snap, gs):
            sent = send_alert(wname, miss, snap)
            db.log_violation(worker_id, wname, miss, snap, sent, gear_status=gs)
        threading.Thread(
            target=_send_bg,
            args=(worker_name, missing, snap_file, gear_status),
            daemon=True,
        ).start()
        if not is_siren_active():
            trigger_siren()
        with _state_lock:
            _state["siren_active"] = True
    else:
        # Log a clean (compliant) scan too so admin can see
        db.log_violation(worker_id, worker_name, [], snap_file, False,
                         gear_status=gear_status)


# ─── Video Stream Generator ──────────────────────────────────────────────────

def generate_frames():
    """MJPEG frame generator for /video_feed endpoint."""
    import cv2
    import numpy as np
    det = get_detector()
    trk = get_tracker()
    snap_dir = config.SNAPSHOT_DIR
    os.makedirs(snap_dir, exist_ok=True)

    while True:
        with camera_lock:
            cap = get_camera()
            if cap is None:
                if IS_VERCEL:
                    # Create placeholder frame
                    h, w = 720, 1280
                    frame = np.zeros((h, w, 3), dtype=np.uint8)
                    cv2.putText(frame, "CLOUD CLOUD DEPLOYMENT: REAL-TIME SCANNING DISABLED", (w//2 - 400, h//2 - 20),
                                cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 150, 255), 2)
                    cv2.putText(frame, "Webcam hardware not accessible on Vercel servers.", (w//2 - 350, h//2 + 30),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (200, 200, 200), 1)
                    _, buffer = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
                    yield (b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + buffer.tobytes() + b"\r\n")
                    time.sleep(2)
                    continue
                else:
                    time.sleep(0.1)
                    continue
            ret, frame = cap.read()

        if not ret:
            time.sleep(0.05)
            continue

        # Run detection
        annotated, detections = det.detect(frame)

        # Run tracker (associates violations with person IDs)
        tracks = trk.update(detections, frame)

        # Compute global missing PPE for this frame
        res = det.get_missing_ppe(detections)
        all_missing = res["missing"]
        gear_status = det.get_gear_status(detections)

        # Draw track IDs on annotated frame
        for t in tracks:
            tx1, ty1, tx2, ty2 = t["box"]
            tid    = t["track_id"]
            miss   = t.get("missing_ppe", [])
            color  = (0, 50, 255) if miss else (0, 220, 80)
            cv2.putText(
                annotated, f"ID:{tid}",
                (tx1, ty2 + 18),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2
            )

        # Handle alerts
        now = time.time()
        with _state_lock:
            worker_name = _state.get("worker_name", "Unknown")
            worker_id   = _state.get("worker_id")
            # Force float to avoid type errors during subtraction
            raw_last_alert = _state.get("last_alert_ts", 0)
            last_alert = float(raw_last_alert) if raw_last_alert is not None else 0.0
            _state["missing_ppe"]  = all_missing
            _state["gear_status"]  = gear_status

        if all_missing and (now - last_alert) > config.EMAIL_COOLDOWN_S:
            # Trigger siren
            if not is_siren_active():
                trigger_siren()

            # Save snapshot
            snap_file = os.path.join(snap_dir, f"alert_{int(now)}.jpg")
            cv2.imwrite(snap_file, frame)

            # Build gear_status and send alert + log in background thread
            def send_email_bg(wname, missing, snap, gs):
                sent = send_alert(wname, missing, snap)
                db.log_violation(worker_id, wname, missing, snap, sent, gear_status=gs)
            threading.Thread(
                target=send_email_bg,
                args=(worker_name, all_missing, snap_file, gear_status),
                daemon=True,
            ).start()

            with _state_lock:
                _state["last_alert_ts"] = now
                _state["siren_active"]  = True
        elif not all_missing:
            if is_siren_active():
                stop_siren()
            with _state_lock:
                _state["siren_active"] = False

        # Overlay info on frame
        h, w = annotated.shape[:2]
        overlay_text = f"Worker: {worker_name}"
        cv2.putText(annotated, overlay_text, (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 230, 150), 2)
        ts_text = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cv2.putText(annotated, ts_text, (10, h - 15),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (200, 200, 200), 1)

        if all_missing:
            missing_str = "MISSING: " + ", ".join(all_missing)
            cv2.putText(annotated, missing_str, (10, 60),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 50, 255), 2)

        # Encode and yield frame
        _, buffer = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 85])
        frame_bytes = buffer.tobytes()
        yield (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n\r\n" + frame_bytes + b"\r\n"
        )


# ─── Routes ──────────────────────────────────────────────────────────────────

@app.route("/")
def home():
    return render_template("home.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        data = request.json if request.is_json else request.form
        image_data = data.get("image")

        # Face login ONLY — no manual ID bypass any more
        if not image_data:
            return jsonify({"success": False, "message": "No image received. Please allow camera access and scan your face."}), 400

        frame = decode_base64_frame(image_data)
        if frame is None:
            return jsonify({"success": False, "message": "Could not decode image. Please try again."}), 400

        worker = recognize_face(frame)
        if worker:
            session["worker_id"]   = worker["id"]
            session["worker_name"] = worker["name"]
            session["worker_role"] = worker.get("role", "Worker")
            with _state_lock:
                _state["worker_name"] = worker["name"]
                _state["worker_id"]   = worker["id"]

            # Trigger gear scan immediately in background
            with _state_lock:
                _state["login_scan_result"] = {"status": "scanning", "summary": "Detecting safety equipment..."}

            threading.Thread(
                target=scan_ppe_on_login,
                args=(worker["id"], worker["name"]),
                daemon=True,
            ).start()

            return jsonify({
                "success" : True,
                "message" : f"Welcome, {worker['name']}! Scanning your safety gear...",
                "redirect": url_for("dashboard"),
            })
        else:
            return jsonify({
                "success": False,
                "message": "Face not recognized. Only registered workers are allowed. Please contact your admin."
            }), 401

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    with _state_lock:
        _state["worker_name"] = "Unknown"
        _state["worker_id"]   = None
        _state["login_scan_result"] = None
    stop_siren()
    return redirect(url_for("home"))


@app.route("/dashboard")
def dashboard():
    if "worker_id" not in session and "admin" not in session:
        return redirect(url_for("login"))
    violations = db.get_recent_violations(20)
    stats      = db.get_stats()
    worker = {
        "name": session.get("worker_name", "Unknown"),
        "role": session.get("worker_role", "Worker"),
        "id"  : session.get("worker_id"),
    }
    with _state_lock:
        login_scan = _state.get("login_scan_result")
    return render_template("dashboard.html",
                           worker=worker, violations=violations,
                           stats=stats, login_scan=login_scan)


@app.route("/video_feed")
def video_feed():
    if "worker_id" not in session and "admin" not in session:
        return jsonify({"error": "Unauthorized"}), 401
    return Response(generate_frames(),
                    mimetype="multipart/x-mixed-replace; boundary=frame")


@app.route("/api/status")
def api_status():
    """Polling endpoint — returns current detection state as JSON."""
    with _state_lock:
        return jsonify({
            "missing_ppe"  : _state["missing_ppe"],
            "siren_active" : _state["siren_active"],
            "worker_name"  : _state["worker_name"],
            "gear_status"  : _state["gear_status"],
            "login_scan"   : _state.get("login_scan_result"),
        })


@app.route("/api/stop_siren", methods=["POST"])
def api_stop_siren():
    stop_siren()
    with _state_lock:
        _state["siren_active"] = False
    return jsonify({"success": True})


@app.route("/api/scan_ppe_frame", methods=["POST"])
def api_scan_ppe_frame():
    """
    Endpoint for client-side webcam scanning.
    Receives a base64 image from the browser, runs PPE detection via cloud API (Roboflow),
    and updates the global state for the dashboard tracking.
    """
    data       = request.get_json() or {}
    image_data = data.get("image", "")

    if not image_data:
        return jsonify({"success": False, "message": "No image data"}), 400

    frame = decode_base64_frame(image_data)
    if frame is None:
        return jsonify({"success": False, "message": "Failed to decode frame"}), 400

    det = get_detector()
    # Note: detect() will use Roboflow API if configured, which works on serverless
    annotated, detections = det.detect(frame)
    
    res = det.get_missing_ppe(detections)
    all_missing  = res["missing"]
    gear_status  = det.get_gear_status(detections)

    # Encode annotated frame to send back to client if they want to display it
    # (Optional: Client can just show their local video, but annotated is better)
    _, buffer = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 80])
    encoded_annotated = base64.b64encode(buffer).decode("utf-8")

    now = time.time()
    import cv2
    with _state_lock:
        worker_name = _state.get("worker_name", "Unknown")
        worker_id   = _state.get("worker_id")
        _state["missing_ppe"] = all_missing
        _state["gear_status"] = gear_status
        
        # Handle Alerts/Siren logic similar to generate_frames
        if all_missing:
            raw_last_alert = _state.get("last_alert_ts", 0)
            last_alert = float(raw_last_alert) if raw_last_alert is not None else 0.0
            
            if (now - last_alert) > config.EMAIL_COOLDOWN_S:
                # Trigger siren check
                if not is_siren_active():
                    trigger_siren()
                _state["siren_active"]  = True
                _state["last_alert_ts"] = now
                
                # Background email alert
                snap_dir = config.SNAPSHOT_DIR
                os.makedirs(snap_dir, exist_ok=True)
                snap_file = os.path.join(snap_dir, f"cloud_alert_{int(now)}.jpg")
                cv2.imwrite(snap_file, frame)
                
                def send_email_bg(wname, missing, snap, gs):
                    send_alert(wname, missing, snap)
                    db.log_violation(worker_id, wname, missing, snap, True, gear_status=gs)
                
                threading.Thread(target=send_email_bg, args=(worker_name, all_missing, snap_file, gear_status), daemon=True).start()
        else:
            if is_siren_active():
                stop_siren()
            _state["siren_active"] = False

    return jsonify({
        "success": True,
        "missing_ppe": all_missing,
        "gear_status": gear_status,
        "annotated_image": f"data:image/jpeg;base64,{encoded_annotated}"
    })


# ─── Admin: check duplicate face before registering ────────────────────────

@app.route("/api/check_duplicate_face", methods=["POST"])
def api_check_duplicate_face():
    """
    Called from the register page BEFORE submitting.
    Scans the face, checks quality, and returns whether it already exists.
    """
    if "admin" not in session:
        return jsonify({"success": False, "message": "Unauthorized"}), 401

    data       = request.get_json() or {}
    image_data = data.get("image", "")

    if not image_data:
        return jsonify({"success": False, "message": "No image provided"}), 400

    frame = decode_base64_frame(image_data)
    if frame is None:
        return jsonify({"success": False, "message": "Could not decode image"}), 400

    # 1. Advanced Quality Analysis (Specific Face Capture)
    quality = face_auth.analyze_face_quality(frame)
    if not quality["success"]:
        return jsonify({
            "duplicate": False, 
            "quality_error": True, 
            "message": quality["error"]
        })

    # 2. Check for duplicate
    existing_worker = check_face_duplicate(frame)
    if existing_worker:
        return jsonify({
            "duplicate": True,
            "worker_name": existing_worker["name"],
            "worker_id"  : existing_worker["id"],
            "message"    : f"Duplicate Detected: This face is already registered as '{existing_worker['name']}' (ID #{existing_worker['id']}).",
        })
    
    return jsonify({
        "duplicate": False, 
        "quality_error": False, 
        "message": "Analytics verified: Face signature unique and optimized."
    })


@app.route("/register", methods=["GET", "POST"])
def register():
    if "admin" not in session:
        return redirect(url_for("admin_login"))

    if request.method == "POST":
        data = request.get_json() or request.form

        name  = data.get("name", "").strip()
        email = data.get("email", "").strip()
        role  = data.get("role", "Worker").strip()
        image = data.get("image", "")

        if not name:
            return jsonify({"success": False, "message": "Name is required"}), 400

        if not image:
            return jsonify({"success": False, "message": "Face image is required."}), 400

        frame = decode_base64_frame(image)
        if frame is None:
            return jsonify({"success": False, "message": "Could not decode image"}), 400

        # Quality Check (Double verify on POST)
        quality = face_auth.analyze_face_quality(frame)
        if not quality["success"]:
            return jsonify({"success": False, "message": f"Biometric Validation Failed: {quality['error']}"}), 400

        # Check Duplicate
        existing_worker = check_face_duplicate(frame)
        if existing_worker:
            return jsonify({
                "success": False,
                "message": f"Duplicate Error: Face already registered as '{existing_worker['name']}' (ID #{existing_worker['id']}).",
            }), 409

        # Register
        try:
            worker_id = db.add_worker(name=name, email=email, role=role)
            if not worker_id:
                return jsonify({"success": False, "message": "Failed to create worker in database."}), 500
                
            result = face_auth.register_face(worker_id, frame, face_box=quality["box"])
            if not result.get("success"):
                print(f"[app] Registration error for worker {worker_id}: {result.get('message')}")
                # We return the specific error from face_auth
                return jsonify(result), 500
            
            return jsonify({
                "success": True, 
                "message": f"Worker '{name}' registered successfully with Biometric ID #{worker_id}.",
                "worker_id": worker_id
            })
        except Exception as e:
            import traceback
            error_trace = traceback.format_exc()
            print(f"[app] CRITICAL registration error: {e}\n{error_trace}")
            return jsonify({"success": False, "message": f"Server Registration Error: {str(e)}"}), 500

    return render_template("register.html")


@app.route("/admin_login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        password = request.form.get("password", "")
        if password == "admin123":   # change this in production!
            session["admin"] = True
            return redirect(url_for("admin"))
        flash("Invalid admin password", "error")
    return render_template("admin_login.html")


@app.route("/admin")
def admin():
    if "admin" not in session:
        return redirect(url_for("admin_login"))
    workers    = db.get_all_workers()
    violations = db.get_recent_violations(100)
    stats      = db.get_stats()
    return render_template("admin.html",
                           workers=workers, violations=violations, stats=stats)


@app.route("/admin_logout")
def admin_logout():
    session.pop("admin", None)
    return redirect(url_for("home"))


# ─── Video Upload PPE Analysis ───────────────────────────────────────────────

@app.route("/upload_video", methods=["GET", "POST"])
def upload_video():
    """
    Allows admin or logged-in worker to upload a video.
    Analyses the video with the PPE detector and returns
    which gears (Helmet, Gloves, Safety Vest) are missing.
    """
    if "worker_id" not in session and "admin" not in session:
        return redirect(url_for("login"))

    if request.method == "POST":
        if "video" not in request.files:
            return jsonify({"success": False, "message": "No video file uploaded"}), 400

        f = request.files["video"]
        if f.filename == "":
            return jsonify({"success": False, "message": "No file selected"}), 400

        if not _allowed_video(f.filename):
            return jsonify({"success": False,
                            "message": "Invalid file type. Allowed: mp4, avi, mov, mkv, webm"}), 400

        filename  = secure_filename(f.filename)
        save_path = os.path.join(UPLOAD_FOLDER, filename)
        f.save(save_path)

        # Run PPE analysis on the video
        det = get_detector()
        try:
            # On Vercel, we need to be very aggressive with sampling to avoid 10s timeouts
            sample_rate = 30 if IS_VERCEL else 15
            result = det.detect_video(save_path, sample_every=sample_rate)
        except IOError as e:
            return jsonify({"success": False, "message": f"Analysis Error: {str(e)}"}), 500
        except Exception as e:
            return jsonify({"success": False, "message": f"Server processing timeout or memory issue: {str(e)}"}), 500

        missing    = result["missing_ppe"]
        found      = result.get("found_ppe", [])
        frames_det = result.get("frames_with_detections", 0)

        if frames_det == 0:
            # Model saw nothing at all — inconclusive video
            gear_summary = "⚠️ No gear or people detected in video."
            compliant    = False
        elif missing:
            gear_summary = "Missing: " + ", ".join(missing)
            compliant    = False
        else:
            # Something was detected and nothing was reported missing
            if found:
                gear_summary = "✅ All gear worn: " + ", ".join(found)
            else:
                gear_summary = "✅ No violations detected."
            compliant = True

        # Log if there are violations in the video
        worker_id   = session.get("worker_id")
        worker_name = session.get("worker_name", "Video Upload")
        if missing:
            gear_status = det.get_gear_status([]) # We already have 'missing', but we want the full dict
            # Refined status calculation based on the 'missing' list from analysis
            status_map = {m.lower().replace(" ", "-"): False for m in missing}
            for req in config.REQUIRED_PPE:
                if req not in status_map:
                    status_map[req] = True
            
            db.log_violation(worker_id, worker_name, missing,
                             save_path, False, gear_status=status_map)

        return jsonify({
            "success"        : True,
            "compliant"      : compliant,
            "missing_ppe"    : missing,
            "found_ppe"      : found,
            "gear_summary"   : gear_summary,
            "frames_analysed": result["frames_analysed"],
            "details"        : result["details"],
        })

    return render_template("upload_video.html")


# ─── Entry Point ─────────────────────────────────────────────────────────────
# Initialize database on startup (crucial for Vercel cold starts)
db.init_db()

if __name__ == "__main__":
    print("=" * 60)
    print("  SafeGuard AI — Construction Safety System")
    print(f"  Running at http://{config.HOST}:{config.PORT}")
    print("=" * 60)
    app.run(host=config.HOST, port=config.PORT, debug=config.DEBUG, threaded=True)
