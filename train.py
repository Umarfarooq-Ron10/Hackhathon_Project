"""
train.py — Download Roboflow dataset and fine-tune YOLOv11 on PPE data.
Run once before starting the app:  python train.py
"""

import os
import sys
import config


def download_dataset():
    """Download the PPE dataset from Roboflow."""
    try:
        from roboflow import Roboflow
    except ImportError:
        print("ERROR: roboflow not installed. Run: pip install roboflow")
        sys.exit(1)

    api_key = config.ROBOFLOW_API_KEY
    if api_key == "YOUR_ROBOFLOW_API_KEY":
        print("ERROR: Set ROBOFLOW_API_KEY in config.py or as environment variable.")
        sys.exit(1)

    print(f"[train] Downloading dataset from Roboflow...")
    rf = Roboflow(api_key=api_key)
    project = rf.workspace(config.ROBOFLOW_WORKSPACE).project(config.ROBOFLOW_PROJECT)
    version  = project.version(config.ROBOFLOW_VERSION)

    dataset = version.download(
        "yolov11",
        location=os.path.join("Training datasets", "ppe_dataset"),
        overwrite=False,
    )
    print(f"[train] Dataset downloaded to: {dataset.location}")
    return dataset.location


def train_model(dataset_path: str):
    """Fine-tune YOLOv11 on the downloaded dataset."""
    try:
        from ultralytics import YOLO
    except ImportError:
        print("ERROR: ultralytics not installed. Run: pip install ultralytics")
        sys.exit(1)

    data_yaml = os.path.join(dataset_path, "data.yaml")
    if not os.path.exists(data_yaml):
        # Try one level deeper
        for root, dirs, files in os.walk(dataset_path):
            if "data.yaml" in files:
                data_yaml = os.path.join(root, "data.yaml")
                break

    print(f"[train] Using data config: {data_yaml}")
    print(f"[train] Starting YOLOv11 fine-tuning...")

    model = YOLO("yolo11n.pt")   # nano — fast training; swap to yolo11s/m for better accuracy
    results = model.train(
        data=data_yaml,
        epochs=50,
        imgsz=640,
        batch=16,
        name="ppe_yolov11",
        project="models",
        patience=10,            # early stopping
        device="cpu",           # change to 0 if you have a CUDA GPU
        verbose=True,
    )

    # Copy best weights to expected model path
    best_weights = os.path.join("models", "ppe_yolov11", "weights", "best.pt")
    if os.path.exists(best_weights):
        import shutil
        os.makedirs("models", exist_ok=True)
        shutil.copy(best_weights, config.MODEL_PATH)
        print(f"[train] Best model saved to: {config.MODEL_PATH}")
    else:
        print(f"[train] WARNING: best.pt not found at {best_weights}")

    return results


if __name__ == "__main__":
    print("=" * 60)
    print("  SafeGuard AI — YOLOv11 PPE Model Training")
    print("=" * 60)

    dataset_location = download_dataset()
    train_model(dataset_location)

    print("\n[train] Training complete!")
    print(f"[train] Model saved to: {config.MODEL_PATH}")
    print("[train] You can now start the app with: python app.py")
