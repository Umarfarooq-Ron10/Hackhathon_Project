"""
generate_siren.py — Generate a siren MP3 using numpy + scipy
Run once to create static/sounds/siren.mp3
Requires: pip install numpy scipy
"""

import numpy as np
import os
import struct
import wave

OUTPUT_WAV = os.path.join("static", "sounds", "siren.wav")


def generate_siren_wav(filename: str, duration_s: float = 2.0, sample_rate: int = 44100):
    """Generate a wailing siren WAV (alternates 800Hz ↔ 1400Hz)."""
    t = np.linspace(0, duration_s, int(sample_rate * duration_s), endpoint=False)

    # Frequency sweeps up then down
    freq = 800 + 300 * np.sin(2 * np.pi * 1.5 * t)  # oscillates ~800–1100 Hz
    phase = np.cumsum(2 * np.pi * freq / sample_rate)
    wave_data = 0.6 * np.sin(phase)

    # Apply fade-in and fade-out to avoid clicks
    fade = int(sample_rate * 0.05)
    wave_data[:fade]  *= np.linspace(0, 1, fade)
    wave_data[-fade:] *= np.linspace(1, 0, fade)

    # Convert to 16-bit PCM
    samples = (wave_data * 32767).astype(np.int16)

    os.makedirs(os.path.dirname(filename), exist_ok=True)
    with wave.open(filename, 'w') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(samples.tobytes())

    print(f"[siren] WAV generated: {filename}")
    return filename


def convert_to_mp3(wav_path: str):
    """Try to convert WAV to MP3 via pydub (requires ffmpeg)."""
    mp3_path = wav_path.replace(".wav", ".mp3")
    try:
        from pydub import AudioSegment
        AudioSegment.from_wav(wav_path).export(mp3_path, format="mp3")
        os.remove(wav_path)
        print(f"[siren] MP3 saved: {mp3_path}")
        return mp3_path
    except Exception:
        print(f"[siren] pydub/ffmpeg not available — using WAV instead.")
        # Update config to use .wav
        return wav_path


if __name__ == "__main__":
    print("Generating siren sound...")
    wav = generate_siren_wav(OUTPUT_WAV)

    # Try MP3 conversion
    final = convert_to_mp3(wav)

    # Update sound_alert config if needed
    print(f"\n[siren] Done! Sound file: {final}")
    print("Update SIREN_SOUND_PATH in config.py if needed.")
    print("  e.g.  SIREN_SOUND_PATH = 'static/sounds/siren.wav'")
