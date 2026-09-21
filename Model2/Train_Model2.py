"""Train_Model2.py
ตัวควบคุมการอัปเดต Model 2 สำหรับรันบนเครื่อง Local เท่านั้น

ลำดับการทำงาน:
1. Sync รูปจาก SQL
2. สร้าง Crop แบบ 1 ภาพต้นฉบับ -> 1 Crop
3. สร้าง YOLO Dataset
4. Train Model 2
5. คัดลอก best.pt ไปยัง Model2/models/Model2_latest.pt
6. เขียนสถานะลง Model2/model2_status.json

ต้องวางไฟล์นี้ไว้ข้าง Update_Model2.py
"""

from __future__ import annotations

import json
import shutil
import traceback
from datetime import datetime
from pathlib import Path

import importlib.util


def load_pipeline():
    candidates = [BASE_DIR / "Update_Model2.py", BASE_DIR / "Update_Model2_one_crop.py"]
    for candidate in candidates:
        if candidate.exists():
            spec = importlib.util.spec_from_file_location("model2_pipeline", candidate)
            if spec is None or spec.loader is None:
                continue
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module
    raise FileNotFoundError("ไม่พบ Update_Model2.py หรือ Update_Model2_one_crop.py")

BASE_DIR = Path(__file__).resolve().parent
pipeline = load_pipeline()
MODEL_DIR = BASE_DIR / "models"
STATUS_FILE = BASE_DIR / "model2_status.json"


def write_status(stage: str, progress: int, message: str, success: bool = False, error: str = ""):
    payload = {
        "stage": stage,
        "progress": max(0, min(100, int(progress))),
        "message": message,
        "success": success,
        "error": error,
        "updated_at": datetime.now().isoformat(timespec="seconds"),
    }
    STATUS_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[Train_Model2] {progress}% | {message}", flush=True)


def find_best_weight() -> Path:
    candidates = sorted(
        (pipeline.TRANMODEL_ROOT / "runs").glob("**/weights/best.pt"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if not candidates:
        raise FileNotFoundError("ไม่พบ best.pt หลัง Train Model 2")
    return candidates[0]


def main():
    try:
        write_status("starting", 0, "กำลังเริ่มอัปเดต Model 2")

        pipeline.random.seed(pipeline.RANDOM_SEED)
        pipeline.np.random.seed(pipeline.RANDOM_SEED)

        write_status("sync_sql", 10, "กำลังดึง Dataset จาก SQL")
        pipeline.sync_dataset_from_sql()

        classes = pipeline.list_product_classes()
        if not classes:
            raise RuntimeError("ไม่พบ Class สินค้าใน SQL")

        write_status("prepare_crop", 30, f"กำลังสร้าง Crop สำหรับ {len(classes)} Class")
        crops_by_class = pipeline.prepare_crops(classes)

        write_status("build_dataset", 50, "กำลังสร้าง YOLO Dataset")
        pipeline.build_yolo_dataset(classes, crops_by_class)

        write_status("training", 60, "กำลัง Train Model 2 อาจใช้เวลาสักครู่")
        pipeline.train_model2()

        best_weight = find_best_weight()
        MODEL_DIR.mkdir(parents=True, exist_ok=True)
        latest_model = MODEL_DIR / "Model2_latest.pt"
        shutil.copy2(best_weight, latest_model)

        # เก็บสำเนาแบบมีเวลา เพื่อย้อนกลับได้ถ้ารุ่นใหม่มีปัญหา
        version_name = datetime.now().strftime("Model2_%Y%m%d_%H%M%S.pt")
        versioned_model = MODEL_DIR / version_name
        shutil.copy2(best_weight, versioned_model)

        write_status(
            "completed",
            100,
            f"อัปเดต Model 2 เสร็จแล้ว: {latest_model.name}",
            success=True,
        )
        print(f"[Train_Model2] MODEL_LATEST={latest_model}", flush=True)
        print(f"[Train_Model2] MODEL_VERSION={versioned_model}", flush=True)

    except Exception as error:
        message = str(error)
        write_status("failed", 100, "อัปเดต Model 2 ไม่สำเร็จ", success=False, error=message)
        traceback.print_exc()
        raise


if __name__ == "__main__":
    main()
