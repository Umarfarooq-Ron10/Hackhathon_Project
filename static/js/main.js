/**
 * main.js — SafeGuard AI Frontend Utilities
 * Webcam init, snapshot capture, alert display
 */

/* ─── Webcam ─────────────────────────────────── */

/**
 * Initialize webcam stream into a <video> element.
 * @param {string} videoId     - ID of the <video> element
 * @param {string} statusWrapperId - ID of the status wrapper div
 * @param {string} statusTextId    - ID of the status text span
 */
async function initWebcam(videoId, statusWrapperId, statusTextId) {
  const video      = document.getElementById(videoId);
  const statusText = document.getElementById(statusTextId);
  const statusWrap = document.getElementById(statusWrapperId);

  if (!video) return;

  try {
    const stream = await navigator.mediaDevices.getUserMedia({
      video: { width: { ideal: 1280 }, height: { ideal: 720 }, facingMode: 'user' },
      audio: false,
    });
    video.srcObject = stream;
    video.play();

    video.addEventListener('loadedmetadata', () => {
      if (statusText) statusText.textContent = 'Camera ready — look at the camera';
      if (statusWrap) {
        const dot = statusWrap.querySelector('.status-dot');
        if (dot) { dot.style.background = '#22c55e'; dot.classList.add('pulse'); }
      }
    });
  } catch (err) {
    console.error('Webcam error:', err);
    if (statusText) {
      statusText.textContent = 'Camera access denied — please allow camera';
      statusText.style.color = '#ef4444';
    }
    if (statusWrap) {
      const dot = statusWrap.querySelector('.status-dot');
      if (dot) dot.style.background = '#ef4444';
    }
  }
}


/**
 * Capture a snapshot from a <video> element onto a <canvas> and return
 * the base64-encoded JPEG data URL.
 * @param {string} videoId   - ID of the <video> element
 * @param {string} canvasId  - ID of the hidden <canvas> element
 * @returns {string|null}    - base64 data URL or null on failure
 */
function captureSnapshot(videoId, canvasId) {
  const video  = document.getElementById(videoId);
  const canvas = document.getElementById(canvasId);

  if (!video || !canvas || !video.srcObject) {
    console.warn('captureSnapshot: video or canvas not ready');
    return null;
  }

  canvas.width  = video.videoWidth  || 640;
  canvas.height = video.videoHeight || 480;

  const ctx = canvas.getContext('2d');
  ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

  return canvas.toDataURL('image/jpeg', 0.92);
}


/* ─── Alert Display ──────────────────────────── */

/**
 * Show an alert message in a container element.
 * @param {HTMLElement} el   - The alert container element
 * @param {'success'|'error'} type
 * @param {string} msg
 */
function showAlert(el, type, msg) {
  if (!el) return;
  el.textContent  = msg;
  el.className    = `auth-alert ${type}`;
  el.style.display = 'block';
  // Auto-hide after 6 seconds for success
  if (type === 'success') {
    setTimeout(() => { el.style.display = 'none'; }, 6000);
  }
}


/* ─── Siren UI ───────────────────────────────── */

let sirenAudio = null;

/**
 * Play siren sound in the browser (optional client-side beep).
 * The real siren is handled server-side via pygame.
 */
function playClientSiren() {
  try {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return;
    const ctx  = new AudioCtx();
    const osc  = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.type      = 'sawtooth';
    gain.gain.value = 0.15;

    // Sweep from 800Hz to 1400Hz
    osc.frequency.setValueAtTime(800, ctx.currentTime);
    osc.frequency.linearRampToValueAtTime(1400, ctx.currentTime + 0.5);
    osc.frequency.linearRampToValueAtTime(800,  ctx.currentTime + 1.0);

    osc.start();
    osc.stop(ctx.currentTime + 1.0);
  } catch (e) {
    // Audio not supported — silent fail
  }
}


/* ─── Utility ────────────────────────────────── */

/**
 * Periodically capture a frame and send to /api/scan_ppe_frame.
 * Updates the dashboard UI with the results.
 * @param {string} videoId 
 * @param {string} canvasId 
 * @param {Function} onUpdate - callback with (data, scanCount)
 */
function startAutoScanning(videoId, canvasId, onUpdate) {
  let scanCount = 0;
  
  async function scan() {
    // Determine interval: 500ms for first 12 scans (approx 6s), then 1500ms
    const interval = (scanCount < 12) ? 500 : 1500;
    
    const imageData = captureSnapshot(videoId, canvasId);
    if (!imageData) {
      setTimeout(scan, 2000);
      return;
    }

    try {
      const resp = await fetch('/api/scan_ppe_frame', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ image: imageData })
      });
      const data = await resp.json();
      if (data.success && onUpdate) {
        scanCount++;
        onUpdate(data, scanCount);
      }
    } catch (err) {
      console.error('Auto-scan error:', err);
    }
    setTimeout(scan, interval);
  }
  
  scan();
}


/** Format a UTC ISO timestamp to local readable string */
function formatTimestamp(isoStr) {
  if (!isoStr) return '—';
  const d = new Date(isoStr);
  return d.toLocaleString();
}

/** Add leading zero */
function pad(n) { return String(n).padStart(2, '0'); }

/** Live clock update helper */
function startClock(elementId) {
  const el = document.getElementById(elementId);
  if (!el) return;
  function tick() {
    const now = new Date();
    el.textContent = `${pad(now.getHours())}:${pad(now.getMinutes())}:${pad(now.getSeconds())}`;
  }
  tick();
  setInterval(tick, 1000);
}
