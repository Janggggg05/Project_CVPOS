"""
Update_Model2.py
================
Pipeline เวอร์ชันแรก:

1) ดึงรูปภาพจาก SQL ตาราง product_images แล้วสร้างโฟลเดอร์อัตโนมัติ
2) ใช้ Model 1 OBB ตรวจจับวัตถุ
3) Crop + หมุนวัตถุให้ตรงด้วย Perspective Transform
4) สร้าง Dataset สำหรับ Model 2 แบบ YOLO Detection
   - ภาพที่ Crop แล้วจะมีสินค้า 1 ชิ้นเต็มภาพ
   - Label จึงเป็นกรอบเต็มภาพ: 0.5 0.5 1.0 1.0
5) แบ่ง train / val / test
6) สร้าง data.yaml
7) Train Model 2

โครงสร้างที่คาดหวัง:

SQL_DATASET/
├── 885xxxx/
│   ├── image_01.jpg
│   ├── image_02.jpg
│   └── ...
├── 885yyyy/
│   └── ...
└── ...

หมายเหตุ:
- ชื่อโฟลเดอร์สินค้า = class name / รหัสสินค้า
- Model 1 ต้องเป็นโมเดล OBB ที่ Ultralytics โหลดได้
- ก่อนนำไปใช้จริง ควรตรวจสอบภาพใน TRANMODEL_ROOT/crops
"""

from __future__ import annotations

import argparse
import os
import random
import shutil
import stat
import sys
import time
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np
from ultralytics import YOLO


# ทำให้สามารถ import Warehouse/connect_db.py ได้เมื่อรันไฟล์จากโฟลเดอร์ Model2
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

try:
    from Warehouse.connect_db import get_connection
except ImportError as error:
    raise ImportError(
        f"Import Warehouse.connect_db ไม่สำเร็จ (PROJECT_ROOT={PROJECT_ROOT}) "
        f"สคริปต์นี้สมมติว่าตัวเองอยู่ในโฟลเดอร์ย่อยขั้นเดียวใต้ root โปรเจกต์ "
        f"ที่มีโฟลเดอร์ Warehouse/connect_db.py อยู่ ถ้าย้ายไฟล์นี้ไปที่อื่น "
        f"ให้ปรับ PROJECT_ROOT ให้ชี้ถูกที่: {error}"
    ) from error


# =========================================================
# CONFIG
# =========================================================

BASE_DIR = Path(__file__).resolve().parent

# Model 1 อยู่ในโฟลเดอร์ POS ของโปรเจกต์เดียวกัน
MODEL1_PATH = PROJECT_ROOT / "POS" / "Model1_OBB.pt"

MODEL2_BASE_MODEL = "yolo12s.pt"

# Dataset จะถูกสร้างอัตโนมัติจากข้อมูลใน TiDB Cloud
DATASET_ROOT = BASE_DIR / "SQL_DATASET"

# โฟลเดอร์ชั่วคราวสำหรับ sync: เขียนข้อมูลใหม่ลงที่นี่ให้ครบก่อน แล้วค่อยสลับ
# มาแทน DATASET_ROOT ทีเดียวตอนจบ (กัน DATASET_ROOT เดิมหายถ้า sync ล้มเหลว
# กลางทาง เช่น การเชื่อมต่อฐานข้อมูลหลุด)
DATASET_ROOT_TMP = BASE_DIR / "SQL_DATASET_tmp"

# จำนวนแถวที่ดึงต่อรอบจาก cursor แทนการ fetchall() ทีเดียวทั้งหมด
# ป้องกันการโหลดรูปภาพทุกแถว (BLOB) เข้าหน่วยความจำพร้อมกันทั้งหมด
SQL_FETCH_BATCH_SIZE = 200

# ผลลัพธ์การ Crop และ YOLO Dataset
TRANMODEL_ROOT = BASE_DIR / "tranmodel"

CROPS_ROOT = TRANMODEL_ROOT / "crops"
YOLO_ROOT = TRANMODEL_ROOT / "yolo_dataset"
DATA_YAML = YOLO_ROOT / "data.yaml"

CONF_THRESHOLD = 0.10
IMAGE_SIZE = 640

EPOCHS = 100
BATCH = 16
PATIENCE = 20
DEVICE = 0

TRAIN_RATIO = 0.70
VAL_RATIO = 0.20
TEST_RATIO = 0.10

RANDOM_SEED = 42

IMAGE_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".webp",
    ".bmp",
}


# =========================================================
# SQL DATASET SYNC
# =========================================================

def _image_bytes_to_jpg(image_data: bytes, output_path: Path) -> bool:
    """แปลง BLOB รูปภาพจาก SQL เป็นไฟล์ JPG ที่ OpenCV อ่านได้"""
    try:
        buffer = np.frombuffer(image_data, dtype=np.uint8)
        image = cv2.imdecode(buffer, cv2.IMREAD_COLOR)

        if image is None or image.size == 0:
            return False

        output_path.parent.mkdir(parents=True, exist_ok=True)
        return bool(
            cv2.imwrite(
                str(output_path),
                image,
                [int(cv2.IMWRITE_JPEG_QUALITY), 95],
            )
        )
    except Exception as error:
        log(f"แปลงรูปภาพไม่สำเร็จ: {error}")
        return False


def _fetch_synced_product_ids(cursor) -> list:
    """
    ดึงรายการ product_id ที่มีรูปภาพ (query เล็ก ไม่มี BLOB) เพื่อใช้วน
    ดึงรูปทีละสินค้าแทนการ query รูปทั้งหมดพร้อมกันในคำสั่งเดียว
    """
    cursor.execute(
        """
        SELECT DISTINCT pi.product_id
        FROM product_images AS pi
        INNER JOIN products AS p
            ON p.product_id = pi.product_id
        WHERE pi.image_data IS NOT NULL
        ORDER BY pi.product_id
        """
    )
    return [row[0] for row in cursor.fetchall()]


def sync_dataset_from_sql() -> int:
    """
    ดึง product_id และ image_data จากตาราง product_images ใน TiDB Cloud
    แล้วสร้างโฟลเดอร์ SQL_DATASET/<รหัสสินค้า>/ ให้โดยอัตโนมัติ

    ดึงข้อมูลทีละสินค้า (query แยกต่อ product_id) แทนการ query รูปภาพ
    ทั้งหมดพร้อมกันในคำสั่งเดียว เพราะการ ORDER BY ข้ามทั้งตารางที่มีคอลัมน์
    BLOB ขนาดใหญ่ทำให้ TiDB ต้องจัดเรียง/รวมผลลัพธ์ทั้งหมดในหน่วยความจำ
    ฝั่งเซิร์ฟเวอร์ก่อนส่งกลับ ซึ่งชนขีดจำกัด tidb_server_memory_limit ได้
    ง่ายเมื่อข้อมูลรูปภาพเยอะ การแยก query ต่อสินค้าทำให้แต่ละคำสั่งมีขนาด
    ผลลัพธ์เล็กลงมาก

    เขียนข้อมูลลง DATASET_ROOT_TMP ให้ครบสมบูรณ์ก่อน แล้วค่อยสลับมาแทน
    DATASET_ROOT ทีเดียวตอนจบ (atomic swap) เพื่อไม่ให้ Dataset เดิมที่เคย
    sync สำเร็จไว้หายไป หากรอบใหม่ล้มเหลวกลางทาง เช่น การเชื่อมต่อฐานข้อมูล
    หลุดระหว่างดึงข้อมูล

    คืนค่าจำนวนรูปภาพที่บันทึกสำเร็จ
    """
    log("กำลังดึง Dataset จาก SQL...")

    conn = get_connection()
    if conn is None:
        raise ConnectionError(
            "เชื่อมต่อฐานข้อมูลไม่สำเร็จ กรุณาตรวจสอบ Streamlit secrets "
            "หรือการตั้งค่าฐานข้อมูลใน Warehouse/connect_db.py"
        )

    # sync ลงโฟลเดอร์ชั่วคราวก่อน ไม่แตะ DATASET_ROOT ตัวจริงจนกว่าจะสำเร็จ
    clean_directory(DATASET_ROOT_TMP)

    saved_count = 0
    skipped_count = 0

    try:
        try:
            cursor = conn.cursor()

            product_ids = _fetch_synced_product_ids(cursor)
            log(f"พบสินค้าที่มีรูปภาพใน SQL: {len(product_ids)} รายการ")

            for product_id in product_ids:
                # query แยกทีละสินค้า ขอบเขตผลลัพธ์เล็กลงมาก เทียบกับ
                # ORDER BY ข้ามทั้งตารางในคำสั่งเดียว
                cursor.execute(
                    """
                    SELECT pi.image_id, pi.image_data
                    FROM product_images AS pi
                    WHERE pi.product_id = %s
                        AND pi.image_data IS NOT NULL
                    ORDER BY pi.sort_order, pi.image_id
                    """,
                    (product_id,),
                )

                while True:
                    # ดึงทีละ batch เผื่อสินค้าบางตัวมีรูปจำนวนมาก
                    rows = cursor.fetchmany(SQL_FETCH_BATCH_SIZE)

                    if not rows:
                        break

                    for image_id, image_data in rows:
                        if image_data is None:
                            skipped_count += 1
                            continue

                        if isinstance(image_data, memoryview):
                            image_data = image_data.tobytes()
                        else:
                            image_data = bytes(image_data)

                        product_folder = DATASET_ROOT_TMP / str(product_id)
                        output_path = (
                            product_folder / f"image_{image_id}.jpg"
                        )

                        if _image_bytes_to_jpg(image_data, output_path):
                            saved_count += 1
                        else:
                            skipped_count += 1
                            log(
                                f"ข้ามรูปภาพที่อ่านไม่ได้: "
                                f"product_id={product_id}, "
                                f"image_id={image_id}"
                            )

            cursor.close()

        finally:
            conn.close()

        log(
            f"Sync SQL เสร็จ: บันทึก {saved_count} รูป, "
            f"ข้าม {skipped_count} รูป"
        )

        if saved_count == 0:
            raise RuntimeError(
                "ไม่พบรูปภาพที่นำไปสร้าง Dataset ได้จาก product_images"
            )

    except BaseException:
        # sync ไม่สำเร็จ: ล้างโฟลเดอร์ชั่วคราวทิ้ง แต่ไม่แตะ DATASET_ROOT เดิม
        shutil.rmtree(DATASET_ROOT_TMP, ignore_errors=True)
        raise

    # sync สำเร็จครบแล้วเท่านั้นถึงจะมาถึงจุดนี้ ค่อยสลับโฟลเดอร์
    if DATASET_ROOT.exists():
        shutil.rmtree(DATASET_ROOT)
    DATASET_ROOT_TMP.rename(DATASET_ROOT)

    return saved_count


# =========================================================
# GENERAL HELPERS
# =========================================================

def log(message: str) -> None:
    print(f"[Update_Model2] {message}")


def _clear_readonly_and_retry(func, path, exc_info) -> None:
    """
    onerror callback สำหรับ shutil.rmtree (Windows):
    ถ้าลบไม่ได้เพราะไฟล์/โฟลเดอร์ถูกตั้ง read-only ให้ลบ attribute นั้น
    แล้วลองคำสั่งเดิมอีกครั้ง ถ้ายังลบไม่ได้จะปล่อยให้ exception หลุดออกไป
    ให้ retry loop ใน clean_directory() จัดการต่อ
    """
    os.chmod(path, stat.S_IWRITE)
    func(path)


def clean_directory(
    path: Path,
    retries: int = 5,
    delay_seconds: float = 1.0,
) -> None:
    """
    ลบโฟลเดอร์เก่าแล้วสร้างใหม่ ป้องกันข้อมูลรอบก่อนปนกัน

    บน Windows บางครั้ง shutil.rmtree ล้มเหลวด้วย PermissionError ชั่วคราว
    (เช่น Streamlit file watcher, โปรแกรม sync ไฟล์, หรือ Antivirus ถือ
    handle ของไฟล์/โฟลเดอร์ค้างไว้เสี้ยววินาที) จึงลองใหม่พร้อมหน่วงเวลา
    ก่อนที่จะ raise error จริงออกไป
    """
    if not path.exists():
        path.mkdir(parents=True, exist_ok=True)
        return

    last_error: OSError | None = None

    for attempt in range(1, retries + 1):
        try:
            shutil.rmtree(path, onerror=_clear_readonly_and_retry)
            last_error = None
            break
        except OSError as error:
            last_error = error
            log(
                f"ลบโฟลเดอร์ไม่สำเร็จ (ครั้งที่ {attempt}/{retries}): "
                f"{path} — {error}"
            )
            time.sleep(delay_seconds)

    if last_error is not None:
        raise last_error

    path.mkdir(parents=True, exist_ok=True)


def list_product_classes() -> list[str]:
    """อ่านชื่อ class จากชื่อโฟลเดอร์สินค้า"""
    if not DATASET_ROOT.exists():
        raise FileNotFoundError(
            f"ไม่พบโฟลเดอร์ Dataset: {DATASET_ROOT}"
        )

    classes = sorted(
        folder.name
        for folder in DATASET_ROOT.iterdir()
        if folder.is_dir()
    )

    if not classes:
        raise RuntimeError(
            f"ไม่พบโฟลเดอร์รหัสสินค้าใน {DATASET_ROOT}"
        )

    return classes


def list_images(folder: Path) -> list[Path]:
    return sorted(
        path
        for path in folder.rglob("*")
        if path.is_file()
        and path.suffix.lower() in IMAGE_EXTENSIONS
    )


# =========================================================
# OBB CROP / ROTATE
# =========================================================

def order_points(points: np.ndarray) -> np.ndarray:
    """
    จัดลำดับจุดเป็น:
    top-left, top-right, bottom-right, bottom-left
    """
    points = np.asarray(points, dtype=np.float32)

    if points.shape != (4, 2):
        raise ValueError(
            f"ต้องการจุด 4 จุด แต่ได้รับ shape={points.shape}"
        )

    ordered = np.zeros((4, 2), dtype=np.float32)

    point_sum = points.sum(axis=1)
    point_diff = np.diff(points, axis=1).reshape(-1)

    ordered[0] = points[np.argmin(point_sum)]   # top-left
    ordered[2] = points[np.argmax(point_sum)]   # bottom-right
    ordered[1] = points[np.argmin(point_diff)]  # top-right
    ordered[3] = points[np.argmax(point_diff)]  # bottom-left

    return ordered


def perspective_crop(
    image: np.ndarray,
    corners: np.ndarray,
    padding: int = 8,
) -> np.ndarray | None:
    """
    Crop วัตถุจาก OBB แล้วหมุนให้เป็นแนวตรงด้วย Perspective Transform
    """
    try:
        rect = order_points(corners)

        top_width = np.linalg.norm(rect[1] - rect[0])
        bottom_width = np.linalg.norm(rect[2] - rect[3])
        left_height = np.linalg.norm(rect[3] - rect[0])
        right_height = np.linalg.norm(rect[2] - rect[1])

        width = max(int(round(max(top_width, bottom_width))), 1)
        height = max(int(round(max(left_height, right_height))), 1)

        if width < 5 or height < 5:
            return None

        # ป้องกันภาพบางกรณีที่หมุนแล้วกลับด้านผิดทิศ
        if height > width:
            rect = np.roll(rect, 1, axis=0)
            width, height = height, width

        output_width = width + (padding * 2)
        output_height = height + (padding * 2)

        destination = np.array(
            [
                [padding, padding],
                [output_width - padding - 1, padding],
                [output_width - padding - 1, output_height - padding - 1],
                [padding, output_height - padding - 1],
            ],
            dtype=np.float32,
        )

        matrix = cv2.getPerspectiveTransform(rect, destination)

        cropped = cv2.warpPerspective(
            image,
            matrix,
            (output_width, output_height),
            flags=cv2.INTER_CUBIC,
            borderMode=cv2.BORDER_REPLICATE,
        )

        if cropped is None or cropped.size == 0:
            return None

        return cropped

    except Exception as error:
        log(f"Crop ไม่สำเร็จ: {error}")
        return None


def detect_and_crop(
    model: YOLO,
    image_path: Path,
    output_folder: Path,
    conf: float,
) -> list[Path]:
    """
    ใช้ Model 1 OBB ตรวจจับภาพหนึ่งภาพ แล้วบันทึก crop ทุกวัตถุ
    คืนค่า list ของ path ไฟล์ crop ที่บันทึกสำเร็จ (ตรงตัว ไม่ต้องพึ่ง
    การ diff ชื่อไฟล์ในโฟลเดอร์ภายหลัง ซึ่งเคยผิดพลาดเมื่อชื่อไฟล์
    ระหว่างภาพต่างๆ เรียงลำดับตัวอักษรไม่ตรงกับลำดับที่ประมวลผลจริง
    เช่น "img10_..." เรียงมาก่อน "img1_..." ทำให้ diff ตามช่วงดัชนี
    เจอไฟล์ผิดตัว)
    """
    image = cv2.imread(str(image_path))

    if image is None:
        log(f"อ่านภาพไม่ได้: {image_path}")
        return []

    results = model.predict(
        source=image,
        conf=conf,
        imgsz=IMAGE_SIZE,
        verbose=False,
    )

    if not results:
        return []

    result = results[0]

    if result.obb is None or len(result.obb) == 0:
        log(f"ไม่พบ OBB: {image_path.name}")
        return []

    xyxyxyxy = result.obb.xyxyxyxy.cpu().numpy()
    confidences = result.obb.conf.cpu().numpy()

    saved_paths: list[Path] = []

    for index, (corners, confidence) in enumerate(
        zip(xyxyxyxy, confidences),
        start=1,
    ):
        if float(confidence) < conf:
            continue

        cropped = perspective_crop(image, corners)

        if cropped is None:
            continue

        output_name = (
            f"{image_path.stem}_object_{index:03d}.jpg"
        )
        output_path = output_folder / output_name

        success = cv2.imwrite(
            str(output_path),
            cropped,
            [int(cv2.IMWRITE_JPEG_QUALITY), 95],
        )

        if success:
            saved_paths.append(output_path)

    return saved_paths


# =========================================================
# PREPARE CROPS
# =========================================================

def prepare_crops(classes: list[str]) -> dict[str, list[Path]]:
    """
    สร้าง crop แยกตามรหัสสินค้า

    คืนค่า:
        {
            "รหัสสินค้า": [crop_path_1, crop_path_2, ...]
        }
    """
    clean_directory(CROPS_ROOT)

    model1 = YOLO(str(MODEL1_PATH))
    log(f"โหลด Model 1 สำเร็จ: {MODEL1_PATH}")
    log(f"Model 1 classes: {model1.names}")

    crops_by_class: dict[str, list[Path]] = defaultdict(list)

    total_source_images = 0
    total_crops = 0

    for product_code in classes:
        source_folder = DATASET_ROOT / product_code
        output_folder = CROPS_ROOT / product_code
        output_folder.mkdir(parents=True, exist_ok=True)

        images = list_images(source_folder)

        if not images:
            log(
                f"คำเตือน: {product_code} ไม่มีภาพใน "
                f"{source_folder}"
            )
            continue

        log(
            f"กำลังประมวลผล {product_code}: "
            f"{len(images)} ภาพ"
        )

        for image_path in images:
            total_source_images += 1

            generated = detect_and_crop(
                model=model1,
                image_path=image_path,
                output_folder=output_folder,
                conf=CONF_THRESHOLD,
            )

            if generated:
                crops_by_class[product_code].extend(generated)

            total_crops += len(generated)

    log(
        f"เตรียม Crop เสร็จ: "
        f"{total_source_images} ภาพต้นฉบับ, "
        f"{total_crops} crop"
    )

    return dict(crops_by_class)


# =========================================================
# YOLO DATASET
# =========================================================

def split_files(
    files: list[Path],
) -> tuple[list[Path], list[Path], list[Path]]:
    """
    แบ่งไฟล์เป็น train / val / test
    """
    files = list(files)
    random.shuffle(files)

    total = len(files)

    if total == 1:
        return files, [], []

    if total == 2:
        return [files[0]], [files[1]], []

    train_count = max(1, int(total * TRAIN_RATIO))
    val_count = max(1, int(total * VAL_RATIO))

    if train_count + val_count >= total:
        val_count = 1
        train_count = total - 1

    train_files = files[:train_count]
    val_files = files[train_count:train_count + val_count]
    test_files = files[train_count + val_count:]

    return train_files, val_files, test_files


def write_yolo_label(
    label_path: Path,
    class_id: int,
) -> None:
    """
    เนื่องจากแต่ละ crop มีวัตถุ 1 ชิ้นเต็มภาพ
    จึงใช้ bounding box เต็มภาพ
    """
    label_path.write_text(
        f"{class_id} 0.5 0.5 1.0 1.0\n",
        encoding="utf-8",
    )


def copy_to_yolo_split(
    files: list[Path],
    split_name: str,
    class_id: int,
) -> None:
    image_dir = YOLO_ROOT / "images" / split_name
    label_dir = YOLO_ROOT / "labels" / split_name

    image_dir.mkdir(parents=True, exist_ok=True)
    label_dir.mkdir(parents=True, exist_ok=True)

    for source_path in files:
        # ใส่ class id และชื่อไฟล์เพื่อป้องกันชื่อซ้ำ
        output_stem = (
            f"class{class_id}_{source_path.stem}"
        )

        image_output = image_dir / f"{output_stem}.jpg"
        label_output = label_dir / f"{output_stem}.txt"

        shutil.copy2(source_path, image_output)
        write_yolo_label(label_output, class_id)


def write_data_yaml(classes: list[str]) -> None:
    """
    เขียน data.yaml โดยใช้ path แบบ forward slash
    """
    root = YOLO_ROOT.resolve().as_posix()

    lines = [
        f"path: {root}",
        "train: images/train",
        "val: images/val",
        "test: images/test",
        "",
        f"nc: {len(classes)}",
        "names:",
    ]

    for class_id, class_name in enumerate(classes):
        safe_name = str(class_name).replace('"', '\\"')
        lines.append(f'  {class_id}: "{safe_name}"')

    DATA_YAML.write_text(
        "\n".join(lines) + "\n",
        encoding="utf-8",
    )


def build_yolo_dataset(
    classes: list[str],
    crops_by_class: dict[str, list[Path]],
) -> None:
    clean_directory(YOLO_ROOT)

    total_train = 0
    total_val = 0
    total_test = 0

    for class_id, product_code in enumerate(classes):
        files = crops_by_class.get(product_code, [])

        if not files:
            log(
                f"คำเตือน: class {product_code} "
                f"ไม่มี crop ที่ใช้ได้"
            )
            continue

        train_files, val_files, test_files = split_files(files)

        copy_to_yolo_split(
            train_files,
            "train",
            class_id,
        )
        copy_to_yolo_split(
            val_files,
            "val",
            class_id,
        )
        copy_to_yolo_split(
            test_files,
            "test",
            class_id,
        )

        total_train += len(train_files)
        total_val += len(val_files)
        total_test += len(test_files)

        log(
            f"{product_code}: "
            f"train={len(train_files)}, "
            f"val={len(val_files)}, "
            f"test={len(test_files)}"
        )

    write_data_yaml(classes)

    log(
        f"สร้าง YOLO Dataset เสร็จ: "
        f"train={total_train}, "
        f"val={total_val}, "
        f"test={total_test}"
    )
    log(f"data.yaml: {DATA_YAML}")


# =========================================================
# TRAIN MODEL 2
# =========================================================

def train_model2() -> None:
    if not DATA_YAML.exists():
        raise FileNotFoundError(
            f"ไม่พบ data.yaml: {DATA_YAML}"
        )

    model2 = YOLO(MODEL2_BASE_MODEL)

    log(
        f"เริ่ม Train Model 2 ด้วย {MODEL2_BASE_MODEL}"
    )

    model2.train(
        data=str(DATA_YAML),
        task="detect",
        imgsz=IMAGE_SIZE,
        epochs=EPOCHS,
        batch=BATCH,
        patience=PATIENCE,
        device=DEVICE,
        project=str(TRANMODEL_ROOT / "runs"),
        name="model2",
        exist_ok=True,
        pretrained=True,
        plots=True,
    )

    log("Train Model 2 เสร็จแล้ว")


# =========================================================
# MAIN
# =========================================================

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Prepare dataset and train Model 2"
    )

    parser.add_argument(
        "--prepare-only",
        action="store_true",
        help="สร้าง crop และ YOLO dataset แต่ไม่ train",
    )

    parser.add_argument(
        "--train-only",
        action="store_true",
        help="Train จาก dataset ที่สร้างไว้แล้ว",
    )

    return parser.parse_args()


def main() -> None:
    random.seed(RANDOM_SEED)
    np.random.seed(RANDOM_SEED)

    args = parse_args()

    if not MODEL1_PATH.exists() and not args.train_only:
        raise FileNotFoundError(
            f"ไม่พบ Model 1: {MODEL1_PATH}"
        )

    if args.train_only:
        train_model2()
        return

    # ทุกครั้งที่เตรียม Dataset ให้ดึงข้อมูลล่าสุดจาก SQL ก่อน
    sync_dataset_from_sql()

    classes = list_product_classes()

    log(f"พบทั้งหมด {len(classes)} class")
    log(f"Classes: {classes}")

    crops_by_class = prepare_crops(classes)
    build_yolo_dataset(classes, crops_by_class)

    if args.prepare_only:
        log(
            "จบโหมด prepare-only "
            "ยังไม่ได้ Train Model 2"
        )
        return

    train_model2()


if __name__ == "__main__":
    main()