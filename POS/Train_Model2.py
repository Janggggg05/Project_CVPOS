"""Train_Model2.py
ตัวควบคุมการเทรน Model 2 สำหรับรันบนเครื่อง Local เท่านั้น

สคริปต์นี้ถูกวางไว้ในโฟลเดอร์ POS/ ข้าง Update_Model2.py และ
Crop_Model2.py ทั้งหมด และถูกเรียกจากหน้าตั้งค่าใน POS_CreateUI.py
(ปุ่ม "⚙ ตั้งค่า / อัปเดต Dataset" มุมขวาบน) ผ่าน QProcess

มีสองโหมดการทำงาน:

1) โหมดใหม่ (มี --model-dir): ใช้จาก POS_CreateUI.py หลังจากที่ sync
   (Update_Model2.py --sync-only) และ crop (Crop_Model2.py) เสร็จแล้ว
   สคริปต์นี้จะแค่สร้าง YOLO dataset จาก crop ที่มีอยู่แล้วบนดิสก์
   (ไม่ sync ไม่ crop ซ้ำ) แล้ว train โดยตั้งชื่อ run แบบมี timestamp
   (model2_YYYYmmdd_HHMMSS) เพื่อให้เก็บได้หลายเวอร์ชัน — การเลือกว่าจะ
   ใช้เวอร์ชันไหนเป็นโมเดลที่ใช้งานจริง (models/Model2.pt) เป็นหน้าที่ของ
   ปุ่ม "บันทึกและเริ่มใช้งาน" ใน POS_CreateUI.py เอง ไม่ใช่สคริปต์นี้

2) โหมดเดิม (ไม่มี --model-dir): รัน pipeline แบบครบวงจร sync + crop +
   build dataset + train ในทีเดียว (เหมือนพฤติกรรมเดิม) แล้วคัดลอก
   best.pt ไปเป็น models/Model2.pt โดยอัตโนมัติ เก็บไว้ให้ใช้แบบ
   บรรทัดคำสั่งตรง ๆ ได้ถ้าต้องการ ไม่ผูกกับหน้า UI

ป้องกันการรันซ้อน: ใช้ไฟล์ model2_update.lock (เก็บ PID) ถ้ามีรอบอื่นรันอยู่
สคริปต์นี้จะจบทันทีโดยไม่แตะสถานะของรอบที่กำลังรัน

ความคืบหน้า: write_status() เขียนทั้งไฟล์ model2_status.json (ให้เว็บ/
เครื่องมืออื่นอ่าน) และพิมพ์บรรทัด "[PROGRESS] i/100" แบบดิบ (ไม่มี prefix)
ให้ POS_CreateUI.py จับด้วย regex `\\[PROGRESS\\]\\s+(\\d+)/(\\d+)` ได้ทันที
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

import psutil  # ติดมากับ ultralytics อยู่แล้ว

# SCRIPT_DIR คงที่เสมอ ใช้หา Update_Model2.py ที่อยู่ข้าง ๆ ไฟล์นี้
# (ต่างจาก BASE_DIR ที่ผู้ใช้เลือกเปลี่ยนได้ผ่าน --model-dir สำหรับที่เก็บ
# ผลลัพธ์/สถานะ)
SCRIPT_DIR = Path(__file__).resolve().parent

BASE_DIR = SCRIPT_DIR
MODEL_DIR = BASE_DIR / "models"
STATUS_FILE = BASE_DIR / "model2_status.json"
LOCK_FILE = BASE_DIR / "model2_update.lock"

# ชื่อไฟล์โมเดลที่ใช้งานจริง (โหมดเดิมจะคัดลอก best.pt มาที่ชื่อนี้เอง
# โหมดใหม่ผ่าน --model-dir ปล่อยให้ POS_CreateUI.py เป็นคนคัดลอกตอนกด
# "บันทึกและเริ่มใช้งาน" แทน)
LATEST_MODEL_NAME = "Model2.pt"

# ช่วงความคืบหน้าของขั้นตอน Train (ให้ epoch ไล่ตั้งแต่ค่านี้ถึงค่าปลาย)
TRAIN_PROGRESS_START = 60
TRAIN_PROGRESS_END = 95


def _apply_model_dir_override(model_dir: Path) -> None:
    """เปลี่ยนตำแหน่งที่เก็บ models/model2_status.json/lock ให้ชี้ไปที่
    model_dir แทน SCRIPT_DIR เดิม (ใช้ตอนถูกเรียกจาก POS_CreateUI.py ด้วย
    --model-dir ซึ่งปกติจะเป็นโฟลเดอร์เดียวกับ SCRIPT_DIR อยู่แล้ว แต่รองรับ
    กรณีผู้ใช้เลือกโฟลเดอร์อื่นด้วย)"""
    global BASE_DIR, MODEL_DIR, STATUS_FILE, LOCK_FILE

    BASE_DIR = Path(model_dir).expanduser().resolve()
    BASE_DIR.mkdir(parents=True, exist_ok=True)

    MODEL_DIR = BASE_DIR / "models"
    STATUS_FILE = BASE_DIR / "model2_status.json"
    LOCK_FILE = BASE_DIR / "model2_update.lock"


# =========================================================
# LOCK (กันรันซ้อน)
# =========================================================

def _read_lock() -> dict | None:
    try:
        return json.loads(LOCK_FILE.read_text(encoding="utf-8"))
    except Exception:
        return None


def is_lock_active() -> bool:
    """
    lock ยังมีผลไหม: process ที่เขียน lock ต้องยังรันอยู่จริง
    (เทียบเวลาสร้าง process ด้วย กัน PID ถูกนำกลับไปใช้กับโปรแกรมอื่น)
    """
    info = _read_lock()
    if not info:
        return False

    try:
        pid = int(info["pid"])
        created = float(info["created"])
        return abs(psutil.Process(pid).create_time() - created) < 2
    except Exception:
        return False


def acquire_lock() -> None:
    payload = json.dumps(
        {
            "pid": os.getpid(),
            "created": psutil.Process().create_time(),
        }
    )

    for _ in range(2):
        try:
            # โหมด "x" สร้างไฟล์ได้เมื่อยังไม่มีเท่านั้น (กันสองโปรเซสแย่งกัน)
            with open(LOCK_FILE, "x", encoding="utf-8") as file:
                file.write(payload)
            return
        except FileExistsError:
            if is_lock_active():
                info = _read_lock() or {}
                raise RuntimeError(
                    f"มีการเทรน Model 2 กำลังทำงานอยู่แล้ว (PID {info.get('pid')})"
                )
            # lock ค้างจากรอบที่ตายไปแล้ว: ลบแล้วลองใหม่
            LOCK_FILE.unlink(missing_ok=True)

    raise RuntimeError("ขอ lock สำหรับเทรน Model 2 ไม่สำเร็จ")


def release_lock() -> None:
    info = _read_lock()
    if info and info.get("pid") == os.getpid():
        LOCK_FILE.unlink(missing_ok=True)


# =========================================================
# HELPERS
# =========================================================

def load_pipeline():
    """โหลด Update_Model2.py ที่อยู่ข้าง ๆ ไฟล์นี้เสมอ (ใช้ SCRIPT_DIR ไม่ใช่
    BASE_DIR ที่อาจถูก override) เพราะโค้ด pipeline (sync/crop/build/train)
    อยู่คงที่ ไม่ได้ย้ายตามโฟลเดอร์ที่ผู้ใช้เลือกเก็บผลลัพธ์"""
    candidates = [
        SCRIPT_DIR / "Update_Model2.py",
        SCRIPT_DIR / "Update_Model2_one_crop.py",
    ]
    for candidate in candidates:
        if candidate.exists():
            spec = importlib.util.spec_from_file_location("model2_pipeline", candidate)
            if spec is None or spec.loader is None:
                continue
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module
    raise FileNotFoundError("ไม่พบ Update_Model2.py หรือ Update_Model2_one_crop.py")


def write_status(stage: str, progress: int, message: str, success: bool = False, error: str = ""):
    progress = max(0, min(100, int(progress)))

    payload = {
        "stage": stage,
        "progress": progress,
        "message": message,
        "success": success,
        "error": error,
        "updated_at": datetime.now().isoformat(timespec="seconds"),
    }

    # เขียนไฟล์ชั่วคราวแล้วสลับ เพื่อไม่ให้หน้าควบคุมอ่านเจอ JSON ที่เขียนไม่จบ
    STATUS_FILE.parent.mkdir(parents=True, exist_ok=True)
    temp_file = STATUS_FILE.with_name(STATUS_FILE.name + ".tmp")
    temp_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp_file, STATUS_FILE)

    print(f"[Train_Model2] {progress}% | {message}", flush=True)
    # บรรทัดดิบสำหรับ POS_CreateUI.py (regex \[PROGRESS\]\s+(\d+)/(\d+))
    print(f"[PROGRESS] {progress}/100", flush=True)


def find_best_weight(pipeline, started_at: float, runs_root: Path | None = None) -> Path:
    """หา best.pt ที่เพิ่งถูกสร้างในรอบนี้ (ไม่หยิบไฟล์เก่าจากรอบก่อนมาใช้)"""
    search_root = runs_root or (pipeline.TRANMODEL_ROOT / "runs")
    candidates = sorted(
        search_root.glob("**/weights/best.pt"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if not candidates:
        raise FileNotFoundError("ไม่พบ best.pt หลัง Train Model 2")

    best = candidates[0]
    if best.stat().st_mtime < started_at - 1:
        raise RuntimeError(
            f"best.pt ล่าสุดเก่ากว่าเวลาเริ่มรอบนี้ ({best}) "
            f"แปลว่ารอบนี้ Train ไม่ได้สร้างโมเดลใหม่"
        )
    return best


def atomic_copy(source: Path, destination: Path) -> None:
    """คัดลอกเป็นไฟล์ชั่วคราวก่อนแล้วสลับชื่อ ให้ POS ไม่เจอไฟล์โมเดลที่เขียนไม่จบ"""
    temp_path = destination.with_name(destination.name + ".tmp")
    try:
        shutil.copy2(source, temp_path)
        os.replace(temp_path, destination)
    finally:
        temp_path.unlink(missing_ok=True)


# =========================================================
# โหมดใหม่: train จาก crop ที่มีอยู่แล้ว (เรียกจาก POS_CreateUI.py)
# =========================================================

def run_train_from_existing_crops(model_dir: Path) -> None:
    """
    Train Model 2 จาก crop ที่ Crop_Model2.py เตรียมไว้แล้วใน
    <model_dir>/tranmodel/crops (ไม่ sync จาก SQL ไม่ครอปซ้ำ)

    ตั้งชื่อ run แบบมี timestamp เพื่อให้เก็บได้หลายเวอร์ชัน
    การเลือกเวอร์ชันไหนเป็นโมเดลที่ใช้งานจริงเป็นหน้าที่ของ
    POS_CreateUI.py (ปุ่ม "บันทึกและเริ่มใช้งาน") ไม่ใช่สคริปต์นี้
    """
    started_at = time.time()

    _apply_model_dir_override(model_dir)

    write_status("starting", 0, "กำลังเริ่มเทรน Model 2 จาก crop ที่เตรียมไว้")

    pipeline = load_pipeline()
    pipeline._apply_output_dir(BASE_DIR)

    write_status("build_dataset", 40, "กำลังสร้าง YOLO Dataset จาก crop ที่มีอยู่")
    classes, crops_by_class = pipeline.collect_existing_crops(pipeline.CROPS_ROOT)

    if not classes:
        raise RuntimeError(f"ไม่พบ crop ที่เตรียมไว้ใน {pipeline.CROPS_ROOT}")

    pipeline.build_yolo_dataset(classes, crops_by_class)

    run_name = datetime.now().strftime("model2_%Y%m%d_%H%M%S")

    write_status("training", TRAIN_PROGRESS_START, "กำลัง Train Model 2 อาจใช้เวลาสักครู่")

    def on_epoch_end(current: int, total: int) -> None:
        span = TRAIN_PROGRESS_END - TRAIN_PROGRESS_START
        progress = TRAIN_PROGRESS_START + int(span * current / max(total, 1))
        write_status("training", progress, f"กำลัง Train Model 2: epoch {current}/{total}")

    pipeline.train_model2(on_epoch_end=on_epoch_end, run_name=run_name)

    write_status("finalizing", 97, "กำลังตรวจสอบผลลัพธ์การเทรน")
    best_weight = find_best_weight(pipeline, started_at, runs_root=pipeline.TRANMODEL_ROOT / "runs")

    write_status(
        "completed",
        100,
        f"เทรน Model 2 เสร็จแล้ว: {run_name}",
        success=True,
    )
    print(f"[Train_Model2] MODEL_RUN={run_name}", flush=True)
    print(f"[Train_Model2] MODEL_WEIGHT={best_weight}", flush=True)


# =========================================================
# โหมดเดิม: pipeline ครบวงจร (sync + crop + build + train + copy)
# =========================================================

def run_update() -> None:
    started_at = time.time()

    write_status("starting", 0, "กำลังเริ่มอัปเดต Model 2")

    pipeline = load_pipeline()

    pipeline.random.seed(pipeline.RANDOM_SEED)
    pipeline.np.random.seed(pipeline.RANDOM_SEED)

    if not pipeline.MODEL1_PATH.exists():
        raise FileNotFoundError(f"ไม่พบ Model 1: {pipeline.MODEL1_PATH}")

    write_status("sync_sql", 10, "กำลังดึงรูปใหม่จาก SQL")
    pipeline.sync_dataset_from_sql()

    classes = pipeline.list_product_classes()
    if not classes:
        raise RuntimeError("ไม่พบ Class สินค้าใน SQL")

    write_status("prepare_crop", 30, f"กำลังสร้าง Crop สำหรับ {len(classes)} Class")
    crops_by_class = pipeline.prepare_crops(classes)

    write_status("build_dataset", 50, "กำลังสร้าง YOLO Dataset")
    pipeline.build_yolo_dataset(classes, crops_by_class)

    write_status("training", TRAIN_PROGRESS_START, "กำลัง Train Model 2 อาจใช้เวลาสักครู่")

    def on_epoch_end(current: int, total: int) -> None:
        span = TRAIN_PROGRESS_END - TRAIN_PROGRESS_START
        progress = TRAIN_PROGRESS_START + int(span * current / max(total, 1))
        write_status("training", progress, f"กำลัง Train Model 2: epoch {current}/{total}")

    pipeline.train_model2(on_epoch_end=on_epoch_end)

    write_status("finalizing", 97, "กำลังบันทึกโมเดลใหม่")
    best_weight = find_best_weight(pipeline, started_at)

    MODEL_DIR.mkdir(parents=True, exist_ok=True)

    # เก็บสำเนาแบบมีเวลา เพื่อย้อนกลับได้ถ้ารุ่นใหม่มีปัญหา
    version_name = datetime.now().strftime("Model2_%Y%m%d_%H%M%S.pt")
    versioned_model = MODEL_DIR / version_name
    atomic_copy(best_weight, versioned_model)

    latest_model = MODEL_DIR / LATEST_MODEL_NAME
    atomic_copy(best_weight, latest_model)

    write_status(
        "completed",
        100,
        f"อัปเดต Model 2 เสร็จแล้ว: {latest_model.name}",
        success=True,
    )
    print(f"[Train_Model2] MODEL_LATEST={latest_model}", flush=True)
    print(f"[Train_Model2] MODEL_VERSION={versioned_model}", flush=True)


# =========================================================
# MAIN
# =========================================================

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Train Model 2")

    parser.add_argument(
        "--model-dir",
        type=str,
        default=None,
        help="โฟลเดอร์ที่มี tranmodel/crops เตรียมไว้แล้ว "
        "(ใช้โหมดใหม่: train จาก crop ที่มีอยู่ ไม่ sync/crop ซ้ำ "
        "เรียกจาก POS_CreateUI.py)",
    )

    return parser.parse_args()


def main() -> None:
    args = parse_args()

    try:
        acquire_lock()
    except RuntimeError as error:
        # มีรอบอื่นรันอยู่: จบเลย ไม่แตะสถานะและ lock ของรอบนั้น
        print(f"[Train_Model2] {error}", flush=True)
        sys.exit(1)

    try:
        if args.model_dir:
            run_train_from_existing_crops(Path(args.model_dir))
        else:
            run_update()

    except BaseException as error:
        # BaseException เพื่อจับ Ctrl+C / การถูกสั่งหยุด ให้สถานะไม่ค้างที่ "training"
        if isinstance(error, KeyboardInterrupt):
            message = "ถูกยกเลิกโดยผู้ใช้ (Ctrl+C)"
        else:
            message = str(error) or error.__class__.__name__

        write_status("failed", 100, "เทรน Model 2 ไม่สำเร็จ", success=False, error=message)
        traceback.print_exc()
        raise

    finally:
        release_lock()


if __name__ == "__main__":
    main()