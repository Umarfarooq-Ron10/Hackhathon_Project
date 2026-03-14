"""
sound_alert.py — Siren / buzzer sound alert for missing PPE
Uses pygame.mixer to play siren audio with cooldown.
"""

import threading
import time
import os
from typing import Optional
import config

_pygame_ready = False
_siren_thread: Optional[threading.Thread] = None
_stop_event    = threading.Event()
_is_playing    = False

BEEP_FALLBACK = False  # set True if pygame unavailable


def _init_pygame():
    global _pygame_ready, BEEP_FALLBACK
    if _pygame_ready:
        return True
    try:
        import pygame
        if not pygame.mixer.get_init():
            pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)
        _pygame_ready = True
        return True
    except Exception as e:
        print(f"[sound] pygame init failed: {e}. Will use console beep fallback.")
        BEEP_FALLBACK = True
        return False


def _play_loop(sound_path: str, stop_event: threading.Event):
    """Play siren in a loop until stop_event is set."""
    import pygame
    try:
        sound = pygame.mixer.Sound(sound_path)
        sound.set_volume(config.SIREN_VOLUME)
        while not stop_event.is_set():
            sound.play()
            # Wait for sound to finish or stop event
            duration_ms = int(sound.get_length() * 1000)
            waited = 0
            while waited < duration_ms and not stop_event.is_set():
                time.sleep(0.1)
                waited += 100
    except Exception as e:
        print(f"[sound] Error playing siren: {e}")


def _beep_fallback_loop(stop_event: threading.Event):
    """Windows console beep fallback."""
    import winsound
    while not stop_event.is_set():
        try:
            winsound.Beep(1000, 400)
            winsound.Beep(700,  400)
            time.sleep(0.2)
        except Exception:
            time.sleep(1)
            break


def trigger_siren():
    """Start playing the siren alert (non-blocking)."""
    global _siren_thread, _stop_event, _is_playing

    if _is_playing:
        return  # already playing

    _stop_event = threading.Event()
    _is_playing = True

    siren_path = config.SIREN_SOUND_PATH

    if os.path.exists(siren_path) and _init_pygame():
        _siren_thread = threading.Thread(
            target=_play_loop,
            args=(siren_path, _stop_event),
            daemon=True,
        )
    else:
        print("[sound] Siren file not found or pygame unavailable — using beep fallback")
        _siren_thread = threading.Thread(
            target=_beep_fallback_loop,
            args=(_stop_event,),
            daemon=True,
        )

    _siren_thread.start()
    print("[sound] 🚨 Siren triggered!")


def stop_siren():
    """Stop the siren alert."""
    global _is_playing
    if not _is_playing:
        return
    _stop_event.set()
    _is_playing = False
    try:
        import pygame
        pygame.mixer.stop()
    except Exception:
        pass
    print("[sound] Siren stopped.")


def is_siren_active() -> bool:
    return _is_playing


# ─── Quick test ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("Testing siren — will play for 3 seconds...")
    trigger_siren()
    time.sleep(3)
    stop_siren()
    print("Done.")
