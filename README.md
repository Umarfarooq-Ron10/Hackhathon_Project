# SafeGuard AI — Construction Worker PPE Detection System

> AI-powered real-time detection of missing safety equipment (helmet, gloves, vest) with face-based worker login, siren alerts, and email notifications.

---

## 🗂️ Project Structure

```
Hackathon/
├── app.py                  # Flask web application (main entry point)
├── detection.py            # YOLOv11 PPE detection engine
├── tracker.py              # DeepSort multi-person tracker
├── train.py                # Dataset download + YOLOv11 fine-tuning
├── face_auth.py            # Face registration & recognition (login)
├── email_alert.py          # HTML email alerts to site head
├── sound_alert.py          # Siren / beep audio alert
├── database.py             # SQLite DB (workers + violations)
├── generate_siren.py       # One-time siren WAV/MP3 generator
├── config.py               # ⚙️  All configuration (edit this first!)
├── requirements.txt        # Python dependencies
│
├── templates/
│   ├── home.html           # Landing page
│   ├── login.html          # Worker face-scan login
│   ├── dashboard.html      # Live detection feed + alerts
│   ├── register.html       # Admin: register new worker
│   ├── admin.html          # Admin panel: workers & violations
│   └── admin_login.html    # Admin password login
│
├── static/
│   ├── css/style.css       # Dark industrial design system
│   ├── js/main.js          # Webcam, alerts, polling JS
│   └── sounds/siren.wav    # Generated siren (run generate_siren.py)
│
├── models/
│   └── ppe_yolov11.pt      # Fine-tuned model (after training)
├── Training datasets/      # Roboflow dataset (auto-downloaded)
└── worker_faces/           # Registered face images
```

---

## ⚙️ Setup (Step-by-Step)

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

> **Face recognition on Windows**: If `face-recognition` fails, run:
> ```bash
> pip install cmake
> pip install dlib
> pip install face-recognition
> ```

### 2. Configure `config.py`

Edit these critical values:

| Setting | Description |
|---|---|
| `EMAIL_SENDER` | Your Gmail address |
| `EMAIL_PASSWORD` | Gmail **App Password** (not regular password) |
| `EMAIL_RECIPIENT` | Head constructor's email |
| `ROBOFLOW_API_KEY` | From [app.roboflow.com](https://app.roboflow.com) |

> **Gmail App Password**: Enable 2FA → [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords)

### 3. Generate Siren Sound

```bash
python generate_siren.py
```

### 4. Download Dataset & Train Model

```bash
python train.py
```

This downloads the [Roboflow PPE dataset](https://universe.roboflow.com/zangar-0mch1/workers-0ap13) and fine-tunes YOLOv11 nano for 50 epochs. Takes ~20–60 min on CPU.

> **Skip training**: The app will auto-use the pretrained `yolo11n.pt` weights if no fine-tuned model is found. Detection quality will be lower until you train.

### 5. Initialize Database

```bash
python database.py
```

### 6. Run the App

```bash
python app.py
```

Open: **http://localhost:5000**

---

## 🚀 Usage Flow

1. **Admin** logs in at `/admin_login` (default password: `admin123`)
2. **Admin** registers workers at `/register` (webcam face capture + name/email)
3. **Worker** opens `/login`, scans face → redirected to `/dashboard`
4. **Dashboard** shows live CCTV feed with YOLOv11 PPE bounding boxes
5. If PPE is missing → **siren triggers** + **email sent** to site head automatically

---

## 🔌 API Endpoints

| Route | Method | Description |
|---|---|---|
| `/` | GET | Home page |
| `/login` | GET + POST | Worker face login |
| `/dashboard` | GET | Detection dashboard (requires login) |
| `/video_feed` | GET | MJPEG stream |
| `/api/status` | GET | JSON: `{missing_ppe, siren_active, worker_name}` |
| `/api/stop_siren` | POST | Stop siren alert |
| `/register` | GET + POST | Admin: register worker |
| `/admin` | GET | Admin panel |

---

## 🧰 Technology Stack

| Component | Technology |
|---|---|
| Detection | YOLOv11 (ultralytics) |
| Tracking | DeepSort Realtime |
| Face Login | face_recognition (dlib) |
| Video | OpenCV |
| Web | Flask |
| Email | Gmail SMTP (smtplib) |
| Audio | pygame.mixer |
| Database | SQLite (via SQLAlchemy) |
| Dataset | Roboflow PPE Dataset |
