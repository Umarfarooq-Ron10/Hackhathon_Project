import requests
import base64
import os
import cv2
import numpy as np

# Mocking config for test
ROBOFLOW_API_KEY = "rf_wNwcWlX4CFdr8NloCjKYC45tXAU2"
ROBOFLOW_PROJECT = "workers-0ap13"
ROBOFLOW_VERSION = 1
ROBOFLOW_API_URL = f"https://detect.roboflow.com/{ROBOFLOW_PROJECT}/{ROBOFLOW_VERSION}?api_key={ROBOFLOW_API_KEY}&confidence=25&overlap=30"

def test_roboflow():
    # Create a blank image
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    _, buf = cv2.imencode(".jpg", frame)
    b64 = base64.b64encode(buf).decode("utf-8")
    
    try:
        resp = requests.post(
            ROBOFLOW_API_URL,
            data=b64,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=10,
        )
        print(f"Status: {resp.status_code}")
        print(f"Response: {resp.text}")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    test_roboflow()
