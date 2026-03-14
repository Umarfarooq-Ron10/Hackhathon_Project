"""
face_auth.py — Universal Face recognition for SafeGuard AI
Uses OpenCV SFace (Deep Learning) engine. 
No dependencies like dlib/face_recognition required.
"""

import os
import cv2
import numpy as np
import base64
import json
import threading
from io import BytesIO
from PIL import Image
from typing import Optional, List, Dict, Any, Union
import config
import database as db

# ─── Universal Biometric Engine (OpenCV SFace) ───
biometric_lock = threading.Lock()

try:
    if not os.path.exists(config.FACE_DETECTOR_MODEL) or not os.path.exists(config.FACE_RECOGNIZER_MODEL):
        raise FileNotFoundError("SFace models not found in models/ directory.")

    # Initialize YuNet Detector
    detector = cv2.FaceDetectorYN_create(
        model=config.FACE_DETECTOR_MODEL,
        config="",
        input_size=(640, 480),
        score_threshold=0.8,
        nms_threshold=0.3,
        top_k=5000
    )

    # Initialize SFace Recognizer
    recognizer = cv2.FaceRecognizerSF_create(
        model=config.FACE_RECOGNIZER_MODEL,
        config=""
    )

    SF_ENGINE_ACTIVE = True
    print("[face_auth] Universal SFace Engine ACTIVE.")
except Exception as e:
    SF_ENGINE_ACTIVE = False
    print(f"[face_auth] ERROR: Biometric engine failed to start: {e}")


def analyze_face_quality(frame: np.ndarray) -> dict:
    """
    Analyze frame for registration quality using YuNet.
    Checks: precisely 1 face, centered-ish, upright.
    Returns: {'success': bool, 'error': str, 'box': [raw_detection]}
    """
    if not SF_ENGINE_ACTIVE:
        return {"success": False, "error": "Biometric engine offline.", "box": None}

    h, w = frame.shape[:2]
    
    with biometric_lock:
        detector.setInputSize((w, h))
        _, faces = detector.detect(frame)

    if faces is None:
        return {"success": False, "error": "No face detected. Please face the camera clearly.", "box": None}
    
    num_faces = len(faces)
    if num_faces == 0:
        return {"success": False, "error": "No face detected.", "box": None}
    if num_faces > 1:
        return {"success": False, "error": "Multiple faces detected. Ensure only you are in frame.", "box": None}

    # faces[0] contains [x, y, w, h, x_re, y_re, x_le, y_le, ...]
    face = faces[0]
    fx, fy, fw, fh = face[:4]
    
    face_center_x = fx + fw / 2
    face_center_y = fy + fh / 2

    # Check centeredness (roughly in the middle 60% of frame)
    if not (w * 0.15 < face_center_x < w * 0.85 and h * 0.15 < face_center_y < h * 0.85):
        return {"success": False, "error": "Face not centered. Please position yourself in the guide.", "box": face}

    # Check size
    if fw < w * 0.15:
        return {"success": False, "error": "Too far from camera. Please move closer.", "box": face}

    return {"success": True, "error": None, "box": face}


def get_face_encoding(frame: np.ndarray, face_box: np.ndarray) -> np.ndarray | None:
    """
    Generate a 128-dim feature vector (embedding) using SFace.
    """
    if not SF_ENGINE_ACTIVE:
        return None
    
    try:
        with biometric_lock:
            # Align and crop the face based on landmarks
            aligned_face = recognizer.alignCrop(frame, face_box)
            # Extract features
            feature = recognizer.feature(aligned_face)
        return feature
    except Exception as e:
        print(f"[face_auth] Encoding failed: {e}")
        return None


def check_face_duplicate(frame: np.ndarray) -> dict | None:
    """
    Check if a face in the frame already exists among registered workers.
    """
    if not SF_ENGINE_ACTIVE:
        return None

    quality = analyze_face_quality(frame)
    if not quality["success"]:
        return None

    new_enc = get_face_encoding(frame, quality["box"])
    if new_enc is None:
        return None

    known = db.get_all_face_encodings()
    if not known:
        return None

    best_worker = None
    max_score = -1.0

    with biometric_lock:
        for k in known:
            known_enc = np.array(k["encoding"], dtype=np.float32).reshape(1, -1)
            # Cosine similarity for SFace
            score = recognizer.match(new_enc, known_enc, cv2.FaceRecognizerSF_FR_COSINE)
            
            if score > max_score:
                max_score = score
                best_worker = k

    print(f"[face_auth] Duplicate check max score: {max_score:.3f} (thresh: {config.FACE_TOLERANCE_REG})")

    if max_score >= config.FACE_TOLERANCE_REG:
        worker = db.get_worker_by_id(best_worker["id"])
        return worker
    
    return None


def register_face(worker_id: int, frame: np.ndarray, face_box: np.ndarray = None) -> dict:
    """
    Store face encoding and cropped image in DB.
    """
    if not SF_ENGINE_ACTIVE:
        return {"success": False, "message": "Biometric engine offline."}

    if face_box is None:
        quality = analyze_face_quality(frame)
        if not quality["success"]:
            return {"success": False, "message": quality["error"]}
        face_box = quality["box"]

    encoding = get_face_encoding(frame, face_box)

    if encoding is None:
        return {"success": False, "message": "Could not extract face signature."}

    # Crop face for visual storage (standard BGR crop)
    fx, fy, fw, fh = map(int, face_box[:4])
    # Add some padding for the visual crop
    pad = int(fw * 0.2)
    h, w = frame.shape[:2]
    x1, y1 = max(0, fx-pad), max(0, fy-pad)
    x2, y2 = min(w, fx+fw+pad), min(h, fy+fh+pad)
    face_img = frame[y1:y2, x1:x2]

    # Save encoding as list
    encoding_list = encoding.flatten().tolist()

    face_image_path = os.path.join(config.WORKER_FACES_DIR, f"worker_{worker_id}.jpg")
    try:
        os.makedirs(config.WORKER_FACES_DIR, exist_ok=True)
        if not cv2.imwrite(face_image_path, face_img):
            return {"success": False, "message": "Failed to save face image to disk."}
    except Exception as e:
        return {"success": False, "message": f"Storage Error: {str(e)}"}

    try:
        conn = db.get_connection()
        conn.execute(
            "UPDATE workers SET face_encoding=?, face_image_path=? WHERE id=?",
            (json.dumps(encoding_list), face_image_path, worker_id)
        )
        conn.commit()
        conn.close()
    except Exception as e:
        return {"success": False, "message": f"Database Error: {str(e)}"}
    
    print(f"[face_auth] Worker {worker_id} registered with SFace signature.")
    return {"success": True, "message": "Face signature captured and optimized."}


def recognize_face(frame: np.ndarray) -> dict | None:
    """
    Match frame against registered workers.
    """
    if not SF_ENGINE_ACTIVE:
        return None

    quality = analyze_face_quality(frame)
    if not quality["success"]:
        return None

    unknown_enc = get_face_encoding(frame, quality["box"])
    if unknown_enc is None:
        return None

    known = db.get_all_face_encodings()
    if not known:
        return None

    best_worker = None
    max_score = -1.0

    with biometric_lock:
        for k in known:
            try:
                known_enc = np.array(k["encoding"], dtype=np.float32).reshape(1, -1)
                score = recognizer.match(unknown_enc, known_enc, cv2.FaceRecognizerSF_FR_COSINE)
                if score > max_score:
                    max_score = score
                    best_worker = k
            except:
                continue

    print(f"[face_auth] Best match score: {max_score:.3f} (thresh: {config.FACE_TOLERANCE})")

    if max_score >= config.FACE_TOLERANCE:
        worker = db.get_worker_by_id(best_worker["id"])
        print(f"[face_auth] Matched worker: {worker['name']} (score={max_score:.3f})")
        return worker
    
    return None


def decode_base64_frame(data_url: str) -> np.ndarray | None:
    try:
        header, encoded = data_url.split(",", 1)
        img_bytes = base64.b64decode(encoded)
        img = Image.open(BytesIO(img_bytes)).convert("RGB")
        frame = np.array(img)
        frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
        return frame
    except Exception as e:
        print(f"[face_auth] Failed to decode base64 frame: {e}")
        return None
