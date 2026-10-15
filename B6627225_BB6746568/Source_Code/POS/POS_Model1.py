from pathlib import Path

from ultralytics import YOLO

BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "Model1_OBB.pt"

if not MODEL_PATH.exists():
    raise FileNotFoundError(
        f"ไม่พบไฟล์ Model 1: {MODEL_PATH}\n"
        "กรุณาตรวจสอบว่า Model1_OBB.pt อยู่ในโฟลเดอร์ POS เดียวกับ POS_Model1.py"
    )

print(f"กำลังโหลด Model 1 จาก: {MODEL_PATH}")

model = YOLO(str(MODEL_PATH))

print("โหลด Model 1 สำเร็จ")
print("Class:", model.names)

def detect_objects(frame, conf=0.1):
    results = model(
        frame,
        conf=conf,
        verbose=False
    )
    result = results[0]
    annotated_frame = result.plot()
    objects = []

    if result.obb is None:
        return annotated_frame, objects

    for i in range(len(result.obb)):
        class_id = int(result.obb.cls[i])
        class_name = model.names[class_id]
        confidence = float(result.obb.conf[i])
        x1, y1, x2, y2 = map(
            int,
            result.obb.xyxy[i].tolist()
        )
        polygon = result.obb.xyxyxyxy[i].tolist()
        polygon = [
            (int(point[0]), int(point[1]))
            for point in polygon
        ]
        x, y, w, h, rotation = (
            result.obb.xywhr[i].tolist()
        )
        objects.append({
            "class_id": class_id,
            "class_name": class_name,
            "confidence": confidence,

            "bbox": (x1, y1, x2, y2),

            "polygon": polygon,

            "xywhr": (
                float(x),
                float(y),
                float(w),
                float(h),
                float(rotation)
            )
        })

    return annotated_frame, objects
