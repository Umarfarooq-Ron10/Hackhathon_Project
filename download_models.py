import requests
import os

# Direct GitHub Raw download links (using the /raw/ path prefix)
models = {
    "yunet": "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
    "sface": "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx"
}

os.makedirs("models", exist_ok=True)

for name, url in models.items():
    path = f"models/{name}.onnx"
    print(f"Downloading {name} model from GitHub Raw...")
    try:
        r = requests.get(url, allow_redirects=True, timeout=30)
        if r.status_code == 200:
            with open(path, "wb") as f:
                f.write(r.content)
            print(f"Saved to {path} ({len(r.content)} bytes)")
        else:
            print(f"FAILED to download {name}: Status {r.status_code}")
    except Exception as e:
        print(f"ERROR downloading {name}: {e}")
