"""
Update_Model2.py
================
Pipeline (แบบ incremental):

1) ดึงรูปภาพใหม่จาก SQL ตาราง product_images (ข้ามรูปที่มีในเครื่องแล้ว)
   แล้วสร้างโฟลเดอร์อัตโนมัติ
2) ใช้ Model 1 OBB ตรวจจับวัตถุ (เฉพาะภาพที่ยังไม่เคยครอป)
3) Crop + หมุนวัตถุให้ตรงด้วย Perspective Transform
4) สร้าง Dataset สำหรับ Model 2 แบบ YOLO Detection
   - ภาพที่ Crop แล้วจะมีสินค้า 1 ชิ้นเต็มภาพ
   - Label จึงเป็นกรอบเต็มภาพ: 0.5 0.5 1.0 1.0
5) แบ่ง train / val / test
6) สร้าง data.yaml
7) Train Model 2

การทำงานแบบ incremental:
- รอบแรกจะดึงรูปทั้งหมดจาก SQL และครอปทั้งหมด
- ทุกครั้งที่กดปุ่มอัพเดทโมเดลบนเว็บ จะดึงเฉพาะรูปใหม่ และให้ Model 1 ครอปเฉพาะภาพใหม่
- รูป/สินค้าที่ถูกลบบนเว็บจะถูกลบออกจากเครื่องด้วย (PRUNE_DELETED)
- ถ้าแก้โค้ด crop หรือเปลี่ยน Model 1 ให้รันด้วย --rebuild-crops หนึ่งครั้ง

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
import random
import shutil
import sys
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

# Dataset จะถูกสร้างอัตโนมัติจากข้อมูลใน TiDB Cloud (เก็บถาวร อัพเดทแบบ incremental)
DATASET_ROOT = BASE_DIR / "SQL_DATASET"

# จำนวนรูปภาพ (BLOB) ที่ดึงต่อ 1 query ยิ่งน้อยยิ่งใช้ memory ของ tidb-server น้อย
SQL_FETCH_BATCH_SIZE = 20

# ลบไฟล์ในเครื่องที่ไม่มีใน SQL แล้ว (รูป/สินค้าที่ถูกลบบนเว็บ)
PRUNE_DELETED = True

# ผลลัพธ์การ Crop และ YOLO Dataset
TRANMODEL_ROOT = BASE_DIR / "tranmodel"

CROPS_ROOT = TRANMODEL_ROOT / "crops"
YOLO_ROOT = TRANMODEL_ROOT / "yolo_dataset"
DATA_YAML = YOLO_ROOT / "data.yaml"

CONF_THRESHOLD = 0.50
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

        # เขียนไฟล์ชั่วคราวก่อน แล้วค่อยเปลี่ยนชื่อ เพื่อไม่ให้เหลือไฟล์ที่เขียนไม่จบ
        temp_path = output_path.with_name(f"{output_path.stem}.part.jpg")
        ok = cv2.imwrite(
            str(temp_path),
            image,
            [int(cv2.IMWRITE_JPEG_QUALITY), 95],
        )

        if not ok:
            temp_path.unlink(missing_ok=True)
            return False

        temp_path.replace(output_path)
        return True
    except Exception as error:
        log(f"แปลงรูปภาพไม่สำเร็จ: {error}")
        return False


def prune_deleted_images(expected_paths: set[Path]) -> int:
    """ลบรูปในเครื่องที่ไม่มีใน SQL แล้ว และลบโฟลเดอร์สินค้าที่ว่าง"""
    removed = 0

    for image_path in list_images(DATASET_ROOT):
        if image_path not in expected_paths:
            image_path.unlink(missing_ok=True)
            removed += 1

    for folder in DATASET_ROOT.iterdir():
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()

    return removed


def sync_dataset_from_sql() -> int:
    """
    Sync แบบ incremental: ดึงเฉพาะรูปใหม่จาก product_images ลง
    SQL_DATASET/<รหัสสินค้า>/image_<image_id>.jpg และข้ามรูปที่มีอยู่แล้ว

    ขั้นที่ 1: ดึงเฉพาะ image_id / product_id (ไม่มี BLOB)
    ขั้นที่ 2: ดึง BLOB เฉพาะรูปที่ยังไม่มีไฟล์ ทีละกลุ่มเล็ก ๆ
              (WHERE image_id IN (...) ไม่มี ORDER BY บน BLOB)
              เพื่อไม่ให้ tidb-server ใช้ memory เกินลิมิต

    คืนค่าจำนวนรูปใหม่ที่บันทึกสำเร็จ
    """
    log("กำลังตรวจสอบรูปใหม่จาก SQL...")

    conn = get_connection()
    if conn is None:
        raise ConnectionError(
            "เชื่อมต่อฐานข้อมูลไม่สำเร็จ กรุณาตรวจสอบ Streamlit secrets "
            "หรือการตั้งค่าฐานข้อมูลใน Warehouse/connect_db.py"
        )

    DATASET_ROOT.mkdir(parents=True, exist_ok=True)

    # เก็บกวาดไฟล์ชั่วคราวที่ค้างจากรอบที่ถูกขัดจังหวะ
    for leftover in DATASET_ROOT.rglob("*.part.jpg"):
        leftover.unlink(missing_ok=True)

    saved_count = 0
    skipped_count = 0

    try:
        cursor = conn.cursor()

        cursor.execute(
            """
            SELECT
                pi.image_id,
                pi.product_id
            FROM product_images AS pi
            INNER JOIN products AS p
                ON p.product_id = pi.product_id
            WHERE pi.image_data IS NOT NULL
            ORDER BY pi.product_id, pi.sort_order, pi.image_id
            """
        )
        image_refs = cursor.fetchall()

        # กันกรณี query คืนค่าว่างผิดปกติ แล้วไปลบ Dataset เดิมทิ้งทั้งหมด
        if not image_refs:
            raise RuntimeError(
                "ไม่พบรูปภาพใน product_images (ไม่แตะ Dataset เดิม)"
            )

        expected_paths: set[Path] = set()
        new_refs: list[tuple] = []

        for image_id, product_id in image_refs:
            image_path = DATASET_ROOT / str(product_id) / f"image_{image_id}.jpg"
            expected_paths.add(image_path)

            if not image_path.exists():
                new_refs.append((image_id, product_id))

        log(
            f"ใน SQL มี {len(image_refs)} รูป, "
            f"มีในเครื่องแล้ว {len(image_refs) - len(new_refs)} รูป, "
            f"รูปใหม่ {len(new_refs)} รูป"
        )

        for start in range(0, len(new_refs), SQL_FETCH_BATCH_SIZE):
            batch = new_refs[start:start + SQL_FETCH_BATCH_SIZE]
            product_by_image = {
                image_id: product_id for image_id, product_id in batch
            }

            placeholders = ", ".join(["%s"] * len(product_by_image))
            cursor.execute(
                f"""
                SELECT image_id, image_data
                FROM product_images
                WHERE image_id IN ({placeholders})
                """,
                tuple(product_by_image.keys()),
            )

            for image_id, image_data in cursor.fetchall():
                product_id = product_by_image[image_id]

                if image_data is None:
                    skipped_count += 1
                    continue

                if isinstance(image_data, memoryview):
                    image_data = image_data.tobytes()
                else:
                    image_data = bytes(image_data)

                output_path = (
                    DATASET_ROOT / str(product_id) / f"image_{image_id}.jpg"
                )

                if _image_bytes_to_jpg(image_data, output_path):
                    saved_count += 1
                else:
                    skipped_count += 1
                    log(
                        f"ข้ามรูปภาพที่อ่านไม่ได้: "
                        f"product_id={product_id}, image_id={image_id}"
                    )

        cursor.close()

    finally:
        conn.close()

    removed_count = 0
    if PRUNE_DELETED:
        removed_count = prune_deleted_images(expected_paths)

    log(
        f"Sync SQL เสร็จ: รูปใหม่ {saved_count}, "
        f"ข้าม/อ่านไม่ได้ {skipped_count}, "
        f"ลบที่ไม่มีใน SQL แล้ว {removed_count}"
    )

    return saved_count


# =========================================================
# GENERAL HELPERS
# =========================================================

def log(message: str) -> None:
    print(f"[Update_Model2] {message}")


def clean_directory(path: Path) -> None:
    """ลบโฟลเดอร์เก่าแล้วสร้างใหม่ ป้องกันข้อมูลรอบก่อนปนกัน"""
    if path.exists():
        shutil.rmtree(path)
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

    เรียงตามมุมรอบจุดศูนย์กลาง (ตามเข็มนาฬิกาบนภาพ) จึงได้ 4 จุดไม่ซ้ำเสมอ
    แม้กล่องจะเอียงใกล้ 45° ซึ่งวิธี sum/diff เดิมทำให้จุดซ้ำได้
    """
    points = np.asarray(points, dtype=np.float32)

    if points.shape != (4, 2):
        raise ValueError(
            f"ต้องการจุด 4 จุด แต่ได้รับ shape={points.shape}"
        )

    center = points.mean(axis=0)
    angles = np.arctan2(
        points[:, 1] - center[1],
        points[:, 0] - center[0],
    )
    ordered = points[np.argsort(angles)]  # TL, TR, BR, BL (cyclic)

    # หมุนลำดับให้จุดที่อยู่ซ้ายบนสุด (x+y น้อยสุด) มาเป็นจุดแรก
    start = int(np.argmin(ordered.sum(axis=1)))
    return np.roll(ordered, -start, axis=0)


def perspective_crop(
    image: np.ndarray,
    corners: np.ndarray,
    padding: int = 8,
) -> np.ndarray | None:
    """
    Crop วัตถุจาก OBB แล้วปรับเป็นสี่เหลี่ยมตรงด้วย Perspective Transform
    โดยคงทิศทางตามที่วัตถุปรากฏในภาพ (ไม่บังคับให้เป็นแนวนอน)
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


def crop_name_for(image_path: Path) -> str:
    """ชื่อไฟล์ crop ของภาพต้นฉบับ (ใช้ทั้งตอนสร้างและตอนเช็คว่ามีแล้ว)"""
    return f"{image_path.stem}_object_001.jpg"


def detect_and_crop(
    model: YOLO,
    image_path: Path,
    output_folder: Path,
    conf: float,
) -> list[Path]:
    """
    ใช้ Model 1 OBB ตรวจจับภาพหนึ่งภาพ แล้วเลือกเพียง 1 กรอบ
    ที่มี confidence สูงสุด เพื่อสร้าง crop เดียวต่อภาพต้นฉบับ

    เหตุผล:
    - Dataset ของเราแต่ละภาพมีสินค้าเพียง 1 ชิ้น
    - ไม่บันทึกทุก detection เพราะอาจทำให้เกิดหลาย crop ต่อภาพ
    - ยังคงใช้ perspective_crop() เดิมเพื่อปรับมุมมองจาก OBB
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

    # เลือก Detection ที่มี confidence สูงสุดเพียงกรอบเดียว
    best_index = int(np.argmax(confidences))
    best_confidence = float(confidences[best_index])
    best_corners = xyxyxyxy[best_index]

    if best_confidence < conf:
        log(
            f"ข้ามภาพ {image_path.name}: "
            f"confidence สูงสุด {best_confidence:.3f} < {conf:.3f}"
        )
        return []

    cropped = perspective_crop(image, best_corners)

    if cropped is None:
        log(f"Crop ไม่สำเร็จ: {image_path.name}")
        return []

    # หนึ่งภาพต้นฉบับ -> หนึ่ง crop เท่านั้น
    output_name = crop_name_for(image_path)
    output_path = output_folder / output_name

    success = cv2.imwrite(
        str(output_path),
        cropped,
        [int(cv2.IMWRITE_JPEG_QUALITY), 95],
    )

    if not success:
        log(f"บันทึก crop ไม่สำเร็จ: {output_path}")
        return []

    log(
        f"สร้าง crop: {image_path.name} -> "
        f"{output_name} (conf={best_confidence:.3f})"
    )
    return [output_path]


# =========================================================
# PREPARE CROPS
# =========================================================

def prepare_crops(
    classes: list[str],
    rebuild: bool = False,
) -> dict[str, list[Path]]:
    """
    สร้าง crop แยกตามรหัสสินค้า แบบ incremental
    - ภาพที่มี crop อยู่แล้วจะข้าม (ใช้ crop เดิม)
    - ให้ Model 1 ทำเฉพาะภาพใหม่
    - ลบ crop ของภาพ/สินค้าที่ไม่มีต้นฉบับแล้ว
    - rebuild=True: ลบ crop ทั้งหมดแล้วทำใหม่
      (ใช้เมื่อแก้โค้ด crop หรือเปลี่ยน Model 1)

    คืนค่า:
        {
            "รหัสสินค้า": [crop_path_1, crop_path_2, ...]
        }
    """
    if rebuild:
        clean_directory(CROPS_ROOT)
    else:
        CROPS_ROOT.mkdir(parents=True, exist_ok=True)

    model1: YOLO | None = None  # โหลดเมื่อมีภาพใหม่จริง ๆ เท่านั้น

    crops_by_class: dict[str, list[Path]] = defaultdict(list)

    new_crops = 0
    reused_crops = 0
    failed_images = 0

    for product_code in classes:
        source_folder = DATASET_ROOT / product_code
        output_folder = CROPS_ROOT / product_code
        output_folder.mkdir(parents=True, exist_ok=True)

        images = list_images(source_folder)

        if not images:
            log(f"คำเตือน: {product_code} ไม่มีภาพใน {source_folder}")

        expected_names: set[str] = set()

        for image_path in images:
            crop_path = output_folder / crop_name_for(image_path)
            expected_names.add(crop_path.name)

            if crop_path.exists():
                crops_by_class[product_code].append(crop_path)
                reused_crops += 1
                continue

            if model1 is None:
                model1 = YOLO(str(MODEL1_PATH))
                log(f"โหลด Model 1 สำเร็จ: {MODEL1_PATH}")
                log(f"Model 1 classes: {model1.names}")

            generated = detect_and_crop(
                model=model1,
                image_path=image_path,
                output_folder=output_folder,
                conf=CONF_THRESHOLD,
            )

            if generated:
                crops_by_class[product_code].extend(generated)
                new_crops += len(generated)
            else:
                failed_images += 1

        # ลบ crop ที่ไม่มีภาพต้นฉบับแล้ว
        for old_crop in output_folder.glob("*.jpg"):
            if old_crop.name not in expected_names:
                old_crop.unlink(missing_ok=True)

    # ลบโฟลเดอร์ crop ของสินค้าที่ไม่มีแล้ว
    for folder in CROPS_ROOT.iterdir():
        if folder.is_dir() and folder.name not in classes:
            shutil.rmtree(folder, ignore_errors=True)

    log(
        f"เตรียม Crop เสร็จ: ใช้ของเดิม {reused_crops}, "
        f"สร้างใหม่ {new_crops}, ครอปไม่สำเร็จ {failed_images}"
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

    parser.add_argument(
        "--rebuild-crops",
        action="store_true",
        help="ลบ crop เดิมทั้งหมดแล้วสร้างใหม่ "
        "(ใช้หลังแก้โค้ด crop หรือเปลี่ยน Model 1)",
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

    # ทุกครั้งที่เตรียม Dataset ให้ดึงรูปใหม่จาก SQL ก่อน (ข้ามรูปที่มีแล้ว)
    sync_dataset_from_sql()

    classes = list_product_classes()

    log(f"พบทั้งหมด {len(classes)} class")
    log(f"Classes: {classes}")

    crops_by_class = prepare_crops(classes, rebuild=args.rebuild_crops)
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