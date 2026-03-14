"""
email_alert.py — HTML email alerts for missing PPE equipment
Sends an email with worker info and a snapshot image to the site head.
"""

import smtplib
import os
import time
from email.mime.multipart import MIMEMultipart
from email.mime.text      import MIMEText
from email.mime.image     import MIMEImage
from datetime             import datetime
import config

# Per-worker cooldown tracker: worker_name → last_sent timestamp
_last_sent: dict[str, float] = {}


def send_alert(
    worker_name: str,
    missing_items: list,
    snapshot_path: str = None,
    worker_email: str = None,
) -> bool:
    """
    Send an HTML email alert to the site head when PPE is missing.
    Respects EMAIL_COOLDOWN_S from config to avoid spam.

    Returns True if email was sent, False if skipped (cooldown) or failed.
    """
    now = time.time()
    last = _last_sent.get(worker_name, 0)
    if now - last < config.EMAIL_COOLDOWN_S:
        print(f"[email] Cooldown active for '{worker_name}', skipping.")
        return False

    missing_str = ", ".join(missing_items) if missing_items else "Unknown"
    timestamp   = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # Build HTML body
    missing_html = "".join(
        f"<li style='color:#e53e3e;font-weight:bold;'>"
        f"⚠️ {item}</li>"
        for item in missing_items
    )

    html_body = f"""
    <html><body style="font-family:Arial,sans-serif;background:#f4f5f7;padding:20px;">
    <div style="max-width:600px;margin:auto;background:white;border-radius:12px;
                box-shadow:0 4px 20px rgba(0,0,0,0.1);overflow:hidden;">

      <!-- Header -->
      <div style="background:linear-gradient(135deg,#1a202c,#2d3748);
                  padding:24px;text-align:center;">
        <h1 style="color:#f6ad55;margin:0;font-size:24px;">🦺 SafeGuard AI Alert</h1>
        <p style="color:#a0aec0;margin:4px 0 0;">Construction Site Safety System</p>
      </div>

      <!-- Body -->
      <div style="padding:28px;">
        <div style="background:#fff5f5;border-left:4px solid #e53e3e;
                    border-radius:4px;padding:16px;margin-bottom:20px;">
          <h2 style="color:#c53030;margin:0 0 8px;">🚨 PPE Violation Detected</h2>
          <p style="margin:0;color:#4a5568;">
            A worker has been detected <strong>without required safety equipment</strong>.
          </p>
        </div>

        <table style="width:100%;border-collapse:collapse;">
          <tr>
            <td style="padding:10px;background:#f7fafc;
                       border-radius:8px 8px 0 0;font-weight:bold;color:#4a5568;">
              👷 Worker
            </td>
            <td style="padding:10px;background:#f7fafc;">{worker_name}</td>
          </tr>
          <tr>
            <td style="padding:10px;font-weight:bold;color:#4a5568;">🕐 Time</td>
            <td style="padding:10px;">{timestamp}</td>
          </tr>
          <tr>
            <td style="padding:10px;background:#f7fafc;
                       font-weight:bold;color:#4a5568;">❌ Missing PPE</td>
            <td style="padding:10px;background:#f7fafc;">
              <ul style="margin:0;padding-left:16px;">{missing_html}</ul>
            </td>
          </tr>
        </table>

        {"<p style='margin-top:20px;color:#4a5568;'>📸 <strong>Snapshot attached below.</strong></p>" if snapshot_path else ""}

        <div style="margin-top:24px;padding:16px;background:#fffaf0;
                    border:1px solid #f6ad55;border-radius:8px;">
          <p style="margin:0;color:#744210;font-size:14px;">
            <strong>Action Required:</strong> Please immediately instruct the worker
            to wear all required PPE before continuing work.
          </p>
        </div>
      </div>

      <!-- Footer -->
      <div style="background:#2d3748;padding:16px;text-align:center;">
        <p style="color:#718096;margin:0;font-size:12px;">
          SafeGuard AI · Construction Safety System · {timestamp}
        </p>
      </div>
    </div>
    </body></html>
    """

    msg = MIMEMultipart("related")
    msg["Subject"] = f"🚨 PPE Alert: {worker_name} — Missing {missing_str}"
    msg["From"]    = config.EMAIL_SENDER
    msg["To"]      = config.EMAIL_RECIPIENT

    # Attach HTML
    msg.attach(MIMEText(html_body, "html"))

    # Attach snapshot image if provided
    if snapshot_path and os.path.exists(snapshot_path):
        with open(snapshot_path, "rb") as f:
            img = MIMEImage(f.read(), name=os.path.basename(snapshot_path))
            img.add_header("Content-ID", "<snapshot>")
            img.add_header(
                "Content-Disposition", "inline",
                filename=os.path.basename(snapshot_path)
            )
            msg.attach(img)

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(config.EMAIL_SENDER, config.EMAIL_PASSWORD)
            server.sendmail(config.EMAIL_SENDER, config.EMAIL_RECIPIENT, msg.as_string())
        print(f"[email] Alert sent for '{worker_name}' — Missing: {missing_str}")
        _last_sent[worker_name] = now
        return True
    except Exception as e:
        print(f"[email] ERROR sending alert: {e}")
        return False


# ─── Quick test ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("Sending test email alert...")
    result = send_alert(
        worker_name  = "Test Worker",
        missing_items= ["Helmet", "Gloves"],
        snapshot_path= None,
    )
    print("Sent!" if result else "Failed — check config.py credentials.")
