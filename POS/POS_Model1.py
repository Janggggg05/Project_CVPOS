from pathlib import Path

from ultralytics import YOLO


# =========================================================
# Model 1 : OBB
# =========================================================

# ค้นหา Model1_OBB.pt จากโฟลเดอร์เดียวกับไฟล์ POS_Model1.py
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


# =========================================================
# Function : Detect Objects (OBB)
# =========================================================

def detect_objects(frame, conf=0.1):
    """
    ตรวจจับ Object ด้วย Oriented Bounding Box (OBB)

    Parameters
    ----------
    frame : numpy.ndarray
        ภาพจาก OpenCV

    conf : float
        ค่า confidence threshold

    Returns
    -------
    annotated_frame : numpy.ndarray
        ภาพที่ตีกรอบ OBB แล้ว

    objects : list
        รายละเอียด Object ที่ตรวจพบ
    """

    results = model(
        frame,
        conf=conf,
        verbose=False
    )

    result = results[0]

    # =====================================================
    # ภาพที่มี Oriented Bounding Box
    # =====================================================

    annotated_frame = result.plot()

    objects = []

    # =====================================================
    # ตรวจสอบว่ามี OBB หรือไม่
    # =====================================================

    if result.obb is None:
        return annotated_frame, objects

    # =====================================================
    # อ่านข้อมูล OBB
    # =====================================================

    for i in range(len(result.obb)):

        # -------------------------------------------------
        # Class ID
        # -------------------------------------------------

        class_id = int(result.obb.cls[i])
        class_name = model.names[class_id]

        # -------------------------------------------------
        # Confidence
        # -------------------------------------------------

        confidence = float(result.obb.conf[i])

        # -------------------------------------------------
        # Bounding Box (XYXY)
        # -------------------------------------------------

        x1, y1, x2, y2 = map(
            int,
            result.obb.xyxy[i].tolist()
        )

        # -------------------------------------------------
        # OBB Polygon (4 จุด)
        # -------------------------------------------------

        polygon = result.obb.xyxyxyxy[i].tolist()

        polygon = [
            (int(point[0]), int(point[1]))
            for point in polygon
        ]

        # -------------------------------------------------
        # Rotation Information (XYWHR)
        # -------------------------------------------------

        x, y, w, h, rotation = (
            result.obb.xywhr[i].tolist()
        )

        # -------------------------------------------------
        # เก็บข้อมูล Object
        # -------------------------------------------------

        objects.append({
            "class_id": class_id,
            "class_name": class_name,
            "confidence": confidence,

            # Bounding Box ปกติ
            "bbox": (x1, y1, x2, y2),

            # OBB Polygon 4 จุด
            "polygon": polygon,

            # จุดกึ่งกลาง ขนาด และมุมหมุน
            "xywhr": (
                float(x),
                float(y),
                float(w),
                float(h),
                float(rotation)
            )
        })

    return annotated_frame, objects
